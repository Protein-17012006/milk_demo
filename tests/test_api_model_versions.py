"""API: model versions, the verdict of a parallel run, requests of a team admin."""

from __future__ import annotations

import json
from datetime import datetime, timedelta

import boto3
import common
import pytest
from backend_support import PRIVATE, _at, _audits, _backend, _both_read, _call, _put_shelf, _table
from moto import mock_aws

# --- model versions on the Model page: the verdict of a parallel run and the requests a team admin may make --------

DETECTOR_CRITERIA = {"min_days": 3, "min_frames": 30, "min_diff_boxes": 0, "alpha": 0.05, "max_sku_drop": 0.05}


EASY_CRITERIA = {**DETECTOR_CRITERIA, "min_days": 1, "min_frames": 1}


REQUEST = "/v1/model/versions/request"


NOW = "2026-11-21T14:00:00+07:00"  # after the frames of the run below


def _machine_on(api, monkeypatch: pytest.MonkeyPatch, photo: str = "2026-11-21T13:55:00+07:00") -> None:
    """The clock at NOW and the newest photo of CAM-S01-A at `photo`."""
    _at(api, monkeypatch, NOW)
    _put_shelf("display#CAM-S01-A", camera_id="CAM-S01-A", updated_at=photo)


def _versions_seed(criteria: dict = DETECTOR_CRITERIA, previous: str | None = None) -> None:
    """Camera CAM-S01-A: v1 live, v2 running in parallel since 21/11 05:00 with these criteria."""
    table = _table("test-model-versions")
    state = {"camera_id": "CAM-S01-A", "version_id": "#state", "live": "v1", "candidate": "v2"}
    table.put_item(Item={**state, **({"previous": previous} if previous else {})})
    rows = [
        {"version_id": "v1", "status": "live", "kind": "baseline", "created_at": "2026-11-20T09:00:00+07:00"},
        {
            "version_id": "v2",
            "status": "parallel",
            "kind": "rules",
            "parent": "v1",
            "created_at": "2026-11-21T04:50:00+07:00",
            "parallel_started_at": "2026-11-21T05:00:00+07:00",
            "criteria": criteria,
        },
    ]
    for row in rows:
        table.put_item(Item=common.to_dynamodb_safe({"camera_id": "CAM-S01-A", **row}))


def _judge_hour(api, ingest, hour: int, third: str | None = "hot160") -> None:
    """One hour whose scoring frame both releases read, labelled by a person: the two cans both drew are right; the
    third box, which only the candidate drew, is a real can of `third` (the candidate was right alone) or, with
    third=None, not a product (the live release was right not to draw it)."""
    _both_read(ingest, f"{hour:02d}0700")
    ingest.lambda_handler({"action": "sample_audits", "hour": f"20261121-{hour:02d}"})
    last = (
        {"box_id": 3, "verdict": "wrong_sku", "true_sku_id": third}
        if third
        else {"box_id": 3, "verdict": "not_product"}
    )
    body = {
        "verdicts": [{"box_id": 1, "verdict": "correct"}, {"box_id": 2, "verdict": "correct"}, last],
        "missed": [],
        "misses_checked": True,
    }
    assert _call(api, "PUT", f"/v1/model/audits/AUD-CAM-S01-A-20261121-{hour:02d}", body=body)[0] == 200


def _state_row() -> dict:
    return _table("test-model-versions").get_item(Key={"camera_id": "CAM-S01-A", "version_id": "#state"})["Item"]


@mock_aws
def test_the_versions_route_shows_the_parallel_run_and_its_verdict(monkeypatch: pytest.MonkeyPatch):
    api, ingest = _backend(monkeypatch)
    _versions_seed(EASY_CRITERIA)
    for hour in range(8, 14):
        _judge_hour(api, ingest, hour)
    status, body = _call(api, "GET", "/v1/model/versions")
    assert status == 200 and [c["camera_id"] for c in body["cameras"]] == ["CAM-S01-A"]
    camera = body["cameras"][0]
    assert (camera["state"]["live"], camera["state"]["candidate"]) == ("v1", "v2")
    assert [(v["version_id"], v["status"]) for v in camera["versions"]] == [("v2", "parallel"), ("v1", "live")]
    report = camera["candidate"]
    assert report["version"] == "v2" and report["criteria"] == EASY_CRITERIA
    assert (report["tally"]["frames"], report["tally"]["days"]) == (6, 1)
    assert (report["tally"]["cand_wins"], report["tally"]["live_wins"]) == (6, 0)
    assert report["tally"]["per_sku"]["hot160"] == {"units": 18, "live_right": 12, "cand_right": 18}
    assert report["verdict"]["state"] == "better" and report["verdict"]["p"] == pytest.approx(0.03125)
    assert not PRIVATE & set(json.dumps(body).replace('"', " ").split())


@mock_aws
def test_the_versions_route_waits_with_what_is_missing(monkeypatch: pytest.MonkeyPatch):
    api, ingest = _backend(monkeypatch)
    _versions_seed()
    _judge_hour(api, ingest, 8)
    _, body = _call(api, "GET", "/v1/model/versions", query={"camera_id": "CAM-S01-A"})
    verdict = body["cameras"][0]["candidate"]["verdict"]
    assert verdict["state"] == "waiting" and verdict["missing"] == ["2 more days", "29 more judged frames"]
    assert _call(api, "GET", "/v1/model/versions", query={"camera_id": "CAM-S99-Z"})[1] == {"cameras": []}


@mock_aws
def test_a_camera_without_a_candidate_reports_none(monkeypatch: pytest.MonkeyPatch):
    api, _ingest_module = _backend(monkeypatch)
    table = _table("test-model-versions")
    table.put_item(Item={"camera_id": "CAM-S01-A", "version_id": "#state", "live": "v1"})
    table.put_item(Item={"camera_id": "CAM-S01-A", "version_id": "v1", "status": "live", "kind": "baseline"})
    _, body = _call(api, "GET", "/v1/model/versions")
    assert body["cameras"][0]["candidate"] is None
    assert _call(api, "GET", "/v1/model/versions", groups="datagent")[0] == 403


@mock_aws
def test_only_a_team_admin_may_request_and_only_what_is_allowed(monkeypatch: pytest.MonkeyPatch):
    api, ingest = _backend(monkeypatch)
    _versions_seed(EASY_CRITERIA)
    put_live = {"camera_id": "CAM-S01-A", "action": "put_live", "version_id": "v2"}
    _machine_on(api, monkeypatch)
    assert _call(api, "POST", REQUEST, groups="field_team", body=put_live)[0] == 403
    status, answer = _call(api, "POST", REQUEST, groups="team_admin", body=put_live)
    assert status == 409 and "not reached a result" in answer["message"]  # no frame judged yet: waiting
    assert "request" not in _state_row()
    for hour in range(8, 14):
        _judge_hour(api, ingest, hour)
    status, answer = _call(api, "POST", REQUEST, groups="team_admin", body=put_live)
    assert status == 202
    request = _state_row()["request"]
    assert (request["action"], request["version_id"], request["by"]) == ("put_live", "v2", "tester@datagent.io")
    assert request["id"] == answer["request"]["id"] and request["at"]
    status, answer = _call(api, "POST", REQUEST, groups="team_admin", body=put_live)
    assert (status, answer["message"]) == (409, "Another request is still running.")
    assert _state_row()["request"]["id"] == request["id"]


@mock_aws
def test_a_worse_candidate_cannot_be_put_live_but_can_be_discarded(monkeypatch: pytest.MonkeyPatch):
    api, ingest = _backend(monkeypatch)
    _versions_seed(EASY_CRITERIA)
    for hour in range(8, 14):
        _judge_hour(api, ingest, hour, third=None)
    _, body = _call(api, "GET", "/v1/model/versions")
    assert body["cameras"][0]["candidate"]["verdict"]["state"] == "worse"
    _machine_on(api, monkeypatch)
    put_live = {"camera_id": "CAM-S01-A", "action": "put_live", "version_id": "v2"}
    assert _call(api, "POST", REQUEST, groups="team_admin", body=put_live)[0] == 409
    discard = {"camera_id": "CAM-S01-A", "action": "discard", "version_id": "v2"}
    assert _call(api, "POST", REQUEST, groups="team_admin", body=discard)[0] == 202
    assert _state_row()["request"]["action"] == "discard"


@mock_aws
def test_roll_back_needs_an_earlier_version(monkeypatch: pytest.MonkeyPatch):
    api, _ingest_module = _backend(monkeypatch)
    _versions_seed()
    _machine_on(api, monkeypatch)
    rollback = {"camera_id": "CAM-S01-A", "action": "rollback"}
    status, answer = _call(api, "POST", REQUEST, groups="team_admin", body=rollback)
    assert (status, answer["message"]) == (409, "There is no earlier version to roll back to.")
    _versions_seed(previous="v0")
    assert _call(api, "POST", REQUEST, groups="team_admin", body=rollback)[0] == 202
    request = _state_row()["request"]
    assert request["action"] == "rollback" and "version_id" not in request


@mock_aws
def test_a_new_request_is_taken_once_the_runner_has_answered_the_last(monkeypatch: pytest.MonkeyPatch):
    api, _ingest_module = _backend(monkeypatch)
    _versions_seed(previous="v0")
    _machine_on(api, monkeypatch)
    rollback = {"camera_id": "CAM-S01-A", "action": "rollback"}
    assert _call(api, "POST", REQUEST, groups="team_admin", body=rollback)[0] == 202
    first = _state_row()["request"]["id"]
    _table("test-model-versions").update_item(
        Key={"camera_id": "CAM-S01-A", "version_id": "#state"},
        UpdateExpression="SET last_result = :r",
        ExpressionAttributeValues={
            ":r": {"request_id": first, "ok": True, "message": "", "at": "2026-11-21T09:00:00+07:00"}
        },
    )
    assert _call(api, "POST", REQUEST, groups="team_admin", body=rollback)[0] == 202
    assert _state_row()["request"]["id"] != first


def _switched(live: str, previous: str) -> None:
    """What the runner writes once it has switched the live version (ops/runner.py, _do_confirm)."""
    request = _state_row()["request"]
    _table("test-model-versions").update_item(
        Key={"camera_id": "CAM-S01-A", "version_id": "#state"},
        UpdateExpression="SET #l = :live, previous = :previous, last_result = :r REMOVE candidate",
        ExpressionAttributeNames={"#l": "live"},
        ExpressionAttributeValues={
            ":live": live,
            ":previous": previous,
            ":r": {"request_id": request["id"], "ok": True, "message": "", "at": "2026-11-21T14:01:00+07:00"},
        },
    )


BACK_TO_V0 = {"camera_id": "CAM-S01-A", "action": "rollback", "version_id": "v0"}


@mock_aws
def test_a_second_roll_back_from_an_old_page_does_not_bring_the_bad_version_back(monkeypatch: pytest.MonkeyPatch):
    # two admins look at v1 and both roll back to v0: once it is done, the second one would swap the two again
    api, _ingest_module = _backend(monkeypatch)
    _versions_seed(previous="v0")
    _machine_on(api, monkeypatch)
    assert _call(api, "POST", REQUEST, groups="team_admin", body=BACK_TO_V0)[0] == 202
    first = _state_row()["request"]
    assert "version_id" not in first  # the runner goes back to the state's own previous version
    # while it runs nothing has changed yet: the other one is told to wait
    status, answer = _call(api, "POST", REQUEST, groups="team_admin", body=BACK_TO_V0)
    assert (status, answer["error"], answer["message"]) == (409, "NOT_ALLOWED", "Another request is still running.")
    _switched(live="v0", previous="v1")
    status, answer = _call(api, "POST", REQUEST, groups="team_admin", body=BACK_TO_V0)
    assert (status, answer["error"]) == (409, "LIVE_CHANGED")
    assert answer["message"] == "The live version had changed before this was asked."
    assert (_state_row()["request"], _state_row()["live"]) == (first, "v0")
    # back to v1 is asked for by name, on purpose
    assert _call(api, "POST", REQUEST, groups="team_admin", body={**BACK_TO_V0, "version_id": "v1"})[0] == 202


@mock_aws
def test_a_roll_back_is_refused_when_it_would_go_to_another_version_than_named(monkeypatch: pytest.MonkeyPatch):
    # v2 went live and was rolled back since the page was read: v1 is live as before, but the one before it is now v2
    api, _ingest_module = _backend(monkeypatch)
    _versions_seed(previous="v0")
    _machine_on(api, monkeypatch)
    assert _call(api, "POST", REQUEST, groups="team_admin", body=BACK_TO_V0)[0] == 202
    _switched(live="v1", previous="v2")
    status, answer = _call(api, "POST", REQUEST, groups="team_admin", body=BACK_TO_V0)
    assert (status, answer["error"]) == (409, "LIVE_CHANGED")


@mock_aws
def test_a_roll_back_loses_against_a_switch_that_lands_between_its_look_and_its_write(monkeypatch: pytest.MonkeyPatch):
    api, _ingest_module = _backend(monkeypatch)
    _versions_seed(previous="v0")
    _machine_on(api, monkeypatch)
    assert _call(api, "POST", REQUEST, groups="team_admin", body=BACK_TO_V0)[0] == 202
    first = _state_row()["request"]

    def switched_meanwhile(*args, **kwargs):
        _switched(live="v0", previous="v1")
        return None

    monkeypatch.setattr(api.model_versions, "can", switched_meanwhile)
    status, answer = _call(api, "POST", REQUEST, groups="team_admin", body=BACK_TO_V0)
    assert (status, answer["error"]) == (409, "LIVE_CHANGED")
    assert (_state_row()["request"], _state_row()["live"]) == (first, "v0")


@mock_aws
def test_a_request_about_something_unknown_is_refused(monkeypatch: pytest.MonkeyPatch):
    api, _ingest_module = _backend(monkeypatch)
    _versions_seed()
    _machine_on(api, monkeypatch)
    admin = {"groups": "team_admin"}
    assert _call(api, "POST", REQUEST, body={"camera_id": "CAM-S01-A", "action": "retrain"}, **admin)[0] == 400
    assert _call(api, "POST", REQUEST, body={"camera_id": "CAM-S99-Z", "action": "rollback"}, **admin)[0] == 404
    unknown = {"camera_id": "CAM-S01-A", "action": "discard", "version_id": "v9"}
    assert _call(api, "POST", REQUEST, body=unknown, **admin)[0] == 404
    assert "request" not in _state_row()


@mock_aws
def test_the_versions_route_reads_the_frames_of_the_run_by_key_and_only_those(monkeypatch: pytest.MonkeyPatch):
    api, ingest = _backend(monkeypatch)
    _versions_seed(EASY_CRITERIA)
    for hour in range(8, 14):
        _judge_hour(api, ingest, hour)
    # a labelled frame of the day before the parallel run started that carries the candidate's id by mistake,
    # and one of another camera: neither belongs to this run
    judged = _audits()["AUD-CAM-S01-A-20261121-08"]
    before = {**judged, "audit_id": "AUD-CAM-S01-A-20261120-08", "capture_timestamp": "2026-11-20T08:07:00+07:00"}
    other = {**judged, "audit_id": "AUD-CAM-S01-B-20261121-08", "camera_id": "CAM-S01-B"}
    for item in (before, other):
        _table("test-audits").put_item(Item=item)
    real_scan = api.scan_all

    def never_the_audits(table, **kwargs):
        assert table.name != "test-audits", "the audits table grows for good: it is read by key, not scanned"
        return real_scan(table, **kwargs)

    monkeypatch.setattr(api, "scan_all", never_the_audits)
    status, body = _call(api, "GET", "/v1/model/versions")
    assert status == 200
    tally = body["cameras"][0]["candidate"]["tally"]
    assert (tally["frames"], tally["cand_wins"]) == (6, 6)


@mock_aws
def test_a_request_to_put_live_a_row_left_behind_is_refused(monkeypatch: pytest.MonkeyPatch):
    api, _ingest_module = _backend(monkeypatch)
    _versions_seed(EASY_CRITERIA)
    _machine_on(api, monkeypatch)
    left = {
        "camera_id": "CAM-S01-A",
        "version_id": "v3",
        "status": "parallel",
        "kind": "rules",
        "criteria": EASY_CRITERIA,
    }
    _table("test-model-versions").put_item(Item=common.to_dynamodb_safe(left))
    body = {"camera_id": "CAM-S01-A", "action": "put_live", "version_id": "v3"}
    status, answer = _call(api, "POST", REQUEST, groups="team_admin", body=body)
    assert (status, answer["message"]) == (409, "Only the candidate that is running now can be put live.")


# --- the buttons are off while the counting machine is off --------------------------------------------------------


def _ago(**ago) -> str:
    return (datetime.fromisoformat(NOW) - timedelta(**ago)).isoformat(timespec="seconds")


def _ask(api, action: str) -> tuple[int, dict]:
    version = {} if action == "rollback" else {"version_id": "v2"}
    return _call(
        api, "POST", REQUEST, groups="team_admin", body={"camera_id": "CAM-S01-A", "action": action, **version}
    )


@mock_aws
def test_a_photo_of_23_hours_59_still_takes_a_request_stamped_with_the_clock(monkeypatch: pytest.MonkeyPatch):
    api, _ingest_module = _backend(monkeypatch)
    _versions_seed(previous="v0")
    _machine_on(api, monkeypatch, photo=_ago(hours=23, minutes=59))
    status, answer = _ask(api, "rollback")
    assert status == 202
    assert answer["request"]["at"] == NOW and answer["request"]["id"].startswith("REQ-20261121140000-")


@mock_aws
def test_after_24_hours_without_a_photo_all_three_are_refused_and_nothing_is_written(monkeypatch: pytest.MonkeyPatch):
    api, ingest = _backend(monkeypatch)
    _versions_seed(EASY_CRITERIA, previous="v0")
    for hour in range(8, 14):
        _judge_hour(api, ingest, hour)
    _machine_on(api, monkeypatch, photo=_ago(hours=24, minutes=1))
    for action in ("put_live", "discard", "rollback"):
        status, answer = _ask(api, action)
        assert (status, answer["message"]) == (409, "Off while the counting machine is off."), action
    assert "request" not in _state_row()


@mock_aws
def test_a_camera_that_never_sent_a_photo_is_locked(monkeypatch: pytest.MonkeyPatch):
    api, _ingest_module = _backend(monkeypatch)
    _versions_seed(previous="v0")
    _at(api, monkeypatch, NOW)
    status, answer = _ask(api, "rollback")
    assert (status, answer["message"]) == (409, "Off while the counting machine is off.")
    assert "request" not in _state_row()


@mock_aws
def test_the_display_of_a_camera_and_its_store(monkeypatch: pytest.MonkeyPatch):
    api, _ingest_module = _backend(monkeypatch)
    ddb = boto3.resource("dynamodb", region_name="ap-southeast-1")
    store, display = api._display_of(ddb, "CAM-S01-A")  # no capture yet: the store that names the camera
    assert (store["store_id"], display) == ("DEMO-S01", None)
    assert api._display_of(ddb, "CAM-S99-Z") == (None, None)
    # a second camera the store row does not name is found by its display item
    _put_shelf("display#CAM-S01-B", camera_id="CAM-S01-B", updated_at=NOW)
    store, display = api._display_of(ddb, "CAM-S01-B")
    assert (store["store_id"], display["updated_at"]) == ("DEMO-S01", NOW)
    monkeypatch.setattr(api, "SHELF_TABLE", "")
    store, display = api._display_of(ddb, "CAM-S01-A")
    assert (store["store_id"], display) == ("DEMO-S01", None)
