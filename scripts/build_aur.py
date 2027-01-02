#!/usr/bin/env python3
"""Generate Arch/CachyOS AUR packaging files (PKGBUILD and .SRCINFO) for imedoc."""

from __future__ import annotations

import argparse
import hashlib
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
from imedoc import __version__

_SHA256_RE = re.compile(r"^[0-9a-fA-F]{64}$")


def render_pkgbuild(version: str, sha256: str = "SKIP") -> str:
    """Render an Arch Packaging Guidelines-compliant PKGBUILD for imedoc."""
    if sha256 != "SKIP" and not _SHA256_RE.match(sha256):
        raise ValueError(f"Invalid sha256 value: {sha256!r} (expected 'SKIP' or 64 hex chars).")
    return (
        "# Maintainer: haonan-ai <100451453+haonan-ai@users.noreply.github.com>\n"
        "pkgname=imedoc\n"
        f"pkgver={version}\n"
        "pkgrel=1\n"
        'pkgdesc="Zero-dependency Linux CJK IME doctor, setup wizard, theme & Sogou .scel dict importer, and local Web UI"\n'
        "arch=('any')\n"
        'url="https://github.com/haonan-ai/imedoc"\n'
        "license=('MIT')\n"
        "depends=('python>=3.10')\n"
        "makedepends=('python-build' 'python-installer' 'python-setuptools' 'python-wheel')\n"
        "optdepends=(\n"
        "  'fcitx5: Fcitx5 input method framework'\n"
        "  'fcitx5-rime: Rime engine for Fcitx5'\n"
        "  'fcitx5-chinese-addons: Built-in Fcitx5 Pinyin engine'\n"
        "  'ibus: IBus input method framework'\n"
        "  'ibus-rime: Rime engine for IBus'\n"
        ")\n"
        'source=("https://github.com/haonan-ai/imedoc/releases/download/v${pkgver}/imedoc-${pkgver}.tar.gz")\n'
        f"sha256sums=('{sha256}')\n"
        "\n"
        "build() {\n"
        '  cd "${srcdir}/${pkgname}-${pkgver}"\n'
        "  python -m build --wheel --no-isolation\n"
        "}\n"
        "\n"
        "package() {\n"
        '  cd "${srcdir}/${pkgname}-${pkgver}"\n'
        '  python -m installer --destdir="${pkgdir}" dist/*.whl\n'
        '  install -Dm644 LICENSE "${pkgdir}/usr/share/licenses/${pkgname}/LICENSE"\n'
        '  install -Dm644 assets/imedoc.svg "${pkgdir}/usr/share/icons/hicolor/scalable/apps/imedoc.svg"\n'
        '  install -dm755 "${pkgdir}/usr/share/applications"\n'
        '  PYTHONPATH=src python -c "from imedoc.desktop_entry import render_desktop_entry; '
        "print(render_desktop_entry('/usr/bin/imedoc ui', icon_ref='imedoc'), end='')\" "
        '> "${pkgdir}/usr/share/applications/imedoc.desktop"\n'
        '  chmod 644 "${pkgdir}/usr/share/applications/imedoc.desktop"\n'
        "}\n"
    )


def render_srcinfo(version: str, sha256: str = "SKIP") -> str:
    """Render a matching AUR .SRCINFO file."""
    if sha256 != "SKIP" and not _SHA256_RE.match(sha256):
        raise ValueError(f"Invalid sha256 value: {sha256!r}.")
    return (
        "pkgbase = imedoc\n"
        "\tpkgdesc = Zero-dependency Linux CJK IME doctor, setup wizard, theme & Sogou .scel dict importer, and local Web UI\n"
        f"\tpkgver = {version}\n"
        "\tpkgrel = 1\n"
        "\turl = https://github.com/haonan-ai/imedoc\n"
        "\tarch = any\n"
        "\tlicense = MIT\n"
        "\tmakedepends = python-build\n"
        "\tmakedepends = python-installer\n"
        "\tmakedepends = python-setuptools\n"
        "\tmakedepends = python-wheel\n"
        "\tdepends = python>=3.10\n"
        "\toptdepends = fcitx5: Fcitx5 input method framework\n"
        "\toptdepends = fcitx5-rime: Rime engine for Fcitx5\n"
        "\toptdepends = fcitx5-chinese-addons: Built-in Fcitx5 Pinyin engine\n"
        "\toptdepends = ibus: IBus input method framework\n"
        "\toptdepends = ibus-rime: Rime engine for IBus\n"
        f"\tsource = https://github.com/haonan-ai/imedoc/releases/download/v{version}/imedoc-{version}.tar.gz\n"
        f"\tsha256sums = {sha256}\n"
        "\n"
        "pkgname = imedoc\n"
    )


def write_aur_files(out_dir: Path, *, version: str = __version__, sha256: str = "SKIP") -> tuple[Path, Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    pkgbuild = out_dir / "PKGBUILD"
    srcinfo = out_dir / ".SRCINFO"
    pkgbuild.write_text(render_pkgbuild(version, sha256=sha256), encoding="utf-8")
    srcinfo.write_text(render_srcinfo(version, sha256=sha256), encoding="utf-8")
    return pkgbuild, srcinfo


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Generate Arch/CachyOS AUR PKGBUILD and .SRCINFO.")
    parser.add_argument("--out-dir", type=Path, default=ROOT / "packaging/aur", help="Output directory.")
    parser.add_argument("--sdist", type=Path, default=None, help="Optional sdist .tar.gz path to compute exact sha256.")
    parser.add_argument("--sha256", default=None, help="Explicit 64-char hex sha256 or 'SKIP'.")
    args = parser.parse_args(argv)

    sha = args.sha256 or "SKIP"
    if args.sdist is not None:
        if not args.sdist.is_file():
            raise FileNotFoundError(f"sdist not found: {args.sdist}")
        sha = hashlib.sha256(args.sdist.read_bytes()).hexdigest()

    pkgbuild, srcinfo = write_aur_files(args.out_dir, version=__version__, sha256=sha)
    print(f"Generated {pkgbuild} and {srcinfo} (version={__version__}, sha256={sha})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
