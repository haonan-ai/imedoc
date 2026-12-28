"""Tests for imedoc v0.12.0: IME023 (Rime *.custom.yaml pitfalls) & IME024 (SDL_IM_MODULE=fcitx5)."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from imedoc.doctor import run_diagnostics
from imedoc.models import SystemSnapshot
from imedoc.probe import SystemProbe


class TestV0120RimeYamlAndSdl(unittest.TestCase):
    def test_ime023_detects_tab_indent_and_missing_patch_in_rime_custom_yaml(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td) / "root"
            home = Path(td) / "home"
            (root / "etc").mkdir(parents=True)
            rime_dir = home / ".local/share/fcitx5/rime"
            rime_dir.mkdir(parents=True)
            (rime_dir / "default.custom.yaml").write_text(
                "schema_list:\n\t- schema: rime_ice\n",
                encoding="utf-8",
            )
            snap = SystemProbe(root_dir=root, home_dir=home, run_cmd=lambda _c: (1, "")).collect()
            ime023 = [f for f in run_diagnostics(snap) if f.code == "IME023"]
            self.assertEqual(len(ime023), 1)
            self.assertIn("TAB indentation", ime023[0].title_en)
            self.assertIn("missing top-level `patch:`", ime023[0].title_en)

            (rime_dir / "default.custom.yaml").write_text(
                "patch:\n  schema_list:\n    - schema: rime_ice\n",
                encoding="utf-8",
            )
            snap_ok = SystemProbe(root_dir=root, home_dir=home, run_cmd=lambda _c: (1, "")).collect()
            self.assertNotIn("IME023", {f.code for f in run_diagnostics(snap_ok)})

    def test_ime024_detects_invalid_sdl_im_module_fcitx5(self) -> None:
        snap_bad = SystemSnapshot(
            desktop="kde",
            session_type="wayland",
            im_config_active="fcitx5",
            process_env={"SDL_IM_MODULE": "fcitx5"},
        )
        self.assertIn("IME024", {f.code for f in run_diagnostics(snap_bad)})

        snap_ok = SystemSnapshot(
            desktop="kde",
            session_type="wayland",
            im_config_active="fcitx5",
            process_env={"SDL_IM_MODULE": "fcitx"},
        )
        self.assertNotIn("IME024", {f.code for f in run_diagnostics(snap_ok)})


if __name__ == "__main__":
    unittest.main()
