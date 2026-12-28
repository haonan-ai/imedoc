"""Unit tests for v0.8.0 expanded 28-app compatibility registry (Kiro, Trae, Cherry Studio, Logseq, Joplin, Signal, Anki)."""

from __future__ import annotations

import unittest
from pathlib import Path

from imedoc.apps import APP_RULES, match_app_rule, resolve_app_patch_spec
from imedoc.models import InstalledApp, SystemSnapshot


class ExpandedAppRegistryV080Tests(unittest.TestCase):
    def test_28_apps_registered_and_matched(self) -> None:
        self.assertGreaterEqual(len(APP_RULES), 28)
        expected = {
            "kiro.desktop": ("kiro", "electron"),
            "trae.desktop": ("trae", "electron"),
            "com.cherryhq.CherryStudio.desktop": ("cherrystudio", "electron"),
            "com.logseq.Logseq.desktop": ("logseq", "electron"),
            "net.cozic.joplin_desktop.desktop": ("joplin", "electron"),
            "org.signal.Signal.desktop": ("signal", "electron"),
            "net.ankiweb.Anki.desktop": ("anki", "qt"),
        }
        for fname, (app_id, cat) in expected.items():
            rule = match_app_rule(fname)
            self.assertIsNotNone(rule, f"Expected match for {fname}")
            assert rule is not None
            self.assertEqual(rule.app_id, app_id)
            self.assertEqual(rule.category, cat)

    def test_anki_qt_and_cherrystudio_electron_patch_specs(self) -> None:
        snap_kde = SystemSnapshot(desktop="kde", session_type="wayland", im_config_active="fcitx5")
        anki = InstalledApp(
            app_id="anki",
            display_name="Anki",
            category="qt",
            desktop_filename="net.ankiweb.Anki.desktop",
            system_path=Path("/usr/share/applications/net.ankiweb.Anki.desktop"),
            user_path=None,
            active_path=Path("/usr/share/applications/net.ankiweb.Anki.desktop"),
        )
        spec_anki, _, _ = resolve_app_patch_spec(anki, snap_kde)
        assert spec_anki is not None
        self.assertEqual(spec_anki.env_vars["QT_IM_MODULE"], "fcitx")
        self.assertEqual(spec_anki.env_vars["XMODIFIERS"], "@im=fcitx")
        self.assertEqual(spec_anki.cli_flags, ())

        cherry = InstalledApp(
            app_id="cherrystudio",
            display_name="Cherry Studio",
            category="electron",
            desktop_filename="cherry-studio.desktop",
            system_path=Path("/usr/share/applications/cherry-studio.desktop"),
            user_path=None,
            active_path=Path("/usr/share/applications/cherry-studio.desktop"),
        )
        spec_cherry, _, _ = resolve_app_patch_spec(cherry, snap_kde)
        assert spec_cherry is not None
        self.assertIn("--enable-wayland-ime", spec_cherry.cli_flags)


if __name__ == "__main__":
    unittest.main()
