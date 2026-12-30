"""Declarative setup presets, composable stack resolver, and environment-aware recommender."""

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

RIME_FROST_UPSTREAM = UpstreamSource(
    name="gaboolic/rime-frost (白霜拼音)",
    url="https://github.com/gaboolic/rime-frost.git",
    license="GPL-3.0",
    target_subpath="rime",
)

FRAMEWORKS: tuple[str, ...] = ("fcitx5", "ibus")
ENGINES: tuple[str, ...] = ("rime", "pinyin", "mozc", "hangul")
RIME_DICTS: tuple[str, ...] = ("rime-ice", "wanxiang", "rime-frost")

RIME_DICT_ALIASES: dict[str, str] = {
    "rime-ice": "rime-ice",
    "rime_ice": "rime-ice",
    "ice": "rime-ice",
    "雾凇": "rime-ice",
    "wanxiang": "wanxiang",
    "rime-wanxiang": "wanxiang",
    "rime_wanxiang": "wanxiang",
    "万象": "wanxiang",
    "rime-frost": "rime-frost",
    "rime_frost": "rime-frost",
    "frost": "rime-frost",
    "baishuang": "rime-frost",
    "白霜": "rime-frost",
}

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
        dnf_packages=(
            "ibus",
            "ibus-rime",
            "librime-lua",
            "google-noto-sans-cjk-fonts",
        ),
        zypper_packages=(
            "ibus",
            "ibus-rime",
            "librime-lua",
            "google-noto-sans-cjk-fonts",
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
    "ibus-wanxiang": SetupPreset(
        preset_id="ibus-wanxiang",
        name_en="IBus + Rime + rime-wanxiang (GNOME Wayland + Wanxiang Pinyin)",
        name_zh="IBus + Rime + 万象拼音（GNOME Wayland 稳态 + 万象词库/双拼）",
        summary_en="GNOME-native IBus + Rime paired with Wanxiang Pinyin (CC-BY-4.0), including Lua & octagram grammar plugins.",
        summary_zh="GNOME 原生 IBus + Rime 搭配万象拼音（CC-BY-4.0），支持全拼与小鹤/自然码/微软等双拼并补齐 Lua/语法插件。",
        framework="ibus",
        language_group="zh",
        apt_packages=(
            "ibus",
            "ibus-rime",
            "librime-plugin-lua",
            "librime-plugin-octagram",
            "im-config",
            "fonts-noto-cjk",
        ),
        pacman_packages=(
            "ibus",
            "ibus-rime",
            "librime",
            "noto-fonts-cjk",
        ),
        dnf_packages=(
            "ibus",
            "ibus-rime",
            "librime-lua",
            "google-noto-sans-cjk-fonts",
        ),
        zypper_packages=(
            "ibus",
            "ibus-rime",
            "librime-lua",
            "google-noto-sans-cjk-fonts",
        ),
        upstream_sources=(RIME_WANXIANG_UPSTREAM,),
        post_notes_en=(
            "Log out and log back in — GNOME Input Sources (`ibus`/`rime`) and Wanxiang Pinyin are already configured!",
            "Inside Wanxiang you can also type `/flypy`, `/zrm`, `/mspy`, or `/pinyin` anytime to live-switch layouts.",
        ),
        post_notes_zh=(
            "注销并重新登录即可直接打字——GNOME 输入源（`ibus`/`rime`）与万象拼音均已自动配置并预编译！",
            "在万象拼音输入栏中也可随时键入 `/flypy`、`/zrm`、`/mspy`、`/pinyin` 快速切换双拼/全拼。",
        ),
    ),
    "ibus-frost": SetupPreset(
        preset_id="ibus-frost",
        name_en="IBus + Rime + rime-frost (GNOME Wayland + Frost Pinyin)",
        name_zh="IBus + Rime + 白霜拼音（GNOME Wayland 稳态 + 白霜词库）",
        summary_en="GNOME-native IBus + Rime paired with gaboolic/rime-frost (GPL-3.0) high-accuracy normalized word-frequency dictionary.",
        summary_zh="GNOME 原生 IBus + Rime 搭配白霜拼音（gaboolic/rime-frost · GPL-3.0），主打归一化字词频与高整句准确率。",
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
        dnf_packages=(
            "ibus",
            "ibus-rime",
            "librime-lua",
            "google-noto-sans-cjk-fonts",
        ),
        zypper_packages=(
            "ibus",
            "ibus-rime",
            "librime-lua",
            "google-noto-sans-cjk-fonts",
        ),
        upstream_sources=(RIME_FROST_UPSTREAM,),
        post_notes_en=(
            "Log out and log back in — GNOME Input Sources (`ibus`/`rime`) and rime-frost are already configured!",
            "Use `--schema flypy` / `zrm` / `mspy` / `sogou` / `wubi86` / `moqi` to switch layouts cleanly.",
        ),
        post_notes_zh=(
            "注销并重新登录即可直接打字——GNOME 输入源（`ibus`/`rime`）与白霜拼音均已自动配置并预编译！",
            "可加 `--schema flypy` / `zrm` / `mspy` / `sogou` / `wubi86` / `moqi` 切换双拼、五笔或墨奇音形。",
        ),
    ),
    "ibus-pinyin": SetupPreset(
        preset_id="ibus-pinyin",
        name_en="IBus + LibPinyin (Zero-YAML GNOME Native Pinyin)",
        name_zh="IBus + 智能拼音（零 YAML GNOME 原生省心版）",
        summary_en="Stock IBus + ibus-libpinyin Chinese Pinyin with zero Rime YAML configuration.",
        summary_zh="无需折腾 Rime YAML，直接使用 GNOME 原生 IBus + libpinyin 拼音引擎。",
        framework="ibus",
        language_group="zh",
        apt_packages=(
            "ibus",
            "ibus-libpinyin",
            "im-config",
            "fonts-noto-cjk",
        ),
        pacman_packages=(
            "ibus",
            "ibus-libpinyin",
            "noto-fonts-cjk",
        ),
        dnf_packages=(
            "ibus",
            "ibus-libpinyin",
            "google-noto-sans-cjk-fonts",
        ),
        zypper_packages=(
            "ibus",
            "ibus-libpinyin",
            "google-noto-sans-cjk-fonts",
        ),
        post_notes_en=(
            "Log out and log back in — IBus + Intelligent Pinyin is ready to use!",
        ),
        post_notes_zh=(
            "注销并重新登录即可直接使用 IBus 智能拼音！",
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
        dnf_packages=(
            "fcitx5",
            "fcitx5-configtool",
            "fcitx5-gtk",
            "fcitx5-qt",
            "fcitx5-rime",
            "fcitx5-autostart",
            "librime-lua",
            "google-noto-sans-cjk-fonts",
        ),
        zypper_packages=(
            "fcitx5",
            "fcitx5-configtool",
            "fcitx5-gtk",
            "fcitx5-qt",
            "fcitx5-rime",
            "librime-lua",
            "google-noto-sans-cjk-fonts",
        ),
        optional_apt_packages=("fcitx5-material-color",),
        optional_pacman_packages=("fcitx5-material-color",),
        optional_dnf_packages=("fcitx5-material-color",),
        optional_zypper_packages=("fcitx5-material-color",),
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
        summary_zh="Fcitx5 + Rime 搭配万象拼音（CC-BY-4.0），支持全拼/小鹤/自然码等双拼，并自动补齐 `librime-plugin-lua` 与 `librime-plugin-octagram` 语法模型插件。",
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
        dnf_packages=(
            "fcitx5",
            "fcitx5-configtool",
            "fcitx5-gtk",
            "fcitx5-qt",
            "fcitx5-rime",
            "fcitx5-autostart",
            "librime-lua",
            "google-noto-sans-cjk-fonts",
        ),
        zypper_packages=(
            "fcitx5",
            "fcitx5-configtool",
            "fcitx5-gtk",
            "fcitx5-qt",
            "fcitx5-rime",
            "librime-lua",
            "google-noto-sans-cjk-fonts",
        ),
        upstream_sources=(RIME_WANXIANG_UPSTREAM,),
        post_notes_en=(
            "Log out and log back in — Fcitx5 + Rime (Wanxiang) is pre-configured and pre-compiled!",
            "Use `--schema flypy` (or type `/flypy`, `/zrm`, `/mspy` inside Wanxiang) for Double Pinyin; add `--with-grammar` for the ~366 MB grammar model.",
        ),
        post_notes_zh=(
            "注销重新登录即可直接打字——Fcitx5 与万象拼音已自动配置并预编译！",
            "加 `--schema flypy`（或在输入栏键入 `/flypy`、`/zrm`、`/mspy`）即可切换小鹤/自然码/微软双拼；加 `--with-grammar` 可一并下载长句语法模型。",
        ),
    ),
    "fcitx5-frost": SetupPreset(
        preset_id="fcitx5-frost",
        name_en="Fcitx5 + Rime + rime-frost (Normalized High-Accuracy Dictionary)",
        name_zh="Fcitx5 + Rime + 白霜拼音（归一化字词频高准确率词库）",
        summary_en="Fcitx5 + Rime paired with gaboolic/rime-frost (GPL-3.0), supporting Full/Double Pinyin, Wubi86, and Moqi.",
        summary_zh="Fcitx5 + Rime 搭配白霜拼音（gaboolic/rime-frost · GPL-3.0），覆盖全拼、小鹤/自然码/微软/搜狗双拼、五笔86与墨奇音形。",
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
        dnf_packages=(
            "fcitx5",
            "fcitx5-configtool",
            "fcitx5-gtk",
            "fcitx5-qt",
            "fcitx5-rime",
            "fcitx5-autostart",
            "librime-lua",
            "google-noto-sans-cjk-fonts",
        ),
        zypper_packages=(
            "fcitx5",
            "fcitx5-configtool",
            "fcitx5-gtk",
            "fcitx5-qt",
            "fcitx5-rime",
            "librime-lua",
            "google-noto-sans-cjk-fonts",
        ),
        optional_apt_packages=("fcitx5-material-color",),
        optional_pacman_packages=("fcitx5-material-color",),
        optional_dnf_packages=("fcitx5-material-color",),
        optional_zypper_packages=("fcitx5-material-color",),
        upstream_sources=(RIME_FROST_UPSTREAM,),
        post_notes_en=(
            "Log out and log back in — Fcitx5 + Rime (rime-frost) is pre-configured and pre-compiled!",
            "Use `--schema flypy` / `zrm` / `mspy` / `sogou` / `wubi86` / `moqi` to select your preferred layout.",
        ),
        post_notes_zh=(
            "注销重新登录即可直接打字——Fcitx5 与白霜拼音已自动配置并预编译！",
            "可加 `--schema flypy` / `zrm` / `mspy` / `sogou` / `wubi86` / `moqi` 切换双拼、五笔或墨奇音形。",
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
        dnf_packages=(
            "fcitx5",
            "fcitx5-configtool",
            "fcitx5-gtk",
            "fcitx5-qt",
            "fcitx5-chinese-addons",
            "fcitx5-autostart",
            "google-noto-sans-cjk-fonts",
        ),
        zypper_packages=(
            "fcitx5",
            "fcitx5-configtool",
            "fcitx5-gtk",
            "fcitx5-qt",
            "fcitx5-chinese-addons",
            "google-noto-sans-cjk-fonts",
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
        dnf_packages=(
            "fcitx5",
            "fcitx5-configtool",
            "fcitx5-gtk",
            "fcitx5-qt",
            "fcitx5-mozc",
            "fcitx5-autostart",
            "google-noto-sans-cjk-fonts",
        ),
        zypper_packages=(
            "fcitx5",
            "fcitx5-configtool",
            "fcitx5-gtk",
            "fcitx5-qt",
            "fcitx5-mozc",
            "google-noto-sans-cjk-fonts",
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
        dnf_packages=(
            "fcitx5",
            "fcitx5-configtool",
            "fcitx5-gtk",
            "fcitx5-qt",
            "fcitx5-hangul",
            "fcitx5-autostart",
            "google-noto-sans-cjk-fonts",
        ),
        zypper_packages=(
            "fcitx5",
            "fcitx5-configtool",
            "fcitx5-gtk",
            "fcitx5-qt",
            "fcitx5-hangul",
            "google-noto-sans-cjk-fonts",
        ),
        post_notes_en=("Log out and log back in — Fcitx5 + Hangul is already pre-configured in your profile!",),
        post_notes_zh=("注销并重新登录即可直接使用 Fcitx5 + Hangul 韩语输入（已自动加入输入法档案）！",),
    ),
}


def normalize_rime_dict(name: str | None) -> str | None:
    if name is None:
        return None
    key = name.strip().lower()
    if key not in RIME_DICT_ALIASES:
        valid = ", ".join(RIME_DICTS)
        raise ValueError(f"Unknown Rime dictionary '{name}'. Valid choices: {valid}")
    return RIME_DICT_ALIASES[key]


def resolve_composable_preset(
    snapshot: SystemSnapshot,
    *,
    preset_id: str | None = None,
    framework: str | None = None,
    engine: str | None = None,
    rime_dict: str | None = None,
) -> str:
    """Resolve explicit `--framework` / `--engine` / `--dict` flags into a canonical preset_id."""
    if preset_id and any(v is not None for v in (framework, engine, rime_dict)):
        raise ValueError("Cannot combine --preset with --framework/--engine/--dict; choose one style.")
    if preset_id:
        if preset_id not in PRESETS:
            raise ValueError(f"Unknown preset: {preset_id}. Available: {', '.join(sorted(PRESETS))}")
        return preset_id

    rec_id = recommend_preset(snapshot)[0]
    if framework is None and engine is None and rime_dict is None:
        return rec_id

    rec_preset = PRESETS[rec_id]
    fw = (framework or rec_preset.framework).strip().lower()
    if fw not in FRAMEWORKS:
        raise ValueError(f"Unsupported framework '{framework}'. Valid choices: {', '.join(FRAMEWORKS)}")

    norm_dict = normalize_rime_dict(rime_dict)
    eng = (engine or "rime").strip().lower()
    if eng not in ENGINES:
        raise ValueError(f"Unsupported engine '{engine}'. Valid choices: {', '.join(ENGINES)}")

    if norm_dict is not None and eng != "rime":
        raise ValueError(f"--dict {norm_dict} only applies when --engine rime (got --engine {eng}).")

    if eng == "rime":
        chosen_dict = norm_dict or "rime-ice"
        table = {
            ("fcitx5", "rime-ice"): "fcitx5-rime",
            ("fcitx5", "wanxiang"): "fcitx5-wanxiang",
            ("fcitx5", "rime-frost"): "fcitx5-frost",
            ("ibus", "rime-ice"): "gnome-ibus-rime",
            ("ibus", "wanxiang"): "ibus-wanxiang",
            ("ibus", "rime-frost"): "ibus-frost",
        }
        return table[(fw, chosen_dict)]

    if eng == "pinyin":
        return "fcitx5-pinyin" if fw == "fcitx5" else "ibus-pinyin"

    if eng == "mozc":
        if fw != "fcitx5":
            raise ValueError("Engine 'mozc' is currently mapped to --framework fcitx5 (preset: ja-mozc).")
        return "ja-mozc"

    if eng == "hangul":
        if fw != "fcitx5":
            raise ValueError("Engine 'hangul' is currently mapped to --framework fcitx5 (preset: ko-hangul).")
        return "ko-hangul"

    return rec_id


def recommend_preset(snapshot: SystemSnapshot) -> tuple[str, str, str]:
    """Recommend the best preset_id based on desktop environment & display protocol."""
    if snapshot.desktop == "gnome" and snapshot.session_type == "wayland":
        return (
            "gnome-ibus-rime",
            "Ubuntu/GNOME Wayland integrates natively with IBus without Mutter input-method-v2 conflicts",
            "当前为 GNOME + Wayland，IBus 原生集成最稳且无 Mutter 协议冲突；若偏好 Fcitx5 皮肤/插件可选 `fcitx5-rime` 或 `fcitx5-wanxiang`",
        )
    if snapshot.desktop in {"kde", "sway", "hyprland"}:
        return (
            "fcitx5-rime",
            f"{snapshot.desktop.upper()} supports native Wayland input-method-v2, making Fcitx5 + rime-ice ideal",
            f"{snapshot.desktop.upper()} 原生支持 Wayland input-method-v2，Fcitx5 + 雾凇/万象拼音体验最佳",
        )
    return (
        "fcitx5-rime",
        "Fcitx5 + Rime (rime-ice) provides the strongest local Chinese input experience with GUI configuration",
        "Fcitx5 + 雾凇/万象拼音在当前桌面环境下兼顾词库质量、图形化配置与隐私安全",
    )
