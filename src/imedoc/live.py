"""Forensic live runtime inspector (`imedoc live`): D-Bus IM portal owners, systemd --user drift, and running GUI apps."""

from __future__ import annotations

import os
import shutil
import subprocess
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from . import __version__
from .models import SystemSnapshot

LIVE_ENV_WHITELIST: frozenset[str] = frozenset(
    {
        "GTK_IM_MODULE",
        "GTK_IM_MODULES",
        "QT_IM_MODULE",
        "QT_IM_MODULES",
        "XMODIFIERS",
        "SDL_IM_MODULE",
        "GLFW_IM_MODULE",
        "IBUS_USE_PORTAL",
        "DISPLAY",
        "WAYLAND_DISPLAY",
        "GDK_BACKEND",
        "QT_QPA_PLATFORM",
        "MOZ_ENABLE_WAYLAND",
        "ELECTRON_OZONE_PLATFORM_HINT",
        "SNAP_NAME",
        "FLATPAK_ID",
    }
)

DBUS_IM_NAMES: tuple[str, ...] = (
    "org.fcitx.Fcitx5",
    "org.freedesktop.portal.Fcitx",
    "org.freedesktop.portal.IBus",
    "org.freedesktop.IBus",
)

# Exact lowercase binary basenames -> (canonical app_id, display_name, category)
_KNOWN_GUI_BINS: dict[str, tuple[str, str, str]] = {
    "chrome": ("chrome", "Google Chrome", "chromium"),
    "google-chrome": ("chrome", "Google Chrome", "chromium"),
    "chromium": ("chromium", "Chromium", "chromium"),
    "chromium-browser": ("chromium", "Chromium", "chromium"),
    "msedge": ("edge", "Microsoft Edge", "chromium"),
    "brave": ("brave", "Brave Browser", "chromium"),
    "vivaldi-bin": ("vivaldi", "Vivaldi", "chromium"),
    "firefox": ("firefox", "Firefox", "gtk"),
    "firefox-bin": ("firefox", "Firefox", "gtk"),
    "gimp": ("gimp", "GIMP", "gtk"),
    "gimp-2.10": ("gimp", "GIMP", "gtk"),
    "gimp-3.0": ("gimp", "GIMP", "gtk"),
    "code": ("vscode", "VS Code", "electron"),
    "antigravity": ("antigravity", "Google Antigravity", "electron"),
    "cursor": ("cursor", "Cursor", "electron"),
    "windsurf": ("windsurf", "Windsurf", "electron"),
    "kiro": ("kiro", "Kiro", "electron"),
    "trae": ("trae", "Trae", "electron"),
    "obsidian": ("obsidian", "Obsidian", "electron"),
    "slack": ("slack", "Slack", "electron"),
    "discord": ("discord", "Discord", "electron"),
    "feishu": ("feishu", "Feishu / Lark", "electron"),
    "lark": ("feishu", "Feishu / Lark", "electron"),
    "dingtalk": ("dingtalk", "DingTalk", "electron"),
    "typora": ("typora", "Typora", "electron"),
    "qq": ("qq", "QQ Linux", "electron"),
    "wechat": ("wechat", "WeChat Linux", "qt"),
    "wps": ("wps", "WPS Office", "qt"),
    "et": ("wps", "WPS Spreadsheets", "qt"),
    "wpp": ("wps", "WPS Presentation", "qt"),
    "telegram-desktop": ("telegram", "Telegram Desktop", "qt"),
    "anki": ("anki", "Anki", "qt"),
    "zed-editor": ("zed", "Zed", "native"),
    "sublime_text": ("sublime", "Sublime Text", "native"),
    "ghostty": ("ghostty", "Ghostty", "native"),
    "wezterm-gui": ("wezterm", "WezTerm", "native"),
    "kitty": ("kitty", "Kitty", "native"),
    "alacritty": ("alacritty", "Alacritty", "native"),
    "steam": ("steam", "Steam", "qt"),
    "postman": ("postman", "Postman", "electron"),
    "apifox": ("apifox", "Apifox", "electron"),
    "siyuan": ("siyuan", "SiYuan Note", "electron"),
}

_SUBPROCESS_FLAGS = (
    "--type=renderer",
    "--type=gpu-process",
    "--type=utility",
    "--type=zygote",
    "--type=broker",
    "--type=crashpad-handler",
    "-contentproc",
)


@dataclass(frozen=True)
class DBusOwner:
    bus_name: str
    owned: bool
    pid: int | None = None
    comm: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "bus_name": self.bus_name,
            "owned": self.owned,
            "pid": self.pid,
            "comm": self.comm,
        }


@dataclass(frozen=True)
class LiveGuiProcess:
    pid: int
    app_id: str
    display_name: str
    category: str
    comm: str
    sandbox: str  # "native" | "snap" | "flatpak"
    sandbox_id: str
    env: dict[str, str]
    cmdline_flags: tuple[str, ...]
    status: str  # "OK" | "WARN"
    issues_en: tuple[str, ...] = ()
    issues_zh: tuple[str, ...] = ()

    def to_dict(self, lang: str = "zh") -> dict[str, Any]:
        return {
            "pid": self.pid,
            "app_id": self.app_id,
            "display_name": self.display_name,
            "category": self.category,
            "comm": self.comm,
            "sandbox": self.sandbox,
            "sandbox_id": self.sandbox_id,
            "env": dict(self.env),
            "cmdline_flags": list(self.cmdline_flags),
            "status": self.status,
            "issues": list(self.issues_zh if lang == "zh" else self.issues_en),
        }


@dataclass
class LiveInspection:
    dbus_owners: list[DBusOwner] = field(default_factory=list)
    dbus_alerts_en: list[str] = field(default_factory=list)
    dbus_alerts_zh: list[str] = field(default_factory=list)
    systemd_env: dict[str, str] = field(default_factory=dict)
    systemd_drift_en: list[str] = field(default_factory=list)
    systemd_drift_zh: list[str] = field(default_factory=list)
    running_apps: list[LiveGuiProcess] = field(default_factory=list)

    def to_dict(self, lang: str = "zh") -> dict[str, Any]:
        return {
            "version": __version__,
            "dbus_owners": [o.to_dict() for o in self.dbus_owners],
            "dbus_alerts": list(self.dbus_alerts_zh if lang == "zh" else self.dbus_alerts_en),
            "systemd_env": dict(self.systemd_env),
            "systemd_drift": list(self.systemd_drift_zh if lang == "zh" else self.systemd_drift_en),
            "running_apps": [a.to_dict(lang=lang) for a in self.running_apps],
        }


def _default_run(cmd: list[str], timeout: float = 1.5) -> tuple[int, str]:
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, check=False)
        return proc.returncode, proc.stdout
    except (OSError, subprocess.SubprocessError):
        return 1, ""


def probe_dbus_im_owners(
    *,
    proc_root: Path = Path("/proc"),
    run_cmd: Callable[[list[str]], tuple[int, str]] | None = None,
) -> list[DBusOwner]:
    """Query session D-Bus for live owners of Fcitx5 and IBus portal names."""
    runner = run_cmd or _default_run
    has_gdbus = run_cmd is not None or shutil.which("gdbus") is not None
    owners: list[DBusOwner] = []
    if not has_gdbus:
        return [DBusOwner(bus_name=bn, owned=False) for bn in DBUS_IM_NAMES]

    for bus_name in DBUS_IM_NAMES:
        rc, out = runner(
            [
                "gdbus",
                "call",
                "--session",
                "--dest",
                "org.freedesktop.DBus",
                "--object-path",
                "/org/freedesktop/DBus",
                "--method",
                "org.freedesktop.DBus.GetConnectionUnixProcessID",
                bus_name,
            ]
        )
        if rc == 0 and out.strip():
            raw_pid = out.strip().strip("(), ").replace("uint32 ", "").strip()
            pid = int(raw_pid) if raw_pid.isdigit() else None
            comm = ""
            if pid is not None:
                cpath = proc_root / str(pid) / "comm"
                if cpath.is_file():
                    try:
                        comm = cpath.read_text(encoding="utf-8", errors="ignore").strip()
                    except OSError:
                        comm = ""
            owners.append(DBusOwner(bus_name=bus_name, owned=True, pid=pid, comm=comm))
        else:
            owners.append(DBusOwner(bus_name=bus_name, owned=False))
    return owners


def probe_systemd_user_env(
    *,
    run_cmd: Callable[[list[str]], tuple[int, str]] | None = None,
) -> dict[str, str]:
    """Read whitelisted IME env vars currently loaded in `systemd --user`."""
    runner = run_cmd or _default_run
    if run_cmd is None and shutil.which("systemctl") is None:
        return {}
    rc, out = runner(["systemctl", "--user", "show-environment"])
    if rc != 0:
        return {}
    env_map: dict[str, str] = {}
    for line in out.splitlines():
        if "=" not in line:
            continue
        k, v = line.split("=", 1)
        if k in LIVE_ENV_WHITELIST:
            env_map[k] = v
    return env_map


def _parse_proc_env(raw: bytes) -> dict[str, str]:
    env_map: dict[str, str] = {}
    for chunk in raw.split(b"\x00"):
        if b"=" not in chunk:
            continue
        k_b, v_b = chunk.split(b"=", 1)
        k = k_b.decode("utf-8", errors="ignore")
        if k in LIVE_ENV_WHITELIST:
            env_map[k] = v_b.decode("utf-8", errors="ignore")
    return env_map


def _match_gui_process(comm: str, argv: list[str]) -> tuple[str, str, str] | None:
    candidates: list[str] = []
    if argv:
        first = argv[0].split()[0] if argv[0].strip() else ""
        if first:
            base = Path(first).name.lower()
            candidates.append(base)
            # Handle snap wrapper `/snap/firefox/.../firefox` or `electron` app paths
            if base in {"electron", "node"} and len(argv) >= 2:
                candidates.append(Path(argv[1]).name.lower())
    if comm:
        candidates.append(comm.lower())
    for cand in candidates:
        if cand in _KNOWN_GUI_BINS:
            return _KNOWN_GUI_BINS[cand]
    return None


def _evaluate_live_app(
    app_id: str,
    category: str,
    sandbox: str,
    env: dict[str, str],
    flags: tuple[str, ...],
    snapshot: SystemSnapshot,
) -> tuple[list[str], list[str]]:
    en: list[str] = []
    zh: list[str] = []
    fw = snapshot.active_framework
    if fw not in {"fcitx5", "ibus"}:
        return en, zh

    for k in ("GTK_IM_MODULE", "QT_IM_MODULE", "XMODIFIERS", "SDL_IM_MODULE"):
        v = env.get(k, "")
        if "fcitx5" in v.lower():
            en.append(f"Live process has invalid `{k}={v}` (must be `fcitx`, never `fcitx5`)")
            zh.append(f"运行中进程存在无效变量 `{k}={v}`（必须为 `fcitx`，不可写 `fcitx5`）")

    gtk_im = env.get("GTK_IM_MODULE", "").lower()
    xmod = env.get("XMODIFIERS", "").lower()
    uses_portal = env.get("IBUS_USE_PORTAL", "") == "1"

    if fw == "fcitx5":
        if sandbox == "snap" and (snapshot.session_type == "x11" or (snapshot.desktop == "gnome" and snapshot.session_type == "wayland")):
            if not (gtk_im == "ibus" and uses_portal):
                en.append("Running strict Snap lacks `GTK_IM_MODULE=ibus` + `IBUS_USE_PORTAL=1` (run `imedoc fix` and restart app)")
                zh.append("运行中的严格 Snap 缺少 `GTK_IM_MODULE=ibus` + `IBUS_USE_PORTAL=1`（请跑 `imedoc fix` 后重启该应用）")
        else:
            if gtk_im == "ibus" and not uses_portal:
                en.append("Running process still has stale `GTK_IM_MODULE=ibus` while active stack is `fcitx5` (restart app)")
                zh.append("运行中进程仍残留 `GTK_IM_MODULE=ibus`，与当前 `fcitx5` 不一致（重启应用即可生效）")
            if xmod and "@im=ibus" in xmod:
                en.append("Running process still has stale `XMODIFIERS=@im=ibus` (restart app)")
                zh.append("运行中进程仍残留 `XMODIFIERS=@im=ibus`（重启应用即可生效）")

        if category in {"electron", "chromium"} and snapshot.session_type == "wayland":
            if snapshot.desktop == "gnome":
                if not any(f.startswith("--ozone-platform=x11") for f in flags):
                    en.append("Running Chromium/Electron on GNOME Wayland without `--ozone-platform=x11` (Fcitx5 candidate tracking may fail)")
                    zh.append("GNOME Wayland 下的 Chromium/Electron 未带 `--ozone-platform=x11` 启动（Fcitx5 候选框可能跑偏或失效）")
            else:
                has_wl_ime = any(f == "--enable-wayland-ime" for f in flags)
                if not has_wl_ime and not any(f.startswith("--ozone-platform=x11") for f in flags):
                    en.append("Running Chromium/Electron on native Wayland without `--enable-wayland-ime`")
                    zh.append("原生 Wayland 下的 Chromium/Electron 未启用 `--enable-wayland-ime`")
    elif fw == "ibus" and (gtk_im == "fcitx" or "@im=fcitx" in xmod):
        en.append("Running process still has stale `fcitx` env while active stack is `ibus` (restart app)")
        zh.append("运行中进程仍残留 `fcitx` 变量，与当前 `ibus` 冲突（重启应用即可生效）")

    return en, zh


def probe_running_gui_apps(
    snapshot: SystemSnapshot,
    *,
    proc_root: Path = Path("/proc"),
    uid: int | None = None,
) -> list[LiveGuiProcess]:
    """Inspect user-owned running GUI processes in /proc for live IME env & flags."""
    if not proc_root.is_dir():
        return []
    target_uid = os.getuid() if uid is None else uid
    results: list[LiveGuiProcess] = []
    seen_app_keys: set[tuple[str, str]] = set()

    for entry in sorted(proc_root.iterdir(), key=lambda p: int(p.name) if p.name.isdigit() else 0):
        if not entry.name.isdigit():
            continue
        try:
            if uid is None and entry.stat().st_uid != target_uid:
                continue
            raw_cmd = (entry / "cmdline").read_bytes()
            if not raw_cmd:
                continue
            raw_argv = [a.decode("utf-8", errors="ignore") for a in raw_cmd.split(b"\x00") if a]
            if not raw_argv:
                continue
            # Chromium/Electron overwrites argv[0] with space-separated proctitle on Linux
            flat_argv = " ".join(raw_argv).split()
            if not flat_argv:
                continue
            if any(flag in flat_argv for flag in _SUBPROCESS_FLAGS) or any(a.startswith("--headless") for a in flat_argv):
                continue
            comm = (entry / "comm").read_text(encoding="utf-8", errors="ignore").strip()
            matched = _match_gui_process(comm, flat_argv)
            if matched is None:
                continue
            raw_env = (entry / "environ").read_bytes()
            env_wiped = bool(raw_env) and (b"=" not in raw_env)
            env = _parse_proc_env(raw_env)
            # Skip headless servers/CLIs whose readable environ lacks DISPLAY and WAYLAND_DISPLAY
            if not env_wiped and not env.get("DISPLAY") and not env.get("WAYLAND_DISPLAY"):
                continue
        except OSError:
            continue

        app_id, display_name, category = matched
        if env.get("SNAP_NAME"):
            sandbox, sandbox_id = "snap", env["SNAP_NAME"]
        elif env.get("FLATPAK_ID"):
            sandbox, sandbox_id = "flatpak", env["FLATPAK_ID"]
        else:
            sandbox, sandbox_id = "native", ""

        # Deduplicate multi-process apps (keep primary process per app_id + sandbox)
        dedup_key = (app_id, sandbox)
        if dedup_key in seen_app_keys:
            continue
        seen_app_keys.add(dedup_key)

        ime_flags = tuple(
            a
            for a in flat_argv[1:]
            if a.startswith(("--ozone-platform", "--enable-wayland-ime", "--wayland-text-input-version"))
        )
        en, zh = _evaluate_live_app(app_id, category, sandbox, env, ime_flags, snapshot)
        # Keep only IME-relevant env keys in output (omit DISPLAY/WAYLAND_DISPLAY noise if desired, keep them concise)
        im_only_env = {
            k: v
            for k, v in env.items()
            if k not in {"DISPLAY", "WAYLAND_DISPLAY", "SNAP_NAME", "FLATPAK_ID"}
        }
        results.append(
            LiveGuiProcess(
                pid=int(entry.name),
                app_id=app_id,
                display_name=display_name,
                category=category,
                comm=comm,
                sandbox=sandbox,
                sandbox_id=sandbox_id,
                env=im_only_env,
                cmdline_flags=ime_flags,
                status="WARN" if en else "OK",
                issues_en=tuple(en),
                issues_zh=tuple(zh),
            )
        )
    return results


def collect_live_inspection(
    snapshot: SystemSnapshot,
    *,
    proc_root: Path = Path("/proc"),
    run_cmd: Callable[[list[str]], tuple[int, str]] | None = None,
    uid: int | None = None,
) -> LiveInspection:
    """Run full read-only forensic inspection of live D-Bus owners, systemd env, and running GUI apps."""
    owners = probe_dbus_im_owners(proc_root=proc_root, run_cmd=run_cmd)
    by_bus = {o.bus_name: o for o in owners}
    dbus_en: list[str] = []
    dbus_zh: list[str] = []
    fw = snapshot.active_framework

    if fw == "fcitx5":
        f5 = by_bus.get("org.fcitx.Fcitx5")
        if f5 and not f5.owned:
            dbus_en.append("Active stack is `fcitx5`, but no running process owns `org.fcitx.Fcitx5` on session D-Bus.")
            dbus_zh.append("当前框架为 `fcitx5`，但会话 D-Bus 上没有进程持有 `org.fcitx.Fcitx5`（请启动 `fcitx5 -d`）。")
        ib_portal = by_bus.get("org.freedesktop.portal.IBus")
        if ib_portal and ib_portal.owned and ib_portal.comm and "ibus" in ib_portal.comm.lower():
            dbus_en.append(
                f"PID {ib_portal.pid} (`{ib_portal.comm}`) owns `org.freedesktop.portal.IBus` instead of `fcitx5` — "
                "Snap/Flatpak apps using IBus portal bridge will talk to IBus instead of Fcitx5!"
            )
            dbus_zh.append(
                f"PID {ib_portal.pid}（`{ib_portal.comm}`）抢占了 `org.freedesktop.portal.IBus`，"
                "会导致走 IBus 门户桥接的 Snap / Flatpak 应用连不上 Fcitx5（请停止残留 ibus-daemon）！"
            )
    elif fw == "ibus":
        ib = by_bus.get("org.freedesktop.IBus")
        if ib and ib.owned and ib.comm and "fcitx" in ib.comm.lower():
            dbus_en.append(f"PID {ib.pid} (`{ib.comm}`) owns `org.freedesktop.IBus` while active stack is `ibus`.")
            dbus_zh.append(f"PID {ib.pid}（`{ib.comm}`）占用了 `org.freedesktop.IBus`，与当前 `ibus` 框架冲突。")

    sysd_env = probe_systemd_user_env(run_cmd=run_cmd)
    drift_en: list[str] = []
    drift_zh: list[str] = []
    if sysd_env and fw in {"fcitx5", "ibus"}:
        s_gtk = sysd_env.get("GTK_IM_MODULE", "").lower()
        s_xmod = sysd_env.get("XMODIFIERS", "").lower()
        if fw == "fcitx5":
            if s_gtk == "ibus" or "@im=ibus" in s_xmod:
                drift_en.append(
                    "`systemd --user` session still exports stale `ibus` variables — log out and back in so newly launched GUI apps pick up `fcitx5`."
                )
                drift_zh.append(
                    "`systemd --user` 会话环境仍残留 `ibus` 变量：配置文件改完后需注销重新登录，新打开的桌面应用才会生效。"
                )
            elif any("fcitx5" in v.lower() for k, v in sysd_env.items() if k.endswith("_IM_MODULE") or k == "XMODIFIERS"):
                drift_en.append("`systemd --user` exports invalid `fcitx5` token (must be `fcitx`).")
                drift_zh.append("`systemd --user` 导出了无效值 `fcitx5`（必须为 `fcitx`）。")
        elif fw == "ibus" and (s_gtk == "fcitx" or "@im=fcitx" in s_xmod):
            drift_en.append("`systemd --user` session still exports stale `fcitx` variables — log out and back in for `ibus`.")
            drift_zh.append("`systemd --user` 会话环境仍残留 `fcitx` 变量，请注销重新登录以切回 `ibus`。")

    running = probe_running_gui_apps(snapshot, proc_root=proc_root, uid=uid)
    return LiveInspection(
        dbus_owners=owners,
        dbus_alerts_en=dbus_en,
        dbus_alerts_zh=dbus_zh,
        systemd_env=sysd_env,
        systemd_drift_en=drift_en,
        systemd_drift_zh=drift_zh,
        running_apps=running,
    )


def render_live_inspection(insp: LiveInspection, *, lang: str = "zh") -> str:
    """Render a crisp terminal report for `imedoc live`."""
    lines: list[str] = [
        f"imedoc v{__version__} — " + ("实时进程 & D-Bus 门户取证" if lang == "zh" else "Live Process & D-Bus IM Portal Forensics"),
        "=" * 66,
        "[1] " + ("D-Bus 输入法门户占用情况" if lang == "zh" else "Session D-Bus IM Portal Owners"),
    ]
    for o in insp.dbus_owners:
        owner_str = f"PID {o.pid} ({o.comm or '?'})" if o.owned else ("未占用" if lang == "zh" else "not owned")
        lines.append(f"  {o.bus_name:<32} : {owner_str}")
    for alert in (insp.dbus_alerts_zh if lang == "zh" else insp.dbus_alerts_en):
        lines.append(f"  [WARN] {alert}")

    lines.append("")
    lines.append("[2] " + ("systemd --user 会话环境变量" if lang == "zh" else "systemd --user Session Env"))
    if insp.systemd_env:
        pairs = ", ".join(f"{k}={v}" for k, v in sorted(insp.systemd_env.items()))
        lines.append(f"  {pairs}")
    else:
        lines.append("  (无 / none)")
    for drift in (insp.systemd_drift_zh if lang == "zh" else insp.systemd_drift_en):
        lines.append(f"  [WARN] {drift}")

    lines.append("")
    lines.append("[3] " + (f"正在运行的中文敏感桌面应用 ({len(insp.running_apps)})" if lang == "zh" else f"Running GUI Apps ({len(insp.running_apps)})"))
    if not insp.running_apps:
        lines.append("  " + ("当前未检测到正在运行的受追踪桌面应用。" if lang == "zh" else "No tracked GUI apps currently running."))
    for app in insp.running_apps:
        sb = f"[{app.sandbox}:{app.sandbox_id}]" if app.sandbox_id else f"[{app.sandbox}]"
        env_s = " ".join(f"{k}={v}" for k, v in sorted(app.env.items())) or "-"
        lines.append(f"  [{app.status:<4}] {app.display_name:<18} PID {app.pid:<7} {sb:<16} env: {env_s}")
        for iss in (app.issues_zh if lang == "zh" else app.issues_en):
            lines.append(f"         -> {iss}")
    return "\n".join(lines)
