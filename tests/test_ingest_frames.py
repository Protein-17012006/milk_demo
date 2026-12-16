"""Ingest: the frames drawn each hour for people to label, and the frames a correction asks for."""

from __future__ import annotations

import random
from decimal import Decimal

import boto3
import pytest
from backend_support import (
    AUDIT_14,
    CHEESE,
    HOT,
    TRN_14,
    _audits,
    _backend,
    _call,
    _correct,
    _corrections,
    _ingest,
    _shelf_plan,
    _table,
    _two_frames_at_14,
)
from moto import mock_aws


@mock_aws
def test_sampling_an_hour_again_creates_nothing_and_keeps_the_scoring_frame(monkeypatch: pytest.MonkeyPatch):
    _, ingest = _backend(monkeypatch)
    _ingest(ingest, "CAM-S01-A", "140700", [("hot160", 2)], with_frame=True)
    _ingest(ingest, "CAM-S01-A", "141200", [("hot160", 2)], with_frame=True)
    ingest.lambda_handler({"action": "sample_audits", "hour": "20261121-14"})
    first = _audits()
    again = ingest.lambda_handler({"action": "sample_audits", "hour": "20261121-14"})
    second = _audits()
    assert again["audits"] == []
    assert set(second) == {AUDIT_14, TRN_14}
    assert second[AUDIT_14]["capture_id"] != second[TRN_14]["capture_id"]
    assert second[AUDIT_14]["capture_id"] == first[AUDIT_14]["capture_id"]


@mock_aws
def test_training_frames_only_come_from_captures_that_see_the_display(monkeypatch: pytest.MonkeyPatch):
    _, ingest = _backend(monkeypatch)
    _ingest(ingest, "CAM-S01-A", "130000", [("hot160", 1)])  # a stock row, so the camera is known
    _ingest(ingest, "CAM-S01-A", "140700", [], with_frame=True, display_visible=False)
    ingest.lambda_handler({"action": "sample_audits", "hour": "20261121-14"})
    a = _audits()
    assert set(a) == {AUDIT_14} and a[AUDIT_14]["display_visible"] is False  # scored frames are not filtered


@mock_aws
def test_the_training_frame_is_never_a_capture_that_hides_the_display(monkeypatch: pytest.MonkeyPatch):
    _, ingest = _backend(monkeypatch)
    visible = "CAP-S01-20261121-140700"
    _ingest(ingest, "CAM-S01-A", "140700", [("hot160", 2)], with_frame=True, display_visible=True)
    _ingest(ingest, "CAM-S01-A", "141200", [("hot160", 2)], with_frame=True, display_visible=False)
    _ingest(ingest, "CAM-S01-A", "141700", [("hot160", 2)], with_frame=True, display_visible=False)
    s3, ddb = ingest._aws_clients()
    items = ingest.captures_in_hour(ddb, "CAM-S01-A", "S01", "20261121-14")
    outcomes = set()
    for seed in range(20):
        for audit_id in _audits():
            _table("test-audits").delete_item(Key={"store_id": "DEMO-S01", "audit_id": audit_id})
        ingest.sample_frames(s3, ddb, "CAM-S01-A", items, "20261121-14", random.Random(seed), None)
        a = _audits()
        if a[AUDIT_14]["capture_id"] == visible:
            assert set(a) == {AUDIT_14}  # the scoring frame took the only visible capture: no training frame
            outcomes.add("no training frame")
        else:
            assert a[TRN_14]["capture_id"] == visible
            outcomes.add("training frame")
    assert outcomes == {"no training frame", "training frame"}


@mock_aws
def test_a_corrected_reading_becomes_the_next_training_frame(monkeypatch: pytest.MonkeyPatch):
    api, ingest = _backend(monkeypatch)
    _ingest(ingest, "CAM-S01-A", "130500", [("hot160", 1)], with_frame=True)
    _two_frames_at_14(ingest)
    cid = _correct(api, "CAP-S01-20261121-130500")
    ingest.lambda_handler({"action": "sample_audits", "hour": "20261121-14"})
    trn = _audits()[TRN_14]
    assert (trn["capture_id"], trn["picked_by"], trn["correction_id"]) == ("CAP-S01-20261121-130500", "correction", cid)
    assert trn["purpose"] == "training" and trn["status"] == "pending"
    corr = _corrections()[cid]
    assert (corr["label_request"], corr["label_audit_id"]) == ("queued", TRN_14)


@mock_aws
def test_a_request_for_a_frame_already_in_the_queue_makes_no_second_frame(monkeypatch: pytest.MonkeyPatch):
    api, ingest = _backend(monkeypatch)
    for t in ("130500", "131000"):
        _ingest(ingest, "CAM-S01-A", t, [("hot160", 2)], with_frame=True)
    ingest.lambda_handler({"action": "sample_audits", "hour": "20261121-13"})
    trn_13 = "TRN-CAM-S01-A-20261121-13"
    cid = _correct(api, _audits()[trn_13]["capture_id"])
    _two_frames_at_14(ingest)
    ingest.lambda_handler({"action": "sample_audits", "hour": "20261121-14"})
    a = _audits()
    assert len(a) == 4
    assert a[TRN_14]["capture_id"].startswith("CAP-S01-20261121-14") and a[TRN_14]["picked_by"] == "random"
    corr = _corrections()[cid]
    assert (corr["label_request"], corr["label_audit_id"]) == ("queued", trn_13)


@mock_aws
def test_a_request_whose_frame_is_gone_is_dropped_and_the_hour_keeps_its_frame(monkeypatch: pytest.MonkeyPatch):
    api, ingest = _backend(monkeypatch)
    _ingest(ingest, "CAM-S01-A", "130500", [("hot160", 1)], with_frame=True)
    _two_frames_at_14(ingest)
    cid = _correct(api, "CAP-S01-20261121-130500")
    boto3.client("s3", region_name="ap-southeast-1").delete_object(  # the hub keeps frames 30 days
        Bucket="test-hub-bucket", Key="frames/CAM-S01-A/2026-11-21/CAM-S01-A_20261121_130500.jpg"
    )
    ingest.lambda_handler({"action": "sample_audits", "hour": "20261121-14"})
    a = _audits()
    assert a[TRN_14]["capture_id"].startswith("CAP-S01-20261121-14") and a[TRN_14]["picked_by"] == "random"
    corr = _corrections()[cid]
    assert (corr["label_request"], corr["label_request_note"]) == ("dropped", "the frame is no longer kept")
    assert "label_audit_id" not in corr


@mock_aws
def test_a_request_for_a_reading_without_a_frame_is_dropped(monkeypatch: pytest.MonkeyPatch):
    api, ingest = _backend(monkeypatch)
    _ingest(ingest, "CAM-S01-A", "130500", [("hot160", 1)])  # the hub stored no frame for it
    _two_frames_at_14(ingest)
    cid = _correct(api, "CAP-S01-20261121-130500")
    ingest.lambda_handler({"action": "sample_audits", "hour": "20261121-14"})
    assert _audits()[TRN_14]["picked_by"] == "random"
    corr = _corrections()[cid]
    assert (corr["label_request"], corr["label_request_note"]) == ("dropped", "the reading has no usable frame")


@mock_aws
def test_two_corrections_of_one_reading_give_one_frame(monkeypatch: pytest.MonkeyPatch):
    api, ingest = _backend(monkeypatch)
    _ingest(ingest, "CAM-S01-A", "130500", [("hot160", 1)], with_frame=True)
    _two_frames_at_14(ingest)
    first = _correct(api, "CAP-S01-20261121-130500")
    second = _correct(api, "CAP-S01-20261121-130500")
    ingest.lambda_handler({"action": "sample_audits", "hour": "20261121-14"})
    assert set(_audits()) == {AUDIT_14, TRN_14}
    corr = _corrections()
    assert [(corr[c]["label_request"], corr[c]["label_audit_id"]) for c in (first, second)] == [("queued", TRN_14)] * 2


@mock_aws
def test_one_request_is_served_an_hour_and_the_next_waits(monkeypatch: pytest.MonkeyPatch):
    api, ingest = _backend(monkeypatch)
    for t in ("130500", "131000"):
        _ingest(ingest, "CAM-S01-A", t, [("hot160", 1)], with_frame=True)
    _two_frames_at_14(ingest)
    _correct(api, "CAP-S01-20261121-130500")
    _correct(api, "CAP-S01-20261121-131000")
    ingest.lambda_handler({"action": "sample_audits", "hour": "20261121-14"})
    assert sorted(c["label_request"] for c in _corrections().values()) == ["pending", "queued"]
    assert set(_audits()) == {AUDIT_14, TRN_14}  # the day's number of frames does not grow


@mock_aws
def test_a_request_for_a_reading_of_a_later_hour_waits_for_that_hour(monkeypatch: pytest.MonkeyPatch):
    """The run for hour 14 happens during hour 15. A reading of hour 15 corrected before it must not become hour
    14's training frame: hour 15's own run could then draw the same capture as its scoring frame."""
    api, ingest = _backend(monkeypatch)
    _two_frames_at_14(ingest)
    _ingest(ingest, "CAM-S01-A", "150200", [("hot160", 1)], with_frame=True)
    cid = _correct(api, "CAP-S01-20261121-150200")
    ingest.lambda_handler({"action": "sample_audits", "hour": "20261121-14"})
    assert _audits()[TRN_14]["capture_id"].startswith("CAP-S01-20261121-14")
    assert _corrections()[cid]["label_request"] == "pending"
    ingest.lambda_handler({"action": "sample_audits", "hour": "20261121-15"})
    used = [audit_id for audit_id, a in _audits().items() if a["capture_id"] == "CAP-S01-20261121-150200"]
    assert len(used) == 1  # the capture is one frame to label, never two
    corr = _corrections()[cid]
    assert (corr["label_request"], corr["label_audit_id"]) == ("queued", used[0])


@mock_aws
def test_a_frame_that_is_already_a_training_frame_is_never_drawn_for_scoring(monkeypatch: pytest.MonkeyPatch):
    api, ingest = _backend(monkeypatch)
    _ingest(ingest, "CAM-S01-A", "150200", [("hot160", 1)], with_frame=True)
    for t in ("160700", "161200"):
        _ingest(ingest, "CAM-S01-A", t, [("hot160", 2)], with_frame=True)
    _correct(api, "CAP-S01-20261121-150200")
    ingest.lambda_handler({"action": "sample_audits", "hour": "20261121-16"})  # hour 15 was never sampled
    assert _audits()["TRN-CAM-S01-A-20261121-16"]["capture_id"] == "CAP-S01-20261121-150200"
    ingest.lambda_handler({"action": "sample_audits", "hour": "20261121-15"})  # ... and is sampled late
    audits = _audits()
    assert "AUD-CAM-S01-A-20261121-15" not in audits and "TRN-CAM-S01-A-20261121-15" not in audits


@mock_aws
def test_a_request_whose_capture_row_has_expired_is_dropped_with_the_reason(monkeypatch: pytest.MonkeyPatch):
    """Capture rows live CAPTURE_TTL_DAYS (7) days, far less than the frames: an old reading cannot be served."""
    api, ingest = _backend(monkeypatch)
    _ingest(ingest, "CAM-S01-A", "130500", [("hot160", 1)], with_frame=True)
    cid = _correct(api, "CAP-S01-20261121-130500")
    _table("test-captures").delete_item(Key={"camera_id": "CAM-S01-A", "capture_id": "CAP-S01-20261121-130500"})
    s3, ddb = ingest._aws_clients()
    # a week later the row may still be another camera's, or not yet swept: the request waits
    assert not ingest.serve_label_request(s3, ddb, "CAM-S01-A", "DEMO-S01", "TRN-CAM-S01-A-20261128-14", "20261128-14")
    assert _corrections()[cid]["label_request"] == "pending"
    assert not ingest.serve_label_request(s3, ddb, "CAM-S01-A", "DEMO-S01", "TRN-CAM-S01-A-20261129-14", "20261129-14")
    corr = _corrections()[cid]
    assert (corr["label_request"], corr["label_request_note"]) == (
        "dropped",
        "the reading is older than the captures kept",
    )
    assert _audits() == {}


@mock_aws
def test_one_request_that_fails_does_not_block_the_next(monkeypatch: pytest.MonkeyPatch):
    api, ingest = _backend(monkeypatch)
    for t in ("130500", "131000"):
        _ingest(ingest, "CAM-S01-A", t, [("hot160", 1)], with_frame=True)
    _two_frames_at_14(ingest)
    first = _correct(api, "CAP-S01-20261121-130500")
    second = _correct(api, "CAP-S01-20261121-131000")
    # the older request's row is damaged: its capture id is not text (DynamoDB would refuse it as a key)
    older = min(first, second)
    _table("test-corrections").update_item(
        Key={"store_id": "DEMO-S01", "correction_id": older},
        UpdateExpression="SET capture_id = :c",
        ExpressionAttributeValues={":c": 12345},
    )
    ingest.lambda_handler({"action": "sample_audits", "hour": "20261121-14"})
    corr = _corrections()
    newer = max(first, second)
    assert (corr[newer]["label_request"], corr[newer]["label_audit_id"]) == ("queued", TRN_14)
    assert (corr[older]["label_request"], corr[older]["label_request_note"]) == (
        "dropped",
        "the reading has no usable frame",
    )


@mock_aws
def test_a_request_that_raises_is_left_waiting_and_the_next_is_served(monkeypatch: pytest.MonkeyPatch):
    api, ingest = _backend(monkeypatch)
    for t in ("130500", "131000"):
        _ingest(ingest, "CAM-S01-A", t, [("hot160", 1)], with_frame=True)
    _two_frames_at_14(ingest)
    first = _correct(api, "CAP-S01-20261121-130500")
    second = _correct(api, "CAP-S01-20261121-131000")
    older, newer = min(first, second), max(first, second)
    broken = _corrections()[older]["capture_id"]
    real = ingest._write_frame_audit

    def flaky(s3_client, table, audit_id, purpose, pick, camera_id, candidate=None, extra=None):
        if purpose == "training" and pick["capture_id"] == broken:
            raise RuntimeError("the copy failed for a reason nobody foresaw")
        return real(s3_client, table, audit_id, purpose, pick, camera_id, candidate, extra)

    monkeypatch.setattr(ingest, "_write_frame_audit", flaky)
    ingest.lambda_handler({"action": "sample_audits", "hour": "20261121-14"})
    corr = _corrections()
    assert corr[older]["label_request"] == "pending"
    assert (corr[newer]["label_request"], corr[newer]["label_audit_id"]) == ("queued", TRN_14)


@mock_aws
def test_only_a_real_capture_id_asks_for_a_frame(monkeypatch: pytest.MonkeyPatch):
    api, _ = _backend(monkeypatch)
    for capture_id in ("—", "", "CAP-S01", 12345, "CAP-S01-20261121-140010; DROP", "x" * 3000):
        body = {
            "store_id": "DEMO-S01",
            "capture_id": capture_id,
            "sku_id": HOT,
            "corrected_sku_id": CHEESE,
            "action": "correct",
        }
        status, out = _call(api, "POST", "/v1/corrections", groups="field_team", body=body)
        assert (status, out["label_request"]) == (201, None), capture_id
    assert all("label_request" not in row for row in _table("test-corrections").scan()["Items"])
    body = {**body, "capture_id": "CAP-S01-20261121-140010-2"}
    assert _call(api, "POST", "/v1/corrections", groups="field_team", body=body)[1]["label_request"] == "pending"


@mock_aws
def test_the_frame_whose_count_jumps_is_the_training_frame(monkeypatch: pytest.MonkeyPatch):
    _, ingest = _backend(monkeypatch)
    for t, units in (("140700", 5), ("140705", 5), ("140710", 2)):  # one sampling window, one odd reading
        _ingest(ingest, "CAM-S01-A", t, [("hot160", units)], with_frame=True)
    strayed = "CAP-S01-20261121-140710"
    s3, ddb = ingest._aws_clients()
    items = ingest.captures_in_hour(ddb, "CAM-S01-A", "S01", "20261121-14")
    outcomes = set()
    for seed in range(20):
        for audit_id in _audits():
            _table("test-audits").delete_item(Key={"store_id": "DEMO-S01", "audit_id": audit_id})
        ingest.sample_frames(s3, ddb, "CAM-S01-A", items, "20261121-14", random.Random(seed), None)
        a = _audits()
        if a[AUDIT_14]["capture_id"] == strayed:  # the scoring frame took it: a training frame is still drawn
            assert a[TRN_14]["capture_id"] != strayed
            outcomes.add("scored")
        else:
            assert (a[TRN_14]["capture_id"], a[TRN_14]["picked_by"]) == (strayed, "count_jump")
            outcomes.add("training")
    assert outcomes == {"scored", "training"}


@mock_aws
def test_frames_outside_opening_hours_are_not_sampled(monkeypatch: pytest.MonkeyPatch):
    _, ingest = _backend(monkeypatch)
    _shelf_plan(open_time="06:00", close_time="14:00")
    _ingest(ingest, "CAM-S01-A", "140700", [("hot160", 2)], with_frame=True)
    ingest.lambda_handler({"action": "sample_audits", "hour": "20261121-14"})
    assert _audits() == {}


@mock_aws
def test_a_frame_to_label_keeps_the_display_score_of_its_capture(monkeypatch: pytest.MonkeyPatch):
    # the Model page's display check counts only frames the worker's check judged, so the score goes on the audit
    _, ingest = _backend(monkeypatch)
    _ingest(ingest, "CAM-S01-A", "140700", [("hot160", 2)], with_frame=True, display_visible=True, display_score=0.91)
    ingest.lambda_handler({"action": "sample_audits", "hour": "20261121-14"})
    audit = _audits()[AUDIT_14]
    assert (audit["display_visible"], audit["display_score"]) == (True, Decimal("0.91"))
    # no score on the capture (an older worker, or none learnt yet): none on the audit either
    _ingest(ingest, "CAM-S01-A", "150700", [("hot160", 2)], with_frame=True)
    ingest.lambda_handler({"action": "sample_audits", "hour": "20261121-15"})
    audit = _audits()["AUD-CAM-S01-A-20261121-15"]
    assert audit["display_visible"] is True and "display_score" not in audit


@mock_aws
def test_ingest_keeps_the_display_fields_and_old_records_mean_visible(monkeypatch: pytest.MonkeyPatch):
    _, ingest = _backend(monkeypatch)
    _ingest(ingest, "CAM-S01-A", "140700", [], display_visible=False)
    _ingest(ingest, "CAM-S01-A", "141200", [])
    items = {i["capture_id"]: i for i in _table("test-captures").scan()["Items"]}
    hidden, old = items["CAP-S01-20261121-140700"], items["CAP-S01-20261121-141200"]
    assert hidden["display_visible"] is False and float(hidden["display_score"]) == 0.2
    assert old["display_visible"] is True and "display_score" not in old
