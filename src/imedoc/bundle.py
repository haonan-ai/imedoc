"""Portable, SHA-256 verified cross-machine IME configuration bundle (`imedoc bundle export/import`)."""

from __future__ import annotations

import hashlib
import io
import json
import shutil
import subprocess
import tarfile
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from . import __version__
from .backup import create_backup

BUNDLE_FORMAT_VERSION = 1
_BUNDLE_MAX_TOTAL_BYTES = 32 * 1024 * 1024  # 32 MiB tar-bomb safety ceiling
_DESKTOP_IME_MARKERS = (
    "GTK_IM_MODULE",
    "QT_IM_MODULE",
    "XMODIFIERS",
    "IBUS_USE_PORTAL",
    "--enable-wayland-ime",
    "imedoc",
)


@dataclass
class BundleFileEntry:
    relpath: str
    sha256: str
    size: int


def _sha256(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def _is_safe_relpath(relpath: str) -> bool:
    if not relpath or relpath.startswith("/") or "\\" in relpath:
        return False
    parts = Path(relpath).parts
    return bool(parts) and all(p not in {"", ".", ".."} for p in parts)


def collect_bundle_paths(home_dir: Path | None = None) -> list[Path]:
    """Collect user-owned IME configs, custom Rime dicts/phrases, themes, and patched .desktop overrides."""
    home = home_dir or Path.home()
    found: list[Path] = []
    seen: set[str] = set()

    def _add(p: Path) -> None:
        if p.is_file() and not p.is_symlink():
            key = str(p.resolve())
            if key not in seen:
                seen.add(key)
                found.append(p)

    # 1. Fcitx5 core config, autostart, environment.d & conf/*.conf
    for rel in (
        ".config/fcitx5/config",
        ".config/fcitx5/profile",
        ".config/autostart/fcitx5.desktop",
        ".config/environment.d/60-imedoc.conf",
        ".config/environment.d/90-imedoc-ime.conf",
    ):
        _add(home / rel)
    conf_dir = home / ".config/fcitx5/conf"
    if conf_dir.is_dir():
        for p in sorted(conf_dir.glob("*.conf")):
            _add(p)

    # 2. Custom imedoc Fcitx5 themes & Fcitx5 built-in Pinyin imported binary dicts
    themes_dir = home / ".local/share/fcitx5/themes"
    if themes_dir.is_dir():
        for p in sorted(themes_dir.glob("imedoc-*/theme.conf")):
            _add(p)
    pinyin_dicts_dir = home / ".local/share/fcitx5/pinyin/dictionaries"
    if pinyin_dicts_dir.is_dir():
        for p in sorted(pinyin_dicts_dir.glob("imedoc_*.dict")):
            _add(p)

    # 3. User-owned Rime configs, imported dicts & custom phrases (skip upstream git dicts & build/)
    for rime_rel in (".local/share/fcitx5/rime", ".config/ibus/rime"):
        rdir = home / rime_rel
        if not rdir.is_dir():
            continue
        for pattern in ("*.custom.yaml", "imedoc_*.dict.yaml", "custom_phrase.txt", "*.userdb.txt"):
            for p in sorted(rdir.glob(pattern)):
                _add(p)

    # 4. User-local .desktop overrides & Flatpak IME overrides
    apps_dir = home / ".local/share/applications"
    if apps_dir.is_dir():
        for p in sorted(apps_dir.glob("*.desktop")):
            try:
                text = p.read_text(encoding="utf-8", errors="replace")
            except OSError:
                continue
            if any(m in text for m in _DESKTOP_IME_MARKERS):
                _add(p)

    fp_global = home / ".local/share/flatpak/overrides/global"
    if fp_global.is_file() and not fp_global.is_symlink():
        try:
            if any(m in fp_global.read_text(encoding="utf-8", errors="replace") for m in _DESKTOP_IME_MARKERS):
                _add(fp_global)
        except OSError:
            pass

    return found


def export_bundle(output_path: Path, home_dir: Path | None = None) -> tuple[Path, list[BundleFileEntry]]:
    """Package portable user IME configs into a SHA-256 verified .tar.gz archive."""
    home = (home_dir or Path.home()).resolve()
    files = collect_bundle_paths(home_dir=home)
    if not files:
        raise ValueError("No personal IME configuration files found to export.")

    output_path.parent.mkdir(parents=True, exist_ok=True)
    entries: list[BundleFileEntry] = []
    manifest_files: list[dict[str, Any]] = []

    with tarfile.open(output_path, "w:gz") as tf:
        for p in files:
            rel = p.resolve().relative_to(home).as_posix()
            if not _is_safe_relpath(rel):
                continue
            raw = p.read_bytes()
            digest = _sha256(raw)
            entries.append(BundleFileEntry(relpath=rel, sha256=digest, size=len(raw)))
            manifest_files.append({"relpath": rel, "sha256": digest, "size": len(raw)})

            info = tarfile.TarInfo(name=f"files/{rel}")
            info.size = len(raw)
            info.mode = 0o644
            tf.addfile(info, io.BytesIO(raw))

        manifest = {
            "format_version": BUNDLE_FORMAT_VERSION,
            "imedoc_version": __version__,
            "created_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "file_count": len(manifest_files),
            "files": manifest_files,
        }
        manifest_bytes = (json.dumps(manifest, indent=2, ensure_ascii=False) + "\n").encode("utf-8")
        m_info = tarfile.TarInfo(name="manifest.json")
        m_info.size = len(manifest_bytes)
        m_info.mode = 0o644
        tf.addfile(m_info, io.BytesIO(manifest_bytes))

    return output_path, entries


def inspect_bundle(bundle_path: Path) -> tuple[dict[str, Any], dict[str, bytes]]:
    """Validate bundle structure, block path traversal/symlinks, and verify SHA-256 of every file."""
    if not bundle_path.is_file():
        raise FileNotFoundError(f"Bundle archive not found: {bundle_path}")

    members_data: dict[str, bytes] = {}
    manifest: dict[str, Any] | None = None

    try:
        total_read = 0
        with tarfile.open(bundle_path, "r:*") as tf:
            for member in tf.getmembers():
                if not member.isfile() or member.issym() or member.islnk():
                    raise ValueError(f"Refusing non-regular archive entry: {member.name}")
                if not _is_safe_relpath(member.name):
                    raise ValueError(f"Refusing unsafe archive path: {member.name}")
                if member.size < 0 or total_read + member.size > _BUNDLE_MAX_TOTAL_BYTES:
                    raise ValueError("Bundle archive exceeds 32 MiB decompressed safety limit.")
                extracted = tf.extractfile(member)
                if extracted is None:
                    continue
                raw = extracted.read(_BUNDLE_MAX_TOTAL_BYTES - total_read + 1)
                total_read += len(raw)
                if total_read > _BUNDLE_MAX_TOTAL_BYTES:
                    raise ValueError("Bundle archive exceeds 32 MiB decompressed safety limit.")
                if member.name == "manifest.json":
                    manifest = json.loads(raw.decode("utf-8"))
                elif member.name.startswith("files/"):
                    rel = member.name[len("files/") :]
                    if not _is_safe_relpath(rel):
                        raise ValueError(f"Refusing unsafe bundle file path: {rel}")
                    members_data[rel] = raw
    except (tarfile.TarError, json.JSONDecodeError, UnicodeDecodeError, OSError) as exc:
        raise ValueError(f"Invalid imedoc bundle archive: {exc}") from exc

    if manifest is None:
        raise ValueError("Invalid imedoc bundle: missing manifest.json.")
    manifest_files = manifest.get("files") if isinstance(manifest, dict) else None
    if manifest_files is None:
        raise ValueError("Invalid imedoc bundle: malformed manifest.json.")

    verified: dict[str, bytes] = {}
    for entry in manifest_files:
        rel = str(entry.get("relpath") or "")
        expected_sha = str(entry.get("sha256") or "")
        if not _is_safe_relpath(rel) or rel not in members_data:
            raise ValueError(f"Bundle integrity error: missing file '{rel}' listed in manifest.")
        raw = members_data[rel]
        if _sha256(raw) != expected_sha:
            raise ValueError(f"Bundle SHA-256 mismatch for '{rel}'. Refusing to import.")
        verified[rel] = raw

    return manifest, verified


def import_bundle(
    bundle_path: Path,
    home_dir: Path | None = None,
    *,
    dry_run: bool = False,
    reload_runtime: bool = True,
) -> tuple[str | None, list[Path]]:
    """Verify and restore an imedoc bundle into home_dir with automatic SHA-256 backup."""
    home = (home_dir or Path.home()).resolve()
    _, verified = inspect_bundle(bundle_path)
    targets = [home / rel for rel in sorted(verified)]
    if dry_run:
        return None, targets

    backup_id, _ = create_backup(targets, tag="bundle-import", home_dir=home)
    written: list[Path] = []
    rime_dirs: set[Path] = set()
    touched_fcitx5 = False

    for rel in sorted(verified):
        dest = (home / rel).resolve()
        if home not in dest.parents:
            raise ValueError(f"Refusing path outside HOME: {dest}")
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(verified[rel])
        written.append(dest)
        if "/fcitx5/" in dest.as_posix():
            touched_fcitx5 = True
        if dest.parent.name == "rime" and dest.name.endswith((".yaml", ".txt")):
            rime_dirs.add(dest.parent)

    if reload_runtime:
        if rime_dirs and shutil.which("rime_deployer"):
            for rdir in sorted(rime_dirs):
                build_dir = rdir / "build"
                build_dir.mkdir(parents=True, exist_ok=True)
                subprocess.run(
                    ["rime_deployer", "--build", str(rdir), "/usr/share/rime-data", str(build_dir)],
                    capture_output=True,
                    timeout=30,
                    check=False,
                )
        if touched_fcitx5 and home == Path.home().resolve() and shutil.which("fcitx5-remote"):
            subprocess.run(["fcitx5-remote", "-r"], capture_output=True, timeout=5, check=False)

    return backup_id, written
