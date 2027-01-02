"""Declarative application compatibility registry for Linux IME fixes."""

from __future__ import annotations

from dataclasses import dataclass
from fnmatch import fnmatch

from .desktop import ExecPatchSpec
from .models import InstalledApp, SystemSnapshot


@dataclass(frozen=True)
class AppRule:
    app_id: str
    display_name: str
    category: str                  # "electron", "chromium", "qt", "jetbrains"
    desktop_patterns: tuple[str, ...]
    supports_wayland_ime_flags: bool = False


APP_RULES: tuple[AppRule, ...] = (
    AppRule(
        app_id="vscode",
        display_name="Visual Studio Code",
        category="electron",
        desktop_patterns=(
            "com.microsoft.VSCode.desktop",
            "com.visualstudio.code.desktop",
            "com.visualstudio.code-oss.desktop",
            "code.desktop",
            "code-insiders.desktop",
            "code-oss.desktop",
            "code_code.desktop",
            "codium.desktop",
            "vscodium.desktop",
            "com.vscodium.codium.desktop",
        ),
        supports_wayland_ime_flags=True,
    ),
    AppRule(
        app_id="antigravity",
        display_name="Google Antigravity",
        category="electron",
        desktop_patterns=("antigravity.desktop", "google-antigravity.desktop"),
        supports_wayland_ime_flags=True,
    ),
    AppRule(
        app_id="cursor",
        display_name="Cursor",
        category="electron",
        desktop_patterns=("cursor.desktop", "cursor-*.desktop"),
        supports_wayland_ime_flags=True,
    ),
    AppRule(
        app_id="windsurf",
        display_name="Windsurf",
        category="electron",
        desktop_patterns=("windsurf.desktop",),
        supports_wayland_ime_flags=True,
    ),
    AppRule(
        app_id="kiro",
        display_name="Kiro IDE",
        category="electron",
        desktop_patterns=("kiro.desktop", "dev.kiro.Kiro.desktop"),
        supports_wayland_ime_flags=True,
    ),
    AppRule(
        app_id="trae",
        display_name="Trae IDE",
        category="electron",
        desktop_patterns=("trae.desktop", "com.trae.Trae.desktop"),
        supports_wayland_ime_flags=True,
    ),
    AppRule(
        app_id="cherrystudio",
        display_name="Cherry Studio",
        category="electron",
        desktop_patterns=("cherrystudio.desktop", "cherry-studio.desktop", "com.cherryhq.CherryStudio.desktop"),
        supports_wayland_ime_flags=True,
    ),
    AppRule(
        app_id="logseq",
        display_name="Logseq",
        category="electron",
        desktop_patterns=("logseq.desktop", "com.logseq.Logseq.desktop"),
        supports_wayland_ime_flags=True,
    ),
    AppRule(
        app_id="joplin",
        display_name="Joplin",
        category="electron",
        desktop_patterns=("joplin.desktop", "net.cozic.joplin_desktop.desktop", "appimagekit-joplin.desktop"),
        supports_wayland_ime_flags=True,
    ),
    AppRule(
        app_id="signal",
        display_name="Signal Desktop",
        category="electron",
        desktop_patterns=("signal-desktop.desktop", "org.signal.Signal.desktop", "signal-desktop_signal-desktop.desktop"),
        supports_wayland_ime_flags=True,
    ),
    AppRule(
        app_id="element",
        display_name="Element Desktop",
        category="electron",
        desktop_patterns=("element-desktop.desktop", "im.riot.Riot.desktop"),
        supports_wayland_ime_flags=True,
    ),
    AppRule(
        app_id="anytype",
        display_name="Anytype",
        category="electron",
        desktop_patterns=("anytype.desktop", "io.anytype.anytype.desktop"),
        supports_wayland_ime_flags=True,
    ),
    AppRule(
        app_id="vivaldi",
        display_name="Vivaldi Browser",
        category="chromium",
        desktop_patterns=("vivaldi-stable.desktop", "vivaldi-snapshot.desktop", "com.vivaldi.Vivaldi.desktop"),
        supports_wayland_ime_flags=True,
    ),
    AppRule(
        app_id="wemeet",
        display_name="Tencent Meeting",
        category="qt",
        desktop_patterns=("wemeetapp.desktop", "com.tencent.wemeet.desktop", "com.tencent.wemeetapp.desktop"),
        supports_wayland_ime_flags=False,
    ),
    AppRule(
        app_id="ghostty",
        display_name="Ghostty",
        category="native",
        desktop_patterns=("com.mitchellh.ghostty.desktop", "ghostty.desktop"),
        supports_wayland_ime_flags=False,
    ),
    AppRule(
        app_id="alacritty",
        display_name="Alacritty",
        category="native",
        desktop_patterns=("Alacritty.desktop", "alacritty.desktop"),
        supports_wayland_ime_flags=False,
    ),
    AppRule(
        app_id="anki",
        display_name="Anki",
        category="qt",
        desktop_patterns=("anki.desktop", "net.ankiweb.Anki.desktop"),
        supports_wayland_ime_flags=False,
    ),
    AppRule(
        app_id="chrome",
        display_name="Google Chrome",
        category="chromium",
        desktop_patterns=("google-chrome.desktop", "com.google.Chrome.desktop"),
        supports_wayland_ime_flags=True,
    ),
    AppRule(
        app_id="chromium",
        display_name="Chromium",
        category="chromium",
        desktop_patterns=("chromium.desktop", "chromium-browser.desktop", "chromium_chromium.desktop"),
        supports_wayland_ime_flags=True,
    ),
    AppRule(
        app_id="edge",
        display_name="Microsoft Edge",
        category="chromium",
        desktop_patterns=("microsoft-edge*.desktop", "com.microsoft.Edge.desktop"),
        supports_wayland_ime_flags=True,
    ),
    AppRule(
        app_id="brave",
        display_name="Brave Browser",
        category="chromium",
        desktop_patterns=("brave-browser.desktop", "com.brave.Browser.desktop", "brave_brave.desktop"),
        supports_wayland_ime_flags=True,
    ),
    AppRule(
        app_id="firefox",
        display_name="Firefox",
        category="gtk",
        desktop_patterns=("firefox_firefox.desktop", "firefox.desktop", "org.mozilla.firefox.desktop"),
        supports_wayland_ime_flags=False,
    ),
    AppRule(
        app_id="gimp",
        display_name="GIMP",
        category="gtk",
        desktop_patterns=("gimp_gimp.desktop", "gimp.desktop", "org.gimp.GIMP.desktop"),
        supports_wayland_ime_flags=False,
    ),
    AppRule(
        app_id="obsidian",
        display_name="Obsidian",
        category="electron",
        desktop_patterns=("obsidian.desktop", "md.obsidian.Obsidian.desktop", "obsidian_obsidian.desktop"),
        supports_wayland_ime_flags=True,
    ),
    AppRule(
        app_id="discord",
        display_name="Discord",
        category="electron",
        desktop_patterns=("discord.desktop", "com.discordapp.Discord.desktop", "discord_discord.desktop"),
        supports_wayland_ime_flags=True,
    ),
    AppRule(
        app_id="slack",
        display_name="Slack",
        category="electron",
        desktop_patterns=("slack.desktop", "com.slack.Slack.desktop", "slack_slack.desktop"),
        supports_wayland_ime_flags=True,
    ),
    AppRule(
        app_id="wechat",
        display_name="WeChat Linux",
        category="qt",
        desktop_patterns=("wechat.desktop", "com.tencent.WeChat.desktop", "wechat-universal.desktop", "wechat-uos.desktop"),
        supports_wayland_ime_flags=False,
    ),
    AppRule(
        app_id="qq",
        display_name="QQ Linux",
        category="electron",
        desktop_patterns=("qq.desktop", "linuxqq.desktop", "com.qq.QQ.desktop"),
        supports_wayland_ime_flags=True,
    ),
    AppRule(
        app_id="feishu",
        display_name="Feishu (Lark)",
        category="electron",
        desktop_patterns=("bytedance-feishu.desktop", "feishu.desktop", "lark.desktop"),
        supports_wayland_ime_flags=True,
    ),
    AppRule(
        app_id="dingtalk",
        display_name="DingTalk",
        category="qt",
        desktop_patterns=("com.alibabainc.dingtalk.desktop", "dingtalk.desktop"),
        supports_wayland_ime_flags=False,
    ),
    AppRule(
        app_id="typora",
        display_name="Typora",
        category="electron",
        desktop_patterns=("typora.desktop",),
        supports_wayland_ime_flags=True,
    ),
    AppRule(
        app_id="telegram",
        display_name="Telegram Desktop",
        category="qt",
        desktop_patterns=("org.telegram.desktop.desktop", "telegramdesktop.desktop", "telegram-desktop_telegram-desktop.desktop"),
        supports_wayland_ime_flags=False,
    ),
    AppRule(
        app_id="zed",
        display_name="Zed Editor",
        category="native",
        desktop_patterns=("dev.zed.Zed.desktop", "zed.desktop"),
        supports_wayland_ime_flags=False,
    ),
    AppRule(
        app_id="sublime",
        display_name="Sublime Text",
        category="native",
        desktop_patterns=("sublime_text.desktop", "com.sublimetext.three.desktop"),
        supports_wayland_ime_flags=False,
    ),
    AppRule(
        app_id="wps",
        display_name="WPS Office",
        category="qt",
        desktop_patterns=(
            "wps-office-wps.desktop",
            "wps-office-et.desktop",
            "wps-office-wpp.desktop",
            "wps-office-pdf.desktop",
            "wps-office-prometheus.desktop",
            "com.wps.Office*.desktop",
            "cn.wps.wps_office*.desktop",
        ),
        supports_wayland_ime_flags=False,
    ),
    AppRule(
        app_id="jetbrains",
        display_name="JetBrains IDE",
        category="jetbrains",
        desktop_patterns=(
            "jetbrains-*.desktop",
            "pycharm*.desktop",
            "intellij*.desktop",
            "clion*.desktop",
            "goland*.desktop",
            "webstorm*.desktop",
            "rustrover*.desktop",
            "datagrip*.desktop",
            "rider*.desktop",
            "phpstorm*.desktop",
            "android-studio*.desktop",
        ),
        supports_wayland_ime_flags=False,
    ),
    AppRule(
        app_id="siyuan",
        display_name="SiYuan Note",
        category="electron",
        desktop_patterns=("siyuan.desktop", "org.b3log.siyuan.desktop"),
        supports_wayland_ime_flags=True,
    ),
    AppRule(
        app_id="apifox",
        display_name="Apifox",
        category="electron",
        desktop_patterns=("apifox.desktop", "cn.apifox.Apifox.desktop"),
        supports_wayland_ime_flags=True,
    ),
    AppRule(
        app_id="postman",
        display_name="Postman",
        category="electron",
        desktop_patterns=("postman.desktop", "com.getpostman.Postman.desktop", "postman_postman.desktop"),
        supports_wayland_ime_flags=True,
    ),
    AppRule(
        app_id="bilibili",
        display_name="Bilibili Desktop",
        category="electron",
        desktop_patterns=("bilibili.desktop", "io.github.msojocs.bilibili.desktop"),
        supports_wayland_ime_flags=True,
    ),
    AppRule(
        app_id="yesplaymusic",
        display_name="YesPlayMusic / NetEase",
        category="electron",
        desktop_patterns=("yesplaymusic.desktop", "netease-cloud-music.desktop", "com.netease.CloudMusic.desktop"),
        supports_wayland_ime_flags=True,
    ),
    AppRule(
        app_id="baidunetdisk",
        display_name="Baidu Netdisk",
        category="electron",
        desktop_patterns=("baidunetdisk.desktop", "com.baidu.NetDisk.desktop"),
        supports_wayland_ime_flags=True,
    ),
    AppRule(
        app_id="steam",
        display_name="Steam",
        category="qt",
        desktop_patterns=("steam.desktop", "com.valvesoftware.Steam.desktop", "steam_steam.desktop"),
        supports_wayland_ime_flags=False,
    ),
)


def match_app_rule(desktop_filename: str) -> AppRule | None:
    # Skip URL handlers (not primary launcher entries)
    if "urlhandler" in desktop_filename.lower() or "url-handler" in desktop_filename.lower():
        return None
    for rule in APP_RULES:
        for pat in rule.desktop_patterns:
            if fnmatch(desktop_filename, pat):
                return rule
    return None


def im_env_token(framework: str) -> str:
    """Return the toolkit IM module name ('fcitx' never 'fcitx5', or 'ibus')."""
    if framework == "fcitx5":
        return "fcitx"
    if framework == "ibus":
        return "ibus"
    return "fcitx"


def resolve_app_patch_spec(
    app: InstalledApp,
    snapshot: SystemSnapshot,
    target_framework: str | None = None,
) -> tuple[ExecPatchSpec | None, str, str]:
    """Return (ExecPatchSpec | None, reason_en, reason_zh) for an installed app.

    Key engineering truths encoded here:
    1. Qt / WPS / WeChat apps require explicit XMODIFIERS + QT_IM_MODULE + GTK_IM_MODULE
       using 'fcitx' (never 'fcitx5') or 'ibus'.
    2. Electron/Chromium apps on Wayland:
       - On KDE/Sway/Hyprland (compositors supporting zwp_input_method_v2) OR when using IBus
         on GNOME Wayland: pass `--ozone-platform-hint=auto --enable-wayland-ime --wayland-text-input-version=3`.
       - On GNOME Wayland + Fcitx5: GNOME Mutter does NOT implement zwp_input_method_v2, so
         forcing native Wayland IME breaks Fcitx5; run via XWayland (`--ozone-platform=x11`)
         with explicit `GTK_IM_MODULE=fcitx QT_IM_MODULE=fcitx XMODIFIERS=@im=fcitx`.
    3. JetBrains IDEs on Linux benefit from explicit XMODIFIERS + GTK_IM_MODULE.
    """
    fw = target_framework or snapshot.active_framework
    if fw not in {"fcitx5", "ibus"}:
        return None, "", ""

    im_tok = im_env_token(fw)
    session = snapshot.session_type
    desktop = snapshot.desktop
    is_strict_snap = app.is_snap and app.snap_confinement != "classic"

    if app.category in {"gtk", "snap"}:
        # Native .deb/RPM/Arch/Flatpak GTK apps work with host IM modules directly;
        # strict Snap apps (e.g. Firefox/GIMP/LosslessCut/any user strict Snap) under Fcitx5 on X11,
        # GNOME Wayland, or when GTK_IM_MODULE=fcitx is forced need Fcitx5's IBus portal bridge
        # (`GTK_IM_MODULE=ibus` + `IBUS_USE_PORTAL=1`) because Ubuntu's Snap runtimes do not bundle
        # Fcitx5's portal-capable IM module.
        gtk_im_forces_fcitx = any(
            occ.key == "GTK_IM_MODULE" and "fcitx" in occ.value.lower() for occ in snapshot.env_occurrences
        ) or ("fcitx" in snapshot.process_env.get("GTK_IM_MODULE", "").lower())
        if is_strict_snap and fw == "fcitx5" and (
            session == "x11" or (desktop == "gnome" and session == "wayland") or gtk_im_forces_fcitx
        ):
            spec = ExecPatchSpec(
                env_vars={
                    "GTK_IM_MODULE": "ibus",
                    "IBUS_USE_PORTAL": "1",
                    "XMODIFIERS": "@im=fcitx",
                }
            )
            return (
                spec,
                f"Strict Snap app {app.display_name} routes through Fcitx5's built-in IBus D-Bus portal (`GTK_IM_MODULE=ibus` + `IBUS_USE_PORTAL=1`).",
                f"严格沙箱 Snap 应用 {app.display_name} 通过 `GTK_IM_MODULE=ibus` + `IBUS_USE_PORTAL=1` 走 Fcitx5 内置 IBus 门户桥接（绕开 Snap 运行时缺少 Fcitx5 插件问题）。",
            )
        return None, "", ""

    if app.category == "qt":
        spec = ExecPatchSpec(
            env_vars={
                "XMODIFIERS": f"@im={im_tok}",
                "QT_IM_MODULE": im_tok,
                "GTK_IM_MODULE": im_tok,
            }
        )
        return (
            spec,
            f"Qt/bundled-runtime apps like {app.display_name} require explicit QT_IM_MODULE={im_tok} and XMODIFIERS=@im={im_tok}.",
            f"{app.display_name} 内置 Qt 运行时，需显式注入 QT_IM_MODULE={im_tok} 与 XMODIFIERS=@im={im_tok} 才能稳定唤出输入法。",
        )

    if app.category == "jetbrains":
        spec = ExecPatchSpec(
            env_vars={
                "XMODIFIERS": f"@im={im_tok}",
                "GTK_IM_MODULE": im_tok,
            }
        )
        return (
            spec,
            f"JetBrains IDEs rely on XMODIFIERS=@im={im_tok} for reliable CJK preedit & candidate tracking.",
            f"JetBrains 系列 IDE 依赖 XMODIFIERS=@im={im_tok} 确保中文候选框正常唤起与跟随。",
        )

    rule = match_app_rule(app.desktop_filename)
    allows_ozone_flags = rule.supports_wayland_ime_flags if rule is not None else (app.category in {"electron", "chromium"})

    if app.category == "native" or not allows_ozone_flags:
        # Native Rust/C++ apps (e.g., Zed GPUI/winit, Sublime Text) do NOT accept Chromium --ozone-* flags;
        # inject XMODIFIERS/GTK_IM_MODULE and strip any erroneously added Chromium flags.
        spec = ExecPatchSpec(
            env_vars={
                "XMODIFIERS": f"@im={im_tok}",
                "GTK_IM_MODULE": im_tok,
            },
            remove_flag_prefixes=(
                "--ozone-platform",
                "--ozone-platform-hint",
                "--enable-wayland-ime",
                "--wayland-text-input-version",
            ),
        )
        return (
            spec,
            f"Native non-Electron app {app.display_name} uses environment IME routing (no Chromium --ozone flags).",
            f"{app.display_name} 为原生非 Electron 应用，通过环境变量路由输入法（不接受 Chromium --ozone 参数）。",
        )

    if app.category in {"electron", "chromium"} and allows_ozone_flags:
        if session == "wayland":
            if desktop == "gnome" and fw == "fcitx5":
                if is_strict_snap:
                    spec = ExecPatchSpec(
                        env_vars={
                            "XMODIFIERS": "@im=fcitx",
                            "GTK_IM_MODULE": "ibus",
                            "IBUS_USE_PORTAL": "1",
                            "QT_IM_MODULE": "fcitx",
                        },
                        cli_flags=("--ozone-platform=x11",),
                        remove_flag_prefixes=(
                            "--ozone-platform",
                            "--ozone-platform-hint",
                            "--enable-wayland-ime",
                            "--wayland-text-input-version",
                        ),
                    )
                    return (
                        spec,
                        f"Strict Snap {app.display_name} on GNOME Wayland + Fcitx5 uses XWayland + Fcitx5's IBus D-Bus portal (`GTK_IM_MODULE=ibus` + `IBUS_USE_PORTAL=1`).",
                        f"GNOME Wayland + Fcitx5 下的严格 Snap 应用 {app.display_name} 通过 XWayland + Fcitx5 IBus 门户桥接（`GTK_IM_MODULE=ibus` + `IBUS_USE_PORTAL=1`）解决沙箱无中文问题。",
                    )
                spec = ExecPatchSpec(
                    env_vars={
                        "XMODIFIERS": "@im=fcitx",
                        "GTK_IM_MODULE": "fcitx",
                        "QT_IM_MODULE": "fcitx",
                    },
                    cli_flags=("--ozone-platform=x11",),
                    remove_flag_prefixes=(
                        "--ozone-platform",
                        "--ozone-platform-hint",
                        "--enable-wayland-ime",
                        "--wayland-text-input-version",
                    ),
                )
                return (
                    spec,
                    "GNOME Mutter lacks Wayland input-method-v2; Fcitx5 works reliably in Electron/Chromium via XWayland + IM env vars.",
                    "GNOME Mutter 暂不支持 Wayland input-method-v2，Fcitx5 在 Electron/Chromium 下需通过 XWayland 与显式环境变量确保正常输入。",
                )
            else:
                spec = ExecPatchSpec(
                    env_vars={},
                    cli_flags=(
                        "--ozone-platform-hint=auto",
                        "--enable-wayland-ime",
                        "--wayland-text-input-version=3",
                    ),
                    remove_flag_prefixes=("--ozone-platform",),
                )
                return (
                    spec,
                    f"Enable native Wayland text-input-v3 IME support for {app.display_name} ({desktop}/{fw}).",
                    f"为 {app.display_name} 启用原生 Wayland text-input-v3 输入法支持（适配 {desktop}/{fw}）。",
                )
        elif session == "x11" and fw == "fcitx5":
            if is_strict_snap:
                spec = ExecPatchSpec(
                    env_vars={
                        "XMODIFIERS": "@im=fcitx",
                        "GTK_IM_MODULE": "ibus",
                        "IBUS_USE_PORTAL": "1",
                    }
                )
                return (
                    spec,
                    f"Strict Snap {app.display_name} on X11 + Fcitx5 routes via Fcitx5's IBus D-Bus portal (`GTK_IM_MODULE=ibus` + `IBUS_USE_PORTAL=1`).",
                    f"X11 + Fcitx5 下的严格 Snap 应用 {app.display_name} 通过 `GTK_IM_MODULE=ibus` + `IBUS_USE_PORTAL=1` 走 Fcitx5 内置 IBus 门户桥接。",
                )
            spec = ExecPatchSpec(
                env_vars={
                    "XMODIFIERS": "@im=fcitx",
                    "GTK_IM_MODULE": "fcitx",
                }
            )
            return (
                spec,
                f"Ensure X11 IM environment variables are set for {app.display_name}.",
                f"为 {app.display_name} 补充 X11 输入法环境变量，防止无法切换中文。",
            )

    return None, "", ""
