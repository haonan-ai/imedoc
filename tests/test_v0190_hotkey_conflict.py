"""Unit tests for imedoc v0.19.0 — IME034 Fcitx5 Control+space vs IDE autocomplete hotkey conflict."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from imedoc.doctor import run_diagnostics
from imedoc.models import InstalledApp, PackageStatus, SystemSnapshot
from imedoc.probe import SystemProbe


class TestIme034HotkeyConflict(unittest.TestCase):
    def test_probe_parses_fcitx5_trigger_keys_and_doctor_flags_ime034_with_ide(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            home = Path(td)
            cfg = home / ".config/fcitx5/config"
            cfg.parent.mkdir(parents=True)
            cfg.write_text(
                "[Hotkey/TriggerKeys]\n0=Control+space\n1=Zenkaku_Hankaku\n\n[Behavior]\nActiveByDefault=False\n",
                encoding="utf-8",
            )
            prober = SystemProbe(home_dir=home, root_dir=home)
            keys = prober._detect_fcitx5_trigger_keys()
            self.assertEqual(keys, ("Control+space", "Zenkaku_Hankaku"))

            snap = SystemSnapshot(
                os_id="ubuntu",
                desktop="kde",
                session_type="wayland",
                packages={"fcitx5": PackageStatus("fcitx5", "ii", "5.1")},
                running_daemons={"fcitx5"},
                fcitx5_trigger_keys=keys,
                installed_apps=[
                    InstalledApp(
                        app_id="vscode",
                        display_name="VS Code",
                        category="electron",
                        desktop_filename="code.desktop",
                        system_path=home / "code.desktop",
                        user_path=None,
                        active_path=home / "code.desktop",
                    )
                ],
                home_dir=home,
            )
            codes = {f.code for f in run_diagnostics(snap)}
            self.assertIn("IME034", codes)

    def test_ime034_clears_when_rebound_to_super_space_or_no_ide_installed(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            home = Path(td)
            snap_super = SystemSnapshot(
                os_id="ubuntu",
                desktop="kde",
                session_type="wayland",
                packages={"fcitx5": PackageStatus("fcitx5", "ii", "5.1")},
                running_daemons={"fcitx5"},
                fcitx5_trigger_keys=("Super+space",),
                installed_apps=[
                    InstalledApp(
                        app_id="vscode",
                        display_name="VS Code",
                        category="electron",
                        desktop_filename="code.desktop",
                        system_path=home / "code.desktop",
                        user_path=None,
                        active_path=home / "code.desktop",
                    )
                ],
                home_dir=home,
            )
            self.assertNotIn("IME034", {f.code for f in run_diagnostics(snap_super)})

            snap_no_ide = SystemSnapshot(
                os_id="ubuntu",
                desktop="kde",
                session_type="wayland",
                packages={"fcitx5": PackageStatus("fcitx5", "ii", "5.1")},
                running_daemons={"fcitx5"},
                fcitx5_trigger_keys=("Control+space",),
                installed_apps=[],
                home_dir=home,
            )
            self.assertNotIn("IME034", {f.code for f in run_diagnostics(snap_no_ide)})


if __name__ == "__main__":
    unittest.main()
