"""Zero-dependency, strict-CSP, CSRF-protected local Web UI for `imedoc ui`."""

from __future__ import annotations

import base64
import hmac
import json
import secrets
import shlex
import shutil
import subprocess
import tempfile
import webbrowser
from datetime import datetime, timezone
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

from . import __version__
from .backup import list_backups, restore_backup, snapshot_gsettings_keys
from .bundle import export_bundle, import_bundle, inspect_bundle
from .desktop_entry import (
    IMEDOC_ICON_SVG,
    install_user_desktop_entry,
    is_desktop_entry_installed,
    remove_user_desktop_entry,
)
from .dict_import import (
    import_fcitx5_pinyin_dict,
    list_imported_dicts,
    parse_dictionary_bytes,
    parse_text_dict,
    plan_dict_import,
    remove_imported_dict,
)
from .doctor import render_doctor_html, run_diagnostics
from .fixer import apply_fixes, format_diff_preview, plan_fixes
from .job_runner import SetupJobManager, has_gui_pkexec
from .live import collect_live_inspection
from .phrases import add_custom_phrase, list_custom_phrases, remove_custom_phrase
from .presets import recommend_preset
from .probe import SystemProbe
from .setup_flow import (
    build_setup_plan,
    probe_best_mirror,
    redeploy_rime_if_available,
    render_setup_plan,
    rime_user_dir,
)
from .status import collect_status
from .themes import THEMES, plan_theme_actions
from .tuner import (
    apply_gnome_input_sources,
    plan_ibus_gsettings_tune,
    plan_tune_actions,
    update_rime_dictionary,
)

FAVICON_DATA_URI = "data:image/svg+xml;base64," + base64.b64encode(IMEDOC_ICON_SVG.encode("utf-8")).decode("ascii")

CSP_HEADER = (
    "default-src 'none'; "
    "style-src 'unsafe-inline'; "
    "script-src 'unsafe-inline'; "
    "connect-src 'self'; "
    "img-src 'self' data:; "
    "base-uri 'none'; "
    "form-action 'self'"
)


def _build_cli_command(payload: dict[str, Any]) -> str:
    parts = ["imedoc", "setup"]
    fw = str(payload.get("framework") or "").strip()
    eng = str(payload.get("engine") or "").strip()
    rdict = str(payload.get("rime_dict") or "").strip()
    schema = str(payload.get("schema") or "").strip()
    mirror = str(payload.get("mirror") or "").strip()
    if fw:
        parts.extend(["--framework", fw])
    if eng:
        parts.extend(["--engine", eng])
    if eng == "rime" and rdict:
        parts.extend(["--dict", rdict])
    if eng == "rime" and schema:
        parts.extend(["--schema", schema])
    if eng == "rime" and payload.get("with_grammar"):
        parts.append("--with-grammar")
    if mirror:
        parts.extend(["--mirror", mirror])
    return " ".join(shlex.quote(p) for p in parts)


def render_ui_html(token: str, lang: str = "zh") -> str:
    """Return the self-contained offline local Web UI HTML with embedded CSRF token."""
    init_lang = "zh" if lang == "zh" else "en"
    return f"""<!doctype html>
<html lang="{init_lang}">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="{CSP_HEADER}">
<link rel="icon" type="image/svg+xml" href="{FAVICON_DATA_URI}">
<title>imedoc v{__version__} — Linux CJK IME UI</title>
<style>
:root {{
  --bg:#0f172a; --card:#1e293b; --card2:#0b1220; --text:#e2e8f0; --muted:#94a3b8;
  --accent:#38bdf8; --ok:#22c55e; --warn:#f59e0b; --err:#ef4444; --border:#334155;
}}
@media (prefers-color-scheme: light) {{
  :root {{
    --bg:#f8fafc; --card:#ffffff; --card2:#f1f5f9; --text:#0f172a; --muted:#475569;
    --accent:#0284c7; --ok:#16a34a; --warn:#d97706; --err:#dc2626; --border:#cbd5e1;
  }}
}}
* {{ box-sizing:border-box; }}
body {{ margin:0; font-family:system-ui,-apple-system,"Noto Sans CJK SC",sans-serif; background:var(--bg); color:var(--text); line-height:1.5; }}
.wrap {{ max-width:1040px; margin:0 auto; padding:20px 16px 48px; }}
header {{ display:flex; flex-wrap:wrap; align-items:center; justify-content:space-between; gap:12px; margin-bottom:16px; }}
h1 {{ margin:0; font-size:20px; }}
.sub {{ color:var(--muted); font-size:13px; }}
.tabs {{ display:flex; gap:8px; border-bottom:1px solid var(--border); margin-bottom:16px; flex-wrap:wrap; }}
.tab {{ background:none; border:none; border-bottom:2px solid transparent; color:var(--muted); padding:10px 14px; font-size:14px; font-weight:600; cursor:pointer; }}
.tab.active {{ color:var(--accent); border-bottom-color:var(--accent); }}
.panel {{ display:none; }}
.panel.active {{ display:block; }}
.card {{ background:var(--card); border:1px solid var(--border); border-radius:10px; padding:16px; margin-bottom:14px; }}
.grid {{ display:grid; grid-template-columns:repeat(auto-fit,minmax(190px,1fr)); gap:10px; }}
.kv {{ background:var(--card2); border:1px solid var(--border); border-radius:8px; padding:10px 12px; }}
.kv .k {{ font-size:12px; color:var(--muted); }}
.kv .v {{ font-size:14px; font-weight:600; word-break:break-word; }}
.row {{ display:flex; flex-wrap:wrap; gap:10px; align-items:flex-end; margin-bottom:12px; }}
label {{ display:flex; flex-direction:column; gap:4px; font-size:13px; color:var(--muted); min-width:160px; }}
select, input[type="text"], input[type="number"] {{
  background:var(--card2); color:var(--text); border:1px solid var(--border); border-radius:6px; padding:7px 10px; font-size:14px;
}}
.chk {{ flex-direction:row; align-items:center; gap:6px; min-width:auto; padding-bottom:6px; color:var(--text); }}
.btn {{
  display:inline-flex; align-items:center; justify-content:center;
  background:var(--accent); color:#fff; border:none; border-radius:6px; padding:8px 14px; font-size:14px; font-weight:600; cursor:pointer; text-decoration:none;
}}
.btn.sec {{ background:var(--card2); color:var(--text); border:1px solid var(--border); }}
.btn.warn {{ background:var(--warn); color:#111; }}
.btn:disabled {{ opacity:0.55; cursor:not-allowed; }}
.badge {{ display:inline-block; padding:2px 8px; border-radius:999px; font-size:11px; font-weight:700; margin-right:8px; }}
.b-ERROR {{ background:var(--err); color:#fff; }}
.b-WARN {{ background:var(--warn); color:#111; }}
.b-OK {{ background:var(--ok); color:#fff; }}
.b-INFO {{ background:var(--accent); color:#fff; }}
.finding {{ border-top:1px solid var(--border); padding:10px 0; }}
.finding:first-child {{ border-top:none; padding-top:0; }}
pre {{ background:var(--card2); border:1px solid var(--border); border-radius:8px; padding:12px; overflow:auto; font-size:12.5px; white-space:pre-wrap; word-break:break-word; }}
.cmd-box {{ display:flex; gap:8px; align-items:center; background:var(--card2); border:1px solid var(--border); border-radius:8px; padding:10px 12px; font-family:monospace; font-size:13px; }}
.cmd-box code {{ flex:1; word-break:break-all; }}
.status {{ font-size:13px; color:var(--muted); margin-top:8px; min-height:20px; }}
.sandbox-area {{
  width:100%; min-height:118px; background:var(--card2); color:var(--text);
  border:2px solid var(--border); border-radius:10px; padding:12px 14px;
  font-size:18px; line-height:1.6; resize:vertical; font-family:inherit;
}}
.sandbox-area:focus {{ outline:none; border-color:var(--accent); }}
.glyph-row {{
  display:flex; flex-wrap:wrap; gap:10px; align-items:center;
  background:var(--card2); border:1px solid var(--border); border-radius:8px;
  padding:12px 14px; font-size:24px; letter-spacing:4px;
}}
.pill {{ display:inline-block; padding:3px 10px; border-radius:999px; font-size:12px; font-weight:600; background:var(--card2); border:1px solid var(--border); }}
.pill.ok {{ border-color:var(--ok); color:var(--ok); }}
.pill.warn {{ border-color:var(--warn); color:var(--warn); }}
.theme-grid {{ display:grid; grid-template-columns:repeat(auto-fit,minmax(280px,1fr)); gap:12px; margin-top:10px; }}
.theme-card {{ background:var(--card2); border:1px solid var(--border); border-radius:10px; padding:12px; display:flex; flex-direction:column; gap:8px; }}
.theme-card .ime-preview {{ margin-top:auto; }}
.ime-preview {{ border-radius:8px; padding:8px 10px; font-size:13px; border:1px solid transparent; }}
.ime-preview .pre {{ font-size:12px; margin-bottom:4px; font-family:monospace; }}
.ime-preview .cands {{ display:flex; gap:8px; flex-wrap:wrap; align-items:center; }}
.ime-preview .cand-hi {{ padding:2px 8px; border-radius:5px; font-weight:600; }}
.hero {{ background:linear-gradient(135deg, rgba(56,189,248,0.14), rgba(34,197,94,0.10)); border:1px solid var(--accent); }}
.prog-track {{ width:100%; height:10px; background:var(--card2); border:1px solid var(--border); border-radius:999px; overflow:hidden; margin:8px 0; }}
.prog-fill {{ height:100%; width:0%; background:linear-gradient(90deg, var(--accent), var(--ok)); transition:width 0.25s ease; }}
.step-item {{ font-size:13px; padding:4px 0; display:flex; gap:8px; align-items:center; }}
.btn.ok {{ background:var(--ok); color:#fff; }}
.btn.danger {{ background:var(--err); color:#fff; }}
</style>
</head>
<body>
<div class="wrap">
  <header>
    <div>
      <h1>imedoc v{__version__} <span class="sub" id="hdr-sub">Linux 中文/CJK 输入法可视化工作台（纯本地 127.0.0.1）</span></h1>
    </div>
    <div class="row" style="margin:0;">
      <button class="btn sec" id="btn-desktop-entry" type="button">安装桌面图标</button>
      <button class="btn sec" id="btn-lang" type="button">EN / 中文</button>
      <a class="btn sec" href="/api/doctor.html" target="_blank" rel="noopener" style="text-decoration:none;" id="btn-export">导出 HTML 报告</a>
    </div>
  </header>

  <nav class="tabs">
    <button class="tab active" data-tab="doctor" id="t-doctor">体检诊断</button>
    <button class="tab" data-tab="setup" id="t-setup">组合方案向导</button>
    <button class="tab" data-tab="fix" id="t-fix">一键修复 & 调优</button>
    <button class="tab" data-tab="themes" id="t-themes">皮肤 & 词库迁移</button>
    <button class="tab" data-tab="sandbox" id="t-sandbox">打字验真沙盒</button>
    <button class="tab" data-tab="restore" id="t-restore">快照回滚 & 跨机备份</button>
  </nav>

  <section class="panel active" id="panel-doctor">
    <div class="card hero" id="hero-card">
      <div class="row" style="justify-content:space-between;align-items:center;margin-bottom:6px;">
        <strong id="hero-title">新手一键体检与配置入口</strong>
        <span class="pill" id="hero-badge">检测中...</span>
      </div>
      <p class="sub" id="hero-desc" style="margin:0 0 12px;">不用背任何 Linux 命令行：系统已自动识别你的发行版与桌面环境，点下方按钮直接开始。</p>
      <div class="row" style="margin:0;">
        <button class="btn ok" id="btn-hero-setup" type="button">按推荐一键安装输入法</button>
        <button class="btn" id="btn-hero-fix" type="button">一键修应用打不出中文</button>
        <button class="btn sec" id="btn-hero-themes" type="button">换肤 / 导搜狗词库</button>
        <button class="btn sec" id="btn-hero-sandbox" type="button">打开打字验真沙盒</button>
      </div>
    </div>
    <div class="card">
      <div class="row" style="justify-content:space-between;align-items:center;">
        <strong>实时运行状态与词库热更新 (`imedoc status` / `imedoc update`)</strong>
        <button class="btn sec" id="btn-update-rime" type="button">一键更新上游 Rime 词库</button>
      </div>
      <div class="grid" id="status-strip" style="margin-top:8px;"></div>
      <div class="status" id="status-update-out"></div>
    </div>
    <div class="card">
      <div class="row" style="justify-content:space-between;align-items:center;">
        <strong id="lbl-env">系统环境摘要</strong>
        <button class="btn" id="btn-refresh" type="button">重新体检</button>
      </div>
      <div class="grid" id="env-grid"></div>
    </div>
    <div class="card">
      <strong id="lbl-findings">诊断结果</strong>
      <div id="findings-list" style="margin-top:10px;"></div>
    </div>
  </section>

  <section class="panel" id="panel-setup">
    <div class="card">
      <strong id="lbl-combo">自由组合：输入法框架 + 引擎 + 词库 + 全拼/双拼方案</strong>
      <p class="sub" id="lbl-combo-hint">例：Fcitx5 + Rime + 万象拼音 + 小鹤双拼（生成可审计 Dry-Run 计划与一键终端命令，不偷偷执行 sudo）。</p>
      <div class="row">
        <label><span data-i18n="fw">输入法框架</span>
          <select id="sel-fw">
            <option value="fcitx5">Fcitx5（功能全 / KDE & X11 首选）</option>
            <option value="ibus">IBus（Ubuntu GNOME Wayland 原生最稳）</option>
          </select>
        </label>
        <label><span data-i18n="eng">输入引擎</span>
          <select id="sel-eng">
            <option value="rime">Rime（中州韵：雾凇 / 万象 / 白霜）</option>
            <option value="pinyin">内置拼音（零 YAML 省心版）</option>
            <option value="mozc">Mozc（日语 / Fcitx5）</option>
            <option value="hangul">Hangul（韩语 / Fcitx5）</option>
          </select>
        </label>
        <label id="wrap-dict"><span data-i18n="dict">Rime 词库方案</span>
          <select id="sel-dict">
            <option value="rime-ice">雾凇拼音 (rime-ice)</option>
            <option value="wanxiang">万象拼音 (rime_wanxiang)</option>
            <option value="rime-frost">白霜拼音 (rime-frost)</option>
          </select>
        </label>
        <label id="wrap-schema"><span data-i18n="schema">全拼 / 双拼</span>
          <select id="sel-schema">
            <option value="full">全拼</option>
            <option value="flypy">小鹤双拼 (flypy)</option>
            <option value="zrm">自然码 (zrm)</option>
            <option value="mspy">微软双拼 (mspy)</option>
            <option value="sogou">搜狗双拼 (sogou)</option>
            <option value="abc">智能 ABC (abc)</option>
            <option value="jiajia">拼音加加 (jiajia)</option>
            <option value="ziguang">紫光双拼 (ziguang)</option>
            <option value="gbpy">国标双拼 (gbpy · 万象)</option>
            <option value="wxsp">万象双拼 (wxsp · 万象)</option>
            <option value="wubi86">白霜五笔86 (wubi86 · 白霜)</option>
            <option value="moqi">白霜墨奇音形 (moqi · 白霜)</option>
          </select>
        </label>
      </div>
      <div class="row">
        <label><span data-i18n="mirror">GitHub 镜像（国内建议点右侧测速或填 auto）</span>
          <input id="inp-mirror" type="text" placeholder="留空直连，填 auto 自动优选，或 https://gh-proxy.com">
        </label>
        <button class="btn sec" id="btn-probe-mirror" type="button">国内镜像自动测速</button>
        <label class="chk" id="wrap-gram"><input id="chk-gram" type="checkbox"> <span data-i18n="gram">附带万象长句语法模型 (~366 MB)</span></label>
        <label class="chk"><input id="chk-postfix" type="checkbox" checked> <span>装完自动修 42 款应用兼容（含严格 Snap）</span></label>
        <button class="btn sec" id="btn-plan" type="button">刷新计划</button>
      </div>
      <div class="row">
        <button class="btn ok" id="btn-run-setup" type="button">一键图形化安装（无需终端，仅弹 1 次密码框）</button>
        <button class="btn danger" id="btn-cancel-setup" type="button" style="display:none;">取消安装</button>
        <button class="btn sec" id="btn-goto-sandbox" type="button" style="display:none;">前往打字验真沙盒 →</button>
      </div>
      <div id="job-box" class="card" style="display:none;background:var(--card2);margin-top:10px;">
        <div class="row" style="justify-content:space-between;align-items:center;margin-bottom:4px;">
          <strong id="job-headline">正在安装...</strong>
          <span class="pill" id="job-pct">0%</span>
        </div>
        <div class="prog-track"><div class="prog-fill" id="job-bar"></div></div>
        <div id="job-steps"></div>
        <pre id="job-log" style="max-height:220px;margin-top:8px;"></pre>
      </div>
      <div class="cmd-box"><code id="cli-cmd">imedoc setup --framework fcitx5 --engine rime --dict wanxiang --schema flypy</code><button class="btn sec" id="btn-copy" type="button">复制终端命令</button></div>
      <div class="status" id="setup-status"></div>
      <pre id="setup-plan"></pre>
    </div>
  </section>

  <section class="panel" id="panel-fix">
    <div class="card">
      <div class="row" style="justify-content:space-between;align-items:center;">
        <strong>已检测桌面应用兼容状态（支持按单个应用一键修复与严格 Snap 识别）</strong>
        <button class="btn sec" id="btn-apps-refresh" type="button">刷新应用列表</button>
      </div>
      <div id="apps-matrix" style="margin-top:8px;"></div>
    </div>
    <div class="card">
      <strong id="lbl-fix">用户态安全修复（自动生成 SHA-256 备份，可随时一键回滚）</strong>
      <div class="row" style="margin-top:10px;">
        <button class="btn sec" id="btn-fix-preview" type="button">预览修复 Diff</button>
        <button class="btn" id="btn-fix-apply" type="button">应用用户态修复</button>
      </div>
      <div class="status" id="fix-status"></div>
      <pre id="fix-diff"></pre>
    </div>
    <div class="card">
      <strong id="lbl-tune">候选框与方案调优 (`imedoc tune`)</strong>
      <div class="row" style="margin-top:10px;">
        <label><span>候选框方向</span>
          <select id="tune-layout">
            <option value="">保持不变</option>
            <option value="horizontal">横排 (horizontal)</option>
            <option value="vertical">竖排 (vertical)</option>
          </select>
        </label>
        <label><span>切换快捷键</span>
          <select id="tune-hotkey">
            <option value="">保持不变</option>
            <option value="super+space">Super+Space</option>
            <option value="ctrl+space">Ctrl+Space</option>
            <option value="alt+space">Alt+Space</option>
          </select>
        </label>
        <label><span>每页候选数</span>
          <input id="tune-page" type="number" min="3" max="10" placeholder="如 6 或 7">
        </label>
        <label><span>切换 Rime 方案（自动识别雾凇/万象）</span>
          <select id="tune-schema">
            <option value="">保持不变</option>
            <option value="full">全拼</option>
            <option value="flypy">小鹤双拼</option>
            <option value="zrm">自然码</option>
            <option value="mspy">微软双拼</option>
            <option value="sogou">搜狗双拼</option>
            <option value="abc">智能 ABC</option>
            <option value="jiajia">拼音加加</option>
            <option value="ziguang">紫光双拼</option>
            <option value="gbpy">国标双拼</option>
            <option value="wxsp">万象双拼</option>
          </select>
        </label>
        <label class="chk"><input id="tune-hidpi" type="checkbox"> <span>开启 HiDPI (PerScreenDPI)</span></label>
        <label><span>左 Shift 切中英行为（Rime）</span>
          <select id="tune-shift">
            <option value="">保持不变</option>
            <option value="commit_code">字母上屏并切英文 (commit_code · 搜狗习惯)</option>
            <option value="inline_ascii">临时英文行内输入 (inline_ascii)</option>
            <option value="clear">清空拼音并切英文 (clear)</option>
            <option value="noop">禁用左 Shift 防误触 (noop)</option>
          </select>
        </label>
        <label><span>内嵌预编辑防闪烁 (Fcitx5)</span>
          <select id="tune-preedit">
            <option value="">保持不变</option>
            <option value="none">关闭内嵌预编辑（推荐：防 Electron/IDE 光标乱跳）</option>
            <option value="composing">显示拼音编码 (composing)</option>
            <option value="preview">显示预选上屏词 (preview)</option>
          </select>
        </label>
        <label><span>云拼音与隐私 (Fcitx5 内置拼音)</span>
          <select id="tune-cloud-pinyin">
            <option value="">保持不变</option>
            <option value="off">关闭云拼音（纯离线隐私优先）</option>
            <option value="baidu">开启 · 百度后端（国内秒响应）</option>
            <option value="google">开启 · Google 后端</option>
          </select>
        </label>
        <label class="chk"><input id="tune-smart-punc" type="checkbox"> <span>数字/英文后自动半角标点（防 3.14 变 3。14）</span></label>
      </div>
      <div class="row" style="align-items:center;">
        <span class="sub" style="margin-right:4px;">模糊音（勾选后应用）：</span>
        <label class="chk"><input type="checkbox" class="fuzzy-chk" value="zh-z"> <span>zh↔z</span></label>
        <label class="chk"><input type="checkbox" class="fuzzy-chk" value="ch-c"> <span>ch↔c</span></label>
        <label class="chk"><input type="checkbox" class="fuzzy-chk" value="sh-s"> <span>sh↔s</span></label>
        <label class="chk"><input type="checkbox" class="fuzzy-chk" value="l-n"> <span>l↔n</span></label>
        <label class="chk"><input type="checkbox" class="fuzzy-chk" value="f-h"> <span>f↔h</span></label>
        <label class="chk"><input type="checkbox" class="fuzzy-chk" value="an-ang"> <span>an↔ang</span></label>
        <label class="chk"><input type="checkbox" class="fuzzy-chk" value="en-eng"> <span>en↔eng</span></label>
        <label class="chk"><input type="checkbox" class="fuzzy-chk" value="in-ing"> <span>in↔ing</span></label>
        <label class="chk"><input id="tune-fuzzy-apply" type="checkbox"> <span>同步更新模糊音</span></label>
      </div>
      <div class="row">
        <button class="btn sec" id="btn-tune-preview" type="button">预览调优 Diff</button>
        <button class="btn" id="btn-tune-apply" type="button">应用调优</button>
      </div>
      <div class="status" id="tune-status"></div>
      <pre id="tune-diff"></pre>
    </div>
  </section>

  <section class="panel" id="panel-themes">
    <div class="card">
      <strong>Fcitx5 极简高颜值皮肤一键美化（带实时候选框效果预览与 SHA-256 回滚）</strong>
      <p class="sub">解决 Linux 默认 Fcitx5 候选框丑且偏小的问题：纯原生 theme.conf（ScaleWithDPI=True），零版权风险，点一下即可切换，不满意随时到「快照回滚」一键还原。</p>
      <div class="row" style="margin:10px 0 6px;align-items:center;">
        <label><span>候选框排布预览</span>
          <select id="theme-layout-sel">
            <option value="horizontal">横排候选框 (horizontal)</option>
            <option value="vertical">竖排候选框 (vertical)</option>
          </select>
        </label>
        <label><span>字号预览 (<span id="theme-font-val">13</span> pt)</span>
          <input id="theme-font-size" type="range" min="11" max="18" value="13">
        </label>
      </div>
      <div class="theme-grid" id="theme-grid"></div>
      <div class="status" id="theme-status"></div>
    </div>
    <div class="card">
      <strong>Windows 老用户词库无损迁移（支持搜狗 `.scel` / 百度 `.bdict` / QQ `.qpyd` 二进制细胞词库与文本词库）</strong>
      <p class="sub">100% 本地离线二进制解析，不上传任何个人词库，同时支持导入 Rime（`imedoc_merged.dict.yaml` 零冲突挂载）与 Fcitx5 内置拼音（`.dict` 二进制）。</p>
      <div class="row" style="margin-top:10px;">
        <label><span>选择 `.scel` / `.bdict` / `.qpyd` / `.txt` 词库文件</span>
          <input id="dict-file" type="file" accept=".scel,.bdict,.bcd,.qpyd,.txt,.yaml">
        </label>
        <label><span>词库名（可选）</span>
          <input id="dict-name" type="text" placeholder="如 sogou_dev">
        </label>
        <label><span>导入方式</span>
          <select id="dict-mode">
            <option value="dict">完整 Rime 词库（推荐：支持双拼与长句语法）</option>
            <option value="fcitx5-pinyin">Fcitx5 内置拼音二进制词库（.dict，免 Rime）</option>
            <option value="custom-phrase">轻量 Rime custom_phrase.txt 固顶短语</option>
          </select>
        </label>
      </div>
      <label style="width:100%;margin-bottom:10px;"><span>或直接粘贴文本词库行（例如 `'ni'hao 你好` 或 `你好\tni hao\t100`）</span>
        <textarea id="dict-text" class="sandbox-area" style="min-height:84px;font-size:13px;" placeholder="'shu'ru'fa 输入法&#10;'wu'song'pin'yin 雾凇拼音"></textarea>
      </label>
      <div class="row">
        <button class="btn sec" id="btn-dict-preview" type="button">解析预览词条</button>
        <button class="btn" id="btn-dict-apply" type="button">一键导入词库</button>
      </div>
      <div class="status" id="dict-status"></div>
      <pre id="dict-preview"></pre>
      <div style="margin-top:14px;border-top:1px solid var(--border);padding-top:12px;">
        <div class="row" style="justify-content:space-between;align-items:center;margin-bottom:6px;">
          <strong>已导入自定义词库（Rime / Fcitx5 拼音）</strong>
          <button class="btn sec" id="btn-dict-refresh" type="button">刷新列表</button>
        </div>
        <div id="imported-dicts-list"></div>
      </div>
    </div>
    <div class="card">
      <strong>常用快捷短语 / 固顶词（Rime `custom_phrase.txt` 可视化管理）</strong>
      <p class="sub">输入简码直接上屏邮箱、地址、常用语（如 `yx` → `name@example.com`），自动按 TAB 格式写入并触发 Rime 重部署。</p>
      <div class="row" style="margin-top:10px;">
        <label><span>触发简码（字母/数字）</span>
          <input id="ph-code" type="text" placeholder="如 yx 或 gh">
        </label>
        <label style="flex:1;min-width:220px;"><span>展开短语内容</span>
          <input id="ph-text" type="text" placeholder="如 name@example.com">
        </label>
        <label style="min-width:96px;max-width:110px;"><span>权重</span>
          <input id="ph-weight" type="number" min="1" max="100000" value="100">
        </label>
        <button class="btn" id="btn-ph-add" type="button">添加短语</button>
      </div>
      <div class="status" id="ph-status"></div>
      <div id="phrases-list"></div>
    </div>
  </section>

  <section class="panel" id="panel-sandbox">
    <div class="card">
      <div class="row" style="justify-content:space-between;align-items:center;">
        <strong>即时中文打字与候选框验真沙盒（100% 本地内存，不落盘不联网）</strong>
        <div class="row" style="margin:0;">
          <span class="pill" id="sb-ime-state">等待输入 / Waiting</span>
          <button class="btn sec" id="btn-sb-clear" type="button">清空</button>
        </div>
      </div>
      <p class="sub">装完或修完输入法后，直接点击下方输入框，按切换键（如 Super+Space / Ctrl+Space / Shift）敲一段中文，立刻确认：① 能否顺利唤起中文候选框 ② 候选框是否紧跟光标（不飘到左上角）③ 双拼/全拼上屏是否流畅。</p>
      <div class="cmd-box" style="margin-bottom:10px;">
        <code id="sb-sample">参考测试句：今天在 Linux 桌面打中文非常顺滑，候选框不漂移也不卡顿。</code>
      </div>
      <textarea id="sb-input" class="sandbox-area" placeholder="点这里开始敲中文，例如：nihao shijie ..."></textarea>
      <div class="grid" style="margin-top:12px;">
        <div class="kv"><div class="k">IME 组合事件 (Composition)</div><div class="v" id="sb-comp-count">0 次（尚未检测到中文上屏）</div></div>
        <div class="kv"><div class="k">实时候选/预编辑串 (Preedit)</div><div class="v" id="sb-preedit">-</div></div>
        <div class="kv"><div class="k">已输入中文字数</div><div class="v" id="sb-cjk-count">0 字</div></div>
        <div class="kv"><div class="k">最近按键 / 切换快捷键</div><div class="v" id="sb-last-key">-</div></div>
      </div>
    </div>
    <div class="card">
      <strong>中文字形异体字 & 彩色 Emoji 快速肉眼验真</strong>
      <p class="sub">如果下面「直 / 骨 / 复 / 关 / 门」显示成日文字形，或 Emoji 变成黑白线框，说明系统缺简体中文字体优先级或彩色 Emoji 字体配置。</p>
      <div class="glyph-row" lang="zh-CN">直 骨 复 关 门 刃 误 绝 · 🚀 🐧 🍜 ✅</div>
    </div>
    <div class="card">
      <div class="row" style="justify-content:space-between;align-items:center;">
        <strong>实时运行进程 & D-Bus 输入法门户取证 (`imedoc live`)</strong>
        <button class="btn sec" id="btn-live-scan" type="button">实时扫描进程与门户</button>
      </div>
      <p class="sub">直接读取本机 D-Bus 门户持有者、`systemd --user` 会话环境及正在运行的 GUI 应用 `/proc/&lt;pid&gt;/environ`（仅白名单 IME 变量，零隐私泄露），一眼定位“改完配置但应用未重启”或“ibus-daemon 抢占门户”问题。</p>
      <div id="live-dbus" style="margin-top:8px;"></div>
      <div id="live-apps" style="margin-top:8px;"></div>
    </div>
  </section>

  <section class="panel" id="panel-restore">
    <div class="card">
      <strong>跨机输入法配置一键打包与恢复（SHA-256 校验，换电脑/重装系统神器）</strong>
      <p class="sub">仅打包个人 Fcitx5/Rime 配置、已同步的个人打字词频（`sync/*/*.userdb.txt`）、自定义词库、极简皮肤与应用修复覆盖（不含大体积上游词库）；导入时自动合并词频并提前备份本机原配置，随时可回滚。</p>
      <div class="row" style="margin-top:10px;align-items:center;">
        <label style="display:flex;flex-direction:row;align-items:center;gap:6px;min-width:auto;">
          <input id="bundle-sync-rime" type="checkbox" checked style="width:auto;">
          <span>导出前同步 Rime 个人打字词频 (`rime_dict_manager -s`)</span>
        </label>
      </div>
      <div class="row" style="margin-top:8px;">
        <button class="btn" id="btn-bundle-export" type="button">一键导出配置包 (.tar.gz)</button>
        <label><span>选择要导入的 `.tar.gz` 配置包</span>
          <input id="bundle-file" type="file" accept=".gz,.tar.gz,.tgz">
        </label>
        <button class="btn sec" id="btn-bundle-inspect" type="button">校验包内容</button>
        <button class="btn warn" id="btn-bundle-import" type="button">一键导入恢复</button>
      </div>
      <div class="status" id="bundle-status"></div>
      <pre id="bundle-output"></pre>
    </div>
    <div class="card">
      <div class="row" style="justify-content:space-between;align-items:center;">
        <strong>SHA-256 备份快照列表</strong>
        <button class="btn sec" id="btn-bk-refresh" type="button">刷新快照</button>
      </div>
      <div class="status" id="restore-status"></div>
      <div id="backups-list"></div>
    </div>
  </section>
</div>
<script>
const TOKEN = {json.dumps(token)};
let LANG = {json.dumps(init_lang)};

function esc(s) {{
  return String(s ?? "").replace(/[&<>"]/g, c => ({{"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"}}[c]));
}}

async function api(path, method="GET", body=null) {{
  const opts = {{ method, headers: {{ "X-Imedoc-Token": TOKEN }} }};
  if (body !== null) {{
    opts.headers["Content-Type"] = "application/json";
    opts.body = JSON.stringify(body);
  }}
  const res = await fetch(path, opts);
  const data = await res.json();
  if (!res.ok) throw new Error(data.error || ("HTTP " + res.status));
  return data;
}}

function switchTab(tabName) {{
  document.querySelectorAll(".tab").forEach(b => b.classList.toggle("active", b.dataset.tab === tabName));
  document.querySelectorAll(".panel").forEach(p => p.classList.toggle("active", p.id === "panel-" + tabName));
  if (tabName === "restore") loadBackups();
  if (tabName === "themes") {{ loadThemes(); loadImportedDicts(); loadPhrases(); }}
}}

document.querySelectorAll(".tab").forEach(btn => {{
  btn.addEventListener("click", () => switchTab(btn.dataset.tab));
}});

document.getElementById("btn-hero-setup").addEventListener("click", () => switchTab("setup"));
document.getElementById("btn-hero-fix").addEventListener("click", () => {{ switchTab("fix"); runFix(false); }});
document.getElementById("btn-hero-themes").addEventListener("click", () => switchTab("themes"));
document.getElementById("btn-hero-sandbox").addEventListener("click", () => switchTab("sandbox"));
document.getElementById("btn-goto-sandbox").addEventListener("click", () => switchTab("sandbox"));

document.getElementById("btn-lang").addEventListener("click", () => {{
  LANG = LANG === "zh" ? "en" : "zh";
  loadDoctor();
  previewSetup();
}});

function syncSetupVisibility() {{
  const isRime = document.getElementById("sel-eng").value === "rime";
  document.getElementById("wrap-dict").style.display = isRime ? "flex" : "none";
  document.getElementById("wrap-schema").style.display = isRime ? "flex" : "none";
  document.getElementById("wrap-gram").style.display = isRime ? "flex" : "none";
}}

["sel-fw", "sel-eng", "sel-dict", "sel-schema", "inp-mirror", "chk-gram"].forEach(id => {{
  document.getElementById(id).addEventListener("change", () => {{
    syncSetupVisibility();
    previewSetup();
  }});
}});

async function loadDoctor() {{
  const data = await api("/api/doctor?lang=" + encodeURIComponent(LANG));
  const s = data.snapshot;
  const cards = [
    ["OS", s.os_name + " (" + s.pkg_manager + ")"],
    ["Desktop / Session", s.desktop + " / " + s.session_type],
    ["Active Framework", s.active_framework + " (im-config: " + (s.im_config_active || "none") + ")"],
    ["Recommended Preset", data.recommended],
    ["Tracked Apps", String((s.installed_apps || []).length)],
    ["Running Daemons", (s.running_daemons || []).length ? (s.running_daemons || []).join(", ") : "none"],
  ];
  document.getElementById("env-grid").innerHTML = cards.map(
    ([k, v]) => `<div class="kv"><div class="k">${{esc(k)}}</div><div class="v">${{esc(v)}}</div></div>`
  ).join("");
  const deBtn = document.getElementById("btn-desktop-entry");
  if (deBtn) {{
    deBtn.dataset.installed = data.desktop_entry_installed ? "1" : "0";
    deBtn.textContent = data.desktop_entry_installed
      ? (LANG === "zh" ? "桌面图标已装 ✓" : "App Icon Installed ✓")
      : (LANG === "zh" ? "安装桌面图标" : "Install App Icon");
  }}
  const warnErrCount = (data.findings || []).filter(f => f.severity === "ERROR" || f.severity === "WARN").length;
  const heroBadge = document.getElementById("hero-badge");
  const heroDesc = document.getElementById("hero-desc");
  if (heroBadge && heroDesc) {{
    heroBadge.className = warnErrCount > 0 ? "pill warn" : "pill ok";
    heroBadge.textContent = warnErrCount > 0
      ? (LANG === "zh" ? `发现 ${{warnErrCount}} 项待优化` : `${{warnErrCount}} issue(s) found`)
      : (LANG === "zh" ? "环境健康 ✓" : "Healthy ✓");
    heroDesc.textContent = LANG === "zh"
      ? `当前系统：${{s.os_name}}（${{s.desktop}} / ${{s.session_type}}），推荐方案：${{data.recommended}}。无需手敲命令，直接点按钮即可完成安装或修复。`
      : `Detected ${{s.os_name}} (${{s.desktop}} / ${{s.session_type}}). Recommended stack: ${{data.recommended}}.`;
  }}
  if (data.recommended && !window.__imedocPresetInited) {{
    window.__imedocPresetInited = true;
    const fwEl = document.getElementById("sel-fw");
    if (fwEl && data.recommended.startsWith("ibus")) fwEl.value = "ibus";
    else if (fwEl && data.recommended.startsWith("fcitx5")) fwEl.value = "fcitx5";
  }}
  document.getElementById("findings-list").innerHTML = data.findings.map(f => `
    <div class="finding">
      <div><span class="badge b-${{esc(f.severity)}}">${{esc(f.severity)}}</span><strong>[${{esc(f.code)}}] ${{esc(f.title)}}</strong></div>
      <div class="sub" style="margin-top:4px;">${{esc(f.detail)}}</div>
      ${{f.suggestion ? `<div style="margin-top:4px;font-size:13px;">→ ${{esc(f.suggestion)}}</div>` : ""}}
    </div>
  `).join("");
}}

async function previewSetup() {{
  const payload = {{
    framework: document.getElementById("sel-fw").value,
    engine: document.getElementById("sel-eng").value,
    rime_dict: document.getElementById("sel-dict").value,
    schema: document.getElementById("sel-schema").value,
    mirror: document.getElementById("inp-mirror").value.trim(),
    with_grammar: document.getElementById("chk-gram").checked,
    lang: LANG,
  }};
  const st = document.getElementById("setup-status");
  try {{
    const data = await api("/api/setup/plan", "POST", payload);
    document.getElementById("cli-cmd").textContent = data.cli_command;
    document.getElementById("setup-plan").textContent = data.rendered;
    st.textContent = "Preset: " + data.preset_id + " (" + data.step_count + " step(s))";
  }} catch (e) {{
    st.textContent = "Error: " + e.message;
    document.getElementById("setup-plan").textContent = "";
  }}
}}

document.getElementById("btn-plan").addEventListener("click", previewSetup);
document.getElementById("btn-refresh").addEventListener("click", loadDoctor);
document.getElementById("btn-desktop-entry").addEventListener("click", async () => {{
  const btn = document.getElementById("btn-desktop-entry");
  const remove = btn.dataset.installed === "1";
  btn.disabled = true;
  try {{
    const data = await api("/api/desktop-entry", "POST", {{ action: remove ? "remove" : "install" }});
    btn.dataset.installed = data.installed ? "1" : "0";
    btn.textContent = data.installed
      ? (LANG === "zh" ? "桌面图标已装 ✓" : "App Icon Installed ✓")
      : (LANG === "zh" ? "安装桌面图标" : "Install App Icon");
  }} catch (e) {{
    alert("Error: " + e.message);
  }} finally {{
    btn.disabled = false;
  }}
}});
document.getElementById("btn-probe-mirror").addEventListener("click", async () => {{
  const btn = document.getElementById("btn-probe-mirror");
  const st = document.getElementById("setup-status");
  btn.disabled = true;
  st.textContent = LANG === "zh" ? "正在测速 GitHub 直连与国内镜像..." : "Probing GitHub direct & mirrors...";
  try {{
    const data = await api("/api/mirror/probe", "POST", {{}});
    document.getElementById("inp-mirror").value = data.best_mirror || "";
    const summary = (data.results || []).map(r => `${{r.mirror || "direct"}}: ${{r.ok ? r.latency_ms + "ms" : "fail"}}`).join(" | ");
    st.textContent = (data.best_mirror ? "优选镜像: " + data.best_mirror : "GitHub 直连畅通") + " (" + summary + ")";
    previewSetup();
  }} catch (e) {{
    st.textContent = "Mirror probe failed: " + e.message;
  }} finally {{
    btn.disabled = false;
  }}
}});
document.getElementById("btn-copy").addEventListener("click", async () => {{
  const cmd = document.getElementById("cli-cmd").textContent;
  try {{ await navigator.clipboard.writeText(cmd); document.getElementById("setup-status").textContent = "Copied!"; }}
  catch (_) {{ document.getElementById("setup-status").textContent = cmd; }}
}});

let activeJobId = null;
let jobTimer = null;

function renderJobState(job) {{
  const box = document.getElementById("job-box");
  box.style.display = "block";
  const pct = job.progress_pct || 0;
  document.getElementById("job-pct").textContent = pct + "% · " + job.status;
  document.getElementById("job-bar").style.width = pct + "%";
  const iconMap = {{ pending: "⏳", running: "🔄", done: "✅", skipped: "⏭️", failed: "❌", cancelled: "⛔" }};
  document.getElementById("job-steps").innerHTML = (job.steps || []).map(st => `
    <div class="step-item"><span>${{iconMap[st.status] || "•"}}</span><span>[${{st.index}}] ${{esc(st.description)}}</span></div>
  `).join("");
  const logEl = document.getElementById("job-log");
  logEl.textContent = (job.logs || []).join("\\n");
  logEl.scrollTop = logEl.scrollHeight;

  const head = document.getElementById("job-headline");
  const runBtn = document.getElementById("btn-run-setup");
  const cancelBtn = document.getElementById("btn-cancel-setup");
  const sbBtn = document.getElementById("btn-goto-sandbox");

  if (job.status === "running") {{
    head.textContent = LANG === "zh" ? "正在执行安装与配置..." : "Running setup...";
    runBtn.disabled = true;
    cancelBtn.style.display = "inline-block";
    sbBtn.style.display = "none";
  }} else {{
    runBtn.disabled = false;
    cancelBtn.style.display = "none";
    activeJobId = null;
    if (jobTimer) {{ clearInterval(jobTimer); jobTimer = null; }}
    if (job.status === "succeeded") {{
      head.textContent = LANG === "zh"
        ? "安装完成 ✓" + (job.backup_id ? "（已存回滚快照 " + job.backup_id + "）" : "")
        : "Setup succeeded ✓";
      sbBtn.style.display = "inline-block";
      loadDoctor();
    }} else {{
      head.textContent = (LANG === "zh" ? "安装未完成：" : "Setup ended: ") + (job.error || job.status);
    }}
  }}
}}

async function pollJob(jobId) {{
  try {{
    const job = await api("/api/setup/job/" + encodeURIComponent(jobId));
    renderJobState(job);
  }} catch (e) {{
    document.getElementById("setup-status").textContent = "Poll error: " + e.message;
    if (jobTimer) {{ clearInterval(jobTimer); jobTimer = null; }}
  }}
}}

document.getElementById("btn-run-setup").addEventListener("click", async () => {{
  const payload = {{
    framework: document.getElementById("sel-fw").value,
    engine: document.getElementById("sel-eng").value,
    rime_dict: document.getElementById("sel-dict").value,
    schema: document.getElementById("sel-schema").value,
    mirror: document.getElementById("inp-mirror").value.trim() || "auto",
    with_grammar: document.getElementById("chk-gram").checked,
    apply_post_fix: document.getElementById("chk-postfix").checked,
    lang: LANG,
  }};
  const st = document.getElementById("setup-status");
  st.textContent = LANG === "zh" ? "正在启动图形化安装任务..." : "Starting setup job...";
  try {{
    const data = await api("/api/setup/start", "POST", payload);
    activeJobId = data.job_id;
    renderJobState(data.job);
    if (jobTimer) clearInterval(jobTimer);
    jobTimer = setInterval(() => {{ if (activeJobId) pollJob(activeJobId); }}, 600);
  }} catch (e) {{
    st.textContent = "Error: " + e.message;
  }}
}});

document.getElementById("btn-cancel-setup").addEventListener("click", async () => {{
  if (!activeJobId) return;
  try {{
    await api("/api/setup/cancel/" + encodeURIComponent(activeJobId), "POST", {{}});
  }} catch (_) {{}}
}});

// Live IME typing sandbox telemetry
let sbCompCount = 0;
const sbInput = document.getElementById("sb-input");
const sbState = document.getElementById("sb-ime-state");
const sbCompEl = document.getElementById("sb-comp-count");
const sbPreeditEl = document.getElementById("sb-preedit");
const sbCjkEl = document.getElementById("sb-cjk-count");
const sbKeyEl = document.getElementById("sb-last-key");
function updateSandboxStats() {{
  const val = sbInput.value || "";
  const cjk = (val.match(/[\u4e00-\u9fff]/g) || []).length;
  sbCjkEl.textContent = cjk + " 字";
  if (cjk > 0) {{
    sbState.className = "pill ok";
    sbState.textContent = "中文输入正常 ✓ (" + cjk + " 字)";
  }}
}}
sbInput.addEventListener("compositionstart", () => {{
  sbState.className = "pill ok";
  sbState.textContent = "IME 候选拼写中...";
}});
sbInput.addEventListener("compositionupdate", (e) => {{
  sbPreeditEl.textContent = e.data || "-";
}});
sbInput.addEventListener("compositionend", (e) => {{
  sbCompCount += 1;
  sbCompEl.textContent = sbCompCount + " 次（最近上屏：" + (e.data || "-") + "）";
  sbPreeditEl.textContent = "-";
  updateSandboxStats();
}});
sbInput.addEventListener("input", updateSandboxStats);
sbInput.addEventListener("keydown", (e) => {{
  const mods = [e.ctrlKey ? "Ctrl" : "", e.altKey ? "Alt" : "", e.metaKey ? "Super" : "", e.shiftKey ? "Shift" : ""].filter(Boolean);
  const keyName = e.key === " " ? "Space" : e.key;
  sbKeyEl.textContent = (mods.length ? mods.join("+") + "+" : "") + keyName;
}});
document.getElementById("btn-sb-clear").addEventListener("click", () => {{
  sbInput.value = "";
  sbCompCount = 0;
  sbCompEl.textContent = "0 次（尚未检测到中文上屏）";
  sbPreeditEl.textContent = "-";
  sbCjkEl.textContent = "0 字";
  sbState.className = "pill";
  sbState.textContent = "等待输入 / Waiting";
  sbInput.focus();
}});

async function runFix(apply) {{
  const st = document.getElementById("fix-status");
  st.textContent = "...";
  try {{
    const data = await api(apply ? "/api/fix/apply" : "/api/fix/preview", "POST", {{ lang: LANG }});
    document.getElementById("fix-diff").textContent = data.diff || "(No changes needed)";
    st.textContent = data.message || "OK";
    if (apply) loadDoctor();
  }} catch (e) {{
    st.textContent = "Error: " + e.message;
  }}
}}
document.getElementById("btn-fix-preview").addEventListener("click", () => runFix(false));
document.getElementById("btn-fix-apply").addEventListener("click", () => runFix(true));

async function runTune(apply) {{
  const pageRaw = document.getElementById("tune-page").value.trim();
  const fuzzyApply = document.getElementById("tune-fuzzy-apply").checked;
  const fuzzyChecked = Array.from(document.querySelectorAll(".fuzzy-chk:checked")).map(el => el.value);
  const payload = {{
    layout: document.getElementById("tune-layout").value || null,
    hotkey: document.getElementById("tune-hotkey").value || null,
    page_size: pageRaw ? Number(pageRaw) : null,
    schema: document.getElementById("tune-schema").value || null,
    hidpi: document.getElementById("tune-hidpi").checked ? true : null,
    shift_behavior: document.getElementById("tune-shift").value || null,
    preedit_mode: document.getElementById("tune-preedit").value || null,
    cloud_pinyin: document.getElementById("tune-cloud-pinyin").value || null,
    smart_punctuation: document.getElementById("tune-smart-punc").checked ? true : null,
    fuzzy: (fuzzyApply || fuzzyChecked.length > 0) ? (fuzzyChecked.length ? fuzzyChecked : ["none"]) : null,
    lang: LANG,
  }};
  const st = document.getElementById("tune-status");
  st.textContent = "...";
  try {{
    const data = await api(apply ? "/api/tune/apply" : "/api/tune/preview", "POST", payload);
    document.getElementById("tune-diff").textContent = data.diff || "(No changes needed)";
    st.textContent = data.message || "OK";
  }} catch (e) {{
    st.textContent = "Error: " + e.message;
  }}
}}
document.getElementById("btn-tune-preview").addEventListener("click", () => runTune(false));
document.getElementById("btn-tune-apply").addEventListener("click", () => runTune(true));

async function loadBackups() {{
  const data = await api("/api/backups");
  const el = document.getElementById("backups-list");
  if (!data.backups.length) {{
    el.innerHTML = `<p class="sub">暂无备份快照 / No snapshots yet.</p>`;
    return;
  }}
  el.innerHTML = data.backups.map(b => `
    <div class="finding" style="display:flex;justify-content:space-between;align-items:center;gap:12px;">
      <div><strong>${{esc(b.backup_id)}}</strong> <span class="sub">(${{b.entry_count}} file(s) · ${{esc(b.created_at)}})</span></div>
      <button class="btn warn" data-bid="${{esc(b.backup_id)}}" type="button">恢复此快照</button>
    </div>
  `).join("");
  el.querySelectorAll("button[data-bid]").forEach(btn => {{
    btn.addEventListener("click", async () => {{
      const st = document.getElementById("restore-status");
      try {{
        const r = await api("/api/restore", "POST", {{ backup_id: btn.dataset.bid }});
        st.textContent = "Restored " + r.backup_id + " (" + r.restored.length + " path(s))";
        loadDoctor();
      }} catch (e) {{
        st.textContent = "Error: " + e.message;
      }}
    }});
  }});
}}
document.getElementById("btn-bk-refresh").addEventListener("click", loadBackups);

function renderThemePreviewStyle() {{
  const layout = (document.getElementById("theme-layout-sel") || {{}}).value || "horizontal";
  const fsz = Number((document.getElementById("theme-font-size") || {{}}).value || 13);
  const fval = document.getElementById("theme-font-val");
  if (fval) fval.textContent = String(fsz);
  document.querySelectorAll("#theme-grid .ime-preview").forEach(box => {{
    box.style.fontSize = fsz + "px";
    const cands = box.querySelector(".cands");
    if (cands) {{
      cands.style.flexDirection = layout === "vertical" ? "column" : "row";
      cands.style.alignItems = layout === "vertical" ? "flex-start" : "center";
    }}
  }});
}}
const tlSel = document.getElementById("theme-layout-sel");
const tfRng = document.getElementById("theme-font-size");
if (tlSel) tlSel.addEventListener("change", renderThemePreviewStyle);
if (tfRng) tfRng.addEventListener("input", renderThemePreviewStyle);

async function loadThemes() {{
  const data = await api("/api/themes");
  const grid = document.getElementById("theme-grid");
  grid.innerHTML = (data.themes || []).map(t => {{
    const p = t.palette;
    return `
      <div class="theme-card">
        <div><strong>${{esc(LANG === "zh" ? t.name_zh : t.name_en)}}</strong> <span class="sub">(${{esc(t.theme_id)}})</span></div>
        <div class="sub">${{esc(LANG === "zh" ? t.description_zh : t.description_en)}}</div>
        <div class="ime-preview" style="background:${{esc(p.bg)}};border-color:${{esc(p.border)}};color:${{esc(p.text)}};">
          <div class="pre" style="color:${{esc(p.preedit)}};">ni'hao</div>
          <div class="cands">
            <span class="cand-hi" style="background:${{esc(p.highlight_bg)}};color:${{esc(p.highlight_fg)}};">1. 你好</span>
            <span>2. 拟好</span>
            <span>3. 泥蒿</span>
          </div>
        </div>
        <button class="btn" data-theme="${{esc(t.theme_id)}}" type="button">${{LANG === "zh" ? "一键应用此皮肤" : "Apply Theme"}}</button>
      </div>
    `;
  }}).join("");
  renderThemePreviewStyle();
  grid.querySelectorAll("button[data-theme]").forEach(btn => {{
    btn.addEventListener("click", async () => {{
      const st = document.getElementById("theme-status");
      st.textContent = "...";
      const layout = (document.getElementById("theme-layout-sel") || {{}}).value || "horizontal";
      const fsz = Number((document.getElementById("theme-font-size") || {{}}).value || 13);
      try {{
        const res = await api("/api/theme/apply", "POST", {{
          theme_id: btn.dataset.theme,
          layout,
          font: `Noto Sans CJK SC ${{fsz}}`,
        }});
        st.textContent = res.message || "OK";
        loadStatus();
      }} catch (e) {{
        st.textContent = "Error: " + e.message;
      }}
    }});
  }});
}}

async function loadStatus() {{
  const el = document.getElementById("status-strip");
  if (!el) return;
  try {{
    const st = await api("/api/status");
    const r = st.rime || {{}};
    const items = [
      ["当前激活引擎", st.live_engine || "(未运行)"],
      ["Fcitx5 皮肤", st.fcitx5_theme || "默认"],
      ["Rime 词库与编译", r.exists ? `${{r.family}} / ${{r.schema}} (${{r.compiled ? "已编译" : "未编译"}})` : "未安装"],
      ["自定义词库 / 短语", `${{r.imported_dicts || 0}} 词库 · ${{r.custom_phrases || 0}} 短语`],
    ];
    el.innerHTML = items.map(([k, v]) => `<div class="kv"><div class="k">${{esc(k)}}</div><div class="v">${{esc(v)}}</div></div>`).join("");
  }} catch (_) {{}}
}}

const btnUpdRime = document.getElementById("btn-update-rime");
if (btnUpdRime) {{
  btnUpdRime.addEventListener("click", async () => {{
    const out = document.getElementById("status-update-out");
    btnUpdRime.disabled = true;
    out.textContent = LANG === "zh" ? "正在拉取最新上游词库（自动保护自定义词库与精简配置）..." : "Updating Rime dictionary...";
    try {{
      const res = await api("/api/dict/update", "POST", {{ mirror: "auto" }});
      out.textContent = res.message || "Updated";
      loadStatus();
    }} catch (e) {{
      out.textContent = "Error: " + e.message;
    }} finally {{
      btnUpdRime.disabled = false;
    }}
  }});
}}

async function loadAppsMatrix() {{
  const el = document.getElementById("apps-matrix");
  if (!el) return;
  try {{
    const data = await api("/api/apps?lang=" + LANG);
    const apps = data.apps || [];
    if (!apps.length) {{
      el.innerHTML = `<p class="sub">当前未检测到受追踪的中文敏感桌面应用。</p>`;
      return;
    }}
    el.innerHTML = apps.map(a => {{
      const kindTag = a.is_snap
        ? (a.snap_confinement === "classic" ? "Snap Classic" : "Snap 严格沙箱")
        : a.category.toUpperCase();
      const badge = a.needs_fix
        ? `<span class="badge b-WARN">需修复</span>`
        : `<span class="badge b-OK">已适配</span>`;
      const btn = a.needs_fix
        ? `<button class="btn" data-fix-app="${{esc(a.app_id)}}" type="button">修复此应用</button>`
        : `<span class="sub">无需操作</span>`;
      return `
        <div class="finding" style="display:flex;justify-content:space-between;align-items:center;gap:12px;">
          <div>
            ${{badge}}<strong>${{esc(a.display_name)}}</strong>
            <span class="pill" style="margin-left:6px;">${{esc(kindTag)}}</span>
            <span class="sub" style="margin-left:6px;">${{esc(a.desktop_filename)}}</span>
            ${{a.reason ? `<div class="sub" style="margin-top:3px;">${{esc(a.reason)}}</div>` : ""}}
          </div>
          <div>${{btn}}</div>
        </div>
      `;
    }}).join("");
    el.querySelectorAll("button[data-fix-app]").forEach(btn => {{
      btn.addEventListener("click", async () => {{
        const st = document.getElementById("fix-status");
        btn.disabled = true;
        st.textContent = "...";
        try {{
          const res = await api("/api/apps/fix", "POST", {{ app_id: btn.dataset.fixApp }});
          st.textContent = res.message || "OK";
          loadAppsMatrix();
          loadDoctor();
        }} catch (e) {{
          st.textContent = "Error: " + e.message;
        }} finally {{
          btn.disabled = false;
        }}
      }});
    }});
  }} catch (_) {{}}
}}
const btnAppsRef = document.getElementById("btn-apps-refresh");
if (btnAppsRef) btnAppsRef.addEventListener("click", loadAppsMatrix);

async function loadLive() {{
  const dEl = document.getElementById("live-dbus");
  const aEl = document.getElementById("live-apps");
  if (!dEl || !aEl) return;
  try {{
    const data = await api("/api/live?lang=" + LANG);
    const owners = (data.dbus_owners || []).map(o =>
      `<div class="kv"><div class="k">${{esc(o.bus_name)}}</div><div class="v">${{o.owned ? `PID ${{o.pid}} (${{esc(o.comm || "?")}})` : "未占用"}}</div></div>`
    ).join("");
    const alerts = [].concat(data.dbus_alerts || [], data.systemd_drift || []).map(msg =>
      `<div class="finding"><span class="badge b-WARN">WARN</span>${{esc(msg)}}</div>`
    ).join("");
    dEl.innerHTML = `<div class="grid">${{owners}}</div>${{alerts}}`;
    const apps = data.running_apps || [];
    if (!apps.length) {{
      aEl.innerHTML = `<p class="sub">当前未检测到正在运行的受追踪桌面应用。</p>`;
    }} else {{
      aEl.innerHTML = apps.map(a => {{
        const envTxt = Object.entries(a.env || {{}}).map(([k, v]) => `${{k}}=${{v}}`).join(" ") || "-";
        const issues = (a.issues || []).map(i => `<div style="margin-top:3px;font-size:13px;">→ ${{esc(i)}}</div>`).join("");
        return `
          <div class="finding">
            <div><span class="badge b-${{esc(a.status)}}">${{esc(a.status)}}</span><strong>${{esc(a.display_name)}}</strong>
              <span class="pill" style="margin-left:6px;">PID ${{a.pid}} · ${{esc(a.sandbox)}}</span>
            </div>
            <div class="sub" style="margin-top:3px;">env: <code>${{esc(envTxt)}}</code></div>
            ${{issues}}
          </div>
        `;
      }}).join("");
    }}
  }} catch (e) {{
    dEl.innerHTML = `<p class="sub">Error: ${{esc(e.message)}}</p>`;
  }}
}}
const btnLive = document.getElementById("btn-live-scan");
if (btnLive) btnLive.addEventListener("click", loadLive);

async function readDictPayload(dryRun) {{
  const fileInput = document.getElementById("dict-file");
  const mode = document.getElementById("dict-mode").value;
  const name = document.getElementById("dict-name").value.trim();
  const payload = {{ mode, name, dry_run: dryRun }};
  if (fileInput.files && fileInput.files.length > 0) {{
    const f = fileInput.files[0];
    if (!payload.name) payload.name = f.name.replace(/\\.[^.]+$/, "");
    const buf = await f.arrayBuffer();
    const bytes = new Uint8Array(buf);
    let bin = "";
    for (let i = 0; i < bytes.length; i++) bin += String.fromCharCode(bytes[i]);
    payload.file_b64 = btoa(bin);
    payload.filename = f.name;
  }} else {{
    payload.text = document.getElementById("dict-text").value;
  }}
  return payload;
}}

async function runDictImport(dryRun) {{
  const st = document.getElementById("dict-status");
  const pre = document.getElementById("dict-preview");
  st.textContent = "...";
  try {{
    const payload = await readDictPayload(dryRun);
    const res = await api("/api/dict/import", "POST", payload);
    st.textContent = res.message || "OK";
    pre.textContent = (res.samples || []).map(s => `${{s.word}}\\t${{s.pinyin}}\\t${{s.weight}}`).join("\\n");
    if (!dryRun) loadImportedDicts();
  }} catch (e) {{
    st.textContent = "Error: " + e.message;
    pre.textContent = "";
  }}
}}
document.getElementById("btn-dict-preview").addEventListener("click", () => runDictImport(true));
document.getElementById("btn-dict-apply").addEventListener("click", () => runDictImport(false));

async function loadImportedDicts() {{
  const el = document.getElementById("imported-dicts-list");
  if (!el) return;
  try {{
    const data = await api("/api/dict/list");
    const items = data.dicts || [];
    if (!items.length) {{
      el.innerHTML = `<p class="sub">尚未导入自定义词库。</p>`;
      return;
    }}
    el.innerHTML = items.map(d => `
      <div class="finding" style="display:flex;justify-content:space-between;align-items:center;gap:12px;">
        <div><strong>${{esc(d.slug)}}</strong> <span class="sub">(${{d.entries}} 条 · ${{(d.size_bytes / 1024).toFixed(1)}} KB)</span></div>
        <button class="btn danger" data-rm-dict="${{esc(d.slug)}}" type="button">移除</button>
      </div>
    `).join("");
    el.querySelectorAll("button[data-rm-dict]").forEach(btn => {{
      btn.addEventListener("click", async () => {{
        const st = document.getElementById("dict-status");
        try {{
          const res = await api("/api/dict/remove", "POST", {{ slug: btn.dataset.rmDict }});
          st.textContent = res.message || "Removed";
          loadImportedDicts();
        }} catch (e) {{
          st.textContent = "Error: " + e.message;
        }}
      }});
    }});
  }} catch (_) {{}}
}}
document.getElementById("btn-dict-refresh").addEventListener("click", loadImportedDicts);

async function loadPhrases() {{
  const el = document.getElementById("phrases-list");
  if (!el) return;
  try {{
    const data = await api("/api/phrases");
    const items = data.phrases || [];
    if (!items.length) {{
      el.innerHTML = `<p class="sub">尚未添加个人快捷短语（例：输入 yx 自动展开邮箱）。</p>`;
      return;
    }}
    el.innerHTML = items.map(p => `
      <div class="finding" style="display:flex;justify-content:space-between;align-items:center;gap:12px;">
        <div><code>${{esc(p.code)}}</code> → <strong>${{esc(p.text)}}</strong> <span class="sub">(权重 ${{p.weight}})</span></div>
        <button class="btn danger" data-ph-code="${{esc(p.code)}}" data-ph-text="${{esc(p.text)}}" type="button">删除</button>
      </div>
    `).join("");
    el.querySelectorAll("button[data-ph-code]").forEach(btn => {{
      btn.addEventListener("click", async () => {{
        const st = document.getElementById("ph-status");
        try {{
          const res = await api("/api/phrases/remove", "POST", {{ code: btn.dataset.phCode, text: btn.dataset.phText }});
          st.textContent = res.message || "OK";
          loadPhrases();
        }} catch (e) {{
          st.textContent = "Error: " + e.message;
        }}
      }});
    }});
  }} catch (_) {{}}
}}
document.getElementById("btn-ph-add").addEventListener("click", async () => {{
  const st = document.getElementById("ph-status");
  const code = document.getElementById("ph-code").value.trim();
  const text = document.getElementById("ph-text").value.trim();
  const weight = Number(document.getElementById("ph-weight").value || 100);
  st.textContent = "...";
  try {{
    const res = await api("/api/phrases/add", "POST", {{ code, text, weight }});
    st.textContent = res.message || "OK";
    document.getElementById("ph-code").value = "";
    document.getElementById("ph-text").value = "";
    loadPhrases();
  }} catch (e) {{
    st.textContent = "Error: " + e.message;
  }}
}});

document.getElementById("btn-bundle-export").addEventListener("click", async () => {{
  const st = document.getElementById("bundle-status");
  const out = document.getElementById("bundle-output");
  st.textContent = "...";
  try {{
    const syncRime = Boolean(document.getElementById("bundle-sync-rime")?.checked);
    const res = await api("/api/bundle/export", "POST", {{ sync_rime: syncRime }});
    st.textContent = res.message || "OK";
    out.textContent = (res.files || []).join("\\n");
    const bin = atob(res.archive_b64);
    const arr = new Uint8Array(bin.length);
    for (let i = 0; i < bin.length; i++) arr[i] = bin.charCodeAt(i);
    const blob = new Blob([arr], {{ type: "application/gzip" }});
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob);
    a.download = res.filename || "imedoc-bundle.tar.gz";
    a.click();
    setTimeout(() => URL.revokeObjectURL(a.href), 2000);
  }} catch (e) {{
    st.textContent = "Error: " + e.message;
    out.textContent = "";
  }}
}});

async function runBundleImport(dryRun) {{
  const fileEl = document.getElementById("bundle-file");
  const st = document.getElementById("bundle-status");
  const out = document.getElementById("bundle-output");
  if (!fileEl.files || !fileEl.files.length) {{
    st.textContent = LANG === "zh" ? "请先选择一个 .tar.gz 配置包文件。" : "Select a .tar.gz bundle first.";
    return;
  }}
  st.textContent = "...";
  try {{
    const buf = await fileEl.files[0].arrayBuffer();
    const bytes = new Uint8Array(buf);
    let bin = "";
    for (let i = 0; i < bytes.length; i++) bin += String.fromCharCode(bytes[i]);
    const res = await api("/api/bundle/import", "POST", {{ archive_b64: btoa(bin), dry_run: dryRun }});
    st.textContent = res.message || "OK";
    out.textContent = (res.files || []).join("\\n");
    if (!dryRun) {{ loadBackups(); loadDoctor(); }}
  }} catch (e) {{
    st.textContent = "Error: " + e.message;
    out.textContent = "";
  }}
}}
document.getElementById("btn-bundle-inspect").addEventListener("click", () => runBundleImport(true));
document.getElementById("btn-bundle-import").addEventListener("click", () => runBundleImport(false));

syncSetupVisibility();
loadDoctor();
loadStatus();
loadAppsMatrix();
loadLive();
previewSetup();
loadThemes();
</script>
</body>
</html>
"""


def create_ui_server(
    probe: SystemProbe,
    *,
    host: str = "127.0.0.1",
    port: int = 0,
    lang: str = "zh",
    job_manager: SetupJobManager | None = None,
) -> tuple[ThreadingHTTPServer, str]:
    """Create a loopback-only HTTP server and return (server, csrf_token)."""
    if host not in {"127.0.0.1", "localhost", "::1"}:
        raise ValueError(f"Refusing to bind imedoc ui to non-loopback host '{host}'. Use 127.0.0.1.")
    token = secrets.token_urlsafe(24)
    html_bytes = render_ui_html(token, lang=lang).encode("utf-8")
    jobs = job_manager or SetupJobManager()

    class ImedocUIHandler(BaseHTTPRequestHandler):
        def log_message(self, format: str, *args: Any) -> None:
            return

        def _send_headers(self, status: int, content_type: str, length: int) -> None:
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(length))
            self.send_header("Content-Security-Policy", CSP_HEADER)
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("X-Frame-Options", "DENY")
            self.send_header("Cache-Control", "no-store")
            self.end_headers()

        def _safe_write(self, data: bytes) -> None:
            try:
                self.wfile.write(data)
            except (BrokenPipeError, ConnectionResetError):
                pass

        def _send_json(self, status: int, data: dict[str, Any]) -> None:
            body = json.dumps(data, ensure_ascii=False).encode("utf-8")
            self._send_headers(status, "application/json; charset=utf-8", len(body))
            self._safe_write(body)

        def _check_csrf(self) -> bool:
            got = self.headers.get("X-Imedoc-Token", "")
            return bool(got) and hmac.compare_digest(got, token)

        def _read_json_body(self, max_bytes: int = 65536) -> dict[str, Any]:
            raw_len = int(self.headers.get("Content-Length") or "0")
            if raw_len <= 0 or raw_len > max_bytes:
                return {}
            raw = self.rfile.read(raw_len)
            parsed = json.loads(raw.decode("utf-8"))
            return parsed if isinstance(parsed, dict) else {}

        def do_GET(self) -> None:
            path, _, query = self.path.partition("?")
            req_lang = "en" if "lang=en" in query else ("zh" if "lang=zh" in query else lang)
            if path == "/favicon.ico":
                self._send_headers(HTTPStatus.NO_CONTENT, "image/x-icon", 0)
                return
            if path == "/":
                self._send_headers(HTTPStatus.OK, "text/html; charset=utf-8", len(html_bytes))
                self._safe_write(html_bytes)
                return
            if path == "/api/status":
                snap = probe.collect()
                self._send_json(HTTPStatus.OK, collect_status(snap, probe_live=True))
                return
            if path == "/api/live":
                snap = probe.collect()
                self._send_json(HTTPStatus.OK, collect_live_inspection(snap).to_dict(lang=req_lang))
                return
            if path == "/api/apps":
                snap = probe.collect()
                pending_actions = plan_fixes(
                    snap,
                    include_env=False,
                    include_autostart=False,
                    include_profile=False,
                    include_behavior=False,
                )
                pending_by_fname = {a.target_path.name: a for a in pending_actions}
                rows = []
                for a in snap.installed_apps:
                    act = pending_by_fname.get(a.desktop_filename)
                    rows.append(
                        {
                            "app_id": a.app_id,
                            "display_name": a.display_name,
                            "category": a.category,
                            "desktop_filename": a.desktop_filename,
                            "is_snap": a.is_snap,
                            "snap_confinement": a.snap_confinement,
                            "overridden": a.user_path is not None,
                            "needs_fix": act is not None,
                            "reason": (act.description_zh if req_lang == "zh" else act.description_en) if act is not None else "",
                        }
                    )
                self._send_json(HTTPStatus.OK, {"apps": rows})
                return
            if path == "/api/doctor":
                snap = probe.collect()
                findings = run_diagnostics(snap)
                rec_id, _, _ = recommend_preset(snap)
                self._send_json(
                    HTTPStatus.OK,
                    {
                        "version": __version__,
                        "recommended": rec_id,
                        "desktop_entry_installed": is_desktop_entry_installed(home_dir=probe.home_dir),
                        "gui_pkexec_available": has_gui_pkexec(),
                        "snapshot": snap.to_dict(),
                        "findings": [f.to_dict(lang=req_lang) for f in findings],
                    },
                )
                return
            if path.startswith("/api/setup/job/"):
                jid = path[len("/api/setup/job/") :].strip("/")
                job_dict = jobs.get_job(jid)
                if job_dict is None:
                    self._send_json(HTTPStatus.NOT_FOUND, {"error": f"Unknown job: {jid}"})
                    return
                self._send_json(HTTPStatus.OK, job_dict)
                return
            if path == "/api/doctor.html":
                snap = probe.collect()
                findings = run_diagnostics(snap)
                doc_bytes = render_doctor_html(snap, findings, lang=req_lang).encode("utf-8")
                self._send_headers(HTTPStatus.OK, "text/html; charset=utf-8", len(doc_bytes))
                self.wfile.write(doc_bytes)
                return
            if path == "/api/themes":
                self._send_json(HTTPStatus.OK, {"themes": [p.to_dict() for p in THEMES.values()]})
                return
            if path == "/api/dict/list":
                snap = probe.collect()
                self._send_json(HTTPStatus.OK, {"dicts": list_imported_dicts(snap)})
                return
            if path == "/api/phrases":
                snap = probe.collect()
                self._send_json(HTTPStatus.OK, {"phrases": [p.to_dict() for p in list_custom_phrases(snap)]})
                return
            if path == "/api/backups":
                items = list_backups(home_dir=probe.home_dir)
                self._send_json(
                    HTTPStatus.OK,
                    {
                        "backups": [
                            {
                                "backup_id": it.get("backup_id", ""),
                                "created_at": it.get("created_at", ""),
                                "entry_count": len(it.get("entries", [])),
                            }
                            for it in items
                        ]
                    },
                )
                return
            self._send_json(HTTPStatus.NOT_FOUND, {"error": "Not found"})

        def do_POST(self) -> None:
            if not self._check_csrf():
                self._send_json(HTTPStatus.FORBIDDEN, {"error": "Missing or invalid X-Imedoc-Token"})
                return
            path = self.path.partition("?")[0]
            try:
                large_limit = path in {"/api/dict/import", "/api/bundle/import"}
                body = self._read_json_body(max_bytes=8 * 1024 * 1024 if large_limit else 65536)
            except (ValueError, UnicodeDecodeError) as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"error": f"Invalid JSON: {exc}"})
                return

            req_lang = "en" if body.get("lang") == "en" else lang

            if path == "/api/setup/start":
                try:
                    job, _ = jobs.start_setup_job(
                        probe,
                        framework=body.get("framework") or None,
                        engine=body.get("engine") or None,
                        rime_dict=body.get("rime_dict") or None,
                        schema=body.get("schema") or None,
                        mirror=body.get("mirror") or None,
                        with_grammar=bool(body.get("with_grammar")),
                        apply_post_fix=bool(body.get("apply_post_fix", True)),
                        lang=req_lang,
                    )
                except RuntimeError as exc:
                    self._send_json(HTTPStatus.CONFLICT, {"error": str(exc)})
                    return
                except (PermissionError, ValueError) as exc:
                    self._send_json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})
                    return
                self._send_json(HTTPStatus.OK, {"job_id": job.job_id, "job": job.to_dict()})
                return

            if path.startswith("/api/setup/cancel/"):
                jid = path[len("/api/setup/cancel/") :].strip("/")
                ok = jobs.cancel_job(jid)
                self._send_json(HTTPStatus.OK if ok else HTTPStatus.NOT_FOUND, {"cancelled": ok, "job_id": jid})
                return

            if path == "/api/bundle/export":
                sync_rime = bool(body.get("sync_rime"))
                with tempfile.TemporaryDirectory() as td:
                    out_file = Path(td) / "imedoc-bundle.tar.gz"
                    try:
                        _, entries = export_bundle(out_file, home_dir=probe.home_dir, sync_rime=sync_rime)
                    except ValueError as exc:
                        self._send_json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})
                        return
                    raw = out_file.read_bytes()
                ts = datetime.now(timezone.utc).strftime("%Y%m%d")
                self._send_json(
                    HTTPStatus.OK,
                    {
                        "filename": f"imedoc-bundle-{ts}.tar.gz",
                        "file_count": len(entries),
                        "files": [e.relpath for e in entries],
                        "archive_b64": base64.b64encode(raw).decode("ascii"),
                        "message": f"已打包 {len(entries)} 个个人配置文件（{len(raw) / 1024.0:.1f} KB，含 SHA-256 清单）",
                    },
                )
                return

            if path == "/api/bundle/import":
                b64 = str(body.get("archive_b64") or "").strip()
                dry_run = bool(body.get("dry_run"))
                if not b64:
                    self._send_json(HTTPStatus.BAD_REQUEST, {"error": "archive_b64 is required"})
                    return
                try:
                    raw = base64.b64decode(b64)
                except ValueError as exc:
                    self._send_json(HTTPStatus.BAD_REQUEST, {"error": f"Invalid base64: {exc}"})
                    return
                with tempfile.TemporaryDirectory() as td:
                    arc = Path(td) / "upload.tar.gz"
                    arc.write_bytes(raw)
                    try:
                        manifest, verified = inspect_bundle(arc)
                        if dry_run:
                            self._send_json(
                                HTTPStatus.OK,
                                {
                                    "dry_run": True,
                                    "file_count": len(verified),
                                    "files": sorted(verified),
                                    "message": f"SHA-256 校验通过（imedoc v{manifest.get('imedoc_version')}，共 {len(verified)} 个文件）",
                                },
                            )
                            return
                        bid, written = import_bundle(arc, home_dir=probe.home_dir, dry_run=False, reload_runtime=True)
                    except (FileNotFoundError, ValueError) as exc:
                        self._send_json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})
                        return
                self._send_json(
                    HTTPStatus.OK,
                    {
                        "dry_run": False,
                        "backup_id": bid,
                        "file_count": len(written),
                        "files": [str(p) for p in written],
                        "message": f"已无损导入 {len(written)} 个配置文件（原机快照：{bid}）",
                    },
                )
                return

            if path == "/api/theme/apply":
                snap = probe.collect()
                theme_id = str(body.get("theme_id") or "").strip()
                try:
                    preset, actions = plan_theme_actions(
                        snap,
                        theme_id,
                        font=(body.get("font") or None),
                        layout=(body.get("layout") or None),
                    )
                except ValueError as exc:
                    self._send_json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})
                    return
                if not actions:
                    self._send_json(HTTPStatus.OK, {"message": f"Theme {preset.fcitx5_theme_name} is already active."})
                    return
                bid, _, written = apply_fixes(actions, home_dir=snap.home_dir, tag="theme")
                if snap.home_dir.resolve() == Path.home().resolve() and shutil.which("fcitx5-remote"):
                    subprocess.run(["fcitx5-remote", "-r"], capture_output=True, timeout=3.0, check=False)
                self._send_json(
                    HTTPStatus.OK,
                    {
                        "theme_id": preset.theme_id,
                        "backup_id": bid,
                        "written_count": len(written),
                        "message": f"已应用皮肤「{preset.name_zh}」({preset.fcitx5_theme_name})，快照：{bid}",
                    },
                )
                return

            if path == "/api/apps/fix":
                snap = probe.collect()
                app_id = str(body.get("app_id") or "").strip()
                if not app_id:
                    self._send_json(HTTPStatus.BAD_REQUEST, {"error": "app_id is required"})
                    return
                actions = plan_fixes(
                    snap,
                    include_env=False,
                    include_autostart=False,
                    include_profile=False,
                    include_behavior=False,
                    only_apps={app_id},
                )
                if not actions:
                    self._send_json(HTTPStatus.OK, {"written_count": 0, "message": f"{app_id} 已适配，无需修复。"})
                    return
                bid, _, written = apply_fixes(actions, home_dir=snap.home_dir, tag=f"fix-{app_id}")
                self._send_json(
                    HTTPStatus.OK,
                    {
                        "app_id": app_id,
                        "backup_id": bid,
                        "written_count": len(written),
                        "message": f"已修复 {app_id}（{len(written)} 项覆盖，回滚快照：{bid}）",
                    },
                )
                return

            if path == "/api/dict/update":
                snap = probe.collect()
                fw = snap.active_framework if snap.active_framework in {"fcitx5", "ibus"} else "fcitx5"
                rdir = rime_user_dir(fw, snap.home_dir)
                if not (rdir / ".git").is_dir():
                    self._send_json(
                        HTTPStatus.BAD_REQUEST,
                        {"error": f"未找到 Git 管理的 Rime 词库目录：{rdir}（请先安装雾凇/万象/白霜词库）。"},
                    )
                    return
                try:
                    logs = update_rime_dictionary(
                        rdir,
                        home_dir=snap.home_dir,
                        mirror=(body.get("mirror") or "auto"),
                    )
                except (FileNotFoundError, RuntimeError) as exc:
                    self._send_json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})
                    return
                self._send_json(
                    HTTPStatus.OK,
                    {"logs": logs, "message": logs[-1] if logs else "Rime 词库已更新。"},
                )
                return

            if path == "/api/phrases/add":
                snap = probe.collect()
                code = str(body.get("code") or "").strip()
                text = str(body.get("text") or "").strip()
                try:
                    weight = int(body.get("weight") or 100)
                    bid, _, entry = add_custom_phrase(snap, code, text, weight=weight)
                except (TypeError, ValueError) as exc:
                    self._send_json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})
                    return
                redeploy_rime_if_available(snap.active_framework, snap.home_dir)
                self._send_json(
                    HTTPStatus.OK,
                    {
                        "phrase": entry.to_dict(),
                        "backup_id": bid,
                        "message": f"已添加短语：{entry.code} → {entry.text}（快照：{bid}）",
                    },
                )
                return

            if path == "/api/phrases/remove":
                snap = probe.collect()
                code = str(body.get("code") or "").strip()
                text = body.get("text")
                try:
                    bid, _, cnt = remove_custom_phrase(snap, code, text=str(text) if text else None)
                except (FileNotFoundError, ValueError) as exc:
                    self._send_json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})
                    return
                redeploy_rime_if_available(snap.active_framework, snap.home_dir)
                self._send_json(
                    HTTPStatus.OK,
                    {"removed_count": cnt, "backup_id": bid, "message": f"已移除 {cnt} 条短语（快照：{bid}）"},
                )
                return

            if path == "/api/dict/remove":
                snap = probe.collect()
                slug = str(body.get("slug") or "").strip()
                if not slug:
                    self._send_json(HTTPStatus.BAD_REQUEST, {"error": "slug is required"})
                    return
                try:
                    bid, removed_path = remove_imported_dict(snap, slug)
                except (FileNotFoundError, ValueError) as exc:
                    self._send_json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})
                    return
                redeploy_rime_if_available(snap.active_framework, snap.home_dir)
                self._send_json(
                    HTTPStatus.OK,
                    {
                        "removed": removed_path.name,
                        "backup_id": bid,
                        "message": f"已移除词库 {removed_path.name}（回滚快照：{bid}）",
                    },
                )
                return

            if path == "/api/dict/import":
                snap = probe.collect()
                mode = str(body.get("mode") or "dict").strip()
                name = str(body.get("name") or "").strip() or "user_import"
                dry_run = bool(body.get("dry_run"))
                try:
                    if body.get("file_b64"):
                        raw_bytes = base64.b64decode(str(body["file_b64"]))
                        fname = str(body.get("filename") or "")
                        parsed = parse_dictionary_bytes(raw_bytes, filename=fname, fallback_name=name)
                    else:
                        text_in = str(body.get("text") or "")
                        parsed = parse_text_dict(text_in, name=name)
                    samples = [{"word": e.word, "pinyin": e.pinyin, "weight": e.weight} for e in parsed.entries[:25]]
                    if mode == "fcitx5-pinyin":
                        slug, dest_path, count, bid = import_fcitx5_pinyin_dict(
                            snap, parsed, table_name=name, dry_run=dry_run
                        )
                        if not dry_run and snap.home_dir.resolve() == Path.home().resolve() and shutil.which("fcitx5-remote"):
                            subprocess.run(["fcitx5-remote", "-r"], capture_output=True, timeout=3.0, check=False)
                        self._send_json(
                            HTTPStatus.OK,
                            {
                                "table_name": slug,
                                "target": "fcitx5-pinyin",
                                "entry_count": count,
                                "source_format": parsed.source_format,
                                "backup_id": bid,
                                "dest_path": str(dest_path),
                                "samples": samples,
                                "message": (
                                    f"解析预览：{count} 条有效拼音词条（将编译至 Fcitx5 拼音 {dest_path.name}）"
                                    if dry_run
                                    else f"已编译导入 {count} 条词库至 Fcitx5 内置拼音 {dest_path.name}（快照：{bid}）"
                                ),
                            },
                        )
                        return
                    slug, actions = plan_dict_import(snap, parsed, table_name=name, mode=mode)
                except (RuntimeError, ValueError) as exc:
                    self._send_json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})
                    return

                if dry_run or not actions:
                    self._send_json(
                        HTTPStatus.OK,
                        {
                            "table_name": slug,
                            "entry_count": len(parsed.entries),
                            "source_format": parsed.source_format,
                            "samples": samples,
                            "message": f"解析预览：{len(parsed.entries)} 条去重词条（格式 {parsed.source_format} -> {slug}）",
                        },
                    )
                    return

                bid, _, written = apply_fixes(actions, home_dir=snap.home_dir, tag="import-dict")
                redeploy_rime_if_available(snap.active_framework, snap.home_dir)
                self._send_json(
                    HTTPStatus.OK,
                    {
                        "table_name": slug,
                        "entry_count": len(parsed.entries),
                        "source_format": parsed.source_format,
                        "backup_id": bid,
                        "written_count": len(written),
                        "samples": samples,
                        "message": f"已导入 {len(parsed.entries)} 条词库至 {slug}（快照：{bid}）",
                    },
                )
                return

            if path == "/api/desktop-entry":
                action = str(body.get("action") or "install").strip().lower()
                if action == "remove":
                    removed = remove_user_desktop_entry(home_dir=probe.home_dir, refresh_cache=False)
                    self._send_json(
                        HTTPStatus.OK,
                        {
                            "installed": is_desktop_entry_installed(home_dir=probe.home_dir),
                            "removed": [str(p) for p in removed],
                        },
                    )
                    return
                desktop_path, icon_path = install_user_desktop_entry(home_dir=probe.home_dir, refresh_cache=False)
                self._send_json(
                    HTTPStatus.OK,
                    {
                        "installed": True,
                        "desktop_path": str(desktop_path),
                        "icon_path": str(icon_path),
                    },
                )
                return

            if path == "/api/mirror/probe":
                best_mirror, probe_results = probe_best_mirror(timeout=3.0)
                self._send_json(
                    HTTPStatus.OK,
                    {
                        "best_mirror": best_mirror or "",
                        "results": [
                            {"mirror": m, "ok": ok, "latency_ms": ms}
                            for m, ok, ms in probe_results
                        ],
                    },
                )
                return

            if path == "/api/setup/plan":
                snap = probe.collect()
                try:
                    preset, steps = build_setup_plan(
                        snap,
                        framework=body.get("framework") or None,
                        engine=body.get("engine") or None,
                        rime_dict=(body.get("rime_dict") or None) if (body.get("engine") or "rime") == "rime" else None,
                        schema=(body.get("schema") or None) if (body.get("engine") or "rime") == "rime" else None,
                        mirror=body.get("mirror") or None,
                        with_grammar=bool(body.get("with_grammar")) and (body.get("engine") or "rime") == "rime",
                    )
                except ValueError as exc:
                    self._send_json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})
                    return
                self._send_json(
                    HTTPStatus.OK,
                    {
                        "preset_id": preset.preset_id,
                        "step_count": len(steps),
                        "cli_command": _build_cli_command(body),
                        "rendered": render_setup_plan(preset, steps, lang=req_lang),
                    },
                )
                return

            if path in {"/api/fix/preview", "/api/fix/apply"}:
                snap = probe.collect()
                actions = plan_fixes(snap)
                gnome_changed, gnome_cmd = apply_gnome_input_sources(snap, snap.active_framework, dry_run=True)
                diff_txt = format_diff_preview(actions, lang=req_lang) if actions else ""
                if gnome_changed:
                    diff_txt = (diff_txt + f"\n$ {gnome_cmd}").strip()
                if path == "/api/fix/preview" or (not actions and not gnome_changed):
                    self._send_json(
                        HTTPStatus.OK,
                        {
                            "diff": diff_txt,
                            "action_count": len(actions) + (1 if gnome_changed else 0),
                            "message": f"Preview: {len(actions)} file change(s)" if actions or gnome_changed else "No fixes needed.",
                        },
                    )
                    return
                gs_backup = (
                    snapshot_gsettings_keys([("org.gnome.desktop.input-sources", "sources")])
                    if gnome_changed
                    else None
                )
                bid, _, written = apply_fixes(actions, home_dir=snap.home_dir, gsettings_entries=gs_backup)
                if gnome_changed:
                    apply_gnome_input_sources(snap, snap.active_framework, dry_run=False)
                self._send_json(
                    HTTPStatus.OK,
                    {
                        "diff": diff_txt,
                        "backup_id": bid,
                        "written_count": len(written),
                        "message": f"Applied {len(written)} fix(es); backup snapshot: {bid}",
                    },
                )
                return

            if path in {"/api/tune/preview", "/api/tune/apply"}:
                snap = probe.collect()
                page_size = body.get("page_size")
                if page_size is not None:
                    try:
                        page_size = int(page_size)
                        if not (3 <= page_size <= 10):
                            raise ValueError("page_size must be between 3 and 10")
                    except (TypeError, ValueError) as exc:
                        self._send_json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})
                        return
                try:
                    actions = plan_tune_actions(
                        snap,
                        layout=body.get("layout") or None,
                        hotkey=body.get("hotkey") or None,
                        per_screen_dpi=body.get("hidpi"),
                        page_size=page_size,
                        schema=body.get("schema") or None,
                        fuzzy=body.get("fuzzy"),
                        shift_behavior=body.get("shift_behavior") or None,
                        preedit_mode=body.get("preedit_mode") or None,
                        smart_punctuation=body.get("smart_punctuation"),
                        cloud_pinyin=body.get("cloud_pinyin") or None,
                    )
                    ibus_gs = plan_ibus_gsettings_tune(snap, hotkey=body.get("hotkey") or None)
                except ValueError as exc:
                    self._send_json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})
                    return
                diff_txt = format_diff_preview(actions, lang=req_lang) if actions else ""
                if ibus_gs:
                    gs_lines = "\n".join(f"$ gsettings set {s} {k} {v}" for s, k, v in ibus_gs)
                    diff_txt = (diff_txt + "\n" + gs_lines).strip()
                if path == "/api/tune/preview" or (not actions and not ibus_gs):
                    self._send_json(
                        HTTPStatus.OK,
                        {
                            "diff": diff_txt,
                            "action_count": len(actions) + len(ibus_gs),
                            "message": f"Preview: {len(actions) + len(ibus_gs)} tune change(s)" if actions or ibus_gs else "No tune changes.",
                        },
                    )
                    return
                gs_backup = snapshot_gsettings_keys([(s, k) for s, k, _ in ibus_gs]) if ibus_gs else None
                bid, _, written = apply_fixes(actions, home_dir=snap.home_dir, tag="tune", gsettings_entries=gs_backup)
                if ibus_gs and shutil.which("gsettings"):
                    for s, k, v in ibus_gs:
                        subprocess.run(["gsettings", "set", s, k, v], check=False)
                if any(a.category == "rime" for a in actions):
                    redeploy_rime_if_available(snap.active_framework, snap.home_dir)
                self._send_json(
                    HTTPStatus.OK,
                    {
                        "diff": diff_txt,
                        "backup_id": bid,
                        "written_count": len(written),
                        "message": f"Applied {len(written)} tune change(s); backup snapshot: {bid}",
                    },
                )
                return

            if path == "/api/restore":
                bid = str(body.get("backup_id") or "").strip()
                if not bid:
                    self._send_json(HTTPStatus.BAD_REQUEST, {"error": "backup_id is required"})
                    return
                try:
                    restored_id, restored = restore_backup(bid, home_dir=probe.home_dir, reload_runtime=True)
                except (FileNotFoundError, ValueError) as exc:
                    self._send_json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})
                    return
                self._send_json(
                    HTTPStatus.OK,
                    {"backup_id": restored_id, "restored": [str(p) for p in restored]},
                )
                return

            self._send_json(HTTPStatus.NOT_FOUND, {"error": "Not found"})

    server = ThreadingHTTPServer((host, port), ImedocUIHandler)
    return server, token


def serve_ui(
    probe: SystemProbe,
    *,
    host: str = "127.0.0.1",
    port: int = 0,
    lang: str = "zh",
    open_browser: bool = True,
) -> int:
    """Start the local Web UI until interrupted with Ctrl+C."""
    server, _ = create_ui_server(probe, host=host, port=port, lang=lang)
    bound_port = server.server_address[1]
    url = f"http://{host}:{bound_port}/"
    msg = (
        f"imedoc 本地可视化界面已启动：{url}\n按 Ctrl+C 退出（仅监听本机回环地址，零外网请求）。"
        if lang == "zh"
        else f"imedoc local Web UI running at: {url}\nPress Ctrl+C to stop (loopback-only, zero external requests)."
    )
    print(msg, flush=True)
    if open_browser:
        webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
    return 0
