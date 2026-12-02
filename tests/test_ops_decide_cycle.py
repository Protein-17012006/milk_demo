"""When the slow loop starts, waits, resumes and reports (operations-loop part 4). cycle_steps only reads what it is
given: no disk, no AWS, no clock."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from ops.audit_facts import Facts
from ops.cycle_state import RunState
from ops.decide import _summary, cycle_steps, labels_after

ICT = timezone(timedelta(hours=7))
SETTINGS = {
    "enabled": True,
    "schedule_days": 14,
    "first_trained_at": "2026-11-21T21:03:14+07:00",
    "min_clean_labels": 300,
    "night": ["22:00", "06:00"],
    "holdout_wait_hours": 48,
    "stall_minutes": 10,
    "max_restarts": 2,
    "error_backoff_hours": 24,
}
NIGHT = datetime(2026, 12, 1, 23, 0, tzinfo=ICT)
DAY = datetime(2026, 12, 1, 12, 0, tzinfo=ICT)
DRAWN = [{"day": "2026-11-28", "start": "2026-11-28", "drawn_at": "2026-12-01T00:00:00+07:00"}]


def at(*args) -> datetime:
    return datetime(*args, tzinfo=ICT)


def iso(when: datetime) -> str:
    return when.isoformat()


def run(id="train-20261201-1000", status="created", **kw) -> RunState:
    kw.setdefault("stage", 2 if status.startswith("stage2") or status == "done" else 1)
    kw.setdefault("created_at", "2026-12-01T10:00:00+07:00")
    kw.setdefault("trigger", "schedule")
    return RunState(id=id, status=status, **kw)


def facts(clean_new=0, holdout_pending=None, review_pending=()):
    return Facts(clean_new=clean_new, holdout_pending=holdout_pending or {}, review_pending=frozenset(review_pending))


def state(**kw):
    return {"live": "v1", "previous": None, "candidate": None, "request": None, "last_result": None, **kw}


def steps(now=DAY, runs=(), facts_=None, st=None, versions=None, entries=DRAWN, settings=None, summary=False):
    """The one step cycle_steps returns; the summary sync is left out unless asked for."""
    st = st if st is not None else state()
    found = cycle_steps(now, st, versions or {}, list(runs), facts_, entries, settings or SETTINGS)
    if summary:
        return found
    return [s for s in found if s[0] != "sync_training"]


def finished(id, status="done", result="gate_failed", created="2026-11-22T10:00:00+07:00", ended=None, **kw):
    ended = ended or created
    outcome = None if status == "failed" else {"result": result, "step": "gate1", "detail": {}}
    kw.setdefault("recorded_at", ended)
    kw.setdefault("outcome", outcome)
    return run(id, status, created_at=created, ended_at=ended, **kw)


def trained(id="train-20261121-2103", created="2026-11-21T21:03:00+07:00", **kw):
    """A run that reached stage 2 and passed."""
    outcome = {"result": "passed", "step": "result", "detail": {"release": "rel-x"}}
    kw.setdefault("stage2_started_at", created)
    return finished(id, "done", "passed", created, outcome=outcome, **kw)


def test_nothing_happens_when_the_loop_is_off():
    off = {**SETTINGS, "enabled": False}
    assert cycle_steps(NIGHT, state(), {}, [run(status="stage1_running")], facts(500), [], off) == [
        ("sync_training", {"enabled": False})
    ]
    assert cycle_steps(NIGHT, state(training={"enabled": False}), {}, [], None, [], off) == []


def test_the_schedule_starts_a_run_14_days_after_the_last_training():
    # No run has trained: first_trained_at 21/11 21:03:14 + 14 days is 05/12 21:03:14.
    late = steps(at(2026, 12, 5, 21, 4), facts_=facts())
    assert late == [("cycle_start", "train-20261205-2104", "schedule")]
    assert steps(at(2026, 12, 5, 21, 2), facts_=facts()) == []


def test_the_schedule_counts_from_the_latest_run_that_trained():
    runs = [trained(created="2026-11-30T10:00:00+07:00", id="train-20261130-1000")]
    assert steps(at(2026, 12, 14, 9, 59), runs, facts()) == []
    assert steps(at(2026, 12, 14, 10, 1), runs, facts())[0][0] == "cycle_start"


def test_300_clean_labels_start_a_run():
    assert steps(DAY, facts_=facts(299)) == []
    assert steps(DAY, facts_=facts(300)) == [("cycle_start", "train-20261201-1200", "labels")]


def test_no_run_starts_while_a_candidate_runs_or_waits():
    due = facts(500)
    assert steps(facts_=due, st=state(candidate="cand-1")) == []
    assert steps(facts_=due, versions={"cand-1": {"status": "candidate"}}) == []
    assert steps(facts_=due, versions={"cand-1": {"status": "parallel"}})[0][0] == "cycle_start"
    assert steps(facts_=due, runs=[run(status="stage1_running", heartbeat_at=iso(DAY))]) == []


def test_a_failed_run_waits_24_hours_and_two_failures_wait_for_the_schedule():
    err = finished("train-a", "failed", created="2026-12-01T01:00:00+07:00", ended="2026-12-01T02:00:00+07:00")
    assert steps(at(2026, 12, 2, 1, 59), [err], facts(500)) == []
    assert steps(at(2026, 12, 2, 2, 1), [err], facts(500))[0][2] == "labels"


def test_two_errors_in_a_row_wait_for_the_schedule_from_the_last_error():
    first = finished("train-0", "failed", created="2026-11-28T01:00:00+07:00", ended="2026-11-28T02:00:00+07:00")
    last = finished("train-1", "failed", created="2026-11-29T01:00:00+07:00", ended="2026-11-29T02:00:00+07:00")
    assert steps(at(2026, 12, 3, 12), [first, last], facts(900)) == []  # labels no longer start a run
    assert steps(at(2026, 12, 13, 0, 59), [first, last], facts(0)) == []
    assert steps(at(2026, 12, 13, 1, 1), [first, last], facts(0))[0][2] == "schedule"
    # The summary says the wait lasts until that schedule, not until the 24 hours are over.
    for now in (at(2026, 11, 30, 1), at(2026, 12, 3, 12)):
        s = steps(now, [first, last], facts(900), summary=True)[0][1]
        assert (s["waiting_for"], s["until"]) == ("a retry after an error", "2026-12-13T01:00:00+07:00")
        assert s["next_schedule"] == "2026-12-13T01:00:00+07:00"


def test_one_error_retries_after_24_hours():
    err = finished("train-a", "failed", created="2026-12-01T01:00:00+07:00", ended="2026-12-01T02:00:00+07:00")
    assert steps(at(2026, 12, 2, 3), [err], facts(300)) == [("cycle_start", "train-20261202-0300", "labels")]


def test_a_gate1_stop_moves_the_schedule_and_the_label_anchor():
    # Stopped in stage 1 on 04/12: the previous training is that run, so the next schedule start is 18/12, not now.
    stop = finished("train-g", "done", "gate_failed", created="2026-12-04T22:30:00+07:00")
    assert steps(at(2026, 12, 6, 12), [stop], facts(0)) == []
    assert steps(at(2026, 12, 18, 22, 29), [stop], facts(0)) == []
    assert steps(at(2026, 12, 18, 22, 31), [stop], facts(0))[0][2] == "schedule"
    sync = steps(at(2026, 12, 6, 12), [stop], facts(10), summary=True)[0]
    assert sync[1]["next_schedule"] == "2026-12-18T22:30:00+07:00"


def test_a_new_run_starts_stage1_at_once_and_a_paused_stage1_waits_for_the_night():
    created = [run(status="created")]
    for now in (DAY, NIGHT, at(2026, 12, 2, 6, 0)):  # R49: any hour; the stage pauses itself at its GPU step
        assert steps(now, created, facts()) == [("cycle_launch", "train-20261201-1000", 1)]
    paused = [run(status="stage1_paused", heartbeat_at=iso(DAY - timedelta(hours=2)))]
    assert steps(DAY, paused, facts()) == []
    assert steps(NIGHT, paused, facts()) == [("cycle_launch", paused[0].id, 1)]
    assert steps(at(2026, 12, 2, 6, 0), paused, facts()) == []
    assert steps(DAY, paused, facts(), summary=True)[0][1]["waiting_for"] == "the night"


def test_stage1_waits_while_a_candidate_runs_or_waits():
    created = [run(status="created")]
    assert steps(NIGHT, created, facts(), st=state(candidate="cand-1")) == []
    assert steps(NIGHT, created, facts(), versions={"cand-1": {"status": "candidate"}}) == []


def test_a_stage_paused_in_a_night_waits_for_the_next_night():
    """R57 (replaces R36's 30 minutes): the GPU was busy or the night too short, so it waits for another night; a
    retry the same night let training start with minutes left."""
    tonight = at(2026, 12, 1, 22, 5)  # NIGHT is 01/12 23:00
    paused = run(status="stage1_paused", heartbeat_at=iso(tonight))
    for now in (NIGHT, at(2026, 12, 2, 3, 0), at(2026, 12, 2, 5, 59), at(2026, 12, 2, 12, 0)):
        assert steps(now, [paused], facts()) == [], now
    assert steps(at(2026, 12, 2, 22, 0), [paused], facts()) == [("cycle_launch", paused.id, 1)]
    after_midnight = run(status="stage1_paused", heartbeat_at=iso(at(2026, 12, 2, 2, 0)))  # the night of 01/12 too
    assert steps(at(2026, 12, 2, 4, 0), [after_midnight], facts()) == []
    assert steps(at(2026, 12, 2, 22, 30), [after_midnight], facts()) == [("cycle_launch", after_midnight.id, 1)]
    last_night = run(status="stage1_paused", heartbeat_at=iso(at(2026, 12, 1, 5, 50)))  # paused 01/12 05:50
    assert steps(NIGHT, [last_night], facts()) == [("cycle_launch", last_night.id, 1)]
    by_day = run(status="stage1_paused", heartbeat_at=iso(at(2026, 12, 1, 21, 59)))
    assert steps(at(2026, 12, 1, 22, 0), [by_day], facts()) == [("cycle_launch", by_day.id, 1)]
    two = run(status="stage2_paused", heartbeat_at=iso(tonight), cutoff=iso(DAY))
    assert steps(NIGHT, [two], facts()) == []
    assert steps(at(2026, 12, 2, 23, 0), [two], facts()) == [("cycle_launch", two.id, 2)]


def test_a_paused_stage_waits_for_the_night_until_its_next_start():
    """R57: the summary says "the night" until the next night start, the same value all day (and all night)."""
    tonight = at(2026, 12, 1, 22, 5)
    paused = run(status="stage1_paused", heartbeat_at=iso(tonight))
    for now in (NIGHT, at(2026, 12, 2, 3, 0), at(2026, 12, 2, 12, 0), at(2026, 12, 2, 21, 59)):
        s = steps(now, [paused], facts(), summary=True)[0][1]
        assert (s["waiting_for"], s["until"]) == ("the night", "2026-12-02T22:00:00+07:00"), now
    earlier = run(status="stage1_paused", heartbeat_at=iso(at(2026, 12, 1, 5, 50)))
    for now in (at(2026, 12, 1, 6, 0), DAY, at(2026, 12, 1, 21, 59)):
        s = steps(now, [earlier], facts(), summary=True)[0][1]
        assert (s["waiting_for"], s["until"]) == ("the night", "2026-12-01T22:00:00+07:00"), now


def test_a_paused_stage2_resumes_against_the_day_drawn_before_it_began():
    # R47: stage 2 began 01/12 05:00; the next cycle's day (05/12) was drawn after that and must not hold it.
    entries = [
        {"day": "2026-11-30", "start": "2026-11-29", "drawn_at": "2026-11-29T10:00:00+07:00"},
        {"day": "2026-12-05", "start": "2026-12-04", "drawn_at": "2026-12-01T09:00:00+07:00"},
    ]
    paused = run(
        status="stage2_paused",
        stage2_started_at="2026-12-01T05:00:00+07:00",
        heartbeat_at="2026-12-01T05:20:00+07:00",  # paused the night before (R57)
        cutoff=iso(DAY),
    )
    assert steps(NIGHT, [paused], facts(), entries=entries) == [("cycle_launch", paused.id, 2)]
    assert steps(DAY, [paused], facts(), entries=entries) == []
    # The same entries hold a stage 1 that is done: it waits for the newest day.
    waiting = stage1_done(cutoff=iso(DAY))
    assert steps(NIGHT, [waiting], facts(), entries=entries) == []
    s = steps(NIGHT, [waiting], facts(), entries=entries, summary=True)[0][1]
    assert s["waiting_for"] == "held-out day 2026-12-05"


def test_labels_are_counted_from_the_previous_training():
    assert labels_after([]) is None
    reached = trained(created="2026-11-30T10:00:00+07:00", labels_until="2026-11-29T00:00:00+07:00")
    assert labels_after([reached]) == "2026-11-29T00:00:00+07:00"
    plain = trained(id="train-b", created="2026-11-30T10:00:00+07:00")
    assert labels_after([plain]) == "2026-11-30T10:00:00+07:00"
    stop = finished("train-g", "done", "gate_failed", created="2026-12-04T22:30:00+07:00")
    assert labels_after([plain, stop]) == "2026-12-04T22:30:00+07:00"
    error = finished("train-e", "failed", created="2026-12-06T10:00:00+07:00")
    assert labels_after([plain, stop, error]) == "2026-12-04T22:30:00+07:00"
    assert labels_after([error]) is None


def test_the_summary_names_the_real_reason_by_day_too():
    waiting = stage1_done(cutoff=iso(at(2026, 12, 2, 21)))
    pending = facts(review_pending={f"f{i}" for i in range(6)})
    for now in (DAY, NIGHT):
        s = steps(now, [waiting], pending, summary=True)[0][1]
        assert (s["waiting_for"], s["until"]) == ("6 review frames", iso(at(2026, 12, 2, 21)))
    s = steps(DAY, [stage1_done(cutoff=iso(DAY))], facts(), summary=True)[0][1]
    assert s["waiting_for"] == "the night"
    s = steps(DAY, [run(status="stage1_paused")], facts(), st=state(candidate="c"), summary=True)[0][1]
    assert s["waiting_for"] == "the parallel run to end"


def stage1_done(**kw):
    kw.setdefault("heartbeat_at", iso(NIGHT - timedelta(hours=3)))
    return run(status="stage1_done", **kw)


def test_stage2_waits_for_the_review_cutoff_or_every_review_frame():
    cutoff = at(2026, 12, 2, 1, 0)
    waiting = stage1_done(cutoff=iso(cutoff))
    assert steps(NIGHT, [waiting], facts(review_pending={"f1", "f2"})) == []
    assert steps(NIGHT, [waiting], facts()) == [("cycle_launch", waiting.id, 2)]
    assert steps(cutoff, [waiting], facts(review_pending={"f1"})) == [("cycle_launch", waiting.id, 2)]
    assert steps(DAY, [waiting], facts()) == []  # still only at night


def test_stage2_waits_for_the_held_out_day_to_be_labelled_or_48_hours():
    waiting = stage1_done(cutoff=iso(DAY))
    day = [{"day": "2026-12-01", "start": "2026-11-30", "drawn_at": "2026-11-29T10:00:00+07:00"}]
    # the held-out day (01/12) is not over until 02/12 00:00
    assert steps(at(2026, 12, 1, 23), [waiting], facts(), entries=day) == []
    after = at(2026, 12, 2, 23)
    assert steps(after, [waiting], facts(holdout_pending={"2026-12-01": 3}), entries=day) == []
    assert steps(after, [waiting], facts(holdout_pending={"2026-12-01": 0}), entries=day) == [
        ("cycle_launch", waiting.id, 2)
    ]
    # 48 hours after 02/12 00:00 is 04/12 00:00
    pending = facts(holdout_pending={"2026-12-01": 3})
    assert steps(at(2026, 12, 3, 23), [waiting], pending, entries=day) == []
    assert steps(at(2026, 12, 4, 23), [waiting], pending, entries=day) == [("cycle_launch", waiting.id, 2)]


def test_stage2_does_not_start_beside_a_candidate():
    waiting = stage1_done(cutoff=iso(DAY))
    assert steps(NIGHT, [waiting], facts(), st=state(candidate="cand-1")) == []
    assert steps(NIGHT, [waiting], facts(), versions={"c": {"status": "candidate"}}) == []


def test_without_facts_no_labels_trigger_and_no_stage2():
    assert steps(DAY, facts_=None) == []
    assert steps(at(2026, 12, 5, 21, 4), facts_=None) == [("cycle_start", "train-20261205-2104", "schedule")]
    assert steps(NIGHT, [stage1_done(cutoff=iso(DAY))], None) == []
    assert steps(NIGHT, [run(status="created")], None) == [("cycle_launch", "train-20261201-1000", 1)]


def test_a_stalled_stage_is_restarted_twice_then_failed():
    old = iso(NIGHT - timedelta(minutes=11))
    fresh = iso(NIGHT - timedelta(minutes=9))
    assert steps(NIGHT, [run(status="stage1_running", heartbeat_at=fresh)], facts()) == []
    r = run(status="stage1_running", heartbeat_at=old, restarts=1, step="proposals")
    assert steps(NIGHT, [r], facts()) == [("cycle_restart", r.id, 1)]
    r = run(status="stage2_running", heartbeat_at=iso(DAY - timedelta(minutes=11)), restarts=0)
    assert steps(DAY, [r], facts()) == [("cycle_restart", r.id, 2)]
    r = run(status="stage1_running", heartbeat_at=old, restarts=2, step="proposals")
    assert steps(NIGHT, [r], facts()) == [("cycle_fail", r.id, "stalled at proposals")]
    r = run(status="stage1_running", heartbeat_at=None, restarts=2)
    assert steps(NIGHT, [r], facts()) == [("cycle_fail", r.id, "stalled at start")]


def test_a_finished_run_that_did_not_pass_is_recorded_once():
    gate = finished("train-g", "done", "gate_failed", recorded_at=None)
    assert steps(DAY, [gate], facts()) == [("cycle_record", "train-g")]
    err = finished("train-e", "failed", recorded_at=None)
    assert steps(DAY, [err], facts()) == [("cycle_record", "train-e")]
    assert steps(DAY, [finished("train-g", "done", "gate_failed")], facts()) == []
    assert steps(DAY, [trained(recorded_at=None)], facts()) == []


def test_a_held_out_day_is_drawn_when_a_cycle_starts():
    assert steps(DAY, facts_=facts(), entries=[]) == [("holdout_draw", at(2026, 12, 2).date())]
    # after a training that reached stage 2, a day is drawn once it has not been drawn since
    t = trained(stage2_started_at="2026-12-01T05:00:00+07:00", created="2026-11-30T22:00:00+07:00")
    assert steps(DAY, [t], facts()) == [("holdout_draw", at(2026, 12, 2).date())]
    drawn = [*DRAWN, {"day": "2026-12-04", "start": "2026-12-04", "drawn_at": "2026-12-01T09:00:00+07:00"}]
    assert steps(DAY, [t], facts(), entries=drawn) == []


def test_fed_back_is_marked_once_the_trained_release_is_live():
    t = trained(fed_back_at=None)
    versions = {"v1": {"status": "live", "training_run": t.id}}
    assert steps(DAY, [t], facts(), versions=versions) == [("mark_fed_back", "v1")]
    done = trained(fed_back_at="2026-12-01T00:00:00+07:00")
    assert steps(DAY, [done], facts(), versions=versions) == []
    assert steps(DAY, [t], facts(), versions={"v1": {"status": "live"}}) == []


def test_a_website_request_in_hand_stops_every_cycle_step():
    pending = state(request={"id": "r1", "action": "put_live", "version_id": "v2"})
    r = run(status="stage1_running", heartbeat_at=iso(NIGHT - timedelta(hours=1)), restarts=2)
    assert cycle_steps(NIGHT, pending, {}, [r], facts(900), [], SETTINGS) == []


def test_the_summary_is_unchanged_on_the_next_tick():
    a = cycle_steps(DAY, state(), {}, [], facts(120), DRAWN, SETTINGS)
    summary = a[0][1]
    assert a[0][0] == "sync_training"
    assert set(summary) == {
        "enabled",
        "run",
        "status",
        "step",
        "waiting_for",
        "until",
        "next_schedule",
        "clean_new",
        "min_clean_labels",
        "last_result",
        "holdout_day",
    }
    assert summary["next_schedule"] == "2026-12-05T21:03:14+07:00"
    assert summary["clean_new"] == 120 and summary["last_result"] is None
    synced = state(training=summary)
    assert cycle_steps(DAY + timedelta(minutes=1), synced, {}, [], facts(120), DRAWN, SETTINGS) == []
    assert cycle_steps(DAY, synced, {}, [], facts(121), DRAWN, SETTINGS)[0][0] == "sync_training"


def test_the_summary_says_what_the_run_waits_for():
    def summary(now, runs, f, **kw):
        return steps(now, runs, f, summary=True, **kw)[0][1]

    created = run(status="created")
    paused = run(status="stage1_paused", heartbeat_at=iso(DAY - timedelta(hours=2)))
    s = summary(DAY, [paused], facts())
    tonight = "2026-12-01T22:00:00+07:00"  # R57: a paused stage waits for the next night start
    assert (s["run"], s["status"], s["waiting_for"], s["until"]) == (paused.id, "stage1_paused", "the night", tonight)
    cutoff = at(2026, 12, 2, 1, 0)
    s = summary(NIGHT, [stage1_done(cutoff=iso(cutoff))], facts(review_pending={"a", "b"}))
    assert (s["waiting_for"], s["until"]) == ("2 review frames", iso(cutoff))
    day = [{"day": "2026-12-01", "start": "2026-11-30", "drawn_at": "2026-11-29T10:00:00+07:00"}]
    s = summary(
        at(2026, 12, 2, 23),
        [stage1_done(cutoff=iso(DAY))],
        facts(holdout_pending={"2026-12-01": 2}),
        entries=day,
    )
    assert (s["waiting_for"], s["until"]) == ("held-out day 2026-12-01", "2026-12-04T00:00:00+07:00")
    s = summary(NIGHT, [created], facts(), st=state(candidate="c"))
    assert s["waiting_for"] == "the parallel run to end"
    err = finished("train-a", "failed", created="2026-12-01T01:00:00+07:00", ended="2026-12-01T02:00:00+07:00")
    s = summary(DAY, [err], facts())
    assert (s["waiting_for"], s["until"]) == ("a retry after an error", "2026-12-02T02:00:00+07:00")
    assert s["last_result"] == {"run": "train-a", "result": "failed", "at": "2026-12-01T02:00:00+07:00"}
    t = trained()
    s = summary(DAY, [t], facts())
    assert s["last_result"] == {"run": t.id, "result": "passed", "at": t.ended_at, "release": "rel-x"}


def test_the_summary_names_the_newest_held_out_day():
    older = {"day": "2026-11-25", "start": "2026-11-24", "drawn_at": "2026-11-24T00:00:00+07:00"}
    newer = {"day": "2026-12-03", "start": "2026-12-01", "drawn_at": "2026-12-01T00:00:00+07:00"}

    def sent(entries):
        return _summary(DAY, state(), {}, [], facts(), entries, SETTINGS)

    for entries in ([older, newer], [newer, older]):
        assert sent(entries)["holdout_day"] == "2026-12-03"
    assert sent([])["holdout_day"] is None
