"""Tests for v0.25.0: Rime fuzzy pinyin, Shift_L behavior, dict list/remove, slim-safe git update, and 40 apps."""

from __future__ import annotations

import json
import subprocess
import tempfile
import threading
import unittest
import urllib.request
from pathlib import Path

from imedoc.apps import APP_RULES, match_app_rule
from imedoc.backup import restore_backup
from imedoc.cli import main
from imedoc.dict_import import list_imported_dicts, parse_text_dict, plan_dict_import, remove_imported_dict
from imedoc.fixer import apply_fixes
from imedoc.models import SystemSnapshot
from imedoc.phrases import add_custom_phrase, list_custom_phrases, remove_custom_phrase
from imedoc.probe import SystemProbe
from imedoc.status import collect_status, render_status
from imedoc.themes import THEMES, plan_theme_actions
from imedoc.tuner import (
    parse_fuzzy_spec,
    patch_rime_default_custom,
    patch_rime_fuzzy_custom,
    plan_tune_actions,
    slim_rime_ice_dict_yaml,
    update_rime_dictionary,
)
from imedoc.webui import create_ui_server


class TestFuzzyPinyinAndShiftBehavior(unittest.TestCase):
    def test_parse_fuzzy_spec_presets_aliases_and_clear(self) -> None:
        south = parse_fuzzy_spec("south")
        self.assertIn("zh-z", south)
        self.assertIn("l-n", south)
        self.assertIn("in-ing", south)
        self.assertNotIn("f-h", south)

        self.assertEqual(parse_fuzzy_spec("z-zh,n-l,ang-an"), ["zh-z", "l-n", "an-ang"])
        self.assertEqual(parse_fuzzy_spec("none"), [])
        with self.assertRaises(ValueError):
            parse_fuzzy_spec("invalid-pair")

    def test_patch_rime_fuzzy_custom_idempotent_and_reversible(self) -> None:
        first = patch_rime_fuzzy_custom(None, ["zh-z", "l-n"])
        self.assertIn("speller/algebra/+:", first)
        self.assertIn("derive/^zh/z/", first)
        self.assertIn("derive/^l/n/", first)

        # Updating pairs replaces managed block cleanly without duplicating
        second = patch_rime_fuzzy_custom(first, ["in-ing"])
        self.assertNotIn("derive/^zh/z/", second)
        self.assertIn("derive/ing$/in/", second)
        self.assertEqual(second.count("# >>> imedoc-fuzzy"), 1)

        # Clearing removes managed block cleanly
        cleared = patch_rime_fuzzy_custom(second, [])
        self.assertNotIn("# >>> imedoc-fuzzy", cleared)
        self.assertNotIn("derive/ing$/in/", cleared)

    def test_shift_behavior_and_fuzzy_in_plan_tune_actions(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            home = Path(td)
            rdir = home / ".local/share/fcitx5/rime"
            rdir.mkdir(parents=True)
            (rdir / "default.custom.yaml").write_text(
                "patch:\n  schema_list:\n    - schema: double_pinyin_flypy\n",
                encoding="utf-8",
            )
            snap = SystemSnapshot(
                os_id="ubuntu",
                desktop="kde",
                session_type="wayland",
                im_config_active="fcitx5",
                home_dir=home,
            )
            actions = plan_tune_actions(snap, fuzzy="zh-z,l-n", shift_behavior="commit_code")
            targets = {a.target_path.name for a in actions}
            self.assertIn("default.custom.yaml", targets)
            self.assertIn("double_pinyin_flypy.custom.yaml", targets)
            self.assertIn("rime_ice.custom.yaml", targets)

            dc_action = next(a for a in actions if a.target_path.name == "default.custom.yaml")
            self.assertIn("ascii_composer/switch_key/Shift_L: commit_code", dc_action.new_content)
            # Preserves existing double_pinyin_flypy schema_list
            self.assertIn("schema: double_pinyin_flypy", dc_action.new_content)

            updated_shift = patch_rime_default_custom(dc_action.new_content, shift_behavior="noop")
            self.assertIn("ascii_composer/switch_key/Shift_L: noop", updated_shift)
            self.assertEqual(updated_shift.count("Shift_L:"), 1)


class TestDictManagerAndSlimSafeUpdate(unittest.TestCase):
    def test_dict_list_remove_and_rollback(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            home = Path(td)
            rdir = home / ".local/share/fcitx5/rime"
            rdir.mkdir(parents=True)
            snap = SystemSnapshot(os_id="ubuntu", desktop="kde", session_type="wayland", im_config_active="fcitx5", home_dir=home)

            p1 = parse_text_dict("'ce'shi 测试词 100\n", name="alpha")
            p2 = parse_text_dict("'kai'fa 开发词 200\n", name="beta")
            _, a1 = plan_dict_import(snap, p1, mode="dict")
            apply_fixes(a1, home_dir=home, tag="imp1")
            _, a2 = plan_dict_import(snap, p2, mode="dict")
            apply_fixes(a2, home_dir=home, tag="imp2")

            listed = list_imported_dicts(snap)
            self.assertEqual([d["slug"] for d in listed], ["imedoc_alpha", "imedoc_beta"])

            bid, removed = remove_imported_dict(snap, "alpha")
            self.assertEqual(removed.name, "imedoc_alpha.dict.yaml")
            self.assertEqual([d["slug"] for d in list_imported_dicts(snap)], ["imedoc_beta"])
            merged = (rdir / "imedoc_merged.dict.yaml").read_text(encoding="utf-8")
            self.assertNotIn("imedoc_alpha", merged)
            self.assertIn("imedoc_beta", merged)

            # Rollback restores removed dict
            restore_backup(bid, home_dir=home, reload_runtime=False)
            self.assertEqual([d["slug"] for d in list_imported_dicts(snap)], ["imedoc_alpha", "imedoc_beta"])

            # CLI dict list & remove smoke
            self.assertEqual(main(["--home", td, "dict", "list", "--json"]), 0)
            self.assertEqual(main(["--home", td, "dict", "remove", "beta"]), 0)
            self.assertEqual([d["slug"] for d in list_imported_dicts(snap)], ["imedoc_alpha"])

    def test_update_rime_dictionary_survives_slim_rime_ice_without_git_conflict(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            upstream = root / "upstream"
            local_rime = root / "local_rime"
            upstream.mkdir()
            env = {
                "GIT_AUTHOR_NAME": "test",
                "GIT_AUTHOR_EMAIL": "t@example.com",
                "GIT_COMMITTER_NAME": "test",
                "GIT_COMMITTER_EMAIL": "t@example.com",
            }

            def git(cwd: Path, *args: str) -> None:
                subprocess.run(["git", "-C", str(cwd), *args], check=True, capture_output=True, env=env)

            git(upstream, "init", "-b", "main")
            (upstream / "rime_ice.dict.yaml").write_text(
                "import_tables:\n  - cn_dicts/base\n  - cn_dicts/tencent\n",
                encoding="utf-8",
            )
            git(upstream, "add", ".")
            git(upstream, "commit", "-m", "init")

            subprocess.run(["git", "clone", str(upstream), str(local_rime)], check=True, capture_output=True)
            # Apply --slim-rime-ice locally (mutating tracked rime_ice.dict.yaml)
            local_dict = local_rime / "rime_ice.dict.yaml"
            local_dict.write_text(slim_rime_ice_dict_yaml(local_dict.read_text(encoding="utf-8")), encoding="utf-8")
            self.assertIn("# [imedoc slim]", local_dict.read_text(encoding="utf-8"))

            # Upstream pushes a new commit touching rime_ice.dict.yaml
            (upstream / "rime_ice.dict.yaml").write_text(
                "import_tables:\n  - cn_dicts/base\n  - cn_dicts/ext\n  - cn_dicts/tencent\n",
                encoding="utf-8",
            )
            git(upstream, "add", ".")
            git(upstream, "commit", "-m", "add ext")

            # update_rime_dictionary MUST pull cleanly without conflict AND preserve slim patch!
            logs = update_rime_dictionary(local_rime, home_dir=root)
            self.assertTrue(any("Re-applied lossless --slim-rime-ice" in line for line in logs))
            after = local_dict.read_text(encoding="utf-8")
            self.assertIn("- cn_dicts/ext", after)
            self.assertIn("# [imedoc slim] - cn_dicts/tencent", after)


class TestExpanded40AppsAndWebUIDictList(unittest.TestCase):
    def test_40_apps_registered_and_new_cn_apps_matched(self) -> None:
        self.assertGreaterEqual(len(APP_RULES), 40)
        for fname, expected_id in [
            ("org.b3log.siyuan.desktop", "siyuan"),
            ("apifox.desktop", "apifox"),
            ("postman.desktop", "postman"),
            ("bilibili.desktop", "bilibili"),
            ("yesplaymusic.desktop", "yesplaymusic"),
            ("steam.desktop", "steam"),
        ]:
            rule = match_app_rule(fname)
            self.assertIsNotNone(rule, f"Missing rule for {fname}")
            assert rule is not None
            self.assertEqual(rule.app_id, expected_id)

    def test_webui_dict_list_remove_and_fuzzy_tune_endpoints(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            home = Path(td)
            rdir = home / ".local/share/fcitx5/rime"
            rdir.mkdir(parents=True)
            probe = SystemProbe(home_dir=home, session_override="x11", desktop_override="gnome")
            server, token = create_ui_server(probe, host="127.0.0.1", port=0, lang="zh")
            port = server.server_address[1]
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                base = f"http://127.0.0.1:{port}"
                # Tune fuzzy + shift via API
                req_t = urllib.request.Request(
                    f"{base}/api/tune/apply",
                    data=json.dumps({"fuzzy": ["zh-z", "l-n"], "shift_behavior": "commit_code"}).encode("utf-8"),
                    headers={"Content-Type": "application/json", "X-Imedoc-Token": token},
                    method="POST",
                )
                with urllib.request.urlopen(req_t, timeout=5) as resp:
                    res_t = json.loads(resp.read().decode("utf-8"))
                    self.assertGreaterEqual(res_t["written_count"], 2)

                # Import, list, and remove dict via API
                req_imp = urllib.request.Request(
                    f"{base}/api/dict/import",
                    data=json.dumps({"name": "webdemo", "text": "'ce'shi 测试 50", "mode": "dict", "dry_run": False}).encode("utf-8"),
                    headers={"Content-Type": "application/json", "X-Imedoc-Token": token},
                    method="POST",
                )
                with urllib.request.urlopen(req_imp, timeout=5) as resp:
                    self.assertEqual(json.loads(resp.read().decode("utf-8"))["entry_count"], 1)

                with urllib.request.urlopen(f"{base}/api/dict/list", timeout=5) as resp:
                    dicts = json.loads(resp.read().decode("utf-8"))["dicts"]
                    self.assertEqual([d["slug"] for d in dicts], ["imedoc_webdemo"])

                req_rm = urllib.request.Request(
                    f"{base}/api/dict/remove",
                    data=json.dumps({"slug": "imedoc_webdemo"}).encode("utf-8"),
                    headers={"Content-Type": "application/json", "X-Imedoc-Token": token},
                    method="POST",
                )
                with urllib.request.urlopen(req_rm, timeout=5) as resp:
                    self.assertEqual(json.loads(resp.read().decode("utf-8"))["removed"], "imedoc_webdemo.dict.yaml")
            finally:
                server.shutdown()
                server.server_close()


class TestCustomPhrasesStatusAndSixThemes(unittest.TestCase):
    def test_custom_phrases_crud_preserves_import_blocks_and_rollback(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            home = Path(td)
            rdir = home / ".local/share/fcitx5/rime"
            rdir.mkdir(parents=True)
            cp = rdir / "custom_phrase.txt"
            cp.write_text(
                "# user header\n"
                "# >>> imedoc-import: demo\n"
                "导入词条\tdaoru\t10\n"
                "# <<< imedoc-import: demo\n",
                encoding="utf-8",
            )
            snap = SystemSnapshot(os_id="ubuntu", desktop="kde", session_type="wayland", im_config_active="fcitx5", home_dir=home)

            # Imported block entries are hidden by default so manual editing never corrupts them
            self.assertEqual(list_custom_phrases(snap), [])
            self.assertEqual(len(list_custom_phrases(snap, include_imported_blocks=True)), 1)

            bid_add, _, entry = add_custom_phrase(snap, "yx", "dev@example.com", weight=200)
            self.assertEqual(entry.code, "yx")
            self.assertEqual(entry.weight, 200)
            items = list_custom_phrases(snap)
            self.assertEqual(len(items), 1)
            self.assertEqual((items[0].code, items[0].text, items[0].weight), ("yx", "dev@example.com", 200))

            # Updating existing (text, code) pair updates weight idempotently without duplicating
            add_custom_phrase(snap, "yx", "dev@example.com", weight=300)
            items2 = list_custom_phrases(snap)
            self.assertEqual(len(items2), 1)
            self.assertEqual(items2[0].weight, 300)

            # Invalid shortcut code rejected
            with self.assertRaises(ValueError):
                add_custom_phrase(snap, "bad code!", "oops")
            with self.assertRaises(ValueError):
                add_custom_phrase(snap, "ok", "   ")

            # Removing user shortcut preserves imported block verbatim
            bid_rm, _, cnt = remove_custom_phrase(snap, "yx")
            self.assertEqual(cnt, 1)
            self.assertEqual(list_custom_phrases(snap), [])
            raw_after = cp.read_text(encoding="utf-8")
            self.assertIn("导入词条\tdaoru\t10", raw_after)

            # Rollback restores removed phrase cleanly
            restore_backup(bid_rm, home_dir=home, reload_runtime=False)
            self.assertEqual(len(list_custom_phrases(snap)), 1)
            restore_backup(bid_add, home_dir=home, reload_runtime=False)
            self.assertEqual(list_custom_phrases(snap), [])

            # CLI phrase add/list/remove smoke
            self.assertEqual(main(["--home", td, "phrase", "add", "gh", "https://github.com/haonan-ai"]), 0)
            self.assertEqual(main(["--home", td, "phrase", "list", "--json"]), 0)
            self.assertEqual(main(["--home", td, "phrase", "remove", "gh"]), 0)

    def test_webui_phrases_endpoints(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            home = Path(td)
            (home / ".local/share/fcitx5/rime").mkdir(parents=True)
            probe = SystemProbe(home_dir=home, session_override="wayland", desktop_override="kde")
            server, token = create_ui_server(probe, host="127.0.0.1", port=0, lang="zh")
            port = server.server_address[1]
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                base = f"http://127.0.0.1:{port}"
                req_add = urllib.request.Request(
                    f"{base}/api/phrases/add",
                    data=json.dumps({"code": "dz", "text": "上海市浦东新区", "weight": 150}).encode("utf-8"),
                    headers={"Content-Type": "application/json", "X-Imedoc-Token": token},
                    method="POST",
                )
                with urllib.request.urlopen(req_add, timeout=5) as resp:
                    res = json.loads(resp.read().decode("utf-8"))
                    self.assertEqual(res["phrase"]["code"], "dz")

                with urllib.request.urlopen(f"{base}/api/phrases", timeout=5) as resp:
                    listed = json.loads(resp.read().decode("utf-8"))["phrases"]
                    self.assertEqual([(p["code"], p["text"]) for p in listed], [("dz", "上海市浦东新区")])

                req_rm = urllib.request.Request(
                    f"{base}/api/phrases/remove",
                    data=json.dumps({"code": "dz", "text": "上海市浦东新区"}).encode("utf-8"),
                    headers={"Content-Type": "application/json", "X-Imedoc-Token": token},
                    method="POST",
                )
                with urllib.request.urlopen(req_rm, timeout=5) as resp:
                    self.assertEqual(json.loads(resp.read().decode("utf-8"))["removed_count"], 1)
            finally:
                server.shutdown()
                server.server_close()

    def test_status_dashboard_and_six_themes(self) -> None:
        self.assertEqual(len(THEMES), 6)
        for tid in ("catppuccin-mocha", "solarized-light"):
            self.assertIn(tid, THEMES)

        with tempfile.TemporaryDirectory() as td:
            home = Path(td)
            rdir = home / ".local/share/fcitx5/rime"
            (rdir / "build").mkdir(parents=True)
            (rdir / "rime_ice.schema.yaml").write_text("schema:\n  schema_id: rime_ice\n", encoding="utf-8")
            (rdir / "build/rime_ice.schema.yaml").write_text("schema:\n  schema_id: rime_ice\n", encoding="utf-8")
            snap = SystemSnapshot(
                os_id="ubuntu",
                os_name="Ubuntu 24.04",
                desktop="kde",
                session_type="wayland",
                im_config_active="fcitx5",
                running_daemons={"fcitx5"},
                home_dir=home,
            )
            _, theme_actions = plan_theme_actions(snap, "catppuccin-mocha", layout="horizontal")
            apply_fixes(theme_actions, home_dir=home, tag="theme-catppuccin")
            add_custom_phrase(snap, "yx", "hi@example.com")

            st = collect_status(snap, probe_live=False)
            self.assertEqual(st["fcitx5_theme"], "imedoc-catppuccin-mocha")
            self.assertEqual(st["rime"]["family"], "rime-ice")
            self.assertTrue(st["rime"]["compiled"])
            self.assertEqual(st["rime"]["custom_phrases"], 1)

            zh_out = render_status(st, lang="zh")
            en_out = render_status(st, lang="en")
            self.assertIn("imedoc-catppuccin-mocha", zh_out)
            self.assertIn("Live IME Status", en_out)
            self.assertEqual(main(["--home", td, "status", "--json"]), 0)


if __name__ == "__main__":
    unittest.main()
