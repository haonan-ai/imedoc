"""Unit tests for imedoc v0.18.0 — IME032 heavy rime-ice dict detection & lossless --slim-rime-ice."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from imedoc.backup import restore_backup
from imedoc.doctor import run_diagnostics
from imedoc.fixer import apply_fixes
from imedoc.tuner import plan_tune_actions, slim_rime_ice_dict_yaml
from tests.fixtures import make_ubuntu_probe

SAMPLE_RIME_ICE_DICT = """---
name: rime_ice
version: "2026-12-01"
sort: by_weight
import_tables:
  - cn_dicts/8105
  - cn_dicts/base
  - cn_dicts/ext
  - cn_dicts/others
  - cn_dicts/tencent
...
"""


class ImedocV0180Tests(unittest.TestCase):
    def test_slim_rime_ice_dict_yaml_is_idempotent(self) -> None:
        slimmed = slim_rime_ice_dict_yaml(SAMPLE_RIME_ICE_DICT)
        self.assertIn("  - cn_dicts/8105\n", slimmed)
        self.assertIn("  - cn_dicts/base\n", slimmed)
        self.assertIn("  - cn_dicts/ext\n", slimmed)
        self.assertIn("  # [imedoc slim] - cn_dicts/others\n", slimmed)
        self.assertIn("  # [imedoc slim] - cn_dicts/tencent\n", slimmed)
        # Running twice produces zero further changes
        self.assertEqual(slim_rime_ice_dict_yaml(slimmed), slimmed)

    def test_ime032_detects_heavy_dicts_and_tune_slim_roundtrip_rollback(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            probe, _, home = make_ubuntu_probe(
                Path(td),
                desktop="KDE",
                session="wayland",
                dpkg_lines=["ii\tfcitx5\t5.1.7", "ii\tfcitx5-rime\t5.1.7"],
                running_comms=["fcitx5"],
                im_config_active="fcitx5",
            )
            rdir = home / ".local/share/fcitx5/rime"
            rdir.mkdir(parents=True)
            dict_path = rdir / "rime_ice.dict.yaml"
            dict_path.write_text(SAMPLE_RIME_ICE_DICT, encoding="utf-8")

            snap = probe.collect()
            findings = run_diagnostics(snap)
            self.assertIn("IME032", {f.code for f in findings})

            actions = plan_tune_actions(snap, slim_rime_ice=True)
            self.assertEqual(len(actions), 1)
            self.assertEqual(actions[0].target_path, dict_path)

            backup_id, _, written = apply_fixes(actions, home_dir=home, tag="tune")
            self.assertEqual(len(written), 1)

            # After slimming, IME032 disappears and re-planning is a no-op
            snap_after = probe.collect()
            self.assertNotIn("IME032", {f.code for f in run_diagnostics(snap_after)})
            self.assertEqual(plan_tune_actions(snap_after, slim_rime_ice=True), [])

            # Lossless restore brings original dictionary back byte-for-byte
            restore_backup(backup_id, home_dir=home)
            self.assertEqual(dict_path.read_text(encoding="utf-8"), SAMPLE_RIME_ICE_DICT)


if __name__ == "__main__":
    unittest.main()
