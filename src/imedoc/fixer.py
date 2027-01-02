"""Safe user-local fix planner, diff previewer, and transactional applier."""

from __future__ import annotations

import difflib
import re
import shutil
import subprocess
from pathlib import Path

from .apps import resolve_app_patch_spec
from .backup import create_backup
from .desktop import patch_desktop_content
from .models import FileFixAction, SystemSnapshot

FCITX5_AUTOSTART_CONTENT = """[Desktop Entry]
Type=Application
Name=Fcitx 5
Comment=Start Fcitx 5 Input Method
Exec=fcitx5 -d
X-GNOME-Autostart-enabled=true
NoDisplay=true
"""

MANAGED_ENV_FILENAME = "60-imedoc.conf"

GNOME_IBUS_DROPIN_REL = Path(
    ".config/systemd/user/org.freedesktop.IBus.session.GNOME.service.d/imedoc-fcitx5.conf"
)

GNOME_IBUS_DROPIN_CONTENT = """# Managed by imedoc — prevent GNOME IBus daemon from crash-looping when Fcitx5 is active.
# Fcitx5 natively serves org.freedesktop.IBus & org.freedesktop.portal.IBus via libibusfrontend.so.
# Reversible via `imedoc restore` or deleting this drop-in and running `systemctl --user daemon-reload`.
[Unit]
ConditionPathExists=!/usr/bin/fcitx5
"""

CJK_FCITX5_IMS = {"rime", "pinyin", "shuangpin", "wbx", "wbpy", "mozc", "anthy", "skk", "hangul", "chewing", "jyutping"}

RIME_ICE_DEFAULT_CUSTOM_YAML = """# Managed by imedoc — keeps Full Pinyin (rime_ice) as the default schema
# so new users do not accidentally land on Double Pinyin or T9.
# To enable Double Pinyin schemas, delete this file or add schemas below, then re-deploy Rime.
patch:
  schema_list:
    - schema: rime_ice
"""


def patch_fcitx5_config_behavior(existing: str | None) -> str:
    """Losslessly set ActiveByDefault=True and ShareInputState=All under [Behavior]."""
    desired = {
        "ActiveByDefault": "True",
        "ShareInputState": "All",
    }
    if not existing or not existing.strip():
        return (
            "[Behavior]\n"
            "# Active By Default\n"
            "ActiveByDefault=True\n"
            "# Share Input State\n"
            "ShareInputState=All\n"
        )

    lines = existing.splitlines()
    out: list[str] = []
    in_behavior = False
    found_behavior = False
    seen_keys: set[str] = set()

    def _flush_missing() -> None:
        for k, v in desired.items():
            if k not in seen_keys:
                out.append(f"{k}={v}")
                seen_keys.add(k)

    for line in lines:
        stripped = line.strip()
        if stripped.startswith("[") and stripped.endswith("]"):
            if in_behavior:
                _flush_missing()
            in_behavior = stripped == "[Behavior]"
            if in_behavior:
                found_behavior = True
            out.append(line)
            continue

        if in_behavior and not stripped.startswith("#") and "=" in stripped:
            k = stripped.split("=", 1)[0].strip()
            if k in desired:
                if k not in seen_keys:
                    out.append(f"{k}={desired[k]}")
                    seen_keys.add(k)
                continue
        out.append(line)

    if in_behavior:
        _flush_missing()
    elif not found_behavior:
        if out and out[-1].strip():
            out.append("")
        out.append("[Behavior]")
        _flush_missing()

    return "\n".join(out).rstrip("\n") + "\n"


def patch_fcitx5_enable_kimpanel(existing: str | None) -> str:
    """Losslessly remove `kimpanel` from [Behavior/DisabledAddons] and re-index remaining items."""
    if not existing:
        return ""
    lines = existing.splitlines()
    out: list[str] = []
    in_disabled = False
    disabled_vals: list[str] = []

    def _flush_disabled() -> None:
        for idx, val in enumerate(disabled_vals):
            out.append(f"{idx}={val}")
        disabled_vals.clear()

    for line in lines:
        stripped = line.strip()
        if stripped.startswith("[") and stripped.endswith("]"):
            if in_disabled:
                _flush_disabled()
            in_disabled = stripped == "[Behavior/DisabledAddons]"
            out.append(line)
            continue
        if in_disabled and not stripped.startswith("#") and "=" in stripped:
            _, val = stripped.split("=", 1)
            tok = val.strip()
            if tok.lower() != "kimpanel" and tok:
                disabled_vals.append(tok)
            continue
        out.append(line)

    if in_disabled:
        _flush_disabled()
    return "\n".join(out).rstrip("\n") + "\n"


def patch_classicui_per_screen_dpi(existing: str | None) -> str:
    """Losslessly set PerScreenDPI=True in ~/.config/fcitx5/conf/classicui.conf."""
    if not existing or not existing.strip():
        return "PerScreenDPI=True\n"
    lines = existing.splitlines()
    out: list[str] = []
    replaced = False
    for line in lines:
        stripped = line.strip()
        if not stripped.startswith("#") and "=" in stripped:
            k, _ = stripped.split("=", 1)
            if k.strip() == "PerScreenDPI":
                if not replaced:
                    out.append("PerScreenDPI=True")
                    replaced = True
                continue
        out.append(line)
    if not replaced:
        out.append("PerScreenDPI=True")
    return "\n".join(out).rstrip("\n") + "\n"


def _infer_xkb_layout(snapshot: SystemSnapshot, existing_profile: str | None) -> str:
    """Preserve user's existing non-US XKB keyboard layout (e.g. gb, de, jp, us-dvorak) if present."""
    if existing_profile:
        for line in existing_profile.splitlines():
            stripped = line.strip()
            if stripped.startswith("Name=keyboard-"):
                val = stripped[len("Name=keyboard-"):].strip()
                if val:
                    return val
            if stripped.startswith("Default Layout="):
                val = stripped[len("Default Layout="):].strip()
                if val:
                    return val
    for stype, sid in snapshot.gnome_input_sources:
        if stype == "xkb" and sid:
            return sid.replace("+", "-")
    return "us"


def build_fcitx5_profile_content(im_name: str = "rime", keyboard_layout: str = "us") -> str:
    base_layout = keyboard_layout.split("-", 1)[0] if "-" in keyboard_layout else keyboard_layout
    return (
        "[Groups/0]\n"
        "# Group Name\n"
        "Name=Default\n"
        "# Layout\n"
        f"Default Layout={base_layout}\n"
        "# Default Input Method\n"
        f"DefaultIM={im_name}\n"
        "\n"
        "[Groups/0/Items/0]\n"
        "# Name\n"
        f"Name=keyboard-{keyboard_layout}\n"
        "# Layout\n"
        "Layout=\n"
        "\n"
        "[Groups/0/Items/1]\n"
        "# Name\n"
        f"Name={im_name}\n"
        "# Layout\n"
        "Layout=\n"
        "\n"
        "[GroupOrder]\n"
        "0=Default\n"
    )


def infer_fcitx5_im_name(snapshot: SystemSnapshot, explicit_im: str | None = None) -> str:
    if explicit_im:
        return explicit_im
    if snapshot.is_installed("fcitx5-rime"):
        return "rime"
    if snapshot.is_installed("fcitx5-chinese-addons"):
        return "pinyin"
    if snapshot.is_installed("fcitx5-mozc"):
        return "mozc"
    if snapshot.is_installed("fcitx5-hangul"):
        return "hangul"
    return "rime"


def _build_env_d_content(snapshot: SystemSnapshot, framework: str) -> str:
    lines = [
        "# Managed by imedoc — safe user-level IME environment variables",
        "# Undo anytime via `imedoc restore`",
    ]
    if framework == "fcitx5":
        lines.append("XMODIFIERS=@im=fcitx")
        if snapshot.session_type == "x11" or snapshot.desktop == "gnome":
            # On X11 or GNOME Wayland (where Mutter lacks input-method-v2), toolkit IM modules are needed
            lines.append("GTK_IM_MODULE=fcitx")
            lines.append("QT_IM_MODULE=fcitx")
        else:
            # On KDE/Sway/Hyprland Wayland, keep GTK_IM_MODULE unset for native text-input-v3
            lines.append("QT_IM_MODULE=fcitx")
        lines.append("SDL_IM_MODULE=fcitx")
    elif framework == "ibus":
        lines.append("XMODIFIERS=@im=ibus")
        lines.append("QT_IM_MODULE=ibus")
        if snapshot.session_type == "x11":
            lines.append("GTK_IM_MODULE=ibus")
    return "\n".join(lines) + "\n"


def _sanitize_fcitx5_token_in_file(content: str) -> str:
    """Replace invalid `=fcitx5` / `@im=fcitx5` tokens with `=fcitx` / `@im=fcitx`."""
    content = re.sub(r"(@im=)fcitx5\b", r"\1fcitx", content)
    content = re.sub(
        r"^(\s*(?:export\s+)?(?:GTK_IM_MODULE|QT_IM_MODULE|SDL_IM_MODULE|GLFW_IM_MODULE)\s*=\s*[\"']?)fcitx5([\"']?\s*)$",
        r"\1fcitx\2",
        content,
        flags=re.MULTILINE,
    )
    content = re.sub(
        r"^(\s*(?:export\s+)?(?:GTK_IM_MODULES|QT_IM_MODULES)\s*=\s*[^\n]*?)\bfcitx5\b",
        r"\1fcitx",
        content,
        flags=re.MULTILINE,
    )
    return content


def plan_fixes(
    snapshot: SystemSnapshot,
    target_framework: str | None = None,
    only_apps: set[str] | None = None,
    include_env: bool = True,
    include_autostart: bool = True,
    include_apps: bool = True,
    include_profile: bool = True,
    include_behavior: bool = True,
    include_daemon: bool = True,
    include_rime: bool = True,
    fcitx5_im_name: str | None = None,
) -> list[FileFixAction]:
    """Compute a deterministic, idempotent list of user-local FileFixActions."""
    fw = target_framework or snapshot.active_framework
    if fw not in {"fcitx5", "ibus"}:
        return []

    home = snapshot.home_dir
    actions: list[FileFixAction] = []

    # 1. Fix invalid `fcitx5` token in user-writable env files
    if include_env:
        seen_paths: set[Path] = set()
        for occ in snapshot.env_occurrences:
            if "fcitx5" not in occ.value:
                continue
            p = Path(occ.source)
            # Only auto-edit files inside user's home directory (never mutate /etc without explicit sudo)
            try:
                p.resolve().relative_to(home.resolve())
            except ValueError:
                continue
            if p in seen_paths or not p.is_file():
                continue
            seen_paths.add(p)
            orig = p.read_text(encoding="utf-8", errors="replace")
            fixed = _sanitize_fcitx5_token_in_file(orig)
            if fixed != orig:
                actions.append(
                    FileFixAction(
                        action_id=f"env-sanitize:{p.name}",
                        category="env",
                        target_path=p,
                        description_en=f"Replace invalid `fcitx5` IM token with `fcitx` in {p}",
                        description_zh=f"将 {p} 中无效的 `fcitx5` 变量值修正为标准 `fcitx`",
                        original_content=orig,
                        new_content=fixed,
                    )
                )

        # Write clean systemd user environment.d file when needed
        env_d_file = home / ".config/environment.d" / MANAGED_ENV_FILENAME
        orig_env_d = env_d_file.read_text(encoding="utf-8", errors="replace") if env_d_file.is_file() else None
        desired_env_d = _build_env_d_content(snapshot, fw)
        if orig_env_d != desired_env_d:
            actions.append(
                FileFixAction(
                    action_id="env:environment.d",
                    category="env",
                    target_path=env_d_file,
                    description_en=f"Write clean session IME variables for {fw} ({snapshot.desktop}/{snapshot.session_type})",
                    description_zh=f"写入适用于 {fw}（{snapshot.desktop}/{snapshot.session_type}）的标准会话环境变量",
                    original_content=orig_env_d,
                    new_content=desired_env_d,
                )
            )

    # 2. Ensure Fcitx5 XDG autostart exists
    if include_autostart and fw == "fcitx5":
        auto_file = home / ".config/autostart/fcitx5.desktop"
        orig_auto = auto_file.read_text(encoding="utf-8", errors="replace") if auto_file.is_file() else None
        if orig_auto != FCITX5_AUTOSTART_CONTENT:
            actions.append(
                FileFixAction(
                    action_id="autostart:fcitx5",
                    category="autostart",
                    target_path=auto_file,
                    description_en="Create Fcitx5 XDG autostart desktop entry for Ubuntu GNOME/Wayland",
                    description_zh="创建 Fcitx5 开机自启配置（~/.config/autostart/fcitx5.desktop）",
                    original_content=orig_auto,
                    new_content=FCITX5_AUTOSTART_CONTENT,
                )
            )

    # 2.5 Ensure Fcitx5 profile has a CJK input method enabled (zero manual fcitx5-configtool clicks)
    if include_profile and fw == "fcitx5" and not (set(snapshot.fcitx5_profile_ims) & CJK_FCITX5_IMS):
        prof_file = home / ".config/fcitx5/profile"
        orig_prof = prof_file.read_text(encoding="utf-8", errors="replace") if prof_file.is_file() else None
        im_name = infer_fcitx5_im_name(snapshot, explicit_im=fcitx5_im_name)
        kb_layout = _infer_xkb_layout(snapshot, orig_prof)
        desired_prof = build_fcitx5_profile_content(im_name, keyboard_layout=kb_layout)
        if orig_prof != desired_prof:
            actions.append(
                FileFixAction(
                    action_id=f"profile:fcitx5-{im_name}",
                    category="profile",
                    target_path=prof_file,
                    description_en=f"Pre-enable `{im_name}` alongside `keyboard-{kb_layout}` in ~/.config/fcitx5/profile",
                    description_zh=f"在 ~/.config/fcitx5/profile 中自动启用 `keyboard-{kb_layout}` 与 `{im_name}`（无需手动打开 fcitx5-configtool 添加）",
                    original_content=orig_prof,
                    new_content=desired_prof,
                )
            )

    # 2.6 Set smooth Fcitx5 [Behavior] defaults & re-enable kimpanel on GNOME if disabled
    need_behavior_patch = (
        snapshot.fcitx5_active_by_default is not True
        or snapshot.fcitx5_share_input_state not in {"All", "Program"}
    )
    need_kimpanel_reenable = (
        snapshot.desktop == "gnome"
        and "kimpanel" in {a.lower() for a in snapshot.fcitx5_disabled_addons}
    )
    if include_behavior and fw == "fcitx5" and (need_behavior_patch or need_kimpanel_reenable):
        cfg_file = home / ".config/fcitx5/config"
        orig_cfg = cfg_file.read_text(encoding="utf-8", errors="replace") if cfg_file.is_file() else None
        desired_cfg = orig_cfg or ""
        if need_behavior_patch:
            desired_cfg = patch_fcitx5_config_behavior(desired_cfg)
        if need_kimpanel_reenable:
            desired_cfg = patch_fcitx5_enable_kimpanel(desired_cfg)
        if orig_cfg != desired_cfg:
            desc_en = (
                "Update ~/.config/fcitx5/config (enable ActiveByDefault/ShareInputState and re-enable kimpanel for GNOME)"
                if need_kimpanel_reenable
                else "Enable ActiveByDefault=True & ShareInputState=All in ~/.config/fcitx5/config so apps stay in CJK mode across window switches"
            )
            desc_zh = (
                "更新 ~/.config/fcitx5/config（开启默认激活/全局共享并恢复 GNOME 所需 kimpanel 插件）"
                if need_kimpanel_reenable
                else "在 ~/.config/fcitx5/config 中开启默认激活与全局共享输入状态（切换/重开应用不再跳回英文）"
            )
            actions.append(
                FileFixAction(
                    action_id="behavior:fcitx5-config",
                    category="behavior",
                    target_path=cfg_file,
                    description_en=desc_en,
                    description_zh=desc_zh,
                    original_content=orig_cfg,
                    new_content=desired_cfg,
                )
            )

    # 2.7 Fix classicui PerScreenDPI=False so candidate boxes track cursor accurately on HiDPI/fractional scaling
    if include_behavior and fw == "fcitx5" and snapshot.fcitx5_classicui_per_screen_dpi is False:
        cui_file = home / ".config/fcitx5/conf/classicui.conf"
        orig_cui = cui_file.read_text(encoding="utf-8", errors="replace") if cui_file.is_file() else None
        desired_cui = patch_classicui_per_screen_dpi(orig_cui)
        if orig_cui != desired_cui:
            actions.append(
                FileFixAction(
                    action_id="behavior:classicui-dpi",
                    category="behavior",
                    target_path=cui_file,
                    description_en="Set PerScreenDPI=True in ~/.config/fcitx5/conf/classicui.conf for accurate HiDPI candidate positioning",
                    description_zh="在 ~/.config/fcitx5/conf/classicui.conf 中开启 PerScreenDPI=True 修复高分屏候选框偏移",
                    original_content=orig_cui,
                    new_content=desired_cui,
                )
            )

    # 2.8 Stop GNOME's org.freedesktop.IBus.session.GNOME.service crash-loop under Fcitx5 via user drop-in
    if (
        include_daemon
        and fw == "fcitx5"
        and snapshot.desktop == "gnome"
        and "fcitx5" in snapshot.running_daemons
        and "ibus" in snapshot.running_daemons
    ):
        dropin_file = home / GNOME_IBUS_DROPIN_REL
        orig_dropin = dropin_file.read_text(encoding="utf-8", errors="replace") if dropin_file.is_file() else None
        if orig_dropin != GNOME_IBUS_DROPIN_CONTENT:
            actions.append(
                FileFixAction(
                    action_id="daemon:gnome-ibus-dropin",
                    category="daemon",
                    target_path=dropin_file,
                    description_en="Add user-level systemd drop-in to stop GNOME IBus daemon from crash-looping while Fcitx5 is active",
                    description_zh="写入用户态 systemd 条件覆盖（ConditionPathExists=!/usr/bin/fcitx5），停止 GNOME 后台 ibus-daemon 崩溃循环",
                    original_content=orig_dropin,
                    new_content=GNOME_IBUS_DROPIN_CONTENT,
                )
            )

    # 2.9 Configure Fcitx5-Rime popup preedit (IME037) when user hasn't set an explicit PreeditMode yet
    if include_behavior and fw == "fcitx5":
        from .setup_flow import rime_user_dir
        from .tuner import patch_fcitx5_rime_conf

        rdir_check = rime_user_dir("fcitx5", home)
        has_rime = rdir_check.is_dir() and (rdir_check / "default.yaml").is_file()
        rime_conf = home / ".config/fcitx5/conf/rime.conf"
        orig_rc = rime_conf.read_text(encoding="utf-8", errors="replace") if rime_conf.is_file() else None
        if has_rime and (orig_rc is None or "PreeditMode=" not in orig_rc):
            desired_rc = patch_fcitx5_rime_conf(orig_rc, preedit_mode="none")
            if orig_rc != desired_rc:
                actions.append(
                    FileFixAction(
                        action_id="behavior:rime-preedit-popup",
                        category="behavior",
                        target_path=rime_conf,
                        description_en="Show Rime pinyin & cursor caret cleanly inside Fcitx5 popup (`PreeditMode=Do not show`)",
                        description_zh="在候选框上方清晰显示拼音与编辑光标（`PreeditMode=Do not show`，防浏览器/IDE 光标不可见与闪烁）",
                        original_content=orig_rc,
                        new_content=desired_rc,
                    )
                )

    # 2.10 Fix Rime Left/Right char cursor movement on librime < 1.16.0 (IME036)
    if include_rime and fw in {"fcitx5", "ibus"}:
        from .setup_flow import rime_user_dir
        from .tuner import patch_rime_navigator_custom, rime_needs_char_cursor_fix

        rdir = rime_user_dir(fw, home)
        needs_nav, nav_schema, _ = rime_needs_char_cursor_fix(rdir)
        if needs_nav and nav_schema:
            sc_file = rdir / f"{nav_schema}.custom.yaml"
            orig_sc = sc_file.read_text(encoding="utf-8", errors="replace") if sc_file.is_file() else None
            desired_sc = patch_rime_navigator_custom(orig_sc, mode="char")
            if orig_sc != desired_sc:
                actions.append(
                    FileFixAction(
                        action_id=f"rime:cursor-nav-{nav_schema}",
                        category="rime",
                        target_path=sc_file,
                        description_en=f"Enable character-by-character Left/Right cursor editing in {sc_file.name} (fixes librime < 1.16.0 syllable jump)",
                        description_zh=f"在 {sc_file.name} 中启用左右方向键逐字移动光标（修复旧版 librime 打拼音改错字时整音节跳转问题）",
                        original_content=orig_sc,
                        new_content=desired_sc,
                    )
                )

    # 3. User-local .desktop overrides for CJK-sensitive desktop apps
    if include_apps:
        user_apps_dir = home / ".local/share/applications"
        for app in snapshot.installed_apps:
            if only_apps and app.app_id not in only_apps:
                continue
            spec, reason_en, reason_zh = resolve_app_patch_spec(app, snapshot, target_framework=fw)
            if spec is None:
                continue
            try:
                source_content = app.active_path.read_text(encoding="utf-8", errors="replace")
            except OSError:
                continue
            patched = patch_desktop_content(source_content, spec)
            target_path = user_apps_dir / app.desktop_filename
            orig_target = target_path.read_text(encoding="utf-8", errors="replace") if target_path.is_file() else None
            if orig_target == patched:
                continue
            actions.append(
                FileFixAction(
                    action_id=f"app:{app.desktop_filename}",
                    category="app",
                    target_path=target_path,
                    description_en=f"Patch {app.display_name} ({app.desktop_filename}): {reason_en}",
                    description_zh=f"修复 {app.display_name}（{app.desktop_filename}）：{reason_zh}",
                    original_content=orig_target,
                    new_content=patched,
                    app_id=app.app_id,
                )
            )

    return [a for a in actions if not a.is_noop]


def format_diff_preview(actions: list[FileFixAction], lang: str = "en") -> str:
    blocks: list[str] = []
    for act in actions:
        desc = act.description_zh if lang == "zh" else act.description_en
        blocks.append(f"### [{act.action_id}] {desc}")
        blocks.append(f"    Target: {act.target_path}")
        old_lines = (act.original_content or "").splitlines(keepends=True)
        new_lines = act.new_content.splitlines(keepends=True)
        diff = difflib.unified_diff(
            old_lines,
            new_lines,
            fromfile=f"a/{act.target_path.name}" if act.original_content is not None else "/dev/null",
            tofile=f"b/{act.target_path.name}",
            n=2,
        )
        diff_text = "".join(diff)
        if diff_text:
            blocks.append(diff_text.rstrip("\n"))
        blocks.append("")
    return "\n".join(blocks).rstrip("\n")


def infer_fcitx5_addons_from_paths(paths: list[Path]) -> tuple[set[str], bool]:
    """Infer Fcitx5 addon names needing ReloadAddonConfig and whether Rime needs live deploy."""
    addons: set[str] = set()
    deploy_rime = False
    for p in paths:
        s = p.as_posix()
        if "/fcitx5/conf/" in s and p.suffix == ".conf":
            addons.add(p.stem)
        elif "/fcitx5/themes/" in s:
            addons.add("classicui")
        elif "/fcitx5/pinyin/" in s:
            addons.add("pinyin")
        elif "/fcitx5/rime/" in s:
            deploy_rime = True
    return addons, deploy_rime


def reload_fcitx5_live(
    home_dir: Path,
    *,
    paths: list[Path] | None = None,
    addons: set[str] | None = None,
    deploy_rime: bool = False,
) -> None:
    """Hot-reload Fcitx5 global config, touched addon configs, and live Rime engine (real $HOME only)."""
    try:
        if home_dir.resolve() != Path.home().resolve():
            return
    except OSError:
        return

    target_addons: set[str] = set(addons or ())
    need_deploy = deploy_rime
    if paths:
        inferred_addons, inferred_deploy = infer_fcitx5_addons_from_paths(paths)
        target_addons |= inferred_addons
        need_deploy = need_deploy or inferred_deploy

    if shutil.which("fcitx5-remote"):
        try:
            subprocess.run(
                ["fcitx5-remote", "-r"],
                capture_output=True,
                timeout=5,
                check=False,
            )
        except (OSError, subprocess.TimeoutExpired):
            pass

    if shutil.which("gdbus"):
        for addon in sorted(target_addons):
            try:
                subprocess.run(
                    [
                        "gdbus",
                        "call",
                        "--session",
                        "--dest",
                        "org.fcitx.Fcitx5",
                        "--object-path",
                        "/controller",
                        "--method",
                        "org.fcitx.Fcitx.Controller1.ReloadAddonConfig",
                        addon,
                    ],
                    capture_output=True,
                    timeout=3,
                    check=False,
                )
            except (OSError, subprocess.TimeoutExpired):
                pass
        if need_deploy:
            try:
                subprocess.run(
                    [
                        "gdbus",
                        "call",
                        "--session",
                        "--dest",
                        "org.fcitx.Fcitx5",
                        "--object-path",
                        "/controller",
                        "--method",
                        "org.fcitx.Fcitx.Controller1.SetConfig",
                        "fcitx://config/addon/rime/deploy",
                        "<''>",
                    ],
                    capture_output=True,
                    timeout=10,
                    check=False,
                )
            except (OSError, subprocess.TimeoutExpired):
                pass


def apply_fixes(
    actions: list[FileFixAction],
    home_dir: Path | None = None,
    refresh_desktop_db: bool = True,
    *,
    tag: str = "fix",
    gsettings_entries: list[dict[str, str]] | None = None,
    skip_backup: bool = False,
) -> tuple[str, Path, list[Path]]:
    """Back up all targets atomically, write new files, and refresh XDG desktop cache."""
    if not actions and not gsettings_entries:
        return "", Path(), []

    home = home_dir or Path.home()
    targets = [a.target_path for a in actions]
    if skip_backup:
        backup_id, snap_dir = "", Path()
    else:
        backup_id, snap_dir = create_backup(
            targets,
            tag=tag,
            home_dir=home,
            gsettings_entries=gsettings_entries,
        )

    written: list[Path] = []
    touched_apps = False
    touched_fcitx5 = False
    touched_daemon = False
    touched_rime_dirs: set[Path] = set()
    for act in actions:
        act.target_path.parent.mkdir(parents=True, exist_ok=True)
        act.target_path.write_text(act.new_content, encoding="utf-8")
        written.append(act.target_path)
        if act.category == "app":
            touched_apps = True
        if act.category in {"profile", "behavior", "rime"}:
            touched_fcitx5 = True
        if act.category == "daemon":
            touched_daemon = True
        if act.category == "rime" and act.target_path.parent.name == "rime":
            touched_rime_dirs.add(act.target_path.parent)

    if refresh_desktop_db and touched_rime_dirs and shutil.which("rime_deployer"):
        for rdir in sorted(touched_rime_dirs):
            build_dir = rdir / "build"
            build_dir.mkdir(parents=True, exist_ok=True)
            try:
                subprocess.run(
                    ["rime_deployer", "--build", str(rdir), "/usr/share/rime-data", str(build_dir)],
                    capture_output=True,
                    timeout=30,
                    check=False,
                )
            except (OSError, subprocess.TimeoutExpired):
                pass

    if refresh_desktop_db and touched_apps:
        user_apps_dir = home / ".local/share/applications"
        try:
            subprocess.run(
                ["update-desktop-database", str(user_apps_dir)],
                capture_output=True,
                timeout=5,
                check=False,
            )
        except OSError:
            pass

    if refresh_desktop_db and (touched_fcitx5 or any("/fcitx5/" in p.as_posix() for p in written)):
        reload_fcitx5_live(home, paths=written, deploy_rime=bool(touched_rime_dirs))

    if refresh_desktop_db and touched_daemon and home.resolve() == Path.home().resolve() and shutil.which("systemctl"):
        for scmd in (
            ["systemctl", "--user", "daemon-reload"],
            ["systemctl", "--user", "stop", "org.freedesktop.IBus.session.GNOME.service"],
        ):
            try:
                subprocess.run(scmd, capture_output=True, timeout=5, check=False)
            except (OSError, subprocess.TimeoutExpired):
                pass

    return backup_id, snap_dir, written
