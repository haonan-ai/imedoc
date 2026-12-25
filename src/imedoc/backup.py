"""Atomic backup snapshot and byte-exact rollback manager."""

from __future__ import annotations

import hashlib
import json
import shutil
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


def backups_root(home_dir: Path | None = None) -> Path:
    base = home_dir or Path.home()
    return base / ".local/state/imedoc/backups"


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def create_backup(
    target_paths: list[Path],
    tag: str = "fix",
    home_dir: Path | None = None,
) -> tuple[str, Path]:
    """Snapshot all target paths (recording non-existence cleanly) before modification."""
    root = backups_root(home_dir)
    root.mkdir(parents=True, exist_ok=True)
    ts = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    backup_id = f"{ts}-{tag}"
    snap_dir = root / backup_id
    # Avoid rare same-second collision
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

    manifest = {
        "backup_id": backup_id,
        "created_at": ts,
        "tag": tag,
        "entries": entries,
    }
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


def restore_backup(
    backup_id: str | None = None,
    home_dir: Path | None = None,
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
        else:
            if target.exists() and target.is_file():
                target.unlink()
                restored.append(str(target))

    return chosen["backup_id"], restored
