"""Tests for v0.31.0: Forensic live process (/proc), D-Bus portal ownership, and systemd --user drift (`imedoc live`)."""

from __future__ import annotations

import json
import tempfile
import threading
import unittest
import urllib.request
from pathlib import Path

from imedoc.cli import main
from imedoc.live import collect_live_inspection, render_live_inspection
from imedoc.models import SystemSnapshot
from imedoc.webui import create_ui_server
from tests.fixtures import make_ubuntu_probe


def _write_fake_proc(
    proc_root: Path,
    pid: int,
    comm: str,
    argv: list[str],
    env: dict[str, str],
) -> None:
    pdir = proc_root / str(pid)
    pdir.mkdir(parents=True, exist_ok=True)
    (pdir / "comm").write_text(comm + "\n", encoding="utf-8")
    (pdir / "cmdline").write_bytes(b"\x00".join(a.encode("utf-8") for a in argv) + b"\x00")
    (pdir / "environ").write_bytes(b"\x00".join(f"{k}={v}".encode() for k, v in env.items()) + b"\x00")


class TestLiveForensicInspector(unittest.TestCase):
    def test_detects_dbus_portal_hijack_systemd_drift_and_stale_snap_electron_procs(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            proc = root / "proc"
            proc.mkdir()

            # PID 100 = fcitx5, PID 200 = rogue ibus-daemon stealing org.freedesktop.portal.IBus
            _write_fake_proc(proc, 100, "fcitx5", ["fcitx5", "-d"], {"DISPLAY": ":0"})
            _write_fake_proc(proc, 200, "ibus-daemon", ["ibus-daemon"], {"DISPLAY": ":0"})

            # PID 301 = strict Firefox Snap missing IBUS_USE_PORTAL=1 + secret env var that MUST NEVER leak
            _write_fake_proc(
                proc,
                301,
                "firefox",
                ["/snap/firefox/current/usr/lib/firefox/firefox"],
                {
                    "DISPLAY": ":0",
                    "SNAP_NAME": "firefox",
                    "GTK_IM_MODULE": "fcitx",
                    "AWS_SECRET_ACCESS_KEY": "TOP_SECRET_MUST_NOT_LEAK",
                },
            )
            # PID 302 = Firefox content subprocess (must be ignored)
            _write_fake_proc(
                proc,
                302,
                "firefox",
                ["/snap/firefox/current/usr/lib/firefox/firefox", "-contentproc"],
                {"DISPLAY": ":0", "SNAP_NAME": "firefox"},
            )
            # PID 401 = Chrome on GNOME Wayland missing --ozone-platform=x11 and with invalid fcitx5 token
            _write_fake_proc(
                proc,
                401,
                "chrome",
                ["/opt/google/chrome/chrome"],
                {"WAYLAND_DISPLAY": "wayland-0", "GTK_IM_MODULE": "fcitx5"},
            )
            # PID 501 = headless codex CLI (must be ignored: no DISPLAY/WAYLAND_DISPLAY and not GUI bin)
            _write_fake_proc(proc, 501, "codex", ["codex"], {"GTK_IM_MODULE": "ibus"})
            # PID 502 = space-flattened Chromium renderer subprocess (must be filtered out!)
            _write_fake_proc(
                proc,
                502,
                "chrome",
                ["/opt/google/chrome/chrome --type=renderer --ozone-platform=x11"],
                {"DISPLAY": ":0"},
            )

            def fake_run(cmd: list[str]) -> tuple[int, str]:
                if cmd[0] == "gdbus":
                    bus = cmd[-1]
                    if bus == "org.fcitx.Fcitx5":
                        return 0, "(uint32 100,)\n"
                    if bus == "org.freedesktop.portal.IBus":
                        return 0, "(uint32 200,)\n"
                    return 1, ""
                if cmd[0] == "systemctl":
                    return 0, "GTK_IM_MODULE=ibus\nXMODIFIERS=@im=ibus\nSECRET_TOKEN=nope\n"
                return 1, ""

            snap = SystemSnapshot(
                os_id="ubuntu",
                desktop="gnome",
                session_type="wayland",
                im_config_active="fcitx5",
                home_dir=root,
            )
            insp = collect_live_inspection(snap, proc_root=proc, run_cmd=fake_run, uid=1000)

            # 1. D-Bus hijack detected
            self.assertTrue(any("org.freedesktop.portal.IBus" in m and "200" in m for m in insp.dbus_alerts_en))
            # 2. systemd --user drift detected and secrets stripped
            self.assertNotIn("SECRET_TOKEN", insp.systemd_env)
            self.assertTrue(any("systemd --user" in m for m in insp.systemd_drift_en))
            # 3. Running apps: only Firefox (301) and Chrome (401); subprocess 302 and CLI 501 filtered out
            by_id = {a.app_id: a for a in insp.running_apps}
            self.assertEqual(set(by_id.keys()), {"firefox", "chrome"})
            self.assertEqual(by_id["firefox"].sandbox, "snap")
            self.assertEqual(by_id["firefox"].status, "WARN")
            self.assertNotIn("AWS_SECRET_ACCESS_KEY", by_id["firefox"].env)
            self.assertTrue(any("IBUS_USE_PORTAL=1" in m for m in by_id["firefox"].issues_en))

            self.assertEqual(by_id["chrome"].status, "WARN")
            self.assertTrue(any("never `fcitx5`" in m for m in by_id["chrome"].issues_en))
            self.assertTrue(any("--ozone-platform=x11" in m for m in by_id["chrome"].issues_en))

            # Render both zh & en without errors
            zh_txt = render_live_inspection(insp, lang="zh")
            en_txt = render_live_inspection(insp, lang="en")
            self.assertIn("org.freedesktop.portal.IBus", zh_txt)
            self.assertNotIn("TOP_SECRET_MUST_NOT_LEAK", zh_txt)
            self.assertIn("Live Process & D-Bus", en_txt)

    def test_cli_and_webui_live_endpoint_smoke(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            self.assertEqual(main(["--home", td, "live", "--json"]), 0)
            probe, _, _ = make_ubuntu_probe(Path(td) / "ui", desktop="KDE", session="wayland")
            server, _ = create_ui_server(probe, host="127.0.0.1", port=0, lang="zh")
            port = server.server_address[1]
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/live?lang=zh", timeout=5) as resp:
                    data = json.loads(resp.read().decode("utf-8"))
                    self.assertIn("dbus_owners", data)
                    self.assertIn("running_apps", data)
            finally:
                server.shutdown()
                server.server_close()


if __name__ == "__main__":
    unittest.main()
