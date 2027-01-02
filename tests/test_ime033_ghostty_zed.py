"""Unit tests for IME033 — Ghostty, GTK 4 settings.ini, and Zed Wayland/X11 IME diagnostics."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from imedoc.doctor import render_doctor_report, render_doctor_sarif, run_diagnostics
from imedoc.probe import _parse_jsonc
from tests.fixtures import make_ubuntu_probe

SAMPLE_GHOSTTY_DESKTOP = """[Desktop Entry]
Type=Application
Name=Ghostty
Exec=/usr/bin/ghostty
"""

FCITX5_HEALTHY_ARGS = dict(
    dpkg_lines=[
        "ii\tfcitx5\t5.1.7",
        "ii\tfcitx5-rime\t5.1.5",
        "ii\tfcitx5-frontend-all\t5.1.7",
        "ii\tlibrime-plugin-lua\t1.10",
        "ii\tfonts-noto-cjk\t20230817",
    ],
    running_comms=["fcitx5"],
    im_config_active="fcitx5",
)

HEALTHY_FCITX5_FILES = {
    ".config/environment.d/60-imedoc.conf": "XMODIFIERS=@im=fcitx\nQT_IM_MODULE=fcitx\n",
    ".config/autostart/fcitx5.desktop": "[Desktop Entry]\nExec=fcitx5 -d\n",
    ".config/fcitx5/profile": "[Groups/0]\nName=Default\n[Groups/0/Items/0]\nName=keyboard-us\n[Groups/0/Items/1]\nName=rime\n",
    ".config/fcitx5/config": "[Behavior]\nActiveByDefault=True\nShareInputState=All\n",
}


def _snapshot_tree(root: Path) -> dict[str, bytes]:
    return {
        str(p.relative_to(root)): p.read_bytes()
        for p in sorted(root.rglob("*"))
        if p.is_file()
    }


class TestIme033GhosttyZed(unittest.TestCase):
    def test_parse_jsonc_handles_comments_trailing_commas_and_strings(self) -> None:
        raw = """
        {
          // line comment with /* marker
          "url": "https://example.com/a/*b*/,}",
          "escaped": "quote \\" // not a comment",
          /* block comment
             spanning lines */
          "terminal": {
            "env": {
              "GTK_IM_MODULE": "fcitx5", // trailing inline comment
            },
          },
        }
        """
        parsed = _parse_jsonc(raw)
        self.assertIsInstance(parsed, dict)
        self.assertEqual(parsed["url"], "https://example.com/a/*b*/,}")
        self.assertEqual(parsed["escaped"], 'quote " // not a comment')
        self.assertEqual(parsed["terminal"]["env"], {"GTK_IM_MODULE": "fcitx5"})

        # Unterminated block comment and malformed JSONC safely return None
        self.assertIsNone(_parse_jsonc('{"a": 1 /* unterminated'))
        self.assertIsNone(_parse_jsonc('{"a": [1, 2}'))

    def test_ghostty_invalid_gtk_im_module_key_and_fcitx5_token(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            probe, _, home = make_ubuntu_probe(
                Path(td),
                desktop="KDE",
                session="wayland",
                env_files={
                    **HEALTHY_FCITX5_FILES,
                    ".config/ghostty/config": "# gtk-im-module = ibus\ngtk-im-module = fcitx5\n",
                },
                **FCITX5_HEALTHY_ARGS,
            )
            before = _snapshot_tree(home)
            snap = probe.collect()
            findings = [f for f in run_diagnostics(snap) if f.code == "IME033"]
            self.assertEqual(_snapshot_tree(home), before)
            self.assertEqual(snap.ghostty_gtk_im_module, "fcitx5")
            self.assertEqual(len(findings), 1)
            self.assertEqual(findings[0].severity, "WARN")
            self.assertFalse(findings[0].auto_fixable)
            self.assertIn("gtk-im-module = fcitx5", findings[0].detail_en)
            self.assertIn("never `fcitx5`", findings[0].detail_en)
            self.assertIn("gtk-4.0/settings.ini", findings[0].detail_en)

            # Valid GTK token is still invalid inside Ghostty's own config file
            (home / ".config/ghostty/config").write_text("gtk-im-module = fcitx\n", encoding="utf-8")
            snap2 = probe.collect()
            findings2 = [f for f in run_diagnostics(snap2) if f.code == "IME033"]
            self.assertEqual(len(findings2), 1)
            self.assertIn("unsupported key `gtk-im-module = fcitx`", findings2[0].detail_en)
            self.assertNotIn("never `fcitx5`", findings2[0].detail_en)

            # Empty key is still rejected by Ghostty
            (home / ".config/ghostty/config").write_text("gtk-im-module =\n", encoding="utf-8")
            snap3 = probe.collect()
            self.assertEqual(snap3.ghostty_gtk_im_module, "(empty)")
            self.assertIn("IME033", {f.code for f in run_diagnostics(snap3)})

            # Commented-out key and inline '#' value semantics
            (home / ".config/ghostty/config").write_text(
                "# gtk-im-module = fcitx\nenv = GTK_IM_MODULE=fcitx5 # kept\n",
                encoding="utf-8",
            )
            snap4 = probe.collect()
            self.assertEqual(snap4.ghostty_gtk_im_module, "")
            self.assertEqual(snap4.ghostty_env_vars, {"GTK_IM_MODULE": "fcitx5 # kept"})

    def test_ghostty_env_reset_delete_and_wayland_rules(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            probe, _, home = make_ubuntu_probe(
                Path(td),
                desktop="KDE",
                session="wayland",
                env_files={
                    **HEALTHY_FCITX5_FILES,
                    ".config/ghostty/config": "\n".join(
                        [
                            "env = GTK_IM_MODULE=fcitx5",
                            "env = XMODIFIERS=@im=ibus",
                            "env =",
                            "env = GLFW_IM_MODULE=ibus",
                            "env = XMODIFIERS=@im=fcitx",
                            "env = SDL_IM_MODULE=fcitx5",
                            "env = SDL_IM_MODULE=",
                        ]
                    )
                    + "\n",
                },
                **FCITX5_HEALTHY_ARGS,
            )
            snap = probe.collect()
            self.assertEqual(snap.ghostty_env_vars, {"GLFW_IM_MODULE": "ibus", "XMODIFIERS": "@im=fcitx"})
            self.assertNotIn("IME033", {f.code for f in run_diagnostics(snap)})

            # Flag mismatched framework, bad GLFW token, and GTK_IM_MODULE=fcitx on KDE Wayland
            (home / ".config/ghostty/config").write_text(
                "env = GTK_IM_MODULE=fcitx\nenv = GLFW_IM_MODULE=fcitx\nenv = XMODIFIERS=@im=ibus\n",
                encoding="utf-8",
            )
            snap_bad = probe.collect()
            f_bad = [f for f in run_diagnostics(snap_bad) if f.code == "IME033"]
            self.assertEqual(len(f_bad), 1)
            self.assertIn("text-input-v3", f_bad[0].detail_en)
            self.assertIn("GLFW_IM_MODULE=fcitx", f_bad[0].detail_en)
            self.assertIn("XMODIFIERS=@im=ibus", f_bad[0].detail_en)

            # GTK_IM_MODULE=fcitx is valid on X11 and GNOME Wayland
            for desktop, session in (("ubuntu:GNOME", "wayland"), ("KDE", "x11")):
                probe_ok, _, _ = make_ubuntu_probe(
                    Path(td) / f"{desktop.replace(':', '_')}_{session}",
                    desktop=desktop,
                    session=session,
                    env_files={
                        **HEALTHY_FCITX5_FILES,
                        ".config/ghostty/config": "env = GTK_IM_MODULE=fcitx\nenv = XMODIFIERS=@im=fcitx\n",
                    },
                    **FCITX5_HEALTHY_ARGS,
                )
                self.assertNotIn("IME033", {f.code for f in run_diagnostics(probe_ok.collect())})

    def test_gtk4_settings_ini_gated_on_ghostty_and_session_aware(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            # No Ghostty config or desktop entry -> settings.ini does not trigger IME033
            probe_no_ghostty, _, _ = make_ubuntu_probe(
                Path(td) / "no_ghostty",
                desktop="KDE",
                session="wayland",
                env_files={
                    **HEALTHY_FCITX5_FILES,
                    ".config/gtk-4.0/settings.ini": "[Settings]\ngtk-im-module=simple\n",
                },
                **FCITX5_HEALTHY_ARGS,
            )
            self.assertNotIn("IME033", {f.code for f in run_diagnostics(probe_no_ghostty.collect())})

            # Desktop entry alone activates GTK 4 check for Ghostty
            probe_app, _, home = make_ubuntu_probe(
                Path(td) / "app_only",
                desktop="KDE",
                session="wayland",
                env_files={
                    **HEALTHY_FCITX5_FILES,
                    ".config/gtk-4.0/settings.ini": "[Settings]\ngtk-im-module=fcitx5\n",
                },
                apps={"com.mitchellh.ghostty.desktop": SAMPLE_GHOSTTY_DESKTOP},
                **FCITX5_HEALTHY_ARGS,
            )
            for bad_val, expected_substr in (
                ("fcitx5", "never `fcitx5`"),
                ("simple", "disabling CJK IME"),
                ("ibus", "conflicting with active IME `fcitx5`"),
                ("fcitx", "text-input-v3"),
            ):
                (home / ".config/gtk-4.0/settings.ini").write_text(
                    f"[Settings]\ngtk-im-module={bad_val}\n",
                    encoding="utf-8",
                )
                findings = [f for f in run_diagnostics(probe_app.collect()) if f.code == "IME033"]
                self.assertEqual(len(findings), 1, f"Expected IME033 for {bad_val}")
                self.assertIn(expected_substr, findings[0].detail_en)

            # wayland is valid on KDE Wayland
            (home / ".config/gtk-4.0/settings.ini").write_text(
                "[Settings]\ngtk-im-module=wayland\n",
                encoding="utf-8",
            )
            self.assertNotIn("IME033", {f.code for f in run_diagnostics(probe_app.collect())})

            # fcitx is valid on GNOME Wayland and X11
            for desktop, session in (("ubuntu:GNOME", "wayland"), ("KDE", "x11")):
                probe_ok, _, _ = make_ubuntu_probe(
                    Path(td) / f"gtk4_{desktop.replace(':', '_')}_{session}",
                    desktop=desktop,
                    session=session,
                    env_files={
                        **HEALTHY_FCITX5_FILES,
                        ".config/gtk-4.0/settings.ini": "[Settings]\ngtk-im-module=fcitx\n",
                    },
                    apps={"com.mitchellh.ghostty.desktop": SAMPLE_GHOSTTY_DESKTOP},
                    **FCITX5_HEALTHY_ARGS,
                )
                self.assertNotIn("IME033", {f.code for f in run_diagnostics(probe_ok.collect())})

            # IBus stack flags fcitx in GTK 4 settings.ini and Zed terminal.env
            probe_ibus, _, _ = make_ubuntu_probe(
                Path(td) / "ibus_mismatch",
                desktop="ubuntu:GNOME",
                session="wayland",
                dpkg_lines=["ii\tibus\t1.5.29", "ii\tibus-rime\t1.5.0", "ii\tfonts-noto-cjk\t20230817"],
                running_comms=["ibus-daemon"],
                im_config_active="ibus",
                env_files={
                    ".config/gtk-4.0/settings.ini": "[Settings]\ngtk-im-module=fcitx\n",
                    ".config/zed/settings.json": '{"terminal": {"env": {"XMODIFIERS": "@im=fcitx"}}}\n',
                },
                apps={"com.mitchellh.ghostty.desktop": SAMPLE_GHOSTTY_DESKTOP},
            )
            ibus_ime033 = [f for f in run_diagnostics(probe_ibus.collect()) if f.code == "IME033"]
            self.assertEqual(len(ibus_ime033), 1)
            self.assertIn("conflicting with active IME `ibus`", ibus_ime033[0].detail_en)
            self.assertIn("XMODIFIERS=@im=fcitx", ibus_ime033[0].detail_en)

    def test_zed_jsonc_terminal_env_and_report_formats(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            probe, _, home = make_ubuntu_probe(
                Path(td),
                desktop="KDE",
                session="wayland",
                env_files={
                    **HEALTHY_FCITX5_FILES,
                    ".config/zed/settings.json": """
                    {
                      // Zed JSONC settings
                      "ui_font_size": 15,
                      "terminal": {
                        "env": {
                          "FOO": "fcitx5",
                          "GTK_IM_MODULES": "fcitx",
                          "QT_IM_MODULE": "fcitx5",
                          "XMODIFIERS": "@im=ibus",
                        },
                      },
                    }
                    """,
                },
                **FCITX5_HEALTHY_ARGS,
            )
            snap = probe.collect()
            findings = run_diagnostics(snap)
            ime033 = [f for f in findings if f.code == "IME033"]
            self.assertEqual(len(ime033), 1)
            self.assertNotIn("FOO", ime033[0].detail_en)
            self.assertIn("GTK_IM_MODULES=fcitx", ime033[0].detail_en)
            self.assertIn("QT_IM_MODULE=fcitx5", ime033[0].detail_en)
            self.assertIn("XMODIFIERS=@im=ibus", ime033[0].detail_en)

            # Verify JSON (ZH) and SARIF outputs match repository schemas
            js_zh = json.loads(render_doctor_report(snap, findings, lang="zh", as_json=True))
            zh_item = next(item for item in js_zh["findings"] if item["code"] == "IME033")
            self.assertEqual(
                set(zh_item.keys()),
                {"code", "severity", "title", "detail", "suggestion", "auto_fixable", "fix_category"},
            )
            self.assertIn("Ghostty / Zed", zh_item["title"])
            self.assertIn("terminal.env", zh_item["detail"])
            self.assertFalse(zh_item["auto_fixable"])

            sarif = json.loads(render_doctor_sarif(findings, lang="en", home_dir=home))
            sarif_res = next(r for r in sarif["runs"][0]["results"] if r["ruleId"] == "IME033")
            self.assertEqual(sarif_res["level"], "warning")

            # Malformed JSONC never raises and produces no false positive
            (home / ".config/zed/settings.json").write_text("{broken jsonc", encoding="utf-8")
            self.assertEqual(probe.collect().zed_terminal_env, {})

    def test_healthy_ghostty_zed_and_gtk4_stay_ok(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            probe, _, _ = make_ubuntu_probe(
                Path(td),
                desktop="KDE",
                session="wayland",
                env_files={
                    **HEALTHY_FCITX5_FILES,
                    ".local/share/fcitx5/rime/rime_ice.schema.yaml": "schema:\n  schema_id: rime_ice\n",
                    ".config/ghostty/config": "theme = Nord\nfont-size = 13\nenv = XMODIFIERS=@im=fcitx\n",
                    ".config/gtk-4.0/settings.ini": "[Settings]\ngtk-im-module=wayland\n",
                    ".config/zed/settings.json": (
                        '{\n  // valid Zed config\n  "ui_font_size": 15,\n'
                        '  "terminal": {"env": {"XMODIFIERS": "@im=fcitx",},},\n}\n'
                    ),
                },
                **FCITX5_HEALTHY_ARGS,
            )
            findings = run_diagnostics(probe.collect())
            self.assertEqual([(f.code, f.severity) for f in findings], [("IME000", "OK")])


if __name__ == "__main__":
    unittest.main()
