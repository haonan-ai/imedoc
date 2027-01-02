from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest
import urllib.request
from pathlib import Path

from imedoc.backup import restore_backup
from imedoc.doctor import run_diagnostics
from imedoc.fixer import apply_fixes, infer_fcitx5_addons_from_paths, plan_fixes
from imedoc.models import PackageStatus, SystemSnapshot
from imedoc.probe import SystemProbe
from imedoc.status import read_current_settings
from imedoc.tuner import (
    detect_active_rime_schema,
    detect_librime_version,
    parse_semver_tuple,
    patch_rime_navigator_custom,
    plan_tune_actions,
    rime_needs_char_cursor_fix,
)
from imedoc.webui import create_ui_server


def _make_fcitx5_rime_snapshot(home: Path) -> SystemSnapshot:
    return SystemSnapshot(
        os_name="Ubuntu 24.04.5 LTS",
        os_id="ubuntu",
        os_version="24.04",
        desktop="gnome",
        session_type="x11",
        process_env={
            "XMODIFIERS": "@im=fcitx",
            "GTK_IM_MODULE": "fcitx",
            "QT_IM_MODULE": "fcitx",
            "SDL_IM_MODULE": "fcitx",
        },
        im_config_active="fcitx5",
        running_daemons={"fcitx5"},
        packages={
            "fcitx5": PackageStatus(name="fcitx5", state="ii", version="5.1.7"),
            "fcitx5-rime": PackageStatus(name="fcitx5-rime", state="ii", version="5.1.6"),
            "librime-plugin-lua": PackageStatus(name="librime-plugin-lua", state="ii", version="1.10.0"),
        },
        installed_apps=[],
        home_dir=home,
        fcitx5_profile_ims=("keyboard-us", "rime"),
        fcitx5_active_by_default=True,
        fcitx5_share_input_state="All",
        fcitx5_classicui_per_screen_dpi=True,
    )


class _Fcitx5RimeStubProbe(SystemProbe):
    def __init__(self, home: Path) -> None:
        super().__init__(home_dir=home, session_override="x11", desktop_override="gnome")
        self._home = home

    def collect(self) -> SystemSnapshot:
        return _make_fcitx5_rime_snapshot(self._home)


def _seed_rime_ice(home: Path, *, rime_version: str = "1.10.0", schema: str = "rime_ice") -> Path:
    rdir = home / ".local/share/fcitx5/rime"
    rdir.mkdir(parents=True, exist_ok=True)
    (rdir / "installation.yaml").write_text(
        f'distribution_code_name: fcitx-rime\nrime_version: "{rime_version}"\n',
        encoding="utf-8",
    )
    (rdir / "default.yaml").write_text(
        "navigator:\n  bindings:\n    Left: left_by_char_no_loop\n    Right: right_by_char_no_loop\n",
        encoding="utf-8",
    )
    (rdir / f"{schema}.schema.yaml").write_text(f"schema:\n  schema_id: {schema}\n", encoding="utf-8")
    (rdir / "default.custom.yaml").write_text(
        f"patch:\n  schema_list:\n    - schema: {schema}\n",
        encoding="utf-8",
    )
    (rdir / "build").mkdir(exist_ok=True)
    (rdir / f"build/{schema}.schema.yaml").write_text("schema:\n  schema_id: ok\n", encoding="utf-8")
    return rdir


class TestV0370RimeCursorNavAndPreedit(unittest.TestCase):
    def test_semver_and_needs_fix_detection(self) -> None:
        self.assertEqual(parse_semver_tuple("1.10.0+dfsg"), (1, 10, 0))
        self.assertEqual(parse_semver_tuple("1.16.0"), (1, 16, 0))
        self.assertEqual(parse_semver_tuple(""), ())

        with tempfile.TemporaryDirectory() as td:
            home = Path(td)
            rdir = _seed_rime_ice(home, rime_version="1.10.0")
            self.assertEqual(detect_librime_version(rdir), "1.10.0")
            self.assertEqual(detect_active_rime_schema(rdir), "rime_ice")

            needs, schema, ver = rime_needs_char_cursor_fix(rdir)
            self.assertTrue(needs)
            self.assertEqual(schema, "rime_ice")
            self.assertEqual(ver, "1.10.0")

            # Upgrading to librime 1.16.0 clears the need automatically
            (rdir / "installation.yaml").write_text('rime_version: "1.16.0"\n', encoding="utf-8")
            needs_new, _, _ = rime_needs_char_cursor_fix(rdir)
            self.assertFalse(needs_new)

            # Respect explicit user nested navigator override even on 1.10.0
            (rdir / "installation.yaml").write_text('rime_version: "1.10.0"\n', encoding="utf-8")
            (rdir / "rime_ice.custom.yaml").write_text(
                "patch:\n  navigator:\n    bindings:\n      Left: left_by_syllable\n",
                encoding="utf-8",
            )
            needs_nested, _, _ = rime_needs_char_cursor_fix(rdir)
            self.assertFalse(needs_nested)

    def test_patch_rime_navigator_custom_preserves_fuzzy_and_toggles_cleanly(self) -> None:
        existing = (
            "patch:\n"
            "  speller/algebra/+:\n"
            "    - derive/^zh/z/\n"
            "    - derive/^z([^h])/zh$1/\n"
        )
        patched_char = patch_rime_navigator_custom(existing, mode="char")
        self.assertIn("speller/algebra/+:", patched_char)
        self.assertIn("derive/^zh/z/", patched_char)
        self.assertIn("  navigator/bindings/Left: left_by_char", patched_char)
        self.assertIn("  navigator/bindings/Right: right_by_char", patched_char)
        self.assertIn("  navigator/bindings/Shift+Left: left_by_syllable", patched_char)
        self.assertIn("  navigator/bindings/Shift+Right: right_by_syllable", patched_char)

        # Idempotent re-application
        self.assertEqual(patch_rime_navigator_custom(patched_char, mode="char"), patched_char)

        # Toggle to syllable and back without duplicating keys
        patched_syl = patch_rime_navigator_custom(patched_char, mode="syllable")
        self.assertEqual(patched_syl.count("navigator/bindings/Left:"), 1)
        self.assertIn("  navigator/bindings/Left: left_by_syllable", patched_syl)
        self.assertIn("  navigator/bindings/Shift+Left: left_by_char", patched_syl)
        self.assertIn("derive/^zh/z/", patched_syl)

    def test_combined_tune_cursor_nav_and_fuzzy_merge_atomically(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            home = Path(td)
            rdir = _seed_rime_ice(home, rime_version="1.10.0")
            snap = _make_fcitx5_rime_snapshot(home)
            actions = plan_tune_actions(snap, schema="flypy", cursor_nav="char", fuzzy="zh-z")
            flypy_actions = [a for a in actions if a.target_path == rdir / "double_pinyin_flypy.custom.yaml"]
            self.assertEqual(len(flypy_actions), 1)
            body = flypy_actions[0].new_content
            self.assertIn("navigator/bindings/Left: left_by_char", body)
            self.assertIn("speller/algebra/+:", body)
            self.assertIn("derive/^zh/z/", body)

    def test_ime036_and_ime037_diagnose_fix_readback_and_rollback(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            home = Path(td)
            rdir = _seed_rime_ice(home, rime_version="1.10.0")
            snap = _make_fcitx5_rime_snapshot(home)

            findings = run_diagnostics(snap)
            codes = {f.code for f in findings}
            self.assertIn("IME036", codes)
            self.assertIn("IME037", codes)

            actions = plan_fixes(snap)
            ids = {a.action_id for a in actions}
            self.assertIn("rime:cursor-nav-rime_ice", ids)
            self.assertIn("behavior:rime-preedit-popup", ids)

            bid, _, written = apply_fixes(actions, home_dir=home, tag="test-v0370")
            self.assertGreaterEqual(len(written), 2)
            self.assertTrue((rdir / "rime_ice.custom.yaml").is_file())
            self.assertTrue((home / ".config/fcitx5/conf/rime.conf").is_file())

            # Second pass is cleanly idempotent and diagnostics clear both IME036 & IME037
            self.assertEqual(plan_fixes(snap), [])
            after_codes = {f.code for f in run_diagnostics(snap)}
            self.assertNotIn("IME036", after_codes)
            self.assertNotIn("IME037", after_codes)

            # Real on-disk settings readback reflects both changes
            settings = read_current_settings(snap)
            self.assertEqual(settings["cursor_nav"], "char")
            self.assertEqual(settings["preedit_mode"], "none")
            self.assertIn(
                "PreeditCursorPositionAtBeginning=False",
                (home / ".config/fcitx5/conf/rime.conf").read_text(encoding="utf-8"),
            )

            # Quoted PreeditMode saved by fcitx5-configtool also reads back cleanly
            (home / ".config/fcitx5/conf/rime.conf").write_text('PreeditMode="Do not show"\n', encoding="utf-8")
            self.assertEqual(read_current_settings(snap)["preedit_mode"], "none")

            # Respect explicit user PreeditMode=Composing text (IME037 stays silent)
            (home / ".config/fcitx5/conf/rime.conf").write_text("PreeditMode=Composing text\n", encoding="utf-8")
            self.assertNotIn("IME037", {f.code for f in run_diagnostics(snap)})
            self.assertEqual(plan_fixes(snap), [])

            # Lossless rollback restores pre-fix state
            restore_backup(bid, home_dir=home)
            self.assertFalse((rdir / "rime_ice.custom.yaml").exists())
            self.assertFalse((home / ".config/fcitx5/conf/rime.conf").exists())
            self.assertEqual(read_current_settings(snap)["cursor_nav"], "")

    def test_webui_api_cursor_nav_tune_and_rime_category_fix(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            home = Path(td)
            rdir = _seed_rime_ice(home, rime_version="1.10.0")
            probe = _Fcitx5RimeStubProbe(home)
            server, _token = create_ui_server(probe, host="127.0.0.1", port=0, lang="zh")
            port = server.server_address[1]
            th = threading.Thread(target=server.serve_forever, daemon=True)
            th.start()
            try:
                base = f"http://127.0.0.1:{port}"
                hdrs = {"Content-Type": "application/json", "X-IMEDOC-Token": _token}

                # 1. Per-category fix for "rime" fixes ONLY IME036, leaving rime.conf untouched
                req = urllib.request.Request(
                    f"{base}/api/fix/apply",
                    data=json.dumps({"category": "rime"}).encode("utf-8"),
                    headers=hdrs,
                    method="POST",
                )
                with urllib.request.urlopen(req, timeout=5) as resp:
                    res = json.loads(resp.read().decode("utf-8"))
                self.assertEqual(res["written_count"], 1)
                self.assertTrue((rdir / "rime_ice.custom.yaml").is_file())
                self.assertFalse((home / ".config/fcitx5/conf/rime.conf").exists())

                # 2. /api/tune/apply toggles cursor_nav to syllable and /api/status reads it back
                req2 = urllib.request.Request(
                    f"{base}/api/tune/apply",
                    data=json.dumps({"cursor_nav": "syllable"}).encode("utf-8"),
                    headers=hdrs,
                    method="POST",
                )
                with urllib.request.urlopen(req2, timeout=5) as resp:
                    res2 = json.loads(resp.read().decode("utf-8"))
                self.assertEqual(res2["written_count"], 1)

                with urllib.request.urlopen(f"{base}/api/status", timeout=5) as resp:
                    st = json.loads(resp.read().decode("utf-8"))
                self.assertEqual(st["settings"]["cursor_nav"], "syllable")
            finally:
                server.shutdown()
                server.server_close()

    def test_infer_fcitx5_addons_and_live_deploy_targets(self) -> None:
        home = Path("/home/demo")
        addons, deploy = infer_fcitx5_addons_from_paths(
            [
                home / ".config/fcitx5/conf/rime.conf",
                home / ".config/fcitx5/conf/classicui.conf",
                home / ".config/fcitx5/conf/punctuation.conf",
                home / ".local/share/fcitx5/themes/imedoc-wechat-light/theme.conf",
                home / ".local/share/fcitx5/rime/rime_ice.custom.yaml",
            ]
        )
        self.assertEqual(addons, {"rime", "classicui", "punctuation"})
        self.assertTrue(deploy)

    def test_v0372_audit_regressions(self) -> None:
        from imedoc.status import _read_active_fcitx5_theme
        from imedoc.themes import plan_theme_actions
        from imedoc.tuner import patch_classicui_conf

        # 1. app.js pollSetupJob handles backend "succeeded" status & applyTuneInstant refreshes doctor
        js = (Path(__file__).resolve().parents[1] / "src/imedoc/ui_assets/app.js").read_text(encoding="utf-8")
        self.assertIn('job.status === "succeeded"', js)
        self.assertIn("Promise.all([loadStatus(), loadDoctor()])", js)

        # 2. Theme apply sets UseAccentColor=False and does NOT clobber PerScreenDPI=False
        with tempfile.TemporaryDirectory() as td:
            home = Path(td)
            cui = home / ".config/fcitx5/conf/classicui.conf"
            cui.parent.mkdir(parents=True, exist_ok=True)
            cui.write_text('PerScreenDPI=False\nTheme="imedoc-wechat-light"\n', encoding="utf-8")
            self.assertEqual(_read_active_fcitx5_theme(home), "imedoc-wechat-light")

            snap = _make_fcitx5_rime_snapshot(home)
            _, acts = plan_theme_actions(snap, "macos-light")
            cui_act = next(a for a in acts if a.target_path == cui)
            self.assertIn("PerScreenDPI=False", cui_act.new_content)
            self.assertIn("UseAccentColor=False", cui_act.new_content)
            self.assertIn("DarkTheme=imedoc-macos-light", cui_act.new_content)

            # 3. patch_classicui_conf sets both Theme & DarkTheme
            patched = patch_classicui_conf(None, theme="imedoc-nord-dark")
            self.assertIn("Theme=imedoc-nord-dark", patched)
            self.assertIn("DarkTheme=imedoc-nord-dark", patched)

            # 4. read_current_settings maps rime_frost_double_pinyin_flypy & PinyinJiajia / GB Standard
            rdir = home / ".local/share/fcitx5/rime"
            rdir.mkdir(parents=True, exist_ok=True)
            (rdir / "rime_frost.schema.yaml").write_text("schema:\n  schema_id: rime_frost\n", encoding="utf-8")
            (rdir / "default.custom.yaml").write_text(
                "patch:\n  schema_list:\n    - schema: rime_frost_double_pinyin_flypy\n",
                encoding="utf-8",
            )
            self.assertEqual(read_current_settings(snap)["schema"], "flypy")

            shutil.rmtree(rdir)
            py_conf = home / ".config/fcitx5/conf/pinyin.conf"
            py_conf.write_text('ShuangpinProfile="GB Standard"\n', encoding="utf-8")
            self.assertEqual(read_current_settings(snap)["schema"], "gbpy")
            py_conf.write_text("ShuangpinProfile=PinyinJiajia\n", encoding="utf-8")
            self.assertEqual(read_current_settings(snap)["schema"], "jiajia")

    def test_cli_tune_cursor_nav_dry_run(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            home = Path(td)
            _seed_rime_ice(home, rime_version="1.10.0")
            env = dict(os.environ)
            env["PYTHONPATH"] = str(Path(__file__).resolve().parents[1] / "src")
            cp = subprocess.run(
                [sys.executable, "-m", "imedoc", "--home", str(home), "tune", "--cursor-nav", "char", "--dry-run"],
                capture_output=True,
                text=True,
                env=env,
                check=False,
            )
            self.assertEqual(cp.returncode, 0, msg=cp.stderr)
            self.assertIn("left_by_char", cp.stdout)

    def test_live_librime_char_cursor_edit_in_subprocess(self) -> None:
        librime_so = Path("/usr/lib/x86_64-linux-gnu/librime.so.1")
        host_rime_ice = Path.home() / ".local/share/fcitx5/rime/rime_ice.schema.yaml"
        if not (librime_so.is_file() and host_rime_ice.is_file() and shutil.which("rime_deployer")):
            self.skipTest("Requires host librime.so.1, rime_deployer, and rime-ice data")

        script = r"""
import ctypes, shutil, subprocess, sys, tempfile
from pathlib import Path
from imedoc.tuner import patch_rime_navigator_custom

src_rime = Path.home() / ".local/share/fcitx5/rime"
with tempfile.TemporaryDirectory() as td:
    udir = Path(td) / "rime"
    shutil.copytree(src_rime, udir, ignore=shutil.ignore_patterns(".git", "*.userdb", "sync"))
    custom = udir / "rime_ice.custom.yaml"
    orig = custom.read_text(encoding="utf-8", errors="replace") if custom.is_file() else None
    custom.write_text(patch_rime_navigator_custom(orig, mode="char"), encoding="utf-8")
    bdir = udir / "build"
    bdir.mkdir(exist_ok=True)
    dep = subprocess.run(
        ["rime_deployer", "--build", str(udir), "/usr/share/rime-data", str(bdir)],
        capture_output=True, text=True, check=False,
    )
    assert dep.returncode == 0, dep.stderr

    lib = ctypes.CDLL("/usr/lib/x86_64-linux-gnu/librime.so.1")
    class RimeTraits(ctypes.Structure):
        _fields_ = [
            ("data_size", ctypes.c_int),
            ("shared_data_dir", ctypes.c_char_p),
            ("user_data_dir", ctypes.c_char_p),
            ("distribution_name", ctypes.c_char_p),
            ("distribution_code_name", ctypes.c_char_p),
            ("distribution_version", ctypes.c_char_p),
            ("app_name", ctypes.c_char_p),
            ("modules", ctypes.POINTER(ctypes.c_char_p)),
            ("min_log_level", ctypes.c_int),
            ("log_dir", ctypes.c_char_p),
            ("prebuilt_data_dir", ctypes.c_char_p),
            ("staging_dir", ctypes.c_char_p),
        ]
    class RimeComposition(ctypes.Structure):
        _fields_ = [
            ("length", ctypes.c_int),
            ("cursor_pos", ctypes.c_int),
            ("sel_start", ctypes.c_int),
            ("sel_end", ctypes.c_int),
            ("preedit", ctypes.c_char_p),
        ]
    class RimeCandidate(ctypes.Structure):
        _fields_ = [("text", ctypes.c_char_p), ("comment", ctypes.c_char_p), ("reserved", ctypes.c_void_p)]
    class RimeMenu(ctypes.Structure):
        _fields_ = [
            ("page_size", ctypes.c_int),
            ("page_no", ctypes.c_int),
            ("is_last_page", ctypes.c_int),
            ("highlighted_candidate_index", ctypes.c_int),
            ("num_candidates", ctypes.c_int),
            ("candidates", ctypes.POINTER(RimeCandidate)),
            ("select_keys", ctypes.c_char_p),
        ]
    class RimeContext(ctypes.Structure):
        _fields_ = [
            ("data_size", ctypes.c_int),
            ("composition", RimeComposition),
            ("menu", RimeMenu),
            ("commit_text_preview", ctypes.c_char_p),
            ("select_labels", ctypes.POINTER(ctypes.c_char_p)),
        ]
    traits = RimeTraits()
    traits.data_size = ctypes.sizeof(RimeTraits) - ctypes.sizeof(ctypes.c_int)
    traits.shared_data_dir = b"/usr/share/rime-data"
    traits.user_data_dir = str(udir).encode()
    traits.prebuilt_data_dir = str(bdir).encode()
    traits.staging_dir = str(bdir).encode()
    traits.distribution_name = b"imedoc-test"
    traits.distribution_code_name = b"imedoc-test"
    traits.distribution_version = b"0.37.0"
    traits.app_name = b"rime.imedoc-test"
    traits.min_log_level = 3
    lib.RimeSetup(ctypes.byref(traits))
    lib.RimeInitialize(ctypes.byref(traits))
    lib.RimeCreateSession.restype = ctypes.c_size_t
    sid = lib.RimeCreateSession()
    lib.RimeSelectSchema(ctypes.c_size_t(sid), b"rime_ice")
    for ch in "weishenm":
        lib.RimeProcessKey(ctypes.c_size_t(sid), ord(ch), 0)
    # Move Left 4 times inside "wei shen m", then press BackSpace to delete 's'
    for _ in range(4):
        lib.RimeProcessKey(ctypes.c_size_t(sid), 0xFF51, 0)  # Left
    lib.RimeProcessKey(ctypes.c_size_t(sid), 0xFF08, 0)      # BackSpace
    ctx = RimeContext()
    ctx.data_size = ctypes.sizeof(RimeContext) - ctypes.sizeof(ctypes.c_int)
    lib.RimeGetContext(ctypes.c_size_t(sid), ctypes.byref(ctx))
    preedit = (ctx.composition.preedit or b"").decode("utf-8", errors="replace").replace(" ", "")
    lib.RimeFreeContext(ctypes.byref(ctx))
    lib.RimeDestroySession(ctypes.c_size_t(sid))
    lib.RimeFinalize()
    assert preedit == "weihenm", f"Expected 'weihenm', got {preedit!r}"
"""
        env = dict(os.environ)
        env["PYTHONPATH"] = str(Path(__file__).resolve().parents[1] / "src")
        cp = subprocess.run([sys.executable, "-c", script], capture_output=True, text=True, env=env, check=False)
        self.assertEqual(cp.returncode, 0, msg=f"STDOUT:\n{cp.stdout}\nSTDERR:\n{cp.stderr}")


if __name__ == "__main__":
    unittest.main()
