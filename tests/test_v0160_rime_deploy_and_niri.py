"""Tests for imedoc v0.16.0: IME028 stale Rime redeploy & IME029 Niri Wayland startup."""

from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path

from imedoc.doctor import run_diagnostics
from imedoc.probe import SystemProbe, normalize_desktop


class TestRimeDeployAndNiri(unittest.TestCase):
    def test_normalize_niri(self) -> None:
        self.assertEqual(normalize_desktop("niri"), "niri")
        self.assertEqual(normalize_desktop("Niri:wayland"), "niri")

    def test_ime028_detects_missing_build_and_stale_custom_yaml(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            home = Path(td)
            rime_dir = home / ".local/share/fcitx5/rime"
            rime_dir.mkdir(parents=True)
            custom = rime_dir / "default.custom.yaml"
            custom.write_text("patch:\n  menu/page_size: 7\n", encoding="utf-8")

            probe = SystemProbe(
                home_dir=home,
                env={"XDG_CURRENT_DESKTOP": "GNOME", "XDG_SESSION_TYPE": "wayland"},
                run_cmd=lambda cmd: (0, "") if cmd[0] == "dpkg-query" else (1, ""),
            )
            snap = probe.collect()
            snap.running_daemons = {"fcitx5"}
            codes = {f.code for f in run_diagnostics(snap)}
            self.assertIn("IME028", codes)

            # Create older build file -> still stale -> IME028 fires
            build_dir = rime_dir / "build"
            build_dir.mkdir()
            built = build_dir / "default.yaml"
            built.write_text("menu:\n  page_size: 5\n", encoding="utf-8")
            os.utime(built, (1700000000, 1700000000))
            os.utime(custom, (1700000100, 1700000100))

            snap2 = probe.collect()
            snap2.running_daemons = {"fcitx5"}
            self.assertIn("IME028", {f.code for f in run_diagnostics(snap2)})

            # Redeploy (build newer than custom) -> IME028 clears
            os.utime(built, (1700000200, 1700000200))
            snap3 = probe.collect()
            snap3.running_daemons = {"fcitx5"}
            self.assertNotIn("IME028", {f.code for f in run_diagnostics(snap3)})

    def test_ime029_niri_config_kdl_check(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            home = Path(td)
            niri_dir = home / ".config/niri"
            niri_dir.mkdir(parents=True)
            kdl = niri_dir / "config.kdl"
            kdl.write_text('// spawn-at-startup "fcitx5" "-d"\nspawn-at-startup "waybar"\n', encoding="utf-8")

            probe = SystemProbe(
                home_dir=home,
                env={"XDG_CURRENT_DESKTOP": "niri", "XDG_SESSION_TYPE": "wayland"},
                run_cmd=lambda cmd: (1, ""),
            )
            snap = probe.collect()
            snap.running_daemons = {"fcitx5"}
            self.assertEqual(snap.desktop, "niri")
            self.assertTrue(snap.niri_conf_exists)
            self.assertFalse(snap.niri_has_fcitx5_spawn)
            self.assertIn("IME029", {f.code for f in run_diagnostics(snap)})

            # Add uncommented spawn-at-startup "fcitx5" -> IME029 clears
            kdl.write_text('spawn-at-startup "fcitx5" "-d"\n', encoding="utf-8")
            snap2 = probe.collect()
            snap2.running_daemons = {"fcitx5"}
            self.assertTrue(snap2.niri_has_fcitx5_spawn)
            self.assertNotIn("IME029", {f.code for f in run_diagnostics(snap2)})


if __name__ == "__main__":
    unittest.main()
