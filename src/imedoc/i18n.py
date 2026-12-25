"""Bilingual (EN/ZH) messaging helper with locale auto-detection."""

from __future__ import annotations

import os


def detect_lang(explicit: str | None = None) -> str:
    if explicit in {"en", "zh"}:
        return explicit
    for var in ("LC_ALL", "LC_MESSAGES", "LANG"):
        val = os.environ.get(var, "").lower()
        if val.startswith("zh"):
            return "zh"
    return "en"


MESSAGES: dict[str, dict[str, str]] = {
    "banner_doctor": {
        "en": "imedoc — Linux IME Health Report",
        "zh": "imedoc — Linux 输入法健康体检报告",
    },
    "system_summary": {
        "en": "System Summary",
        "zh": "系统环境概览",
    },
    "findings_header": {
        "en": "Diagnostic Findings",
        "zh": "诊断结果",
    },
    "summary_counts": {
        "en": "Summary: {errors} error(s), {warnings} warning(s), {infos} info(s), {oks} ok — {fixable} auto-fixable",
        "zh": "汇总：{errors} 项错误，{warnings} 项警告，{infos} 项提示，{oks} 项正常 — 其中 {fixable} 项支持一键修复",
    },
    "next_run_fix": {
        "en": "Next step: run `imedoc fix --dry-run` to preview safe user-level fixes.",
        "zh": "下一步：运行 `imedoc fix --dry-run` 预览安全的用户态自动修复方案。",
    },
    "all_healthy": {
        "en": "No blocking IME issues detected.",
        "zh": "未检测到阻塞性输入法故障。",
    },
    "no_fixes_needed": {
        "en": "Everything is already up to date — no file changes needed.",
        "zh": "当前配置已是最佳状态，无需任何文件修改。",
    },
    "dry_run_notice": {
        "en": "[DRY RUN] No files were modified. Re-run without --dry-run to apply.",
        "zh": "[预览模式] 未修改任何文件。去掉 --dry-run 即可应用以上修改。",
    },
    "backup_created": {
        "en": "Backup snapshot saved: {backup_id} ({path})",
        "zh": "已保存回滚快照：{backup_id}（{path}）",
    },
    "fixes_applied": {
        "en": "Applied {count} fix(es). Log out and log back in (or restart affected apps) to take effect.",
        "zh": "已成功应用 {count} 项修复。重启相关应用或注销重新登录后生效。",
    },
    "restore_hint": {
        "en": "Need to undo? Run: imedoc restore {backup_id}",
        "zh": "如需无损回滚，运行：imedoc restore {backup_id}",
    },
    "no_backups": {
        "en": "No backup snapshots found.",
        "zh": "未找到任何历史备份快照。",
    },
    "restore_done": {
        "en": "Restored {count} path(s) from snapshot {backup_id}.",
        "zh": "已从快照 {backup_id} 无损还原 {count} 个路径。",
    },
    "recommended_preset": {
        "en": "Recommended preset for this environment: {preset} ({reason})",
        "zh": "针对当前环境的推荐方案：{preset}（{reason}）",
    },
}


def t(key: str, lang: str, **kwargs: object) -> str:
    entry = MESSAGES.get(key, {})
    template = entry.get(lang) or entry.get("en") or key
    return template.format(**kwargs) if kwargs else template
