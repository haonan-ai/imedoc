"""Zero-dependency, strict-CSP, CSRF-protected local Web UI for `imedoc ui`."""

from __future__ import annotations

import base64
import hmac
import importlib.resources
import json
import os
import secrets
import shlex
import shutil
import signal
import subprocess
import tempfile
import threading
import time
import urllib.error
import urllib.request
import webbrowser
from datetime import datetime, timezone
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

from . import __version__
from .backup import list_backups, restore_backup, snapshot_gsettings_keys
from .bundle import export_bundle, import_bundle, inspect_bundle, sync_rime_userdb
from .desktop_entry import (
    IMEDOC_ICON_SVG,
    install_user_desktop_entry,
    is_desktop_entry_installed,
    remove_user_desktop_entry,
)
from .dict_import import (
    export_user_dicts,
    import_fcitx5_pinyin_dict,
    list_imported_dicts,
    parse_dictionary_bytes,
    parse_text_dict,
    plan_dict_import,
    remove_imported_dict,
)
from .doctor import render_doctor_html, run_diagnostics
from .fixer import apply_fixes, format_diff_preview, plan_fixes, reload_fcitx5_live
from .job_runner import SetupJobManager, has_gui_pkexec
from .live import collect_live_inspection
from .phrases import add_custom_phrase, list_custom_phrases, remove_custom_phrase
from .presets import recommend_preset
from .probe import SystemProbe
from .setup_flow import (
    build_setup_plan,
    probe_best_mirror,
    redeploy_rime_if_available,
    render_setup_plan,
    rime_user_dir,
)
from .status import collect_status
from .themes import THEMES, plan_theme_actions
from .tuner import (
    apply_gnome_input_sources,
    plan_ibus_gsettings_tune,
    plan_tune_actions,
    update_rime_dictionary,
)

FAVICON_DATA_URI = "data:image/svg+xml;base64," + base64.b64encode(IMEDOC_ICON_SVG.encode("utf-8")).decode("ascii")

CSP_HEADER = (
    "default-src 'none'; "
    "style-src 'unsafe-inline'; "
    "script-src 'unsafe-inline'; "
    "connect-src 'self'; "
    "img-src 'self' data:; "
    "base-uri 'none'; "
    "form-action 'self'"
)


_APP_SUBLABELS: dict[str, tuple[str, str]] = {
    "wps-office-et.desktop": ("表格 (ET)", "Spreadsheets (ET)"),
    "wps-office-pdf.desktop": ("PDF 阅读器", "PDF"),
    "wps-office-wpp.desktop": ("演示 (WPP)", "Presentation (WPP)"),
    "wps-office-wps.desktop": ("文字 (WPS)", "Writer (WPS)"),
    "wps-office-prometheus.desktop": ("综合主入口", "Main Launcher"),
}


def _format_app_label(display_name: str, desktop_filename: str, req_lang: str) -> str:
    sub = _APP_SUBLABELS.get(desktop_filename.lower())
    if sub:
        return f"{display_name} · {sub[0] if req_lang == 'zh' else sub[1]}"
    return display_name


def _load_ui_asset(filename: str) -> str:
    """Read a packaged static UI asset cleanly across wheel, sdist, .deb, install.sh, and .pyz zipapp."""
    pkg = importlib.resources.files("imedoc.ui_assets")
    return pkg.joinpath(filename).read_text(encoding="utf-8")


def _build_cli_command(payload: dict[str, Any]) -> str:
    parts = ["imedoc", "setup"]
    fw = str(payload.get("framework") or "").strip()
    eng = str(payload.get("engine") or "").strip()
    rdict = str(payload.get("rime_dict") or "").strip()
    schema = str(payload.get("schema") or "").strip()
    mirror = str(payload.get("mirror") or "").strip()
    if fw:
        parts.extend(["--framework", fw])
    if eng:
        parts.extend(["--engine", eng])
    if eng == "rime" and rdict:
        parts.extend(["--dict", rdict])
    if eng == "rime" and schema:
        parts.extend(["--schema", schema])
    if eng == "rime" and payload.get("with_grammar"):
        parts.append("--with-grammar")
    if mirror:
        parts.extend(["--mirror", mirror])
    return " ".join(shlex.quote(p) for p in parts)


def render_ui_html(token: str, lang: str = "zh") -> str:
    """Assemble the self-contained offline local Web UI HTML from packaged ui_assets."""
    init_lang = "zh" if lang == "zh" else "en"
    template = _load_ui_asset("index.html")
    css = _load_ui_asset("styles.css")
    js = _load_ui_asset("app.js")
    return (
        template.replace("__INIT_LANG__", init_lang)
        .replace("__CSP_HEADER__", CSP_HEADER)
        .replace("__FAVICON_DATA_URI__", FAVICON_DATA_URI)
        .replace("__VERSION__", __version__)
        .replace("__CSRF_TOKEN__", token)
        .replace("__INLINE_CSS__", css)
        .replace("__INLINE_JS__", js)
    )


def create_ui_server(
    probe: SystemProbe,
    *,
    host: str = "127.0.0.1",
    port: int = 0,
    lang: str = "zh",
    job_manager: SetupJobManager | None = None,
) -> tuple[ThreadingHTTPServer, str]:
    """Create a loopback-only HTTP server and return (server, csrf_token)."""
    if host not in {"127.0.0.1", "localhost", "::1"}:
        raise ValueError(f"Refusing to bind imedoc ui to non-loopback host '{host}'. Use 127.0.0.1.")
    token = secrets.token_urlsafe(24)
    html_bytes = render_ui_html(token, lang=lang).encode("utf-8")
    jobs = job_manager or SetupJobManager()

    class ImedocUIHandler(BaseHTTPRequestHandler):
        def log_message(self, format: str, *args: Any) -> None:
            return

        def _send_headers(self, status: int, content_type: str, length: int) -> None:
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(length))
            self.send_header("Content-Security-Policy", CSP_HEADER)
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("X-Frame-Options", "DENY")
            self.send_header("Cache-Control", "no-store")
            self.end_headers()

        def _safe_write(self, data: bytes) -> None:
            try:
                self.wfile.write(data)
            except (BrokenPipeError, ConnectionResetError):
                pass

        def _send_json(self, status: int, data: dict[str, Any]) -> None:
            body = json.dumps(data, ensure_ascii=False).encode("utf-8")
            self._send_headers(status, "application/json; charset=utf-8", len(body))
            self._safe_write(body)

        def _check_csrf(self) -> bool:
            got = self.headers.get("X-Imedoc-Token", "")
            return bool(got) and hmac.compare_digest(got, token)

        def _read_json_body(self, max_bytes: int = 65536) -> dict[str, Any]:
            raw_len = int(self.headers.get("Content-Length") or "0")
            if raw_len <= 0 or raw_len > max_bytes:
                return {}
            raw = self.rfile.read(raw_len)
            parsed = json.loads(raw.decode("utf-8"))
            return parsed if isinstance(parsed, dict) else {}

        def do_GET(self) -> None:
            path, _, query = self.path.partition("?")
            req_lang = "en" if "lang=en" in query else ("zh" if "lang=zh" in query else lang)
            if path == "/favicon.ico":
                self._send_headers(HTTPStatus.NO_CONTENT, "image/x-icon", 0)
                return
            if path == "/":
                self._send_headers(HTTPStatus.OK, "text/html; charset=utf-8", len(html_bytes))
                self._safe_write(html_bytes)
                return
            if path == "/api/health":
                self._send_json(
                    HTTPStatus.OK,
                    {
                        "ok": True,
                        "app": "imedoc",
                        "version": __version__,
                        "pid": os.getpid(),
                        "home_dir": str(probe.home_dir),
                    },
                )
                return
            if path == "/api/status":
                snap = probe.collect()
                self._send_json(HTTPStatus.OK, collect_status(snap, probe_live=True))
                return
            if path == "/api/live":
                snap = probe.collect()
                self._send_json(HTTPStatus.OK, collect_live_inspection(snap).to_dict(lang=req_lang))
                return
            if path == "/api/apps":
                snap = probe.collect()
                pending_actions = plan_fixes(
                    snap,
                    include_env=False,
                    include_autostart=False,
                    include_profile=False,
                    include_behavior=False,
                    include_daemon=False,
                    include_rime=False,
                )
                pending_by_fname = {a.target_path.name: a for a in pending_actions}
                rows = []
                for a in snap.installed_apps:
                    act = pending_by_fname.get(a.desktop_filename)
                    rows.append(
                        {
                            "app_id": a.app_id,
                            "display_name": _format_app_label(a.display_name, a.desktop_filename, req_lang),
                            "category": a.category,
                            "desktop_filename": a.desktop_filename,
                            "is_snap": a.is_snap,
                            "snap_confinement": a.snap_confinement,
                            "overridden": a.user_path is not None,
                            "needs_fix": act is not None,
                            "reason": (act.description_zh if req_lang == "zh" else act.description_en) if act is not None else "",
                        }
                    )
                self._send_json(HTTPStatus.OK, {"apps": rows})
                return
            if path == "/api/doctor":
                snap = probe.collect()
                findings = run_diagnostics(snap)
                rec_id, _, _ = recommend_preset(snap)
                fix_actions = plan_fixes(snap)
                gnome_changed, _ = apply_gnome_input_sources(snap, snap.active_framework, dry_run=True)
                self._send_json(
                    HTTPStatus.OK,
                    {
                        "version": __version__,
                        "recommended": rec_id,
                        "fix_action_count": len(fix_actions) + (1 if gnome_changed else 0),
                        "desktop_entry_installed": is_desktop_entry_installed(home_dir=probe.home_dir),
                        "gui_pkexec_available": has_gui_pkexec(),
                        "snapshot": snap.to_dict(),
                        "findings": [f.to_dict(lang=req_lang) for f in findings],
                    },
                )
                return
            if path.startswith("/api/setup/job/"):
                jid = path[len("/api/setup/job/") :].strip("/")
                job_dict = jobs.get_job(jid)
                if job_dict is None:
                    self._send_json(HTTPStatus.NOT_FOUND, {"error": f"Unknown job: {jid}"})
                    return
                self._send_json(HTTPStatus.OK, job_dict)
                return
            if path == "/api/doctor.html":
                snap = probe.collect()
                findings = run_diagnostics(snap)
                doc_bytes = render_doctor_html(snap, findings, lang=req_lang).encode("utf-8")
                self._send_headers(HTTPStatus.OK, "text/html; charset=utf-8", len(doc_bytes))
                self.wfile.write(doc_bytes)
                return
            if path == "/api/themes":
                self._send_json(HTTPStatus.OK, {"themes": [p.to_dict() for p in THEMES.values()]})
                return
            if path == "/api/dict/list":
                snap = probe.collect()
                self._send_json(HTTPStatus.OK, {"dicts": list_imported_dicts(snap)})
                return
            if path == "/api/phrases":
                snap = probe.collect()
                self._send_json(HTTPStatus.OK, {"phrases": [p.to_dict() for p in list_custom_phrases(snap)]})
                return
            if path == "/api/backups":
                items = list_backups(home_dir=probe.home_dir)
                self._send_json(
                    HTTPStatus.OK,
                    {
                        "backups": [
                            {
                                "backup_id": it.get("backup_id", ""),
                                "created_at": it.get("created_at", ""),
                                "entry_count": len(it.get("entries", [])),
                            }
                            for it in items
                        ]
                    },
                )
                return
            self._send_json(HTTPStatus.NOT_FOUND, {"error": "Not found"})

        def do_POST(self) -> None:
            if not self._check_csrf():
                self._send_json(HTTPStatus.FORBIDDEN, {"error": "Missing or invalid X-Imedoc-Token"})
                return
            path = self.path.partition("?")[0]
            try:
                large_limit = path in {"/api/dict/import", "/api/bundle/import"}
                body = self._read_json_body(max_bytes=8 * 1024 * 1024 if large_limit else 65536)
            except (ValueError, UnicodeDecodeError) as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"error": f"Invalid JSON: {exc}"})
                return

            req_lang = "en" if body.get("lang") == "en" else lang

            if path == "/api/setup/start":
                try:
                    job, _ = jobs.start_setup_job(
                        probe,
                        framework=body.get("framework") or None,
                        engine=body.get("engine") or None,
                        rime_dict=body.get("rime_dict") or None,
                        schema=body.get("schema") or None,
                        mirror=body.get("mirror") or None,
                        with_grammar=bool(body.get("with_grammar")),
                        apply_post_fix=bool(body.get("apply_post_fix", True)),
                        lang=req_lang,
                    )
                except RuntimeError as exc:
                    self._send_json(HTTPStatus.CONFLICT, {"error": str(exc)})
                    return
                except (PermissionError, ValueError) as exc:
                    self._send_json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})
                    return
                self._send_json(HTTPStatus.OK, {"job_id": job.job_id, "job": job.to_dict()})
                return

            if path.startswith("/api/setup/cancel/"):
                jid = path[len("/api/setup/cancel/") :].strip("/")
                ok = jobs.cancel_job(jid)
                self._send_json(HTTPStatus.OK if ok else HTTPStatus.NOT_FOUND, {"cancelled": ok, "job_id": jid})
                return

            if path == "/api/bundle/export":
                sync_rime = bool(body.get("sync_rime"))
                with tempfile.TemporaryDirectory() as td:
                    out_file = Path(td) / "imedoc-bundle.tar.gz"
                    try:
                        _, entries = export_bundle(out_file, home_dir=probe.home_dir, sync_rime=sync_rime)
                    except ValueError as exc:
                        self._send_json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})
                        return
                    raw = out_file.read_bytes()
                ts = datetime.now(timezone.utc).strftime("%Y%m%d")
                self._send_json(
                    HTTPStatus.OK,
                    {
                        "filename": f"imedoc-bundle-{ts}.tar.gz",
                        "file_count": len(entries),
                        "files": [e.relpath for e in entries],
                        "archive_b64": base64.b64encode(raw).decode("ascii"),
                        "message": f"已打包 {len(entries)} 个个人配置文件（{len(raw) / 1024.0:.1f} KB，含 SHA-256 清单）",
                    },
                )
                return

            if path == "/api/bundle/import":
                b64 = str(body.get("archive_b64") or "").strip()
                dry_run = bool(body.get("dry_run"))
                if not b64:
                    self._send_json(HTTPStatus.BAD_REQUEST, {"error": "archive_b64 is required"})
                    return
                try:
                    raw = base64.b64decode(b64)
                except ValueError as exc:
                    self._send_json(HTTPStatus.BAD_REQUEST, {"error": f"Invalid base64: {exc}"})
                    return
                with tempfile.TemporaryDirectory() as td:
                    arc = Path(td) / "upload.tar.gz"
                    arc.write_bytes(raw)
                    try:
                        manifest, verified = inspect_bundle(arc)
                        if dry_run:
                            self._send_json(
                                HTTPStatus.OK,
                                {
                                    "dry_run": True,
                                    "file_count": len(verified),
                                    "files": sorted(verified),
                                    "message": f"SHA-256 校验通过（imedoc v{manifest.get('imedoc_version')}，共 {len(verified)} 个文件）",
                                },
                            )
                            return
                        bid, written = import_bundle(arc, home_dir=probe.home_dir, dry_run=False, reload_runtime=True)
                    except (FileNotFoundError, ValueError) as exc:
                        self._send_json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})
                        return
                self._send_json(
                    HTTPStatus.OK,
                    {
                        "dry_run": False,
                        "backup_id": bid,
                        "file_count": len(written),
                        "files": [str(p) for p in written],
                        "message": f"已无损导入 {len(written)} 个配置文件（原机快照：{bid}）",
                    },
                )
                return

            if path == "/api/theme/apply":
                snap = probe.collect()
                theme_id = str(body.get("theme_id") or "").strip()
                try:
                    preset, actions = plan_theme_actions(
                        snap,
                        theme_id,
                        font=(body.get("font") or None),
                        layout=(body.get("layout") or None),
                    )
                except ValueError as exc:
                    self._send_json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})
                    return
                if not actions:
                    self._send_json(HTTPStatus.OK, {"theme_id": preset.theme_id, "message": f"皮肤「{preset.name_zh}」已处于启用状态。"})
                    return
                bid, _, written = apply_fixes(actions, home_dir=snap.home_dir, tag="theme")
                self._send_json(
                    HTTPStatus.OK,
                    {
                        "theme_id": preset.theme_id,
                        "backup_id": bid,
                        "written_count": len(written),
                        "message": f"已应用皮肤「{preset.name_zh}」({preset.fcitx5_theme_name})，快照：{bid}",
                    },
                )
                return

            if path == "/api/apps/fix":
                snap = probe.collect()
                app_id = str(body.get("app_id") or "").strip()
                if not app_id:
                    self._send_json(HTTPStatus.BAD_REQUEST, {"error": "app_id is required"})
                    return
                actions = plan_fixes(
                    snap,
                    include_env=False,
                    include_autostart=False,
                    include_profile=False,
                    include_behavior=False,
                    include_daemon=False,
                    include_rime=False,
                    only_apps={app_id},
                )
                if not actions:
                    self._send_json(HTTPStatus.OK, {"written_count": 0, "message": f"{app_id} 已适配，无需修复。"})
                    return
                bid, _, written = apply_fixes(actions, home_dir=snap.home_dir, tag=f"fix-{app_id}")
                self._send_json(
                    HTTPStatus.OK,
                    {
                        "app_id": app_id,
                        "backup_id": bid,
                        "written_count": len(written),
                        "message": f"已修复 {app_id}（{len(written)} 项覆盖，回滚快照：{bid}）",
                    },
                )
                return

            if path == "/api/dict/update":
                snap = probe.collect()
                fw = snap.active_framework if snap.active_framework in {"fcitx5", "ibus"} else "fcitx5"
                rdir = rime_user_dir(fw, snap.home_dir)
                if not (rdir / ".git").is_dir():
                    self._send_json(
                        HTTPStatus.BAD_REQUEST,
                        {"error": f"未找到 Git 管理的 Rime 词库目录：{rdir}（请先安装雾凇/万象/白霜词库）。"},
                    )
                    return
                try:
                    logs = update_rime_dictionary(
                        rdir,
                        home_dir=snap.home_dir,
                        mirror=(body.get("mirror") or "auto"),
                    )
                except (FileNotFoundError, RuntimeError) as exc:
                    self._send_json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})
                    return
                self._send_json(
                    HTTPStatus.OK,
                    {"logs": logs, "message": logs[-1] if logs else "Rime 词库已更新。"},
                )
                return

            if path == "/api/dict/sync":
                synced = sync_rime_userdb(home_dir=probe.home_dir)
                total = sum(int(it["entries"]) for it in synced)
                self._send_json(
                    HTTPStatus.OK,
                    {
                        "synced": synced,
                        "total_entries": total,
                        "message": (
                            f"已无锁同步 {len(synced)} 个 Rime 词频文件（共 {total} 条学习词频）"
                            if synced
                            else "未发现可同步的 Rime 个人词频文件。"
                        ),
                    },
                )
                return

            if path == "/api/dict/export":
                snap = probe.collect()
                source = str(body.get("source") or "all").strip()
                fmt = str(body.get("format") or "text").strip()
                try:
                    content, count = export_user_dicts(snap, source=source, fmt=fmt)
                except ValueError as exc:
                    self._send_json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})
                    return
                if count == 0:
                    self._send_json(HTTPStatus.BAD_REQUEST, {"error": "当前没有可导出的个人自定义词条或短语。"})
                    return
                ext = "dict.yaml" if fmt == "rime-yaml" else "txt"
                ts = datetime.now(timezone.utc).strftime("%Y%m%d")
                self._send_json(
                    HTTPStatus.OK,
                    {
                        "filename": f"imedoc-my-words-{ts}.{ext}",
                        "entry_count": count,
                        "content": content,
                    },
                )
                return

            if path == "/api/phrases/add":
                snap = probe.collect()
                code = str(body.get("code") or "").strip()
                text = str(body.get("text") or "").strip()
                try:
                    weight = int(body.get("weight") or 100)
                    bid, _, entry = add_custom_phrase(snap, code, text, weight=weight)
                except (TypeError, ValueError) as exc:
                    self._send_json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})
                    return
                redeploy_rime_if_available(snap.active_framework, snap.home_dir)
                self._send_json(
                    HTTPStatus.OK,
                    {
                        "phrase": entry.to_dict(),
                        "backup_id": bid,
                        "message": f"已添加短语：{entry.code} → {entry.text}（快照：{bid}）",
                    },
                )
                return

            if path == "/api/phrases/remove":
                snap = probe.collect()
                code = str(body.get("code") or "").strip()
                text = body.get("text")
                try:
                    bid, _, cnt = remove_custom_phrase(snap, code, text=str(text) if text else None)
                except (FileNotFoundError, ValueError) as exc:
                    self._send_json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})
                    return
                redeploy_rime_if_available(snap.active_framework, snap.home_dir)
                self._send_json(
                    HTTPStatus.OK,
                    {"removed_count": cnt, "backup_id": bid, "message": f"已移除 {cnt} 条短语（快照：{bid}）"},
                )
                return

            if path == "/api/dict/remove":
                snap = probe.collect()
                slug = str(body.get("slug") or "").strip()
                if not slug:
                    self._send_json(HTTPStatus.BAD_REQUEST, {"error": "slug is required"})
                    return
                try:
                    bid, removed_path = remove_imported_dict(snap, slug)
                except (FileNotFoundError, ValueError) as exc:
                    self._send_json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})
                    return
                redeploy_rime_if_available(snap.active_framework, snap.home_dir)
                self._send_json(
                    HTTPStatus.OK,
                    {
                        "removed": removed_path.name,
                        "backup_id": bid,
                        "message": f"已移除词库 {removed_path.name}（回滚快照：{bid}）",
                    },
                )
                return

            if path == "/api/dict/import":
                snap = probe.collect()
                mode = str(body.get("mode") or "dict").strip()
                name = str(body.get("name") or "").strip() or "user_import"
                dry_run = bool(body.get("dry_run"))
                try:
                    if body.get("file_b64"):
                        raw_bytes = base64.b64decode(str(body["file_b64"]))
                        fname = str(body.get("filename") or "")
                        parsed = parse_dictionary_bytes(raw_bytes, filename=fname, fallback_name=name)
                    else:
                        text_in = str(body.get("text") or "")
                        parsed = parse_text_dict(text_in, name=name)
                    samples = [{"word": e.word, "pinyin": e.pinyin, "weight": e.weight} for e in parsed.entries[:25]]
                    if mode == "fcitx5-pinyin":
                        slug, dest_path, count, bid = import_fcitx5_pinyin_dict(
                            snap, parsed, table_name=name, dry_run=dry_run
                        )
                        if not dry_run:
                            reload_fcitx5_live(snap.home_dir, addons={"pinyin"})
                        self._send_json(
                            HTTPStatus.OK,
                            {
                                "table_name": slug,
                                "target": "fcitx5-pinyin",
                                "entry_count": count,
                                "source_format": parsed.source_format,
                                "backup_id": bid,
                                "dest_path": str(dest_path),
                                "samples": samples,
                                "message": (
                                    f"解析预览：{count} 条有效拼音词条（将编译至 Fcitx5 拼音 {dest_path.name}）"
                                    if dry_run
                                    else f"已编译导入 {count} 条词库至 Fcitx5 内置拼音 {dest_path.name}（快照：{bid}）"
                                ),
                            },
                        )
                        return
                    slug, actions = plan_dict_import(snap, parsed, table_name=name, mode=mode)
                except (RuntimeError, ValueError) as exc:
                    self._send_json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})
                    return

                if dry_run or not actions:
                    self._send_json(
                        HTTPStatus.OK,
                        {
                            "table_name": slug,
                            "entry_count": len(parsed.entries),
                            "source_format": parsed.source_format,
                            "samples": samples,
                            "message": f"解析预览：{len(parsed.entries)} 条去重词条（格式 {parsed.source_format} -> {slug}）",
                        },
                    )
                    return

                bid, _, written = apply_fixes(actions, home_dir=snap.home_dir, tag="import-dict")
                if snap.active_framework == "ibus":
                    redeploy_rime_if_available("ibus", snap.home_dir)
                self._send_json(
                    HTTPStatus.OK,
                    {
                        "table_name": slug,
                        "entry_count": len(parsed.entries),
                        "source_format": parsed.source_format,
                        "backup_id": bid,
                        "written_count": len(written),
                        "samples": samples,
                        "message": f"已导入 {len(parsed.entries)} 条词库至 {slug}（快照：{bid}）",
                    },
                )
                return

            if path == "/api/desktop-entry":
                action = str(body.get("action") or "install").strip().lower()
                if action == "remove":
                    removed = remove_user_desktop_entry(home_dir=probe.home_dir, refresh_cache=False)
                    self._send_json(
                        HTTPStatus.OK,
                        {
                            "installed": is_desktop_entry_installed(home_dir=probe.home_dir),
                            "removed": [str(p) for p in removed],
                        },
                    )
                    return
                desktop_path, icon_path = install_user_desktop_entry(home_dir=probe.home_dir, refresh_cache=False)
                self._send_json(
                    HTTPStatus.OK,
                    {
                        "installed": True,
                        "desktop_path": str(desktop_path),
                        "icon_path": str(icon_path),
                    },
                )
                return

            if path == "/api/mirror/probe":
                best_mirror, probe_results = probe_best_mirror(timeout=3.0)
                self._send_json(
                    HTTPStatus.OK,
                    {
                        "best_mirror": best_mirror or "",
                        "results": [
                            {"mirror": m, "ok": ok, "latency_ms": ms}
                            for m, ok, ms in probe_results
                        ],
                    },
                )
                return

            if path == "/api/setup/plan":
                snap = probe.collect()
                try:
                    preset, steps = build_setup_plan(
                        snap,
                        framework=body.get("framework") or None,
                        engine=body.get("engine") or None,
                        rime_dict=(body.get("rime_dict") or None) if (body.get("engine") or "rime") == "rime" else None,
                        schema=(body.get("schema") or None) if (body.get("engine") or "rime") == "rime" else None,
                        mirror=body.get("mirror") or None,
                        with_grammar=bool(body.get("with_grammar")) and (body.get("engine") or "rime") == "rime",
                    )
                except ValueError as exc:
                    self._send_json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})
                    return
                self._send_json(
                    HTTPStatus.OK,
                    {
                        "preset_id": preset.preset_id,
                        "step_count": len(steps),
                        "cli_command": _build_cli_command(body),
                        "rendered": render_setup_plan(preset, steps, lang=req_lang),
                    },
                )
                return

            if path in {"/api/fix/preview", "/api/fix/apply"}:
                snap = probe.collect()
                cat = str(body.get("category") or "").strip().lower()
                if cat == "apps":
                    cat = "app"
                if cat in {"env", "autostart", "profile", "behavior", "app", "daemon", "rime"}:
                    actions = plan_fixes(
                        snap,
                        include_env=(cat == "env"),
                        include_autostart=(cat == "autostart"),
                        include_profile=(cat == "profile"),
                        include_behavior=(cat == "behavior"),
                        include_apps=(cat == "app"),
                        include_daemon=(cat == "daemon"),
                        include_rime=(cat == "rime"),
                    )
                    gnome_changed, gnome_cmd = (False, "")
                elif cat == "gnome-sources":
                    actions = []
                    gnome_changed, gnome_cmd = apply_gnome_input_sources(snap, snap.active_framework, dry_run=True)
                else:
                    actions = plan_fixes(snap)
                    gnome_changed, gnome_cmd = apply_gnome_input_sources(snap, snap.active_framework, dry_run=True)
                diff_txt = format_diff_preview(actions, lang=req_lang) if actions else ""
                if gnome_changed:
                    diff_txt = (diff_txt + f"\n$ {gnome_cmd}").strip()
                if path == "/api/fix/preview" or (not actions and not gnome_changed):
                    self._send_json(
                        HTTPStatus.OK,
                        {
                            "diff": diff_txt,
                            "action_count": len(actions) + (1 if gnome_changed else 0),
                            "message": f"Preview: {len(actions)} file change(s)" if actions or gnome_changed else "No fixes needed.",
                        },
                    )
                    return
                gs_backup = (
                    snapshot_gsettings_keys([("org.gnome.desktop.input-sources", "sources")])
                    if gnome_changed
                    else None
                )
                bid, _, written = apply_fixes(actions, home_dir=snap.home_dir, gsettings_entries=gs_backup)
                if gnome_changed:
                    apply_gnome_input_sources(snap, snap.active_framework, dry_run=False)
                self._send_json(
                    HTTPStatus.OK,
                    {
                        "diff": diff_txt,
                        "backup_id": bid,
                        "written_count": len(written),
                        "message": f"Applied {len(written)} fix(es); backup snapshot: {bid}",
                    },
                )
                return

            if path in {"/api/tune/preview", "/api/tune/apply"}:
                snap = probe.collect()
                page_size = body.get("page_size")
                if page_size is not None:
                    try:
                        page_size = int(page_size)
                        if not (3 <= page_size <= 10):
                            raise ValueError("page_size must be between 3 and 10")
                    except (TypeError, ValueError) as exc:
                        self._send_json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})
                        return
                try:
                    actions = plan_tune_actions(
                        snap,
                        layout=body.get("layout") or None,
                        font=body.get("font") or None,
                        hotkey=body.get("hotkey") or None,
                        per_screen_dpi=body.get("hidpi"),
                        page_size=page_size,
                        schema=body.get("schema") or None,
                        slim_rime_ice=bool(body.get("slim_rime_ice")),
                        fuzzy=body.get("fuzzy"),
                        shift_behavior=body.get("shift_behavior") or None,
                        preedit_mode=body.get("preedit_mode") or None,
                        smart_punctuation=body.get("smart_punctuation"),
                        cloud_pinyin=body.get("cloud_pinyin") or None,
                        cursor_nav=body.get("cursor_nav") or None,
                    )
                    ibus_gs = plan_ibus_gsettings_tune(snap, hotkey=body.get("hotkey") or None)
                except ValueError as exc:
                    self._send_json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})
                    return
                diff_txt = format_diff_preview(actions, lang=req_lang) if actions else ""
                if ibus_gs:
                    gs_lines = "\n".join(f"$ gsettings set {s} {k} {v}" for s, k, v in ibus_gs)
                    diff_txt = (diff_txt + "\n" + gs_lines).strip()
                if path == "/api/tune/preview" or (not actions and not ibus_gs):
                    self._send_json(
                        HTTPStatus.OK,
                        {
                            "diff": diff_txt,
                            "action_count": len(actions) + len(ibus_gs),
                            "message": f"Preview: {len(actions) + len(ibus_gs)} tune change(s)" if actions or ibus_gs else "No tune changes.",
                        },
                    )
                    return
                gs_backup = snapshot_gsettings_keys([(s, k) for s, k, _ in ibus_gs]) if ibus_gs else None
                bid, _, written = apply_fixes(actions, home_dir=snap.home_dir, tag="tune", gsettings_entries=gs_backup)
                if ibus_gs and shutil.which("gsettings"):
                    for s, k, v in ibus_gs:
                        subprocess.run(["gsettings", "set", s, k, v], check=False)
                if snap.active_framework == "ibus" and any(a.category == "rime" for a in actions):
                    redeploy_rime_if_available("ibus", snap.home_dir)
                self._send_json(
                    HTTPStatus.OK,
                    {
                        "diff": diff_txt,
                        "backup_id": bid,
                        "written_count": len(written),
                        "message": f"Applied {len(written)} tune change(s); backup snapshot: {bid}",
                    },
                )
                return

            if path == "/api/shutdown":
                if jobs.active_job_id() is not None:
                    self._send_json(
                        HTTPStatus.CONFLICT,
                        {"error": "A setup job is currently running. Cancel or wait for it to finish before stopping."},
                    )
                    return
                self._send_json(HTTPStatus.OK, {"ok": True, "stopping": True})
                threading.Thread(
                    target=lambda: (time.sleep(0.12), server.shutdown()),
                    daemon=True,
                ).start()
                return

            if path == "/api/restore":
                bid = str(body.get("backup_id") or "").strip()
                if not bid:
                    self._send_json(HTTPStatus.BAD_REQUEST, {"error": "backup_id is required"})
                    return
                try:
                    restored_id, restored = restore_backup(bid, home_dir=probe.home_dir, reload_runtime=True)
                except (FileNotFoundError, ValueError) as exc:
                    self._send_json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})
                    return
                self._send_json(
                    HTTPStatus.OK,
                    {"backup_id": restored_id, "restored": [str(p) for p in restored]},
                )
                return

            self._send_json(HTTPStatus.NOT_FOUND, {"error": "Not found"})

    server = ThreadingHTTPServer((host, port), ImedocUIHandler)
    return server, token


def ui_state_path(home_dir: Path) -> Path:
    """Return the per-user loopback UI single-instance state file path."""
    return home_dir / ".cache" / "imedoc" / "ui-server.json"


def _probe_running_ui(
    home_dir: Path,
    *,
    require_same_version: bool = True,
) -> dict[str, Any] | None:
    """Check if an existing `imedoc ui` instance for `home_dir` is alive and healthy."""
    state_file = ui_state_path(home_dir)
    if not state_file.is_file():
        return None
    try:
        info = json.loads(state_file.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if not isinstance(info, dict):
        return None
    host = str(info.get("host") or "")
    port = info.get("port")
    if host not in {"127.0.0.1", "localhost", "::1"} or not isinstance(port, int) or port <= 0:
        return None
    url = f"http://{host}:{port}/api/health"
    try:
        with urllib.request.urlopen(url, timeout=0.5) as resp:
            if resp.status != 200:
                return None
            health = json.loads(resp.read().decode("utf-8"))
    except (OSError, ValueError, urllib.error.URLError):
        return None
    if not isinstance(health, dict) or not health.get("ok") or health.get("app") != "imedoc":
        return None
    if str(health.get("home_dir") or "") != str(home_dir):
        return None
    if require_same_version and str(health.get("version") or "") != __version__:
        return None
    return {
        "host": host,
        "port": port,
        "url": f"http://{host}:{port}/",
        "pid": health.get("pid"),
        "version": health.get("version"),
    }


def _write_ui_state(home_dir: Path, host: str, port: int) -> Path:
    state_file = ui_state_path(home_dir)
    state_file.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "host": host,
        "port": port,
        "pid": os.getpid(),
        "version": __version__,
        "home_dir": str(home_dir),
    }
    state_file.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    try:
        state_file.chmod(0o600)
    except OSError:
        pass
    return state_file


def _cleanup_ui_state(home_dir: Path) -> None:
    state_file = ui_state_path(home_dir)
    if not state_file.is_file():
        return
    try:
        info = json.loads(state_file.read_text(encoding="utf-8"))
        if isinstance(info, dict) and info.get("pid") == os.getpid():
            state_file.unlink(missing_ok=True)
    except (OSError, ValueError):
        pass


def stop_running_ui(home_dir: Path) -> dict[str, Any]:
    """Stop a running background `imedoc ui` instance for `home_dir` cleanly via SIGTERM."""
    running = _probe_running_ui(home_dir, require_same_version=False)
    if not running:
        ui_state_path(home_dir).unlink(missing_ok=True)
        return {"stopped": False, "reason": "not_running"}
    pid = running.get("pid")
    if not isinstance(pid, int) or pid <= 1 or pid == os.getpid():
        return {"stopped": False, "reason": "invalid_pid"}
    try:
        os.kill(pid, signal.SIGTERM)
    except ProcessLookupError:
        ui_state_path(home_dir).unlink(missing_ok=True)
        return {"stopped": False, "reason": "not_running"}
    except PermissionError as exc:
        return {"stopped": False, "reason": str(exc)}
    for _ in range(25):
        time.sleep(0.1)
        if _probe_running_ui(home_dir, require_same_version=False) is None:
            ui_state_path(home_dir).unlink(missing_ok=True)
            return {"stopped": True, "pid": pid, "url": running["url"]}
    return {"stopped": True, "pid": pid, "url": running["url"], "pending": True}


def serve_ui(
    probe: SystemProbe,
    *,
    host: str = "127.0.0.1",
    port: int = 0,
    lang: str = "zh",
    open_browser: bool = True,
    single_instance: bool = True,
) -> int:
    """Start the local Web UI until interrupted with Ctrl+C, SIGTERM, or /api/shutdown."""
    if port == 0 and single_instance:
        existing = _probe_running_ui(probe.home_dir, require_same_version=True)
        if existing:
            url = existing["url"]
            msg = (
                f"检测到已在运行的 imedoc 界面（PID {existing['pid']}），直接复用：{url}"
                if lang == "zh"
                else f"Reusing already-running imedoc UI (PID {existing['pid']}): {url}"
            )
            print(msg, flush=True)
            if open_browser:
                webbrowser.open(url)
            return 0

    server, _ = create_ui_server(probe, host=host, port=port, lang=lang)
    bound_port = server.server_address[1]
    url = f"http://{host}:{bound_port}/"
    record_state = port == 0 and single_instance
    if record_state:
        _write_ui_state(probe.home_dir, host, bound_port)

    prev_sigterm = None
    if threading.current_thread() is threading.main_thread():
        def _handle_sigterm(_signum: int, _frame: Any) -> None:
            threading.Thread(target=server.shutdown, daemon=True).start()

        prev_sigterm = signal.signal(signal.SIGTERM, _handle_sigterm)

    msg = (
        f"imedoc 本地可视化界面已启动：{url}\n按 Ctrl+C 或点界面左下角「退出面板」即可停止（仅监听本机回环地址，零外网请求）。"
        if lang == "zh"
        else f"imedoc local Web UI running at: {url}\nPress Ctrl+C or click Quit Panel to stop (loopback-only, zero external requests)."
    )
    print(msg, flush=True)
    if open_browser:
        webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        if prev_sigterm is not None:
            signal.signal(signal.SIGTERM, prev_sigterm)
        server.server_close()
        if record_state:
            _cleanup_ui_state(probe.home_dir)
    return 0
