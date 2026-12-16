"""Ingest: a capture into the tables, latest stock, the hourly official pick and health."""

from __future__ import annotations

import json
from datetime import UTC

import boto3
import common
import pytest
from backend_support import (
    AUDIT_14,
    CHEESE,
    HOT,
    LOOK_A,
    LOOK_B,
    TH_MERGED,
    TH_SWEET,
    TRN_14,
    _audits,
    _auth_event,
    _backend,
    _call,
    _export,
    _ingest,
    _put_capture,
    _table,
    _units,
)
from moto import mock_aws

TH_LOW = "TH true MILK Sữa Tươi Tiệt Trùng Ít Đường 180ml"  # official name of TMP-MLK-TH-02


@mock_aws
def test_previous_hour_is_in_ict(monkeypatch: pytest.MonkeyPatch):
    _, ingest = _backend(monkeypatch)
    from datetime import datetime

    assert ingest.previous_hour(datetime(2026, 11, 23, 6, 24, tzinfo=UTC)) == "20261123-12"


@mock_aws
def test_capture_keeps_model_version_and_boxes(monkeypatch: pytest.MonkeyPatch):
    _, ingest = _backend(monkeypatch)
    dets = [
        {"sku_id": "hot160", "conf": 0.87, "box": [948, 326, 72, 167]},
        {"sku_id": "hot160", "conf": 0.94, "box": [1190, 288, 74, 150]},
    ]
    _ingest(ingest, "CAM-S01-A", "140700", [("hot160", 2)], detections=dets, model_version="v3")
    _ingest(ingest, "CAM-S01-A", "140710", [("hot160", 2)])
    new = _table("test-captures").get_item(Key={"camera_id": "CAM-S01-A", "capture_id": "CAP-S01-20261121-140700"})[
        "Item"
    ]
    old = _table("test-captures").get_item(Key={"camera_id": "CAM-S01-A", "capture_id": "CAP-S01-20261121-140710"})[
        "Item"
    ]
    assert new["model_version"] == "v3" and json.loads(new["detections_json"]) == dets
    assert old["model_version"] == "unknown" and "detections_json" not in old


@mock_aws
def test_a_look_goes_from_the_capture_to_the_frame_and_never_to_the_browser(monkeypatch: pytest.MonkeyPatch):
    api, ingest = _backend(monkeypatch)
    dets = [
        {"sku_id": "hot160", "conf": 0.9, "box": [10, 20, 50, 80], "look": LOOK_A},
        {"sku_id": "hot160", "conf": 0.8, "box": [70, 20, 50, 80]},
    ]
    _ingest(ingest, "CAM-S01-A", "130000", [("hot160", 1)])
    _ingest(ingest, "CAM-S01-A", "140700", [("hot160", 2)], detections=dets, with_frame=True)
    _ingest(ingest, "CAM-S01-A", "141200", [("hot160", 2)], detections=dets, with_frame=True)
    capture = _table("test-captures").get_item(Key={"camera_id": "CAM-S01-A", "capture_id": "CAP-S01-20261121-140700"})[
        "Item"
    ]
    assert json.loads(capture["detections_json"]) == dets
    ingest.lambda_handler({"action": "sample_audits", "hour": "20261121-14"})
    assert set(_audits()) == {AUDIT_14, TRN_14}
    for frame in _audits().values():
        stored = json.loads(frame["ai_boxes_json"])
        assert stored[0]["look"] == LOOK_A and "look" not in stored[1]
    for audit_id in (AUDIT_14, TRN_14):
        status, detail = _call(api, "GET", f"/v1/model/audits/{audit_id}")
        assert status == 200 and len(detail["ai_boxes"]) == 2
        assert all("look" not in b for b in detail["ai_boxes"])
        assert LOOK_A not in json.dumps(detail) and '"look"' not in json.dumps(detail)
    body = {
        "verdicts": [
            {"box_id": 1, "verdict": "wrong_sku", "true_sku_id": "hot160"},
            {"box_id": 2, "verdict": "wrong_sku", "true_sku_id": "original145"},
        ],
        "missed": [],
    }
    status, saved = _call(api, "PUT", f"/v1/model/audits/{AUDIT_14}", body={**body, "misses_checked": True})
    assert status == 200 and LOOK_A not in json.dumps(saved) and '"look"' not in json.dumps(saved)
    skipped = _call(api, "POST", f"/v1/model/audits/{TRN_14}/skip", body={"reason": "blocked"})[1]
    assert LOOK_A not in json.dumps(skipped) and '"look"' not in json.dumps(skipped)


@mock_aws
def test_looks_in_the_detections_change_nothing_in_the_cv_output_export(monkeypatch):
    api, _ = _backend(monkeypatch)
    cap = _put_capture("2026-11-24", "10:00:00", 2)
    plain = _export(api)["body"]
    dets = [{"sku_id": "hot160", "conf": 0.9, "box": [1, 2, 3, 4], "look": LOOK_B}]
    _table("test-captures").update_item(
        Key={"camera_id": "CAM-S01-A", "capture_id": cap},
        UpdateExpression="SET detections_json = :d",
        ExpressionAttributeValues={":d": json.dumps(dets)},
    )
    with_looks = _export(api)["body"]
    assert with_looks == plain
    lines = with_looks.lstrip("﻿").splitlines()
    assert lines[0].split(",") == common.CV_OUTPUT_COLUMNS and len(lines) == 2
    assert LOOK_B not in with_looks


@mock_aws
def test_hourly_sampling_picks_one_frame_and_copies_it(monkeypatch: pytest.MonkeyPatch):
    _, ingest = _backend(monkeypatch)
    for t in ("140700", "140710", "140710-2"):
        _ingest(ingest, "CAM-S01-A", t, [("hot160", 2)], with_frame=True)
    _ingest(ingest, "CAM-S01-A", "150000", [("hot160", 1)], with_frame=True)

    ingest.lambda_handler({"action": "sample_audits", "hour": "20261121-14"})

    audits = _table("test-audits").scan()["Items"]
    assert sorted(a["audit_id"] for a in audits) == ["AUD-CAM-S01-A-20261121-14", "TRN-CAM-S01-A-20261121-14"]
    audit = next(a for a in audits if a["audit_id"].startswith("AUD-"))
    assert audit["status"] == "pending"
    assert audit["capture_id"] in {"CAP-S01-20261121-140700", "CAP-S01-20261121-140710", "CAP-S01-20261121-140710-2"}
    assert [b["box"] for b in json.loads(audit["ai_boxes_json"])] == [[10, 20, 50, 80], [70, 20, 50, 80]]
    assert audit["image_key"].startswith("audits/frames/CAM-S01-A/2026-11-21/CAM-S01-A_20261121_14")
    copied = (
        boto3.client("s3", region_name="ap-southeast-1")
        .get_object(Bucket="test-analytics-bucket", Key=audit["image_key"])["Body"]
        .read()
    )
    assert copied == f"jpeg {audit['capture_id'].rsplit('20261121-', 1)[1]}".encode()


@mock_aws
def test_sampling_the_same_hour_twice_keeps_one_audit(monkeypatch: pytest.MonkeyPatch):
    _, ingest = _backend(monkeypatch)
    for t in ("140700", "140710"):
        _ingest(ingest, "CAM-S01-A", t, [("hot160", 2)], with_frame=True)
    ingest.lambda_handler({"action": "sample_audits", "hour": "20261121-14"})
    first = _table("test-audits").get_item(Key={"store_id": "DEMO-S01", "audit_id": AUDIT_14})["Item"]["capture_id"]
    ingest.lambda_handler({"action": "sample_audits", "hour": "20261121-14"})
    audits = _table("test-audits").scan()["Items"]
    assert len(audits) == 2 and {a["audit_id"]: a["capture_id"] for a in audits}[AUDIT_14] == first


@mock_aws
def test_an_hour_whose_captures_have_no_frame_gets_no_audit(monkeypatch: pytest.MonkeyPatch):
    _, ingest = _backend(monkeypatch)
    for t in ("140700", "140710"):
        _ingest(ingest, "CAM-S01-A", t, [("hot160", 2)])
    ingest.lambda_handler({"action": "sample_audits", "hour": "20261121-14"})
    assert _table("test-audits").scan()["Items"] == []


@mock_aws
def test_health_item_for_the_hour(monkeypatch: pytest.MonkeyPatch):
    _, ingest = _backend(monkeypatch)
    for t in ("140700", "140710", "140710-2"):
        _ingest(ingest, "CAM-S01-A", t, [("hot160", 2)], with_frame=True)
    ingest.lambda_handler({"action": "sample_audits", "hour": "20261121-14"})
    item = _table("test-model-health").get_item(Key={"camera_id": "CAM-S01-A", "hour": "20261121-14"})["Item"]
    assert item["captures"] == 3 and item["expires_at"] > 0


@mock_aws
def test_the_hourly_run_samples_before_the_official_pick(monkeypatch: pytest.MonkeyPatch):
    # the official pick scans the whole captures table; if it fails as the table grows, the hour must
    # already have its frame to label
    _, ingest = _backend(monkeypatch)
    _ingest(ingest, "CAM-S01-A", "140700", [("hot160", 2)], with_frame=True)
    monkeypatch.setattr(ingest, "previous_hour", lambda now: "20261121-14")

    def broken(*_args):
        raise MemoryError("captures table too large")

    monkeypatch.setattr(ingest, "_handle_hourly_official", broken)
    with pytest.raises(MemoryError):
        ingest.lambda_handler({"source": "aws.events"})
    assert [a["audit_id"] for a in _table("test-audits").scan()["Items"]] == ["AUD-CAM-S01-A-20261121-14"]


def _cv_output_keys() -> list[str]:
    listed = boto3.client("s3", region_name="ap-southeast-1").list_objects_v2(
        Bucket="test-analytics-bucket", Prefix="warehouse/cv_output/"
    )
    return sorted(item["Key"] for item in listed.get("Contents", []))


class _NoCaptureScan:
    """A DynamoDB resource whose captures table refuses a scan: the table holds a week of captures, and one scan
    page of it missed the hour the official output needs (S3 had no cv_output after 22/11)."""

    def __init__(self, resource):
        self._resource = resource

    def Table(self, name):  # noqa: N802 - the boto3 name
        table = self._resource.Table(name)
        if name == "test-captures":

            def scan(**_kwargs):
                raise AssertionError("the captures table was scanned")

            table.scan = scan
        return table

    def __getattr__(self, name):
        return getattr(self._resource, name)


@mock_aws
def test_the_hourly_official_pick_reads_the_previous_hour_by_capture_id(monkeypatch: pytest.MonkeyPatch):
    _, ingest = _backend(monkeypatch)
    _ingest(ingest, "CAM-S01-A", "140700", [("hot160", 2)], with_frame=True)
    _ingest(ingest, "CAM-S01-A", "141200", [("hot160", 3)], with_frame=True)
    _ingest(ingest, "CAM-S01-A", "150000", [("hot160", 4)], with_frame=True)
    monkeypatch.setattr(ingest, "previous_hour", lambda now: "20261121-14")
    real_clients = ingest._aws_clients

    def clients(*args):
        s3_client, ddb_resource = real_clients(*args)
        return s3_client, _NoCaptureScan(ddb_resource)

    monkeypatch.setattr(ingest, "_aws_clients", clients)
    out = ingest.lambda_handler({"source": "aws.events"})
    assert (out["hour"], out["official_written"]) == ("2026-11-21T14", 1)
    assert _cv_output_keys() == ["warehouse/cv_output/year=2026/month=11/day=21/CAP-S01-20261121-141200.jsonl"]


@mock_aws
def test_the_official_pick_of_a_past_hour_by_hand_leaves_the_model_page_alone(monkeypatch: pytest.MonkeyPatch):
    # run by hand to fill an hour the broken pick missed: that hour's frames to label are the scheduled run's job
    _, ingest = _backend(monkeypatch)
    _ingest(ingest, "CAM-S01-A", "140700", [("hot160", 2)], with_frame=True)
    _ingest(ingest, "CAM-S01-A", "150000", [("hot160", 4)], with_frame=True)
    out = ingest.lambda_handler({"action": "select_hourly_official", "hour_prefix": "2026-11-21T14"})
    assert (out["hour"], out["official_written"]) == ("2026-11-21T14", 1)
    assert "model_page" not in out
    assert _cv_output_keys() == ["warehouse/cv_output/year=2026/month=11/day=21/CAP-S01-20261121-140700.jsonl"]
    assert _table("test-audits").scan()["Items"] == []
    with pytest.raises(ValueError):
        ingest.lambda_handler({"action": "select_hourly_official", "hour_prefix": "2026-11-21 14"})


@mock_aws
def test_backfill_writes_health_for_past_hours(monkeypatch: pytest.MonkeyPatch):
    _, ingest = _backend(monkeypatch)
    _ingest(ingest, "CAM-S01-A", "140700", [("hot160", 2)])
    _ingest(ingest, "CAM-S01-A", "150000", [("hot160", 1)])
    ingest.lambda_handler({"action": "backfill_model_health", "days": 1, "until": "20261121-16"})
    hours = sorted(i["hour"] for i in _table("test-model-health").scan()["Items"])
    assert hours == ["20261121-14", "20261121-15"]


@mock_aws
def test_a_sku_missing_from_the_next_capture_drops_to_zero(monkeypatch: pytest.MonkeyPatch):
    # 22/11 night: false Vinamilk readings stayed "on shelf" because later captures never mentioned them
    api, ingest = _backend(monkeypatch)
    _ingest(ingest, "CAM-S01-A", "140700", [("cheese145", 3), ("hot160", 1)])
    _ingest(ingest, "CAM-S01-A", "140710", [("cheese145", 3)])

    units = _units(api)
    assert (units[HOT], units[CHEESE]) == (0, 3)
    kpi = json.loads(api.lambda_handler(_auth_event("GET", "/v1/kpi"))["body"])
    assert kpi["total_on_shelf_units"] == 3


@mock_aws
def test_seeded_skus_reach_the_website_with_their_own_photo(monkeypatch: pytest.MonkeyPatch):
    api, _ = _backend(monkeypatch)
    resp = api.lambda_handler(_auth_event("GET", "/v1/products"))
    images = {p["sku_id"]: p["image_url"] for p in json.loads(resp["body"])["items"]}

    assert images[TH_MERGED] == "/images/products/th-true-milk-fresh-milk-180ml.png"
    assert images["Slide Cheese 145g"] == "/images/products/slide-cheese-145g.png"


@mock_aws
def test_a_capture_from_another_camera_leaves_the_first_cameras_skus(monkeypatch: pytest.MonkeyPatch):
    api, ingest = _backend(monkeypatch)
    _ingest(ingest, "CAM-S01-A", "140700", [("TMP-MLK-TH-01", 2)])
    _ingest(ingest, "CAM-S01-B", "140710", [("TMP-MLK-TH-02", 3)])

    units = _units(api)
    assert (units[TH_SWEET], units[TH_LOW]) == (2, 3)


@mock_aws
def test_an_older_capture_arriving_late_leaves_a_newer_reading(monkeypatch: pytest.MonkeyPatch):
    # SQS does not keep order: the 14:07:00 result can be ingested after the 14:07:10 one
    api, ingest = _backend(monkeypatch)
    _ingest(ingest, "CAM-S01-A", "140710", [("TMP-MLK-TH-01", 2)])
    _ingest(ingest, "CAM-S01-A", "140700", [("TMP-MLK-TH-02", 3)])

    assert _units(api)[TH_SWEET] == 2


@mock_aws
def test_an_hour_gives_a_scoring_frame_and_a_training_frame(monkeypatch: pytest.MonkeyPatch):
    _, ingest = _backend(monkeypatch)
    _ingest(ingest, "CAM-S01-A", "140700", [("hot160", 2)], with_frame=True)
    _ingest(ingest, "CAM-S01-A", "141200", [("hot160", 2)], with_frame=True)
    ingest.lambda_handler({"action": "sample_audits", "hour": "20261121-14"})
    a = _audits()
    assert set(a) == {AUDIT_14, TRN_14}
    assert a[AUDIT_14]["capture_id"] != a[TRN_14]["capture_id"]
    assert (a[AUDIT_14]["purpose"], a[TRN_14]["purpose"]) == ("scoring", "training")


@mock_aws
def test_summary_and_top_50_ignore_training_frames(monkeypatch: pytest.MonkeyPatch):
    api, ingest = _backend(monkeypatch)
    _ingest(ingest, "CAM-S01-A", "140700", [("hot160", 2)], with_frame=True)
    _ingest(ingest, "CAM-S01-A", "141200", [("hot160", 2)], with_frame=True)
    ingest.lambda_handler({"action": "sample_audits", "hour": "20261121-14"})
    body = {
        "verdicts": [{"box_id": 1, "verdict": "correct"}, {"box_id": 2, "verdict": "correct"}],
        "missed": [],
        "misses_checked": True,
    }
    assert _call(api, "PUT", f"/v1/model/audits/{TRN_14}", body=body)[0] == 200
    _, summary = _call(api, "GET", "/v1/model/summary", query={"days": "0"})
    assert summary["n_audits"] == 0
    _, items = _call(api, "GET", "/v1/model/audits", query={"days": "0"})
    assert {i["audit_id"]: i["purpose"] for i in items["items"]} == {AUDIT_14: "scoring", TRN_14: "training"}
