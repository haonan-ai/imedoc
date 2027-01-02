"""Tests for v0.22.0 Phase 2: Sogou .scel/text dict import, Fcitx5 themes, and SHA-256 config bundles."""

from __future__ import annotations

import base64
import io
import json
import struct
import tarfile
import tempfile
import threading
import unittest
import urllib.request
from pathlib import Path

from imedoc.backup import restore_backup
from imedoc.bundle import export_bundle, import_bundle, inspect_bundle
from imedoc.cli import main
from imedoc.dict_import import (
    load_dictionary_file,
    parse_scel_bytes,
    parse_text_dict,
    plan_dict_import,
)
from imedoc.fixer import apply_fixes
from imedoc.models import SystemSnapshot
from imedoc.probe import SystemProbe
from imedoc.themes import THEMES, plan_theme_actions, render_fcitx5_theme_conf
from imedoc.webui import create_ui_server


def _build_synthetic_scel(
    title: str,
    category: str,
    pinyins: list[str],
    word_groups: list[tuple[list[int], list[tuple[str, int]]]],
) -> bytes:
    """Build a valid binary Sogou .scel fixture matching the real UTF-16LE layout."""
    buf = bytearray(0x2628)
    buf[0:4] = b"\x40\x15\x00\x00"
    buf[4:6] = b"\x44\x43"

    def _put_utf16(offset: int, text: str) -> None:
        raw = text.encode("utf-16-le")
        buf[offset : offset + len(raw)] = raw

    _put_utf16(0x130, title)
    _put_utf16(0x338, category)

    # Pinyin table at 0x1540
    pos = 0x1540
    buf[pos : pos + 4] = b"\x9d\x01\x00\x00"
    pos += 4
    for idx, py in enumerate(pinyins):
        raw = py.encode("utf-16-le")
        struct.pack_into("<HH", buf, pos, idx, len(raw))
        pos += 4
        buf[pos : pos + len(raw)] = raw
        pos += len(raw)

    # Word groups starting at 0x2628
    out = bytes(buf)
    chunks = [out]
    for py_indices, words in word_groups:
        py_bytes = struct.pack(f"<{len(py_indices)}H", *py_indices)
        chunks.append(struct.pack("<HH", len(words), len(py_bytes)))
        chunks.append(py_bytes)
        for word, freq in words:
            w_bytes = word.encode("utf-16-le")
            ext = struct.pack("<H", freq) + (b"\x00" * 10)
            chunks.append(struct.pack("<H", len(w_bytes)))
            chunks.append(w_bytes)
            chunks.append(struct.pack("<H", len(ext)))
            chunks.append(ext)
    return b"".join(chunks)


class TestDictImporter(unittest.TestCase):
    def test_parse_binary_scel_and_dedupe(self) -> None:
        scel = _build_synthetic_scel(
            title="计算机开发常用词",
            category="科技",
            pinyins=["shu", "ru", "fa", "wu", "song"],
            word_groups=[
                ([0, 1, 2], [("输入法", 200), ("输入法", 500), ("属如法", 10)]),
                ([3, 4], [("雾凇", 350)]),
            ],
        )
        parsed = parse_scel_bytes(scel)
        self.assertEqual(parsed.source_format, "scel")
        self.assertEqual(parsed.name, "计算机开发常用词")
        self.assertEqual(parsed.category, "科技")
        # Deduplicated keeping max weight (500)
        by_word = {e.word: e for e in parsed.entries}
        self.assertEqual(len(parsed.entries), 3)
        self.assertEqual(by_word["输入法"].pinyin, "shu ru fa")
        self.assertEqual(by_word["输入法"].weight, 500)
        self.assertEqual(by_word["雾凇"].pinyin, "wu song")

        with self.assertRaises(ValueError):
            parse_scel_bytes(b"not a scel file")

    def test_parse_multi_format_text_and_gb18030(self) -> None:
        text = (
            "# comment\n"
            "'ni'hao 你好 120\n"
            "雾凇拼音\twu song pin yin\t300\n"
            "wan xiang\t万象拼音\t250\n"
            "极客词条\n"
        )
        parsed = parse_text_dict(text, name="mixed")
        words = {e.word: (e.pinyin, e.weight) for e in parsed.entries}
        self.assertEqual(words["你好"], ("ni hao", 120))
        self.assertEqual(words["雾凇拼音"], ("wu song pin yin", 300))
        self.assertEqual(words["万象拼音"], ("wan xiang", 250))
        self.assertEqual(words["极客词条"], ("", 10))

        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "legacy_gbk.txt"
            p.write_bytes("'ce'shi 测试词库\n".encode("gb18030"))
            loaded = load_dictionary_file(p)
            self.assertEqual(loaded.entries[0].word, "测试词库")
            self.assertEqual(loaded.entries[0].pinyin, "ce shi")

    def test_zero_conflict_rime_dict_wire_and_rollback(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            home = Path(td)
            rdir = home / ".local/share/fcitx5/rime"
            rdir.mkdir(parents=True)
            (rdir / "default.custom.yaml").write_text(
                "patch:\n  schema_list:\n    - schema: double_pinyin_flypy\n",
                encoding="utf-8",
            )
            snap = SystemSnapshot(
                os_id="ubuntu",
                desktop="kde",
                session_type="wayland",
                im_config_active="fcitx5",
                home_dir=home,
            )
            parsed = parse_text_dict("'shu'ru'fa 输入法 99\n", name="dev_terms")
            slug, actions = plan_dict_import(snap, parsed, mode="dict")
            self.assertEqual(slug, "imedoc_dev_terms")
            bid, _, written = apply_fixes(actions, home_dir=home, tag="import-dict")
            self.assertGreaterEqual(len(written), 3)
            self.assertTrue((rdir / "imedoc_dev_terms.dict.yaml").is_file())
            merged = (rdir / "imedoc_merged.dict.yaml").read_text(encoding="utf-8")
            self.assertIn("  - rime_ice", merged)
            self.assertIn("  - imedoc_dev_terms", merged)
            self.assertIn(
                "translator/dictionary: imedoc_merged",
                (rdir / "double_pinyin_flypy.custom.yaml").read_text(encoding="utf-8"),
            )

            # Custom phrase mode
            _, cp_actions = plan_dict_import(snap, parsed, table_name="quick", mode="custom-phrase")
            apply_fixes(cp_actions, home_dir=home, tag="import-cp")
            cp_text = (rdir / "custom_phrase.txt").read_text(encoding="utf-8")
            self.assertIn("输入法\tshurufa\t99", cp_text)

            # Rollback dict import cleanly removes generated files
            restore_backup(bid, home_dir=home, reload_runtime=False)
            self.assertFalse((rdir / "imedoc_dev_terms.dict.yaml").exists())
            self.assertFalse((rdir / "imedoc_merged.dict.yaml").exists())


class TestFcitx5Themes(unittest.TestCase):
    def test_all_builtin_themes_render_and_apply_with_rollback(self) -> None:
        self.assertGreaterEqual(len(THEMES), 4)
        for preset in THEMES.values():
            conf = render_fcitx5_theme_conf(preset)
            self.assertIn("ScaleWithDPI=True", conf)
            self.assertIn("[InputPanel]", conf)
            self.assertIn("[Menu/Background]", conf)
            self.assertIn(preset.bg_color, conf)

        with tempfile.TemporaryDirectory() as td:
            home = Path(td)
            snap = SystemSnapshot(
                os_id="ubuntu",
                desktop="kde",
                session_type="wayland",
                im_config_active="fcitx5",
                home_dir=home,
            )
            preset, actions = plan_theme_actions(snap, "wechat-light", layout="horizontal", font="Noto Sans CJK SC 14")
            self.assertEqual(preset.fcitx5_theme_name, "imedoc-wechat-light")
            bid, _, _ = apply_fixes(actions, home_dir=home, tag="theme")

            theme_file = home / ".local/share/fcitx5/themes/imedoc-wechat-light/theme.conf"
            classicui = home / ".config/fcitx5/conf/classicui.conf"
            self.assertTrue(theme_file.is_file())
            self.assertIn("Theme=imedoc-wechat-light", classicui.read_text(encoding="utf-8"))
            self.assertIn("Vertical Candidate List=False", classicui.read_text(encoding="utf-8"))

            restore_backup(bid, home_dir=home, reload_runtime=False)
            self.assertFalse(theme_file.exists())

            with self.assertRaises(ValueError):
                plan_theme_actions(snap, "nonexistent-theme")


class TestPortableBundle(unittest.TestCase):
    def test_bundle_export_inspect_import_roundtrip_and_security_guards(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            home_a = root / "home_a"
            home_b = root / "home_b"
            home_a.mkdir()
            home_b.mkdir()

            # Populate Machine A personal IME assets + upstream build noise that MUST be excluded
            (home_a / ".config/fcitx5/conf").mkdir(parents=True)
            (home_a / ".config/fcitx5/conf/classicui.conf").write_text("Theme=imedoc-nord-dark\n", encoding="utf-8")
            (home_a / ".local/share/fcitx5/themes/imedoc-nord-dark").mkdir(parents=True)
            (home_a / ".local/share/fcitx5/themes/imedoc-nord-dark/theme.conf").write_text("[Metadata]\nName=Nord\n", encoding="utf-8")
            (home_a / ".local/share/fcitx5/rime/build").mkdir(parents=True)
            (home_a / ".local/share/fcitx5/rime/default.custom.yaml").write_text("patch:\n  menu/page_size: 7\n", encoding="utf-8")
            (home_a / ".local/share/fcitx5/rime/imedoc_dev.dict.yaml").write_text("---\nname: imedoc_dev\n...\n", encoding="utf-8")
            (home_a / ".local/share/fcitx5/rime/build/huge.bin").write_bytes(b"0" * 4096)
            (home_a / ".local/share/applications").mkdir(parents=True)
            (home_a / ".local/share/applications/code.desktop").write_text(
                "[Desktop Entry]\nExec=env QT_IM_MODULE=fcitx /usr/share/code/code\n",
                encoding="utf-8",
            )
            (home_a / ".local/share/applications/unrelated.desktop").write_text(
                "[Desktop Entry]\nExec=/usr/bin/calculator\n",
                encoding="utf-8",
            )

            archive = root / "my-ime.tar.gz"
            _, entries = export_bundle(archive, home_dir=home_a)
            rels = {e.relpath for e in entries}
            self.assertIn(".config/fcitx5/conf/classicui.conf", rels)
            self.assertIn(".local/share/fcitx5/rime/default.custom.yaml", rels)
            self.assertIn(".local/share/fcitx5/rime/imedoc_dev.dict.yaml", rels)
            self.assertIn(".local/share/applications/code.desktop", rels)
            self.assertNotIn(".local/share/fcitx5/rime/build/huge.bin", rels)
            self.assertNotIn(".local/share/applications/unrelated.desktop", rels)

            # Import into Machine B
            bid, written = import_bundle(archive, home_dir=home_b, reload_runtime=False)
            self.assertIsNotNone(bid)
            self.assertEqual(len(written), len(entries))
            self.assertEqual(
                (home_b / ".local/share/fcitx5/rime/default.custom.yaml").read_text(encoding="utf-8"),
                "patch:\n  menu/page_size: 7\n",
            )

            # Rollback Machine B cleanly
            assert bid is not None
            restore_backup(bid, home_dir=home_b, reload_runtime=False)
            self.assertFalse((home_b / ".config/fcitx5/conf/classicui.conf").exists())

            # Adversarial Test 1: SHA-256 tamper must fail
            tampered = root / "tampered.tar.gz"
            manifest, _ = inspect_bundle(archive)
            with tarfile.open(tampered, "w:gz") as tf:
                m_bytes = json.dumps(manifest).encode("utf-8")
                mi = tarfile.TarInfo("manifest.json")
                mi.size = len(m_bytes)
                tf.addfile(mi, io.BytesIO(m_bytes))
                for rel in rels:
                    bad = b"tampered-content"
                    fi = tarfile.TarInfo(f"files/{rel}")
                    fi.size = len(bad)
                    tf.addfile(fi, io.BytesIO(bad))
            with self.assertRaises(ValueError):
                inspect_bundle(tampered)

            # Adversarial Test 2: Path traversal must fail
            evil = root / "evil.tar.gz"
            with tarfile.open(evil, "w:gz") as tf:
                fi = tarfile.TarInfo("files/../../etc/passwd")
                fi.size = 4
                tf.addfile(fi, io.BytesIO(b"evil"))
            with self.assertRaises(ValueError):
                inspect_bundle(evil)

    def test_cli_theme_import_dict_and_bundle_commands(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            home = Path(td) / "home"
            home.mkdir()
            self.assertEqual(main(["--home", str(home), "theme", "--list", "--json"]), 0)
            self.assertEqual(main(["--home", str(home), "theme", "macos-light"]), 0)
            scel_path = Path(td) / "demo.scel"
            scel_path.write_bytes(
                _build_synthetic_scel("demo", "cat", ["ce", "shi"], [([0, 1], [("测试", 42)])])
            )
            self.assertEqual(main(["--home", str(home), "import-dict", str(scel_path)]), 0)
            bundle_path = Path(td) / "out.tar.gz"
            self.assertEqual(main(["--home", str(home), "bundle", "export", str(bundle_path)]), 0)
            self.assertEqual(main(["--home", str(home), "bundle", "inspect", str(bundle_path)]), 0)
            self.assertEqual(main(["--home", str(home), "bundle", "import", str(bundle_path), "--dry-run"]), 0)


class TestWebUIThemeAndDictEndpoints(unittest.TestCase):
    def test_api_themes_and_dict_import_scel_b64(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            home = Path(td)
            probe = SystemProbe(home_dir=home, session_override="x11", desktop_override="gnome")
            server, token = create_ui_server(probe, host="127.0.0.1", port=0, lang="zh")
            port = server.server_address[1]
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                base = f"http://127.0.0.1:{port}"
                with urllib.request.urlopen(f"{base}/api/themes", timeout=5) as resp:
                    data = json.loads(resp.read().decode("utf-8"))
                    self.assertEqual(len(data["themes"]), 6)

                # Apply theme via API
                req_th = urllib.request.Request(
                    f"{base}/api/theme/apply",
                    data=json.dumps({"theme_id": "nord-dark", "layout": "horizontal"}).encode("utf-8"),
                    headers={"Content-Type": "application/json", "X-Imedoc-Token": token},
                    method="POST",
                )
                with urllib.request.urlopen(req_th, timeout=5) as resp:
                    res = json.loads(resp.read().decode("utf-8"))
                    self.assertEqual(res["theme_id"], "nord-dark")
                    self.assertTrue((home / ".local/share/fcitx5/themes/imedoc-nord-dark/theme.conf").is_file())

                # Import binary .scel via base64 API
                scel = _build_synthetic_scel("web_scel", "cat", ["ni", "hao"], [([0, 1], [("你好", 88)])])
                req_dict = urllib.request.Request(
                    f"{base}/api/dict/import",
                    data=json.dumps(
                        {
                            "filename": "web_scel.scel",
                            "file_b64": base64.b64encode(scel).decode("ascii"),
                            "mode": "dict",
                            "dry_run": False,
                        }
                    ).encode("utf-8"),
                    headers={"Content-Type": "application/json", "X-Imedoc-Token": token},
                    method="POST",
                )
                with urllib.request.urlopen(req_dict, timeout=5) as resp:
                    res = json.loads(resp.read().decode("utf-8"))
                    self.assertEqual(res["entry_count"], 1)
                    self.assertEqual(res["source_format"], "scel")
                    self.assertEqual(res["samples"][0]["word"], "你好")

                # Validate rendered <script> JS syntax via node --check when available
                import re
                import shutil
                import subprocess

                with urllib.request.urlopen(f"{base}/", timeout=5) as resp:
                    html = resp.read().decode("utf-8")
                scripts = re.findall(r"<script>([\s\S]*?)</script>", html)
                self.assertEqual(len(scripts), 1)
                if shutil.which("node"):
                    js_file = home / "ui_check.js"
                    js_file.write_text(scripts[0], encoding="utf-8")
                    proc = subprocess.run(["node", "--check", str(js_file)], capture_output=True, text=True, check=False)
                    self.assertEqual(proc.returncode, 0, msg=f"Inline JS syntax error: {proc.stderr}")
            finally:
                server.shutdown()
                server.server_close()
                server.server_close()


if __name__ == "__main__":
    unittest.main()
