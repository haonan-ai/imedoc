"""Tests for v0.26.0: Sogou .scel / text -> Fcitx5 built-in Pinyin (.dict via libime_pinyindict)."""

from __future__ import annotations

import json
import shutil
import subprocess
import tempfile
import threading
import unittest
import urllib.request
from pathlib import Path
from unittest import mock

from imedoc.backup import restore_backup
from imedoc.cli import main
from imedoc.dict_import import (
    import_fcitx5_pinyin_dict,
    list_imported_dicts,
    parse_text_dict,
    remove_imported_dict,
    render_libime_pinyin_txt,
)
from imedoc.models import SystemSnapshot
from imedoc.probe import SystemProbe
from imedoc.webui import create_ui_server


class TestFcitx5PinyinDictImport(unittest.TestCase):
    def test_render_libime_pinyin_txt_formatting_and_filtering(self) -> None:
        parsed = parse_text_dict(
            "'ce'shi 测试词 120\n"
            "'wu'song'pin'yin 雾凇拼音 300\n"
            "无拼音词\t\t50\n",
            name="demo",
        )
        txt, count = render_libime_pinyin_txt(parsed)
        self.assertEqual(count, 2)
        self.assertIn("测试词 ce'shi 120", txt)
        self.assertIn("雾凇拼音 wu'song'pin'yin 300", txt)
        self.assertNotIn("无拼音词", txt)

    def test_dry_run_and_missing_compiler_actionable_hint(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            home = Path(td)
            parsed = parse_text_dict("'ce'shi 测试 100\n", name="sogou_terms")
            snap_arch = SystemSnapshot(os_id="cachyos", os_id_like="arch", home_dir=home)
            slug, dest, count, bid = import_fcitx5_pinyin_dict(snap_arch, parsed, dry_run=True)
            self.assertEqual(slug, "imedoc_sogou_terms")
            self.assertEqual(dest.name, "imedoc_sogou_terms.dict")
            self.assertEqual(count, 1)
            self.assertEqual(bid, "")
            self.assertFalse(dest.exists())

            with mock.patch("imedoc.dict_import.shutil.which", return_value=None):
                with self.assertRaises(RuntimeError) as ctx:
                    import_fcitx5_pinyin_dict(snap_arch, parsed, dry_run=False)
                self.assertIn("sudo pacman -S libime", str(ctx.exception))

    def test_real_libime_pinyindict_compile_list_remove_and_rollback(self) -> None:
        if not shutil.which("libime_pinyindict"):
            self.skipTest("libime_pinyindict not installed in this environment")
        with tempfile.TemporaryDirectory() as td:
            home = Path(td)
            snap = SystemSnapshot(os_id="ubuntu", desktop="kde", session_type="wayland", im_config_active="fcitx5", home_dir=home)
            parsed = parse_text_dict("'ce'shi 测试词 100\n'kai'fa 开发词 200\n", name="dev_pack")

            slug, dest, count, bid = import_fcitx5_pinyin_dict(snap, parsed, dry_run=False)
            self.assertEqual(slug, "imedoc_dev_pack")
            self.assertEqual(count, 2)
            self.assertTrue(dest.is_file())
            self.assertGreater(dest.stat().st_size, 0)

            # Verify binary .dict actually round-trips via libime_pinyindict -d
            dump_path = home / "dumped.txt"
            proc = subprocess.run(["libime_pinyindict", "-d", str(dest), str(dump_path)], capture_output=True, text=True, check=False)
            self.assertEqual(proc.returncode, 0, msg=proc.stderr)
            dumped = dump_path.read_text(encoding="utf-8")
            self.assertIn("测试词 ce'shi 100", dumped)
            self.assertIn("开发词 kai'fa 200", dumped)

            # Listed in list_imported_dicts with target='fcitx5-pinyin'
            listed = list_imported_dicts(snap)
            self.assertEqual(len(listed), 1)
            self.assertEqual(listed[0]["slug"], "imedoc_dev_pack")
            self.assertEqual(listed[0]["target"], "fcitx5-pinyin")

            # Remove & restore via SHA-256 rollback
            rm_bid, removed_path = remove_imported_dict(snap, "imedoc_dev_pack")
            self.assertEqual(removed_path, dest)
            self.assertFalse(dest.exists())
            restore_backup(rm_bid, home_dir=home, reload_runtime=False)
            self.assertTrue(dest.is_file())

            # Rollback initial import removes newly created .dict
            restore_backup(bid, home_dir=home, reload_runtime=False)
            self.assertFalse(dest.exists())

            # CLI & Web UI smoke with mode=fcitx5-pinyin
            txt_file = home / "cli_dict.txt"
            txt_file.write_text("'shu'ru'fa 输入法 150\n", encoding="utf-8")
            self.assertEqual(main(["--home", td, "import-dict", str(txt_file), "--mode", "fcitx5-pinyin"]), 0)
            self.assertTrue((home / ".local/share/fcitx5/pinyin/dictionaries/imedoc_cli_dict.dict").is_file())

            probe = SystemProbe(home_dir=home, session_override="wayland", desktop_override="kde")
            server, token = create_ui_server(probe, host="127.0.0.1", port=0, lang="zh")
            port = server.server_address[1]
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                req = urllib.request.Request(
                    f"http://127.0.0.1:{port}/api/dict/import",
                    data=json.dumps(
                        {
                            "name": "web_pinyin",
                            "text": "'ni'hao 你好 99",
                            "mode": "fcitx5-pinyin",
                            "dry_run": False,
                        }
                    ).encode("utf-8"),
                    headers={"Content-Type": "application/json", "X-Imedoc-Token": token},
                    method="POST",
                )
                with urllib.request.urlopen(req, timeout=5) as resp:
                    res = json.loads(resp.read().decode("utf-8"))
                    self.assertEqual(res["target"], "fcitx5-pinyin")
                    self.assertEqual(res["entry_count"], 1)
                    self.assertTrue(Path(res["dest_path"]).is_file())
            finally:
                server.shutdown()
                server.server_close()


if __name__ == "__main__":
    unittest.main()
