"""Tests for v0.28.0: Strict Snap Fcitx5-IBus portal auto-fix (`GTK_IM_MODULE=ibus` + `IBUS_USE_PORTAL=1`) & Firefox/GIMP Snap."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from imedoc.apps import APP_RULES
from imedoc.backup import restore_backup
from imedoc.doctor import run_diagnostics
from imedoc.fixer import apply_fixes, plan_fixes
from tests.fixtures import make_ubuntu_probe

SAMPLE_FIREFOX_SNAP = """[Desktop Entry]
X-SnapInstanceName=firefox
Type=Application
Name=Firefox
Exec=/snap/bin/firefox %u
"""

SAMPLE_CHROMIUM_SNAP = """[Desktop Entry]
X-SnapInstanceName=chromium
Type=Application
Name=Chromium
Exec=/snap/bin/chromium %U
"""

SAMPLE_VSCODE_CLASSIC_SNAP = """[Desktop Entry]
X-SnapInstanceName=code
Type=Application
Name=Visual Studio Code
Exec=/snap/bin/code %F
"""

SAMPLE_FIREFOX_DEB = """[Desktop Entry]
Type=Application
Name=Firefox
Exec=/usr/bin/firefox %u
"""


class TestStrictSnapIbusBridgeAutoFix(unittest.TestCase):
    def test_strict_firefox_and_chromium_snaps_autofix_with_ibus_portal_and_clear_ime035(self) -> None:
        self.assertGreaterEqual(len(APP_RULES), 42)
        with tempfile.TemporaryDirectory() as td:
            probe, sys_root, home = make_ubuntu_probe(
                Path(td),
                desktop="ubuntu:GNOME",
                session="wayland",
                dpkg_lines=["ii\tfcitx5\t5.1.7", "ii\tfcitx5-rime\t5.1.5", "ii\tfcitx5-frontend-all\t5.1.7"],
                running_comms=["fcitx5"],
                im_config_active="fcitx5",
            )
            snap_dir = sys_root / "var/lib/snapd/desktop/applications"
            snap_dir.mkdir(parents=True, exist_ok=True)
            (snap_dir / "firefox_firefox.desktop").write_text(SAMPLE_FIREFOX_SNAP, encoding="utf-8")
            (snap_dir / "chromium_chromium.desktop").write_text(SAMPLE_CHROMIUM_SNAP, encoding="utf-8")
            (snap_dir / "code_code.desktop").write_text(SAMPLE_VSCODE_CLASSIC_SNAP, encoding="utf-8")
            # Explicitly declare confinement in /snap/<name>/current/meta/snap.yaml
            for name, conf in (("firefox", "strict"), ("chromium", "strict"), ("code", "classic")):
                meta = sys_root / f"snap/{name}/current/meta/snap.yaml"
                meta.parent.mkdir(parents=True, exist_ok=True)
                meta.write_text(f"name: {name}\nconfinement: {conf}\n", encoding="utf-8")

            snap1 = probe.collect()
            # Classic VS Code snap must NOT appear in strict snap_desktop_apps
            self.assertEqual(snap1.snap_desktop_apps, ("chromium_chromium.desktop", "firefox_firefox.desktop"))
            ime035 = [f for f in run_diagnostics(snap1) if f.code == "IME035"]
            self.assertEqual(len(ime035), 1)
            self.assertTrue(ime035[0].auto_fixable)
            self.assertEqual(ime035[0].fix_category, "apps")

            actions = plan_fixes(snap1, include_env=False, include_autostart=False, include_profile=False, include_behavior=False)
            by_name = {a.target_path.name: a for a in actions}
            self.assertIn("firefox_firefox.desktop", by_name)
            self.assertIn("chromium_chromium.desktop", by_name)
            self.assertIn("code_code.desktop", by_name)

            # Strict Firefox Snap gets IBus portal bridge (no Chromium --ozone flags!)
            ff_new = by_name["firefox_firefox.desktop"].new_content
            self.assertIn("GTK_IM_MODULE=ibus", ff_new)
            self.assertIn("IBUS_USE_PORTAL=1", ff_new)
            self.assertIn("XMODIFIERS=@im=fcitx", ff_new)
            self.assertNotIn("--ozone-platform", ff_new)

            # Strict Chromium Snap on GNOME Wayland gets XWayland + IBus portal bridge
            cr_new = by_name["chromium_chromium.desktop"].new_content
            self.assertIn("GTK_IM_MODULE=ibus", cr_new)
            self.assertIn("IBUS_USE_PORTAL=1", cr_new)
            self.assertIn("--ozone-platform=x11", cr_new)

            # Classic VS Code Snap keeps normal GTK_IM_MODULE=fcitx
            vs_new = by_name["code_code.desktop"].new_content
            self.assertIn("GTK_IM_MODULE=fcitx", vs_new)
            self.assertNotIn("IBUS_USE_PORTAL=1", vs_new)

            # Apply fixes -> idempotent + IME035 clears automatically!
            bid, _, _ = apply_fixes(actions, home_dir=home, tag="snap-fix")
            snap2 = probe.collect()
            self.assertNotIn("IME035", {f.code for f in run_diagnostics(snap2)})
            second_actions = plan_fixes(snap2, include_env=False, include_autostart=False, include_profile=False, include_behavior=False)
            self.assertEqual(second_actions, [])

            # Rollback removes overrides cleanly and IME035 returns
            restore_backup(bid, home_dir=home, reload_runtime=False)
            self.assertFalse((home / ".local/share/applications/firefox_firefox.desktop").exists())
            self.assertIn("IME035", {f.code for f in run_diagnostics(probe.collect())})

    def test_non_snap_firefox_deb_is_not_overridden(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            probe, _, _ = make_ubuntu_probe(
                Path(td),
                desktop="ubuntu:GNOME",
                session="x11",
                dpkg_lines=["ii\tfcitx5\t5.1.7", "ii\tfcitx5-rime\t5.1.5"],
                running_comms=["fcitx5"],
                im_config_active="fcitx5",
                apps={"firefox.desktop": SAMPLE_FIREFOX_DEB},
            )
            snap = probe.collect()
            actions = plan_fixes(snap, include_env=False, include_autostart=False, include_profile=False, include_behavior=False)
            self.assertEqual(actions, [])


if __name__ == "__main__":
    unittest.main()
