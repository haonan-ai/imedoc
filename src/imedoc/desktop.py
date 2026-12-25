"""Lossless .desktop Exec= parser and idempotent patcher.

Preserves original sections, comments, StartupWMClass, Flatpak sandboxes, and field codes (%F/%U/%f/%u).
"""

from __future__ import annotations

import re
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


def _split_desktop_exec(exec_value: str) -> list[str]:
    """Tokenize a Desktop Entry Exec= string honoring single/double quotes and `\\\"`, `\\$`, `\\``, `\\\\`."""
    tokens: list[str] = []
    buf: list[str] = []
    in_token = False
    quote: str | None = None
    i = 0
    n = len(exec_value)
    while i < n:
        ch = exec_value[i]
        if quote == "'":
            if ch == "'":
                quote = None
            else:
                buf.append(ch)
            i += 1
            continue
        if quote == '"':
            if ch == '"':
                quote = None
                i += 1
                continue
            if ch == "\\" and i + 1 < n and exec_value[i + 1] in {'"', "\\", "$", "`"}:
                buf.append(exec_value[i + 1])
                i += 2
                continue
            buf.append(ch)
            i += 1
            continue

        if ch in {" ", "\t"}:
            if in_token:
                tokens.append("".join(buf))
                buf = []
                in_token = False
            i += 1
            continue
        if ch in {'"', "'"}:
            in_token = True
            quote = ch
            i += 1
            continue
        if ch == "\\" and i + 1 < n:
            in_token = True
            buf.append(exec_value[i + 1])
            i += 2
            continue
        in_token = True
        buf.append(ch)
        i += 1

    if in_token:
        tokens.append("".join(buf))
    return tokens


def _format_token(tok: str) -> str:
    if not tok:
        return '""'
    if any(ch in tok for ch in (" ", "\t", '"', "'", "$", "`", "\\", ";", "&", "|", "(", ")")):
        # FreeDesktop Desktop Entry Spec 1.5: escape \, ", $, and ` inside double quotes
        escaped = (
            tok.replace("\\", "\\\\")
            .replace('"', '\\"')
            .replace("$", "\\$")
            .replace("`", "\\`")
        )
        return f'"{escaped}"'
    return tok


def _flag_key(flag: str) -> str:
    if "=" in flag:
        return flag.split("=", 1)[0]
    return flag


def _is_flatpak_exe(executable: str) -> bool:
    return executable in {"flatpak", "/usr/bin/flatpak"}


def patch_exec_value(exec_value: str, spec: ExecPatchSpec) -> str:
    """Idempotently inject env vars and/or CLI flags into a .desktop Exec= value."""
    tokens = _split_desktop_exec(exec_value)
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

    is_flatpak_run = _is_flatpak_exe(executable) and bool(args) and args[0] == "run"
    flatpak_existing_env: dict[str, str] = {}
    if is_flatpak_run:
        cleaned_fp_args: list[str] = [args[0]]
        for arg in args[1:]:
            if arg.startswith("--env=") and "=" in arg[len("--env="):]:
                ek, ev = arg[len("--env="):].split("=", 1)
                flatpak_existing_env[ek] = ev
            else:
                cleaned_fp_args.append(arg)
        args = cleaned_fp_args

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

    out_tokens: list[str] = []
    if is_flatpak_run:
        # Inject environment variables INSIDE the Flatpak sandbox via `flatpak run --env=K=V`
        merged_fp_env = dict(existing_env)
        merged_fp_env.update(flatpak_existing_env)
        merged_fp_env.update(spec.env_vars)
        fp_env_flags = [f"--env={k}={v}" for k, v in merged_fp_env.items()]
        out_tokens.append(executable)
        out_tokens.append("run")
        out_tokens.extend(fp_env_flags)
        out_tokens.extend(updated_args[1:])
        out_tokens.extend(field_codes)
    else:
        merged_env = dict(existing_env)
        for k, v in spec.env_vars.items():
            merged_env[k] = v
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
