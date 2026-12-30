"""Transparent, dry-runnable `imedoc setup` planner and executor."""

from __future__ import annotations

import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlparse

from .backup import create_backup
from .models import SetupPreset, SystemSnapshot
from .presets import PRESETS, resolve_composable_preset
from .tuner import (
    WANXIANG_GRAM_FILENAME,
    WANXIANG_GRAM_LICENSE,
    WANXIANG_GRAM_URL,
    build_rime_grammar_custom,
    compute_gnome_input_sources,
    format_gsettings_sources,
    patch_rime_default_custom,
    patch_wanxiang_custom,
    resolve_frost_schema,
    resolve_rime_schema,
    resolve_wanxiang_algebra,
)


@dataclass(frozen=True)
class SetupStep:
    kind: str         # "apt", "im-config", "git-clone", "rime-default-custom", "rime-wanxiang-custom", etc.
    command: tuple[str, ...]
    description_en: str
    description_zh: str
    requires_sudo: bool = False


def resolve_git_url(url: str, mirror: str | None = None) -> str:
    """Apply either a URL-prefix proxy (e.g. https://ghfast.top) or a domain mirror (e.g. https://kkgithub.com)."""
    if not mirror:
        return url
    mirror_clean = mirror.rstrip("/")
    if not url.startswith("https://github.com/"):
        return url
    rel_path = url[len("https://github.com/"):]
    host = (urlparse(mirror_clean).hostname or "").lower()
    if mirror_clean.endswith("/github.com") or "github" in host:
        return f"{mirror_clean}/{rel_path}"
    return f"{mirror_clean}/{url}"


def rime_user_dir(framework: str, home_dir: Path) -> Path:
    if framework == "ibus":
        return home_dir / ".config/ibus/rime"
    return home_dir / ".local/share/fcitx5/rime"


def build_setup_plan(
    snapshot: SystemSnapshot,
    preset_id: str | None = None,
    mirror: str | None = None,
    include_optional: bool = False,
    all_schemas: bool = False,
    schema: str | None = None,
    with_grammar: bool = False,
    *,
    framework: str | None = None,
    engine: str | None = None,
    rime_dict: str | None = None,
) -> tuple[SetupPreset, list[SetupStep]]:
    """Build an explicit, auditable list of setup commands without mutating anything."""
    chosen_id = resolve_composable_preset(
        snapshot,
        preset_id=preset_id,
        framework=framework,
        engine=engine,
        rime_dict=rime_dict,
    )
    preset = PRESETS[chosen_id]
    steps: list[SetupStep] = []
    pm = snapshot.pkg_manager

    if pm == "pacman":
        pkgs = list(preset.pacman_packages or preset.apt_packages)
        if include_optional:
            pkgs.extend(preset.optional_pacman_packages)
        missing_pkgs = [p for p in pkgs if not snapshot.is_installed(p)]
        if missing_pkgs:
            steps.append(
                SetupStep(
                    kind="pacman",
                    command=("sudo", "pacman", "-S", "--needed", "--noconfirm", *missing_pkgs),
                    description_en=f"Install required Arch/CachyOS IME packages via pacman: {', '.join(missing_pkgs)}",
                    description_zh=f"通过 pacman 安装 Arch/CachyOS 所需输入法软件包：{', '.join(missing_pkgs)}",
                    requires_sudo=True,
                )
            )
    elif pm == "dnf":
        pkgs = list(preset.dnf_packages or preset.apt_packages)
        if include_optional:
            pkgs.extend(preset.optional_dnf_packages)
        missing_pkgs = [p for p in pkgs if not snapshot.is_installed(p)]
        if missing_pkgs:
            steps.append(
                SetupStep(
                    kind="dnf",
                    command=("sudo", "dnf", "install", "-y", *missing_pkgs),
                    description_en=f"Install required Fedora/RPM IME packages via dnf: {', '.join(missing_pkgs)}",
                    description_zh=f"通过 dnf 安装 Fedora/RPM 所需输入法软件包：{', '.join(missing_pkgs)}",
                    requires_sudo=True,
                )
            )
    elif pm == "zypper":
        pkgs = list(preset.zypper_packages or preset.dnf_packages or preset.apt_packages)
        if include_optional:
            pkgs.extend(preset.optional_zypper_packages)
        missing_pkgs = [p for p in pkgs if not snapshot.is_installed(p)]
        if missing_pkgs:
            steps.append(
                SetupStep(
                    kind="zypper",
                    command=("sudo", "zypper", "install", "-y", *missing_pkgs),
                    description_en=f"Install required openSUSE IME packages via zypper: {', '.join(missing_pkgs)}",
                    description_zh=f"通过 zypper 安装 openSUSE 所需输入法软件包：{', '.join(missing_pkgs)}",
                    requires_sudo=True,
                )
            )
    else:
        legacy_residual = [p for p in ("fcitx-bin", "fcitx") if snapshot.has_residual(p)]
        if legacy_residual:
            steps.append(
                SetupStep(
                    kind="apt",
                    command=("sudo", "apt-get", "purge", "-y", *legacy_residual),
                    description_en=f"Purge residual legacy Fcitx 4 config package(s): {', '.join(legacy_residual)}",
                    description_zh=f"清理旧版 Fcitx 4 残留配置包：{', '.join(legacy_residual)}",
                    requires_sudo=True,
                )
            )

        pkgs = list(preset.apt_packages)
        if include_optional:
            pkgs.extend(preset.optional_apt_packages)
        if with_grammar and "librime-plugin-octagram" not in pkgs:
            pkgs.append("librime-plugin-octagram")

        missing_pkgs = [p for p in pkgs if not snapshot.is_installed(p)]
        if missing_pkgs:
            steps.append(
                SetupStep(
                    kind="apt",
                    command=("sudo", "apt-get", "update"),
                    description_en="Refresh Ubuntu/Debian APT package index",
                    description_zh="刷新 Ubuntu/Debian APT 软件源索引",
                    requires_sudo=True,
                )
            )
            steps.append(
                SetupStep(
                    kind="apt",
                    command=("sudo", "apt-get", "install", "-y", *missing_pkgs),
                    description_en=f"Install required IME packages: {', '.join(missing_pkgs)}",
                    description_zh=f"安装所需输入法软件包：{', '.join(missing_pkgs)}",
                    requires_sudo=True,
                )
            )

        if snapshot.im_config_active != preset.framework:
            steps.append(
                SetupStep(
                    kind="im-config",
                    command=("im-config", "-n", preset.framework),
                    description_en=f"Set active desktop input framework to `{preset.framework}`",
                    description_zh=f"将系统输入法框架切换为 `{preset.framework}`",
                    requires_sudo=False,
                )
            )

    # Upstream open-source Rime dictionary/schema cloning (never bundled in imedoc!)
    existing_markers = set(snapshot.rime_dirs.get(preset.framework, []))
    for src in preset.upstream_sources:
        dest = rime_user_dir(preset.framework, snapshot.home_dir)
        expected_marker = (
            "rime-wanxiang"
            if "wanxiang" in src.url
            else ("rime-frost" if "rime-frost" in src.url else "rime-ice")
        )
        if expected_marker not in existing_markers:
            url = resolve_git_url(src.url, mirror=mirror)
            steps.append(
                SetupStep(
                    kind="git-clone",
                    command=("git", "clone", "--depth", "1", url, str(dest)),
                    description_en=f"Fetch upstream {src.name} [{src.license}] into {dest}",
                    description_zh=f"从上游拉取开源词库 {src.name} [{src.license}] 至 {dest}",
                    requires_sudo=False,
                )
            )

        default_custom = dest / "default.custom.yaml"
        needs_custom = False
        needs_grammar_patch = False

        if expected_marker == "rime-wanxiang":
            algebra_name = resolve_wanxiang_algebra(schema)
            if not all_schemas and not default_custom.is_file():
                needs_custom = True
                steps.append(
                    SetupStep(
                        kind="rime-default-custom",
                        command=("write", str(default_custom), "wanxiang"),
                        description_en=f"Pin `wanxiang` as default Rime schema in {default_custom}",
                        description_zh=f"写入 {default_custom} 启用万象拼音（`wanxiang`）为默认方案",
                        requires_sudo=False,
                    )
                )
            wx_custom = dest / "wanxiang.custom.yaml"
            if schema is not None or not wx_custom.is_file():
                needs_custom = True
                steps.append(
                    SetupStep(
                        kind="rime-wanxiang-custom",
                        command=("write", str(wx_custom), algebra_name),
                        description_en=f"Configure Wanxiang layout `{algebra_name}` in {wx_custom}",
                        description_zh=f"写入 {wx_custom} 启用万象拼音方案：`{algebra_name}`",
                        requires_sudo=False,
                    )
                )
            if with_grammar:
                gram_path = dest / WANXIANG_GRAM_FILENAME
                if not gram_path.is_file():
                    gram_url = resolve_git_url(WANXIANG_GRAM_URL, mirror=mirror)
                    steps.append(
                        SetupStep(
                            kind="download-gram",
                            command=("curl", "-fL", "--progress-bar", "-o", str(gram_path), gram_url),
                            description_en=f"Download Wanxiang open grammar model [{WANXIANG_GRAM_LICENSE}] (~366 MB) to {gram_path}",
                            description_zh=f"下载万象开源语法模型 [{WANXIANG_GRAM_LICENSE}]（约 366 MB）至 {gram_path}",
                            requires_sudo=False,
                        )
                    )
        else:
            chosen_schema = (
                resolve_frost_schema(schema) if expected_marker == "rime-frost" else resolve_rime_schema(schema)
            )
            needs_custom = (
                not all_schemas
                and (schema is not None or not default_custom.is_file())
            )
            if needs_custom:
                steps.append(
                    SetupStep(
                        kind="rime-default-custom",
                        command=("write", str(default_custom), chosen_schema),
                        description_en=f"Pin `{chosen_schema}` as clean default schema in {default_custom}",
                        description_zh=f"写入 {default_custom} 锁定 `{chosen_schema}` 为默认方案（防误切多余方案）",
                        requires_sudo=False,
                    )
                )

            if with_grammar:
                gram_path = dest / WANXIANG_GRAM_FILENAME
                if not gram_path.is_file():
                    gram_url = resolve_git_url(WANXIANG_GRAM_URL, mirror=mirror)
                    steps.append(
                        SetupStep(
                            kind="download-gram",
                            command=("curl", "-fL", "--progress-bar", "-o", str(gram_path), gram_url),
                            description_en=f"Download Wanxiang open grammar model [{WANXIANG_GRAM_LICENSE}] (~366 MB) to {gram_path}",
                            description_zh=f"下载万象开源语法模型 [{WANXIANG_GRAM_LICENSE}]（约 366 MB）至 {gram_path}",
                            requires_sudo=False,
                        )
                    )
                schema_custom = dest / f"{chosen_schema}.custom.yaml"
                if not schema_custom.is_file():
                    needs_grammar_patch = True
                    steps.append(
                        SetupStep(
                            kind="rime-grammar-custom",
                            command=("write", str(schema_custom)),
                            description_en=f"Enable Wanxiang octagram grammar model in {schema_custom}",
                            description_zh=f"在 {schema_custom} 中启用万象长句语法模型",
                            requires_sudo=False,
                        )
                    )

        build_dir = dest / "build"
        has_compiled = build_dir.is_dir() and any(p.suffix == ".yaml" for p in build_dir.iterdir())
        if not has_compiled or needs_custom or needs_grammar_patch:
            steps.append(
                SetupStep(
                    kind="rime-deploy",
                    command=("rime_deployer", "--build", str(dest), "/usr/share/rime-data", str(build_dir)),
                    description_en=f"Pre-compile Rime schemas & dictionary in {dest}",
                    description_zh="自动预编译 Rime 方案与词库（无需手动点「重新部署」）",
                    requires_sudo=False,
                )
            )

    if snapshot.desktop == "gnome" and snapshot.gnome_input_sources:
        desired_sources = compute_gnome_input_sources(snapshot.gnome_input_sources, preset.framework)
        if desired_sources != snapshot.gnome_input_sources:
            formatted = format_gsettings_sources(desired_sources)
            steps.append(
                SetupStep(
                    kind="gsettings",
                    command=("gsettings", "set", "org.gnome.desktop.input-sources", "sources", formatted),
                    description_en=f"Sync GNOME input sources to {formatted}",
                    description_zh=f"自动同步 GNOME 系统输入源为 {formatted}",
                    requires_sudo=False,
                )
            )
            if preset.framework == "ibus":
                steps.append(
                    SetupStep(
                        kind="gsettings",
                        command=("gsettings", "set", "org.freedesktop.ibus.general", "switcher-delay-time", "-1"),
                        description_en="Disable IBus switcher popup delay for instant switching",
                        description_zh="关闭 IBus 切换弹窗延迟，提升切输入法响应速度",
                        requires_sudo=False,
                    )
                )

    return preset, steps


def render_setup_plan(preset: SetupPreset, steps: list[SetupStep], lang: str = "en") -> str:
    lines: list[str] = []
    title = preset.name_zh if lang == "zh" else preset.name_en
    summary = preset.summary_zh if lang == "zh" else preset.summary_en
    lines.append("=" * 68)
    lines.append(f"  Preset: {preset.preset_id} — {title}")
    lines.append("=" * 68)
    lines.append(f"  {summary}\n")

    if preset.upstream_sources:
        header = "上游开源组件与许可证声明（由安装时直接拉取，imedoc 不夹带闭源/GPL 数据）：" if lang == "zh" else "Upstream Open-Source Components & Licenses (fetched directly; not bundled in imedoc):"
        lines.append(header)
        for src in preset.upstream_sources:
            lines.append(f"  - {src.name} | License: {src.license} | {src.url}")
        lines.append("")

    step_hdr = "执行计划：" if lang == "zh" else "Execution Plan:"
    lines.append(step_hdr)
    if not steps:
        lines.append("  (All packages and framework settings are already in place.)" if lang == "en" else "  （所有软件包与框架配置均已就绪，无需额外安装。）")
    else:
        for i, st in enumerate(steps, start=1):
            desc = st.description_zh if lang == "zh" else st.description_en
            lines.append(f"  {i}. {desc}")
            lines.append(f"     $ {' '.join(st.command)}")

    notes = preset.post_notes_zh if lang == "zh" else preset.post_notes_en
    if notes:
        lines.append("\n" + ("后续步骤：" if lang == "zh" else "Post-Setup Steps:"))
        for n in notes:
            lines.append(f"  - {n}")
    return "\n".join(lines)


def execute_setup_plan(
    preset: SetupPreset,
    steps: list[SetupStep],
    home_dir: Path | None = None,
    *,
    create_step_backups: bool = True,
) -> None:
    """Execute setup steps safely, backing up any existing Rime dir before replacing."""
    home = home_dir or Path.home()
    for st in steps:
        if st.kind == "git-clone":
            dest = Path(st.command[-1])
            if dest.exists():
                backup_target = dest.parent / f"{dest.name}.bak-imedoc"
                idx = 1
                while backup_target.exists():
                    backup_target = dest.parent / f"{dest.name}.bak-imedoc-{idx}"
                    idx += 1
                shutil.move(str(dest), str(backup_target))
            dest.parent.mkdir(parents=True, exist_ok=True)
        elif st.kind == "im-config":
            if create_step_backups:
                xinputrc = home / ".xinputrc"
                create_backup([xinputrc], tag="setup-im-config", home_dir=home)
        elif st.kind == "rime-default-custom":
            target = Path(st.command[1])
            schema_id = st.command[2] if len(st.command) > 2 else "rime_ice"
            if create_step_backups:
                create_backup([target], tag="setup-rime-schema", home_dir=home)
            target.parent.mkdir(parents=True, exist_ok=True)
            orig = target.read_text(encoding="utf-8", errors="replace") if target.is_file() else None
            target.write_text(patch_rime_default_custom(orig, schema_id=schema_id), encoding="utf-8")
            continue
        elif st.kind == "rime-wanxiang-custom":
            target = Path(st.command[1])
            algebra_name = st.command[2] if len(st.command) > 2 else "全拼"
            if create_step_backups:
                create_backup([target], tag="setup-wanxiang-schema", home_dir=home)
            target.parent.mkdir(parents=True, exist_ok=True)
            orig = target.read_text(encoding="utf-8", errors="replace") if target.is_file() else None
            target.write_text(patch_wanxiang_custom(orig, algebra_name=algebra_name), encoding="utf-8")
            continue
        elif st.kind == "rime-grammar-custom":
            target = Path(st.command[1])
            if create_step_backups:
                create_backup([target], tag="setup-rime-grammar", home_dir=home)
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(build_rime_grammar_custom(), encoding="utf-8")
            continue
        elif st.kind == "download-gram":
            Path(st.command[-2]).parent.mkdir(parents=True, exist_ok=True)
        elif st.kind == "gsettings":
            if shutil.which("gsettings") is None:
                continue
        elif st.kind == "rime-deploy":
            if shutil.which("rime_deployer") is None:
                continue
            Path(st.command[-1]).mkdir(parents=True, exist_ok=True)

        proc = subprocess.run(list(st.command), check=False)
        if proc.returncode != 0:
            raise RuntimeError(f"Setup step failed (exit {proc.returncode}): {' '.join(st.command)}")
