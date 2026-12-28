"""Unit tests for imedoc v0.9.0: 34-app matrix, immutable rpm-ostree, and IME021 GLFW_IM_MODULE."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from imedoc.apps import APP_RULES, match_app_rule, resolve_app_patch_spec
from imedoc.doctor import run_diagnostics
from imedoc.models import InstalledApp, SystemSnapshot
from imedoc.probe import SystemProbe


class ImecdocV090Tests(unittest.TestCase):
    def test_expanded_34_app_registry_and_native_ghostty_strip(self) -> None:
        self.assertGreaterEqual(len(APP_RULES), 34)
        for fname, expected_id, expected_cat in (
            ("com.mitchellh.ghostty.desktop", "ghostty", "native"),
            ("Alacritty.desktop", "alacritty", "native"),
            ("vivaldi-stable.desktop", "vivaldi", "chromium"),
            ("element-desktop.desktop", "element", "electron"),
            ("anytype.desktop", "anytype", "electron"),
            ("wemeetapp.desktop", "wemeet", "qt"),
        ):
            rule = match_app_rule(fname)
            self.assertIsNotNone(rule, f"Failed to match {fname}")
            assert rule is not None
            self.assertEqual(rule.app_id, expected_id)
            self.assertEqual(rule.category, expected_cat)

        snap = SystemSnapshot(desktop="kde", session_type="wayland", im_config_active="fcitx5")
        ghostty = InstalledApp(
            app_id="ghostty",
            display_name="Ghostty",
            category="native",
            desktop_filename="com.mitchellh.ghostty.desktop",
            system_path=Path("/usr/share/applications/com.mitchellh.ghostty.desktop"),
            user_path=None,
            active_path=Path("/usr/share/applications/com.mitchellh.ghostty.desktop"),
        )
        spec, _, _ = resolve_app_patch_spec(ghostty, snap)
        self.assertIsNotNone(spec)
        assert spec is not None
        self.assertEqual(spec.cli_flags, ())
        self.assertIn("--ozone-platform-hint", spec.remove_flag_prefixes)

    def test_immutable_bazzite_silverblue_uses_rpm_ostree(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "root"
            home = Path(tmp) / "home"
            (root / "etc").mkdir(parents=True)
            home.mkdir()
            (root / "etc/os-release").write_text(
                'ID=fedora\nVARIANT_ID=silverblue\nPRETTY_NAME="Fedora Linux 42 (Silverblue)"\n',
                encoding="utf-8",
            )

            def fake_cmd(cmd: list[str]) -> tuple[int, str]:
                if cmd[:2] == ["rpm", "-qa"]:
                    return 0, "fcitx5\t5.1.12\n"
                return 1, ""

            snap = SystemProbe(root_dir=root, home_dir=home, run_cmd=fake_cmd).collect()
            self.assertTrue(snap.is_immutable_ostree)
            self.assertEqual(snap.pkg_manager, "dnf")
            findings = {f.code: f for f in run_diagnostics(snap)}
            self.assertIn("IME008", findings)
            self.assertIn("rpm-ostree install", findings["IME008"].suggestion_en)
            self.assertIn("IME011", findings)
            self.assertIn("rpm-ostree install", findings["IME011"].suggestion_en)

    def test_ime021_catches_glfw_im_module_fcitx(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "root"
            home = Path(tmp) / "home"
            (root / "etc").mkdir(parents=True)
            (home / ".config/environment.d").mkdir(parents=True)
            (root / "etc/os-release").write_text('ID=arch\nPRETTY_NAME="Arch Linux"\n', encoding="utf-8")
            (home / ".config/environment.d/im.conf").write_text(
                "XMODIFIERS=@im=fcitx\nGLFW_IM_MODULE=fcitx\n",
                encoding="utf-8",
            )
            snap = SystemProbe(root_dir=root, home_dir=home, run_cmd=lambda _c: (1, "")).collect()
            codes = {f.code for f in run_diagnostics(snap)}
            self.assertIn("IME021", codes)


if __name__ == "__main__":
    unittest.main()
