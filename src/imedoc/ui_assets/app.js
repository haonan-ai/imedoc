/* imedoc UI v2.1 application controller (Zero external dependencies, Strict CSP) */

const state = {
  view: "overview",
  doctor: null,
  status: null,
  apps: [],
  appsFilter: "all",
  themes: [],
  hoverThemeId: "",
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
    btn_quit_ui: "退出面板",
    local_only: "纯本地 · 零联网",
    btn_rescan: "重新体检",
    st_sys: "桌面系统",
    st_fw: "输入法框架",
    st_dict: "词库与皮肤",
    st_apps: "已适配应用",
    autofix_desc: "修改前会自动创建快照，任何改动均可随时撤销",
    manual_desc: "涉及系统扩展或可选优化，按需查看即可",
    healthy_title: "输入法状态非常健康",
    healthy_sub: "未发现阻塞中文打字的冲突或缺失配置，可以直接试打字或换一套喜欢的皮肤。",
    btn_open_sandbox: "打开打字测试",
    btn_pick_theme: "挑选候选框皮肤",
    sec_theme_stage: "候选框皮肤与实时预览",
    sec_theme_desc: "点选下方任意皮肤卡片即可立即生效，不满意可随时点右下角「撤销」还原",
    layout_h: "横排候选框",
    layout_v: "竖排候选框",
    font_size_lbl: "字号",
    btn_apply_layout_font: "应用排布与字号",
    sec_habits: "日常打字习惯",
    sec_habits_desc: "每项修改都会自动保存并同步本机当前状态，随时可点右下角撤销",
    hab_schema_t: "拼音 / 双拼方案",
    hab_schema_d: "自动适配雾凇、万象或 Fcitx5 内置拼音",
    opt_choose: "选择切换...",
    opt_mode: "选择模式...",
    opt_full: "全拼",
    opt_flypy: "小鹤双拼",
    opt_zrm: "自然码双拼",
    opt_mspy: "微软双拼",
    opt_sogou: "搜狗双拼",
    opt_abc: "智能 ABC 双拼",
    opt_jiajia: "拼音加加",
    opt_ziguang: "紫光双拼",
    opt_gbpy: "国标双拼",
    opt_wxsp: "万象双拼",
    opt_wb86: "白霜五笔86",
    opt_moqi: "白霜墨奇音形",
    hab_hotkey_t: "中英切换快捷键",
    hab_hotkey_d: "避免 Ctrl+Space 与 VS Code / IDE 代码补全冲突",
    hab_page_t: "每页候选词数量",
    hab_page_d: "推荐 5 到 7 个，兼顾扫视速度与重码率",
    hab_shift_t: "左 Shift 切换中英文习惯",
    hab_shift_d: "Windows 搜狗用户推荐「字母上屏并切英文」",
    opt_sh_commit: "字母上屏并切英文（搜狗习惯）",
    opt_sh_inline: "临时行内英文输入",
    opt_sh_clear: "清空拼音并切英文",
    opt_sh_noop: "禁用左 Shift 防误触",
    hab_cursor_t: "左右方向键移动拼音光标（Rime）",
    hab_cursor_d: "打错中间字母（如 weishenm）时按 ←/→ 逐字移动删除，修复 Ubuntu 24.04 旧版引擎整音节跳转",
    nav_char: "按字母逐字（推荐）",
    nav_syl: "按音节跳转",
    hab_preedit_t: "内嵌预编辑模式（防光标闪烁）",
    hab_preedit_d: "关闭内嵌预编辑可缓解 VS Code、Cursor、终端和浏览器内打字的光标跳动",
    opt_pre_none: "关闭内嵌预编辑（推荐）",
    opt_pre_comp: "显示拼音编码",
    opt_pre_prev: "显示预选上屏词",
    hab_punc_t: "数字后自动使用半角标点",
    hab_punc_d: "输入 3.14 或 10:30 时自动输出英文点号与冒号，不再变成 3。14",
    hab_hidpi_t: "高分屏按显示器独立缩放",
    hab_hidpi_d: "外接 4K 与 1080P 双屏混用时防止候选框忽大忽小",
    hab_cloud_t: "云拼音（仅 Fcitx5 内置拼音）",
    hab_cloud_d: "默认建议关闭，保持 100% 本地离线隐私",
    cloud_off: "关闭（离线）",
    cloud_baidu: "百度",
    hab_fuzzy_t: "模糊音",
    hab_fuzzy_d: "点击下方音组开关后，点右侧保存即可启用",
    btn_save_fuzzy: "保存模糊音",
    btn_dict_update: "更新上游词库",
    btn_dict_sync: "同步个人词频",
    btn_dict_export: "导出个人词库",
    sec_dict_imp: "导入第三方词库",
    sec_dict_imp_d: "全程 100% 本地离线解析，支持搜狗、百度、QQ 细胞词库与纯文本词表",
    btn_clear_file: "清除已选文件",
    dict_drop_t: "把 .scel / .bdict / .qpyd / .txt 拖到这里，或点击选择文件",
    dict_drop_d: "支持 Windows 导出的搜狗、百度、QQ 拼音二进制细胞词库",
    opt_mode_rime: "导入为 Rime 词库（推荐 · 支持双拼）",
    opt_mode_py: "导入为 Fcitx5 内置拼音词库（免 Rime）",
    opt_mode_ph: "导入为 Rime 固顶短语",
    btn_dict_apply: "一键导入",
    dict_paste_sum: "或直接粘贴文本词条",
    btn_dict_preview: "预览解析结果",
    sec_dict_list: "已导入的个人词库",
    sec_phrases: "快捷短语",
    sec_phrases_d: "输入简码直接上屏常用邮箱、地址或口令（例如输入 yx 展开邮箱）",
    btn_ph_add: "添加短语",
    flt_all: "全部",
    flt_need: "待修复",
    btn_apps_fix_all: "全部一键修复",
    btn_refresh: "刷新",
    sec_setup: "一键图形化安装中文输入法",
    sec_setup_d: "选好喜欢的组合直接点击安装，全程自动处理国内镜像容错与预编译，只需输入 1 次系统密码",
    pre_ice_t: "雾凇拼音",
    pre_ice_b: "推荐新手",
    pre_ice_d: "Fcitx5 + Rime + 雾凇全拼，词库均衡、开源口碑最佳、开机即用。",
    pre_wx_t: "万象双拼",
    pre_wx_b: "长句增强",
    pre_wx_d: "Fcitx5 + Rime + 万象拼音（小鹤双拼），支持语法模型大幅提升整句准确率。",
    pre_py_t: "轻量内置拼音",
    pre_py_b: "最简轻量",
    pre_py_d: "纯 Fcitx5 内置中文拼音，无需 Rime 编译，适合老电脑或极简需求。",
    chk_postfix: "安装完成后自动修复 42 款桌面应用兼容（含严格 Snap）",
    btn_run_setup: "一键开始安装",
    btn_cancel: "取消",
    setup_adv_sum: "自定义高级组合、国内镜像测速与终端命令",
    adv_fw: "输入法框架",
    adv_eng: "输入引擎",
    adv_eng_py: "内置拼音 (Pinyin)",
    adv_dict: "Rime 词库家族",
    adv_d_ice: "雾凇拼音 (rime-ice)",
    adv_d_wx: "万象拼音 (wanxiang)",
    adv_d_fr: "白霜拼音 (rime-frost)",
    adv_schema: "默认方案",
    btn_probe_mirror: "测速国内镜像",
    chk_gram: "附带万象长句语法模型",
    btn_copy: "复制",
    sec_bundle: "跨机配置迁移（换电脑 / 重装系统）",
    sec_bundle_d: "打包个人设置、Rime 个人打字词频、皮肤、自定义词库与应用适配，全程 SHA-256 校验",
    bun_exp_t: "导出本机配置包",
    bun_exp_d: "生成单个轻量压缩包，不夹带大体积上游词库",
    bun_sync_rime: "导出前无锁同步 Rime 个人打字词频",
    btn_bun_exp: "下载配置包 (.tar.gz)",
    bun_imp_t: "导入并恢复配置包",
    bun_imp_d: "自动校验防篡改并在写入前为本机创建快照",
    bun_drop_t: "拖入 .tar.gz 配置包或点击选择",
    btn_bun_insp: "校验内容",
    btn_bun_imp: "一键导入恢复",
    sec_backups: "历史快照回滚",
    sec_backups_d: "每次修改都会自动留存逐字节备份，任何时候都能一键回到修改前",
    sb_title: "即时中文打字测试",
    sb_desc: "点击下方输入框按切换键敲一段中文，立刻确认候选框是否紧跟光标、上屏是否顺滑",
    sb_wait: "等待输入",
    btn_clear: "清空",
    sb_k1: "中文组合事件",
    sb_k2: "当前预编辑串",
    sb_k3: "已输入中文字数",
    sb_k4: "最近按键",
    sb_glyph_t: "简体字形 & 彩色 Emoji 肉眼核验",
    sb_glyph_d: "确认「直 / 骨 / 复 / 关 / 门」显示为标准简体中文而非日文字形，且 Emoji 为彩色而非黑白线框",
    adv_live_t: "实时进程与 D-Bus 门户取证",
    adv_live_d: "直查输入法门户持有者、会话环境漂移以及正在运行的 GUI 应用环境（仅白名单 IME 变量，零隐私泄露）",
    btn_live_scan: "立即扫描",
    btn_export_html: "导出 HTML 体检报告",
    adv_diff_t: "预览用户态修复 Diff",
    adv_diff_d: "开发者模式：在写入任何文件前逐行检查即将生成的配置变更",
    btn_fix_preview: "生成 Diff 预览",
    ph_dict_name: "词库名称（可选，如 work_terms）",
    ph_dict_text: "示例：\n'shu'ru'fa 输入法\n雾凇拼音\twu song pin yin\t100",
    ph_code: "简码（如 yx）",
    ph_text: "展开内容（如 name@example.com）",
    ph_mirror: "auto 自动优选镜像，或留空直连",
    ph_sb: "点这里开始敲中文，例如：今天在 Linux 桌面打中文非常顺滑...",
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
    btn_quit_ui: "Quit Panel",
    local_only: "Local only · Offline",
    btn_rescan: "Rescan",
    st_sys: "Desktop",
    st_fw: "IME Stack",
    st_dict: "Dict & Theme",
    st_apps: "Patched Apps",
    autofix_desc: "Automatic SHA-256 backup is created before changes with instant Undo",
    manual_desc: "System extensions or optional improvements",
    healthy_title: "Your IME setup is healthy",
    healthy_sub: "No blocking conflicts found. Try typing in the sandbox or pick a theme.",
    btn_open_sandbox: "Open Typing Test",
    btn_pick_theme: "Browse Themes",
    sec_theme_stage: "Fcitx5 Themes & Live Preview",
    sec_theme_desc: "Click any theme card below to apply immediately, with one-click Undo",
    layout_h: "Horizontal",
    layout_v: "Vertical",
    font_size_lbl: "Font",
    btn_apply_layout_font: "Apply Layout & Size",
    sec_habits: "Daily Typing Habits",
    sec_habits_desc: "Controls stay synced with your real config and save immediately with Undo",
    hab_schema_t: "Pinyin / Shuangpin Schema",
    hab_schema_d: "Works across Rime-Ice, Wanxiang, and Fcitx5 built-in Pinyin",
    opt_choose: "Choose...",
    opt_mode: "Choose mode...",
    opt_full: "Full Pinyin",
    opt_flypy: "Xiaohe (Flypy)",
    opt_zrm: "Ziranma",
    opt_mspy: "Microsoft Shuangpin",
    opt_sogou: "Sogou Shuangpin",
    opt_abc: "Smart ABC",
    opt_jiajia: "Pinyin Jiajia",
    opt_ziguang: "Ziguang",
    opt_gbpy: "Guobiao",
    opt_wxsp: "Wanxiang Shuangpin",
    opt_wb86: "Wubi 86 (Frost)",
    opt_moqi: "Moqi (Frost)",
    hab_hotkey_t: "Input Switch Hotkey",
    hab_hotkey_d: "Avoid Ctrl+Space colliding with VS Code / IDE autocomplete",
    hab_page_t: "Candidates per Page",
    hab_page_d: "5–7 candidates recommended for quick scanning",
    hab_shift_t: "Left Shift Toggle Behavior (Rime)",
    hab_shift_d: "Commit raw letters and switch to English matches Windows Sogou",
    opt_sh_commit: "Commit code & switch (Sogou style)",
    opt_sh_inline: "Inline ASCII mode",
    opt_sh_clear: "Clear code & switch",
    opt_sh_noop: "Disable Left Shift",
    hab_cursor_t: "Left/Right Cursor Navigation (Rime)",
    hab_cursor_d: "Move 1 character at a time inside pinyin typos (fixes librime < 1.16 whole-syllable jump)",
    nav_char: "By Character (Recommended)",
    nav_syl: "By Syllable",
    hab_preedit_t: "Inline Preedit Mode (Anti-Flicker)",
    hab_preedit_d: "Disabling inline preedit stops cursor jitter in Electron, IDEs, and terminals",
    opt_pre_none: "Do not show inline preedit (Recommended)",
    opt_pre_comp: "Show composing pinyin",
    opt_pre_prev: "Show commit preview",
    hab_punc_t: "Smart Half-Width Punctuation",
    hab_punc_d: "Output 3.14 and 10:30 automatically instead of full-width Chinese marks",
    hab_hidpi_t: "Per-Monitor HiDPI Scaling",
    hab_hidpi_d: "Prevents oversized or tiny candidate popups on mixed 4K + 1080p monitors",
    hab_cloud_t: "Cloud Pinyin (Fcitx5 Pinyin only)",
    hab_cloud_d: "Keep off by default for 100% offline privacy",
    cloud_off: "Off (Offline)",
    cloud_baidu: "Baidu",
    hab_fuzzy_t: "Fuzzy Pinyin",
    hab_fuzzy_d: "Toggle pairs below, then click Save",
    btn_save_fuzzy: "Save Fuzzy Rules",
    btn_dict_update: "Update Upstream Dict",
    btn_dict_sync: "Sync User Freq",
    btn_dict_export: "Export My Dict",
    sec_dict_imp: "Import Third-Party Dictionary",
    sec_dict_imp_d: "100% local binary parsing for Sogou .scel, Baidu .bdict, QQ .qpyd, and text lists",
    btn_clear_file: "Clear file",
    dict_drop_t: "Drop .scel / .bdict / .qpyd / .txt here, or click to browse",
    dict_drop_d: "Supports Windows Sogou, Baidu, and QQ Pinyin binary dictionaries",
    opt_mode_rime: "Import to Rime Dictionary (Recommended)",
    opt_mode_py: "Import to Fcitx5 Built-in Pinyin (.dict)",
    opt_mode_ph: "Import to Rime Custom Phrases",
    btn_dict_apply: "Import Now",
    dict_paste_sum: "Or paste plain-text word entries",
    btn_dict_preview: "Preview Parsed Entries",
    sec_dict_list: "Imported Custom Dictionaries",
    sec_phrases: "Quick Phrases",
    sec_phrases_d: "Type a short code to expand emails, addresses, or snippets",
    btn_ph_add: "Add Phrase",
    flt_all: "All",
    flt_need: "Needs Fix",
    btn_apps_fix_all: "Fix All Apps",
    btn_refresh: "Refresh",
    sec_setup: "One-Click Graphical IME Setup",
    sec_setup_d: "Pick a stack and install with automatic mirror fallback and a single password prompt",
    pre_ice_t: "Rime-Ice",
    pre_ice_b: "Recommended",
    pre_ice_d: "Fcitx5 + Rime + Rime-Ice Full Pinyin. Balanced vocabulary and rock-solid defaults.",
    pre_wx_t: "Wanxiang Shuangpin",
    pre_wx_b: "Grammar AI",
    pre_wx_d: "Fcitx5 + Rime + Wanxiang (Flypy) with optional long-sentence grammar model.",
    pre_py_t: "Fcitx5 Built-in Pinyin",
    pre_py_b: "Lightweight",
    pre_py_d: "Pure Fcitx5 Pinyin without Rime deployment overhead.",
    chk_postfix: "Auto-patch 42 desktop apps (including strict Snaps) after setup",
    btn_run_setup: "Start Graphical Setup",
    btn_cancel: "Cancel",
    setup_adv_sum: "Custom stack, mirror speed probe & CLI command",
    adv_fw: "Framework",
    adv_eng: "Engine",
    adv_eng_py: "Built-in Pinyin",
    adv_dict: "Rime Dictionary Family",
    adv_d_ice: "Rime-Ice",
    adv_d_wx: "Wanxiang",
    adv_d_fr: "Rime-Frost",
    adv_schema: "Default Schema",
    btn_probe_mirror: "Probe Mirrors",
    chk_gram: "Include Wanxiang grammar model",
    btn_copy: "Copy",
    sec_bundle: "Cross-Machine Migration",
    sec_bundle_d: "Export personal configs, Rime user frequencies, themes, dicts & app fixes with SHA-256 verification",
    bun_exp_t: "Export Config Bundle",
    bun_exp_d: "Compact .tar.gz archive excluding large upstream repos",
    bun_sync_rime: "Lock-safe sync Rime learned word frequencies first",
    btn_bun_exp: "Download Bundle (.tar.gz)",
    bun_imp_t: "Import & Restore Bundle",
    bun_imp_d: "Verifies SHA-256 integrity and snapshots existing configs before writing",
    bun_drop_t: "Drop .tar.gz bundle or click to browse",
    btn_bun_insp: "Verify Archive",
    btn_bun_imp: "Restore Bundle",
    sec_backups: "Rollback Snapshots",
    sec_backups_d: "Byte-exact backups created automatically before every change",
    sb_title: "Live CJK Typing Test",
    sb_desc: "Click below, toggle your IME, and verify smooth composition and cursor tracking",
    sb_wait: "Waiting",
    btn_clear: "Clear",
    sb_k1: "Compositions",
    sb_k2: "Live Preedit",
    sb_k3: "CJK Characters",
    sb_k4: "Last Key",
    sb_glyph_t: "Simplified Chinese Glyph & Color Emoji Check",
    sb_glyph_d: "Verify zh-CN glyphs (not Japanese variants) and full-color emoji rendering",
    adv_live_t: "Live Process & D-Bus Portal Forensics",
    adv_live_d: "Inspect session D-Bus owners, systemd env drift, and running GUI app IME variables",
    btn_live_scan: "Scan Now",
    btn_export_html: "Export Offline HTML Report",
    adv_diff_t: "Preview User-Space Fix Diff",
    adv_diff_d: "Developer mode: inspect exact pending config changes before writing",
    btn_fix_preview: "Generate Diff Preview",
    ph_dict_name: "Dictionary name (optional, e.g. work_terms)",
    ph_dict_text: "Example:\n'shu'ru'fa 输入法\n雾凇拼音\twu song pin yin\t100",
    ph_code: "Code (e.g. yx)",
    ph_text: "Expanded text (e.g. name@example.com)",
    ph_mirror: "auto for fastest mirror, or blank for direct",
    ph_sb: "Click here and type Chinese to verify live IME composition...",
  },
};

function applyI18n() {
  const dict = I18N[LANG] || I18N.zh;
  document.documentElement.lang = LANG;
  document.querySelectorAll("[data-i18n]").forEach((el) => {
    const key = el.getAttribute("data-i18n");
    if (key && dict[key]) el.textContent = dict[key];
  });
  document.querySelectorAll("[data-i18n-ph]").forEach((el) => {
    const key = el.getAttribute("data-i18n-ph");
    if (key && dict[key]) el.setAttribute("placeholder", dict[key]);
  });
  updateDesktopEntryBtn(state.desktopInstalled);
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

  // Overview sidebar badge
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
      : `Detected ${snap.os_name || "Linux"}. Start one-click graphical setup to install Fcitx5 + Rime.`;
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
    hBtn.onclick = () => runFixCategory("");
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

  // Render auto-fixable / optional tune group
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
        } else if (act === "goto_apps") {
          setView("apps");
        } else {
          await runFixCategory(btn.dataset.fixCategory || "");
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
    } else if (f.code === "IME013") {
      actionBtn = `
        <div class="flex-row" style="gap:6px;">
          <button class="btn btn-ghost btn-sm" type="button" data-quick-action="goto_apps">${LANG === "zh" ? "逐个查看" : "Inspect"}</button>
          <button class="btn btn-secondary btn-sm" type="button" data-quick-action="fix_cat" data-fix-category="app">${LANG === "zh" ? "立即修复" : "Fix"}</button>
        </div>
      `;
    } else {
      actionBtn = `<button class="btn btn-secondary btn-sm" type="button" data-quick-action="fix_cat" data-fix-category="${esc(f.fix_category || "")}">${LANG === "zh" ? "立即修复" : "Fix"}</button>`;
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

async function runFixCategory(category = "") {
  try {
    const payload = { lang: LANG };
    if (category) payload.category = category;
    const res = await api("/api/fix/apply", "POST", payload);
    if (res.written_count > 0 || res.backup_id) {
      showToast(
        LANG === "zh" ? `已完成 ${res.written_count || 1} 项自动修复` : `Applied ${res.written_count || 1} fix(es)`,
        "ok",
        res.backup_id || ""
      );
    } else {
      showToast(LANG === "zh" ? "该项已就绪，无需重复修复" : "Already up to date", "ok");
    }
    await refreshAll();
  } catch (e) {
    showToast((LANG === "zh" ? "修复失败：" : "Fix failed: ") + e.message, "err");
  }
}

/* ---------- 2. Appearance & Instant-Apply Habits (Synced to Disk!) ---------- */
function syncAppearanceControls(settings) {
  if (!settings) return;
  state.previewLayout = settings.layout === "vertical" ? "vertical" : "horizontal";
  state.previewFontSize = Number(settings.font_size) || 13;

  document.querySelectorAll("#seg-layout button").forEach((b) => {
    b.classList.toggle("active", b.dataset.val === state.previewLayout);
  });
  const rf = document.getElementById("range-font");
  rf.value = String(state.previewFontSize);
  document.getElementById("font-val").textContent = String(state.previewFontSize);

  const setSelectVal = (id, val) => {
    const el = document.getElementById(id);
    if (!el) return;
    const hasOpt = [...el.options].some((o) => o.value === String(val || ""));
    el.value = hasOpt ? String(val || "") : "";
  };
  setSelectVal("hab-schema", settings.schema || "");
  setSelectVal("hab-shift", settings.shift_behavior || "");
  setSelectVal("hab-preedit", settings.preedit_mode || "");

  document.querySelectorAll("#seg-hotkey button").forEach((b) => {
    b.classList.toggle("active", Boolean(settings.hotkey) && b.dataset.val === settings.hotkey);
  });
  document.querySelectorAll("#seg-pagesize button").forEach((b) => {
    b.classList.toggle("active", settings.page_size != null && b.dataset.val === String(settings.page_size));
  });
  document.querySelectorAll("#seg-cloud button").forEach((b) => {
    b.classList.toggle("active", b.dataset.val === (settings.cloud_pinyin || "off"));
  });
  document.querySelectorAll("#seg-cursor-nav button").forEach((b) => {
    b.classList.toggle("active", Boolean(settings.cursor_nav) && b.dataset.val === settings.cursor_nav);
  });

  document.getElementById("hab-smart-punc").checked = Boolean(settings.smart_punctuation);
  document.getElementById("hab-hidpi").checked = Boolean(settings.hidpi);

  const fuzzySet = new Set(settings.fuzzy || []);
  document.querySelectorAll("#fuzzy-chips .chip-btn").forEach((c) => {
    c.classList.toggle("active", fuzzySet.has(c.dataset.fuzzy));
  });

  renderStagePreview();
}

function getActiveThemeObj() {
  if (state.hoverThemeId) {
    const h = state.themes.find((t) => t.theme_id === state.hoverThemeId);
    if (h) return h;
  }
  const active = state.themes.find((t) => t.fcitx5_theme_name === state.activeThemeName);
  return active || state.themes[0] || null;
}

function renderStagePreview() {
  const th = getActiveThemeObj();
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
    return `
      <button type="button" class="theme-card ${isActive ? "active" : ""}" data-theme-id="${esc(t.theme_id)}">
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

  grid.onmouseleave = () => {
    state.hoverThemeId = "";
    renderStagePreview();
  };

  grid.querySelectorAll(".theme-card").forEach((card) => {
    card.addEventListener("mouseenter", () => {
      state.hoverThemeId = card.dataset.themeId;
      renderStagePreview();
    });
    card.addEventListener("click", async () => {
      const tid = card.dataset.themeId;
      state.hoverThemeId = "";
      try {
        // Strictly apply theme ONLY — never clobber user's layout or font size!
        const res = await api("/api/theme/apply", "POST", { theme_id: tid });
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
    await Promise.all([loadStatus(), loadDoctor()]);
  } catch (e) {
    showToast((LANG === "zh" ? "保存失败：" : "Save failed: ") + e.message, "err");
    await Promise.all([loadStatus(), loadDoctor()]);
  }
}

function bindAppearanceControls() {
  document.querySelectorAll("#seg-layout button").forEach((btn) => {
    btn.addEventListener("click", () => {
      document.querySelectorAll("#seg-layout button").forEach((b) => b.classList.remove("active"));
      btn.classList.add("active");
      state.previewLayout = btn.dataset.val;
      renderStagePreview();
    });
  });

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

  document.getElementById("hab-schema").addEventListener("change", (e) => {
    const val = e.target.value;
    if (!val) return;
    applyTuneInstant(
      { schema: val },
      LANG === "zh" ? `已切换拼音方案：${e.target.options[e.target.selectedIndex].text}` : `Switched schema to ${val}`
    );
  });

  document.querySelectorAll("#seg-hotkey button").forEach((btn) => {
    btn.addEventListener("click", () => {
      document.querySelectorAll("#seg-hotkey button").forEach((b) => b.classList.remove("active"));
      btn.classList.add("active");
      applyTuneInstant({ hotkey: btn.dataset.val }, LANG === "zh" ? `切换快捷键已设为 ${btn.textContent}` : `Hotkey set to ${btn.textContent}`);
    });
  });

  document.querySelectorAll("#seg-pagesize button").forEach((btn) => {
    btn.addEventListener("click", () => {
      document.querySelectorAll("#seg-pagesize button").forEach((b) => b.classList.remove("active"));
      btn.classList.add("active");
      const n = Number(btn.dataset.val);
      applyTuneInstant({ page_size: n }, LANG === "zh" ? `每页候选词已设为 ${n} 个` : `Candidates per page set to ${n}`);
    });
  });

  document.getElementById("hab-shift").addEventListener("change", (e) => {
    if (!e.target.value) return;
    applyTuneInstant({ shift_behavior: e.target.value }, LANG === "zh" ? "已更新左 Shift 切中英行为" : "Updated Left-Shift behavior");
  });

  document.querySelectorAll("#seg-cursor-nav button").forEach((btn) => {
    btn.addEventListener("click", () => {
      document.querySelectorAll("#seg-cursor-nav button").forEach((b) => b.classList.remove("active"));
      btn.classList.add("active");
      applyTuneInstant(
        { cursor_nav: btn.dataset.val },
        LANG === "zh"
          ? `已设置拼音光标移动方式：${btn.textContent}`
          : `Rime cursor navigation set to ${btn.dataset.val}`
      );
    });
  });

  document.getElementById("hab-preedit").addEventListener("change", (e) => {
    if (!e.target.value) return;
    applyTuneInstant({ preedit_mode: e.target.value }, LANG === "zh" ? "已更新内嵌预编辑模式" : "Updated inline preedit mode");
  });

  document.getElementById("hab-smart-punc").addEventListener("change", (e) => {
    applyTuneInstant(
      { smart_punctuation: e.target.checked },
      e.target.checked
        ? (LANG === "zh" ? "已开启数字后自动半角标点" : "Enabled smart half-width punctuation")
        : (LANG === "zh" ? "已关闭数字后自动半角标点" : "Disabled smart half-width punctuation")
    );
  });

  document.getElementById("hab-hidpi").addEventListener("change", (e) => {
    applyTuneInstant(
      { hidpi: e.target.checked },
      e.target.checked
        ? (LANG === "zh" ? "已开启多屏独立高分屏缩放" : "Enabled PerScreenDPI")
        : (LANG === "zh" ? "已关闭多屏独立缩放" : "Disabled PerScreenDPI")
    );
  });

  document.querySelectorAll("#seg-cloud button").forEach((btn) => {
    btn.addEventListener("click", () => {
      document.querySelectorAll("#seg-cloud button").forEach((b) => b.classList.remove("active"));
      btn.classList.add("active");
      applyTuneInstant({ cloud_pinyin: btn.dataset.val }, LANG === "zh" ? `云拼音设置已更新：${btn.textContent}` : `Cloud pinyin set to ${btn.dataset.val}`);
    });
  });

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

function resetDictFile() {
  state.dictFile = null;
  document.getElementById("dict-file").value = "";
  const d = I18N[LANG] || I18N.zh;
  document.getElementById("dict-drop-title").textContent = d.dict_drop_t;
  document.getElementById("dict-drop-sub").textContent = d.dict_drop_d;
  document.getElementById("btn-dict-clear").classList.add("hidden");
}

function resetBundleFile() {
  state.bundleFile = null;
  document.getElementById("bundle-file").value = "";
  const d = I18N[LANG] || I18N.zh;
  document.getElementById("bundle-drop-title").textContent = d.bun_drop_t;
  document.getElementById("btn-bundle-clear").classList.add("hidden");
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
      resetDictFile();
      document.getElementById("dict-text").value = "";
      await refreshAll();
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
            <span class="badge badge-neutral">${d.target === "fcitx5-pinyin" ? "Fcitx5 Pinyin" : "Rime"}</span>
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
          await refreshAll();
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
          await refreshAll();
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
const PRESET_MAP = {
  "rime-ice": { fw: "fcitx5", eng: "rime", dict: "rime-ice", schema: "full" },
  "wanxiang": { fw: "fcitx5", eng: "rime", dict: "wanxiang", schema: "flypy" },
  "pinyin": { fw: "fcitx5", eng: "pinyin", dict: "rime-ice", schema: "full" },
};

function syncPresetCardHighlight() {
  const fw = document.getElementById("sel-fw").value;
  const eng = document.getElementById("sel-eng").value;
  const dict = document.getElementById("sel-dict").value;
  const schema = document.getElementById("sel-schema").value;
  document.querySelectorAll("#setup-presets .preset-card").forEach((card) => {
    const p = PRESET_MAP[card.dataset.preset];
    const match = Boolean(p) && p.fw === fw && p.eng === eng && (eng !== "rime" || (p.dict === dict && p.schema === schema));
    card.classList.toggle("active", match);
  });
}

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
  syncPresetCardHighlight();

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

    const isSucceeded = job.status === "succeeded" || job.status === "done";
    if (isSucceeded || job.status === "failed" || job.status === "cancelled") {
      clearInterval(state.jobTimer);
      state.jobTimer = null;
      state.activeJobId = null;
      document.getElementById("btn-run-setup").disabled = false;
      document.getElementById("btn-cancel-setup").classList.add("hidden");
      if (isSucceeded) {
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
    if (!dryRun) {
      resetBundleFile();
      await refreshAll();
    }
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
    document.getElementById("sb-cjk-count").textContent = String(m.length);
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
    document.getElementById("sb-comp-count").textContent = String(compCount);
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
    document.getElementById("sb-comp-count").textContent = "0";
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
    updateDesktopEntryBtn(st.desktop_entry_installed);
    syncAppearanceControls(st.settings);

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
  await Promise.all([
    loadDoctor(),
    loadStatus(),
    loadApps(),
    loadImportedDicts(),
    loadPhrases(),
    loadBackups(),
  ]);
}

/* ---------- Boot ---------- */
function boot() {
  initColorMode();

  document.querySelectorAll(".nav-item").forEach((btn) => {
    btn.addEventListener("click", () => setView(btn.dataset.view));
  });
  document.getElementById("btn-menu").addEventListener("click", () => {
    document.getElementById("sidebar").classList.toggle("open");
    document.getElementById("scrim").classList.toggle("open");
  });
  document.getElementById("scrim").addEventListener("click", closeMobileSidebar);

  // Language toggle (full bilingual)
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

  // Graceful local UI shutdown (prevents orphan background processes from App Menu launches)
  const quitBtn = document.getElementById("btn-quit-ui");
  if (quitBtn) {
    quitBtn.addEventListener("click", async () => {
      quitBtn.disabled = true;
      try {
        await api("/api/shutdown", "POST", {});
        const title = LANG === "zh" ? "imedoc 本地面板已安全关闭" : "imedoc local panel stopped";
        const sub = LANG === "zh"
          ? "后台服务已干净退出，可以直接关闭此浏览器标签页；随时可从应用菜单或终端 imedoc ui 重新打开。"
          : "The background server exited cleanly. You can safely close this browser tab and reopen imedoc anytime.";
        document.body.innerHTML = `
          <div style="min-height:100vh;display:flex;align-items:center;justify-content:center;padding:24px;background:var(--bg);color:var(--text);">
            <div class="card" style="max-width:440px;text-align:center;padding:32px 28px;">
              <div class="brand-logo" style="margin:0 auto 14px;">文</div>
              <h2 style="margin:0 0 8px;font-size:18px;">${esc(title)}</h2>
              <p style="margin:0;font-size:13.5px;color:var(--muted);line-height:1.65;">${esc(sub)}</p>
            </div>
          </div>
        `;
      } catch (e) {
        quitBtn.disabled = false;
        showToast(e.message, "err");
      }
    });
  }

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
    document.getElementById("dict-drop-sub").textContent = `${(file.size / 1024).toFixed(1)} KB · ${LANG === "zh" ? "已选中，正在解析预览..." : "Selected, parsing preview..."}`;
    document.getElementById("btn-dict-clear").classList.remove("hidden");
    runDictImport(true);
  });
  document.getElementById("btn-dict-clear").addEventListener("click", resetDictFile);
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
      await refreshAll();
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
  document.getElementById("btn-apps-fix-all").addEventListener("click", () => runFixCategory("app"));

  // Setup preset cards
  document.querySelectorAll("#setup-presets .preset-card").forEach((card) => {
    card.addEventListener("click", () => {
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
  document.getElementById("btn-probe-mirror").addEventListener("click", async (e) => {
    const btn = e.currentTarget;
    btn.disabled = true;
    try {
      const res = await api("/api/mirror/probe", "POST", {});
      document.getElementById("inp-mirror").value = res.best_mirror || "";
      const rows = (res.results || []).map((r) => `${r.mirror || "github.com (direct)"}: ${r.ok ? r.latency_ms + " ms" : "unreachable"}`);
      document.getElementById("mirror-results").textContent = rows.join("\n");
      showToast(res.best_mirror ? `优选镜像：${res.best_mirror}` : (LANG === "zh" ? "GitHub 直连最快" : "Direct GitHub is fastest"), "ok");
      refreshSetupPlan();
    } catch (err) {
      showToast(err.message, "err");
    } finally {
      btn.disabled = false;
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
    document.getElementById("btn-bundle-clear").classList.remove("hidden");
    runBundleImport(true);
  });
  document.getElementById("btn-bundle-clear").addEventListener("click", resetBundleFile);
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

  setView("overview");
  Promise.all([loadThemes(), refreshAll()]).catch((e) => showToast(e.message, "err"));
}

boot();
