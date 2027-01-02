"""Structured 27-rule Linux IME health diagnostic engine."""

from __future__ import annotations

import html
import json
from pathlib import Path
from typing import Any

from . import __version__
from .apps import resolve_app_patch_spec
from .desktop import exec_needs_patch
from .i18n import t
from .models import Finding, SystemSnapshot
from .presets import recommend_preset

FCITX4_PACKAGES = ("fcitx-bin", "fcitx", "fcitx-frontend-gtk3", "sogoupinyin", "fcitx-sogoupinyin")
FCITX5_FRONTENDS = (
    "fcitx5-frontend-gtk3",
    "fcitx5-frontend-gtk4",
    "fcitx5-frontend-qt5",
    "fcitx5-frontend-qt6",
)
PACMAN_FCITX5_FRONTENDS = ("fcitx5-gtk", "fcitx5-qt")
DNF_FCITX5_FRONTEND_GROUPS = (
    ("fcitx5-gtk", ("fcitx5-gtk", "fcitx5-gtk3", "fcitx5-gtk4")),
    ("fcitx5-qt", ("fcitx5-qt", "fcitx5-qt5", "fcitx5-qt6")),
)
CJK_FONT_PACKAGES = (
    "fonts-noto-cjk",
    "fonts-noto-cjk-extra",
    "noto-fonts-cjk",
    "google-noto-sans-cjk-fonts",
    "google-noto-sans-cjk-vf-fonts",
    "google-noto-sans-cjk-sc-fonts",
    "adobe-source-han-sans-cn-fonts",
    "wqy-microhei",
)


def _im_env_map_issues(
    env_map: dict[str, str],
    source_en: str,
    source_zh: str,
    fw: str,
    session_type: str,
    desktop: str,
) -> tuple[list[str], list[str]]:
    """Inspect a per-app env mapping (Ghostty `env =`, Zed `terminal.env`) for IME conflicts."""
    reasons_en: list[str] = []
    reasons_zh: list[str] = []
    for key, val in sorted(env_map.items()):
        low = val.lower()
        if (
            key in {"GTK_IM_MODULE", "GTK_IM_MODULES", "QT_IM_MODULE", "QT_IM_MODULES", "XMODIFIERS", "SDL_IM_MODULE"}
            and "fcitx5" in low
        ):
            reasons_en.append(f"{source_en} sets invalid `{key}={val}` (must use `fcitx`, never `fcitx5`)")
            reasons_zh.append(f"{source_zh} 设置了无效值 `{key}={val}`（必须写 `fcitx`，不能写 `fcitx5`）")
        elif key == "GLFW_IM_MODULE" and low in {"fcitx", "fcitx5"}:
            reasons_en.append(f"{source_en} sets invalid `{key}={val}` (GLFW/Kitty requires `ibus`)")
            reasons_zh.append(f"{source_zh} 设置了无效值 `{key}={val}`（GLFW/Kitty 仅识别 `ibus`）")
        elif key == "GTK_IM_MODULES":
            reasons_en.append(f"{source_en} sets plural `GTK_IM_MODULES={val}` (ignored by GTK 3/4)")
            reasons_zh.append(f"{source_zh} 设置了复数 `GTK_IM_MODULES={val}`（GTK 3/4 会静默忽略）")
        elif fw in {"fcitx5", "ibus"} and (
            (key in {"GTK_IM_MODULE", "QT_IM_MODULE"} and ((fw == "fcitx5" and low == "ibus") or (fw == "ibus" and low == "fcitx")))
            or (key == "XMODIFIERS" and ((fw == "fcitx5" and "@im=ibus" in low) or (fw == "ibus" and "@im=fcitx" in low)))
        ):
            reasons_en.append(f"{source_en} sets `{key}={val}`, conflicting with active IME `{fw}`")
            reasons_zh.append(f"{source_zh} 设置了 `{key}={val}`，与当前输入法 `{fw}` 冲突")
        elif session_type == "wayland" and fw == "fcitx5" and desktop != "gnome" and key == "GTK_IM_MODULE" and low == "fcitx":
            reasons_en.append(
                f"{source_en} forces `GTK_IM_MODULE=fcitx` on native Wayland ({desktop}), bypassing `text-input-v3` for child apps"
            )
            reasons_zh.append(
                f"{source_zh} 在原生 Wayland（{desktop}）下强制设置了 `GTK_IM_MODULE=fcitx`，会使子进程绕过 `text-input-v3`"
            )
    return reasons_en, reasons_zh


def run_diagnostics(snapshot: SystemSnapshot) -> list[Finding]:
    """Evaluate all 21 diagnostic rules against a SystemSnapshot."""
    findings: list[Finding] = []
    fw = snapshot.active_framework

    is_pacman = snapshot.pkg_manager == "pacman"
    is_dnf = snapshot.pkg_manager == "dnf"
    is_zypper = snapshot.pkg_manager == "zypper"
    is_ostree = is_dnf and snapshot.is_immutable_ostree
    no_im_config = is_pacman or is_dnf or is_zypper

    # IME001: Legacy Fcitx4 / Sogou Pinyin installed or residual config
    fcitx4_installed = [p for p in FCITX4_PACKAGES if snapshot.is_installed(p)]
    fcitx4_residual = [p for p in FCITX4_PACKAGES if snapshot.has_residual(p)]
    if fcitx4_installed:
        pkgs_str = ", ".join(fcitx4_installed)
        rm_cmd = (
            f"sudo pacman -Rns {' '.join(fcitx4_installed)}"
            if is_pacman
            else (
                f"rpm-ostree uninstall {' '.join(fcitx4_installed)}"
                if is_ostree
                else (
                    f"sudo dnf remove {' '.join(fcitx4_installed)}"
                    if is_dnf
                    else (
                        f"sudo zypper remove {' '.join(fcitx4_installed)}"
                        if is_zypper
                        else f"sudo apt purge {' '.join(fcitx4_installed)} && sudo apt autoremove"
                    )
                )
            )
        )
        findings.append(
            Finding(
                code="IME001",
                severity="ERROR",
                title_en=f"Legacy Fcitx 4 / Sogou packages installed ({pkgs_str})",
                title_zh=f"检测到旧版 Fcitx 4 / 搜狗输入法包（{pkgs_str}）",
                detail_en="Legacy Fcitx 4 and Sogou Pinyin Linux conflict with Fcitx5/IBus and frequently crash or fail under Wayland.",
                detail_zh="旧版 Fcitx 4 与搜狗输入法 Linux 版已年久失修，与 Fcitx5/IBus 冲突，在现代 Wayland 桌面下极易闪退或无法唤起。",
                suggestion_en=f"Remove legacy packages: `{rm_cmd}`",
                suggestion_zh=f"彻底卸载旧版包：`{rm_cmd}`",
            )
        )
    elif fcitx4_residual:
        pkgs_str = ", ".join(fcitx4_residual)
        findings.append(
            Finding(
                code="IME001",
                severity="WARN",
                title_en=f"Residual Fcitx 4 config packages left behind ({pkgs_str})",
                title_zh=f"检测到旧版 Fcitx 4 残留配置包（{pkgs_str}）",
                detail_en="Removed packages left residual config files (`rc` state in dpkg), which can confuse im-config or XDG hooks.",
                detail_zh="dpkg 中存在处于 `rc` 状态的旧版 Fcitx 4 残留配置，可能干扰 im-config 或桌面环境启动钩子。",
                suggestion_en=f"Clean residual configs: `sudo apt purge {' '.join(fcitx4_residual)}`",
                suggestion_zh=f"清理残留配置：`sudo apt purge {' '.join(fcitx4_residual)}`",
            )
        )

    # IME002: Dual IME framework conflict (running daemons or im-config mismatch)
    if "fcitx5" in snapshot.running_daemons and "ibus" in snapshot.running_daemons:
        gnome_fcitx5_auto = fw == "fcitx5" and snapshot.desktop == "gnome"
        if gnome_fcitx5_auto:
            sug_en = (
                "Run `imedoc fix` to install a user-level systemd drop-in (`ConditionPathExists=!/usr/bin/fcitx5`) "
                "and immediately stop `org.freedesktop.IBus.session.GNOME.service` (zero sudo, fully reversible)."
            )
            sug_zh = (
                "运行 `imedoc fix`（或点击界面「立即修复」）即可写入用户态 systemd 条件覆盖并立即停止 "
                "`org.freedesktop.IBus.session.GNOME.service` 冲突循环（免 sudo，随时可撤销）。"
            )
        else:
            sug_en = (
                "Keep only one daemon active, run `imedoc fix`, and log out/in."
                if no_im_config
                else "Commit to one framework via `im-config -n fcitx5` (or `im-config -n ibus`) and log out/in."
            )
            sug_zh = (
                "仅保留单一框架守护进程，运行 `imedoc fix` 并注销重新登录。"
                if no_im_config
                else "通过 `im-config -n fcitx5`（或 `im-config -n ibus`）明确单一框架并注销重新登录。"
            )
        findings.append(
            Finding(
                code="IME002",
                severity="ERROR",
                title_en="Both Fcitx5 and IBus daemons are running simultaneously",
                title_zh="Fcitx5 与 IBus 守护进程同时运行（框架冲突）",
                detail_en=(
                    "Running both `fcitx5` and `ibus-daemon` causes hotkey hijacking, input focus resets, and "
                    "on Ubuntu GNOME triggers an endless 90s restart crash-loop in `org.freedesktop.IBus.session.GNOME.service`."
                ),
                detail_zh=(
                    "同时运行 `fcitx5` 与 `ibus-daemon` 会互相抢占焦点或导致候选框异常；在 Ubuntu GNOME 上 "
                    "`org.freedesktop.IBus.session.GNOME.service` 还会因为抢不到 D-Bus 总线每 90 秒无限超时重启。"
                ),
                suggestion_en=sug_en,
                suggestion_zh=sug_zh,
                auto_fixable=gnome_fcitx5_auto,
                fix_category="daemon" if gnome_fcitx5_auto else "",
            )
        )
    elif not no_im_config and snapshot.is_installed("fcitx5") and snapshot.im_config_active == "ibus":
        findings.append(
            Finding(
                code="IME002",
                severity="WARN",
                title_en="Fcitx5 is installed, but im-config is still active on IBus",
                title_zh="已安装 Fcitx5，但系统 im-config 当前仍指向 IBus",
                detail_en="Applications launched by the desktop session will default to IBus instead of Fcitx5 unless you switch im-config.",
                detail_zh="桌面会话启动的应用会默认走 IBus 而非 Fcitx5，造成「装了 Fcitx5 却切不出来」的典型故障。",
                suggestion_en="Switch system framework with `im-config -n fcitx5` and re-login (or stick with `ibus-rime`).",
                suggestion_zh="若打算用 Fcitx5，请运行 `im-config -n fcitx5` 并注销重登；若打算用 IBus，推荐配合 `ibus-rime`。",
            )
        )

    # IME003: Stuck on default Ubuntu ibus-libpinyin only
    if (
        fw == "ibus"
        and snapshot.is_installed("ibus-libpinyin")
        and not snapshot.is_installed("ibus-rime")
        and not snapshot.is_installed("fcitx5")
    ):
        rec_id, _, _ = recommend_preset(snapshot)
        findings.append(
            Finding(
                code="IME003",
                severity="WARN",
                title_en="Only Ubuntu default `ibus-libpinyin` is installed",
                title_zh="当前仅安装了 Ubuntu 默认自带的 `ibus-libpinyin`（智能拼音）",
                detail_en="`ibus-libpinyin` ships with an outdated dictionary and weak typo/long-sentence handling, which is the #1 reason users find Ubuntu Chinese typing frustrating.",
                detail_zh="系统自带 `ibus-libpinyin` 默认词库陈旧、整句与容错能力较弱，是 Ubuntu 中文输入体验不佳的首要原因。",
                suggestion_en=f"Run `imedoc setup --preset {rec_id}` to upgrade to a modern Rime/Fcitx5 stack.",
                suggestion_zh=f"运行 `imedoc setup --preset {rec_id}` 一键升级到现代开源词库方案。",
            )
        )

    # IME004: GNOME + Wayland + Fcitx5 protocol trade-off notice
    if snapshot.desktop == "gnome" and snapshot.session_type == "wayland" and fw == "fcitx5":
        findings.append(
            Finding(
                code="IME004",
                severity="WARN",
                title_en="GNOME Wayland lacks `zwp_input_method_v2` protocol for Fcitx5",
                title_zh="GNOME Wayland 原生不支持 Fcitx5 所需的 `zwp_input_method_v2` 协议",
                detail_en="GNOME Mutter tightly couples native Wayland text-input to IBus. Fcitx5 still works on GNOME Wayland, but Electron/Chromium apps need XWayland overrides and candidate styling benefits from Kimpanel.",
                detail_zh="GNOME Mutter 将原生 Wayland 文本输入深度绑定在 IBus 上。Fcitx5 在 GNOME Wayland 下可用，但 Electron/Chromium 需做 XWayland 适配且建议装 Kimpanel 扩展；若追求零折腾可改用 `gnome-ibus-rime`。",
                suggestion_en="Run `imedoc fix` to configure GNOME-safe app overrides, or switch to `imedoc setup --preset gnome-ibus-rime`.",
                suggestion_zh="运行 `imedoc fix` 应用 GNOME Wayland 安全覆盖，或切换至更原生的 `imedoc setup --preset gnome-ibus-rime`。",
            )
        )

    # IME005: GNOME Wayland + Fcitx5 missing Kimpanel extension (not required on GNOME X11!)
    if (
        snapshot.desktop == "gnome"
        and snapshot.session_type == "wayland"
        and fw == "fcitx5"
        and (not snapshot.kimpanel_installed or snapshot.kimpanel_enabled is False)
    ):
        status_en = "installed but disabled" if snapshot.kimpanel_installed else "not installed"
        status_zh = "已安装但未启用" if snapshot.kimpanel_installed else "未安装"
        sugg_en = (
            "Run `gnome-extensions enable kimpanel@kde.org` and restart Fcitx5 (`fcitx5 -r`)."
            if snapshot.kimpanel_installed
            else "Install 'Input Method Panel' (kimpanel@kde.org) from extensions.gnome.org (or Extension Manager) and enable it."
        )
        sugg_zh = (
            "运行 `gnome-extensions enable kimpanel@kde.org` 启用扩展，然后重载 Fcitx5（`fcitx5 -r`）。"
            if snapshot.kimpanel_installed
            else "通过 Extension Manager 或 extensions.gnome.org 安装并启用「Input Method Panel (`kimpanel@kde.org`)」。"
        )
        findings.append(
            Finding(
                code="IME005",
                severity="WARN",
                title_en=f"GNOME Shell extension `kimpanel@kde.org` is {status_en}",
                title_zh=f"GNOME 扩展 `kimpanel@kde.org` {status_zh}",
                detail_en="Without Kimpanel on GNOME Wayland, Fcitx5 classicui cannot query global cursor coordinates, causing candidate boxes to jump to the top-left/bottom-left corner or miss the cursor.",
                detail_zh="在 GNOME Wayland 下缺少或未启用 Kimpanel 扩展时，Fcitx5 无法获取光标全局坐标，候选框极易飞到屏幕左上/左下角或不跟随光标。",
                suggestion_en=sugg_en,
                suggestion_zh=sugg_zh,
            )
        )

    # IME006: Environment variable traps
    bad_fcitx5_token = [
        o for o in snapshot.env_occurrences
        if o.key in {"GTK_IM_MODULE", "GTK_IM_MODULES", "QT_IM_MODULE", "QT_IM_MODULES", "XMODIFIERS"}
        and ("fcitx5" in o.value)
    ]
    if bad_fcitx5_token:
        locs = ", ".join(f"{o.key}={o.value} ({o.source})" for o in bad_fcitx5_token)
        findings.append(
            Finding(
                code="IME006",
                severity="ERROR",
                title_en="Invalid `fcitx5` value in IM environment variable(s) (must be `fcitx`)",
                title_zh="环境变量中误填了 `fcitx5`（必须写为 `fcitx`）",
                detail_en=f"Found: {locs}. Qt/GTK/WPS/WeChat/Flatpak only recognize `fcitx` (and `@im=fcitx`), NOT `fcitx5`.",
                detail_zh=f"检测到：{locs}。Qt/GTK/WPS/微信/Flatpak 只识别 `fcitx` 与 `@im=fcitx`，写成 `fcitx5` 会导致无法唤出输入法。",
                suggestion_en="Run `imedoc fix` to write clean user-level environment.d config and replace invalid `fcitx5` tokens.",
                suggestion_zh="运行 `imedoc fix` 修正环境变量为标准 `fcitx`。",
                auto_fixable=True,
                fix_category="env",
            )
        )

    # Silent typo: GTK_IM_MODULES (plural) is ignored by GTK 3/4 (only singular GTK_IM_MODULE exists)
    gtk_plural = [o for o in snapshot.env_occurrences if o.key == "GTK_IM_MODULES"]
    if not gtk_plural and "GTK_IM_MODULES" in snapshot.process_env:
        gtk_plural_srcs = "process env"
    elif gtk_plural:
        gtk_plural_srcs = ", ".join(f"{o.key}={o.value} ({o.source})" for o in gtk_plural)
    else:
        gtk_plural_srcs = ""
    if gtk_plural_srcs:
        findings.append(
            Finding(
                code="IME006",
                severity="WARN",
                title_en="Plural `GTK_IM_MODULES` is ignored by GTK 3/4 (only singular `GTK_IM_MODULE` exists)",
                title_zh="检测到复数变量 `GTK_IM_MODULES`（GTK 3/4 仅识别单数 `GTK_IM_MODULE`，复数写法会被静默忽略）",
                detail_en=f"Found: {gtk_plural_srcs}. Unlike Qt 6.7+'s `QT_IM_MODULES`, GTK 3/4 only reads singular `GTK_IM_MODULE` (a single module name).",
                detail_zh=f"检测到：{gtk_plural_srcs}。与 Qt 6.7+ 的 `QT_IM_MODULES` 不同，GTK 3/4 仅读取单数 `GTK_IM_MODULE`（且仅接受单个模块名）。",
                suggestion_en="Replace `GTK_IM_MODULES` with `GTK_IM_MODULE=fcitx` (or leave unset on native Wayland compositors).",
                suggestion_zh="请将 `GTK_IM_MODULES` 改为 `GTK_IM_MODULE=fcitx`（原生 Wayland 合成器下建议直接不设）。",
            )
        )

    # Qt 6.7+ QT_IM_MODULES uses ';' semicolon separator (':' or ',' breaks fallback parsing)
    bad_qt_plural_sep = [
        o for o in snapshot.env_occurrences
        if o.key == "QT_IM_MODULES" and (":" in o.value or "," in o.value)
    ]
    if not bad_qt_plural_sep and any(ch in snapshot.process_env.get("QT_IM_MODULES", "") for ch in (":", ",")):
        bad_qt_sep_desc = f"QT_IM_MODULES={snapshot.process_env['QT_IM_MODULES']} (process env)"
    elif bad_qt_plural_sep:
        bad_qt_sep_desc = ", ".join(f"{o.key}={o.value} ({o.source})" for o in bad_qt_plural_sep)
    else:
        bad_qt_sep_desc = ""
    if bad_qt_sep_desc:
        findings.append(
            Finding(
                code="IME006",
                severity="WARN",
                title_en="`QT_IM_MODULES` uses invalid separator (Qt 6.7+ requires `;`, not `:` or `,`)",
                title_zh="`QT_IM_MODULES` 分隔符有误（Qt 6.7+ 必须使用分号 `;`，不能用 `:` 或 `,`）",
                detail_en=f"Found: {bad_qt_sep_desc}. Qt 6.7+ splits `QT_IM_MODULES` on `;` (for example `QT_IM_MODULES=\"wayland;fcitx;ibus\"`).",
                detail_zh=f"检测到：{bad_qt_sep_desc}。Qt 6.7+ 按分号 `;` 拆分回退列表（正确示例：`QT_IM_MODULES=\"wayland;fcitx;ibus\"`）。",
                suggestion_en='Use semicolon syntax like `QT_IM_MODULES="wayland;fcitx;ibus"` (quoted in shell profiles).',
                suggestion_zh='改为分号语法，例如 `QT_IM_MODULES="wayland;fcitx;ibus"`（在 shell 配置中请加引号）。',
            )
        )

    # Conflicting env var values across files
    by_key: dict[str, set[str]] = {}
    for o in snapshot.env_occurrences:
        if o.key in {"GTK_IM_MODULE", "QT_IM_MODULE", "XMODIFIERS"}:
            by_key.setdefault(o.key, set()).add(o.value)
    conflicting_keys = {k: sorted(vs) for k, vs in by_key.items() if len(vs) > 1}
    if conflicting_keys:
        desc = "; ".join(f"{k}: {vs}" for k, vs in conflicting_keys.items())
        findings.append(
            Finding(
                code="IME006",
                severity="ERROR",
                title_en="Conflicting IME environment variables across startup files",
                title_zh="多个启动配置文件中存在互相冲突的输入法环境变量",
                detail_en=f"Conflicting values found ({desc}), causing inconsistent IME behavior between terminal-launched and menu-launched apps.",
                detail_zh=f"检测到冲突赋值（{desc}），会导致终端启动与图标启动的应用输入法行为不一致。",
                suggestion_en="Consolidate IME env vars into `~/.config/environment.d/60-imedoc.conf` and remove stale duplicates.",
                suggestion_zh="建议统一收敛到 `~/.config/environment.d/60-imedoc.conf` 并清理过时重复项。",
                auto_fixable=True,
                fix_category="env",
            )
        )

    # Wayland + Fcitx5 global GTK_IM_MODULE warning (per official Fcitx5 Wayland Wiki)
    if snapshot.session_type == "wayland" and fw == "fcitx5" and snapshot.desktop != "gnome":
        gtk_global = [o for o in snapshot.env_occurrences if o.key == "GTK_IM_MODULE" and o.value == "fcitx"]
        if gtk_global:
            srcs = ", ".join(o.source for o in gtk_global)
            findings.append(
                Finding(
                    code="IME006",
                    severity="WARN",
                    title_en="Global `GTK_IM_MODULE=fcitx` set on native Wayland compositor",
                    title_zh="在原生 Wayland 合成器下设置了全局 `GTK_IM_MODULE=fcitx`",
                    detail_en=f"Found in {srcs}. Official Fcitx5 Wayland guidance recommends leaving global GTK_IM_MODULE unset on compositors supporting text-input-v3 so native GTK3/GTK4 apps use Wayland IME cleanly.",
                    detail_zh=f"在 {srcs} 中发现全局设置。Fcitx5 官方 Wayland 文档建议在支持 text-input-v3 的合成器上不全局设置 GTK_IM_MODULE，以免原生 GTK 应用候选框定位错乱。",
                    suggestion_en="Prefer `XMODIFIERS=@im=fcitx` globally and per-app overrides where needed.",
                    suggestion_zh="建议全局仅保留 `XMODIFIERS=@im=fcitx`，仅对特定 XWayland/Qt 应用做应用级注入。",
                )
            )

    # Missing GTK_IM_MODULE=fcitx on GNOME Wayland + Fcitx5 (causes XIM fallback & misplaced candidate box)
    if snapshot.desktop == "gnome" and snapshot.session_type == "wayland" and fw == "fcitx5":
        has_gtk_fcitx = any(
            o.key == "GTK_IM_MODULE" and o.value.strip() == "fcitx" for o in snapshot.env_occurrences
        ) or (snapshot.process_env.get("GTK_IM_MODULE", "").strip() == "fcitx")
        if not has_gtk_fcitx:
            findings.append(
                Finding(
                    code="IME006",
                    severity="WARN",
                    title_en="`GTK_IM_MODULE=fcitx` is missing on GNOME Wayland + Fcitx5",
                    title_zh="GNOME Wayland + Fcitx5 下未配置 `GTK_IM_MODULE=fcitx`",
                    detail_en=(
                        "Unlike KDE/Hyprland, GNOME Mutter does not implement `zwp_input_method_v2`. "
                        "Without `GTK_IM_MODULE=fcitx`, GTK3/GTK4 apps fall back to XIM or IBus, causing candidate boxes to stay stuck in a corner or fail to follow the cursor."
                    ),
                    detail_zh=(
                        "与 KDE/Hyprland 不同，GNOME Mutter 不支持 `zwp_input_method_v2`。"
                        "未设置 `GTK_IM_MODULE=fcitx` 时，GTK3/GTK4 应用会回退到 XIM 或 IBus，导致候选框固定在窗口角落或不跟随光标。"
                    ),
                    suggestion_en="Run `imedoc fix` to write `GTK_IM_MODULE=fcitx` into `~/.config/environment.d/60-imedoc.conf`, then log out and back in.",
                    suggestion_zh="运行 `imedoc fix` 将 `GTK_IM_MODULE=fcitx` 写入 `~/.config/environment.d/60-imedoc.conf`，注销重登生效。",
                    auto_fixable=True,
                    fix_category="env",
                )
            )

    # Missing XMODIFIERS when using Fcitx5
    has_xmod = any(o.key == "XMODIFIERS" and "fcitx" in o.value for o in snapshot.env_occurrences) or (
        "fcitx" in snapshot.process_env.get("XMODIFIERS", "")
    )
    if fw == "fcitx5" and not has_xmod:
        findings.append(
            Finding(
                code="IME006",
                severity="WARN",
                title_en="`XMODIFIERS=@im=fcitx` is not configured for Fcitx5",
                title_zh="未配置 Fcitx5 必需的 `XMODIFIERS=@im=fcitx` 环境变量",
                detail_en="X11 and XWayland applications rely on `XMODIFIERS=@im=fcitx` to communicate with Fcitx5.",
                detail_zh="X11 与 XWayland 应用依赖 `XMODIFIERS=@im=fcitx` 连接 Fcitx5，缺失会导致旧版或混合应用无法打中文。",
                suggestion_en="Run `imedoc fix` to write `~/.config/environment.d/60-imedoc.conf`.",
                suggestion_zh="运行 `imedoc fix` 自动写入 `~/.config/environment.d/60-imedoc.conf`。",
                auto_fixable=True,
                fix_category="env",
            )
        )

    # IME007: Missing Fcitx5 autostart (aware of KDE Wayland KWin launcher & Hyprland exec-once)
    kde_kwin_launches_fcitx5 = (
        snapshot.desktop == "kde"
        and snapshot.session_type == "wayland"
        and "fcitx5" in snapshot.kde_wayland_im.lower()
    )
    if fw == "fcitx5" and snapshot.desktop == "hyprland":
        if snapshot.hyprland_conf_exists and not snapshot.hyprland_has_fcitx5_exec:
            findings.append(
                Finding(
                    code="IME007",
                    severity="WARN",
                    title_en="Hyprland config (`~/.config/hypr/hyprland.conf`) has no `exec-once = fcitx5` entry",
                    title_zh="Hyprland 配置（`~/.config/hypr/hyprland.conf`）中未配置 `exec-once = fcitx5` 自启",
                    detail_en="Hyprland does not execute `~/.config/autostart/*.desktop` by default; Fcitx5 will not auto-start unless launched via `exec-once`.",
                    detail_zh="Hyprland 默认不会执行 `~/.config/autostart/*.desktop`，必须写入 `exec-once = fcitx5 -d` 才能开机拉起输入法。",
                    suggestion_en="Add `exec-once = fcitx5 -d` to `~/.config/hypr/hyprland.conf` and reload Hyprland.",
                    suggestion_zh="在 `~/.config/hypr/hyprland.conf` 中添加 `exec-once = fcitx5 -d` 并重载 Hyprland。",
                )
            )
    elif fw == "fcitx5" and not snapshot.fcitx5_autostart_exists and not kde_kwin_launches_fcitx5:
        findings.append(
            Finding(
                code="IME007",
                severity="WARN",
                title_en="Fcitx5 XDG autostart entry is missing",
                title_zh="缺少 Fcitx5 开机自启配置（`~/.config/autostart/fcitx5.desktop`）",
                detail_en="On Ubuntu 24.04+ GNOME sessions, Fcitx5 often fails to auto-launch at login unless an XDG autostart desktop entry exists.",
                detail_zh="Ubuntu 24.04+ GNOME 会话中，缺少 XDG 自启文件常导致重启后输入法未启动，需要手动敲 `fcitx5 -d`。",
                suggestion_en="Run `imedoc fix` to create `~/.config/autostart/fcitx5.desktop`.",
                suggestion_zh="运行 `imedoc fix` 一键创建 `~/.config/autostart/fcitx5.desktop`。",
                auto_fixable=True,
                fix_category="autostart",
            )
        )

    # IME008: Missing Fcitx5 toolkit frontend modules
    if fw == "fcitx5":
        if is_pacman:
            missing_fe = [pkg for pkg in PACMAN_FCITX5_FRONTENDS if not snapshot.is_installed(pkg)]
            install_hint_en = f"Install frontends: `sudo pacman -S --needed {' '.join(missing_fe)}` (or `fcitx5-im`)."
            install_hint_zh = f"安装缺失前端：`sudo pacman -S --needed {' '.join(missing_fe)}`（或安装 `fcitx5-im` 组）。"
        elif is_dnf or is_zypper:
            missing_fe = [
                canonical
                for canonical, group in DNF_FCITX5_FRONTEND_GROUPS
                if not any(snapshot.is_installed(p) for p in group)
            ]
            pm_inst = "rpm-ostree install" if is_ostree else ("sudo zypper install" if is_zypper else "sudo dnf install")
            install_hint_en = f"Install frontends: `{pm_inst} {' '.join(missing_fe)}`."
            install_hint_zh = f"安装缺失前端：`{pm_inst} {' '.join(missing_fe)}`。"
        elif not snapshot.is_installed("fcitx5-frontend-all"):
            missing_fe = [pkg for pkg in FCITX5_FRONTENDS if not snapshot.is_installed(pkg)]
            install_hint_en = f"Install frontends: `sudo apt install {' '.join(missing_fe)}` (or `fcitx5-frontend-all`)."
            install_hint_zh = f"安装缺失前端：`sudo apt install {' '.join(missing_fe)}`（或直接装 `fcitx5-frontend-all`）。"
        else:
            missing_fe = []
            install_hint_en = ""
            install_hint_zh = ""
        if missing_fe:
            pkgs_str = ", ".join(missing_fe)
            findings.append(
                Finding(
                    code="IME008",
                    severity="ERROR",
                    title_en=f"Missing Fcitx5 toolkit frontend(s): {pkgs_str}",
                    title_zh=f"缺少 Fcitx5 工具包前端模块：{pkgs_str}",
                    detail_en="Missing GTK/Qt frontends cause Fcitx5 to silently fail inside apps built with those toolkits.",
                    detail_zh="缺少对应 GTK/Qt 前端模块会导致该类应用内完全无法呼出 Fcitx5 候选框。",
                    suggestion_en=install_hint_en,
                    suggestion_zh=install_hint_zh,
                )
            )

    # IME009 & IME010: Rime dictionary quality & Lua/Octagram plugin dependencies
    rime_fw = "fcitx5" if snapshot.is_installed("fcitx5-rime") else ("ibus" if snapshot.is_installed("ibus-rime") else None)
    if rime_fw:
        markers = snapshot.rime_dirs.get(rime_fw, [])
        if "rime-ice" not in markers and "rime-wanxiang" not in markers and "rime-frost" not in markers:
            findings.append(
                Finding(
                    code="IME009",
                    severity="WARN",
                    title_en=f"Rime ({rime_fw}) is using minimal default schema (no rime-ice / rime-frost / rime-wanxiang detected)",
                    title_zh=f"Rime（{rime_fw}）尚未配置现代词库（未检测到雾凇/白霜/万象拼音）",
                    detail_en="Rime's built-in Luna Pinyin dictionary is tiny and dated. Modern schemas like rime-ice, rime-frost, or rime-wanxiang dramatically improve accuracy.",
                    detail_zh="Rime 默认自带的明月拼音词库偏小且老旧，配置雾凇拼音（rime-ice）、白霜拼音（rime-frost）或万象拼音后打字体验会质变。",
                    suggestion_en=f"Run `imedoc setup --preset {'gnome-ibus-rime' if rime_fw == 'ibus' else 'fcitx5-rime'}` (or `--dict rime-frost` / `--dict wanxiang`) to deploy a modern dictionary cleanly.",
                    suggestion_zh=f"运行 `imedoc setup --preset {'gnome-ibus-rime' if rime_fw == 'ibus' else 'fcitx5-rime'}`（或加 `--dict rime-frost` / `--dict wanxiang`）一键部署现代词库。",
                )
            )
        has_lua = snapshot.is_installed("librime-plugin-lua") or snapshot.is_installed("librime-lua") or snapshot.rime_builtin_lua
        if ("rime-ice" in markers or "rime-frost" in markers or "rime-wanxiang" in markers or "lua-scripts" in markers) and not has_lua:
            lua_cmd = (
                "sudo pacman -S --needed librime"
                if is_pacman
                else (
                    "rpm-ostree install librime-lua"
                    if is_ostree
                    else (
                        "sudo zypper install librime-lua"
                        if is_zypper
                        else ("sudo dnf install librime-lua" if is_dnf else "sudo apt install librime-plugin-lua")
                    )
                )
            )
            findings.append(
                Finding(
                    code="IME010",
                    severity="ERROR",
                    title_en="Rime Lua schema detected, but Rime Lua plugin (`librime-lua`) is NOT installed",
                    title_zh="检测到雾凇/万象等 Lua 方案，但未安装 Rime Lua 插件",
                    detail_en="Without Rime Lua support, Rime silently drops Lua filters/translators (date/time, smart candidate sorting, punctuation helpers) or fails deployment.",
                    detail_zh="缺少 Rime Lua 插件会导致雾凇/万象拼音的 Lua 滤镜、日期/计算器与词序优化静默失效或部署报错。",
                    suggestion_en=f"Install plugin: `{lua_cmd}` and re-deploy Rime.",
                    suggestion_zh=f"安装插件：`{lua_cmd}`，然后重新部署 Rime。",
                )
            )
        has_octa = snapshot.is_installed("librime-plugin-octagram") or snapshot.is_installed("librime-octagram") or snapshot.rime_builtin_octagram
        if ("rime-wanxiang" in markers or "octagram-model" in markers) and not has_octa:
            octa_cmd = (
                "sudo pacman -S --needed librime"
                if is_pacman
                else (
                    "rpm-ostree install librime-lua"
                    if is_ostree
                    else (
                        "sudo zypper install librime-lua"
                        if is_zypper
                        else ("sudo dnf install librime-lua" if is_dnf else "sudo apt install librime-plugin-octagram")
                    )
                )
            )
            findings.append(
                Finding(
                    code="IME010",
                    severity="WARN",
                    title_en="Rime Wanxiang / grammar model detected, but Rime Octagram plugin is missing",
                    title_zh="检测到万象拼音/语法模型，但未安装 Rime Octagram 语法插件",
                    detail_en="Grammar-model long-sentence scoring requires Rime Octagram support.",
                    detail_zh="万象长句语法模型依赖 Octagram 插件才能生效。",
                    suggestion_en=f"Install plugin: `{octa_cmd}` and re-deploy Rime.",
                    suggestion_zh=f"安装插件：`{octa_cmd}`，然后重新部署 Rime。",
                )
            )

    # IME011: Missing CJK fonts
    if not any(snapshot.is_installed(fp) for fp in CJK_FONT_PACKAGES):
        font_pkg = "noto-fonts-cjk" if is_pacman else ("google-noto-sans-cjk-fonts" if (is_dnf or is_zypper) else "fonts-noto-cjk")
        font_cmd = (
            f"sudo pacman -S --needed {font_pkg}"
            if is_pacman
            else (
                f"rpm-ostree install {font_pkg}"
                if is_ostree
                else (
                    f"sudo zypper install {font_pkg}"
                    if is_zypper
                    else (f"sudo dnf install {font_pkg}" if is_dnf else f"sudo apt install {font_pkg}")
                )
            )
        )
        findings.append(
            Finding(
                code="IME011",
                severity="WARN",
                title_en=f"CJK system fonts (`{font_pkg}`) not installed",
                title_zh=f"未安装 CJK 系统字体包（`{font_pkg}`）",
                detail_en="Missing CJK fonts can cause candidate popups or apps to render missing glyphs (tofu boxes).",
                detail_zh="缺少 CJK 字体可能导致候选框或部分桌面软件中的生僻汉字显示为方块乱码。",
                suggestion_en=f"Install CJK fonts: `{font_cmd}`",
                suggestion_zh=f"安装字体：`{font_cmd}`",
            )
        )

    # IME012: Daemon not running in graphical session
    if snapshot.session_type in {"wayland", "x11"} and fw in {"fcitx5", "ibus"} and fw not in snapshot.running_daemons:
        findings.append(
            Finding(
                code="IME012",
                severity="ERROR",
                title_en=f"Expected IME daemon `{fw}` is not running in this {snapshot.session_type} session",
                title_zh=f"当前图形会话（{snapshot.session_type}）中 `{fw}` 守护进程未运行",
                detail_en="Even with packages installed, input switching will not respond until the daemon is active.",
                detail_zh="即使已装包，守护进程未拉起时按切换快捷键也不会有任何响应。",
                suggestion_en=f"Start daemon now (`{'fcitx5 -d' if fw == 'fcitx5' else 'ibus-daemon -drx'}`) and check autostart.",
                suggestion_zh=f"立即拉起进程（`{'fcitx5 -d' if fw == 'fcitx5' else 'ibus-daemon -drx'}`）并检查开机自启。",
            )
        )

    # IME013: App-level compatibility scan (VS Code, Cursor, Chrome, Obsidian, WeChat, WPS, Discord, JetBrains)
    apps_needing_fix: list[tuple[str, str, str]] = []
    for app in snapshot.installed_apps:
        spec, reason_en, reason_zh = resolve_app_patch_spec(app, snapshot)
        if spec is None:
            continue
        try:
            content = app.active_path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        if exec_needs_patch(content, spec):
            apps_needing_fix.append((f"{app.display_name} ({app.desktop_filename})", reason_en, reason_zh))

    if apps_needing_fix:
        names = ", ".join(item[0] for item in apps_needing_fix)
        findings.append(
            Finding(
                code="IME013",
                severity="WARN",
                title_en=f"{len(apps_needing_fix)} desktop app(s) lack IME compatibility overrides",
                title_zh=f"检测到 {len(apps_needing_fix)} 个已安装应用缺少输入法兼容配置",
                detail_en=f"Affected: {names}. These apps commonly fail to invoke CJK IME or freeze candidate windows under {snapshot.desktop}/{snapshot.session_type} ({fw}).",
                detail_zh=f"受影响应用：{names}。在当前 {snapshot.desktop}/{snapshot.session_type}（{fw}）环境下容易出现打不出中文或候选框不跟随。",
                suggestion_en="Run `imedoc fix --dry-run` to preview safe user-local `.desktop` overrides under `~/.local/share/applications/`.",
                suggestion_zh="运行 `imedoc fix --dry-run` 预览 `~/.local/share/applications/` 下的用户态无损修复方案。",
                auto_fixable=True,
                fix_category="app",
            )
        )

    # IME014: Deprecated ~/.pam_environment (only if it actually sets IME variables!)
    pam_ime_vars = [o for o in snapshot.env_occurrences if o.source.endswith(".pam_environment")]
    if snapshot.pam_environment_exists and pam_ime_vars:
        keys = ", ".join(sorted({o.key for o in pam_ime_vars}))
        findings.append(
            Finding(
                code="IME014",
                severity="INFO",
                title_en=f"Deprecated `~/.pam_environment` contains IME variable(s) ({keys})",
                title_zh=f"已弃用的 `~/.pam_environment` 中包含输入法变量（{keys}）",
                detail_en="Ubuntu 22.04+ deprecated PAM user env reading; IME variables stored there are often ignored silently.",
                detail_zh="Ubuntu 22.04+ 已弃用 `~/.pam_environment`，写在其中的输入法环境变量往往静默失效。",
                suggestion_en="Move IME variables to `~/.config/environment.d/60-imedoc.conf` (via `imedoc fix`).",
                suggestion_zh="建议迁移至 `~/.config/environment.d/60-imedoc.conf`（运行 `imedoc fix` 自动处理）。",
            )
        )

    # IME015: Fcitx5 profile missing a CJK input method (would otherwise require manual fcitx5-configtool click)
    cjk_fcitx5_ims = {"rime", "pinyin", "shuangpin", "wbx", "wbpy", "mozc", "anthy", "skk", "hangul", "chewing", "jyutping"}
    if fw == "fcitx5" and not (set(snapshot.fcitx5_profile_ims) & cjk_fcitx5_ims):
        findings.append(
            Finding(
                code="IME015",
                severity="WARN",
                title_en="Fcitx5 profile (`~/.config/fcitx5/profile`) has no CJK input method enabled",
                title_zh="Fcitx5 尚未在配置文件（`~/.config/fcitx5/profile`）中启用中文/CJK 输入法",
                detail_en="Even with Fcitx5 and Rime/Pinyin installed, Ctrl+Space will not switch to Chinese until the engine is added to `~/.config/fcitx5/profile`.",
                detail_zh="即使已安装 Fcitx5 和 Rime/拼音，若未写入 `~/.config/fcitx5/profile`，注销重登后按 Ctrl+Space 仍切不出中文，需要手动打开 `fcitx5-configtool` 添加。",
                suggestion_en="Run `imedoc fix` to automatically enable your installed CJK engine in `~/.config/fcitx5/profile`.",
                suggestion_zh="运行 `imedoc fix` 自动将已安装的中文/CJK 引擎写入 `~/.config/fcitx5/profile`，免去手工点选。",
                auto_fixable=True,
                fix_category="profile",
            )
        )

    # IME016: Fcitx5 defaults reset every new/switched window back to English keyboard
    if fw == "fcitx5" and (
        snapshot.fcitx5_active_by_default is not True
        or snapshot.fcitx5_share_input_state not in {"All", "Program"}
    ):
        findings.append(
            Finding(
                code="IME016",
                severity="INFO",
                title_en="Fcitx5 resets input to English when switching or reopening apps",
                title_zh="Fcitx5 当前采用分窗口默认英文模式（切换或重开应用会跳回「键盘 英语」）",
                detail_en="Fcitx5 defaults to `ActiveByDefault=False` and `ShareInputState=No`, causing Chrome/VS Code/reopened apps to revert to English keyboard instead of staying in your CJK engine.",
                detail_zh="Fcitx5 默认关闭「默认激活」与「共享输入状态」，会导致从微信切到 Chrome 或关闭重开应用后自动掉回「键盘 英语」。",
                suggestion_en="Run `imedoc fix` to enable `ActiveByDefault=True` and `ShareInputState=All` in `~/.config/fcitx5/config` (use Left Shift in Rime for fast EN/ZH toggle).",
                suggestion_zh="运行 `imedoc fix` 自动开启 `ActiveByDefault=True` 与 `ShareInputState=All`（之后留在中州韵内轻按左 Shift 即可像 Windows 一样丝滑切中/英文）。",
                auto_fixable=True,
                fix_category="behavior",
            )
        )

    # IME017: GNOME input-sources still carries stale IBus sources while using Fcitx5
    stale_ibus_sources = [sid for stype, sid in snapshot.gnome_input_sources if stype == "ibus"]
    if snapshot.desktop == "gnome" and fw == "fcitx5" and stale_ibus_sources:
        joined = ", ".join(stale_ibus_sources)
        findings.append(
            Finding(
                code="IME017",
                severity="WARN",
                title_en=f"GNOME input sources still retain stale IBus engine(s): {joined}",
                title_zh=f"GNOME 系统输入源仍残留旧的 IBus 引擎（{joined}）",
                detail_en="Leaving IBus engines in `org.gnome.desktop.input-sources` while running Fcitx5 can show duplicate top-bar icons or hijack Super+Space.",
                detail_zh="切到 Fcitx5 后若 GNOME 设置中仍残留 IBus 输入源，容易导致顶栏双图标或与 Super+Space 快捷键冲突。",
                suggestion_en="Run `imedoc fix` to cleanly remove stale IBus entries from GNOME input-sources (keeping your XKB keyboard layouts).",
                suggestion_zh="运行 `imedoc fix` 自动从 GNOME 输入源中清理残留 IBus 项（保留原有英文键盘布局）。",
                auto_fixable=True,
                fix_category="gnome-sources",
            )
        )

    # IME018: GNOME + IBus + ibus-rime installed, but ('ibus', 'rime') not enabled in GNOME input sources
    if (
        snapshot.desktop == "gnome"
        and fw == "ibus"
        and snapshot.is_installed("ibus-rime")
        and snapshot.gnome_input_sources
        and ("ibus", "rime") not in snapshot.gnome_input_sources
    ):
        findings.append(
            Finding(
                code="IME018",
                severity="WARN",
                title_en="`ibus-rime` is installed, but not enabled in GNOME Input Sources",
                title_zh="已安装 `ibus-rime`，但尚未在 GNOME 输入源中启用",
                detail_en="GNOME will not let you switch to Rime until `('ibus', 'rime')` is added to `org.gnome.desktop.input-sources`.",
                detail_zh="未将 `('ibus', 'rime')` 加入 GNOME 输入源之前，按 Super+Space 无法切到 Rime。",
                suggestion_en="Run `imedoc fix` to automatically add `('ibus', 'rime')` via `gsettings`.",
                suggestion_zh="运行 `imedoc fix` 通过 `gsettings` 自动启用 Rime，免去手动点设置菜单。",
                auto_fixable=True,
                fix_category="gnome-sources",
            )
        )

    # IME019: Bottles / Wine container CJK IME passthrough
    if snapshot.bottles and fw in {"fcitx5", "ibus"}:
        im_tok = "fcitx" if fw == "fcitx5" else "ibus"
        expected_xmod = f"@im={im_tok}"
        bad_token_bottles = [
            b.name
            for b in snapshot.bottles
            if any("fcitx5" in v for k, v in b.env_vars.items() if k in {"XMODIFIERS", "GTK_IM_MODULE", "QT_IM_MODULE", "QT_IM_MODULES"})
        ]
        if bad_token_bottles:
            joined = ", ".join(bad_token_bottles)
            findings.append(
                Finding(
                    code="IME019",
                    severity="ERROR",
                    title_en=f"Bottles container(s) use invalid `fcitx5` env token: {joined}",
                    title_zh=f"Bottles 容器环境变量误填了 `fcitx5`：{joined}",
                    detail_en="Wine / Bottles XIM input requires `XMODIFIERS=@im=fcitx` (never `@im=fcitx5` or `GTK_IM_MODULE=fcitx5`).",
                    detail_zh="Wine / Bottles 通过 XIM 连接输入法，必须写成 `XMODIFIERS=@im=fcitx`（不能写 `fcitx5`）。",
                    suggestion_en="In Bottles -> Settings -> Environment Variables, change `fcitx5` to `fcitx` (`XMODIFIERS=@im=fcitx`).",
                    suggestion_zh="在 Bottles -> 设置 -> 环境变量中将 `fcitx5` 改为 `fcitx`（`XMODIFIERS=@im=fcitx`）。",
                )
            )
        else:
            has_flatpak_bottles_xmod = any(
                o.key == "XMODIFIERS"
                and expected_xmod in o.value
                and (
                    o.source.endswith("/flatpak/overrides/global")
                    or o.source.endswith("/flatpak/overrides/com.usebottles.bottles")
                )
                for o in snapshot.env_occurrences
            )
            missing_bottles = [
                b
                for b in snapshot.bottles
                if expected_xmod not in b.env_vars.get("XMODIFIERS", "")
                and not (b.is_flatpak and has_flatpak_bottles_xmod)
            ]
            if missing_bottles:
                joined = ", ".join(b.name for b in missing_bottles)
                any_flatpak = any(b.is_flatpak for b in missing_bottles)
                sug_en = (
                    f"Run `flatpak override --user --env=XMODIFIERS={expected_xmod} com.usebottles.bottles` (or set `XMODIFIERS={expected_xmod}` in each Bottle's Environment Variables)."
                    if any_flatpak
                    else f"Set `XMODIFIERS={expected_xmod}` in each Bottle's Settings -> Environment Variables."
                )
                sug_zh = (
                    f"运行 `flatpak override --user --env=XMODIFIERS={expected_xmod} com.usebottles.bottles`（或在对应 Bottle 的「设置 -> 环境变量」中添加 `XMODIFIERS={expected_xmod}`）。"
                    if any_flatpak
                    else f"在对应 Bottle 的「设置 -> 环境变量」中添加 `XMODIFIERS={expected_xmod}`。"
                )
                findings.append(
                    Finding(
                        code="IME019",
                        severity="WARN",
                        title_en=f"Bottles container(s) lack `XMODIFIERS={expected_xmod}` IME passthrough: {joined}",
                        title_zh=f"Bottles 容器未透传 `XMODIFIERS={expected_xmod}`：{joined}",
                        detail_en="Flatpak/Wine sandboxes often drop or ignore host IME variables, preventing Windows apps inside Bottles from invoking CJK input.",
                        detail_zh="Flatpak / Wine 沙箱常丢弃或屏蔽宿主机输入法变量，导致 Bottles 内运行的 Windows 软件无法打中文。",
                        suggestion_en=sug_en,
                        suggestion_zh=sug_zh,
                    )
                )

    # IME020: KDE Plasma Wayland requires KWin Virtual Keyboard (`~/.config/kwinrc` [Wayland] InputMethod)
    if (
        snapshot.desktop == "kde"
        and snapshot.session_type == "wayland"
        and fw == "fcitx5"
        and snapshot.kde_kwinrc_exists
        and "fcitx5" not in snapshot.kde_wayland_im.lower()
    ):
        findings.append(
            Finding(
                code="IME020",
                severity="WARN",
                title_en="KDE Plasma Wayland Virtual Keyboard is not set to Fcitx 5 in `~/.config/kwinrc`",
                title_zh="KDE Plasma Wayland 虚拟键盘未在 `~/.config/kwinrc` 中设为 Fcitx 5",
                detail_en=(
                    "On KDE Plasma 5/6 Wayland, KWin must launch Fcitx5 natively via Virtual Keyboard (`[Wayland] InputMethod[$e]=/usr/share/applications/fcitx5-wayland-launcher.desktop` or `org.fcitx.Fcitx5.desktop`). "
                    "Starting `fcitx5 -d` manually without Virtual Keyboard breaks native Wayland text-input and triggers Fcitx5 startup warnings."
                ),
                detail_zh=(
                    "在 KDE Plasma 5/6 Wayland 下，必须由 KWin 通过「虚拟键盘」原生拉起 Fcitx5（写入 `~/.config/kwinrc` 的 `[Wayland] InputMethod[$e]`）；"
                    "未选择时原生 Wayland 应用无法输入中文，且 Fcitx5 会反复弹出 Wayland 警告。"
                ),
                suggestion_en="Open System Settings -> Keyboard -> Virtual Keyboard -> select `Fcitx 5` and click Apply.",
                suggestion_zh="打开 系统设置 -> 键盘 -> 虚拟键盘 -> 勾选 `Fcitx 5` 并点击应用（无需手动放 autostart）。",
            )
        )

    # IME021: GLFW_IM_MODULE set to fcitx/fcitx5 (breaks Kitty/GLFW — must be `ibus` even under Fcitx5!)
    bad_glfw = [
        o
        for o in snapshot.env_occurrences
        if o.key == "GLFW_IM_MODULE" and o.value.strip().lower() in {"fcitx", "fcitx5"}
    ]
    bad_glfw_proc = snapshot.process_env.get("GLFW_IM_MODULE", "").strip().lower() in {"fcitx", "fcitx5"}
    if bad_glfw or bad_glfw_proc:
        locs = (
            ", ".join(f"{o.key}={o.value} ({o.source})" for o in bad_glfw)
            if bad_glfw
            else f"GLFW_IM_MODULE={snapshot.process_env['GLFW_IM_MODULE']} (process env)"
        )
        findings.append(
            Finding(
                code="IME021",
                severity="WARN",
                title_en="Invalid `GLFW_IM_MODULE=fcitx`/`fcitx5` (Kitty/GLFW only accepts `GLFW_IM_MODULE=ibus`, even with Fcitx5)",
                title_zh="检测到错误的 `GLFW_IM_MODULE=fcitx`/`fcitx5`（Kitty 等 GLFW 应用即使在 Fcitx5 下也必须写 `ibus`）",
                detail_en=(
                    f"Found: {locs}. GLFW/Kitty only implements the IBus DBus protocol (which Fcitx5 provides automatically), "
                    "so setting `GLFW_IM_MODULE=fcitx` silently disables CJK input inside Kitty."
                ),
                detail_zh=(
                    f"检测到：{locs}。Kitty 等 GLFW 应用只识别 IBus DBus 协议（Fcitx5 原生兼容该协议），"
                    "写成 `GLFW_IM_MODULE=fcitx` 或 `fcitx5` 会导致 Kitty 里完全打不出中文。"
                ),
                suggestion_en="Change it to `GLFW_IM_MODULE=ibus` (works for both Fcitx5 and IBus).",
                suggestion_zh="请改为 `GLFW_IM_MODULE=ibus`（同时兼容 Fcitx5 与 IBus）。",
            )
        )

    # IME022: KDE Plasma Wayland with Virtual Keyboard enabled + legacy global GTK_IM_MODULE/QT_IM_MODULE=fcitx
    if (
        snapshot.desktop == "kde"
        and snapshot.session_type == "wayland"
        and fw == "fcitx5"
        and "fcitx5" in snapshot.kde_wayland_im.lower()
    ):
        legacy_kde_im = [
            o
            for o in snapshot.env_occurrences
            if o.key in {"GTK_IM_MODULE", "QT_IM_MODULE"} and o.value.strip().lower() == "fcitx"
        ]
        legacy_proc_keys = [
            k
            for k in ("GTK_IM_MODULE", "QT_IM_MODULE")
            if snapshot.process_env.get(k, "").strip().lower() == "fcitx"
        ]
        if legacy_kde_im or legacy_proc_keys:
            locs = (
                ", ".join(f"{o.key}={o.value} ({o.source})" for o in legacy_kde_im)
                if legacy_kde_im
                else ", ".join(f"{k}=fcitx (process env)" for k in legacy_proc_keys)
            )
            findings.append(
                Finding(
                    code="IME022",
                    severity="INFO",
                    title_en="KDE Plasma Wayland has legacy global `GTK_IM_MODULE`/`QT_IM_MODULE=fcitx` alongside KWin Virtual Keyboard",
                    title_zh="KDE Plasma Wayland 已启用 KWin 虚拟键盘，但全局仍残留旧 `GTK_IM_MODULE`/`QT_IM_MODULE=fcitx`",
                    detail_en=(
                        f"Found: {locs}. On KDE Plasma 6 Wayland with Fcitx 5 Virtual Keyboard enabled, setting global "
                        "`GTK_IM_MODULE=fcitx` or `QT_IM_MODULE=fcitx` triggers Fcitx5's Wayland deprecation warning banner "
                        "and bypasses native Wayland `text-input-v3`."
                    ),
                    detail_zh=(
                        f"检测到：{locs}。在 KDE Plasma 6 Wayland 已勾选 Fcitx 5 虚拟键盘的情况下，全局设置 "
                        "`GTK_IM_MODULE=fcitx` 或 `QT_IM_MODULE=fcitx` 会触发 Fcitx5 弹窗警告并绕过原生 Wayland `text-input-v3`。"
                    ),
                    suggestion_en=(
                        "Remove global `GTK_IM_MODULE`/`QT_IM_MODULE` and keep `XMODIFIERS=@im=fcitx` (plus "
                        '`QT_IM_MODULES="wayland;fcitx;ibus"` for legacy Qt apps); patch stubborn apps per-`.desktop` via `imedoc fix`.'
                    ),
                    suggestion_zh=(
                        "建议移除全局 `GTK_IM_MODULE`/`QT_IM_MODULE`，仅保留 `XMODIFIERS=@im=fcitx`（及按需 `QT_IM_MODULES=\"wayland;fcitx;ibus\"`），"
                        "个别顽固应用交由 `imedoc fix` 按 `.desktop` 单独注入。"
                    ),
                )
            )

    # IME023: Rime `*.custom.yaml` classic YAML syntax pitfalls (leading TAB indentation or missing `patch:` root)
    rime_yaml_issues: list[str] = []
    for r_fw, markers in snapshot.rime_dirs.items():
        for m in markers:
            if m.startswith("yaml-tab-indent:"):
                rime_yaml_issues.append(f"{r_fw}/{m.split(':', 1)[1]} (TAB indentation)")
            elif m.startswith("yaml-missing-patch:"):
                rime_yaml_issues.append(f"{r_fw}/{m.split(':', 1)[1]} (missing top-level `patch:`)")
    if rime_yaml_issues:
        joined_issues = ", ".join(rime_yaml_issues[:4])
        findings.append(
            Finding(
                code="IME023",
                severity="ERROR",
                title_en=f"Broken Rime `*.custom.yaml` syntax detected: {joined_issues}",
                title_zh=f"检测到 Rime 自定义配置文件 `*.custom.yaml` 语法坑：{joined_issues}",
                detail_en=(
                    "YAML strictly forbids TAB characters (`\\t`) for indentation, and Rime `*.custom.yaml` files "
                    "must start with a top-level `patch:` key — otherwise Rime silently ignores your schema/candidate settings with no error dialog."
                ),
                detail_zh=(
                    "YAML 严禁使用 Tab（`\\t`）缩进，且 Rime 的 `*.custom.yaml` 必须以顶格 `patch:` 开头；"
                    "写错时 Rime 不会弹窗报错，而是静默忽略整份自定义配置。"
                ),
                suggestion_en="Replace all leading TABs with 2 spaces, ensure top-level `patch:` exists, then redeploy Rime (`fcitx5-remote -r` / IBus Deploy).",
                suggestion_zh="请将行首 Tab 全部替换为 2 个空格并补齐顶格 `patch:`，保存后重新部署 Rime（`fcitx5-remote -r`）。",
            )
        )

    # IME024: Invalid `SDL_IM_MODULE=fcitx5` token (SDL2/SDL3 only recognizes `fcitx` or `ibus`)
    bad_sdl = [
        o
        for o in snapshot.env_occurrences
        if o.key == "SDL_IM_MODULE" and o.value.strip().lower() == "fcitx5"
    ]
    bad_sdl_proc = snapshot.process_env.get("SDL_IM_MODULE", "").strip().lower() == "fcitx5"
    if bad_sdl or bad_sdl_proc:
        locs = (
            ", ".join(f"{o.key}={o.value} ({o.source})" for o in bad_sdl)
            if bad_sdl
            else "SDL_IM_MODULE=fcitx5 (process env)"
        )
        findings.append(
            Finding(
                code="IME024",
                severity="WARN",
                title_en="Invalid `SDL_IM_MODULE=fcitx5` (SDL2/SDL3 games & apps require `SDL_IM_MODULE=fcitx`, never `fcitx5`)",
                title_zh="检测到无效变量 `SDL_IM_MODULE=fcitx5`（SDL2/SDL3 应用与游戏只认 `fcitx`，填 `fcitx5` 会失效）",
                detail_en=f"Found: {locs}. Just like GTK/Qt, SDL expects `fcitx` as the module name even when running Fcitx 5.",
                detail_zh=f"检测到：{locs}。与 GTK/Qt 一样，即使安装的是 Fcitx 5，SDL 模块名也必须写 `fcitx`。",
                suggestion_en="Change `SDL_IM_MODULE=fcitx5` to `SDL_IM_MODULE=fcitx`.",
                suggestion_zh="请将 `SDL_IM_MODULE=fcitx5` 改为 `SDL_IM_MODULE=fcitx`。",
            )
        )

    # IME025: Fcitx5 `kimpanel` DBus addon disabled in ~/.config/fcitx5/config on GNOME
    if (
        snapshot.desktop == "gnome"
        and fw == "fcitx5"
        and "kimpanel" in {a.lower() for a in snapshot.fcitx5_disabled_addons}
    ):
        findings.append(
            Finding(
                code="IME025",
                severity="ERROR",
                title_en="Fcitx5 `kimpanel` addon is disabled in `~/.config/fcitx5/config` on GNOME",
                title_zh="Fcitx5 配置文件中禁用了 `kimpanel` 插件（会导致 GNOME 候选框位置错乱）",
                detail_en=(
                    "`kimpanel` is listed under `[Behavior/DisabledAddons]` in `~/.config/fcitx5/config`. "
                    "Even if GNOME's `kimpanel@kde.org` extension is enabled, disabling the Fcitx5 addon forces fallback to `classicui`, breaking cursor tracking on GNOME Wayland."
                ),
                detail_zh=(
                    "`~/.config/fcitx5/config` 的 `[Behavior/DisabledAddons]` 中禁用了 `kimpanel`。"
                    "即使 GNOME 侧已启用 `kimpanel@kde.org` 扩展，Fcitx5 也会被迫回退到 `classicui`，导致候选框无法跟随光标。"
                ),
                suggestion_en="Run `imedoc fix` to re-enable `kimpanel` in `~/.config/fcitx5/config` and reload Fcitx5 (`fcitx5-remote -r`).",
                suggestion_zh="运行 `imedoc fix` 自动从禁用列表移除 `kimpanel` 并重载 Fcitx5（`fcitx5-remote -r`）。",
                auto_fixable=True,
                fix_category="behavior",
            )
        )

    # IME026: Conflicting ~/.config/*-flags.conf forcing Wayland Ozone on GNOME Wayland + Fcitx5
    if (
        snapshot.desktop == "gnome"
        and snapshot.session_type == "wayland"
        and fw == "fcitx5"
        and snapshot.wayland_ozone_flags_files
    ):
        files_str = ", ".join(Path(p).name for p in snapshot.wayland_ozone_flags_files)
        findings.append(
            Finding(
                code="IME026",
                severity="WARN",
                title_en=f"Wayland Ozone flags in `~/.config/*-flags.conf` conflict with Fcitx5 on GNOME Wayland ({files_str})",
                title_zh=f"`~/.config/*-flags.conf` 强制启用了 Wayland Ozone，与 GNOME Wayland + Fcitx5 冲突（{files_str}）",
                detail_en=(
                    f"Detected `--ozone-platform=wayland`, `--ozone-platform-hint=auto`, or `--enable-wayland-ime` in: {', '.join(snapshot.wayland_ozone_flags_files)}. "
                    "Because GNOME Mutter does not expose `zwp_input_method_v2` to Fcitx5, forcing native Wayland mode in Chromium/Electron apps causes candidate boxes to drift to the corner or fail to follow the cursor."
                ),
                detail_zh=(
                    f"在 {', '.join(snapshot.wayland_ozone_flags_files)} 中检测到 `--ozone-platform=wayland` / `--ozone-platform-hint=auto` / `--enable-wayland-ime`。"
                    "由于 GNOME Mutter 未对 Fcitx5 开放 `zwp_input_method_v2`，强制 Chromium/Electron 走原生 Wayland 会导致候选框跑偏或无法跟随光标。"
                ),
                suggestion_en="Remove native Wayland Ozone flags from those `*-flags.conf` files (use XWayland via `imedoc fix`) or switch GNOME Wayland to `ibus-rime`.",
                suggestion_zh="请从上述 `*-flags.conf` 中移除强制 Wayland 参数（配合 `imedoc fix` 走 XWayland），或在 GNOME Wayland 下改用 `ibus-rime`。",
            )
        )

    # IME027: Fcitx5 classicui `PerScreenDPI=False` causes candidate box offset on HiDPI / fractional scaling
    if fw == "fcitx5" and snapshot.fcitx5_classicui_per_screen_dpi is False:
        findings.append(
            Finding(
                code="IME027",
                severity="WARN",
                title_en="Fcitx5 `classicui` has `PerScreenDPI=False` (causes candidate box drift on HiDPI / fractional scaling)",
                title_zh="Fcitx5 `classicui` 配置了 `PerScreenDPI=False`（高分屏/分数缩放下会导致候选框偏移）",
                detail_en=(
                    "`~/.config/fcitx5/conf/classicui.conf` explicitly sets `PerScreenDPI=False`. "
                    "On HiDPI or 125%/150% fractional-scaled displays, disabling per-screen DPI makes classicui miscalculate popup coordinates and font scaling."
                ),
                detail_zh=(
                    "`~/.config/fcitx5/conf/classicui.conf` 中显式设置了 `PerScreenDPI=False`。"
                    "在 125%/150%/200% 高分屏或双屏混用场景下，这会导致候选框坐标偏移与缩放错位。"
                ),
                suggestion_en="Run `imedoc fix` to set `PerScreenDPI=True` in `~/.config/fcitx5/conf/classicui.conf` and reload Fcitx5.",
                suggestion_zh="运行 `imedoc fix` 将 `~/.config/fcitx5/conf/classicui.conf` 中的 `PerScreenDPI` 修正为 `True` 并重载 Fcitx5。",
                auto_fixable=True,
                fix_category="behavior",
            )
        )

    # IME028: Rime *.custom.yaml edited more recently than build/*.yaml (or build/ missing — needs Redeploy)
    stale_rime_items: list[str] = []
    for rfw, markers in snapshot.rime_dirs.items():
        if fw in {"fcitx5", "ibus"} and rfw != fw:
            continue
        for mk in markers:
            if mk.startswith("rime-needs-deploy:"):
                stale_rime_items.append(f"{rfw}:{mk.split(':', 1)[1]}")
    if stale_rime_items:
        joined = ", ".join(stale_rime_items[:4])
        redeploy_cmd = "fcitx5-remote -r" if fw == "fcitx5" else "ibus restart"
        findings.append(
            Finding(
                code="IME028",
                severity="WARN",
                title_en=f"Rime user config modified without redeploy ({joined})",
                title_zh=f"Rime 自定义配置尚未重新部署生效（{joined}）",
                detail_en=(
                    "One or more Rime `*.custom.yaml` files are newer than compiled `build/*.yaml` outputs "
                    "(or `build/` has not been generated yet). Edits to schema, page size, or Double Pinyin will stay inactive until Rime redeploys."
                ),
                detail_zh=(
                    "检测到 Rime 的 `*.custom.yaml` 修改时间晚于 `build/*.yaml` 编译产物（或尚未生成 `build/` 目录）。"
                    "未重新部署前，双拼方案、候选词数量或词库配置不会生效。"
                ),
                suggestion_en=f"Trigger Rime Deploy from the tray menu (or reload via `{redeploy_cmd}`).",
                suggestion_zh=f"请在状态栏右键 Rime 图标点击「重新部署 / Deploy」（或执行 `{redeploy_cmd}` 重载）。",
            )
        )

    # IME029: Niri Wayland compositor missing `spawn-at-startup "fcitx5"` in ~/.config/niri/config.kdl
    if (
        snapshot.desktop == "niri"
        and fw == "fcitx5"
        and snapshot.niri_conf_exists
        and not snapshot.niri_has_fcitx5_spawn
    ):
        findings.append(
            Finding(
                code="IME029",
                severity="WARN",
                title_en="Niri `config.kdl` does not start `fcitx5` via `spawn-at-startup`",
                title_zh="Niri `config.kdl` 缺少 `spawn-at-startup \"fcitx5\"` 自启动项",
                detail_en=(
                    "Niri does not automatically run `~/.config/autostart/*.desktop` entries. "
                    "Without `spawn-at-startup \"fcitx5\" \"-d\"` in `~/.config/niri/config.kdl`, Fcitx5 may not start on login."
                ),
                detail_zh=(
                    "Niri Wayland 合成器默认不执行 `~/.config/autostart/*.desktop`。"
                    "若未在 `~/.config/niri/config.kdl` 中添加 `spawn-at-startup \"fcitx5\" \"-d\"`，登录后输入法常无法自动启动。"
                ),
                suggestion_en='Add `spawn-at-startup "fcitx5" "-d"` to `~/.config/niri/config.kdl` and reload Niri.',
                suggestion_zh='在 `~/.config/niri/config.kdl` 中添加 `spawn-at-startup "fcitx5" "-d"` 并重新登录。',
            )
        )

    # IME030: Stale ~/.xinputrc (im-config) pinning a different framework from active IME
    if snapshot.xinputrc_im and fw in {"fcitx5", "ibus"}:
        x_im = snapshot.xinputrc_im
        mismatch = (fw == "fcitx5" and x_im in {"ibus", "fcitx"}) or (
            fw == "ibus" and x_im in {"fcitx5", "fcitx"}
        )
        if mismatch:
            findings.append(
                Finding(
                    code="IME030",
                    severity="WARN",
                    title_en=f"Stale `~/.xinputrc` pins `run_im {x_im}` while active stack is `{fw}`",
                    title_zh=f"残留的 `~/.xinputrc` 仍锁定 `run_im {x_im}`，与当前 `{fw}` 冲突",
                    detail_en=(
                        f"`~/.xinputrc` (written by `im-config`) runs `{x_im}` at session login, which can silently "
                        f"override environment variables or launch the wrong IME daemon alongside `{fw}`."
                    ),
                    detail_zh=(
                        f"`~/.xinputrc`（由 `im-config` 生成）仍在登录时拉起 `{x_im}`，"
                        f"容易覆盖环境变量或在后台同时拉起旧输入法守护进程导致 `{fw}` 异常。"
                    ),
                    suggestion_en=f"Run `im-config -n {fw}` (or remove stale `~/.xinputrc`) and re-login.",
                    suggestion_zh=f"请执行 `im-config -n {fw}`（或删除残留 `~/.xinputrc`）后重新登录。",
                )
            )

    # IME031: Kitty (X11 missing GLFW_IM_MODULE=ibus) or WezTerm (`use_ime = false`) CJK IME trap
    glfw_val = snapshot.process_env.get("GLFW_IM_MODULE", "").strip().lower()
    if not glfw_val:
        for occ in snapshot.env_occurrences:
            if occ.key == "GLFW_IM_MODULE":
                glfw_val = occ.value.strip().lower()
    kitty_missing_glfw = (
        snapshot.kitty_installed
        and snapshot.session_type == "x11"
        and fw in {"fcitx5", "ibus"}
        and glfw_val != "ibus"
    )
    if snapshot.wezterm_ime_disabled or kitty_missing_glfw:
        reasons_en: list[str] = []
        reasons_zh: list[str] = []
        if snapshot.wezterm_ime_disabled:
            reasons_en.append("WezTerm config explicitly sets `use_ime = false` (blocks CJK IME completely)")
            reasons_zh.append("WezTerm 配置中显式写了 `use_ime = false`（会彻底禁用中文输入法）")
        if kitty_missing_glfw:
            reasons_en.append(
                f"Kitty on X11 requires `GLFW_IM_MODULE=ibus` even when using `{fw}` (current: `{glfw_val or 'unset'}`)"
            )
            reasons_zh.append(
                f"Kitty 在 X11 下即使使用 `{fw}` 也必须设置 `GLFW_IM_MODULE=ibus`（当前为 `{glfw_val or '未设置'}`）"
            )
        findings.append(
            Finding(
                code="IME031",
                severity="WARN",
                title_en="Terminal CJK IME configuration issue detected (Kitty / WezTerm)",
                title_zh="检测到终端中文输入法配置阻断（Kitty / WezTerm）",
                detail_en="; ".join(reasons_en) + ".",
                detail_zh="；".join(reasons_zh) + "。",
                suggestion_en="Set `use_ime = true` in `wezterm.lua`, and export `GLFW_IM_MODULE=ibus` in `~/.config/environment.d/` for Kitty on X11.",
                suggestion_zh="请将 `wezterm.lua` 改为 `use_ime = true`，并在 X11 下为 Kitty 在 `~/.config/environment.d/` 中配置 `GLFW_IM_MODULE=ibus`。",
            )
        )

    # IME032: Heavy rime-ice long-tail dictionaries (cn_dicts/tencent, cn_dicts/others) causing slow deploy/RAM bloat
    heavy_rime_hits: list[tuple[str, str]] = []
    for rfw, rmarkers in snapshot.rime_dirs.items():
        for mk in rmarkers:
            if mk.startswith("rime-ice-heavy-dicts:"):
                heavy_rime_hits.append((rfw, mk.split(":", 1)[1]))
    if heavy_rime_hits:
        hit_desc = ", ".join(f"{rfw} ({tbls})" for rfw, tbls in heavy_rime_hits)
        findings.append(
            Finding(
                code="IME032",
                severity="INFO",
                title_en=f"Rime-Ice enables heavy long-tail dictionaries ({hit_desc})",
                title_zh=f"雾凇拼音启用了大体积长尾词库（{hit_desc}），可能拖慢部署并增加内存占用",
                detail_en=(
                    "`rime_ice.dict.yaml` imports `cn_dicts/tencent` and/or `cn_dicts/others` by default. "
                    "If deployment feels slow or candidates feel noisy/bloated, slimming out these long-tail tables keeps core `8105` + `base` + `ext` vocabulary lightweight."
                ),
                detail_zh=(
                    "`rime_ice.dict.yaml` 默认启用了体积较大的 `cn_dicts/tencent` 或 `cn_dicts/others` 长尾词库。"
                    "如果觉得部署慢、占内存或生僻候选词臃肿，可一键注释这两张表，仅保留核心 `8105` + `base` + `ext` 常用词库。"
                ),
                suggestion_en="Preview lossless slimming with `imedoc tune --slim-rime-ice --dry-run` (apply without `--dry-run`, reversible via `imedoc restore latest`), then redeploy Rime.",
                suggestion_zh="可运行 `imedoc tune --slim-rime-ice --dry-run` 预览无损精简（去掉 `--dry-run` 应用，随时 `imedoc restore latest` 回滚），改完后重新部署 Rime 即可。",
                auto_fixable=True,
                fix_category="rime",
            )
        )

    # IME033: Ghostty & Zed Wayland/X11 IME configuration checks (read-only)
    ime033_en: list[str] = []
    ime033_zh: list[str] = []
    ghostty_detected = snapshot.ghostty_config_exists or any(a.app_id == "ghostty" for a in snapshot.installed_apps)

    if snapshot.ghostty_gtk_im_module:
        gval = snapshot.ghostty_gtk_im_module
        if "fcitx5" in gval.lower():
            ime033_en.append(
                f"`~/.config/ghostty/config` contains unsupported key `gtk-im-module = {gval}` "
                "(Ghostty rejects `gtk-im-module` as an unknown field; GTK 4 reads it from `~/.config/gtk-4.0/settings.ini` and only recognizes `fcitx`, never `fcitx5`)"
            )
            ime033_zh.append(
                f"`~/.config/ghostty/config` 中写入了无效配置项 `gtk-im-module = {gval}`"
                "（Ghostty 不支持 `gtk-im-module` 字段；GTK 4 应写在 `~/.config/gtk-4.0/settings.ini` 中且只能写 `fcitx`，不能写 `fcitx5`）"
            )
        else:
            ime033_en.append(
                f"`~/.config/ghostty/config` contains unsupported key `gtk-im-module = {gval}` "
                "(Ghostty rejects `gtk-im-module` as an unknown field; GTK 4 reads it from `~/.config/gtk-4.0/settings.ini` under `[Settings]`)"
            )
            ime033_zh.append(
                f"`~/.config/ghostty/config` 中写入了无效配置项 `gtk-im-module = {gval}`"
                "（Ghostty 不支持 `gtk-im-module` 字段；GTK 4 应配置在 `~/.config/gtk-4.0/settings.ini` 的 `[Settings]` 段）"
            )

    if snapshot.ghostty_env_vars:
        g_en, g_zh = _im_env_map_issues(
            snapshot.ghostty_env_vars,
            "Ghostty `~/.config/ghostty/config` `env`",
            "Ghostty `~/.config/ghostty/config` 的 `env`",
            fw,
            snapshot.session_type,
            snapshot.desktop,
        )
        ime033_en.extend(g_en)
        ime033_zh.extend(g_zh)

    if ghostty_detected and snapshot.gtk4_im_module:
        gm = snapshot.gtk4_im_module.strip()
        gml = gm.lower()
        if "fcitx5" in gml:
            ime033_en.append(
                f"`~/.config/gtk-4.0/settings.ini` sets invalid `gtk-im-module={gm}` for GTK 4/Ghostty (must use `fcitx`, never `fcitx5`)"
            )
            ime033_zh.append(
                f"`~/.config/gtk-4.0/settings.ini` 为 GTK 4/Ghostty 设置了无效值 `gtk-im-module={gm}`（必须写 `fcitx`，不能写 `fcitx5`）"
            )
        elif fw in {"fcitx5", "ibus"} and gml in {"none", "simple", "gtk-im-context-simple"}:
            ime033_en.append(
                f"`~/.config/gtk-4.0/settings.ini` sets `gtk-im-module={gm}`, disabling CJK IME in GTK 4 apps including Ghostty"
            )
            ime033_zh.append(
                f"`~/.config/gtk-4.0/settings.ini` 设置了 `gtk-im-module={gm}`，会在 Ghostty 等 GTK 4 应用中禁用中文输入法"
            )
        elif fw in {"fcitx5", "ibus"} and ((fw == "fcitx5" and gml == "ibus") or (fw == "ibus" and gml == "fcitx")):
            ime033_en.append(
                f"`~/.config/gtk-4.0/settings.ini` sets `gtk-im-module={gm}`, conflicting with active IME `{fw}` for Ghostty"
            )
            ime033_zh.append(
                f"`~/.config/gtk-4.0/settings.ini` 设置了 `gtk-im-module={gm}`，与当前输入法 `{fw}` 冲突（影响 Ghostty）"
            )
        elif snapshot.session_type == "wayland" and fw == "fcitx5" and snapshot.desktop != "gnome" and gml == "fcitx":
            ime033_en.append(
                f"`~/.config/gtk-4.0/settings.ini` forces `gtk-im-module=fcitx` on native Wayland ({snapshot.desktop}), "
                "bypassing `text-input-v3` and risking toggle/candidate glitches in Ghostty"
            )
            ime033_zh.append(
                f"`~/.config/gtk-4.0/settings.ini` 在原生 Wayland（{snapshot.desktop}）下强制设置了 `gtk-im-module=fcitx`，"
                "会绕过 `text-input-v3` 并可能导致 Ghostty 切换失灵或候选框偏移"
            )

    if snapshot.zed_terminal_env:
        z_en, z_zh = _im_env_map_issues(
            snapshot.zed_terminal_env,
            "Zed `~/.config/zed/settings.json` `terminal.env`",
            "Zed `~/.config/zed/settings.json` 的 `terminal.env`",
            fw,
            snapshot.session_type,
            snapshot.desktop,
        )
        ime033_en.extend(z_en)
        ime033_zh.extend(z_zh)

    if ime033_en:
        findings.append(
            Finding(
                code="IME033",
                severity="WARN",
                title_en="Ghostty / Zed CJK IME configuration issue detected",
                title_zh="检测到 Ghostty / Zed 中文输入法配置问题",
                detail_en="; ".join(ime033_en) + ".",
                detail_zh="；".join(ime033_zh) + "。",
                suggestion_en=(
                    "Remove `gtk-im-module` from `~/.config/ghostty/config` (`env =` only affects child shells, not Ghostty's GTK 4 UI), "
                    "keep GTK 4 `settings.ini` aligned with your Wayland/X11 session (leave `gtk-im-module` unset on non-GNOME Wayland), "
                    "and fix conflicting IM entries in Zed's `~/.config/zed/settings.json` `terminal.env`."
                ),
                suggestion_zh=(
                    "请移除 `~/.config/ghostty/config` 中的 `gtk-im-module`（且 `env =` 仅作用于终端子进程，不影响 Ghostty 自身 GTK 4 界面），"
                    "保持 `~/.config/gtk-4.0/settings.ini` 与当前 Wayland/X11 会话一致（非 GNOME Wayland 下建议不强制设置 `gtk-im-module`），"
                    "并修正 Zed `~/.config/zed/settings.json` 中 `terminal.env` 的冲突输入法变量。"
                ),
            )
        )

    # IME034: Fcitx5 Control+space trigger key clashes with IDE code-completion shortcut
    if snapshot.active_framework == "fcitx5" and any(
        k.lower() == "control+space" for k in snapshot.fcitx5_trigger_keys
    ):
        ide_apps = [
            a.display_name
            for a in snapshot.installed_apps
            if a.category in ("jetbrains", "ide", "editor")
            or any(tok in a.app_id.lower() for tok in ("code", "cursor", "windsurf", "jetbrains", "idea", "pycharm", "kiro", "trae", "zed"))
        ]
        if ide_apps:
            ide_preview = ", ".join(ide_apps[:3])
            findings.append(
                Finding(
                    code="IME034",
                    severity="INFO",
                    title_en=f"Fcitx5 `Control+space` hotkey clashes with IDE autocomplete ({ide_preview})",
                    title_zh=f"Fcitx5 的 `Control+space` 切换快捷键与 IDE 代码补全冲突（检测到 {ide_preview}）",
                    detail_en=(
                        "`~/.config/fcitx5/config` binds `Control+space` under `[Hotkey/TriggerKeys]`. "
                        "In VS Code, Cursor, and JetBrains IDEs, `Ctrl+Space` is the default IntelliSense/completion trigger, "
                        "so Fcitx5 intercepts it before the editor sees it."
                    ),
                    detail_zh=(
                        "`~/.config/fcitx5/config` 的 `[Hotkey/TriggerKeys]` 当前绑定了 `Control+space`。"
                        "在 VS Code / Cursor / JetBrains 等编辑器里 `Ctrl+Space` 默认用于触发代码补全，会被 Fcitx5 抢先拦截导致补全弹窗按不出来。"
                    ),
                    suggestion_en="Rebind Fcitx5 to `Super+space` safely with `imedoc tune --hotkey super+space` (preview via `--dry-run`, reversible via `imedoc restore latest`).",
                    suggestion_zh="可运行 `imedoc tune --hotkey super+space` 无损改绑为 `Super+space`（支持 `--dry-run` 预览与 `imedoc restore latest` 一键回滚），把 `Ctrl+Space` 还给 IDE。",
                    auto_fixable=True,
                    fix_category="tune",
                )
            )

    # IME035: Strict Snap sandbox apps under Fcitx5 missing portal-capable Fcitx5 GTK/Qt module
    if fw == "fcitx5" and snapshot.snap_desktop_apps:
        gtk_im_forces_fcitx = any(
            occ.key == "GTK_IM_MODULE" and "fcitx" in occ.value.lower() for occ in snapshot.env_occurrences
        ) or ("fcitx" in snapshot.process_env.get("GTK_IM_MODULE", "").lower())
        snap_at_risk = (
            gtk_im_forces_fcitx
            or snapshot.session_type == "x11"
            or (snapshot.desktop == "gnome" and snapshot.session_type == "wayland")
        )
        if snap_at_risk:
            user_apps_dir = snapshot.home_dir / ".local/share/applications"
            unpatched_snaps: list[str] = []
            for sf in snapshot.snap_desktop_apps:
                up = user_apps_dir / sf
                if up.is_file():
                    try:
                        utxt = up.read_text(encoding="utf-8", errors="ignore")
                    except OSError:
                        utxt = ""
                    if "IBUS_USE_PORTAL=1" in utxt and "GTK_IM_MODULE=ibus" in utxt:
                        continue
                unpatched_snaps.append(sf)

            if unpatched_snaps:
                snap_preview = ", ".join(unpatched_snaps[:5])
                more = f" (+{len(unpatched_snaps) - 5})" if len(unpatched_snaps) > 5 else ""
                findings.append(
                    Finding(
                        code="IME035",
                        severity="WARN",
                        title_en=f"Strict Snap sandbox app(s) under Fcitx5 need IBus portal bridge ({snap_preview}{more})",
                        title_zh=f"严格 Snap 沙箱应用在 Fcitx5 下需要 IBus 门户桥接修复（{snap_preview}{more}）",
                        detail_en=(
                            f"Found {len(unpatched_snaps)} unpatched strict Snap app(s) ({snap_preview}{more}). "
                            "Ubuntu's Snap runtimes do not bundle Fcitx5's `im-fcitx5.so` "
                            "(only legacy Fcitx 4 `im-fcitx.so` without portal support, and no GTK 4 Fcitx module), while Snap AppArmor permits "
                            "`org.freedesktop.portal.IBus` (`GTK_IM_MODULE=ibus` + `IBUS_USE_PORTAL=1`) handled natively by Fcitx5's `libibusfrontend.so`."
                        ),
                        detail_zh=(
                            f"检测到 {len(unpatched_snaps)} 个未适配的严格 Snap 沙箱应用（{snap_preview}{more}）。"
                            "Ubuntu 的 Snap 运行时未打包 Fcitx5 的 `im-fcitx5.so`（仅含旧版 Fcitx 4 插件且无 GTK 4 模块），"
                            "但 Snap AppArmor 原生放行 `org.freedesktop.portal.IBus`，可通过 `GTK_IM_MODULE=ibus` + `IBUS_USE_PORTAL=1` 桥接到 Fcitx5 内置的 `libibusfrontend.so`。"
                        ),
                        suggestion_en=(
                            "Run `imedoc fix` (or click Fix in `imedoc ui`) to auto-patch all strict Snap launchers with "
                            "`GTK_IM_MODULE=ibus IBUS_USE_PORTAL=1` via Fcitx5's built-in IBus portal (fully reversible)."
                        ),
                        suggestion_zh=(
                            "运行 `imedoc fix`（或点击界面「立即修复」）即可自动为这些严格 Snap 应用写入 "
                            "`GTK_IM_MODULE=ibus IBUS_USE_PORTAL=1` 走 Fcitx5 内置 IBus 门户桥接（支持一键撤销）。"
                        ),
                        auto_fixable=True,
                        fix_category="apps",
                    )
                )

    # IME036: librime < 1.16.0 breaks rime-ice Left/Right char cursor movement (no_loop unsupported + default:/navigator ignored)
    if fw in {"fcitx5", "ibus"}:
        from .setup_flow import rime_user_dir
        from .tuner import rime_needs_char_cursor_fix

        rdir = rime_user_dir(fw, snapshot.home_dir)
        needs_nav, nav_schema, rime_ver = rime_needs_char_cursor_fix(rdir)
        if needs_nav:
            ver_label = f"librime {rime_ver}" if rime_ver else "librime < 1.16"
            findings.append(
                Finding(
                    code="IME036",
                    severity="WARN",
                    title_en=f"Rime Left/Right keys jump whole syllables instead of characters on {ver_label} ({nav_schema})",
                    title_zh=f"打拼音时按左右方向键无法逐字移动光标修改中间字母（{ver_label} · {nav_schema}）",
                    detail_en=(
                        f"Upstream rime-ice binds Left/Right to `left_by_char_no_loop`/`right_by_char_no_loop` in `default.yaml`, "
                        f"which requires `librime >= 1.16.0`. On {ver_label}, schemas ignore `default:/navigator` and jump whole syllables, "
                        f"making it impossible to move 1 letter at a time inside a typo like `weishenm`."
                    ),
                    detail_zh=(
                        f"上游雾凇拼音在 `default.yaml` 中使用了 `librime >= 1.16.0` 才支持的 `left_by_char_no_loop`，"
                        f"而本机 {ver_label} 既不支持 `no_loop` 也不会把 `default:/navigator` 自动继承到方案中，导致打 `weishenm` 时按左右键只能整音节乱跳、删不掉中间字母。"
                    ),
                    suggestion_en=f"Run `imedoc fix` to write `navigator/bindings/Left: left_by_char` into `{nav_schema}.custom.yaml` and redeploy Rime (reversible, never dirties upstream Git).",
                    suggestion_zh=f"运行 `imedoc fix`（或点界面「立即修复」）即可在用户态 `{nav_schema}.custom.yaml` 中启用逐字光标移动并自动重新部署 Rime（零 Git 冲突，可随时撤销）。",
                    auto_fixable=True,
                    fix_category="rime",
                )
            )

    # IME037: Fcitx5-Rime default inline client preedit hides the edit cursor caret in Chrome/Electron/IDE/terminals
    if fw == "fcitx5":
        from .setup_flow import rime_user_dir

        rdir = rime_user_dir("fcitx5", snapshot.home_dir)
        has_rime_active = rdir.is_dir() and (rdir / "default.yaml").is_file()
        rime_conf = snapshot.home_dir / ".config/fcitx5/conf/rime.conf"
        has_explicit_preedit = False
        if rime_conf.is_file():
            try:
                has_explicit_preedit = "PreeditMode=" in rime_conf.read_text(encoding="utf-8", errors="replace")
            except OSError:
                pass
        if has_rime_active and not has_explicit_preedit:
            findings.append(
                Finding(
                    code="IME037",
                    severity="INFO",
                    title_en="Fcitx5-Rime uses inline client preedit by default (hides pinyin cursor caret in Electron/Chrome/IDEs)",
                    title_zh="Fcitx5-Rime 默认将拼音内嵌在应用里，易导致编辑光标不可见或输入框闪烁",
                    detail_en=(
                        "`~/.config/fcitx5/conf/rime.conf` has no explicit `PreeditMode`. By default Fcitx5-Rime embeds pinyin inside the target app, "
                        "where Chrome, Electron, VS Code, and terminals often do not draw the cursor caret while pressing Left/Right."
                    ),
                    detail_zh=(
                        "当前未配置 `~/.config/fcitx5/conf/rime.conf`，Fcitx5-Rime 默认把拼音嵌在应用输入框内；"
                        "在浏览器、VS Code、终端等应用里往往看不到拼音编辑光标 `|`，按左右键修改字母很不直观。切为候选框顶部显示（`PreeditMode=Do not show`）可像搜狗/微信输入法一样清晰看到光标位置。"
                    ),
                    suggestion_en="Run `imedoc fix` (or set Inline Preedit to Off in `imedoc ui`) to show pinyin & a crisp cursor inside the Fcitx5 candidate popup.",
                    suggestion_zh="运行 `imedoc fix`（或点界面「立即修复」）即可将拼音与编辑光标清晰显示在候选框上方（随时可在「外观与习惯」切回或撤销）。",
                    auto_fixable=True,
                    fix_category="behavior",
                )
            )

    # IME038: Rime default.custom.yaml / default.yaml references missing or nested schema files (underlined letters, no Chinese)
    nested_schemas: list[tuple[str, str, str]] = []
    missing_schemas: list[tuple[str, str]] = []
    for rfw, markers in snapshot.rime_dirs.items():
        if fw in {"fcitx5", "ibus"} and rfw != fw:
            continue
        for mk in markers:
            if mk.startswith("rime-nested-schema:"):
                parts = mk.split(":", 2)
                if len(parts) == 3:
                    nested_schemas.append((rfw, parts[1], parts[2]))
            elif mk.startswith("rime-missing-schema:"):
                missing_schemas.append((rfw, mk.split(":", 1)[1]))
    if nested_schemas:
        rfw0, sid0, sub0 = nested_schemas[0]
        rbase = "~/.local/share/fcitx5/rime" if rfw0 == "fcitx5" else "~/.config/ibus/rime"
        redeploy_cmd = "fcitx5-remote -r" if rfw0 == "fcitx5" else "ibus restart"
        findings.append(
            Finding(
                code="IME038",
                severity="ERROR",
                title_en=f"Rime dictionary extracted into a nested subfolder (`{sub0}/{sid0}.schema.yaml`) — Rime ignores subfolders",
                title_zh=f"Rime 词库多套了一层子目录（`{sub0}/{sid0}.schema.yaml`），会导致打字只出英文下划线不出汉字",
                detail_en=(
                    f"`default.custom.yaml` enables `{sid0}`, but `{sid0}.schema.yaml` sits inside `{rbase}/{sub0}/` "
                    "instead of the Rime root directory. librime does not scan subdirectories recursively, so typing falls back to raw underlined letters."
                ),
                detail_zh=(
                    f"配置启用了 `{sid0}`，但 `{sid0}.schema.yaml` 被放在了子目录 `{rbase}/{sub0}/` 里而不是 Rime 根目录。"
                    "Rime 引擎不会递归扫描子目录，因此打拼音时只会出现英文字母下划线、弹不出汉字候选框。"
                ),
                suggestion_en=f"Move files from `{rbase}/{sub0}/` up into `{rbase}/` (or re-run `imedoc setup --apply`) and redeploy (`{redeploy_cmd}`).",
                suggestion_zh=f"把 `{rbase}/{sub0}/` 里的全部文件移回 `{rbase}/` 根目录（或直接运行 `imedoc setup --apply`），再重新部署（`{redeploy_cmd}`）。",
            )
        )
    elif missing_schemas:
        rfw0 = missing_schemas[0][0]
        miss_names = ", ".join(sid for _, sid in missing_schemas[:4])
        rbase = "~/.local/share/fcitx5/rime" if rfw0 == "fcitx5" else "~/.config/ibus/rime"
        findings.append(
            Finding(
                code="IME038",
                severity="ERROR",
                title_en=f"Rime config enables missing schema(s) ({miss_names}) — causes underlined letters with no Chinese candidates",
                title_zh=f"Rime 配置引用了不存在的输入方案（{miss_names}），会导致打字只出下划线不出汉字",
                detail_en=(
                    f"`default.custom.yaml` / `default.yaml` lists schema(s) `{miss_names}`, but no matching `*.schema.yaml` "
                    f"exists in `{rbase}` or `/usr/share/rime-data`. Incomplete downloads or typos in `schema_list` leave Rime unable to output Chinese."
                ),
                detail_zh=(
                    f"`default.custom.yaml` / `default.yaml` 声明了方案 `{miss_names}`，但 `{rbase}` 与系统目录 `/usr/share/rime-data` "
                    "里都找不到对应的 `*.schema.yaml` 文件（常见于词库克隆/解压中断或方案名拼写错误），导致打字只出字母不出汉字。"
                ),
                suggestion_en="Run `imedoc setup --apply` to cleanly install rime-ice / Wanxiang schemas, or fix the schema name in `default.custom.yaml`.",
                suggestion_zh="运行 `imedoc setup --apply`（或在图形界面「安装与迁移」页）一键补齐雾凇/万象词库，或检查 `default.custom.yaml` 中的方案名称。",
            )
        )

    if not findings:
        findings.append(
            Finding(
                code="IME000",
                severity="OK",
                title_en="IME stack looks healthy",
                title_zh="当前输入法栈状态健康",
                detail_en="No framework conflicts, missing dependencies, or app compatibility gaps detected.",
                detail_zh="未检测到框架冲突、依赖缺失或应用兼容缺口。",
            )
        )

    return findings
def render_doctor_sarif(
    findings: list[Finding],
    lang: str = "en",
    *,
    home_dir: Path | None = None,
) -> str:
    """Render diagnostic findings as SARIF 2.1.0 JSON."""
    homes: list[str] = []
    for candidate in (home_dir, Path.home()):
        if candidate is not None:
            s = str(candidate)
            if s and s not in homes:
                homes.append(s)

    severity_levels = {
        "ERROR": "error",
        "WARN": "warning",
        "INFO": "note",
        "OK": "none",
    }

    def redact(value: str) -> str:
        out = value
        for h in homes:
            out = out.replace(h, "~")
        return out

    rules = []
    results = []

    for finding in findings:
        title = finding.title_zh if lang == "zh" else finding.title_en
        detail = finding.detail_zh if lang == "zh" else finding.detail_en
        suggestion = finding.suggestion_zh if lang == "zh" else finding.suggestion_en

        rules.append({
            "id": finding.code,
            "shortDescription": {"text": redact(title)},
        })

        message = redact(f"{title}: {detail}" if detail else title)

        result = {
            "ruleId": finding.code,
            "level": severity_levels.get(finding.severity, "warning"),
            "message": {"text": message},
            "properties": {
                "title": redact(title),
                "detail": redact(detail),
                "fix_hint": redact(suggestion),
            },
        }
        results.append(result)

    # Avoid duplicate rule definitions.
    unique_rules = list({rule["id"]: rule for rule in rules}.values())

    payload = {
        "$schema": "https://json.schemastore.org/sarif-2.1.0.json",
        "version": "2.1.0",
        "runs": [
            {
                "tool": {
                    "driver": {
                        "name": "imedoc",
                        "version": __version__,
                        "informationUri": "https://github.com/haonan-ai/imedoc",
                        "rules": unique_rules,
                    }
                },
                "results": results,
            }
        ],
    }

    return json.dumps(payload, indent=2, ensure_ascii=False)

def render_doctor_report(
    snapshot: SystemSnapshot,
    findings: list[Finding],
    lang: str = "en",
    as_json: bool = False,
) -> str:
    rec_id, rec_en, rec_zh = recommend_preset(snapshot)
    counts = {
        "errors": sum(1 for f in findings if f.severity == "ERROR"),
        "warnings": sum(1 for f in findings if f.severity == "WARN"),
        "infos": sum(1 for f in findings if f.severity == "INFO"),
        "oks": sum(1 for f in findings if f.severity == "OK"),
        "fixable": sum(1 for f in findings if f.auto_fixable),
    }

    if as_json:
        payload: dict[str, Any] = {
            "system": snapshot.to_dict(),
            "recommendation": {
                "preset": rec_id,
                "reason": rec_zh if lang == "zh" else rec_en,
            },
            "summary": counts,
            "findings": [f.to_dict(lang) for f in findings],
        }
        return json.dumps(payload, indent=2, ensure_ascii=False)

    lines: list[str] = []
    lines.append("=" * 68)
    lines.append(f"  {t('banner_doctor', lang)}")
    lines.append("=" * 68)
    lines.append(f"\n[{t('system_summary', lang)}]")
    lines.append(f"  OS         : {snapshot.os_name} ({snapshot.arch})")
    lines.append(f"  Desktop    : {snapshot.desktop} (raw: {snapshot.raw_desktop or 'n/a'})")
    lines.append(f"  Session    : {snapshot.session_type}")
    lines.append(f"  Framework  : {snapshot.active_framework} (im-config: {snapshot.im_config_active or 'n/a'})")
    lines.append(f"  Daemons    : {', '.join(sorted(snapshot.running_daemons)) or 'none detected'}")
    lines.append(f"  Apps found : {len(snapshot.installed_apps)} tracked CJK-sensitive desktop entries")
    lines.append(
        "  "
        + t(
            "recommended_preset",
            lang,
            preset=rec_id,
            reason=rec_zh if lang == "zh" else rec_en,
        )
    )

    lines.append(f"\n[{t('findings_header', lang)}]")
    for f in findings:
        title = f.title_zh if lang == "zh" else f.title_en
        detail = f.detail_zh if lang == "zh" else f.detail_en
        sug = f.suggestion_zh if lang == "zh" else f.suggestion_en
        tag = f"[{f.severity:<5}] {f.code}"
        fix_badge = " (auto-fixable)" if f.auto_fixable else ""
        lines.append(f"  {tag} {title}{fix_badge}")
        lines.append(f"          {detail}")
        if sug:
            prefix = "建议" if lang == "zh" else "Fix "
            lines.append(f"          -> {prefix}: {sug}")

    lines.append("\n" + "-" * 68)
    lines.append(t("summary_counts", lang, **counts))
    if counts["fixable"] > 0:
        lines.append(t("next_run_fix", lang))
    elif counts["errors"] == 0 and counts["warnings"] == 0:
        lines.append(t("all_healthy", lang))
    return "\n".join(lines)


def render_doctor_markdown(
    snapshot: SystemSnapshot,
    findings: list[Finding],
    *,
    lang: str = "en",
) -> str:
    """Render a clean GitHub Issue / forum-ready Markdown diagnostic table."""
    rec_id, _, _ = recommend_preset(snapshot)
    header = "## imedoc Linux 输入法体检报告" if lang == "zh" else "## imedoc Linux CJK IME Health Report"
    lines = [
        header,
        "",
        f"- **OS**: `{snapshot.os_name}` (`{snapshot.pkg_manager}`, `{snapshot.arch}`)",
        f"- **Desktop / Session**: `{snapshot.desktop}` (`{snapshot.session_type}`)",
        f"- **Framework**: `{snapshot.active_framework}` (daemons: `{', '.join(sorted(snapshot.running_daemons)) or 'none'}`)",
        f"- **Recommended Preset**: `{rec_id}`",
        "",
        "| Code | Severity | Finding | Auto-Fix |",
        "| :--- | :---: | :--- | :---: |",
    ]
    for f in findings:
        title = (f.title_zh if lang == "zh" else f.title_en).replace("|", "\\|")
        auto = "yes" if f.auto_fixable else "manual"
        lines.append(f"| `{f.code}` | `{f.severity}` | {title} | {auto} |")
    return "\n".join(lines)


def render_doctor_html(
    snapshot: SystemSnapshot,
    findings: list[Finding],
    *,
    lang: str = "en",
) -> str:
    """Render a zero-dependency, strict-CSP, XSS-safe offline HTML5 diagnostic report."""
    e = html.escape
    rec_id, _, _ = recommend_preset(snapshot)
    counts = {"ERROR": 0, "WARN": 0, "INFO": 0, "OK": 0}
    for f in findings:
        counts[f.severity] = counts.get(f.severity, 0) + 1
    title_txt = "imedoc — Linux 中文输入法体检报告" if lang == "zh" else "imedoc — Linux CJK IME Health Report"
    cards = []
    for f in findings:
        ft = f.title_zh if lang == "zh" else f.title_en
        fd = f.detail_zh if lang == "zh" else f.detail_en
        fs = f.suggestion_zh if lang == "zh" else f.suggestion_en
        sev = f.severity.lower()
        sug = f'<div class="sug"><strong>{"建议：" if lang == "zh" else "Fix:"}</strong> {e(fs)}</div>' if fs else ""
        cards.append(
            f'<article class="card sev-{sev}"><div class="head"><span class="badge sev-{sev}">{e(f.severity)}</span>'
            f'<code>{e(f.code)}</code></div><h3>{e(ft)}</h3><p>{e(fd)}</p>{sug}</article>'
        )
    return f"""<!DOCTYPE html>
<html lang="{e('zh-CN' if lang == 'zh' else 'en')}">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline';">
<title>{e(title_txt)}</title>
<style>
  :root {{ --bg:#f8fafc; --fg:#0f172a; --muted:#475569; --card:#fff; --border:#e2e8f0; --err:#dc2626; --warn:#d97706; --info:#2563eb; --ok:#16a34a; }}
  @media (prefers-color-scheme:dark) {{ :root {{ --bg:#0b1220; --fg:#e2e8f0; --muted:#94a3b8; --card:#111a2e; --border:#1e293b; --err:#f87171; --warn:#fbbf24; --info:#60a5fa; --ok:#4ade80; }} }}
  * {{ box-sizing:border-box; }}
  body {{ margin:0; font-family:system-ui,-apple-system,"Noto Sans CJK SC",sans-serif; background:var(--bg); color:var(--fg); line-height:1.55; }}
  .wrap {{ max-width:920px; margin:0 auto; padding:26px 18px 54px; }}
  .kpis {{ display:grid; grid-template-columns:repeat(auto-fit,minmax(140px,1fr)); gap:10px; margin:14px 0 18px; }}
  .kpi,.meta,.card {{ background:var(--card); border:1px solid var(--border); border-radius:10px; padding:13px 15px; }}
  .kpi .n {{ font-size:1.45rem; font-weight:800; }}
  .meta {{ margin-bottom:18px; font-size:0.9rem; display:grid; grid-template-columns:repeat(auto-fit,minmax(220px,1fr)); gap:6px 14px; }}
  .card {{ border-left:4px solid var(--border); margin-bottom:12px; }}
  .card.sev-error {{ border-left-color:var(--err); }} .card.sev-warn {{ border-left-color:var(--warn); }}
  .card.sev-info {{ border-left-color:var(--info); }} .card.sev-ok {{ border-left-color:var(--ok); }}
  .head {{ display:flex; align-items:center; gap:8px; margin-bottom:5px; }}
  .badge {{ font-size:0.72rem; font-weight:700; padding:2px 8px; border-radius:999px; color:#fff; }}
  .badge.sev-error {{ background:var(--err); }} .badge.sev-warn {{ background:var(--warn); }}
  .badge.sev-info {{ background:var(--info); }} .badge.sev-ok {{ background:var(--ok); }}
  .card h3 {{ margin:4px 0 6px; font-size:1.02rem; }} .card p {{ margin:0 0 8px; color:var(--muted); font-size:0.92rem; }}
  .sug {{ background:rgba(37,99,235,0.08); border-radius:8px; padding:8px 10px; font-size:0.88rem; }}
</style>
</head>
<body>
<div class="wrap">
  <h1>{e(title_txt)}</h1>
  <p style="color:var(--muted)">imedoc v{e(__version__)} · offline read-only diagnostic report</p>
  <section class="kpis">
    <div class="kpi"><div class="n" style="color:var(--err)">{counts['ERROR']}</div><div>ERROR</div></div>
    <div class="kpi"><div class="n" style="color:var(--warn)">{counts['WARN']}</div><div>WARN</div></div>
    <div class="kpi"><div class="n" style="color:var(--info)">{counts['INFO']}</div><div>INFO</div></div>
    <div class="kpi"><div class="n" style="color:var(--ok)">{counts['OK']}</div><div>OK</div></div>
  </section>
  <section class="meta">
    <div><strong>OS:</strong> {e(snapshot.os_name)} ({e(snapshot.pkg_manager)})</div>
    <div><strong>Desktop / Session:</strong> {e(snapshot.desktop)} ({e(snapshot.session_type)})</div>
    <div><strong>Framework:</strong> {e(snapshot.active_framework)} | <strong>Preset:</strong> {e(rec_id)}</div>
  </section>
  <main>{''.join(cards)}</main>
</div>
</body>
</html>
"""
