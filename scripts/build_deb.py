#!/usr/bin/env python3
"""Build an architecture-independent Ubuntu/Debian package (dist/imedoc_<ver>_all.deb)."""

from __future__ import annotations

import shutil
import stat
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
from imedoc import __version__
from imedoc.desktop_entry import IMEDOC_ICON_SVG, render_desktop_entry

DIST = ROOT / "dist"


def build_deb() -> Path:
    DIST.mkdir(parents=True, exist_ok=True)
    deb_path = DIST / f"imedoc_{__version__}_all.deb"

    with tempfile.TemporaryDirectory() as td:
        pkg_root = Path(td) / "pkg"
        debian_dir = pkg_root / "DEBIAN"
        lib_dir = pkg_root / "usr/lib/imedoc/imedoc"
        bin_dir = pkg_root / "usr/bin"
        doc_dir = pkg_root / "usr/share/doc/imedoc"
        apps_dir = pkg_root / "usr/share/applications"
        icon_dir = pkg_root / "usr/share/icons/hicolor/scalable/apps"

        debian_dir.mkdir(parents=True)
        bin_dir.mkdir(parents=True)
        doc_dir.mkdir(parents=True)
        apps_dir.mkdir(parents=True)
        icon_dir.mkdir(parents=True)

        shutil.copytree(
            ROOT / "src/imedoc",
            lib_dir,
            ignore=shutil.ignore_patterns("__pycache__", "*.pyc"),
        )
        shutil.copy2(ROOT / "LICENSE", doc_dir / "copyright")
        if (ROOT / "README.md").is_file():
            shutil.copy2(ROOT / "README.md", doc_dir / "README.md")

        launcher = bin_dir / "imedoc"
        launcher.write_text(
            "#!/usr/bin/env python3\n"
            "import sys\n"
            "sys.path.insert(0, '/usr/lib/imedoc')\n"
            "from imedoc.cli import main\n"
            "raise SystemExit(main())\n",
            encoding="utf-8",
        )
        launcher.chmod(0o755)

        (icon_dir / "imedoc.svg").write_text(IMEDOC_ICON_SVG, encoding="utf-8")
        desktop_file = apps_dir / "imedoc.desktop"
        desktop_file.write_text(render_desktop_entry("/usr/bin/imedoc ui", icon_ref="imedoc"), encoding="utf-8")
        desktop_file.chmod(0o644)

        post_hook = (
            "#!/bin/sh\n"
            "set -e\n"
            "if command -v update-desktop-database >/dev/null 2>&1; then\n"
            "  update-desktop-database -q /usr/share/applications || true\n"
            "fi\n"
            "if command -v gtk-update-icon-cache >/dev/null 2>&1; then\n"
            "  gtk-update-icon-cache -q -t -f /usr/share/icons/hicolor || true\n"
            "fi\n"
        )
        for hook_name in ("postinst", "postrm"):
            hook_path = debian_dir / hook_name
            hook_path.write_text(post_hook, encoding="utf-8")
            hook_path.chmod(0o755)

        control = (
            "Package: imedoc\n"
            f"Version: {__version__}\n"
            "Section: utils\n"
            "Priority: optional\n"
            "Architecture: all\n"
            "Depends: python3 (>= 3.10)\n"
            "Maintainer: haonan-ai <100451453+haonan-ai@users.noreply.github.com>\n"
            "Homepage: https://github.com/haonan-ai/imedoc\n"
            "Description: Linux/Ubuntu CJK IME doctor, smart setup, and compatibility fixer\n"
            " Zero-dependency CLI & local Web UI that diagnoses Fcitx5/IBus/Wayland/Rime\n"
            " conflicts, installs modern open-source CJK IME stacks, patches Electron/Qt\n"
            " desktop apps via safe user-local overrides, and supports lossless rollback.\n"
        )
        (debian_dir / "control").write_text(control, encoding="utf-8")

        subprocess.run(
            ["dpkg-deb", "--build", "--root-owner-group", str(pkg_root), str(deb_path)],
            check=True,
        )
    deb_path.chmod(deb_path.stat().st_mode | stat.S_IRUSR | stat.S_IRGRP | stat.S_IROTH)
    return deb_path


if __name__ == "__main__":
    p = build_deb()
    print(f"Built deb: {p} ({p.stat().st_size} bytes)")
