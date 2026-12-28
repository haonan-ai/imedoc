"""Unit tests for imedoc v0.10.0: KDE plasma-workspace/env, UWSM env, and offline HTML report."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from imedoc.doctor import render_doctor_html, run_diagnostics
from imedoc.models import SystemSnapshot
from imedoc.probe import SystemProbe


class ImedocV0100Tests(unittest.TestCase):
    def test_scans_kde_plasma_workspace_env_and_uwsm_env(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "root"
            home = Path(tmp) / "home"
            (root / "etc").mkdir(parents=True)
            (home / ".config/plasma-workspace/env").mkdir(parents=True)
            (home / ".config/uwsm").mkdir(parents=True)
            (root / "etc/os-release").write_text('ID=cachyos\nID_LIKE=arch\nPRETTY_NAME="CachyOS"\n', encoding="utf-8")
            (home / ".config/plasma-workspace/env/ime.sh").write_text(
                "export QT_IM_MODULE=fcitx5\n", encoding="utf-8"
            )
            (home / ".config/uwsm/env-hyprland").write_text(
                "export GLFW_IM_MODULE=fcitx\n", encoding="utf-8"
            )
            snap = SystemProbe(root_dir=root, home_dir=home, run_cmd=lambda _c: (1, "")).collect()
            codes = {f.code for f in run_diagnostics(snap)}
            self.assertIn("IME006", codes)
            self.assertIn("IME021", codes)

    def test_html_report_escapes_xss_and_sets_csp(self) -> None:
        snap = SystemSnapshot(os_name='Ubuntu <script>alert("x")</script>', desktop="gnome", session_type="wayland")
        html_out = render_doctor_html(snap, run_diagnostics(snap), lang="zh")
        self.assertIn("default-src 'none'", html_out)
        self.assertNotIn("<script>alert(", html_out)
        self.assertIn("&lt;script&gt;", html_out)

    def test_v0110_ime022_kde_plasma6_wayland_legacy_global_im_modules(self) -> None:
        snap = SystemSnapshot(
            desktop="kde",
            session_type="wayland",
            im_config_active="fcitx5",
            kde_kwinrc_exists=True,
            kde_wayland_im="/usr/share/applications/fcitx5-wayland-launcher.desktop",
            process_env={"GTK_IM_MODULE": "fcitx", "QT_IM_MODULE": "fcitx", "XMODIFIERS": "@im=fcitx"},
        )
        codes = {f.code for f in run_diagnostics(snap)}
        self.assertIn("IME022", codes)

        # Clean Plasma 6 Wayland env (only XMODIFIERS + QT_IM_MODULES) should NOT trigger IME022
        snap_clean = SystemSnapshot(
            desktop="kde",
            session_type="wayland",
            im_config_active="fcitx5",
            kde_kwinrc_exists=True,
            kde_wayland_im="/usr/share/applications/fcitx5-wayland-launcher.desktop",
            process_env={"XMODIFIERS": "@im=fcitx", "QT_IM_MODULES": "wayland;fcitx;ibus"},
        )
        self.assertNotIn("IME022", {f.code for f in run_diagnostics(snap_clean)})


if __name__ == "__main__":
    unittest.main()
