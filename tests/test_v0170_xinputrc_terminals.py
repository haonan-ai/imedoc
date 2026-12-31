"""Unit tests for imedoc v0.17.0 — IME030 stale ~/.xinputrc & IME031 Kitty/WezTerm CJK IME."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from imedoc.doctor import run_diagnostics
from tests.fixtures import make_ubuntu_probe


class ImedocV0170Tests(unittest.TestCase):
    def test_ime030_stale_xinputrc_mismatch(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            probe, _, home = make_ubuntu_probe(
                Path(td),
                desktop="KDE",
                session="wayland",
                dpkg_lines=["ii\tfcitx5\t5.1.7", "ii\tfcitx5-frontend-all\t5.1.7"],
                running_comms=["fcitx5"],
                im_config_active="fcitx5",
            )
            (home / ".xinputrc").write_text("# im-config\nrun_im ibus\n", encoding="utf-8")
            snap = probe.collect()
            self.assertEqual(snap.xinputrc_im, "ibus")
            self.assertIn("IME030", {f.code for f in run_diagnostics(snap)})

            (home / ".xinputrc").write_text("run_im fcitx5\n", encoding="utf-8")
            snap2 = probe.collect()
            self.assertEqual(snap2.xinputrc_im, "fcitx5")
            self.assertNotIn("IME030", {f.code for f in run_diagnostics(snap2)})

    def test_ime031_wezterm_use_ime_false_and_kitty_x11_glfw(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            probe, _, home = make_ubuntu_probe(
                Path(td),
                desktop="KDE",
                session="x11",
                dpkg_lines=["ii\tfcitx5\t5.1.7", "ii\tfcitx5-frontend-all\t5.1.7"],
                running_comms=["fcitx5"],
                im_config_active="fcitx5",
            )
            (home / ".config/wezterm").mkdir(parents=True)
            (home / ".config/wezterm/wezterm.lua").write_text("return { use_ime = false }\n", encoding="utf-8")
            (home / ".config/kitty").mkdir(parents=True)
            (home / ".config/kitty/kitty.conf").write_text("font_size 13\n", encoding="utf-8")

            snap = probe.collect()
            self.assertTrue(snap.wezterm_ime_disabled)
            self.assertTrue(snap.kitty_installed)
            self.assertIn("IME031", {f.code for f in run_diagnostics(snap)})

            # Commented out wezterm line + GLFW_IM_MODULE=ibus clears IME031
            (home / ".config/wezterm/wezterm.lua").write_text(
                "-- use_ime = false\nreturn { use_ime = true }\n",
                encoding="utf-8",
            )
            probe2, _, _ = make_ubuntu_probe(
                Path(td),
                desktop="KDE",
                session="x11",
                dpkg_lines=["ii\tfcitx5\t5.1.7", "ii\tfcitx5-frontend-all\t5.1.7"],
                running_comms=["fcitx5"],
                im_config_active="fcitx5",
                env_files={".config/environment.d/60-imedoc.conf": "GLFW_IM_MODULE=ibus\n"},
            )
            snap2 = probe2.collect()
            self.assertFalse(snap2.wezterm_ime_disabled)
            self.assertNotIn("IME031", {f.code for f in run_diagnostics(snap2)})


if __name__ == "__main__":
    unittest.main()
