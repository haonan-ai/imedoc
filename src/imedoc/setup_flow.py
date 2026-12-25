"""Transparent, dry-runnable `imedoc setup` planner and executor."""

from __future__ import annotations

import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path

from .backup import create_backup
from .fixer import RIME_ICE_DEFAULT_CUSTOM_YAML
from .models import SetupPreset, SystemSnapshot
from .presets import PRESETS, recommend_preset


@dataclass(frozen=True)
class SetupStep:
    kind: str         # "apt", "im-config", "git-clone", "note"
    command: tuple[str, ...]
    description_en: str
    description_zh: str
    requires_sudo: bool = False


def resolve_git_url(url: str, mirror: str | None = None) -> str:
    if not mirror:
        return url
    mirror_clean = mirror.rstrip("/")
    if url.startswith("https://github.com/"):
        return f"{mirror_clean}/{url}"
    return url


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
) -> tuple[SetupPreset, list[SetupStep]]:
    """Build an explicit, auditable list of setup commands without mutating anything."""
    chosen_id = preset_id or recommend_preset(snapshot)[0]
    if chosen_id not in PRESETS:
        raise ValueError(f"Unknown preset: {chosen_id}. Available: {', '.join(sorted(PRESETS))}")

    preset = PRESETS[chosen_id]
    steps: list[SetupStep] = []

    # 0. Clean residual legacy fcitx4 config packages (`rc` state) if present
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

    # Filter out already-installed apt packages to keep the command minimal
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

    # Switch im-config framework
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
        expected_marker = "rime-wanxiang" if "wanxiang" in src.url else "rime-ice"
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
        # Lock Full Pinyin (rime_ice) as default schema so users don't accidentally land on Double Pinyin
        default_custom = dest / "default.custom.yaml"
        needs_custom = (
            expected_marker == "rime-ice"
            and not all_schemas
            and not default_custom.is_file()
        )
        if needs_custom:
            steps.append(
                SetupStep(
                    kind="rime-default-custom",
                    command=("write", str(default_custom)),
                    description_en=f"Pin Full Pinyin (`rime_ice`) as clean default schema in {default_custom}",
                    description_zh=f"写入 {default_custom} 锁定「雾凇拼音」全拼为默认方案（隐藏九键/双拼防误切）",
                    requires_sudo=False,
                )
            )
        # Pre-compile Rime dictionaries so user doesn't have to click Deploy manually
        build_dir = dest / "build"
        has_compiled = build_dir.is_dir() and any(p.suffix == ".yaml" for p in build_dir.iterdir())
        if not has_compiled or needs_custom:
            steps.append(
                SetupStep(
                    kind="rime-deploy",
                    command=("rime_deployer", "--build", str(dest), "/usr/share/rime-data", str(build_dir)),
                    description_en=f"Pre-compile Rime schemas & dictionary in {dest}",
                    description_zh=f"自动预编译 Rime 方案与词库（无需手动点「重新部署」）",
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
) -> None:
    """Execute setup steps safely, backing up any existing Rime dir before replacing."""
    home = home_dir or Path.home()
    for st in steps:
        if st.kind == "git-clone":
            dest = Path(st.command[-1])
            if dest.exists():
                # Move existing user Rime dir aside cleanly rather than deleting it
                backup_target = dest.parent / f"{dest.name}.bak-imedoc"
                idx = 1
                while backup_target.exists():
                    backup_target = dest.parent / f"{dest.name}.bak-imedoc-{idx}"
                    idx += 1
                shutil.move(str(dest), str(backup_target))
            dest.parent.mkdir(parents=True, exist_ok=True)
        elif st.kind == "im-config":
            # Snapshot user .xinputrc before im-config edits it
            xinputrc = home / ".xinputrc"
            create_backup([xinputrc], tag="setup-im-config", home_dir=home)
        elif st.kind == "rime-default-custom":
            target = Path(st.command[1])
            create_backup([target], tag="setup-rime-schema", home_dir=home)
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(RIME_ICE_DEFAULT_CUSTOM_YAML, encoding="utf-8")
            continue
        elif st.kind == "rime-deploy":
            if shutil.which("rime_deployer") is None:
                continue
            Path(st.command[-1]).mkdir(parents=True, exist_ok=True)

        proc = subprocess.run(list(st.command), check=False)
        if proc.returncode != 0:
            raise RuntimeError(f"Setup step failed (exit {proc.returncode}): {' '.join(st.command)}")
