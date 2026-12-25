"""End-to-end CLI smoke tests using sandboxed --home on the real Linux host."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from imedoc import __version__

SRC_DIR = Path(__file__).resolve().parent.parent / "src"


def run_cli(*args: str) -> subprocess.CompletedProcess[str]:
    env = dict(os.environ)
    env["PYTHONPATH"] = str(SRC_DIR)
    return subprocess.run(
        [sys.executable, "-m", "imedoc", *args],
        capture_output=True,
        text=True,
        env=env,
        check=False,
    )


class TestCliE2E(unittest.TestCase):
    def test_version_and_presets_json(self) -> None:
        r = run_cli("--version")
        self.assertEqual(r.returncode, 0)
        self.assertIn(f"imedoc {__version__}", r.stdout)

        r2 = run_cli("presets", "--json")
        self.assertEqual(r2.returncode, 0)
        data = json.loads(r2.stdout)
        self.assertIn("gnome-ibus-rime", data["presets"])
        self.assertIn("fcitx5-rime", data["presets"])
        self.assertIn("ja-mozc", data["presets"])

    def test_real_host_doctor_fix_restore_in_sandboxed_home(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            sandbox_home = Path(td)
            # 1. Doctor JSON against real host OS/packages/apps with isolated HOME
            r_doc = run_cli("--home", str(sandbox_home), "--lang", "zh", "doctor", "--json")
            self.assertEqual(r_doc.returncode, 0, msg=r_doc.stderr)
            doc_data = json.loads(r_doc.stdout)
            self.assertIn("system", doc_data)
            self.assertIn("findings", doc_data)
            self.assertGreaterEqual(len(doc_data["findings"]), 1)

            # 2. Setup dry-run must never mutate sandbox_home
            r_setup = run_cli("--home", str(sandbox_home), "--lang", "en", "setup", "--preset", "fcitx5-rime", "--dry-run")
            self.assertEqual(r_setup.returncode, 0, msg=r_setup.stderr)
            self.assertIn("DRY RUN", r_setup.stdout)
            self.assertEqual(list(sandbox_home.iterdir()), [])

            # 3. Fix dry-run must never mutate sandbox_home
            r_dry = run_cli("--home", str(sandbox_home), "fix", "--framework", "fcitx5", "--dry-run")
            self.assertEqual(r_dry.returncode, 0, msg=r_dry.stderr)
            self.assertEqual(list(sandbox_home.iterdir()), [])

            # 4. Real fix into sandbox_home -> verify files created -> verify 2nd run is no-op -> restore!
            r_fix = run_cli("--home", str(sandbox_home), "fix", "--framework", "fcitx5")
            self.assertEqual(r_fix.returncode, 0, msg=r_fix.stderr)
            self.assertTrue((sandbox_home / ".config/autostart/fcitx5.desktop").is_file())
            self.assertTrue((sandbox_home / ".config/environment.d/60-imedoc.conf").is_file())

            r_fix2 = run_cli("--home", str(sandbox_home), "--lang", "en", "fix", "--framework", "fcitx5")
            self.assertEqual(r_fix2.returncode, 0)
            self.assertIn("no file changes needed", r_fix2.stdout.lower())

            r_list = run_cli("--home", str(sandbox_home), "restore", "--list")
            self.assertEqual(r_list.returncode, 0)
            self.assertIn("-fix", r_list.stdout)

            r_res = run_cli("--home", str(sandbox_home), "restore", "latest")
            self.assertEqual(r_res.returncode, 0, msg=r_res.stderr)
            self.assertFalse((sandbox_home / ".config/autostart/fcitx5.desktop").exists())
            self.assertFalse((sandbox_home / ".config/environment.d/60-imedoc.conf").exists())


if __name__ == "__main__":
    unittest.main()
