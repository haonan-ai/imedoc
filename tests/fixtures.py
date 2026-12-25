"""Shared test fixtures simulating real Ubuntu 22.04/24.04/26.04 environments."""

from __future__ import annotations

from pathlib import Path

from imedoc.probe import SystemProbe

SAMPLE_VSCODE_DESKTOP = """[Desktop Entry]
Name=Visual Studio Code
Comment=Code Editing. Redefined.
GenericName=Text Editor
Exec=/usr/share/code/code %F
Icon=vscode
Type=Application
StartupNotify=false
StartupWMClass=com.microsoft.VSCode
Categories=TextEditor;Development;IDE;

[Desktop Action new-empty-window]
Name=New Empty Window
Exec=/usr/share/code/code --new-window %F
Icon=vscode
"""

SAMPLE_CHROME_DESKTOP = """[Desktop Entry]
Version=1.0
Name=Google Chrome
Exec=/usr/bin/google-chrome-stable %U
StartupWMClass=google-chrome
Type=Application

[Desktop Action new-private-window]
Name=New Incognito Window
Exec=/usr/bin/google-chrome-stable --incognito
"""

SAMPLE_WECHAT_DESKTOP = """[Desktop Entry]
Name=wechat
Exec=/usr/bin/wechat %U
Type=Application
"""

SAMPLE_WPS_DESKTOP = """[Desktop Entry]
Name=WPS Writer
Exec=/usr/bin/wps %U
StartupWMClass=wps
Type=Application
"""


def make_ubuntu_probe(
    tmp_path: Path,
    *,
    ubuntu_version: str = "24.04",
    desktop: str = "ubuntu:GNOME",
    session: str = "wayland",
    dpkg_lines: list[str] | None = None,
    running_comms: list[str] | None = None,
    im_config_active: str = "ibus",
    im_config_auto: str = "ibus",
    kimpanel_enabled: bool | None = None,
    gnome_input_sources: str | None = None,
    apps: dict[str, str] | None = None,
    env_files: dict[str, str] | None = None,
    extra_env: dict[str, str] | None = None,
) -> tuple[SystemProbe, Path, Path]:
    root = tmp_path / "root"
    home = tmp_path / "home"
    (root / "etc").mkdir(parents=True, exist_ok=True)
    (root / "usr/share/applications").mkdir(parents=True, exist_ok=True)
    home.mkdir(parents=True, exist_ok=True)

    (root / "etc/os-release").write_text(
        f'PRETTY_NAME="Ubuntu {ubuntu_version} LTS"\n'
        f'ID=ubuntu\nVERSION_ID="{ubuntu_version}"\nVERSION_CODENAME=noble\n',
        encoding="utf-8",
    )

    if apps:
        for fname, content in apps.items():
            (root / "usr/share/applications" / fname).write_text(content, encoding="utf-8")

    if env_files:
        for rel, content in env_files.items():
            if rel.startswith("/"):
                p = root / rel.lstrip("/")
            else:
                p = home / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(content, encoding="utf-8")

    dpkg_out = "\n".join(dpkg_lines or [])
    ps_out = "COMMAND\n" + "\n".join(running_comms or [])
    # Mirror real Ubuntu /usr/bin/im-config -m 5-line output:
    # 0: ACTIVE0 ("default"), 1: ACTIVE, 2: AUTOMATIC, 3: PREFERRED, 4: AUTOBASE ("ibus")
    im_out = f"default\n{im_config_active}\n{im_config_auto}\n{im_config_auto}\nibus\n"

    def fake_run(cmd: list[str]) -> tuple[int, str]:
        if cmd[0] == "dpkg-query":
            return 0, dpkg_out
        if cmd[0] == "ps":
            return 0, ps_out
        if cmd[0] == "im-config":
            return 0, im_out
        if cmd[0] == "gnome-extensions":
            if kimpanel_enabled is None:
                return 127, ""
            return 0, "kimpanel@kde.org\n" if kimpanel_enabled else ""
        if cmd[0] == "gsettings" and len(cmd) >= 4 and cmd[1] == "get":
            if gnome_input_sources is None:
                return 127, ""
            return 0, gnome_input_sources
        return 127, ""

    env = {
        "XDG_CURRENT_DESKTOP": desktop,
        "XDG_SESSION_TYPE": session,
        **(extra_env or {}),
    }
    probe = SystemProbe(root_dir=root, home_dir=home, env=env, run_cmd=fake_run)
    return probe, root, home
