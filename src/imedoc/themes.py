"""Built-in minimal, zero-dependency Fcitx5 ClassicUI themes (`imedoc theme`)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from .models import FileFixAction, SystemSnapshot


def _patch_ini_kv(existing: str | None, updates: dict[str, str]) -> str:
    """Idempotently update Key=Value lines in Fcitx5 classicui.conf while preserving comments and other keys."""
    lines = existing.splitlines() if existing else []
    remaining = dict(updates)
    out: list[str] = []
    for line in lines:
        stripped = line.strip()
        if not stripped or stripped.startswith("#") or "=" not in line:
            out.append(line)
            continue
        k = line.split("=", 1)[0].strip()
        if k in remaining:
            out.append(f"{k}={remaining.pop(k)}")
        else:
            out.append(line)
    for k, v in remaining.items():
        out.append(f"{k}={v}")
    return "\n".join(out).rstrip("\n") + "\n"


@dataclass(frozen=True)
class ThemePreset:
    theme_id: str
    name_en: str
    name_zh: str
    description_en: str
    description_zh: str
    is_dark: bool
    bg_color: str
    border_color: str
    text_color: str
    highlight_bg: str
    highlight_fg: str
    preedit_color: str
    menu_sep_color: str
    default_font: str = "Noto Sans CJK SC 13"
    border_width: int = 1
    pad_x: int = 10
    pad_y: int = 7

    @property
    def fcitx5_theme_name(self) -> str:
        return f"imedoc-{self.theme_id}"

    def to_dict(self) -> dict[str, Any]:
        return {
            "theme_id": self.theme_id,
            "fcitx5_theme_name": self.fcitx5_theme_name,
            "name_en": self.name_en,
            "name_zh": self.name_zh,
            "description_en": self.description_en,
            "description_zh": self.description_zh,
            "is_dark": self.is_dark,
            "palette": {
                "bg": self.bg_color,
                "border": self.border_color,
                "text": self.text_color,
                "highlight_bg": self.highlight_bg,
                "highlight_fg": self.highlight_fg,
                "preedit": self.preedit_color,
            },
        }


THEMES: dict[str, ThemePreset] = {
    "wechat-light": ThemePreset(
        theme_id="wechat-light",
        name_en="WeChat Clean Light",
        name_zh="微信清爽浅色",
        description_en="Crisp white panel with soft border and WeChat-inspired emerald highlight.",
        description_zh="纯净白底 + 柔和浅灰描边 + 清爽翠绿高亮，明亮桌面耐看首选。",
        is_dark=False,
        bg_color="#ffffff",
        border_color="#e2e8f0",
        text_color="#1e293b",
        highlight_bg="#07c160",
        highlight_fg="#ffffff",
        preedit_color="#07c160",
        menu_sep_color="#e2e8f0",
    ),
    "wechat-dark": ThemePreset(
        theme_id="wechat-dark",
        name_en="WeChat Minimal Dark",
        name_zh="微信极简深色",
        description_en="Low-glare charcoal surface with balanced emerald highlight for dark desktops.",
        description_zh="护眼深炭灰底 + 柔和翠绿高亮，深色模式长时间打字不刺眼。",
        is_dark=True,
        bg_color="#1f2329",
        border_color="#343b46",
        text_color="#e5e7eb",
        highlight_bg="#07c160",
        highlight_fg="#ffffff",
        preedit_color="#34d399",
        menu_sep_color="#343b46",
    ),
    "macos-light": ThemePreset(
        theme_id="macos-light",
        name_en="macOS Clean Light",
        name_zh="macOS 极简白",
        description_en="Soft porcelain background with classic system-blue selected candidate.",
        description_zh="柔白瓷底 + 经典系统蓝选中高亮，干净利落接近原生 macOS 观感。",
        is_dark=False,
        bg_color="#fbfbfd",
        border_color="#d1d5db",
        text_color="#111827",
        highlight_bg="#007aff",
        highlight_fg="#ffffff",
        preedit_color="#007aff",
        menu_sep_color="#e5e7eb",
    ),
    "nord-dark": ThemePreset(
        theme_id="nord-dark",
        name_en="Nord Developer Dark",
        name_zh="Nord 开发者暗夜",
        description_en="Arctic slate palette tuned for VS Code, Cursor, Ghostty, and dark terminals.",
        description_zh="经典 Nord 极地蓝灰配色，完美融入 VS Code / Cursor / Ghostty 暗色主题。",
        is_dark=True,
        bg_color="#2e3440",
        border_color="#4c566a",
        text_color="#eceff4",
        highlight_bg="#5e81ac",
        highlight_fg="#eceff4",
        preedit_color="#88c0d0",
        menu_sep_color="#434c5e",
    ),
    "catppuccin-mocha": ThemePreset(
        theme_id="catppuccin-mocha",
        name_en="Catppuccin Mocha",
        name_zh="Catppuccin 摩卡暗色",
        description_en="Soothing pastel mauve & sapphire accents on deep mocha — beloved on Arch/Hyprland.",
        description_zh="Arch / Hyprland 社区高人气柔光暗色，柔和淡紫与天蓝高亮久看不累。",
        is_dark=True,
        bg_color="#1e1e2e",
        border_color="#45475a",
        text_color="#cdd6f4",
        highlight_bg="#89b4fa",
        highlight_fg="#11111b",
        preedit_color="#cba6f7",
        menu_sep_color="#313244",
    ),
    "solarized-light": ThemePreset(
        theme_id="solarized-light",
        name_en="Solarized Warm Paper",
        name_zh="Solarized 暖纸护眼",
        description_en="Low-contrast warm ivory background with crisp ocean-blue selection for daytime reading.",
        description_zh="经典低眩光暖米白纸感底色 + 沉稳海蓝选中，白天长时间码字极度护眼。",
        is_dark=False,
        bg_color="#fdf6e3",
        border_color="#d8d0be",
        text_color="#586e75",
        highlight_bg="#268bd2",
        highlight_fg="#fdf6e3",
        preedit_color="#268bd2",
        menu_sep_color="#eee8d5",
    ),
}


def render_fcitx5_theme_conf(preset: ThemePreset, font: str | None = None) -> str:
    """Render an authentic Fcitx5 5.0/5.1 ClassicUI theme.conf with zero external asset deps."""
    use_font = (font or preset.default_font).strip()
    return (
        "[Metadata]\n"
        f"Name={preset.name_en}\n"
        f"Name[zh_CN]={preset.name_zh}\n"
        "Version=1\n"
        "Author=imedoc\n"
        f"Description={preset.description_en}\n"
        "ScaleWithDPI=True\n"
        "\n"
        "[InputPanel]\n"
        f"Font={use_font}\n"
        f"NormalColor={preset.text_color}\n"
        f"HighlightCandidateColor={preset.highlight_fg}\n"
        f"HighlightColor={preset.preedit_color}\n"
        f"HighlightBackgroundColor={preset.highlight_bg}\n"
        "FullWidthHighlight=True\n"
        "PageButtonAlignment=Last Candidate\n"
        "\n"
        "[InputPanel/TextMargin]\n"
        f"Left={preset.pad_x}\n"
        f"Right={preset.pad_x}\n"
        f"Top={preset.pad_y}\n"
        f"Bottom={preset.pad_y}\n"
        "\n"
        "[InputPanel/ContentMargin]\n"
        "Left=6\n"
        "Right=6\n"
        "Top=6\n"
        "Bottom=6\n"
        "\n"
        "[InputPanel/Background]\n"
        "Image=\n"
        f"Color={preset.bg_color}\n"
        f"BorderColor={preset.border_color}\n"
        f"BorderWidth={preset.border_width}\n"
        "\n"
        "[InputPanel/Background/Margin]\n"
        "Left=2\n"
        "Right=2\n"
        "Top=2\n"
        "Bottom=2\n"
        "\n"
        "[InputPanel/Highlight]\n"
        "Image=\n"
        f"Color={preset.highlight_bg}\n"
        "\n"
        "[InputPanel/Highlight/Margin]\n"
        f"Left={preset.pad_x}\n"
        f"Right={preset.pad_x}\n"
        "Top=5\n"
        "Bottom=5\n"
        "\n"
        "[InputPanel/PrevPage]\n"
        "Image=\n"
        "\n"
        "[InputPanel/NextPage]\n"
        "Image=\n"
        "\n"
        "[Menu]\n"
        f"NormalColor={preset.text_color}\n"
        f"HighlightCandidateColor={preset.highlight_fg}\n"
        "\n"
        "[Menu/Background]\n"
        "Image=\n"
        f"Color={preset.bg_color}\n"
        f"BorderColor={preset.border_color}\n"
        f"BorderWidth={preset.border_width}\n"
        "\n"
        "[Menu/Background/Margin]\n"
        "Left=2\n"
        "Right=2\n"
        "Top=2\n"
        "Bottom=2\n"
        "\n"
        "[Menu/ContentMargin]\n"
        "Left=4\n"
        "Right=4\n"
        "Top=4\n"
        "Bottom=4\n"
        "\n"
        "[Menu/Highlight]\n"
        "Image=\n"
        f"Color={preset.highlight_bg}\n"
        "\n"
        "[Menu/Highlight/Margin]\n"
        "Left=8\n"
        "Right=8\n"
        "Top=5\n"
        "Bottom=5\n"
        "\n"
        "[Menu/Separator]\n"
        f"Color={preset.menu_sep_color}\n"
        "\n"
        "[Menu/TextMargin]\n"
        "Left=8\n"
        "Right=8\n"
        "Top=5\n"
        "Bottom=5\n"
    )


def plan_theme_actions(
    snapshot: SystemSnapshot,
    theme_id: str,
    *,
    font: str | None = None,
    layout: str | None = None,
    per_screen_dpi: bool | None = None,
) -> tuple[ThemePreset, list[FileFixAction]]:
    """Plan installing a built-in imedoc theme and activating it in Fcitx5 classicui.conf."""
    key = theme_id.strip().lower().removeprefix("imedoc-")
    if key not in THEMES:
        valid = ", ".join(sorted(THEMES))
        raise ValueError(f"Unknown theme '{theme_id}'. Available built-in themes: {valid}")

    preset = THEMES[key]
    actions: list[FileFixAction] = []

    theme_path = snapshot.home_dir / ".local/share/fcitx5/themes" / preset.fcitx5_theme_name / "theme.conf"
    old_theme = theme_path.read_text(encoding="utf-8", errors="replace") if theme_path.is_file() else None
    new_theme = render_fcitx5_theme_conf(preset, font=font)
    if new_theme != old_theme:
        actions.append(
            FileFixAction(
                action_id=f"theme:install:{preset.theme_id}",
                category="fcitx5",
                target_path=theme_path,
                original_content=old_theme,
                new_content=new_theme,
                description_en=f"Install Fcitx5 theme '{preset.fcitx5_theme_name}' ({preset.name_en})",
                description_zh=f"安装 Fcitx5 极简主题「{preset.name_zh}」({preset.fcitx5_theme_name})",
            )
        )

    classicui_path = snapshot.home_dir / ".config/fcitx5/conf/classicui.conf"
    old_ui = classicui_path.read_text(encoding="utf-8", errors="replace") if classicui_path.is_file() else None
    updates: dict[str, str] = {
        "Theme": preset.fcitx5_theme_name,
        "DarkTheme": preset.fcitx5_theme_name,
        "UseAccentColor": "False",
    }
    if per_screen_dpi is not None:
        updates["PerScreenDPI"] = "True" if per_screen_dpi else "False"
    if font:
        updates["Font"] = font.strip()
    if layout == "horizontal":
        updates["Vertical Candidate List"] = "False"
    elif layout == "vertical":
        updates["Vertical Candidate List"] = "True"

    new_ui = _patch_ini_kv(old_ui, updates)
    if new_ui != old_ui:
        actions.append(
            FileFixAction(
                action_id=f"theme:activate:{preset.theme_id}",
                category="fcitx5",
                target_path=classicui_path,
                original_content=old_ui,
                new_content=new_ui,
                description_en=f"Activate theme '{preset.fcitx5_theme_name}' in Fcitx5 classicui.conf",
                description_zh=f"在 Fcitx5 classicui.conf 中启用主题「{preset.name_zh}」",
            )
        )

    return preset, actions
