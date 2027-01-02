"""Lossless Rime custom_phrase.txt quick-shortcut manager (`imedoc phrase`)."""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .backup import create_backup
from .models import SystemSnapshot
from .setup_flow import rime_user_dir

_CTRL_RE = re.compile(r"[\x00-\x1f\x7f]")
_CODE_RE = re.compile(r"^[a-zA-Z0-9_;./-]+$")


@dataclass(frozen=True)
class CustomPhrase:
    text: str
    code: str
    weight: int = 100
    line_no: int = 0
    managed_block: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "text": self.text,
            "code": self.code,
            "weight": self.weight,
            "line_no": self.line_no,
            "managed_block": self.managed_block,
        }


def custom_phrase_path(snapshot: SystemSnapshot, *, framework: str | None = None) -> Path:
    fw = framework or (snapshot.active_framework if snapshot.active_framework in {"fcitx5", "ibus"} else "fcitx5")
    return rime_user_dir(fw, snapshot.home_dir) / "custom_phrase.txt"


def parse_custom_phrases(content: str) -> list[CustomPhrase]:
    """Parse Rime custom_phrase.txt (TAB-separated `text\\tcode[\\tweight]`), tracking imported blocks."""
    out: list[CustomPhrase] = []
    block_tag = ""
    for line_no, raw in enumerate(content.splitlines(), start=1):
        stripped = raw.strip()
        if not stripped:
            continue
        if stripped.startswith("# >>> imedoc-import:"):
            block_tag = stripped[len("# >>> imedoc-import:") :].strip()
            continue
        if stripped.startswith("# <<< imedoc-import:"):
            block_tag = ""
            continue
        if stripped.startswith("#"):
            continue
        parts = raw.split("\t")
        if len(parts) < 2:
            continue
        text = parts[0].strip()
        code = parts[1].strip()
        weight = int(parts[2].strip()) if len(parts) >= 3 and parts[2].strip().isdigit() else 100
        if text:
            out.append(CustomPhrase(text=text, code=code, weight=weight, line_no=line_no, managed_block=block_tag))
    return out


def list_custom_phrases(
    snapshot: SystemSnapshot,
    *,
    framework: str | None = None,
    include_imported_blocks: bool = False,
) -> list[CustomPhrase]:
    path = custom_phrase_path(snapshot, framework=framework)
    if not path.is_file():
        return []
    items = parse_custom_phrases(path.read_text(encoding="utf-8", errors="replace"))
    if include_imported_blocks:
        return items
    return [it for it in items if not it.managed_block]


def _validate_phrase_inputs(code: str, text: str, weight: int) -> tuple[str, str, int]:
    clean_code = _CTRL_RE.sub("", code).strip()
    clean_text = _CTRL_RE.sub("", text).strip()
    if not clean_code or not _CODE_RE.match(clean_code):
        raise ValueError(
            f"Invalid shortcut code {code!r}: use ASCII letters/digits without spaces (e.g. 'yx', 'gh', 'dz')."
        )
    if not clean_text:
        raise ValueError("Phrase text cannot be empty.")
    wt = max(1, min(int(weight), 1_000_000))
    return clean_code, clean_text, wt


def add_custom_phrase(
    snapshot: SystemSnapshot,
    code: str,
    text: str,
    *,
    weight: int = 100,
    framework: str | None = None,
) -> tuple[str, Path, CustomPhrase]:
    """Idempotently add or update a quick shortcut in Rime custom_phrase.txt with SHA-256 backup."""
    clean_code, clean_text, wt = _validate_phrase_inputs(code, text, weight)
    path = custom_phrase_path(snapshot, framework=framework)
    path.parent.mkdir(parents=True, exist_ok=True)
    bid, _ = create_backup([path], tag="phrase-add", home_dir=snapshot.home_dir)

    existing_lines = (
        path.read_text(encoding="utf-8", errors="replace").splitlines()
        if path.is_file()
        else [
            "# Rime custom_phrase.txt — managed by imedoc (TAB-separated: text<TAB>code<TAB>weight)",
            "# Example: name@example.com\tyx\t100",
            "",
        ]
    )

    new_line = f"{clean_text}\t{clean_code}\t{wt}"
    replaced = False
    out_lines: list[str] = []
    in_import_block = False
    for raw in existing_lines:
        s = raw.strip()
        if s.startswith("# >>> imedoc-import:"):
            in_import_block = True
        elif s.startswith("# <<< imedoc-import:"):
            in_import_block = False
        if not in_import_block and s and not s.startswith("#"):
            parts = raw.split("\t")
            if len(parts) >= 2 and parts[0].strip() == clean_text and parts[1].strip() == clean_code:
                out_lines.append(new_line)
                replaced = True
                continue
        out_lines.append(raw)

    if not replaced:
        out_lines.append(new_line)

    path.write_text("\n".join(out_lines).rstrip("\n") + "\n", encoding="utf-8")
    return bid, path, CustomPhrase(text=clean_text, code=clean_code, weight=wt)


def remove_custom_phrase(
    snapshot: SystemSnapshot,
    code: str,
    *,
    text: str | None = None,
    framework: str | None = None,
) -> tuple[str, Path, int]:
    """Remove matching shortcut entry/entries from Rime custom_phrase.txt with SHA-256 backup."""
    clean_code = code.strip()
    if not clean_code:
        raise ValueError("Shortcut code is required.")
    path = custom_phrase_path(snapshot, framework=framework)
    if not path.is_file():
        raise FileNotFoundError(f"custom_phrase.txt not found: {path}")

    existing_lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    out_lines: list[str] = []
    removed_count = 0
    in_import_block = False
    for raw in existing_lines:
        s = raw.strip()
        if s.startswith("# >>> imedoc-import:"):
            in_import_block = True
        elif s.startswith("# <<< imedoc-import:"):
            in_import_block = False
        if not in_import_block and s and not s.startswith("#"):
            parts = raw.split("\t")
            if (
                len(parts) >= 2
                and parts[1].strip() == clean_code
                and (text is None or parts[0].strip() == text.strip())
            ):
                removed_count += 1
                continue
        out_lines.append(raw)

    if removed_count == 0:
        raise ValueError(f"No custom phrase found for code '{clean_code}'.")

    bid, _ = create_backup([path], tag="phrase-remove", home_dir=snapshot.home_dir)
    path.write_text("\n".join(out_lines).rstrip("\n") + "\n", encoding="utf-8")
    return bid, path, removed_count
