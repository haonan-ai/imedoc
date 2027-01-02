"""Background setup job runner with single-prompt `pkexec` batching and live log streaming for `imedoc ui`."""

from __future__ import annotations

import os
import secrets
import shlex
import shutil
import subprocess
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .backup import create_backup, snapshot_gsettings_keys
from .fixer import apply_fixes, plan_fixes
from .models import SetupPreset
from .probe import SystemProbe
from .setup_flow import (
    SetupStep,
    _fallback_mirror_command,
    build_setup_plan,
)
from .tuner import build_rime_grammar_custom, patch_rime_default_custom, patch_wanxiang_custom

MAX_LOG_LINES = 600


@dataclass
class JobStepState:
    index: int
    kind: str
    description: str
    command_display: str
    status: str = "pending"  # pending | running | done | failed | skipped | cancelled


@dataclass
class SetupJob:
    job_id: str
    preset_id: str
    status: str = "running"  # running | succeeded | failed | cancelled
    started_at: float = field(default_factory=time.time)
    finished_at: float | None = None
    backup_id: str = ""
    error: str = ""
    steps: list[JobStepState] = field(default_factory=list)
    logs: list[str] = field(default_factory=list)
    cancel_requested: bool = False
    _active_proc: subprocess.Popen[str] | None = field(default=None, repr=False)

    def append_log(self, line: str) -> None:
        clean = line.rstrip("\r\n")
        if not clean:
            return
        self.logs.append(clean)
        if len(self.logs) > MAX_LOG_LINES:
            del self.logs[: len(self.logs) - MAX_LOG_LINES]

    def to_dict(self) -> dict[str, Any]:
        total = len(self.steps)
        done_cnt = sum(1 for s in self.steps if s.status in {"done", "skipped"})
        pct = round((done_cnt / total) * 100) if total else (100 if self.status == "succeeded" else 0)
        if self.status == "succeeded":
            pct = 100
        return {
            "job_id": self.job_id,
            "preset_id": self.preset_id,
            "status": self.status,
            "progress_pct": pct,
            "backup_id": self.backup_id,
            "error": self.error,
            "elapsed_s": round((self.finished_at or time.time()) - self.started_at, 1),
            "steps": [
                {
                    "index": s.index,
                    "kind": s.kind,
                    "description": s.description,
                    "command": s.command_display,
                    "status": s.status,
                }
                for s in self.steps
            ],
            "logs": list(self.logs[-250:]),
        }


def strip_sudo_prefix(command: tuple[str, ...]) -> tuple[str, ...]:
    if command and command[0] == "sudo":
        return command[1:]
    return command


def batch_privileged_steps_for_pkexec(steps: list[SetupStep], *, pkexec_bin: str = "pkexec") -> list[SetupStep]:
    """Collapse consecutive `requires_sudo=True` steps into a single Polkit `pkexec` prompt.

    Only commands produced internally by `build_setup_plan` are passed here; every token is
    shell-escaped with `shlex.join` so there is zero shell injection surface.
    """
    out: list[SetupStep] = []
    idx = 0
    n = len(steps)
    while idx < n:
        st = steps[idx]
        if not st.requires_sudo:
            out.append(st)
            idx += 1
            continue

        group: list[SetupStep] = []
        while idx < n and steps[idx].requires_sudo:
            group.append(steps[idx])
            idx += 1

        if len(group) == 1:
            bare = strip_sudo_prefix(group[0].command)
            out.append(
                SetupStep(
                    kind=group[0].kind,
                    command=(pkexec_bin, *bare),
                    description_en=group[0].description_en,
                    description_zh=group[0].description_zh,
                    requires_sudo=True,
                )
            )
        else:
            joined = " && ".join(shlex.join(strip_sudo_prefix(g.command)) for g in group)
            desc_en = " ; ".join(g.description_en for g in group)
            desc_zh = "；".join(g.description_zh for g in group)
            out.append(
                SetupStep(
                    kind=group[0].kind,
                    command=(pkexec_bin, "sh", "-c", joined),
                    description_en=f"[Single password prompt] {desc_en}",
                    description_zh=f"[单次图形密码弹窗] {desc_zh}",
                    requires_sudo=True,
                )
            )
    return out


def has_gui_pkexec() -> bool:
    """Return True if `pkexec` is available and a graphical session display is present."""
    if shutil.which("pkexec") is None:
        return False
    return bool(os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY"))


class SetupJobManager:
    """Thread-safe manager ensuring at most one concurrent setup job with real-time progress streaming."""

    def __init__(
        self,
        *,
        command_runner: Callable[[list[str], Callable[[str], None], SetupJob], int] | None = None,
        auto_mirror_probe_fn: Callable[[str, float], bool] | None = None,
    ) -> None:
        self._lock = threading.Lock()
        self._jobs: dict[str, SetupJob] = {}
        self._active_job_id: str | None = None
        self._command_runner = command_runner
        self._auto_mirror_probe_fn = auto_mirror_probe_fn

    def get_job(self, job_id: str) -> dict[str, Any] | None:
        with self._lock:
            job = self._jobs.get(job_id)
            return job.to_dict() if job else None

    def active_job_id(self) -> str | None:
        with self._lock:
            if self._active_job_id:
                job = self._jobs.get(self._active_job_id)
                if job and job.status == "running":
                    return self._active_job_id
                self._active_job_id = None
            return None

    def cancel_job(self, job_id: str) -> bool:
        with self._lock:
            job = self._jobs.get(job_id)
            if not job or job.status != "running":
                return False
            job.cancel_requested = True
            proc = job._active_proc
        if proc is not None:
            try:
                proc.terminate()
            except OSError:
                pass
        return True

    def start_setup_job(
        self,
        probe: SystemProbe,
        *,
        framework: str | None = None,
        engine: str | None = None,
        rime_dict: str | None = None,
        schema: str | None = None,
        mirror: str | None = None,
        with_grammar: bool = False,
        apply_post_fix: bool = True,
        lang: str = "zh",
        use_pkexec: bool = True,
    ) -> tuple[SetupJob, PresetAndSteps]:
        with self._lock:
            if self._active_job_id:
                existing = self._jobs.get(self._active_job_id)
                if existing and existing.status == "running":
                    raise RuntimeError("A setup job is already running.")

        snap = probe.collect()
        preset, raw_steps = build_setup_plan(
            snap,
            framework=framework,
            engine=engine,
            rime_dict=rime_dict if (engine or "rime") == "rime" else None,
            schema=schema if (engine or "rime") == "rime" else None,
            mirror=mirror,
            with_grammar=with_grammar and (engine or "rime") == "rime",
            probe_fn=self._auto_mirror_probe_fn,
        )

        needs_sudo = any(s.requires_sudo for s in raw_steps)
        if needs_sudo and use_pkexec and self._command_runner is None and not has_gui_pkexec():
            raise PermissionError(
                "未检测到图形提权环境（pkexec + DISPLAY/WAYLAND_DISPLAY）；请复制上方命令在终端中运行。"
                if lang == "zh"
                else "No graphical Polkit session (pkexec + DISPLAY/WAYLAND_DISPLAY) detected; copy and run the CLI command in a terminal."
            )

        steps = batch_privileged_steps_for_pkexec(raw_steps) if (needs_sudo and use_pkexec) else raw_steps

        job_id = secrets.token_hex(8)
        step_states = [
            JobStepState(
                index=i,
                kind=st.kind,
                description=st.description_zh if lang == "zh" else st.description_en,
                command_display=" ".join(st.command),
            )
            for i, st in enumerate(steps, start=1)
        ]
        if apply_post_fix:
            step_states.append(
                JobStepState(
                    index=len(step_states) + 1,
                    kind="post-fix",
                    description="自动修复桌面应用输入法兼容与环境变量" if lang == "zh" else "Auto-fix desktop app IME overrides & env",
                    command_display="imedoc fix",
                )
            )

        job = SetupJob(job_id=job_id, preset_id=preset.preset_id, steps=step_states)
        with self._lock:
            self._jobs[job_id] = job
            self._active_job_id = job_id

        worker = threading.Thread(
            target=self._run_worker,
            args=(job, probe, preset, steps, apply_post_fix, lang),
            daemon=True,
        )
        worker.start()
        return job, PresetAndSteps(preset=preset, steps=steps)

    def _default_run_cmd(self, cmd: list[str], on_line: Callable[[str], None], job: SetupJob) -> int:
        env = {**os.environ, "DEBIAN_FRONTEND": "noninteractive", "GIT_TERMINAL_PROMPT": "0"}
        proc = subprocess.Popen(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            errors="replace",
            env=env,
        )
        with self._lock:
            job._active_proc = proc
        try:
            assert proc.stdout is not None
            for line in proc.stdout:
                on_line(line)
                if job.cancel_requested:
                    proc.terminate()
                    break
            return proc.wait()
        finally:
            with self._lock:
                job._active_proc = None

    def _exec_cmd(self, cmd: list[str], job: SetupJob) -> int:
        runner = self._command_runner or self._default_run_cmd
        return runner(cmd, job.append_log, job)

    def _run_worker(
        self,
        job: SetupJob,
        probe: SystemProbe,
        preset: SetupPreset,
        steps: list[SetupStep],
        apply_post_fix: bool,
        lang: str,
    ) -> None:
        try:
            snap = probe.collect()
            home = snap.home_dir
            pre_targets: list[Path] = []
            gs_keys: list[tuple[str, str]] = []
            for st in steps:
                if st.kind == "im-config":
                    pre_targets.append(home / ".xinputrc")
                elif st.kind in {"rime-default-custom", "rime-wanxiang-custom", "rime-grammar-custom"}:
                    pre_targets.append(Path(st.command[1]))
                elif st.kind == "gsettings" and len(st.command) >= 4:
                    gs_keys.append((st.command[2], st.command[3]))
            if apply_post_fix:
                predicted = plan_fixes(snap, target_framework=preset.framework, fcitx5_im_name=preset.fcitx5_im_name or None)
                pre_targets.extend(a.target_path for a in predicted)
            gs_snap = snapshot_gsettings_keys(gs_keys)
            if pre_targets or gs_snap:
                bid, _ = create_backup(pre_targets, tag="ui-setup", home_dir=home, gsettings_entries=gs_snap or None)
                job.backup_id = bid
                job.append_log(f"[imedoc] 已创建 SHA-256 回滚快照：{bid}" if lang == "zh" else f"[imedoc] Created rollback snapshot: {bid}")

            for i, st in enumerate(steps):
                if job.cancel_requested:
                    for rem in job.steps[i:]:
                        rem.status = "cancelled"
                    job.status = "cancelled"
                    job.error = "Cancelled by user"
                    return

                st_state = job.steps[i]
                st_state.status = "running"
                job.append_log(f"==> [{i + 1}/{len(job.steps)}] {st_state.description}")

                if st.kind == "rime-default-custom":
                    target = Path(st.command[1])
                    schema_id = st.command[2] if len(st.command) > 2 else "rime_ice"
                    target.parent.mkdir(parents=True, exist_ok=True)
                    orig = target.read_text(encoding="utf-8", errors="replace") if target.is_file() else None
                    target.write_text(patch_rime_default_custom(orig, schema_id=schema_id), encoding="utf-8")
                    st_state.status = "done"
                    continue
                if st.kind == "rime-wanxiang-custom":
                    target = Path(st.command[1])
                    algebra = st.command[2] if len(st.command) > 2 else "全拼"
                    target.parent.mkdir(parents=True, exist_ok=True)
                    orig = target.read_text(encoding="utf-8", errors="replace") if target.is_file() else None
                    target.write_text(patch_wanxiang_custom(orig, algebra_name=algebra), encoding="utf-8")
                    st_state.status = "done"
                    continue
                if st.kind == "rime-grammar-custom":
                    target = Path(st.command[1])
                    target.parent.mkdir(parents=True, exist_ok=True)
                    target.write_text(build_rime_grammar_custom(), encoding="utf-8")
                    st_state.status = "done"
                    continue
                if st.kind == "git-clone":
                    dest = Path(st.command[-1])
                    if dest.exists():
                        backup_target = dest.parent / f"{dest.name}.bak-imedoc"
                        n_bak = 1
                        while backup_target.exists():
                            backup_target = dest.parent / f"{dest.name}.bak-imedoc-{n_bak}"
                            n_bak += 1
                        shutil.move(str(dest), str(backup_target))
                    dest.parent.mkdir(parents=True, exist_ok=True)
                elif st.kind == "download-gram":
                    Path(st.command[-2]).parent.mkdir(parents=True, exist_ok=True)
                elif st.kind == "gsettings" and self._command_runner is None and shutil.which("gsettings") is None:
                    st_state.status = "skipped"
                    continue
                elif st.kind == "rime-deploy":
                    if self._command_runner is None and shutil.which("rime_deployer") is None:
                        st_state.status = "skipped"
                        continue
                    Path(st.command[-1]).mkdir(parents=True, exist_ok=True)

                rc = self._exec_cmd(list(st.command), job)
                if rc != 0 and not job.cancel_requested and st.kind in {"git-clone", "download-gram"}:
                    retry_cmd = _fallback_mirror_command(st, probe_fn=self._auto_mirror_probe_fn)
                    if retry_cmd is not None:
                        job.append_log(f"[imedoc] 直连失败，自动切换镜像重试：{' '.join(retry_cmd)}")
                        if st.kind == "git-clone":
                            dest = Path(retry_cmd[-1])
                            if dest.exists():
                                shutil.rmtree(dest, ignore_errors=True)
                        rc = self._exec_cmd(list(retry_cmd), job)

                if job.cancel_requested:
                    st_state.status = "cancelled"
                    job.status = "cancelled"
                    job.error = "Cancelled by user"
                    return
                if rc != 0:
                    st_state.status = "failed"
                    job.status = "failed"
                    job.error = f"Step failed (exit {rc}): {st_state.command_display}"
                    return
                st_state.status = "done"

            if apply_post_fix and job.steps and job.steps[-1].kind == "post-fix":
                pf_state = job.steps[-1]
                pf_state.status = "running"
                job.append_log(f"==> [{len(job.steps)}/{len(job.steps)}] {pf_state.description}")
                fresh = probe.collect()
                actions = plan_fixes(fresh, target_framework=preset.framework, fcitx5_im_name=preset.fcitx5_im_name or None)
                if actions:
                    bid, _, written = apply_fixes(actions, home_dir=fresh.home_dir, tag="ui-setup-fix", skip_backup=bool(job.backup_id))
                    if bid and not job.backup_id:
                        job.backup_id = bid
                    job.append_log(f"[imedoc] 已自动修复 {len(written)} 项用户态应用与环境配置。" if lang == "zh" else f"[imedoc] Applied {len(written)} user-local fixes.")
                else:
                    job.append_log("[imedoc] 桌面应用与环境变量均已就绪。" if lang == "zh" else "[imedoc] Desktop apps and env vars are already clean.")
                pf_state.status = "done"

            job.status = "succeeded"
            job.append_log(
                "[imedoc] 全部安装配置完成！注销重新登录后即可在所有应用流畅打中文。"
                if lang == "zh"
                else "[imedoc] Setup complete! Log out and log back in to start typing."
            )
        except (OSError, RuntimeError, ValueError, subprocess.SubprocessError) as exc:
            job.status = "failed"
            job.error = str(exc)
            job.append_log(f"[imedoc] ERROR: {exc}")
        finally:
            job.finished_at = time.time()
            with self._lock:
                if self._active_job_id == job.job_id:
                    self._active_job_id = None


@dataclass(frozen=True)
class PresetAndSteps:
    preset: SetupPreset
    steps: list[SetupStep]
