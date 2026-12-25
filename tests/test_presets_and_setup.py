"""Tests for preset recommendation, setup planning, mirror URLs, and license notices."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from imedoc.presets import recommend_preset
from imedoc.setup_flow import build_setup_plan, render_setup_plan, resolve_git_url
from tests.fixtures import make_ubuntu_probe


class TestPresetsAndSetup(unittest.TestCase):
    def test_recommends_gnome_ibus_rime_on_ubuntu_gnome_wayland(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            probe, _, _ = make_ubuntu_probe(Path(td), desktop="ubuntu:GNOME", session="wayland")
            rec_id, _, _ = recommend_preset(probe.collect())
            self.assertEqual(rec_id, "gnome-ibus-rime")

    def test_recommends_fcitx5_rime_on_kde_wayland_and_gnome_x11(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            p_kde, _, _ = make_ubuntu_probe(Path(td) / "kde", desktop="KDE", session="wayland")
            p_x11, _, _ = make_ubuntu_probe(Path(td) / "x11", desktop="ubuntu:GNOME", session="x11")
            self.assertEqual(recommend_preset(p_kde.collect())[0], "fcitx5-rime")
            self.assertEqual(recommend_preset(p_x11.collect())[0], "fcitx5-rime")

    def test_setup_plan_filters_installed_packages_and_applies_mirror(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            probe, _, home = make_ubuntu_probe(
                Path(td),
                desktop="ubuntu:GNOME",
                session="wayland",
                dpkg_lines=["ii\tibus\t1.5.29", "ii\tim-config\t0.57"],
                im_config_active="ibus",
            )
            snap = probe.collect()
            preset, steps = build_setup_plan(snap, preset_id="gnome-ibus-rime", mirror="https://ghfast.top/")
            self.assertEqual(preset.preset_id, "gnome-ibus-rime")
            apt_install = next(s for s in steps if s.kind == "apt" and "install" in s.command)
            self.assertNotIn("ibus", apt_install.command)
            self.assertNotIn("im-config", apt_install.command)
            self.assertIn("ibus-rime", apt_install.command)
            self.assertIn("librime-plugin-lua", apt_install.command)
            # Already on ibus -> no redundant im-config step
            self.assertEqual([s for s in steps if s.kind == "im-config"], [])
            # Git clone targets ~/.config/ibus/rime with mirror prefix
            clone_step = next(s for s in steps if s.kind == "git-clone")
            self.assertIn("https://ghfast.top/https://github.com/iDvel/rime-ice.git", clone_step.command)
            self.assertEqual(clone_step.command[-1], str(home / ".config/ibus/rime"))

            rendered = render_setup_plan(preset, steps, lang="zh")
            self.assertIn("GPL-3.0", rendered)
            self.assertIn("iDvel/rime-ice", rendered)
            # Pre-compile step must be planned for Rime presets
            deploy_steps = [s for s in steps if s.kind == "rime-deploy"]
            self.assertEqual(len(deploy_steps), 1)
            self.assertIn("rime_deployer", deploy_steps[0].command)

    def test_setup_plan_purges_residual_fcitx4_and_skips_already_cloned_rime(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            probe, _, home = make_ubuntu_probe(
                Path(td),
                desktop="KDE",
                session="wayland",
                dpkg_lines=["rc\tfcitx-bin\t1:4.2.9.9", "ii\tfcitx5\t5.1.7"],
                im_config_active="fcitx5",
                im_config_auto="fcitx5",
            )
            rime_dir = home / ".local/share/fcitx5/rime"
            rime_dir.mkdir(parents=True)
            (rime_dir / "rime_ice.schema.yaml").write_text("schema:\n", encoding="utf-8")

            _, steps = build_setup_plan(probe.collect(), preset_id="fcitx5-rime")
            purge = [s for s in steps if s.kind == "apt" and "purge" in s.command]
            self.assertEqual(len(purge), 1)
            self.assertIn("fcitx-bin", purge[0].command)
            # Already cloned rime-ice -> must NOT re-clone, pins Full Pinyin & compiles
            self.assertEqual([s for s in steps if s.kind == "git-clone"], [])
            self.assertEqual(len([s for s in steps if s.kind == "rime-default-custom"]), 1)
            self.assertEqual(len([s for s in steps if s.kind == "rime-deploy"]), 1)

            # With --all-schemas, must NOT write default.custom.yaml
            _, steps_all = build_setup_plan(probe.collect(), preset_id="fcitx5-rime", all_schemas=True)
            self.assertEqual([s for s in steps_all if s.kind == "rime-default-custom"], [])

    def test_resolve_git_url(self) -> None:
        url = "https://github.com/amzxyz/rime_wanxiang.git"
        self.assertEqual(resolve_git_url(url, None), url)
        self.assertEqual(resolve_git_url(url, "https://mirror.example/"), f"https://mirror.example/{url}")


if __name__ == "__main__":
    unittest.main()
