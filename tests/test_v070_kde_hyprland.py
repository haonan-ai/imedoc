"""Unit tests for v0.7.0: KDE Plasma Wayland kwinrc Virtual Keyboard (IME020) and Hyprland exec-once (IME007)."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from imedoc.doctor import run_diagnostics
from imedoc.probe import SystemProbe


class KdeAndHyprlandWaylandTests(unittest.TestCase):
    def _make_arch_probe(
        self,
        root: Path,
        home: Path,
        *,
        desktop: str,
        session: str = "wayland",
    ) -> SystemProbe:
        (root / "etc").mkdir(parents=True, exist_ok=True)
        (root / "etc/os-release").write_text('NAME="CachyOS"\nPRETTY_NAME="CachyOS"\nID="cachyos"\nID_LIKE="arch"\n', encoding="utf-8")

        def fake_runner(cmd: list[str]) -> tuple[int, str]:
            if cmd[:2] == ["pacman", "-Q"]:
                return 0, "fcitx5 5.1.12-1\nfcitx5-gtk 5.1.3-1\nfcitx5-qt 5.1.9-1\nfcitx5-rime 5.1.10-1\nlibrime 1.11.2-1\nnoto-fonts-cjk 20230817-2\n"
            if cmd[:2] == ["ps", "-eo"]:
                return 0, "kwin_wayland\nfcitx5\n"
            return 127, ""

        return SystemProbe(
            root_dir=root,
            home_dir=home,
            env={"XDG_CURRENT_DESKTOP": desktop, "XDG_SESSION_TYPE": session, "XMODIFIERS": "@im=fcitx"},
            run_cmd=fake_runner,
        )

    def test_kde_wayland_kwinrc_missing_vs_configured_virtual_keyboard(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "root"
            home = Path(tmp) / "home"
            cfg = home / ".config"
            cfg.mkdir(parents=True)
            kwinrc = cfg / "kwinrc"

            # Case 1: kwinrc exists without [Wayland] InputMethod -> triggers IME020
            kwinrc.write_text("[Desktops]\nNumber=2\n", encoding="utf-8")
            snap_missing = self._make_arch_probe(root, home, desktop="KDE").collect()
            self.assertTrue(snap_missing.kde_kwinrc_exists)
            self.assertEqual(snap_missing.kde_wayland_im, "")
            codes_missing = {f.code for f in run_diagnostics(snap_missing)}
            self.assertIn("IME020", codes_missing)

            # Case 2: kwinrc sets Virtual Keyboard to Fcitx 5 -> clears IME020 AND suppresses redundant IME007 autostart warning
            kwinrc.write_text(
                "[Wayland]\nInputMethod[$e]=/usr/share/applications/org.fcitx.Fcitx5.desktop\n",
                encoding="utf-8",
            )
            snap_ok = self._make_arch_probe(root, home, desktop="KDE").collect()
            self.assertIn("Fcitx5", snap_ok.kde_wayland_im)
            codes_ok = {f.code for f in run_diagnostics(snap_ok)}
            self.assertNotIn("IME020", codes_ok)
            self.assertNotIn("IME007", codes_ok)

    def test_hyprland_exec_once_autostart_rule(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "root"
            home = Path(tmp) / "home"
            hdir = home / ".config/hypr"
            hdir.mkdir(parents=True)
            hconf = hdir / "hyprland.conf"

            # Case 1: hyprland.conf missing exec-once = fcitx5 -> Hyprland-specific IME007
            hconf.write_text("monitor=,preferred,auto,1.5\nexec-once = waybar\n", encoding="utf-8")
            snap1 = self._make_arch_probe(root, home, desktop="Hyprland").collect()
            ime07 = [f for f in run_diagnostics(snap1) if f.code == "IME007"]
            self.assertEqual(len(ime07), 1)
            self.assertIn("exec-once = fcitx5", ime07[0].suggestion_en)

            # Case 2: exec-once = fcitx5 -d configured -> no IME007
            hconf.write_text("monitor=,preferred,auto,1.5\nexec-once = fcitx5 -d\n", encoding="utf-8")
            snap2 = self._make_arch_probe(root, home, desktop="Hyprland").collect()
            self.assertEqual([f for f in run_diagnostics(snap2) if f.code == "IME007"], [])


if __name__ == "__main__":
    unittest.main()
