"""Tests for v0.34.0 modular UI v2 assets, /api/dict/sync, /api/dict/export, and packaging."""

from __future__ import annotations

import json
import tempfile
import threading
import unittest
import urllib.request
from pathlib import Path
from unittest import mock

from imedoc.probe import SystemProbe
from imedoc.webui import create_ui_server, render_ui_html


class UIv2RedesignTests(unittest.TestCase):
    def test_render_ui_html_loads_modular_assets_with_zero_placeholder_leaks(self) -> None:
        html = render_ui_html("tok-abc-123", lang="zh")
        self.assertIn("tok-abc-123", html)
        self.assertIn("app-shell", html)
        self.assertIn("toast-stack", html)
        self.assertIn("dict-dropzone", html)
        self.assertIn("btn-theme-mode", html)
        for placeholder in ("__INLINE_CSS__", "__INLINE_JS__", "__CSRF_TOKEN__", "__VERSION__", "__INIT_LANG__"):
            self.assertNotIn(placeholder, html)

    def test_dict_sync_export_and_font_tune_endpoints(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            home = Path(td)
            rdir = home / ".local/share/fcitx5/rime"
            sync_dir = rdir / "sync" / "box-1"
            sync_dir.mkdir(parents=True)
            (sync_dir / "rime_ice.userdb.txt").write_text(
                "# Rime user dictionary\nce shi \t测试\tc=2 d=1.9 t=3\n",
                encoding="utf-8",
            )
            (rdir / "custom_phrase.txt").write_text("测试短语\tcs\t100\n", encoding="utf-8")
            (home / ".config/fcitx5/conf").mkdir(parents=True)

            probe = SystemProbe(home_dir=home, session_override="x11", desktop_override="gnome")
            srv, token = create_ui_server(probe, host="127.0.0.1", port=0, lang="zh")
            t = threading.Thread(target=srv.serve_forever, daemon=True)
            t.start()
            try:
                base = f"http://127.0.0.1:{srv.server_port}"
                hdrs = {"Content-Type": "application/json", "X-Imedoc-Token": token}

                # /api/dict/sync
                req_sync = urllib.request.Request(f"{base}/api/dict/sync", data=b"{}", headers=hdrs, method="POST")
                with (
                    mock.patch("imedoc.bundle.shutil.which", return_value=None),
                    urllib.request.urlopen(req_sync, timeout=5) as resp,
                ):
                    sdata = json.loads(resp.read().decode("utf-8"))
                self.assertEqual(sdata["total_entries"], 1)

                # /api/dict/export
                req_exp = urllib.request.Request(
                    f"{base}/api/dict/export",
                    data=json.dumps({"source": "all", "format": "text"}).encode("utf-8"),
                    headers=hdrs,
                    method="POST",
                )
                with urllib.request.urlopen(req_exp, timeout=5) as resp:
                    edata = json.loads(resp.read().decode("utf-8"))
                self.assertEqual(edata["entry_count"], 1)
                self.assertIn("测试短语", edata["content"])

                # /api/doctor exposes exact fix_action_count, and /api/tune/apply supports slim_rime_ice
                (rdir / "rime_ice.dict.yaml").write_text(
                    "import_tables:\n  - cn_dicts/8105\n  - cn_dicts/tencent\n  - cn_dicts/others\n",
                    encoding="utf-8",
                )
                with urllib.request.urlopen(f"{base}/api/doctor?lang=zh", timeout=5) as resp:
                    ddata = json.loads(resp.read().decode("utf-8"))
                self.assertIn("fix_action_count", ddata)

                req_slim = urllib.request.Request(
                    f"{base}/api/tune/apply",
                    data=json.dumps({"slim_rime_ice": True}).encode("utf-8"),
                    headers=hdrs,
                    method="POST",
                )
                with urllib.request.urlopen(req_slim, timeout=5) as resp:
                    slim_res = json.loads(resp.read().decode("utf-8"))
                self.assertGreaterEqual(slim_res["written_count"], 1)
                self.assertIn("# [imedoc slim] - cn_dicts/tencent", (rdir / "rime_ice.dict.yaml").read_text(encoding="utf-8"))
            finally:
                srv.shutdown()
                srv.server_close()
                t.join(timeout=2)


if __name__ == "__main__":
    unittest.main()
