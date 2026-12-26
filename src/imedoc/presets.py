"""Declarative setup presets and smart environment-aware recommender."""

from __future__ import annotations

from .models import SetupPreset, SystemSnapshot, UpstreamSource

RIME_ICE_UPSTREAM = UpstreamSource(
    name="iDvel/rime-ice (雾凇拼音)",
    url="https://github.com/iDvel/rime-ice.git",
    license="GPL-3.0",
    target_subpath="rime",
)

RIME_WANXIANG_UPSTREAM = UpstreamSource(
    name="amzxyz/rime_wanxiang (万象拼音)",
    url="https://github.com/amzxyz/rime_wanxiang.git",
    license="CC-BY-4.0",
    target_subpath="rime",
)

PRESETS: dict[str, SetupPreset] = {
    "gnome-ibus-rime": SetupPreset(
        preset_id="gnome-ibus-rime",
        name_en="IBus + Rime + rime-ice (Ubuntu GNOME Wayland Most Stable)",
        name_zh="IBus + Rime + 雾凇拼音（Ubuntu GNOME Wayland 最稳零坑版）",
        summary_en="Uses GNOME's native first-class IBus integration with modern rime-ice dictionary. Zero Mutter input-method-v2 conflicts.",
        summary_zh="使用 Ubuntu GNOME 原生一等公民 IBus 搭配雾凇拼音现代词库，彻底避开 GNOME Mutter 不支持 input-method-v2 导致的 Fcitx5 兼容坑。",
        framework="ibus",
        language_group="zh",
        apt_packages=(
            "ibus",
            "ibus-rime",
            "librime-plugin-lua",
            "im-config",
            "fonts-noto-cjk",
        ),
        pacman_packages=(
            "ibus",
            "ibus-rime",
            "librime",
            "noto-fonts-cjk",
        ),
        upstream_sources=(RIME_ICE_UPSTREAM,),
        post_notes_en=(
            "Log out and log back in — GNOME Input Sources (`ibus`/`rime`) and rime-ice dictionary are already configured!",
            "Switch between English and Rime with Super+Space (or tap Left Shift inside Rime).",
        ),
        post_notes_zh=(
            "注销并重新登录即可直接打字——GNOME 输入源（`ibus`/`rime`）与雾凇词库均已自动配置并预编译！",
            "按 Super+Space 切换输入源，或在 Rime 中文状态下轻按左 Shift 快速切中/英文。",
        ),
    ),
    "fcitx5-rime": SetupPreset(
        preset_id="fcitx5-rime",
        name_en="Fcitx5 + Rime + rime-ice (Power User / KDE / X11)",
        name_zh="Fcitx5 + Rime + 雾凇拼音（全功能进阶版 / KDE & X11 首选）",
        summary_en="Full-featured Fcitx5 with GUI config tool, custom themes, Lua plugins, and rime-ice modern Simplified Chinese dictionary.",
        summary_zh="功能最丰富的 Fcitx5 框架搭配雾凇拼音、Lua 扩展与图形化配置工具；KDE/X11 开箱完美，GNOME Wayland 建议配合 `imedoc fix` 与 Kimpanel。",
        framework="fcitx5",
        language_group="zh",
        fcitx5_im_name="rime",
        apt_packages=(
            "fcitx5",
            "fcitx5-rime",
            "fcitx5-config-qt",
            "fcitx5-frontend-all",
            "librime-plugin-lua",
            "im-config",
            "fonts-noto-cjk",
        ),
        pacman_packages=(
            "fcitx5",
            "fcitx5-configtool",
            "fcitx5-gtk",
            "fcitx5-qt",
            "fcitx5-rime",
            "librime",
            "noto-fonts-cjk",
        ),
        optional_apt_packages=("fcitx5-material-color",),
        optional_pacman_packages=("fcitx5-material-color",),
        upstream_sources=(RIME_ICE_UPSTREAM,),
        post_notes_en=(
            "Log out and log back in — Fcitx5 + Rime (rime-ice) is already pre-configured and pre-compiled!",
            "Press Ctrl+Space to switch between English and Rime, and F4 inside Rime to switch schemas (Full/Double Pinyin).",
            "On Ubuntu GNOME Wayland, optionally install GNOME extension `kimpanel@kde.org` for native top-bar integration.",
        ),
        post_notes_zh=(
            "注销并重新登录即可直接打字——Fcitx5 配置文件与雾凇词库均已自动配置并预编译完成！",
            "按 Ctrl+Space 切换中英文，在中文状态下按 F4 可切换雾凇全拼/各类双拼方案。",
            "若在 Ubuntu GNOME Wayland 下使用，建议按需安装 GNOME 扩展 `kimpanel@kde.org` 获得更好的托盘显示。",
        ),
    ),
    "fcitx5-wanxiang": SetupPreset(
        preset_id="fcitx5-wanxiang",
        name_en="Fcitx5 + Rime + rime-wanxiang (Grammar Model Enhanced)",
        name_zh="Fcitx5 + Rime + 万象拼音（长句语法模型增强版）",
        summary_en="Fcitx5 + Rime paired with Wanxiang Pinyin (CC-BY-4.0), including librime-plugin-lua and librime-plugin-octagram.",
        summary_zh="Fcitx5 + Rime 搭配万象拼音（CC-BY-4.0），自动补齐 `librime-plugin-lua` 与 `librime-plugin-octagram` 语法模型插件。",
        framework="fcitx5",
        language_group="zh",
        fcitx5_im_name="rime",
        apt_packages=(
            "fcitx5",
            "fcitx5-rime",
            "fcitx5-config-qt",
            "fcitx5-frontend-all",
            "librime-plugin-lua",
            "librime-plugin-octagram",
            "im-config",
            "fonts-noto-cjk",
        ),
        pacman_packages=(
            "fcitx5",
            "fcitx5-configtool",
            "fcitx5-gtk",
            "fcitx5-qt",
            "fcitx5-rime",
            "librime",
            "noto-fonts-cjk",
        ),
        upstream_sources=(RIME_WANXIANG_UPSTREAM,),
        post_notes_en=(
            "Log out and log back in — Fcitx5 + Rime (Wanxiang) is pre-configured and pre-compiled!",
            "For full grammar prediction, download the optional upstream `.gram` file from amzxyz/RIME-LMDG into ~/.local/share/fcitx5/rime/.",
        ),
        post_notes_zh=(
            "注销重新登录即可直接打字——Fcitx5 与万象拼音已自动配置并预编译！",
            "如需完整长句语法模型，可按上游说明从 `amzxyz/RIME-LMDG` 下载 `.gram` 模型放入 `~/.local/share/fcitx5/rime/`。",
        ),
    ),
    "fcitx5-pinyin": SetupPreset(
        preset_id="fcitx5-pinyin",
        name_en="Fcitx5 + Native Pinyin + CloudPinyin (Zero-YAML)",
        name_zh="Fcitx5 + 内置拼音 + 云拼音（零 YAML 省心版）",
        summary_en="Simple GUI-only Fcitx5 Chinese Pinyin with optional CloudPinyin — no Rime YAML editing required.",
        summary_zh="无需折腾任何 Rime YAML 配置，纯图形界面管理 Fcitx5 内置拼音与云拼音模块。",
        framework="fcitx5",
        language_group="zh",
        fcitx5_im_name="pinyin",
        apt_packages=(
            "fcitx5",
            "fcitx5-chinese-addons",
            "fcitx5-module-cloudpinyin",
            "fcitx5-config-qt",
            "fcitx5-frontend-all",
            "im-config",
            "fonts-noto-cjk",
        ),
        pacman_packages=(
            "fcitx5",
            "fcitx5-configtool",
            "fcitx5-gtk",
            "fcitx5-qt",
            "fcitx5-chinese-addons",
            "noto-fonts-cjk",
        ),
        post_notes_en=(
            "Log out and log back in — Fcitx5 + Pinyin is pre-configured and ready to use!",
            "Optionally enable CloudPinyin under Addons -> Cloud Pinyin in `fcitx5-configtool`.",
        ),
        post_notes_zh=(
            "注销重新登录即可直接使用 Fcitx5 拼音！",
            "可在 `fcitx5-configtool` -> 附加组件 -> 云拼音 中按需开启云联想。",
        ),
    ),
    "ja-mozc": SetupPreset(
        preset_id="ja-mozc",
        name_en="Japanese IME (Mozc on Fcitx5)",
        name_zh="日语输入法预设（Fcitx5 + Mozc）",
        summary_en="Modern open-source Japanese input via Fcitx5 + fcitx5-mozc with automatic profile setup.",
        summary_zh="通过开源 Fcitx5 + Mozc 引擎提供现代日语输入，自动写入 Fcitx5 输入法档案。",
        framework="fcitx5",
        language_group="ja",
        fcitx5_im_name="mozc",
        apt_packages=(
            "fcitx5",
            "fcitx5-mozc",
            "fcitx5-config-qt",
            "fcitx5-frontend-all",
            "im-config",
            "fonts-noto-cjk",
        ),
        pacman_packages=(
            "fcitx5",
            "fcitx5-configtool",
            "fcitx5-gtk",
            "fcitx5-qt",
            "fcitx5-mozc",
            "noto-fonts-cjk",
        ),
        post_notes_en=("Log out and log back in — Fcitx5 + Mozc is already pre-configured in your profile!",),
        post_notes_zh=("注销并重新登录即可直接使用 Fcitx5 + Mozc 日语输入（已自动加入输入法档案）！",),
    ),
    "ko-hangul": SetupPreset(
        preset_id="ko-hangul",
        name_en="Korean IME (Hangul on Fcitx5)",
        name_zh="韩语输入法预设（Fcitx5 + Hangul）",
        summary_en="Modern Korean Hangul input powered by Fcitx5 with automatic profile setup.",
        summary_zh="基于 Fcitx5 的韩语 Hangul 输入法预设，自动写入 Fcitx5 输入法档案。",
        framework="fcitx5",
        language_group="ko",
        fcitx5_im_name="hangul",
        apt_packages=(
            "fcitx5",
            "fcitx5-hangul",
            "fcitx5-config-qt",
            "fcitx5-frontend-all",
            "im-config",
            "fonts-noto-cjk",
        ),
        pacman_packages=(
            "fcitx5",
            "fcitx5-configtool",
            "fcitx5-gtk",
            "fcitx5-qt",
            "fcitx5-hangul",
            "noto-fonts-cjk",
        ),
        post_notes_en=("Log out and log back in — Fcitx5 + Hangul is already pre-configured in your profile!",),
        post_notes_zh=("注销并重新登录即可直接使用 Fcitx5 + Hangul 韩语输入（已自动加入输入法档案）！",),
    ),
}


def recommend_preset(snapshot: SystemSnapshot) -> tuple[str, str, str]:
    """Recommend the best preset_id based on desktop environment & display protocol."""
    if snapshot.desktop == "gnome" and snapshot.session_type == "wayland":
        return (
            "gnome-ibus-rime",
            "Ubuntu/GNOME Wayland integrates natively with IBus without Mutter input-method-v2 conflicts",
            "当前为 GNOME + Wayland，IBus 原生集成最稳且无 Mutter 协议冲突；若偏好 Fcitx5 皮肤/插件可选 `fcitx5-rime`",
        )
    if snapshot.desktop in {"kde", "sway", "hyprland"}:
        return (
            "fcitx5-rime",
            f"{snapshot.desktop.upper()} supports native Wayland input-method-v2, making Fcitx5 + rime-ice ideal",
            f"{snapshot.desktop.upper()} 原生支持 Wayland input-method-v2，Fcitx5 + 雾凇拼音体验最佳",
        )
    return (
        "fcitx5-rime",
        "Fcitx5 + Rime (rime-ice) provides the strongest local Chinese input experience with GUI configuration",
        "Fcitx5 + 雾凇拼音在当前桌面环境下兼顾词库质量、图形化配置与隐私安全",
    )
