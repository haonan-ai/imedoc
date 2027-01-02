"""Tests for v0.30.0: Fcitx5 preedit anti-flicker, smart half-width punctuation, cloud pinyin, and Pinyin parity."""

from __future__ import annotations

import json
import tempfile
import threading
import unittest
import urllib.request
from pathlib import Path

from imedoc.backup import restore_backup
from imedoc.cli import main
from imedoc.fixer import apply_fixes
from imedoc.models import PackageStatus, SystemSnapshot
from imedoc.tuner import (
    patch_fcitx5_cloudpinyin_conf,
    patch_fcitx5_pinyin_conf,
    patch_fcitx5_punctuation_conf,
    patch_fcitx5_rime_conf,
    plan_tune_actions,
)
from imedoc.webui import create_ui_server
from tests.fixtures import make_ubuntu_probe


class TestFcitx5DailyDriverTuner(unittest.TestCase):
    def test_patch_rime_pinyin_punctuation_and_cloudpinyin_configs_losslessly(self) -> None:
        # rime.conf preserves unrelated user keys
        rc = patch_fcitx5_rime_conf("InputState=Program\n", preedit_mode="none")
        self.assertIn("InputState=Program", rc)
        self.assertIn("PreeditMode=Do not show", rc)
        self.assertIn("PreeditCursorPositionAtBeginning=False", rc)

        # pinyin.conf preserves existing [Fuzzy] and custom keys when updating top-level + [Fuzzy]
        py_orig = "SpellEnabled=True\n\n[Fuzzy]\nVE_UE=True\n"
        py_new = patch_fcitx5_pinyin_conf(
            py_orig,
            page_size=7,
            shuangpin_profile="Xiaohe",
            preedit_mode="none",
            cloud_pinyin_enabled=True,
            fuzzy_pairs=["zh-z", "l-n"],
        )
        self.assertIn("SpellEnabled=True", py_new)
        self.assertIn("PageSize=7", py_new)
        self.assertIn("ShuangpinProfile=Xiaohe", py_new)
        self.assertIn("PreeditMode=Do not show", py_new)
        self.assertIn("CloudPinyinEnabled=True", py_new)
        self.assertIn("VE_UE=True", py_new)
        self.assertIn("Z_ZH=True", py_new)
        self.assertIn("L_N=True", py_new)
        self.assertIn("F_H=False", py_new)

        # punctuation.conf & cloudpinyin.conf
        pc = patch_fcitx5_punctuation_conf("Enabled=True\n", half_width_after_latin_or_number=True)
        self.assertIn("Enabled=True", pc)
        self.assertIn("HalfWidthPuncAfterLetterOrNumber=True", pc)

        cp = patch_fcitx5_cloudpinyin_conf("MinimumPinyinLength=4\n", backend="baidu")
        self.assertIn("MinimumPinyinLength=4", cp)
        self.assertIn("Backend=Baidu", cp)

    def test_plan_tune_actions_cli_webui_and_rollback(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            home = Path(td)
            (home / ".local/share/fcitx5/rime").mkdir(parents=True)
            snap = SystemSnapshot(
                os_id="ubuntu",
                desktop="kde",
                session_type="wayland",
                im_config_active="fcitx5",
                packages={
                    "fcitx5-rime": PackageStatus(name="fcitx5-rime", state="ii"),
                    "fcitx5-chinese-addons": PackageStatus(name="fcitx5-chinese-addons", state="ii"),
                },
                home_dir=home,
            )
            actions = plan_tune_actions(
                snap,
                schema="flypy",
                page_size=7,
                fuzzy="zh-z,l-n",
                preedit_mode="none",
                smart_punctuation=True,
                cloud_pinyin="baidu",
            )
            names = {a.target_path.name for a in actions}
            self.assertIn("rime.conf", names)
            self.assertIn("pinyin.conf", names)
            self.assertIn("punctuation.conf", names)
            self.assertIn("cloudpinyin.conf", names)

            bid, _, _ = apply_fixes(actions, home_dir=home, tag="daily-tune")
            self.assertIn("PreeditMode=Do not show", (home / ".config/fcitx5/conf/rime.conf").read_text(encoding="utf-8"))
            self.assertIn("ShuangpinProfile=Xiaohe", (home / ".config/fcitx5/conf/pinyin.conf").read_text(encoding="utf-8"))
            self.assertIn("HalfWidthPuncAfterLetterOrNumber=True", (home / ".config/fcitx5/conf/punctuation.conf").read_text(encoding="utf-8"))
            self.assertIn("Backend=Baidu", (home / ".config/fcitx5/conf/cloudpinyin.conf").read_text(encoding="utf-8"))

            # Idempotent re-run produces zero actions
            self.assertEqual(
                plan_tune_actions(
                    snap,
                    schema="flypy",
                    page_size=7,
                    fuzzy="zh-z,l-n",
                    preedit_mode="none",
                    smart_punctuation=True,
                    cloud_pinyin="baidu",
                ),
                [],
            )

            # Rollback removes newly created configs
            restore_backup(bid, home_dir=home, reload_runtime=False)
            self.assertFalse((home / ".config/fcitx5/conf/punctuation.conf").exists())

            # CLI + Web UI smoke
            self.assertEqual(
                main(["--home", td, "tune", "--preedit-mode", "none", "--smart-punctuation", "--cloud-pinyin", "off", "--dry-run"]),
                0,
            )

            probe, _, _ = make_ubuntu_probe(
                Path(td) / "webui_case",
                desktop="KDE",
                session="wayland",
                dpkg_lines=["ii\tfcitx5\t5.1.7", "ii\tfcitx5-rime\t5.1.5", "ii\tfcitx5-chinese-addons\t5.1.7"],
                running_comms=["fcitx5"],
                im_config_active="fcitx5",
            )
            server, token = create_ui_server(probe, host="127.0.0.1", port=0, lang="zh")
            port = server.server_address[1]
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                req = urllib.request.Request(
                    f"http://127.0.0.1:{port}/api/tune/preview",
                    data=json.dumps({"preedit_mode": "none", "smart_punctuation": True, "cloud_pinyin": "baidu"}).encode("utf-8"),
                    headers={"Content-Type": "application/json", "X-Imedoc-Token": token},
                    method="POST",
                )
                with urllib.request.urlopen(req, timeout=5) as resp:
                    res = json.loads(resp.read().decode("utf-8"))
                    self.assertIn("HalfWidthPuncAfterLetterOrNumber=True", res["diff"])
                    self.assertIn("Backend=Baidu", res["diff"])
            finally:
                server.shutdown()
                server.server_close()


if __name__ == "__main__":
    unittest.main()
