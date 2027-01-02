"""Tuner, GNOME gsettings helper, Rime (rime-ice & Wanxiang) schema/grammar builders, and updater."""

from __future__ import annotations

import re
import shutil
import subprocess
from pathlib import Path

from .backup import create_backup
from .models import FileFixAction, SystemSnapshot

WANXIANG_GRAM_FILENAME = "wanxiang-lts-zh-hans.gram"
WANXIANG_GRAM_URL = (
    "https://github.com/amzxyz/rime-wanxiang-data/releases/download/LTS/wanxiang-lts-zh-hans.gram"
)
WANXIANG_GRAM_LICENSE = "CC-BY-4.0"

RIME_SCHEMA_ALIASES: dict[str, str] = {
    "full": "rime_ice",
    "pinyin": "rime_ice",
    "rime_ice": "rime_ice",
    "zrm": "double_pinyin",
    "double_pinyin": "double_pinyin",
    "flypy": "double_pinyin_flypy",
    "xiaohe": "double_pinyin_flypy",
    "double_pinyin_flypy": "double_pinyin_flypy",
    "mspy": "double_pinyin_mspy",
    "double_pinyin_mspy": "double_pinyin_mspy",
    "sogou": "double_pinyin_sogou",
    "double_pinyin_sogou": "double_pinyin_sogou",
    "abc": "double_pinyin_abc",
    "znabc": "double_pinyin_abc",
    "double_pinyin_abc": "double_pinyin_abc",
    "jiajia": "double_pinyin_jiajia",
    "pyjj": "double_pinyin_jiajia",
    "double_pinyin_jiajia": "double_pinyin_jiajia",
    "ziguang": "double_pinyin_ziguang",
    "double_pinyin_ziguang": "double_pinyin_ziguang",
}

# Verified against upstream amzxyz/rime_wanxiang (lua/wanxiang/set_input_types.lua & custom/wanxiang.custom.yaml)
WANXIANG_SCHEMA_ALIASES: dict[str, str] = {
    "full": "全拼",
    "pinyin": "全拼",
    "rime_ice": "全拼",
    "wanxiang": "全拼",
    "flypy": "小鹤双拼",
    "xiaohe": "小鹤双拼",
    "double_pinyin_flypy": "小鹤双拼",
    "zrm": "自然码",
    "double_pinyin": "自然码",
    "mspy": "微软双拼",
    "double_pinyin_mspy": "微软双拼",
    "sogou": "搜狗双拼",
    "double_pinyin_sogou": "搜狗双拼",
    "abc": "智能ABC",
    "znabc": "智能ABC",
    "double_pinyin_abc": "智能ABC",
    "jiajia": "拼音加加",
    "pyjj": "拼音加加",
    "double_pinyin_jiajia": "拼音加加",
    "ziguang": "紫光双拼",
    "double_pinyin_ziguang": "紫光双拼",
    "gbpy": "国标双拼",
    "wxsp": "万象双拼",
}

# Verified against upstream gaboolic/rime-frost (default.yaml)
RIME_FROST_SCHEMA_ALIASES: dict[str, str] = {
    "full": "rime_frost",
    "pinyin": "rime_frost",
    "rime_frost": "rime_frost",
    "frost": "rime_frost",
    "zrm": "rime_frost_double_pinyin",
    "double_pinyin": "rime_frost_double_pinyin",
    "rime_frost_double_pinyin": "rime_frost_double_pinyin",
    "flypy": "rime_frost_double_pinyin_flypy",
    "xiaohe": "rime_frost_double_pinyin_flypy",
    "double_pinyin_flypy": "rime_frost_double_pinyin_flypy",
    "rime_frost_double_pinyin_flypy": "rime_frost_double_pinyin_flypy",
    "mspy": "rime_frost_double_pinyin_mspy",
    "double_pinyin_mspy": "rime_frost_double_pinyin_mspy",
    "rime_frost_double_pinyin_mspy": "rime_frost_double_pinyin_mspy",
    "sogou": "rime_frost_double_pinyin_sogou",
    "double_pinyin_sogou": "rime_frost_double_pinyin_sogou",
    "rime_frost_double_pinyin_sogou": "rime_frost_double_pinyin_sogou",
    "abc": "rime_frost_double_pinyin_abc",
    "znabc": "rime_frost_double_pinyin_abc",
    "double_pinyin_abc": "rime_frost_double_pinyin_abc",
    "rime_frost_double_pinyin_abc": "rime_frost_double_pinyin_abc",
    "ziguang": "rime_frost_double_pinyin_ziguang",
    "double_pinyin_ziguang": "rime_frost_double_pinyin_ziguang",
    "rime_frost_double_pinyin_ziguang": "rime_frost_double_pinyin_ziguang",
    "wubi": "rime_frost_wubi86",
    "wubi86": "rime_frost_wubi86",
    "rime_frost_wubi86": "rime_frost_wubi86",
    "moqi": "rime_frost_moqi_single_xh",
    "rime_frost_moqi_single_xh": "rime_frost_moqi_single_xh",
}

ALL_SCHEMA_CHOICES: tuple[str, ...] = tuple(
    sorted(set(RIME_SCHEMA_ALIASES) | set(WANXIANG_SCHEMA_ALIASES) | set(RIME_FROST_SCHEMA_ALIASES))
)

_WANXIANG_ALGEBRA_RE = re.compile(r"(wanxiang_algebra:/[^/\s]+/)([^\s#]+)")

HOTKEY_MAP: dict[str, str] = {
    "ctrl+space": "Control+space",
    "super+space": "Super+space",
    "alt+space": "Alt+space",
}

SHIFT_BEHAVIOR_CHOICES: tuple[str, ...] = ("commit_code", "inline_ascii", "clear", "noop")

PREEDIT_MODE_CHOICES: tuple[str, ...] = ("none", "composing", "preview")
CLOUD_PINYIN_CHOICES: tuple[str, ...] = ("off", "baidu", "google")
CURSOR_NAV_CHOICES: tuple[str, ...] = ("char", "syllable")

# Verified against upstream fcitx/fcitx5-chinese-addons (im/pinyin/pinyin.h)
FCITX5_SHUANGPIN_PROFILE_MAP: dict[str, str] = {
    "flypy": "Xiaohe",
    "xiaohe": "Xiaohe",
    "double_pinyin_flypy": "Xiaohe",
    "zrm": "Ziranma",
    "double_pinyin": "Ziranma",
    "mspy": "MS",
    "double_pinyin_mspy": "MS",
    "ziguang": "Ziguang",
    "double_pinyin_ziguang": "Ziguang",
    "abc": "ABC",
    "znabc": "ABC",
    "double_pinyin_abc": "ABC",
    "jiajia": "PinyinJiajia",
    "pyjj": "PinyinJiajia",
    "double_pinyin_jiajia": "PinyinJiajia",
    "gbpy": "GB Standard",
}

FCITX5_FUZZY_KEY_MAP: dict[str, str] = {
    "zh-z": "Z_ZH",
    "ch-c": "C_CH",
    "sh-s": "S_SH",
    "l-n": "L_N",
    "f-h": "F_H",
    "an-ang": "AN_ANG",
    "en-eng": "EN_ENG",
    "in-ing": "IN_ING",
}

FUZZY_PINYIN_RULES: dict[str, tuple[str, ...]] = {
    "zh-z": ("derive/^zh/z/", "derive/^z([^h])/zh$1/"),
    "ch-c": ("derive/^ch/c/", "derive/^c([^h])/ch$1/"),
    "sh-s": ("derive/^sh/s/", "derive/^s([^h])/sh$1/"),
    "l-n": ("derive/^l/n/", "derive/^n/l/"),
    "f-h": ("derive/^f/h/", "derive/^h/f/"),
    "an-ang": ("derive/ang$/an/", "derive/an$/ang/"),
    "en-eng": ("derive/eng$/en/", "derive/en$/eng/"),
    "in-ing": ("derive/ing$/in/", "derive/in$/ing/"),
}

_FUZZY_ALIASES: dict[str, str] = {
    "zh-z": "zh-z",
    "z-zh": "zh-z",
    "ch-c": "ch-c",
    "c-ch": "ch-c",
    "sh-s": "sh-s",
    "s-sh": "sh-s",
    "l-n": "l-n",
    "n-l": "l-n",
    "f-h": "f-h",
    "h-f": "f-h",
    "an-ang": "an-ang",
    "ang-an": "an-ang",
    "en-eng": "en-eng",
    "eng-en": "en-eng",
    "in-ing": "in-ing",
    "ing-in": "in-ing",
}


def parse_fuzzy_spec(spec: str | list[str]) -> list[str]:
    """Normalize a comma-separated string or list of fuzzy pinyin pair names."""
    tokens = [t.strip().lower() for t in (spec.split(",") if isinstance(spec, str) else spec) if t and t.strip()]
    if not tokens or tokens == ["none"] or tokens == ["clear"] or tokens == ["off"]:
        return []
    out: list[str] = []
    for tok in tokens:
        if tok in {"all", "south"}:
            preset_pairs = list(FUZZY_PINYIN_RULES.keys()) if tok == "all" else ["zh-z", "ch-c", "sh-s", "l-n", "an-ang", "en-eng", "in-ing"]
            for p in preset_pairs:
                if p not in out:
                    out.append(p)
            continue
        norm = _FUZZY_ALIASES.get(tok)
        if not norm:
            valid = ", ".join((*FUZZY_PINYIN_RULES.keys(), "south", "all", "none"))
            raise ValueError(f"Unknown fuzzy pinyin pair '{tok}'. Valid: {valid}")
        if norm not in out:
            out.append(norm)
    return out


def patch_rime_fuzzy_custom(existing: str | None, pairs: list[str]) -> str:
    """Idempotently add, update, or clear a managed fuzzy-pinyin speller/algebra/+ block in *.custom.yaml."""
    start_marker = "    # >>> imedoc-fuzzy"
    end_marker = "    # <<< imedoc-fuzzy"
    raw_lines = existing.splitlines() if existing else []

    cleaned: list[str] = []
    in_block = False
    for line in raw_lines:
        if line.strip() == start_marker.strip():
            in_block = True
            continue
        if line.strip() == end_marker.strip():
            in_block = False
            continue
        if not in_block:
            cleaned.append(line)

    # Remove empty `speller/algebra/+:` header if we cleared all fuzzy pairs and nothing remains under it
    if not pairs:
        pruned: list[str] = []
        i = 0
        while i < len(cleaned):
            if cleaned[i].strip() == "speller/algebra/+:":
                nxt_is_item = (i + 1 < len(cleaned)) and cleaned[i + 1].lstrip().startswith("- ")
                if not nxt_is_item:
                    i += 1
                    continue
            pruned.append(cleaned[i])
            i += 1
        return ("\n".join(pruned).rstrip("\n") + "\n") if pruned else "patch:\n"

    rules_block = [start_marker]
    for pair in pairs:
        for rule in FUZZY_PINYIN_RULES[pair]:
            rules_block.append(f"    - {rule}")
    rules_block.append(end_marker)

    if not any(ln.strip() == "patch:" for ln in cleaned):
        if cleaned and cleaned[-1].strip():
            cleaned.append("")
        cleaned.append("patch:")

    for idx, ln in enumerate(cleaned):
        if ln.strip() == "speller/algebra/+:":
            cleaned[idx + 1 : idx + 1] = rules_block
            return "\n".join(cleaned).rstrip("\n") + "\n"

    cleaned.append("  speller/algebra/+:")
    cleaned.extend(rules_block)
    return "\n".join(cleaned).rstrip("\n") + "\n"

IBUS_GNOME_HOTKEY_MAP: dict[str, str] = {
    "ctrl+space": "['<Control>space']",
    "super+space": "['<Super>space']",
    "alt+space": "['<Alt>space']",
}


def resolve_rime_schema(name: str | None) -> str:
    if not name:
        return "rime_ice"
    key = name.strip().lower()
    if key not in RIME_SCHEMA_ALIASES:
        valid = ", ".join(sorted(RIME_SCHEMA_ALIASES))
        raise ValueError(f"Unknown rime-ice schema '{name}'. Valid choices: {valid}")
    return RIME_SCHEMA_ALIASES[key]


def resolve_wanxiang_algebra(name: str | None) -> str:
    if not name:
        return "全拼"
    key = name.strip().lower()
    if key not in WANXIANG_SCHEMA_ALIASES:
        valid = ", ".join(sorted(WANXIANG_SCHEMA_ALIASES))
        raise ValueError(f"Unknown Wanxiang layout '{name}'. Valid choices: {valid}")
    return WANXIANG_SCHEMA_ALIASES[key]


def resolve_frost_schema(name: str | None) -> str:
    if not name:
        return "rime_frost"
    key = name.strip().lower()
    if key not in RIME_FROST_SCHEMA_ALIASES:
        valid = ", ".join(sorted(RIME_FROST_SCHEMA_ALIASES))
        raise ValueError(f"Unknown rime-frost schema '{name}'. Valid choices: {valid}")
    return RIME_FROST_SCHEMA_ALIASES[key]


def detect_rime_dict_family(rime_dir: Path) -> str:
    """Detect whether a Rime user directory uses Wanxiang, rime-frost, or rime-ice."""
    if not rime_dir.is_dir():
        return "rime-ice"
    if (rime_dir / "wanxiang.schema.yaml").is_file() or (rime_dir / "wanxiang_algebra.yaml").is_file():
        return "wanxiang"
    if (rime_dir / "rime_frost.schema.yaml").is_file() or (rime_dir / "rime_frost.dict.yaml").is_file():
        return "rime-frost"
    return "rime-ice"


def build_wanxiang_custom(algebra_name: str = "全拼", page_size: int | None = None) -> str:
    """Generate upstream-compatible wanxiang.custom.yaml for amzxyz/rime_wanxiang."""
    lines = [
        f"# Managed by imedoc — configures Wanxiang Pinyin layout (`{algebra_name}`).",
        "# Upstream format: https://github.com/amzxyz/rime_wanxiang",
        "patch:",
        "  speller/algebra:",
        "    __patch:",
        f"      - wanxiang_algebra:/base/{algebra_name}",
        "      - wanxiang_algebra:/26jian",
    ]
    if page_size is not None:
        lines.append(f"  menu/page_size: {page_size}")
    return "\n".join(lines) + "\n"


def patch_wanxiang_custom(
    existing: str | None,
    *,
    algebra_name: str | None = None,
    page_size: int | None = None,
) -> str:
    """Losslessly update speller/algebra layout and/or menu/page_size in wanxiang.custom.yaml."""
    if not existing or not existing.strip():
        return build_wanxiang_custom(algebra_name=algebra_name or "全拼", page_size=page_size)

    known_algebras = set(WANXIANG_SCHEMA_ALIASES.values()) | {
        "乱序17",
        "蓝天双拼",
        "首道双拼",
        "大牛双拼",
        "自然龙",
        "汉心龙",
        "万象拼音",
    }
    raw_lines = existing.splitlines()
    out: list[str] = []
    has_patch = False
    replaced_algebra = False
    replaced_page_size = False

    for line in raw_lines:
        stripped = line.strip()
        if stripped == "patch:":
            has_patch = True
            out.append(line)
            continue

        if algebra_name is not None and not stripped.startswith("#"):
            m = _WANXIANG_ALGEBRA_RE.search(line)
            if m and m.group(2) in known_algebras:
                line = _WANXIANG_ALGEBRA_RE.sub(rf"\g<1>{algebra_name}", line, count=1)
                replaced_algebra = True
                out.append(line)
                continue

        if page_size is not None and stripped.startswith("menu/page_size:"):
            indent = len(line) - len(line.lstrip(" "))
            out.append(f"{' ' * indent}menu/page_size: {page_size}")
            replaced_page_size = True
            continue

        out.append(line)

    if not has_patch:
        if out and out[-1].strip():
            out.append("")
        out.append("patch:")

    if algebra_name is not None and not replaced_algebra:
        for idx, ln in enumerate(out):
            if ln.strip() == "patch:":
                out[idx + 1 : idx + 1] = [
                    "  speller/algebra:",
                    "    __patch:",
                    f"      - wanxiang_algebra:/base/{algebra_name}",
                    "      - wanxiang_algebra:/26jian",
                ]
                break

    if page_size is not None and not replaced_page_size:
        out.append(f"  menu/page_size: {page_size}")

    return "\n".join(out).rstrip("\n") + "\n"


def build_rime_default_custom(
    schema_id: str = "rime_ice",
    page_size: int | None = None,
    shift_behavior: str | None = None,
) -> str:
    lines = [
        f"# Managed by imedoc — pins `{schema_id}` as your clean default Rime schema.",
        "# Delete or edit this file and re-deploy Rime to customize schemas.",
        "patch:",
        "  schema_list:",
        f"    - schema: {schema_id}",
    ]
    if page_size is not None:
        lines.append(f"  menu/page_size: {page_size}")
    if shift_behavior is not None:
        lines.append(f"  ascii_composer/switch_key/Shift_L: {shift_behavior}")
    return "\n".join(lines) + "\n"


def patch_rime_default_custom(
    existing: str | None,
    *,
    schema_id: str | None = None,
    page_size: int | None = None,
    shift_behavior: str | None = None,
) -> str:
    """Losslessly merge schema_list, menu/page_size, and Shift_L behavior into default.custom.yaml."""
    if shift_behavior is not None and shift_behavior not in SHIFT_BEHAVIOR_CHOICES:
        raise ValueError(f"Unknown shift_behavior '{shift_behavior}'. Valid: {', '.join(SHIFT_BEHAVIOR_CHOICES)}")
    if not existing or not existing.strip():
        return build_rime_default_custom(
            schema_id=schema_id or "rime_ice",
            page_size=page_size,
            shift_behavior=shift_behavior,
        )

    raw_lines = existing.splitlines()
    out: list[str] = []
    has_patch = False
    replaced_schema = False
    replaced_page_size = False
    replaced_shift = False
    i = 0
    n = len(raw_lines)

    while i < n:
        line = raw_lines[i]
        stripped = line.strip()
        if stripped == "patch:":
            has_patch = True
            out.append(line)
            i += 1
            continue

        if schema_id is not None and stripped.startswith("schema_list:"):
            indent = len(line) - len(line.lstrip(" "))
            prefix = " " * indent
            out.append(f"{prefix}schema_list:")
            out.append(f"{prefix}  - schema: {schema_id}")
            replaced_schema = True
            i += 1
            while i < n:
                nxt = raw_lines[i]
                nxt_strip = nxt.strip()
                if not nxt_strip or nxt_strip.startswith("#"):
                    i += 1
                    continue
                nxt_indent = len(nxt) - len(nxt.lstrip(" "))
                if nxt_indent > indent or (nxt_indent == indent and nxt_strip.startswith("- ")):
                    i += 1
                    continue
                break
            continue

        if page_size is not None and stripped.startswith("menu/page_size:"):
            indent = len(line) - len(line.lstrip(" "))
            out.append(f"{' ' * indent}menu/page_size: {page_size}")
            replaced_page_size = True
            i += 1
            continue

        if shift_behavior is not None and stripped.startswith("ascii_composer/switch_key/Shift_L:"):
            indent = len(line) - len(line.lstrip(" "))
            out.append(f"{' ' * indent}ascii_composer/switch_key/Shift_L: {shift_behavior}")
            replaced_shift = True
            i += 1
            continue

        out.append(line)
        i += 1

    if not has_patch:
        if out and out[-1].strip():
            out.append("")
        out.append("patch:")

    if schema_id is not None and not replaced_schema:
        for idx, ln in enumerate(out):
            if ln.strip() == "patch:":
                out[idx + 1 : idx + 1] = ["  schema_list:", f"    - schema: {schema_id}"]
                break

    if page_size is not None and not replaced_page_size:
        out.append(f"  menu/page_size: {page_size}")

    if shift_behavior is not None and not replaced_shift:
        out.append(f"  ascii_composer/switch_key/Shift_L: {shift_behavior}")

    return "\n".join(out).rstrip("\n") + "\n"


def patch_ibus_rime_custom(existing: str | None, *, layout: str | None = None) -> str:
    """Losslessly update `style/horizontal` in ~/.config/ibus/rime/ibus_rime.custom.yaml."""
    if layout not in {"horizontal", "vertical"}:
        return existing or ""
    horiz_val = "true" if layout == "horizontal" else "false"
    if not existing or not existing.strip():
        return (
            "# Managed by imedoc — IBus-Rime candidate panel orientation\n"
            "patch:\n"
            f"  style/horizontal: {horiz_val}\n"
        )
    lines = existing.splitlines()
    out: list[str] = []
    has_patch = False
    replaced = False
    for line in lines:
        stripped = line.strip()
        if stripped == "patch:":
            has_patch = True
            out.append(line)
            continue
        if stripped.startswith("style/horizontal:"):
            indent = len(line) - len(line.lstrip(" "))
            out.append(f"{' ' * indent}style/horizontal: {horiz_val}")
            replaced = True
            continue
        out.append(line)
    if not has_patch:
        out.append("patch:")
    if not replaced:
        out.append(f"  style/horizontal: {horiz_val}")
    return "\n".join(out).rstrip("\n") + "\n"


def plan_ibus_gsettings_tune(
    snapshot: SystemSnapshot,
    *,
    font: str | None = None,
    hotkey: str | None = None,
) -> list[tuple[str, str, str]]:
    """Return [(schema, key, value)] gsettings mutations for IBus / GNOME tuning."""
    if snapshot.active_framework != "ibus":
        return []
    mutations: list[tuple[str, str, str]] = []
    if font:
        escaped_font = font.replace("'", "\\'")
        mutations.append(("org.freedesktop.ibus.panel", "use-custom-font", "true"))
        mutations.append(("org.freedesktop.ibus.panel", "custom-font", f"'{escaped_font}'"))
    if hotkey and snapshot.desktop == "gnome":
        key_norm = hotkey.strip().lower()
        if key_norm not in IBUS_GNOME_HOTKEY_MAP:
            raise ValueError(f"Unsupported hotkey '{hotkey}'. Choose from: {', '.join(sorted(IBUS_GNOME_HOTKEY_MAP))}")
        mutations.append(("org.gnome.desktop.wm.keybindings", "switch-input-source", IBUS_GNOME_HOTKEY_MAP[key_norm]))
    return mutations


def build_rime_grammar_custom() -> str:
    """Official iDvel/rime-ice octagram grammar patch for wanxiang-lts-zh-hans.gram."""
    return (
        "# Managed by imedoc — enables Wanxiang open grammar model (CC-BY-4.0)\n"
        "# Upstream: https://github.com/amzxyz/rime-wanxiang-data\n"
        "patch:\n"
        "  grammar:\n"
        "    language: wanxiang-lts-zh-hans\n"
        "    collocation_max_length: 6\n"
        "    collocation_min_length: 2\n"
        "    collocation_penalty: -14\n"
        "    non_collocation_penalty: -6\n"
        "    weak_collocation_penalty: -100\n"
        "    rear_penalty: -18\n"
        "  translator/contextual_suggestions: false\n"
        "  translator/max_homophones: 8\n"
    )


def _patch_ini_section(existing: str | None, section: str, updates: dict[str, str]) -> str:
    """Losslessly update key=value entries inside `[section]` while preserving all other lines."""
    if not updates:
        return existing or ""
    if not existing or not existing.strip():
        lines = [f"[{section}]"]
        for k, v in updates.items():
            lines.append(f"{k}={v}")
        return "\n".join(lines) + "\n"

    lines = existing.splitlines()
    out: list[str] = []
    in_sec = False
    found_sec = False
    seen: set[str] = set()

    def _flush() -> None:
        for k, v in updates.items():
            if k not in seen:
                out.append(f"{k}={v}")
                seen.add(k)

    for line in lines:
        stripped = line.strip()
        if stripped.startswith("[") and stripped.endswith("]"):
            if in_sec:
                _flush()
            in_sec = stripped == f"[{section}]"
            if in_sec:
                found_sec = True
            out.append(line)
            continue

        if in_sec and not stripped.startswith("#") and "=" in stripped:
            k = stripped.split("=", 1)[0].strip()
            if k in updates:
                if k not in seen:
                    out.append(f"{k}={updates[k]}")
                    seen.add(k)
                continue
        out.append(line)

    if in_sec:
        _flush()
    elif not found_sec:
        if out and out[-1].strip():
            out.append("")
        out.append(f"[{section}]")
        _flush()

    return "\n".join(out).rstrip("\n") + "\n"


def patch_classicui_conf(
    existing: str | None,
    *,
    layout: str | None = None,
    font: str | None = None,
    per_screen_dpi: bool | None = True,
    theme: str | None = None,
) -> str:
    """Losslessly update flat key=value entries in ~/.config/fcitx5/conf/classicui.conf."""
    updates: dict[str, str] = {}
    if layout == "horizontal":
        updates["Vertical Candidate List"] = "False"
    elif layout == "vertical":
        updates["Vertical Candidate List"] = "True"
    if per_screen_dpi is not None:
        updates["PerScreenDPI"] = "True" if per_screen_dpi else "False"
    if font:
        updates["Font"] = f'"{font}"'
    if theme:
        updates["Theme"] = theme
        updates["DarkTheme"] = theme

    if not updates:
        return existing or ""
    if not existing or not existing.strip():
        return "\n".join(f"{k}={v}" for k, v in updates.items()) + "\n"

    lines = existing.splitlines()
    out: list[str] = []
    seen: set[str] = set()
    for line in lines:
        stripped = line.strip()
        if stripped and not stripped.startswith("#") and "=" in stripped:
            k = stripped.split("=", 1)[0].strip()
            if k in updates:
                if k not in seen:
                    out.append(f"{k}={updates[k]}")
                    seen.add(k)
                continue
        out.append(line)

    for k, v in updates.items():
        if k not in seen:
            out.append(f"{k}={v}")
    return "\n".join(out).rstrip("\n") + "\n"


def patch_fcitx5_trigger_hotkey(existing: str | None, hotkey: str) -> str:
    key_norm = hotkey.strip().lower()
    if key_norm not in HOTKEY_MAP:
        raise ValueError(f"Unsupported hotkey '{hotkey}'. Choose from: {', '.join(sorted(HOTKEY_MAP))}")
    return _patch_ini_section(existing, "Hotkey/TriggerKeys", {"0": HOTKEY_MAP[key_norm]})


def _patch_top_level_ini(existing: str | None, updates: dict[str, str]) -> str:
    """Losslessly update top-level key=value entries before any [Section] header."""
    if not updates:
        return existing or ""
    if not existing or not existing.strip():
        return "\n".join(f"{k}={v}" for k, v in updates.items()) + "\n"

    lines = existing.splitlines()
    out: list[str] = []
    seen: set[str] = set()
    in_top = True

    def _flush_missing() -> None:
        for k, v in updates.items():
            if k not in seen:
                out.append(f"{k}={v}")
                seen.add(k)

    for line in lines:
        stripped = line.strip()
        if in_top and stripped.startswith("[") and stripped.endswith("]"):
            _flush_missing()
            if out and out[-1].strip():
                out.append("")
            in_top = False
            out.append(line)
            continue
        if in_top and stripped and not stripped.startswith("#") and "=" in stripped:
            k = stripped.split("=", 1)[0].strip()
            if k in updates:
                if k not in seen:
                    out.append(f"{k}={updates[k]}")
                    seen.add(k)
                continue
        out.append(line)

    if in_top:
        _flush_missing()
    return "\n".join(out).rstrip("\n") + "\n"


def patch_fcitx5_rime_conf(existing: str | None, *, preedit_mode: str) -> str:
    """Update PreeditMode in ~/.config/fcitx5/conf/rime.conf (verified against fcitx5-rime)."""
    mode_map = {
        "none": "Do not show",
        "composing": "Composing text",
        "preview": "Commit preview",
    }
    if preedit_mode not in mode_map:
        raise ValueError(f"Unsupported preedit mode '{preedit_mode}'. Choose from: {', '.join(PREEDIT_MODE_CHOICES)}")
    return _patch_top_level_ini(
        existing,
        {
            "PreeditMode": mode_map[preedit_mode],
            "PreeditCursorPositionAtBeginning": "False",
        },
    )


def patch_fcitx5_pinyin_conf(
    existing: str | None,
    *,
    page_size: int | None = None,
    shuangpin_profile: str | None = None,
    preedit_mode: str | None = None,
    cloud_pinyin_enabled: bool | None = None,
    fuzzy_pairs: list[str] | None = None,
) -> str:
    """Update ~/.config/fcitx5/conf/pinyin.conf (verified against fcitx5-chinese-addons pinyin.h)."""
    top_updates: dict[str, str] = {}
    if page_size is not None:
        top_updates["PageSize"] = str(max(3, min(10, int(page_size))))
    if shuangpin_profile is not None:
        top_updates["ShuangpinProfile"] = shuangpin_profile
    if preedit_mode is not None:
        mode_map = {
            "none": "Do not show",
            "composing": "Composing pinyin",
            "preview": "Commit preview",
        }
        if preedit_mode not in mode_map:
            raise ValueError(f"Unsupported preedit mode '{preedit_mode}'. Choose from: {', '.join(PREEDIT_MODE_CHOICES)}")
        top_updates["PreeditMode"] = mode_map[preedit_mode]
        top_updates["PreeditCursorPositionAtBeginning"] = "False"
    if cloud_pinyin_enabled is not None:
        top_updates["CloudPinyinEnabled"] = "True" if cloud_pinyin_enabled else "False"

    content = _patch_top_level_ini(existing, top_updates) if top_updates else (existing or "")
    if fuzzy_pairs is not None:
        active = set(fuzzy_pairs)
        fuzzy_updates = {ini_key: ("True" if pair in active else "False") for pair, ini_key in FCITX5_FUZZY_KEY_MAP.items()}
        content = _patch_ini_section(content, "Fuzzy", fuzzy_updates)
    return content


def patch_fcitx5_punctuation_conf(existing: str | None, *, half_width_after_latin_or_number: bool) -> str:
    """Update HalfWidthPuncAfterLetterOrNumber in ~/.config/fcitx5/conf/punctuation.conf."""
    return _patch_top_level_ini(
        existing,
        {"HalfWidthPuncAfterLetterOrNumber": "True" if half_width_after_latin_or_number else "False"},
    )


def patch_fcitx5_cloudpinyin_conf(existing: str | None, *, backend: str) -> str:
    """Update Backend in ~/.config/fcitx5/conf/cloudpinyin.conf (Baidu | Google)."""
    backend_map = {"baidu": "Baidu", "google": "Google"}
    if backend not in backend_map:
        raise ValueError("Unsupported cloud pinyin backend. Choose 'baidu' or 'google'.")
    return _patch_top_level_ini(existing, {"Backend": backend_map[backend]})


def compute_gnome_input_sources(
    current: tuple[tuple[str, str], ...],
    framework: str,
) -> tuple[tuple[str, str], ...]:
    """Compute clean org.gnome.desktop.input-sources list for the chosen framework."""
    xkb_entries = [pair for pair in current if pair[0] == "xkb"]
    if not xkb_entries:
        xkb_entries = [("xkb", "us")]

    if framework == "fcitx5":
        return tuple(xkb_entries)

    if framework == "ibus":
        other_ibus = [pair for pair in current if pair[0] == "ibus" and pair[1] not in {"libpinyin", "rime"}]
        return tuple(xkb_entries + [("ibus", "rime")] + other_ibus)

    return current


def format_gsettings_sources(pairs: tuple[tuple[str, str], ...]) -> str:
    items = ", ".join(f"('{a}', '{b}')" for a, b in pairs)
    return f"[{items}]"


def apply_gnome_input_sources(
    snapshot: SystemSnapshot,
    framework: str,
    dry_run: bool = False,
) -> tuple[bool, str]:
    """Update GNOME org.gnome.desktop.input-sources via gsettings if needed."""
    if snapshot.desktop != "gnome" or not snapshot.gnome_input_sources:
        return False, ""
    desired = compute_gnome_input_sources(snapshot.gnome_input_sources, framework)
    if desired == snapshot.gnome_input_sources:
        return False, ""

    formatted = format_gsettings_sources(desired)
    cmd_str = f"gsettings set org.gnome.desktop.input-sources sources \"{formatted}\""
    if dry_run:
        return True, cmd_str

    if shutil.which("gsettings") is None:
        return False, ""

    proc = subprocess.run(
        ["gsettings", "set", "org.gnome.desktop.input-sources", "sources", formatted],
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode != 0:
        return False, ""

    if framework == "ibus":
        subprocess.run(
            ["gsettings", "set", "org.freedesktop.ibus.general", "switcher-delay-time", "-1"],
            capture_output=True,
            check=False,
        )
    return True, cmd_str


def slim_rime_ice_dict_yaml(content: str) -> str:
    """Idempotently comment out heavy long-tail tables (`tencent`, `others`) in `rime_ice.dict.yaml`."""
    out_lines: list[str] = []
    for line in content.splitlines():
        m = re.match(r"^(\s*)-\s+(cn_dicts/(?:tencent|others)\b.*)$", line)
        if m:
            indent, rest = m.group(1), m.group(2)
            out_lines.append(f"{indent}# [imedoc slim] - {rest}")
        else:
            out_lines.append(line)
    trailing = "\n" if content.endswith("\n") or out_lines else ""
    return "\n".join(out_lines) + trailing


def parse_semver_tuple(version_str: str) -> tuple[int, ...]:
    """Parse leading numeric version components (e.g. '1.10.0+dfsg' -> (1, 10, 0))."""
    m = re.search(r"(\d+(?:\.\d+)*)", version_str or "")
    if not m:
        return ()
    return tuple(int(p) for p in m.group(1).split("."))


def detect_librime_version(rime_dir: Path) -> str:
    """Read librime version recorded by Rime in installation.yaml (e.g. '1.10.0')."""
    inst = rime_dir / "installation.yaml"
    if not inst.is_file():
        return ""
    try:
        txt = inst.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""
    m = re.search(r"^\s*rime_version:\s*['\"]?([0-9]+(?:\.[0-9]+)+)['\"]?", txt, re.MULTILINE)
    return m.group(1) if m else ""


def detect_active_rime_schema(rime_dir: Path) -> str:
    """Infer the active Rime schema id from default.custom.yaml or installed family."""
    dc = rime_dir / "default.custom.yaml"
    if dc.is_file():
        try:
            m = re.search(r"schema:\s*([A-Za-z0-9_]+)", dc.read_text(encoding="utf-8", errors="replace"))
            if m:
                return m.group(1)
        except OSError:
            pass
    family = detect_rime_dict_family(rime_dir)
    return {"wanxiang": "wanxiang", "rime-frost": "rime_frost"}.get(family, "rime_ice")


def rime_needs_char_cursor_fix(rime_dir: Path) -> tuple[bool, str, str]:
    """Return (needs_fix, active_schema, librime_ver) when Left/Right jumps syllables instead of chars.

    On Ubuntu 24.04 / Debian (librime 1.10.x < 1.16.0), librime does not inherit default:/navigator
    into schemas AND does not support rime-ice's `left_by_char_no_loop` action, so pressing Left/Right
    inside a pinyin string jumps whole syllables instead of moving 1 character at a time.
    """
    if not rime_dir.is_dir():
        return False, "", ""
    schema = detect_active_rime_schema(rime_dir)
    schema_file = rime_dir / f"{schema}.schema.yaml"
    default_yaml = rime_dir / "default.yaml"
    if not schema_file.is_file() and not default_yaml.is_file():
        return False, schema, ""

    # Respect any explicit user navigator binding in <schema>.custom.yaml
    custom_file = rime_dir / f"{schema}.custom.yaml"
    if custom_file.is_file():
        try:
            ct = custom_file.read_text(encoding="utf-8", errors="replace")
        except OSError:
            ct = ""
        if re.search(r"navigator/bindings/Left\s*:", ct) or (
            re.search(r"^\s*navigator\s*:", ct, re.MULTILINE) and re.search(r"^\s*Left\s*:", ct, re.MULTILINE)
        ):
            return False, schema, detect_librime_version(rime_dir)

    librime_ver = detect_librime_version(rime_dir)
    ver_tuple = parse_semver_tuple(librime_ver)
    has_no_loop_in_default = False
    for cand in (rime_dir / "build/default.yaml", default_yaml):
        if cand.is_file():
            try:
                if "left_by_char_no_loop" in cand.read_text(encoding="utf-8", errors="replace"):
                    has_no_loop_in_default = True
                    break
            except OSError:
                pass

    if ver_tuple and ver_tuple < (1, 16, 0):
        return True, schema, librime_ver
    if has_no_loop_in_default and not ver_tuple:
        return True, schema, librime_ver
    return False, schema, librime_ver


def patch_rime_navigator_custom(existing: str | None, *, mode: str = "char") -> str:
    """Losslessly patch navigator/bindings under `patch:` in <schema>.custom.yaml."""
    if mode not in {"char", "syllable"}:
        raise ValueError("Unsupported cursor_nav mode. Choose 'char' or 'syllable'.")
    desired = (
        {
            "navigator/bindings/Left": "left_by_char",
            "navigator/bindings/Right": "right_by_char",
            "navigator/bindings/Shift+Left": "left_by_syllable",
            "navigator/bindings/Shift+Right": "right_by_syllable",
        }
        if mode == "char"
        else {
            "navigator/bindings/Left": "left_by_syllable",
            "navigator/bindings/Right": "right_by_syllable",
            "navigator/bindings/Shift+Left": "left_by_char",
            "navigator/bindings/Shift+Right": "right_by_char",
        }
    )

    if not existing or not existing.strip():
        lines = [
            "# Managed by imedoc — enable character-by-character Left/Right cursor editing in Rime preedit",
            "patch:",
        ]
        for k, v in desired.items():
            lines.append(f"  {k}: {v}")
        return "\n".join(lines) + "\n"

    raw_lines = existing.splitlines()
    out: list[str] = []
    seen: set[str] = set()
    has_patch = any(ln.strip() == "patch:" for ln in raw_lines)

    for ln in raw_lines:
        stripped = ln.strip()
        replaced = False
        for k, v in desired.items():
            if stripped.startswith(f"{k}:"):
                indent = len(ln) - len(ln.lstrip(" "))
                pad = " " * (indent if indent > 0 else 2)
                if k not in seen:
                    out.append(f"{pad}{k}: {v}")
                    seen.add(k)
                replaced = True
                break
        if not replaced:
            out.append(ln)

    if not has_patch:
        if out and out[-1].strip():
            out.append("")
        out.append("patch:")

    for k, v in desired.items():
        if k not in seen:
            out.append(f"  {k}: {v}")

    return "\n".join(out).rstrip("\n") + "\n"


def plan_tune_actions(
    snapshot: SystemSnapshot,
    *,
    layout: str | None = None,
    font: str | None = None,
    per_screen_dpi: bool | None = None,
    theme: str | None = None,
    hotkey: str | None = None,
    page_size: int | None = None,
    schema: str | None = None,
    slim_rime_ice: bool = False,
    fuzzy: str | list[str] | None = None,
    shift_behavior: str | None = None,
    preedit_mode: str | None = None,
    smart_punctuation: bool | None = None,
    cloud_pinyin: str | None = None,
    cursor_nav: str | None = None,
) -> list[FileFixAction]:
    """Build reversible FileFixActions for `imedoc tune`."""
    home = snapshot.home_dir
    fw = snapshot.active_framework
    actions: list[FileFixAction] = []

    if fw == "fcitx5" and any(v is not None for v in (layout, font, per_screen_dpi, theme)):
        ui_file = home / ".config/fcitx5/conf/classicui.conf"
        orig = ui_file.read_text(encoding="utf-8", errors="replace") if ui_file.is_file() else None
        desired = patch_classicui_conf(
            orig,
            layout=layout,
            font=font,
            per_screen_dpi=per_screen_dpi,
            theme=theme,
        )
        if orig != desired:
            actions.append(
                FileFixAction(
                    action_id="tune:classicui",
                    category="behavior",
                    target_path=ui_file,
                    description_en="Tune Fcitx5 candidate UI layout, font, HiDPI scaling, or theme",
                    description_zh="调优 Fcitx5 候选框横/竖排、字体、HiDPI 缩放或皮肤主题",
                    original_content=orig,
                    new_content=desired,
                )
            )

    if fw == "fcitx5" and hotkey:
        cfg_file = home / ".config/fcitx5/config"
        orig = cfg_file.read_text(encoding="utf-8", errors="replace") if cfg_file.is_file() else None
        desired = patch_fcitx5_trigger_hotkey(orig, hotkey)
        if orig != desired:
            actions.append(
                FileFixAction(
                    action_id="tune:hotkey",
                    category="behavior",
                    target_path=cfg_file,
                    description_en=f"Set Fcitx5 toggle hotkey to `{hotkey}` (avoids IDE Ctrl+Space conflict)",
                    description_zh=f"将 Fcitx5 切换快捷键设置为 `{hotkey}`（避免与 IDE 代码补全冲突）",
                    original_content=orig,
                    new_content=desired,
                )
            )

    if fw == "ibus" and layout is not None:
        ibus_rime_dir = home / ".config/ibus/rime"
        if ibus_rime_dir.is_dir():
            ibus_custom = ibus_rime_dir / "ibus_rime.custom.yaml"
            orig_ibus = ibus_custom.read_text(encoding="utf-8", errors="replace") if ibus_custom.is_file() else None
            desired_ibus = patch_ibus_rime_custom(orig_ibus, layout=layout)
            if orig_ibus != desired_ibus:
                actions.append(
                    FileFixAction(
                        action_id="tune:ibus-rime-layout",
                        category="rime",
                        target_path=ibus_custom,
                        description_en=f"Set IBus-Rime candidate layout to `{layout}` in {ibus_custom}",
                        description_zh=f"将 IBus-Rime 候选框设置为 `{layout}` 方向（{ibus_custom}）",
                        original_content=orig_ibus,
                        new_content=desired_ibus,
                    )
                )

    if cursor_nav is not None:
        rime_dir = home / ".config/ibus/rime" if fw == "ibus" else home / ".local/share/fcitx5/rime"
        if rime_dir.is_dir():
            family = detect_rime_dict_family(rime_dir)
            if schema is not None and family != "wanxiang":
                active_schema = (
                    resolve_frost_schema(schema) if family == "rime-frost" else resolve_rime_schema(schema)
                )
            else:
                active_schema = detect_active_rime_schema(rime_dir)
            sc_file = rime_dir / f"{active_schema}.custom.yaml"
            orig_sc = sc_file.read_text(encoding="utf-8", errors="replace") if sc_file.is_file() else None
            desired_sc = patch_rime_navigator_custom(orig_sc, mode=cursor_nav)
            if orig_sc != desired_sc:
                actions.append(
                    FileFixAction(
                        action_id=f"tune:rime-cursor-nav-{active_schema}",
                        category="rime",
                        target_path=sc_file,
                        description_en=f"Set Rime Left/Right preedit cursor movement to `{cursor_nav}` in {sc_file.name}",
                        description_zh=f"将 Rime 拼音内左右方向键光标移动设为「{'按字母逐字' if cursor_nav == 'char' else '按音节跳转'}」（{sc_file.name}）",
                        original_content=orig_sc,
                        new_content=desired_sc,
                    )
                )

    if page_size is not None or schema is not None or shift_behavior is not None:
        rime_dir = (
            home / ".config/ibus/rime"
            if fw == "ibus"
            else home / ".local/share/fcitx5/rime"
        )
        if rime_dir.is_dir():
            family = detect_rime_dict_family(rime_dir)
            if family == "wanxiang" and (schema is not None or page_size is not None):
                wx_file = rime_dir / "wanxiang.custom.yaml"
                orig_wx = wx_file.read_text(encoding="utf-8", errors="replace") if wx_file.is_file() else None
                algebra = resolve_wanxiang_algebra(schema) if schema is not None else None
                desired_wx = patch_wanxiang_custom(orig_wx, algebra_name=algebra, page_size=page_size)
                if orig_wx != desired_wx:
                    actions.append(
                        FileFixAction(
                            action_id="tune:wanxiang-custom",
                            category="rime",
                            target_path=wx_file,
                            description_en=f"Update Wanxiang layout (`{algebra or 'keep existing'}`) / page size ({page_size or 'keep existing'}) in {wx_file}",
                            description_zh=f"无损更新万象拼音方案（`{algebra or '保留原方案'}`）与候选词数量（{page_size or '保留原设置'}）",
                            original_content=orig_wx,
                            new_content=desired_wx,
                        )
                    )
                if shift_behavior is not None:
                    dc_file = rime_dir / "default.custom.yaml"
                    orig_dc = dc_file.read_text(encoding="utf-8", errors="replace") if dc_file.is_file() else None
                    desired_dc = patch_rime_default_custom(orig_dc, schema_id=None, shift_behavior=shift_behavior)
                    if orig_dc != desired_dc:
                        actions.append(
                            FileFixAction(
                                action_id="tune:rime-shift-behavior",
                                category="rime",
                                target_path=dc_file,
                                description_en=f"Set Rime Left Shift behavior to `{shift_behavior}` in {dc_file}",
                                description_zh=f"设置 Rime 左 Shift 中英切换行为为 `{shift_behavior}`",
                                original_content=orig_dc,
                                new_content=desired_dc,
                            )
                        )
            else:
                custom_file = rime_dir / "default.custom.yaml"
                orig = custom_file.read_text(encoding="utf-8", errors="replace") if custom_file.is_file() else None
                if schema is not None:
                    explicit_schema = (
                        resolve_frost_schema(schema) if family == "rime-frost" else resolve_rime_schema(schema)
                    )
                else:
                    explicit_schema = None
                desired = patch_rime_default_custom(
                    orig,
                    schema_id=explicit_schema,
                    page_size=page_size,
                    shift_behavior=shift_behavior,
                )
                if orig != desired:
                    actions.append(
                        FileFixAction(
                            action_id="tune:rime-default-custom",
                            category="rime",
                            target_path=custom_file,
                            description_en=f"Update Rime schema/page_size/Shift_L in {custom_file}",
                            description_zh=f"无损更新 Rime 方案、候选词数量或左 Shift 切换行为（{custom_file.name}）",
                            original_content=orig,
                            new_content=desired,
                        )
                    )

    if fuzzy is not None:
        fuzzy_pairs = parse_fuzzy_spec(fuzzy)
        rime_dir = home / ".config/ibus/rime" if fw == "ibus" else home / ".local/share/fcitx5/rime"
        if rime_dir.is_dir():
            family = detect_rime_dict_family(rime_dir)
            base_schema = {"wanxiang": "wanxiang", "rime-frost": "rime_frost"}.get(family, "rime_ice")
            target_schemas = [base_schema]
            if schema is not None and family != "wanxiang":
                req_sid = resolve_frost_schema(schema) if family == "rime-frost" else resolve_rime_schema(schema)
                if req_sid not in target_schemas:
                    target_schemas.append(req_sid)
            dc_path = rime_dir / "default.custom.yaml"
            if dc_path.is_file():
                for m in re.finditer(r"schema:\s*([A-Za-z0-9_]+)", dc_path.read_text(encoding="utf-8", errors="replace")):
                    if m.group(1) not in target_schemas:
                        target_schemas.append(m.group(1))
            label = ", ".join(fuzzy_pairs) if fuzzy_pairs else "none (cleared)"
            for sid in target_schemas:
                sc_custom = rime_dir / f"{sid}.custom.yaml"
                existing_idx = next((i for i, a in enumerate(actions) if a.target_path == sc_custom), None)
                disk_orig = sc_custom.read_text(encoding="utf-8", errors="replace") if sc_custom.is_file() else None
                base_sc = actions[existing_idx].new_content if existing_idx is not None else disk_orig
                desired_sc = patch_rime_fuzzy_custom(base_sc, fuzzy_pairs)
                if existing_idx is not None:
                    if desired_sc != actions[existing_idx].new_content:
                        prev = actions[existing_idx]
                        actions[existing_idx] = FileFixAction(
                            action_id=prev.action_id,
                            category=prev.category,
                            target_path=sc_custom,
                            description_en=f"{prev.description_en}; configure Rime fuzzy pinyin ({label})",
                            description_zh=f"{prev.description_zh}，并配置模糊音：{label}",
                            original_content=disk_orig,
                            new_content=desired_sc,
                        )
                elif disk_orig != desired_sc:
                    actions.append(
                        FileFixAction(
                            action_id=f"tune:fuzzy:{sid}",
                            category="rime",
                            target_path=sc_custom,
                            description_en=f"Configure Rime fuzzy pinyin ({label}) in {sc_custom.name}",
                            description_zh=f"在 {sc_custom.name} 中配置 Rime 模糊音：{label}",
                            original_content=disk_orig,
                            new_content=desired_sc,
                        )
                    )

    if fw == "fcitx5" and preedit_mode is not None:
        if preedit_mode not in PREEDIT_MODE_CHOICES:
            raise ValueError(f"Unsupported preedit mode '{preedit_mode}'. Choose from: {', '.join(PREEDIT_MODE_CHOICES)}")
        rime_dir_fc = home / ".local/share/fcitx5/rime"
        has_rime = rime_dir_fc.is_dir() or snapshot.is_installed("fcitx5-rime") or "rime" in snapshot.fcitx5_profile_ims
        has_pinyin = (
            snapshot.is_installed("fcitx5-chinese-addons")
            or any(im in {"pinyin", "shuangpin"} for im in snapshot.fcitx5_profile_ims)
            or (home / ".config/fcitx5/conf/pinyin.conf").is_file()
        )
        if has_rime or not has_pinyin:
            rime_conf = home / ".config/fcitx5/conf/rime.conf"
            orig_rc = rime_conf.read_text(encoding="utf-8", errors="replace") if rime_conf.is_file() else None
            desired_rc = patch_fcitx5_rime_conf(orig_rc, preedit_mode=preedit_mode)
            if orig_rc != desired_rc:
                actions.append(
                    FileFixAction(
                        action_id="tune:fcitx5-rime-preedit",
                        category="behavior",
                        target_path=rime_conf,
                        description_en=f"Set Fcitx5-Rime PreeditMode to `{preedit_mode}` in rime.conf (fixes Electron/IDE cursor flicker)",
                        description_zh=f"将 Fcitx5-Rime 内嵌预编辑模式设为 `{preedit_mode}`（缓解 Electron/IDE 光标闪烁）",
                        original_content=orig_rc,
                        new_content=desired_rc,
                    )
                )

    if fw == "fcitx5" and smart_punctuation is not None:
        punc_conf = home / ".config/fcitx5/conf/punctuation.conf"
        orig_pc = punc_conf.read_text(encoding="utf-8", errors="replace") if punc_conf.is_file() else None
        desired_pc = patch_fcitx5_punctuation_conf(orig_pc, half_width_after_latin_or_number=smart_punctuation)
        if orig_pc != desired_pc:
            actions.append(
                FileFixAction(
                    action_id="tune:fcitx5-punctuation",
                    category="behavior",
                    target_path=punc_conf,
                    description_en=f"Set HalfWidthPuncAfterLetterOrNumber={smart_punctuation} in punctuation.conf",
                    description_zh=f"配置数字/英文后自动半角标点（HalfWidthPuncAfterLetterOrNumber={smart_punctuation}，避免 `3.14` 变 `3。14`）",
                    original_content=orig_pc,
                    new_content=desired_pc,
                )
            )

    if fw == "fcitx5":
        if cloud_pinyin is not None and cloud_pinyin not in CLOUD_PINYIN_CHOICES:
            raise ValueError(f"Unsupported cloud pinyin option '{cloud_pinyin}'. Choose from: {', '.join(CLOUD_PINYIN_CHOICES)}")
        pinyin_conf = home / ".config/fcitx5/conf/pinyin.conf"
        uses_fcitx5_pinyin = (
            snapshot.is_installed("fcitx5-chinese-addons")
            or any(im in {"pinyin", "shuangpin"} for im in snapshot.fcitx5_profile_ims)
            or pinyin_conf.is_file()
            or cloud_pinyin is not None
        )
        if uses_fcitx5_pinyin and any(v is not None for v in (page_size, schema, preedit_mode, cloud_pinyin, fuzzy)):
            sp_prof = FCITX5_SHUANGPIN_PROFILE_MAP.get(schema.strip().lower()) if schema is not None else None
            fp_list = parse_fuzzy_spec(fuzzy) if fuzzy is not None else None
            cp_enabled = (cloud_pinyin != "off") if cloud_pinyin is not None else None
            orig_py = pinyin_conf.read_text(encoding="utf-8", errors="replace") if pinyin_conf.is_file() else None
            desired_py = patch_fcitx5_pinyin_conf(
                orig_py,
                page_size=page_size,
                shuangpin_profile=sp_prof,
                preedit_mode=preedit_mode,
                cloud_pinyin_enabled=cp_enabled,
                fuzzy_pairs=fp_list,
            )
            if orig_py != desired_py:
                actions.append(
                    FileFixAction(
                        action_id="tune:fcitx5-pinyin-conf",
                        category="behavior",
                        target_path=pinyin_conf,
                        description_en="Update Fcitx5 built-in Pinyin settings (Shuangpin/Fuzzy/PageSize/Preedit/CloudPinyin)",
                        description_zh="更新 Fcitx5 内置拼音配置（双拼/模糊音/候选数/预编辑/云拼音）",
                        original_content=orig_py,
                        new_content=desired_py,
                    )
                )
        if cloud_pinyin in {"baidu", "google"}:
            cp_conf = home / ".config/fcitx5/conf/cloudpinyin.conf"
            orig_cp = cp_conf.read_text(encoding="utf-8", errors="replace") if cp_conf.is_file() else None
            desired_cp = patch_fcitx5_cloudpinyin_conf(orig_cp, backend=cloud_pinyin)
            if orig_cp != desired_cp:
                actions.append(
                    FileFixAction(
                        action_id="tune:fcitx5-cloudpinyin-backend",
                        category="behavior",
                        target_path=cp_conf,
                        description_en=f"Set Fcitx5 Cloud Pinyin backend to `{cloud_pinyin}` in cloudpinyin.conf",
                        description_zh=f"将 Fcitx5 云拼音后端设为 `{cloud_pinyin}`（国内建议 baidu 防 GoogleCN 超时）",
                        original_content=orig_cp,
                        new_content=desired_cp,
                    )
                )

    if slim_rime_ice:
        candidate_dirs = (
            [home / ".config/ibus/rime", home / ".local/share/fcitx5/rime"]
            if fw == "ibus"
            else [home / ".local/share/fcitx5/rime", home / ".config/ibus/rime"]
        )
        for rdir in candidate_dirs:
            dict_file = rdir / "rime_ice.dict.yaml"
            if not dict_file.is_file():
                continue
            orig_dict = dict_file.read_text(encoding="utf-8", errors="replace")
            desired_dict = slim_rime_ice_dict_yaml(orig_dict)
            if orig_dict != desired_dict:
                actions.append(
                    FileFixAction(
                        action_id=f"tune:rime-ice-slim:{rdir.parent.name}",
                        category="rime",
                        target_path=dict_file,
                        description_en=f"Slim `rime_ice.dict.yaml` (comment out heavy `cn_dicts/tencent` & `cn_dicts/others`) in {dict_file}",
                        description_zh=f"无损精简雾凇词库（注释重型 `cn_dicts/tencent` 与 `cn_dicts/others`，保留核心词库）：{dict_file}",
                        original_content=orig_dict,
                        new_content=desired_dict,
                    )
                )

    return [a for a in actions if not a.is_noop]


def update_rime_dictionary(
    rime_dir: Path,
    *,
    home_dir: Path | None = None,
    dry_run: bool = False,
    mirror: str | None = None,
) -> list[str]:
    """Safely update a git-managed Rime dictionary while preserving customizations & `--slim-rime-ice`."""
    if not (rime_dir / ".git").is_dir():
        raise FileNotFoundError(f"Not a git-managed Rime directory: {rime_dir}")

    log: list[str] = []
    protected = [
        p
        for p in rime_dir.iterdir()
        if p.is_file()
        and (
            p.name.endswith(".custom.yaml")
            or p.name.startswith("imedoc_")
            or p.name in {"custom_phrase.txt", "user.yaml"}
        )
    ]
    slim_dict_path = rime_dir / "rime_ice.dict.yaml"
    was_slimmed = (
        slim_dict_path.is_file()
        and "# [imedoc slim]" in slim_dict_path.read_text(encoding="utf-8", errors="replace")
    )

    if dry_run:
        log.append(f"[DRY RUN] Would snapshot {len(protected)} user file(s) in {rime_dir}")
        if was_slimmed:
            log.append("[DRY RUN] Detected --slim-rime-ice patch; would cleanly restore before pull and re-apply after pull")
        log.append(f"[DRY RUN] Would run: git -C {rime_dir} pull --ff-only")
        log.append(f"[DRY RUN] Would run: rime_deployer --build {rime_dir} /usr/share/rime-data {rime_dir / 'build'}")
        return log

    if protected:
        bid, _ = create_backup(protected, tag="update-rime", home_dir=home_dir)
        log.append(f"Protected {len(protected)} user file(s) in backup snapshot {bid}")

    if was_slimmed:
        subprocess.run(["git", "-C", str(rime_dir), "checkout", "--", "rime_ice.dict.yaml"], capture_output=True, check=False)
        log.append("Temporarily restored rime_ice.dict.yaml before upstream git pull.")

    pull = subprocess.run(
        ["git", "-C", str(rime_dir), "pull", "--ff-only"],
        capture_output=True,
        text=True,
        check=False,
    )
    if pull.returncode != 0 and mirror:
        from .setup_flow import probe_best_mirror, resolve_git_url

        orig_url = subprocess.run(
            ["git", "-C", str(rime_dir), "remote", "get-url", "origin"],
            capture_output=True,
            text=True,
            check=False,
        ).stdout.strip()
        if orig_url.startswith("https://github.com/"):
            chosen_mirror = mirror
            if mirror.strip().lower() == "auto":
                best, _ = probe_best_mirror()
                chosen_mirror = best or ""
            if chosen_mirror:
                mirror_url = resolve_git_url(orig_url, mirror=chosen_mirror)
                fetch = subprocess.run(
                    ["git", "-C", str(rime_dir), "fetch", mirror_url, "HEAD"],
                    capture_output=True,
                    text=True,
                    check=False,
                )
                if fetch.returncode == 0:
                    pull = subprocess.run(
                        ["git", "-C", str(rime_dir), "merge", "--ff-only", "FETCH_HEAD"],
                        capture_output=True,
                        text=True,
                        check=False,
                    )
                    if pull.returncode == 0:
                        log.append(f"Fetched update via mirror: {mirror_url}")

    if pull.returncode != 0:
        if was_slimmed and slim_dict_path.is_file():
            slim_dict_path.write_text(
                slim_rime_ice_dict_yaml(slim_dict_path.read_text(encoding="utf-8", errors="replace")),
                encoding="utf-8",
            )
        raise RuntimeError(f"git pull failed: {pull.stderr.strip() or pull.stdout.strip()}")
    log.append(pull.stdout.strip() or "Already up to date.")

    if was_slimmed and slim_dict_path.is_file():
        slim_dict_path.write_text(
            slim_rime_ice_dict_yaml(slim_dict_path.read_text(encoding="utf-8", errors="replace")),
            encoding="utf-8",
        )
        log.append("Re-applied lossless --slim-rime-ice patch cleanly.")

    if shutil.which("rime_deployer"):
        build_dir = rime_dir / "build"
        build_dir.mkdir(parents=True, exist_ok=True)
        dep = subprocess.run(
            ["rime_deployer", "--build", str(rime_dir), "/usr/share/rime-data", str(build_dir)],
            capture_output=True,
            text=True,
            check=False,
        )
        if dep.returncode != 0:
            raise RuntimeError(f"rime_deployer failed: {dep.stderr.strip()}")
        log.append("Re-compiled Rime schemas and dictionary.")

    from .fixer import reload_fcitx5_live

    reload_fcitx5_live(home_dir or Path.home(), deploy_rime=True)
    log.append("Reloaded Fcitx5 & Rime engine.")

    return log
