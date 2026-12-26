"""Ingest: a candidate release's results and the frames that compare it with the live one."""

from __future__ import annotations

import json

import boto3
import pytest
from backend_support import (
    AUDIT_14,
    PRIVATE,
    TRN_14,
    _audits,
    _backend,
    _both_read,
    _call,
    _candidate,
    _ingest,
    _parallel_candidate,
    _table,
    _units,
)
from moto import mock_aws

# --- a candidate release's results (operations-loop design 5.2) -------------------------------------------------

OTHER_TABLES = (
    "test-latest-stock",
    "test-review-queue",
    "test-audits",
    "test-model-health",
    "test-shelf",
    "test-shelf-events",
    "test-corrections",
    "test-model-versions",
)


def _snapshot(names=OTHER_TABLES) -> dict[str, list[str]]:
    return {n: sorted(json.dumps(i, default=str, sort_keys=True) for i in _table(n).scan()["Items"]) for n in names}


def _capture_row(hhmmss: str, camera_id: str = "CAM-S01-A") -> dict | None:
    key = {"camera_id": camera_id, "capture_id": f"CAP-S01-20261121-{hhmmss}"}
    return _table("test-captures").get_item(Key=key).get("Item")


def test_a_candidate_result_updates_only_its_capture(monkeypatch: pytest.MonkeyPatch):
    with mock_aws():
        _api, ingest = _backend(monkeypatch)
        _ingest(ingest, "CAM-S01-A", "101500", [("hot160", 5)])
        before = _snapshot()
        ddb = boto3.resource("dynamodb", region_name="ap-southeast-1")
        out = ingest.ingest_candidate(_candidate("101500"), ddb)
        row = _capture_row("101500")
        assert out["status"] == "stored"
        assert row["candidate_version"] == "v2" and len(json.loads(row["candidate_detections_json"])) == 3
        assert row["units_found"] == 5  # the live reading stays as it was
        assert _snapshot() == before


def test_a_candidate_result_without_its_capture_is_skipped(monkeypatch: pytest.MonkeyPatch):
    with mock_aws():
        _api, ingest = _backend(monkeypatch)
        ddb = boto3.resource("dynamodb", region_name="ap-southeast-1")
        assert ingest.ingest_candidate(_candidate("999999"), ddb)["status"] == "skipped"
        assert _capture_row("999999") is None


def test_a_candidate_result_with_a_field_missing_is_skipped_not_raised(monkeypatch: pytest.MonkeyPatch):
    with mock_aws():
        _api, ingest = _backend(monkeypatch)
        _ingest(ingest, "CAM-S01-A", "101500", [("hot160", 5)])
        ddb = boto3.resource("dynamodb", region_name="ap-southeast-1")
        broken = {k: v for k, v in _candidate("101500").items() if k != "candidate_version"}
        assert ingest.ingest_candidate(broken, ddb)["status"] == "skipped"
        assert "candidate_version" not in _capture_row("101500")


def test_the_queue_sends_a_candidate_file_to_its_own_path(monkeypatch: pytest.MonkeyPatch):
    with mock_aws():
        api, ingest = _backend(monkeypatch)
        _ingest(ingest, "CAM-S01-A", "101500", [("hot160", 5)])
        units_before = _units(api)
        key = "results/CAM-S01-A/2026-11-21/CAP-S01-20261121-101500.candidate.json"
        boto3.client("s3", region_name="ap-southeast-1").put_object(
            Bucket="test-hub-bucket", Key=key, Body=json.dumps(_candidate("101500", boxes=9)).encode()
        )
        s3_event = {"Records": [{"s3": {"bucket": {"name": "test-hub-bucket"}, "object": {"key": key}}}]}
        out = ingest.lambda_handler({"Records": [{"body": json.dumps(s3_event)}]})
        assert out["results"] == [{"status": "stored", "capture_id": "CAP-S01-20261121-101500"}]
        assert _capture_row("101500")["candidate_version"] == "v2"
        assert _units(api) == units_before


@mock_aws
def test_a_scoring_frame_shows_the_boxes_of_both_versions_while_a_candidate_runs(monkeypatch: pytest.MonkeyPatch):
    _, ingest = _backend(monkeypatch)
    _parallel_candidate()
    _both_read(ingest, "140700")
    ingest.lambda_handler({"action": "sample_audits", "hour": "20261121-14"})
    audit = _audits()[AUDIT_14]
    boxes = json.loads(audit["ai_boxes_json"])
    assert audit["candidate_version"] == "v2"
    assert [(b["src"], b["sku_id"], b["needs_flavour"]) for b in boxes] == [
        ("both", "hot160", False),
        ("both", "hot160", False),
        ("cand", None, True),
    ]


@mock_aws
def test_a_training_frame_keeps_the_live_boxes_only(monkeypatch: pytest.MonkeyPatch):
    _, ingest = _backend(monkeypatch)
    _parallel_candidate()
    _both_read(ingest, "140700")
    _both_read(ingest, "141200")
    ingest.lambda_handler({"action": "sample_audits", "hour": "20261121-14"})
    training = _audits()[TRN_14]
    assert "candidate_version" not in training
    assert all(not PRIVATE & set(b) for b in json.loads(training["ai_boxes_json"]))
    assert len(json.loads(training["ai_boxes_json"])) == 2


@pytest.mark.parametrize("seed", ["none", "waiting", "another"])
def test_without_that_candidate_in_parallel_a_scoring_frame_is_as_before(monkeypatch: pytest.MonkeyPatch, seed):
    with mock_aws():
        _, ingest = _backend(monkeypatch)
        if seed == "waiting":
            _parallel_candidate(status="candidate")
        if seed == "another":
            _parallel_candidate(version="v3")
        _both_read(ingest, "140700")
        ingest.lambda_handler({"action": "sample_audits", "hour": "20261121-14"})
        audit = _audits()[AUDIT_14]
        assert "candidate_version" not in audit
        assert json.loads(audit["ai_boxes_json"]) == [
            {"box_id": 1, "sku_id": "hot160", "conf": 0.9, "box": [10, 20, 50, 80]},
            {"box_id": 2, "sku_id": "hot160", "conf": 0.9, "box": [70, 20, 50, 80]},
        ]


@mock_aws
def test_the_browser_never_learns_which_version_drew_a_box(monkeypatch: pytest.MonkeyPatch):
    api, ingest = _backend(monkeypatch)
    _parallel_candidate()
    _both_read(ingest, "140700")
    ingest.lambda_handler({"action": "sample_audits", "hour": "20261121-14"})
    status, detail = _call(api, "GET", f"/v1/model/audits/{AUDIT_14}")
    assert status == 200
    # blind flavours (spec 2026-11-28): the boxes both versions named hot160 show no name either
    assert [(b["sku_id"], b["needs_flavour"]) for b in detail["ai_boxes"]] == [(None, True)] * 3
    assert all(not PRIVATE & set(b) for b in detail["ai_boxes"])
    body = {
        "verdicts": [
            {"box_id": 1, "verdict": "wrong_sku", "true_sku_id": "hot160"},
            {"box_id": 2, "verdict": "wrong_sku", "true_sku_id": "hot160"},
            {"box_id": 3, "verdict": "wrong_sku", "true_sku_id": "hot160"},
        ],
        "missed": [],
        "misses_checked": True,
    }
    status, saved = _call(api, "PUT", f"/v1/model/audits/{AUDIT_14}", body=body)
    assert status == 200 and all(not PRIVATE & set(b) for b in saved["ai_boxes"])


@mock_aws
def test_a_disputed_box_cannot_be_called_right(monkeypatch: pytest.MonkeyPatch):
    api, ingest = _backend(monkeypatch)
    _parallel_candidate()
    _both_read(ingest, "140700")
    ingest.lambda_handler({"action": "sample_audits", "hour": "20261121-14"})
    body = {
        "verdicts": [{"box_id": n, "verdict": "correct"} for n in (1, 2, 3)],
        "missed": [],
        "misses_checked": True,
    }
    status, answer = _call(api, "PUT", f"/v1/model/audits/{AUDIT_14}", body=body)
    assert status == 400 and "box 3 needs a flavour" in answer["message"]


@mock_aws
def test_sampling_an_hour_again_adds_no_second_compare_frame(monkeypatch: pytest.MonkeyPatch):
    _, ingest = _backend(monkeypatch)
    _parallel_candidate()
    for minute in ("05", "10", "15", "20"):
        _both_read(ingest, f"14{minute}00")
    for _ in range(3):
        ingest.lambda_handler({"action": "sample_audits", "hour": "20261121-14"})
    assert sorted(i for i in _audits() if i.startswith("CMP-")) == ["CMP-CAM-S01-A-20261121-1"]


@mock_aws
def test_the_summary_scores_the_live_release_on_a_frame_with_both(monkeypatch: pytest.MonkeyPatch):
    api, ingest = _backend(monkeypatch)
    _parallel_candidate()
    _both_read(ingest, "140700")
    ingest.lambda_handler({"action": "sample_audits", "hour": "20261121-14"})
    body = {
        "verdicts": [
            {"box_id": 1, "verdict": "correct"},
            {"box_id": 2, "verdict": "correct"},
            {"box_id": 3, "verdict": "wrong_sku", "true_sku_id": "hot160"},  # a real Hot can only the candidate found
        ],
        "missed": [],
        "misses_checked": True,
    }
    assert _call(api, "PUT", f"/v1/model/audits/{AUDIT_14}", body=body)[0] == 200
    _, summary = _call(api, "GET", "/v1/model/summary", query={"days": "0"})
    assert summary["n_audits"] == 1
    hot = next(row for row in summary["per_sku"] if row["sku_id"] == "hot160")
    assert (hot["model_units"], hot["true_units"], hot["missed_units"]) == (2, 3, 1)


def _day_of_differing_captures(ingest, candidate_boxes: int = 3) -> None:
    for hour in range(6, 22):
        for minute in ("05", "10", "15"):
            _both_read(ingest, f"{hour:02d}{minute}00", candidate_boxes=candidate_boxes)
        ingest.lambda_handler({"action": "sample_audits", "hour": f"20261121-{hour:02d}"})


@mock_aws
def test_compare_frames_stop_at_eight_a_day(monkeypatch: pytest.MonkeyPatch):
    api, ingest = _backend(monkeypatch)
    _parallel_candidate()
    _day_of_differing_captures(ingest)
    audits = _audits()
    compare_ids = sorted(i for i in audits if i.startswith("CMP-"))
    assert compare_ids == [f"CMP-CAM-S01-A-20261121-{n}" for n in range(1, 9)]
    assert {audits[i]["purpose"] for i in compare_ids} == {"compare"}
    assert {audits[i]["candidate_version"] for i in compare_ids} == {"v2"}
    for hour in range(6, 14):  # eight frames, one from each of the first eight hours
        taken = [a["capture_id"] for a in audits.values() if a["capture_id"].startswith(f"CAP-S01-20261121-{hour:02d}")]
        assert len(taken) == len(set(taken)) == 3
    _, listed = _call(api, "GET", "/v1/model/audits", query={"days": "0"})
    assert {i["purpose"] for i in listed["items"] if i["audit_id"].startswith("CMP-")} == {"compare"}
    _, summary = _call(api, "GET", "/v1/model/summary", query={"days": "0"})
    assert summary["n_audits"] == 0  # nothing labelled yet, and a comparison frame never counts


@mock_aws
def test_no_compare_frame_when_the_two_versions_agree(monkeypatch: pytest.MonkeyPatch):
    _, ingest = _backend(monkeypatch)
    _parallel_candidate()
    _day_of_differing_captures(ingest, candidate_boxes=2)
    assert not [i for i in _audits() if i.startswith("CMP-")]


@mock_aws
def test_no_compare_frame_without_a_candidate_in_parallel(monkeypatch: pytest.MonkeyPatch):
    _, ingest = _backend(monkeypatch)
    _day_of_differing_captures(ingest)
    assert not [i for i in _audits() if i.startswith("CMP-")]


@mock_aws
def test_the_hourly_health_keeps_the_boxes_of_both_versions(monkeypatch: pytest.MonkeyPatch):
    _, ingest = _backend(monkeypatch)
    _parallel_candidate()
    _both_read(ingest, "140700")
    _both_read(ingest, "141200")
    _ingest(ingest, "CAM-S01-A", "141700", [], display_visible=False)  # the display is away
    ddb = boto3.resource("dynamodb", region_name="ap-southeast-1")
    assert ingest.ingest_candidate(_candidate("141700", boxes=1), ddb)["status"] == "stored"
    _ingest(ingest, "CAM-S01-A", "150700", [("hot160", 2)])  # an hour the candidate did not read
    key = {"camera_id": "CAM-S01-A", "hour": "20261121-14"}
    for _ in range(2):  # the same hour again gives the same numbers
        for hour in ("20261121-14", "20261121-15"):
            ingest.lambda_handler({"action": "sample_audits", "hour": hour})
        row = _table("test-model-health").get_item(Key=key)["Item"]
        assert row["candidates"] == {"v2": {"shelf": [2, 4, 6], "empty": [1, 0, 1], "unclear": [0, 0, 0]}}
    other = _table("test-model-health").get_item(Key={**key, "hour": "20261121-15"})["Item"]
    assert other["captures"] == 1 and "candidates" not in other
