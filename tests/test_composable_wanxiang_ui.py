"""Tests for v0.13.0 composable framework/engine/dict/schema setup, Wanxiang custom YAML, and local Web UI."""

from __future__ import annotations

import json
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from pathlib import Path

from imedoc.cli import main
from imedoc.models import SystemSnapshot
from imedoc.presets import resolve_composable_preset
from imedoc.probe import SystemProbe
from imedoc.setup_flow import build_setup_plan, execute_setup_plan
from imedoc.tuner import (
    detect_rime_dict_family,
    patch_wanxiang_custom,
    plan_tune_actions,
    resolve_wanxiang_algebra,
)
from imedoc.webui import create_ui_server


class TestComposableStackAndWanxiang(unittest.TestCase):
    def _snap(self, home: Path, desktop: str = "kde", session: str = "wayland") -> SystemSnapshot:
        return SystemSnapshot(
            os_id="ubuntu",
            os_name="Ubuntu 24.04.5 LTS",
            desktop=desktop,
            session_type=session,
            home_dir=home,
        )

    def test_resolve_composable_combinations(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            snap_gnome = self._snap(Path(td), desktop="gnome", session="wayland")
            snap_kde = self._snap(Path(td), desktop="kde", session="wayland")
            self.assertEqual(
                resolve_composable_preset(snap_gnome, framework="fcitx5", engine="rime", rime_dict="wanxiang"),
                "fcitx5-wanxiang",
            )
            self.assertEqual(
                resolve_composable_preset(snap_gnome, framework="ibus", engine="rime", rime_dict="wanxiang"),
                "ibus-wanxiang",
            )
            self.assertEqual(
                resolve_composable_preset(snap_gnome, rime_dict="万象"),
                "ibus-wanxiang",
            )
            self.assertEqual(
                resolve_composable_preset(snap_kde, rime_dict="wanxiang"),
                "fcitx5-wanxiang",
            )
            self.assertEqual(
                resolve_composable_preset(snap_gnome, framework="ibus", engine="pinyin"),
                "ibus-pinyin",
            )
            with self.assertRaises(ValueError):
                resolve_composable_preset(snap_gnome, preset_id="fcitx5-rime", framework="ibus")
            with self.assertRaises(ValueError):
                resolve_composable_preset(snap_gnome, framework="ibus", engine="mozc")
            with self.assertRaises(ValueError):
                resolve_composable_preset(snap_gnome, framework="fcitx5", engine="pinyin", rime_dict="wanxiang")

    def test_fcitx5_rime_wanxiang_flypy_plan_and_custom_yaml(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            home = Path(td)
            snap = self._snap(home, desktop="kde", session="wayland")
            preset, steps = build_setup_plan(
                snap,
                framework="fcitx5",
                engine="rime",
                rime_dict="wanxiang",
                schema="flypy",
            )
            self.assertEqual(preset.preset_id, "fcitx5-wanxiang")
            kinds = [s.kind for s in steps]
            self.assertIn("git-clone", kinds)
            self.assertIn("rime-default-custom", kinds)
            self.assertIn("rime-wanxiang-custom", kinds)

            wx_step = next(s for s in steps if s.kind == "rime-wanxiang-custom")
            self.assertEqual(wx_step.command[2], "小鹤双拼")

            # Execute just the YAML writer steps safely in temp dir
            yaml_steps = [s for s in steps if s.kind in {"rime-default-custom", "rime-wanxiang-custom"}]
            execute_setup_plan(preset, yaml_steps, home_dir=home, create_step_backups=False)
            rdir = home / ".local/share/fcitx5/rime"
            self.assertIn("schema: wanxiang", (rdir / "default.custom.yaml").read_text(encoding="utf-8"))
            wx_text = (rdir / "wanxiang.custom.yaml").read_text(encoding="utf-8")
            self.assertIn("- wanxiang_algebra:/base/小鹤双拼", wx_text)
            self.assertIn("- wanxiang_algebra:/26jian", wx_text)

    def test_patch_wanxiang_custom_preserves_fuzzy_and_updates_layout(self) -> None:
        existing = (
            "patch:\n"
            "  speller/algebra:\n"
            "    __patch:\n"
            "      - wanxiang_algebra:/模糊音_nl\n"
            "      - wanxiang_algebra:/base/全拼\n"
            "      - wanxiang_algebra:/26jian\n"
            "  menu/page_size: 6\n"
        )
        updated = patch_wanxiang_custom(existing, algebra_name=resolve_wanxiang_algebra("zrm"), page_size=7)
        self.assertIn("wanxiang_algebra:/模糊音_nl", updated)
        self.assertIn("wanxiang_algebra:/base/自然码", updated)
        self.assertNotIn("wanxiang_algebra:/base/全拼", updated)
        self.assertIn("menu/page_size: 7", updated)

    def test_tune_auto_detects_wanxiang_and_patches_wanxiang_custom(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            home = Path(td)
            rdir = home / ".local/share/fcitx5/rime"
            rdir.mkdir(parents=True)
            (rdir / "wanxiang.schema.yaml").write_text("schema:\n  schema_id: wanxiang\n", encoding="utf-8")
            self.assertEqual(detect_rime_dict_family(rdir), "wanxiang")
            snap = SystemSnapshot(
                os_id="ubuntu",
                desktop="kde",
                session_type="wayland",
                im_config_active="fcitx5",
                home_dir=home,
            )
            actions = plan_tune_actions(snap, schema="flypy", page_size=6)
            self.assertEqual(len(actions), 1)
            self.assertEqual(actions[0].target_path, rdir / "wanxiang.custom.yaml")
            self.assertIn("wanxiang_algebra:/base/小鹤双拼", actions[0].new_content)

    def test_cli_setup_composable_dry_run(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            rc = main(
                [
                    "--home",
                    td,
                    "--lang",
                    "zh",
                    "setup",
                    "--framework",
                    "fcitx5",
                    "--engine",
                    "rime",
                    "--dict",
                    "wanxiang",
                    "--schema",
                    "flypy",
                    "--dry-run",
                    "--lang",
                    "zh",
                ]
            )
            self.assertEqual(rc, 0)

    def test_rime_frost_composable_plan_tune_and_doctor(self) -> None:
        from imedoc.doctor import run_diagnostics
        from imedoc.models import PackageStatus

        with tempfile.TemporaryDirectory() as td:
            home = Path(td)
            snap_gnome = self._snap(home, desktop="gnome", session="wayland")
            snap_kde = self._snap(home, desktop="kde", session="wayland")
            self.assertEqual(
                resolve_composable_preset(snap_kde, framework="fcitx5", engine="rime", rime_dict="rime-frost"),
                "fcitx5-frost",
            )
            self.assertEqual(
                resolve_composable_preset(snap_gnome, rime_dict="白霜"),
                "ibus-frost",
            )

            preset, steps = build_setup_plan(
                snap_kde,
                framework="fcitx5",
                engine="rime",
                rime_dict="frost",
                schema="flypy",
            )
            self.assertEqual(preset.preset_id, "fcitx5-frost")
            clone_step = next(s for s in steps if s.kind == "git-clone")
            self.assertIn("gaboolic/rime-frost.git", " ".join(clone_step.command))
            yaml_steps = [s for s in steps if s.kind == "rime-default-custom"]
            execute_setup_plan(preset, yaml_steps, home_dir=home, create_step_backups=False)
            rdir = home / ".local/share/fcitx5/rime"
            self.assertIn("schema: rime_frost_double_pinyin_flypy", (rdir / "default.custom.yaml").read_text(encoding="utf-8"))

            # Marker detection & tune auto-detection for rime-frost
            (rdir / "rime_frost.schema.yaml").write_text("schema:\n  schema_id: rime_frost\n", encoding="utf-8")
            self.assertEqual(detect_rime_dict_family(rdir), "rime-frost")
            snap_tune = SystemSnapshot(
                os_id="ubuntu",
                desktop="kde",
                session_type="wayland",
                im_config_active="fcitx5",
                home_dir=home,
                packages={
                    "fcitx5-rime": PackageStatus(name="fcitx5-rime", state="ii"),
                    "librime-plugin-lua": PackageStatus(name="librime-plugin-lua", state="ii"),
                },
                rime_dirs={"fcitx5": ["rime-frost", "lua-scripts"]},
            )
            actions = plan_tune_actions(snap_tune, schema="mspy", page_size=8)
            self.assertEqual(len(actions), 1)
            self.assertIn("schema: rime_frost_double_pinyin_mspy", actions[0].new_content)
            # Doctor must recognize rime-frost as modern dictionary (no IME009)
            codes = {f.code for f in run_diagnostics(snap_tune)}
            self.assertNotIn("IME009", codes)


class TestLocalWebUI(unittest.TestCase):
    def test_loopback_only_enforcement(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            probe = SystemProbe(home_dir=Path(td))
            with self.assertRaises(ValueError):
                create_ui_server(probe, host="0.0.0.0", port=0)

    def test_ui_endpoints_csp_and_csrf(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            probe = SystemProbe(home_dir=Path(td), session_override="wayland", desktop_override="kde")
            server, token = create_ui_server(probe, host="127.0.0.1", port=0, lang="zh")
            port = server.server_address[1]
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                base = f"http://127.0.0.1:{port}"
                # 1. GET / serves strict CSP HTML with zero external scripts
                with urllib.request.urlopen(f"{base}/", timeout=5) as resp:
                    self.assertEqual(resp.status, 200)
                    csp = resp.headers.get("Content-Security-Policy", "")
                    self.assertIn("default-src 'none'", csp)
                    self.assertEqual(resp.headers.get("X-Frame-Options"), "DENY")
                    html = resp.read().decode("utf-8")
                    self.assertIn("imedoc v", html)
                    self.assertIn("万象拼音", html)

                # 2. GET /api/doctor returns structured findings
                with urllib.request.urlopen(f"{base}/api/doctor?lang=zh", timeout=5) as resp:
                    doc = json.loads(resp.read().decode("utf-8"))
                    self.assertIn("findings", doc)
                    self.assertIn("snapshot", doc)

                # 3. POST without CSRF token must return 403
                req_no_tok = urllib.request.Request(
                    f"{base}/api/setup/plan",
                    data=json.dumps({"framework": "fcitx5", "engine": "rime", "rime_dict": "wanxiang", "schema": "flypy"}).encode("utf-8"),
                    headers={"Content-Type": "application/json"},
                    method="POST",
                )
                with self.assertRaises(urllib.error.HTTPError) as ctx:
                    urllib.request.urlopen(req_no_tok, timeout=5)
                self.assertEqual(ctx.exception.code, 403)
                ctx.exception.close()

                # 4. POST with valid CSRF token generates exact composable Wanxiang + Xiaohe plan
                req_ok = urllib.request.Request(
                    f"{base}/api/setup/plan",
                    data=json.dumps({"framework": "fcitx5", "engine": "rime", "rime_dict": "wanxiang", "schema": "flypy"}).encode("utf-8"),
                    headers={"Content-Type": "application/json", "X-Imedoc-Token": token},
                    method="POST",
                )
                with urllib.request.urlopen(req_ok, timeout=5) as resp:
                    plan_data = json.loads(resp.read().decode("utf-8"))
                    self.assertEqual(plan_data["preset_id"], "fcitx5-wanxiang")
                    self.assertIn("--dict wanxiang --schema flypy", plan_data["cli_command"])
                    self.assertIn("小鹤双拼", plan_data["rendered"])
            finally:
                server.shutdown()
                server.server_close()
                thread.join(timeout=3)


if __name__ == "__main__":
    unittest.main()
