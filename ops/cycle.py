"""One stage of a slow-loop training run (operations loop part 4, spec 5.3), on the counting machine.

    python -m ops.cycle --root C:\\Users\\huyho\\Datagent --camera CAM-S01-A --run train-20261130-2200 --stage 1

milk-ops starts it detached at Idle priority; a person may run a stage by hand the same way. Each step is one
`python -m ...` command in its own venv (.venv-ops, .venv-label, .venv-sam3 or the worker's .venv), run from the repo at
Idle priority with the held-out days file in MILK_HOLDOUT_DAYS. A step that is done is never run again, so a stage started
again, after a pause or a restart of the machine, goes on from its first step not done. A step that uses the GPU starts
only at night, and not after its start limit. Exit codes of a step: 0 done; 3 the stage pauses until another night
(the night is over, the GPU is busy); 4 a gate failed, 5 the data failed: the run is done with that outcome; any other
code fails the run. While a step runs, the heartbeat in state.json is renewed every minute (milk-ops restarts a stage
whose heartbeat stopped); a step running past its kill time (kill_hours) is killed with every process it started and
fails the run. Stage 2 reads live.json once, when it starts: it trains from that release, its base, to the end.
Every run of a stage ends by writing the run's record, runs/<id>/run.json (spec 5.11). Five optional settings, absent
by default (a `null` value means the key is off). `label_release`: the proposers use that release's Slide weights and its own folders proposals/<group>@<release>
and proposals/<group>_holdout@<release>. The value is fixed for a run when its stage 1 first starts (no step done yet,
kept in state.json); a change takes effect at the next run. Review answers are then placed by position on the run's own
proposals folder (runs/<id>/proposals), and they keep being placed by position after the setting is removed for as long
as a folder proposals/<group>@... exists, so that folder is not a cache and must not be deleted by hand. `bench_file`
names a benchmark file (a path under the root) that the dataset step passes as --bench, so benchmark frames stay out of
the training set. `closed_stall_hours`: ["22:00", "06:00"] writes the closed-stall negative frames of those hours as
whole windows (its own key: the `night` setting is the loop's GPU hours and may be widened for scheduling).
`light_share` adds light-changed copies of the training frames. `box_source`: "sam3" makes the proposers find the cans
with SAM 3 (the weights folder _sam3/sam3, in .venv-sam3) in the place of YOLOE; segments already proposed keep theirs.

This process never writes live.json, never restarts the worker and never writes DynamoDB: only the steps it launches
read AWS, and only push writes to it (the review frames). Standard library only, like milk-ops' venv: no numpy, cv2 or
torch here.
"""

from __future__ import annotations

import argparse
import json
import sys
import threading
from collections.abc import Callable, Iterable
from datetime import datetime, timedelta
from pathlib import Path

from ops.cycle_process import STEPS_FILE, StepTimedOut, _echo, _retrying, _write_json, run_idle, step_env
from ops.cycle_record import head_commit, write_run_record
from ops.cycle_state import Layout, RunState, in_night, load_settings, read_run, write_run
from ops.cycle_steps import KILL_GRACE_MIN, STAGE1, STAGE2, Step, live_id
from training.store_view.holdout_days import ICT

PAUSE_EXITS = {3}


OUTCOME_EXITS = {4: "gate_failed", 5: "data_failed"}


DEFAULT_STEP_TIMEOUT_HOURS = 6  # settings step_timeout_hours: a step running longer is killed and fails the run (R38)


_ENDED = ("done", "failed")


def review_cutoff(pushed_at: datetime, night: Iterable[str], at: str) -> datetime:
    """When the review frames stop being waited for: `at` (21:00) of the day after the night they were pushed in.
    Pushed in the night after midnight, that is the push's own day; before midnight, or outside the night, the next."""
    start, end = night
    pushed = pushed_at.astimezone(ICT)
    day = pushed.date()
    if not (in_night(pushed, (start, end)) and pushed.strftime("%H:%M") < end):
        day += timedelta(days=1)
    hour, minute = (int(v) for v in at.split(":"))
    return datetime(day.year, day.month, day.day, hour, minute, tzinfo=ICT)


def _note_attempt(run_dir: Path, step: str, **fields) -> None:
    """steps.json: a new attempt of the step when `fields` has started_at, else the last attempt completed."""
    path = run_dir / STEPS_FILE
    try:
        steps = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        steps = {}
    attempts = steps.setdefault(step, [])
    if "started_at" in fields or not attempts:
        attempts.append(fields)
    else:
        attempts[-1].update(fields)
    _write_json(path, steps)


def _iso(moment: datetime) -> str:
    return moment.astimezone(ICT).isoformat(timespec="seconds")


def _describe(exc: BaseException) -> str:
    return f"{type(exc).__name__}: {exc}"


def _fail(state: RunState, step: str, message: str, at: str) -> None:
    """The run failed at `step`; `error` is what went wrong only, the step being in `step` (R37)."""
    state.status, state.step, state.error, state.ended_at = "failed", step, message, at


def _next_clock(after: datetime, clock: str) -> datetime:
    """The next time the clock reads `clock` (HH:MM) after `after`."""
    hour, minute = (int(v) for v in clock.split(":"))
    at = after.replace(hour=hour, minute=minute, second=0, microsecond=0)
    return at if at > after else at + timedelta(days=1)


def kill_hours(step: Step, settings: dict, start: datetime) -> float:
    """How long a step started at `start` may run before it is killed (R38, R43): one that stops itself at its
    --until or --deadline, until an hour after that time (06:45 for the proposers, 06:30 for training); the gate,
    until an hour after the night or step_timeout_hours, whichever comes first; any other, step_timeout_hours."""
    if step.stops_at is not None:
        kill = _next_clock(start, step.stops_at(settings)) + timedelta(minutes=KILL_GRACE_MIN)
        return (kill - start).total_seconds() / 3600
    hours = float(settings.get("step_timeout_hours", DEFAULT_STEP_TIMEOUT_HOURS))
    if step.killed_by is not None:
        hours = min(hours, (_next_clock(start, step.killed_by(settings)) - start).total_seconds() / 3600)
    return hours


def _failure(code: int | None, output: str) -> str:
    """What a failed step says: its last line first (the exception or the CLI's error, what a Stopped row's 300
    characters can show), then its last 20 lines."""
    lines = [line for line in output.splitlines() if line.strip()]
    if not lines:
        return f"exit {code} without output"
    return output if len(lines) == 1 else f"{lines[-1]}\n{output}"


def _detail(run_dir: Path, step: Step, output: str) -> dict:
    """The numbers behind an outcome: the step's JSON file (a list is its failures), else its last output lines."""
    if step.detail:
        try:
            data = json.loads((run_dir / step.detail).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            data = None
        if isinstance(data, dict):
            return data
        if isinstance(data, list):
            return {"failures": [str(item) for item in data]}
    return {"output": output}


def _with_heartbeat(run: Callable[[], tuple[int, str]], beat: Callable[[], None], every_s: float) -> tuple[int, str]:
    stop = threading.Event()

    def beating() -> None:
        while not stop.wait(every_s):
            try:
                beat()
            except Exception as exc:  # a missed beat must not end the step; the next one tries again
                print(f"heartbeat not written: {_describe(exc)}", file=sys.stderr)

    thread = threading.Thread(target=beating, name="heartbeat", daemon=True)
    thread.start()
    try:
        return run()
    finally:
        stop.set()
        thread.join()


def _attempt(layout, state, step, settings, call, now, every_s, save, env) -> tuple[int | None, str]:
    """Builds the step's command and runs it with a heartbeat; (None, reason) when it could not be run."""
    run_dir = layout.runs / state.id
    try:
        venv = step.venv(settings) if callable(step.venv) else step.venv
        argv = [str(layout.python(venv)), "-m", *step.args(layout, state, settings)]
    except Exception as exc:  # an input the steps before should have made is missing or unreadable
        return None, _describe(exc)
    start = now()
    started, hours = _iso(start), kill_hours(step, settings, start)
    _bookkeeping(lambda: _note_attempt(run_dir, step.name, started_at=started, argv=argv))
    _echo(f"[{started}] {step.name}: {' '.join(argv)}\n")

    def beat() -> None:
        state.heartbeat_at = _iso(now())
        save()

    try:
        code, output = _with_heartbeat(lambda: call(argv, layout.repo, env, timeout_s=hours * 3600), beat, every_s)
    except StepTimedOut:  # the heartbeat stopped with the step
        code, output = None, f"timed out after {hours:.3g} h"
    except Exception as exc:  # the venv's python is missing, say
        code, output = None, _describe(exc)
    ended = _iso(now())
    _bookkeeping(lambda: _note_attempt(run_dir, step.name, ended_at=ended, exit=code))
    _echo(f"[{ended}] {step.name}: exit {code}\n")
    return code, output


def _bookkeeping(write: Callable[[], None]) -> None:
    """A note for the run's record (steps.json): best-effort, as a failed note must never undo a step that succeeded
    (it would leave the step not done, and a restart would run it again)."""
    try:
        write()
    except Exception as exc:
        print(f"steps.json not written: {_describe(exc)}", file=sys.stderr)


def _stage(layout, state, stage, settings, call, now, every_s, save) -> None:
    run_dir, steps = layout.runs / state.id, STAGE1 if stage == 1 else STAGE2
    state.stage, state.status, state.heartbeat_at = stage, f"stage{stage}_running", _iso(now())
    if stage == 1 and not state.done:  # nothing has used the label release yet: this start fixes it for the run
        state.label_release = settings.get("label_release") or None
    settings = {k: v for k, v in settings.items() if k != "label_release"}  # every step sees the run's own value
    if state.label_release:
        settings["label_release"] = state.label_release
    if stage == 2 and state.stage2_started_at is None:
        try:
            state.base_release = live_id(layout)  # the release this training starts from
        except Exception as exc:
            _fail(state, "start", _describe(exc), _iso(now()))
            save()
            return
        state.stage2_started_at = state.heartbeat_at
    save()
    env = step_env(layout)
    for step in steps:
        if step.name in state.done:
            continue
        state.step, state.heartbeat_at = step.name, _iso(now())
        if step.gpu:
            start, end = settings["night"]
            if not in_night(now(), (start, step.start_by(settings) if step.start_by else end)):
                state.status = f"stage{stage}_paused"  # until a night
                save()
                return
        save()
        code, output = _attempt(layout, state, step, settings, call, now, every_s, save, env)
        state.heartbeat_at = _iso(now())
        if code == 0:
            if step.stamp:
                setattr(state, step.stamp, state.heartbeat_at)
            state.done.append(step.name)
            save()
            continue
        if code in PAUSE_EXITS:
            state.status = f"stage{stage}_paused"
        elif code in OUTCOME_EXITS:
            outcome = {"result": OUTCOME_EXITS[code], "step": step.name, "detail": _detail(run_dir, step, output)}
            state.status, state.outcome, state.ended_at = "done", outcome, state.heartbeat_at
        else:
            _fail(state, step.name, _failure(code, output), state.heartbeat_at)
        save()
        return
    try:
        if stage == 1:
            pushed = json.loads((run_dir / "pushed.json").read_text(encoding="utf-8"))
            state.review_audits = [str(a) for a in pushed["audits"]]  # pushed now or by an earlier attempt (R14)
            state.pushed_at = state.pushed_at or _iso(now())
            cutoff = review_cutoff(
                datetime.fromisoformat(state.pushed_at), settings["night"], settings["review_cutoff"]
            )
            state.status, state.cutoff = "stage1_done", _iso(cutoff)
        else:
            made = json.loads((run_dir / "result.json").read_text(encoding="utf-8"))["release"]
            state.outcome = {"result": "passed", "step": "result", "detail": {"release": made}}
            state.status, state.ended_at = "done", _iso(now())
        state.step = None
    except Exception as exc:  # what the stage's last step wrote cannot be read
        _fail(state, steps[-1].name, _describe(exc), _iso(now()))
    save()


def run_stage(
    layout: Layout,
    run_id: str,
    stage: int,
    settings: dict,
    call: Callable[..., tuple[int, str]] = run_idle,
    now: Callable[[], datetime] = lambda: datetime.now(ICT),
    beat_every_s: float = 60,
) -> RunState:
    """Runs the steps of `stage` that are not done, then writes the run's record; returns the state it leaves. A run
    that ended (done or failed) is never run again; stage 2 does not start before stage 1 is done (it would train on
    labels nobody proposed), and the state is left as it was."""
    if stage not in (1, 2):
        raise ValueError(f"stage {stage!r}: a run has stages 1 and 2")
    state = read_run(layout, run_id)
    if stage == 2 and state.status not in _ENDED and STAGE1[-1].name not in state.done:
        raise ValueError(f"{run_id}: stage 1 is not done, so stage 2 cannot start")
    lock = threading.Lock()  # the heartbeat writes from its own thread

    def save() -> None:
        with lock:
            _retrying(lambda: write_run(layout, state))

    try:
        if state.status not in _ENDED:
            _stage(layout, state, stage, settings, call, now, beat_every_s, save)
    finally:
        try:
            write_run_record(layout, state, head_commit(layout.repo))
        except Exception as exc:
            print(f"run record not written: {_describe(exc)}", file=sys.stderr)
    return state


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run one stage of a slow-loop training run.")
    parser.add_argument("--root", required=True, type=Path, help="the Datagent root")
    parser.add_argument("--camera", required=True)
    parser.add_argument("--run", required=True)
    parser.add_argument("--stage", required=True, type=int, choices=(1, 2))
    args = parser.parse_args(argv)
    layout = Layout(args.root, args.camera)
    state = run_stage(layout, args.run, args.stage, load_settings(layout))
    _echo(f"{state.id}: {state.status}" + (f" at {state.step}" if state.step else "") + "\n")
    return 1 if state.status == "failed" else 0


if __name__ == "__main__":
    raise SystemExit(main())
