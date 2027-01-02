"""Tests for v0.27.0: IME035 strict Snap sandbox + Fcitx5 diagnostic rule."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from imedoc.doctor import render_doctor_report, render_doctor_sarif, run_diagnostics
from tests.fixtures import make_ubuntu_probe

SAMPLE_FIREFOX_SNAP = """[Desktop Entry]
Type=Application
Name=Firefox Web Browser
Exec=env BAMF_DESKTOP_FILE_HINT=/var/lib/snapd/desktop/applications/firefox_firefox.desktop /snap/bin/firefox %u
"""

SAMPLE_SNAP_STORE = """[Desktop Entry]
Type=Application
Name=App Center
Exec=/snap/bin/snap-store
"""


class TestIme035SnapFcitx5(unittest.TestCase):
    def test_ime035_fires_for_snap_apps_under_fcitx5_on_gnome_wayland_and_x11(self) -> None:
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
            (snap_dir / "snap-store_ubuntu-software.desktop").write_text(SAMPLE_SNAP_STORE, encoding="utf-8")

            snap = probe.collect()
            self.assertEqual(snap.snap_desktop_apps, ("firefox_firefox.desktop",))
            findings = run_diagnostics(snap)
            ime035 = [f for f in findings if f.code == "IME035"]
            self.assertEqual(len(ime035), 1)
            self.assertEqual(ime035[0].severity, "WARN")
            self.assertIn("firefox_firefox.desktop", ime035[0].title_en)
            self.assertIn("im-fcitx5.so", ime035[0].detail_en)
            self.assertIn("GTK_IM_MODULE=ibus", ime035[0].suggestion_zh)

            # Verify JSON and SARIF outputs include IME035 cleanly
            rep = json.loads(render_doctor_report(snap, findings, lang="zh", as_json=True))
            self.assertIn("IME035", {f["code"] for f in rep["findings"]})
            sarif = json.loads(render_doctor_sarif(findings, lang="en", home_dir=home))
            self.assertIn("IME035", {r["ruleId"] for r in sarif["runs"][0]["results"]})

    def test_ime035_silent_for_ibus_and_clean_kde_wayland(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            # IBus stack does not suffer from missing im-fcitx5.so in Snaps
            probe_ibus, sys_root1, _ = make_ubuntu_probe(
                Path(td) / "ibus",
                desktop="ubuntu:GNOME",
                session="wayland",
                dpkg_lines=["ii\tibus\t1.5.29", "ii\tibus-rime\t1.5.0"],
                running_comms=["ibus-daemon"],
                im_config_active="ibus",
            )
            sd1 = sys_root1 / "var/lib/snapd/desktop/applications"
            sd1.mkdir(parents=True, exist_ok=True)
            (sd1 / "firefox_firefox.desktop").write_text(SAMPLE_FIREFOX_SNAP, encoding="utf-8")
            self.assertNotIn("IME035", {f.code for f in run_diagnostics(probe_ibus.collect())})

            # KDE Wayland without forced GTK_IM_MODULE=fcitx uses native text-input-v3 cleanly
            probe_kde, sys_root2, _ = make_ubuntu_probe(
                Path(td) / "kde",
                desktop="KDE",
                session="wayland",
                dpkg_lines=["ii\tfcitx5\t5.1.7", "ii\tfcitx5-rime\t5.1.5"],
                running_comms=["fcitx5"],
                im_config_active="fcitx5",
            )
            sd2 = sys_root2 / "var/lib/snapd/desktop/applications"
            sd2.mkdir(parents=True, exist_ok=True)
            (sd2 / "firefox_firefox.desktop").write_text(SAMPLE_FIREFOX_SNAP, encoding="utf-8")
            self.assertNotIn("IME035", {f.code for f in run_diagnostics(probe_kde.collect())})

            # System snap-store alone does not trigger IME035 even on GNOME Wayland + Fcitx5
            probe_sys, sys_root3, _ = make_ubuntu_probe(
                Path(td) / "sys_only",
                desktop="ubuntu:GNOME",
                session="wayland",
                dpkg_lines=["ii\tfcitx5\t5.1.7", "ii\tfcitx5-rime\t5.1.5"],
                running_comms=["fcitx5"],
                im_config_active="fcitx5",
            )
            sd3 = sys_root3 / "var/lib/snapd/desktop/applications"
            sd3.mkdir(parents=True, exist_ok=True)
            (sd3 / "snap-store_ubuntu-software.desktop").write_text(SAMPLE_SNAP_STORE, encoding="utf-8")
            self.assertEqual(probe_sys.collect().snap_desktop_apps, ())
            self.assertNotIn("IME035", {f.code for f in run_diagnostics(probe_sys.collect())})


if __name__ == "__main__":
    unittest.main()
