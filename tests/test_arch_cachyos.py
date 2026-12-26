"""Unit tests for CachyOS / Arch Linux (`pacman`) diagnostics, setup planning, and fixes."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from imedoc.doctor import run_diagnostics
from imedoc.fixer import plan_fixes
from imedoc.probe import SystemProbe
from imedoc.setup_flow import build_setup_plan


class ArchCachyOSTests(unittest.TestCase):
    def _make_cachyos_probe(
        self,
        root: Path,
        home: Path,
        pacman_output: str,
        *,
        desktop: str = "KDE",
        session: str = "wayland",
        running_ps: str = "systemd\nplasmashell\nfcitx5\n",
    ) -> SystemProbe:
        etc = root / "etc"
        etc.mkdir(parents=True, exist_ok=True)
        (etc / "os-release").write_text(
            'NAME="CachyOS Linux"\n'
            'PRETTY_NAME="CachyOS"\n'
            "ID=cachyos\n"
            "ID_LIKE=arch\n"
            "BUILD_ID=rolling\n",
            encoding="utf-8",
        )
        plugins_dir = root / "usr/lib/rime-plugins"
        plugins_dir.mkdir(parents=True, exist_ok=True)
        (plugins_dir / "librime-lua.so").write_text("", encoding="utf-8")
        (plugins_dir / "librime-octagram.so").write_text("", encoding="utf-8")

        def fake_runner(cmd: list[str]) -> tuple[int, str]:
            if cmd[:2] == ["pacman", "-Q"]:
                return 0, pacman_output
            if cmd[0] == "dpkg-query":
                return 127, ""
            if cmd[0] == "im-config":
                return 127, ""
            if cmd[:2] == ["ps", "-eo"]:
                return 0, running_ps
            return 1, ""

        return SystemProbe(
            root_dir=root,
            home_dir=home,
            env={"XDG_CURRENT_DESKTOP": desktop, "XDG_SESSION_TYPE": session, "XMODIFIERS": "@im=fcitx"},
            run_cmd=fake_runner,
        )

    def test_cachyos_kde_wayland_pacman_setup_and_healthy_doctor(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "root"
            home = Path(tmp) / "home"
            home.mkdir()

            # Fresh CachyOS KDE Plasma 6 Wayland before installing Fcitx5
            probe_fresh = self._make_cachyos_probe(root, home, "noto-fonts-cjk 20251201-1\n", running_ps="plasmashell\n")
            snap_fresh = probe_fresh.collect()
            self.assertEqual(snap_fresh.os_id, "cachyos")
            self.assertEqual(snap_fresh.pkg_manager, "pacman")
            self.assertEqual(snap_fresh.desktop, "kde")
            self.assertEqual(snap_fresh.session_type, "wayland")

            preset, steps = build_setup_plan(snap_fresh, with_grammar=True)
            self.assertEqual(preset.preset_id, "fcitx5-rime")
            pacman_steps = [s for s in steps if s.kind == "pacman"]
            self.assertEqual(len(pacman_steps), 1)
            self.assertEqual(pacman_steps[0].command[:5], ("sudo", "pacman", "-S", "--needed", "--noconfirm"))
            self.assertIn("fcitx5-rime", pacman_steps[0].command)
            self.assertIn("fcitx5-gtk", pacman_steps[0].command)
            self.assertIn("fcitx5-qt", pacman_steps[0].command)
            # noto-fonts-cjk already installed -> filtered out; Debian im-config never scheduled!
            self.assertNotIn("noto-fonts-cjk", pacman_steps[0].command)
            self.assertFalse(any(s.kind in {"apt", "im-config"} for s in steps))

            # Simulate post-install CachyOS with rime-ice + built-in Arch librime plugins
            rime_dir = home / ".local/share/fcitx5/rime"
            rime_dir.mkdir(parents=True)
            (rime_dir / "rime_ice.schema.yaml").write_text("schema:\n  schema_id: rime_ice\n", encoding="utf-8")
            (rime_dir / "rime.lua").write_text("-- lua\n", encoding="utf-8")
            (rime_dir / "wanxiang-lts-zh-hans.gram").write_text("gram", encoding="utf-8")
            (home / ".config/autostart").mkdir(parents=True)
            (home / ".config/autostart/fcitx5.desktop").write_text("[Desktop Entry]\nExec=fcitx5 -d\n", encoding="utf-8")
            (home / ".config/fcitx5").mkdir(parents=True)
            (home / ".config/fcitx5/profile").write_text(
                "[Groups/0/Items/0]\nName=keyboard-us\n[Groups/0/Items/1]\nName=rime\n",
                encoding="utf-8",
            )
            (home / ".config/fcitx5/config").write_text(
                "[Behavior]\nActiveByDefault=True\nShareInputState=All\n",
                encoding="utf-8",
            )

            installed_pacman = (
                "fcitx5 5.1.12-1\n"
                "fcitx5-configtool 5.1.8-1\n"
                "fcitx5-gtk 5.1.4-1\n"
                "fcitx5-qt 5.1.9-1\n"
                "fcitx5-rime 5.1.10-1\n"
                "librime 1.13.1-1\n"
                "noto-fonts-cjk 20251201-1\n"
            )
            probe_ready = self._make_cachyos_probe(root, home, installed_pacman)
            snap_ready = probe_ready.collect()
            findings = run_diagnostics(snap_ready)
            # Zero false-positive IME008/IME010/IME011 errors on CachyOS!
            codes = [f.code for f in findings]
            self.assertEqual(codes, ["IME000"])

            # Verify KDE Wayland fix leaves GTK_IM_MODULE unset and configures native Wayland Electron flags
            apps_dir = root / "usr/share/applications"
            apps_dir.mkdir(parents=True)
            (apps_dir / "code.desktop").write_text(
                "[Desktop Entry]\nName=Code\nExec=/usr/bin/code %F\nType=Application\n",
                encoding="utf-8",
            )
            snap_with_code = self._make_cachyos_probe(root, home, installed_pacman).collect()
            actions = plan_fixes(snap_with_code)
            by_id = {a.action_id: a for a in actions}
            self.assertNotIn("GTK_IM_MODULE", by_id["env:environment.d"].new_content)
            self.assertIn("--enable-wayland-ime", by_id["app:code.desktop"].new_content)


if __name__ == "__main__":
    unittest.main()
