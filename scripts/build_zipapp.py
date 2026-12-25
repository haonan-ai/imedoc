#!/usr/bin/env python3
"""Build a standalone single-file executable zipapp (dist/imedoc.pyz)."""

from __future__ import annotations

import shutil
import stat
import tempfile
import zipapp
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC_PKG = ROOT / "src/imedoc"
DIST = ROOT / "dist"


def build() -> Path:
    DIST.mkdir(parents=True, exist_ok=True)
    out_path = DIST / "imedoc.pyz"
    with tempfile.TemporaryDirectory() as td:
        stage = Path(td) / "app"
        shutil.copytree(
            SRC_PKG,
            stage / "imedoc",
            ignore=shutil.ignore_patterns("__pycache__", "*.pyc"),
        )
        zipapp.create_archive(
            source=stage,
            target=out_path,
            interpreter="/usr/bin/env python3",
            main="imedoc.cli:main",
            compressed=True,
        )
    out_path.chmod(out_path.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
    return out_path


if __name__ == "__main__":
    p = build()
    print(f"Built zipapp: {p} ({p.stat().st_size} bytes)")
