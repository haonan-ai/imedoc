"""Tests for v0.32.0: Complete cross-machine bundle coverage (60-imedoc.conf, Fcitx5 .dict, autostart, Flatpak) & binary fuzzing."""

from __future__ import annotations

import random
import struct
import tempfile
import unittest
import zlib
from pathlib import Path

from imedoc.bundle import export_bundle, import_bundle, inspect_bundle
from imedoc.dict_import import parse_bdict_bytes, parse_qpyd_bytes, parse_scel_bytes


class TestBundleCompletenessAndBinaryFuzzing(unittest.TestCase):
    def test_bundle_includes_60_imedoc_conf_autostart_fcitx5_dicts_and_flatpak_overrides(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            home_a = root / "home_a"
            home_b = root / "home_b"
            home_b.mkdir()

            files_to_create = {
                ".config/environment.d/60-imedoc.conf": "GTK_IM_MODULE=fcitx\nXMODIFIERS=@im=fcitx\n",
                ".config/autostart/fcitx5.desktop": "[Desktop Entry]\nExec=fcitx5 -d\n",
                ".config/fcitx5/conf/rime.conf": "PreeditMode=Do not show\n",
                ".config/fcitx5/conf/punctuation.conf": "HalfWidthPuncAfterLetterOrNumber=True\n",
                ".local/share/fcitx5/pinyin/dictionaries/imedoc_demo.dict": b"\x00\x01FAKE_BINARY_DICT\xff",
                ".local/share/applications/firefox_firefox.desktop": "[Desktop Entry]\nExec=env IBUS_USE_PORTAL=1 /snap/bin/firefox\n",
                ".local/share/flatpak/overrides/global": "[Environment]\nXMODIFIERS=@im=fcitx\n",
            }
            for rel, content in files_to_create.items():
                p = home_a / rel
                p.parent.mkdir(parents=True, exist_ok=True)
                if isinstance(content, bytes):
                    p.write_bytes(content)
                else:
                    p.write_text(content, encoding="utf-8")

            archive = root / "full.tar.gz"
            _, entries = export_bundle(archive, home_dir=home_a)
            rels = {e.relpath for e in entries}
            for expected in files_to_create:
                self.assertIn(expected, rels, f"Missing {expected} from exported bundle!")

            manifest, verified = inspect_bundle(archive)
            self.assertEqual(manifest["file_count"], len(files_to_create))
            self.assertEqual(verified[".local/share/fcitx5/pinyin/dictionaries/imedoc_demo.dict"], b"\x00\x01FAKE_BINARY_DICT\xff")

            bid, written = import_bundle(archive, home_dir=home_b, reload_runtime=False)
            self.assertTrue(bid)
            self.assertEqual(len(written), len(files_to_create))
            self.assertEqual(
                (home_b / ".config/environment.d/60-imedoc.conf").read_text(encoding="utf-8"),
                "GTK_IM_MODULE=fcitx\nXMODIFIERS=@im=fcitx\n",
            )
            self.assertEqual(
                (home_b / ".local/share/fcitx5/pinyin/dictionaries/imedoc_demo.dict").read_bytes(),
                b"\x00\x01FAKE_BINARY_DICT\xff",
            )

    def test_adversarial_binary_fuzz_never_crashes_scel_bdict_or_qpyd_parsers(self) -> None:
        rng = random.Random(20270102)
        prefixes = (
            b"\x40\x15\x00\x00\x44\x43",
            b"biptbdsw",
            b"\x09\xa6\x1e\x7d\x01\x00\x00\x00",
            b"",
        )
        for pref in prefixes:
            for size in (0, 8, 64, 0x360, 0x2700):
                noise = bytes(rng.getrandbits(8) for _ in range(size))
                payload = pref + noise
                for fn in (parse_scel_bytes, parse_bdict_bytes, parse_qpyd_bytes):
                    try:
                        fn(payload)
                    except ValueError:
                        pass

        # Zip-bomb header claim (>64 MiB unzipSize) must be rejected immediately before decompressing
        bomb_hdr = bytearray(0x48)
        bomb_hdr[0:8] = b"\x09\xa6\x1e\x7d\x01\x00\x00\x00"
        comp = zlib.compress(b"\x00" * 1024)
        struct.pack_into("<IIII", bomb_hdr, 0x38, 0x48, len(comp), 500 * 1024 * 1024, 1)
        with self.assertRaises(ValueError) as ctx:
            parse_qpyd_bytes(bytes(bomb_hdr) + comp)
        self.assertIn("64 MiB", str(ctx.exception))


if __name__ == "__main__":
    unittest.main()
