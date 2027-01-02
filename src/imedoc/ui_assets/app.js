/* imedoc UI v2 application controller (Zero external dependencies, Strict CSP) */

const state = {
  view: "overview",
  doctor: null,
  status: null,
  apps: [],
  appsFilter: "all",
  themes: [],
  selectedThemeId: "wechat-light",
  activeThemeName: "",
  previewLayout: "horizontal",
  previewFontSize: 13,
  dictFile: null,
  bundleFile: null,
  activeJobId: null,
  jobTimer: null,
  desktopInstalled: false,
};

const VIEW_META = {
  zh: {
    overview: ["概览与体检", "一键掌握当前输入法状态，自动修复常见问题"],
    appearance: ["外观与习惯", "切换极简高颜值皮肤，调顺手自己的日常打字习惯"],
    dicts: ["词库与短语", "拖入搜狗/百度/QQ 细胞词库，管理快捷短语与个人词频"],
    apps: ["应用兼容", "逐一查看并一键修复桌面应用与 Snap 沙箱中文输入兼容"],
    setup: ["安装与迁移", "零终端图形化安装输入法，跨机打包备份与快照回滚"],
    sandbox: ["打字测试", "就地敲几句中文，确认候选框跟手度与简体字形"],
    advanced: ["进阶排障", "实时进程与 D-Bus 门户取证、配置 Diff 预览与报告导出"],
  },
  en: {
    overview: ["Overview & Health", "Check your Linux IME stack at a glance and fix issues in one click"],
    appearance: ["Appearance & Habits", "Switch clean Fcitx5 themes and tune daily typing ergonomics"],
    dicts: ["Dictionaries & Phrases", "Drop Sogou/Baidu/QQ dictionaries, sync Rime frequencies, and manage phrases"],
    apps: ["App Compatibility", "Inspect and patch Electron, Qt, and strict Snap apps per app"],
    setup: ["Setup & Migration", "Zero-terminal graphical install, cross-machine bundles, and rollback snapshots"],
    sandbox: ["Typing Test", "Test live CJK composition, candidate tracking, and glyph rendering"],
    advanced: ["Advanced Forensics", "Live process & D-Bus portal audit, diff preview, and offline HTML report"],
  },
};

const I18N = {
  zh: {
    nav_core: "核心管理",
    nav_overview: "概览与体检",
    nav_appearance: "外观与习惯",
    nav_dicts: "词库与短语",
    nav_apps: "应用兼容",
    nav_setup: "安装与迁移",
    nav_tools: "实用工具",
    nav_sandbox: "打字测试",
    nav_advanced: "进阶排障",
    local_only: "纯本地 · 零联网",
    st_sys: "桌面系统",
    st_fw: "输入法框架",
    st_dict: "词库与皮肤",
    st_apps: "已适配应用",
    autofix_desc: "修改前会自动创建快照，任何改动均可随时撤销",
    manual_desc: "涉及系统扩展或可选优化，按需查看即可",
    healthy_title: "输入法状态非常健康",
    healthy_sub: "未发现阻塞中文打字的冲突或缺失配置，可以直接试打字或换一套喜欢的皮肤。",
    sec_theme_stage: "候选框皮肤与实时预览",
    sec_theme_desc: "点选下方任意皮肤卡片即可立即生效，不满意可随时点右下角「撤销」还原",
    sec_habits: "日常打字习惯",
    sec_habits_desc: "每项修改都会自动保存并提示撤销入口，无需额外点击提交",
  },
  en: {
    nav_core: "Core",
    nav_overview: "Overview & Health",
    nav_appearance: "Appearance & Habits",
    nav_dicts: "Dictionaries & Phrases",
    nav_apps: "App Compatibility",
    nav_setup: "Setup & Migration",
    nav_tools: "Utilities",
    nav_sandbox: "Typing Test",
    nav_advanced: "Advanced Forensics",
    local_only: "Local only · Offline",
    st_sys: "Desktop",
    st_fw: "IME Stack",
    st_dict: "Dict & Theme",
    st_apps: "Patched Apps",
    autofix_desc: "Automatic SHA-256 backup is created before changes with instant Undo",
    manual_desc: "System extensions or optional improvements",
    healthy_title: "Your IME setup is healthy",
    healthy_sub: "No blocking conflicts found. Try typing in the sandbox or pick a theme.",
    sec_theme_stage: "Fcitx5 Themes & Live Preview",
    sec_theme_desc: "Click any theme card below to apply immediately, with one-click Undo",
    sec_habits: "Daily Typing Habits",
    sec_habits_desc: "Changes apply immediately with instant Undo — no extra submit button needed",
  },
};

function applyI18n() {
  const dict = I18N[LANG] || I18N.zh;
  document.querySelectorAll("[data-i18n]").forEach((el) => {
    const key = el.getAttribute("data-i18n");
    if (key && dict[key]) el.textContent = dict[key];
  });
}

function esc(v) {
  return String(v == null ? "" : v)
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

function stripBackticks(v) {
  return String(v == null ? "" : v).replace(/`/g, "");
}

async function api(url, method = "GET", payload = null) {
  const opts = { method, headers: {} };
  if (method !== "GET") {
    opts.headers["Content-Type"] = "application/json";
    opts.headers["X-Imedoc-Token"] = TOKEN;
    opts.body = JSON.stringify(payload || {});
  }
  const resp = await fetch(url, opts);
  const data = await resp.json().catch(() => ({}));
  if (!resp.ok) {
    throw new Error(data.error || ("HTTP " + resp.status));
  }
  return data;
}

/* ---------- Toast with inline Undo ---------- */
function showToast(msg, kind = "ok", backupId = "") {
  const stack = document.getElementById("toast-stack");
  const el = document.createElement("div");
  el.className = "toast " + kind;

  const dot = document.createElement("span");
  dot.className = "toast-dot";
  const txt = document.createElement("span");
  txt.className = "toast-msg";
  txt.textContent = stripBackticks(msg);
  el.append(dot, txt);

  if (backupId) {
    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = "toast-undo";
    btn.textContent = LANG === "zh" ? "撤销" : "Undo";
    btn.addEventListener("click", async () => {
      btn.disabled = true;
      try {
        await api("/api/restore", "POST", { backup_id: backupId });
        el.remove();
        showToast(LANG === "zh" ? "已撤销刚才的更改" : "Reverted last change", "ok");
        await refreshAll();
      } catch (e) {
        showToast((LANG === "zh" ? "撤销失败：" : "Undo failed: ") + e.message, "err");
      }
    });
    el.appendChild(btn);
  }

  stack.appendChild(el);
  let timer = setTimeout(() => el.remove(), backupId ? 6500 : 4200);
  el.addEventListener("mouseenter", () => clearTimeout(timer));
  el.addEventListener("mouseleave", () => {
    timer = setTimeout(() => el.remove(), 2500);
  });
}

/* ---------- Theme (Light / Dark) ---------- */
function applyColorMode(mode) {
  document.documentElement.setAttribute("data-theme", mode);
  document.getElementById("icon-sun").classList.toggle("hidden", mode === "dark");
  document.getElementById("icon-moon").classList.toggle("hidden", mode !== "dark");
}

function initColorMode() {
  let saved = "";
  try { saved = localStorage.getItem("imedoc-color-mode") || ""; } catch (_) {}
  const prefersDark = window.matchMedia && window.matchMedia("(prefers-color-scheme: dark)").matches;
  applyColorMode(saved || (prefersDark ? "dark" : "light"));

  document.getElementById("btn-theme-mode").addEventListener("click", () => {
    const cur = document.documentElement.getAttribute("data-theme") || "light";
    const next = cur === "dark" ? "light" : "dark";
    applyColorMode(next);
    try { localStorage.setItem("imedoc-color-mode", next); } catch (_) {}
  });
}

/* ---------- Navigation ---------- */
function setView(viewId) {
  state.view = viewId;
  document.querySelectorAll(".nav-item").forEach((b) => {
    b.classList.toggle("active", b.dataset.view === viewId);
  });
  document.querySelectorAll(".view").forEach((v) => {
    v.classList.toggle("active", v.id === "view-" + viewId);
  });
  const meta = (VIEW_META[LANG] || VIEW_META.zh)[viewId] || VIEW_META.zh.overview;
  document.getElementById("top-title").textContent = meta[0];
  document.getElementById("top-sub").textContent = meta[1];
  closeMobileSidebar();

  if (viewId === "apps") loadApps();
  if (viewId === "dicts") { loadImportedDicts(); loadPhrases(); }
  if (viewId === "setup") { loadBackups(); refreshSetupPlan(); }
  if (viewId === "advanced") loadLiveForensics();
  if (viewId === "sandbox") {
    const inp = document.getElementById("sb-input");
    if (inp) inp.focus();
  }
}

function closeMobileSidebar() {
  document.getElementById("sidebar").classList.remove("open");
  document.getElementById("scrim").classList.remove("open");
}

function updateDesktopEntryBtn(installed) {
  state.desktopInstalled = Boolean(installed);
  const btn = document.getElementById("btn-desktop-entry");
  if (LANG === "zh") {
    btn.textContent = installed ? "✓ 已在应用菜单" : "添加到应用菜单";
  } else {
    btn.textContent = installed ? "✓ In App Menu" : "Add to App Menu";
  }
}

/* ---------- 1. Overview & Health ---------- */
function renderOverview() {
  const doc = state.doctor;
  const st = state.status;
  if (!doc) return;

  const snap = doc.snapshot || {};
  const findings = doc.findings || [];
  const fixActionCount = Number(doc.fix_action_count || 0);
  const TUNE_FINDING_CODES = new Set(["IME032", "IME034"]);
  const coreFixItems = findings.filter((f) => f.auto_fixable && !TUNE_FINDING_CODES.has(f.code));
  const tuneOptItems = findings.filter((f) => f.auto_fixable && TUNE_FINDING_CODES.has(f.code));
  const autoItems = (fixActionCount > 0 ? coreFixItems : []).concat(tuneOptItems);
  const manualItems = findings.filter((f) => !autoItems.includes(f));
  const manualAlerts = manualItems.filter((f) => {
    const s = String(f.severity || "").toLowerCase();
    return s === "error" || s === "err" || s === "warn" || s === "warning";
  });

  // Sidebar live status pill
  const sbDot = document.getElementById("sb-dot");
  const sbStack = document.getElementById("sb-stack");
  const fw = snap.active_framework || "none";
  const engine = (st && st.live_engine) ? st.live_engine : "";
  if (fw === "none") {
    sbDot.className = "status-dot warn";
    sbStack.textContent = LANG === "zh" ? "尚未安装输入法" : "No IME detected";
  } else {
    sbDot.className = (fixActionCount > 0 || manualAlerts.length > 0) ? "status-dot warn" : "status-dot ok";
    sbStack.textContent = fw.toUpperCase() + (engine ? " · " + engine : "");
  }

  // Overview sidebar badge (only real pending core fixes + manual warnings/errors)
  const badgeCount = (fixActionCount > 0 ? coreFixItems.length : 0) + manualAlerts.length;
  const ovBadge = document.getElementById("badge-overview");
  ovBadge.textContent = String(badgeCount);
  ovBadge.classList.toggle("hidden", badgeCount === 0);

  // Hero banner
  const hero = document.getElementById("hero-banner");
  const hTitle = document.getElementById("hero-title");
  const hSub = document.getElementById("hero-sub");
  const hBtn = document.getElementById("btn-hero-primary");

  if (fw === "none") {
    hero.className = "hero-banner state-info";
    hTitle.textContent = LANG === "zh" ? "还没有检测到可用的中文输入法" : "No active CJK IME detected yet";
    hSub.textContent = LANG === "zh"
      ? `当前系统为 ${snap.os_name || "Linux"}，推荐使用「雾凇拼音」方案，点右侧即可一键图形化安装。`
      : `Detected ${snap.os_name || "Linux"}. Start the one-click graphical setup to install Fcitx5 + Rime.`;
    hBtn.textContent = LANG === "zh" ? "一键安装输入法" : "One-Click Setup";
    hBtn.className = "btn btn-success";
    hBtn.onclick = () => setView("setup");
  } else if (fixActionCount > 0) {
    hero.className = "hero-banner state-warn";
    const n = coreFixItems.length || fixActionCount;
    hTitle.textContent = LANG === "zh"
      ? `发现 ${n} 项可一键自动修复的问题`
      : `${n} auto-fixable issue(s) found`;
    hSub.textContent = LANG === "zh"
      ? "修复前会自动创建逐字节快照，改完不满意随时一键撤销。"
      : "An automatic SHA-256 backup is created before any change, with instant Undo.";
    hBtn.textContent = LANG === "zh" ? `一键修复全部 (${n})` : `Fix All (${n})`;
    hBtn.className = "btn btn-primary";
    hBtn.onclick = runFixAll;
  } else if (manualAlerts.length > 0) {
    hero.className = "hero-banner state-warn";
    hTitle.textContent = LANG === "zh"
      ? `发现 ${manualAlerts.length} 项需手动留意的兼容提醒`
      : `${manualAlerts.length} manual compatibility alert(s) found`;
    hSub.textContent = LANG === "zh"
      ? "自动修复项均已就绪；下方可查看具体原因，或直接进入进阶排障实时核验。"
      : "All auto-fixes are applied. Review the manual items below or inspect live processes.";
    hBtn.textContent = LANG === "zh" ? "查看实时进程取证" : "Inspect Live Processes";
    hBtn.className = "btn btn-primary";
    hBtn.onclick = () => setView("advanced");
  } else {
    hero.className = "hero-banner state-ok";
    hTitle.textContent = LANG === "zh" ? "输入法运行正常，无需修复" : "Your IME setup looks healthy";
    hSub.textContent = LANG === "zh"
      ? (tuneOptItems.length > 0
          ? `核心配置均已就绪，下方还有 ${tuneOptItems.length} 项可选一键优化。`
          : "框架、词库与桌面应用兼容均已就绪，可以直接试打字或换一套皮肤。")
      : "Core configuration looks clean. Try typing in the sandbox or pick a theme.";
    hBtn.textContent = LANG === "zh" ? "去试打字" : "Test Typing";
    hBtn.className = "btn btn-success";
    hBtn.onclick = () => setView("sandbox");
  }

  // 4-tile compact status strip
  document.getElementById("st-sys").textContent = `${snap.desktop || "linux"} · ${snap.session_type || "-"}`;
  document.getElementById("st-fw").textContent = fw === "none" ? (LANG === "zh" ? "未配置" : "None") : `${fw}${engine ? " / " + engine : ""}`;
  if (st && st.rime && st.rime.exists) {
    const themeLabel = st.fcitx5_theme ? st.fcitx5_theme.replace(/^imedoc-/, "") : (LANG === "zh" ? "默认皮肤" : "default");
    document.getElementById("st-dict").textContent = `${st.rime.family || "rime"} · ${themeLabel}`;
  } else {
    document.getElementById("st-dict").textContent = (st && st.fcitx5_theme) ? st.fcitx5_theme.replace(/^imedoc-/, "") : (LANG === "zh" ? "默认" : "Default");
  }
  const appsInfo = (st && st.apps) || { detected: (snap.installed_apps || []).length, user_overridden: 0 };
  document.getElementById("st-apps").textContent = LANG === "zh"
    ? `${appsInfo.user_overridden} / ${appsInfo.detected} 款已优化`
    : `${appsInfo.user_overridden} / ${appsInfo.detected} patched`;

  // Render auto-fixable / one-click optimization group
  const secAuto = document.getElementById("sec-autofix");
  const listAuto = document.getElementById("list-autofix");
  if (autoItems.length === 0) {
    secAuto.classList.add("hidden");
  } else {
    secAuto.classList.remove("hidden");
    const onlyTune = fixActionCount === 0 && tuneOptItems.length > 0;
    document.getElementById("lbl-autofix").textContent = onlyTune
      ? (LANG === "zh" ? `可选一键优化 (${autoItems.length})` : `Optional One-Click Optimizations (${autoItems.length})`)
      : (LANG === "zh" ? `可一键自动修复 (${autoItems.length})` : `Auto-Fixable (${autoItems.length})`);
    listAuto.innerHTML = autoItems.map((f) => renderFindingRow(f, true)).join("");
    listAuto.querySelectorAll("[data-quick-action]").forEach((btn) => {
      btn.addEventListener("click", async () => {
        const act = btn.dataset.quickAction;
        if (act === "slim_rime_ice") {
          await applyTuneInstant(
            { slim_rime_ice: true },
            LANG === "zh" ? "已无损精简雾凇长尾词库并重部署" : "Slimmed Rime-Ice long-tail dicts"
          );
          await refreshAll();
        } else if (act === "hotkey_super") {
          await applyTuneInstant(
            { hotkey: "super+space" },
            LANG === "zh" ? "已改绑切换快捷键为 Super+Space" : "Rebound switch hotkey to Super+Space"
          );
          await refreshAll();
        } else {
          await runFixAll();
        }
      });
    });
  }

  // Render manual / info group
  const secManual = document.getElementById("sec-manual");
  const listManual = document.getElementById("list-manual");
  if (manualItems.length === 0) {
    secManual.classList.add("hidden");
  } else {
    secManual.classList.remove("hidden");
    document.getElementById("lbl-manual").textContent = LANG === "zh"
      ? `参考建议与手动项 (${manualItems.length})`
      : `Manual & Informational (${manualItems.length})`;
    listManual.innerHTML = manualItems.map((f) => renderFindingRow(f, false)).join("");
  }

  // Empty healthy card when 0 total findings
  document.getElementById("overview-healthy").classList.toggle("hidden", findings.length > 0);
}

function renderFindingRow(f, autoFixable) {
  const sevMap = {
    error: ["badge-err", LANG === "zh" ? "阻塞" : "Error"],
    err: ["badge-err", LANG === "zh" ? "阻塞" : "Error"],
    warning: ["badge-warn", LANG === "zh" ? "建议修复" : "Warning"],
    warn: ["badge-warn", LANG === "zh" ? "建议修复" : "Warning"],
    info: ["badge-brand", LANG === "zh" ? "提示" : "Info"],
  };
  const key = String(f.severity || "info").toLowerCase();
  const [cls, label] = sevMap[key] || sevMap.info;
  const cleanTitle = stripBackticks(f.title);
  const cleanDetail = stripBackticks(f.detail);
  const cleanHint = stripBackticks(f.fix_hint);
  const shortDetail = cleanDetail.length > 110 ? cleanDetail.slice(0, 108) + "…" : cleanDetail;

  let actionBtn = "";
  if (autoFixable) {
    if (f.code === "IME032") {
      actionBtn = `<button class="btn btn-secondary btn-sm" type="button" data-quick-action="slim_rime_ice">${LANG === "zh" ? "一键精简词库" : "Slim Dict"}</button>`;
    } else if (f.code === "IME034") {
      actionBtn = `<button class="btn btn-secondary btn-sm" type="button" data-quick-action="hotkey_super">${LANG === "zh" ? "改为 Super+Space" : "Use Super+Space"}</button>`;
    } else {
      actionBtn = `<button class="btn btn-secondary btn-sm" type="button" data-quick-action="fix_all">${LANG === "zh" ? "立即修复" : "Fix"}</button>`;
    }
  }

  return `
    <div class="finding-item">
      <div class="finding-top">
        <div style="min-width:0;flex:1;">
          <div class="finding-title">
            <span class="badge ${cls}">${esc(label)}</span>
            <span>${esc(cleanTitle)}</span>
          </div>
          <div class="finding-desc">${esc(shortDetail)}</div>
        </div>
        ${actionBtn}
      </div>
      <details class="disclosure">
        <summary>${LANG === "zh" ? "查看技术详情" : "Technical details"}</summary>
        <div class="disclosure-body">
          <div><strong>${LANG === "zh" ? "规则编号" : "Rule"}:</strong> <span class="code-inline">${esc(f.code)}</span></div>
          <div class="mt-8">${esc(cleanDetail)}</div>
          ${cleanHint ? `<div class="mt-8"><strong>${LANG === "zh" ? "处理说明" : "Resolution"}:</strong> ${esc(cleanHint)}</div>` : ""}
        </div>
      </details>
    </div>
  `;
}

async function runFixAll() {
  try {
    const res = await api("/api/fix/apply", "POST", { lang: LANG });
    if (res.written_count > 0 || res.backup_id) {
      showToast(
        LANG === "zh" ? `已完成 ${res.written_count || 1} 项自动修复` : `Applied ${res.written_count || 1} fix(es)`,
        "ok",
        res.backup_id || ""
      );
    } else {
      showToast(LANG === "zh" ? "所有可自动修复项均已就绪" : "Nothing left to auto-fix", "ok");
    }
    await refreshAll();
  } catch (e) {
    showToast((LANG === "zh" ? "修复失败：" : "Fix failed: ") + e.message, "err");
  }
}

/* ---------- 2. Appearance & Instant-Apply Habits ---------- */
function renderStagePreview() {
  const th = state.themes.find((t) => t.theme_id === state.selectedThemeId) || state.themes[0];
  if (!th) return;
  const p = th.palette;
  const popup = document.getElementById("stage-popup");
  const pre = document.getElementById("stage-preedit");
  const cands = document.getElementById("stage-cands");
  const hi = document.getElementById("stage-hi");

  popup.style.background = p.bg;
  popup.style.borderColor = p.border;
  popup.style.color = p.text;
  popup.style.fontSize = state.previewFontSize + "px";
  pre.style.color = p.preedit;
  hi.style.background = p.highlight_bg;
  hi.style.color = p.highlight_fg;
  cands.classList.toggle("vertical", state.previewLayout === "vertical");
}

function renderThemeGallery() {
  const grid = document.getElementById("theme-grid");
  if (!state.themes.length) return;
  const activeName = state.activeThemeName || "";

  grid.innerHTML = state.themes.map((t) => {
    const p = t.palette;
    const isActive = activeName === t.fcitx5_theme_name;
    const isSelected = state.selectedThemeId === t.theme_id;
    return `
      <button type="button" class="theme-card ${isActive || isSelected ? "active" : ""}" data-theme-id="${esc(t.theme_id)}">
        <div class="theme-card-top">
          <span class="theme-card-name">${esc(LANG === "zh" ? t.name_zh : t.name_en)}</span>
          ${isActive ? `<span class="badge badge-ok">${LANG === "zh" ? "使用中" : "Active"}</span>` : ""}
        </div>
        <div class="theme-mini" style="background:${esc(p.bg)};border-color:${esc(p.border)};color:${esc(p.text)};">
          <div style="color:${esc(p.preedit)};font-weight:600;margin-bottom:4px;">ni'hao</div>
          <div style="display:flex;gap:6px;align-items:center;flex-wrap:wrap;">
            <span style="background:${esc(p.highlight_bg)};color:${esc(p.highlight_fg)};padding:1px 7px;border-radius:5px;font-weight:600;">1. 你好</span>
            <span>2. 拟好</span>
            <span>3. 泥蒿</span>
          </div>
        </div>
        <div class="theme-card-desc">${esc(LANG === "zh" ? t.description_zh : t.description_en)}</div>
      </button>
    `;
  }).join("");

  grid.querySelectorAll(".theme-card").forEach((card) => {
    card.addEventListener("mouseenter", () => {
      state.selectedThemeId = card.dataset.themeId;
      renderStagePreview();
    });
    card.addEventListener("click", async () => {
      const tid = card.dataset.themeId;
      state.selectedThemeId = tid;
      renderStagePreview();
      try {
        const res = await api("/api/theme/apply", "POST", {
          theme_id: tid,
          layout: state.previewLayout,
          font: `Noto Sans CJK SC ${state.previewFontSize}`,
        });
        const tObj = state.themes.find((x) => x.theme_id === tid);
        if (tObj) state.activeThemeName = tObj.fcitx5_theme_name;
        renderThemeGallery();
        showToast(
          LANG === "zh"
            ? `已切换皮肤「${tObj ? tObj.name_zh : tid}」`
            : `Switched theme to ${tObj ? tObj.name_en : tid}`,
          "ok",
          res.backup_id || ""
        );
        await loadStatus();
      } catch (e) {
        showToast((LANG === "zh" ? "切换皮肤失败：" : "Theme error: ") + e.message, "err");
      }
    });
  });

  renderStagePreview();
}

async function applyTuneInstant(payload, successLabel) {
  try {
    const res = await api("/api/tune/apply", "POST", payload);
    if (res.backup_id || (res.written_count && res.written_count > 0)) {
      showToast(successLabel, "ok", res.backup_id || "");
    } else {
      showToast(LANG === "zh" ? "当前已是该设置，无需修改" : "Already set to this value", "ok");
    }
    await loadStatus();
  } catch (e) {
    showToast((LANG === "zh" ? "保存失败：" : "Save failed: ") + e.message, "err");
  }
}

function bindAppearanceControls() {
  // Layout segmented toggle
  document.querySelectorAll("#seg-layout button").forEach((btn) => {
    btn.addEventListener("click", () => {
      document.querySelectorAll("#seg-layout button").forEach((b) => b.classList.remove("active"));
      btn.classList.add("active");
      state.previewLayout = btn.dataset.val;
      renderStagePreview();
    });
  });

  // Font slider
  const rangeFont = document.getElementById("range-font");
  rangeFont.addEventListener("input", () => {
    state.previewFontSize = Number(rangeFont.value) || 13;
    document.getElementById("font-val").textContent = String(state.previewFontSize);
    renderStagePreview();
  });

  document.getElementById("btn-apply-layout-font").addEventListener("click", () => {
    applyTuneInstant(
      { layout: state.previewLayout, font: `Noto Sans CJK SC ${state.previewFontSize}` },
      LANG === "zh"
        ? `已应用${state.previewLayout === "vertical" ? "竖排" : "横排"}候选框与 ${state.previewFontSize}pt 字号`
        : `Applied ${state.previewLayout} layout & ${state.previewFontSize}pt font`
    );
  });

  // Schema
  document.getElementById("hab-schema").addEventListener("change", (e) => {
    const val = e.target.value;
    if (!val) return;
    applyTuneInstant({ schema: val }, LANG === "zh" ? `已切换拼音方案：${e.target.options[e.target.selectedIndex].text}` : `Switched schema to ${val}`);
  });

  // Hotkey
  document.querySelectorAll("#seg-hotkey button").forEach((btn) => {
    btn.addEventListener("click", () => {
      document.querySelectorAll("#seg-hotkey button").forEach((b) => b.classList.remove("active"));
      btn.classList.add("active");
      applyTuneInstant({ hotkey: btn.dataset.val }, LANG === "zh" ? `切换快捷键已设为 ${btn.textContent}` : `Hotkey set to ${btn.textContent}`);
    });
  });

  // Page size
  document.querySelectorAll("#seg-pagesize button").forEach((btn) => {
    btn.addEventListener("click", () => {
      document.querySelectorAll("#seg-pagesize button").forEach((b) => b.classList.remove("active"));
      btn.classList.add("active");
      const n = Number(btn.dataset.val);
      applyTuneInstant({ page_size: n }, LANG === "zh" ? `每页候选词已设为 ${n} 个` : `Candidates per page set to ${n}`);
    });
  });

  // Left Shift
  document.getElementById("hab-shift").addEventListener("change", (e) => {
    if (!e.target.value) return;
    applyTuneInstant({ shift_behavior: e.target.value }, LANG === "zh" ? "已更新左 Shift 切中英行为" : "Updated Left-Shift behavior");
  });

  // Preedit anti-flicker
  document.getElementById("hab-preedit").addEventListener("change", (e) => {
    if (!e.target.value) return;
    applyTuneInstant({ preedit_mode: e.target.value }, LANG === "zh" ? "已更新内嵌预编辑模式" : "Updated inline preedit mode");
  });

  // Smart punctuation switch
  document.getElementById("hab-smart-punc").addEventListener("change", (e) => {
    applyTuneInstant(
      { smart_punctuation: e.target.checked },
      e.target.checked
        ? (LANG === "zh" ? "已开启数字后自动半角标点" : "Enabled smart half-width punctuation")
        : (LANG === "zh" ? "已关闭数字后自动半角标点" : "Disabled smart half-width punctuation")
    );
  });

  // HiDPI switch
  document.getElementById("hab-hidpi").addEventListener("change", (e) => {
    applyTuneInstant(
      { hidpi: e.target.checked },
      e.target.checked
        ? (LANG === "zh" ? "已开启多屏独立高分屏缩放" : "Enabled PerScreenDPI")
        : (LANG === "zh" ? "已关闭多屏独立缩放" : "Disabled PerScreenDPI")
    );
  });

  // Cloud pinyin
  document.querySelectorAll("#seg-cloud button").forEach((btn) => {
    btn.addEventListener("click", () => {
      document.querySelectorAll("#seg-cloud button").forEach((b) => b.classList.remove("active"));
      btn.classList.add("active");
      applyTuneInstant({ cloud_pinyin: btn.dataset.val }, LANG === "zh" ? `云拼音设置已更新：${btn.textContent}` : `Cloud pinyin set to ${btn.dataset.val}`);
    });
  });

  // Fuzzy chips
  document.querySelectorAll("#fuzzy-chips .chip-btn").forEach((chip) => {
    chip.addEventListener("click", () => chip.classList.toggle("active"));
  });
  document.getElementById("btn-apply-fuzzy").addEventListener("click", () => {
    const selected = [...document.querySelectorAll("#fuzzy-chips .chip-btn.active")].map((c) => c.dataset.fuzzy);
    applyTuneInstant(
      { fuzzy: selected },
      selected.length
        ? (LANG === "zh" ? `已启用 ${selected.length} 组模糊音` : `Enabled ${selected.length} fuzzy pair(s)`)
        : (LANG === "zh" ? "已清空全部模糊音" : "Cleared fuzzy pinyin rules")
    );
  });
}

/* ---------- 3. Dictionaries & Phrases ---------- */
function readFileBase64(file) {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => {
      const bytes = new Uint8Array(reader.result);
      let bin = "";
      for (let i = 0; i < bytes.length; i += 8192) {
        bin += String.fromCharCode(...bytes.subarray(i, i + 8192));
      }
      resolve(btoa(bin));
    };
    reader.onerror = () => reject(new Error("Failed to read file"));
    reader.readAsArrayBuffer(file);
  });
}

function wireDropzone(zoneId, inputId, onPicked) {
  const zone = document.getElementById(zoneId);
  const input = document.getElementById(inputId);
  zone.addEventListener("click", () => input.click());
  zone.addEventListener("keydown", (e) => {
    if (e.key === "Enter" || e.key === " ") { e.preventDefault(); input.click(); }
  });
  input.addEventListener("change", () => {
    if (input.files && input.files[0]) onPicked(input.files[0]);
  });
  zone.addEventListener("dragover", (e) => { e.preventDefault(); zone.classList.add("dragover"); });
  zone.addEventListener("dragleave", () => zone.classList.remove("dragover"));
  zone.addEventListener("drop", (e) => {
    e.preventDefault();
    zone.classList.remove("dragover");
    if (e.dataTransfer && e.dataTransfer.files && e.dataTransfer.files[0]) {
      onPicked(e.dataTransfer.files[0]);
    }
  });
}

async function runDictImport(dryRun) {
  const name = document.getElementById("dict-name").value.trim();
  const mode = document.getElementById("dict-mode").value;
  const text = document.getElementById("dict-text").value;
  const payload = { mode, name, dry_run: dryRun };

  try {
    if (state.dictFile) {
      payload.filename = state.dictFile.name;
      payload.file_b64 = await readFileBase64(state.dictFile);
    } else if (text.trim()) {
      payload.text = text;
    } else {
      showToast(LANG === "zh" ? "请先拖入词库文件，或展开下方粘贴文本词条" : "Drop a dictionary file or paste text entries first", "warn");
      return;
    }

    const res = await api("/api/dict/import", "POST", payload);
    const box = document.getElementById("dict-preview-box");
    const badge = document.getElementById("dict-preview-badge");
    const pre = document.getElementById("dict-preview");
    box.classList.remove("hidden");
    badge.textContent = `${res.source_format || "dict"} · ${res.entry_count || 0} ${LANG === "zh" ? "条去重词条" : "entries"}`;
    pre.textContent = (res.samples || []).slice(0, 12).map((s) => `${s.word}\t${s.pinyin}\t${s.weight}`).join("\n");

    if (!dryRun) {
      showToast(
        LANG === "zh" ? `已成功导入 ${res.entry_count} 条词库` : `Imported ${res.entry_count} dictionary entries`,
        "ok",
        res.backup_id || ""
      );
      await loadImportedDicts();
      await loadStatus();
    }
  } catch (e) {
    showToast((LANG === "zh" ? "词库解析失败：" : "Dictionary error: ") + e.message, "err");
  }
}

async function loadImportedDicts() {
  const box = document.getElementById("imported-dicts-list");
  try {
    const data = await api("/api/dict/list");
    const items = data.dicts || [];
    if (!items.length) {
      box.innerHTML = `<div class="list-row"><div class="row-sub">${LANG === "zh" ? "还没有导入个人词库，拖入搜狗 / 百度 / QQ 细胞词库即可自动转换。" : "No custom dictionaries imported yet."}</div></div>`;
      return;
    }
    box.innerHTML = items.map((d) => `
      <div class="list-row">
        <div class="row-main">
          <div class="row-title">
            <span>${esc(d.slug.replace(/^imedoc_/, ""))}</span>
            <span class="badge badge-neutral">${d.target === "fcitx5-pinyin" ? "Fcitx5 拼音" : "Rime"}</span>
            <span class="badge badge-brand">${esc(d.entries)} ${LANG === "zh" ? "词" : "words"}</span>
          </div>
          <div class="row-sub">${(d.size_bytes / 1024).toFixed(1)} KB</div>
        </div>
        <div class="row-ctrl">
          <button class="btn btn-danger-soft btn-sm" type="button" data-rm-dict="${esc(d.slug)}">${LANG === "zh" ? "移除" : "Remove"}</button>
        </div>
      </div>
    `).join("");

    box.querySelectorAll("[data-rm-dict]").forEach((btn) => {
      btn.addEventListener("click", async () => {
        try {
          const res = await api("/api/dict/remove", "POST", { slug: btn.dataset.rmDict });
          showToast(LANG === "zh" ? "已移除词库" : "Dictionary removed", "ok", res.backup_id || "");
          await loadImportedDicts();
          await loadStatus();
        } catch (e) {
          showToast(e.message, "err");
        }
      });
    });
  } catch (e) {
    box.innerHTML = `<div class="list-row"><div class="row-sub">${esc(e.message)}</div></div>`;
  }
}

async function loadPhrases() {
  const box = document.getElementById("phrases-list");
  try {
    const data = await api("/api/phrases");
    const items = data.phrases || [];
    if (!items.length) {
      box.innerHTML = `<div class="list-row"><div class="row-sub">${LANG === "zh" ? "暂无快捷短语，在上方输入简码和展开内容即可添加。" : "No custom phrases yet."}</div></div>`;
      return;
    }
    box.innerHTML = items.map((p) => `
      <div class="list-row">
        <div class="row-main">
          <div class="row-title">
            <span class="code-inline">${esc(p.code)}</span>
            <span>→ ${esc(p.text)}</span>
          </div>
          <div class="row-sub">${LANG === "zh" ? "权重" : "Weight"} ${esc(p.weight)}</div>
        </div>
        <div class="row-ctrl">
          <button class="btn btn-danger-soft btn-sm" type="button" data-rm-ph-code="${esc(p.code)}" data-rm-ph-text="${esc(p.text)}">${LANG === "zh" ? "删除" : "Delete"}</button>
        </div>
      </div>
    `).join("");

    box.querySelectorAll("[data-rm-ph-code]").forEach((btn) => {
      btn.addEventListener("click", async () => {
        try {
          const res = await api("/api/phrases/remove", "POST", {
            code: btn.dataset.rmPhCode,
            text: btn.dataset.rmPhText,
          });
          showToast(LANG === "zh" ? "已删除快捷短语" : "Phrase deleted", "ok", res.backup_id || "");
          await loadPhrases();
          await loadStatus();
        } catch (e) {
          showToast(e.message, "err");
        }
      });
    });
  } catch (e) {
    box.innerHTML = `<div class="list-row"><div class="row-sub">${esc(e.message)}</div></div>`;
  }
}

/* ---------- 4. Apps Compatibility ---------- */
function renderAppsList() {
  const list = document.getElementById("apps-list");
  const all = state.apps || [];
  const needCount = all.filter((a) => a.needs_fix).length;

  const badge = document.getElementById("badge-apps");
  badge.textContent = String(needCount);
  badge.classList.toggle("hidden", needCount === 0);
  document.getElementById("btn-apps-fix-all").classList.toggle("hidden", needCount === 0);

  const filtered = all.filter((a) => {
    if (state.appsFilter === "needs_fix") return a.needs_fix;
    if (state.appsFilter === "snap") return a.is_snap;
    if (state.appsFilter === "electron") return a.category === "electron" || a.category === "chromium";
    return true;
  });

  if (!filtered.length) {
    list.innerHTML = `
      <div class="status-empty">
        <div class="status-empty-icon ${needCount === 0 ? "" : "neutral"}">
          <svg viewBox="0 0 24 24"><polyline points="20 6 9 17 4 12"/></svg>
        </div>
        <h3>${LANG === "zh" ? "当前筛选下没有待处理应用" : "No matching apps here"}</h3>
        <p>${LANG === "zh" ? "已安装的桌面应用中文输入配置均已就绪。" : "All matching desktop apps are ready for CJK input."}</p>
      </div>
    `;
    return;
  }

  list.innerHTML = filtered.map((a) => {
    const snapTag = a.is_snap
      ? `<span class="badge ${a.snap_confinement === "strict" ? "badge-warn" : "badge-neutral"}">Snap · ${esc(a.snap_confinement || "strict")}</span>`
      : "";
    const catTag = `<span class="badge badge-neutral">${esc(a.category)}</span>`;
    const initials = (a.display_name || a.app_id || "A").slice(0, 2).toUpperCase();
    return `
      <div class="list-row">
        <div class="app-avatar">${esc(initials)}</div>
        <div class="row-main">
          <div class="row-title">
            <span>${esc(a.display_name)}</span>
            ${snapTag}
            ${catTag}
          </div>
          <div class="row-sub">${a.needs_fix ? esc(stripBackticks(a.reason || "需要注入输入法环境变量")) : (LANG === "zh" ? "输入法兼容已就绪" : "IME compatibility ready")}</div>
        </div>
        <div class="row-ctrl">
          ${a.needs_fix
            ? `<button class="btn btn-secondary btn-sm" type="button" data-fix-app="${esc(a.app_id)}">${LANG === "zh" ? "修复" : "Fix"}</button>`
            : `<span class="badge badge-ok">✓ ${LANG === "zh" ? "已就绪" : "Ready"}</span>`}
        </div>
      </div>
    `;
  }).join("");

  list.querySelectorAll("[data-fix-app]").forEach((btn) => {
    btn.addEventListener("click", async () => {
      btn.disabled = true;
      try {
        const res = await api("/api/apps/fix", "POST", { app_id: btn.dataset.fixApp });
        showToast(LANG === "zh" ? `已修复 ${btn.dataset.fixApp}` : `Fixed ${btn.dataset.fixApp}`, "ok", res.backup_id || "");
        await refreshAll();
      } catch (e) {
        btn.disabled = false;
        showToast(e.message, "err");
      }
    });
  });
}

async function loadApps() {
  try {
    const data = await api("/api/apps?lang=" + LANG);
    state.apps = data.apps || [];
    renderAppsList();
  } catch (e) {
    showToast(e.message, "err");
  }
}

/* ---------- 5. Setup, Migration & Backups ---------- */
function getSetupPayload() {
  return {
    framework: document.getElementById("sel-fw").value,
    engine: document.getElementById("sel-eng").value,
    rime_dict: document.getElementById("sel-dict").value,
    schema: document.getElementById("sel-schema").value,
    mirror: document.getElementById("inp-mirror").value.trim(),
    with_grammar: document.getElementById("chk-gram").checked,
    apply_post_fix: document.getElementById("chk-postfix").checked,
    lang: LANG,
  };
}

async function refreshSetupPlan() {
  const isRime = document.getElementById("sel-eng").value === "rime";
  const isWx = isRime && document.getElementById("sel-dict").value === "wanxiang";
  document.getElementById("wrap-dict").classList.toggle("hidden", !isRime);
  document.getElementById("wrap-schema").classList.toggle("hidden", !isRime);
  document.getElementById("wrap-gram").classList.toggle("hidden", !isWx);

  try {
    const data = await api("/api/setup/plan", "POST", getSetupPayload());
    document.getElementById("cli-cmd").textContent = data.cli_command || "";
    document.getElementById("setup-plan").textContent = data.rendered || "";
  } catch (e) {
    document.getElementById("setup-plan").textContent = e.message;
  }
}

async function pollSetupJob() {
  if (!state.activeJobId) return;
  try {
    const job = await api("/api/setup/job/" + encodeURIComponent(state.activeJobId));
    document.getElementById("job-pct").textContent = (job.progress_pct || 0) + "%";
    document.getElementById("job-bar").style.width = (job.progress_pct || 0) + "%";
    document.getElementById("job-log").textContent = (job.logs || []).join("\n");
    document.getElementById("job-steps").innerHTML = (job.steps || []).map((s) => {
      const icon = s.status === "done" ? "✓" : s.status === "failed" ? "✗" : s.status === "running" ? "…" : "○";
      return `<div class="row-sub" style="margin-top:4px;">${icon} ${esc(stripBackticks(s.description || s.label))}</div>`;
    }).join("");

    if (job.status === "done" || job.status === "failed" || job.status === "cancelled") {
      clearInterval(state.jobTimer);
      state.jobTimer = null;
      state.activeJobId = null;
      document.getElementById("btn-run-setup").disabled = false;
      document.getElementById("btn-cancel-setup").classList.add("hidden");
      if (job.status === "done") {
        document.getElementById("job-headline").textContent = LANG === "zh" ? "安装完成！注销重登即可直接打字" : "Setup complete! Log out and back in.";
        showToast(LANG === "zh" ? "输入法安装完成" : "Setup completed", "ok");
        await refreshAll();
      } else {
        document.getElementById("job-headline").textContent = job.error || (LANG === "zh" ? "安装未完成" : "Setup ended");
        showToast(job.error || "Setup failed", "err");
      }
    }
  } catch (e) {
    clearInterval(state.jobTimer);
    state.jobTimer = null;
    showToast(e.message, "err");
  }
}

async function runBundleImport(dryRun) {
  if (!state.bundleFile) {
    showToast(LANG === "zh" ? "请先拖入或选择 .tar.gz 配置包" : "Select a .tar.gz bundle first", "warn");
    return;
  }
  try {
    const b64 = await readFileBase64(state.bundleFile);
    const res = await api("/api/bundle/import", "POST", { archive_b64: b64, dry_run: dryRun });
    document.getElementById("bundle-output").textContent = (res.files || []).join("\n");
    showToast(res.message || "OK", "ok", dryRun ? "" : (res.backup_id || ""));
    if (!dryRun) await refreshAll();
  } catch (e) {
    showToast(e.message, "err");
  }
}

async function loadBackups() {
  const box = document.getElementById("backups-list");
  try {
    const data = await api("/api/backups");
    const items = data.backups || [];
    if (!items.length) {
      box.innerHTML = `<div class="list-row"><div class="row-sub">${LANG === "zh" ? "暂无备份快照，首次执行修复或调优时会自动创建。" : "No backup snapshots yet."}</div></div>`;
      return;
    }
    box.innerHTML = items.map((b) => `
      <div class="list-row">
        <div class="row-main">
          <div class="row-title"><span class="code-inline">${esc(b.backup_id)}</span></div>
          <div class="row-sub">${esc(b.created_at)} · ${esc(b.entry_count)} ${LANG === "zh" ? "个受保护文件" : "file(s)"}</div>
        </div>
        <div class="row-ctrl">
          <button class="btn btn-secondary btn-sm" type="button" data-restore="${esc(b.backup_id)}">${LANG === "zh" ? "还原此快照" : "Restore"}</button>
        </div>
      </div>
    `).join("");

    box.querySelectorAll("[data-restore]").forEach((btn) => {
      btn.addEventListener("click", async () => {
        btn.disabled = true;
        try {
          const res = await api("/api/restore", "POST", { backup_id: btn.dataset.restore });
          showToast(LANG === "zh" ? `已恢复快照 ${res.backup_id}` : `Restored ${res.backup_id}`, "ok");
          await refreshAll();
        } catch (e) {
          btn.disabled = false;
          showToast(e.message, "err");
        }
      });
    });
  } catch (e) {
    box.innerHTML = `<div class="list-row"><div class="row-sub">${esc(e.message)}</div></div>`;
  }
}

/* ---------- 6. Typing Sandbox ---------- */
function bindSandbox() {
  const inp = document.getElementById("sb-input");
  const st = document.getElementById("sb-ime-state");
  let compCount = 0;

  function updateCount() {
    const m = inp.value.match(/[\u4e00-\u9fff]/g) || [];
    document.getElementById("sb-cjk-count").textContent = `${m.length} ${LANG === "zh" ? "字" : "chars"}`;
  }
  inp.addEventListener("compositionstart", () => {
    st.textContent = LANG === "zh" ? "正在输入中文..." : "Composing...";
    st.className = "badge badge-brand";
  });
  inp.addEventListener("compositionupdate", (e) => {
    document.getElementById("sb-preedit").textContent = e.data || "-";
  });
  inp.addEventListener("compositionend", () => {
    compCount += 1;
    document.getElementById("sb-comp-count").textContent = `${compCount} ${LANG === "zh" ? "次" : "times"}`;
    document.getElementById("sb-preedit").textContent = "-";
    st.textContent = LANG === "zh" ? "✓ 已成功上屏中文" : "✓ CJK Committed";
    st.className = "badge badge-ok";
    updateCount();
  });
  inp.addEventListener("input", updateCount);
  inp.addEventListener("keydown", (e) => {
    const combo = [e.ctrlKey ? "Ctrl" : "", e.altKey ? "Alt" : "", e.metaKey ? "Super" : "", e.shiftKey ? "Shift" : "", e.key]
      .filter(Boolean)
      .join("+");
    document.getElementById("sb-last-key").textContent = combo;
  });
  document.getElementById("btn-sb-clear").addEventListener("click", () => {
    inp.value = "";
    compCount = 0;
    document.getElementById("sb-comp-count").textContent = LANG === "zh" ? "0 次" : "0 times";
    document.getElementById("sb-preedit").textContent = "-";
    st.textContent = LANG === "zh" ? "等待输入" : "Waiting";
    st.className = "badge badge-neutral";
    updateCount();
    inp.focus();
  });
}

/* ---------- 7. Advanced Live Forensics ---------- */
async function loadLiveForensics() {
  const dbusEl = document.getElementById("live-dbus");
  const appsEl = document.getElementById("live-apps");
  dbusEl.innerHTML = `<div class="list-row"><div class="row-sub">${LANG === "zh" ? "正在实时扫描会话 D-Bus 与进程..." : "Scanning live D-Bus & processes..."}</div></div>`;
  appsEl.innerHTML = "";

  try {
    const data = await api("/api/live?lang=" + LANG);
    const owners = data.dbus_owners || [];
    const alerts = (data.dbus_alerts || []).concat(data.systemd_drift || []);
    let html = owners.map((o) => `
      <div class="list-row">
        <div class="row-main">
          <div class="row-title"><span class="code-inline">${esc(o.bus_name)}</span></div>
          <div class="row-sub">${o.owned ? `PID ${esc(o.pid)} (${esc(o.comm || "running")})` : (LANG === "zh" ? "当前无进程持有" : "Unowned")}</div>
        </div>
        <div class="row-ctrl">
          <span class="badge ${o.owned ? "badge-ok" : "badge-neutral"}">${o.owned ? "ACTIVE" : "IDLE"}</span>
        </div>
      </div>
    `).join("");
    if (alerts.length) {
      html += alerts.map((a) => `<div class="list-row"><div class="row-title"><span class="badge badge-warn">ALERT</span> ${esc(stripBackticks(a))}</div></div>`).join("");
    }
    dbusEl.innerHTML = html || `<div class="list-row"><div class="row-sub">-</div></div>`;

    const apps = data.running_apps || [];
    if (!apps.length) {
      appsEl.innerHTML = `<div class="list-row"><div class="row-sub">${LANG === "zh" ? "当前未检测到正在运行的受关注 GUI 应用进程。" : "No tracked GUI app processes currently running."}</div></div>`;
    } else {
      appsEl.innerHTML = apps.map((a) => {
        const ok = a.status === "OK";
        const envStr = Object.entries(a.env || {}).map(([k, v]) => `${k}=${v}`).join("  ");
        return `
          <div class="list-row">
            <div class="row-main">
              <div class="row-title">
                <span>${esc(a.display_name)}</span>
                <span class="badge badge-neutral">PID ${esc(a.pid)}</span>
                <span class="badge ${a.sandbox === "snap-strict" ? "badge-warn" : "badge-neutral"}">${esc(a.sandbox)}</span>
              </div>
              <div class="row-sub">${ok ? (envStr || (LANG === "zh" ? "运行环境正常" : "Environment OK")) : esc(stripBackticks((a.issues || []).join("；")))}</div>
            </div>
            <div class="row-ctrl">
              <span class="badge ${ok ? "badge-ok" : "badge-warn"}">${ok ? "OK" : esc(a.status)}</span>
            </div>
          </div>
        `;
      }).join("");
    }
  } catch (e) {
    dbusEl.innerHTML = `<div class="list-row"><div class="row-sub">${esc(e.message)}</div></div>`;
  }
}

/* ---------- Data Loaders ---------- */
async function loadStatus() {
  try {
    const st = await api("/api/status");
    state.status = st;
    state.activeThemeName = st.fcitx5_theme || "";
    const matchTheme = state.themes.find((t) => t.fcitx5_theme_name === state.activeThemeName);
    if (matchTheme) state.selectedThemeId = matchTheme.theme_id;
    updateDesktopEntryBtn(st.desktop_entry_installed);

    // Update dict status header
    const rime = st.rime || {};
    document.getElementById("dict-rime-title").textContent = rime.exists
      ? (LANG === "zh" ? `当前 Rime 词库：${rime.family || "rime"} (${rime.schema || "-"})` : `Active Rime: ${rime.family || "rime"}`)
      : (LANG === "zh" ? "未检测到 Rime 词库目录" : "No Rime directory detected");
    document.getElementById("dict-rime-sub").textContent = rime.exists
      ? (LANG === "zh"
          ? `${rime.compiled ? "已预编译" : "待部署"} · ${rime.imported_dicts || 0} 个导入词库 · ${rime.custom_phrases || 0} 条快捷短语`
          : `${rime.compiled ? "Compiled" : "Needs deploy"} · ${rime.imported_dicts || 0} custom dicts · ${rime.custom_phrases || 0} phrases`)
      : (LANG === "zh" ? "你仍可使用 Fcitx5 内置拼音模式导入搜狗/百度/QQ 词库" : "You can still import into Fcitx5 built-in Pinyin.");

    renderOverview();
    renderThemeGallery();
  } catch (_) {}
}

async function loadDoctor() {
  const data = await api("/api/doctor?lang=" + LANG);
  state.doctor = data;
  updateDesktopEntryBtn(data.desktop_entry_installed);
  renderOverview();
}

async function loadThemes() {
  const data = await api("/api/themes");
  state.themes = data.themes || [];
  renderThemeGallery();
}

async function refreshAll() {
  await Promise.all([loadDoctor(), loadStatus(), loadApps()]);
}

/* ---------- Boot ---------- */
function boot() {
  initColorMode();

  // Sidebar navigation
  document.querySelectorAll(".nav-item").forEach((btn) => {
    btn.addEventListener("click", () => setView(btn.dataset.view));
  });
  document.getElementById("btn-menu").addEventListener("click", () => {
    document.getElementById("sidebar").classList.toggle("open");
    document.getElementById("scrim").classList.toggle("open");
  });
  document.getElementById("scrim").addEventListener("click", closeMobileSidebar);

  // Language toggle
  const langBtn = document.getElementById("btn-lang");
  langBtn.textContent = LANG === "zh" ? "EN" : "中文";
  applyI18n();
  langBtn.addEventListener("click", async () => {
    LANG = LANG === "zh" ? "en" : "zh";
    langBtn.textContent = LANG === "zh" ? "EN" : "中文";
    applyI18n();
    setView(state.view);
    await refreshAll();
  });

  // Desktop menu shortcut toggle
  document.getElementById("btn-desktop-entry").addEventListener("click", async () => {
    try {
      const res = await api("/api/desktop-entry", "POST", { action: state.desktopInstalled ? "remove" : "install" });
      updateDesktopEntryBtn(res.installed);
      showToast(
        res.installed
          ? (LANG === "zh" ? "已添加到桌面应用菜单" : "Added to desktop app menu")
          : (LANG === "zh" ? "已从应用菜单移除" : "Removed from desktop app menu"),
        "ok"
      );
    } catch (e) {
      showToast(e.message, "err");
    }
  });

  // Overview buttons
  document.getElementById("btn-rescan").addEventListener("click", async () => {
    await refreshAll();
    showToast(LANG === "zh" ? "体检结果已刷新" : "Diagnostics refreshed", "ok");
  });
  document.getElementById("btn-healthy-sandbox").addEventListener("click", () => setView("sandbox"));
  document.getElementById("btn-healthy-themes").addEventListener("click", () => setView("appearance"));

  // Appearance
  bindAppearanceControls();

  // Dictionaries & Phrases
  wireDropzone("dict-dropzone", "dict-file", (file) => {
    state.dictFile = file;
    document.getElementById("dict-drop-title").textContent = file.name;
    document.getElementById("dict-drop-sub").textContent = `${(file.size / 1024).toFixed(1)} KB · ${LANG === "zh" ? "正在自动解析预览..." : "Parsing preview..."}`;
    runDictImport(true);
  });
  document.getElementById("btn-dict-preview").addEventListener("click", () => runDictImport(true));
  document.getElementById("btn-dict-apply").addEventListener("click", () => runDictImport(false));
  document.getElementById("btn-dict-update").addEventListener("click", async (e) => {
    const btn = e.currentTarget;
    btn.disabled = true;
    try {
      const res = await api("/api/dict/update", "POST", { mirror: "auto" });
      showToast(res.message || (LANG === "zh" ? "词库已更新" : "Dictionary updated"), "ok");
      await loadStatus();
    } catch (err) {
      showToast(err.message, "err");
    } finally {
      btn.disabled = false;
    }
  });
  document.getElementById("btn-dict-sync").addEventListener("click", async () => {
    try {
      const res = await api("/api/dict/sync", "POST", {});
      showToast(res.message || (LANG === "zh" ? "已同步 Rime 个人词频" : "Synced Rime user frequencies"), "ok");
    } catch (err) {
      showToast(err.message, "err");
    }
  });
  document.getElementById("btn-dict-export").addEventListener("click", async () => {
    try {
      const res = await api("/api/dict/export", "POST", { source: "all", format: "text" });
      const blob = new Blob([res.content || ""], { type: "text/plain;charset=utf-8" });
      const a = document.createElement("a");
      a.href = URL.createObjectURL(blob);
      a.download = res.filename || "imedoc-my-words.txt";
      a.click();
      setTimeout(() => URL.revokeObjectURL(a.href), 2000);
      showToast(LANG === "zh" ? `已导出 ${res.entry_count || 0} 条个人词条` : `Exported ${res.entry_count || 0} entries`, "ok");
    } catch (err) {
      showToast(err.message, "err");
    }
  });
  document.getElementById("btn-ph-add").addEventListener("click", async () => {
    const code = document.getElementById("ph-code").value.trim();
    const text = document.getElementById("ph-text").value.trim();
    const weight = Number(document.getElementById("ph-weight").value) || 100;
    if (!code || !text) {
      showToast(LANG === "zh" ? "请填写简码和展开内容" : "Enter both code and text", "warn");
      return;
    }
    try {
      const res = await api("/api/phrases/add", "POST", { code, text, weight });
      document.getElementById("ph-code").value = "";
      document.getElementById("ph-text").value = "";
      showToast(LANG === "zh" ? `已添加短语 ${code} → ${text}` : `Added ${code} → ${text}`, "ok", res.backup_id || "");
      await loadPhrases();
      await loadStatus();
    } catch (e) {
      showToast(e.message, "err");
    }
  });

  // Apps filter & actions
  document.querySelectorAll("#apps-filter button").forEach((btn) => {
    btn.addEventListener("click", () => {
      document.querySelectorAll("#apps-filter button").forEach((b) => b.classList.remove("active"));
      btn.classList.add("active");
      state.appsFilter = btn.dataset.filter;
      renderAppsList();
    });
  });
  document.getElementById("btn-apps-refresh").addEventListener("click", loadApps);
  document.getElementById("btn-apps-fix-all").addEventListener("click", runFixAll);

  // Setup preset cards
  const PRESET_MAP = {
    "rime-ice": { fw: "fcitx5", eng: "rime", dict: "rime-ice", schema: "full" },
    "wanxiang": { fw: "fcitx5", eng: "rime", dict: "wanxiang", schema: "flypy" },
    "pinyin": { fw: "fcitx5", eng: "pinyin", dict: "rime-ice", schema: "full" },
  };
  document.querySelectorAll("#setup-presets .preset-card").forEach((card) => {
    card.addEventListener("click", () => {
      document.querySelectorAll("#setup-presets .preset-card").forEach((c) => c.classList.remove("active"));
      card.classList.add("active");
      const p = PRESET_MAP[card.dataset.preset];
      if (!p) return;
      document.getElementById("sel-fw").value = p.fw;
      document.getElementById("sel-eng").value = p.eng;
      document.getElementById("sel-dict").value = p.dict;
      document.getElementById("sel-schema").value = p.schema;
      refreshSetupPlan();
    });
  });
  ["sel-fw", "sel-eng", "sel-dict", "sel-schema", "inp-mirror", "chk-gram"].forEach((id) => {
    document.getElementById(id).addEventListener("change", refreshSetupPlan);
  });
  document.getElementById("btn-probe-mirror").addEventListener("click", async () => {
    try {
      const res = await api("/api/mirror/probe", "POST", {});
      document.getElementById("inp-mirror").value = res.best_mirror || "";
      showToast(res.best_mirror ? `优选镜像：${res.best_mirror}` : "GitHub 直连最快", "ok");
      refreshSetupPlan();
    } catch (e) {
      showToast(e.message, "err");
    }
  });
  document.getElementById("btn-copy-cmd").addEventListener("click", async () => {
    try {
      await navigator.clipboard.writeText(document.getElementById("cli-cmd").textContent);
      showToast(LANG === "zh" ? "命令已复制到剪贴板" : "Command copied", "ok");
    } catch (_) {}
  });
  document.getElementById("btn-run-setup").addEventListener("click", async () => {
    const btn = document.getElementById("btn-run-setup");
    btn.disabled = true;
    document.getElementById("job-box").classList.remove("hidden");
    document.getElementById("btn-cancel-setup").classList.remove("hidden");
    try {
      const res = await api("/api/setup/start", "POST", getSetupPayload());
      state.activeJobId = res.job_id;
      await pollSetupJob();
      state.jobTimer = setInterval(pollSetupJob, 1000);
    } catch (e) {
      btn.disabled = false;
      document.getElementById("btn-cancel-setup").classList.add("hidden");
      showToast(e.message, "err");
    }
  });
  document.getElementById("btn-cancel-setup").addEventListener("click", async () => {
    if (!state.activeJobId) return;
    await api("/api/setup/cancel/" + encodeURIComponent(state.activeJobId), "POST", {});
    showToast(LANG === "zh" ? "正在取消安装..." : "Cancelling setup...", "warn");
  });

  // Bundle export/import
  document.getElementById("btn-bundle-export").addEventListener("click", async () => {
    const syncRime = Boolean(document.getElementById("bundle-sync-rime").checked);
    try {
      const res = await api("/api/bundle/export", "POST", { sync_rime: syncRime });
      const bin = atob(res.archive_b64);
      const arr = new Uint8Array(bin.length);
      for (let i = 0; i < bin.length; i++) arr[i] = bin.charCodeAt(i);
      const blob = new Blob([arr], { type: "application/gzip" });
      const a = document.createElement("a");
      a.href = URL.createObjectURL(blob);
      a.download = res.filename || "imedoc-bundle.tar.gz";
      a.click();
      setTimeout(() => URL.revokeObjectURL(a.href), 2000);
      document.getElementById("bundle-output").textContent = (res.files || []).join("\n");
      showToast(res.message || "Exported bundle", "ok");
    } catch (e) {
      showToast(e.message, "err");
    }
  });
  wireDropzone("bundle-dropzone", "bundle-file", (file) => {
    state.bundleFile = file;
    document.getElementById("bundle-drop-title").textContent = file.name;
    runBundleImport(true);
  });
  document.getElementById("btn-bundle-inspect").addEventListener("click", () => runBundleImport(true));
  document.getElementById("btn-bundle-import").addEventListener("click", () => runBundleImport(false));
  document.getElementById("btn-bk-refresh").addEventListener("click", loadBackups);

  // Sandbox & Advanced
  bindSandbox();
  document.getElementById("btn-live-scan").addEventListener("click", loadLiveForensics);
  document.getElementById("btn-fix-preview").addEventListener("click", async () => {
    try {
      const res = await api("/api/fix/preview", "POST", { lang: LANG });
      document.getElementById("fix-diff").textContent = res.diff || (LANG === "zh" ? "当前无待修改文件。" : "No pending file changes.");
    } catch (e) {
      showToast(e.message, "err");
    }
  });

  // Initial load
  setView("overview");
  Promise.all([loadThemes(), refreshAll()]).catch((e) => showToast(e.message, "err"));
}

boot();
