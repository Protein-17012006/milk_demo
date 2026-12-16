"""Runs one step as a child process at Idle priority: its output kept, its time limit, and its whole process tree killed."""

from __future__ import annotations

import json
import os
import signal
import subprocess
import sys
import threading
import time
from collections import deque
from collections.abc import Callable
from pathlib import Path

from ops.cycle_state import Layout
from training.store_view.holdout_days import HOLDOUT_DAYS_ENV

IDLE_PRIORITY_CLASS = 0x00000040  # subprocess.IDLE_PRIORITY_CLASS, defined on Windows only


TAIL_LINES = 20


STEPS_FILE = "steps.json"  # each step's attempts: when they started and ended, and their exit codes


def step_env(layout: Layout) -> dict[str, str]:
    """Every step's environment: this process's (the machine's AWS profile among it), the held-out days file that
    holdout() reads (held-out days never enter training), unbuffered UTF-8 output."""
    extra = {HOLDOUT_DAYS_ENV: str(layout.holdout_file), "PYTHONUNBUFFERED": "1", "PYTHONIOENCODING": "utf-8"}
    return {**os.environ, **extra}


def _echo(text: str) -> None:
    """Into this process's output (milk-ops keeps it in runs/<id>/stage<N>.log), whatever its code page."""
    out = sys.stdout
    if out is None:
        return
    try:
        out.write(text)
    except UnicodeEncodeError:
        encoding = out.encoding or "ascii"
        out.write(text.encode(encoding, "replace").decode(encoding))
    out.flush()


class StepTimedOut(Exception):
    """A step ran past its time and was killed, with every process it had started."""


def kill_tree(pid: int) -> None:
    """Ends a step and every process it started: a venv's python.exe runs the real interpreter as its child, and
    training starts data-loading workers. Windows: taskkill /T /F; elsewhere the step's process group (run_idle starts
    it in a session of its own), else the process."""
    if sys.platform == "win32":
        try:
            subprocess.run(["taskkill", "/T", "/F", "/PID", str(pid)], capture_output=True, timeout=60, check=False)
        except (OSError, subprocess.SubprocessError):
            try:
                os.kill(pid, signal.SIGTERM)  # TerminateProcess: the step itself at least
            except OSError:
                pass
        return
    try:
        os.killpg(pid, signal.SIGKILL)
    except OSError:
        try:
            os.kill(pid, signal.SIGKILL)
        except OSError:
            pass


def run_idle(
    argv: list[str],
    cwd: Path,
    env: dict,
    timeout_s: float | None = None,
    kill: Callable[[int], None] = kill_tree,
) -> tuple[int, str]:
    """Runs one step at Idle priority (on Windows), passing its output on; returns its exit code and the last 20 lines
    of its output (stderr included). Past `timeout_s` the step's process tree is killed (`kill` with the step's pid)
    and StepTimedOut is raised."""
    tail: deque[str] = deque(maxlen=TAIL_LINES)
    windows = sys.platform == "win32"
    timed_out = threading.Event()
    with subprocess.Popen(
        argv,
        cwd=cwd,
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        encoding="utf-8",
        errors="replace",
        creationflags=IDLE_PRIORITY_CLASS if windows else 0,
        start_new_session=not windows,  # its own process group, which kill_tree ends as a whole
    ) as proc:

        def expire() -> None:
            if proc.poll() is None:
                timed_out.set()
                kill(proc.pid)

        timer = None if timeout_s is None else threading.Timer(timeout_s, expire)
        if timer is not None:
            timer.daemon = True
            timer.start()
        try:
            for line in proc.stdout:  # ends once every process holding the pipe has ended
                _echo(line)
                tail.append(line.rstrip("\r\n"))
            code = proc.wait()
        finally:
            if timer is not None:
                timer.cancel()
                timer.join()
    if timed_out.is_set():
        raise StepTimedOut(f"killed after {timeout_s:g} s")
    return code, "\n".join(tail)


def _retrying(write: Callable[[], None], tries: int = 10, wait_s: float = 0.2) -> None:
    """On Windows a file cannot be replaced while another process has it open (milk-ops reads state.json every
    minute): PermissionError until it is closed, so try again."""
    for attempt in range(tries):
        try:
            write()
            return
        except PermissionError:
            if attempt == tries - 1:
                raise
            time.sleep(wait_s)


def _write_json(path: Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(data, indent=1, ensure_ascii=False), encoding="utf-8")
    _retrying(lambda: os.replace(tmp, path))
