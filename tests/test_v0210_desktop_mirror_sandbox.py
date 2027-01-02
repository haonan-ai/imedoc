"""Tests for v0.21.0 Phase 1: native desktop entry, auto-mirror probing/fallback, and UI typing sandbox."""

from __future__ import annotations

import json
import subprocess
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from pathlib import Path
from unittest import mock

from imedoc.cli import main
from imedoc.desktop_entry import (
    IMEDOC_ICON_SVG,
    install_user_desktop_entry,
    is_desktop_entry_installed,
    remove_user_desktop_entry,
    render_desktop_entry,
)
from imedoc.models import SystemSnapshot
from imedoc.probe import SystemProbe
from imedoc.setup_flow import (
    SetupStep,
    build_setup_plan,
    execute_setup_plan,
    probe_best_mirror,
    resolve_git_url,
)
from imedoc.webui import create_ui_server


class TestDesktopEntryAndDeb(unittest.TestCase):
    def test_render_install_and_remove_desktop_entry(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            home = Path(td)
            entry_text = render_desktop_entry("/usr/bin/imedoc ui", icon_ref="imedoc")
            self.assertIn("Name[zh_CN]=imedoc 输入法医生", entry_text)
            self.assertIn("Exec=/usr/bin/imedoc ui", entry_text)
            self.assertIn("Terminal=false", entry_text)

            desktop_path, icon_path = install_user_desktop_entry(
                home_dir=home,
                exec_cmd=f"{home}/.local/bin/imedoc ui",
                refresh_cache=False,
            )
            self.assertTrue(desktop_path.is_file())
            self.assertTrue(icon_path.is_file())
            self.assertIn("<svg", icon_path.read_text(encoding="utf-8"))
            self.assertEqual(icon_path.read_text(encoding="utf-8"), IMEDOC_ICON_SVG)
            self.assertIn(str(icon_path), desktop_path.read_text(encoding="utf-8"))
            self.assertTrue(is_desktop_entry_installed(home_dir=home))

            removed = remove_user_desktop_entry(home_dir=home, refresh_cache=False)
            self.assertEqual(len(removed), 2)
            self.assertFalse(desktop_path.exists())
            self.assertFalse(icon_path.exists())

    def test_cli_desktop_entry_install_and_remove(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            home = Path(td)
            rc = main(["--home", td, "--lang", "zh", "desktop-entry", "--exec", "/usr/bin/imedoc ui"])
            self.assertEqual(rc, 0)
            self.assertTrue((home / ".local/share/applications/imedoc.desktop").is_file())
            self.assertTrue((home / ".local/share/icons/hicolor/scalable/apps/imedoc.svg").is_file())

            rc_rm = main(["--home", td, "--lang", "zh", "desktop-entry", "--remove"])
            self.assertEqual(rc_rm, 0)
            self.assertFalse((home / ".local/share/applications/imedoc.desktop").exists())

    def test_deb_package_contains_desktop_entry_and_icon(self) -> None:
        root = Path(__file__).resolve().parent.parent
        build_script = root / "scripts/build_deb.py"
        proc = subprocess.run(["python3", str(build_script)], capture_output=True, text=True, check=True)
        self.assertIn("Built deb:", proc.stdout)
        deb_files = sorted((root / "dist").glob("imedoc_*_all.deb"))
        self.assertTrue(deb_files)
        contents = subprocess.run(
            ["dpkg-deb", "-c", str(deb_files[-1])],
            capture_output=True,
            text=True,
            check=True,
        ).stdout
        self.assertIn("./usr/bin/imedoc", contents)
        self.assertIn("./usr/share/applications/imedoc.desktop", contents)
        self.assertIn("./usr/share/icons/hicolor/scalable/apps/imedoc.svg", contents)
        ctrl_files = subprocess.run(
            ["dpkg-deb", "-I", str(deb_files[-1])],
            capture_output=True,
            text=True,
            check=True,
        ).stdout
        self.assertIn("postinst", ctrl_files)
        self.assertIn("postrm", ctrl_files)


class TestAutoMirrorProbing(unittest.TestCase):
    def test_direct_fast_path_skips_mirrors(self) -> None:
        seen: list[str] = []

        def fake_probe(url: str, timeout: float) -> bool:
            seen.append(url)
            return True

        best, results = probe_best_mirror(
            candidates=("", "https://gh-proxy.com", "https://ghfast.top"),
            probe_fn=fake_probe,
        )
        self.assertIsNone(best)
        self.assertEqual(len(seen), 1)
        self.assertTrue(seen[0].startswith("https://github.com/"))
        self.assertEqual(len(results), 1)
        self.assertTrue(results[0][1])

    def test_direct_blocked_selects_working_china_mirror(self) -> None:
        def fake_probe(url: str, timeout: float) -> bool:
            if url.startswith("https://github.com/"):
                return False
            return url.startswith("https://gh-proxy.com/")

        best, results = probe_best_mirror(
            candidates=("", "https://gh-proxy.com", "https://ghfast.top"),
            probe_fn=fake_probe,
        )
        self.assertEqual(best, "https://gh-proxy.com")
        self.assertEqual(len(results), 3)

    def test_build_setup_plan_mirror_auto_applies_probed_mirror(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            snap = SystemSnapshot(
                os_id="ubuntu",
                desktop="kde",
                session_type="wayland",
                home_dir=Path(td),
            )
            _, steps = build_setup_plan(
                snap,
                framework="fcitx5",
                engine="rime",
                rime_dict="rime-ice",
                mirror="auto",
                probe_fn=lambda url, _t: url.startswith("https://ghfast.top/"),
            )
            clone_step = next(s for s in steps if s.kind == "git-clone")
            self.assertEqual(
                clone_step.command[-2],
                resolve_git_url("https://github.com/iDvel/rime-ice.git", mirror="https://ghfast.top"),
            )

    def test_execute_setup_plan_retries_via_fallback_mirror_on_clone_failure(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            home = Path(td)
            dest = home / ".local/share/fcitx5/rime"
            step = SetupStep(
                kind="git-clone",
                command=("git", "clone", "--depth", "1", "https://github.com/iDvel/rime-ice.git", str(dest)),
                description_en="clone",
                description_zh="clone",
            )
            calls: list[list[str]] = []

            def fake_run(cmd: list[str], check: bool = False) -> subprocess.CompletedProcess[str]:
                calls.append(list(cmd))
                if len(calls) == 1:
                    return subprocess.CompletedProcess(cmd, returncode=128)
                return subprocess.CompletedProcess(cmd, returncode=0)

            with mock.patch("imedoc.setup_flow.subprocess.run", side_effect=fake_run):
                execute_setup_plan(
                    preset=mock.MagicMock(),
                    steps=[step],
                    home_dir=home,
                    create_step_backups=False,
                    probe_fn=lambda url, _t: url.startswith("https://gh-proxy.com/"),
                )
            self.assertEqual(len(calls), 2)
            self.assertEqual(calls[0][-2], "https://github.com/iDvel/rime-ice.git")
            self.assertEqual(calls[1][-2], "https://gh-proxy.com/https://github.com/iDvel/rime-ice.git")


class TestWebUISandboxAndEndpoints(unittest.TestCase):
    def test_sandbox_html_and_desktop_entry_and_mirror_endpoints(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            home = Path(td)
            probe = SystemProbe(home_dir=home, session_override="x11", desktop_override="gnome")
            server, token = create_ui_server(probe, host="127.0.0.1", port=0, lang="zh")
            port = server.server_address[1]
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                base = f"http://127.0.0.1:{port}"
                with urllib.request.urlopen(f"{base}/", timeout=5) as resp:
                    html = resp.read().decode("utf-8")
                    self.assertIn("打字验真沙盒", html)
                    self.assertIn("compositionupdate", html)
                    self.assertIn("data:image/svg+xml;base64,", html)
                    self.assertIn("国内镜像自动测速", html)

                # POST /api/desktop-entry install & remove
                req_inst = urllib.request.Request(
                    f"{base}/api/desktop-entry",
                    data=json.dumps({"action": "install"}).encode("utf-8"),
                    headers={"Content-Type": "application/json", "X-Imedoc-Token": token},
                    method="POST",
                )
                with urllib.request.urlopen(req_inst, timeout=5) as resp:
                    body = json.loads(resp.read().decode("utf-8"))
                    self.assertTrue(body["installed"])
                    self.assertTrue(Path(body["desktop_path"]).is_file())

                req_rm = urllib.request.Request(
                    f"{base}/api/desktop-entry",
                    data=json.dumps({"action": "remove"}).encode("utf-8"),
                    headers={"Content-Type": "application/json", "X-Imedoc-Token": token},
                    method="POST",
                )
                with urllib.request.urlopen(req_rm, timeout=5) as resp:
                    body = json.loads(resp.read().decode("utf-8"))
                    self.assertEqual(len(body["removed"]), 2)

                # POST /api/mirror/probe (mocked offline)
                with mock.patch(
                    "imedoc.webui.probe_best_mirror",
                    return_value=("https://gh-proxy.com", [("", False, 120.0), ("https://gh-proxy.com", True, 45.2)]),
                ):
                    req_mp = urllib.request.Request(
                        f"{base}/api/mirror/probe",
                        data=b"{}",
                        headers={"Content-Type": "application/json", "X-Imedoc-Token": token},
                        method="POST",
                    )
                    with urllib.request.urlopen(req_mp, timeout=5) as resp:
                        body = json.loads(resp.read().decode("utf-8"))
                        self.assertEqual(body["best_mirror"], "https://gh-proxy.com")
                        self.assertEqual(len(body["results"]), 2)

                # CSRF must reject unauthorized POST
                req_unauth = urllib.request.Request(
                    f"{base}/api/desktop-entry",
                    data=json.dumps({"action": "install"}).encode("utf-8"),
                    headers={"Content-Type": "application/json"},
                    method="POST",
                )
                with self.assertRaises(urllib.error.HTTPError) as ctx:
                    urllib.request.urlopen(req_unauth, timeout=5)
                self.assertEqual(ctx.exception.code, 403)
                ctx.exception.close()
            finally:
                server.shutdown()
                server.server_close()


if __name__ == "__main__":
    unittest.main()
