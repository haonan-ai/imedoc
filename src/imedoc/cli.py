"""Command-line interface for imedoc."""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
from pathlib import Path

from . import __version__
from .backup import create_backup, list_backups, restore_backup, snapshot_gsettings_keys
from .bundle import export_bundle, import_bundle, inspect_bundle, sync_rime_userdb
from .desktop_entry import install_user_desktop_entry, remove_user_desktop_entry
from .dict_import import (
    export_user_dicts,
    import_fcitx5_pinyin_dict,
    list_imported_dicts,
    load_dictionary_file,
    plan_dict_import,
    remove_imported_dict,
)
from .doctor import (
    render_doctor_html,
    render_doctor_markdown,
    render_doctor_report,
    render_doctor_sarif,
    run_diagnostics,
)
from .fixer import apply_fixes, format_diff_preview, plan_fixes, reload_fcitx5_live
from .i18n import detect_lang, t
from .live import collect_live_inspection, render_live_inspection
from .phrases import add_custom_phrase, list_custom_phrases, remove_custom_phrase
from .presets import ENGINES, FRAMEWORKS, PRESETS, RIME_DICT_ALIASES, recommend_preset
from .probe import SystemProbe
from .setup_flow import (
    build_setup_plan,
    execute_setup_plan,
    redeploy_rime_if_available,
    render_setup_plan,
    rime_user_dir,
)
from .status import collect_status, render_status
from .themes import THEMES, plan_theme_actions
from .tuner import (
    ALL_SCHEMA_CHOICES,
    CLOUD_PINYIN_CHOICES,
    CURSOR_NAV_CHOICES,
    HOTKEY_MAP,
    PREEDIT_MODE_CHOICES,
    SHIFT_BEHAVIOR_CHOICES,
    apply_gnome_input_sources,
    plan_ibus_gsettings_tune,
    plan_tune_actions,
    update_rime_dictionary,
)
from .webui import serve_ui, stop_running_ui


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="imedoc",
        description="Linux/Ubuntu CJK IME doctor, smart setup, app compatibility fixer, local Web UI, and lossless rollback CLI.",
    )
    parser.add_argument("--version", action="version", version=f"imedoc {__version__}")
    parser.add_argument(
        "--lang",
        choices=("en", "zh"),
        default=None,
        help="Output language (auto-detected from LANG if omitted).",
    )
    parser.add_argument(
        "--home",
        type=Path,
        default=None,
        help="Override HOME directory (useful for sandboxed testing).",
    )
    parser.add_argument(
        "--session",
        choices=("wayland", "x11"),
        default=None,
        help="Override detected display session type (useful over SSH/TTY).",
    )
    parser.add_argument(
        "--desktop",
        choices=("gnome", "kde", "xfce", "sway", "hyprland"),
        default=None,
        help="Override detected desktop environment.",
    )

    sub = parser.add_subparsers(dest="command", required=True)

    def _add_lang(p: argparse.ArgumentParser) -> None:
        p.add_argument("--lang", choices=("en", "zh"), default=argparse.SUPPRESS, help="Output language (en|zh).")

    # doctor
    p_doc = sub.add_parser("doctor", help="Diagnose IME frameworks, Wayland/X11 env vars, Rime plugins, and apps.")
    _add_lang(p_doc)
    p_doc.add_argument("--json", action="store_true", help="Output structured JSON report.")
    p_doc.add_argument("--markdown", "--md", action="store_true", help="Output GitHub-Flavored Markdown table (for issues/forums).")
    p_doc.add_argument("--html", default="", help="Write a self-contained offline HTML diagnostic report to PATH.")
    p_doc.add_argument(
        "--format",
        choices=("sarif",),
        default="",
        help="Output format (sarif).",
    )

    # status
    p_st = sub.add_parser("status", help="Show a fast one-screen live IME, Rime, theme, phrase, and app status card.")
    _add_lang(p_st)
    p_st.add_argument("--json", action="store_true", help="Output structured status JSON.")

    # live
    p_lv = sub.add_parser(
        "live",
        help="Forensic inspection of live D-Bus IM portal owners, systemd --user session drift, and running GUI apps (/proc).",
    )
    _add_lang(p_lv)
    p_lv.add_argument("--json", action="store_true", help="Output structured forensic JSON.")
    # fix
    p_fix = sub.add_parser("fix", help="Preview or apply safe user-local IME compatibility fixes.")
    _add_lang(p_fix)
    p_fix.add_argument("--dry-run", action="store_true", help="Preview unified diffs without modifying any file.")
    p_fix.add_argument(
        "--framework",
        choices=("fcitx5", "ibus"),
        default=None,
        help="Override detected target IME framework.",
    )
    p_fix.add_argument(
        "--app",
        action="append",
        dest="apps",
        default=None,
        help="Limit app fixes to specific app id(s), e.g. --app vscode --app wechat.",
    )
    p_fix.add_argument("--no-env", action="store_true", help="Skip environment.d / env variable fixes.")
    p_fix.add_argument("--no-autostart", action="store_true", help="Skip Fcitx5 autostart fix.")
    p_fix.add_argument("--no-behavior", action="store_true", help="Keep Fcitx5 per-window English default instead of ActiveByDefault+ShareInputState.")
    p_fix.add_argument("--no-rime", action="store_true", help="Skip Rime schema cursor-navigation compatibility patches.")
    p_fix.add_argument("--no-apps", action="store_true", help="Skip desktop app .desktop override fixes.")

    # restore
    p_res = sub.add_parser("restore", help="List snapshots or losslessly restore a backup created by imedoc.")
    _add_lang(p_res)
    p_res.add_argument("backup_id", nargs="?", default=None, help="Backup snapshot ID or 'latest'.")
    p_res.add_argument("--list", action="store_true", help="List available backup snapshots.")

    # setup
    p_set = sub.add_parser("setup", help="Smart one-stop setup for Linux CJK IME stacks (presets or composable flags).")
    _add_lang(p_set)
    p_set.add_argument(
        "--preset",
        choices=tuple(sorted(PRESETS.keys())),
        default=None,
        help="Choose a specific preset (auto-recommended for your desktop/session if omitted).",
    )
    p_set.add_argument(
        "--framework",
        choices=FRAMEWORKS,
        default=None,
        help="Composable choice: IME framework (fcitx5 | ibus).",
    )
    p_set.add_argument(
        "--engine",
        choices=ENGINES,
        default=None,
        help="Composable choice: input engine (rime | pinyin | mozc | hangul).",
    )
    p_set.add_argument(
        "--dict",
        dest="rime_dict",
        choices=tuple(sorted(RIME_DICT_ALIASES.keys())),
        default=None,
        help="Composable choice for Rime: dictionary/schema family (rime-ice | wanxiang | rime-frost).",
    )
    p_set.add_argument(
        "-i",
        "--interactive",
        action="store_true",
        help="Interactive step-by-step wizard to choose framework + engine + dictionary + full/double pinyin.",
    )
    p_set.add_argument(
        "--mirror",
        default=None,
        help="GitHub mirror prefix for upstream Rime dicts (use 'auto' to auto-probe fastest mirror, or e.g. https://gh-proxy.com).",
    )
    p_set.add_argument("--optional", action="store_true", help="Include optional theme packages.")
    p_set.add_argument(
        "--schema",
        choices=ALL_SCHEMA_CHOICES,
        default=None,
        help="Pin a Rime layout for rime-ice or Wanxiang: full, flypy (xiaohe), zrm, mspy, sogou, abc, jiajia, ziguang, gbpy, wxsp.",
    )
    p_set.add_argument(
        "--with-grammar",
        action="store_true",
        help="Download & enable Wanxiang open grammar model (CC-BY-4.0, ~366 MB) for stronger long-sentence accuracy.",
    )
    p_set.add_argument("--all-schemas", action="store_true", help="Keep all default schemas instead of pinning one schema.")
    p_set.add_argument("--dry-run", action="store_true", help="Show full install plan without running commands.")
    p_set.add_argument("--no-fix", action="store_true", help="Skip automatic user-local profile/env/app fixes after setup.")
    p_set.add_argument("-y", "--yes", action="store_true", help="Execute without interactive confirmation prompt.")

    # tune
    p_tune = sub.add_parser("tune", help="Tune candidate layout, HiDPI/font, page size, Rime schema, or toggle hotkey.")
    _add_lang(p_tune)
    p_tune.add_argument("--layout", choices=("horizontal", "vertical"), default=None, help="Candidate list direction.")
    p_tune.add_argument("--font", default=None, help='Candidate UI font, e.g. "Noto Sans CJK SC 13".')
    p_tune.add_argument("--hidpi", dest="hidpi", action="store_true", default=None, help="Enable PerScreenDPI=True for 2K/4K displays.")
    p_tune.add_argument("--no-hidpi", dest="hidpi", action="store_false", help="Set PerScreenDPI=False.")
    p_tune.add_argument("--theme", default=None, help="Fcitx5 ClassicUI theme name (e.g. default-dark).")
    p_tune.add_argument("--hotkey", choices=tuple(sorted(HOTKEY_MAP.keys())), default=None, help="Set Fcitx5 toggle hotkey (avoids IDE Ctrl+Space conflict).")
    p_tune.add_argument("--page-size", type=int, choices=range(3, 11), metavar="3..10", default=None, help="Rime candidates per page (e.g. 6, 7, or 9).")
    p_tune.add_argument("--schema", choices=ALL_SCHEMA_CHOICES, default=None, help="Switch Rime/Wanxiang layout (full/flypy/zrm/mspy/sogou/abc/jiajia/ziguang/gbpy/wxsp).")
    p_tune.add_argument("--slim-rime-ice", action="store_true", help="Comment out heavy cn_dicts/tencent & cn_dicts/others in rime_ice.dict.yaml (reversible).")
    p_tune.add_argument(
        "--fuzzy",
        default=None,
        help="Configure Rime fuzzy pinyin pairs (e.g. 'south', 'all', 'zh-z,ch-c,sh-s,l-n,an-ang,en-eng,in-ing', or 'none' to clear).",
    )
    p_tune.add_argument(
        "--shift-behavior",
        choices=SHIFT_BEHAVIOR_CHOICES,
        default=None,
        help="Set Rime Left Shift English-switch behavior (commit_code | inline_ascii | clear | noop).",
    )
    p_tune.add_argument(
        "--preedit-mode",
        choices=PREEDIT_MODE_CHOICES,
        default=None,
        help="Set Fcitx5-Rime / Fcitx5-Pinyin embedded preedit mode (none fixes Electron/IDE cursor flicker | composing | preview).",
    )
    p_tune.add_argument(
        "--smart-punctuation",
        dest="smart_punctuation",
        action="store_true",
        default=None,
        help="Auto-use half-width punctuation after numbers/English letters in Fcitx5 (fixes 3.14 -> 3。14).",
    )
    p_tune.add_argument(
        "--no-smart-punctuation",
        dest="smart_punctuation",
        action="store_false",
        help="Disable HalfWidthPuncAfterLetterOrNumber in Fcitx5.",
    )
    p_tune.add_argument(
        "--cloud-pinyin",
        choices=CLOUD_PINYIN_CHOICES,
        default=None,
        help="Configure Fcitx5 Cloud Pinyin (off for privacy | baidu fast in China | google).",
    )
    p_tune.add_argument(
        "--cursor-nav",
        choices=CURSOR_NAV_CHOICES,
        default=None,
        help="Set Rime Left/Right preedit cursor movement (char moves 1 letter at a time | syllable jumps whole syllables).",
    )
    p_tune.add_argument("--dry-run", action="store_true", help="Preview changes without modifying files.")

    # ui
    p_ui = sub.add_parser("ui", help="Launch zero-dependency local Web UI (127.0.0.1) for diagnostics, setup builder, fix, tune, sandbox & restore.")
    p_ui.add_argument("--lang", choices=("en", "zh"), default=argparse.SUPPRESS, help="UI initial language (en|zh).")
    p_ui.add_argument("--port", type=int, default=0, help="Local port on 127.0.0.1 (0 picks an available port automatically).")
    p_ui.add_argument("--no-open", action="store_true", help="Do not auto-open the system web browser.")
    p_ui.add_argument("--stop", action="store_true", help="Stop an existing background `imedoc ui` instance cleanly.")
    p_ui.add_argument("--new-instance", action="store_true", help="Start a fresh UI server instead of reusing an active instance.")

    # desktop-entry
    p_de = sub.add_parser("desktop-entry", help="Install or remove the XDG App Menu shortcut ('imedoc 输入法医生') for launching `imedoc ui`.")
    _add_lang(p_de)
    p_de.add_argument("--remove", action="store_true", help="Remove the user-local desktop launcher and icon.")
    p_de.add_argument("--exec", dest="exec_cmd", default=None, help="Explicit Exec command for the .desktop launcher.")

    # import-dict
    p_imp = sub.add_parser(
        "import-dict",
        help="Losslessly import Sogou (.scel), Baidu (.bdict/.bcd), QQ (.qpyd), or text dictionaries into Rime / Fcitx5 Pinyin.",
    )
    _add_lang(p_imp)
    p_imp.add_argument("file", type=Path, help="Path to .scel/.bdict/.bcd/.qpyd binary dict or UTF-8/GB18030 text dictionary.")
    p_imp.add_argument("--name", default=None, help="Optional table slug (auto-derived from dict metadata/filename).")
    p_imp.add_argument(
        "--mode",
        choices=("dict", "custom-phrase", "fcitx5-pinyin"),
        default="dict",
        help="Import target: Rime .dict.yaml (default), Rime custom_phrase.txt, or Fcitx5 built-in Pinyin binary .dict.",
    )
    p_imp.add_argument("--framework", choices=("fcitx5", "ibus"), default=None, help="Target Rime framework (auto-detected if omitted).")
    p_imp.add_argument("--dry-run", action="store_true", help="Preview parsed entries and diff without modifying files.")

    # export-dict
    p_exp = sub.add_parser(
        "export-dict",
        help="Export user Rime dicts, custom_phrase.txt, and/or Fcitx5 Pinyin .dict files to portable UTF-8 text or Rime YAML.",
    )
    _add_lang(p_exp)
    p_exp.add_argument("output", nargs="?", type=Path, default=None, help="Destination file path (prints to stdout if omitted).")
    p_exp.add_argument(
        "--source",
        choices=("all", "rime", "phrases", "fcitx5-pinyin"),
        default="all",
        help="Which dictionary source(s) to export (default: all).",
    )
    p_exp.add_argument("--format", dest="fmt", choices=("text", "rime-yaml"), default="text", help="Output format (text | rime-yaml).")
    p_exp.add_argument("--framework", choices=("fcitx5", "ibus"), default=None, help="Target Rime framework (auto-detected if omitted).")

    # theme
    p_th = sub.add_parser("theme", help="List or apply built-in minimal Fcitx5 ClassicUI themes (wechat-light/dark, macos-light, nord-dark).")
    _add_lang(p_th)
    p_th.add_argument("theme_id", nargs="?", default=None, help="Theme ID to apply (omit or pass --list to list built-in themes).")
    p_th.add_argument("--list", action="store_true", help="List built-in minimal Fcitx5 themes.")
    p_th.add_argument("--font", default=None, help='Override theme font, e.g. "Noto Sans CJK SC 13".')
    p_th.add_argument("--layout", choices=("horizontal", "vertical"), default=None, help="Candidate list direction.")
    p_th.add_argument("--no-hidpi", dest="hidpi", action="store_false", default=True, help="Disable PerScreenDPI=True.")
    p_th.add_argument("--dry-run", action="store_true", help="Preview diff without modifying files.")
    p_th.add_argument("--json", action="store_true", help="Output built-in themes list as JSON.")

    # bundle
    p_bun = sub.add_parser("bundle", help="Export, inspect, or import a SHA-256 verified cross-machine IME configuration bundle (.tar.gz).")
    _add_lang(p_bun)
    bun_sub = p_bun.add_subparsers(dest="bundle_action", required=True)
    p_bexp = bun_sub.add_parser("export", help="Export personal Fcitx5/Rime configs, themes, custom dicts & app fixes to .tar.gz.")
    _add_lang(p_bexp)
    p_bexp.add_argument("archive", type=Path, help="Destination .tar.gz archive path.")
    p_bexp.add_argument(
        "--sync-rime",
        action="store_true",
        help="Run `rime_dict_manager -s` first to flush Rime learned word frequencies into portable sync/*/*.userdb.txt before bundling.",
    )
    p_binsp = bun_sub.add_parser("inspect", help="Verify SHA-256 integrity and list files inside a bundle archive.")
    _add_lang(p_binsp)
    p_binsp.add_argument("archive", type=Path, help="Bundle .tar.gz archive path.")
    p_bimp = bun_sub.add_parser("import", help="Verify SHA-256 and restore a bundle archive (with automatic backup rollback).")
    _add_lang(p_bimp)
    p_bimp.add_argument("archive", type=Path, help="Bundle .tar.gz archive path.")
    p_bimp.add_argument("--dry-run", action="store_true", help="Verify archive and list target paths without writing files.")

    # dict (manage imported Rime dictionaries)
    p_dict = sub.add_parser("dict", help="List or remove imedoc-imported Rime custom dictionaries.")
    _add_lang(p_dict)
    dict_sub = p_dict.add_subparsers(dest="dict_action", required=True)
    p_dl = dict_sub.add_parser("list", help="List all imported imedoc_*.dict.yaml tables.")
    _add_lang(p_dl)
    p_dl.add_argument("--framework", choices=("fcitx5", "ibus"), default=None)
    p_dl.add_argument("--json", action="store_true")
    p_dr = dict_sub.add_parser("remove", help="Remove an imported dictionary table and rebuild imedoc_merged.dict.yaml (with rollback snapshot).")
    _add_lang(p_dr)
    p_dr.add_argument("slug", help="Dictionary slug (e.g. imedoc_sogou_terms or sogou_terms).")
    p_dr.add_argument("--framework", choices=("fcitx5", "ibus"), default=None)
    p_ds = dict_sub.add_parser("sync", help="Flush Rime LevelDB learned word frequencies into portable sync/*/*.userdb.txt via rime_dict_manager -s.")
    _add_lang(p_ds)
    p_ds.add_argument("--framework", choices=("fcitx5", "ibus"), default=None)
    p_ds.add_argument("--json", action="store_true")

    # phrase (manage Rime custom_phrase.txt shortcuts)
    p_ph = sub.add_parser("phrase", help="Manage quick text-expansion shortcuts in Rime custom_phrase.txt.")
    _add_lang(p_ph)
    ph_sub = p_ph.add_subparsers(dest="phrase_action", required=True)
    p_phl = ph_sub.add_parser("list", help="List personal custom phrases/shortcuts.")
    _add_lang(p_phl)
    p_phl.add_argument("--framework", choices=("fcitx5", "ibus"), default=None)
    p_phl.add_argument("--json", action="store_true")
    p_pha = ph_sub.add_parser("add", help="Add or update a quick shortcut (e.g. `imedoc phrase add yx name@example.com`).")
    _add_lang(p_pha)
    p_pha.add_argument("code", help="ASCII trigger code (e.g. yx, gh, dz).")
    p_pha.add_argument("text", help="Expanded text/phrase.")
    p_pha.add_argument("--weight", type=int, default=100, help="Candidate priority weight (default: 100).")
    p_pha.add_argument("--framework", choices=("fcitx5", "ibus"), default=None)
    p_phr = ph_sub.add_parser("remove", help="Remove a shortcut by code (optionally narrowed by --text).")
    _add_lang(p_phr)
    p_phr.add_argument("code", help="ASCII trigger code to remove.")
    p_phr.add_argument("--text", default=None, help="Optional exact text to remove when a code has multiple entries.")
    p_phr.add_argument("--framework", choices=("fcitx5", "ibus"), default=None)

    # update
    p_upd = sub.add_parser("update", help="Safely update upstream Rime dictionary while preserving user customizations & --slim-rime-ice.")
    p_upd.add_argument("--mirror", default="auto", help="Fallback GitHub mirror when git pull fails ('auto' or mirror URL).")
    p_upd.add_argument("--dry-run", action="store_true", help="Preview update steps without modifying files.")

    # self-update
    p_self = sub.add_parser("self-update", help="Update user-local imedoc installation from GitHub main.")
    p_self.add_argument("--dry-run", action="store_true", help="Show update command without running it.")

    # uninstall
    p_un = sub.add_parser("uninstall", help="Uninstall user-local imedoc binaries (~/.local/bin/imedoc & ~/.local/share/imedoc).")
    p_un.add_argument("--keep-backups", action="store_true", help="Keep backup snapshots under ~/.local/state/imedoc.")
    p_un.add_argument("-y", "--yes", action="store_true", help="Skip confirmation prompt.")

    # presets
    p_pre = sub.add_parser("presets", help="List available CJK IME setup presets.")
    _add_lang(p_pre)
    p_pre.add_argument("--json", action="store_true", help="Output presets as JSON.")

    # apps
    p_apps = sub.add_parser("apps", help="List detected CJK-sensitive desktop apps on this machine.")
    _add_lang(p_apps)
    p_apps.add_argument("--json", action="store_true", help="Output detected apps as JSON.")

    return parser


def _prompt_choice(title: str, options: list[tuple[str, str]], default_idx: int = 0) -> str:
    print(f"\n{title}")
    for i, (_, label) in enumerate(options, start=1):
        mark = " (default)" if i - 1 == default_idx else ""
        print(f"  {i}. {label}{mark}")
    try:
        raw = input(f"Select [1-{len(options)}] (Enter={default_idx + 1}): ").strip()
    except EOFError:
        return options[default_idx][0]
    if not raw:
        return options[default_idx][0]
    if raw.isdigit():
        idx = int(raw) - 1
        if 0 <= idx < len(options):
            return options[idx][0]
    for key, _ in options:
        if raw.lower() == key.lower():
            return key
    return options[default_idx][0]


def _run_interactive_setup_wizard(lang: str, rec_framework: str) -> tuple[str, str, str | None, str | None]:
    fw_default = 0 if rec_framework == "fcitx5" else 1
    fw = _prompt_choice(
        "1) 选择输入法框架：" if lang == "zh" else "1) Choose IME framework:",
        [
            ("fcitx5", "Fcitx5（功能丰富，KDE/X11 首选）" if lang == "zh" else "Fcitx5 (feature-rich, ideal on KDE/X11)"),
            ("ibus", "IBus（Ubuntu GNOME Wayland 原生最稳）" if lang == "zh" else "IBus (GNOME Wayland native)"),
        ],
        default_idx=fw_default,
    )
    eng_opts = [
        ("rime", "Rime（中州韵：可选雾凇 / 万象 / 白霜）" if lang == "zh" else "Rime (rime-ice / Wanxiang / rime-frost)"),
        ("pinyin", "内置拼音（零 YAML 省心版）" if lang == "zh" else "Native Pinyin (zero-YAML)"),
    ]
    if fw == "fcitx5":
        eng_opts.extend(
            [
                ("mozc", "Mozc（日语）" if lang == "zh" else "Mozc (Japanese)"),
                ("hangul", "Hangul（韩语）" if lang == "zh" else "Hangul (Korean)"),
            ]
        )
    eng = _prompt_choice(
        "2) 选择输入引擎：" if lang == "zh" else "2) Choose input engine:",
        eng_opts,
        default_idx=0,
    )
    if eng != "rime":
        return fw, eng, None, None

    rdict = _prompt_choice(
        "3) 选择 Rime 词库方案：" if lang == "zh" else "3) Choose Rime dictionary:",
        [
            ("rime-ice", "雾凇拼音 (iDvel/rime-ice · GPL-3.0)" if lang == "zh" else "rime-ice (GPL-3.0)"),
            ("wanxiang", "万象拼音 (amzxyz/rime_wanxiang · CC-BY-4.0)" if lang == "zh" else "rime_wanxiang / Wanxiang (CC-BY-4.0)"),
            ("rime-frost", "白霜拼音 (gaboolic/rime-frost · GPL-3.0)" if lang == "zh" else "rime-frost (GPL-3.0)"),
        ],
        default_idx=0,
    )
    schema_opts = [
        ("full", "全拼" if lang == "zh" else "Full Pinyin"),
        ("flypy", "小鹤双拼 (flypy)" if lang == "zh" else "Xiaohe Double Pinyin (flypy)"),
        ("zrm", "自然码 (zrm)" if lang == "zh" else "Ziranma Double Pinyin (zrm)"),
        ("mspy", "微软双拼 (mspy)" if lang == "zh" else "Microsoft Double Pinyin (mspy)"),
        ("sogou", "搜狗双拼 (sogou)" if lang == "zh" else "Sogou Double Pinyin (sogou)"),
        ("abc", "智能 ABC (abc)" if lang == "zh" else "ABC Double Pinyin (abc)"),
        ("ziguang", "紫光双拼 (ziguang)" if lang == "zh" else "Ziguang Double Pinyin (ziguang)"),
    ]
    if rdict != "rime-frost":
        schema_opts.insert(6, ("jiajia", "拼音加加 (jiajia)" if lang == "zh" else "Jiajia Double Pinyin (jiajia)"))
    if rdict == "wanxiang":
        schema_opts.extend(
            [
                ("gbpy", "国标双拼 (gbpy)" if lang == "zh" else "GB Double Pinyin (gbpy)"),
                ("wxsp", "万象双拼 (wxsp)" if lang == "zh" else "Wanxiang Double Pinyin (wxsp)"),
            ]
        )
    elif rdict == "rime-frost":
        schema_opts.extend(
            [
                ("wubi86", "白霜五笔86 (wubi86)" if lang == "zh" else "Frost Wubi86 (wubi86)"),
                ("moqi", "白霜墨奇音形 (moqi)" if lang == "zh" else "Frost Moqi (moqi)"),
            ]
        )
    schema = _prompt_choice(
        "4) 选择全拼 / 双拼布局：" if lang == "zh" else "4) Choose Full / Double Pinyin layout:",
        schema_opts,
        default_idx=0,
    )
    return fw, eng, rdict, schema


def cmd_doctor(args: argparse.Namespace, lang: str, probe: SystemProbe) -> int:
    snap = probe.collect()
    findings = run_diagnostics(snap)

    if args.html:
        hp = Path(args.html)
        hp.parent.mkdir(parents=True, exist_ok=True)
        hp.write_text(render_doctor_html(snap, findings, lang=lang), encoding="utf-8")
        print(f"已生成离线 HTML 体检报告：{hp}" if lang == "zh" else f"Wrote offline HTML diagnostic report: {hp}")
        return 0

    if getattr(args, "format", "") == "sarif":
        print(render_doctor_sarif(findings, lang=lang, home_dir=snap.home_dir))
        return 0

    if args.markdown:
        print(render_doctor_markdown(snap, findings, lang=lang))
    else:
        print(render_doctor_report(snap, findings, lang=lang, as_json=args.json))

    has_errors = any(f.severity == "ERROR" for f in findings)
    return 1 if has_errors and not args.json and not args.markdown else 0


def cmd_fix(args: argparse.Namespace, lang: str, probe: SystemProbe) -> int:
    snap = probe.collect()
    only_apps = set(args.apps) if args.apps else None
    actions = plan_fixes(
        snap,
        target_framework=args.framework,
        only_apps=only_apps,
        include_env=not args.no_env,
        include_autostart=not args.no_autostart,
        include_behavior=not args.no_behavior,
        include_apps=not args.no_apps,
        include_rime=not args.no_rime,
    )
    target_fw = args.framework or snap.active_framework
    gnome_changed, gnome_cmd = apply_gnome_input_sources(snap, target_fw, dry_run=True)

    if not actions and not gnome_changed:
        print(t("no_fixes_needed", lang))
        return 0

    if actions:
        print(format_diff_preview(actions, lang=lang))
    if gnome_changed:
        label = "GNOME 输入源同步" if lang == "zh" else "GNOME Input Sources Sync"
        print(f"\n### [gnome:input-sources] {label}\n    $ {gnome_cmd}")

    if args.dry_run:
        print("\n" + t("dry_run_notice", lang))
        return 0

    gs_backup = (
        snapshot_gsettings_keys([("org.gnome.desktop.input-sources", "sources")])
        if gnome_changed
        else None
    )
    if actions or gs_backup:
        backup_id, snap_dir, written = apply_fixes(
            actions,
            home_dir=snap.home_dir,
            gsettings_entries=gs_backup,
        )
        print("\n" + t("backup_created", lang, backup_id=backup_id, path=snap_dir))
        if written:
            print(t("fixes_applied", lang, count=len(written)))
        print(t("restore_hint", lang, backup_id=backup_id))
    if gnome_changed:
        apply_gnome_input_sources(snap, target_fw, dry_run=False)
        msg = f"已同步 GNOME 输入源：{gnome_cmd}" if lang == "zh" else f"Synced GNOME input sources: {gnome_cmd}"
        print(msg)
    return 0


def cmd_restore(args: argparse.Namespace, lang: str, probe: SystemProbe) -> int:
    home = probe.home_dir
    if args.list or args.backup_id is None:
        items = list_backups(home_dir=home)
        if not items:
            print(t("no_backups", lang))
            return 0
        for it in items:
            print(f"  {it['backup_id']}  ({len(it.get('entries', []))} path(s), created {it.get('created_at')})")
        if args.backup_id is None and not args.list:
            hint = "Run `imedoc restore latest` or `imedoc restore <backup_id>` to restore." if lang == "en" else "运行 `imedoc restore latest` 或 `imedoc restore <backup_id>` 执行还原。"
            print("\n" + hint)
        return 0

    try:
        bid, restored = restore_backup(args.backup_id, home_dir=home, reload_runtime=True)
    except (FileNotFoundError, ValueError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    print(t("restore_done", lang, count=len(restored), backup_id=bid))
    for path in restored:
        print(f"  - {path}")
    return 0


def cmd_setup(args: argparse.Namespace, lang: str, probe: SystemProbe) -> int:
    snap = probe.collect()
    framework = args.framework
    engine = args.engine
    rime_dict = args.rime_dict
    schema = args.schema
    preset_id = args.preset

    if args.interactive:
        rec_id = recommend_preset(snap)[0]
        rec_fw = PRESETS[rec_id].framework
        framework, engine, rime_dict, schema = _run_interactive_setup_wizard(lang, rec_fw)
        preset_id = None

    try:
        preset, steps = build_setup_plan(
            snap,
            preset_id=preset_id,
            mirror=args.mirror,
            include_optional=args.optional,
            all_schemas=args.all_schemas,
            schema=schema,
            with_grammar=args.with_grammar,
            framework=framework,
            engine=engine,
            rime_dict=rime_dict,
        )
    except ValueError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    print(render_setup_plan(preset, steps, lang=lang))
    if args.dry_run:
        print("\n" + t("dry_run_notice", lang))
        return 0

    if not steps and args.no_fix:
        return 0

    if steps and not args.yes:
        prompt = "\nProceed with executing these steps? [y/N] " if lang == "en" else "\n确认执行以上安装步骤？[y/N] "
        try:
            ans = input(prompt).strip().lower()
        except EOFError:
            ans = "n"
        if ans not in {"y", "yes"}:
            print("Aborted." if lang == "en" else "已取消。")
            return 0

    pre_targets: list[Path] = []
    gs_keys: list[tuple[str, str]] = []
    for st in steps:
        if st.kind == "im-config":
            pre_targets.append(snap.home_dir / ".xinputrc")
        elif st.kind in {"rime-default-custom", "rime-wanxiang-custom", "rime-grammar-custom"}:
            pre_targets.append(Path(st.command[1]))
        elif st.kind == "gsettings" and len(st.command) >= 4:
            gs_keys.append((st.command[2], st.command[3]))
    if not args.no_fix:
        predicted_fixes = plan_fixes(
            snap,
            target_framework=preset.framework,
            fcitx5_im_name=preset.fcitx5_im_name or None,
        )
        pre_targets.extend(a.target_path for a in predicted_fixes)

    setup_bid = ""
    setup_snap_dir = Path()
    gs_snapshot = snapshot_gsettings_keys(gs_keys)
    if pre_targets or gs_snapshot:
        setup_bid, setup_snap_dir = create_backup(
            pre_targets,
            tag="setup",
            home_dir=snap.home_dir,
            gsettings_entries=gs_snapshot or None,
        )

    if steps:
        try:
            execute_setup_plan(preset, steps, home_dir=snap.home_dir, create_step_backups=False)
        except RuntimeError as exc:
            print(f"Error: {exc}", file=sys.stderr)
            return 1

    if not args.no_fix:
        fresh_snap = probe.collect()
        fix_actions = plan_fixes(
            fresh_snap,
            target_framework=preset.framework,
            fcitx5_im_name=preset.fcitx5_im_name or None,
        )
        if fix_actions:
            already_backed = {str(p) for p in pre_targets}
            extra_unbacked = [a.target_path for a in fix_actions if str(a.target_path) not in already_backed]
            if extra_unbacked or not setup_bid:
                bid, snap_dir, written = apply_fixes(fix_actions, home_dir=fresh_snap.home_dir, tag="setup")
                print("\n" + t("backup_created", lang, backup_id=bid, path=snap_dir))
            else:
                _, _, written = apply_fixes(fix_actions, home_dir=fresh_snap.home_dir, skip_backup=True)
                print("\n" + t("backup_created", lang, backup_id=setup_bid, path=setup_snap_dir))
            print(t("fixes_applied", lang, count=len(written)))
            print(t("restore_hint", lang, backup_id=setup_bid or bid))
        elif setup_bid:
            print("\n" + t("backup_created", lang, backup_id=setup_bid, path=setup_snap_dir))
            print(t("restore_hint", lang, backup_id=setup_bid))

    done_msg = (
        "\nSetup complete! Log out and log back in to start typing right away."
        if lang == "en"
        else "\n全部配置完成！注销并重新登录即可直接开始打字（已自动配好输入法档案、词库预编译与应用兼容）。"
    )
    print(done_msg)
    return 0


def cmd_ui(args: argparse.Namespace, lang: str, probe: SystemProbe) -> int:
    if getattr(args, "stop", False):
        res = stop_running_ui(probe.home_dir)
        if res.get("stopped"):
            msg = (
                f"已停止后台 imedoc 面板（PID {res.get('pid')}）。"
                if lang == "zh"
                else f"Stopped background imedoc UI (PID {res.get('pid')})."
            )
        else:
            msg = (
                "当前没有正在运行的后台 imedoc 面板。"
                if lang == "zh"
                else "No running background imedoc UI instance found."
            )
        print(msg)
        return 0
    return serve_ui(
        probe,
        host="127.0.0.1",
        port=args.port,
        lang=lang,
        open_browser=not args.no_open,
        single_instance=not getattr(args, "new_instance", False),
    )


def cmd_desktop_entry(args: argparse.Namespace, lang: str, probe: SystemProbe) -> int:
    if args.remove:
        removed = remove_user_desktop_entry(home_dir=probe.home_dir)
        if not removed:
            print("未检测到用户态桌面快捷方式。" if lang == "zh" else "No user-local desktop entry found.")
            return 0
        print("已移除桌面菜单快捷方式：" if lang == "zh" else "Removed desktop entry:")
        for p in removed:
            print(f"  - {p}")
        return 0
    desktop_path, icon_path = install_user_desktop_entry(
        home_dir=probe.home_dir,
        exec_cmd=args.exec_cmd,
    )
    if lang == "zh":
        print(f"已安装桌面菜单入口（可在应用菜单搜索「imedoc 输入法医生」一键打开）：\n  - {desktop_path}\n  - {icon_path}")
    else:
        print(f"Installed desktop application launcher:\n  - {desktop_path}\n  - {icon_path}")
    return 0


def cmd_import_dict(args: argparse.Namespace, lang: str, probe: SystemProbe) -> int:
    snap = probe.collect()
    try:
        parsed = load_dictionary_file(args.file)
    except (FileNotFoundError, ValueError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    if args.mode == "fcitx5-pinyin":
        try:
            slug, dest_path, count, bid = import_fcitx5_pinyin_dict(
                snap,
                parsed,
                table_name=args.name,
                dry_run=args.dry_run,
            )
        except (RuntimeError, ValueError) as exc:
            print(f"Error: {exc}", file=sys.stderr)
            return 1
        if args.dry_run:
            print(
                f"解析成功：{parsed.name}（{count} 条有效拼音词条，将编译至 {dest_path}）\n"
                if lang == "zh"
                else f"Parsed: {parsed.name} ({count} entries with pinyin -> {dest_path})\n"
            )
            print(t("dry_run_notice", lang))
            return 0
        reload_fcitx5_live(snap.home_dir, addons={"pinyin"})
        print(
            f"已编译并导入 {count} 条词库至 Fcitx5 内置拼音：{dest_path}（回滚快照：{bid}）"
            if lang == "zh"
            else f"Compiled {count} entries into Fcitx5 Pinyin dict: {dest_path} (backup: {bid})"
        )
        print(t("restore_hint", lang, backup_id=bid))
        return 0

    try:
        slug, actions = plan_dict_import(
            snap,
            parsed,
            table_name=args.name,
            mode=args.mode,
            framework=args.framework,
        )
    except (FileNotFoundError, ValueError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    if lang == "zh":
        print(
            f"解析成功：{parsed.name}（格式：{parsed.source_format}，去重词条：{len(parsed.entries)} 条，目标表：{slug}）"
        )
    else:
        print(
            f"Parsed: {parsed.name} (format={parsed.source_format}, entries={len(parsed.entries)}, table={slug})"
        )
    sample = ", ".join(f"{e.word}({e.pinyin or '-'})" for e in parsed.entries[:5])
    if sample:
        print(("示例词条：" if lang == "zh" else "Sample entries: ") + sample)

    if not actions:
        print(t("no_fixes_needed", lang))
        return 0

    if args.dry_run:
        for a in actions:
            print(f"  - {a.description_zh if lang == 'zh' else a.description_en} -> {a.target_path}")
        print("\n" + t("dry_run_notice", lang))
        return 0

    backup_id, snap_dir, written = apply_fixes(actions, home_dir=snap.home_dir, tag="import-dict")
    print("\n" + t("backup_created", lang, backup_id=backup_id, path=snap_dir))
    print(t("fixes_applied", lang, count=len(written)))
    print(t("restore_hint", lang, backup_id=backup_id))

    fw = args.framework or (snap.active_framework if snap.active_framework in {"fcitx5", "ibus"} else "fcitx5")
    if fw == "ibus":
        redeploy_rime_if_available("ibus", snap.home_dir)
    return 0


def cmd_theme(args: argparse.Namespace, lang: str, probe: SystemProbe) -> int:
    if args.list or not args.theme_id:
        if args.json:
            print(json.dumps([p.to_dict() for p in THEMES.values()], indent=2, ensure_ascii=False))
            return 0
        print("内置 Fcitx5 极简高颜值主题：" if lang == "zh" else "Built-in minimal Fcitx5 ClassicUI themes:")
        for p in THEMES.values():
            title = p.name_zh if lang == "zh" else p.name_en
            desc = p.description_zh if lang == "zh" else p.description_en
            print(f"  {p.theme_id:<17} | {title} — {desc}")
        print(
            "\n使用示例：imedoc theme wechat-light --layout horizontal"
            if lang == "zh"
            else "\nExample: imedoc theme wechat-light --layout horizontal"
        )
        return 0

    snap = probe.collect()
    try:
        preset, actions = plan_theme_actions(
            snap,
            args.theme_id,
            font=args.font,
            layout=args.layout,
            per_screen_dpi=args.hidpi,
        )
    except ValueError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    if not actions:
        print(t("no_fixes_needed", lang))
        return 0

    print(format_diff_preview(actions, lang=lang))
    if args.dry_run:
        print("\n" + t("dry_run_notice", lang))
        return 0

    backup_id, snap_dir, written = apply_fixes(actions, home_dir=snap.home_dir, tag="theme")
    print("\n" + t("backup_created", lang, backup_id=backup_id, path=snap_dir))
    print(t("fixes_applied", lang, count=len(written)))
    print(
        f"已切换 Fcitx5 皮肤为：{preset.name_zh} ({preset.fcitx5_theme_name})"
        if lang == "zh"
        else f"Applied Fcitx5 theme: {preset.name_en} ({preset.fcitx5_theme_name})"
    )
    print(t("restore_hint", lang, backup_id=backup_id))
    return 0


def cmd_bundle(args: argparse.Namespace, lang: str, probe: SystemProbe) -> int:
    action = args.bundle_action
    try:
        if action == "export":
            out_path, entries = export_bundle(
                args.archive,
                home_dir=probe.home_dir,
                sync_rime=bool(getattr(args, "sync_rime", False)),
            )
            total_kb = sum(e.size for e in entries) / 1024.0
            if lang == "zh":
                print(f"已导出跨机输入法配置包：{out_path}（{len(entries)} 个文件，{total_kb:.1f} KB，含 SHA-256 校验清单）")
            else:
                print(f"Exported IME bundle: {out_path} ({len(entries)} file(s), {total_kb:.1f} KB, SHA-256 verified)")
            for e in entries:
                print(f"  - {e.relpath}")
            return 0

        if action == "inspect":
            manifest, verified = inspect_bundle(args.archive)
            print(
                f"校验通过（SHA-256 全匹配）：imedoc v{manifest.get('imedoc_version')} · {len(verified)} 个文件 · 创建于 {manifest.get('created_at')}"
                if lang == "zh"
                else f"Bundle SHA-256 verified: imedoc v{manifest.get('imedoc_version')} | {len(verified)} file(s) | created {manifest.get('created_at')}"
            )
            for rel in sorted(verified):
                print(f"  - {rel}")
            return 0

        if action == "import":
            backup_id, paths = import_bundle(args.archive, home_dir=probe.home_dir, dry_run=args.dry_run)
            if args.dry_run:
                print("校验通过，将写入以下路径：" if lang == "zh" else "Verified bundle; would write:")
                for p in paths:
                    print(f"  - {p}")
                print("\n" + t("dry_run_notice", lang))
                return 0
            print(
                f"已无损导入 {len(paths)} 个配置文件（原机备份快照：{backup_id}，可随时 `imedoc restore {backup_id}` 回滚）"
                if lang == "zh"
                else f"Imported {len(paths)} file(s) safely (pre-import backup: {backup_id}; undo via `imedoc restore {backup_id}`)"
            )
            return 0
    except (FileNotFoundError, ValueError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    return 0


def cmd_presets(args: argparse.Namespace, lang: str, probe: SystemProbe) -> int:
    snap = probe.collect()
    rec_id, rec_en, rec_zh = recommend_preset(snap)
    if args.json:
        print(
            json.dumps(
                {
                    "recommended": rec_id,
                    "composable": {
                        "frameworks": list(FRAMEWORKS),
                        "engines": list(ENGINES),
                        "rime_dicts": ["rime-ice", "wanxiang", "rime-frost"],
                        "schemas": list(ALL_SCHEMA_CHOICES),
                    },
                    "presets": {k: v.to_dict() for k, v in PRESETS.items()},
                },
                indent=2,
                ensure_ascii=False,
            )
        )
        return 0

    print(t("recommended_preset", lang, preset=rec_id, reason=rec_zh if lang == "zh" else rec_en))
    print()
    for pid, p in PRESETS.items():
        mark = " *RECOMMENDED*" if pid == rec_id else ""
        name = p.name_zh if lang == "zh" else p.name_en
        summary = p.summary_zh if lang == "zh" else p.summary_en
        print(f"  {pid:<18} [{p.framework}/{p.language_group}]{mark}")
        print(f"    {name}")
        print(f"    {summary}\n")
    combo_tip = (
        "提示：也支持自由组合参数，例如 `imedoc setup --framework fcitx5 --engine rime --dict wanxiang --schema flypy`，或运行 `imedoc ui` 打开本地可视化界面。"
        if lang == "zh"
        else "Tip: You can also compose flags freely, e.g. `imedoc setup --framework fcitx5 --engine rime --dict wanxiang --schema flypy`, or launch `imedoc ui`."
    )
    print(combo_tip)
    return 0


def cmd_apps(args: argparse.Namespace, lang: str, probe: SystemProbe) -> int:
    snap = probe.collect()
    if args.json:
        print(json.dumps(snap.to_dict()["installed_apps"], indent=2, ensure_ascii=False))
        return 0

    if not snap.installed_apps:
        print("No tracked CJK-sensitive desktop apps found." if lang == "en" else "未检测到常见需适配的桌面应用。")
        return 0

    for app in snap.installed_apps:
        override = "user-override" if app.user_path else "system-default"
        print(f"  {app.app_id:<10} | {app.display_name:<20} | {app.desktop_filename} [{override}]")
    return 0


def cmd_tune(args: argparse.Namespace, lang: str, probe: SystemProbe) -> int:
    snap = probe.collect()
    if all(
        v is None
        for v in (
            args.layout,
            args.font,
            args.hidpi,
            args.theme,
            args.hotkey,
            args.page_size,
            args.schema,
            args.fuzzy,
            args.shift_behavior,
            args.preedit_mode,
            args.smart_punctuation,
            args.cloud_pinyin,
            args.cursor_nav,
        )
    ) and not getattr(args, "slim_rime_ice", False):
        hint = (
            '未指定调优参数。示例：imedoc tune --layout horizontal --hidpi --page-size 7 --hotkey super+space --fuzzy south --shift-behavior commit_code'
            if lang == "zh"
            else 'No tune flags specified. Example: imedoc tune --layout horizontal --hidpi --page-size 7 --hotkey super+space --fuzzy south --shift-behavior commit_code'
        )
        print(hint)
        return 0

    try:
        actions = plan_tune_actions(
            snap,
            layout=args.layout,
            font=args.font,
            per_screen_dpi=args.hidpi,
            theme=args.theme,
            hotkey=args.hotkey,
            page_size=args.page_size,
            schema=args.schema,
            slim_rime_ice=getattr(args, "slim_rime_ice", False),
            fuzzy=args.fuzzy,
            shift_behavior=args.shift_behavior,
            preedit_mode=args.preedit_mode,
            smart_punctuation=args.smart_punctuation,
            cloud_pinyin=args.cloud_pinyin,
            cursor_nav=args.cursor_nav,
        )
        ibus_gs = plan_ibus_gsettings_tune(snap, font=args.font, hotkey=args.hotkey)
    except ValueError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    if snap.active_framework == "ibus" and (args.hidpi is not None or args.theme is not None):
        note = (
            "提示：当前框架为 IBus，HiDPI 缩放与候选框主题直接跟随 GNOME 系统缩放与桌面主题（无需配置 classicui.conf）。"
            if lang == "zh"
            else "Note: On IBus, HiDPI scaling and panel theme automatically follow GNOME system display scaling & desktop theme."
        )
        print(note)

    if not actions and not ibus_gs:
        print(t("no_fixes_needed", lang))
        return 0

    if actions:
        print(format_diff_preview(actions, lang=lang))
    if ibus_gs:
        hdr = "IBus / GNOME gsettings 调优" if lang == "zh" else "IBus / GNOME gsettings Tuning"
        print(f"### [tune:ibus-gsettings] {hdr}")
        for schema_name, key_name, val_str in ibus_gs:
            print(f"    $ gsettings set {schema_name} {key_name} {val_str}")
    if args.dry_run:
        print("\n" + t("dry_run_notice", lang))
        return 0

    gs_backup = snapshot_gsettings_keys([(s, k) for s, k, _ in ibus_gs]) if ibus_gs else None
    backup_id, snap_dir, written = apply_fixes(
        actions,
        home_dir=snap.home_dir,
        tag="tune",
        gsettings_entries=gs_backup,
    )
    if ibus_gs and shutil.which("gsettings"):
        for schema_name, key_name, val_str in ibus_gs:
            subprocess.run(["gsettings", "set", schema_name, key_name, val_str], check=False)
    print("\n" + t("backup_created", lang, backup_id=backup_id, path=snap_dir))
    if written:
        print(t("fixes_applied", lang, count=len(written)))
    print(t("restore_hint", lang, backup_id=backup_id))

    if snap.active_framework == "ibus" and any(a.category == "rime" for a in actions):
        redeploy_rime_if_available("ibus", snap.home_dir)
    return 0


def cmd_update(args: argparse.Namespace, lang: str, probe: SystemProbe) -> int:
    snap = probe.collect()
    fw = snap.active_framework if snap.active_framework in {"fcitx5", "ibus"} else "fcitx5"
    rdir = rime_user_dir(fw, snap.home_dir)
    if not (rdir / ".git").is_dir():
        msg = (
            f"未找到可更新的 Git 管理 Rime 词库目录：{rdir}（请先运行 `imedoc setup`）。"
            if lang == "zh"
            else f"No git-managed Rime dictionary directory found at {rdir} (run `imedoc setup` first)."
        )
        print(msg, file=sys.stderr)
        return 1
    try:
        logs = update_rime_dictionary(
            rdir,
            home_dir=snap.home_dir,
            dry_run=args.dry_run,
            mirror=getattr(args, "mirror", None),
        )
    except (FileNotFoundError, RuntimeError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    for line in logs:
        print(line)
    return 0


def cmd_dict(args: argparse.Namespace, lang: str, probe: SystemProbe) -> int:
    snap = probe.collect()
    if args.dict_action == "list":
        items = list_imported_dicts(snap, framework=args.framework)
        if args.json:
            print(json.dumps(items, indent=2, ensure_ascii=False))
            return 0
        if not items:
            print("尚未导入自定义 Rime 词库。" if lang == "zh" else "No imedoc-imported Rime dictionaries found.")
            return 0
        print("已导入自定义 Rime 词库：" if lang == "zh" else "Imported Rime dictionaries:")
        for it in items:
            print(f"  - {it['slug']} ({it['entries']} entries) {it['source']}")
        return 0

    if args.dict_action == "remove":
        try:
            bid, removed_path = remove_imported_dict(snap, args.slug, framework=args.framework)
        except (FileNotFoundError, ValueError) as exc:
            print(f"Error: {exc}", file=sys.stderr)
            return 1
        fw = args.framework or (snap.active_framework if snap.active_framework in {"fcitx5", "ibus"} else "fcitx5")
        redeploy_rime_if_available(fw, snap.home_dir)
        print(
            f"已移除词库 {removed_path.name}（回滚快照：{bid}，可随时 `imedoc restore {bid}` 恢复）"
            if lang == "zh"
            else f"Removed {removed_path.name} (backup snapshot: {bid})"
        )
        return 0

    if args.dict_action == "sync":
        synced = sync_rime_userdb(home_dir=probe.home_dir, framework=args.framework)
        if args.json:
            print(json.dumps(synced, indent=2, ensure_ascii=False))
            return 0
        if not synced:
            print(
                "未发现可同步的 Rime 个人词频文件（*.userdb.txt）。"
                if lang == "zh"
                else "No portable Rime user frequency dumps (*.userdb.txt) found."
            )
            return 0
        total_entries = sum(int(it["entries"]) for it in synced)
        print(
            f"已同步 Rime 个人打字词频（共 {len(synced)} 个文件，{total_entries} 条学习词频，可直接随 `imedoc bundle export` 跨机迁移）："
            if lang == "zh"
            else f"Synced Rime learned word frequencies ({len(synced)} file(s), {total_entries} entries, ready for `imedoc bundle export`):"
        )
        for it in synced:
            print(f"  - [{it['framework']}] {it['relpath']} ({it['entries']} entries)")
        return 0
    return 0


def cmd_status(args: argparse.Namespace, lang: str, probe: SystemProbe) -> int:
    snap = probe.collect()
    data = collect_status(snap)
    if args.json:
        print(json.dumps(data, indent=2, ensure_ascii=False))
        return 0
    print(render_status(data, lang=lang))
    return 0


def cmd_live(args: argparse.Namespace, lang: str, probe: SystemProbe) -> int:
    snap = probe.collect()
    insp = collect_live_inspection(snap)
    if args.json:
        print(json.dumps(insp.to_dict(lang=lang), indent=2, ensure_ascii=False))
        return 0
    print(render_live_inspection(insp, lang=lang))
    return 0


def cmd_phrase(args: argparse.Namespace, lang: str, probe: SystemProbe) -> int:
    snap = probe.collect()
    fw = getattr(args, "framework", None) or (
        snap.active_framework if snap.active_framework in {"fcitx5", "ibus"} else "fcitx5"
    )
    if args.phrase_action == "list":
        items = list_custom_phrases(snap, framework=fw)
        if args.json:
            print(json.dumps([p.to_dict() for p in items], indent=2, ensure_ascii=False))
            return 0
        if not items:
            print("尚未添加快捷短语。示例：imedoc phrase add yx name@example.com" if lang == "zh" else "No custom phrases yet. Example: imedoc phrase add yx name@example.com")
            return 0
        print("已配置的 Rime 快捷短语：" if lang == "zh" else "Configured Rime custom phrases:")
        for it in items:
            print(f"  {it.code:<14} -> {it.text}  (weight={it.weight})")
        return 0

    try:
        if args.phrase_action == "add":
            bid, path, entry = add_custom_phrase(snap, args.code, args.text, weight=args.weight, framework=fw)
            msg = (
                f"已添加快捷短语：{entry.code} -> {entry.text}（权重 {entry.weight}，文件 {path}，快照：{bid}）"
                if lang == "zh"
                else f"Added shortcut {entry.code} -> {entry.text} (weight={entry.weight}, backup={bid})"
            )
        else:
            bid, path, cnt = remove_custom_phrase(snap, args.code, text=args.text, framework=fw)
            msg = (
                f"已从 {path.name} 移除 {cnt} 条编码为 `{args.code}` 的短语（快照：{bid}）"
                if lang == "zh"
                else f"Removed {cnt} phrase(s) for code '{args.code}' from {path.name} (backup={bid})"
            )
    except (FileNotFoundError, ValueError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    redeploy_rime_if_available(fw, snap.home_dir)
    print(msg)
    return 0


def cmd_export_dict(args: argparse.Namespace, lang: str, probe: SystemProbe) -> int:
    snap = probe.collect()
    try:
        content, count = export_user_dicts(snap, source=args.source, fmt=args.fmt, framework=args.framework)
    except ValueError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    if args.output is None:
        print(content, end="")
        return 0
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(content, encoding="utf-8")
    print(
        f"已导出 {count} 条去重词条至 {args.output}（来源：{args.source}，格式：{args.fmt}）"
        if lang == "zh"
        else f"Exported {count} deduplicated entries to {args.output} (source={args.source}, format={args.fmt})"
    )
    return 0


def cmd_self_update(args: argparse.Namespace, lang: str, probe: SystemProbe) -> int:
    cmd = "curl -fsSL https://raw.githubusercontent.com/haonan-ai/imedoc/main/install.sh | bash"
    if args.dry_run:
        print(f"[DRY RUN] Would run:\n  {cmd}")
        return 0
    proc = subprocess.run(["bash", "-c", cmd], check=False)
    return proc.returncode


def cmd_uninstall(args: argparse.Namespace, lang: str, probe: SystemProbe) -> int:
    home = probe.home_dir
    targets = [
        home / ".local/bin/imedoc",
        home / ".local/share/imedoc",
        home / ".local/share/applications/imedoc.desktop",
        home / ".local/share/icons/hicolor/scalable/apps/imedoc.svg",
    ]
    if not args.keep_backups:
        targets.append(home / ".local/state/imedoc")
    existing = [p for p in targets if p.exists()]
    if not existing:
        print("未检测到用户态安装的 imedoc。" if lang == "zh" else "No user-local imedoc installation found.")
        return 0
    print("将移除以下路径：" if lang == "zh" else "Will remove:")
    for p in existing:
        print(f"  - {p}")
    if not args.yes:
        prompt = "确认卸载？[y/N] " if lang == "zh" else "Proceed with uninstall? [y/N] "
        try:
            ans = input(prompt).strip().lower()
        except EOFError:
            ans = "n"
        if ans not in {"y", "yes"}:
            print("已取消。" if lang == "zh" else "Aborted.")
            return 0
    for p in existing:
        if p.is_dir():
            shutil.rmtree(p)
        else:
            p.unlink()
    print("已卸载 imedoc。" if lang == "zh" else "imedoc uninstalled.")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = _build_parser()
    args = parser.parse_args(argv)
    lang = detect_lang(args.lang)
    probe = SystemProbe(
        home_dir=args.home,
        session_override=args.session,
        desktop_override=args.desktop,
    )

    handlers = {
        "doctor": cmd_doctor,
        "status": cmd_status,
        "live": cmd_live,
        "fix": cmd_fix,
        "restore": cmd_restore,
        "setup": cmd_setup,
        "tune": cmd_tune,
        "ui": cmd_ui,
        "desktop-entry": cmd_desktop_entry,
        "import-dict": cmd_import_dict,
        "export-dict": cmd_export_dict,
        "dict": cmd_dict,
        "phrase": cmd_phrase,
        "theme": cmd_theme,
        "bundle": cmd_bundle,
        "update": cmd_update,
        "self-update": cmd_self_update,
        "uninstall": cmd_uninstall,
        "presets": cmd_presets,
        "apps": cmd_apps,
    }
    return handlers[args.command](args, lang, probe)


if __name__ == "__main__":
    sys.exit(main())
