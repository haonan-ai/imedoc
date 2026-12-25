"""Lossless .desktop Exec= parser and idempotent patcher.

Preserves original sections, comments, StartupWMClass, and field codes (%F/%U/%f/%u).
"""

from __future__ import annotations

import re
import shlex
from dataclasses import dataclass

FIELD_CODES = {"%f", "%F", "%u", "%U", "%d", "%D", "%n", "%N", "%i", "%c", "%k", "%v", "%m", "@@u", "@@"}
ENV_ASSIGN_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*=.*$")


@dataclass(frozen=True)
class ExecPatchSpec:
    env_vars: dict[str, str]
    cli_flags: tuple[str, ...] = ()
    remove_flag_prefixes: tuple[str, ...] = ()


def extract_exec_lines(desktop_content: str) -> tuple[str, ...]:
    lines: list[str] = []
    for raw in desktop_content.splitlines():
        stripped = raw.strip()
        if stripped.startswith("Exec="):
            lines.append(stripped[len("Exec="):])
    return tuple(lines)


def _format_token(tok: str) -> str:
    if not tok:
        return '""'
    if any(ch in tok for ch in (' ', '\t', '"', "'", '$', '`', '\\', ';', '&', '|', '(', ')')):
        # Use double quotes in .desktop Exec lines when quoting is required
        escaped = tok.replace("\\", "\\\\").replace('"', '\\"')
        return f'"{escaped}"'
    return tok


def _flag_key(flag: str) -> str:
    if "=" in flag:
        return flag.split("=", 1)[0]
    return flag


def patch_exec_value(exec_value: str, spec: ExecPatchSpec) -> str:
    """Idempotently inject env vars and/or CLI flags into a .desktop Exec= value."""
    try:
        tokens = shlex.split(exec_value)
    except ValueError:
        tokens = exec_value.split()

    if not tokens:
        return exec_value

    idx = 0
    existing_env: dict[str, str] = {}
    had_env_cmd = False

    if tokens[0] in {"env", "/usr/bin/env"}:
        had_env_cmd = True
        idx = 1
        while idx < len(tokens) and ENV_ASSIGN_RE.match(tokens[idx]):
            k, v = tokens[idx].split("=", 1)
            existing_env[k] = v
            idx += 1
    else:
        while idx < len(tokens) and ENV_ASSIGN_RE.match(tokens[idx]):
            k, v = tokens[idx].split("=", 1)
            existing_env[k] = v
            idx += 1

    if idx >= len(tokens):
        return exec_value

    executable = tokens[idx]
    rest = tokens[idx + 1 :]

    # Split trailing field codes (e.g. %U, %F, @@u %U @@)
    split_pos = len(rest)
    while split_pos > 0 and rest[split_pos - 1] in FIELD_CODES:
        split_pos -= 1
    args = list(rest[:split_pos])
    field_codes = list(rest[split_pos:])

    # Remove conflicting flags if requested
    if spec.remove_flag_prefixes:
        filtered: list[str] = []
        skip_next = False
        for i, arg in enumerate(args):
            if skip_next:
                skip_next = False
                continue
            key = _flag_key(arg)
            if any(key == pref or arg.startswith(pref + "=") for pref in spec.remove_flag_prefixes):
                # If flag took a separate value token (e.g. --ozone-platform wayland), drop that value too
                if "=" not in arg and i + 1 < len(args) and not args[i + 1].startswith("-"):
                    skip_next = True
                continue
            filtered.append(arg)
        args = filtered

    # Merge desired CLI flags without duplicating existing keys
    desired_flag_keys = {_flag_key(f): f for f in spec.cli_flags}
    updated_args: list[str] = []
    seen_keys: set[str] = set()
    for arg in args:
        k = _flag_key(arg)
        if k in desired_flag_keys:
            if k not in seen_keys:
                updated_args.append(desired_flag_keys[k])
                seen_keys.add(k)
        else:
            updated_args.append(arg)

    for flag in spec.cli_flags:
        k = _flag_key(flag)
        if k not in seen_keys:
            updated_args.append(flag)
            seen_keys.add(k)

    # Merge env vars (preserve existing unrelated env vars, update target ones)
    merged_env = dict(existing_env)
    for k, v in spec.env_vars.items():
        merged_env[k] = v

    out_tokens: list[str] = []
    if merged_env:
        out_tokens.append("env")
        for k, v in merged_env.items():
            out_tokens.append(f"{k}={v}")
    elif had_env_cmd:
        out_tokens.append("env")

    out_tokens.append(executable)
    out_tokens.extend(updated_args)
    out_tokens.extend(field_codes)

    return " ".join(_format_token(tok) for tok in out_tokens)


def patch_desktop_content(desktop_content: str, spec: ExecPatchSpec) -> str:
    """Patch all Exec= lines in a .desktop file while preserving everything else verbatim."""
    lines = desktop_content.splitlines(keepends=True)
    out: list[str] = []
    for line in lines:
        if line.startswith("Exec="):
            ending = "\n" if line.endswith("\n") else ""
            raw_val = line[len("Exec="):].rstrip("\r\n")
            patched = patch_exec_value(raw_val, spec)
            out.append(f"Exec={patched}{ending}")
        else:
            out.append(line)
    return "".join(out)


def exec_needs_patch(desktop_content: str, spec: ExecPatchSpec) -> bool:
    """Return True if patching this desktop file would actually change any Exec= line."""
    return patch_desktop_content(desktop_content, spec) != desktop_content
