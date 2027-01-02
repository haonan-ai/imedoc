"""Tests for v0.24.0: zero-terminal pkexec GUI setup job runner, UI bundle export/import, and flake.nix."""

from __future__ import annotations

import base64
import json
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request
from pathlib import Path

from imedoc import __version__
from imedoc.job_runner import SetupJob, SetupJobManager, batch_privileged_steps_for_pkexec
from imedoc.probe import SystemProbe
from imedoc.setup_flow import SetupStep
from imedoc.webui import create_ui_server

ROOT = Path(__file__).resolve().parent.parent


class TestPkexecBatchingAndJobRunner(unittest.TestCase):
    def test_batch_privileged_steps_collapses_consecutive_sudo_into_one_prompt(self) -> None:
        steps = [
            SetupStep("apt", ("sudo", "apt-get", "update"), "update", "更新", requires_sudo=True),
            SetupStep("apt", ("sudo", "apt-get", "install", "-y", "fcitx5", "fcitx5-rime"), "install", "安装", requires_sudo=True),
            SetupStep("im-config", ("im-config", "-n", "fcitx5"), "switch", "切换", requires_sudo=False),
            SetupStep("pacman", ("sudo", "pacman", "-S", "--needed", "fcitx5"), "pac", "安装", requires_sudo=True),
        ]
        batched = batch_privileged_steps_for_pkexec(steps)
        self.assertEqual(len(batched), 3)
        # First two sudo steps collapsed into 1 pkexec sh -c call
        self.assertEqual(batched[0].command[:3], ("pkexec", "sh", "-c"))
        self.assertIn("apt-get update && apt-get install -y fcitx5 fcitx5-rime", batched[0].command[3])
        # Middle user-space step preserved
        self.assertEqual(batched[1].command, ("im-config", "-n", "fcitx5"))
        # Single trailing sudo step uses direct pkexec without sh -c
        self.assertEqual(batched[2].command, ("pkexec", "pacman", "-S", "--needed", "fcitx5"))

    def test_job_runner_streams_logs_auto_falls_back_mirror_and_blocks_concurrency(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            home = Path(td)
            probe = SystemProbe(home_dir=home, session_override="wayland", desktop_override="kde")
            seen_cmds: list[list[str]] = []
            gate = threading.Event()

            def fake_runner(cmd: list[str], on_line, _job: SetupJob) -> int:
                seen_cmds.append(list(cmd))
                on_line(f"RUN: {' '.join(cmd)}")
                if cmd[0] == "git" and cmd[-2].startswith("https://github.com/"):
                    on_line("simulated github direct timeout")
                    return 128
                if cmd[0] == "pkexec":
                    gate.wait(timeout=2.0)
                return 0

            mgr = SetupJobManager(
                command_runner=fake_runner,
                auto_mirror_probe_fn=lambda url, _t: url.startswith("https://gh-proxy.com/"),
            )
            server, token = create_ui_server(probe, host="127.0.0.1", port=0, lang="zh", job_manager=mgr)
            port = server.server_address[1]
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                base = f"http://127.0.0.1:{port}"
                payload = json.dumps(
                    {
                        "framework": "fcitx5",
                        "engine": "rime",
                        "rime_dict": "wanxiang",
                        "schema": "flypy",
                        "mirror": "",
                        "apply_post_fix": True,
                    }
                ).encode("utf-8")

                req1 = urllib.request.Request(
                    f"{base}/api/setup/start",
                    data=payload,
                    headers={"Content-Type": "application/json", "X-Imedoc-Token": token},
                    method="POST",
                )
                with urllib.request.urlopen(req1, timeout=5) as resp:
                    start_res = json.loads(resp.read().decode("utf-8"))
                    jid = start_res["job_id"]

                # Second concurrent start must return 409 Conflict
                req2 = urllib.request.Request(
                    f"{base}/api/setup/start",
                    data=payload,
                    headers={"Content-Type": "application/json", "X-Imedoc-Token": token},
                    method="POST",
                )
                with self.assertRaises(urllib.error.HTTPError) as ctx:
                    urllib.request.urlopen(req2, timeout=5)
                self.assertEqual(ctx.exception.code, 409)
                ctx.exception.close()

                # Release the gate and wait for completion
                gate.set()
                final_job = {}
                for _ in range(60):
                    with urllib.request.urlopen(f"{base}/api/setup/job/{jid}", timeout=5) as resp:
                        final_job = json.loads(resp.read().decode("utf-8"))
                    if final_job["status"] != "running":
                        break
                    time.sleep(0.05)

                self.assertEqual(final_job["status"], "succeeded", msg=final_job)
                self.assertEqual(final_job["progress_pct"], 100)
                self.assertTrue(final_job["backup_id"])
                # Verify mirror auto-fallback happened on git clone
                git_cmds = [c for c in seen_cmds if c and c[0] == "git"]
                self.assertEqual(len(git_cmds), 2)
                self.assertTrue(git_cmds[1][-2].startswith("https://gh-proxy.com/"))
                # Verify Wanxiang custom YAML written
                wx_file = home / ".local/share/fcitx5/rime/wanxiang.custom.yaml"
                self.assertTrue(wx_file.is_file())
                self.assertIn("小鹤双拼", wx_file.read_text(encoding="utf-8"))
            finally:
                gate.set()
                server.shutdown()
                server.server_close()

    def test_job_cancellation(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            probe = SystemProbe(home_dir=Path(td), session_override="wayland", desktop_override="kde")
            started = threading.Event()

            def slow_runner(cmd: list[str], on_line, job: SetupJob) -> int:
                started.set()
                for _ in range(40):
                    if job.cancel_requested:
                        return 143
                    time.sleep(0.05)
                return 0

            mgr = SetupJobManager(command_runner=slow_runner)
            server, token = create_ui_server(probe, host="127.0.0.1", port=0, lang="zh", job_manager=mgr)
            port = server.server_address[1]
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                base = f"http://127.0.0.1:{port}"
                req = urllib.request.Request(
                    f"{base}/api/setup/start",
                    data=json.dumps({"framework": "fcitx5", "engine": "pinyin"}).encode("utf-8"),
                    headers={"Content-Type": "application/json", "X-Imedoc-Token": token},
                    method="POST",
                )
                with urllib.request.urlopen(req, timeout=5) as resp:
                    jid = json.loads(resp.read().decode("utf-8"))["job_id"]
                self.assertTrue(started.wait(timeout=3.0))
                req_c = urllib.request.Request(
                    f"{base}/api/setup/cancel/{jid}",
                    data=b"{}",
                    headers={"Content-Type": "application/json", "X-Imedoc-Token": token},
                    method="POST",
                )
                with urllib.request.urlopen(req_c, timeout=5) as resp:
                    self.assertTrue(json.loads(resp.read().decode("utf-8"))["cancelled"])
                state = {}
                for _ in range(40):
                    with urllib.request.urlopen(f"{base}/api/setup/job/{jid}", timeout=5) as resp:
                        state = json.loads(resp.read().decode("utf-8"))
                    if state["status"] != "running":
                        break
                    time.sleep(0.05)
                self.assertEqual(state["status"], "cancelled")
            finally:
                server.shutdown()
                server.server_close()


class TestWebUIBundleEndpointsAndFlake(unittest.TestCase):
    def test_ui_bundle_export_and_import_roundtrip_and_bad_archive_reject(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            home_a = root / "home_a"
            home_b = root / "home_b"
            (home_a / ".config/fcitx5/conf").mkdir(parents=True)
            (home_a / ".config/fcitx5/conf/classicui.conf").write_text("Theme=imedoc-wechat-light\n", encoding="utf-8")
            home_b.mkdir()

            # Export from home_a
            srv_a, tok_a = create_ui_server(SystemProbe(home_dir=home_a), host="127.0.0.1", port=0)
            t_a = threading.Thread(target=srv_a.serve_forever, daemon=True)
            t_a.start()
            try:
                req_exp = urllib.request.Request(
                    f"http://127.0.0.1:{srv_a.server_address[1]}/api/bundle/export",
                    data=b"{}",
                    headers={"Content-Type": "application/json", "X-Imedoc-Token": tok_a},
                    method="POST",
                )
                with urllib.request.urlopen(req_exp, timeout=5) as resp:
                    exp = json.loads(resp.read().decode("utf-8"))
                self.assertEqual(exp["file_count"], 1)
                archive_b64 = exp["archive_b64"]
            finally:
                srv_a.shutdown()
                srv_a.server_close()

            # Import into home_b
            srv_b, tok_b = create_ui_server(SystemProbe(home_dir=home_b), host="127.0.0.1", port=0)
            t_b = threading.Thread(target=srv_b.serve_forever, daemon=True)
            t_b.start()
            try:
                base_b = f"http://127.0.0.1:{srv_b.server_address[1]}"
                req_dry = urllib.request.Request(
                    f"{base_b}/api/bundle/import",
                    data=json.dumps({"archive_b64": archive_b64, "dry_run": True}).encode("utf-8"),
                    headers={"Content-Type": "application/json", "X-Imedoc-Token": tok_b},
                    method="POST",
                )
                with urllib.request.urlopen(req_dry, timeout=5) as resp:
                    dry = json.loads(resp.read().decode("utf-8"))
                self.assertTrue(dry["dry_run"])
                self.assertEqual(dry["file_count"], 1)

                req_imp = urllib.request.Request(
                    f"{base_b}/api/bundle/import",
                    data=json.dumps({"archive_b64": archive_b64, "dry_run": False}).encode("utf-8"),
                    headers={"Content-Type": "application/json", "X-Imedoc-Token": tok_b},
                    method="POST",
                )
                with urllib.request.urlopen(req_imp, timeout=5) as resp:
                    imp = json.loads(resp.read().decode("utf-8"))
                self.assertFalse(imp["dry_run"])
                self.assertTrue(imp["backup_id"])
                self.assertEqual(
                    (home_b / ".config/fcitx5/conf/classicui.conf").read_text(encoding="utf-8"),
                    "Theme=imedoc-wechat-light\n",
                )

                # Corrupt archive must return 400
                req_bad = urllib.request.Request(
                    f"{base_b}/api/bundle/import",
                    data=json.dumps({"archive_b64": base64.b64encode(b"not-a-tar-gz").decode("ascii")}).encode("utf-8"),
                    headers={"Content-Type": "application/json", "X-Imedoc-Token": tok_b},
                    method="POST",
                )
                with self.assertRaises(urllib.error.HTTPError) as ctx:
                    urllib.request.urlopen(req_bad, timeout=5)
                self.assertEqual(ctx.exception.code, 400)
                ctx.exception.close()
            finally:
                srv_b.shutdown()
                srv_b.server_close()

    def test_flake_nix_exists_and_matches_version(self) -> None:
        flake = ROOT / "flake.nix"
        self.assertTrue(flake.is_file())
        txt = flake.read_text(encoding="utf-8")
        self.assertIn(f'version = "{__version__}";', txt)
        self.assertIn("imedoc.desktop", txt)
        self.assertIn("imedoc.svg", txt)


if __name__ == "__main__":
    unittest.main()
