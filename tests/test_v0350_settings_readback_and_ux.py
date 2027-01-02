"""Regression tests for v0.35.0 real settings readback, per-category fix, and distinct app sub-labels."""

from __future__ import annotations

import json
import tempfile
import threading
import unittest
import urllib.request
from pathlib import Path

from imedoc.models import PackageStatus
from imedoc.probe import SystemProbe
from imedoc.status import read_current_settings
from imedoc.webui import _format_app_label, create_ui_server


class _Fcitx5StubProbe(SystemProbe):
    def collect(self):
        snap = super().collect()
        snap.im_config_active = "fcitx5"
        snap.packages["fcitx5"] = PackageStatus(name="fcitx5", state="ii")
        return snap


class SettingsReadbackAndUXTests(unittest.TestCase):
    def test_read_current_settings_parses_fcitx5_and_rime_configs(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            home = Path(td)
            cdir = home / ".config/fcitx5/conf"
            cdir.mkdir(parents=True)
            (home / ".config/fcitx5/config").write_text(
                "[Hotkey/TriggerKeys]\n0=Super+space\n",
                encoding="utf-8",
            )
            (cdir / "classicui.conf").write_text(
                'Vertical Candidate List=True\nFont="Noto Sans CJK SC 16"\nPerScreenDPI=True\nTheme=imedoc-nord-dark\n',
                encoding="utf-8",
            )
            (cdir / "rime.conf").write_text("PreeditMode=Do not show\n", encoding="utf-8")
            (cdir / "punctuation.conf").write_text("HalfWidthPuncAfterLetterOrNumber=True\n", encoding="utf-8")
            (cdir / "pinyin.conf").write_text(
                "CloudPinyinEnabled=True\n\n[Fuzzy]\nZ_ZH=True\nL_N=True\n",
                encoding="utf-8",
            )
            (cdir / "cloudpinyin.conf").write_text("Backend=Baidu\n", encoding="utf-8")

            rdir = home / ".local/share/fcitx5/rime"
            rdir.mkdir(parents=True)
            (rdir / "default.custom.yaml").write_text(
                "patch:\n  schema_list:\n    - schema: double_pinyin_flypy\n"
                "  menu/page_size: 7\n  ascii_composer/switch_key/Shift_L: commit_code\n",
                encoding="utf-8",
            )

            snap = SystemProbe(home_dir=home, session_override="x11", desktop_override="gnome").collect()
            s = read_current_settings(snap)
            self.assertEqual(s["layout"], "vertical")
            self.assertEqual(s["font_size"], 16)
            self.assertTrue(s["hidpi"])
            self.assertEqual(s["theme"], "imedoc-nord-dark")
            self.assertEqual(s["hotkey"], "super+space")
            self.assertEqual(s["page_size"], 7)
            self.assertEqual(s["schema"], "flypy")
            self.assertEqual(s["shift_behavior"], "commit_code")
            self.assertEqual(s["preedit_mode"], "none")
            self.assertTrue(s["smart_punctuation"])
            self.assertEqual(s["cloud_pinyin"], "baidu")
            self.assertEqual(s["fuzzy"], ["l-n", "zh-z"])

    def test_wps_multi_desktop_labels_are_distinct(self) -> None:
        self.assertIn("表格 (ET)", _format_app_label("WPS Office", "wps-office-et.desktop", "zh"))
        self.assertIn("PDF", _format_app_label("WPS Office", "wps-office-pdf.desktop", "en"))
        self.assertIn("演示 (WPP)", _format_app_label("WPS Office", "wps-office-wpp.desktop", "zh"))
        self.assertEqual(_format_app_label("Firefox", "firefox_firefox.desktop", "zh"), "Firefox")

    def test_per_category_fix_only_touches_requested_category(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            home = Path(td)
            (home / ".config/fcitx5").mkdir(parents=True)
            probe = _Fcitx5StubProbe(home_dir=home, session_override="wayland", desktop_override="gnome")
            srv, token = create_ui_server(probe, host="127.0.0.1", port=0, lang="zh")
            t = threading.Thread(target=srv.serve_forever, daemon=True)
            t.start()
            try:
                req = urllib.request.Request(
                    f"http://127.0.0.1:{srv.server_port}/api/fix/apply",
                    data=json.dumps({"category": "autostart", "lang": "zh"}).encode("utf-8"),
                    headers={"Content-Type": "application/json", "X-Imedoc-Token": token},
                    method="POST",
                )
                with urllib.request.urlopen(req, timeout=5) as resp:
                    res = json.loads(resp.read().decode("utf-8"))
                self.assertGreaterEqual(res["written_count"], 1)
                self.assertTrue((home / ".config/autostart/fcitx5.desktop").is_file())
                self.assertFalse((home / ".config/environment.d/60-imedoc.conf").is_file())
            finally:
                srv.shutdown()
                srv.server_close()
                t.join(timeout=2)


if __name__ == "__main__":
    unittest.main()
