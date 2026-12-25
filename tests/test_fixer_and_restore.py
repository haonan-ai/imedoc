"""Tests for safe fix planning, diff preview, idempotency, and byte-exact rollback."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from imedoc.backup import list_backups, restore_backup
from imedoc.fixer import apply_fixes, format_diff_preview, patch_fcitx5_config_behavior, plan_fixes
from tests.fixtures import (
    SAMPLE_CHROME_DESKTOP,
    SAMPLE_VSCODE_DESKTOP,
    SAMPLE_WECHAT_DESKTOP,
    SAMPLE_WPS_DESKTOP,
    make_ubuntu_probe,
)


class TestFixerAndRestore(unittest.TestCase):
    def test_gnome_wayland_fcitx5_fix_idempotency_and_exact_restore(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            bashrc_orig = "# user bashrc\nexport QT_IM_MODULE=fcitx5\nexport XMODIFIERS=@im=fcitx5\n"
            probe, _, home = make_ubuntu_probe(
                Path(td),
                desktop="ubuntu:GNOME",
                session="wayland",
                dpkg_lines=["ii\tfcitx5\t5.1.7"],
                running_comms=["fcitx5"],
                im_config_active="fcitx5",
                env_files={".bashrc": bashrc_orig},
                apps={
                    "com.microsoft.VSCode.desktop": SAMPLE_VSCODE_DESKTOP,
                    "google-chrome.desktop": SAMPLE_CHROME_DESKTOP,
                    "wechat.desktop": SAMPLE_WECHAT_DESKTOP,
                    "wps-office-wps.desktop": SAMPLE_WPS_DESKTOP,
                },
            )
            snap = probe.collect()
            actions = plan_fixes(snap)
            action_ids = {a.action_id for a in actions}

            self.assertIn("env-sanitize:.bashrc", action_ids)
            self.assertIn("env:environment.d", action_ids)
            self.assertIn("autostart:fcitx5", action_ids)
            self.assertIn("profile:fcitx5-rime", action_ids)
            self.assertIn("behavior:fcitx5-config", action_ids)
            self.assertIn("app:com.microsoft.VSCode.desktop", action_ids)
            self.assertIn("app:google-chrome.desktop", action_ids)
            self.assertIn("app:wechat.desktop", action_ids)
            self.assertIn("app:wps-office-wps.desktop", action_ids)

            # Verify diff preview contains expected changes
            diff_text = format_diff_preview(actions, lang="en")
            self.assertIn("--ozone-platform=x11", diff_text)
            self.assertIn("QT_IM_MODULE=fcitx", diff_text)

            # Apply fixes
            bid, snap_dir, written = apply_fixes(actions, home_dir=home, refresh_desktop_db=False)
            self.assertTrue(snap_dir.is_dir())
            self.assertEqual(len(written), len(actions))

            # Verify .bashrc was sanitized cleanly
            self.assertEqual(
                (home / ".bashrc").read_text(encoding="utf-8"),
                "# user bashrc\nexport QT_IM_MODULE=fcitx\nexport XMODIFIERS=@im=fcitx\n",
            )
            # Verify user-local override created (never touching system /usr/share/applications)
            user_vscode = home / ".local/share/applications/com.microsoft.VSCode.desktop"
            self.assertTrue(user_vscode.is_file())
            self.assertIn("--ozone-platform=x11", user_vscode.read_text(encoding="utf-8"))

            # Re-probe and plan again -> MUST be strictly idempotent (0 changes!)
            snap2 = probe.collect()
            actions2 = plan_fixes(snap2)
            self.assertEqual(actions2, [])

            # Restore snapshot -> byte-for-byte original state!
            backups = list_backups(home_dir=home)
            self.assertEqual(len(backups), 1)
            restored_id, restored_paths = restore_backup(bid, home_dir=home)
            self.assertEqual(restored_id, bid)
            self.assertEqual(len(restored_paths), len(actions))
            self.assertEqual((home / ".bashrc").read_text(encoding="utf-8"), bashrc_orig)
            self.assertFalse(user_vscode.exists())
            self.assertFalse((home / ".config/autostart/fcitx5.desktop").exists())
            self.assertFalse((home / ".config/environment.d/60-imedoc.conf").exists())
            self.assertFalse((home / ".config/fcitx5/profile").exists())
            self.assertFalse((home / ".config/fcitx5/config").exists())

    def test_kde_wayland_uses_native_wayland_ime_flags_for_vscode(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            probe, _, _ = make_ubuntu_probe(
                Path(td),
                desktop="KDE",
                session="wayland",
                dpkg_lines=["ii\tfcitx5\t5.1.7"],
                running_comms=["fcitx5"],
                im_config_active="fcitx5",
                apps={"com.microsoft.VSCode.desktop": SAMPLE_VSCODE_DESKTOP},
            )
            snap = probe.collect()
            actions = plan_fixes(snap, include_env=True, include_autostart=False, include_apps=True, include_profile=False, include_behavior=False)
            app_act = next(a for a in actions if a.action_id == "app:com.microsoft.VSCode.desktop")
            self.assertIn("--enable-wayland-ime", app_act.new_content)
            self.assertIn("--wayland-text-input-version=3", app_act.new_content)
            # On KDE Wayland, environment.d must NOT set global GTK_IM_MODULE=fcitx
            env_act = next(a for a in actions if a.action_id == "env:environment.d")
            self.assertIn("XMODIFIERS=@im=fcitx", env_act.new_content)
            self.assertNotIn("GTK_IM_MODULE=fcitx", env_act.new_content)

    def test_backup_checksum_tamper_detection(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            probe, _, home = make_ubuntu_probe(
                Path(td),
                desktop="KDE",
                session="wayland",
                dpkg_lines=["ii\tfcitx5\t5.1.7"],
                running_comms=["fcitx5"],
                im_config_active="fcitx5",
                env_files={".bashrc": "export QT_IM_MODULE=fcitx5\n"},
            )
            snap = probe.collect()
            actions = plan_fixes(snap, include_autostart=False, include_apps=False, include_profile=False, include_behavior=False)
            bid, snap_dir, _ = apply_fixes(actions, home_dir=home, refresh_desktop_db=False)
            # Tamper with backed-up file
            backed = next(iter((snap_dir / "files").iterdir()))
            backed.write_text("CORRUPTED", encoding="utf-8")
            with self.assertRaises(ValueError):
                restore_backup(bid, home_dir=home)

    def test_patch_fcitx5_config_preserves_custom_hotkeys(self) -> None:
        existing = (
            "[Hotkey/TriggerKeys]\n"
            "0=Super+space\n\n"
            "[Behavior]\n"
            "ActiveByDefault=False\n"
            "PreeditEnabledByDefault=True\n"
            "ShareInputState=No\n"
        )
        patched = patch_fcitx5_config_behavior(existing)
        self.assertIn("0=Super+space", patched)
        self.assertIn("PreeditEnabledByDefault=True", patched)
        self.assertIn("ActiveByDefault=True", patched)
        self.assertIn("ShareInputState=All", patched)
        self.assertNotIn("ActiveByDefault=False", patched)
        self.assertNotIn("ShareInputState=No", patched)
        # Strict idempotency
        self.assertEqual(patch_fcitx5_config_behavior(patched), patched)


if __name__ == "__main__":
    unittest.main()
