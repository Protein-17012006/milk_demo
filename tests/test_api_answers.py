"""API: a person's answer to a reading (right, wrong, unsure, not ours) and what the product card then says."""

from __future__ import annotations

import boto3
import pytest
from backend_support import CHEESE, HOT, _backend, _call, _ingest, _table
from moto import mock_aws


def _queued(api, ingest) -> dict:
    """A flagged reading of Hot waiting in the queue, as the body a correction of it would start from."""
    _ingest(ingest, "CAM-S01-A", "140010", [("hot160", 1)], with_frame=True, flagged=("hot160",))
    (item,) = _table("test-review-queue").scan()["Items"]
    return {
        "store_id": "DEMO-S01",
        "queue_key": item["queue_key"],
        "reading_id": item["reading_id"],
        "capture_id": item["capture_id"],
        "sku_id": HOT,
    }


def _answer(api, body: dict, action: str, **more) -> tuple[int, dict]:
    return _call(api, "POST", "/v1/corrections", groups="field_team", body={**body, "action": action, **more})


def _card(api) -> dict:
    status, body = _call(api, "GET", f"/v1/products/{HOT}", groups="field_team")
    assert status == 200
    return body["validation"]


def _corrections() -> list[dict]:
    return _table("test-corrections").scan()["Items"]


def _queue_status() -> str:
    (item,) = _table("test-review-queue").scan()["Items"]
    return item["status"]


@mock_aws
def test_a_right_answer_is_shown_on_that_reading(monkeypatch: pytest.MonkeyPatch):
    api, ingest = _backend(monkeypatch)
    body = _queued(api, ingest)
    before = _card(api)
    assert (before["answer"], before["reading_id"], before["status"]) == (None, None, "Chờ duyệt")
    assert _answer(api, body, "confirm")[0] == 200
    seen = _card(api)
    assert (seen["answer"], seen["reading_id"], seen["status"]) == ("right", body["reading_id"], "Đã xác nhận")
    assert seen["reviewed_at"] and seen["mismatch_type"] == "None"
    _ingest(ingest, "CAM-S01-A", "140510", [("hot160", 2)])
    newer = _card(api)
    assert (newer["answer"], newer["reading_id"], newer["reviewed_at"]) == (None, None, None)


@mock_aws
def test_a_second_answer_replaces_the_first(monkeypatch: pytest.MonkeyPatch):
    api, ingest = _backend(monkeypatch)
    body = _queued(api, ingest)
    assert _answer(api, body, "correct", corrected_sku_id=CHEESE)[0] == 201
    status, out = _answer(api, body, "correct", corrected_sku_id="Slide Original 145g")
    assert (status, out["correction_id"], out["label_request"]) == (201, f"COR-{body['reading_id']}", "pending")
    (row,) = _corrections()
    assert row["corrected_sku_id"] == "Slide Original 145g"
    seen = _card(api)
    assert (seen["answer"], seen["expected_label"]) == ("wrong", "Slide Original 145g")
    assert (seen["label_request"], seen["status"], seen["result"]) == ("pending", "Đã sửa", "Không đạt")

    assert _answer(api, body, "confirm")[0] == 200
    seen = _card(api)
    assert (seen["answer"], seen["expected_label"], seen["mismatch_type"]) == ("right", HOT, "None")
    (row,) = _corrections()
    assert (row["withdrawn"], row["label_request"]) == (True, "withdrawn")
    assert ingest.pending_requests(boto3.resource("dynamodb", region_name="ap-southeast-1"), "DEMO-S01") == []

    assert _answer(api, body, "correct", corrected_sku_id=CHEESE)[0] == 201
    (row,) = _corrections()
    assert "withdrawn" not in row and row["label_request"] == "pending"
    assert _card(api)["answer"] == "wrong"


@mock_aws
def test_a_frame_already_in_line_stays_answered(monkeypatch: pytest.MonkeyPatch):
    api, ingest = _backend(monkeypatch)
    body = _queued(api, ingest)
    assert _answer(api, body, "correct", corrected_sku_id=CHEESE)[0] == 201
    _table("test-corrections").update_item(
        Key={"store_id": "DEMO-S01", "correction_id": f"COR-{body['reading_id']}"},
        UpdateExpression="SET label_request = :s, label_audit_id = :a",
        ExpressionAttributeValues={":s": "queued", ":a": "TRN-CAM-S01-A-20261121-14"},
    )
    status, out = _answer(api, body, "correct", corrected_sku_id="Slide Original 145g")
    assert (status, out["label_request"]) == (201, "queued")
    assert _answer(api, body, "unsure")[0] == 200
    (row,) = _corrections()
    assert (row["label_request"], row["label_audit_id"]) == ("queued", "TRN-CAM-S01-A-20261121-14")


@mock_aws
@pytest.mark.parametrize(("action", "status_name"), [("unsure", "Không chắc"), ("not_ours", "Không phải hàng mình")])
def test_unsure_and_not_ours_are_no_corrections(monkeypatch: pytest.MonkeyPatch, action: str, status_name: str):
    api, ingest = _backend(monkeypatch)
    body = _queued(api, ingest)
    status, out = _answer(api, body, action)
    assert (status, out["status"], bool(out["reviewed_at"])) == (200, status_name, True)
    assert set(out) == {"status", "reviewed_at"}
    assert _corrections() == [] and _queue_status() == status_name
    seen = _card(api)
    assert (seen["answer"], seen["status"], seen["mismatch_type"]) == (action, status_name, "None")


@mock_aws
def test_an_old_correction_says_nothing_about_todays_reading(monkeypatch: pytest.MonkeyPatch):
    api, ingest = _backend(monkeypatch)
    _ingest(ingest, "CAM-S01-A", "140010", [("hot160", 1)])
    _table("test-corrections").put_item(
        Item={
            "store_id": "DEMO-S01",
            "correction_id": "COR-20261128120000-abc123",
            "reading_id": "RD-S01-20261120-090000-000",
            "sku_id": HOT,
            "corrected_sku_id": CHEESE,
            "discrepancy_category": "Wrong SKU",
            "sku_match_correct": False,
            "correction_date": "2026-11-28T12:00:00+07:00",
        }
    )
    seen = _card(api)
    assert (seen["answer"], seen["reading_id"], seen["status"]) == (None, None, None)
    assert (seen["mismatch_type"], seen["expected_label"], seen["result"]) == ("None", HOT, "Pending")


@mock_aws
def test_the_corrected_number_comes_back(monkeypatch: pytest.MonkeyPatch):
    api, ingest = _backend(monkeypatch)
    body = _queued(api, ingest)
    assert _answer(api, body, "correct", corrected_unit_count=5, discrepancy_category="Wrong Count")[0] == 201
    seen = _card(api)
    assert (seen["corrected_unit_count"], seen["answer"]) == (5, "wrong")


@mock_aws
def test_an_answer_does_not_fall_on_a_newer_reading_in_the_queue(monkeypatch: pytest.MonkeyPatch):
    api, ingest = _backend(monkeypatch)
    old = _queued(api, ingest)
    _ingest(ingest, "CAM-S01-A", "140510", [("hot160", 1)], with_frame=True, flagged=("hot160",))
    for action in ("confirm", "unsure", "not_ours"):
        status, out = _answer(api, old, action)
        assert (status, out["error"]) == (409, "READING_REPLACED") and out["message"]
    assert _queue_status() == "Chờ duyệt" and _card(api)["answer"] is None and _corrections() == []


@mock_aws
def test_an_answer_that_withdraws_a_correction_is_taken_after_the_queue_moved_on(monkeypatch: pytest.MonkeyPatch):
    api, ingest = _backend(monkeypatch)
    old = _queued(api, ingest)
    assert _answer(api, old, "correct", corrected_sku_id=CHEESE)[0] == 201
    _ingest(ingest, "CAM-S01-A", "140510", [("hot160", 1)], with_frame=True, flagged=("hot160",))
    assert _answer(api, old, "confirm")[0] == 200
    (row,) = _corrections()
    assert (row["withdrawn"], row["answer"]) == (True, "right") and _queue_status() == "Chờ duyệt"


@mock_aws
def test_a_made_up_reading_id_is_not_a_readings_id(monkeypatch: pytest.MonkeyPatch):
    """The website puts "RD-<capture>" or a dash where it has no reading: one capture holds many products."""
    api, _ = _backend(monkeypatch)
    for reading_id in ("RD-CAP-S01-20261121-140010", "—", ""):
        body = {"store_id": "DEMO-S01", "sku_id": HOT, "reading_id": reading_id}
        assert _answer(api, body, "correct", corrected_sku_id=CHEESE)[0] == 201
    assert len({row["correction_id"] for row in _corrections()}) == 3


@mock_aws
def test_a_frame_put_in_line_while_an_answer_is_saved_stays_in_line(monkeypatch: pytest.MonkeyPatch):
    api, ingest = _backend(monkeypatch)
    body = _queued(api, ingest)
    assert _answer(api, body, "correct", corrected_sku_id=CHEESE)[0] == 201
    real = api._of_reading

    def read_then_ingest_queues(table, store_id, reading_id):
        rows = real(table, store_id, reading_id)
        for row in rows:
            _table("test-corrections").update_item(
                Key={"store_id": store_id, "correction_id": row["correction_id"]},
                UpdateExpression="SET label_request = :q",
                ExpressionAttributeValues={":q": "queued"},
            )
        return rows

    monkeypatch.setattr(api, "_of_reading", read_then_ingest_queues)
    assert _answer(api, body, "confirm")[0] == 200
    (row,) = _corrections()
    assert (row["label_request"], row["answer"]) == ("queued", "right")


@mock_aws
def test_a_queue_row_marked_corrected_without_a_correction_says_no_answer(monkeypatch: pytest.MonkeyPatch):
    api, ingest = _backend(monkeypatch)
    body = _queued(api, ingest)
    _table("test-review-queue").update_item(
        Key={"store_id": "DEMO-S01", "queue_key": body["queue_key"]},
        UpdateExpression="SET #s = :s",
        ExpressionAttributeNames={"#s": "status"},
        ExpressionAttributeValues={":s": "Đã sửa"},
    )
    seen = _card(api)
    assert (seen["answer"], seen["reading_id"], seen["reviewed_at"], seen["status"]) == (None, None, None, "Đã sửa")
