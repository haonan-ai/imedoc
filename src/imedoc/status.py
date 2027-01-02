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
from .tuner import detect_rime_dict_family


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
            return s.split("=", 1)[1].strip()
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
