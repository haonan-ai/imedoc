"""Unit tests for Fedora / RHEL (`dnf` / `rpm`) diagnostics, setup planning, and fixes."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from imedoc.doctor import run_diagnostics
from imedoc.fixer import plan_fixes
from imedoc.probe import SystemProbe
from imedoc.setup_flow import build_setup_plan


class FedoraDnfTests(unittest.TestCase):
    def _make_fedora_probe(
        self,
        root: Path,
        home: Path,
        rpm_output: str,
        *,
        os_id: str = "fedora",
        os_id_like: str = "",
        desktop: str = "GNOME",
        session: str = "wayland",
        running_ps: str = "systemd\ngnome-shell\nfcitx5\n",
    ) -> SystemProbe:
        etc = root / "etc"
        etc.mkdir(parents=True, exist_ok=True)
        (etc / "os-release").write_text(
            f'NAME="Fedora Linux"\n'
            f'PRETTY_NAME="Fedora Linux 42 (Workstation Edition)"\n'
            f"ID={os_id}\n"
            f"ID_LIKE={os_id_like}\n"
            f"VERSION_ID=42\n",
            encoding="utf-8",
        )
        plugins_dir = root / "usr/lib64/rime-plugins"
        plugins_dir.mkdir(parents=True, exist_ok=True)
        (plugins_dir / "librime-lua.so").write_text("", encoding="utf-8")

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

    def test_fedora_kde_wayland_dnf_setup_and_healthy_doctor(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "root"
            home = Path(tmp) / "home"
            home.mkdir()

            # Fresh Fedora KDE Plasma Wayland before installing Fcitx5
            probe_fresh = self._make_fedora_probe(
                root,
                home,
                "google-noto-sans-cjk-fonts\t20240730-1.fc42\n",
                desktop="KDE",
                running_ps="plasmashell\n",
            )
            snap_fresh = probe_fresh.collect()
            self.assertEqual(snap_fresh.os_id, "fedora")
            self.assertEqual(snap_fresh.pkg_manager, "dnf")
            self.assertEqual(snap_fresh.desktop, "kde")

            preset, steps = build_setup_plan(snap_fresh)
            self.assertEqual(preset.preset_id, "fcitx5-rime")
            dnf_steps = [s for s in steps if s.kind == "dnf"]
            self.assertEqual(len(dnf_steps), 1)
            self.assertEqual(dnf_steps[0].command[:4], ("sudo", "dnf", "install", "-y"))
            self.assertIn("fcitx5-rime", dnf_steps[0].command)
            self.assertIn("librime-lua", dnf_steps[0].command)
            self.assertIn("fcitx5-autostart", dnf_steps[0].command)
            # Already installed font filtered out; Debian im-config never scheduled
            self.assertNotIn("google-noto-sans-cjk-fonts", dnf_steps[0].command)
            self.assertFalse(any(s.kind in {"apt", "pacman", "im-config"} for s in steps))

            # Post-install healthy Fedora KDE with variable Noto CJK font & split fcitx5-gtk4/qt6
            rime_dir = home / ".local/share/fcitx5/rime"
            rime_dir.mkdir(parents=True)
            (rime_dir / "rime_ice.schema.yaml").write_text("schema:\n  schema_id: rime_ice\n", encoding="utf-8")
            (rime_dir / "rime.lua").write_text("-- lua\n", encoding="utf-8")
            (home / ".config/autostart").mkdir(parents=True)
            (home / ".config/autostart/fcitx5.desktop").write_text("[Desktop Entry]\nExec=fcitx5 -d\n", encoding="utf-8")
            (home / ".config/fcitx5").mkdir(parents=True)
            (home / ".config/fcitx5/profile").write_text(
                "[Groups/0/Items/0]\nName=keyboard-us\n[Groups/0/Items/1]\nName=rime\n",
                encoding="utf-8",
            )
            (home / ".config/fcitx5/config").write_text(
                "[Behavior]\nActiveByDefault=True\nShareInputState=All\n",
                encoding="utf-8",
            )

            installed_rpm = (
                "fcitx5\t5.1.12-1.fc42\n"
                "fcitx5-configtool\t5.1.8-1.fc42\n"
                "fcitx5-gtk4\t5.1.4-1.fc42\n"
                "fcitx5-qt6\t5.1.9-1.fc42\n"
                "fcitx5-rime\t5.1.10-1.fc42\n"
                "librime-lua\t1.13.1-1.fc42\n"
                "google-noto-sans-cjk-vf-fonts\t2.004-1.fc42\n"
            )
            snap_ready = self._make_fedora_probe(
                root,
                home,
                installed_rpm,
                desktop="KDE",
                running_ps="plasmashell\nfcitx5\n",
            ).collect()
            findings = run_diagnostics(snap_ready)
            self.assertEqual([f.code for f in findings], ["IME000"])

            # Verify Fedora derivative (Nobara / ID_LIKE=fedora) also resolves dnf & plans fixes cleanly
            apps_dir = root / "usr/share/applications"
            apps_dir.mkdir(parents=True)
            (apps_dir / "code.desktop").write_text(
                "[Desktop Entry]\nName=Code\nExec=/usr/bin/code %F\nType=Application\n",
                encoding="utf-8",
            )
            snap_nobara = self._make_fedora_probe(
                root,
                home,
                installed_rpm,
                os_id="nobara",
                os_id_like="fedora",
                desktop="KDE",
                running_ps="plasmashell\nfcitx5\n",
            ).collect()
            self.assertEqual(snap_nobara.pkg_manager, "dnf")
            actions = plan_fixes(snap_nobara)
            by_id = {a.action_id: a for a in actions}
            self.assertIn("--enable-wayland-ime", by_id["app:code.desktop"].new_content)

    def test_fedora_missing_frontends_suggests_dnf_install(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "root"
            home = Path(tmp) / "home"
            home.mkdir()
            snap = self._make_fedora_probe(
                root,
                home,
                "fcitx5\t5.1.12-1.fc42\nfcitx5-rime\t5.1.10-1.fc42\n",
                desktop="KDE",
                running_ps="plasmashell\nfcitx5\n",
            ).collect()
            findings = {f.code: f for f in run_diagnostics(snap)}
            self.assertIn("IME008", findings)
            self.assertIn("sudo dnf install fcitx5-gtk fcitx5-qt", findings["IME008"].suggestion_en)
            self.assertIn("IME011", findings)
            self.assertIn("sudo dnf install google-noto-sans-cjk-fonts", findings["IME011"].suggestion_en)


if __name__ == "__main__":
    unittest.main()
