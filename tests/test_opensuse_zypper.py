"""Unit tests for openSUSE Tumbleweed/Leap (`zypper` / `rpm`) & `doctor --markdown`."""

from __future__ import annotations

import io
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

from imedoc.cli import main
from imedoc.doctor import render_doctor_markdown, run_diagnostics
from imedoc.probe import SystemProbe
from imedoc.setup_flow import build_setup_plan


class OpenSuseZypperTests(unittest.TestCase):
    def _make_suse_probe(
        self,
        root: Path,
        home: Path,
        rpm_output: str,
        *,
        os_id: str = "opensuse-tumbleweed",
        os_id_like: str = "opensuse suse",
        desktop: str = "KDE",
        session: str = "wayland",
        running_ps: str = "plasmashell\nfcitx5\n",
    ) -> SystemProbe:
        etc = root / "etc"
        etc.mkdir(parents=True, exist_ok=True)
        (etc / "os-release").write_text(
            f'NAME="openSUSE Tumbleweed"\n'
            f'PRETTY_NAME="openSUSE Tumbleweed"\n'
            f'ID="{os_id}"\n'
            f'ID_LIKE="{os_id_like}"\n',
            encoding="utf-8",
        )

        def fake_runner(cmd: list[str]) -> tuple[int, str]:
            if cmd[:2] == ["rpm", "-qa"]:
                return 0, rpm_output
            if cmd[0] in {"dpkg-query", "pacman", "im-config"}:
                return 127, ""
            if cmd[:2] == ["ps", "-eo"]:
                return 0, running_ps
            return 1, ""

        return SystemProbe(
            root_dir=root,
            home_dir=home,
            env={"XDG_CURRENT_DESKTOP": desktop, "XDG_SESSION_TYPE": session, "XMODIFIERS": "@im=fcitx"},
            run_cmd=fake_runner,
        )

    def test_opensuse_tumbleweed_zypper_setup_and_doctor(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "root"
            home = Path(tmp) / "home"
            home.mkdir()

            snap_fresh = self._make_suse_probe(
                root,
                home,
                "google-noto-sans-cjk-fonts\t20240730-1.1\n",
                running_ps="plasmashell\n",
            ).collect()
            self.assertEqual(snap_fresh.pkg_manager, "zypper")

            preset, steps = build_setup_plan(snap_fresh)
            self.assertEqual(preset.preset_id, "fcitx5-rime")
            zyp_steps = [s for s in steps if s.kind == "zypper"]
            self.assertEqual(len(zyp_steps), 1)
            self.assertEqual(zyp_steps[0].command[:4], ("sudo", "zypper", "install", "-y"))
            self.assertIn("fcitx5-rime", zyp_steps[0].command)
            self.assertIn("librime-lua", zyp_steps[0].command)
            self.assertNotIn("fcitx5-autostart", zyp_steps[0].command)
            self.assertNotIn("google-noto-sans-cjk-fonts", zyp_steps[0].command)
            self.assertFalse(any(s.kind in {"apt", "pacman", "dnf", "im-config"} for s in steps))

            # Missing frontends & fonts -> zypper install suggestions
            snap_missing = self._make_suse_probe(
                root,
                home,
                "fcitx5\t5.1.12-1.1\nfcitx5-rime\t5.1.10-1.1\n",
            ).collect()
            findings = {f.code: f for f in run_diagnostics(snap_missing)}
            self.assertIn("IME008", findings)
            self.assertIn("sudo zypper install fcitx5-gtk fcitx5-qt", findings["IME008"].suggestion_en)
            self.assertIn("IME011", findings)
            self.assertIn("sudo zypper install google-noto-sans-cjk-fonts", findings["IME011"].suggestion_en)

            md = render_doctor_markdown(snap_missing, list(findings.values()), lang="zh")
            self.assertIn("## imedoc Linux 输入法体检报告", md)
            self.assertIn("`zypper`", md)
            self.assertIn("| Code | Severity | Finding | Auto-Fix |", md)

    def test_cli_doctor_markdown_flag(self) -> None:
        buf = io.StringIO()
        with redirect_stdout(buf):
            rc = main(["doctor", "--markdown"])
        self.assertEqual(rc, 0)
        out = buf.getvalue()
        self.assertIn("| Code | Severity | Finding | Auto-Fix |", out)


if __name__ == "__main__":
    unittest.main()
