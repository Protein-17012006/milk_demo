"""What the job runner on the counting machine does next (operations-loop design 5.2). Nothing here touches AWS, the
disk or the worker: next_steps only reads what it is given."""

from __future__ import annotations

import json
import sys
from datetime import datetime
from pathlib import Path

import pytest

from milk.release import Pointer as P
from ops.decide import (
    LABEL_FREE_FIRST,
    LIVE_SHELF_BOXES,
    LIVE_SHELF_CONF,
    NIGHT_FRAMES,
    NIGHT_LIMIT,
    needs_label_free,
    next_steps,
    night_rate,
    usable_result,
)

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
import shelf  # noqa: E402


def state(live="v1", previous=None, candidate=None, request=None, last_result=None):
    return {"live": live, "previous": previous, "candidate": candidate, "request": request, "last_result": last_result}


def row(status, created_at="2026-11-27T10:00:00+07:00", worker=None):
    return {"status": status, "created_at": created_at, "worker": worker or {"windows": 0, "late": 0, "errors": 0}}


def rows(**statuses):
    return {version: row(status) for version, status in statuses.items()}


def status(candidate, stopped=None, windows=0, late=0, errors=0, load_times=()):
    return {
        "candidate": candidate,
        "stopped": stopped,
        "windows": windows,
        "late": late,
        "errors": errors,
        "load_times": list(load_times),
    }


HOT = {"sku_id": "hot160", "conf": 0.9, "box": [1, 2, 3, 4]}


def night_captures(frames, boxes, version, live=0):
    """`frames` captures taken with the display away that `version` has read; `boxes` of them carry one named box of
    the candidate, `live` of them (the first ones too) one named box of the live release."""
    out = []
    for n in range(frames):
        out.append(
            {
                "display_visible": False,
                "candidate_version": version,
                "candidate_detections_json": json.dumps([HOT] if n < boxes else []),
                "detections_json": json.dumps([HOT] if n < live else []),
            }
        )
    return out


def test_the_first_run_writes_the_state_and_registers_what_is_on_disk():
    steps = next_steps(P(live="v1"), {}, {}, ["v1"], None, None)
    assert steps == [("init_state", P(live="v1")), ("register", "v1")]


def test_a_new_release_on_disk_is_registered_then_started():
    steps = next_steps(P(live="v1"), state(live="v1"), {"v1": row("live")}, ["v1", "v2"], None, None)
    assert steps == [("register", "v2")]
    steps = next_steps(
        P(live="v1"), state(live="v1"), {"v1": row("live"), "v2": row("candidate")}, ["v1", "v2"], None, None
    )
    assert steps == [("start_parallel", "v2")]


def test_the_oldest_waiting_release_starts_first_and_only_one_runs():
    versions = {
        "v1": row("live"),
        "v3": row("candidate", created_at="2026-11-27T12:00:00+07:00"),
        "v2": row("candidate", created_at="2026-11-27T11:00:00+07:00"),
    }
    assert next_steps(P(live="v1"), state(), versions, ["v1", "v2", "v3"], None, None) == [("start_parallel", "v2")]
    running = {**versions, "v2": row("parallel")}
    args = (P(live="v1", candidate="v2"), state(candidate="v2"), running, ["v1", "v2", "v3"])
    assert next_steps(*args, None, None) == []


def test_a_waiting_release_whose_folder_is_gone_is_not_started():
    versions = {"v1": row("live"), "v2": row("candidate")}
    assert next_steps(P(live="v1"), state(), versions, ["v1"], None, None) == []


def test_a_start_that_was_cut_short_is_finished():
    # the pointer and the state already name the candidate, but its row never became "parallel"
    args = (P(live="v1", candidate="v2"), state(candidate="v2"), rows(v1="live", v2="candidate"), ["v1", "v2"])
    assert next_steps(*args, None, None) == [("start_parallel", "v2")]


def test_put_live_points_restarts_and_confirms():
    st = state(live="v1", candidate="v2", request={"id": "r1", "action": "put_live", "version_id": "v2"})
    steps = next_steps(P(live="v1", candidate="v2"), st, rows(v1="live", v2="parallel"), ["v1", "v2"], None, None)
    assert steps == [("point", P(live="v2", previous="v1")), ("restart_worker",), ("confirm", "r1", "v2")]


def test_a_request_half_done_is_finished_not_repeated():
    st = state(live="v1", candidate="v2", request={"id": "r1", "action": "put_live", "version_id": "v2"})
    steps = next_steps(P(live="v2", previous="v1"), st, rows(v1="live", v2="parallel"), ["v1", "v2"], None, None)
    assert steps == [("restart_worker",), ("confirm", "r1", "v2")]


def test_an_answered_request_is_not_done_again():
    request = {"id": "r1", "action": "put_live", "version_id": "v2"}
    st = state(live="v2", previous="v1", request=request, last_result={"request_id": "r1", "ok": True})
    assert next_steps(P(live="v2", previous="v1"), st, rows(v1="replaced", v2="live"), ["v1", "v2"], None, None) == []


def test_rollback_swaps_live_and_previous():
    st = state(live="v2", previous="v1", request={"id": "r2", "action": "rollback"})
    steps = next_steps(P(live="v2", previous="v1"), st, rows(v1="replaced", v2="live"), ["v1", "v2"], None, None)
    assert steps == [("point", P(live="v1", previous="v2")), ("restart_worker",), ("confirm", "r2", "v1")]


def test_discard_takes_the_candidate_out_and_keeps_the_live_release():
    st = state(live="v1", previous="v0", candidate="v2", request={"id": "r3", "action": "discard", "version_id": "v2"})
    pointer = P(live="v1", previous="v0", candidate="v2")
    steps = next_steps(pointer, st, rows(v0="replaced", v1="live", v2="parallel"), ["v0", "v1", "v2"], None, None)
    assert steps == [("point", P(live="v1", previous="v0")), ("restart_worker",), ("confirm", "r3", "v1")]


def test_a_stopped_or_night_drawing_candidate_is_stopped():
    st = state(live="v1", candidate="v2")
    args = (P(live="v1", candidate="v2"), st, rows(v1="live", v2="parallel"), ["v1", "v2"])
    assert next_steps(*args, status("v2", stopped="too_slow"), None)[0] == ("stop", "v2", "too_slow")
    assert next_steps(*args, None, 1.4)[0] == (
        "stop",
        "v2",
        "night boxes: 1.4 more per 100 frames than the live version",
    )
    assert next_steps(*args, None, 0.8) == []
    assert next_steps(*args, None, NIGHT_LIMIT) == []


def test_the_status_of_another_candidate_stops_nothing():
    st = state(live="v1", candidate="v2")
    args = (P(live="v1", candidate="v2"), st, rows(v1="live", v2="parallel"), ["v1", "v2"])
    assert next_steps(*args, status("v9", stopped="too_slow"), None) == []


def test_three_loads_within_fifteen_minutes_stop_the_candidate():
    st = state(live="v1", candidate="v2")
    args = (P(live="v1", candidate="v2"), st, rows(v1="live", v2="parallel"), ["v1", "v2"])
    quick = status(
        "v2", load_times=["2026-11-28T09:00:00+07:00", "2026-11-28T09:04:00+07:00", "2026-11-28T09:09:00+07:00"]
    )
    slow = status(
        "v2", load_times=["2026-11-27T09:00:00+07:00", "2026-11-28T05:50:00+07:00", "2026-11-28T09:09:00+07:00"]
    )
    assert next_steps(*args, quick, None)[0] == ("stop", "v2", "worker restarts")
    assert next_steps(*args, slow, None) == []


def test_a_request_about_a_candidate_that_was_stopped_is_answered_no():
    request = {"id": "r1", "action": "put_live", "version_id": "v2"}
    st = state(live="v1", candidate="v2", request=request)
    args = (P(live="v1", candidate="v2"), st, rows(v1="live", v2="parallel"), ["v1", "v2"])
    assert next_steps(*args, status("v2", stopped="error: RuntimeError"), None) == [
        ("stop", "v2", "error: RuntimeError"),
        ("fail", "r1", "The candidate was stopped: error: RuntimeError."),
    ]


def test_the_workers_numbers_are_copied_when_they_change():
    st = state(live="v1", candidate="v2")
    args = (P(live="v1", candidate="v2"), st, rows(v1="live", v2="parallel"), ["v1", "v2"])
    seen = status("v2", windows=12, late=1)
    assert next_steps(*args, seen, None) == [("sync_status", "v2", {"windows": 12, "late": 1, "errors": 0})]


def test_a_pointer_changed_by_hand_is_taken_as_the_truth():
    # live.json edited by hand (worker/README.md, "when milk-ops is down"): no request, and the table says otherwise
    steps = next_steps(
        P(live="v2", previous="v1"), state(live="v1"), rows(v1="live", v2="candidate"), ["v1", "v2"], None, None
    )
    assert steps == [("adopt", P(live="v2", previous="v1"))]


def test_night_rate_waits_for_a_hundred_frames():
    assert NIGHT_FRAMES == 100
    assert night_rate(night_captures(99, boxes=5, version="v2"), "v2") is None
    assert night_rate(night_captures(200, boxes=3, version="v2"), "v2") == 1.5


def test_night_rate_counts_only_frames_without_the_display_that_this_candidate_read():
    captures = night_captures(100, boxes=2, version="v2")
    captures += [{**c, "display_visible": True} for c in night_captures(50, boxes=50, version="v2")]
    captures += night_captures(50, boxes=50, version="v3")
    captures += [{"display_visible": False}] * 30  # the candidate never read these
    assert night_rate(captures, "v2") == 2.0


def test_night_rate_counts_only_the_boxes_the_candidate_draws_beyond_the_live_release():
    # 27/11 21:00-21:10: a motorbike's light on the bare floor, cabinet away; the live release drew boxes there and a
    # test copy of it drew the same ones, which must not stop the copy
    assert night_rate(night_captures(109, boxes=5, version="v2", live=5), "v2") == 0.0
    assert night_rate(night_captures(100, boxes=3, version="v2", live=1), "v2") == 2.0
    assert night_rate(night_captures(100, boxes=1, version="v2", live=4), "v2") == 0.0  # fewer than live: not below 0
    two_for_one = {
        "display_visible": False,
        "candidate_version": "v2",
        "candidate_detections_json": json.dumps([HOT, HOT]),
        "detections_json": json.dumps([HOT]),
    }
    assert night_rate([two_for_one] * 100, "v2") == 100.0  # counted frame by frame


# --- after the whole-branch review -----------------------------------------------------------------------------

NOW = datetime.fromisoformat("2026-11-28T09:40:00+07:00")
EXPIRED = (
    "The counting machine did not get to this request within 30 minutes, so nothing was changed. "
    "Ask again if it is still wanted."
)


def test_a_request_left_for_more_than_half_an_hour_is_answered_no_not_carried_out():
    request = {"id": "r1", "action": "rollback", "at": "2026-11-28T09:00:00+07:00"}
    st = state(live="v2", previous="v1", request=request)
    args = (P(live="v2", previous="v1"), st, rows(v1="replaced", v2="live"), ["v1", "v2"], None, None)
    assert next_steps(*args, now=NOW) == [("fail", "r1", EXPIRED)]


def test_a_request_asked_a_few_minutes_ago_is_carried_out():
    request = {"id": "r1", "action": "rollback", "at": "2026-11-28T09:30:00+07:00"}
    st = state(live="v2", previous="v1", request=request)
    args = (P(live="v2", previous="v1"), st, rows(v1="replaced", v2="live"), ["v1", "v2"], None, None)
    assert next_steps(*args, now=NOW)[0] == ("point", P(live="v1", previous="v2"))


def test_an_old_request_that_was_already_begun_is_finished():
    # live.json already points where the request wanted: the switch has happened, only the answer is missing
    request = {"id": "r1", "action": "rollback", "at": "2026-11-28T09:00:00+07:00"}
    st = state(live="v2", previous="v1", request=request)
    args = (P(live="v1", previous="v2"), st, rows(v1="replaced", v2="live"), ["v1", "v2"], None, None)
    assert next_steps(*args, now=NOW) == [("restart_worker",), ("confirm", "r1", "v1")]


def test_discarding_a_release_that_is_not_running_only_marks_it():
    request = {"id": "r1", "action": "discard", "version_id": "v3"}
    st = state(live="v1", candidate="v2", request=request)
    args = (P(live="v1", candidate="v2"), st, rows(v1="live", v2="parallel", v3="candidate"), ["v1", "v2", "v3"])
    assert next_steps(*args, None, None) == [("mark_discarded", "r1", "v3")]


def test_a_worker_that_runs_something_other_than_live_json_names_is_restarted():
    st = state(live="v1", candidate="v2")
    args = (P(live="v1", candidate="v2"), st, rows(v1="live", v2="parallel"), ["v1", "v2"], None, None)
    without = {"live": "v1", "candidate": None, "started_at": "2026-11-28T02:00:00+00:00"}
    assert next_steps(*args, worker_started=without) == [("restart_worker",)]
    as_named = {"live": "v1", "candidate": "v2", "started_at": "2026-11-28T02:00:00+00:00"}
    assert next_steps(*args, worker_started=as_named) == []
    assert next_steps(*args, worker_started=None) == []  # no start record yet: nothing is known


def test_a_candidate_that_must_stop_is_stopped_rather_than_restarted_into():
    st = state(live="v1", candidate="v2")
    args = (P(live="v1", candidate="v2"), st, rows(v1="live", v2="parallel"), ["v1", "v2"])
    without = {"live": "v1", "candidate": None, "started_at": "2026-11-28T02:00:00+00:00"}
    steps = next_steps(*args, status("v2", stopped="error: FileNotFoundError"), None, worker_started=without)
    assert steps == [("stop", "v2", "error: FileNotFoundError")]


def test_night_rate_leaves_out_frames_where_the_live_release_sees_the_shelf():
    # 28/11 12:15: the display moved out of the zone; the live release still saw its cans there
    shelf_frames = [
        {**c, "detections_json": json.dumps([HOT] * 3)} for c in night_captures(100, boxes=100, version="v2")
    ]
    assert night_rate(shelf_frames, "v2") is None  # not night frames: fewer than NIGHT_FRAMES left
    assert night_rate(night_captures(100, boxes=2, version="v2") + shelf_frames, "v2") == 2.0


def test_the_night_rule_and_the_shelf_numbers_agree():
    # the backend's rule for "the shelf is in view" (backend/shelf.py), imported by path
    assert (LIVE_SHELF_BOXES, LIVE_SHELF_CONF) == (shelf.PRODUCTS_MIN_BOXES, shelf.PRODUCTS_MIN_CONF)


STARTED = "2026-12-10T22:00:00+07:00"
CRITERIA = {"min_days": 3, "min_frames": 30, "min_diff_boxes": 0, "alpha": 0.05, "max_sku_drop": 0.05}
PASSED = {"passed": True, "failures": [], "where": "2026-12-10 to 2026-12-13", "frames": 360}
PUT = {"id": "r1", "action": "put_live", "version_id": "v2", "at": "2026-12-14T13:00:00+07:00"}


def at(text):
    return datetime.fromisoformat(text + "+07:00")


def door(now, *, harvested_until=None, result=None, request=None, **row_kw):
    v2 = {
        **row("parallel"),
        "label_free_check": True,
        "training_run": "train-20261208-2200",
        "parallel_started_at": STARTED,
        "criteria": CRITERIA,
        **row_kw,
    }
    return next_steps(
        P("v1", candidate="v2"),
        state(candidate="v2", request=request),
        {"v1": row("live"), "v2": v2},
        ["v1", "v2"],
        status("v2"),
        None,
        now=now,
        label_free=result,
        harvested_until=harvested_until,
    )


def test_the_comparison_starts_after_three_days_once_harvested():
    assert door(at("2026-12-13T21:59"), harvested_until="2026-12-13") == []
    assert door(at("2026-12-14T13:00"), harvested_until="2026-12-13") == [("label_free_compare", "v2")]


def test_the_comparison_waits_for_the_harvest_to_cover_the_window():
    assert door(at("2026-12-14T13:00"), harvested_until="2026-12-12") == []
    assert door(at("2026-12-20T13:00"), harvested_until=None) == []


def test_a_passed_comparison_is_written_once():
    assert door(at("2026-12-14T13:00"), result=PASSED) == [("label_free_pass", "v2", PASSED)]
    assert door(at("2026-12-14T13:00"), result=PASSED, label_free={"passed": True}) == []


def test_a_failed_comparison_stops_the_candidate_with_its_numbers():
    line = "possible new product: 14% of Slide boxes on 2026-12-10 to 2026-12-13 match no known flavour (limit 10%)"
    got = door(at("2026-12-14T13:00"), result={"passed": False, "failures": [line]})
    assert got == [("stop", "v2", f"label-free check: {line}")]


def test_put_live_waits_for_the_label_free_pass():
    assert door(at("2026-12-14T13:00"), request=PUT) == [("fail", "r1", LABEL_FREE_FIRST)]
    after = door(at("2026-12-14T13:00"), request=PUT, label_free={"passed": True})
    assert after[-1] == ("confirm", "r1", "v2")


def test_a_candidate_without_the_flag_is_judged_by_people_alone():
    fresh = {**PUT, "at": "2026-12-20T13:00:00+07:00"}  # PUT's own time would be past the 30-minute limit
    got = door(at("2026-12-20T13:00"), harvested_until="2026-12-19", request=fresh, label_free_check=False)
    assert ("fail", "r1", LABEL_FREE_FIRST) not in got and got[-1] == ("confirm", "r1", "v2")


def test_put_live_of_a_flagged_release_is_refused_in_any_status():
    fresh = {**PUT, "at": "2026-12-14T13:00:00+07:00"}
    for status_name in ("candidate", "stopped"):
        v2 = {**row(status_name), "label_free_check": True}
        got = next_steps(
            P("v1"),
            state(request=fresh),
            {"v1": row("live"), "v2": v2},
            ["v1", "v2"],
            None,
            None,
            now=at("2026-12-14T13:01"),
        )
        assert got == [("fail", "r1", LABEL_FREE_FIRST)], status_name


def door_with_other_steps(**row_kw):
    """The door on a day the comparison is due, with a release folder to register and worker numbers to copy."""
    v2 = {
        **row("parallel"),
        "label_free_check": True,
        "training_run": "train-20261208-2200",
        "parallel_started_at": STARTED,
        "criteria": CRITERIA,
        **row_kw,
    }
    return next_steps(
        P("v1", candidate="v2"),
        state(candidate="v2"),
        {"v1": row("live"), "v2": v2},
        ["v1", "v2", "v3"],
        status("v2", windows=7),
        None,
        now=at("2026-12-20T13:00"),
        harvested_until="2026-12-19",
    )


OTHER_STEPS = [("register", "v3"), ("sync_status", "v2", {"windows": 7, "late": 0, "errors": 0})]


@pytest.mark.parametrize(
    "row_kw",
    [
        {"parallel_started_at": "soon"},
        {"parallel_started_at": "2026-12-10T22:00:00"},  # no offset, while now has one
        {"parallel_started_at": 20261210},
        {"criteria": {**CRITERIA, "min_days": "three"}},
        {"criteria": {**CRITERIA, "min_days": "3"}},
        {"criteria": {**CRITERIA, "min_days": None}},
        {"criteria": {**CRITERIA, "min_days": True}},
        {"criteria": {**CRITERIA, "min_days": float("nan")}},
        {"criteria": {**CRITERIA, "min_days": [3]}},
        {"criteria": "3 days"},
    ],
)
def test_odd_row_data_makes_the_comparison_not_due_and_the_doors_other_steps_stay(row_kw):
    assert door_with_other_steps(**row_kw) == OTHER_STEPS


def test_the_comparison_is_due_with_the_same_row_when_it_reads():
    compare = ("label_free_compare", "v2")
    assert door_with_other_steps() == [OTHER_STEPS[0], compare, OTHER_STEPS[1]]
    assert door_with_other_steps(criteria={**CRITERIA, "min_days": 3.0}) == [OTHER_STEPS[0], compare, OTHER_STEPS[1]]
    assert door_with_other_steps(criteria={}) == [OTHER_STEPS[0], compare, OTHER_STEPS[1]]  # the default 3 days
    assert door_with_other_steps(criteria={**CRITERIA, "min_days": 30}) == OTHER_STEPS  # not yet


def test_a_result_of_another_version_is_no_result():
    now = at("2026-12-14T13:00")
    stale = {**PASSED, "version": "v1x"}
    assert door(now, result=stale) == []
    assert door(now, result=stale, harvested_until="2026-12-13") == [("label_free_compare", "v2")]
    assert door(now, result={**PASSED, "version": "v2"}) == [("label_free_pass", "v2", {**PASSED, "version": "v2"})]
    failed_other = {"passed": False, "failures": ["x"], "version": "v1x"}
    assert door(now, result=failed_other) == []


@pytest.mark.parametrize(
    "result",
    [{}, {"failures": []}, {"failures": ["x"]}, {"passed": "false", "failures": ["x"]}, {**PASSED, "version": None}],
)
def test_a_result_that_is_not_usable_is_no_result_and_the_comparison_is_asked_for_again(result):
    now = at("2026-12-14T13:00")
    assert door(now, result=result, harvested_until="2026-12-13") == [("label_free_compare", "v2")]
    assert door(now, result=result) == []  # not due yet: neither a stop nor a pass


def test_usable_result_is_a_bool_passed_of_this_version():
    assert usable_result({"passed": True}, "v2") and usable_result({"passed": False, "version": "v2"}, "v2")
    for result in (None, {}, {"failures": []}, {"passed": 1}, {"passed": "true"}, [True], "passed"):
        assert not usable_result(result, "v2"), result
    assert not usable_result({"passed": True, "version": "v1x"}, "v2")
    assert not usable_result({"passed": True, "version": None}, "v2")


def test_needs_label_free_is_a_flagged_unmeasured_release_in_parallel():
    flagged = {"status": "parallel", "label_free_check": True}
    assert needs_label_free(flagged)
    assert not needs_label_free({**flagged, "label_free": {"passed": True}})
    assert not needs_label_free({**flagged, "status": "candidate"}) and not needs_label_free(None)
    assert not needs_label_free({"status": "parallel"})
