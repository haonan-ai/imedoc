"""Zero-dependency Sogou (.scel) & text user dictionary importer for Rime (`imedoc import-dict`)."""

from __future__ import annotations

import re
import shutil
import struct
import subprocess
import tempfile
import zlib
from dataclasses import dataclass, field
from pathlib import Path

from .models import FileFixAction, SystemSnapshot
from .setup_flow import rime_user_dir
from .tuner import detect_rime_dict_family

_SCEL_MAGIC = b"\x40\x15\x00\x00"
_SCEL_PY_START = 0x1540
_SCEL_WORD_START = 0x2628
_SCEL_PY_MARKER = b"\x9d\x01\x00\x00"

_BDICT_MAGIC = b"bipt"
_BDICT_DEFAULT_START = 0x350
_BDICT_SHENGMU = (
    "c", "d", "b", "f", "g", "h", "ch", "j", "k", "l", "m", "n",
    "", "p", "q", "r", "s", "t", "sh", "zh", "w", "x", "y", "z",
)
_BDICT_YUNMU = (
    "uang", "iang", "iong", "ang", "eng", "ian", "iao", "ing", "ong",
    "uai", "uan", "ai", "an", "ao", "ei", "en", "er", "ua", "ie", "in",
    "iu", "ou", "ia", "ue", "ui", "un", "uo", "a", "e", "i", "o", "u", "v",
)

_QPYD_MAGIC = b"\x09\xa6\x1e\x7d"
_QPYD_MAX_UNZIP_BYTES = 64 * 1024 * 1024  # 64 MiB zip-bomb safety ceiling

_CJK_RE = re.compile(r"[\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff]")
_PINYIN_RE = re.compile(r"^[a-z'’\s]+$")
_SAFE_SLUG_RE = re.compile(r"[^a-z0-9_]+")
_CTRL_RE = re.compile(r"[\x00-\x1f\x7f]")


@dataclass(frozen=True)
class DictEntry:
    word: str
    pinyin: str
    weight: int = 1


@dataclass
class ParsedDictionary:
    source_format: str  # "scel" | "text" | "rime-yaml"
    name: str
    category: str = ""
    description: str = ""
    entries: list[DictEntry] = field(default_factory=list)
    skipped_lines: int = 0


def _decode_utf16le_z(chunk: bytes) -> str:
    text = chunk.decode("utf-16-le", errors="ignore")
    nul = text.find("\x00")
    if nul != -1:
        text = text[:nul]
    return _CTRL_RE.sub("", text).strip()


def _normalize_pinyin(raw: str) -> str:
    cleaned = _CTRL_RE.sub(" ", raw).strip().lower()
    cleaned = cleaned.replace("'", " ").replace("’", " ")
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return cleaned


def _clean_word(raw: str) -> str:
    return _CTRL_RE.sub("", raw).strip()


def sanitize_dict_slug(name: str) -> str:
    """Convert an arbitrary filename or title into a valid Rime dictionary table name."""
    low = name.strip().lower().replace("-", "_").replace(" ", "_")
    slug = _SAFE_SLUG_RE.sub("_", low).strip("_")
    if not slug:
        slug = "imported"
    if not slug.startswith("imedoc_"):
        slug = f"imedoc_{slug}"
    return slug[:48]


def dedupe_entries(entries: list[DictEntry]) -> list[DictEntry]:
    """Deduplicate entries by (word, pinyin), retaining the highest weight and sorting stably."""
    best: dict[tuple[str, str], int] = {}
    for e in entries:
        w = _clean_word(e.word)
        py = _normalize_pinyin(e.pinyin)
        if not w:
            continue
        key = (w, py)
        wt = max(1, int(e.weight))
        prev = best.get(key)
        if prev is None or wt > prev:
            best[key] = wt
    merged = [DictEntry(word=w, pinyin=py, weight=wt) for (w, py), wt in best.items()]
    merged.sort(key=lambda x: (-x.weight, x.word, x.pinyin))
    return merged


def parse_scel_bytes(data: bytes, fallback_name: str = "sogou_cell") -> ParsedDictionary:
    """Parse a binary Sogou .scel cell dictionary (UTF-16LE) with pure stdlib struct."""
    if len(data) < _SCEL_WORD_START or data[:4] != _SCEL_MAGIC:
        raise ValueError("Invalid Sogou .scel file: unrecognized binary header (expected 0x40150000).")
    if data[4:6] not in (b"\x44\x43", b"\x45\x43", b"\x44\x00", b"\x45\x00"):
        raise ValueError("Unsupported .scel format variant.")

    name = _decode_utf16le_z(data[0x130:0x338]) or fallback_name
    category = _decode_utf16le_z(data[0x338:0x540])
    description = _decode_utf16le_z(data[0x540:0xD40])

    pos = _SCEL_PY_START
    if data[pos : pos + 4] != _SCEL_PY_MARKER:
        raise ValueError("Invalid Sogou .scel file: missing pinyin table marker at 0x1540.")
    pos += 4

    py_table: dict[int, str] = {}
    while pos + 4 <= _SCEL_WORD_START:
        idx, py_len = struct.unpack_from("<HH", data, pos)
        pos += 4
        if py_len == 0 or pos + py_len > _SCEL_WORD_START:
            break
        py_text = _normalize_pinyin(_decode_utf16le_z(data[pos : pos + py_len]))
        pos += py_len
        if py_text:
            py_table[idx] = py_text

    if not py_table:
        raise ValueError("Invalid Sogou .scel file: empty pinyin table.")

    raw_entries: list[DictEntry] = []
    pos = _SCEL_WORD_START
    total = len(data)
    while pos + 4 <= total:
        same_count, py_bytes_len = struct.unpack_from("<HH", data, pos)
        pos += 4
        if same_count == 0 or py_bytes_len == 0 or (py_bytes_len % 2 != 0) or pos + py_bytes_len > total:
            break
        py_indices = struct.unpack_from(f"<{py_bytes_len // 2}H", data, pos)
        pos += py_bytes_len
        syllables = [py_table[i] for i in py_indices if i in py_table]
        pinyin = " ".join(syllables)

        for _ in range(same_count):
            if pos + 2 > total:
                break
            word_len = struct.unpack_from("<H", data, pos)[0]
            pos += 2
            if word_len == 0 or pos + word_len > total:
                break
            word = _clean_word(data[pos : pos + word_len].decode("utf-16-le", errors="ignore"))
            pos += word_len
            if pos + 2 > total:
                break
            ext_len = struct.unpack_from("<H", data, pos)[0]
            pos += 2
            if pos + ext_len > total:
                break
            freq = struct.unpack_from("<H", data, pos)[0] if ext_len >= 2 else 1
            pos += ext_len
            if word:
                raw_entries.append(DictEntry(word=word, pinyin=pinyin, weight=max(1, freq)))

    return ParsedDictionary(
        source_format="scel",
        name=name,
        category=category,
        description=description,
        entries=dedupe_entries(raw_entries),
    )


def parse_bdict_bytes(data: bytes, fallback_name: str = "baidu_dict") -> ParsedDictionary:
    """Parse a binary Baidu Pinyin .bdict / .bcd cell dictionary with pure stdlib struct."""
    total = len(data)
    if total < _BDICT_DEFAULT_START or data[:4] != _BDICT_MAGIC:
        raise ValueError("Invalid Baidu .bdict/.bcd file: unrecognized binary header (expected 'bipt').")

    name = _decode_utf16le_z(data[0x90:0xD0]) or fallback_name
    description = _decode_utf16le_z(data[0x150:0x350])

    cn_off, cn_size = struct.unpack_from("<II", data, 0x40)
    en_off, en_size = struct.unpack_from("<II", data, 0x50)
    mix_off, mix_size = struct.unpack_from("<II", data, 0x60)

    if cn_off == 0:
        cn_off = _BDICT_DEFAULT_START
        cn_end = total
    else:
        cn_end = min(total, cn_off + cn_size) if cn_size > 0 else total

    raw_entries: list[DictEntry] = []

    # Section 1: Chinese (and inline 0xFF ASCII) entries
    pos = cn_off
    while pos + 4 <= cn_end:
        py_len, freq = struct.unpack_from("<HH", data, pos)
        pos += 4
        if py_len == 0 or py_len > 256:
            break
        py_bytes_len = py_len * 2
        word_bytes_len = py_len * 2
        if pos + py_bytes_len + word_bytes_len > cn_end:
            break
        syls: list[str] = []
        for i in range(py_len):
            sm_idx = data[pos + i * 2]
            ym_idx = data[pos + i * 2 + 1]
            if sm_idx == 0xFF:
                ch = chr(ym_idx) if 32 <= ym_idx < 127 else ""
                if ch:
                    syls.append(ch.lower())
            elif sm_idx < len(_BDICT_SHENGMU) and ym_idx < len(_BDICT_YUNMU):
                syls.append(_BDICT_SHENGMU[sm_idx] + _BDICT_YUNMU[ym_idx])
        pos += py_bytes_len
        word = _clean_word(data[pos : pos + word_bytes_len].decode("utf-16-le", errors="ignore"))
        pos += word_bytes_len
        if word:
            raw_entries.append(DictEntry(word=word, pinyin=_normalize_pinyin(" ".join(syls)), weight=max(1, freq)))

    # Section 2: Pure English entries
    if en_off >= _BDICT_DEFAULT_START and en_size > 0 and en_off < total:
        en_end = min(total, en_off + en_size)
        pos = en_off
        while pos + 4 <= en_end:
            wlen, freq = struct.unpack_from("<HH", data, pos)
            pos += 4
            if wlen == 0 or pos + wlen > en_end:
                break
            word = _clean_word(data[pos : pos + wlen].decode("ascii", errors="ignore"))
            pos += wlen
            if word:
                raw_entries.append(DictEntry(word=word, pinyin=_normalize_pinyin(word), weight=max(1, freq)))

    # Section 3: Mixed entries (UTF-16LE code + UTF-16LE word)
    if mix_off >= _BDICT_DEFAULT_START and mix_size > 0 and mix_off < total:
        mix_end = min(total, mix_off + mix_size)
        pos = mix_off
        while pos + 8 <= mix_end:
            code_len, freq, _res, word_len = struct.unpack_from("<HHHH", data, pos)
            pos += 8
            code_bytes = code_len * 2
            word_bytes = word_len * 2
            if word_len == 0 or pos + code_bytes + word_bytes > mix_end:
                break
            code = _normalize_pinyin(data[pos : pos + code_bytes].decode("utf-16-le", errors="ignore"))
            pos += code_bytes
            word = _clean_word(data[pos : pos + word_bytes].decode("utf-16-le", errors="ignore"))
            pos += word_bytes
            if word:
                raw_entries.append(DictEntry(word=word, pinyin=code, weight=max(1, freq)))

    if not raw_entries:
        raise ValueError("Invalid or empty Baidu .bdict/.bcd dictionary: no entries decoded.")

    return ParsedDictionary(
        source_format="bdict",
        name=name,
        description=description,
        entries=dedupe_entries(raw_entries),
    )


def parse_qpyd_bytes(data: bytes, fallback_name: str = "qq_pinyin") -> ParsedDictionary:
    """Parse a binary QQ Pinyin .qpyd cell dictionary (zlib-compressed payload) with pure stdlib."""
    total = len(data)
    if total < 0x48 or data[:4] != _QPYD_MAGIC:
        raise ValueError("Invalid QQ Pinyin .qpyd file: unrecognized binary header (expected 0x09a61e7d).")

    info_off, info_size = struct.unpack_from("<II", data, 0x2C)
    zip_off, zip_size, unzip_size, entry_count = struct.unpack_from("<IIII", data, 0x38)

    if unzip_size > _QPYD_MAX_UNZIP_BYTES:
        raise ValueError(f"Refusing to decompress oversized .qpyd payload ({unzip_size} bytes > 64 MiB limit).")
    if zip_off < 0x48 or zip_off >= total:
        raise ValueError(f"Invalid .qpyd compressed data offset: {zip_off:#x}.")

    name = fallback_name
    category = ""
    description = ""
    if 0x48 <= info_off < total and info_size > 0:
        info_txt = data[info_off : min(total, info_off + info_size)].decode("utf-16-le", errors="ignore").split("\x00", 1)[0]
        for line in info_txt.splitlines():
            s = _CTRL_RE.sub("", line).strip()
            if s.startswith("Name:") and s[5:].strip():
                name = s[5:].strip()
            elif s.startswith("Type:") and s[5:].strip():
                category = s[5:].strip()
            elif s.startswith("Intro:") and s[6:].strip():
                description = s[6:].strip()

    comp_slice = data[zip_off : min(total, zip_off + zip_size)] if zip_size > 0 else data[zip_off:]
    try:
        decomp = zlib.decompressobj()
        raw = decomp.decompress(comp_slice, _QPYD_MAX_UNZIP_BYTES + 1)
        if len(raw) > _QPYD_MAX_UNZIP_BYTES:
            raise ValueError("Decompressed .qpyd payload exceeds 64 MiB safety ceiling.")
    except zlib.error as exc:
        raise ValueError(f"Corrupt zlib payload in .qpyd file: {exc}") from exc

    raw_len = len(raw)
    if entry_count == 0 or entry_count * 10 > raw_len:
        raise ValueError("Invalid .qpyd index table: entry count exceeds decompressed size.")

    raw_entries: list[DictEntry] = []
    for i in range(entry_count):
        py_len, word_len, _unk, offset = struct.unpack_from("<BBII", raw, i * 10)
        if word_len == 0 or offset + py_len + word_len > raw_len:
            continue
        py_str = _normalize_pinyin(raw[offset : offset + py_len].decode("utf-8", errors="ignore"))
        word = _clean_word(raw[offset + py_len : offset + py_len + word_len].decode("utf-16-le", errors="ignore"))
        if word:
            raw_entries.append(DictEntry(word=word, pinyin=py_str, weight=10))

    if not raw_entries:
        raise ValueError("Invalid or empty QQ Pinyin .qpyd dictionary: no entries decoded.")

    return ParsedDictionary(
        source_format="qpyd",
        name=name,
        category=category,
        description=description,
        entries=dedupe_entries(raw_entries),
    )


def parse_dictionary_bytes(
    raw: bytes,
    *,
    filename: str = "",
    fallback_name: str = "user_words",
) -> ParsedDictionary:
    """Auto-detect and parse .scel, .bdict/.bcd, .qpyd binary dicts or UTF-8/UTF-16/GB18030 text dicts."""
    low = filename.lower()
    if low.endswith(".scel") or raw[:4] == _SCEL_MAGIC:
        return parse_scel_bytes(raw, fallback_name=fallback_name)
    if low.endswith((".bdict", ".bcd")) or raw[:4] == _BDICT_MAGIC:
        return parse_bdict_bytes(raw, fallback_name=fallback_name)
    if low.endswith(".qpyd") or raw[:4] == _QPYD_MAGIC:
        return parse_qpyd_bytes(raw, fallback_name=fallback_name)
    for enc in ("utf-8-sig", "utf-16", "gb18030"):
        try:
            text = raw.decode(enc)
            return parse_text_dict(text, name=fallback_name)
        except UnicodeDecodeError:
            continue
    raise ValueError(f"Unable to decode dictionary '{filename or fallback_name}' as .scel/.bdict/.qpyd or UTF-8/UTF-16/GB18030 text.")


def parse_text_dict(text: str, name: str = "user_words") -> ParsedDictionary:
    """Parse Sogou/Baidu/QQ/WeChat exported text dicts or Rime .dict.yaml / custom_phrase.txt."""
    lines = text.splitlines()
    start_idx = 0
    is_rime_yaml = False
    for idx, line in enumerate(lines[:40]):
        if line.strip() == "...":
            start_idx = idx + 1
            is_rime_yaml = True
            break

    raw_entries: list[DictEntry] = []
    skipped = 0
    for raw_line in lines[start_idx:]:
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        # Format 1: Sogou/QQ text export: `'ni'hao 你好` or `ni'hao 你好 500`
        if line.startswith("'") or ("\t" not in line and "'" in line.split()[0]):
            parts = line.split()
            if len(parts) >= 2:
                py = _normalize_pinyin(parts[0])
                word = _clean_word(parts[1])
                weight = int(parts[2]) if len(parts) >= 3 and parts[2].isdigit() else 10
                if word and _PINYIN_RE.match(py):
                    raw_entries.append(DictEntry(word=word, pinyin=py, weight=weight))
                    continue
        # Format 2: Tab-separated (Rime dict.yaml, custom_phrase.txt, Baidu/WeChat export)
        if "\t" in line:
            cols = [c.strip() for c in line.split("\t")]
            if len(cols) >= 2:
                c0, c1 = cols[0], cols[1]
                weight = int(cols[2]) if len(cols) >= 3 and cols[2].isdigit() else 10
                if _CJK_RE.search(c0) and _PINYIN_RE.match(c1.lower()):
                    raw_entries.append(DictEntry(word=c0, pinyin=_normalize_pinyin(c1), weight=weight))
                    continue
                if _PINYIN_RE.match(c0.lower()) and _CJK_RE.search(c1):
                    raw_entries.append(DictEntry(word=c1, pinyin=_normalize_pinyin(c0), weight=weight))
                    continue
        # Format 3: Space-separated `你好 ni'hao` or `ni hao 你好`
        parts = line.split()
        if len(parts) >= 2:
            if _CJK_RE.search(parts[0]) and all(_PINYIN_RE.match(p.lower()) for p in parts[1:] if not p.isdigit()):
                weight = int(parts[-1]) if parts[-1].isdigit() else 10
                py_parts = parts[1:-1] if parts[-1].isdigit() else parts[1:]
                py = _normalize_pinyin(" ".join(py_parts))
                if py:
                    raw_entries.append(DictEntry(word=parts[0], pinyin=py, weight=weight))
                    continue
            if _PINYIN_RE.match(parts[0].lower()) and _CJK_RE.search(parts[1]):
                weight = int(parts[2]) if len(parts) >= 3 and parts[2].isdigit() else 10
                raw_entries.append(DictEntry(word=parts[1], pinyin=_normalize_pinyin(parts[0]), weight=weight))
                continue
        # Format 4: Single CJK phrase per line (pinyin-less)
        if len(parts) == 1 and _CJK_RE.search(parts[0]):
            raw_entries.append(DictEntry(word=parts[0], pinyin="", weight=10))
            continue
        skipped += 1

    return ParsedDictionary(
        source_format="rime-yaml" if is_rime_yaml else "text",
        name=name,
        entries=dedupe_entries(raw_entries),
        skipped_lines=skipped,
    )


def load_dictionary_file(path: Path) -> ParsedDictionary:
    """Auto-detect and parse a .scel/.bdict/.qpyd binary or UTF-8/GB18030 text dictionary file."""
    if not path.is_file():
        raise FileNotFoundError(f"Dictionary file not found: {path}")
    return parse_dictionary_bytes(path.read_bytes(), filename=path.name, fallback_name=path.stem)


def render_rime_dict_yaml(table_name: str, parsed: ParsedDictionary) -> str:
    """Render parsed entries as a standard Rime *.dict.yaml file."""
    lines = [
        "# Generated by imedoc import-dict (lossless, zero-conflict user dictionary)",
        f"# Source: {parsed.name} ({parsed.source_format}, {len(parsed.entries)} entries)",
        "---",
        f"name: {table_name}",
        'version: "1.0"',
        "sort: by_weight",
        "...",
        "",
    ]
    for e in parsed.entries:
        if e.pinyin:
            lines.append(f"{e.word}\t{e.pinyin}\t{e.weight}")
        else:
            lines.append(f"{e.word}\t\t{e.weight}")
    return "\n".join(lines) + "\n"


def _render_merged_dict_yaml(base_dict: str, imported_tables: list[str]) -> str:
    lines = [
        "# Managed by imedoc import-dict — keeps upstream git dict clean without merge conflicts",
        "---",
        "name: imedoc_merged",
        'version: "1.0"',
        "sort: by_weight",
        "import_tables:",
        f"  - {base_dict}",
    ]
    for tbl in sorted(set(imported_tables)):
        if tbl != base_dict and tbl != "imedoc_merged":
            lines.append(f"  - {tbl}")
    lines.append("...")
    lines.append("")
    return "\n".join(lines)


def _patch_schema_dictionary_custom(existing: str | None, merged_name: str = "imedoc_merged") -> str:
    """Safely set `translator/dictionary: imedoc_merged` in a Rime *.custom.yaml without clobbering existing keys."""
    if not existing or not existing.strip():
        return f"patch:\n  translator/dictionary: {merged_name}\n"
    lines = existing.splitlines()
    out: list[str] = []
    replaced = False
    has_patch = False
    for line in lines:
        stripped = line.strip()
        if stripped.startswith("patch:"):
            has_patch = True
            out.append(line)
            continue
        if stripped.startswith("translator/dictionary:"):
            indent = line[: len(line) - len(line.lstrip())] or "  "
            out.append(f"{indent}translator/dictionary: {merged_name}")
            replaced = True
            continue
        out.append(line)
    if not has_patch:
        out.insert(0, "patch:")
    if not replaced:
        insert_at = next((i + 1 for i, l in enumerate(out) if l.strip().startswith("patch:")), len(out))
        out.insert(insert_at, f"  translator/dictionary: {merged_name}")
    return "\n".join(out).rstrip("\n") + "\n"


def _detect_active_rime_schemas(rime_dir: Path, family: str) -> list[str]:
    """Find schema IDs referenced in default.custom.yaml plus the family's base schema."""
    schemas: list[str] = []
    default_custom = rime_dir / "default.custom.yaml"
    if default_custom.is_file():
        for m in re.finditer(r"schema:\s*([A-Za-z0-9_]+)", default_custom.read_text(encoding="utf-8", errors="replace")):
            sid = m.group(1)
            if sid not in schemas:
                schemas.append(sid)
    base_default = {"wanxiang": "wanxiang", "rime-frost": "rime_frost"}.get(family, "rime_ice")
    if base_default not in schemas:
        schemas.append(base_default)
    return schemas


def _patch_custom_phrase_txt(existing: str | None, tag: str, entries: list[DictEntry]) -> str:
    """Append/replace a tagged section inside Rime's custom_phrase.txt cleanly."""
    start_marker = f"# >>> imedoc-import:{tag}"
    end_marker = f"# <<< imedoc-import:{tag}"
    kept_lines: list[str] = []
    if existing:
        in_block = False
        for line in existing.splitlines():
            if line.strip() == start_marker:
                in_block = True
                continue
            if line.strip() == end_marker:
                in_block = False
                continue
            if not in_block:
                kept_lines.append(line)
    else:
        kept_lines = ["# Rime custom_phrase.txt (managed by imedoc)"]

    while kept_lines and not kept_lines[-1].strip():
        kept_lines.pop()

    block = ["", start_marker]
    for e in entries:
        code = e.pinyin.replace(" ", "") if e.pinyin else ""
        if code:
            block.append(f"{e.word}\t{code}\t{e.weight}")
        else:
            block.append(f"{e.word}\t\t{e.weight}")
    block.append(end_marker)
    return "\n".join(kept_lines + block) + "\n"


def plan_dict_import(
    snapshot: SystemSnapshot,
    parsed: ParsedDictionary,
    *,
    table_name: str | None = None,
    mode: str = "dict",
    framework: str | None = None,
) -> tuple[str, list[FileFixAction]]:
    """Build safe, backup-friendly FileFixActions to import a parsed dictionary into Rime."""
    if not parsed.entries:
        raise ValueError("No valid dictionary entries found to import.")
    if mode not in {"dict", "custom-phrase"}:
        raise ValueError(f"Unsupported import mode '{mode}'. Use 'dict' or 'custom-phrase'.")

    fw = framework or (snapshot.active_framework if snapshot.active_framework in {"fcitx5", "ibus"} else "fcitx5")
    rdir = rime_user_dir(fw, snapshot.home_dir)
    slug = sanitize_dict_slug(table_name or parsed.name)
    actions: list[FileFixAction] = []

    if mode == "custom-phrase":
        target = rdir / "custom_phrase.txt"
        old = target.read_text(encoding="utf-8", errors="replace") if target.is_file() else None
        new = _patch_custom_phrase_txt(old, slug, parsed.entries)
        actions.append(
            FileFixAction(
                action_id=f"dict:custom-phrase:{slug}",
                category="rime",
                target_path=target,
                original_content=old,
                new_content=new,
                description_en=f"Import {len(parsed.entries)} entries into Rime custom_phrase.txt ({slug})",
                description_zh=f"向 Rime custom_phrase.txt 导入 {len(parsed.entries)} 条词库（{slug}）",
            )
        )
        return slug, actions

    # Mode "dict": write standalone imedoc_<slug>.dict.yaml + conflict-free imedoc_merged.dict.yaml wrapper
    dict_path = rdir / f"{slug}.dict.yaml"
    old_dict = dict_path.read_text(encoding="utf-8", errors="replace") if dict_path.is_file() else None
    new_dict = render_rime_dict_yaml(slug, parsed)
    if new_dict != old_dict:
        actions.append(
            FileFixAction(
                action_id=f"dict:table:{slug}",
                category="rime",
                target_path=dict_path,
                original_content=old_dict,
                new_content=new_dict,
                description_en=f"Write Rime dictionary {dict_path.name} ({len(parsed.entries)} entries)",
                description_zh=f"生成 Rime 词库文件 {dict_path.name}（共 {len(parsed.entries)} 条去重词条）",
            )
        )

    family = detect_rime_dict_family(rdir)
    base_dict = {"wanxiang": "wanxiang", "rime-frost": "rime_frost"}.get(family, "rime_ice")
    existing_tables = [
        p.name[: -len(".dict.yaml")]
        for p in sorted(rdir.glob("imedoc_*.dict.yaml"))
        if p.name != "imedoc_merged.dict.yaml"
    ] if rdir.is_dir() else []
    if slug not in existing_tables:
        existing_tables.append(slug)

    merged_path = rdir / "imedoc_merged.dict.yaml"
    old_merged = merged_path.read_text(encoding="utf-8", errors="replace") if merged_path.is_file() else None
    new_merged = _render_merged_dict_yaml(base_dict, existing_tables)
    if new_merged != old_merged:
        actions.append(
            FileFixAction(
                action_id="dict:merged",
                category="rime",
                target_path=merged_path,
                original_content=old_merged,
                new_content=new_merged,
                description_en=f"Wire {slug} alongside {base_dict} in {merged_path.name} (zero git conflict)",
                description_zh=f"通过 {merged_path.name} 无冲突挂载 {slug} 与主词库 {base_dict}",
            )
        )

    for schema_id in _detect_active_rime_schemas(rdir, family):
        sc_path = rdir / f"{schema_id}.custom.yaml"
        old_sc = sc_path.read_text(encoding="utf-8", errors="replace") if sc_path.is_file() else None
        new_sc = _patch_schema_dictionary_custom(old_sc, merged_name="imedoc_merged")
        if new_sc != old_sc:
            actions.append(
                FileFixAction(
                    action_id=f"dict:schema:{schema_id}",
                    category="rime",
                    target_path=sc_path,
                    original_content=old_sc,
                    new_content=new_sc,
                    description_en=f"Enable imedoc_merged dictionary in {sc_path.name}",
                    description_zh=f"在 {sc_path.name} 中启用挂载词库 imedoc_merged",
                )
            )

    return slug, actions


def fcitx5_pinyin_dicts_dir(home_dir: Path) -> Path:
    """Return user-local Fcitx5 built-in Pinyin custom dictionary directory."""
    return home_dir / ".local/share/fcitx5/pinyin/dictionaries"


def render_libime_pinyin_txt(parsed: ParsedDictionary) -> tuple[str, int]:
    """Render parsed entries as `libime_pinyindict` text lines: `word pin'yin freq`."""
    lines: list[str] = []
    for e in parsed.entries:
        word = e.word.strip()
        if not word or any(ch.isspace() for ch in word):
            continue
        syls = [s for s in e.pinyin.strip().split() if s]
        if not syls:
            continue
        py = "'".join(syls)
        wt = max(1, int(e.weight))
        lines.append(f"{word} {py} {wt}")
    if not lines:
        return "", 0
    return "\n".join(lines) + "\n", len(lines)


def import_fcitx5_pinyin_dict(
    snapshot: SystemSnapshot,
    parsed: ParsedDictionary,
    *,
    table_name: str | None = None,
    dry_run: bool = False,
) -> tuple[str, Path, int, str]:
    """Compile a parsed .scel/text dictionary into a binary Fcitx5 Pinyin `.dict` via `libime_pinyindict`."""
    from .backup import create_backup

    if not parsed.entries:
        raise ValueError("No valid dictionary entries found to import.")
    txt_content, count = render_libime_pinyin_txt(parsed)
    if count == 0:
        raise ValueError("No entries with valid pinyin syllables found for Fcitx5 Pinyin.")

    slug = sanitize_dict_slug(table_name or parsed.name)
    dest_dir = fcitx5_pinyin_dicts_dir(snapshot.home_dir)
    dest_path = dest_dir / f"{slug}.dict"
    if dry_run:
        return slug, dest_path, count, ""

    compiler = shutil.which("libime_pinyindict")
    if not compiler:
        pkg_hint = {
            "pacman": "sudo pacman -S libime",
            "dnf": "sudo dnf install libime",
            "zypper": "sudo zypper install libime",
        }.get(snapshot.pkg_manager, "sudo apt install libime-bin")
        raise RuntimeError(
            f"`libime_pinyindict` is required to compile Fcitx5 Pinyin binary dictionaries. Install it via `{pkg_hint}`."
        )

    dest_dir.mkdir(parents=True, exist_ok=True)
    bid, _ = create_backup([dest_path], tag="import-fcitx5-pinyin", home_dir=snapshot.home_dir)
    with tempfile.TemporaryDirectory(prefix="imedoc-libime-") as td:
        txt_file = Path(td) / f"{slug}.txt"
        txt_file.write_text(txt_content, encoding="utf-8")
        proc = subprocess.run(
            [compiler, str(txt_file), str(dest_path)],
            capture_output=True,
            text=True,
            timeout=60,
            check=False,
        )
        if proc.returncode != 0 or not dest_path.is_file():
            err = (proc.stderr or proc.stdout).strip() or f"exit {proc.returncode}"
            raise RuntimeError(f"libime_pinyindict failed: {err}")
    return slug, dest_path, count, bid


def list_imported_dicts(
    snapshot: SystemSnapshot,
    *,
    framework: str | None = None,
) -> list[dict[str, object]]:
    """List all imedoc-imported Rime (.dict.yaml) and Fcitx5 Pinyin (.dict) dictionaries."""
    fw = framework or (snapshot.active_framework if snapshot.active_framework in {"fcitx5", "ibus"} else "fcitx5")
    rdir = rime_user_dir(fw, snapshot.home_dir)
    out: list[dict[str, object]] = []
    if rdir.is_dir():
        for p in sorted(rdir.glob("imedoc_*.dict.yaml")):
            if p.name == "imedoc_merged.dict.yaml":
                continue
            slug = p.name[: -len(".dict.yaml")]
            text = p.read_text(encoding="utf-8", errors="replace")
            source_line = ""
            in_body = False
            entries = 0
            for ln in text.splitlines():
                s = ln.strip()
                if s.startswith("# Source:"):
                    source_line = s[len("# Source:") :].strip()
                if s == "...":
                    in_body = True
                    continue
                if in_body and s and not s.startswith("#"):
                    entries += 1
            out.append(
                {
                    "slug": slug,
                    "target": "rime",
                    "path": str(p),
                    "entries": entries,
                    "size_bytes": p.stat().st_size,
                    "source": source_line,
                }
            )
    pdir = fcitx5_pinyin_dicts_dir(snapshot.home_dir)
    if pdir.is_dir():
        for p in sorted(pdir.glob("imedoc_*.dict")):
            slug = p.name[: -len(".dict")]
            out.append(
                {
                    "slug": slug,
                    "target": "fcitx5-pinyin",
                    "path": str(p),
                    "entries": 0,
                    "size_bytes": p.stat().st_size,
                    "source": "Fcitx5 Pinyin (.dict)",
                }
            )
    return out


def remove_imported_dict(
    snapshot: SystemSnapshot,
    slug: str,
    *,
    framework: str | None = None,
    target: str | None = None,
) -> tuple[str, Path]:
    """Safely remove an imported Rime (.dict.yaml) or Fcitx5 Pinyin (.dict) table with SHA-256 rollback."""
    from .backup import create_backup

    fw = framework or (snapshot.active_framework if snapshot.active_framework in {"fcitx5", "ibus"} else "fcitx5")
    rdir = rime_user_dir(fw, snapshot.home_dir)
    clean_slug = sanitize_dict_slug(slug)
    if clean_slug == "imedoc_merged":
        raise ValueError("Cannot remove internal wrapper table 'imedoc_merged'.")

    rime_target = rdir / f"{clean_slug}.dict.yaml"
    pinyin_target = fcitx5_pinyin_dicts_dir(snapshot.home_dir) / f"{clean_slug}.dict"

    if target == "fcitx5-pinyin" or (target is None and not rime_target.is_file() and pinyin_target.is_file()):
        if not pinyin_target.is_file():
            raise FileNotFoundError(f"Imported Fcitx5 Pinyin dictionary not found: {pinyin_target}")
        bid, _ = create_backup([pinyin_target], tag="remove-dict", home_dir=snapshot.home_dir)
        pinyin_target.unlink()
        return bid, pinyin_target

    if not rime_target.is_file():
        raise FileNotFoundError(f"Imported dictionary not found: {rime_target}")

    merged_path = rdir / "imedoc_merged.dict.yaml"
    backup_targets = [rime_target]
    if merged_path.is_file():
        backup_targets.append(merged_path)
    bid, _ = create_backup(backup_targets, tag="remove-dict", home_dir=snapshot.home_dir)

    rime_target.unlink()
    remaining = [
        p.name[: -len(".dict.yaml")]
        for p in sorted(rdir.glob("imedoc_*.dict.yaml"))
        if p.name != "imedoc_merged.dict.yaml"
    ]
    if merged_path.is_file():
        family = detect_rime_dict_family(rdir)
        base_dict = {"wanxiang": "wanxiang", "rime-frost": "rime_frost"}.get(family, "rime_ice")
        merged_path.write_text(_render_merged_dict_yaml(base_dict, remaining), encoding="utf-8")

    return bid, rime_target


def export_user_dicts(
    snapshot: SystemSnapshot,
    *,
    source: str = "all",
    fmt: str = "text",
    framework: str | None = None,
) -> tuple[str, int]:
    """Export user-owned Rime dicts, custom_phrase.txt, and/or Fcitx5 Pinyin .dict files to UTF-8 text or Rime YAML."""
    if source not in {"all", "rime", "phrases", "fcitx5-pinyin"}:
        raise ValueError(f"Unsupported export source '{source}'.")
    if fmt not in {"text", "rime-yaml"}:
        raise ValueError(f"Unsupported export format '{fmt}'.")

    fw = framework or (snapshot.active_framework if snapshot.active_framework in {"fcitx5", "ibus"} else "fcitx5")
    rdir = rime_user_dir(fw, snapshot.home_dir)
    collected: list[DictEntry] = []

    if source in {"all", "rime"} and rdir.is_dir():
        for p in sorted(rdir.glob("imedoc_*.dict.yaml")):
            if p.name == "imedoc_merged.dict.yaml":
                continue
            parsed = parse_text_dict(p.read_text(encoding="utf-8", errors="replace"), name=p.stem)
            collected.extend(parsed.entries)

    if source in {"all", "phrases"}:
        cp = rdir / "custom_phrase.txt"
        if cp.is_file():
            for raw in cp.read_text(encoding="utf-8", errors="replace").splitlines():
                s = raw.strip()
                if not s or s.startswith("#"):
                    continue
                parts = raw.split("\t")
                if len(parts) >= 2:
                    w = _clean_word(parts[0])
                    code = _normalize_pinyin(parts[1])
                    wt = int(parts[2].strip()) if len(parts) >= 3 and parts[2].strip().isdigit() else 100
                    if w:
                        collected.append(DictEntry(word=w, pinyin=code, weight=wt))

    if source in {"all", "fcitx5-pinyin"}:
        pdir = fcitx5_pinyin_dicts_dir(snapshot.home_dir)
        compiler = shutil.which("libime_pinyindict")
        if pdir.is_dir() and compiler:
            with tempfile.TemporaryDirectory(prefix="imedoc-export-") as td:
                for p in sorted(pdir.glob("imedoc_*.dict")):
                    out_txt = Path(td) / f"{p.stem}.txt"
                    proc = subprocess.run(
                        [compiler, "-d", str(p), str(out_txt)],
                        capture_output=True,
                        text=True,
                        timeout=30,
                        check=False,
                    )
                    if proc.returncode == 0 and out_txt.is_file():
                        parsed = parse_text_dict(out_txt.read_text(encoding="utf-8", errors="replace"), name=p.stem)
                        collected.extend(parsed.entries)

    merged = dedupe_entries(collected)
    if fmt == "rime-yaml":
        parsed_out = ParsedDictionary(source_format="export", name="imedoc_export", entries=merged)
        return render_rime_dict_yaml("imedoc_export", parsed_out), len(merged)

    lines = [
        "# Exported by imedoc export-dict (UTF-8 TAB-separated: word<TAB>pinyin<TAB>weight)",
    ]
    for e in merged:
        lines.append(f"{e.word}\t{e.pinyin}\t{e.weight}")
    return "\n".join(lines) + "\n", len(merged)
