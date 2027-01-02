"""Tests for v0.29.0: Baidu .bdict/.bcd, QQ Pinyin .qpyd binary parsers, and `imedoc export-dict`."""

from __future__ import annotations

import base64
import json
import shutil
import struct
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
import zlib
from pathlib import Path

from imedoc.cli import main
from imedoc.dict_import import (
    _BDICT_SHENGMU,
    _BDICT_YUNMU,
    export_user_dicts,
    import_fcitx5_pinyin_dict,
    load_dictionary_file,
    parse_bdict_bytes,
    parse_qpyd_bytes,
    plan_dict_import,
)
from imedoc.fixer import apply_fixes
from imedoc.models import SystemSnapshot
from imedoc.phrases import add_custom_phrase
from imedoc.probe import SystemProbe
from imedoc.webui import create_ui_server


def _build_synthetic_bdict(
    title: str,
    cn_entries: list[tuple[list[tuple[str, str]], str, int]],
    en_entries: list[tuple[str, int]] | None = None,
    mix_entries: list[tuple[str, str, int]] | None = None,
) -> bytes:
    header = bytearray(0x350)
    header[0:4] = b"bipt"
    t_b = title.encode("utf-16-le")
    header[0x90 : 0x90 + len(t_b)] = t_b

    cn_buf = bytearray()
    for syl_pairs, word, freq in cn_entries:
        cn_buf += struct.pack("<HH", len(syl_pairs), freq)
        for sm, ym in syl_pairs:
            if sm == "\xff":
                cn_buf += bytes([0xFF, ord(ym)])
            else:
                cn_buf += bytes([_BDICT_SHENGMU.index(sm), _BDICT_YUNMU.index(ym)])
        cn_buf += word.encode("utf-16-le")

    en_buf = bytearray()
    for w, freq in en_entries or []:
        wb = w.encode("ascii")
        en_buf += struct.pack("<HH", len(wb), freq) + wb

    mix_buf = bytearray()
    for code, word, freq in mix_entries or []:
        cb = code.encode("utf-16-le")
        wb = word.encode("utf-16-le")
        mix_buf += struct.pack("<HHHH", len(code), freq, 0, len(word)) + cb + wb

    cn_off = 0x350
    en_off = cn_off + len(cn_buf) if en_buf else 0
    mix_off = (cn_off + len(cn_buf) + len(en_buf)) if mix_buf else 0

    struct.pack_into("<II", header, 0x40, cn_off, len(cn_buf))
    struct.pack_into("<II", header, 0x50, en_off, len(en_buf))
    struct.pack_into("<II", header, 0x60, mix_off, len(mix_buf))
    struct.pack_into("<III", header, 0x70, len(cn_entries), len(en_entries or []), len(mix_entries or []))
    return bytes(header) + bytes(cn_buf) + bytes(en_buf) + bytes(mix_buf)


def _build_synthetic_qpyd(
    name: str,
    entries: list[tuple[str, str]],
) -> bytes:
    info_bytes = f"Name: {name}\nType: Tech\nIntro: Test QQ dict\n".encode("utf-16-le")
    info_off = 0x48
    zip_off = info_off + len(info_bytes)

    idx_buf = bytearray()
    data_buf = bytearray()
    base_data_off = len(entries) * 10
    for py, word in entries:
        py_b = py.encode("utf-8")
        w_b = word.encode("utf-16-le")
        idx_buf += struct.pack("<BBII", len(py_b), len(w_b), 0x3F800000, base_data_off + len(data_buf))
        data_buf += py_b + w_b

    unzipped = bytes(idx_buf) + bytes(data_buf)
    compressed = zlib.compress(unzipped)

    header = bytearray(0x48)
    header[0:8] = b"\x09\xa6\x1e\x7d\x01\x00\x00\x00"
    struct.pack_into("<II", header, 0x2C, info_off, len(info_bytes))
    struct.pack_into("<IIII", header, 0x38, zip_off, len(compressed), len(unzipped), len(entries))
    return bytes(header) + info_bytes + compressed


class TestBdictQpydAndExportDict(unittest.TestCase):
    def test_parse_bdict_chinese_english_mixed_and_corrupt_rejection(self) -> None:
        raw = _build_synthetic_bdict(
            "百度测试词库",
            cn_entries=[
                ([("sh", "u"), ("r", "u"), ("f", "a")], "输入法", 320),
                ([("zh", "ong"), ("w", "en")], "中文", 180),
            ],
            en_entries=[("Wayland", 90)],
            mix_entries=[("b zhan", "B站", 250)],
        )
        parsed = parse_bdict_bytes(raw)
        self.assertEqual(parsed.source_format, "bdict")
        self.assertEqual(parsed.name, "百度测试词库")
        by_word = {e.word: (e.pinyin, e.weight) for e in parsed.entries}
        self.assertEqual(by_word["输入法"], ("shu ru fa", 320))
        self.assertEqual(by_word["中文"], ("zhong wen", 180))
        self.assertEqual(by_word["Wayland"], ("wayland", 90))
        self.assertEqual(by_word["B站"], ("b zhan", 250))

        with self.assertRaises(ValueError):
            parse_bdict_bytes(b"NOT_BDICT")

    def test_parse_qpyd_and_corrupt_zip_rejection(self) -> None:
        raw = _build_synthetic_qpyd(
            "QQ科技词库",
            [("wu'song'pin'yin", "雾凇拼音"), ("da'mo'xing", "大模型")],
        )
        parsed = parse_qpyd_bytes(raw)
        self.assertEqual(parsed.source_format, "qpyd")
        self.assertEqual(parsed.name, "QQ科技词库")
        self.assertEqual(parsed.category, "Tech")
        by_word = {e.word: e.pinyin for e in parsed.entries}
        self.assertEqual(by_word["雾凇拼音"], "wu song pin yin")
        self.assertEqual(by_word["大模型"], "da mo xing")

        with self.assertRaises(ValueError):
            parse_qpyd_bytes(b"NOT_QPYD")

        # Corrupt zlib payload must raise clean ValueError
        bad = bytearray(raw)
        bad[-4:] = b"\xff\xff\xff\xff"
        with self.assertRaises(ValueError):
            parse_qpyd_bytes(bytes(bad))

    def test_file_autodetect_webui_and_export_dict_roundtrip(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            home = Path(td)
            bdict_path = home / "baidu.bdict"
            qpyd_path = home / "qq.qpyd"
            bdict_path.write_bytes(
                _build_synthetic_bdict("硬件词库", [([("x", "ian"), ("k", "a")], "显卡", 500)])
            )
            qpyd_path.write_bytes(_build_synthetic_qpyd("开源词库", [("kai'yuan", "开源")]))

            # Auto-detect from disk
            p_b = load_dictionary_file(bdict_path)
            p_q = load_dictionary_file(qpyd_path)
            self.assertEqual(p_b.source_format, "bdict")
            self.assertEqual(p_q.source_format, "qpyd")

            snap = SystemSnapshot(os_id="ubuntu", desktop="kde", session_type="wayland", im_config_active="fcitx5", home_dir=home)
            _, acts = plan_dict_import(snap, p_b, mode="dict")
            apply_fixes(acts, home_dir=home, tag="bdict-imp")
            add_custom_phrase(snap, "yx", "dev@example.com", weight=200)
            if shutil.which("libime_pinyindict"):
                import_fcitx5_pinyin_dict(snap, p_q, dry_run=False)

            txt_out, cnt = export_user_dicts(snap, source="all", fmt="text")
            self.assertIn("显卡\txian ka\t500", txt_out)
            self.assertIn("dev@example.com\tyx\t200", txt_out)
            if shutil.which("libime_pinyindict"):
                self.assertIn("开源\tkai yuan\t10", txt_out)
                self.assertGreaterEqual(cnt, 3)

            yaml_out, ycnt = export_user_dicts(snap, source="rime", fmt="rime-yaml")
            self.assertIn("name: imedoc_export", yaml_out)
            self.assertIn("显卡\txian ka\t500", yaml_out)
            self.assertEqual(ycnt, 1)

            # CLI export-dict smoke
            out_file = home / "exported.txt"
            self.assertEqual(main(["--home", td, "export-dict", str(out_file)]), 0)
            self.assertIn("显卡\txian ka\t500", out_file.read_text(encoding="utf-8"))

            # Web UI /api/dict/import auto-detects .bdict and .qpyd base64 uploads
            probe = SystemProbe(home_dir=home, session_override="wayland", desktop_override="kde")
            server, token = create_ui_server(probe, host="127.0.0.1", port=0, lang="zh")
            port = server.server_address[1]
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                for fname, raw_b, expected_fmt in (
                    ("baidu.bdict", bdict_path.read_bytes(), "bdict"),
                    ("qq.qpyd", qpyd_path.read_bytes(), "qpyd"),
                ):
                    req = urllib.request.Request(
                        f"http://127.0.0.1:{port}/api/dict/import",
                        data=json.dumps(
                            {
                                "filename": fname,
                                "file_b64": base64.b64encode(raw_b).decode("ascii"),
                                "mode": "dict",
                                "dry_run": True,
                            }
                        ).encode("utf-8"),
                        headers={"Content-Type": "application/json", "X-Imedoc-Token": token},
                        method="POST",
                    )
                    with urllib.request.urlopen(req, timeout=5) as resp:
                        res = json.loads(resp.read().decode("utf-8"))
                        self.assertEqual(res["source_format"], expected_fmt)
                        self.assertEqual(res["entry_count"], 1)
            finally:
                server.shutdown()
                server.server_close()

    def test_webui_status_apps_matrix_per_app_fix_and_dict_update_endpoints(self) -> None:
        from tests.fixtures import make_ubuntu_probe

        with tempfile.TemporaryDirectory() as td:
            probe, sys_root, _ = make_ubuntu_probe(
                Path(td),
                desktop="ubuntu:GNOME",
                session="wayland",
                dpkg_lines=["ii\tfcitx5\t5.1.7", "ii\tfcitx5-rime\t5.1.5"],
                running_comms=["fcitx5"],
                im_config_active="fcitx5",
            )
            snap_dir = sys_root / "var/lib/snapd/desktop/applications"
            snap_dir.mkdir(parents=True, exist_ok=True)
            (snap_dir / "firefox_firefox.desktop").write_text(
                "[Desktop Entry]\nX-SnapInstanceName=firefox\nType=Application\nName=Firefox\nExec=/snap/bin/firefox %u\n",
                encoding="utf-8",
            )

            server, token = create_ui_server(probe, host="127.0.0.1", port=0, lang="zh")
            port = server.server_address[1]
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                base = f"http://127.0.0.1:{port}"
                with urllib.request.urlopen(f"{base}/api/status", timeout=5) as resp:
                    st = json.loads(resp.read().decode("utf-8"))
                    self.assertEqual(st["active_framework"], "fcitx5")

                with urllib.request.urlopen(f"{base}/api/apps?lang=zh", timeout=5) as resp:
                    apps = json.loads(resp.read().decode("utf-8"))["apps"]
                    ff = next(a for a in apps if a["app_id"] == "firefox")
                    self.assertTrue(ff["is_snap"])
                    self.assertTrue(ff["needs_fix"])

                req_fix = urllib.request.Request(
                    f"{base}/api/apps/fix",
                    data=json.dumps({"app_id": "firefox"}).encode("utf-8"),
                    headers={"Content-Type": "application/json", "X-Imedoc-Token": token},
                    method="POST",
                )
                with urllib.request.urlopen(req_fix, timeout=5) as resp:
                    fx = json.loads(resp.read().decode("utf-8"))
                    self.assertEqual(fx["written_count"], 1)
                    self.assertTrue(fx["backup_id"])

                # Verify needs_fix flips to False right after per-app fix
                with urllib.request.urlopen(f"{base}/api/apps?lang=zh", timeout=5) as resp:
                    apps2 = json.loads(resp.read().decode("utf-8"))["apps"]
                    ff2 = next(a for a in apps2 if a["app_id"] == "firefox")
                    self.assertFalse(ff2["needs_fix"])
                    self.assertTrue(ff2["overridden"])

                # /api/dict/update without git repo returns clean 400
                req_upd = urllib.request.Request(
                    f"{base}/api/dict/update",
                    data=b"{}",
                    headers={"Content-Type": "application/json", "X-Imedoc-Token": token},
                    method="POST",
                )
                with self.assertRaises(urllib.error.HTTPError) as ctx:
                    urllib.request.urlopen(req_upd, timeout=5)
                self.assertEqual(ctx.exception.code, 400)
                ctx.exception.close()
            finally:
                server.shutdown()
                server.server_close()


if __name__ == "__main__":
    unittest.main()
