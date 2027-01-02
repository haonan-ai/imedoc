"""Data models for imedoc diagnostics, fixes, backups, and setup presets."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any


@dataclass(frozen=True)
class PackageStatus:
    name: str
    state: str  # "ii" (installed), "rc" (residual config), etc.
    version: str = ""


@dataclass(frozen=True)
class EnvVarOccurrence:
    key: str
    value: str
    source: str  # file path or "process"
    line_number: int | None = None


@dataclass(frozen=True)
class BottleInfo:
    name: str
    path: Path
    is_flatpak: bool = True
    env_vars: dict[str, str] = field(default_factory=dict)


@dataclass(frozen=True)
class InstalledApp:
    app_id: str          # canonical id e.g. "vscode", "chrome", "wechat", "wps"
    display_name: str
    category: str        # "electron", "chromium", "qt", "jetbrains"
    desktop_filename: str
    system_path: Path | None
    user_path: Path | None
    active_path: Path
    exec_lines: tuple[str, ...] = ()
    is_snap: bool = False
    snap_confinement: str = ""  # "strict", "classic", or ""


ARCH_FAMILY_IDS = frozenset({"arch", "cachyos", "endeavouros", "manjaro", "garuda", "artix", "archcraft"})
RPM_FAMILY_IDS = frozenset({"fedora", "rhel", "centos", "rocky", "almalinux", "nobara", "bazzite", "ultramarine"})
SUSE_FAMILY_IDS = frozenset({"opensuse", "opensuse-tumbleweed", "opensuse-leap", "opensuse-slowroll", "sles", "suse"})


@dataclass
class SystemSnapshot:
    os_id: str = "unknown"          # ubuntu, debian, cachyos, arch, fedora, ...
    os_id_like: str = ""            # e.g. "arch", "debian"
    os_name: str = "Unknown Linux"
    os_version: str = ""
    os_codename: str = ""
    is_immutable_ostree: bool = False
    arch: str = "x86_64"
    desktop: str = "unknown"        # gnome, kde, xfce, sway, hyprland, unknown
    raw_desktop: str = ""
    session_type: str = "unknown"   # wayland, x11, tty, unknown
    im_config_active: str = ""      # ibus, fcitx5, fcitx, none, default, ""
    im_config_auto: str = ""
    packages: dict[str, PackageStatus] = field(default_factory=dict)
    running_daemons: set[str] = field(default_factory=set)
    env_occurrences: list[EnvVarOccurrence] = field(default_factory=list)
    process_env: dict[str, str] = field(default_factory=dict)
    kimpanel_installed: bool = False
    kimpanel_enabled: bool | None = None
    fcitx5_autostart_exists: bool = False
    kde_kwinrc_exists: bool = False
    kde_wayland_im: str = ""
    hyprland_conf_exists: bool = False
    hyprland_has_fcitx5_exec: bool = False
    niri_conf_exists: bool = False
    niri_has_fcitx5_spawn: bool = False
    fcitx5_profile_ims: tuple[str, ...] = ()
    fcitx5_active_by_default: bool | None = None
    fcitx5_share_input_state: str = ""
    fcitx5_disabled_addons: tuple[str, ...] = ()
    fcitx5_trigger_keys: tuple[str, ...] = ()
    fcitx5_classicui_per_screen_dpi: bool | None = None
    wayland_ozone_flags_files: tuple[str, ...] = ()
    gnome_input_sources: tuple[tuple[str, str], ...] = ()
    pam_environment_exists: bool = False
    rime_dirs: dict[str, list[str]] = field(default_factory=dict)  # framework -> files/markers
    rime_builtin_lua: bool = False
    rime_builtin_octagram: bool = False
    installed_apps: list[InstalledApp] = field(default_factory=list)
    bottles: list[BottleInfo] = field(default_factory=list)
    xinputrc_im: str = ""
    wezterm_ime_disabled: bool = False
    kitty_installed: bool = False
    ghostty_config_exists: bool = False
    ghostty_gtk_im_module: str = ""
    ghostty_env_vars: dict[str, str] = field(default_factory=dict)
    gtk4_im_module: str = ""
    zed_terminal_env: dict[str, str] = field(default_factory=dict)
    snap_desktop_apps: tuple[str, ...] = ()
    home_dir: Path = field(default_factory=Path.home)

    @property
    def pkg_manager(self) -> str:
        """Return 'pacman' for Arch/CachyOS, 'dnf' for Fedora/RHEL, 'zypper' for openSUSE, otherwise 'apt'."""
        like_tokens = set(self.os_id_like.lower().split())
        os_low = self.os_id.lower()
        if os_low in ARCH_FAMILY_IDS or (like_tokens & ARCH_FAMILY_IDS):
            return "pacman"
        if os_low in SUSE_FAMILY_IDS or (like_tokens & SUSE_FAMILY_IDS) or os_low.startswith("opensuse"):
            return "zypper"
        if os_low in RPM_FAMILY_IDS or (like_tokens & RPM_FAMILY_IDS):
            return "dnf"
        return "apt"

    @property
    def active_framework(self) -> str:
        """Infer the user's intended/active IME framework: 'fcitx5', 'ibus', 'fcitx4', or 'none'.

        Prioritizes explicit `im-config` configuration over a stale pre-logout daemon so
        running `imedoc fix` immediately after `imedoc setup` targets the newly configured stack.
        """
        if self.im_config_active in {"fcitx5", "ibus", "fcitx"}:
            return "fcitx4" if self.im_config_active == "fcitx" else self.im_config_active
        if "fcitx5" in self.running_daemons:
            return "fcitx5"
        if "fcitx5" in self.packages and self.packages["fcitx5"].state == "ii":
            return "fcitx5"
        if "ibus" in self.running_daemons or ("ibus" in self.packages and self.packages["ibus"].state == "ii"):
            return "ibus"
        if "fcitx-bin" in self.packages and self.packages["fcitx-bin"].state == "ii":
            return "fcitx4"
        return "none"

    def is_installed(self, pkg: str) -> bool:
        p = self.packages.get(pkg)
        return p is not None and p.state == "ii"

    def has_residual(self, pkg: str) -> bool:
        p = self.packages.get(pkg)
        return p is not None and p.state == "rc"

    def to_dict(self) -> dict[str, Any]:
        return {
            "os_id": self.os_id,
            "os_id_like": self.os_id_like,
            "pkg_manager": self.pkg_manager,
            "is_immutable_ostree": self.is_immutable_ostree,
            "os_name": self.os_name,
            "os_version": self.os_version,
            "os_codename": self.os_codename,
            "arch": self.arch,
            "desktop": self.desktop,
            "raw_desktop": self.raw_desktop,
            "session_type": self.session_type,
            "active_framework": self.active_framework,
            "im_config_active": self.im_config_active,
            "im_config_auto": self.im_config_auto,
            "running_daemons": sorted(self.running_daemons),
            "kimpanel_installed": self.kimpanel_installed,
            "kimpanel_enabled": self.kimpanel_enabled,
            "fcitx5_disabled_addons": list(self.fcitx5_disabled_addons),
            "fcitx5_trigger_keys": list(self.fcitx5_trigger_keys),
            "fcitx5_classicui_per_screen_dpi": self.fcitx5_classicui_per_screen_dpi,
            "wayland_ozone_flags_files": list(self.wayland_ozone_flags_files),
            "fcitx5_autostart_exists": self.fcitx5_autostart_exists,
            "kde_kwinrc_exists": self.kde_kwinrc_exists,
            "kde_wayland_im": self.kde_wayland_im,
            "hyprland_conf_exists": self.hyprland_conf_exists,
            "hyprland_has_fcitx5_exec": self.hyprland_has_fcitx5_exec,
            "niri_conf_exists": self.niri_conf_exists,
            "niri_has_fcitx5_spawn": self.niri_has_fcitx5_spawn,
            "xinputrc_im": self.xinputrc_im,
            "wezterm_ime_disabled": self.wezterm_ime_disabled,
            "kitty_installed": self.kitty_installed,
            "ghostty_config_exists": self.ghostty_config_exists,
            "ghostty_gtk_im_module": self.ghostty_gtk_im_module,
            "ghostty_env_vars": dict(self.ghostty_env_vars),
            "gtk4_im_module": self.gtk4_im_module,
            "zed_terminal_env": dict(self.zed_terminal_env),
            "snap_desktop_apps": list(self.snap_desktop_apps),
            "gnome_input_sources": [list(pair) for pair in self.gnome_input_sources],
            "installed_apps": [
                {
                    "app_id": a.app_id,
                    "display_name": a.display_name,
                    "category": a.category,
                    "desktop_filename": a.desktop_filename,
                    "active_path": str(a.active_path),
                    "has_user_override": a.user_path is not None,
                    "is_snap": a.is_snap,
                    "snap_confinement": a.snap_confinement,
                }
                for a in self.installed_apps
            ],
            "bottles": [
                {
                    "name": b.name,
                    "path": str(b.path),
                    "is_flatpak": b.is_flatpak,
                    "env_vars": dict(b.env_vars),
                }
                for b in self.bottles
            ],
        }


@dataclass(frozen=True)
class Finding:
    code: str            # e.g. "IME001"
    severity: str        # "ERROR", "WARN", "INFO", "OK"
    title_en: str
    title_zh: str
    detail_en: str
    detail_zh: str
    suggestion_en: str = ""
    suggestion_zh: str = ""
    auto_fixable: bool = False
    fix_category: str = ""

    def to_dict(self, lang: str = "en") -> dict[str, Any]:
        return {
            "code": self.code,
            "severity": self.severity,
            "title": self.title_zh if lang == "zh" else self.title_en,
            "detail": self.detail_zh if lang == "zh" else self.detail_en,
            "suggestion": self.suggestion_zh if lang == "zh" else self.suggestion_en,
            "auto_fixable": self.auto_fixable,
            "fix_category": self.fix_category,
        }


@dataclass(frozen=True)
class FileFixAction:
    action_id: str
    category: str       # "app", "autostart", "env", "gtk"
    target_path: Path
    description_en: str
    description_zh: str
    original_content: str | None   # None means file did not exist
    new_content: str
    app_id: str | None = None

    @property
    def is_noop(self) -> bool:
        return self.original_content == self.new_content


@dataclass(frozen=True)
class UpstreamSource:
    name: str
    url: str
    license: str
    target_subpath: str


@dataclass(frozen=True)
class SetupPreset:
    preset_id: str
    name_en: str
    name_zh: str
    summary_en: str
    summary_zh: str
    framework: str               # "ibus" or "fcitx5"
    language_group: str          # "zh", "ja", "ko"
    apt_packages: tuple[str, ...]
    pacman_packages: tuple[str, ...] = ()
    dnf_packages: tuple[str, ...] = ()
    zypper_packages: tuple[str, ...] = ()
    fcitx5_im_name: str = ""     # e.g. "rime", "pinyin", "mozc", "hangul"
    optional_apt_packages: tuple[str, ...] = ()
    optional_pacman_packages: tuple[str, ...] = ()
    optional_dnf_packages: tuple[str, ...] = ()
    optional_zypper_packages: tuple[str, ...] = ()
    upstream_sources: tuple[UpstreamSource, ...] = ()
    post_notes_en: tuple[str, ...] = ()
    post_notes_zh: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)
