"""What the job runner does next, from what it has just read. Nothing here touches AWS, the disk or the worker.

The runner reads four things each turn: live.json (the pointer: what the worker loads at its next start), the
camera's rows of the model-versions table (the state row and one row per release), the release folders on disk, and
candidate-status.json (what the worker says about the candidate it runs). next_steps turns them into an ordered list
of steps; the runner carries them out one by one and reads everything again on its next turn. Every step is safe to
do twice, so a runner that died half-way is finished, not repeated, by the next turn.

Steps:
    ("init_state", pointer)          first run: write the state row from the pointer
    ("register", id)                 a release folder without a row: write its row
    ("adopt", pointer)               live.json was changed by hand: the table follows the disk
    ("start_parallel", id)           put a waiting release beside the live one
    ("stop", id, reason)             take a candidate out: it stopped itself, restarts the worker, draws at night
                                     more than the live release does, or failed the label-free comparison
    ("fail", request_id, message)    answer a request "no"
    ("mark_discarded", request_id, id) discard a release that is not running: only its row changes
    ("point", pointer)               write live.json for the request in hand
    ("restart_worker",)              for a request; or alone, when the worker runs something else than live.json names
    ("confirm", request_id, version) wait for the worker to say it runs `version`, then answer the request
    ("sync_status", id, numbers)     copy the worker's numbers about the candidate to its row
    ("label_free_compare", id)       a loop-made parallel release has run its days: compare it with the live one
    ("label_free_pass", id, result)  the comparison passed: write it to the release's row (a put-live now opens)

cycle_steps (the slow loop, at the end of this file) returns at most one step of its own:
    ("holdout_draw", start)          draw the next held-out days, starting on `start`
    ("cycle_start", id, trigger)     begin a training run ("schedule" or "labels")
    ("cycle_launch", id, stage)      start or resume a stage, at night
    ("cycle_restart", id, stage)     a stage stopped beating: start it again
    ("cycle_fail", id, reason)       it stopped beating too often: end the run as failed
    ("cycle_record", id)             write the Stopped row of a run that did not pass
    ("mark_fed_back", release_id)    the live release came from a run: its labels have been used
    ("sync_training", summary)       copy the summary of the loop to the state row
"""

from __future__ import annotations

import json
from datetime import date, datetime, time, timedelta, timezone
from typing import TYPE_CHECKING

from model_versions import request_running

from milk.release import Pointer
from ops.cycle_state import RunState, in_night, new_run_id

if TYPE_CHECKING:
    from ops.audit_facts import Facts

NIGHT_FRAMES = 100  # frames without the display a candidate must have read before the night rule speaks
NIGHT_LIMIT = 1.0  # named boxes per 100 such frames beyond the live release's; more stops the candidate
# The backend's rule for "the shelf is in view" (backend/shelf.py PRODUCTS_MIN_BOXES / PRODUCTS_MIN_CONF), copied here
# because ops cannot import backend/; a test pins them equal.
LIVE_SHELF_BOXES = 3
LIVE_SHELF_CONF = 0.8
RESTARTS = 3
RESTART_WINDOW_S = 15 * 60
REQUEST_TTL_S = 30 * 60  # a request nobody began within this time is answered no, not carried out late
EXPIRED = (
    "The counting machine did not get to this request within 30 minutes, so nothing was changed. "
    "Ask again if it is still wanted."
)
NUMBERS = ("windows", "late", "errors")
LABEL_FREE_FIRST = "The label-free check of this version has not passed yet, so it was not put live."
LABEL_FREE_COUNTS = ("min_days", "min_frames", "min_diff_boxes")  # criteria that are 0 once met (Task 10 uses them)
DEFAULT_PARALLEL_DAYS = 3


def _named(raw) -> int:
    found = json.loads(raw) if isinstance(raw, str) else (raw or [])
    return sum(1 for d in found if d.get("sku_id"))


def _sure(raw) -> int:
    found = json.loads(raw) if isinstance(raw, str) else (raw or [])
    return sum(1 for d in found if d.get("sku_id") and (d.get("conf") or 0) >= LIVE_SHELF_CONF)


def night_rate(captures: list[dict], version: str) -> float | None:
    """Named boxes per 100 frames that `version` draws beyond the live release on the same frame, over the captures
    taken with the display away that `version` has read; None until there are NIGHT_FRAMES of them. The live release
    draws boxes there too (on 27/11 21:05, seven on the bare floor in a motorbike's light), so a candidate is held to
    the live release, not to zero. Frames where the live release still sees the shelf (LIVE_SHELF_BOXES named boxes of
    LIVE_SHELF_CONF anywhere, as in the backend) are not night: on 28/11 the display left the zone but not the view."""
    frames = [
        c
        for c in captures
        if c.get("display_visible") is False
        and c.get("candidate_version") == version
        and c.get("candidate_detections_json") is not None
        and _sure(c.get("detections_json")) < LIVE_SHELF_BOXES
    ]
    if len(frames) < NIGHT_FRAMES:
        return None
    more = sum(max(0, _named(c["candidate_detections_json"]) - _named(c.get("detections_json"))) for c in frames)
    return 100.0 * more / len(frames)


def _of_state(state: dict) -> Pointer:
    return Pointer(
        live=state.get("live") or "", previous=state.get("previous") or None, candidate=state.get("candidate") or None
    )


def target(state: dict, request: dict) -> Pointer:
    """Where live.json must point once the request is done, worked out from the table's state (which changes only
    when the request has been answered), never from the pointer itself."""
    action = request.get("action")
    if action == "put_live":
        return Pointer(live=request["version_id"], previous=state.get("live") or None)
    if action == "rollback":
        return Pointer(live=state["previous"], previous=state.get("live") or None)
    return Pointer(live=state["live"], previous=state.get("previous") or None)  # discard


def _restarting(status: dict) -> bool:
    times = [datetime.fromisoformat(t) for t in (status.get("load_times") or [])[-RESTARTS:]]
    return len(times) == RESTARTS and (max(times) - min(times)).total_seconds() <= RESTART_WINDOW_S


def _why_stop(candidate: str, status: dict | None, night: float | None) -> str | None:
    if status and status.get("candidate") == candidate:
        if status.get("stopped"):
            return str(status["stopped"])
        if _restarting(status):
            return "worker restarts"
    if night is not None and night > NIGHT_LIMIT:
        return f"night boxes: {night:g} more per 100 frames than the live version"
    return None


def _expired(request: dict, now: datetime | None) -> bool:
    if now is None or not request.get("at"):
        return False
    try:
        return (now - datetime.fromisoformat(request["at"])).total_seconds() > REQUEST_TTL_S
    except (TypeError, ValueError):
        return False


def _runs_what_is_named(worker_started: dict | None, pointer: Pointer) -> bool:
    """Whether the worker's start record names the releases live.json names; no record means nothing is known."""
    if not worker_started:
        return True
    return (worker_started.get("live"), worker_started.get("candidate") or None) == (pointer.live, pointer.candidate)


def parallel_days(row: dict | None) -> int | None:
    """The days a release's parallel run must last: its criteria's min_days, DEFAULT_PARALLEL_DAYS without one; None
    when the criteria or their min_days are not a number (a text, a bool, nan), which no parallel run ever lasts."""
    criteria = (row or {}).get("criteria")
    if criteria is None:
        criteria = {}
    if not isinstance(criteria, dict):
        return None
    days = criteria.get("min_days", DEFAULT_PARALLEL_DAYS)
    if isinstance(days, bool) or not isinstance(days, int | float):
        return None
    try:
        return int(days)
    except (ValueError, OverflowError):  # nan, inf
        return None


def parallel_due(started_at: str | None, now: datetime | None, harvested_until: str | None, days: int | None) -> bool:
    """Whether a parallel run has lasted `days` and the harvest has read every ICT day up to the one it ended on. Odd
    row data is "not due", never an error that ends the turn: a start that does not read as a time (or has no offset
    while `now` has one), or days that are not a number (None)."""
    if not started_at or now is None or not harvested_until or days is None:
        return False
    try:
        ends = datetime.fromisoformat(started_at) + timedelta(days=days)
        return now >= ends and harvested_until >= ends.astimezone(ICT).date().isoformat()
    except (TypeError, ValueError, OverflowError):
        return False


def _unmeasured(row: dict | None) -> bool:
    """A loop-made release (its gate ran the label-free check) whose comparison has not passed, in any status."""
    row = row or {}
    return bool(row.get("label_free_check")) and "label_free" not in row


def needs_label_free(row: dict | None) -> bool:
    """An unmeasured release that is in parallel now, so the comparison can be asked for."""
    return _unmeasured(row) and (row or {}).get("status") == "parallel"


def usable_result(result: dict | None, version: str) -> bool:
    """Whether the comparison's result file, as read, is a result for `version`: a dict whose `passed` is a bool and
    whose `version` is absent or equal to `version`. Anything else is no result, for next_steps and for the runner
    alike: it neither stops nor passes the candidate, and the comparison is asked for again when it is due."""
    return (
        isinstance(result, dict)
        and isinstance(result.get("passed"), bool)
        and ("version" not in result or result["version"] == version)
    )


def next_steps(
    pointer: Pointer,
    state: dict,
    versions: dict[str, dict],
    on_disk: list[str],
    worker_status: dict | None,
    night: float | None,
    *,
    now: datetime | None = None,
    worker_started: dict | None = None,
    label_free: dict | None = None,
    harvested_until: str | None = None,
) -> list[tuple]:
    registers = [("register", release_id) for release_id in sorted(on_disk) if release_id not in versions]
    if not state:
        return [("init_state", pointer), *registers]
    steps: list[tuple] = list(registers)
    candidate = state.get("candidate") or None
    why_stop = _why_stop(candidate, worker_status, night) if candidate else None

    if request_running(state):
        request = state["request"]
        if why_stop and request.get("version_id") == candidate:
            failed = ("fail", request["id"], f"The candidate was stopped: {why_stop}.")
            return [*steps, ("stop", candidate, why_stop), failed]
        if request.get("action") == "put_live" and _unmeasured(versions.get(request.get("version_id"))):
            return [*steps, ("fail", request["id"], LABEL_FREE_FIRST)]
        if request.get("action") == "discard" and request.get("version_id") != candidate:
            return [*steps, ("mark_discarded", request["id"], request["version_id"])]
        goal = target(state, request)
        if pointer != goal:
            if _expired(request, now):  # not begun in time: the situation it was asked in may be gone
                return [*steps, ("fail", request["id"], EXPIRED)]
            steps.append(("point", goal))
        return [*steps, ("restart_worker",), ("confirm", request["id"], goal.live)]

    if pointer != _of_state(state):
        return [*steps, ("adopt", pointer)]

    if candidate:
        row = versions.get(candidate) or {}
        if row.get("status") == "candidate" and candidate in on_disk:
            return [*steps, ("start_parallel", candidate)]
        if why_stop:
            return [*steps, ("stop", candidate, why_stop)]
        if not _runs_what_is_named(worker_started, pointer):
            return [*steps, ("restart_worker",)]
        if needs_label_free(row):
            result = label_free if usable_result(label_free, candidate) else None  # e.g. another release's file
            if result is not None and result["passed"]:
                steps.append(("label_free_pass", candidate, result))
            elif result is not None:
                failures = result.get("failures") or []
                said = "; ".join(str(f) for f in (failures if isinstance(failures, list) else [failures]))
                return [*steps, ("stop", candidate, f"label-free check: {said}")]
            elif parallel_due(row.get("parallel_started_at"), now, harvested_until, parallel_days(row)):
                steps.append(("label_free_compare", candidate))
        if worker_status and worker_status.get("candidate") == candidate:
            numbers = {k: int(worker_status.get(k) or 0) for k in NUMBERS}
            if numbers != {k: int((row.get("worker") or {}).get(k) or 0) for k in NUMBERS}:
                steps.append(("sync_status", candidate, numbers))
        return steps

    waiting = sorted(
        (str(row.get("created_at", "")), release_id)
        for release_id, row in versions.items()
        if row.get("status") == "candidate" and release_id in on_disk
    )
    if waiting:
        steps.append(("start_parallel", waiting[0][1]))
    elif not _runs_what_is_named(worker_started, pointer):
        steps.append(("restart_worker",))
    return steps


# ---------------------------------------------------------------------------------------------------------------
# The slow loop (operations-loop part 4). cycle_steps reads what it is given and returns at most one step.
# ---------------------------------------------------------------------------------------------------------------
ICT = timezone(timedelta(hours=7))
RUNNING = ("stage1_running", "stage2_running")
ENDED = ("done", "failed")


def _when(text: str | None) -> datetime | None:
    return datetime.fromisoformat(text) if text else None


def night_start(now: datetime, night: tuple[str, str]) -> datetime:
    """The start of the night window `now` lies in; by day, the start of the next one (in `now`'s time zone)."""
    hour, minute = (int(v) for v in night[0].split(":"))
    today = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
    if in_night(now, night):
        return today if today <= now else today - timedelta(days=1)
    return today if today > now else today + timedelta(days=1)


def _by_created(runs: list[RunState]) -> list[RunState]:
    return sorted(runs, key=lambda r: r.created_at)


def _passed(run: RunState) -> bool:
    return (run.outcome or {}).get("result") == "passed"


def _anchor(runs: list[RunState]) -> RunState | None:
    """The previous training (R39): the latest run that reached stage 2, or that ended `done` without passing in
    stage 1. A failed run (an error) moves nothing."""
    found = [r for r in runs if r.stage2_started_at or (r.status == "done" and not _passed(r))]
    return _by_created(found)[-1] if found else None


def _two_errors(runs: list[RunState]) -> RunState | None:
    """The latest failed run when the two latest finished runs both failed, else None."""
    ended = _by_created([r for r in runs if r.status in ENDED])
    if len(ended) >= 2 and ended[-1].status == "failed" and ended[-2].status == "failed":
        return ended[-1]
    return None


def labels_after(runs: list[RunState]) -> str | None:
    """Where the count of new clean labels starts (R39, R48): the previous training's labels_until, else its
    created_at; None when no run has trained or stopped at gate 1."""
    last = _anchor(runs)
    return (last.labels_until or last.created_at) if last else None


def _next_schedule(runs: list[RunState], settings: dict) -> datetime:
    last = _two_errors(runs) or _anchor(runs)
    return _when(last.created_at if last else settings["first_trained_at"]) + timedelta(days=settings["schedule_days"])


def _backoff_end(runs: list[RunState], settings: dict) -> datetime | None:
    failed = _by_created([r for r in runs if r.status == "failed"])
    if not failed:
        return None
    last = failed[-1]
    began = _when(last.ended_at or last.heartbeat_at or last.created_at)
    return began + timedelta(hours=settings["error_backoff_hours"])


def _candidate_in_hand(state: dict, versions: dict[str, dict]) -> bool:
    return bool(state.get("candidate")) or any(v.get("status") == "candidate" for v in versions.values())


def _holdout_due(runs: list[RunState], entries: list[dict]) -> bool:
    """Held-out days are drawn when the loop is first turned on, then right after each training began."""
    if not entries:
        return True
    trained = [r for r in _by_created(runs) if r.stage2_started_at]
    if not trained:
        return False
    began = _when(trained[-1].stage2_started_at)
    return not any(_when(e["drawn_at"]) > began for e in entries)


def _holdout_wait(run: RunState, entries: list[dict], settings: dict) -> tuple[str, datetime, datetime] | None:
    """(day, end of the day, end of the labelling wait) of the newest held-out day. A resumed stage 2 looks at the
    days drawn before it began, not at the next cycle's."""
    began = _when(run.stage2_started_at)
    known = [e for e in entries if run.status != "stage2_paused" or not began or _when(e["drawn_at"]) <= began]
    if not known:
        return None
    day = max(e["day"] for e in known)
    over = datetime.combine(date.fromisoformat(day) + timedelta(days=1), time(), tzinfo=ICT)
    return day, over, over + timedelta(hours=settings["holdout_wait_hours"])


def _launch_wait(
    now: datetime,
    run: RunState,
    state: dict,
    versions: dict[str, dict],
    facts: Facts | None,
    entries: list[dict],
    settings: dict,
) -> tuple[str | None, str | None] | None:
    """None when the stage may be launched now; else (waiting_for, until), both None when only a missing read holds it.
    The night comes last, so the reason shown by day is the real one. A new run (`created`) starts stage 1 at any
    hour (R49): its GPU steps pause themselves by day. Stage 2 waits for the night; a paused stage waits for a later
    night than the one it paused in (R57: the GPU was busy or the night too short), until the next night start."""
    if _candidate_in_hand(state, versions):
        return "the parallel run to end", None
    if run.status in ("stage1_done", "stage2_paused"):
        if facts is None:
            return None, None
        cutoff = _when(run.cutoff)
        if facts.review_pending and not (cutoff and now >= cutoff):
            n = len(facts.review_pending)
            return f"{n} review frame{'' if n == 1 else 's'}", run.cutoff
        wait = _holdout_wait(run, entries, settings)
        if wait is None:
            return "a held-out day to be drawn", None
        day, over, ends = wait
        if now < over or (facts.holdout_pending.get(day, 0) and now < ends):
            return f"held-out day {day}", ends.isoformat()
    if run.status == "created":
        return None
    night = tuple(settings["night"])
    paused = run.status.endswith("_paused")
    if not in_night(now, night):
        return "the night", night_start(now, night).isoformat() if paused else None
    if paused and run.heartbeat_at and _when(run.heartbeat_at) >= night_start(now, night):
        return "the night", (night_start(now, night) + timedelta(days=1)).isoformat()
    return None


def _last_result(runs: list[RunState]) -> dict | None:
    ended = _by_created([r for r in runs if r.status in ENDED])
    if not ended:
        return None
    last = ended[-1]
    result = (last.outcome or {}).get("result") if last.status == "done" else "failed"
    found = {"run": last.id, "result": result or "failed", "at": last.ended_at}
    if last.status == "done" and _passed(last):
        found["release"] = ((last.outcome or {}).get("detail") or {}).get("release")
    return found


def _summary(
    now: datetime,
    state: dict,
    versions: dict[str, dict],
    runs: list[RunState],
    facts: Facts | None,
    entries: list[dict],
    settings: dict,
) -> dict:
    """What the website shows of the loop. The same inputs give the same dict: no countdown is put in, only the time a
    wait ends (else it would be written on every tick)."""
    unfinished = _by_created([r for r in runs if r.status not in ENDED])
    shown = unfinished[-1] if unfinished else (_by_created(runs)[-1] if runs else None)
    waiting_for = until = None
    if unfinished and unfinished[0].status not in RUNNING:
        held = _launch_wait(now, unfinished[0], state, versions, facts, entries, settings)
        waiting_for, until = held if held else (None, None)
    elif not unfinished:
        end = _backoff_end(runs, settings)
        later = _next_schedule(runs, settings)
        if _two_errors(runs) and now < later:  # only the schedule can start a run now
            waiting_for, until = "a retry after an error", later.isoformat()
        elif end and now < end:
            waiting_for, until = "a retry after an error", end.isoformat()
    return {
        "enabled": True,
        "run": shown.id if shown else None,
        "status": shown.status if shown else None,
        "step": shown.step if shown else None,
        "waiting_for": waiting_for,
        "until": until,
        "next_schedule": _next_schedule(runs, settings).isoformat(),
        "clean_new": facts.clean_new if facts else None,
        "min_clean_labels": settings["min_clean_labels"],
        "last_result": _last_result(runs),
        "holdout_day": max((e["day"] for e in entries), default=None),
    }


def _start_trigger(
    now: datetime, state: dict, versions: dict[str, dict], runs: list[RunState], facts: Facts | None, settings: dict
) -> str | None:
    if any(r.status not in ENDED for r in runs) or _candidate_in_hand(state, versions):
        return None
    end = _backoff_end(runs, settings)
    if end and now < end:
        return None
    if now >= _next_schedule(runs, settings):
        return "schedule"
    if _two_errors(runs) is None and facts is not None and facts.clean_new >= settings["min_clean_labels"]:
        return "labels"
    return None


def _to_mark_fed_back(state: dict, versions: dict[str, dict], runs: list[RunState]) -> str | None:
    live = state.get("live")
    made_by = (versions.get(live) or {}).get("training_run") if live else None
    if made_by and any(r.id == made_by and not r.fed_back_at for r in runs):
        return live
    return None


def cycle_steps(
    now: datetime,
    state: dict,
    versions: dict[str, dict],
    runs: list[RunState],
    facts: Facts | None,
    holdout_entries: list[dict],
    settings: dict,
) -> list[tuple]:
    """The one step the slow loop is due to take (or none), in this order: end or restart a stalled stage, record a run
    that did not pass, mark the labels of the live release as fed back, draw the held-out days, launch a stage, start
    a run, copy the summary. `facts` is None until the audits have been read."""
    if request_running(state):
        return []
    if not settings.get("enabled"):
        off = {"enabled": False}
        return [] if state.get("training") == off else [("sync_training", off)]

    ordered = _by_created(runs)
    for run in ordered:
        if run.status in RUNNING:
            beat = _when(run.heartbeat_at)
            if beat is None or now - beat > timedelta(minutes=settings["stall_minutes"]):
                if run.restarts < settings["max_restarts"]:
                    return [("cycle_restart", run.id, run.stage)]
                return [("cycle_fail", run.id, f"stalled at {run.step or 'start'}")]
    for run in ordered:
        if not run.recorded_at and (run.status == "failed" or (run.status == "done" and not _passed(run))):
            return [("cycle_record", run.id)]
    marked = _to_mark_fed_back(state, versions, runs)
    if marked:
        return [("mark_fed_back", marked)]
    if _holdout_due(runs, holdout_entries):
        return [("holdout_draw", now.astimezone(ICT).date() + timedelta(days=1))]
    for run in ordered:
        if run.status in ("created", "stage1_paused", "stage1_done", "stage2_paused"):
            if _launch_wait(now, run, state, versions, facts, holdout_entries, settings) is None:
                return [("cycle_launch", run.id, 1 if run.status in ("created", "stage1_paused") else 2)]
            break
    trigger = _start_trigger(now, state, versions, runs, facts, settings)
    if trigger:
        return [("cycle_start", new_run_id(now), trigger)]
    summary = _summary(now, state, versions, runs, facts, holdout_entries, settings)
    return [("sync_training", summary)] if summary != state.get("training") else []
