"""Dependency-injectable system probe for Ubuntu/Linux IME diagnostics."""

from __future__ import annotations

import json
import os
import platform
import re
import subprocess
from collections.abc import Callable
from pathlib import Path
from typing import Any

from .apps import match_app_rule
from .desktop import extract_exec_lines
from .models import (
    ARCH_FAMILY_IDS,
    RPM_FAMILY_IDS,
    SUSE_FAMILY_IDS,
    BottleInfo,
    EnvVarOccurrence,
    InstalledApp,
    PackageStatus,
    SystemSnapshot,
)

IME_ENV_KEYS = {
    "GTK_IM_MODULE",
    "GTK_IM_MODULES",
    "QT_IM_MODULE",
    "QT_IM_MODULES",
    "XMODIFIERS",
    "SDL_IM_MODULE",
    "GLFW_IM_MODULE",
    "INPUT_METHOD",
    "IM_CONFIG_PHASE",
}

ENV_LINE_RE = re.compile(
    r"^\s*(?:export\s+)?([A-Za-z_][A-Za-z0-9_]*)\s*=\s*(.+?)\s*$"
)

CommandRunner = Callable[[list[str]], tuple[int, str]]


def default_command_runner(cmd: list[str]) -> tuple[int, str]:
    try:
        proc = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=5,
            check=False,
        )
        return proc.returncode, proc.stdout
    except (OSError, subprocess.SubprocessError):
        return 127, ""


def normalize_desktop(raw: str) -> str:
    low = raw.lower()
    if "gnome" in low or "ubuntu" in low or "unity" in low:
        return "gnome"
    if "kde" in low or "plasma" in low:
        return "kde"
    if "xfce" in low:
        return "xfce"
    if "sway" in low:
        return "sway"
    if "hyprland" in low:
        return "hyprland"
    if "niri" in low:
        return "niri"
    if "cinnamon" in low:
        return "cinnamon"
    if "mate" in low:
        return "mate"
    return "unknown"


def _strip_quotes(val: str) -> str:
    val = val.strip()
    if len(val) >= 2 and val[0] == val[-1] and val[0] in {'"', "'"}:
        return val[1:-1]
    # Strip trailing inline comment outside quotes
    if " #" in val:
        val = val.split(" #", 1)[0].strip()
    return val


def parse_env_file(path: Path) -> list[EnvVarOccurrence]:
    if not path.is_file():
        return []
    out: list[EnvVarOccurrence] = []
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return []
    for lineno, line in enumerate(text.splitlines(), start=1):
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        m = ENV_LINE_RE.match(stripped)
        if not m:
            continue
        key, raw_val = m.group(1), m.group(2)
        if key in IME_ENV_KEYS:
            # Handle PAM syntax like `GTK_IM_MODULE DEFAULT=fcitx`
            cleaned = _strip_quotes(raw_val)
            out.append(EnvVarOccurrence(key=key, value=cleaned, source=str(path), line_number=lineno))
    return out


def parse_flatpak_override_file(path: Path) -> list[EnvVarOccurrence]:
    """Parse IME variables under [Environment] in a Flatpak override file."""
    if not path.is_file():
        return []
    out: list[EnvVarOccurrence] = []
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return []
    in_env = False
    for lineno, line in enumerate(text.splitlines(), start=1):
        stripped = line.strip()
        if not stripped or stripped.startswith(("#", ";")):
            continue
        if stripped.startswith("[") and stripped.endswith("]"):
            in_env = stripped == "[Environment]"
            continue
        if not in_env or "=" not in stripped:
            continue
        key, raw_val = stripped.split("=", 1)
        key = key.strip()
        if key in IME_ENV_KEYS:
            out.append(EnvVarOccurrence(key=key, value=_strip_quotes(raw_val), source=str(path), line_number=lineno))
    return out


def parse_bottle_yml_env(path: Path) -> tuple[str, dict[str, str]]:
    """Zero-dependency extractor for bottle Name and Environment_Variables in bottle.yml."""
    if not path.is_file():
        return path.parent.name, {}
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return path.parent.name, {}
    bottle_name = path.parent.name
    env_vars: dict[str, str] = {}
    in_env_block = False
    block_indent: int | None = None
    for line in text.splitlines():
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        indent = len(line) - len(line.lstrip(" "))
        stripped = line.strip()
        if indent == 0:
            if stripped.startswith("Name:"):
                val = _strip_quotes(stripped.split(":", 1)[1])
                if val:
                    bottle_name = val
            in_env_block = stripped.startswith("Environment_Variables:")
            block_indent = None
            # Handle inline empty dict `Environment_Variables: {}`
            if in_env_block and stripped.split(":", 1)[1].strip() in {"{}", "null", "~"}:
                in_env_block = False
            continue
        if in_env_block:
            if block_indent is None:
                block_indent = indent
            if indent < block_indent:
                in_env_block = False
                continue
            if ":" in stripped:
                k, v = stripped.split(":", 1)
                k = _strip_quotes(k)
                v = _strip_quotes(v)
                if k:
                    env_vars[k] = v
    return bottle_name, env_vars


def _parse_jsonc(text: str) -> Any:
    """Parse JSONC (// line comments, /* */ block comments, trailing commas) without external deps."""
    buf: list[str] = []
    i = 0
    n = len(text)
    in_str = False
    while i < n:
        ch = text[i]
        if in_str:
            buf.append(ch)
            if ch == "\\" and i + 1 < n:
                buf.append(text[i + 1])
                i += 2
                continue
            if ch == '"':
                in_str = False
            i += 1
            continue
        if ch == '"':
            in_str = True
            buf.append(ch)
            i += 1
            continue
        if ch == "/" and i + 1 < n:
            nxt = text[i + 1]
            if nxt == "/":
                i += 2
                while i < n and text[i] != "\n":
                    i += 1
                continue
            if nxt == "*":
                end = text.find("*/", i + 2)
                if end == -1:
                    return None
                i = end + 2
                continue
        buf.append(ch)
        i += 1

    stripped = "".join(buf)
    cleaned: list[str] = []
    i = 0
    m = len(stripped)
    in_str = False
    while i < m:
        ch = stripped[i]
        if in_str:
            cleaned.append(ch)
            if ch == "\\" and i + 1 < m:
                cleaned.append(stripped[i + 1])
                i += 2
                continue
            if ch == '"':
                in_str = False
            i += 1
            continue
        if ch == '"':
            in_str = True
            cleaned.append(ch)
            i += 1
            continue
        if ch == ",":
            j = i + 1
            while j < m and stripped[j] in " \t\r\n":
                j += 1
            if j < m and stripped[j] in "}]":
                i += 1
                continue
        cleaned.append(ch)
        i += 1

    try:
        return json.loads("".join(cleaned))
    except (ValueError, TypeError):
        return None


def _is_hidden_desktop_entry(content: str) -> bool:
    """Return True if [Desktop Entry] declares NoDisplay=true or Hidden=true."""
    in_main = False
    for line in content.splitlines():
        stripped = line.strip()
        if stripped.startswith("["):
            in_main = stripped == "[Desktop Entry]"
            continue
        if in_main and stripped.lower() in {"nodisplay=true", "hidden=true"}:
            return True
    return False


class SystemProbe:
    """Collects a complete read-only SystemSnapshot.

    root_dir and home_dir can be overridden for deterministic isolated testing.
    """

    def __init__(
        self,
        root_dir: Path | None = None,
        home_dir: Path | None = None,
        env: dict[str, str] | None = None,
        run_cmd: CommandRunner | None = None,
        session_override: str | None = None,
        desktop_override: str | None = None,
    ) -> None:
        self.root_dir = root_dir or Path("/")
        self.home_dir = home_dir or Path.home()
        self.env = dict(os.environ) if env is None else dict(env)
        self.run_cmd = run_cmd or default_command_runner
        self.session_override = session_override
        self.desktop_override = desktop_override

    def _sys_path(self, rel: str) -> Path:
        return self.root_dir / rel.lstrip("/")

    def _read_os_release(self) -> tuple[str, str, str, str, str, bool]:
        path = self._sys_path("/etc/os-release")
        data: dict[str, str] = {}
        if path.is_file():
            for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
                if "=" in line and not line.startswith("#"):
                    k, v = line.split("=", 1)
                    data[k.strip()] = _strip_quotes(v)
        os_id = data.get("ID", "unknown").lower()
        variant_id = data.get("VARIANT_ID", "").lower()
        immutable_ids = {"bazzite", "aurora", "bluefin", "silverblue", "kinoite"}
        immutable_variants = {"silverblue", "kinoite", "sericea", "sway-atomic", "budgie-atomic", "cosmic-atomic", "bazzite"}
        is_immutable = (
            os_id in immutable_ids
            or variant_id in immutable_variants
            or self._sys_path("/run/ostree-booted").exists()
        )
        return (
            os_id,
            data.get("ID_LIKE", "").lower(),
            data.get("PRETTY_NAME", data.get("NAME", "Unknown Linux")),
            data.get("VERSION_ID", ""),
            data.get("VERSION_CODENAME", ""),
            is_immutable,
        )

    def _detect_packages(self, prefer_pkg_manager: str = "apt") -> dict[str, PackageStatus]:
        pkgs: dict[str, PackageStatus] = {}
        tokens = (
            "fcitx",
            "ibus",
            "rime",
            "sogou",
            "mozc",
            "hangul",
            "im-config",
            "imsettings",
            "noto",
            "cjk",
            "kimpanel",
        )

        def _query_pacman() -> dict[str, PackageStatus]:
            out_pkgs: dict[str, PackageStatus] = {}
            rc, out = self.run_cmd(["pacman", "-Q"])
            if rc == 0:
                for line in out.splitlines():
                    parts = line.strip().split()
                    if len(parts) >= 2 and any(tok in parts[0] for tok in tokens):
                        out_pkgs[parts[0]] = PackageStatus(name=parts[0], state="ii", version=parts[1])
            return out_pkgs

        def _query_rpm() -> dict[str, PackageStatus]:
            out_pkgs: dict[str, PackageStatus] = {}
            rc, out = self.run_cmd(["rpm", "-qa", "--qf", "%{NAME}\t%{VERSION}-%{RELEASE}\n"])
            if rc == 0:
                for line in out.splitlines():
                    parts = line.strip().split("\t")
                    if len(parts) >= 2 and any(tok in parts[0].lower() for tok in tokens):
                        out_pkgs[parts[0]] = PackageStatus(name=parts[0], state="ii", version=parts[1])
            return out_pkgs

        if prefer_pkg_manager == "pacman":
            pac = _query_pacman()
            if pac:
                return pac
        elif prefer_pkg_manager in {"dnf", "zypper"}:
            rpm = _query_rpm()
            if rpm:
                return rpm

        rc, out = self.run_cmd(["dpkg-query", "-W", "-f=${db:Status-Abbrev}\t${Package}\t${Version}\n"])
        if rc != 0:
            return _query_pacman() or _query_rpm()
        for line in out.splitlines():
            parts = line.split("\t")
            if len(parts) < 2:
                continue
            status = parts[0].strip()[:2]
            name = parts[1].strip()
            version = parts[2].strip() if len(parts) > 2 else ""
            if any(tok in name for tok in tokens):
                pkgs[name] = PackageStatus(name=name, state=status, version=version)
        return pkgs

    def _detect_running_daemons(self) -> set[str]:
        rc, out = self.run_cmd(["ps", "-eo", "comm"])
        running: set[str] = set()
        if rc != 0:
            return running
        for line in out.splitlines():
            comm = line.strip()
            if comm == "fcitx5":
                running.add("fcitx5")
            elif comm == "fcitx":
                running.add("fcitx4")
            elif comm in {"ibus-daemon", "ibus-x11"}:
                running.add("ibus")
        return running

    def _detect_im_config(self) -> tuple[str, str]:
        rc, out = self.run_cmd(["im-config", "-m"])
        if rc != 0:
            return "", ""
        lines = [ln.strip() for ln in out.splitlines() if ln.strip()]
        # im-config -m outputs 5 lines (from /usr/bin/im-config):
        #   0: IM_CONFIG_ACTIVE0    (system default)
        #   1: IM_CONFIG_ACTIVE     (user/active configured IM, or "default")
        #   2: IM_CONFIG_AUTOMATIC  (resolved automatic IM when ACTIVE == "default")
        #   3: IM_CONFIG_PREFERRED  (preferred IM)
        #   4: IM_CONFIG_AUTOBASE   (fallback base, always "ibus" on Ubuntu GNOME)
        if len(lines) >= 3:
            active = lines[1] if lines[1] not in {"", "default"} else lines[2]
            auto = lines[2]
            return active, auto
        if len(lines) == 2:
            return lines[1], lines[0]
        if lines:
            return lines[0], lines[0]
        return "", ""

    def _detect_fcitx5_profile_ims(self) -> tuple[str, ...]:
        prof = self.home_dir / ".config/fcitx5/profile"
        if not prof.is_file():
            return ()
        ims: list[str] = []
        in_item = False
        try:
            text = prof.read_text(encoding="utf-8", errors="replace")
        except OSError:
            return ()
        for line in text.splitlines():
            stripped = line.strip()
            if stripped.startswith("["):
                in_item = "/Items/" in stripped
                continue
            if in_item and stripped.startswith("Name="):
                val = stripped[len("Name="):].strip()
                if val:
                    ims.append(val)
        return tuple(ims)

    def _detect_env_occurrences(self) -> list[EnvVarOccurrence]:
        candidates = [
            self._sys_path("/etc/environment"),
            self.home_dir / ".profile",
            self.home_dir / ".bashrc",
            self.home_dir / ".zshrc",
            self.home_dir / ".xprofile",
            self.home_dir / ".pam_environment",
        ]
        env_d = self.home_dir / ".config/environment.d"
        if env_d.is_dir():
            candidates.extend(sorted(env_d.glob("*.conf")))
        plasma_env = self.home_dir / ".config/plasma-workspace/env"
        if plasma_env.is_dir():
            candidates.extend(sorted(plasma_env.glob("*.sh")))
        uwsm_dir = self.home_dir / ".config/uwsm"
        if uwsm_dir.is_dir():
            for name in ("env", "env-hyprland", "env-sway"):
                p_uwsm = uwsm_dir / name
                if p_uwsm.is_file():
                    candidates.append(p_uwsm)

        occurrences: list[EnvVarOccurrence] = []
        for path in candidates:
            occurrences.extend(parse_env_file(path))
        flatpak_overrides = self.home_dir / ".local/share/flatpak/overrides"
        if flatpak_overrides.is_dir():
            for fp in sorted(flatpak_overrides.iterdir()):
                if fp.is_file():
                    occurrences.extend(parse_flatpak_override_file(fp))
        return occurrences

    def _detect_kde_wayland_im(self) -> tuple[bool, str]:
        kwinrc = self.home_dir / ".config/kwinrc"
        if not kwinrc.is_file():
            return False, ""
        in_wayland = False
        im_val = ""
        try:
            text = kwinrc.read_text(encoding="utf-8", errors="replace")
        except OSError:
            return True, ""
        for line in text.splitlines():
            stripped = line.strip()
            if not stripped or stripped.startswith(("#", ";")):
                continue
            if stripped.startswith("[") and stripped.endswith("]"):
                in_wayland = stripped == "[Wayland]"
                continue
            if in_wayland and "=" in stripped:
                k, v = stripped.split("=", 1)
                base_k = k.split("[", 1)[0].strip()
                if base_k == "InputMethod":
                    im_val = v.strip()
        return True, im_val

    def _detect_hyprland_fcitx5(self) -> tuple[bool, bool]:
        hconf = self.home_dir / ".config/hypr/hyprland.conf"
        if not hconf.is_file():
            return False, False
        try:
            text = hconf.read_text(encoding="utf-8", errors="replace")
        except OSError:
            return True, False
        for line in text.splitlines():
            stripped = line.strip()
            if not stripped or stripped.startswith("#"):
                continue
            low = stripped.lower()
            if low.startswith(("exec-once", "exec")) and "fcitx5" in low:
                return True, True
        return True, False

    def _detect_niri_fcitx5(self) -> tuple[bool, bool]:
        nconf = self.home_dir / ".config/niri/config.kdl"
        if not nconf.is_file():
            return False, False
        try:
            text = nconf.read_text(encoding="utf-8", errors="replace")
        except OSError:
            return True, False
        for line in text.splitlines():
            stripped = line.strip()
            if not stripped or stripped.startswith("//"):
                continue
            code = stripped.split("//", 1)[0].strip().lower()
            if code.startswith("spawn-at-startup") and "fcitx5" in code:
                return True, True
        return True, False

    def _detect_bottles(self) -> list[BottleInfo]:
        roots = [
            (self.home_dir / ".var/app/com.usebottles.bottles/data/bottles/bottles", True),
            (self.home_dir / ".local/share/bottles/bottles", False),
        ]
        bottles: list[BottleInfo] = []
        for root, is_flatpak in roots:
            if not root.is_dir():
                continue
            for yml in sorted(root.glob("*/bottle.yml")):
                name, env_vars = parse_bottle_yml_env(yml)
                bottles.append(BottleInfo(name=name, path=yml, is_flatpak=is_flatpak, env_vars=env_vars))
        return bottles

    def _detect_kimpanel(self) -> tuple[bool, bool | None]:
        ext_paths = [
            self.home_dir / ".local/share/gnome-shell/extensions/kimpanel@kde.org",
            self._sys_path("/usr/share/gnome-shell/extensions/kimpanel@kde.org"),
        ]
        installed = any(p.is_dir() for p in ext_paths)
        rc, out = self.run_cmd(["gnome-extensions", "list", "--enabled"])
        if rc == 0:
            enabled_list = {ln.strip() for ln in out.splitlines() if ln.strip()}
            enabled = "kimpanel@kde.org" in enabled_list
            if enabled:
                installed = True
            return installed, enabled
        return installed, None

    def _detect_fcitx5_behavior(self) -> tuple[bool | None, str]:
        cfg = self.home_dir / ".config/fcitx5/config"
        if not cfg.is_file():
            return None, ""
        active_by_default: bool | None = None
        share_state = ""
        in_behavior = False
        try:
            text = cfg.read_text(encoding="utf-8", errors="replace")
        except OSError:
            return None, ""
        for line in text.splitlines():
            stripped = line.strip()
            if not stripped or stripped.startswith("#"):
                continue
            if stripped.startswith("["):
                in_behavior = stripped == "[Behavior]"
                continue
            if not in_behavior or "=" not in stripped:
                continue
            k, v = stripped.split("=", 1)
            k, v = k.strip(), v.strip()
            if k == "ActiveByDefault":
                active_by_default = v.lower() == "true"
            elif k == "ShareInputState":
                share_state = v
        return active_by_default, share_state

    def _detect_fcitx5_disabled_addons(self) -> tuple[str, ...]:
        cfg = self.home_dir / ".config/fcitx5/config"
        if not cfg.is_file():
            return ()
        disabled: list[str] = []
        in_section = False
        try:
            text = cfg.read_text(encoding="utf-8", errors="replace")
        except OSError:
            return ()
        for line in text.splitlines():
            stripped = line.strip()
            if not stripped or stripped.startswith("#"):
                continue
            if stripped.startswith("[") and stripped.endswith("]"):
                in_section = stripped == "[Behavior/DisabledAddons]"
                continue
            if in_section and "=" in stripped:
                _, val = stripped.split("=", 1)
                tok = val.strip()
                if tok and tok not in disabled:
                    disabled.append(tok)
        return tuple(disabled)

    def _detect_fcitx5_trigger_keys(self) -> tuple[str, ...]:
        cfg = self.home_dir / ".config/fcitx5/config"
        if not cfg.is_file():
            return ()
        keys: list[str] = []
        in_section = False
        try:
            text = cfg.read_text(encoding="utf-8", errors="replace")
        except OSError:
            return ()
        for line in text.splitlines():
            stripped = line.strip()
            if not stripped or stripped.startswith("#"):
                continue
            if stripped.startswith("[") and stripped.endswith("]"):
                in_section = stripped == "[Hotkey/TriggerKeys]"
                continue
            if in_section and "=" in stripped:
                _, val = stripped.split("=", 1)
                tok = val.strip()
                if tok and tok not in keys:
                    keys.append(tok)
        return tuple(keys)

    def _detect_fcitx5_classicui_per_screen_dpi(self) -> bool | None:
        cfg = self.home_dir / ".config/fcitx5/conf/classicui.conf"
        if not cfg.is_file():
            return None
        try:
            text = cfg.read_text(encoding="utf-8", errors="replace")
        except OSError:
            return None
        for line in text.splitlines():
            stripped = line.strip()
            if not stripped or stripped.startswith("#") or "=" not in stripped:
                continue
            k, v = stripped.split("=", 1)
            if k.strip() == "PerScreenDPI":
                low = v.strip().lower()
                if low == "true":
                    return True
                if low == "false":
                    return False
        return None

    def _detect_wayland_ozone_flags_files(self) -> tuple[str, ...]:
        conf_dir = self.home_dir / ".config"
        if not conf_dir.is_dir():
            return ()
        wayland_tokens = (
            "--ozone-platform=wayland",
            "--ozone-platform-hint=auto",
            "--ozone-platform-hint=wayland",
            "--enable-wayland-ime",
        )
        matched: list[str] = []
        try:
            candidates = sorted(conf_dir.glob("*-flags.conf"))
        except OSError:
            return ()
        for fpath in candidates:
            if not fpath.is_file():
                continue
            try:
                text = fpath.read_text(encoding="utf-8", errors="replace")
            except OSError:
                continue
            for line in text.splitlines():
                stripped = line.strip()
                if not stripped or stripped.startswith("#"):
                    continue
                if any(tok in stripped for tok in wayland_tokens):
                    matched.append(str(fpath))
                    break
        return tuple(matched)

    def _detect_gnome_input_sources(self) -> tuple[tuple[str, str], ...]:
        rc, out = self.run_cmd(["gsettings", "get", "org.gnome.desktop.input-sources", "sources"])
        if rc != 0 or not out.strip():
            return ()
        pairs = re.findall(r"\(\s*'([^']+)'\s*,\s*'([^']+)'\s*\)", out)
        return tuple((a, b) for a, b in pairs)

    def _detect_rime_dirs(self) -> dict[str, list[str]]:
        rime_paths = {
            "fcitx5": self.home_dir / ".local/share/fcitx5/rime",
            "ibus": self.home_dir / ".config/ibus/rime",
        }
        result: dict[str, list[str]] = {}
        for fw, d in rime_paths.items():
            if not d.is_dir():
                continue
            markers: list[str] = []
            try:
                names = {p.name for p in d.iterdir()}
            except OSError:
                names = set()
            if "rime_ice.schema.yaml" in names or "rime_ice.dict.yaml" in names:
                markers.append("rime-ice")
                dict_file = d / "rime_ice.dict.yaml"
                if dict_file.is_file():
                    try:
                        dict_raw = dict_file.read_text(encoding="utf-8", errors="ignore")
                    except OSError:
                        dict_raw = ""
                    heavy_tables: list[str] = []
                    for ln in dict_raw.splitlines():
                        s = ln.strip()
                        if not s or s.startswith("#"):
                            continue
                        if re.match(r"^-\s+cn_dicts/(tencent|others)\b", s):
                            tbl = s.split("cn_dicts/", 1)[1].split()[0].strip()
                            if tbl not in heavy_tables:
                                heavy_tables.append(tbl)
                    if heavy_tables:
                        markers.append("rime-ice-heavy-dicts:" + ",".join(heavy_tables))
            if "rime_frost.schema.yaml" in names or "rime_frost.dict.yaml" in names:
                markers.append("rime-frost")
            if any("wanxiang" in n for n in names):
                markers.append("rime-wanxiang")
            if "rime.lua" in names or (d / "lua").is_dir():
                markers.append("lua-scripts")
            if any(n.endswith(".gram") for n in names):
                markers.append("octagram-model")
            # Inspect user *.custom.yaml files for classic Rime YAML pitfalls (TAB indentation or missing `patch:`)
            for fname in sorted(names):
                if not fname.endswith(".custom.yaml"):
                    continue
                fpath = d / fname
                try:
                    raw_yaml = fpath.read_text(encoding="utf-8", errors="ignore")
                except OSError:
                    continue
                has_tab_indent = False
                has_patch_key = False
                non_comment_lines = 0
                for ln in raw_yaml.splitlines():
                    stripped = ln.strip()
                    if not stripped or stripped.startswith("#"):
                        continue
                    non_comment_lines += 1
                    if ln.startswith("\t") or re.match(r"^[ ]*\t", ln):
                        has_tab_indent = True
                    if re.match(r"^patch\s*:", ln):
                        has_patch_key = True
                if has_tab_indent:
                    markers.append(f"yaml-tab-indent:{fname}")
                if non_comment_lines > 0 and not has_patch_key:
                    markers.append(f"yaml-missing-patch:{fname}")
            # Detect stale/missing Rime build/ when *.custom.yaml was edited without redeploying
            custom_files = [d / n for n in sorted(names) if n.endswith(".custom.yaml") and (d / n).is_file()]
            if custom_files:
                build_dir = d / "build"
                build_yamls: list[Path] = []
                if build_dir.is_dir():
                    try:
                        build_yamls = [p for p in build_dir.glob("*.yaml") if p.is_file()]
                    except OSError:
                        build_yamls = []
                if not build_yamls:
                    markers.append(f"rime-needs-deploy:missing-build:{custom_files[0].name}")
                else:
                    try:
                        newest_build = max(p.stat().st_mtime for p in build_yamls)
                        stale = [p.name for p in custom_files if p.stat().st_mtime > newest_build + 1.0]
                    except OSError:
                        stale = []
                    for sf in stale:
                        markers.append(f"rime-needs-deploy:{sf}")
            # Detect ghost/nested Rime schemas declared in default.custom.yaml / default.yaml
            # (root cause of typing showing only underlined Latin letters with no Chinese candidates)
            declared_schemas: list[str] = []
            for cfg_name in ("default.custom.yaml", "default.yaml"):
                cfg_path = d / cfg_name
                if not cfg_path.is_file():
                    continue
                try:
                    cfg_raw = cfg_path.read_text(encoding="utf-8", errors="ignore")
                except OSError:
                    continue
                for ln in cfg_raw.splitlines():
                    stripped = ln.strip()
                    if not stripped or stripped.startswith("#"):
                        continue
                    m_sc = re.match(r"^-?\s*schema\s*:\s*([A-Za-z0-9_.-]+)\s*(?:#.*)?$", stripped)
                    if m_sc:
                        sid = m_sc.group(1)
                        if sid not in declared_schemas:
                            declared_schemas.append(sid)
                if declared_schemas:
                    break
            if declared_schemas:
                sys_rime_dir = Path("/usr/share/rime-data")
                sys_rime_exists = sys_rime_dir.is_dir()
                builtin_fallback = {"luna_pinyin", "luna_pinyin_simp", "luna_pinyin_tw", "terra_pinyin", "bopomofo", "cangjie5", "stroke"}
                for sid in declared_schemas:
                    schema_fname = f"{sid}.schema.yaml"
                    if (d / schema_fname).is_file():
                        continue
                    if sys_rime_exists and (sys_rime_dir / schema_fname).is_file():
                        continue
                    if not sys_rime_exists and sid in builtin_fallback:
                        continue
                    nested_subdir: str | None = None
                    try:
                        for child in sorted(d.iterdir()):
                            if child.is_dir() and child.name not in {"build", "sync"} and (child / schema_fname).is_file():
                                nested_subdir = child.name
                                break
                    except OSError:
                        pass
                    if nested_subdir:
                        markers.append(f"rime-nested-schema:{sid}:{nested_subdir}")
                    else:
                        markers.append(f"rime-missing-schema:{sid}")
            if not markers and names:
                markers.append("custom-or-default")
            result[fw] = markers
        return result

    def _detect_installed_apps(self) -> list[InstalledApp]:
        sys_dirs = [
            (self._sys_path("/usr/share/applications"), False),
            (self._sys_path("/usr/local/share/applications"), False),
            (self._sys_path("/var/lib/snapd/desktop/applications"), True),
            (self._sys_path("/var/lib/flatpak/exports/share/applications"), False),
        ]
        user_dir = self.home_dir / ".local/share/applications"

        found_system: dict[str, tuple[Path, bool]] = {}
        for d, is_snap in sys_dirs:
            if not d.is_dir():
                continue
            for p in sorted(d.glob("*.desktop")):
                if p.name not in found_system and match_app_rule(p.name) is not None:
                    found_system[p.name] = (p, is_snap)

        found_user: dict[str, Path] = {}
        if user_dir.is_dir():
            for p in sorted(user_dir.glob("*.desktop")):
                if match_app_rule(p.name) is not None:
                    found_user[p.name] = p

        all_names = sorted(set(found_system.keys()) | set(found_user.keys()))
        apps: list[InstalledApp] = []
        for fname in all_names:
            rule = match_app_rule(fname)
            if rule is None:
                continue
            sys_entry = found_system.get(fname)
            sys_path = sys_entry[0] if sys_entry else None
            is_snap = sys_entry[1] if sys_entry else False
            user_path = found_user.get(fname)
            active_path = user_path or sys_path
            assert active_path is not None
            try:
                content = active_path.read_text(encoding="utf-8", errors="replace")
                if _is_hidden_desktop_entry(content):
                    continue
                exec_lines = extract_exec_lines(content)
            except OSError:
                exec_lines = ()
            snap_conf = self._detect_snap_confinement(fname, content) if is_snap else ""
            apps.append(
                InstalledApp(
                    app_id=rule.app_id,
                    display_name=rule.display_name,
                    category=rule.category,
                    desktop_filename=fname,
                    system_path=sys_path,
                    user_path=user_path,
                    active_path=active_path,
                    exec_lines=exec_lines,
                    is_snap=is_snap,
                    snap_confinement=snap_conf,
                )
            )

        # Dynamically include any other user-facing strict-confinement Snap GUI app
        # (e.g. LosslessCut, Spotify, Telegram, DBeaver) so IME035 can auto-fix all strict Snaps.
        seen_fnames = {a.desktop_filename for a in apps}
        snap_dir = self._sys_path("/var/lib/snapd/desktop/applications")
        for sf in self._detect_snap_desktop_apps():
            if sf in seen_fnames:
                continue
            sys_path = snap_dir / sf
            user_path = (user_dir / sf) if (user_dir / sf).is_file() else None
            active_path = user_path or sys_path
            if not active_path.is_file():
                continue
            try:
                content = active_path.read_text(encoding="utf-8", errors="replace")
                if _is_hidden_desktop_entry(content):
                    continue
                exec_lines = extract_exec_lines(content)
            except OSError:
                continue
            if not exec_lines:
                continue
            display_name = ""
            for raw in content.splitlines():
                s = raw.strip()
                if s.startswith("Name="):
                    display_name = s.split("=", 1)[1].strip()
                    break
            snap_slug = sf.split("_", 1)[0].strip().lower() or sf.removesuffix(".desktop").lower()
            apps.append(
                InstalledApp(
                    app_id=f"snap-{snap_slug}",
                    display_name=display_name or snap_slug.title(),
                    category="snap",
                    desktop_filename=sf,
                    system_path=sys_path if sys_path.is_file() else None,
                    user_path=user_path,
                    active_path=active_path,
                    exec_lines=exec_lines,
                    is_snap=True,
                    snap_confinement="strict",
                )
            )
            seen_fnames.add(sf)

        return apps

    def _infer_graphical_session_from_gdm(self, os_id: str, desktop: str) -> str | None:
        gdm_conf = self._sys_path("/etc/gdm3/custom.conf")
        if gdm_conf.is_file():
            try:
                for line in gdm_conf.read_text(encoding="utf-8", errors="replace").splitlines():
                    stripped = line.strip()
                    if stripped.startswith("#"):
                        continue
                    if stripped.lower().replace(" ", "") == "waylandenable=false":
                        return "x11"
            except OSError:
                pass
        if desktop == "gnome" and os_id in {"ubuntu", "debian", "fedora", "arch", "cachyos", "endeavouros", "manjaro"}:
            return "wayland"
        if desktop == "kde" and os_id in {"cachyos", "arch", "endeavouros", "manjaro", "fedora"}:
            return "wayland"
        return None

    def collect(self) -> SystemSnapshot:
        os_id, os_id_like, os_name, os_version, os_codename, is_immutable_ostree = self._read_os_release()
        raw_desktop = self.env.get("XDG_CURRENT_DESKTOP") or self.env.get("DESKTOP_SESSION") or ""
        desktop = normalize_desktop(self.desktop_override or raw_desktop)
        session = (self.session_override or self.env.get("XDG_SESSION_TYPE") or "").lower()
        if not session:
            if self.env.get("WAYLAND_DISPLAY"):
                session = "wayland"
            elif self.env.get("DISPLAY"):
                session = "x11"
            else:
                session = "unknown"

        like_tokens = set(os_id_like.split())
        is_arch_family = os_id in ARCH_FAMILY_IDS or bool(like_tokens & ARCH_FAMILY_IDS)
        is_suse_family = (
            os_id in SUSE_FAMILY_IDS
            or bool(like_tokens & SUSE_FAMILY_IDS)
            or os_id.startswith("opensuse")
        )
        is_rpm_family = (not is_suse_family) and (os_id in RPM_FAMILY_IDS or bool(like_tokens & RPM_FAMILY_IDS))
        prefer_pm = (
            "pacman"
            if is_arch_family
            else ("zypper" if is_suse_family else ("dnf" if is_rpm_family else "apt"))
        )
        pkgs = self._detect_packages(prefer_pkg_manager=prefer_pm)
        if desktop == "unknown":
            if self._sys_path("/usr/bin/gnome-shell").exists():
                desktop = "gnome"
            elif self._sys_path("/usr/bin/plasmashell").exists():
                desktop = "kde"
        if session in {"tty", "unknown"} and desktop != "unknown":
            inferred = self._infer_graphical_session_from_gdm(os_id, desktop)
            if inferred:
                session = inferred

        im_active, im_auto = (
            ("", "") if (is_arch_family or is_rpm_family or is_suse_family) else self._detect_im_config()
        )
        kimpanel_installed, kimpanel_enabled = self._detect_kimpanel()
        autostart = (self.home_dir / ".config/autostart/fcitx5.desktop").is_file()
        kde_kwinrc_exists, kde_wayland_im = self._detect_kde_wayland_im()
        hyprland_conf_exists, hyprland_has_fcitx5_exec = self._detect_hyprland_fcitx5()
        niri_conf_exists, niri_has_fcitx5_spawn = self._detect_niri_fcitx5()
        fcitx5_profile_ims = self._detect_fcitx5_profile_ims()
        fcitx5_active_by_default, fcitx5_share_input_state = self._detect_fcitx5_behavior()
        fcitx5_disabled_addons = self._detect_fcitx5_disabled_addons()
        fcitx5_trigger_keys = self._detect_fcitx5_trigger_keys()
        fcitx5_classicui_per_screen_dpi = self._detect_fcitx5_classicui_per_screen_dpi()
        wayland_ozone_flags_files = self._detect_wayland_ozone_flags_files()
        gnome_input_sources = self._detect_gnome_input_sources() if desktop == "gnome" else ()
        pam_env = (self.home_dir / ".pam_environment").is_file()
        rime_builtin_lua = (
            self._sys_path("/usr/lib/rime-plugins/librime-lua.so").is_file()
            or self._sys_path("/usr/lib64/rime-plugins/librime-lua.so").is_file()
            or (is_arch_family and "librime" in pkgs)
            or ((is_rpm_family or is_suse_family) and "librime-lua" in pkgs)
        )
        rime_builtin_octagram = (
            self._sys_path("/usr/lib/rime-plugins/librime-octagram.so").is_file()
            or self._sys_path("/usr/lib64/rime-plugins/librime-octagram.so").is_file()
            or (is_arch_family and "librime" in pkgs)
            or ((is_rpm_family or is_suse_family) and "librime-octagram" in pkgs)
        )

        proc_env = {k: self.env[k] for k in IME_ENV_KEYS if k in self.env}

        xinputrc_im = self._detect_xinputrc_im()
        wezterm_ime_disabled = self._detect_wezterm_ime_disabled()
        kitty_installed = self._detect_kitty_installed()
        ghostty_config_exists, ghostty_gtk_im_module, ghostty_env_vars = self._detect_ghostty_config()
        gtk4_im_module = self._detect_gtk4_im_module()
        zed_terminal_env = self._detect_zed_terminal_env()
        snap_desktop_apps = self._detect_snap_desktop_apps()

        return SystemSnapshot(
            os_id=os_id,
            os_id_like=os_id_like,
            os_name=os_name,
            os_version=os_version,
            os_codename=os_codename,
            is_immutable_ostree=is_immutable_ostree,
            arch=platform.machine(),
            desktop=desktop,
            raw_desktop=raw_desktop,
            session_type=session,
            im_config_active=im_active,
            im_config_auto=im_auto,
            packages=pkgs,
            running_daemons=self._detect_running_daemons(),
            env_occurrences=self._detect_env_occurrences(),
            process_env=proc_env,
            kimpanel_installed=kimpanel_installed,
            kimpanel_enabled=kimpanel_enabled,
            fcitx5_autostart_exists=autostart,
            kde_kwinrc_exists=kde_kwinrc_exists,
            kde_wayland_im=kde_wayland_im,
            hyprland_conf_exists=hyprland_conf_exists,
            hyprland_has_fcitx5_exec=hyprland_has_fcitx5_exec,
            niri_conf_exists=niri_conf_exists,
            niri_has_fcitx5_spawn=niri_has_fcitx5_spawn,
            fcitx5_profile_ims=fcitx5_profile_ims,
            fcitx5_active_by_default=fcitx5_active_by_default,
            fcitx5_share_input_state=fcitx5_share_input_state,
            fcitx5_disabled_addons=fcitx5_disabled_addons,
            fcitx5_trigger_keys=fcitx5_trigger_keys,
            fcitx5_classicui_per_screen_dpi=fcitx5_classicui_per_screen_dpi,
            wayland_ozone_flags_files=wayland_ozone_flags_files,
            gnome_input_sources=gnome_input_sources,
            pam_environment_exists=pam_env,
            rime_dirs=self._detect_rime_dirs(),
            rime_builtin_lua=rime_builtin_lua,
            rime_builtin_octagram=rime_builtin_octagram,
            installed_apps=self._detect_installed_apps(),
            bottles=self._detect_bottles(),
            xinputrc_im=xinputrc_im,
            wezterm_ime_disabled=wezterm_ime_disabled,
            kitty_installed=kitty_installed,
            ghostty_config_exists=ghostty_config_exists,
            ghostty_gtk_im_module=ghostty_gtk_im_module,
            ghostty_env_vars=ghostty_env_vars,
            gtk4_im_module=gtk4_im_module,
            zed_terminal_env=zed_terminal_env,
            snap_desktop_apps=snap_desktop_apps,
            home_dir=self.home_dir,
        )

    def _detect_xinputrc_im(self) -> str:
        p = self.home_dir / ".xinputrc"
        if not p.is_file():
            return ""
        try:
            txt = p.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            return ""
        for raw in txt.splitlines():
            ln = raw.strip()
            if not ln or ln.startswith("#"):
                continue
            m = re.match(r"^run_im\s+([A-Za-z0-9_-]+)", ln)
            if m:
                return m.group(1).strip().lower()
        return ""

    def _detect_wezterm_ime_disabled(self) -> bool:
        for rel in (".config/wezterm/wezterm.lua", ".wezterm.lua"):
            p = self.home_dir / rel
            if not p.is_file():
                continue
            try:
                txt = p.read_text(encoding="utf-8", errors="ignore")
            except OSError:
                continue
            for raw in txt.splitlines():
                ln = raw.split("--", 1)[0]
                if re.search(r"\buse_ime\s*=\s*false\b", ln):
                    return True
        return False

    def _detect_kitty_installed(self) -> bool:
        for p in (
            self._sys_path("/usr/share/applications/kitty.desktop"),
            self._sys_path("/usr/local/share/applications/kitty.desktop"),
            self.home_dir / ".local/share/applications/kitty.desktop",
            self.home_dir / ".config/kitty/kitty.conf",
        ):
            if p.is_file():
                return True
        return False

    def _detect_ghostty_config(self) -> tuple[bool, str, dict[str, str]]:
        cfg = self.home_dir / ".config/ghostty/config"
        if not cfg.is_file():
            return False, "", {}
        try:
            text = cfg.read_text(encoding="utf-8", errors="replace")
        except OSError:
            return True, "", {}
        gtk_im_module = ""
        env_vars: dict[str, str] = {}
        for raw in text.splitlines():
            # Ghostty only treats '#' at line start as a comment (inline '#' is part of the value).
            stripped = raw.strip()
            if not stripped or stripped.startswith("#") or "=" not in stripped:
                continue
            k, v = stripped.split("=", 1)
            k, v = k.strip(), v.strip()
            if k == "gtk-im-module":
                gtk_im_module = v or "(empty)"
            elif k == "env":
                if not v:
                    env_vars.clear()
                elif "=" in v:
                    ek, ev = v.split("=", 1)
                    ek, ev = ek.strip(), ev.strip()
                    if not ev:
                        env_vars.pop(ek, None)
                    elif ek in IME_ENV_KEYS:
                        env_vars[ek] = ev
        return True, gtk_im_module, env_vars

    def _detect_gtk4_im_module(self) -> str:
        ini = self.home_dir / ".config/gtk-4.0/settings.ini"
        if not ini.is_file():
            return ""
        try:
            text = ini.read_text(encoding="utf-8", errors="replace")
        except OSError:
            return ""
        in_settings = False
        im_module = ""
        for raw in text.splitlines():
            stripped = raw.strip()
            if not stripped or stripped.startswith(("#", ";")):
                continue
            if stripped.startswith("[") and stripped.endswith("]"):
                in_settings = stripped == "[Settings]"
                continue
            if in_settings and "=" in stripped:
                k, v = stripped.split("=", 1)
                if k.strip() == "gtk-im-module":
                    im_module = _strip_quotes(v)
        return im_module

    def _detect_zed_terminal_env(self) -> dict[str, str]:
        cfg = self.home_dir / ".config/zed/settings.json"
        if not cfg.is_file():
            return {}
        try:
            text = cfg.read_text(encoding="utf-8", errors="replace")
        except OSError:
            return {}
        data = _parse_jsonc(text)
        if not isinstance(data, dict):
            return {}
        terminal = data.get("terminal")
        if not isinstance(terminal, dict):
            return {}
        env_cfg = terminal.get("env")
        if not isinstance(env_cfg, dict):
            return {}
        return {k: v.strip() for k, v in env_cfg.items() if k in IME_ENV_KEYS and isinstance(v, str) and v.strip()}

    def _detect_snap_confinement(self, desktop_filename: str, content: str) -> str:
        """Detect whether a Snap desktop app uses 'classic' or 'strict' confinement."""
        snap_name = ""
        for raw in content.splitlines():
            s = raw.strip()
            if s.startswith("X-SnapInstanceName="):
                snap_name = s.split("=", 1)[1].strip()
                break
        if not snap_name and "_" in desktop_filename:
            snap_name = desktop_filename.split("_", 1)[0].strip()
        if snap_name:
            meta = self._sys_path(f"/snap/{snap_name}/current/meta/snap.yaml")
            if meta.is_file():
                try:
                    for raw in meta.read_text(encoding="utf-8", errors="ignore").splitlines():
                        s = raw.strip()
                        if s.startswith("confinement:"):
                            val = s.split(":", 1)[1].strip().lower()
                            if val in {"classic", "strict", "devmode"}:
                                return val
                except OSError:
                    pass
        if snap_name in {"code", "code-insiders", "sublime-text", "intellij-idea-community", "intellij-idea-ultimate", "pycharm-community", "pycharm-professional"}:
            return "classic"
        return "strict"

    def _detect_snap_desktop_apps(self) -> tuple[str, ...]:
        """List user-facing strict-confinement Snap desktop entries in /var/lib/snapd/desktop/applications/."""
        snap_dir = self._sys_path("/var/lib/snapd/desktop/applications")
        if not snap_dir.is_dir():
            return ()
        ignored_prefixes = (
            "snap-store",
            "firmware-updater",
            "desktop-security-center",
            "snapd-desktop-integration",
            "prompting-client",
        )
        found: list[str] = []
        for p in sorted(snap_dir.glob("*.desktop")):
            low = p.name.lower()
            if any(low.startswith(pref) for pref in ignored_prefixes):
                continue
            try:
                content = p.read_text(encoding="utf-8", errors="ignore")
            except OSError:
                continue
            if _is_hidden_desktop_entry(content):
                continue
            if self._detect_snap_confinement(p.name, content) == "classic":
                continue
            found.append(p.name)
        return tuple(found)
