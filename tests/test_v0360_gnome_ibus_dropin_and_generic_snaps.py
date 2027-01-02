"""Tests for v0.36.0: GNOME IBus crash-loop drop-in auto-fix (IME002) & generic strict-Snap auto-fix (IME035)."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from imedoc.backup import restore_backup
from imedoc.doctor import run_diagnostics
from imedoc.fixer import GNOME_IBUS_DROPIN_REL, apply_fixes, plan_fixes
from imedoc.models import PackageStatus
from imedoc.probe import SystemProbe


class _GnomeDualDaemonAndSnapProbe(SystemProbe):
    def __init__(self, *, home_dir: Path, sys_root: Path, running: set[str]) -> None:
        super().__init__(home_dir=home_dir, root_dir=sys_root, session_override="x11", desktop_override="gnome")
        self._running = running

    def collect(self):
        snap = super().collect()
        snap.im_config_active = "fcitx5"
        snap.packages["fcitx5"] = PackageStatus(name="fcitx5", state="ii")
        snap.running_daemons = set(self._running)
        return snap


class GnomeIbusDropinAndGenericSnapTests(unittest.TestCase):
    def test_ime002_gnome_ibus_dropin_autofix_and_rollback(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            home = root / "home"
            sys_root = root / "sys"
            home.mkdir()
            sys_root.mkdir()

            probe = _GnomeDualDaemonAndSnapProbe(home_dir=home, sys_root=sys_root, running={"fcitx5", "ibus"})
            snap = probe.collect()
            ime002 = [f for f in run_diagnostics(snap) if f.code == "IME002"]
            self.assertEqual(len(ime002), 1)
            self.assertTrue(ime002[0].auto_fixable)
            self.assertEqual(ime002[0].fix_category, "daemon")

            actions = plan_fixes(
                snap,
                include_env=False,
                include_autostart=False,
                include_apps=False,
                include_profile=False,
                include_behavior=False,
                include_daemon=True,
            )
            self.assertEqual(len(actions), 1)
            self.assertEqual(actions[0].category, "daemon")

            bid, _, written = apply_fixes(actions, home_dir=home, refresh_desktop_db=False)
            dropin = home / GNOME_IBUS_DROPIN_REL
            self.assertTrue(dropin.is_file())
            self.assertIn("ConditionPathExists=!/usr/bin/fcitx5", dropin.read_text(encoding="utf-8"))
            self.assertEqual(len(written), 1)

            # Idempotent on re-run
            self.assertEqual(
                plan_fixes(
                    snap,
                    include_env=False,
                    include_autostart=False,
                    include_apps=False,
                    include_profile=False,
                    include_behavior=False,
                    include_daemon=True,
                ),
                [],
            )

            # Rollback removes the drop-in cleanly
            restore_backup(bid, home_dir=home, reload_runtime=False)
            self.assertFalse(dropin.exists())

    def test_generic_strict_snap_losslesscut_auto_discovered_and_autofixed(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            home = root / "home"
            sys_root = root / "sys"
            snap_apps = sys_root / "var/lib/snapd/desktop/applications"
            snap_meta = sys_root / "snap/losslesscut/current/meta"
            snap_apps.mkdir(parents=True)
            snap_meta.mkdir(parents=True)
            home.mkdir()

            (snap_meta / "snap.yaml").write_text("name: losslesscut\nconfinement: strict\n", encoding="utf-8")
            (snap_apps / "losslesscut_losslesscut.desktop").write_text(
                "[Desktop Entry]\nX-SnapInstanceName=losslesscut\nName=LosslessCut\nExec=/snap/bin/losslesscut %U\nType=Application\n",
                encoding="utf-8",
            )

            probe = _GnomeDualDaemonAndSnapProbe(home_dir=home, sys_root=sys_root, running={"fcitx5"})
            snap1 = probe.collect()
            app_ids = {a.app_id for a in snap1.installed_apps}
            self.assertIn("snap-losslesscut", app_ids)

            ime035 = [f for f in run_diagnostics(snap1) if f.code == "IME035"]
            self.assertEqual(len(ime035), 1)
            self.assertTrue(ime035[0].auto_fixable)
            self.assertEqual(ime035[0].fix_category, "apps")

            actions = plan_fixes(
                snap1,
                include_env=False,
                include_autostart=False,
                include_profile=False,
                include_behavior=False,
                include_daemon=False,
                include_apps=True,
            )
            self.assertEqual(len(actions), 1)
            bid, _, _ = apply_fixes(actions, home_dir=home, refresh_desktop_db=False)
            override = home / ".local/share/applications/losslesscut_losslesscut.desktop"
            self.assertTrue(override.is_file())
            txt = override.read_text(encoding="utf-8")
            self.assertIn("GTK_IM_MODULE=ibus", txt)
            self.assertIn("IBUS_USE_PORTAL=1", txt)
            self.assertIn("XMODIFIERS=@im=fcitx", txt)

            # IME035 clears automatically!
            snap2 = probe.collect()
            self.assertNotIn("IME035", {f.code for f in run_diagnostics(snap2)})

            # Rollback restores cleanly and IME035 returns
            restore_backup(bid, home_dir=home, reload_runtime=False)
            self.assertFalse(override.exists())
            self.assertIn("IME035", {f.code for f in run_diagnostics(probe.collect())})


if __name__ == "__main__":
    unittest.main()
