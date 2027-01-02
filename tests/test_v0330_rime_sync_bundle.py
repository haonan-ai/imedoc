"""Tests for v0.33.0 Rime learned word-frequency sync & cross-machine bundle migration."""

from __future__ import annotations

import io
import json
import os
import shutil
import subprocess
import tempfile
import threading
import unittest
import urllib.request
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

from imedoc.bundle import collect_bundle_paths, export_bundle, import_bundle, inspect_bundle, sync_rime_userdb
from imedoc.cli import main
from imedoc.probe import SystemProbe
from imedoc.webui import create_ui_server

_SAMPLE_USERDB_TXT = (
    "# Rime user dictionary\n"
    "#@/db_name\trime_ice\n"
    "#@/db_type\tuserdb\n"
    "#@/rime_version\t1.10.0\n"
    "#@/tick\t12\n"
    "#@/user_id\tmachine-a\n"
    "ce shi ci pin \t测试词频\tc=4 d=3.8 t=12\n"
    "shu ru fa \t输入法\tc=7 d=6.5 t=12\n"
)


class RimeSyncBundleTests(unittest.TestCase):
    def test_collect_and_roundtrip_sync_userdb_and_never_clobber_installation_yaml(self) -> None:
        with tempfile.TemporaryDirectory() as td_a, tempfile.TemporaryDirectory() as td_b:
            home_a = Path(td_a)
            home_b = Path(td_b)

            rime_a = home_a / ".local/share/fcitx5/rime"
            sync_a = rime_a / "sync" / "machine-a"
            sync_a.mkdir(parents=True)
            (rime_a / "installation.yaml").write_text('installation_id: "machine-a"\n', encoding="utf-8")
            (sync_a / "rime_ice.userdb.txt").write_text(_SAMPLE_USERDB_TXT, encoding="utf-8")

            paths = collect_bundle_paths(home_dir=home_a)
            rels = [p.resolve().relative_to(home_a.resolve()).as_posix() for p in paths]
            self.assertIn(".local/share/fcitx5/rime/sync/machine-a/rime_ice.userdb.txt", rels)
            # Never bundle machine-specific installation.yaml
            self.assertNotIn(".local/share/fcitx5/rime/installation.yaml", rels)

            archive = home_a / "migrated.tar.gz"
            export_bundle(archive, home_dir=home_a)
            manifest, verified = inspect_bundle(archive)
            self.assertEqual(manifest["file_count"], 1)
            self.assertIn(".local/share/fcitx5/rime/sync/machine-a/rime_ice.userdb.txt", verified)

            # Machine B has its own installation.yaml
            rime_b = home_b / ".local/share/fcitx5/rime"
            rime_b.mkdir(parents=True)
            (rime_b / "installation.yaml").write_text('installation_id: "machine-b"\n', encoding="utf-8")

            # Mock rime_dict_manager so this assertion runs on every CI OS
            with (
                mock.patch(
                    "imedoc.bundle.shutil.which",
                    side_effect=lambda name: "/usr/bin/rime_dict_manager" if name == "rime_dict_manager" else None,
                ),
                mock.patch("imedoc.bundle.subprocess.run") as run_mock,
            ):
                run_mock.return_value = subprocess.CompletedProcess([], 0, "", "")
                bid, written = import_bundle(archive, home_dir=home_b, reload_runtime=True)
                self.assertIsNotNone(bid)
                self.assertEqual(len(written), 1)
                run_mock.assert_called_once()
                args, kwargs = run_mock.call_args
                self.assertEqual(args[0][0], "rime_dict_manager")
                self.assertEqual(args[0][1], "-r")
                self.assertTrue(args[0][2].endswith("sync/machine-a/rime_ice.userdb.txt"))
                self.assertEqual(Path(kwargs["cwd"]).resolve(), rime_b.resolve())

            # Machine B's installation_id remains untouched
            self.assertIn("machine-b", (rime_b / "installation.yaml").read_text(encoding="utf-8"))

    @unittest.skipUnless(shutil.which("rime_dict_manager"), "rime_dict_manager not installed on this runner")
    def test_real_rime_dict_manager_end_to_end_machine_a_to_b(self) -> None:
        """Tier-1 live verification using the real librime rime_dict_manager binary."""
        with tempfile.TemporaryDirectory() as td_a, tempfile.TemporaryDirectory() as td_b:
            home_a = Path(td_a)
            home_b = Path(td_b)
            rime_a = home_a / ".local/share/fcitx5/rime"
            rime_a.mkdir(parents=True)
            (rime_a / "installation.yaml").write_text('installation_id: "machine-a"\n', encoding="utf-8")
            seed = rime_a / "seed.userdb.txt"
            seed.write_text(_SAMPLE_USERDB_TXT, encoding="utf-8")
            # Seed real LevelDB userdb on Machine A, then remove seed file
            p = subprocess.run(
                ["rime_dict_manager", "-r", str(seed)],
                cwd=str(rime_a),
                capture_output=True,
                text=True,
                timeout=15,
                check=False,
            )
            self.assertEqual(p.returncode, 0, p.stderr)
            seed.unlink()

            # Export with sync_rime=True -> flushes LevelDB to sync/machine-a/rime_ice.userdb.txt
            archive = home_a / "real-rime-sync.tar.gz"
            _, entries = export_bundle(archive, home_dir=home_a, sync_rime=True)
            self.assertIn(".local/share/fcitx5/rime/sync/machine-a/rime_ice.userdb.txt", [e.relpath for e in entries])

            # Import onto clean Machine B -> restores LevelDB rime_ice.userdb/ automatically
            rime_b = home_b / ".local/share/fcitx5/rime"
            rime_b.mkdir(parents=True)
            (rime_b / "installation.yaml").write_text('installation_id: "machine-b"\n', encoding="utf-8")
            import_bundle(archive, home_dir=home_b, reload_runtime=True)

            # Verify Machine B's own sync dump contains the migrated learned word!
            synced_b = sync_rime_userdb(home_dir=home_b, framework="fcitx5")
            b_own = rime_b / "sync" / "machine-b" / "rime_ice.userdb.txt"
            self.assertTrue(b_own.is_file(), f"Expected {b_own}; synced={synced_b}")
            text_b = b_own.read_text(encoding="utf-8")
            self.assertIn("测试词频", text_b)
            self.assertIn("输入法", text_b)

    def test_cli_dict_sync_and_bundle_export_sync_flag(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            home = Path(td)
            sync_dir = home / ".local/share/fcitx5/rime/sync/laptop-1"
            sync_dir.mkdir(parents=True)
            (sync_dir / "rime_ice.userdb.txt").write_text(_SAMPLE_USERDB_TXT, encoding="utf-8")

            buf = io.StringIO()
            with (
                mock.patch.dict(os.environ, {"HOME": str(home)}),
                mock.patch("imedoc.bundle.shutil.which", return_value=None),
                redirect_stdout(buf),
            ):
                rc = main(["dict", "sync", "--json"])
            self.assertEqual(rc, 0)
            data = json.loads(buf.getvalue())
            self.assertEqual(len(data), 1)
            self.assertEqual(data[0]["entries"], 2)

            arc = home / "out.tar.gz"
            buf2 = io.StringIO()
            with (
                mock.patch.dict(os.environ, {"HOME": str(home)}),
                mock.patch("imedoc.bundle.shutil.which", return_value=None),
                redirect_stdout(buf2),
            ):
                rc2 = main(["bundle", "export", str(arc), "--sync-rime"])
            self.assertEqual(rc2, 0)
            self.assertTrue(arc.is_file())

    def test_webui_bundle_export_accepts_sync_rime_flag(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            home = Path(td)
            sync_dir = home / ".local/share/fcitx5/rime/sync/dev-box"
            sync_dir.mkdir(parents=True)
            (sync_dir / "rime_ice.userdb.txt").write_text(_SAMPLE_USERDB_TXT, encoding="utf-8")
            probe = SystemProbe(home_dir=home, session_override="x11", desktop_override="gnome")

            srv, token = create_ui_server(probe, host="127.0.0.1", port=0, lang="zh")
            t = threading.Thread(target=srv.serve_forever, daemon=True)
            t.start()
            try:
                port = srv.server_port
                req = urllib.request.Request(
                    f"http://127.0.0.1:{port}/api/bundle/export",
                    data=json.dumps({"sync_rime": True}).encode("utf-8"),
                    headers={"Content-Type": "application/json", "X-Imedoc-Token": token},
                    method="POST",
                )
                with (
                    mock.patch("imedoc.bundle.shutil.which", return_value=None),
                    urllib.request.urlopen(req, timeout=5) as resp,
                ):
                    payload = json.loads(resp.read().decode("utf-8"))
                self.assertEqual(payload["file_count"], 1)
                self.assertIn(".local/share/fcitx5/rime/sync/dev-box/rime_ice.userdb.txt", payload["files"])
            finally:
                srv.shutdown()
                srv.server_close()
                t.join(timeout=2)


if __name__ == "__main__":
    unittest.main()
