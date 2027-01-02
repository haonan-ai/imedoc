"""XDG desktop application launcher & vector icon installer for `imedoc`."""

from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

IMEDOC_ICON_SVG = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 128 128" width="128" height="128">
  <defs>
    <linearGradient id="bg" x1="0" y1="0" x2="1" y2="1">
      <stop offset="0%" stop-color="#0f172a"/>
      <stop offset="100%" stop-color="#0284c7"/>
    </linearGradient>
  </defs>
  <rect x="8" y="8" width="112" height="112" rx="26" fill="url(#bg)"/>
  <rect x="14" y="14" width="100" height="100" rx="21" fill="none" stroke="#38bdf8" stroke-opacity="0.35" stroke-width="2"/>
  <text x="58" y="82" text-anchor="middle" font-family="Noto Sans CJK SC, PingFang SC, Microsoft YaHei, sans-serif" font-size="56" font-weight="700" fill="#f8fafc">拼</text>
  <circle cx="96" cy="34" r="16" fill="#22c55e"/>
  <path d="M96 25 v18 M87 34 h18" stroke="#0f172a" stroke-width="4.5" stroke-linecap="round"/>
</svg>
"""


def resolve_ui_exec_command(home_dir: Path | None = None, explicit_exec: str | None = None) -> str:
    """Resolve the safest Exec command for launching `imedoc ui` from a desktop menu."""
    if explicit_exec:
        return explicit_exec.strip()
    home = home_dir or Path.home()
    local_bin = home / ".local/bin/imedoc"
    if local_bin.is_file():
        return f"{local_bin} ui"
    found = shutil.which("imedoc")
    if found:
        return f"{found} ui"
    return f"{sys.executable} -m imedoc ui"


def render_desktop_entry(exec_cmd: str, icon_ref: str = "imedoc") -> str:
    """Generate an XDG-compliant .desktop entry for launching `imedoc ui`."""
    return (
        "[Desktop Entry]\n"
        "Version=1.0\n"
        "Type=Application\n"
        "Name=imedoc IME Doctor\n"
        "Name[zh_CN]=imedoc 输入法医生\n"
        "GenericName=Linux CJK Input Method Doctor\n"
        "GenericName[zh_CN]=Linux 中文输入法体检与配置工具\n"
        "Comment=Diagnose, set up, fix, and tune Fcitx5/IBus/Rime CJK input methods\n"
        "Comment[zh_CN]=一键体检、安装与修复 Linux 中文输入法（Fcitx5/IBus/Rime/雾凇/万象）\n"
        f"Exec={exec_cmd}\n"
        f"Icon={icon_ref}\n"
        "Terminal=false\n"
        "Categories=Utility;Settings;System;\n"
        "Keywords=ime;fcitx5;ibus;rime;pinyin;cjk;chinese;输入法;拼音;雾凇;万象;\n"
        "StartupNotify=true\n"
    )


def user_desktop_entry_paths(home_dir: Path | None = None) -> tuple[Path, Path]:
    """Return (desktop_file_path, icon_file_path) in XDG user directories."""
    home = home_dir or Path.home()
    desktop_path = home / ".local/share/applications/imedoc.desktop"
    icon_path = home / ".local/share/icons/hicolor/scalable/apps/imedoc.svg"
    return desktop_path, icon_path


def is_desktop_entry_installed(home_dir: Path | None = None) -> bool:
    """Return True if either a user-local or system-wide imedoc.desktop launcher exists."""
    user_desktop, _ = user_desktop_entry_paths(home_dir)
    return user_desktop.is_file() or Path("/usr/share/applications/imedoc.desktop").is_file()


def install_user_desktop_entry(
    home_dir: Path | None = None,
    *,
    exec_cmd: str | None = None,
    refresh_cache: bool = True,
) -> tuple[Path, Path]:
    """Install user-local SVG icon and .desktop launcher so imedoc appears in the App Menu."""
    home = home_dir or Path.home()
    desktop_path, icon_path = user_desktop_entry_paths(home)
    icon_path.parent.mkdir(parents=True, exist_ok=True)
    desktop_path.parent.mkdir(parents=True, exist_ok=True)

    icon_path.write_text(IMEDOC_ICON_SVG, encoding="utf-8")
    resolved_exec = resolve_ui_exec_command(home_dir=home, explicit_exec=exec_cmd)
    desktop_path.write_text(render_desktop_entry(resolved_exec, icon_ref=str(icon_path)), encoding="utf-8")
    desktop_path.chmod(0o644)

    if refresh_cache:
        _refresh_desktop_caches(desktop_path.parent, home / ".local/share/icons/hicolor")

    return desktop_path, icon_path


def remove_user_desktop_entry(home_dir: Path | None = None, *, refresh_cache: bool = True) -> list[Path]:
    """Remove user-local desktop launcher and icon if present."""
    home = home_dir or Path.home()
    desktop_path, icon_path = user_desktop_entry_paths(home)
    removed: list[Path] = []
    for path in (desktop_path, icon_path):
        if path.is_file():
            path.unlink()
            removed.append(path)
    if removed and refresh_cache:
        _refresh_desktop_caches(desktop_path.parent, home / ".local/share/icons/hicolor")
    return removed


def _refresh_desktop_caches(apps_dir: Path, icon_theme_dir: Path) -> None:
    if shutil.which("update-desktop-database") and apps_dir.is_dir():
        subprocess.run(["update-desktop-database", str(apps_dir)], capture_output=True, check=False)
    if shutil.which("gtk-update-icon-cache") and icon_theme_dir.is_dir():
        subprocess.run(["gtk-update-icon-cache", "-q", "-t", "-f", str(icon_theme_dir)], capture_output=True, check=False)
