"""Unit tests for v0.6.0: plural IM env vars, Flatpak overrides, Bottles IME passthrough, and openSUSE probe routing."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from imedoc.doctor import run_diagnostics
from imedoc.fixer import apply_fixes, plan_fixes
from imedoc.probe import SystemProbe, parse_bottle_yml_env, parse_flatpak_override_file


class PluralEnvAndBottlesTests(unittest.TestCase):
    def _make_probe(
        self,
        root: Path,
        home: Path,
        *,
        os_id: str = "arch",
        os_id_like: str = "",
        desktop: str = "KDE",
        session: str = "wayland",
        extra_env: dict[str, str] | None = None,
        called_cmds: list[list[str]] | None = None,
    ) -> SystemProbe:
        etc = root / "etc"
        etc.mkdir(parents=True, exist_ok=True)
        (etc / "os-release").write_text(
            f'NAME="{os_id}"\nPRETTY_NAME="{os_id}"\nID="{os_id}"\nID_LIKE="{os_id_like}"\n',
            encoding="utf-8",
        )

        def fake_runner(cmd: list[str]) -> tuple[int, str]:
            if called_cmds is not None:
                called_cmds.append(cmd)
            if cmd[:2] == ["pacman", "-Q"]:
                return 0, "fcitx5 5.1.12-1\nfcitx5-gtk 5.1.3-1\nfcitx5-qt 5.1.9-1\nfcitx5-rime 5.1.10-1\nlibrime 1.11.2-1\nnoto-fonts-cjk 20230817-2\n"
            if cmd[:2] == ["rpm", "-qa"]:
                return 0, "fcitx5\t5.1.12-1.1\nfcitx5-gtk\t5.1.3-1.1\nfcitx5-qt\t5.1.9-1.1\nfcitx5-rime\t5.1.10-1.1\nlibrime-lua\t1.11.2-1.1\ngoogle-noto-sans-cjk-fonts\t20240730-1.1\n"
            if cmd[:2] == ["ps", "-eo"]:
                return 0, "plasmashell\nfcitx5\n"
            return 127, ""

        env = {"XDG_CURRENT_DESKTOP": desktop, "XDG_SESSION_TYPE": session, "XMODIFIERS": "@im=fcitx"}
        if extra_env:
            env.update(extra_env)
        return SystemProbe(root_dir=root, home_dir=home, env=env, run_cmd=fake_runner)

    def test_plural_qt_im_modules_fcitx5_and_bad_separator_and_gtk_plural(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "root"
            home = Path(tmp) / "home"
            env_d = home / ".config/environment.d"
            env_d.mkdir(parents=True)
            env_file = env_d / "50-custom.conf"
            env_file.write_text(
                'QT_IM_MODULES="wayland:fcitx5"\nGTK_IM_MODULES="wayland;fcitx"\nXMODIFIERS=@im=fcitx\n',
                encoding="utf-8",
            )

            snap = self._make_probe(root, home).collect()
            findings = [f for f in run_diagnostics(snap) if f.code == "IME006"]
            titles = "\n".join(f.title_en for f in findings)
            self.assertIn("Invalid `fcitx5` value", titles)
            self.assertIn("Plural `GTK_IM_MODULES` is ignored", titles)
            self.assertIn("invalid separator", titles)

            actions = plan_fixes(snap, include_autostart=False, include_apps=False, include_profile=False, include_behavior=False)
            sanitize_acts = [a for a in actions if a.target_path == env_file]
            self.assertEqual(len(sanitize_acts), 1)
            self.assertIn('QT_IM_MODULES="wayland:fcitx"', sanitize_acts[0].new_content)
            self.assertNotIn("fcitx5", sanitize_acts[0].new_content)

    def test_flatpak_override_fcitx5_detection_and_fix(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "root"
            home = Path(tmp) / "home"
            ov_dir = home / ".local/share/flatpak/overrides"
            ov_dir.mkdir(parents=True)
            ov_file = ov_dir / "com.usebottles.bottles"
            ov_file.write_text(
                "[Context]\nshared=ipc;\n\n[Environment]\nGTK_IM_MODULE=fcitx5\nXMODIFIERS=@im=fcitx5\n",
                encoding="utf-8",
            )

            parsed = parse_flatpak_override_file(ov_file)
            self.assertEqual({o.key: o.value for o in parsed}, {"GTK_IM_MODULE": "fcitx5", "XMODIFIERS": "@im=fcitx5"})

            snap = self._make_probe(root, home).collect()
            findings = [f for f in run_diagnostics(snap) if f.code == "IME006" and f.severity == "ERROR"]
            self.assertEqual(len(findings), 1)

            actions = plan_fixes(snap, include_autostart=False, include_apps=False, include_profile=False, include_behavior=False)
            apply_fixes(actions, home_dir=home, refresh_desktop_db=False)
            fixed_text = ov_file.read_text(encoding="utf-8")
            self.assertIn("GTK_IM_MODULE=fcitx\n", fixed_text)
            self.assertIn("XMODIFIERS=@im=fcitx\n", fixed_text)
            self.assertNotIn("fcitx5", fixed_text)

    def test_bottles_ime019_missing_bad_and_healthy(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "root"
            home = Path(tmp) / "home"
            bdir = home / ".var/app/com.usebottles.bottles/data/bottles/bottles/WeWork"
            bdir.mkdir(parents=True)
            yml = bdir / "bottle.yml"

            # Case 1: missing XMODIFIERS -> WARN IME019 with flatpak override hint
            yml.write_text("Name: WeWork\nEnvironment_Variables:\n  LANG: zh_CN.UTF-8\n", encoding="utf-8")
            name, env_vars = parse_bottle_yml_env(yml)
            self.assertEqual(name, "WeWork")
            self.assertEqual(env_vars, {"LANG": "zh_CN.UTF-8"})

            snap1 = self._make_probe(root, home).collect()
            ime19_1 = [f for f in run_diagnostics(snap1) if f.code == "IME019"]
            self.assertEqual(len(ime19_1), 1)
            self.assertEqual(ime19_1[0].severity, "WARN")
            self.assertIn("flatpak override --user --env=XMODIFIERS=@im=fcitx com.usebottles.bottles", ime19_1[0].suggestion_en)

            # Case 2: invalid @im=fcitx5 inside bottle.yml -> ERROR IME019
            yml.write_text("Name: WeWork\nEnvironment_Variables:\n  XMODIFIERS: '@im=fcitx5'\n", encoding="utf-8")
            snap2 = self._make_probe(root, home).collect()
            ime19_2 = [f for f in run_diagnostics(snap2) if f.code == "IME019"]
            self.assertEqual(len(ime19_2), 1)
            self.assertEqual(ime19_2[0].severity, "ERROR")

            # Case 3: satisfied via Flatpak override -> clean (no IME019)
            yml.write_text("Name: WeWork\nEnvironment_Variables: {}\n", encoding="utf-8")
            ov_dir = home / ".local/share/flatpak/overrides"
            ov_dir.mkdir(parents=True)
            (ov_dir / "com.usebottles.bottles").write_text(
                "[Environment]\nXMODIFIERS=@im=fcitx\n",
                encoding="utf-8",
            )
            snap3 = self._make_probe(root, home).collect()
            ime19_3 = [f for f in run_diagnostics(snap3) if f.code == "IME019"]
            self.assertEqual(ime19_3, [])

    def test_opensuse_probe_routes_directly_to_rpm_without_dpkg_or_im_config(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "root"
            home = Path(tmp) / "home"
            home.mkdir()
            called: list[list[str]] = []
            snap = self._make_probe(
                root,
                home,
                os_id="opensuse-tumbleweed",
                os_id_like="opensuse suse",
                called_cmds=called,
            ).collect()
            self.assertEqual(snap.pkg_manager, "zypper")
            self.assertTrue(snap.rime_builtin_lua)
            cmd_heads = [c[0] for c in called]
            self.assertIn("rpm", cmd_heads)
            self.assertNotIn("dpkg-query", cmd_heads)
            self.assertNotIn("im-config", cmd_heads)


if __name__ == "__main__":
    unittest.main()
