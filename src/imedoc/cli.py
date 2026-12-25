"""Command-line interface for imedoc."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import __version__
from .backup import list_backups, restore_backup
from .doctor import render_doctor_report, run_diagnostics
from .fixer import apply_fixes, format_diff_preview, plan_fixes
from .i18n import detect_lang, t
from .presets import PRESETS, recommend_preset
from .probe import SystemProbe
from .setup_flow import build_setup_plan, execute_setup_plan, render_setup_plan


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="imedoc",
        description="Linux/Ubuntu CJK IME doctor, smart setup, app compatibility fixer, and lossless rollback CLI.",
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

    # doctor
    p_doc = sub.add_parser("doctor", help="Diagnose IME frameworks, Wayland/X11 env vars, Rime plugins, and apps.")
    p_doc.add_argument("--json", action="store_true", help="Output structured JSON report.")

    # fix
    p_fix = sub.add_parser("fix", help="Preview or apply safe user-local IME compatibility fixes.")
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
    p_fix.add_argument("--no-apps", action="store_true", help="Skip desktop app .desktop override fixes.")

    # restore
    p_res = sub.add_parser("restore", help="List snapshots or losslessly restore a backup created by imedoc.")
    p_res.add_argument("backup_id", nargs="?", default=None, help="Backup snapshot ID or 'latest'.")
    p_res.add_argument("--list", action="store_true", help="List available backup snapshots.")

    # setup
    p_set = sub.add_parser("setup", help="Smart one-stop setup for Ubuntu/Debian CJK IME stacks.")
    p_set.add_argument(
        "--preset",
        choices=tuple(sorted(PRESETS.keys())),
        default=None,
        help="Choose a specific preset (auto-recommended for your desktop/session if omitted).",
    )
    p_set.add_argument(
        "--mirror",
        default=None,
        help="Optional GitHub mirror prefix for upstream Rime dicts (e.g. https://ghfast.top).",
    )
    p_set.add_argument("--optional", action="store_true", help="Include optional theme packages.")
    p_set.add_argument("--all-schemas", action="store_true", help="Keep all rime-ice schemas (T9 & Double Pinyin) instead of pinning Full Pinyin.")
    p_set.add_argument("--dry-run", action="store_true", help="Show full install plan without running commands.")
    p_set.add_argument("--no-fix", action="store_true", help="Skip automatic user-local profile/env/app fixes after setup.")
    p_set.add_argument("-y", "--yes", action="store_true", help="Execute without interactive confirmation prompt.")

    # presets
    p_pre = sub.add_parser("presets", help="List available CJK IME setup presets.")
    p_pre.add_argument("--json", action="store_true", help="Output presets as JSON.")

    # apps
    p_apps = sub.add_parser("apps", help="List detected CJK-sensitive desktop apps on this machine.")
    p_apps.add_argument("--json", action="store_true", help="Output detected apps as JSON.")

    return parser


def cmd_doctor(args: argparse.Namespace, lang: str, probe: SystemProbe) -> int:
    snap = probe.collect()
    findings = run_diagnostics(snap)
    print(render_doctor_report(snap, findings, lang=lang, as_json=args.json))
    has_errors = any(f.severity == "ERROR" for f in findings)
    return 1 if has_errors and not args.json else 0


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
    )
    if not actions:
        print(t("no_fixes_needed", lang))
        return 0

    print(format_diff_preview(actions, lang=lang))
    if args.dry_run:
        print("\n" + t("dry_run_notice", lang))
        return 0

    backup_id, snap_dir, written = apply_fixes(actions, home_dir=snap.home_dir)
    print("\n" + t("backup_created", lang, backup_id=backup_id, path=snap_dir))
    print(t("fixes_applied", lang, count=len(written)))
    print(t("restore_hint", lang, backup_id=backup_id))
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
        bid, restored = restore_backup(args.backup_id, home_dir=home)
    except (FileNotFoundError, ValueError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    print(t("restore_done", lang, count=len(restored), backup_id=bid))
    for path in restored:
        print(f"  - {path}")
    return 0


def cmd_setup(args: argparse.Namespace, lang: str, probe: SystemProbe) -> int:
    snap = probe.collect()
    preset, steps = build_setup_plan(
        snap,
        preset_id=args.preset,
        mirror=args.mirror,
        include_optional=args.optional,
        all_schemas=args.all_schemas,
    )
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

    if steps:
        try:
            execute_setup_plan(preset, steps, home_dir=snap.home_dir)
        except RuntimeError as exc:
            print(f"Error: {exc}", file=sys.stderr)
            return 1

    if not args.no_fix:
        # Re-probe and automatically apply matching profile, autostart, env, and desktop app fixes
        fresh_snap = probe.collect()
        fix_actions = plan_fixes(
            fresh_snap,
            target_framework=preset.framework,
            fcitx5_im_name=preset.fcitx5_im_name or None,
        )
        if fix_actions:
            bid, snap_dir, written = apply_fixes(fix_actions, home_dir=fresh_snap.home_dir)
            print("\n" + t("backup_created", lang, backup_id=bid, path=snap_dir))
            print(t("fixes_applied", lang, count=len(written)))
            print(t("restore_hint", lang, backup_id=bid))

    done_msg = (
        "\nSetup complete! Log out and log back in to start typing right away."
        if lang == "en"
        else "\n全部配置完成！注销并重新登录即可直接开始打字（已自动配好输入法档案、词库预编译与应用兼容）。"
    )
    print(done_msg)
    return 0


def cmd_presets(args: argparse.Namespace, lang: str, probe: SystemProbe) -> int:
    snap = probe.collect()
    rec_id, rec_en, rec_zh = recommend_preset(snap)
    if args.json:
        print(
            json.dumps(
                {
                    "recommended": rec_id,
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
        "fix": cmd_fix,
        "restore": cmd_restore,
        "setup": cmd_setup,
        "presets": cmd_presets,
        "apps": cmd_apps,
    }
    return handlers[args.command](args, lang, probe)


if __name__ == "__main__":
    sys.exit(main())
