"""Tests for v0.23.0 Phase 3: Arch/CachyOS AUR PKGBUILD/.SRCINFO generation & packaging integrity."""

from __future__ import annotations

import importlib.util
import subprocess
import tempfile
import unittest
from pathlib import Path
from typing import Any

from imedoc import __version__

ROOT = Path(__file__).resolve().parent.parent


def _load_build_aur() -> Any:
    spec = importlib.util.spec_from_file_location("imedoc_build_aur", ROOT / "scripts/build_aur.py")
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


build_aur = _load_build_aur()


class TestAurPackaging(unittest.TestCase):
    def test_render_pkgbuild_and_srcinfo_match_and_validate_sha(self) -> None:
        fake_sha = "a" * 64
        pb = build_aur.render_pkgbuild(__version__, sha256=fake_sha)
        si = build_aur.render_srcinfo(__version__, sha256=fake_sha)

        self.assertIn(f"pkgver={__version__}", pb)
        self.assertIn(f"sha256sums=('{fake_sha}')", pb)
        self.assertIn("imedoc.desktop", pb)
        self.assertIn("imedoc.svg", pb)

        self.assertIn(f"\tpkgver = {__version__}", si)
        self.assertIn(f"\tsha256sums = {fake_sha}", si)
        self.assertIn(f"imedoc-{__version__}.tar.gz", si)

        with self.assertRaises(ValueError):
            build_aur.render_pkgbuild(__version__, sha256="not-a-valid-sha")

    def test_checked_in_aur_files_synced_and_bash_valid(self) -> None:
        pb_path = ROOT / "packaging/aur/PKGBUILD"
        si_path = ROOT / "packaging/aur/.SRCINFO"
        self.assertTrue(pb_path.is_file(), "packaging/aur/PKGBUILD missing")
        self.assertTrue(si_path.is_file(), "packaging/aur/.SRCINFO missing")

        pb_text = pb_path.read_text(encoding="utf-8")
        si_text = si_path.read_text(encoding="utf-8")
        self.assertIn(f"pkgver={__version__}", pb_text)
        self.assertIn(f"\tpkgver = {__version__}", si_text)

        proc = subprocess.run(["bash", "-n", str(pb_path)], capture_output=True, text=True, check=False)
        self.assertEqual(proc.returncode, 0, msg=f"PKGBUILD bash syntax error: {proc.stderr}")

    def test_build_aur_cli_computes_real_sdist_sha256(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            out_dir = Path(td) / "aur"
            fake_sdist = Path(td) / "imedoc-demo.tar.gz"
            fake_sdist.write_bytes(b"synthetic-sdist-payload")
            rc = build_aur.main(["--out-dir", str(out_dir), "--sdist", str(fake_sdist)])
            self.assertEqual(rc, 0)
            self.assertTrue((out_dir / "PKGBUILD").is_file())
            self.assertTrue((out_dir / ".SRCINFO").is_file())
            self.assertNotIn("SKIP", (out_dir / "PKGBUILD").read_text(encoding="utf-8"))

    def test_manifest_in_includes_svg_icon_for_downstream_packagers(self) -> None:
        manifest = (ROOT / "MANIFEST.in").read_text(encoding="utf-8")
        self.assertIn("assets/imedoc.svg", manifest)
        self.assertIn("LICENSE", manifest)


if __name__ == "__main__":
    unittest.main()
