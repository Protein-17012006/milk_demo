"""Which requests the Model page may make about model versions (operations-loop design 5.2)."""

from __future__ import annotations

from datetime import datetime, timedelta
from functools import partial

from model_versions import MACHINE_OFF, STATE_ID, STATUSES, can, machine_off, switched_at

NOW = datetime.fromisoformat("2026-11-21T14:00:00+07:00")
PHOTO = "2026-11-21T13:55:00+07:00"
ask = partial(can, last_photo=PHOTO, now=NOW)  # the counting machine is on


def test_put_live_needs_a_parallel_run_and_a_verdict():
    state = {"live": "v1", "previous": None, "candidate": "v2", "request": None}
    assert ask("put_live", state, {"version_id": "v2", "status": "parallel"}, "better") is None
    assert ask("put_live", state, {"version_id": "v2", "status": "parallel"}, "no_difference") is None
    assert ask("put_live", state, {"version_id": "v2", "status": "parallel"}, "waiting") is not None
    assert ask("put_live", state, {"version_id": "v2", "status": "parallel"}, "worse") is not None
    assert ask("put_live", state, {"version_id": "v2", "status": "candidate"}, "better") is not None
    assert ask("put_live", state, None, "better") is not None
    assert ask("rollback", state, None, None) is not None
    assert ask("rollback", {**state, "previous": "v0"}, None, None) is None


def test_discard_only_a_waiting_or_running_candidate():
    state = {"live": "v1", "previous": None, "candidate": "v2", "request": None}
    assert ask("discard", state, {"version_id": "v2", "status": "candidate"}, None) is None
    assert ask("discard", state, {"version_id": "v2", "status": "parallel"}, "worse") is None
    assert ask("discard", state, {"version_id": "v2", "status": "live"}, None) is not None
    assert ask("discard", state, None, None) is not None


def test_one_request_at_a_time():
    state = {"live": "v1", "previous": "v0", "candidate": None, "request": {"id": "r1"}, "last_result": None}
    assert ask("rollback", state, None, None) == "Another request is still running."
    done = {**state, "last_result": {"request_id": "r1", "ok": True}}
    assert ask("rollback", done, None, None) is None
    earlier = {**state, "last_result": {"request_id": "r0", "ok": True}}
    assert ask("rollback", earlier, None, None) == "Another request is still running."


def test_an_unknown_action_is_refused():
    assert ask("retrain", {"live": "v1"}, None, None) is not None


def test_when_a_request_changed_the_live_version():
    done = {"at": "2026-12-10T10:05:20+07:00", "ok": True, "request_id": "r1"}
    for action, at in (("rollback", done["at"]), ("put_live", done["at"]), ("discard", None)):
        assert switched_at({"request": {"id": "r1", "action": action}, "last_result": done}) == at
    asked = {"id": "r1", "action": "rollback"}
    assert switched_at({"request": asked, "last_result": {**done, "ok": False}}) is None
    assert switched_at({"request": {**asked, "id": "r2"}, "last_result": done}) is None  # not carried out yet
    assert switched_at({"request": asked}) is None and switched_at({}) is None


def test_names_the_runner_and_the_website_share():
    assert STATE_ID == "#state"
    assert STATUSES == ("candidate", "parallel", "live", "replaced", "discarded", "stopped")


def test_only_the_candidate_that_is_running_can_be_put_live():
    state = {"live": "v1", "previous": None, "candidate": "v2", "request": None}
    assert ask("put_live", state, {"version_id": "v2", "status": "parallel"}, "better") is None
    left_behind = {"version_id": "v3", "status": "parallel"}  # a row that still says parallel but is not the candidate
    assert ask("put_live", state, left_behind, "better") == "Only the candidate that is running now can be put live."


def _before(**ago) -> str:
    return (NOW - timedelta(**ago)).isoformat(timespec="seconds")


def test_the_machine_is_off_when_the_last_photo_is_more_than_a_day_old():
    assert not machine_off(_before(hours=23, minutes=59), NOW)
    assert not machine_off(_before(hours=24), NOW)
    assert machine_off(_before(hours=24, minutes=1), NOW)
    assert machine_off(None, NOW) and machine_off("", NOW)


def test_nothing_may_be_asked_while_the_counting_machine_is_off():
    assert MACHINE_OFF == "Off while the counting machine is off."
    state = {"live": "v1", "previous": "v0", "candidate": "v2", "request": None}
    row = {"version_id": "v2", "status": "parallel"}
    old = _before(hours=25)
    for action in ("put_live", "discard", "rollback"):
        assert can(action, state, row, "better", last_photo=PHOTO, now=NOW) is None
        assert can(action, state, row, "better", last_photo=old, now=NOW) == MACHINE_OFF
        assert can(action, state, row, "better", last_photo=None, now=NOW) == MACHINE_OFF
    # before every other rule, after the name of the action
    busy = {**state, "request": {"id": "r1"}}
    assert can("rollback", busy, None, None, last_photo=old, now=NOW) == MACHINE_OFF
    assert can("retrain", state, None, None, last_photo=old, now=NOW) == "Unknown action: retrain."
