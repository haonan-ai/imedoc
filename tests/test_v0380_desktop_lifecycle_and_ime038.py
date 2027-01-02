"""Tests for v0.38.0: IME038 nested/missing Rime schema detection & desktop UI single-instance lifecycle."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request
from pathlib import Path
from unittest.mock import patch

from imedoc import __version__
from imedoc.doctor import run_diagnostics
from imedoc.job_runner import SetupJob, SetupJobManager
from imedoc.models import SystemSnapshot
from imedoc.probe import SystemProbe
from imedoc.webui import (
    _probe_running_ui,
    _write_ui_state,
    create_ui_server,
    serve_ui,
    stop_running_ui,
    ui_state_path,
)


def _http_json(
    url: str,
    *,
    method: str = "GET",
    payload: dict | None = None,
    token: str | None = None,
) -> tuple[int, dict]:
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    headers: dict[str, str] = {}
    if data is not None:
        headers["Content-Type"] = "application/json"
    if token is not None:
        headers["X-Imedoc-Token"] = token
    req = urllib.request.Request(url, data=data, method=method, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=5) as resp:
            return resp.status, json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        body = json.loads(exc.read().decode("utf-8"))
        status = exc.code
        exc.close()
        return status, body


class TestIME038RimeSchemaPresence(unittest.TestCase):
    def test_ime038_flags_nested_rime_dictionary_subfolder(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            home = Path(td)
            rdir = home / ".local/share/fcitx5/rime"
            nested = rdir / "rime-ice"
            nested.mkdir(parents=True)
            (rdir / "default.custom.yaml").write_text(
                "patch:\n  schema_list:\n    - schema: rime_ice\n",
                encoding="utf-8",
            )
            (nested / "rime_ice.schema.yaml").write_text("schema:\n  schema_id: rime_ice\n", encoding="utf-8")

            probe = SystemProbe(home_dir=home, env={"XDG_SESSION_TYPE": "x11"}, run_cmd=lambda _c: (1, ""))
            rime_dirs = probe._detect_rime_dirs()
            self.assertIn("rime-nested-schema:rime_ice:rime-ice", rime_dirs["fcitx5"])

            snap = SystemSnapshot(
                home_dir=home,
                im_config_active="fcitx5",
                rime_dirs=rime_dirs,
            )
            findings = run_diagnostics(snap)
            f038 = [f for f in findings if f.code == "IME038"]
            self.assertEqual(len(f038), 1)
            self.assertEqual(f038[0].severity, "ERROR")
            self.assertIn("rime-ice/rime_ice.schema.yaml", f038[0].title_zh)

    def test_ime038_flags_missing_ghost_schema(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            home = Path(td)
            rdir = home / ".local/share/fcitx5/rime"
            rdir.mkdir(parents=True)
            (rdir / "default.custom.yaml").write_text(
                "patch:\n  schema_list:\n    - schema: nonexistent_custom_pinyin\n",
                encoding="utf-8",
            )

            probe = SystemProbe(home_dir=home, env={"XDG_SESSION_TYPE": "x11"}, run_cmd=lambda _c: (1, ""))
            rime_dirs = probe._detect_rime_dirs()
            self.assertIn("rime-missing-schema:nonexistent_custom_pinyin", rime_dirs["fcitx5"])

            snap = SystemSnapshot(
                home_dir=home,
                im_config_active="fcitx5",
                rime_dirs=rime_dirs,
            )
            findings = run_diagnostics(snap)
            f038 = [f for f in findings if f.code == "IME038"]
            self.assertEqual(len(f038), 1)
            self.assertEqual(f038[0].severity, "ERROR")
            self.assertIn("nonexistent_custom_pinyin", f038[0].detail_zh)

    def test_ime038_silent_when_schema_exists_in_rime_root(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            home = Path(td)
            rdir = home / ".local/share/fcitx5/rime"
            rdir.mkdir(parents=True)
            (rdir / "default.custom.yaml").write_text(
                "patch:\n  schema_list:\n    - schema: rime_ice\n",
                encoding="utf-8",
            )
            (rdir / "rime_ice.schema.yaml").write_text("schema:\n  schema_id: rime_ice\n", encoding="utf-8")

            probe = SystemProbe(home_dir=home, env={"XDG_SESSION_TYPE": "x11"}, run_cmd=lambda _c: (1, ""))
            rime_dirs = probe._detect_rime_dirs()
            self.assertFalse(any(m.startswith(("rime-nested-schema:", "rime-missing-schema:")) for m in rime_dirs["fcitx5"]))

    def test_gnome_input_sources_empty_snapshot_does_not_report_ghost_fix(self) -> None:
        from imedoc.tuner import apply_gnome_input_sources

        snap = SystemSnapshot(desktop="gnome", im_config_active="fcitx5", gnome_input_sources=())
        changed, cmd = apply_gnome_input_sources(snap, "fcitx5", dry_run=True)
        self.assertFalse(changed)
        self.assertEqual(cmd, "")

    def test_expanded_app_rules_match_insiders_jetbrains_wechat_and_baidunetdisk(self) -> None:
        from imedoc.apps import match_app_rule

        for fname, expected_id in [
            ("code-insiders.desktop", "vscode"),
            ("android-studio.desktop", "jetbrains"),
            ("rustrover.desktop", "jetbrains"),
            ("wechat-universal.desktop", "wechat"),
            ("baidunetdisk.desktop", "baidunetdisk"),
        ]:
            rule = match_app_rule(fname)
            self.assertIsNotNone(rule, f"Expected match for {fname}")
            assert rule is not None
            self.assertEqual(rule.app_id, expected_id)


class TestDesktopUILifecycle(unittest.TestCase):
    def test_health_and_csrf_protected_shutdown_and_409_while_job_running(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            home = Path(td)
            probe = SystemProbe(home_dir=home, env={"XDG_SESSION_TYPE": "x11"}, run_cmd=lambda _c: (1, ""))
            mgr = SetupJobManager()
            server, token = create_ui_server(probe, host="127.0.0.1", port=0, lang="zh", job_manager=mgr)
            port = server.server_address[1]
            t = threading.Thread(target=server.serve_forever, daemon=True)
            t.start()
            try:
                status, health = _http_json(f"http://127.0.0.1:{port}/api/health")
                self.assertEqual(status, 200)
                self.assertTrue(health["ok"])
                self.assertEqual(health["app"], "imedoc")
                self.assertEqual(health["version"], __version__)
                self.assertEqual(health["home_dir"], str(home))

                # Missing CSRF token -> 403
                status_403, _ = _http_json(f"http://127.0.0.1:{port}/api/shutdown", method="POST", payload={})
                self.assertEqual(status_403, 403)

                # Active setup job -> 409 Conflict
                fake_job = SetupJob(job_id="active-test", preset_id="fcitx5-rime-ice", status="running")
                mgr._jobs[fake_job.job_id] = fake_job
                mgr._active_job_id = fake_job.job_id
                status_409, body_409 = _http_json(
                    f"http://127.0.0.1:{port}/api/shutdown",
                    method="POST",
                    payload={},
                    token=token,
                )
                self.assertEqual(status_409, 409)
                self.assertIn("running", body_409["error"].lower())

                # Clear active job -> 200 OK and server shuts down cleanly
                fake_job.status = "succeeded"
                status_200, body_200 = _http_json(
                    f"http://127.0.0.1:{port}/api/shutdown",
                    method="POST",
                    payload={},
                    token=token,
                )
                self.assertEqual(status_200, 200)
                self.assertTrue(body_200["stopping"])
                t.join(timeout=3.0)
                self.assertFalse(t.is_alive())
            finally:
                server.shutdown()
                server.server_close()

    def test_single_instance_reuses_existing_server_and_cli_stop_exits_cleanly(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            home = Path(td)
            probe = SystemProbe(home_dir=home, env={"XDG_SESSION_TYPE": "x11"}, run_cmd=lambda _c: (1, ""))
            server, _ = create_ui_server(probe, host="127.0.0.1", port=0, lang="zh")
            port = server.server_address[1]
            t = threading.Thread(target=server.serve_forever, daemon=True)
            t.start()
            try:
                state_file = _write_ui_state(home, "127.0.0.1", port)
                self.assertEqual(state_file, ui_state_path(home))
                found = _probe_running_ui(home, require_same_version=True)
                self.assertIsNotNone(found)
                assert found is not None
                self.assertEqual(found["port"], port)

                opened_urls: list[str] = []
                with patch("imedoc.webui.webbrowser.open", side_effect=opened_urls.append):
                    rc = serve_ui(probe, port=0, open_browser=True, single_instance=True)
                self.assertEqual(rc, 0)
                self.assertEqual(opened_urls, [f"http://127.0.0.1:{port}/"])
            finally:
                server.shutdown()
                server.server_close()

    def test_subprocess_ui_sigterm_stop_and_cleanup(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            home = Path(td)
            env = os.environ.copy()
            env["HOME"] = str(home)
            env["PYTHONPATH"] = str(Path(__file__).resolve().parents[1] / "src")
            proc = subprocess.Popen(
                [sys.executable, "-m", "imedoc", "--home", str(home), "ui", "--no-open"],
                env=env,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
            )
            try:
                for _ in range(40):
                    if _probe_running_ui(home, require_same_version=True) is not None:
                        break
                    time.sleep(0.1)
                running = _probe_running_ui(home, require_same_version=True)
                self.assertIsNotNone(running)

                res = stop_running_ui(home)
                self.assertTrue(res["stopped"])
                proc.wait(timeout=5)
                self.assertEqual(proc.returncode, 0)
                self.assertFalse(ui_state_path(home).exists())
            finally:
                if proc.poll() is None:
                    proc.terminate()
                    proc.wait(timeout=5)
                if proc.stdout:
                    proc.stdout.close()
                if proc.stderr:
                    proc.stderr.close()


if __name__ == "__main__":
    unittest.main()
