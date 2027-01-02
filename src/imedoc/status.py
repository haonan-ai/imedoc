"""Fast one-screen runtime status dashboard (`imedoc status`)."""

from __future__ import annotations

import re
import shutil
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from . import __version__
from .backup import list_backups
from .desktop_entry import is_desktop_entry_installed
from .dict_import import list_imported_dicts
from .models import SystemSnapshot
from .phrases import list_custom_phrases
from .setup_flow import rime_user_dir
from .tuner import (
    FCITX5_FUZZY_KEY_MAP,
    FUZZY_PINYIN_RULES,
    HOTKEY_MAP,
    detect_rime_dict_family,
)


def _probe_live_engine(framework: str) -> str:
    """Query the currently active IME engine non-blockingly (<1.5s timeout)."""
    try:
        if framework == "fcitx5" and shutil.which("fcitx5-remote"):
            proc = subprocess.run(
                ["fcitx5-remote", "-n"],
                capture_output=True,
                text=True,
                timeout=1.5,
                check=False,
            )
            if proc.returncode == 0 and proc.stdout.strip():
                return proc.stdout.strip()
        elif framework == "ibus" and shutil.which("ibus"):
            proc = subprocess.run(
                ["ibus", "engine"],
                capture_output=True,
                text=True,
                timeout=1.5,
                check=False,
            )
            if proc.returncode == 0 and proc.stdout.strip():
                return proc.stdout.strip()
    except (OSError, subprocess.SubprocessError):
        pass
    return ""


def _read_active_fcitx5_theme(home_dir: Path) -> str:
    ui_conf = home_dir / ".config/fcitx5/conf/classicui.conf"
    if not ui_conf.is_file():
        return ""
    for line in ui_conf.read_text(encoding="utf-8", errors="replace").splitlines():
        s = line.strip()
        if s.startswith("Theme="):
            val = s.split("=", 1)[1].strip()
            if len(val) >= 2 and val[0] == '"' and val[-1] == '"':
                val = val[1:-1]
            return val
    return ""


def _read_active_rime_schema(rime_dir: Path, family: str) -> str:
    dc = rime_dir / "default.custom.yaml"
    if dc.is_file():
        m = re.search(r"schema:\s*([A-Za-z0-9_]+)", dc.read_text(encoding="utf-8", errors="replace"))
        if m:
            return m.group(1)
    return {"wanxiang": "wanxiang", "rime-frost": "rime_frost"}.get(family, "rime_ice")


def _rime_build_status(rime_dir: Path) -> tuple[bool, str]:
    bdir = rime_dir / "build"
    if not bdir.is_dir():
        return False, ""
    yamls = [p for p in bdir.iterdir() if p.is_file() and p.suffix == ".yaml"]
    if not yamls:
        return False, ""
    latest_mtime = max(p.stat().st_mtime for p in yamls)
    ts = datetime.fromtimestamp(latest_mtime, tz=timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    return True, ts


def _parse_flat_ini(path: Path) -> dict[str, str]:
    if not path.is_file():
        return {}
    out: dict[str, str] = {}
    for raw in path.read_text(encoding="utf-8", errors="replace").splitlines():
        s = raw.strip()
        if not s or s.startswith("#"):
            continue
        if s.startswith("[") and s.endswith("]"):
            break
        if "=" in s:
            k, v = s.split("=", 1)
            val = v.strip()
            if len(val) >= 2 and val[0] == '"' and val[-1] == '"':
                val = val[1:-1]
            out[k.strip()] = val
    return out


def _parse_ini_section(path: Path, section_name: str) -> dict[str, str]:
    if not path.is_file():
        return {}
    out: dict[str, str] = {}
    in_sec = False
    header = f"[{section_name}]"
    for raw in path.read_text(encoding="utf-8", errors="replace").splitlines():
        s = raw.strip()
        if not s or s.startswith("#"):
            continue
        if s.startswith("[") and s.endswith("]"):
            in_sec = s == header
            continue
        if in_sec and "=" in s:
            k, v = s.split("=", 1)
            out[k.strip()] = v.strip()
    return out


def read_current_settings(snapshot: SystemSnapshot) -> dict[str, Any]:
    """Read actual on-disk Fcitx5/Rime user settings so UI controls always reflect reality."""
    home = snapshot.home_dir
    fw = snapshot.active_framework if snapshot.active_framework in {"fcitx5", "ibus"} else "fcitx5"
    rdir = rime_user_dir(fw, home)

    # 1. classicui.conf -> layout, font_size, hidpi, theme
    classicui = _parse_flat_ini(home / ".config/fcitx5/conf/classicui.conf")
    layout = "vertical" if classicui.get("Vertical Candidate List", "").lower() == "true" else "horizontal"
    font_size = 13
    font_raw = classicui.get("Font", "").strip().strip('"').strip("'")
    m_font = re.search(r"(\d+)\s*$", font_raw)
    if m_font:
        font_size = max(11, min(18, int(m_font.group(1))))
    hidpi_raw = classicui.get("PerScreenDPI", "").lower()
    hidpi = hidpi_raw == "true" if hidpi_raw in {"true", "false"} else False
    theme = classicui.get("Theme", "")

    # 2. Hotkey
    rev_hotkey = {v.lower(): k for k, v in HOTKEY_MAP.items()}
    hotkey = ""
    for tk in snapshot.fcitx5_trigger_keys:
        mapped = rev_hotkey.get(tk.strip().lower())
        if mapped:
            hotkey = mapped
            break

    # 3. Preedit mode, punctuation, cloud pinyin, pinyin page_size & fuzzy
    rime_conf = _parse_flat_ini(home / ".config/fcitx5/conf/rime.conf")
    pinyin_conf = _parse_flat_ini(home / ".config/fcitx5/conf/pinyin.conf")
    punc_conf = _parse_flat_ini(home / ".config/fcitx5/conf/punctuation.conf")
    cloud_conf = _parse_flat_ini(home / ".config/fcitx5/conf/cloudpinyin.conf")

    preedit_rev = {
        "do not show": "none",
        "composing text": "composing",
        "composing pinyin": "composing",
        "commit preview": "preview",
    }
    preedit_raw = (rime_conf.get("PreeditMode") or pinyin_conf.get("PreeditMode") or "").strip().lower()
    preedit_mode = preedit_rev.get(preedit_raw, "")

    smart_punctuation = punc_conf.get("HalfWidthPuncAfterLetterOrNumber", "").lower() == "true"

    cloud_enabled = pinyin_conf.get("CloudPinyinEnabled", "").lower()
    if cloud_enabled == "true":
        backend = cloud_conf.get("Backend", "").strip().lower()
        cloud_pinyin = "google" if "google" in backend else "baidu"
    elif cloud_enabled == "false":
        cloud_pinyin = "off"
    else:
        cloud_pinyin = "off"

    # 4. Rime default.custom.yaml / wanxiang.custom.yaml -> schema, page_size, shift_behavior, cursor_nav
    schema = ""
    page_size: int | None = None
    shift_behavior = ""
    cursor_nav = ""
    fuzzy_set: set[str] = set()

    rime_schema_rev = {
        "rime_ice": "full",
        "rime_frost": "full",
        "double_pinyin_flypy": "flypy",
        "double_pinyin": "zrm",
        "double_pinyin_mspy": "mspy",
        "double_pinyin_sogou": "sogou",
        "double_pinyin_abc": "abc",
        "double_pinyin_jiajia": "jiajia",
        "double_pinyin_ziguang": "ziguang",
        "rime_frost_double_pinyin_flypy": "flypy",
        "rime_frost_double_pinyin": "zrm",
        "rime_frost_double_pinyin_mspy": "mspy",
        "rime_frost_double_pinyin_sogou": "sogou",
        "rime_frost_double_pinyin_abc": "abc",
        "rime_frost_double_pinyin_ziguang": "ziguang",
        "rime_frost_wubi86": "wubi86",
        "rime_frost_moqi_single_xh": "moqi",
    }
    wx_algebra_rev = {
        "全拼": "full",
        "小鹤双拼": "flypy",
        "自然码": "zrm",
        "微软双拼": "mspy",
        "搜狗双拼": "sogou",
        "智能ABC": "abc",
        "拼音加加": "jiajia",
        "紫光双拼": "ziguang",
        "国标双拼": "gbpy",
        "万象双拼": "wxsp",
    }

    if rdir.is_dir():
        family = detect_rime_dict_family(rdir)
        active_rime_schema = _read_active_rime_schema(rdir, family)
        dc = rdir / "default.custom.yaml"
        if dc.is_file():
            dc_txt = dc.read_text(encoding="utf-8", errors="replace")
            m_ps = re.search(r"menu/page_size:\s*(\d+)", dc_txt)
            if m_ps:
                page_size = int(m_ps.group(1))
            m_sh = re.search(r"ascii_composer/switch_key/Shift_L:\s*([A-Za-z0-9_]+)", dc_txt)
            if m_sh:
                shift_behavior = m_sh.group(1)

        if active_rime_schema == "wanxiang":
            wxc = rdir / "wanxiang.custom.yaml"
            if wxc.is_file():
                wx_txt = wxc.read_text(encoding="utf-8", errors="replace")
                m_ps2 = re.search(r"menu/page_size:\s*(\d+)", wx_txt)
                if m_ps2 and page_size is None:
                    page_size = int(m_ps2.group(1))
                for label, code in wx_algebra_rev.items():
                    if label in wx_txt:
                        schema = code
                        break
        else:
            schema = rime_schema_rev.get(active_rime_schema, "")

        # Check Rime fuzzy rules & cursor_nav in active schema custom.yaml
        sc_file = rdir / f"{active_rime_schema}.custom.yaml"
        if sc_file.is_file():
            sc_txt = sc_file.read_text(encoding="utf-8", errors="replace")
            for pair, rules in FUZZY_PINYIN_RULES.items():
                if rules and rules[0] in sc_txt:
                    fuzzy_set.add(pair)
            m_nav = re.search(r"navigator/bindings/Left:\s*(\S+)", sc_txt)
            if m_nav:
                val = m_nav.group(1).strip()
                if "char" in val:
                    cursor_nav = "char"
                elif "syllable" in val:
                    cursor_nav = "syllable"

    if page_size is None and pinyin_conf.get("PageSize", "").isdigit():
        page_size = int(pinyin_conf["PageSize"])
    if not schema and pinyin_conf.get("ShuangpinProfile"):
        sp_rev = {
            "xiaohe": "flypy",
            "ziranma": "zrm",
            "ms": "mspy",
            "sogou": "sogou",
            "abc": "abc",
            "jiajia": "jiajia",
            "pinyinjiajia": "jiajia",
            "ziguang": "ziguang",
            "gb standard": "gbpy",
        }
        schema = sp_rev.get(pinyin_conf["ShuangpinProfile"].strip().lower(), "")

    pinyin_fuzzy = _parse_ini_section(home / ".config/fcitx5/conf/pinyin.conf", "Fuzzy")
    for pair, ini_key in FCITX5_FUZZY_KEY_MAP.items():
        if pinyin_fuzzy.get(ini_key, "").lower() == "true":
            fuzzy_set.add(pair)

    return {
        "layout": layout,
        "font_size": font_size,
        "hidpi": hidpi,
        "theme": theme,
        "hotkey": hotkey,
        "page_size": page_size,
        "schema": schema,
        "shift_behavior": shift_behavior,
        "preedit_mode": preedit_mode,
        "smart_punctuation": smart_punctuation,
        "cloud_pinyin": cloud_pinyin,
        "cursor_nav": cursor_nav,
        "fuzzy": sorted(fuzzy_set),
    }


def collect_status(snapshot: SystemSnapshot, *, probe_live: bool = True) -> dict[str, Any]:
    """Collect a structured, read-only runtime status snapshot for `imedoc status`."""
    fw = snapshot.active_framework if snapshot.active_framework in {"fcitx5", "ibus"} else "fcitx5"
    rdir = rime_user_dir(fw, snapshot.home_dir)
    rime_exists = rdir.is_dir()
    rime_family = detect_rime_dict_family(rdir) if rime_exists else ""
    rime_schema = _read_active_rime_schema(rdir, rime_family) if rime_exists else ""
    built_ok, built_at = _rime_build_status(rdir) if rime_exists else (False, "")

    imported_dicts = list_imported_dicts(snapshot, framework=fw)
    phrases = list_custom_phrases(snapshot, framework=fw)
    backups = list_backups(home_dir=snapshot.home_dir)
    patched_apps = sum(1 for a in snapshot.installed_apps if a.user_path is not None)

    return {
        "version": __version__,
        "os_name": snapshot.os_name,
        "pkg_manager": snapshot.pkg_manager,
        "desktop": snapshot.desktop,
        "session_type": snapshot.session_type,
        "active_framework": snapshot.active_framework,
        "running_daemons": sorted(snapshot.running_daemons),
        "live_engine": _probe_live_engine(fw) if probe_live else "",
        "fcitx5_theme": _read_active_fcitx5_theme(snapshot.home_dir),
        "fcitx5_trigger_keys": list(snapshot.fcitx5_trigger_keys),
        "rime": {
            "dir": str(rdir),
            "exists": rime_exists,
            "family": rime_family,
            "schema": rime_schema,
            "compiled": built_ok,
            "compiled_at": built_at,
            "imported_dicts": len(imported_dicts),
            "custom_phrases": len(phrases),
        },
        "apps": {
            "detected": len(snapshot.installed_apps),
            "user_overridden": patched_apps,
        },
        "desktop_entry_installed": is_desktop_entry_installed(home_dir=snapshot.home_dir),
        "backup_snapshots": len(backups),
        "settings": read_current_settings(snapshot),
    }


def render_status(data: dict[str, Any], *, lang: str = "zh") -> str:
    """Render a crisp one-screen status card for terminal output."""
    r = data["rime"]
    apps = data["apps"]
    daemons = ", ".join(data["running_daemons"]) or "none"
    hotkeys = ", ".join(data["fcitx5_trigger_keys"]) or "-"
    engine = data["live_engine"] or ("(未运行或未返回)" if lang == "zh" else "(not active)")
    theme = data["fcitx5_theme"] or ("默认" if lang == "zh" else "default")

    if lang == "zh":
        rime_summary = (
            f"{r['family']} / 方案 `{r['schema']}` · "
            + (f"已编译 ({r['compiled_at']})" if r["compiled"] else "未编译")
            if r["exists"]
            else "未安装 Rime 用户目录"
        )
        lines = [
            f"imedoc v{data['version']} — 实时输入法状态看板",
            "-" * 60,
            f"  系统与桌面   : {data['os_name']} ({data['pkg_manager']}) · {data['desktop']} / {data['session_type']}",
            f"  输入法框架   : {data['active_framework']}（守护进程：{daemons}）",
            f"  当前激活引擎 : {engine}",
            f"  Rime 词库    : {rime_summary}",
            f"  自定义资产   : {r['imported_dicts']} 个导入词库 · {r['custom_phrases']} 条快捷短语",
            f"  皮肤 / 快捷键: {theme} · 触发键 {hotkeys}",
            f"  桌面应用适配 : 已覆盖 {apps['user_overridden']} / 检测到 {apps['detected']} 款敏感应用",
            f"  菜单图标/快照: 桌面图标 {'已安装' if data['desktop_entry_installed'] else '未安装'} · {data['backup_snapshots']} 份回滚快照",
        ]
        return "\n".join(lines)

    rime_summary_en = (
        f"{r['family']} / schema `{r['schema']}` | "
        + (f"compiled ({r['compiled_at']})" if r["compiled"] else "not compiled")
        if r["exists"]
        else "Rime user dir not present"
    )
    lines = [
        f"imedoc v{data['version']} — Live IME Status",
        "-" * 60,
        f"  OS / Desktop : {data['os_name']} ({data['pkg_manager']}) | {data['desktop']} / {data['session_type']}",
        f"  Framework    : {data['active_framework']} (daemons: {daemons})",
        f"  Live Engine  : {engine}",
        f"  Rime Stack   : {rime_summary_en}",
        f"  User Assets  : {r['imported_dicts']} imported dict(s) | {r['custom_phrases']} custom phrase(s)",
        f"  Theme/Hotkey : {theme} | trigger: {hotkeys}",
        f"  Desktop Apps : {apps['user_overridden']} overridden / {apps['detected']} tracked",
        f"  Menu/Backups : App icon {'installed' if data['desktop_entry_installed'] else 'not installed'} | {data['backup_snapshots']} snapshot(s)",
    ]
    return "\n".join(lines)
