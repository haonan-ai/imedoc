"""Tests for v0.14.0 GNOME + Fcitx5 candidate-box positioning rules (IME005/006/025/026/027) and auto-fixes."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from imedoc.backup import restore_backup
from imedoc.doctor import run_diagnostics
from imedoc.fixer import apply_fixes, patch_classicui_per_screen_dpi, patch_fcitx5_enable_kimpanel, plan_fixes
from tests.fixtures import make_ubuntu_probe


class TestGnomeCandidatePosition(unittest.TestCase):
    def test_detects_all_gnome_fcitx5_candidate_position_traps(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            probe, _, home = make_ubuntu_probe(
                Path(td),
                desktop="ubuntu:GNOME",
                session="wayland",
                dpkg_lines=[
                    "ii\tfcitx5\t5.1.7",
                    "ii\tfcitx5-rime\t5.1.5",
                    "ii\tfcitx5-frontend-all\t5.1.7",
                    "ii\tlibrime-plugin-lua\t1.10",
                    "ii\tfonts-noto-cjk\t20230817",
                ],
                running_comms=["fcitx5"],
                im_config_active="fcitx5",
                kimpanel_enabled=False,
                env_files={
                    ".config/environment.d/60-imedoc.conf": "XMODIFIERS=@im=fcitx\nQT_IM_MODULE=fcitx\n",
                    ".config/autostart/fcitx5.desktop": "[Desktop Entry]\nExec=fcitx5 -d\n",
                    ".config/fcitx5/profile": "[Groups/0]\nName=Default\n[Groups/0/Items/0]\nName=keyboard-us\n[Groups/0/Items/1]\nName=rime\n",
                    ".config/fcitx5/config": (
                        "[Behavior]\n"
                        "ActiveByDefault=True\n"
                        "ShareInputState=All\n"
                        "\n"
                        "[Behavior/DisabledAddons]\n"
                        "0=cloudpinyin\n"
                        "1=kimpanel\n"
                        "2=spell\n"
                    ),
                    ".config/fcitx5/conf/classicui.conf": (
                        "# Theme\n"
                        "Theme=default\n"
                        "Vertical Candidate List=False\n"
                        "PerScreenDPI=False\n"
                    ),
                    ".config/code-flags.conf": "--ozone-platform-hint=auto\n--enable-wayland-ime\n",
                    ".config/chrome-flags.conf": "# comment\n--ozone-platform=wayland\n",
                },
            )
            # Mark kimpanel@kde.org as installed on disk (but disabled)
            (home / ".local/share/gnome-shell/extensions/kimpanel@kde.org").mkdir(parents=True)

            snap = probe.collect()
            self.assertTrue(snap.kimpanel_installed)
            self.assertFalse(snap.kimpanel_enabled)
            self.assertEqual(snap.fcitx5_disabled_addons, ("cloudpinyin", "kimpanel", "spell"))
            self.assertIs(snap.fcitx5_classicui_per_screen_dpi, False)
            self.assertEqual(len(snap.wayland_ozone_flags_files), 2)

            findings = run_diagnostics(snap)
            by_code = {f.code: f for f in findings}
            self.assertIn("IME005", by_code)
            self.assertIn("gnome-extensions enable kimpanel@kde.org", by_code["IME005"].suggestion_en)
            self.assertIn("IME006", by_code)
            self.assertIn("GTK_IM_MODULE=fcitx", by_code["IME006"].title_en)
            self.assertIn("IME025", by_code)
            self.assertTrue(by_code["IME025"].auto_fixable)
            self.assertIn("IME026", by_code)
            self.assertIn("code-flags.conf", by_code["IME026"].title_en)
            self.assertIn("IME027", by_code)
            self.assertTrue(by_code["IME027"].auto_fixable)

            # Apply auto-fixes and verify lossless edits + full rollback
            actions = plan_fixes(snap, target_framework="fcitx5")
            action_ids = {a.action_id for a in actions}
            self.assertIn("env:environment.d", action_ids)
            self.assertIn("behavior:fcitx5-config", action_ids)
            self.assertIn("behavior:classicui-dpi", action_ids)

            orig_cfg = (home / ".config/fcitx5/config").read_text(encoding="utf-8")
            orig_cui = (home / ".config/fcitx5/conf/classicui.conf").read_text(encoding="utf-8")
            backup_id, _, _ = apply_fixes(actions, home_dir=home, refresh_desktop_db=False)
            self.assertTrue(backup_id)

            new_cfg = (home / ".config/fcitx5/config").read_text(encoding="utf-8")
            self.assertNotIn("kimpanel", new_cfg)
            self.assertIn("0=cloudpinyin", new_cfg)
            self.assertIn("1=spell", new_cfg)

            new_cui = (home / ".config/fcitx5/conf/classicui.conf").read_text(encoding="utf-8")
            self.assertIn("PerScreenDPI=True", new_cui)
            self.assertIn("Theme=default", new_cui)
            self.assertIn("Vertical Candidate List=False", new_cui)

            # Re-probe: IME025 & IME027 should be gone!
            snap_after = probe.collect()
            codes_after = {f.code for f in run_diagnostics(snap_after)}
            self.assertNotIn("IME025", codes_after)
            self.assertNotIn("IME027", codes_after)

            # Restore backup and verify byte-exact rollback
            restore_backup(backup_id, home_dir=home)
            self.assertEqual((home / ".config/fcitx5/config").read_text(encoding="utf-8"), orig_cfg)
            self.assertEqual((home / ".config/fcitx5/conf/classicui.conf").read_text(encoding="utf-8"), orig_cui)

    def test_kde_wayland_does_not_trigger_gnome_only_rules(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            probe, _, _ = make_ubuntu_probe(
                Path(td),
                desktop="KDE",
                session="wayland",
                dpkg_lines=[
                    "ii\tfcitx5\t5.1.7",
                    "ii\tfcitx5-rime\t5.1.5",
                    "ii\tfcitx5-frontend-all\t5.1.7",
                    "ii\tlibrime-plugin-lua\t1.10",
                    "ii\tfonts-noto-cjk\t20230817",
                ],
                running_comms=["fcitx5"],
                im_config_active="fcitx5",
                env_files={
                    ".config/environment.d/60-imedoc.conf": "XMODIFIERS=@im=fcitx\nQT_IM_MODULE=fcitx\n",
                    ".config/autostart/fcitx5.desktop": "[Desktop Entry]\nExec=fcitx5 -d\n",
                    ".config/fcitx5/profile": "[Groups/0]\nName=Default\n[Groups/0/Items/0]\nName=keyboard-us\n[Groups/0/Items/1]\nName=rime\n",
                    ".config/fcitx5/config": "[Behavior]\nActiveByDefault=True\nShareInputState=All\n[Behavior/DisabledAddons]\n0=kimpanel\n",
                    ".config/fcitx5/conf/classicui.conf": "PerScreenDPI=True\n",
                    ".config/code-flags.conf": "--ozone-platform-hint=auto\n--enable-wayland-ime\n",
                },
            )
            snap = probe.collect()
            codes = {f.code for f in run_diagnostics(snap)}
            self.assertNotIn("IME025", codes)
            self.assertNotIn("IME026", codes)
            self.assertNotIn("IME027", codes)

    def test_patch_helpers_are_idempotent(self) -> None:
        raw = "[Behavior/DisabledAddons]\n0=kimpanel\n1=notifications\n"
        once = patch_fcitx5_enable_kimpanel(raw)
        self.assertEqual(once, "[Behavior/DisabledAddons]\n0=notifications\n")
        self.assertEqual(patch_fcitx5_enable_kimpanel(once), once)

        cui = "Font=\"Sans 12\"\nPerScreenDPI=False\n"
        cui_once = patch_classicui_per_screen_dpi(cui)
        self.assertEqual(cui_once, "Font=\"Sans 12\"\nPerScreenDPI=True\n")
        self.assertEqual(patch_classicui_per_screen_dpi(cui_once), cui_once)


if __name__ == "__main__":
    unittest.main()
