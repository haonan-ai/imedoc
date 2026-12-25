"""Tests for v0.2.0 features: gsettings sync, tune, grammar/schema setup, update, and expanded apps."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from imedoc.apps import match_app_rule
from imedoc.backup import restore_backup
from imedoc.doctor import run_diagnostics
from imedoc.fixer import apply_fixes
from imedoc.setup_flow import build_setup_plan
from imedoc.tuner import (
    build_rime_default_custom,
    build_rime_grammar_custom,
    compute_gnome_input_sources,
    format_gsettings_sources,
    patch_classicui_conf,
    patch_fcitx5_trigger_hotkey,
    plan_tune_actions,
    resolve_rime_schema,
)
from tests.fixtures import make_ubuntu_probe


class TestV020Features(unittest.TestCase):
    def test_ime005_only_warns_on_gnome_wayland_not_x11(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            p_x11, _, _ = make_ubuntu_probe(
                Path(td) / "x11",
                desktop="ubuntu:GNOME",
                session="x11",
                dpkg_lines=["ii\tfcitx5\t5.1.7", "ii\tfcitx5-frontend-all\t5.1.7", "ii\tfonts-noto-cjk\t1"],
                running_comms=["fcitx5"],
                im_config_active="fcitx5",
                im_config_auto="fcitx5",
                kimpanel_enabled=False,
            )
            codes_x11 = {f.code for f in run_diagnostics(p_x11.collect())}
            self.assertNotIn("IME005", codes_x11)

            p_wl, _, _ = make_ubuntu_probe(
                Path(td) / "wl",
                desktop="ubuntu:GNOME",
                session="wayland",
                dpkg_lines=["ii\tfcitx5\t5.1.7", "ii\tfcitx5-frontend-all\t5.1.7", "ii\tfonts-noto-cjk\t1"],
                running_comms=["fcitx5"],
                im_config_active="fcitx5",
                im_config_auto="fcitx5",
                kimpanel_enabled=False,
            )
            codes_wl = {f.code for f in run_diagnostics(p_wl.collect())}
            self.assertIn("IME005", codes_wl)

    def test_gnome_input_sources_ime017_and_ime018_and_compute(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            # IME017: on Fcitx5, GNOME sources still has ('ibus', 'libpinyin')
            p1, _, _ = make_ubuntu_probe(
                Path(td) / "fcitx",
                desktop="ubuntu:GNOME",
                session="x11",
                dpkg_lines=["ii\tfcitx5\t5.1.7"],
                running_comms=["fcitx5"],
                im_config_active="fcitx5",
                im_config_auto="fcitx5",
                gnome_input_sources="[('ibus', 'libpinyin'), ('xkb', 'us')]",
            )
            snap1 = p1.collect()
            self.assertEqual(snap1.gnome_input_sources, (("ibus", "libpinyin"), ("xkb", "us")))
            self.assertIn("IME017", {f.code for f in run_diagnostics(snap1)})
            cleaned = compute_gnome_input_sources(snap1.gnome_input_sources, "fcitx5")
            self.assertEqual(format_gsettings_sources(cleaned), "[('xkb', 'us')]")

            # IME018: on IBus + ibus-rime, GNOME sources missing ('ibus', 'rime')
            p2, _, _ = make_ubuntu_probe(
                Path(td) / "ibus",
                desktop="ubuntu:GNOME",
                session="wayland",
                dpkg_lines=["ii\tibus\t1.5.29", "ii\tibus-rime\t1.5.0"],
                running_comms=["ibus-daemon"],
                im_config_active="ibus",
                im_config_auto="ibus",
                gnome_input_sources="[('ibus', 'libpinyin'), ('xkb', 'us')]",
            )
            snap2 = p2.collect()
            self.assertIn("IME018", {f.code for f in run_diagnostics(snap2)})
            updated = compute_gnome_input_sources(snap2.gnome_input_sources, "ibus")
            self.assertEqual(format_gsettings_sources(updated), "[('xkb', 'us'), ('ibus', 'rime')]")

    def test_setup_with_double_pinyin_schema_and_grammar_model(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            probe, _, _ = make_ubuntu_probe(
                Path(td),
                desktop="ubuntu:GNOME",
                session="wayland",
                dpkg_lines=["ii\tibus\t1.5.29", "ii\tim-config\t0.57"],
                im_config_active="ibus",
                im_config_auto="ibus",
                gnome_input_sources="[('ibus', 'libpinyin'), ('xkb', 'us')]",
            )
            _, steps = build_setup_plan(
                probe.collect(),
                preset_id="gnome-ibus-rime",
                schema="flypy",
                with_grammar=True,
                mirror="https://ghfast.top",
            )
            kinds = [s.kind for s in steps]
            self.assertIn("rime-default-custom", kinds)
            self.assertIn("download-gram", kinds)
            self.assertIn("rime-grammar-custom", kinds)
            self.assertIn("rime-deploy", kinds)
            self.assertIn("gsettings", kinds)

            apt_step = next(s for s in steps if s.kind == "apt" and "install" in s.command)
            self.assertIn("librime-plugin-octagram", apt_step.command)

            gram_dl = next(s for s in steps if s.kind == "download-gram")
            self.assertIn("https://ghfast.top/https://github.com/amzxyz/rime-wanxiang-data/", gram_dl.command[-1])

            schema_custom = next(s for s in steps if s.kind == "rime-grammar-custom")
            self.assertTrue(schema_custom.command[1].endswith("double_pinyin_flypy.custom.yaml"))

    def test_tune_classicui_hotkey_and_rime_page_size_with_rollback(self) -> None:
        self.assertEqual(resolve_rime_schema("flypy"), "double_pinyin_flypy")
        self.assertIn("menu/page_size: 7", build_rime_default_custom("rime_ice", page_size=7))
        self.assertIn("language: wanxiang-lts-zh-hans", build_rime_grammar_custom())

        ui = patch_classicui_conf(
            "Theme=default\nVertical Candidate List=True\n",
            layout="horizontal",
            font="Noto Sans CJK SC 14",
            per_screen_dpi=True,
            theme="default-dark",
        )
        self.assertIn("Vertical Candidate List=False", ui)
        self.assertIn("PerScreenDPI=True", ui)
        self.assertIn('Font="Noto Sans CJK SC 14"', ui)
        self.assertIn("Theme=default-dark", ui)
        self.assertEqual(
            patch_classicui_conf(ui, layout="horizontal", font="Noto Sans CJK SC 14", per_screen_dpi=True, theme="default-dark"),
            ui,
        )

        cfg = patch_fcitx5_trigger_hotkey("[Behavior]\nActiveByDefault=True\n", "super+space")
        self.assertIn("[Hotkey/TriggerKeys]\n0=Super+space", cfg)
        self.assertIn("ActiveByDefault=True", cfg)

        with tempfile.TemporaryDirectory() as td:
            probe, _, home = make_ubuntu_probe(
                Path(td),
                desktop="KDE",
                session="wayland",
                dpkg_lines=["ii\tfcitx5\t5.1.7", "ii\tfcitx5-rime\t5.1.5"],
                running_comms=["fcitx5"],
                im_config_active="fcitx5",
                im_config_auto="fcitx5",
            )
            (home / ".local/share/fcitx5/rime").mkdir(parents=True)
            snap = probe.collect()
            actions = plan_tune_actions(
                snap,
                layout="horizontal",
                font="Noto Sans CJK SC 13",
                per_screen_dpi=True,
                hotkey="super+space",
                page_size=8,
                schema="mspy",
            )
            self.assertEqual(len(actions), 3)
            bid, _, _ = apply_fixes(actions, home_dir=home, refresh_desktop_db=False)
            self.assertTrue((home / ".config/fcitx5/conf/classicui.conf").is_file())
            self.assertIn("double_pinyin_mspy", (home / ".local/share/fcitx5/rime/default.custom.yaml").read_text(encoding="utf-8"))
            restore_backup(bid, home_dir=home)
            self.assertFalse((home / ".config/fcitx5/conf/classicui.conf").exists())

    def test_expanded_app_registry_matches_cn_and_dev_apps(self) -> None:
        for fname, expected_id in [
            ("qq.desktop", "qq"),
            ("bytedance-feishu.desktop", "feishu"),
            ("com.alibabainc.dingtalk.desktop", "dingtalk"),
            ("typora.desktop", "typora"),
            ("org.telegram.desktop.desktop", "telegram"),
            ("dev.zed.Zed.desktop", "zed"),
            ("antigravity.desktop", "antigravity"),
            ("com.visualstudio.code.desktop", "vscode"),
            ("com.wps.Office.desktop", "wps"),
            ("microsoft-edge.desktop", "edge"),
            ("brave-browser.desktop", "brave"),
            ("com.slack.Slack.desktop", "slack"),
        ]:
            rule = match_app_rule(fname)
            self.assertIsNotNone(rule, msg=f"Should match {fname}")
            assert rule is not None
            self.assertEqual(rule.app_id, expected_id)

    def test_zed_never_gets_ozone_flags_and_heals_stale_ozone_flags(self) -> None:
        from imedoc.apps import resolve_app_patch_spec
        from imedoc.desktop import patch_desktop_content
        from imedoc.models import InstalledApp, SystemSnapshot

        snap = SystemSnapshot(desktop="kde", session_type="wayland", im_config_active="fcitx5")
        zed_app = InstalledApp(
            app_id="zed",
            display_name="Zed Editor",
            category="native",
            desktop_filename="dev.zed.Zed.desktop",
            system_path=Path("/usr/share/applications/dev.zed.Zed.desktop"),
            user_path=None,
            active_path=Path("/usr/share/applications/dev.zed.Zed.desktop"),
        )
        spec, _, _ = resolve_app_patch_spec(zed_app, snap)
        assert spec is not None
        stale_zed = "[Desktop Entry]\nExec=/usr/libexec/zed-editor --ozone-platform-hint=auto --enable-wayland-ime %U\n"
        healed = patch_desktop_content(stale_zed, spec)
        self.assertNotIn("--ozone-platform", healed)
        self.assertNotIn("--enable-wayland-ime", healed)
        self.assertIn("XMODIFIERS=@im=fcitx", healed)

    def test_lossless_rime_tune_and_ibus_tune_and_non_us_xkb_layout(self) -> None:
        from imedoc.fixer import plan_fixes
        from imedoc.setup_flow import resolve_git_url
        from imedoc.tuner import plan_ibus_gsettings_tune

        # Domain mirror vs prefix proxy
        self.assertEqual(
            resolve_git_url("https://github.com/iDvel/rime-ice.git", "https://kkgithub.com"),
            "https://kkgithub.com/iDvel/rime-ice.git",
        )
        self.assertEqual(
            resolve_git_url("https://github.com/iDvel/rime-ice.git", "https://ghfast.top"),
            "https://ghfast.top/https://github.com/iDvel/rime-ice.git",
        )

        with tempfile.TemporaryDirectory() as td:
            # 1. Tuning --page-size 7 must NOT wipe previously pinned double_pinyin_flypy or custom keys!
            probe, _, home = make_ubuntu_probe(
                Path(td) / "fcitx",
                desktop="ubuntu:GNOME",
                session="x11",
                dpkg_lines=["ii\tfcitx5\t5.1.7", "ii\tfcitx5-rime\t5.1.5"],
                im_config_active="fcitx5",
                gnome_input_sources="[('xkb', 'gb')]",
            )
            rdir = home / ".local/share/fcitx5/rime"
            rdir.mkdir(parents=True)
            (rdir / "default.custom.yaml").write_text(
                "patch:\n  schema_list:\n    - schema: double_pinyin_flypy\n  ascii_composer/switch_key:\n    Caps_Lock: commit_code\n",
                encoding="utf-8",
            )
            snap = probe.collect()
            tune_page = plan_tune_actions(snap, page_size=7)
            self.assertEqual(len(tune_page), 1)
            self.assertIn("double_pinyin_flypy", tune_page[0].new_content)
            self.assertIn("Caps_Lock: commit_code", tune_page[0].new_content)
            self.assertIn("menu/page_size: 7", tune_page[0].new_content)

            # Non-US XKB layout ('gb') preserved when generating fcitx5/profile
            fix_acts = plan_fixes(snap, include_env=False, include_autostart=False, include_apps=False, include_behavior=False)
            prof_act = next(a for a in fix_acts if a.category == "profile")
            self.assertIn("Name=keyboard-gb", prof_act.new_content)
            self.assertIn("Default Layout=gb", prof_act.new_content)

            # 2. Ubuntu GNOME Wayland default `gnome-ibus-rime` supports `imedoc tune`!
            p_ibus, _, home_ibus = make_ubuntu_probe(
                Path(td) / "ibus",
                desktop="ubuntu:GNOME",
                session="wayland",
                dpkg_lines=["ii\tibus\t1.5.29", "ii\tibus-rime\t1.5.0"],
                im_config_active="ibus",
            )
            (home_ibus / ".config/ibus/rime").mkdir(parents=True)
            snap_ibus = p_ibus.collect()
            ibus_acts = plan_tune_actions(snap_ibus, layout="horizontal", page_size=8)
            self.assertEqual(len(ibus_acts), 2)
            layout_act = next(a for a in ibus_acts if a.action_id == "tune:ibus-rime-layout")
            self.assertIn("style/horizontal: true", layout_act.new_content)
            gs_muts = plan_ibus_gsettings_tune(snap_ibus, font="Noto Sans CJK SC 13", hotkey="super+space")
            self.assertEqual(len(gs_muts), 3)


if __name__ == "__main__":
    unittest.main()
