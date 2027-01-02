"""Tests for all 14 diagnostic rules across Ubuntu/GNOME/KDE/Wayland/X11 scenarios."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from imedoc.doctor import render_doctor_report, render_doctor_sarif, run_diagnostics
from imedoc.models import Finding
from tests.fixtures import (
    SAMPLE_CHROME_DESKTOP,
    SAMPLE_VSCODE_DESKTOP,
    SAMPLE_WECHAT_DESKTOP,
    SAMPLE_WPS_DESKTOP,
    make_ubuntu_probe,
)


class TestDoctorSarif(unittest.TestCase):

    def test_sarif_structure_and_severity_mapping(self) -> None:
        finding = Finding(
            code="IME001",
            severity="ERROR",
            title_en="Test title",
            title_zh="测试标题",
            detail_en="Test detail",
            detail_zh="测试详情",
            suggestion_en="Test fix",
            suggestion_zh="测试修复",
        )

        payload = json.loads(render_doctor_sarif([finding]))

        self.assertEqual(payload["version"], "2.1.0")
        self.assertIn("$schema", payload)

        run = payload["runs"][0]
        self.assertEqual(run["tool"]["driver"]["name"], "imedoc")

        result = run["results"][0]
        self.assertEqual(result["ruleId"], "IME001")
        self.assertEqual(result["level"], "error")
        self.assertEqual(result["properties"]["title"], "Test title")
        self.assertEqual(result["properties"]["detail"], "Test detail")
        self.assertEqual(result["properties"]["fix_hint"], "Test fix")

    def test_sarif_redacts_home_directory(self) -> None:
        home = str(Path.home())
        finding = Finding(
            code="IME002",
            severity="WARN",
            title_en="Home path test",
            title_zh="路径测试",
            detail_en=f"Example path: {home}/.config",
            detail_zh=f"示例路径：{home}/.config",
        )

        output = render_doctor_sarif([finding])

        self.assertNotIn(home, output)
        self.assertIn("~/.config", output)
class TestDoctorRules(unittest.TestCase):
    def test_default_ubuntu_2404_with_residual_fcitx4_and_apps(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            probe, _, _ = make_ubuntu_probe(
                Path(td),
                desktop="ubuntu:GNOME",
                session="wayland",
                dpkg_lines=[
                    "rc\tfcitx-bin\t1:4.2.9.9-2build2",
                    "ii\tibus\t1.5.29-2",
                    "ii\tibus-libpinyin\t1.15.7-1",
                ],
                running_comms=["ibus-daemon"],
                im_config_active="ibus",
                apps={
                    "com.microsoft.VSCode.desktop": SAMPLE_VSCODE_DESKTOP,
                    "wechat.desktop": SAMPLE_WECHAT_DESKTOP,
                    "wps-office-wps.desktop": SAMPLE_WPS_DESKTOP,
                },
            )
            snap = probe.collect()
            findings = run_diagnostics(snap)
            codes = {f.code for f in findings}
            self.assertIn("IME001", codes)  # residual fcitx-bin
            self.assertIn("IME003", codes)  # default ibus-libpinyin only
            self.assertIn("IME011", codes)  # missing fonts-noto-cjk
            self.assertIn("IME013", codes)  # VSCode, WeChat, WPS need overrides

            # Verify JSON rendering & Chinese rendering
            js = json.loads(render_doctor_report(snap, findings, lang="zh", as_json=True))
            self.assertEqual(js["recommendation"]["preset"], "gnome-ibus-rime")
            self.assertGreaterEqual(js["summary"]["warnings"], 3)

    def test_gnome_wayland_fcitx5_broken_setup_catches_all_traps(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            probe, _, home = make_ubuntu_probe(
                Path(td),
                desktop="ubuntu:GNOME",
                session="wayland",
                dpkg_lines=[
                    "ii\tsogoupinyin\t4.2.1",
                    "ii\tfcitx5\t5.1.7",
                    "ii\tfcitx5-rime\t5.1.5",
                    "ii\tibus\t1.5.29",
                ],
                running_comms=["fcitx5", "ibus-daemon"],
                im_config_active="fcitx5",
                kimpanel_enabled=False,
                env_files={
                    ".bashrc": "export QT_IM_MODULE=fcitx5\nexport XMODIFIERS=@im=fcitx5\n",
                    ".pam_environment": "GTK_IM_MODULE=ibus\n",
                },
                apps={"google-chrome.desktop": SAMPLE_CHROME_DESKTOP},
            )
            # Create rime-ice schema without librime-plugin-lua
            rime_dir = home / ".local/share/fcitx5/rime"
            rime_dir.mkdir(parents=True)
            (rime_dir / "rime_ice.schema.yaml").write_text("schema:\n  schema_id: rime_ice\n", encoding="utf-8")

            snap = probe.collect()
            findings = run_diagnostics(snap)
            codes = {f.code for f in findings}

            self.assertIn("IME001", codes)  # sogoupinyin installed
            self.assertIn("IME002", codes)  # both fcitx5 and ibus running
            self.assertIn("IME004", codes)  # GNOME Wayland Mutter protocol trade-off
            self.assertIn("IME005", codes)  # kimpanel missing/disabled
            self.assertIn("IME006", codes)  # invalid fcitx5 token in env
            self.assertIn("IME007", codes)  # missing fcitx5 autostart
            self.assertIn("IME008", codes)  # missing fcitx5 frontends
            self.assertIn("IME010", codes)  # missing librime-plugin-lua
            self.assertIn("IME013", codes)  # Chrome override missing
            self.assertIn("IME014", codes)  # deprecated ~/.pam_environment

    def test_healthy_kde_wayland_fcitx5_reports_ok(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            probe, _, home = make_ubuntu_probe(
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
                    ".config/fcitx5/config": "[Behavior]\nActiveByDefault=True\nShareInputState=All\n",
                },
            )
            rime_dir = home / ".local/share/fcitx5/rime"
            rime_dir.mkdir(parents=True)
            (rime_dir / "rime_ice.schema.yaml").write_text("schema:\n  schema_id: rime_ice\n", encoding="utf-8")

            snap = probe.collect()
            findings = run_diagnostics(snap)
            self.assertEqual(len(findings), 1)
            self.assertEqual(findings[0].code, "IME000")
            self.assertEqual(findings[0].severity, "OK")

    def test_wanxiang_missing_octagram_and_daemon_stopped(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            probe, _, home = make_ubuntu_probe(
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
                running_comms=[],  # daemon not running!
                im_config_active="fcitx5",
            )
            rime_dir = home / ".local/share/fcitx5/rime"
            rime_dir.mkdir(parents=True)
            (rime_dir / "wanxiang.schema.yaml").write_text("schema:\n", encoding="utf-8")

            snap = probe.collect()
            findings = run_diagnostics(snap)
            codes = {f.code for f in findings}
            self.assertIn("IME010", codes)  # missing octagram plugin
            self.assertIn("IME012", codes)  # daemon not running

    def test_skips_nodisplay_desktop_entries_and_infers_x11_from_gdm(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            hidden_chrome = SAMPLE_CHROME_DESKTOP.replace(
                "Type=Application",
                "Type=Application\nNoDisplay=true",
            )
            probe, root, _ = make_ubuntu_probe(
                Path(td),
                desktop="ubuntu:GNOME",
                session="tty",
                apps={
                    "com.google.Chrome.desktop": hidden_chrome,
                    "google-chrome.desktop": SAMPLE_CHROME_DESKTOP,
                },
            )
            (root / "etc/gdm3").mkdir(parents=True, exist_ok=True)
            (root / "etc/gdm3/custom.conf").write_text("[daemon]\nWaylandEnable=false\n", encoding="utf-8")

            snap = probe.collect()
            self.assertEqual(snap.session_type, "x11")
            fnames = [a.desktop_filename for a in snap.installed_apps]
            self.assertEqual(fnames, ["google-chrome.desktop"])

    def test_im_config_reads_active_line_not_autobase_and_ignores_locale_only_pam_env(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            # Simulates exact real Ubuntu state immediately after `im-config -n fcitx5` before logout:
            # line 2 is fcitx5, line 5 (AUTOBASE) is ibus, old ibus-daemon still running,
            # and ~/.pam_environment only contains LC_* / LANG settings.
            probe, _, _ = make_ubuntu_probe(
                Path(td),
                desktop="ubuntu:GNOME",
                session="x11",
                dpkg_lines=["ii\tfcitx5\t5.1.7", "ii\tfcitx5-rime\t5.1.5"],
                running_comms=["ibus-daemon"],
                im_config_active="fcitx5",
                im_config_auto="fcitx5",
                env_files={".pam_environment": "LANG DEFAULT=zh_CN.UTF-8\nLC_TIME DEFAULT=zh_CN.UTF-8\n"},
            )
            snap = probe.collect()
            self.assertEqual(snap.im_config_active, "fcitx5")
            self.assertEqual(snap.active_framework, "fcitx5")
            findings = run_diagnostics(snap)
            codes = {f.code for f in findings}
            self.assertNotIn("IME014", codes)  # locale-only .pam_environment must NOT warn
            self.assertIn("IME015", codes)     # missing fcitx5 profile MUST warn
            self.assertIn("IME016", codes)     # default per-window English behavior MUST inform


if __name__ == "__main__":
    unittest.main()
