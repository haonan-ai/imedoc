"""Atomic backup snapshot and byte-exact rollback manager (files + gsettings + runtime reload)."""

from __future__ import annotations

import hashlib
import json
import shutil
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


def backups_root(home_dir: Path | None = None) -> Path:
    base = home_dir or Path.home()
    return base / ".local/state/imedoc/backups"


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def snapshot_gsettings_keys(keys: list[tuple[str, str]]) -> list[dict[str, str]]:
    """Read current gsettings values before modification so `imedoc restore` can roll them back."""
    if not keys or shutil.which("gsettings") is None:
        return []
    recorded: list[dict[str, str]] = []
    seen: set[tuple[str, str]] = set()
    for schema, key in keys:
        if (schema, key) in seen:
            continue
        seen.add((schema, key))
        proc = subprocess.run(
            ["gsettings", "get", schema, key],
            capture_output=True,
            text=True,
            timeout=5,
            check=False,
        )
        if proc.returncode == 0 and proc.stdout.strip():
            recorded.append({"schema": schema, "key": key, "value": proc.stdout.strip()})
    return recorded


def create_backup(
    target_paths: list[Path],
    tag: str = "fix",
    home_dir: Path | None = None,
    gsettings_entries: list[dict[str, str]] | None = None,
) -> tuple[str, Path]:
    """Snapshot all target paths (recording non-existence cleanly) and optional gsettings before modification."""
    root = backups_root(home_dir)
    root.mkdir(parents=True, exist_ok=True)
    ts = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    backup_id = f"{ts}-{tag}"
    snap_dir = root / backup_id
    suffix = 1
    while snap_dir.exists():
        backup_id = f"{ts}-{tag}-{suffix}"
        snap_dir = root / backup_id
        suffix += 1

    files_dir = snap_dir / "files"
    files_dir.mkdir(parents=True, exist_ok=True)

    entries: list[dict[str, Any]] = []
    seen: set[str] = set()
    for idx, target in enumerate(target_paths):
        t_str = str(target)
        if t_str in seen:
            continue
        seen.add(t_str)
        if target.exists() and target.is_file():
            raw = target.read_bytes()
            stored_name = f"{idx:03d}_{target.name}"
            (files_dir / stored_name).write_bytes(raw)
            entries.append(
                {
                    "target": t_str,
                    "existed": True,
                    "stored": stored_name,
                    "sha256": _sha256_bytes(raw),
                }
            )
        else:
            entries.append(
                {
                    "target": t_str,
                    "existed": False,
                    "stored": None,
                    "sha256": None,
                }
            )

    manifest: dict[str, Any] = {
        "backup_id": backup_id,
        "created_at": ts,
        "tag": tag,
        "entries": entries,
    }
    if gsettings_entries:
        manifest["gsettings"] = gsettings_entries
    (snap_dir / "manifest.json").write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    return backup_id, snap_dir


def list_backups(home_dir: Path | None = None) -> list[dict[str, Any]]:
    root = backups_root(home_dir)
    if not root.is_dir():
        return []
    items: list[dict[str, Any]] = []
    for child in sorted(root.iterdir(), reverse=True):
        manifest_path = child / "manifest.json"
        if manifest_path.is_file():
            try:
                data = json.loads(manifest_path.read_text(encoding="utf-8"))
                items.append(data)
            except (OSError, json.JSONDecodeError):
                continue
    return items


def _reload_runtime_after_restore(restored_files: list[Path], home_dir: Path | None) -> None:
    """Refresh XDG desktop DB, re-compile Rime build cache, and reload Fcitx5 when restored files require it."""
    if not restored_files:
        return
    home = home_dir or Path.home()
    touched_apps = False
    touched_fcitx5 = False
    rime_dirs: set[Path] = set()

    for p in restored_files:
        p_str = p.as_posix()
        if "/.local/share/applications/" in p_str:
            touched_apps = True
        if "/fcitx5/" in p_str:
            touched_fcitx5 = True
        if p.parent.name == "rime" and p.name.endswith(".yaml"):
            rime_dirs.add(p.parent)

    if touched_apps and shutil.which("update-desktop-database"):
        subprocess.run(
            ["update-desktop-database", str(home / ".local/share/applications")],
            capture_output=True,
            timeout=5,
            check=False,
        )

    if rime_dirs and shutil.which("rime_deployer"):
        for rdir in sorted(rime_dirs):
            if rdir.is_dir():
                build_dir = rdir / "build"
                build_dir.mkdir(parents=True, exist_ok=True)
                subprocess.run(
                    ["rime_deployer", "--build", str(rdir), "/usr/share/rime-data", str(build_dir)],
                    capture_output=True,
                    timeout=30,
                    check=False,
                )

    touched_systemd = any("systemd/user/" in p.as_posix() for p in restored_files)
    if touched_fcitx5 and home.resolve() == Path.home().resolve() and shutil.which("fcitx5-remote"):
        subprocess.run(
            ["fcitx5-remote", "-r"],
            capture_output=True,
            timeout=5,
            check=False,
        )
    if touched_systemd and home.resolve() == Path.home().resolve() and shutil.which("systemctl"):
        subprocess.run(
            ["systemctl", "--user", "daemon-reload"],
            capture_output=True,
            timeout=5,
            check=False,
        )


def restore_backup(
    backup_id: str | None = None,
    home_dir: Path | None = None,
    *,
    reload_runtime: bool = False,
) -> tuple[str, list[str]]:
    """Restore a specific snapshot (or the most recent one if backup_id is None)."""
    items = list_backups(home_dir)
    if not items:
        raise FileNotFoundError("No backup snapshots found.")

    chosen = None
    if backup_id is None or backup_id == "latest":
        chosen = items[0]
    else:
        for it in items:
            if it.get("backup_id") == backup_id:
                chosen = it
                break
    if chosen is None:
        raise FileNotFoundError(f"Backup snapshot not found: {backup_id}")

    snap_dir = backups_root(home_dir) / chosen["backup_id"]
    files_dir = snap_dir / "files"
    restored: list[str] = []
    restored_paths: list[Path] = []

    for entry in chosen.get("entries", []):
        target = Path(entry["target"])
        if entry["existed"]:
            stored_path = files_dir / entry["stored"]
            raw = stored_path.read_bytes()
            expected = entry.get("sha256")
            if expected and _sha256_bytes(raw) != expected:
                raise ValueError(f"Checksum mismatch for backup entry: {stored_path}")
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(stored_path, target)
            restored.append(str(target))
            restored_paths.append(target)
        else:
            if target.exists() and target.is_file():
                target.unlink()
                restored.append(str(target))
                restored_paths.append(target)

    gsettings_items = chosen.get("gsettings", [])
    if reload_runtime and gsettings_items and shutil.which("gsettings"):
        for gs in gsettings_items:
            schema, key, val = gs.get("schema", ""), gs.get("key", ""), gs.get("value", "")
            if schema and key and val:
                proc = subprocess.run(
                    ["gsettings", "set", schema, key, val],
                    capture_output=True,
                    timeout=5,
                    check=False,
                )
                if proc.returncode == 0:
                    restored.append(f"gsettings:{schema}.{key}")

    if reload_runtime:
        _reload_runtime_after_restore(restored_paths, home_dir)

    return chosen["backup_id"], restored
