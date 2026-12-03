"""Integration tests with mocked AWS (moto) matching KHANG-T001 CI conventions."""

from __future__ import annotations

import base64
import importlib.util
import json
import random
import re
import sys
import urllib.parse
from decimal import Decimal
from pathlib import Path

import boto3
import pytest
from botocore.exceptions import ClientError
from moto import mock_aws

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from datetime import UTC

import common  # noqa: E402
import label_checks  # noqa: E402


def _load_module(name: str, file_path: Path):
    spec = importlib.util.spec_from_file_location(name, str(file_path))
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _auth_event(
    method: str,
    path: str,
    groups: str = "datagent",
    body: dict | None = None,
    query: dict | None = None,
    email: str = "tester@datagent.io",
):
    return {
        "httpMethod": method,
        "path": path,
        "queryStringParameters": query or {},
        "headers": {"origin": "https://main.d2k8euxy0yoiv8.amplifyapp.com"},
        "requestContext": {
            "authorizer": {
                "claims": {
                    "sub": "user-sub-001",
                    "email": email,
                    "cognito:groups": groups,
                }
            }
        },
        "body": json.dumps(body) if body is not None else None,
    }


def _create_mock_infra(region: str = "ap-southeast-1"):
    ddb = boto3.client("dynamodb", region_name=region)
    tables = [
        ("test-captures", "camera_id", "capture_id"),
        ("test-latest-stock", "store_id", "sku_id"),
        ("test-review-queue", "store_id", "queue_key"),
        ("test-sku-master", "sku_id", None),
        ("test-store-list", "store_id", None),
        ("test-corrections", "store_id", "correction_id"),
        ("test-user-prefs", "user_sub", None),
        ("test-audits", "store_id", "audit_id"),
        ("test-model-health", "camera_id", "hour"),
        ("test-shelf", "store_id", "key"),
        ("test-shelf-events", "store_id", "event_key"),
        ("test-model-versions", "camera_id", "version_id"),
    ]
    for name, pk, sk in tables:
        key_schema = [{"AttributeName": pk, "KeyType": "HASH"}]
        attr_defs = [{"AttributeName": pk, "AttributeType": "S"}]
        if sk:
            key_schema.append({"AttributeName": sk, "KeyType": "RANGE"})
            attr_defs.append({"AttributeName": sk, "AttributeType": "S"})
        ddb.create_table(
            TableName=name,
            KeySchema=key_schema,
            AttributeDefinitions=attr_defs,
            BillingMode="PAY_PER_REQUEST",
        )

    s3 = boto3.client("s3", region_name=region)
    for bucket in ("test-analytics-bucket", "test-hub-bucket"):
        s3.create_bucket(Bucket=bucket, CreateBucketConfiguration={"LocationConstraint": region})


TH_SWEET = "TH true MILK Sữa Tươi Tiệt Trùng Có Đường 180ml"  # official name of TMP-MLK-TH-01
TH_LOW = "TH true MILK Sữa Tươi Tiệt Trùng Ít Đường 180ml"  # official name of TMP-MLK-TH-02


def _backend(monkeypatch: pytest.MonkeyPatch):
    """Both Lambdas on moto tables with the SKU master seeded. Call inside mock_aws."""
    region = "ap-southeast-1"
    env = {
        "AWS_REGION": region,
        "AWS_DEFAULT_REGION": region,
        "CAPTURES_TABLE": "test-captures",
        "LATEST_STOCK_TABLE": "test-latest-stock",
        "REVIEW_QUEUE_TABLE": "test-review-queue",
        "SKU_MASTER_TABLE": "test-sku-master",
        "STORE_LIST_TABLE": "test-store-list",
        "CORRECTIONS_TABLE": "test-corrections",
        "USER_PREFS_TABLE": "test-user-prefs",
        "AUDITS_TABLE": "test-audits",
        "MODEL_HEALTH_TABLE": "test-model-health",
        "SHELF_TABLE": "test-shelf",
        "SHELF_EVENTS_TABLE": "test-shelf-events",
        "MODEL_VERSIONS_TABLE": "test-model-versions",
        "ANALYTICS_BUCKET": "test-analytics-bucket",
        "HUB_BUCKET": "test-hub-bucket",
    }
    for key, value in env.items():
        monkeypatch.setenv(key, value)
    _create_mock_infra(region)
    api = _load_module("moto_api_handler", ROOT / "backend" / "api" / "handler.py")
    ingest = _load_module("moto_ingest_handler", ROOT / "backend" / "ingest" / "handler.py")
    assert api.lambda_handler(_auth_event("POST", "/v1/admin/seed", groups="team_admin"))["statusCode"] == 200
    return api, ingest


def _ingest(
    ingest,
    camera_id: str,
    hhmmss: str,
    counts: list[tuple[str, int]],
    *,
    detections=None,
    model_version=None,
    with_frame: bool = False,
    display_visible: bool | None = None,
    display_score: float | None = None,
    flagged: tuple[str, ...] = (),
) -> None:
    """Ingest one hub result of store DEMO-S01 taken on 21/11 at hhmmss (may carry a -2 suffix); counts are
    (model label, units). with_frame puts a fake frame in the hub bucket, as the hub does. display_visible sets
    the worker's field (False also sets a low display_score); None leaves it out, as old workers did. display_score
    sets the worker's score, as a worker that has learnt the display sends it. Rows of the labels in flagged are
    flagged Low Confidence (0.5), as the worker flags them."""
    capture_id = f"CAP-S01-20261121-{hhmmss}"
    ts = f"2026-11-21T{hhmmss[:2]}:{hhmmss[2:4]}:{hhmmss[4:6]}+07:00"
    image = f"{camera_id}_20261121_{hhmmss}.jpg"
    image_key = f"frames/{camera_id}/2026-11-21/{image}" if with_frame else ""
    if with_frame:
        boto3.client("s3", region_name="ap-southeast-1").put_object(
            Bucket="test-hub-bucket", Key=image_key, Body=f"jpeg {hhmmss}".encode()
        )
    head = {
        "capture_id": capture_id,
        "store_id": "DEMO-S01",
        "camera_id": camera_id,
        "capture_timestamp": ts,
        "capture_source": "CCTV",
        "image_filename": image,
    }
    rows = [
        {
            **head,
            "reading_id": f"RD-S01-20261121-{hhmmss}-{i:03d}",
            "sku_id": label,
            "sku_name": label,
            "unit_count": units,
            "confidence_score": 0.5 if label in flagged else 0.9,
            "detection_method": "Visual",
            "bounding_box": [[10 + 60 * k, 20, 50, 80] for k in range(units)],
            "is_flagged": label in flagged,
            "flag_reason": "Low Confidence" if label in flagged else "",
            "processing_time_ms": 20,
        }
        for i, (label, units) in enumerate(counts, start=1)
    ]
    total = sum(units for _, units in counts)
    n_flagged = sum(row["is_flagged"] for row in rows)
    record = {
        **head,
        "image_key": image_key,
        "processing_time_ms": 20,
        "units_found": total,
        "flagged_rows": n_flagged,
        "rows": rows,
        "log": {
            **head,
            "units_found": total,
            "rows_written": len(rows),
            "flagged_rows": n_flagged,
            "processing_time_ms": 20,
        },
    }
    if detections is not None:
        record["detections"] = detections
    if model_version is not None:
        record["model_version"] = model_version
    if display_visible is not None:
        record["display_visible"] = display_visible
        if not display_visible:
            record["display_score"] = 0.2
    if display_score is not None:
        record["display_score"] = display_score
    normalized = ingest._normalize_record(record, source_bucket="test-hub-bucket")
    assert ingest.ingest_capture(normalized)["status"] == "ingested"


def _table(name: str):
    return boto3.resource("dynamodb", region_name="ap-southeast-1").Table(name)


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


LOOK_A = "A" * 192  # a look as the worker sends it: 144 bytes as base64
LOOK_B = "B" * 192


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


def _units(api) -> dict[str, int]:
    resp = api.lambda_handler(_auth_event("GET", "/v1/products"))
    assert resp["statusCode"] == 200
    return {p["sku_id"]: p["unit_count"] for p in json.loads(resp["body"])["items"]}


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


AUDIT_14 = "AUD-CAM-S01-A-20261121-14"


def _one_pending_audit(ingest, counts=(("hot160", 2),)) -> None:
    """A stock row for the camera at 13:00, then one capture with a frame at 14:07, sampled into an audit."""
    _ingest(ingest, "CAM-S01-A", "130000", [("hot160", 1)])
    _ingest(ingest, "CAM-S01-A", "140700", list(counts), with_frame=True)
    ingest.lambda_handler({"action": "sample_audits", "hour": "20261121-14"})


def _call(
    api, method: str, path: str, groups: str = "field_team", body=None, query=None, email: str = "tester@datagent.io"
) -> tuple[int, dict]:
    resp = api.lambda_handler(_auth_event(method, path, groups=groups, body=body, query=query, email=email))
    return resp["statusCode"], json.loads(resp["body"])


TRN_14 = "TRN-CAM-S01-A-20261121-14"


def _audits() -> dict[str, dict]:
    return {i["audit_id"]: i for i in _table("test-audits").scan()["Items"]}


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


# --- The training frame follows signals (operations-loop design 5.4): a correction's request, then a count jump ---


def _correct(api, capture_id: str) -> str:
    """A field-team correction of a reading of that capture (Hot said, Cheese meant); returns its id."""
    body = {
        "store_id": "DEMO-S01",
        "capture_id": capture_id,
        "sku_id": HOT,
        "corrected_sku_id": CHEESE,
        "action": "correct",
    }
    status, out = _call(api, "POST", "/v1/corrections", groups="field_team", body=body)
    assert status == 201
    return out["correction_id"]


def _corrections() -> dict[str, dict]:
    return {i["correction_id"]: i for i in _table("test-corrections").scan()["Items"]}


def _two_frames_at_14(ingest) -> None:
    for t in ("140700", "141200"):
        _ingest(ingest, "CAM-S01-A", t, [("hot160", 2)], with_frame=True)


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


@mock_aws
def test_an_old_audit_without_purpose_counts_by_its_id(monkeypatch: pytest.MonkeyPatch):
    api, ingest = _backend(monkeypatch)
    _one_pending_audit(ingest)
    _table("test-audits").update_item(
        Key={"store_id": "DEMO-S01", "audit_id": AUDIT_14}, UpdateExpression="REMOVE purpose"
    )
    body = {
        "verdicts": [{"box_id": 1, "verdict": "correct"}, {"box_id": 2, "verdict": "correct"}],
        "missed": [],
        "misses_checked": True,
    }
    assert _call(api, "PUT", f"/v1/model/audits/{AUDIT_14}", body=body)[0] == 200
    assert _call(api, "GET", "/v1/model/summary", query={"days": "0"})[1]["n_audits"] == 1
    items = _call(api, "GET", "/v1/model/audits", query={"days": "0"})[1]["items"]
    assert [i["purpose"] for i in items] == ["scoring"]


@mock_aws
def test_datagent_cannot_open_model_routes(monkeypatch: pytest.MonkeyPatch):
    api, ingest = _backend(monkeypatch)
    _one_pending_audit(ingest)
    for method, path in (
        ("GET", "/v1/model/audits"),
        ("GET", f"/v1/model/audits/{AUDIT_14}"),
        ("PUT", f"/v1/model/audits/{AUDIT_14}"),
        ("POST", f"/v1/model/audits/{AUDIT_14}/skip"),
        ("GET", "/v1/model/summary"),
        ("GET", "/v1/model/health"),
    ):
        assert _call(api, method, path, groups="datagent", body={})[0] == 403


@mock_aws
def test_list_and_detail_for_field_team(monkeypatch: pytest.MonkeyPatch):
    api, ingest = _backend(monkeypatch)
    _one_pending_audit(ingest)
    status, listing = _call(api, "GET", "/v1/model/audits", query={"status": "pending", "days": "0"})
    assert status == 200
    assert [i["audit_id"] for i in listing["items"]] == [AUDIT_14]
    assert listing["counts"] == {"pending": 1, "done": 0, "skipped": 0}
    status, detail = _call(api, "GET", f"/v1/model/audits/{AUDIT_14}")
    assert status == 200 and detail["frame_url"]
    assert len(detail["ai_boxes"]) == 2
    assert {"label": "hot160", "name": "Slide Hot & Spicy 160g"} in detail["sku_choices"]


@mock_aws
def test_saving_labels_marks_the_audit_done(monkeypatch: pytest.MonkeyPatch):
    api, ingest = _backend(monkeypatch)
    _one_pending_audit(ingest)
    # blind flavours (spec 2026-11-28): the two hot160 boxes show no name, so the labeller sends flavour picks
    body = {
        "verdicts": [
            {"box_id": 1, "verdict": "wrong_sku", "true_sku_id": "hot160"},
            {"box_id": 2, "verdict": "wrong_sku", "true_sku_id": "original145"},
        ],
        "missed": [{"sku_id": "hot160", "x": 5, "y": 5}],
        "misses_checked": True,
    }
    status, saved = _call(api, "PUT", f"/v1/model/audits/{AUDIT_14}", body=body)
    assert status == 200
    assert saved["status"] == "done" and saved["labeled_by"] == "tester@datagent.io"
    assert saved["verdicts"] == [{**v, "blind": True} for v in body["verdicts"]] and saved["missed"] == body["missed"]


SLIDE_GROUP = ["cheese145", "hot160", "original145", "sourcream150"]  # product-name order of the seeded masters


@mock_aws
def test_a_missed_can_whose_flavour_is_not_visible_is_offered_saved_and_refused_when_not_a_group(monkeypatch):
    api, ingest = _backend(monkeypatch)
    _one_pending_audit(ingest)
    status, detail = _call(api, "GET", f"/v1/model/audits/{AUDIT_14}")
    assert status == 200
    groups = detail["missed_groups"]
    assert {"look_alikes": SLIDE_GROUP, "name": "Slide — flavour not visible"} in groups
    assert all(len(g["look_alikes"]) >= 2 and "TMP-MLK-TH-00" not in g["look_alikes"] for g in groups)
    verdicts = [
        {"box_id": 1, "verdict": "wrong_sku", "true_sku_id": "hot160"},
        {"box_id": 2, "verdict": "wrong_sku", "true_sku_id": "hot160"},
    ]
    unseen = {"sku_id": None, "look_alikes": list(reversed(SLIDE_GROUP)), "x": 7, "y": 9}
    body = {"verdicts": verdicts, "missed": [unseen], "misses_checked": True}
    status, saved = _call(api, "PUT", f"/v1/model/audits/{AUDIT_14}", body=body)
    assert status == 200
    assert saved["missed"] == [{"sku_id": None, "look_alikes": SLIDE_GROUP, "x": 7, "y": 9}]
    lone = {"sku_id": None, "look_alikes": ["TMP-MLK-TH-00"], "x": 1, "y": 1}
    status, err = _call(api, "PUT", f"/v1/model/audits/{AUDIT_14}", body={**body, "missed": [lone]})
    assert status == 400 and err["error"] == "INVALID_LABELS" and "missed point at (1, 1)" in err["message"]


@mock_aws
def test_saving_without_a_verdict_for_every_box_is_refused(monkeypatch: pytest.MonkeyPatch):
    api, ingest = _backend(monkeypatch)
    _one_pending_audit(ingest)
    status, err = _call(
        api,
        "PUT",
        f"/v1/model/audits/{AUDIT_14}",
        body={"verdicts": [{"box_id": 1, "verdict": "correct"}], "missed": [], "misses_checked": True},
    )
    assert status == 400 and err["error"] == "INVALID_LABELS" and "box 2 has no verdict" in err["message"]
    assert _call(api, "GET", f"/v1/model/audits/{AUDIT_14}")[1]["status"] == "pending"


@mock_aws
def test_skip_needs_a_known_reason(monkeypatch: pytest.MonkeyPatch):
    api, ingest = _backend(monkeypatch)
    _one_pending_audit(ingest)
    assert _call(api, "POST", f"/v1/model/audits/{AUDIT_14}/skip", body={"reason": "rain"})[0] == 400
    status, skipped = _call(api, "POST", f"/v1/model/audits/{AUDIT_14}/skip", body={"reason": "blocked"})
    assert status == 200 and skipped["status"] == "skipped" and skipped["skip_reason"] == "blocked"


@mock_aws
def test_a_frame_without_boxes_is_saved_with_misses_only(monkeypatch: pytest.MonkeyPatch):
    api, ingest = _backend(monkeypatch)
    _one_pending_audit(ingest, counts=())
    assert _call(api, "GET", f"/v1/model/audits/{AUDIT_14}")[1]["ai_boxes"] == []
    status, saved = _call(
        api,
        "PUT",
        f"/v1/model/audits/{AUDIT_14}",
        body={"verdicts": [], "missed": [{"sku_id": "hot160", "x": 1, "y": 1}], "misses_checked": True},
    )
    assert status == 200 and saved["status"] == "done"


@mock_aws
def test_saving_needs_the_missed_cans_check(monkeypatch: pytest.MonkeyPatch):
    api, ingest = _backend(monkeypatch)
    _one_pending_audit(ingest)  # two hot160 boxes
    labels = {"verdicts": [{"box_id": 1, "verdict": "correct"}, {"box_id": 2, "verdict": "out_of_scope"}], "missed": []}
    status, body = _call(api, "PUT", f"/v1/model/audits/{AUDIT_14}", body=labels)
    assert status == 400 and "misses_checked" in body["message"]
    status, body = _call(api, "PUT", f"/v1/model/audits/{AUDIT_14}", body={**labels, "misses_checked": True})
    assert status == 200 and (body["label_rule"], body["misses_checked"]) == ("B", True)


@mock_aws
def test_a_frame_without_the_display_is_skipped_as_display_away(monkeypatch: pytest.MonkeyPatch):
    api, ingest = _backend(monkeypatch)
    _one_pending_audit(ingest)
    status, body = _call(api, "POST", f"/v1/model/audits/{AUDIT_14}/skip", body={"reason": "display_away"})
    assert status == 200 and body["skip_reason"] == "display_away"


@mock_aws
def test_summary_counts_frames_labelled_before_rule_a(monkeypatch: pytest.MonkeyPatch):
    api, ingest = _backend(monkeypatch)
    _one_pending_audit(ingest)
    _table("test-audits").update_item(  # labelled on 24/11 before rule A existed: done, no label_rule
        Key={"store_id": "DEMO-S01", "audit_id": AUDIT_14},
        UpdateExpression="SET #s = :done, verdicts_json = :v",
        ExpressionAttributeNames={"#s": "status"},
        ExpressionAttributeValues={
            ":done": "done",
            ":v": '[{"box_id":1,"verdict":"correct"},{"box_id":2,"verdict":"correct"}]',
        },
    )
    assert _call(api, "GET", "/v1/model/summary", query={"days": "0"})[1]["old_rule_frames"] == 1
    # "Relabel them" lists it and opens it in the labeller, with its saved verdicts
    listed = _call(api, "GET", "/v1/model/audits", query={"days": "0", "status": "done", "old_rule": "1"})[1]
    assert [(i["audit_id"], i["label_rule"]) for i in listed["items"]] == [(AUDIT_14, None)]
    detail = _call(api, "GET", f"/v1/model/audits/{AUDIT_14}")[1]
    # blind flavours (spec 2026-11-28): answers given while the name showed are not filled in, they would tell it
    assert detail["verdicts"] == []
    picks = [{"box_id": i, "verdict": "wrong_sku", "true_sku_id": "hot160"} for i in (1, 2)]
    body = {"verdicts": picks, "missed": [], "misses_checked": True}
    status, saved = _call(api, "PUT", f"/v1/model/audits/{AUDIT_14}", body=body)
    assert status == 200 and saved["label_rule"] == "B"
    assert _call(api, "GET", "/v1/model/summary", query={"days": "0"})[1]["old_rule_frames"] == 0
    assert _call(api, "GET", "/v1/model/audits", query={"days": "0", "old_rule": "1"})[1]["items"] == []


@mock_aws
def test_the_audits_list_finds_the_frames_labelled_before_rule_a(monkeypatch: pytest.MonkeyPatch):
    api, _ = _backend(monkeypatch)

    def put(audit_id: str, status: str, **extra) -> None:
        hour = audit_id[-2:]
        _table("test-audits").put_item(
            Item={
                "store_id": "DEMO-S01",
                "audit_id": audit_id,
                "status": status,
                "camera_id": "CAM-S01-A",
                "capture_id": f"CAP-S01-20261123-{hour}1000",
                "capture_timestamp": f"2026-11-23T{hour}:10:00+07:00",
                "ai_boxes_json": "[]",
                **extra,
            }
        )

    put("AUD-CAM-S01-A-20261123-12", "done")  # labelled on 24/11, before rule A
    put("AUD-CAM-S01-A-20261123-10", "done", label_rule="A")  # rule A counted only Slide cans: relabel
    put("AUD-CAM-S01-A-20261123-13", "done", label_rule="B")
    put("AUD-CAM-S01-A-20261123-14", "pending")
    put("AUD-CAM-S01-A-20261123-15", "skipped", skip_reason="blurry")
    put("TRN-CAM-S01-A-20261123-11", "done")  # a training frame is never scored
    items = _call(api, "GET", "/v1/model/audits", query={"days": "0"})[1]["items"]
    rules = {i["audit_id"]: i["label_rule"] for i in items}
    assert rules.pop("AUD-CAM-S01-A-20261123-13") == "B" and len(rules) == 5
    assert set(rules.values()) == {None, "A"}
    for query in ({"old_rule": "1"}, {"old_rule": "1", "status": "done"}):
        old = _call(api, "GET", "/v1/model/audits", query={"days": "0", **query})[1]
        assert [i["audit_id"] for i in old["items"]] == ["AUD-CAM-S01-A-20261123-12", "AUD-CAM-S01-A-20261123-10"]
        assert old["counts"] == {"pending": 1, "done": 4, "skipped": 1}  # the counts stay those of the range


@mock_aws
def test_an_unknown_audit_is_not_found(monkeypatch: pytest.MonkeyPatch):
    api, _ = _backend(monkeypatch)
    assert _call(api, "GET", "/v1/model/audits/AUD-NOPE")[0] == 404


@mock_aws
def test_summary_without_labelled_frames_has_no_numbers(monkeypatch: pytest.MonkeyPatch):
    api, ingest = _backend(monkeypatch)
    _one_pending_audit(ingest)
    status, summary = _call(api, "GET", "/v1/model/summary", query={"days": "0"})
    assert status == 200 and summary["n_audits"] == 0
    assert all(
        k["value"] is None and k["n"] == 0 for name, k in summary["kpis"].items() if name != "avg_processing_time_ms"
    )  # speed comes from hourly health, not from labels


@mock_aws
def test_summary_after_labelling_one_frame(monkeypatch: pytest.MonkeyPatch):
    api, ingest = _backend(monkeypatch)
    _ingest(ingest, "CAM-S01-A", "130000", [("hot160", 1)])
    _ingest(ingest, "CAM-S01-A", "140700", [("hot160", 2)], model_version="v3", with_frame=True)
    ingest.lambda_handler({"action": "sample_audits", "hour": "20261121-14"})
    _call(
        api,
        "PUT",
        f"/v1/model/audits/{AUDIT_14}",
        body={
            "verdicts": [
                {"box_id": 1, "verdict": "correct"},
                {"box_id": 2, "verdict": "wrong_sku", "true_sku_id": "original145"},
            ],
            "missed": [],
            "misses_checked": True,
        },
    )
    status, summary = _call(api, "GET", "/v1/model/summary", query={"days": "0"})
    assert status == 200 and summary["n_audits"] == 1
    assert summary["kpis"]["overall_identification_accuracy"]["value"] == 0.5
    assert summary["model_versions"] == ["v3"]
    assert summary["kpis"]["avg_processing_time_ms"]["value"] == 20  # every capture of hour 14 took 20 ms


@mock_aws
def test_summary_for_a_version_without_frames(monkeypatch: pytest.MonkeyPatch):
    api, ingest = _backend(monkeypatch)
    _one_pending_audit(ingest)
    _call(
        api,
        "PUT",
        f"/v1/model/audits/{AUDIT_14}",
        body={
            "verdicts": [{"box_id": 1, "verdict": "correct"}, {"box_id": 2, "verdict": "correct"}],
            "missed": [],
            "misses_checked": True,
        },
    )
    status, summary = _call(api, "GET", "/v1/model/summary", query={"days": "0", "model_version": "v9"})
    assert status == 200 and summary["n_audits"] == 0
    assert summary["kpis"]["overall_identification_accuracy"]["value"] is None


@mock_aws
def test_health_lists_hours_in_order(monkeypatch: pytest.MonkeyPatch):
    api, ingest = _backend(monkeypatch)
    _ingest(ingest, "CAM-S01-A", "150000", [("hot160", 1)])
    _ingest(ingest, "CAM-S01-A", "140700", [("hot160", 2)])
    ingest.lambda_handler({"action": "backfill_model_health", "days": 1, "until": "20261121-16"})
    status, health = _call(api, "GET", "/v1/model/health", query={"days": "0"})
    assert status == 200
    assert [(h["camera_id"], h["hour"], h["captures"]) for h in health["items"]] == [
        ("CAM-S01-A", "20261121-14", 1),
        ("CAM-S01-A", "20261121-15", 1),
    ]


@mock_aws
def test_end_to_end_ingest_review_and_export_with_moto(monkeypatch: pytest.MonkeyPatch):
    region = "ap-southeast-1"
    monkeypatch.setenv("AWS_REGION", region)
    monkeypatch.setenv("AWS_DEFAULT_REGION", region)
    monkeypatch.setenv("CAPTURES_TABLE", "test-captures")
    monkeypatch.setenv("LATEST_STOCK_TABLE", "test-latest-stock")
    monkeypatch.setenv("REVIEW_QUEUE_TABLE", "test-review-queue")
    monkeypatch.setenv("SKU_MASTER_TABLE", "test-sku-master")
    monkeypatch.setenv("STORE_LIST_TABLE", "test-store-list")
    monkeypatch.setenv("CORRECTIONS_TABLE", "test-corrections")
    monkeypatch.setenv("USER_PREFS_TABLE", "test-user-prefs")
    monkeypatch.setenv("ANALYTICS_BUCKET", "test-analytics-bucket")
    monkeypatch.setenv("HUB_BUCKET", "test-analytics-bucket")

    _create_mock_infra(region)

    api = _load_module("moto_api_handler", ROOT / "backend" / "api" / "handler.py")
    ingest = _load_module("moto_ingest_handler", ROOT / "backend" / "ingest" / "handler.py")

    # 1. Seed store_list & sku_master as team_admin
    seed_resp = api.lambda_handler(_auth_event("POST", "/v1/admin/seed", groups="team_admin"))
    assert seed_resp["statusCode"] == 200
    seed_body = json.loads(seed_resp["body"])
    assert seed_body["seeded_stores"] >= 1
    assert seed_body["seeded_skus"] >= 12

    # 2. Ingest a real-shaped 16-col capture payload (including flagged & unrecognized rows)
    capture_record = {
        "capture_id": "CAP-S01-20261121-140700",
        "store_id": "DEMO-S01",
        "camera_id": "CAM-S01-A",
        "capture_timestamp": "2026-11-21T14:07:00+07:00",
        "capture_source": "CCTV",
        "image_filename": "CAM-S01-A_20261121_140700.jpg",
        "image_key": "frames/CAM-S01-A/2026-11-21/CAM-S01-A_20261121_140700.jpg",
        "processing_time_ms": 142,
        "units_found": 5,
        "flagged_rows": 2,
        "rows": [
            {
                "reading_id": "RD-S01-20261121-140700-001",
                "capture_id": "CAP-S01-20261121-140700",
                "store_id": "DEMO-S01",
                "camera_id": "CAM-S01-A",
                "capture_timestamp": "2026-11-21T14:07:00+07:00",
                "capture_source": "CCTV",
                "image_filename": "CAM-S01-A_20261121_140700.jpg",
                "sku_id": "TMP-MLK-TH-02",
                "sku_name": "TH true MILK Sữa Tươi Tiệt Trùng Ít Đường 180ml",
                "unit_count": 3,
                "confidence_score": 0.87,
                "detection_method": "Visual",
                "bounding_box": [[10, 20, 50, 80]],
                "is_flagged": False,
                "flag_reason": "",
                "processing_time_ms": 142,
            },
            {
                "reading_id": "RD-S01-20261121-140700-002",
                "capture_id": "CAP-S01-20261121-140700",
                "store_id": "DEMO-S01",
                "camera_id": "CAM-S01-A",
                "capture_timestamp": "2026-11-21T14:07:00+07:00",
                "capture_source": "CCTV",
                "image_filename": "CAM-S01-A_20261121_140700.jpg",
                "sku_id": "TMP-MLK-TH-01",
                "sku_name": "TH true MILK Sữa Tươi Tiệt Trùng Có Đường 180ml",
                "unit_count": 1,
                "confidence_score": 0.0,
                "detection_method": "Visual",
                "bounding_box": [[60, 20, 50, 80]],
                "is_flagged": True,
                "flag_reason": "Low Confidence",
                "processing_time_ms": 142,
            },
            {
                "reading_id": "RD-S01-20261121-140700-003",
                "capture_id": "CAP-S01-20261121-140700",
                "store_id": "DEMO-S01",
                "camera_id": "CAM-S01-A",
                "capture_timestamp": "2026-11-21T14:07:00+07:00",
                "capture_source": "CCTV",
                "image_filename": "CAM-S01-A_20261121_140700.jpg",
                "sku_id": None,
                "sku_name": None,
                "unit_count": 1,
                "confidence_score": 0.45,
                "detection_method": "Visual",
                "bounding_box": [[110, 20, 50, 80]],
                "is_flagged": True,
                "flag_reason": "Unrecognized Product",
                "processing_time_ms": 142,
            },
        ],
        "log": {
            "capture_id": "CAP-S01-20261121-140700",
            "store_id": "DEMO-S01",
            "camera_id": "CAM-S01-A",
            "capture_timestamp": "2026-11-21T14:07:00+07:00",
            "capture_source": "CCTV",
            "image_filename": "CAM-S01-A_20261121_140700.jpg",
            "units_found": 5,
            "rows_written": 3,
            "flagged_rows": 2,
            "processing_time_ms": 142,
        },
    }

    normalized = ingest._normalize_record(capture_record, source_bucket="test-analytics-bucket")
    res1 = ingest.ingest_capture(normalized, write_analytics=True)
    assert res1["status"] == "ingested"
    assert res1["skus_updated"] == 3  # 2 recognized SKUs + 1 UNRECOGNIZED retained

    # 3. Idempotent deduplication check
    res2 = ingest.ingest_capture(normalized, write_analytics=True)
    assert res2["status"] == "duplicate_skipped"

    # 4. Products API returns aliased official packaging name + URL-encoded Vietnamese lookup works
    prod_resp = api.lambda_handler(_auth_event("GET", "/v1/products", groups="datagent"))
    assert prod_resp["statusCode"] == 200
    prod_body = json.loads(prod_resp["body"])
    target_sku = "TH true MILK Sữa Tươi Tiệt Trùng Ít Đường 180ml"
    matched = [p for p in prod_body["items"] if p["sku_id"] == target_sku]
    assert len(matched) == 1
    assert matched[0]["unit_count"] == 3

    encoded_path = "/v1/products/" + urllib.parse.quote(target_sku, safe="")
    detail_resp = api.lambda_handler(_auth_event("GET", encoded_path, groups="datagent"))
    assert detail_resp["statusCode"] == 200
    detail_body = json.loads(detail_resp["body"])
    assert detail_body["sku_id"] == target_sku

    # 5. Review queue contains flagged items & field_team can submit a correction
    q_resp = api.lambda_handler(_auth_event("GET", "/v1/review-queue", groups="field_team"))
    assert q_resp["statusCode"] == 200
    q_items = json.loads(q_resp["body"])["items"]
    assert len(q_items) == 2

    corr_resp = api.lambda_handler(
        _auth_event(
            "POST",
            "/v1/corrections",
            groups="field_team",
            body={
                "store_id": "DEMO-S01",
                "queue_key": q_items[0]["queue_key"],
                "reading_id": q_items[0]["reading_id"],
                "original_sku_id": q_items[0]["sku_id"],
                "corrected_sku_id": target_sku,
                "original_count": 1,
                "corrected_count": 2,
                "correction_type": "SKU Fix",
                "notes": "Verified against packaging",
            },
        )
    )
    assert corr_resp["statusCode"] == 201

    # 6. Export CV Output CSV returns exact 16 Data Dictionary columns with UTF-8 BOM
    csv_resp = api.lambda_handler(_auth_event("GET", "/v1/exports/cv-output.csv", groups="datagent"))
    assert csv_resp["statusCode"] == 200
    assert csv_resp["body"].startswith("\ufeffreading_id,")
    header = csv_resp["body"].lstrip("\ufeff").splitlines()[0].split(",")
    assert header == common.CV_OUTPUT_COLUMNS
    assert len(header) == 16


# --- Dashboard shelf metrics (spec docs/superpowers/specs/2026-11-24-dashboard-shelf-metrics-design.md) ---

CHEESE = "Slide Cheese 145g"
HOT = "Slide Hot & Spicy 160g"


def _shelf_plan(open_time="06:00", close_time="22:00", expected=(CHEESE,), **extra) -> None:
    """Give DEMO-S01 opening hours and expected SKUs, as the Settings page will."""
    fields = {"open_time": open_time, "close_time": close_time, "expected_skus": list(expected), **extra}
    _table("test-store-list").update_item(
        Key={"store_id": "DEMO-S01"},
        UpdateExpression="SET " + ", ".join(f"#{k} = :{k}" for k in fields),
        ExpressionAttributeNames={f"#{k}": k for k in fields},
        ExpressionAttributeValues={f":{k}": v for k, v in fields.items()},
    )


def _cheese_then_empty(ingest) -> None:
    """5 cans at 14:00 and 14:05, none at 14:10 and 14:15 (21/11)."""
    for hhmmss, units in [("140010", 5), ("140510", 5), ("141010", 0), ("141510", 0)]:
        _ingest(ingest, "CAM-S01-A", hhmmss, [("cheese145", units)] if units else [])


def _tick(ingest, now="2026-11-21T14:22:00+07:00") -> dict:
    return ingest.lambda_handler({"action": "shelf_tick", "now": now})


def _shelf(key: str) -> dict | None:
    return _table("test-shelf").get_item(Key={"store_id": "DEMO-S01", "key": key}).get("Item")


def _event_keys() -> list[str]:
    return sorted(i["event_key"] for i in _table("test-shelf-events").scan()["Items"])


@mock_aws
def test_shelf_tick_finds_an_out_of_stock(monkeypatch: pytest.MonkeyPatch):
    _, ingest = _backend(monkeypatch)
    _shelf_plan()
    _cheese_then_empty(ingest)
    _tick(ingest)
    assert _event_keys() == [f"20261121-1410#{CHEESE}#OOS"]


@mock_aws
def test_shelf_tick_twice_counts_once(monkeypatch: pytest.MonkeyPatch):
    _, ingest = _backend(monkeypatch)
    _shelf_plan()
    _cheese_then_empty(ingest)
    _tick(ingest)
    _tick(ingest)
    assert _shelf("hour#20261121-14")["skus"][CHEESE]["checks"] == 4
    assert _event_keys() == [f"20261121-1410#{CHEESE}#OOS"]


@mock_aws
def test_a_bucket_closed_under_two_minutes_waits(monkeypatch: pytest.MonkeyPatch):
    _, ingest = _backend(monkeypatch)
    _shelf_plan()
    _cheese_then_empty(ingest)
    _tick(ingest, now="2026-11-21T14:21:30+07:00")
    assert _shelf("state")["last_bucket"] == "20261121-1410"


@mock_aws
def test_closed_hours_do_not_count(monkeypatch: pytest.MonkeyPatch):
    _, ingest = _backend(monkeypatch)
    _shelf_plan(close_time="14:10")
    _cheese_then_empty(ingest)
    _tick(ingest)
    assert _event_keys() == []
    assert _shelf("hour#20261121-14")["checks"] == 2


@mock_aws
def test_a_saved_plan_is_recomputed_on_the_next_tick(monkeypatch: pytest.MonkeyPatch):
    _, ingest = _backend(monkeypatch)
    _shelf_plan()
    _cheese_then_empty(ingest)
    _tick(ingest)
    _shelf_plan(
        expected=(CHEESE, HOT),
        shelf_plan_updated_at="2026-11-21T14:10:00+07:00",
        shelf_recompute_requested_at="2026-11-21T14:22:30+07:00",
    )
    _tick(ingest)
    store = _table("test-store-list").get_item(Key={"store_id": "DEMO-S01"})["Item"]
    assert "shelf_recompute_requested_at" not in store
    hot = _shelf("hour#20261121-14")["skus"][HOT]  # never counted: expected from the save of 14:10 on
    assert (hot["checks"], hot["available"]) == (2, 0)
    assert _shelf("hour#20261121-14")["skus"][CHEESE]["checks"] == 4  # counted at 14:00, before the save
    assert _event_keys() == [f"20261121-1410#{CHEESE}#OOS"]


@mock_aws
def test_a_sku_new_to_the_plan_is_not_out_of_stock_before_its_first_count(monkeypatch: pytest.MonkeyPatch):
    """26/11: TH joined the plan the day the model learnt to count it; the days before must not read as empty."""
    _, ingest = _backend(monkeypatch)
    for hhmmss, counts in [
        ("140010", [("cheese145", 5)]),
        ("140510", [("cheese145", 5)]),
        ("141010", [("cheese145", 5), ("hot160", 3)]),
        ("141510", [("cheese145", 5), ("hot160", 3)]),
    ]:
        _ingest(ingest, "CAM-S01-A", hhmmss, counts)
    _shelf_plan(
        expected=(CHEESE, HOT),
        shelf_plan_updated_at="2026-11-21T14:20:00+07:00",
        shelf_recompute_requested_at="2026-11-21T14:22:30+07:00",
    )
    _tick(ingest)
    hot = _shelf("hour#20261121-14")["skus"][HOT]
    assert (hot["checks"], hot["available"]) == (2, 2)
    assert _event_keys() == []  # no "restocked after out of stock" for the first sight of it
    assert _shelf("state")["since"] == {CHEESE: "20261121-1400", HOT: "20261121-1410"}


@mock_aws
def test_a_sku_keeps_its_join_time_when_the_plan_says_one(monkeypatch: pytest.MonkeyPatch):
    _, ingest = _backend(monkeypatch)
    _shelf_plan(expected=(CHEESE, HOT), expected_since={HOT: "2026-11-21T14:05:00+07:00"})
    _cheese_then_empty(ingest)
    _tick(ingest)
    hot = _shelf("hour#20261121-14")["skus"][HOT]
    assert (hot["checks"], hot["available"]) == (3, 0)


@mock_aws
def test_the_tick_after_a_tick_remembers_what_started(monkeypatch: pytest.MonkeyPatch):
    _, ingest = _backend(monkeypatch)
    _shelf_plan()
    _cheese_then_empty(ingest)
    _tick(ingest, now="2026-11-21T14:12:00+07:00")  # 14:00 and 14:05 counted cheese
    _tick(ingest)  # 14:10 and 14:15 are empty: still expected, so out of stock
    assert _shelf("hour#20261121-14")["skus"][CHEESE]["checks"] == 4
    assert _event_keys() == [f"20261121-1410#{CHEESE}#OOS"]


def _sure_at(x: int, counts: list[tuple[str, int]]) -> list[dict]:
    """Sure boxes (conf 0.9) of each (model label, units), side by side from x, as the worker sends detections."""
    boxes, k = [], 0
    for label, units in counts:
        for _ in range(units):
            boxes.append({"sku_id": label, "conf": 0.9, "box": [x + 60 * k, 20, 50, 80]})
            k += 1
    return boxes


OLD_PLACE, NEW_PLACE = 1000, 200


def _seen(ingest, hhmmss: str, x: int, counts: list[tuple[str, int]]) -> None:
    """One capture of CAM-S01-A with its boxes at x; the zone check passes at the old place only."""
    _ingest(
        ingest,
        "CAM-S01-A",
        hhmmss,
        counts,
        detections=_sure_at(x, counts),
        display_visible=x == OLD_PLACE,
    )


def _display_moves(ingest) -> None:
    """Cheese 5 and hot 3 at the old place at 14:00 and 14:05; cheese only at the new place at 14:10 and 14:15."""
    both = [("cheese145", 5), ("hot160", 3)]
    _seen(ingest, "140010", OLD_PLACE, both)
    _seen(ingest, "140510", OLD_PLACE, both)
    _seen(ingest, "141010", NEW_PLACE, [("cheese145", 5)])
    _seen(ingest, "141510", NEW_PLACE, [("cheese145", 5)])


def _view(sku: str) -> dict:
    """What the shelf state says of a product's place: in view or not, since when, and what was seen there last."""
    state = _shelf("state")["skus"][sku]
    return {k: state.get(k) for k in ("in_view", "not_in_view_since", "last_seen_units", "last_seen_at")}


@mock_aws
def test_a_moved_display_keeps_counting_what_is_in_view(monkeypatch: pytest.MonkeyPatch):
    _, ingest = _backend(monkeypatch)
    _shelf_plan(expected=(CHEESE, HOT))
    _display_moves(ingest)
    _tick(ingest)
    state = _shelf("state")
    assert {k: state["skus"][HOT][k] for k in ("in_view", "not_in_view_since", "last_seen_units", "last_seen_at")} == {
        "in_view": False,
        "not_in_view_since": "20261121-1410",
        "last_seen_units": 3,
        "last_seen_at": "20261121-1405",
    }
    assert state["skus"][CHEESE]["in_view"] is True and state["skus"][CHEESE]["L"] == 5
    assert _event_keys() == []
    check = _shelf("check#20261121-1410")
    assert check["arrangement_changed"] is True and check["not_in_view"] == [HOT]
    assert _shelf("hour#20261121-14")["skus"][HOT]["unseen_checks"] == 2
    assert state["arrangements"]["CAM-S01-A"]["since"] == "20261121-1410"


@mock_aws
def test_after_a_gap_the_same_place_keeps_an_out_of_stock(monkeypatch: pytest.MonkeyPatch):
    _, ingest = _backend(monkeypatch)
    _shelf_plan(expected=(CHEESE,))
    both = [("cheese145", 5), ("hot160", 3)]
    hot = [("hot160", 3)]
    _seen(ingest, "140010", OLD_PLACE, both)
    _seen(ingest, "140510", OLD_PLACE, both)
    _seen(ingest, "141010", OLD_PLACE, hot)
    _seen(ingest, "141510", OLD_PLACE, hot)
    _seen(ingest, "153010", OLD_PLACE + 10, hot)
    _seen(ingest, "153510", OLD_PLACE + 10, hot)
    _tick(ingest, now="2026-11-21T15:42:00+07:00")
    assert _event_keys() == [f"20261121-1410#{CHEESE}#OOS"]
    assert _shelf("state")["skus"][CHEESE]["status"] == "OOS"


@mock_aws
def test_moving_away_and_back_makes_no_depleted_or_restock(monkeypatch: pytest.MonkeyPatch):
    _, ingest = _backend(monkeypatch)
    _shelf_plan(expected=(CHEESE,))
    _seen(ingest, "140010", OLD_PLACE, [("cheese145", 6)])
    _seen(ingest, "140510", OLD_PLACE, [("cheese145", 6)])
    _seen(ingest, "141010", NEW_PLACE, [("cheese145", 2), ("hot160", 3)])
    _seen(ingest, "141510", NEW_PLACE, [("cheese145", 2), ("hot160", 3)])
    _seen(ingest, "142010", OLD_PLACE, [("cheese145", 6)])
    _seen(ingest, "142510", OLD_PLACE, [("cheese145", 6)])
    _tick(ingest, now="2026-11-21T14:32:00+07:00")
    assert _event_keys() == []


@mock_aws
def test_a_product_seen_again_after_a_move_comes_back_without_an_event(monkeypatch: pytest.MonkeyPatch):
    _, ingest = _backend(monkeypatch)
    _shelf_plan(expected=(CHEESE, HOT))
    _display_moves(ingest)
    both = [("cheese145", 5), ("hot160", 4)]
    _seen(ingest, "142010", NEW_PLACE, both)
    _seen(ingest, "142510", NEW_PLACE, both)
    _tick(ingest, now="2026-11-21T14:32:00+07:00")
    hot = _shelf("state")["skus"][HOT]
    assert hot["in_view"] is True and hot["L"] == 4 and not hot.get("not_in_view_since")
    assert _event_keys() == []


@mock_aws
def test_a_product_out_of_stock_when_the_display_moves_keeps_zero_as_last_seen(monkeypatch: pytest.MonkeyPatch):
    _, ingest = _backend(monkeypatch)
    _shelf_plan(expected=(CHEESE, HOT))
    both = [("cheese145", 5), ("hot160", 3)]
    cheese = [("cheese145", 5)]
    _seen(ingest, "140010", OLD_PLACE, both)
    _seen(ingest, "140510", OLD_PLACE, both)
    _seen(ingest, "141010", OLD_PLACE, cheese)
    _seen(ingest, "141510", OLD_PLACE, cheese)
    _seen(ingest, "142010", NEW_PLACE, cheese)
    _seen(ingest, "142510", NEW_PLACE, cheese)
    _tick(ingest, now="2026-11-21T14:32:00+07:00")
    hot = _shelf("state")["skus"][HOT]
    assert (hot["in_view"], hot["last_seen_units"], hot.get("status")) == (False, 0, None)
    assert _event_keys() == [f"20261121-1410#{HOT}#OOS"]


@mock_aws
def test_checks_outside_opening_hours_do_not_set_the_arrangement(monkeypatch: pytest.MonkeyPatch):
    _, ingest = _backend(monkeypatch)
    _shelf_plan(open_time="14:10", close_time="22:00", expected=(CHEESE,))
    cheese = [("cheese145", 5)]
    _seen(ingest, "140010", NEW_PLACE, cheese)
    _seen(ingest, "140510", NEW_PLACE, cheese)
    _seen(ingest, "141010", OLD_PLACE, cheese)
    _seen(ingest, "141510", OLD_PLACE, cheese)
    _tick(ingest)
    assert all(
        not (_shelf(f"check#20261121-{b}") or {}).get("arrangement_changed") for b in ("1400", "1405", "1410", "1415")
    )
    assert _shelf("state")["arrangements"]["CAM-S01-A"]["since"] == "20261121-1410"


@mock_aws
def test_a_move_across_a_break_is_found_at_the_first_measured_check_after_it(monkeypatch: pytest.MonkeyPatch):
    # The shelf goes unmeasured for more than GAP_MINUTES (the hub off, then a sheet over it) and the display is
    # moved meanwhile: the first measured check after the break is compared with the last one before it
    _, ingest = _backend(monkeypatch)
    _shelf_plan(expected=(CHEESE, HOT))
    both = [("cheese145", 5), ("hot160", 3)]
    _seen(ingest, "140010", OLD_PLACE, both)
    _seen(ingest, "140510", OLD_PLACE, both)
    _ingest(ingest, "CAM-S01-A", "143010", [], display_visible=False)  # nothing in view: not measured
    _ingest(ingest, "CAM-S01-A", "143510", [], display_visible=False)
    _seen(ingest, "150010", NEW_PLACE, [("cheese145", 5)])
    _seen(ingest, "150510", NEW_PLACE, [("cheese145", 5)])
    _tick(ingest, now="2026-11-21T15:12:00+07:00")
    for bucket in ("1405", "1430", "1435"):
        assert not _shelf(f"check#20261121-{bucket}").get("arrangement_changed")
    assert _shelf("check#20261121-1430")["measurable"] is False
    check = _shelf("check#20261121-1500")
    assert check["arrangement_changed"] is True and check["not_in_view"] == [HOT]
    assert _view(HOT) == {
        "in_view": False,
        "not_in_view_since": "20261121-1500",
        "last_seen_units": 3,
        "last_seen_at": "20261121-1405",
    }
    state = _shelf("state")
    assert state["skus"][CHEESE]["in_view"] is True and state["skus"][CHEESE]["L"] == 5
    assert state["arrangements"]["CAM-S01-A"]["since"] == "20261121-1500"
    assert _event_keys() == []


@mock_aws
def test_a_recompute_finds_the_same_moves_as_the_tick(monkeypatch: pytest.MonkeyPatch):
    _, ingest = _backend(monkeypatch)
    _shelf_plan(expected=(CHEESE, HOT))
    _display_moves(ingest)
    _tick(ingest)
    view_keys = ("in_view", "not_in_view_since", "last_seen_units", "last_seen_at")
    before = {k: _shelf("state")["skus"][HOT][k] for k in view_keys}
    events = _event_keys()
    _shelf_plan(expected=(CHEESE, HOT), shelf_recompute_requested_at="2026-11-21T14:22:30+07:00")
    _tick(ingest)
    store = _table("test-store-list").get_item(Key={"store_id": "DEMO-S01"})["Item"]
    assert "shelf_recompute_requested_at" not in store
    assert {k: _shelf("state")["skus"][HOT][k] for k in view_keys} == before
    assert _event_keys() == events == []
    assert _shelf("check#20261121-1410")["arrangement_changed"] is True
    assert _shelf("state")["arrangements"]["CAM-S01-A"]["since"] == "20261121-1410"


@mock_aws
def test_a_recompute_finds_a_move_in_checks_older_than_the_captures_kept(monkeypatch: pytest.MonkeyPatch):
    # spec 7.9: checks whose captures are gone are replayed from their stored check# items, which keep where the
    # cans stood (positions) and which products each camera saw surely (confident_by_camera)
    _, ingest = _backend(monkeypatch)
    _shelf_plan(expected=(CHEESE, HOT))
    _display_moves(ingest)
    _tick(ingest)
    fields = ("positions", "confident_by_camera", "captures_zone")
    stored = {k: _shelf("check#20261121-1410")[k] for k in fields}
    captures = _table("test-captures")
    for item in captures.scan()["Items"]:  # nine days on, the captures of 21/11 have expired
        captures.delete_item(Key={"camera_id": item["camera_id"], "capture_id": item["capture_id"]})
    _shelf_plan(expected=(CHEESE, HOT), shelf_recompute_requested_at="2026-11-30T14:20:00+07:00")
    _tick(ingest, now="2026-11-30T14:22:00+07:00")
    store = _table("test-store-list").get_item(Key={"store_id": "DEMO-S01"})["Item"]
    assert "shelf_recompute_requested_at" not in store
    replayed = _shelf("check#20261121-1410")
    assert replayed["arrangement_changed"] is True and replayed["not_in_view"] == [HOT]
    assert {k: replayed[k] for k in fields} == stored
    assert _view(HOT) == {
        "in_view": False,
        "not_in_view_since": "20261121-1410",
        "last_seen_units": 3,
        "last_seen_at": "20261121-1405",
    }
    cheese = _shelf("state")["skus"][CHEESE]
    assert cheese["in_view"] is True and cheese["L"] == 5  # seen surely at the new place: counted on
    assert _event_keys() == []


PLAN_PATH = "/v1/stores/DEMO-S01/shelf-plan"


def _at(api, monkeypatch: pytest.MonkeyPatch, iso: str) -> None:
    from datetime import datetime

    monkeypatch.setattr(api, "_now", lambda: datetime.fromisoformat(iso))


@mock_aws
def test_shelf_plan_starts_as_the_suggestion(monkeypatch: pytest.MonkeyPatch):
    api, _ = _backend(monkeypatch)
    _at(api, monkeypatch, "2026-11-21T15:00:00+07:00")
    _table("test-shelf").put_item(Item={"store_id": "DEMO-S01", "key": "day#20261121", "confident_skus": [CHEESE]})
    status, body = _call(api, "GET", PLAN_PATH)
    assert status == 200 and body["source"] == "suggested"
    assert body["expected_skus"] == [CHEESE] == [s["sku_id"] for s in body["suggested"]]
    assert body["suggested"][0]["last_seen"] == "2026-11-21"


OREO = "Oreo Original 137g"
OREO_ROW = {
    "sku_id": OREO,
    "sku_name_vi": OREO,
    "model_alias": "oreo137",
    "brand": "Oreo",
    "manufacturer": "Mondelez",
    "category": "Biscuits",
    "subcategory": "Sandwich Cookies",
}


@mock_aws
def test_a_product_imported_into_the_sku_master_is_counted_under_its_row(monkeypatch: pytest.MonkeyPatch):
    """A model label only the SKU Master names, not the built-in alias table: its units land on that row, so the
    website lists one product with its count, not a second row named after the label."""
    api, ingest = _backend(monkeypatch)
    assert _call(api, "POST", "/v1/imports/sku-master", groups="team_admin", body={"items": [OREO_ROW]})[0] == 200
    _ingest(ingest, "CAM-S01-A", "140700", [("oreo137", 3)])
    stock = {i["sku_id"]: int(i["unit_count"]) for i in _table("test-latest-stock").scan()["Items"]}
    assert stock == {OREO: 3}
    _, body = _call(api, "GET", "/v1/products")
    assert {p["sku_id"]: p["unit_count"] for p in body["items"] if p["unit_count"]} == {OREO: 3}


@mock_aws
def test_a_product_imported_into_the_sku_master_is_suggested_once_seen_clearly(monkeypatch: pytest.MonkeyPatch):
    """The shelf tick names boxes by the same table as ingest: clear boxes of a label only the SKU Master names make
    its product a suggestion for the shelf plan."""
    api, ingest = _backend(monkeypatch)
    _at(api, monkeypatch, "2026-11-21T15:00:00+07:00")
    assert _call(api, "POST", "/v1/imports/sku-master", groups="team_admin", body={"items": [OREO_ROW]})[0] == 200
    _shelf_plan(expected=())
    for hhmmss in ("140010", "140510"):
        _ingest(ingest, "CAM-S01-A", hhmmss, [("oreo137", 1)], display_visible=True)
    _tick(ingest)
    _, plan = _call(api, "GET", PLAN_PATH)
    assert [s["sku_id"] for s in plan["suggested"]] == [OREO]


@mock_aws
def test_only_team_admin_saves_a_shelf_plan(monkeypatch: pytest.MonkeyPatch):
    api, _ = _backend(monkeypatch)
    plan = {"open_time": "06:00", "close_time": "22:00", "expected_skus": [CHEESE]}
    assert _call(api, "PUT", PLAN_PATH, groups="datagent", body=plan)[0] == 403
    status, body = _call(api, "PUT", PLAN_PATH, groups="team_admin", body=plan)
    assert status == 200 and body["source"] == "saved" and body["expected_skus"] == [CHEESE]
    assert (body["open_time"], body["close_time"]) == ("06:00", "22:00")


@mock_aws
def test_shelf_plan_rejects_bad_hours_and_unknown_skus(monkeypatch: pytest.MonkeyPatch):
    api, _ = _backend(monkeypatch)
    for open_time, close_time in [("22:00", "06:00"), ("6:00", "22:00")]:
        body = {"open_time": open_time, "close_time": close_time, "expected_skus": [CHEESE]}
        status, out = _call(api, "PUT", PLAN_PATH, groups="team_admin", body=body)
        assert (status, out["error"]) == (400, "INVALID_HOURS")
    body = {"open_time": "06:00", "close_time": "22:00", "expected_skus": [CHEESE, "No Such Milk"]}
    status, out = _call(api, "PUT", PLAN_PATH, groups="team_admin", body=body)
    assert (status, out["error"], out["skus"]) == (400, "UNKNOWN_SKU", ["No Such Milk"])
    store = _table("test-store-list").get_item(Key={"store_id": "DEMO-S01"})["Item"]
    assert "open_time" not in store and "expected_skus" not in store


@mock_aws
def test_saving_a_plan_asks_for_a_recompute(monkeypatch: pytest.MonkeyPatch):
    api, _ = _backend(monkeypatch)
    _at(api, monkeypatch, "2026-11-21T15:00:00+07:00")
    body = {"open_time": "06:00", "close_time": "22:00", "expected_skus": [CHEESE]}
    assert _call(api, "PUT", PLAN_PATH, groups="team_admin", body=body)[0] == 200
    store = _table("test-store-list").get_item(Key={"store_id": "DEMO-S01"})["Item"]
    assert store["shelf_recompute_requested_at"] == "2026-11-21T15:00:00+07:00"
    assert store["shelf_plan_updated_by"] == "tester@datagent.io"


@mock_aws
def test_saving_a_plan_keeps_when_each_sku_joined(monkeypatch: pytest.MonkeyPatch):
    api, _ = _backend(monkeypatch)
    hours = {"open_time": "06:00", "close_time": "22:00"}

    def save(iso: str, skus: list[str]) -> dict:
        _at(api, monkeypatch, iso)
        assert _call(api, "PUT", PLAN_PATH, groups="team_admin", body={**hours, "expected_skus": skus})[0] == 200
        return _table("test-store-list").get_item(Key={"store_id": "DEMO-S01"})["Item"]

    assert save("2026-11-21T15:00:00+07:00", [CHEESE])["expected_since"] == {CHEESE: "2026-11-21T15:00:00+07:00"}
    both = save("2026-11-22T09:00:00+07:00", [CHEESE, HOT])["expected_since"]
    assert both == {CHEESE: "2026-11-21T15:00:00+07:00", HOT: "2026-11-22T09:00:00+07:00"}
    assert save("2026-11-23T09:00:00+07:00", [HOT])["expected_since"] == {HOT: "2026-11-22T09:00:00+07:00"}
    assert "expected_since" not in save("2026-11-24T09:00:00+07:00", [])


@mock_aws
def test_a_plan_saved_before_join_times_gives_its_skus_the_last_save(monkeypatch: pytest.MonkeyPatch):
    api, _ = _backend(monkeypatch)
    _shelf_plan(expected=(CHEESE,), shelf_plan_updated_at="2026-11-20T08:00:00+07:00")
    _at(api, monkeypatch, "2026-11-22T09:00:00+07:00")
    body = {"open_time": "06:00", "close_time": "22:00", "expected_skus": [CHEESE, HOT]}
    assert _call(api, "PUT", PLAN_PATH, groups="team_admin", body=body)[0] == 200
    store = _table("test-store-list").get_item(Key={"store_id": "DEMO-S01"})["Item"]
    assert store["expected_since"] == {CHEESE: "2026-11-20T08:00:00+07:00", HOT: "2026-11-22T09:00:00+07:00"}


@mock_aws
def test_shelf_plan_of_an_unknown_store_is_not_found(monkeypatch: pytest.MonkeyPatch):
    api, _ = _backend(monkeypatch)
    status, body = _call(api, "GET", "/v1/stores/NOPE/shelf-plan")
    assert (status, body["error"]) == (404, "STORE_NOT_FOUND")


NOW = "2026-11-28T12:00:00+07:00"


def _put_shelf(key: str, **fields) -> None:
    _table("test-shelf").put_item(Item={"store_id": "DEMO-S01", "key": key, **fields})


def _rollup_item(checks: int, available: int, restock_units: int, units_sum: int = 0, max_total: int = 0) -> dict:
    """An hour# or day# rollup in which only Slide Cheese was expected."""
    sku = {
        "checks": checks,
        "available": available,
        "units_sum": units_sum,
        "oos_started": 0,
        "restock_units": restock_units,
        "restock_events": 1 if restock_units else 0,
    }
    return {"checks": checks, "max_total": max_total, "confident_skus": [CHEESE], "skus": {CHEESE: sku}}


def _kpi(api, **query) -> dict:
    status, body = _call(api, "GET", "/v1/kpi", groups="datagent", query=query)
    assert status == 200
    return body


@mock_aws
def test_kpi_osa_and_restock_rate_against_the_previous_period(monkeypatch: pytest.MonkeyPatch):
    api, _ = _backend(monkeypatch)
    _at(api, monkeypatch, NOW)
    _shelf_plan()
    _put_shelf("day#20261127", **_rollup_item(100, 64, 201))  # inside the last 14 days (15/11-28/11)
    _put_shelf("day#20261110", **_rollup_item(100, 60, 150))  # inside the 14 days before (01/11-14/11)
    kpi = _kpi(api, days="14")
    assert (kpi["osa"]["value"], kpi["osa"]["previous"], kpi["osa"]["blocked_reason"]) == (0.64, 0.6, None)
    r = kpi["restock_rate"]
    # each period has one day with checks, so its units are that day's rate
    assert (r["units_per_day"], r["previous_units_per_day"], r["change_pct"], r["blocked_reason"]) == (
        201.0,
        150.0,
        34.0,
        None,
    )


@mock_aws
def test_restock_rate_is_per_day_that_has_checks(monkeypatch: pytest.MonkeyPatch):
    """26/11: 47 units over the 5 days the camera ran read 3.4 a day on 14 days and 0.5 a day on 90."""
    api, _ = _backend(monkeypatch)
    _at(api, monkeypatch, NOW)
    _shelf_plan()
    _put_shelf("day#20261127", **_rollup_item(100, 64, 20))
    _put_shelf("day#20261126", **_rollup_item(100, 64, 10))
    _put_shelf("day#20261125", **_rollup_item(0, 0, 0))  # a day without a counted check is not a day of data
    for days in ("14", "90"):
        r = _kpi(api, days=days)["restock_rate"]
        assert (r["units_per_day"], r["measured_days"]) == (15.0, 2)


@mock_aws
def test_kpi_on_shelf_units_follow_the_category_and_store_filters(monkeypatch: pytest.MonkeyPatch):
    api, ingest = _backend(monkeypatch)
    _at(api, monkeypatch, "2026-11-21T14:22:00+07:00")
    _ingest(ingest, "CAM-S01-A", "140010", [("cheese145", 3), ("TMP-MLK-TH-00", 2)])
    assert _kpi(api)["total_on_shelf_units"] == 5
    assert _kpi(api, category="Milk")["total_on_shelf_units"] == 2
    assert _kpi(api, category="Snacks")["total_on_shelf_units"] == 3
    assert _kpi(api, store_id="DEMO-S01", category="Snacks")["total_on_shelf_units"] == 3


def _hot_not_in_view(api, ingest, monkeypatch: pytest.MonkeyPatch) -> None:
    """Plan Cheese + Hot; the display moves at 14:10 and Hot's place leaves the frame (its row still holds 3)."""
    _at(api, monkeypatch, "2026-11-21T14:22:00+07:00")
    _shelf_plan(expected=(CHEESE, HOT))
    _seen(ingest, "140010", OLD_PLACE, [("cheese145", 5), ("hot160", 3)])
    _seen(ingest, "140510", OLD_PLACE, [("cheese145", 5), ("hot160", 3)])
    _tick(ingest, now="2026-11-21T14:12:00+07:00")
    _seen(ingest, "141010", NEW_PLACE, [("cheese145", 5)])
    _seen(ingest, "141510", NEW_PLACE, [("cheese145", 5)])
    _tick(ingest)


def _products(api) -> dict[str, dict]:
    return {p["sku_id"]: p for p in _call(api, "GET", "/v1/products", groups="datagent")[1]["items"]}


@mock_aws
def test_products_say_not_in_view_with_since_and_last_seen(monkeypatch: pytest.MonkeyPatch):
    api, ingest = _backend(monkeypatch)
    _hot_not_in_view(api, ingest, monkeypatch)
    items = _products(api)
    assert items[HOT]["stock_status"] == "NOT_IN_VIEW"
    assert items[HOT]["not_in_view"] == {
        "since": "2026-11-21T14:10:00+07:00",
        "last_units": 3,
        "last_at": "2026-11-21T14:05:00+07:00",
    }
    assert items[CHEESE]["stock_status"] == "IN_STOCK" and "not_in_view" not in items[CHEESE]


@mock_aws
def test_products_not_in_view_read_failure_leaves_the_list_answering(monkeypatch: pytest.MonkeyPatch):
    api, ingest = _backend(monkeypatch)
    _hot_not_in_view(api, ingest, monkeypatch)

    class Broken:
        def Table(self, _name):  # noqa: N802 - boto3's name
            return self

        def get_item(self, **_kw):
            raise ClientError({"Error": {"Code": "ProvisionedThroughputExceededException", "Message": "x"}}, "GetItem")

    assert api._shelf_states(Broken(), [{"store_id": "DEMO-S01"}]) == {}
    assert api._not_in_view_by_store(Broken(), [{"store_id": "DEMO-S01"}]) == {}


@mock_aws
def test_a_product_in_view_at_one_store_is_not_marked_not_in_view(monkeypatch: pytest.MonkeyPatch):
    api, _ = _backend(monkeypatch)

    def gone(since, units):
        return {"in_view": False, "not_in_view_since": since, "last_seen_units": units, "last_seen_at": "20261121-1355"}

    states = {
        "A": {"skus": {"X": gone("20261121-1400", 1), "Y": gone("20261121-1400", 2), "Z": gone("20261121-1410", 4)}},
        "B": {"skus": {"X": {"in_view": True}, "Y": gone("20261121-1420", 7)}},
    }
    by_store = {
        s: {k: api.shelf.view_of(v) for k, v in st["skus"].items() if api.shelf.view_of(v)} for s, st in states.items()
    }
    merged = api._merge_not_in_view(by_store, states)
    assert set(merged) == {"Y", "Z"}  # X is in view at B
    assert merged["Y"]["last_units"] == 7  # the store with the newest "since"


@mock_aws
def test_kpi_on_shelf_units_leave_out_products_not_in_view(monkeypatch: pytest.MonkeyPatch):
    api, ingest = _backend(monkeypatch)
    _hot_not_in_view(api, ingest, monkeypatch)
    assert _products(api)[HOT]["unit_count"] == 3  # the row still holds the last count
    assert _kpi(api)["total_on_shelf_units"] == 5
    assert _kpi(api, store_id="DEMO-S01")["total_on_shelf_units"] == 5
    assert _kpi(api, category="Snacks")["total_on_shelf_units"] == 5


@mock_aws
def test_oos_now_does_not_count_a_product_not_in_view(monkeypatch: pytest.MonkeyPatch):
    api, ingest = _backend(monkeypatch)
    _at(api, monkeypatch, "2026-11-21T14:32:00+07:00")
    _shelf_plan(expected=(CHEESE, HOT))
    both = [("cheese145", 5), ("hot160", 3)]
    cheese = [("cheese145", 5)]
    _seen(ingest, "140010", OLD_PLACE, both)
    _seen(ingest, "140510", OLD_PLACE, both)
    _seen(ingest, "141010", OLD_PLACE, cheese)
    _seen(ingest, "141510", OLD_PLACE, cheese)
    _seen(ingest, "142010", NEW_PLACE, cheese)
    _seen(ingest, "142510", NEW_PLACE, cheese)
    _tick(ingest, now="2026-11-21T14:32:00+07:00")
    assert _kpi(api)["oos_now"]["count"] == 0
    assert _products(api)[HOT]["stock_status"] == "NOT_IN_VIEW"


def _stored_check(bucket: str, counts: dict[str, int], x: int) -> None:
    """A measured check# item as the tick stores it: CAM-S01-A's cans stood at x, each product counted seen surely."""
    sure = sorted(counts)
    _put_shelf(
        f"check#{bucket}",
        bucket=bucket,
        counts=counts,
        captures=1,
        captures_visible=1,
        cameras=["CAM-S01-A"],
        confident_skus=sure,
        confident_by_camera={"CAM-S01-A": sure},
        positions={"CAM-S01-A": [x, 60]},
        captures_zone=int(x == OLD_PLACE),
        measurable=True,
    )


@mock_aws
def test_a_recompute_long_after_a_move_keeps_a_product_not_in_view(monkeypatch: pytest.MonkeyPatch):
    # A plan saved more than RECOMPUTE_DAYS after a move, Hot's tray still out of frame: the move is older than every
    # check replayed, so Hot stays not in view as stored (as `since` is kept). Started again in view, its empty place
    # would read Out of stock (spec 3).
    api, ingest = _backend(monkeypatch)
    _hot_not_in_view(api, ingest, monkeypatch)  # the display moves on 21/11 at 14:10
    for minute in ("1400", "1405", "1410"):
        _stored_check(f"20261207-{minute}", {CHEESE: 5}, NEW_PLACE)  # 16 days on, Cheese is still all there is
    _shelf_plan(expected=(CHEESE, HOT), shelf_recompute_requested_at="2026-12-07T14:20:00+07:00")
    _tick(ingest, now="2026-12-07T14:22:00+07:00")  # replays 22/11 to 07/12
    assert _view(HOT) == {
        "in_view": False,
        "not_in_view_since": "20261121-1410",
        "last_seen_units": 3,
        "last_seen_at": "20261121-1405",
    }
    assert "status" not in _shelf("state")["skus"][HOT]
    assert _shelf("check#20261207-1410")["not_in_view"] == [HOT]
    assert _event_keys() == []
    _at(api, monkeypatch, "2026-12-07T14:22:00+07:00")
    assert _products(api)[HOT]["stock_status"] == "NOT_IN_VIEW"
    assert _kpi(api)["oos_now"]["count"] == 0
    _shelf_plan(expected=(CHEESE,), shelf_recompute_requested_at="2026-12-07T14:21:00+07:00")
    _tick(ingest, now="2026-12-07T14:23:00+07:00")
    assert HOT not in _shelf("state")["skus"]  # taken off the plan: nothing of it is carried


@mock_aws
def test_a_product_kept_not_in_view_by_a_recompute_comes_back_when_seen_surely(monkeypatch: pytest.MonkeyPatch):
    # what a recompute carries is the usual not-in-view state: a sure sighting in a measured check brings Hot back,
    # fresh and with no event
    api, ingest = _backend(monkeypatch)
    _hot_not_in_view(api, ingest, monkeypatch)
    _stored_check("20261207-1400", {CHEESE: 5}, NEW_PLACE)
    _stored_check("20261207-1405", {CHEESE: 5, HOT: 4}, NEW_PLACE)
    _stored_check("20261207-1410", {CHEESE: 5, HOT: 4}, NEW_PLACE)
    _shelf_plan(expected=(CHEESE, HOT), shelf_recompute_requested_at="2026-12-07T14:20:00+07:00")
    _tick(ingest, now="2026-12-07T14:22:00+07:00")
    assert _shelf("check#20261207-1400")["not_in_view"] == [HOT]
    assert _shelf("check#20261207-1405")["not_in_view"] == []
    hot = _shelf("state")["skus"][HOT]
    assert hot["in_view"] is True and hot["L"] == 4 and "not_in_view_since" not in hot
    assert _event_keys() == []


@mock_aws
def test_kpi_says_whether_the_cameras_see_the_display(monkeypatch: pytest.MonkeyPatch):
    api, ingest = _backend(monkeypatch)
    _at(api, monkeypatch, "2026-11-21T14:22:00+07:00")
    _ingest(ingest, "CAM-S01-A", "140010", [("cheese145", 3)], display_visible=True)
    _ingest(ingest, "CAM-S01-A", "140510", [], display_visible=False)
    (display,) = _kpi(api)["displays"]
    assert (display["camera_id"], display["visible"]) == ("CAM-S01-A", False)
    assert display["last_visible_at"] == "2026-11-21T14:00:10+07:00"


@mock_aws
def test_a_correction_with_the_items_key_checks_it_off_and_keeps_the_mismatch_type(monkeypatch: pytest.MonkeyPatch):
    """The website's Correct button (26/11): one save answers the flagged reading and its queue item."""
    api, ingest = _backend(monkeypatch)
    _ingest(ingest, "CAM-S01-A", "140010", [("hot160", 1)], flagged=("hot160",))
    (item,) = _table("test-review-queue").scan()["Items"]
    assert item["status"] == "Chờ duyệt"
    body = {
        "store_id": "DEMO-S01",
        "queue_key": item["queue_key"],
        "reading_id": item["reading_id"],
        "capture_id": item["capture_id"],
        "sku_id": HOT,
        "corrected_sku_id": CHEESE,
        "discrepancy_category": "Not on the shelf (false reading)",
        "action": "correct",
    }
    status, out = _call(api, "POST", "/v1/corrections", groups="team_admin", body=body)
    assert (status, out["status"]) == (201, "Đã sửa")
    (item,) = _table("test-review-queue").scan()["Items"]
    assert (item["status"], item["reviewed_by"], item["correction_id"]) == (
        "Đã sửa",
        "tester@datagent.io",
        out["correction_id"],
    )
    (saved,) = _table("test-corrections").scan()["Items"]
    assert (saved["reading_id"], saved["corrected_sku_id"]) == (body["reading_id"], CHEESE)
    assert saved["discrepancy_category"] == "Not on the shelf (false reading)"


@mock_aws
def test_a_correction_without_a_key_leaves_the_queue_item_waiting(monkeypatch: pytest.MonkeyPatch):
    """Why the card's Save Correction did not clear the queue before 26/11: it sent no key."""
    api, ingest = _backend(monkeypatch)
    _ingest(ingest, "CAM-S01-A", "140010", [("hot160", 1)], flagged=("hot160",))
    body = {"store_id": "DEMO-S01", "sku_id": HOT, "corrected_sku_id": CHEESE, "action": "correct"}
    assert _call(api, "POST", "/v1/corrections", groups="team_admin", body=body)[0] == 201
    (item,) = _table("test-review-queue").scan()["Items"]
    assert item["status"] == "Chờ duyệt"


@mock_aws
def test_a_correction_asks_for_the_frame_of_its_reading(monkeypatch: pytest.MonkeyPatch):
    api, ingest = _backend(monkeypatch)
    _ingest(ingest, "CAM-S01-A", "140010", [("hot160", 1)], with_frame=True)
    body = {
        "store_id": "DEMO-S01",
        "capture_id": "CAP-S01-20261121-140010",
        "sku_id": HOT,
        "corrected_sku_id": CHEESE,
        "action": "correct",
    }
    status, out = _call(api, "POST", "/v1/corrections", groups="field_team", body=body)
    assert (status, out["label_request"]) == (201, "pending")
    (saved,) = _table("test-corrections").scan()["Items"]
    assert saved["label_request"] == "pending"


@mock_aws
def test_a_correction_without_a_capture_asks_for_no_frame(monkeypatch: pytest.MonkeyPatch):
    api, _ = _backend(monkeypatch)
    body = {"store_id": "DEMO-S01", "sku_id": HOT, "corrected_sku_id": CHEESE, "action": "correct"}
    status, out = _call(api, "POST", "/v1/corrections", groups="field_team", body=body)
    (saved,) = _table("test-corrections").scan()["Items"]
    assert (status, out["label_request"]) == (201, None) and "label_request" not in saved


@mock_aws
def test_a_correction_that_changes_nothing_is_refused(monkeypatch: pytest.MonkeyPatch):
    api, _ = _backend(monkeypatch)
    for body in (
        {
            "store_id": "DEMO-S01",
            "sku_id": HOT,
            "corrected_sku_id": HOT,
            "discrepancy_category": "None",
            "action": "correct",
        },
        {"store_id": "DEMO-S01", "sku_id": HOT, "corrected_sku_id": "", "action": "correct"},
    ):
        status, out = _call(api, "POST", "/v1/corrections", groups="field_team", body=body)
        assert (status, out["error"]) == (400, "NOTHING_CHANGED")
    assert _table("test-corrections").scan()["Items"] == []


TH_OLD = "TH true MILK Sữa Tươi Tiệt Trùng Có Đường 180ml"
TH_MERGED = "TH true MILK Sữa Tươi Tiệt Trùng 180ml (Có đường + Ít đường)"


@mock_aws
def test_products_leave_out_a_sku_counted_under_another_row(monkeypatch: pytest.MonkeyPatch):
    """The two TH 180ml are counted in one merged row since 26/11; their own rows can never show a unit again."""
    api, _ = _backend(monkeypatch)
    ids = {p["sku_id"] for p in _call(api, "GET", "/v1/products", groups="datagent")[1]["items"]}
    assert TH_MERGED in ids and TH_OLD not in ids


@mock_aws
def test_a_merged_sku_still_shows_while_it_has_units(monkeypatch: pytest.MonkeyPatch):
    api, ingest = _backend(monkeypatch)
    _ingest(ingest, "CAM-S01-A", "140010", [("TMP-MLK-TH-01", 2)])  # an older worker still naming it
    ids = {p["sku_id"] for p in _call(api, "GET", "/v1/products", groups="datagent")[1]["items"]}
    assert TH_OLD in ids


@mock_aws
def test_a_store_without_hours_is_blocked_not_zero(monkeypatch: pytest.MonkeyPatch):
    api, _ = _backend(monkeypatch)
    _at(api, monkeypatch, NOW)
    _put_shelf("day#20261127", **_rollup_item(100, 64, 201))
    kpi = _kpi(api)
    assert (kpi["osa"]["value"], kpi["osa"]["blocked_reason"]) == (None, "no_hours")
    assert kpi["restock_rate"]["blocked_reason"] == "no_hours" and kpi["oos_now"]["blocked_reason"] == "no_hours"
    assert "total_on_shelf_units" in kpi and "captures_count" in kpi


@mock_aws
def test_kpi_capture_numbers_read_only_store_and_processing_time(monkeypatch: pytest.MonkeyPatch):
    """/kpi scans captures for two fields only (ProjectionExpression); the numbers must not change."""
    api, _ = _backend(monkeypatch)
    _at(api, monkeypatch, NOW)
    captures = _table("test-captures")
    for i, ms in enumerate((20, 40, 0)):  # 0 = unknown time, left out of the mean
        captures.put_item(
            Item={
                "camera_id": "CAM-S01-A",
                "capture_id": f"CAP-S01-20261128-11{i}000",
                "store_id": "DEMO-S01",
                "processing_time_ms": ms,
                "rows_json": "[]",
            }
        )
    kpi = _kpi(api)
    assert (kpi["captures_count"], kpi["active_stores_monitored"], kpi["avg_processing_time_ms"]) == (3, 1, 30)


@mock_aws
def test_stores_last_capture_reads_only_store_and_timestamp(monkeypatch: pytest.MonkeyPatch):
    """/stores scans captures for two fields only (ProjectionExpression); the latest capture must not change."""
    api, _ = _backend(monkeypatch)
    _table("test-store-list").put_item(Item={"store_id": "DEMO-S01", "store_name": "Demo Store S01"})
    _table("test-store-list").put_item(Item={"store_id": "DEMO-S02", "store_name": "Demo Store S02"})
    for ts in ("2026-11-24T08:45:10+07:00", "2026-11-24T09:05:40+07:00", "2026-11-23T22:00:28+07:00"):
        _table("test-captures").put_item(
            Item={
                "camera_id": "CAM-S01-A",
                "capture_id": f"CAP-S01-{ts[:10].replace('-', '')}-{ts[11:19].replace(':', '')}",
                "store_id": "DEMO-S01",
                "capture_timestamp": ts,
                "rows_json": "[]",
            }
        )
    status, body = _call(api, "GET", "/v1/stores", groups="datagent")
    by_id = {s["store_id"]: s for s in body["items"]}
    assert status == 200
    assert (by_id["DEMO-S01"]["last_capture_timestamp"], by_id["DEMO-S01"]["has_recent_capture"]) == (
        "2026-11-24T09:05:40+07:00",
        True,
    )
    assert (by_id["DEMO-S02"]["last_capture_timestamp"], by_id["DEMO-S02"]["has_recent_capture"]) == (None, False)


@mock_aws
def test_oos_now_counts_expected_skus_out_of_stock(monkeypatch: pytest.MonkeyPatch):
    api, _ = _backend(monkeypatch)
    _at(api, monkeypatch, NOW)
    _shelf_plan(expected=(CHEESE, HOT))
    skus = {CHEESE: {"status": "OOS"}, HOT: {"status": "IN_STOCK"}, TH_SWEET: {"status": "OOS"}}  # TH not expected
    _put_shelf("state", last_bucket="20261128-1150", skus=skus)
    oos = _kpi(api)["oos_now"]
    assert (oos["count"], oos["as_of"], oos["blocked_reason"]) == (1, "20261128-1150", None)


@mock_aws
def test_top_50_accuracy_needs_labelled_frames(monkeypatch: pytest.MonkeyPatch):
    api, ingest = _backend(monkeypatch)
    _at(api, monkeypatch, NOW)
    top = _kpi(api)["top_50_sku_accuracy"]
    assert (top["value"], top["n_frames"], top["blocked_reason"]) == (None, 0, "no_labels")
    _one_pending_audit(ingest)
    verdicts = [{"box_id": 1, "verdict": "correct"}, {"box_id": 2, "verdict": "correct"}]
    body = {"verdicts": verdicts, "missed": [], "misses_checked": True}
    assert _call(api, "PUT", f"/v1/model/audits/{AUDIT_14}", body=body)[0] == 200
    top = _kpi(api)["top_50_sku_accuracy"]
    assert (top["value"], top["n_frames"], top["blocked_reason"]) == (1.0, 1, None)
    assert top["scope_note"] == "All SKUs: Datagent has not sent a top-50 list yet"


@mock_aws
def test_trends_per_day_and_per_hour(monkeypatch: pytest.MonkeyPatch):
    api, _ = _backend(monkeypatch)
    _at(api, monkeypatch, NOW)
    _shelf_plan()
    _put_shelf("day#20261127", **_rollup_item(10, 8, 6, units_sum=40))
    _put_shelf("hour#20261128-09", **_rollup_item(4, 4, 2, units_sum=12))
    status, body = _call(
        api, "GET", "/v1/reports/trends", groups="datagent", query={"metric": "restock_volume", "days": "7"}
    )
    assert status == 200 and [p["t"] for p in body["points"]] == [f"2026-11-{d}" for d in range(22, 29)]
    assert {p["t"]: p["value"] for p in body["points"]} == {
        **{f"2026-11-{d}": None for d in range(22, 29)},
        "2026-11-27": 6,
    }
    body = _call(api, "GET", "/v1/reports/trends", groups="datagent", query={"metric": "total_stock", "days": "1"})[1]
    assert [p["t"] for p in body["points"]] == [f"20261128-{h:02d}" for h in range(13)]
    assert {p["t"]: p["value"] for p in body["points"]}["20261128-09"] == 3.0


@mock_aws
def test_shelf_events_filter_by_kind_and_category(monkeypatch: pytest.MonkeyPatch):
    api, _ = _backend(monkeypatch)
    _at(api, monkeypatch, NOW)
    for at, sku, kind, delta in [
        ("20261128-1000", CHEESE, "OOS", -5),
        ("20261128-1100", CHEESE, "RESTOCKED", 6),
        ("20261128-1105", TH_SWEET, "LOW_STOCK", -3),
    ]:
        item = {"type": kind, "sku_id": sku, "at": at, "delta": delta, "level_before": 5, "level_after": 5 + delta}
        _table("test-shelf-events").put_item(Item={"store_id": "DEMO-S01", "event_key": f"{at}#{sku}#{kind}", **item})

    def kinds(**query):
        return [
            (i["sku_id"], i["type"]) for i in _call(api, "GET", "/v1/shelf-events", "datagent", query=query)[1]["items"]
        ]

    assert kinds() == [(TH_SWEET, "LOW_STOCK"), (CHEESE, "RESTOCKED"), (CHEESE, "OOS")]
    assert kinds(kind="alerts") == [(TH_SWEET, "LOW_STOCK"), (CHEESE, "OOS")]
    assert kinds(kind="restocked") == [(CHEESE, "RESTOCKED")]
    assert kinds(category="Milk") == [(TH_SWEET, "LOW_STOCK")]
    first = _call(api, "GET", "/v1/shelf-events", "datagent", query={"limit": "2"})[1]
    assert len(first["items"]) == 2 and first["next_cursor"]
    assert (first["items"][0]["store_name"], first["items"][0]["sku_name"]) == ("Demo Store S01", TH_SWEET)
    rest = _call(api, "GET", "/v1/shelf-events", "datagent", query={"limit": "2", "cursor": first["next_cursor"]})[1]
    assert [i["type"] for i in rest["items"]] == ["OOS"] and rest["next_cursor"] is None


@mock_aws
def test_series_reads_day_rollups(monkeypatch: pytest.MonkeyPatch):
    api, _ = _backend(monkeypatch)
    _at(api, monkeypatch, NOW)
    _put_shelf("day#20261127", **_rollup_item(2, 2, 0, units_sum=8, max_total=7))
    status, body = _call(api, "GET", "/v1/reports/series", groups="datagent")
    assert status == 200
    assert body["series"] == [
        {"date": "2026-11-27", "avg_units": 4.0, "max_units": 7, "checks": 2, "unmeasured_hours": 0.0}
    ]


# --- Reliability: checks without the display are not measured, gaps (spec 2026-11-24-reliability 1.1c) ---


@mock_aws
def test_a_capture_without_the_display_leaves_the_shelf_numbers(monkeypatch: pytest.MonkeyPatch):
    api, ingest = _backend(monkeypatch)
    _ingest(ingest, "CAM-S01-A", "140000", [("cheese145", 5)])
    _ingest(ingest, "CAM-S01-A", "140500", [], display_visible=False)
    assert _units(api)[CHEESE] == 5
    status = _shelf("display#CAM-S01-A")
    assert (status["visible"], status["since"]) == (False, "2026-11-21T14:05:00+07:00")


@mock_aws
def test_a_marginal_zone_score_without_boxes_leaves_the_shelf_numbers(monkeypatch: pytest.MonkeyPatch):
    # 03/12 16:55: the snack table scored 0.61 in the zone with no box at all; it counted every product down to 0
    api, ingest = _backend(monkeypatch)
    _ingest(ingest, "CAM-S01-A", "140000", [("cheese145", 5)], display_visible=True, display_score=0.91)
    _ingest(ingest, "CAM-S01-A", "140500", [], display_visible=True, display_score=0.61)
    assert _units(api)[CHEESE] == 5
    status = _shelf("display#CAM-S01-A")
    assert (status["visible"], status["since"]) == (False, "2026-11-21T14:05:00+07:00")


@mock_aws
def test_checks_with_a_marginal_zone_score_and_no_boxes_are_not_measured(monkeypatch: pytest.MonkeyPatch):
    _, ingest = _backend(monkeypatch)
    _shelf_plan()
    for hhmmss, units, score in [("140010", 5, 0.91), ("140510", 5, 0.91), ("141010", 0, 0.61), ("141510", 0, 0.61)]:
        rows = [("cheese145", units)] if units else []
        _ingest(ingest, "CAM-S01-A", hhmmss, rows, display_visible=True, display_score=score)
    _tick(ingest)
    assert _event_keys() == [] and _shelf("hour#20261121-14")["unmeasured_checks"] == 2
    assert _shelf("check#20261121-1410")["unmeasured_reason"] == "display_not_visible"


@mock_aws
def test_a_hidden_capture_with_rows_changes_no_stock_and_queues_nothing(monkeypatch: pytest.MonkeyPatch):
    # the night phantom boxes: with the display packed away the model still draws boxes on whatever is in the zone
    api, ingest = _backend(monkeypatch)
    _ingest(ingest, "CAM-S01-A", "140000", [("cheese145", 5)])
    boxes = [("cheese145", 9), ("hot160", 1)]
    phantom = [{"sku_id": "cheese145", "conf": 0.5, "box": [10, 20, 50, 80]}]  # low confidence: not "products in frame"
    _ingest(ingest, "CAM-S01-A", "140500", boxes, detections=phantom, flagged=("hot160",), display_visible=False)
    units = _units(api)
    assert (units[CHEESE], units[HOT]) == (5, 0)
    stock = _table("test-latest-stock").get_item(Key={"store_id": "DEMO-S01", "sku_id": CHEESE})["Item"]
    assert (stock["capture_id"], stock["recent_counts"]) == ("CAP-S01-20261121-140000", [5])
    assert "Item" not in _table("test-latest-stock").get_item(Key={"store_id": "DEMO-S01", "sku_id": HOT})
    assert _table("test-review-queue").scan()["Items"] == []
    # the same capture with the display in view does both: the helper's flagged row really reaches the queue
    _ingest(ingest, "CAM-S01-A", "141000", boxes, flagged=("hot160",), display_visible=True)
    assert [q["queue_key"] for q in _table("test-review-queue").scan()["Items"]] == [f"CAM-S01-A#{HOT}#Low Confidence"]


@mock_aws
def test_a_record_without_display_fields_still_updates_the_shelf_numbers(monkeypatch: pytest.MonkeyPatch):
    # workers older than the display check send neither field: their captures see the display, as before
    api, ingest = _backend(monkeypatch)
    _ingest(ingest, "CAM-S01-A", "140000", [("cheese145", 5), ("hot160", 2)])
    _ingest(ingest, "CAM-S01-A", "140500", [("cheese145", 4)])
    units = _units(api)
    assert (units[CHEESE], units[HOT]) == (4, 0)  # updated, and a SKU the capture no longer shows counts down
    status = _shelf("display#CAM-S01-A")
    assert (status["visible"], status["since"], status["last_visible_at"]) == (
        True,
        "2026-11-21T14:00:00+07:00",
        "2026-11-21T14:05:00+07:00",
    )


@mock_aws
def test_a_late_older_capture_does_not_turn_the_display_status_back(monkeypatch: pytest.MonkeyPatch):
    # SQS and hub re-sends do not keep order: the status follows the newest capture applied
    _, ingest = _backend(monkeypatch)
    _ingest(ingest, "CAM-S01-A", "140500", [("cheese145", 5)], display_visible=True)
    _ingest(ingest, "CAM-S01-A", "140000", [], display_visible=False)
    status = _shelf("display#CAM-S01-A")
    assert (status["visible"], status["since"], status["updated_at"]) == (
        True,
        "2026-11-21T14:05:00+07:00",
        "2026-11-21T14:05:00+07:00",
    )
    _ingest(ingest, "CAM-S01-A", "141000", [], display_visible=False)
    _ingest(ingest, "CAM-S01-A", "140700", [("cheese145", 5)], display_visible=True)  # late, but it saw the display
    status = _shelf("display#CAM-S01-A")
    assert (status["visible"], status["since"], status["last_visible_at"], status["updated_at"]) == (
        False,
        "2026-11-21T14:10:00+07:00",
        "2026-11-21T14:07:00+07:00",
        "2026-11-21T14:10:00+07:00",
    )


@mock_aws
def test_checks_without_the_display_make_no_out_of_stock(monkeypatch: pytest.MonkeyPatch):
    _, ingest = _backend(monkeypatch)
    _shelf_plan()
    for hhmmss, units, seen in [("140010", 5, True), ("140510", 5, True), ("141010", 0, False), ("141510", 0, False)]:
        _ingest(ingest, "CAM-S01-A", hhmmss, [("cheese145", units)] if units else [], display_visible=seen)
    _tick(ingest)
    assert _event_keys() == [] and _shelf("hour#20261121-14")["unmeasured_checks"] == 2
    assert _shelf("check#20261121-1410")["unmeasured_reason"] == "display_not_visible"
    assert "unmeasured_reason" not in _shelf("check#20261121-1405")


@mock_aws
def test_events_after_a_gap_are_marked(monkeypatch: pytest.MonkeyPatch):
    _, ingest = _backend(monkeypatch)
    _shelf_plan()
    for hhmmss, units in [("140010", 5), ("140510", 5), ("150010", 0), ("150510", 0)]:
        _ingest(ingest, "CAM-S01-A", hhmmss, [("cheese145", units)] if units else [])
    _tick(ingest, now="2026-11-21T15:12:00+07:00")
    event = _table("test-shelf-events").get_item(
        Key={"store_id": "DEMO-S01", "event_key": f"20261121-1500#{CHEESE}#OOS"}
    )["Item"]
    assert (event["after_gap"], event["gap_from"], event["gap_to"]) == (True, "20261121-1405", "20261121-1500")


@mock_aws
def test_shelf_state_and_gaps_carry_over_between_ticks(monkeypatch: pytest.MonkeyPatch):
    # one check per tick: the level not set yet, the last measured check and the gap all go through the state item
    _, ingest = _backend(monkeypatch)
    _shelf_plan()
    for hhmmss, units in [("140010", 5), ("140510", 5), ("150010", 0), ("150510", 0)]:
        _ingest(ingest, "CAM-S01-A", hhmmss, [("cheese145", units)] if units else [])
    for hhmmss in ("140730", "141230", "150730", "151230"):
        _tick(ingest, now=f"2026-11-21T{hhmmss[:2]}:{hhmmss[2:4]}:{hhmmss[4:]}+07:00")
    assert _event_keys() == [f"20261121-1500#{CHEESE}#OOS"]
    event = _table("test-shelf-events").get_item(
        Key={"store_id": "DEMO-S01", "event_key": f"20261121-1500#{CHEESE}#OOS"}
    )["Item"]
    assert (event["after_gap"], event["gap_from"], event["gap_to"]) == (True, "20261121-1405", "20261121-1500")


@mock_aws
def test_a_recompute_replays_measured_checks_and_gaps_from_stored_checks(monkeypatch: pytest.MonkeyPatch):
    # days whose captures have expired are replayed from their check# items; items stored before this change have
    # no measurable field and count as measured
    _, ingest = _backend(monkeypatch)
    _shelf_plan()
    for minute, units, measurable in [
        ("1400", 5, None),
        ("1405", 5, None),
        ("1410", 0, False),
        ("1415", 0, False),
        ("1500", 0, True),
        ("1505", 0, True),
    ]:
        fields = {"bucket": f"20261121-{minute}", "counts": {CHEESE: units}, "captures": 1, "cameras": ["CAM-S01-A"]}
        if measurable is not None:
            fields["measurable"] = measurable
        if measurable is False:
            fields["unmeasured_reason"] = "display_not_visible"
        _put_shelf(f"check#20261121-{minute}", **fields, confident_skus=[CHEESE] if units else [])
    ingest.lambda_handler({"action": "shelf_recompute", "store_id": "DEMO-S01", "now": "2026-11-21T15:12:00+07:00"})
    assert _event_keys() == [f"20261121-1500#{CHEESE}#OOS"]
    event = _table("test-shelf-events").get_item(
        Key={"store_id": "DEMO-S01", "event_key": f"20261121-1500#{CHEESE}#OOS"}
    )["Item"]
    assert (event["after_gap"], event["gap_from"], event["gap_to"]) == (True, "20261121-1405", "20261121-1500")
    hour = _shelf("hour#20261121-14")
    assert (hour["checks"], hour["unmeasured_checks"]) == (2, 2)
    assert (_shelf("check#20261121-1410")["measurable"], _shelf("state")["last_measured_bucket"]) == (
        False,
        "20261121-1505",
    )


@mock_aws
def test_kpi_says_how_many_hours_were_measured(monkeypatch: pytest.MonkeyPatch):
    api, _ = _backend(monkeypatch)
    _at(api, monkeypatch, NOW)  # 28/11 12:00, open 06:00-22:00: checks up to 11:55 are closed
    _shelf_plan()
    _put_shelf("hour#20261128-09", **_rollup_item(6, 6, 0), unmeasured_checks=2)
    coverage = _kpi(api, days="1")["coverage"]
    # the store's first rollup is 09:00 today: open from 09:00 to 11:55 = 36 checks
    assert coverage == {"measured_hours": 0.5, "open_hours": 3.0, "display_away_hours": 0.2}
    # an old rollup without unmeasured_checks counts none; counted since 26/11, so the window start decides
    _put_shelf("day#20261127", **_rollup_item(12, 12, 0))
    _put_shelf("hour#20261126-10", **_rollup_item(4, 4, 0))
    coverage = _kpi(api, days="2")["coverage"]
    assert coverage["measured_hours"] == 1.0 and coverage["display_away_hours"] == 0.0
    assert coverage["open_hours"] == 22.0  # all of 27/11 (192 checks) plus 72 today
    assert _kpi(api, days="1")["coverage"]["open_hours"] == 6.0  # 06:00 to 11:55 today = 72 checks


@mock_aws
def test_kpi_open_hours_start_when_the_store_was_first_counted(monkeypatch: pytest.MonkeyPatch):
    # 24/11: the 14-day window reached back to days before the camera existed (first capture 22/11 20:25), so the
    # Dashboard read "Measured 19.1 h of 221.1 h open"
    api, _ = _backend(monkeypatch)
    _at(api, monkeypatch, NOW)  # 28/11 12:00, open 06:00-22:00
    _shelf_plan()
    assert _kpi(api, days="14")["coverage"]["open_hours"] == 0.0  # never counted: no open hours to measure
    _put_shelf("hour#20261127-15", **_rollup_item(6, 6, 0))  # the store's first rollup
    _put_shelf("hour#20261128-09", **_rollup_item(6, 6, 0))
    # from 27/11 15:00: 15:00-21:55 (84 checks) and today 06:00-11:55 (72), not 13 days and a half before that
    assert _kpi(api, days="14")["coverage"]["open_hours"] == 13.0


@mock_aws
def test_kpi_coverage_is_null_when_the_store_has_no_hours(monkeypatch: pytest.MonkeyPatch):
    api, _ = _backend(monkeypatch)
    _at(api, monkeypatch, NOW)
    assert _kpi(api)["coverage"] is None


@mock_aws
def test_trends_and_series_say_how_many_hours_were_not_measured(monkeypatch: pytest.MonkeyPatch):
    api, _ = _backend(monkeypatch)
    _at(api, monkeypatch, NOW)
    _shelf_plan()
    _put_shelf("day#20261127", **_rollup_item(10, 8, 6, units_sum=40), unmeasured_checks=4)
    _put_shelf("hour#20261128-09", **_rollup_item(4, 4, 2, units_sum=12), unmeasured_checks=6)
    query = {"metric": "osa", "days": "7"}
    points = _call(api, "GET", "/v1/reports/trends", groups="datagent", query=query)[1]["points"]
    assert {p["t"]: p["unmeasured_hours"] for p in points}["2026-11-27"] == 0.3  # 4 x 5 min = 0.33 h
    query = {"metric": "osa", "days": "1"}
    points = _call(api, "GET", "/v1/reports/trends", groups="datagent", query=query)[1]["points"]
    assert {p["t"]: p["unmeasured_hours"] for p in points}["20261128-09"] == 0.5
    series = _call(api, "GET", "/v1/reports/series", groups="datagent")[1]["series"]
    assert series[0]["unmeasured_hours"] == 0.3


@mock_aws
def test_products_list_cameras_that_cannot_see_the_display(monkeypatch: pytest.MonkeyPatch):
    api, ingest = _backend(monkeypatch)
    _ingest(ingest, "CAM-S01-A", "140000", [("cheese145", 5)])
    _ingest(ingest, "CAM-S01-A", "140500", [], display_visible=False)
    status, body = _call(api, "GET", "/v1/products", groups="datagent")
    assert status == 200
    assert body["displays"] == [
        {
            "camera_id": "CAM-S01-A",
            "store_id": "DEMO-S01",
            "visible": False,
            "since": "2026-11-21T14:05:00+07:00",
            "last_visible_at": "2026-11-21T14:00:00+07:00",
        }
    ]


@mock_aws
def test_products_still_answer_when_the_display_status_cannot_be_read(monkeypatch: pytest.MonkeyPatch):
    api, _ = _backend(monkeypatch)
    status, body = _call(api, "GET", "/v1/products", groups="datagent")
    assert status == 200 and body["items"]
    for shelf_table in ("", "no-such-table"):  # unset, and a table that does not exist
        monkeypatch.setattr(api, "SHELF_TABLE", shelf_table)
        status, body = _call(api, "GET", "/v1/products", groups="datagent")
        assert status == 200 and body["items"] and body["displays"] == []


# --- Model page: present or absent, by time of day, check level, display check (reliability spec 1.2c) ---

SOUR = "Slide Sour Cream & Onion 150g"
AUDIT_15 = "AUD-CAM-S01-A-20261121-15"


def _labelled_frame_with_its_check(api, ingest) -> None:
    """DEMO-S01 must carry Cheese, Hot and Sour Cream. The 14:07 scoring frame shows 2 Hot and 1 Cheese; the
    labeller finds 1 Hot right, 1 "Hot" that is an Original, the Cheese right and 1 Cheese the model missed. Two
    captures at 14:06 and 14:08 see 3 Hot and 3 Cheese, so check 14:05 (lower median of the three) says 3 and 3."""
    _shelf_plan(expected=(CHEESE, HOT, SOUR))
    _one_pending_audit(ingest, counts=(("hot160", 2), ("cheese145", 1)))
    for hhmmss in ("140600", "140800"):
        _ingest(ingest, "CAM-S01-A", hhmmss, [("hot160", 3), ("cheese145", 3)])
    _tick(ingest)
    body = {
        "verdicts": [
            {"box_id": 1, "verdict": "correct"},
            {"box_id": 2, "verdict": "wrong_sku", "true_sku_id": "original145"},
            {"box_id": 3, "verdict": "correct"},
        ],
        "missed": [{"sku_id": "cheese145", "x": 5, "y": 5}],
        "misses_checked": True,
    }
    assert _call(api, "PUT", f"/v1/model/audits/{AUDIT_14}", body=body)[0] == 200


@mock_aws
def test_summary_has_presence_periods_check_level_and_display_check(monkeypatch: pytest.MonkeyPatch):
    api, ingest = _backend(monkeypatch)
    _labelled_frame_with_its_check(api, ingest)
    check = _shelf("check#20261121-1405")
    assert (check["counts"], check["measurable"], check["cameras"]) == ({HOT: 3, CHEESE: 3}, True, ["CAM-S01-A"])
    # a second scoring frame, 15:07: the worker said the display was in view, the labeller skipped it as away
    _ingest(ingest, "CAM-S01-A", "150700", [("hot160", 2)], with_frame=True, display_visible=True, display_score=0.88)
    ingest.lambda_handler({"action": "sample_audits", "hour": "20261121-15"})
    assert _call(api, "POST", f"/v1/model/audits/{AUDIT_15}/skip", body={"reason": "display_away"})[0] == 200

    status, s = _call(api, "GET", "/v1/model/summary", query={"days": "0"})
    assert status == 200 and s["n_audits"] == 1
    # truth: Hot 1, Original 1, Cheese 2; the frame: Hot 2, Cheese 1; expected: Cheese, Hot, Sour Cream
    assert s["presence"] == {
        "agree": {"value": 0.75, "ci": None, "n": 4},  # Original: model 0, truth 1
        "false_empty": {"value": 0.5, "ci": None, "n": 2},  # model 0 for Original and Sour Cream
        "missed_empty": {"value": 0.0, "ci": None, "n": 1},  # truth 0 for Sour Cream only
    }
    afternoon = s["by_period"]["afternoon"]
    assert afternoon["frames"] == 1 and afternoon["presence_agree"] == {"value": 0.75, "ci": None, "n": 4}
    assert afternoon["overall_identification_accuracy"]["value"] == pytest.approx(2 / 3)
    assert afternoon["per_sku"]["hot160"] == {
        "named_right": 0.5,
        "found_right": 1.0,
        "model_units": 2,
        "true_units": 1,
        "frames": 1,
        "days": 1,
        "enough": False,
    }
    assert s["by_period"]["morning"]["frames"] == 0 and s["by_period"]["evening"]["per_sku"] == {}
    hot = next(r for r in s["per_sku"] if r["sku_id"] == "hot160")
    assert (hot["found_right"], hot["bias_per_frame"], hot["enough"], hot["id_accuracy_ci"]) == (1.0, 1.0, False, None)
    assert s["kpis"]["overall_identification_accuracy"]["ci"] is None  # one frame
    # check 14:05 (Hot 3, Cheese 3) against the truth: off by +2 Hot, +1 Cheese, -1 Original; Sour Cream 0 on both
    c = s["check_level"]
    assert c["frames"] == 1
    assert (c["count_mae"]["value"], c["count_mae"]["n"]) == (pytest.approx(4 / 3), 3)
    assert (c["count_bias"]["value"], c["count_bias"]["n"]) == (pytest.approx(2 / 3), 3)
    assert c["presence_agree"] == {"value": 0.75, "ci": None, "n": 4}
    # only 15:07 was judged by the check (14:07's capture has no display fields): 1 frame, under 10, no share
    assert s["display_check"] == {
        "agree": {"value": None, "ci": None, "n": 1},
        "false_not_visible": 0,
        "false_visible": 1,
    }


@mock_aws
def test_check_level_leaves_out_checks_it_cannot_compare(monkeypatch: pytest.MonkeyPatch):
    api, ingest = _backend(monkeypatch)
    _labelled_frame_with_its_check(api, ingest)
    key = {"store_id": "DEMO-S01", "key": "check#20261121-1405"}
    for update, values in [
        ("SET measurable = :v", {":v": False}),  # the display was not in view in that check
        ("SET measurable = :v, cameras = :c", {":v": True, ":c": ["CAM-S01-A", "CAM-S01-B"]}),  # store-wide sum
    ]:
        _table("test-shelf").update_item(Key=key, UpdateExpression=update, ExpressionAttributeValues=values)
        c = _call(api, "GET", "/v1/model/summary", query={"days": "0"})[1]["check_level"]
        assert (c["frames"], c["count_mae"]) == (0, {"value": None, "ci": None, "n": 0})
    _table("test-shelf").delete_item(Key=key)
    assert _call(api, "GET", "/v1/model/summary", query={"days": "0"})[1]["check_level"]["frames"] == 0
    _table("test-shelf").put_item(Item={**key, "bucket": "20261121-1405", "counts": {HOT: 1}, "cameras": ["CAM-S01-A"]})
    c = _call(api, "GET", "/v1/model/summary", query={"days": "0"})[1]["check_level"]
    assert (c["frames"], c["count_bias"]["value"]) == (1, -1.0)  # an old item without measurable was measured


@mock_aws
def test_presence_uses_the_suggested_plan_when_none_is_saved(monkeypatch: pytest.MonkeyPatch):
    api, ingest = _backend(monkeypatch)
    _labelled_frame_with_its_check(api, ingest)
    _table("test-store-list").update_item(Key={"store_id": "DEMO-S01"}, UpdateExpression="REMOVE expected_skus")
    _at(api, monkeypatch, "2026-11-21T15:00:00+07:00")
    _put_shelf("day#20261121", confident_skus=[SOUR])  # the suggestion: only Sour Cream was seen surely
    agree = _call(api, "GET", "/v1/model/summary", query={"days": "0"})[1]["presence"]["agree"]
    assert (agree["value"], agree["n"]) == (0.75, 4)  # Sour Cream, 0 on both sides, agrees
    monkeypatch.setattr(api, "SHELF_TABLE", "no-such-table")  # no suggestion: only the SKUs either side counted
    agree = _call(api, "GET", "/v1/model/summary", query={"days": "0"})[1]["presence"]["agree"]
    assert (agree["value"], agree["n"]) == (pytest.approx(2 / 3), 3)


@mock_aws
def test_presence_holds_each_frame_to_its_own_stores_plan(monkeypatch: pytest.MonkeyPatch):
    api, ingest = _backend(monkeypatch)
    _labelled_frame_with_its_check(api, ingest)  # DEMO-S01 must carry Cheese, Hot and Sour Cream
    _table("test-store-list").put_item(Item={"store_id": "DEMO-S02", "store_name": "S02", "expected_skus": [TH_SWEET]})
    _table("test-audits").put_item(  # a labelled S02 frame: one TH Sweet box, right
        Item={
            "store_id": "DEMO-S02",
            "audit_id": "AUD-CAM-S02-A-20261121-14",
            "purpose": "scoring",
            "camera_id": "CAM-S02-A",
            "capture_id": "CAP-S02-20261121-140700",
            "capture_timestamp": "2026-11-21T14:07:00+07:00",
            "model_version": "unknown",
            "status": "done",
            "label_rule": "B",
            "ai_boxes_json": json.dumps([{"box_id": 1, "sku_id": "TMP-MLK-TH-01", "conf": 0.9, "box": [1, 2, 3, 4]}]),
            "verdicts_json": json.dumps([{"box_id": 1, "verdict": "correct"}]),
            "missed_json": "[]",
        }
    )
    s = _call(api, "GET", "/v1/model/summary", query={"days": "0"})[1]
    # S01's frame: 3 of 4 as before; S02's frame: TH only, 1 of 1. One merged plan would add 0/0 rows to both
    # frames: 8 of 9, false empty 1 of 6, missed empty 0 of 5, and 4 of 5 at the check.
    p = s["presence"]
    assert [(p[k]["value"], p[k]["n"]) for k in ("agree", "false_empty", "missed_empty")] == [
        (0.8, 5),
        (0.5, 2),
        (0.0, 1),
    ]
    assert s["check_level"]["presence_agree"] == {"value": 0.75, "ci": None, "n": 4}  # S01's check only


@mock_aws
def test_summary_still_answers_when_the_checks_cannot_be_read(monkeypatch: pytest.MonkeyPatch):
    api, ingest = _backend(monkeypatch)
    _labelled_frame_with_its_check(api, ingest)
    for shelf_table in ("", "no-such-table"):
        monkeypatch.setattr(api, "SHELF_TABLE", shelf_table)
        status, s = _call(api, "GET", "/v1/model/summary", query={"days": "0"})
        assert status == 200 and s["n_audits"] == 1 and s["check_level"]["frames"] == 0


# --- Confirming shelf events, with their photos ---

OOS_KEY = f"20261121-1410#{CHEESE}#OOS"
VERDICT_PATH = "/v1/shelf-events/verdict"
SOUR = "Slide Sour Cream & Onion 150g"


def _framed_cheese_then_empty(ingest) -> None:
    for hhmmss, units in [("140010", 5), ("140510", 5), ("141010", 0), ("141510", 0)]:
        _ingest(ingest, "CAM-S01-A", hhmmss, [("cheese145", units)] if units else [], with_frame=True)


def _oos_event() -> dict:
    return _table("test-shelf-events").get_item(Key={"store_id": "DEMO-S01", "event_key": OOS_KEY})["Item"]


def _verify(api, verdict="right", event_key=OOS_KEY, groups="field_team") -> tuple[int, dict]:
    body = {"store_id": "DEMO-S01", "event_key": event_key, "verdict": verdict}
    return _call(api, "PUT", VERDICT_PATH, groups=groups, body=body)


def _bucket_keys() -> set[str]:
    s3 = boto3.client("s3", region_name="ap-southeast-1")
    listing = s3.list_objects_v2(Bucket="test-analytics-bucket", Prefix="shelf-events/")
    return {o["Key"] for o in listing.get("Contents", [])}


def _put_event(key: str, kind: str = "OOS", sku: str = CHEESE) -> None:
    _table("test-shelf-events").put_item(
        Item={"store_id": "DEMO-S01", "event_key": key, "type": kind, "sku_id": sku, "at": key.split("#")[0]}
    )


def _put_verdict(key: str, verdict: str, kind: str = "OOS") -> None:
    _table("test-shelf-events").put_item(
        Item={"store_id": "DEMO-S01", "event_key": f"verdict#{key}", "verdict": verdict, "type": kind}
    )


def _s3_calls(monkeypatch: pytest.MonkeyPatch, ingest) -> list[str]:
    """The S3 operations (HeadObject, CopyObject, ...) the ingest Lambda calls from now on, in order."""
    calls: list[str] = []
    real = ingest._aws_clients

    def counted(*args, **kwargs):
        s3, ddb = real(*args, **kwargs)
        s3.meta.events.register("before-call.s3", lambda model, **_: calls.append(model.name))
        return s3, ddb

    monkeypatch.setattr(ingest, "_aws_clients", counted)
    return calls


@mock_aws
def test_an_event_copies_its_two_photos(monkeypatch: pytest.MonkeyPatch):
    _, ingest = _backend(monkeypatch)
    _shelf_plan()
    _framed_cheese_then_empty(ingest)
    _tick(ingest)
    event = _oos_event()
    assert event["photo_before_key"].startswith("shelf-events/frames/DEMO-S01/")
    assert event["photo_before_key"].endswith("-before.jpg") and event["photo_after_key"].endswith("-after.jpg")
    s3 = boto3.client("s3", region_name="ap-southeast-1")
    before = s3.get_object(Bucket="test-analytics-bucket", Key=event["photo_before_key"])["Body"].read()
    after = s3.get_object(Bucket="test-analytics-bucket", Key=event["photo_after_key"])["Body"].read()
    assert (before, after) == (b"jpeg 140510", b"jpeg 141010")


@mock_aws
def test_an_event_without_photos_is_still_written(monkeypatch: pytest.MonkeyPatch):
    _, ingest = _backend(monkeypatch)
    _shelf_plan()
    _cheese_then_empty(ingest)
    _tick(ingest)
    event = _oos_event()
    assert "photo_before_key" not in event and "photo_after_key" not in event
    assert _bucket_keys() == set()


@mock_aws
def test_an_expired_frame_does_not_stop_the_event(monkeypatch: pytest.MonkeyPatch):
    _, ingest = _backend(monkeypatch)
    _shelf_plan()
    _framed_cheese_then_empty(ingest)
    boto3.client("s3", region_name="ap-southeast-1").delete_object(
        Bucket="test-hub-bucket", Key="frames/CAM-S01-A/2026-11-21/CAM-S01-A_20261121_140510.jpg"
    )
    _tick(ingest)
    event = _oos_event()
    assert "photo_before_key" not in event and event["photo_after_key"].endswith("-after.jpg")


@mock_aws
def test_recompute_keeps_photos_and_verdicts(monkeypatch: pytest.MonkeyPatch):
    api, ingest = _backend(monkeypatch)
    _at(api, monkeypatch, "2026-11-21T14:30:00+07:00")
    _shelf_plan()
    _framed_cheese_then_empty(ingest)
    _tick(ingest)
    photos = {k: _oos_event()[k] for k in ("photo_before_key", "photo_after_key")}
    assert _verify(api, "wrong")[0] == 200
    _shelf_plan(expected=(CHEESE, HOT), shelf_recompute_requested_at="2026-11-21T14:22:30+07:00")
    s3_calls = _s3_calls(monkeypatch, ingest)
    _tick(ingest)
    assert s3_calls == []  # the event came back with both photos known: no HeadObject, no CopyObject
    assert {k: _oos_event()[k] for k in photos} == photos
    items = _call(api, "GET", "/v1/shelf-events", groups="datagent")[1]["items"]
    assert [(i["event_key"], i["verdict"]) for i in items] == [(OOS_KEY, "wrong")]
    assert f"verdict#{OOS_KEY}" in {i["event_key"] for i in _table("test-shelf-events").scan()["Items"]}
    assert len(_bucket_keys()) == 2


@mock_aws
def test_a_recompute_takes_the_photos_from_the_checks_it_writes(monkeypatch: pytest.MonkeyPatch):
    # the recompute writes its check items in a batch, so until the batch is sent the table holds the old items:
    # here, checks an older tick stored before they kept a frame
    _, ingest = _backend(monkeypatch)
    _shelf_plan()
    _framed_cheese_then_empty(ingest)
    for minute, units in [("1400", 5), ("1405", 5), ("1410", 0), ("1415", 0)]:
        fields = {"bucket": f"20261121-{minute}", "counts": {CHEESE: units}, "captures": 1, "cameras": ["CAM-S01-A"]}
        _put_shelf(f"check#20261121-{minute}", **fields, confident_skus=[CHEESE] if units else [])
    ingest.lambda_handler({"action": "shelf_recompute", "store_id": "DEMO-S01", "now": "2026-11-21T14:22:00+07:00"})
    event = _oos_event()
    s3 = boto3.client("s3", region_name="ap-southeast-1")
    read = lambda k: s3.get_object(Bucket="test-analytics-bucket", Key=event[k])["Body"].read()  # noqa: E731
    # after: check 14:10 as this run rebuilt it from the captures; before: check 14:05, the same way
    assert (read("photo_before_key"), read("photo_after_key")) == (b"jpeg 140510", b"jpeg 141010")
    assert _shelf("check#20261121-1410")["image_key"].endswith("_141010.jpg")


@mock_aws
def test_a_recompute_copies_nothing_for_events_older_than_the_hub_frames(monkeypatch: pytest.MonkeyPatch):
    # the hub keeps frames CAPTURE_TTL_DAYS (7) days; moto keeps them, the real bucket would have deleted them
    _, ingest = _backend(monkeypatch)
    _shelf_plan()
    s3 = boto3.client("s3", region_name="ap-southeast-1")
    for minute, units in [("1400", 5), ("1405", 5), ("1410", 0), ("1415", 0)]:
        frame = f"frames/CAM-S01-A/2026-11-21/{minute}.jpg"
        s3.put_object(Bucket="test-hub-bucket", Key=frame, Body=b"jpeg")
        fields = {"bucket": f"20261121-{minute}", "counts": {CHEESE: units}, "captures": 1, "cameras": ["CAM-S01-A"]}
        framed = {"image_key": frame, "source_bucket": "test-hub-bucket"}
        _put_shelf(f"check#20261121-{minute}", **fields, **framed, confident_skus=[CHEESE] if units else [])
    s3_calls = _s3_calls(monkeypatch, ingest)
    ingest.lambda_handler({"action": "shelf_recompute", "store_id": "DEMO-S01", "now": "2026-11-29T14:22:00+07:00"})
    event = _oos_event()  # 8 days old: still written, without photos
    assert "photo_before_key" not in event and "photo_after_key" not in event
    assert s3_calls == []


@mock_aws
def test_shelf_runs_copy_photos_with_short_s3_timeouts(monkeypatch: pytest.MonkeyPatch):
    # the ingest Lambda has 60 s: a hung S3 call must not eat the tick
    _, ingest = _backend(monkeypatch)
    made = []
    real = ingest._aws_clients

    def spy(*args, **kwargs):
        clients = real(*args, **kwargs)
        made.append(clients[0])
        return clients

    monkeypatch.setattr(ingest, "_aws_clients", spy)
    for event in ({"action": "shelf_tick", "now": NOW}, {"action": "shelf_recompute", "store_id": "DEMO-S01"}):
        ingest.lambda_handler(event)
        config = made[-1].meta.config
        # retries max_attempts 2: the first try and two retries
        assert (config.connect_timeout, config.read_timeout, config.retries["total_max_attempts"]) == (3, 10, 3)


@mock_aws
def test_events_list_never_shows_verdict_items(monkeypatch: pytest.MonkeyPatch):
    api, ingest = _backend(monkeypatch)
    _at(api, monkeypatch, "2026-11-21T14:30:00+07:00")
    _shelf_plan()
    _cheese_then_empty(ingest)
    _tick(ingest)
    items = _call(api, "GET", "/v1/shelf-events", groups="datagent")[1]["items"]
    assert [i["event_key"] for i in items] == [OOS_KEY] and "verdict" not in items[0]
    status, body = _verify(api, "unsure")
    assert (status, body["verdict"]) == (200, "unsure")
    items = _call(api, "GET", "/v1/shelf-events", groups="datagent")[1]["items"]
    assert [(i["event_key"], i["verdict"]) for i in items] == [(OOS_KEY, "unsure")]
    key = {"store_id": "DEMO-S01", "event_key": f"verdict#{OOS_KEY}"}
    saved = _table("test-shelf-events").get_item(Key=key)["Item"]
    assert (saved["type"], saved["sku_id"], saved["at"]) == ("OOS", CHEESE, "20261121-1410")
    assert saved["verified_by"] == "tester@datagent.io" and saved["verified_at"]


@mock_aws
def test_only_the_team_verifies_events(monkeypatch: pytest.MonkeyPatch):
    api, _ = _backend(monkeypatch)
    amp = f"20261121-1410#{SOUR}#OOS"
    _table("test-shelf-events").put_item(
        Item={"store_id": "DEMO-S01", "event_key": amp, "type": "OOS", "sku_id": SOUR, "at": "20261121-1410"}
    )
    assert _verify(api, "right", amp, groups="datagent")[0] == 403
    assert _verify(api, "right", "20261121-1410#Nothing#OOS")[0] == 404
    assert _verify(api, "right", f"verdict#{amp}")[0] == 404
    assert _verify(api, "maybe", amp)[0] == 400
    assert _call(api, "PUT", VERDICT_PATH, body={"store_id": "DEMO-S01", "verdict": "right"})[0] == 400
    for group in ("field_team", "team_admin"):
        assert _verify(api, "right", amp, groups=group)[0] == 200
    saved = _table("test-shelf-events").get_item(Key={"store_id": "DEMO-S01", "event_key": f"verdict#{amp}"})["Item"]
    assert saved["verdict"] == "right"


@mock_aws
def test_alert_accuracy_ignores_unsure_and_needs_ten(monkeypatch: pytest.MonkeyPatch):
    api, _ = _backend(monkeypatch)
    _at(api, monkeypatch, "2026-11-21T22:30:00+07:00")
    for i, verdict in enumerate(["right"] * 6 + ["wrong"] * 3 + ["unsure"]):
        key = f"20261121-{10 + i:02d}00#{CHEESE}#OOS"
        _put_event(key)
        _put_verdict(key, verdict)
    acc = _kpi(api)["alert_accuracy"]
    assert (acc["value"], acc["n"], acc["unsure"], acc["blocked_reason"]) == (None, 9, 1, "few_verified")
    # a verdict whose event is gone counts for nothing
    _put_verdict(f"20261121-0900#{CHEESE}#OOS", "right")
    assert _kpi(api)["alert_accuracy"]["n"] == 9
    last = f"20261121-2000#{CHEESE}#DEPLETED"
    _put_event(last, "DEPLETED")
    _put_verdict(last, "right", "DEPLETED")
    acc = _kpi(api)["alert_accuracy"]
    assert (acc["value"], acc["n"], acc["unsure"], acc["blocked_reason"]) == (0.7, 10, 1, None)
    assert acc["by_type"] == {
        "OOS": {"right": 6, "wrong": 3, "unsure": 1},
        "DEPLETED": {"right": 1, "wrong": 0, "unsure": 0},
    }


@mock_aws
def test_alert_accuracy_follows_the_category(monkeypatch: pytest.MonkeyPatch):
    # the list under the number applies the Category filter; the number must count the same events
    api, _ = _backend(monkeypatch)
    _at(api, monkeypatch, "2026-11-21T22:30:00+07:00")
    snack, milk = f"20261121-1000#{CHEESE}#OOS", f"20261121-1100#{TH_SWEET}#OOS"
    _put_event(snack)
    _put_verdict(snack, "right")
    _put_event(milk, sku=TH_SWEET)
    _put_verdict(milk, "wrong")
    assert _kpi(api)["alert_accuracy"]["n"] == 2
    acc = _kpi(api, category="Milk")["alert_accuracy"]
    assert (acc["n"], acc["unsure"], acc["by_type"]) == (1, 0, {"OOS": {"right": 0, "wrong": 1, "unsure": 0}})
    acc = _kpi(api, category="Snacks")["alert_accuracy"]
    assert (acc["n"], acc["by_type"]) == (1, {"OOS": {"right": 1, "wrong": 0, "unsure": 0}})


@mock_aws
def test_photos_route_gives_null_for_a_missing_photo(monkeypatch: pytest.MonkeyPatch):
    api, ingest = _backend(monkeypatch)
    _shelf_plan()
    _framed_cheese_then_empty(ingest)
    _tick(ingest)
    query = {"store_id": "DEMO-S01", "event_key": OOS_KEY}
    status, body = _call(api, "GET", "/v1/shelf-events/photos", groups="datagent", query=query)
    assert status == 200 and "shelf-events/frames/DEMO-S01/" in body["before_url"] and body["after_url"]
    boto3.client("s3", region_name="ap-southeast-1").delete_object(
        Bucket="test-analytics-bucket", Key=_oos_event()["photo_before_key"]
    )
    status, body = _call(api, "GET", "/v1/shelf-events/photos", groups="datagent", query=query)
    assert (status, body["before_url"]) == (200, None) and body["after_url"]
    no_photo = f"20261121-1500#{CHEESE}#OOS"
    _put_event(no_photo)
    query = {"store_id": "DEMO-S01", "event_key": no_photo}
    body = _call(api, "GET", "/v1/shelf-events/photos", groups="datagent", query=query)[1]
    assert body == {"before_url": None, "after_url": None, "before_boxes": [], "after_boxes": []}
    query = {"store_id": "DEMO-S01", "event_key": "20261121-1500#nothing#OOS"}
    assert _call(api, "GET", "/v1/shelf-events/photos", groups="datagent", query=query)[0] == 404


@mock_aws
def test_after_a_long_gap_the_before_photo_is_the_check_before_the_gap(monkeypatch: pytest.MonkeyPatch):
    # 44 checks (3.5 hours) in which the camera could not see the display, each with a frame of the wrong shelf
    # state; the event right after the gap must show the last measured check, not "no photo" or a stray frame
    _, ingest = _backend(monkeypatch)
    _shelf_plan()
    s3 = boto3.client("s3", region_name="ap-southeast-1")

    def frame(bucket: str, body: str) -> dict:
        key = f"frames/CAM-S01-A/2026-11-21/{bucket}.jpg"
        s3.put_object(Bucket="test-hub-bucket", Key=key, Body=body.encode())
        return {"image_key": key, "source_bucket": "test-hub-bucket"}

    base = {"captures": 1, "cameras": ["CAM-S01-A"], "confident_skus": [CHEESE]}
    for bucket, units in [("1400", 5), ("1405", 5)]:
        _put_shelf(
            f"check#20261121-{bucket}",
            bucket=f"20261121-{bucket}",
            counts={CHEESE: units},
            **base,
            **frame(bucket, f"measured {bucket}"),
        )
    for i in range(44):
        minute = 14 * 60 + 10 + 5 * i
        bucket = f"{minute // 60:02d}{minute % 60:02d}"
        _put_shelf(
            f"check#20261121-{bucket}",
            bucket=f"20261121-{bucket}",
            counts={CHEESE: 5},
            measurable=False,
            unmeasured_reason="display_not_visible",
            **base,
            **frame(bucket, f"away {bucket}"),
        )
    for bucket in ("1750", "1755"):
        _put_shelf(
            f"check#20261121-{bucket}",
            bucket=f"20261121-{bucket}",
            counts={CHEESE: 0},
            **base,
            **frame(bucket, f"measured {bucket}"),
        )
    ingest.lambda_handler({"action": "shelf_recompute", "store_id": "DEMO-S01", "now": "2026-11-21T18:10:00+07:00"})
    key = f"20261121-1750#{CHEESE}#OOS"
    event = _table("test-shelf-events").get_item(Key={"store_id": "DEMO-S01", "event_key": key})["Item"]
    assert event["after_gap"] and event["gap_from"] == "20261121-1405"
    read = lambda k: s3.get_object(Bucket="test-analytics-bucket", Key=event[k])["Body"].read()  # noqa: E731
    assert (read("photo_before_key"), read("photo_after_key")) == (b"measured 1405", b"measured 1750")


@mock_aws
def test_a_network_failure_while_copying_a_photo_does_not_stop_the_tick(monkeypatch: pytest.MonkeyPatch):
    from botocore.exceptions import ReadTimeoutError

    _, ingest = _backend(monkeypatch)
    _shelf_plan()
    _framed_cheese_then_empty(ingest)
    real = boto3.client("s3", region_name="ap-southeast-1")

    class Flaky:
        def __getattr__(self, name):
            return getattr(real, name)

        def copy_object(self, **kwargs):
            raise ReadTimeoutError(endpoint_url="https://s3.test")

    monkeypatch.setattr(
        ingest, "_aws_clients", lambda *_: (Flaky(), boto3.resource("dynamodb", region_name="ap-southeast-1"))
    )
    _tick(ingest)
    event = _oos_event()
    assert "photo_before_key" not in event and "photo_after_key" not in event
    assert _shelf("state")["last_bucket"] == "20261121-1415"


# --- reliability badge per SKU (reliability spec 1.3) ---


def _put_cheese_frames(days: tuple[str, ...], per_day: int) -> None:
    """Scoring frames, done: of 2 boxes named Cheese 1 is right and 1 is not a product; 2 boxes named Hot are really
    Cheese. So Cheese is named right 1 of 2 and found right 1 of 3."""
    boxes = [
        {"box_id": i, "sku_id": sku, "conf": 0.9, "box": [i * 9, 0, 5, 5]}
        for i, sku in ((1, "cheese145"), (2, "cheese145"), (3, "hot160"), (4, "hot160"))
    ]
    verdicts = [
        {"box_id": 1, "verdict": "correct"},
        {"box_id": 2, "verdict": "not_product"},
        {"box_id": 3, "verdict": "wrong_sku", "true_sku_id": "cheese145"},
        {"box_id": 4, "verdict": "wrong_sku", "true_sku_id": "cheese145"},
    ]
    _put_scoring_frames(days, per_day, boxes, verdicts)


def _put_scoring_frames(days: tuple[str, ...], per_day: int, boxes: list[dict], verdicts: list[dict]) -> None:
    """Done scoring frames of DEMO-S01's camera A, per_day of them on each day of November (hours 10, 11, ...)."""
    for day in days:
        for i in range(per_day):
            _table("test-audits").put_item(
                Item={
                    "store_id": "DEMO-S01",
                    "audit_id": f"AUD-CAM-S01-A-202611{day}-{10 + i:02d}",
                    "status": "done",
                    "purpose": "scoring",
                    "capture_timestamp": f"2026-11-{day}T{10 + i:02d}:10:00+07:00",
                    "ai_boxes_json": json.dumps(boxes),
                    "verdicts_json": json.dumps(verdicts),
                    "missed_json": "[]",
                }
            )


@mock_aws
def test_products_carry_reliability(monkeypatch: pytest.MonkeyPatch):
    api, ingest = _backend(monkeypatch)
    _ingest(ingest, "CAM-S01-A", "140000", [("cheese145", 5)])
    body = _call(api, "GET", "/v1/products", groups="datagent")[1]
    assert body["items"]
    for p in body["items"]:  # no scoring frame yet
        assert p["reliability"] == {
            "badge": "insufficient",
            "named_right": None,
            "found_right": None,
            "true_units": 0,
            "frames": 0,
            "confused_as": None,
        }


@mock_aws
def test_products_and_events_carry_the_badge_from_14_days_of_scoring_frames(monkeypatch: pytest.MonkeyPatch):
    api, ingest = _backend(monkeypatch)
    _ingest(ingest, "CAM-S01-A", "140000", [("cheese145", 5)])
    _at(api, monkeypatch, NOW)  # 2026-11-28
    _put_cheese_frames(("20", "21"), 6)  # 12 frames, 36 true Cheese cans, two days: enough
    _put_cheese_frames(("01",), 12)  # older than 14 days: left out
    items = {p["sku_id"]: p for p in _call(api, "GET", "/v1/products", groups="datagent")[1]["items"]}
    r = items[CHEESE]["reliability"]
    assert (r["badge"], r["true_units"], r["frames"]) == ("low", 36, 12)
    assert (r["named_right"], r["found_right"]) == (0.5, pytest.approx(1 / 3))
    assert r["confused_as"] == HOT
    for at, sku, kind in [("20261128-1000", CHEESE, "OOS"), ("20261128-1100", HOT, "OOS")]:
        item = {"type": kind, "sku_id": sku, "at": at, "delta": -5, "level_before": 5, "level_after": 0}
        _table("test-shelf-events").put_item(Item={"store_id": "DEMO-S01", "event_key": f"{at}#{sku}#{kind}", **item})
    events = {e["sku_id"]: e for e in _call(api, "GET", "/v1/shelf-events", "datagent")[1]["items"]}
    assert (events[CHEESE]["badge"], events[CHEESE]["uncertain"]) == ("low", True)
    assert events[HOT]["badge"] == "insufficient" and "uncertain" not in events[HOT]


ORIGINAL = "Slide Original 145g"


@mock_aws
def test_a_sku_the_model_never_names_reads_low_and_its_events_uncertain(monkeypatch: pytest.MonkeyPatch):
    # 23/11 evening: every real Original can was called Cheese, so the model never said Original at all
    api, ingest = _backend(monkeypatch)
    _ingest(ingest, "CAM-S01-A", "140000", [("cheese145", 5)])  # gives the store its camera
    _at(api, monkeypatch, NOW)  # 2026-11-28
    boxes = [{"box_id": i, "sku_id": "cheese145", "conf": 0.93, "box": [i * 9, 0, 5, 5]} for i in (1, 2, 3)]
    verdicts = [{"box_id": i, "verdict": "wrong_sku", "true_sku_id": "original145"} for i in (1, 2, 3)]
    _put_scoring_frames(("20", "21"), 6, boxes, verdicts)  # 12 frames on 2 days, 36 real Original cans
    items = {p["sku_id"]: p for p in _call(api, "GET", "/v1/products", groups="datagent")[1]["items"]}
    r = items[ORIGINAL]["reliability"]
    assert (r["badge"], r["found_right"], r["named_right"], r["true_units"], r["frames"]) == ("low", 0.0, None, 36, 12)
    assert r["confused_as"] == CHEESE
    at = "20261128-1000"
    item = {"type": "OOS", "sku_id": ORIGINAL, "at": at, "delta": -3, "level_before": 3, "level_after": 0}
    _table("test-shelf-events").put_item(Item={"store_id": "DEMO-S01", "event_key": f"{at}#{ORIGINAL}#OOS", **item})
    event = _call(api, "GET", "/v1/shelf-events", "datagent")[1]["items"][0]
    assert (event["sku_id"], event["badge"], event["uncertain"]) == (ORIGINAL, "low", True)


@mock_aws
def test_the_reliability_map_is_worked_out_once_per_five_minutes(monkeypatch: pytest.MonkeyPatch):
    # Products re-reads every 15 s: the badges of a store set come from one bootstrap per 5-minute slot (ICT)
    api, ingest = _backend(monkeypatch)
    _ingest(ingest, "CAM-S01-A", "140000", [("cheese145", 5)])
    _put_cheese_frames(("20", "21"), 6)  # 12 frames, Cheese reads Low
    runs: list[int] = []
    real = api.sku_reliability
    monkeypatch.setattr(api, "sku_reliability", lambda audits: runs.append(len(audits)) or real(audits))

    def badge_of_cheese() -> str:
        items = _call(api, "GET", "/v1/products", groups="datagent")[1]["items"]
        return next(p for p in items if p["sku_id"] == CHEESE)["reliability"]["badge"]

    _at(api, monkeypatch, "2026-11-28T12:00:10+07:00")
    assert badge_of_cheese() == "low" and runs == [12]
    _at(api, monkeypatch, "2026-11-28T12:04:50+07:00")  # the same slot, 12:00-12:05
    assert badge_of_cheese() == "low" and runs == [12]
    assert _call(api, "GET", "/v1/shelf-events", groups="datagent")[0] == 200 and runs == [12]  # same map
    _at(api, monkeypatch, "2026-11-28T12:05:00+07:00")  # the next slot: worked out again, the old slot dropped
    assert badge_of_cheese() == "low" and runs == [12, 12]
    assert list(api._RELIABILITY_CACHE) == [(("DEMO-S01",), "20261128-1205")]


@mock_aws
def test_lists_still_answer_when_the_scoring_frames_cannot_be_read(monkeypatch: pytest.MonkeyPatch):
    api, _ = _backend(monkeypatch)
    for audits_table in ("", "no-such-table"):  # unset, and a table that does not exist
        monkeypatch.setattr(api, "AUDITS_TABLE", audits_table)
        body = _call(api, "GET", "/v1/products", groups="datagent")[1]
        assert body["items"] and {p["reliability"]["badge"] for p in body["items"]} == {"insufficient"}
        assert _call(api, "GET", "/v1/shelf-events", groups="datagent")[0] == 200


@mock_aws
def test_scoring_frames_are_read_by_key_for_the_window_only(monkeypatch: pytest.MonkeyPatch):
    api, ingest = _backend(monkeypatch)
    _ingest(ingest, "CAM-S01-A", "140000", [("cheese145", 5)])  # gives the store its camera
    _at(api, monkeypatch, NOW)  # 2026-11-28
    _put_cheese_frames(("20", "21"), 6)  # in the window
    _put_cheese_frames(("01",), 3)  # before the 14 days
    _table("test-audits").put_item(  # a training frame of the store, a frame of another store: never read
        Item={"store_id": "DEMO-S01", "audit_id": "TRN-CAM-S01-A-20261121-10", "status": "done", "purpose": "training"}
    )
    _table("test-audits").put_item(
        Item={"store_id": "OTHER", "audit_id": "AUD-CAM-X-20261121-10", "status": "done", "purpose": "scoring"}
    )
    read: list[str] = []
    real_query = api._query_all

    def spy(table, **kwargs):
        items = real_query(table, **kwargs)
        if table.name == "test-audits":
            read.extend(i["audit_id"] for i in items)
        return items

    def no_scan(table, **kwargs):
        assert table.name != "test-audits", "the audits table must not be scanned"
        return real_scan(table, **kwargs)

    real_scan = api._scan_all
    monkeypatch.setattr(api, "_query_all", spy)
    monkeypatch.setattr(api, "_scan_all", no_scan)
    items = {p["sku_id"]: p for p in _call(api, "GET", "/v1/products", groups="datagent")[1]["items"]}
    assert items[CHEESE]["reliability"]["frames"] == 12
    assert len(read) == 12 and all(a.startswith("AUD-CAM-S01-A-202611") and "-20261101-" not in a for a in read)


@mock_aws
def test_a_review_frame_is_labelled_but_never_scored(monkeypatch: pytest.MonkeyPatch):
    api, ingest = _backend(monkeypatch)
    _one_pending_audit(ingest)
    table = _table("test-audits")
    sampled = table.get_item(Key={"store_id": "DEMO-S01", "audit_id": AUDIT_14})["Item"]
    review_id = "REV-CAM-S01-A-seg-0090"
    boxes = [
        {"box_id": 1, "track_id": "seg-0090-t7", "sku_id": None, "conf": 0, "box": [1, 1, 5, 5], "needs_flavour": True},
        {"box_id": 2, "track_id": "seg-0090-t8", "sku_id": "hot160", "conf": 1, "box": [9, 1, 5, 5]},
    ]
    table.put_item(
        Item={
            **{k: sampled[k] for k in ("store_id", "camera_id", "capture_id", "capture_timestamp", "image_key")},
            "audit_id": review_id,
            "purpose": "review",
            "model_version": "auto-label",
            "status": "pending",
            "ai_boxes_json": json.dumps(boxes),
            "verdicts_json": json.dumps([{"box_id": 2, "verdict": "correct"}]),
            "missed_json": "[]",
        }
    )
    items = _call(api, "GET", "/v1/model/audits", query={"days": "0"})[1]["items"]
    assert {i["audit_id"]: i["purpose"] for i in items}[review_id] == "review"
    right = {
        "verdicts": [{"box_id": 1, "verdict": "correct"}, {"box_id": 2, "verdict": "correct"}],
        "missed": [],
        "misses_checked": True,
    }
    assert _call(api, "PUT", f"/v1/model/audits/{review_id}", body=right)[0] == 400
    chosen = {
        **right,
        "verdicts": [
            {"box_id": 1, "verdict": "wrong_sku", "true_sku_id": "original145"},
            {"box_id": 2, "verdict": "correct"},
        ],
    }
    status, saved = _call(api, "PUT", f"/v1/model/audits/{review_id}", body=chosen)
    assert status == 200 and saved["status"] == "done" and saved["ai_boxes"][0]["needs_flavour"] is True
    assert _call(api, "GET", "/v1/model/summary", query={"days": "0"})[1]["n_audits"] == 0


# --- Export by date range, answered with a download link (plan 2026-11-26-website-optimization-batch1, Task 1) ---


def _put_capture(day: str, hhmmss: str, units: int, camera_id: str = "CAM-S01-A") -> str:
    """One capture straight into the table, so the test picks its day."""
    capture_id = f"CAP-S01-{day.replace('-', '')}-{hhmmss.replace(':', '')}"
    ts = f"{day}T{hhmmss}+07:00"
    row = {col: "" for col in common.CV_OUTPUT_COLUMNS} | {
        "reading_id": f"RD-{capture_id}",
        "capture_id": capture_id,
        "store_id": "DEMO-S01",
        "camera_id": camera_id,
        "capture_timestamp": ts,
        "sku_id": CHEESE,
        "sku_name": "Sữa, có dấu phẩy",
        "unit_count": units,
    }
    log = {col: "" for col in common.CAPTURE_LOG_COLUMNS} | {"capture_id": capture_id, "capture_timestamp": ts}
    _table("test-captures").put_item(
        Item={
            "camera_id": camera_id,
            "capture_id": capture_id,
            "capture_timestamp": ts,
            "rows_json": json.dumps([row], ensure_ascii=False),
            "log_json": json.dumps(log, ensure_ascii=False),
            "detections_json": "x" * 1000,
        }
    )
    return capture_id


def _export(api, kind="cv-output", **query):
    return api.lambda_handler(_auth_event("GET", f"/v1/exports/{kind}.csv", groups="datagent", query=query))


def test_csv_rows_matches_to_csv():
    cols = ["a", "b"]
    recs = [{"a": "Sữa, tươi", "b": None}, {"a": 1, "b": True}]
    assert "\ufeff" + "a,b\n" + common.csv_rows(recs, cols) == common.to_csv(recs, cols)
    assert common.csv_rows([], cols) == ""


@mock_aws
def test_export_date_range_keeps_only_those_days(monkeypatch):
    api, _ = _backend(monkeypatch)
    for day in ("2026-11-23", "2026-11-24", "2026-11-25"):
        _put_capture(day, "10:00:00", 2)
    body = _export(api, **{"from": "2026-11-24", "to": "2026-11-25"})["body"]
    lines = body.lstrip("\ufeff").splitlines()
    assert lines[0].split(",") == common.CV_OUTPUT_COLUMNS
    assert len(lines) == 3 and "20261123" not in body
    assert len(_export(api)["body"].splitlines()) == 4  # no dates: everything, as before
    assert len(_export(api, date="2026-11-23")["body"].splitlines()) == 2  # the old single-day parameter
    assert len(_export(api, to="2026-11-25")["body"].splitlines()) == 2  # one end given: that day only


@mock_aws
def test_export_link_writes_file_and_returns_link(monkeypatch):
    api, _ = _backend(monkeypatch)
    _put_capture("2026-11-24", "10:00:00", 2)
    _put_capture("2026-11-25", "10:00:00", 3)
    query = {"from": "2026-11-24", "to": "2026-11-25"}
    resp = _export(api, link="1", **query)
    assert resp["statusCode"] == 200
    out = json.loads(resp["body"])
    assert out["filename"] == "cv-output_2026-11-24_2026-11-25.csv"
    assert (out["rows"], out["from"], out["to"], out["expires_in"]) == (2, "2026-11-24", "2026-11-25", 600)
    assert "exports/cv-output/" in out["url"] and "response-content-disposition" in out["url"].lower()
    s3 = boto3.client("s3", region_name="ap-southeast-1")
    listed = s3.list_objects_v2(Bucket="test-analytics-bucket", Prefix="exports/cv-output/")["Contents"]
    keys = [o["Key"] for o in listed]
    assert len(keys) == 1 and keys[0].endswith("/" + out["filename"])
    stored = s3.get_object(Bucket="test-analytics-bucket", Key=keys[0])["Body"].read()
    assert stored.decode("utf-8") == _export(api, **query)["body"]
    assert out["bytes"] == len(stored)


@mock_aws
def test_export_empty_day_gives_header_only(monkeypatch):
    api, _ = _backend(monkeypatch)
    _put_capture("2026-11-24", "10:00:00", 2)
    out = json.loads(_export(api, link="1", date="2026-11-20")["body"])
    assert out["rows"] == 0 and out["filename"] == "cv-output_2026-11-20.csv"
    assert _export(api, date="2026-11-20")["body"] == "\ufeff" + ",".join(common.CV_OUTPUT_COLUMNS) + "\n"


@mock_aws
def test_export_rejects_bad_ranges(monkeypatch):
    api, _ = _backend(monkeypatch)

    def error(**query):
        resp = _export(api, **query)
        return resp["statusCode"], json.loads(resp["body"])["error"]

    assert error(**{"from": "2026-11-25", "to": "2026-11-24"}) == (400, "INVALID_RANGE")
    assert error(**{"from": "2026-11-01", "to": "2026-11-26"}) == (400, "RANGE_TOO_LONG")
    assert error(**{"from": "26/11/2026"}) == (400, "INVALID_DATE")
    assert error(date="2026-02-30") == (400, "INVALID_DATE")
    assert _export(api, **{"from": "2026-11-20", "to": "2026-11-26"})["statusCode"] == 200  # exactly 7 days


@mock_aws
def test_export_capture_log_link(monkeypatch):
    api, _ = _backend(monkeypatch)
    _put_capture("2026-11-24", "10:00:00", 2)
    out = json.loads(_export(api, kind="capture-log", link="1", date="2026-11-24")["body"])
    assert (out["filename"], out["rows"]) == ("capture-log_2026-11-24.csv", 1)
    header = _export(api, kind="capture-log", date="2026-11-24")["body"].lstrip("\ufeff").splitlines()[0]
    assert header.split(",") == common.CAPTURE_LOG_COLUMNS


@mock_aws
def test_export_scan_is_filtered_and_projected(monkeypatch):
    api, _ = _backend(monkeypatch)
    seen = {}
    real = api._scan_all
    monkeypatch.setattr(api, "_scan_all", lambda table, **kw: seen.update(kw) or real(table, **kw))
    _export(api, date="2026-11-24")
    assert seen["ProjectionExpression"] == "camera_id, capture_timestamp, rows_json" and "FilterExpression" in seen
    seen.clear()
    _export(api, kind="capture-log")
    assert seen["ProjectionExpression"] == "camera_id, capture_timestamp, log_json" and "FilterExpression" not in seen


# --- Products for the Dashboard's per-product table (plan 2026-11-27-website-optimization-batch2, Task 1) ---


@mock_aws
def test_products_mark_the_shelf_plan_and_stock_status(monkeypatch: pytest.MonkeyPatch):
    api, ingest = _backend(monkeypatch)
    _shelf_plan(expected=(CHEESE, HOT, TH_MERGED))
    _ingest(ingest, "CAM-S01-A", "140010", [("cheese145", 5), ("hot160", 2), ("original145", 4)])
    items = {p["sku_id"]: p for p in _call(api, "GET", "/v1/products", groups="datagent")[1]["items"]}
    assert (items[CHEESE]["in_shelf_plan"], items[CHEESE]["stock_status"]) == (True, "IN_STOCK")
    assert (items[HOT]["in_shelf_plan"], items[HOT]["stock_status"]) == (True, "LOW")
    assert (items[TH_MERGED]["in_shelf_plan"], items[TH_MERGED]["stock_status"]) == (True, "OOS")  # never seen
    original = items["Slide Original 145g"]
    assert (original["in_shelf_plan"], original["stock_status"]) == (False, None)


@mock_aws
def test_products_carry_the_newest_frame_with_each_products_boxes(monkeypatch: pytest.MonkeyPatch):
    api, ingest = _backend(monkeypatch)
    _ingest(ingest, "CAM-S01-A", "140010", [("original145", 1)], with_frame=True)
    _ingest(ingest, "CAM-S01-A", "140510", [("cheese145", 2), ("hot160", 1)], with_frame=True)
    body = _call(api, "GET", "/v1/products", groups="datagent")[1]
    assert body["as_of"] == "2026-11-21T14:05:10+07:00"
    (frame,) = body["frames"]
    assert (frame["camera_id"], frame["capture_id"]) == ("CAM-S01-A", "CAP-S01-20261121-140510")
    assert (frame["store_id"], frame["capture_timestamp"]) == ("DEMO-S01", "2026-11-21T14:05:10+07:00")
    assert "CAM-S01-A_20261121_140510.jpg" in frame["frame_presigned_url"]
    assert [(p["sku_id"], p["boxes"]) for p in frame["products"]] == [
        (CHEESE, [[10, 20, 50, 80], [70, 20, 50, 80]]),
        (HOT, [[10, 20, 50, 80]]),
    ]
    assert frame["products"][0]["sku_name"]


@mock_aws
def test_products_frame_without_a_stored_image_has_no_link(monkeypatch: pytest.MonkeyPatch):
    api, ingest = _backend(monkeypatch)
    empty = _call(api, "GET", "/v1/products", groups="datagent")[1]
    assert (empty["frames"], empty["as_of"]) == ([], None)
    _ingest(ingest, "CAM-S01-A", "140510", [("cheese145", 2)])
    (frame,) = _call(api, "GET", "/v1/products", groups="datagent")[1]["frames"]
    assert frame["frame_presigned_url"] is None and len(frame["products"]) == 1


@mock_aws
def test_products_read_nothing_extra_for_a_saved_plan(monkeypatch: pytest.MonkeyPatch):
    api, _ = _backend(monkeypatch)
    _shelf_plan(expected=(CHEESE,))
    monkeypatch.setattr(api, "_suggested_skus", lambda *a, **k: pytest.fail("a saved plan needs no suggestion"))
    assert _call(api, "GET", "/v1/products", groups="datagent")[0] == 200


# --- The product's boxes in an event's two photos (plan 2026-11-27-website-optimization-batch2, Task 8) ---


@mock_aws
def test_an_event_keeps_the_products_boxes_in_its_two_photos(monkeypatch: pytest.MonkeyPatch):
    api, ingest = _backend(monkeypatch)
    _at(api, monkeypatch, "2026-11-21T14:30:00+07:00")
    _shelf_plan()
    _framed_cheese_then_empty(ingest)
    _tick(ingest)
    event = from_plain(_oos_event())
    five = [[10 + 60 * k, 20, 50, 80] for k in range(5)]
    assert (event["boxes_before"], event["boxes_after"]) == (five, [])  # the cheese was there, then it was not
    query = {"store_id": "DEMO-S01", "event_key": OOS_KEY}
    body = _call(api, "GET", "/v1/shelf-events/photos", groups="datagent", query=query)[1]
    assert (body["before_boxes"], body["after_boxes"]) == (five, [])
    assert body["before_url"] and body["after_url"]
    # a recompute keeps them with the photo keys, without asking S3 again
    _shelf_plan(expected=(CHEESE, HOT), shelf_recompute_requested_at="2026-11-21T14:22:30+07:00")
    s3_calls = _s3_calls(monkeypatch, ingest)
    _tick(ingest)
    assert s3_calls == []
    again = from_plain(_oos_event())
    assert (again["boxes_before"], again["boxes_after"]) == (five, [])


def from_plain(item: dict) -> dict:
    """A DynamoDB item with its Decimals as ints, so lists of boxes compare with plain lists."""
    return json.loads(json.dumps(item, default=lambda d: int(d) if d == int(d) else float(d)))


# --- Names for the Model page (plan 2026-11-27-website-optimization-batch3, Task 1) ---


@mock_aws
def test_model_summary_names_every_model_label(monkeypatch: pytest.MonkeyPatch):
    api, _ = _backend(monkeypatch)
    names = _call(api, "GET", "/v1/model/summary", query={"days": "0"})[1]["sku_names"]
    assert names["TMP-MLK-TH-01"] == TH_OLD  # a label whose own row no longer shows in /products
    assert names["cheese145"] == CHEESE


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


def _candidate(hhmmss: str, version: str = "v2", boxes: int = 3, camera_id: str = "CAM-S01-A") -> dict:
    return {
        "camera_id": camera_id,
        "capture_id": f"CAP-S01-20261121-{hhmmss}",
        "capture_timestamp": f"2026-11-21T{hhmmss[:2]}:{hhmmss[2:4]}:{hhmmss[4:6]}+07:00",
        "candidate_version": version,
        "processing_time_ms": 300,
        "detections": [{"sku_id": "hot160", "conf": 0.9, "box": [10 + 60 * k, 20, 50, 80]} for k in range(boxes)],
    }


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


# --- frames that show the boxes of both versions, and comparison frames ------------------------------------------

PRIVATE = {"src", "live_sku", "cand_sku"}


def _parallel_candidate(version: str = "v2", status: str = "parallel", camera_id: str = "CAM-S01-A") -> None:
    table = _table("test-model-versions")
    table.put_item(Item={"camera_id": camera_id, "version_id": "#state", "live": "v1", "candidate": version})
    table.put_item(Item={"camera_id": camera_id, "version_id": version, "status": status, "kind": "rules"})


def _both_read(ingest, hhmmss: str, live_units: int = 2, candidate_boxes: int = 3, version: str = "v2") -> None:
    """One stored capture of 21/11 that the live release and the candidate have both read: the live release found
    live_units Hot cans side by side, the candidate found candidate_boxes of them in the same places."""
    _ingest(ingest, "CAM-S01-A", hhmmss, [("hot160", live_units)], with_frame=True)
    ddb = boto3.resource("dynamodb", region_name="ap-southeast-1")
    assert (
        ingest.ingest_candidate(_candidate(hhmmss, version=version, boxes=candidate_boxes), ddb)["status"] == "stored"
    )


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


# --- model versions on the Model page: the verdict of a parallel run and the requests a team admin may make --------

DETECTOR_CRITERIA = {"min_days": 3, "min_frames": 30, "min_diff_boxes": 0, "alpha": 0.05, "max_sku_drop": 0.05}
EASY_CRITERIA = {**DETECTOR_CRITERIA, "min_days": 1, "min_frames": 1}
REQUEST = "/v1/model/versions/request"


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
    put_live = {"camera_id": "CAM-S01-A", "action": "put_live", "version_id": "v2"}
    assert _call(api, "POST", REQUEST, groups="team_admin", body=put_live)[0] == 409
    discard = {"camera_id": "CAM-S01-A", "action": "discard", "version_id": "v2"}
    assert _call(api, "POST", REQUEST, groups="team_admin", body=discard)[0] == 202
    assert _state_row()["request"]["action"] == "discard"


@mock_aws
def test_roll_back_needs_an_earlier_version(monkeypatch: pytest.MonkeyPatch):
    api, _ingest_module = _backend(monkeypatch)
    _versions_seed()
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


@mock_aws
def test_a_request_about_something_unknown_is_refused(monkeypatch: pytest.MonkeyPatch):
    api, _ingest_module = _backend(monkeypatch)
    _versions_seed()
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
    real_scan = api._scan_all

    def never_the_audits(table, **kwargs):
        assert table.name != "test-audits", "the audits table grows for good: it is read by key, not scanned"
        return real_scan(table, **kwargs)

    monkeypatch.setattr(api, "_scan_all", never_the_audits)
    status, body = _call(api, "GET", "/v1/model/versions")
    assert status == 200
    tally = body["cameras"][0]["candidate"]["tally"]
    assert (tally["frames"], tally["cand_wins"]) == (6, 6)


@mock_aws
def test_a_request_to_put_live_a_row_left_behind_is_refused(monkeypatch: pytest.MonkeyPatch):
    api, _ingest_module = _backend(monkeypatch)
    _versions_seed(EASY_CRITERIA)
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


# --- Answer keys and check sheets (operations-loop design 5.4) --------------------------------------------------

ANN, BINH, ADMIN = "ann@team.vn", "binh@client.vn", "admin@team.vn"
TWO_BOXES = [
    {"box_id": 1, "sku_id": "hot160", "conf": 0.9, "box": [10, 20, 50, 80]},
    {"box_id": 2, "sku_id": "cheese145", "conf": 0.9, "box": [70, 20, 50, 80]},
]
BOTH_RIGHT = {
    "verdicts": [{"box_id": 1, "verdict": "correct"}, {"box_id": 2, "verdict": "correct"}],
    "missed": [],
    "misses_checked": True,
}
KEY_ANSWERS = {
    "verdicts": [
        {"box_id": 1, "verdict": "correct"},
        {"box_id": 2, "verdict": "wrong_sku", "true_sku_id": "original145"},
    ],
    "missed": [{"sku_id": "hot160", "x": 900, "y": 500}],
    "misses_checked": True,
}


def _frame_to_label(hour: int, kind: str = "TRN", day: str = "21") -> str:
    """A pending frame of DEMO-S01's camera A with two boxes; returns its audit id."""
    audit_id = f"{kind}-CAM-S01-A-202611{day}-{hour:02d}"
    _table("test-audits").put_item(
        Item={
            "store_id": "DEMO-S01",
            "audit_id": audit_id,
            "purpose": "scoring" if kind == "AUD" else "training",
            "camera_id": "CAM-S01-A",
            "capture_id": f"CAP-S01-202611{day}-{hour:02d}0700",
            "capture_timestamp": f"2026-11-{day}T{hour:02d}:07:00+07:00",
            "image_key": f"audits/frames/CAM-S01-A/2026-11-{day}/f{hour:02d}.jpg",
            "model_version": "v3",
            "pipeline": "long",
            "display_visible": True,
            "status": "pending",
            "sampled_at": f"2026-11-{day}T{hour:02d}:59:00+07:00",
            "ai_boxes_json": json.dumps(TWO_BOXES),
            "verdicts_json": "[]",
            "missed_json": "[]",
        }
    )
    return audit_id


def _label(api, audit_id: str, email: str, body: dict = BOTH_RIGHT, groups: str = "field_team") -> tuple[int, dict]:
    return _call(api, "PUT", f"/v1/model/audits/{audit_id}", groups=groups, body=body, email=email)


def _answer_key(api, hour: int = 8, by: str = ADMIN) -> str:
    """A training frame the admin labelled with KEY_ANSWERS and marked as an answer key; returns its audit id."""
    key_id = _frame_to_label(hour)
    assert _label(api, key_id, by, KEY_ANSWERS, groups="team_admin")[0] == 200
    status, out = _call(
        api, "PUT", f"/v1/model/audits/{key_id}/answer-key", groups="team_admin", body={"on": True}, email=by
    )
    assert (status, out) == (200, {"audit_id": key_id, "answer_key": True})
    return key_id


def _nine_frames(api, email: str, groups: str = "field_team") -> None:
    for hour in range(10, 19):
        frame_id = f"TRN-CAM-S01-A-20261121-{hour:02d}"
        if frame_id not in _audits():
            _frame_to_label(hour)
        assert _label(api, frame_id, email, groups=groups)[0] == 200


def _sheets() -> list[dict]:
    return [a for a in _audits().values() if a["audit_id"].startswith("CHK-")]


def _pending(api, email: str) -> dict:
    status, out = _call(api, "GET", "/v1/model/audits", query={"status": "pending", "days": "0"}, email=email)
    assert status == 200
    return out


@mock_aws
def test_an_admin_marks_a_frame_as_answer_key_and_the_key_keeps_its_answers(monkeypatch: pytest.MonkeyPatch):
    api, _ = _backend(monkeypatch)
    key_id = _answer_key(api)
    row = _audits()[key_id]
    assert (row["answer_key"], row["answer_key_by"]) == (True, ADMIN) and row["answer_key_at"]
    # blind flavours (spec 2026-11-28): the Wrong SKU on the nameless cheese145 box is stored marked blind
    key_verdicts = [KEY_ANSWERS["verdicts"][0], {**KEY_ANSWERS["verdicts"][1], "blind": True}]
    assert json.loads(row["key_verdicts_json"]) == key_verdicts
    assert json.loads(row["key_missed_json"]) == KEY_ANSWERS["missed"]
    assert _label(api, key_id, ANN)[0] == 200  # someone labels the frame again, differently
    row = _audits()[key_id]
    assert json.loads(row["verdicts_json"]) == BOTH_RIGHT["verdicts"]
    assert json.loads(row["key_verdicts_json"]) == key_verdicts
    status, out = _call(
        api, "PUT", f"/v1/model/audits/{key_id}/answer-key", groups="team_admin", body={"on": False}, email=ADMIN
    )
    assert (status, out) == (200, {"audit_id": key_id, "answer_key": False})
    row = _audits()[key_id]
    assert not {"answer_key", "answer_key_by", "answer_key_at", "key_verdicts_json", "key_missed_json"} & set(row)


@mock_aws
def test_only_an_admin_marks_an_answer_key(monkeypatch: pytest.MonkeyPatch):
    api, _ = _backend(monkeypatch)
    frame_id = _frame_to_label(8)
    assert _label(api, frame_id, ANN)[0] == 200
    for groups in ("field_team", "datagent"):
        status, _ = _call(
            api, "PUT", f"/v1/model/audits/{frame_id}/answer-key", groups=groups, body={"on": True}, email=ANN
        )
        assert status == 403
    assert "answer_key" not in _audits()[frame_id]


@mock_aws
def test_a_pending_frame_cannot_be_an_answer_key(monkeypatch: pytest.MonkeyPatch):
    api, _ = _backend(monkeypatch)
    frame_id = _frame_to_label(8)
    status, out = _call(
        api, "PUT", f"/v1/model/audits/{frame_id}/answer-key", groups="team_admin", body={"on": True}, email=ADMIN
    )
    assert (status, out["error"], out["message"]) == (
        400,
        "NOT_A_KEY_FRAME",
        "Only a labelled frame can be an answer key.",
    )
    assert _call(api, "PUT", "/v1/model/audits/TRN-NOPE/answer-key", groups="team_admin", body={"on": True})[0] == 404


@mock_aws
def test_the_tenth_frame_is_a_check_only_in_my_queue(monkeypatch: pytest.MonkeyPatch):
    api, _ = _backend(monkeypatch)
    key_id = _answer_key(api)
    for hour in range(10, 18):
        assert _label(api, _frame_to_label(hour), ANN)[0] == 200
    assert _sheets() == []  # eight frames: not yet
    assert _label(api, _frame_to_label(18), ANN)[0] == 200
    (sheet,) = _sheets()
    assert (sheet["check_of"], sheet["assigned_to"], sheet["status"]) == (key_id, ANN, "pending")
    mine = _pending(api, ANN)
    assert [(i["audit_id"], i["purpose"], i["n_boxes"]) for i in mine["items"]] == [(sheet["audit_id"], "training", 2)]
    assert mine["counts"]["pending"] == 1
    theirs = _pending(api, BINH)
    assert theirs["items"] == [] and theirs["counts"]["pending"] == 0
    path = f"/v1/model/audits/{sheet['audit_id']}"
    assert _call(api, "GET", path, email=BINH)[0] == 404
    assert _label(api, sheet["audit_id"], BINH)[0] == 404
    assert _call(api, "POST", f"{path}/skip", body={"reason": "blurry"}, email=BINH)[0] == 404
    assert _audits()[sheet["audit_id"]]["status"] == "pending"


@mock_aws
def test_the_browser_never_learns_a_frame_is_a_check(monkeypatch: pytest.MonkeyPatch):
    api, _ = _backend(monkeypatch)
    _answer_key(api)
    _nine_frames(api, ANN)
    (sheet,) = _sheets()
    status, view = _call(api, "GET", f"/v1/model/audits/{sheet['audit_id']}", email=ANN)
    assert status == 200
    assert [b["box_id"] for b in view["ai_boxes"]] == [1, 2] and view["verdicts"] == [] and view["missed"] == []
    assert view["purpose"] == "training" and view["status"] == "pending"
    told = {"check_of", "assigned_to", "answer_key", "answer_key_by", "answer_key_at", "key_verdicts", "key_missed"}
    assert not told & set(view)
    status, saved = _label(api, sheet["audit_id"], ANN)
    assert status == 200 and not told & set(saved)
    assert _pending(api, ANN)["items"] == []  # answered: it left the queue like any frame


@mock_aws
def test_a_labeller_with_no_key_left_gets_no_check_and_the_save_still_works(monkeypatch: pytest.MonkeyPatch):
    api, _ = _backend(monkeypatch)
    _answer_key(api, by=ANN)  # the only key is a frame Ann labelled and marked herself
    _nine_frames(api, ANN, groups="team_admin")
    assert _sheets() == []
    _nine_frames(api, BINH)  # the same key suits someone else
    (sheet,) = _sheets()
    assert sheet["assigned_to"] == BINH


@mock_aws
def test_saving_a_check_leaves_the_key_and_the_model_numbers_alone(monkeypatch: pytest.MonkeyPatch):
    api, _ = _backend(monkeypatch)
    key_id = _answer_key(api)
    scored = _frame_to_label(9, kind="AUD")
    assert _label(api, scored, ADMIN, groups="team_admin")[0] == 200
    _nine_frames(api, ANN)
    (sheet,) = _sheets()
    key_before = _audits()[key_id]
    _, summary_before = _call(api, "GET", "/v1/model/summary", query={"days": "0"})
    assert summary_before["n_audits"] == 1
    assert _label(api, sheet["audit_id"], ANN)[0] == 200  # Ann calls both boxes right; the key says box 2 is wrong
    rows = _audits()
    assert rows[key_id] == key_before
    done = rows[sheet["audit_id"]]
    assert (done["status"], done["labeled_by"]) == ("done", ANN)
    assert json.loads(done["verdicts_json"]) == BOTH_RIGHT["verdicts"]
    assert _call(api, "GET", "/v1/model/summary", query={"days": "0"})[1] == summary_before
    assert len(_sheets()) == 1  # answering a check is not one of the nine frames towards the next


@mock_aws
def test_a_check_cannot_be_made_an_answer_key(monkeypatch: pytest.MonkeyPatch):
    api, _ = _backend(monkeypatch)
    _answer_key(api)
    second_admin = "lead@team.vn"
    _nine_frames(api, second_admin, groups="team_admin")
    (sheet,) = _sheets()
    assert _label(api, sheet["audit_id"], second_admin, groups="team_admin")[0] == 200
    status, out = _call(
        api,
        "PUT",
        f"/v1/model/audits/{sheet['audit_id']}/answer-key",
        groups="team_admin",
        body={"on": True},
        email=second_admin,
    )
    assert (status, out["error"], out["message"]) == (400, "NOT_A_KEY_FRAME", "This frame cannot be an answer key.")


def _labellers(api, groups: str = "team_admin", email: str = ADMIN) -> tuple[int, dict]:
    return _call(api, "GET", "/v1/model/labellers", groups=groups, email=email)


@mock_aws
def test_only_an_admin_sees_the_agreement(monkeypatch: pytest.MonkeyPatch):
    api, _ = _backend(monkeypatch)
    _answer_key(api)
    for groups in ("field_team", "datagent"):
        status, out = _labellers(api, groups=groups, email=ANN)
        assert status == 403 and "rows" not in out
    status, out = _labellers(api)
    assert (status, out["rows"], out["check_every"]) == (200, [], 10)


@mock_aws
def test_a_labeller_who_follows_the_models_wrong_name_scores_lower(monkeypatch: pytest.MonkeyPatch):
    api, _ = _backend(monkeypatch)
    key_id = _answer_key(api)
    _nine_frames(api, ANN)
    (sheet,) = _sheets()
    _, before = _labellers(api)
    assert before["rows"] == []  # the sheet waits: nothing to measure yet
    assert [(k["audit_id"], k["answer_key_by"], k["sheets_done"], k["sheets_pending"]) for k in before["keys"]] == [
        (key_id, ADMIN, 0, 1)
    ]
    assert _label(api, sheet["audit_id"], ANN)[0] == 200  # both boxes "right", no missed unit marked
    _, out = _labellers(api)
    (row,) = out["rows"]
    # the key: box 1 right, box 2 is Original, one Hot can missed. Ann agrees on box 1 only: 1 of 3 units
    assert (row["labeller"], row["frames"], row["units"], row["agree"]) == (ANN, 1, 3, 1)
    assert row["agreement"] == pytest.approx(1 / 3) and re.fullmatch(r"\d{4}-W\d{2}", row["week"])
    assert [(k["sheets_done"], k["sheets_pending"]) for k in out["keys"]] == [(1, 0)]


@mock_aws
def test_agreement_is_measured_against_the_key_as_it_was_marked(monkeypatch: pytest.MonkeyPatch):
    api, _ = _backend(monkeypatch)
    key_id = _answer_key(api)
    _nine_frames(api, ANN)
    (sheet,) = _sheets()
    assert _label(api, sheet["audit_id"], ANN, KEY_ANSWERS)[0] == 200  # the very answers of the key
    assert _label(api, key_id, BINH)[0] == 200  # later someone labels the key frame again, another way
    (row,) = _labellers(api)[1]["rows"]
    assert (row["labeller"], row["units"], row["agree"], row["agreement"]) == (ANN, 3, 3, 1.0)


@mock_aws
def test_a_sheet_of_a_frame_that_is_no_longer_a_key_is_not_measured(monkeypatch: pytest.MonkeyPatch):
    api, _ = _backend(monkeypatch)
    key_id = _answer_key(api)
    _nine_frames(api, ANN)
    (sheet,) = _sheets()
    assert _label(api, sheet["audit_id"], ANN)[0] == 200
    off = _call(
        api, "PUT", f"/v1/model/audits/{key_id}/answer-key", groups="team_admin", body={"on": False}, email=ADMIN
    )
    assert off[0] == 200
    assert _labellers(api)[1] == {"rows": [], "keys": [], "check_every": 10, "without_key": [ADMIN, ANN]}


# --- "Your labels" on the Model page: what a labeller did, and whether a live version was trained with it -------


def _my_labels(api, email: str, groups: str = "field_team") -> tuple[int, dict]:
    return _call(api, "GET", "/v1/model/my-labels", groups=groups, email=email)


@mock_aws
def test_my_labels_counts_only_my_frames_and_never_a_check(monkeypatch: pytest.MonkeyPatch):
    api, _ = _backend(monkeypatch)
    _answer_key(api)  # the admin: one training frame, two boxes, one missed unit
    assert _label(api, _frame_to_label(9, kind="AUD"), ANN, KEY_ANSWERS)[0] == 200  # Ann: one scoring frame
    _nine_frames(api, ANN)  # Ann: nine training frames of two boxes, no missed unit
    (sheet,) = _sheets()
    assert _label(api, sheet["audit_id"], ANN, KEY_ANSWERS)[0] == 200  # her check: two boxes and a mark, not counted
    status, out = _my_labels(api, ANN)
    assert status == 200
    assert out == {
        "teaching": {"frames": 9, "boxes": 18, "missed": 0},
        "scoring": {"frames": 1, "boxes": 2, "missed": 1},
        "in_live_version": None,
    }
    assert _my_labels(api, ADMIN, groups="team_admin")[1]["teaching"] == {"frames": 1, "boxes": 2, "missed": 1}
    zero = {"frames": 0, "boxes": 0, "missed": 0}
    assert _my_labels(api, BINH)[1] == {"teaching": zero, "scoring": zero, "in_live_version": None}


def _system_closed(audit_id: str, verdicts: list[dict], missed: list[dict]) -> None:
    """Turns a pending frame into one the system closed: done, labelled by "keep", never looked at by a person."""
    _table("test-audits").update_item(
        Key={"store_id": "DEMO-S01", "audit_id": audit_id},
        UpdateExpression="SET #s = :done, labeled_by = :by, labeled_at = :at, keep_closed = :t, "
        "verdicts_json = :v, missed_json = :m",
        ExpressionAttributeNames={"#s": "status"},
        ExpressionAttributeValues={
            ":done": "done",
            ":by": "keep",
            ":at": "2026-11-21T09:00:00+07:00",
            ":t": True,
            ":v": json.dumps(verdicts),
            ":m": json.dumps(missed),
        },
    )


SOURCE = "TRN-CAM-S01-A-20261121-08#1"
KEPT_KEY_ANSWERS = {
    "verdicts": [{**v, "kept_from": SOURCE} for v in KEY_ANSWERS["verdicts"]],
    "missed": [{**m, "kept_from": SOURCE} for m in KEY_ANSWERS["missed"]],
}


@mock_aws
def test_my_labels_count_only_answers_i_gave(monkeypatch: pytest.MonkeyPatch):
    api, _ = _backend(monkeypatch)
    frame = _frame_to_label(10)
    mine = [{"box_id": 1, "verdict": "correct"}, {"box_id": 2, "verdict": "correct", "kept_from": SOURCE}]
    marks = [
        {"sku_id": "hot160", "x": 900, "y": 500},
        {"sku_id": "hot160", "x": 100, "y": 200, "kept_from": SOURCE},
        {"sku_id": "hot160", "x": 300, "y": 200, "kept_from": SOURCE},
    ]
    _table("test-audits").update_item(
        Key={"store_id": "DEMO-S01", "audit_id": frame},
        UpdateExpression="SET #s = :done, labeled_by = :by, verdicts_json = :v, missed_json = :m",
        ExpressionAttributeNames={"#s": "status"},
        ExpressionAttributeValues={":done": "done", ":by": ANN, ":v": json.dumps(mine), ":m": json.dumps(marks)},
    )
    zero = {"frames": 0, "boxes": 0, "missed": 0}
    assert _my_labels(api, ANN)[1]["teaching"] == {"frames": 1, "boxes": 1, "missed": 1}
    assert _my_labels(api, ANN)[1]["scoring"] == zero


@mock_aws
def test_the_system_is_not_a_labeller_on_the_website(monkeypatch: pytest.MonkeyPatch):
    api, _ = _backend(monkeypatch)
    assert _label(api, _frame_to_label(9), ANN)[0] == 200
    closed = _frame_to_label(10)
    _system_closed(closed, KEPT_KEY_ANSWERS["verdicts"], KEPT_KEY_ANSWERS["missed"])
    zero = {"frames": 0, "boxes": 0, "missed": 0}
    assert _my_labels(api, "keep")[1] == {"teaching": zero, "scoring": zero, "in_live_version": None}
    assert _my_labels(api, ANN)[1]["teaching"] == {"frames": 1, "boxes": 2, "missed": 0}
    assert _labellers(api)[1]["without_key"] == [ANN]  # "keep" is no labeller whose checks have stopped


@mock_aws
def test_the_summary_route_reports_how_much_was_kept(monkeypatch: pytest.MonkeyPatch):
    api, _ = _backend(monkeypatch)
    by_person = _frame_to_label(9, kind="AUD")
    assert _label(api, by_person, ANN, KEY_ANSWERS)[0] == 200
    status, alone = _call(api, "GET", "/v1/model/summary", query={"days": "0"})
    assert status == 200 and alone["kept"] == {"answers": 3, "kept": 0}
    by_system = _frame_to_label(10, kind="AUD")
    _system_closed(by_system, KEPT_KEY_ANSWERS["verdicts"], KEPT_KEY_ANSWERS["missed"])
    status, both = _call(api, "GET", "/v1/model/summary", query={"days": "0"})
    assert status == 200 and both["n_audits"] == 2
    assert both["kept"] == {"answers": 6, "kept": 3}
    kpis, one = both["kpis"], alone["kpis"]
    assert kpis["overall_identification_accuracy"]["n"] == 2 * one["overall_identification_accuracy"]["n"]  # names
    for name in ("unit_count_mae", "missed_sku_rate", "exact_match_rate"):  # counts: the frame a person opened
        assert kpis[name]["n"] == one[name]["n"] > 0, name
    assert both["presence"]["agree"]["n"] == alone["presence"]["agree"]["n"]
    assert "kept_from" not in json.dumps(both)


@mock_aws
def test_the_scored_view_keeps_what_scoring_needs(monkeypatch: pytest.MonkeyPatch):
    api, _ = _backend(monkeypatch)
    verdicts = [
        {"box_id": 1, "verdict": "correct", "kept_from": SOURCE},
        {"box_id": 2, "verdict": "wrong_sku", "true_sku_id": "original145", "kept_from": SOURCE},
    ]
    row = {
        "audit_id": "AUD-CAM-S01-A-20261121-09",
        "store_id": "DEMO-S01",
        "status": "done",
        "labeled_by": "keep",
        "keep_closed": True,
        "ai_boxes_json": json.dumps(TWO_BOXES),
        "verdicts_json": json.dumps(verdicts),
        "missed_json": json.dumps([{"sku_id": "hot160", "x": 900, "y": 500, "kept_from": SOURCE}]),
    }
    plain = api._scored_view(row)
    assert plain["keep_closed"] is True
    assert [v["kept_from"] for v in plain["verdicts"]] == [SOURCE, SOURCE] and plain["missed"][0]["kept_from"] == SOURCE
    # a frame that shows two releases is split first: the live release's side keeps both too
    both_drew = [{**b, "src": "both", "live_sku": b["sku_id"], "cand_sku": b["sku_id"]} for b in TWO_BOXES]
    live = api._scored_view({**row, "candidate_version": "v4", "ai_boxes_json": json.dumps(both_drew)})
    assert live["keep_closed"] is True
    assert [v["kept_from"] for v in live["verdicts"]] == [SOURCE, SOURCE] and live["missed"][0]["kept_from"] == SOURCE


@mock_aws
def test_my_labels_name_the_live_version_once_it_was_trained_with_labels(monkeypatch: pytest.MonkeyPatch):
    api, _ = _backend(monkeypatch)
    versions = _table("test-model-versions")
    versions.put_item(Item={"camera_id": "CAM-S01-A", "version_id": "#state", "live": "slide-v4", "previous": "v3"})
    live = {
        "camera_id": "CAM-S01-A",
        "version_id": "slide-v4",
        "status": "live",
        "created_at": "2026-12-08T10:00:00+07:00",
    }
    versions.put_item(Item=live)
    assert _label(api, _frame_to_label(10), ANN)[0] == 200
    assert _my_labels(api, ANN)[1]["in_live_version"] is None  # live, but not trained with people's labels
    versions.put_item(Item={**live, "decided_at": "2026-12-10T09:00:00+07:00", "label_frames": 60, "labellers": 3})
    assert _my_labels(api, ANN)[1]["in_live_version"] == {
        "version_id": "slide-v4",
        "live_since": "2026-12-10T09:00:00+07:00",
        "label_frames": 60,
    }


@mock_aws
def test_a_viewer_has_no_labels_route(monkeypatch: pytest.MonkeyPatch):
    api, _ = _backend(monkeypatch)
    assert _my_labels(api, "viewer@client.vn", groups="datagent")[0] == 403


# --- Review fixes: a check must read like any frame, and the admin must be told when checks stop ----------------


@mock_aws
def test_what_sets_a_sampled_frame_apart_from_a_check_is_not_sent_to_the_browser(monkeypatch: pytest.MonkeyPatch):
    """Every training frame the hourly rule makes carries picked_by; a check sheet never does."""
    api, ingest = _backend(monkeypatch)
    _two_frames_at_14(ingest)
    ingest.lambda_handler({"action": "sample_audits", "hour": "20261121-14"})
    assert _audits()[TRN_14]["picked_by"] == "random"
    status, view = _call(api, "GET", f"/v1/model/audits/{TRN_14}", email=ANN)
    assert status == 200 and not {"picked_by", "correction_id"} & set(view)


@mock_aws
def test_a_check_joins_the_queue_as_its_newest_frame_not_as_its_oldest(monkeypatch: pytest.MonkeyPatch):
    api, _ = _backend(monkeypatch)
    _answer_key(api)  # the key's frame was taken at 08:07, before every frame Ann labels
    _nine_frames(api, ANN)
    waiting = [_frame_to_label(19), _frame_to_label(20)]
    (sheet,) = _sheets()
    items = {i["audit_id"]: i for i in _pending(api, ANN)["items"]}
    assert set(items) == {sheet["audit_id"], *waiting}
    assert items[sheet["audit_id"]]["capture_timestamp"] < min(items[w]["capture_timestamp"] for w in waiting)
    # queue_at is when the frame entered the queue: the order the labeller gets frames in
    assert items[waiting[0]]["queue_at"] == "2026-11-21T19:59:00+07:00"
    assert items[sheet["audit_id"]]["queue_at"] > max(items[w]["queue_at"] for w in waiting)


@mock_aws
def test_a_check_of_a_scoring_frame_reads_as_one_and_is_never_scored(monkeypatch: pytest.MonkeyPatch):
    api, _ = _backend(monkeypatch)
    key_id = _frame_to_label(9, kind="AUD")
    assert _label(api, key_id, ADMIN, KEY_ANSWERS, groups="team_admin")[0] == 200
    on = _call(api, "PUT", f"/v1/model/audits/{key_id}/answer-key", groups="team_admin", body={"on": True}, email=ADMIN)
    assert on[0] == 200
    _nine_frames(api, ANN)
    (sheet,) = _sheets()
    (item,) = _pending(api, ANN)["items"]
    assert (item["audit_id"], item["purpose"]) == (sheet["audit_id"], "scoring")
    _, before = _call(api, "GET", "/v1/model/summary", query={"days": "0"})
    assert before["n_audits"] == 1
    assert _label(api, sheet["audit_id"], ANN)[0] == 200  # Ann's answers differ from the key's
    assert _call(api, "GET", "/v1/model/summary", query={"days": "0"})[1] == before


@mock_aws
def test_the_check_is_made_from_the_newest_key_that_suits(monkeypatch: pytest.MonkeyPatch):
    api, _ = _backend(monkeypatch)
    _answer_key(api, hour=7)
    newest = _answer_key(api, hour=9)
    _answer_key(api, hour=8)
    _nine_frames(api, ANN)
    (sheet,) = _sheets()
    assert sheet["check_of"] == newest


@mock_aws
def test_the_admin_is_told_who_has_no_answer_key_left(monkeypatch: pytest.MonkeyPatch):
    api, _ = _backend(monkeypatch)
    _answer_key(api)
    assert _labellers(api)[1]["without_key"] == [ADMIN]  # the admin cannot be checked on a key they made
    assert _label(api, _frame_to_label(19), BINH)[0] == 200
    assert _labellers(api)[1]["without_key"] == [ADMIN]  # Binh can still be given the key
    _nine_frames(api, ANN)
    assert len(_sheets()) == 1  # Ann got the only key: none is left for her next check
    assert _labellers(api)[1]["without_key"] == [ADMIN, ANN]


# --- Products in frame keep the numbers going; nothing is counted down after a move or while not in view ---


def _hot_row() -> dict:
    return _table("test-latest-stock").get_item(Key={"store_id": "DEMO-S01", "sku_id": HOT})["Item"]


def _cheese_and_hot_at_the_old_place(ingest) -> None:
    both = [("cheese145", 5), ("hot160", 3)]
    _seen(ingest, "140010", OLD_PLACE, both)
    _seen(ingest, "140510", OLD_PLACE, both)


def _moved_and_ticked(ingest) -> None:
    """The tick knows the old place, the display moves, and the next tick finds Hot not in view at the new place."""
    _cheese_and_hot_at_the_old_place(ingest)
    _tick(ingest, now="2026-11-21T14:12:00+07:00")
    _seen(ingest, "141010", NEW_PLACE, [("cheese145", 5)])
    _seen(ingest, "141510", NEW_PLACE, [("cheese145", 5)])
    _tick(ingest, now="2026-11-21T14:22:00+07:00")


@mock_aws
def test_a_capture_with_products_away_from_the_zone_updates_the_shelf_numbers(monkeypatch: pytest.MonkeyPatch):
    api, ingest = _backend(monkeypatch)
    _seen(ingest, "140010", NEW_PLACE, [("cheese145", 5)])  # the zone check fails, five sure boxes elsewhere
    assert _units(api)[CHEESE] == 5
    assert _shelf("display#CAM-S01-A")["visible"] is True


@mock_aws
def test_no_count_down_right_after_a_move(monkeypatch: pytest.MonkeyPatch):
    api, ingest = _backend(monkeypatch)
    _shelf_plan(expected=(CHEESE, HOT))
    _cheese_and_hot_at_the_old_place(ingest)
    _tick(ingest, now="2026-11-21T14:12:00+07:00")  # the state knows the old place
    _seen(ingest, "141010", NEW_PLACE, [("cheese145", 5)])  # moved, and the next tick has not seen it yet
    assert _hot_row()["recent_counts"] == [3, 3]
    cheese = _table("test-latest-stock").get_item(Key={"store_id": "DEMO-S01", "sku_id": CHEESE})["Item"]
    assert cheese["recent_counts"] == [5, 5, 5]  # what is in view is still counted


@mock_aws
def test_a_product_not_in_view_is_not_counted_down(monkeypatch: pytest.MonkeyPatch):
    api, ingest = _backend(monkeypatch)
    _shelf_plan(expected=(CHEESE, HOT))
    _moved_and_ticked(ingest)  # Hot is not in view, the arrangement is at the new place
    assert _shelf("state")["skus"][HOT]["in_view"] is False
    _seen(ingest, "142010", NEW_PLACE, [("cheese145", 5)])
    assert _hot_row()["recent_counts"] == [3, 3]
    assert _hot_row()["capture_id"] == "CAP-S01-20261121-140510"
    cheese = _table("test-latest-stock").get_item(Key={"store_id": "DEMO-S01", "sku_id": CHEESE})["Item"]
    assert cheese["capture_id"] == "CAP-S01-20261121-142010"  # what is in view is counted


@mock_aws
def test_a_late_capture_from_the_old_place_counts_nothing_down(monkeypatch: pytest.MonkeyPatch):
    api, ingest = _backend(monkeypatch)
    _shelf_plan(expected=(CHEESE, HOT))
    _moved_and_ticked(ingest)  # the arrangement is at the new place
    _seen(ingest, "140830", OLD_PLACE, [("cheese145", 5)])  # a late capture of the old place, without Hot
    assert _hot_row()["recent_counts"] == [3, 3]


@mock_aws
def test_training_frames_come_from_captures_that_see_products_away_from_the_zone(monkeypatch: pytest.MonkeyPatch):
    _, ingest = _backend(monkeypatch)
    five = [("cheese145", 5)]
    for t in ("140700", "141200"):
        _ingest(
            ingest,
            "CAM-S01-A",
            t,
            five,
            detections=_sure_at(NEW_PLACE, five),
            with_frame=True,
            display_visible=False,
        )
    ingest.lambda_handler({"action": "sample_audits", "hour": "20261121-14"})
    a = _audits()
    assert set(a) == {AUDIT_14, TRN_14}


@mock_aws
def test_a_frame_request_for_a_capture_that_sees_products_away_from_the_zone_is_served(monkeypatch: pytest.MonkeyPatch):
    api, ingest = _backend(monkeypatch)
    five = [("hot160", 5)]
    _ingest(
        ingest,
        "CAM-S01-A",
        "130500",
        five,
        detections=_sure_at(NEW_PLACE, five),
        with_frame=True,
        display_visible=False,
    )
    _two_frames_at_14(ingest)
    cid = _correct(api, "CAP-S01-20261121-130500")
    ingest.lambda_handler({"action": "sample_audits", "hour": "20261121-14"})
    trn = _audits()[TRN_14]
    assert (trn["capture_id"], trn["picked_by"], trn["correction_id"]) == ("CAP-S01-20261121-130500", "correction", cid)
    assert _corrections()[cid]["label_request"] == "queued"


# --- Blind flavours (spec 2026-11-28-blind-flavour-labels-design) ---------------------------------------------------

SLIDE = ["cheese145", "hot160", "original145", "sourcream150"]  # the Slide flavours, in product-name order
NO_MISSES = {"missed": [], "misses_checked": True}


@mock_aws
def test_a_slide_box_reaches_the_browser_without_its_name(monkeypatch: pytest.MonkeyPatch):
    api, ingest = _backend(monkeypatch)
    _one_pending_audit(ingest)  # two hot160 boxes
    status, detail = _call(api, "GET", f"/v1/model/audits/{AUDIT_14}")
    assert status == 200
    # the exact keys: none of them carries the model's name
    assert detail["ai_boxes"] == [
        {
            "box_id": 1,
            "sku_id": None,
            "conf": 0.9,
            "box": [10, 20, 50, 80],
            "needs_flavour": True,
            "look_alikes": SLIDE,
        },
        {
            "box_id": 2,
            "sku_id": None,
            "conf": 0.9,
            "box": [70, 20, 50, 80],
            "needs_flavour": True,
            "look_alikes": SLIDE,
        },
    ]
    assert detail["verdicts"] == []


@mock_aws
def test_a_picked_flavour_is_stored_as_right_or_wrong_and_marked_blind(monkeypatch: pytest.MonkeyPatch):
    api, ingest = _backend(monkeypatch)
    _one_pending_audit(ingest)
    picks = [
        {"box_id": 1, "verdict": "wrong_sku", "true_sku_id": "hot160"},
        {"box_id": 2, "verdict": "wrong_sku", "true_sku_id": "original145"},
    ]
    status, saved = _call(api, "PUT", f"/v1/model/audits/{AUDIT_14}", body={"verdicts": picks, **NO_MISSES})
    assert status == 200
    assert json.loads(_audits()[AUDIT_14]["verdicts_json"]) == [
        {"box_id": 1, "verdict": "correct", "blind": True},
        {"box_id": 2, "verdict": "wrong_sku", "true_sku_id": "original145", "blind": True},
    ]
    # opened again, each box shows the flavour that was picked
    assert saved["verdicts"] == [{**picks[0], "blind": True}, {**picks[1], "blind": True}]


@mock_aws
def test_a_skipped_frame_does_not_carry_the_name_either(monkeypatch: pytest.MonkeyPatch):
    api, ingest = _backend(monkeypatch)
    _one_pending_audit(ingest)
    status, skipped = _call(api, "POST", f"/v1/model/audits/{AUDIT_14}/skip", body={"reason": "blocked"})
    assert status == 200 and [b["sku_id"] for b in skipped["ai_boxes"]] == [None, None]


@mock_aws
def test_a_th_box_keeps_its_name(monkeypatch: pytest.MonkeyPatch):
    api, ingest = _backend(monkeypatch)
    _one_pending_audit(ingest, counts=(("TMP-MLK-TH-00", 2),))  # the two TH 180ml are one product since 26/11
    boxes = _call(api, "GET", f"/v1/model/audits/{AUDIT_14}")[1]["ai_boxes"]
    assert [(b["sku_id"], "needs_flavour" in b, "look_alikes" in b) for b in boxes] == [
        ("TMP-MLK-TH-00", False, False)
    ] * 2


@mock_aws
def test_with_blind_flavours_off_the_browser_sees_names_as_before(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("LABEL_BLIND_FLAVOURS", "0")
    api, ingest = _backend(monkeypatch)
    _one_pending_audit(ingest)
    boxes = _call(api, "GET", f"/v1/model/audits/{AUDIT_14}")[1]["ai_boxes"]
    assert [(b["sku_id"], "look_alikes" in b) for b in boxes] == [("hot160", False)] * 2
    answers = [{"box_id": 1, "verdict": "correct"}, {"box_id": 2, "verdict": "wrong_sku", "true_sku_id": "original145"}]
    assert _call(api, "PUT", f"/v1/model/audits/{AUDIT_14}", body={"verdicts": answers, **NO_MISSES})[0] == 200
    assert json.loads(_audits()[AUDIT_14]["verdicts_json"]) == answers


@mock_aws
def test_a_comparison_frame_answered_blind_tallies_as_before(monkeypatch: pytest.MonkeyPatch):
    import compare

    api, ingest = _backend(monkeypatch)
    _parallel_candidate()
    _both_read(ingest, "140700")  # both drew two Hot cans; the candidate also drew a third
    ingest.lambda_handler({"action": "sample_audits", "hour": "20261121-14"})
    boxes = _call(api, "GET", f"/v1/model/audits/{AUDIT_14}")[1]["ai_boxes"]
    assert [(b["sku_id"], b["needs_flavour"], b["look_alikes"]) for b in boxes] == [(None, True, SLIDE)] * 3
    assert all(not PRIVATE & set(b) for b in boxes)
    picks = [
        {"box_id": 1, "verdict": "wrong_sku", "true_sku_id": "hot160"},
        {"box_id": 2, "verdict": "wrong_sku", "true_sku_id": "original145"},
        {"box_id": 3, "verdict": "wrong_sku", "true_sku_id": "hot160"},
    ]
    assert _call(api, "PUT", f"/v1/model/audits/{AUDIT_14}", body={"verdicts": picks, **NO_MISSES})[0] == 200
    item = _audits()[AUDIT_14]
    audit = {
        **item,
        "ai_boxes": json.loads(item["ai_boxes_json"]),
        "verdicts": json.loads(item["verdicts_json"]),
        "missed": json.loads(item["missed_json"]),
    }
    # box 1 both right, box 2 both wrong, box 3 only the candidate drew it and was right
    assert compare.tally([audit], "v2") == {
        "frames": 1,
        "days": 1,
        "cand_wins": 1,
        "live_wins": 0,
        "per_sku": {
            "hot160": {"units": 2, "live_right": 1, "cand_right": 2},
            "original145": {"units": 1, "live_right": 0, "cand_right": 0},
        },
    }


@mock_aws
def test_a_check_sheet_answered_blind_agrees_with_a_key_answered_blind(monkeypatch: pytest.MonkeyPatch):
    import label_agreement

    api, _ = _backend(monkeypatch)
    key_picks = [
        {"box_id": 1, "verdict": "wrong_sku", "true_sku_id": "hot160"},  # box 1 is a hot160 box: Right
        {"box_id": 2, "verdict": "wrong_sku", "true_sku_id": "original145"},  # box 2 is a cheese145 box: wrong
    ]
    key_id = _frame_to_label(8)
    assert _label(api, key_id, ADMIN, {"verdicts": key_picks, **NO_MISSES}, groups="team_admin")[0] == 200
    path = f"/v1/model/audits/{key_id}/answer-key"
    assert _call(api, "PUT", path, groups="team_admin", body={"on": True}, email=ADMIN)[0] == 200
    _nine_frames(api, ANN)
    (sheet,) = _sheets()
    view = _call(api, "GET", f"/v1/model/audits/{sheet['audit_id']}", email=ANN)[1]
    assert [(b["sku_id"], b["needs_flavour"]) for b in view["ai_boxes"]] == [(None, True), (None, True)]
    ann_picks = [key_picks[0], {"box_id": 2, "verdict": "wrong_sku", "true_sku_id": "cheese145"}]
    assert _label(api, sheet["audit_id"], ANN, {"verdicts": ann_picks, **NO_MISSES})[0] == 200
    key, answered = _audits()[key_id], _audits()[sheet["audit_id"]]
    result = label_agreement.compare(
        json.loads(key["key_verdicts_json"]), [], json.loads(answered["verdicts_json"]), []
    )
    assert (result["boxes"], result["boxes_agree"]) == (2, 1)


@mock_aws
def test_the_summary_names_the_group_of_a_missed_can_whose_flavour_is_not_visible(monkeypatch: pytest.MonkeyPatch):
    api, ingest = _backend(monkeypatch)
    _one_pending_audit(ingest)
    body = {
        "verdicts": [
            {"box_id": 1, "verdict": "wrong_sku", "true_sku_id": "hot160"},
            {"box_id": 2, "verdict": "wrong_sku", "true_sku_id": "hot160"},
        ],
        "missed": [{"sku_id": None, "look_alikes": SLIDE_GROUP, "x": 7, "y": 9}],
        "misses_checked": True,
    }
    assert _call(api, "PUT", f"/v1/model/audits/{AUDIT_14}", body=body)[0] == 200
    summary = _call(api, "GET", "/v1/model/summary", query={"days": "0"})[1]
    assert summary["missed_flavour_not_visible"] == [
        {"look_alikes": SLIDE_GROUP, "units": 1, "name": "Slide — flavour not visible"}
    ]


# --- Label studio: one frame, keeping off (plan 2026-12-03-label-studio, Task 6) -------------------------------------

STUDIO_DAY = "2026-12-03"
STUDIO_FRAME = "AUD-CAM-S01-A-20261203-07"
REVIEW = "REV-CAM-S01-A-seg-20261203-001"
HOT_BOX = {"box_id": 1, "sku_id": "hot160", "conf": 0.9, "box": [10, 20, 50, 80]}  # a look-alike: shown without name
TH_BOX = {"box_id": 2, "sku_id": "TMP-MLK-TH-00", "conf": 0.9, "box": [70, 20, 50, 80]}  # no look-alike: name shown
UNNAMED_BOX = {"box_id": 3, "sku_id": None, "conf": 0.4, "box": [130, 20, 50, 80]}
QUESTION_BOX = {"box_id": 4, "sku_id": None, "conf": 0.0, "box": [190, 20, 50, 80], "needs_flavour": True}
STUDIO_KEYS = {"keeping", "boxes", "lost", "marks", "check", "day", "prefill"}
NOTHING_ELSE = {"lost": [], "missed": [], "check": None}


def _studio_frame(audit_id: str, hhmm: str, boxes: list[dict], verdicts: list[dict] | None = None, **fields) -> str:
    """A frame of DEMO-S01 taken on 03/12 at hh:mm, straight into the audits table: pending, with these boxes and
    stored verdicts; `fields` add to or replace the row's fields. Returns its audit id."""
    camera_id = fields.get("camera_id", "CAM-S01-A")
    hhmmss = hhmm.replace(":", "") + "00"
    row = {
        "store_id": "DEMO-S01",
        "audit_id": audit_id,
        "purpose": "scoring" if audit_id.startswith("AUD-") else "training",
        "camera_id": camera_id,
        "capture_id": f"CAP-S01-20261203-{hhmmss}",
        "capture_timestamp": f"{STUDIO_DAY}T{hhmm}:00+07:00",
        "image_key": f"audits/frames/{camera_id}/{STUDIO_DAY}/{hhmmss}.jpg",
        "model_version": "v3",
        "status": "pending",
        "sampled_at": f"{STUDIO_DAY}T{hhmm}:30+07:00",
        "ai_boxes_json": json.dumps(boxes),
        "verdicts_json": json.dumps(verdicts or []),
        "missed_json": "[]",
        **fields,
    }
    _table("test-audits").put_item(Item=row)
    return audit_id


def _review_frame(audit_id: str = REVIEW, hhmm: str = "06:55") -> str:
    """A review frame as the loop pushes it: box 1 a Sour Cream can the machine accepted (a look-alike, stored Right),
    box 2 a "?" can for a person, box 3 a TH pack the machine accepted (no look-alike, stored Right)."""
    boxes = [
        {"box_id": 1, "track_id": "t1", "sku_id": "sourcream150", "conf": 1.0, "box": [10, 20, 50, 80]},
        {**QUESTION_BOX, "box_id": 2, "track_id": "t2", "box": [70, 20, 50, 80], "look_alikes": SLIDE},
        {"box_id": 3, "track_id": "t3", "sku_id": "TMP-MLK-TH-00", "conf": 1.0, "box": [130, 20, 50, 80]},
    ]
    verdicts = [{"box_id": 1, "verdict": "correct"}, {"box_id": 3, "verdict": "correct"}]
    return _studio_frame(audit_id, hhmm, boxes, verdicts, purpose="review", model_version="auto-label")


def _asked(*box_ids: int) -> list[dict]:
    return [{"box_id": i, "state": "ask", "reason": "ask"} for i in box_ids]


def _save(api, audit_id: str, answers: list[dict], email: str = "tester@datagent.io", **body) -> tuple[int, dict]:
    path = f"/v1/label/frames/{audit_id}"
    return _call(api, "PUT", path, body={"answers": answers, **NOTHING_ELSE, **body}, email=email)


def _stored_verdicts(audit_id: str) -> list[dict]:
    return json.loads(_audits()[audit_id]["verdicts_json"])


@mock_aws
def test_the_studio_view_asks_every_box_while_keeping_is_off(monkeypatch: pytest.MonkeyPatch):
    api, _ = _backend(monkeypatch)
    assert _call(api, "POST", "/v1/imports/sku-master", groups="team_admin", body={"items": [OREO_ROW]})[0] == 200
    frame = _studio_frame(STUDIO_FRAME, "07:00", [{**HOT_BOX, "look": LOOK_A}, {**TH_BOX, "look": LOOK_B}, UNNAMED_BOX])
    status, body = _call(api, "GET", f"/v1/label/frames/{frame}")
    assert status == 200
    studio = body["studio"]
    assert set(studio) == STUDIO_KEYS and studio["keeping"] is False
    assert (studio["lost"], studio["marks"], studio["check"], studio["prefill"]) == ([], [], None, [])
    assert studio["boxes"] == _asked(1, 2, 3)
    # everything the audit route serves, served the same way: the look-alike's name hidden, no look
    model = _call(api, "GET", f"/v1/model/audits/{frame}")[1]
    assert {k: v for k, v in body.items() if k not in ("products", "studio", "frame_url")} == {
        k: v for k, v in model.items() if k != "frame_url"
    }
    assert body["frame_url"] and [b["sku_id"] for b in body["ai_boxes"]] == [None, "TMP-MLK-TH-00", None]
    text = json.dumps(body)
    assert all("look" not in b for b in body["ai_boxes"]) and '"look"' not in text
    assert LOOK_A not in text and LOOK_B not in text
    products = {p["label"]: p for p in body["products"]}
    assert set(products) == {c["label"] for c in body["sku_choices"]}
    assert products["hot160"] == {
        "label": "hot160",
        "name": "Slide Hot & Spicy 160g",
        "image_url": "/images/products/slide-hot-spicy-160g.png",
    }
    assert products["oreo137"] == {"label": "oreo137", "name": OREO, "image_url": None}  # its row has no photo


@mock_aws
def test_a_review_frame_keeps_only_the_machine_answers_the_browser_may_see(monkeypatch: pytest.MonkeyPatch):
    api, _ = _backend(monkeypatch)
    status, body = _call(api, "GET", f"/v1/label/frames/{_review_frame()}")
    assert status == 200
    boxes = {b["box_id"]: b for b in body["studio"]["boxes"]}
    assert boxes[1] == {"box_id": 1, "state": "ask", "reason": "ask"}  # the machine's flavour of a look-alike: asked
    assert boxes[2] == {"box_id": 2, "state": "ask", "reason": "unsure"}
    assert boxes[3] == {"box_id": 3, "state": "kept", "answer": "TMP-MLK-TH-00", "from_time": None, "by": "machine"}
    assert body["studio"]["prefill"] == [] and [v["box_id"] for v in body["verdicts"]] == [3]
    # the machine's flavour of box 1 is nowhere; its box offers the whole group to pick from, as every Slide box does
    first = next(b for b in body["ai_boxes"] if b["box_id"] == 1)
    assert first["sku_id"] is None and first["look_alikes"] == SLIDE
    entries = [{k: v for k, v in first.items() if k != "look_alikes"}, boxes[1]]
    entries += [v for v in body["verdicts"] if v["box_id"] == 1]
    entries += [p for p in body["studio"]["prefill"] if p["box_id"] == 1]
    assert "sourcream150" not in json.dumps(entries)


@mock_aws
def test_a_comparison_frame_asks_the_boxes_the_two_versions_read_differently_as_unsure(monkeypatch):
    api, _ = _backend(monkeypatch)
    boxes = [  # both versions drew box 1 as a TH pack; box 2 they named differently, as compare.merge_boxes stores it
        {**TH_BOX, "box_id": 1, "src": "both", "live_sku": "TMP-MLK-TH-00", "cand_sku": "TMP-MLK-TH-00"},
        {**QUESTION_BOX, "box_id": 2, "src": "both", "live_sku": "hot160", "cand_sku": "cheese145"},
    ]
    frame = _studio_frame("CMP-CAM-S01-A-20261203-07", "07:00", boxes, purpose="scoring", candidate_version="v4")
    status, body = _call(api, "GET", f"/v1/label/frames/{frame}")
    assert status == 200 and body["purpose"] == "compare"
    assert body["studio"]["boxes"] == [
        {"box_id": 1, "state": "ask", "reason": "ask"},
        {"box_id": 2, "state": "ask", "reason": "unsure"},
    ]
    assert all(not PRIVATE & set(b) for b in body["ai_boxes"]) and body["ai_boxes"][1]["look_alikes"] == SLIDE


@mock_aws
def test_saving_answers_stores_the_old_shape(monkeypatch: pytest.MonkeyPatch):
    api, _ = _backend(monkeypatch)
    was_skipped = {"status": "skipped", "skip_reason": "blurry", "skip_note": "steam"}
    frame = _studio_frame(STUDIO_FRAME, "07:00", [HOT_BOX, TH_BOX], **was_skipped)
    twin = _studio_frame("AUD-CAM-S01-A-20261203-08", "08:00", [HOT_BOX, TH_BOX], **was_skipped)
    missed = [{"sku_id": "hot160", "x": 10, "y": 20}]
    answers = [{"box_id": 1, "answer": "hot160"}, {"box_id": 2, "answer": "cant_tell"}]
    status, out = _save(api, frame, answers, missed=missed)
    assert status == 200 and set(out) == {"saved", "closed", "next"} and (out["closed"], out["next"]) == ([], None)
    # the answer is the frame as the studio now serves it: done, every box asked again with its answer filled in
    view = _call(api, "GET", f"/v1/label/frames/{frame}")[1]
    assert {k: v for k, v in out["saved"].items() if k != "frame_url"} == {
        k: v for k, v in view.items() if k != "frame_url"
    }
    assert view["status"] == "done" and view["studio"]["boxes"] == _asked(1, 2)
    assert view["studio"]["prefill"] == answers
    row = _audits()[frame]
    assert row["status"] == "done" and row["misses_checked"] is True and row["label_rule"] == "B"
    assert row["labeled_by"] == "tester@datagent.io" and row["labeled_at"]
    assert json.loads(row["verdicts_json"]) == [
        {"box_id": 1, "verdict": "correct", "blind": True},
        {"box_id": 2, "verdict": "out_of_scope"},
    ]
    assert json.loads(row["missed_json"]) == missed
    # the same row as the audit route writes for the same answers sent as verdicts
    old = [{"box_id": 1, "verdict": "wrong_sku", "true_sku_id": "hot160"}, {"box_id": 2, "verdict": "out_of_scope"}]
    body = {"verdicts": old, "missed": missed, "misses_checked": True}
    assert _call(api, "PUT", f"/v1/model/audits/{twin}", body=body)[0] == 200
    twin_row = _audits()[twin]
    assert set(row) == set(twin_row) and not {"skip_reason", "skip_note"} & set(row)
    same = ("verdicts_json", "missed_json", "status", "label_rule", "misses_checked", "labeled_by")
    assert {k: row[k] for k in same} == {k: twin_row[k] for k in same}


@mock_aws
def test_a_missing_answer_is_refused_and_nothing_is_stored(monkeypatch: pytest.MonkeyPatch):
    api, _ = _backend(monkeypatch)
    frame = _studio_frame(STUDIO_FRAME, "07:00", [HOT_BOX, TH_BOX])
    status, err = _save(api, frame, [{"box_id": 1, "answer": "hot160"}])
    assert (status, err["error"]) == (400, "INVALID_ANSWERS")
    assert "box 2" in err["message"] and "box 1" not in err["message"]
    row = _audits()[frame]
    assert row["status"] == "pending" and row["verdicts_json"] == "[]" and "labeled_by" not in row


@mock_aws
def test_an_answer_the_box_cannot_take_is_refused(monkeypatch: pytest.MonkeyPatch):
    api, _ = _backend(monkeypatch)
    frame = _studio_frame(STUDIO_FRAME, "07:00", [HOT_BOX, TH_BOX, UNNAMED_BOX, QUESTION_BOX])
    # "not goods" only on a box drawn without a name; a product only from the catalogue
    wrong = [
        {"box_id": 1, "answer": "not_goods"},
        {"box_id": 2, "answer": "not_goods"},
        {"box_id": 3, "answer": "nope123"},
        {"box_id": 4, "answer": "not_goods"},
    ]
    status, err = _save(api, frame, wrong)
    assert (status, err["error"]) == (400, "INVALID_ANSWERS")
    assert all(said in err["message"] for said in ("box 1", "box 2", "box 4", "'nope123'"))
    assert "no answer" not in err["message"] and _audits()[frame]["status"] == "pending"
    right = [
        {"box_id": 1, "answer": "not_ours"},
        {"box_id": 2, "answer": "not_ours"},
        {"box_id": 3, "answer": "not_goods"},
        {"box_id": 4, "answer": "not_ours"},
    ]
    assert _save(api, frame, right)[0] == 200
    assert _stored_verdicts(frame) == [
        {"box_id": 1, "verdict": "not_product", "blind": True},
        {"box_id": 2, "verdict": "not_product"},
        {"box_id": 3, "verdict": "not_product"},
        {"box_id": 4, "verdict": "not_product", "blind": True},
    ]
    # read back, each box says what the person answered
    assert _call(api, "GET", f"/v1/label/frames/{frame}")[1]["studio"]["prefill"] == right


@mock_aws
def test_a_flavour_picked_on_a_nameless_box_is_stored_as_today(monkeypatch: pytest.MonkeyPatch):
    api, _ = _backend(monkeypatch)
    cheese = {**TH_BOX, "sku_id": "cheese145"}
    frame = _studio_frame(STUDIO_FRAME, "07:00", [HOT_BOX, cheese])
    twin = _studio_frame("AUD-CAM-S01-A-20261203-08", "08:00", [HOT_BOX, cheese])
    assert _save(api, frame, [{"box_id": 1, "answer": "hot160"}, {"box_id": 2, "answer": "original145"}])[0] == 200
    # as test_a_picked_flavour_is_stored_as_right_or_wrong_and_marked_blind stores the same picks
    assert _stored_verdicts(frame) == [
        {"box_id": 1, "verdict": "correct", "blind": True},
        {"box_id": 2, "verdict": "wrong_sku", "true_sku_id": "original145", "blind": True},
    ]
    picks = [
        {"box_id": 1, "verdict": "wrong_sku", "true_sku_id": "hot160"},
        {"box_id": 2, "verdict": "wrong_sku", "true_sku_id": "original145"},
    ]
    assert _call(api, "PUT", f"/v1/model/audits/{twin}", body={"verdicts": picks, **NO_MISSES})[0] == 200
    assert _stored_verdicts(frame) == _stored_verdicts(twin)
    # with blind flavours off the box shows its name, and the same pick is a plain Right, as the audit route stores it
    monkeypatch.setenv("LABEL_BLIND_FLAVOURS", "0")
    named = _studio_frame("AUD-CAM-S01-A-20261203-09", "09:00", [HOT_BOX, cheese])
    assert _save(api, named, [{"box_id": 1, "answer": "hot160"}, {"box_id": 2, "answer": "original145"}])[0] == 200
    assert _stored_verdicts(named) == [
        {"box_id": 1, "verdict": "correct"},
        {"box_id": 2, "verdict": "wrong_sku", "true_sku_id": "original145"},
    ]


@mock_aws
def test_a_review_frame_saved_in_the_studio_keeps_the_machine_answer_nobody_was_asked(monkeypatch: pytest.MonkeyPatch):
    api, _ = _backend(monkeypatch)
    frame = _review_frame()
    status, err = _save(api, frame, [{"box_id": 2, "answer": "original145"}])
    assert status == 400 and "box 1" in err["message"] and "box 3" not in err["message"]
    status, out = _save(api, frame, [{"box_id": 1, "answer": "sourcream150"}, {"box_id": 2, "answer": "original145"}])
    assert status == 200
    assert _stored_verdicts(frame) == [
        {"box_id": 1, "verdict": "correct", "blind": True},
        {"box_id": 2, "verdict": "wrong_sku", "true_sku_id": "original145", "blind": True},
        {"box_id": 3, "verdict": "correct"},
    ]
    # done, the frame is answered: every box is asked again with its answer filled in
    studio = out["saved"]["studio"]
    assert studio["boxes"] == _asked(1, 2, 3)
    assert studio["prefill"] == [
        {"box_id": 1, "answer": "sourcream150"},
        {"box_id": 2, "answer": "original145"},
        {"box_id": 3, "answer": "TMP-MLK-TH-00"},
    ]
    # a kept box the person answers anyway takes the person's answer
    again = _review_frame("REV-CAM-S01-A-seg-20261203-002", "07:55")
    answers = [
        {"box_id": 1, "answer": "hot160"},
        {"box_id": 2, "answer": "cant_tell"},
        {"box_id": 3, "answer": "not_ours"},
    ]
    assert _save(api, again, answers)[0] == 200
    assert _stored_verdicts(again) == [
        {"box_id": 1, "verdict": "wrong_sku", "true_sku_id": "hot160", "blind": True},
        {"box_id": 2, "verdict": "out_of_scope", "blind": True},
        {"box_id": 3, "verdict": "not_product"},
    ]


@mock_aws
def test_the_day_lists_the_cameras_frames_of_that_day_by_capture_time(monkeypatch: pytest.MonkeyPatch):
    api, _ = _backend(monkeypatch)
    frame = _studio_frame(STUDIO_FRAME, "07:00", [HOT_BOX])
    _studio_frame("TRN-CAM-S01-A-20261203-06", "06:40", [HOT_BOX], status="done")
    _review_frame()  # 06:55
    _studio_frame("TRN-CAM-S01-A-20261203-08", "08:10", [HOT_BOX], status="skipped")
    _studio_frame("TRN-CAM-S01-A-20261203-09", "09:05", [HOT_BOX], status="done", keep_closed=True)
    _studio_frame("AUD-CAM-S01-B-20261203-07", "07:00", [HOT_BOX], camera_id="CAM-S01-B")
    _studio_frame("AUD-CAM-S01-A-20261202-07", "07:00", [HOT_BOX], capture_timestamp="2026-12-02T07:00:00+07:00")
    assert _call(api, "GET", f"/v1/label/frames/{frame}")[1]["studio"]["day"] == [
        {"audit_id": "TRN-CAM-S01-A-20261203-06", "time": "06:40", "purpose": "training", "status": "done"},
        {"audit_id": REVIEW, "time": "06:55", "purpose": "review", "status": "pending"},
        {"audit_id": frame, "time": "07:00", "purpose": "scoring", "status": "pending"},
        {"audit_id": "TRN-CAM-S01-A-20261203-08", "time": "08:10", "purpose": "training", "status": "skipped"},
        {"audit_id": "TRN-CAM-S01-A-20261203-09", "time": "09:05", "purpose": "training", "status": "kept"},
    ]


def _day(api, audit_id: str, email: str) -> list[dict]:
    status, view = _call(api, "GET", f"/v1/label/frames/{audit_id}", email=email)
    assert status == 200
    return view["studio"]["day"]


@mock_aws
def test_the_day_shows_a_pending_check_in_place_of_its_key_and_only_to_its_labeller(monkeypatch: pytest.MonkeyPatch):
    api, _ = _backend(monkeypatch)
    key_id = _answer_key(api)  # TRN-CAM-S01-A-20261121-08, taken at 08:07, labelled
    answers = [{"box_id": 1, "answer": "hot160"}, {"box_id": 2, "answer": "cheese145"}]
    for hour in range(10, 19):
        assert _save(api, _frame_to_label(hour), answers, email=ANN)[0] == 200
    (sheet,) = _sheets()  # ANN's check of the key: same camera, same capture time
    labelled = [
        {"audit_id": f"TRN-CAM-S01-A-20261121-{h}", "time": f"{h}:07", "purpose": "training", "status": "done"}
        for h in range(10, 19)
    ]
    waiting = {"audit_id": sheet["audit_id"], "time": "08:07", "purpose": "training", "status": "pending"}
    key = {"audit_id": key_id, "time": "08:07", "purpose": "training", "status": "done"}
    # to its labeller the key's place holds the sheet, as a frame still waiting: on the sheet itself ...
    own = _day(api, sheet["audit_id"], ANN)
    assert key_id not in [e["audit_id"] for e in own] and [e for e in own if e["time"] == "08:07"] == [waiting]
    assert own == [waiting, *labelled]
    # ... and on any other frame of that camera and day
    other = "TRN-CAM-S01-A-20261121-10"
    assert _day(api, other, ANN) == own
    # another team member sees the key as it is and no sheet
    assert _day(api, other, BINH) == [key, *labelled]
    # once answered, the sheet stays in the key's place, as a frame its labeller saved (Ruling R35)
    assert _save(api, sheet["audit_id"], answers, email=ANN)[0] == 200
    answered = {**waiting, "status": "done"}
    assert _day(api, other, ANN) == [answered, *labelled]
    assert _day(api, sheet["audit_id"], ANN) == [answered, *labelled]
    assert _day(api, other, BINH) == [key, *labelled]


def _my_sheet(api) -> tuple[str, dict]:
    """An answer key (KEY_ANSWERS, by the admin) and ANN's check sheet of it, after ANN saved nine frames in the studio:
    (the key's audit id, the sheet's row)."""
    key_id = _answer_key(api)
    for hour in range(10, 19):
        assert _save(api, _frame_to_label(hour), MY_SHEET_ANSWERS, email=ANN)[0] == 200
    (sheet,) = _sheets()
    return key_id, sheet


# what ANN answers on her frames and her sheet: box 2 differs from the key's answer (original145)
MY_SHEET_ANSWERS = [{"box_id": 1, "answer": "hot160"}, {"box_id": 2, "answer": "cheese145"}]
OTHER = "TRN-CAM-S01-A-20261121-10"  # a frame of the key's camera and day


def _slot(day: list[dict]) -> dict:
    (entry,) = [e for e in day if e["time"] == "08:07"]  # the key's capture time
    return entry


@mock_aws
def test_the_strip_keeps_showing_my_answered_check_sheet_in_its_keys_slot(monkeypatch: pytest.MonkeyPatch):
    api, _ = _backend(monkeypatch)
    key_id, sheet = _my_sheet(api)
    assert _save(api, sheet["audit_id"], MY_SHEET_ANSWERS, email=ANN)[0] == 200
    slot = {"audit_id": sheet["audit_id"], "time": "08:07", "purpose": "training", "status": "done"}
    assert _slot(_day(api, OTHER, ANN)) == slot and key_id not in [e["audit_id"] for e in _day(api, OTHER, ANN)]
    # opened from that slot, the frame holds ANN's answers, not the key's
    status, view = _call(api, "GET", f"/v1/label/frames/{sheet['audit_id']}", email=ANN)
    assert status == 200 and view["status"] == "done"
    assert view["studio"]["boxes"] == _asked(1, 2) and view["studio"]["prefill"] == MY_SHEET_ANSWERS
    key_prefill = _call(api, "GET", f"/v1/label/frames/{key_id}", email=BINH)[1]["studio"]["prefill"]
    assert {"box_id": 2, "answer": "original145"} in key_prefill  # the key says original145 where ANN said cheese145
    assert not {"check_of", "assigned_to", "answer_key"} & set(view)


@mock_aws
def test_a_skipped_sheet_shows_as_skipped_in_its_slot(monkeypatch: pytest.MonkeyPatch):
    api, _ = _backend(monkeypatch)
    key_id, sheet = _my_sheet(api)
    path = f"/v1/model/audits/{sheet['audit_id']}/skip"
    assert _call(api, "POST", path, body={"reason": "blocked"}, email=ANN)[0] == 200
    slot = {"audit_id": sheet["audit_id"], "time": "08:07", "purpose": "training", "status": "skipped"}
    assert _slot(_day(api, OTHER, ANN)) == slot
    assert _slot(_day(api, OTHER, BINH))["audit_id"] == key_id


@mock_aws
def test_another_persons_strip_shows_the_key_itself(monkeypatch: pytest.MonkeyPatch):
    api, _ = _backend(monkeypatch)
    key_id, sheet = _my_sheet(api)
    key = {"audit_id": key_id, "time": "08:07", "purpose": "training", "status": "done"}
    assert _slot(_day(api, OTHER, BINH)) == key  # ANN's sheet waits
    assert _save(api, sheet["audit_id"], MY_SHEET_ANSWERS, email=ANN)[0] == 200
    assert _slot(_day(api, OTHER, BINH)) == key  # ANN's sheet is answered
    assert _slot(_day(api, OTHER, ADMIN)) == key


@mock_aws
def test_of_two_sheets_of_one_key_the_newest_stands_in_its_slot(monkeypatch: pytest.MonkeyPatch):
    api, _ = _backend(monkeypatch)
    key_id = _answer_key(api)
    _frame_to_label(10)
    key_row = _audits()[key_id]
    older = label_checks.sheet_for(key_row, ANN, "2026-11-22T09:00:00+07:00", "older")
    newer = label_checks.sheet_for(key_row, ANN, "2026-11-23T09:00:00+07:00", "newer")
    for row in (older, {**newer, "status": "skipped"}):
        _table("test-audits").put_item(Item=row)
    assert _slot(_day(api, OTHER, ANN)) == {
        "audit_id": newer["audit_id"],
        "time": "08:07",
        "purpose": "training",
        "status": "skipped",
    }
    # the same time: the greater audit id
    _table("test-audits").put_item(Item={**older, "sampled_at": newer["sampled_at"], "audit_id": "CHK-zz"})
    assert _slot(_day(api, OTHER, ANN))["audit_id"] == "CHK-zz"


@pytest.mark.parametrize("keeping", ["0", "1"])
@mock_aws
def test_a_done_check_sheet_opened_again_can_be_saved_and_stays_the_persons_sheet(
    monkeypatch: pytest.MonkeyPatch, keeping: str
):
    api, _ = _backend(monkeypatch)
    monkeypatch.setenv("LABEL_KEEP", keeping)
    key_id, sheet = _my_sheet(api)
    sheet_id = sheet["audit_id"]
    assert _save(api, sheet_id, MY_SHEET_ANSWERS, email=ANN)[0] == 200
    key_before = _audits()[key_id]
    # the look back sends every box again, one of them changed, and no lost result
    changed = [{"box_id": 1, "answer": "hot160"}, {"box_id": 2, "answer": "original145"}]
    status, out = _save(api, sheet_id, changed, email=ANN)
    assert status == 200 and (out["closed"], out["next"]) == ([], None)
    row = _audits()[sheet_id]
    assert (row["status"], row["labeled_by"], row["assigned_to"], row["check_of"]) == ("done", ANN, ANN, key_id)
    assert _call(api, "GET", f"/v1/label/frames/{sheet_id}", email=ANN)[1]["studio"]["prefill"] == changed
    assert _audits()[key_id] == key_before  # the key is untouched
    assert len(_sheets()) == 1  # saving a sheet again makes no new one
    assert _slot(_day(api, OTHER, ANN))["audit_id"] == sheet_id


@mock_aws
def test_check_sheets_come_and_are_answered_through_the_studio(monkeypatch: pytest.MonkeyPatch):
    api, _ = _backend(monkeypatch)
    key_id = _answer_key(api)
    answers = [{"box_id": 1, "answer": "hot160"}, {"box_id": 2, "answer": "cheese145"}]
    for hour in range(10, 18):
        assert _save(api, _frame_to_label(hour), answers, email=ANN)[0] == 200
    assert _sheets() == []  # eight frames: not yet
    assert _save(api, _frame_to_label(18), answers, email=ANN)[0] == 200
    (sheet,) = _sheets()
    assert (sheet["check_of"], sheet["assigned_to"], sheet["status"]) == (key_id, ANN, "pending")
    path = f"/v1/label/frames/{sheet['audit_id']}"
    assert _call(api, "GET", path, email=BINH)[0] == 404
    assert _save(api, sheet["audit_id"], answers, email=BINH)[0] == 404
    status, view = _call(api, "GET", path, email=ANN)
    assert status == 200 and not {"check_of", "assigned_to", "answer_key", "picked_by"} & set(view)
    assert view["studio"]["boxes"] == _asked(1, 2) and view["studio"]["prefill"] == []
    assert _save(api, sheet["audit_id"], answers, email=ANN)[0] == 200
    assert _audits()[sheet["audit_id"]]["status"] == "done"


@mock_aws
def test_a_viewer_has_no_studio_routes_and_an_unknown_frame_is_not_found(monkeypatch: pytest.MonkeyPatch):
    api, _ = _backend(monkeypatch)
    frame = _studio_frame(STUDIO_FRAME, "07:00", [TH_BOX])
    body = {"answers": [{"box_id": 2, "answer": "TMP-MLK-TH-00"}], **NOTHING_ELSE}
    for method in ("GET", "PUT"):
        assert _call(api, method, f"/v1/label/frames/{frame}", groups="datagent", body=body)[0] == 403
        status, out = _call(api, method, "/v1/label/frames/AUD-NOPE", body=body)
        assert (status, out["error"]) == (404, "NOT_FOUND")
    assert _call(api, "GET", "/v1/label/nothing")[0] == 404
    assert _audits()[frame]["status"] == "pending"


@mock_aws
def test_a_save_with_bad_marks_or_spots_nobody_asked_is_refused(monkeypatch: pytest.MonkeyPatch):
    api, _ = _backend(monkeypatch)
    frame = _studio_frame(STUDIO_FRAME, "07:00", [HOT_BOX])
    answers = [{"box_id": 1, "answer": "hot160"}]
    lone = {"sku_id": None, "look_alikes": ["TMP-MLK-TH-00"], "x": 1, "y": 1}
    cases = [
        ({"answers": None}, "lists"),
        ({"missed": [{"sku_id": "nope123", "x": 1, "y": 1}]}, "'nope123'"),
        ({"missed": [{"sku_id": "hot160", "x": "a", "y": 1}]}, "numbers x and y"),
        ({"missed": [lone]}, "missed point at (1, 1)"),
        ({"lost": [{"lost_id": "L1", "result": "gone"}]}, "lost"),
        ({"answers": [{"box_id": 9, "answer": "hot160"}, *answers]}, "box 9"),
        ({"answers": answers * 2}, "box 1 has more than one answer"),
        ({"answers": [{"box_id": 1, "answer": None}]}, "box 1 has no answer"),
    ]
    for change, said in cases:
        body = {"answers": answers, **NOTHING_ELSE, **change}
        status, err = _call(api, "PUT", f"/v1/label/frames/{frame}", body=body)
        assert (status, err["error"]) == (400, "INVALID_ANSWERS") and said in err["message"], change
    assert _audits()[frame]["status"] == "pending"
    unseen = {"sku_id": None, "look_alikes": list(reversed(SLIDE)), "x": 7, "y": 9}
    assert _save(api, frame, answers, missed=[unseen])[0] == 200
    assert json.loads(_audits()[frame]["missed_json"]) == [{"sku_id": None, "look_alikes": SLIDE, "x": 7, "y": 9}]


# --- Label studio: the opening page's data, keeping off (plan 2026-12-03-label-studio, Task 7) ---------------------


def _home(api, email: str = "tester@datagent.io", **query) -> dict:
    status, body = _call(api, "GET", "/v1/label/home", query=query or None, email=email)
    assert status == 200
    return body


def _training(**training) -> None:
    _table("test-model-versions").put_item(
        Item={"camera_id": "CAM-S01-A", "version_id": "#state", "training": training}
    )


@mock_aws
def test_the_home_lists_the_worklist_of_the_first_camera_and_what_the_answers_did(monkeypatch: pytest.MonkeyPatch):
    api, _ = _backend(monkeypatch)
    _studio_frame(STUDIO_FRAME, "07:00", [HOT_BOX, TH_BOX])
    _studio_frame("TRN-CAM-S01-A-20261203-08", "08:00", [HOT_BOX], status="done", labeled_by="a@x")
    _studio_frame("AUD-CAM-S01-A-20261202-07", "07:00", [HOT_BOX], capture_timestamp="2026-12-02T07:00:00+07:00")
    _studio_frame("AUD-CAM-S01-B-20261203-07", "07:00", [HOT_BOX], camera_id="CAM-S01-B")
    _review_frame()
    _training(
        waiting_for="2 review frames",
        until="2026-12-05T21:00:00+07:00",
        clean_new=212,
        min_clean_labels=300,
        holdout_day="2026-12-02",
    )
    body = _home(api)
    assert (body["camera_id"], body["cameras"], body["keeping"]) == ("CAM-S01-A", ["CAM-S01-A", "CAM-S01-B"], False)
    run, test_day, shelf = body["jobs"]
    assert (run["kind"], run["audit_ids"], run["boxes"], run["asks"], run["kept"], run["closed"]) == (
        "run",
        [REVIEW],
        3,
        2,  # box 2 is a "?" and box 1 a look-alike whose stored answer the browser may not see; box 3 is kept
        1,
        0,
    )
    assert (run["due"], run["day"], run["about"], run["far"]) == ("2026-12-05T21:00:00+07:00", None, False, None)
    assert (test_day["kind"], test_day["day"], test_day["audit_ids"], test_day["due"]) == (
        "test_day",
        "2026-12-02",
        ["AUD-CAM-S01-A-20261202-07"],
        None,
    )
    assert (shelf["kind"], shelf["day"], shelf["audit_ids"], shelf["boxes"], shelf["asks"], shelf["kept"]) == (
        "shelf",
        "2026-12-03",
        [STUDIO_FRAME],
        2,
        2,
        0,
    )
    assert (shelf["minutes"], shelf["frames"], shelf["closed"], shelf["about"]) == (1, 1, 0, False)
    assert body["did"] == {
        "days": 7,
        "answers": 0,
        "boxes": 0,
        "frames": 0,
        "checks": {"same": 0, "asked": 0},
        "clean_new": 212,
        "min_clean_labels": 300,
    }
    other = _home(api, camera_id="CAM-S01-B")
    assert (other["camera_id"], [j["audit_ids"] for j in other["jobs"]]) == (
        "CAM-S01-B",
        [["AUD-CAM-S01-B-20261203-07"]],
    )
    assert other["did"]["clean_new"] is None


@mock_aws
def test_the_home_counts_the_asks_of_a_review_frame_nobody_answered_and_a_saved_frame_counts_in_did(
    monkeypatch: pytest.MonkeyPatch,
):
    api, _ = _backend(monkeypatch)
    assert _call(api, "POST", "/v1/imports/sku-master", groups="team_admin", body={"items": [OREO_ROW]})[0] == 200
    frame = _studio_frame(STUDIO_FRAME, "07:00", [HOT_BOX, TH_BOX])
    _studio_frame("REV-CAM-S01-A-seg-20261203-002", "06:00", [HOT_BOX, TH_BOX], purpose="review")  # nothing stored
    first = _home(api)["jobs"]
    assert [(j["kind"], j["audit_ids"], j["asks"], j["kept"]) for j in first] == [
        ("run", ["REV-CAM-S01-A-seg-20261203-002"], 2, 0),
        ("shelf", [STUDIO_FRAME], 2, 0),
    ]
    assert _save(api, frame, [{"box_id": 1, "answer": "hot160"}, {"box_id": 2, "answer": "TMP-MLK-TH-00"}])[0] == 200
    did = _home(api)["did"]
    assert (did["answers"], did["boxes"], did["frames"]) == (2, 2, 1)
    assert _home(api, email="someone@else.vn")["did"]["answers"] == 0
    assert [j["audit_ids"] for j in _home(api)["jobs"]] == [["REV-CAM-S01-A-seg-20261203-002"]]


@mock_aws
def test_the_home_puts_the_users_pending_check_sheet_in_the_shelf_job_of_its_queue_day(monkeypatch: pytest.MonkeyPatch):
    api, _ = _backend(monkeypatch)
    key_id = _answer_key(api)
    answers = [{"box_id": 1, "answer": "hot160"}, {"box_id": 2, "answer": "cheese145"}]
    for hour in range(10, 19):
        assert _save(api, _frame_to_label(hour), answers, email=ANN)[0] == 200
    (sheet,) = _sheets()
    queue_day = sheet["sampled_at"][:10]
    _studio_frame("TRN-CAM-S01-A-20261203-07", "07:00", [HOT_BOX], sampled_at=f"{queue_day}T07:30:00+07:00")
    shelf = [j for j in _home(api, email=ANN)["jobs"] if sheet["audit_id"] in j["audit_ids"]]
    assert len(shelf) == 1 and shelf[0]["kind"] == "shelf" and shelf[0]["audit_ids"][-1] == sheet["audit_id"]
    assert not any(sheet["audit_id"] in j["audit_ids"] for j in _home(api, email=BINH)["jobs"])
    assert key_id not in str(_home(api, email=ANN)["jobs"])
    assert "CHK" not in str(_home(api, email=BINH))
    assert _save(api, sheet["audit_id"], answers, email=ANN)[0] == 200
    assert not any(sheet["audit_id"] in j["audit_ids"] for j in _home(api, email=ANN)["jobs"])


@mock_aws
def test_the_home_with_no_audit_and_for_a_viewer(monkeypatch: pytest.MonkeyPatch):
    api, _ = _backend(monkeypatch)
    assert _home(api) == {
        "camera_id": None,
        "cameras": [],
        "keeping": False,
        "jobs": [],
        "did": {
            "days": 7,
            "answers": 0,
            "boxes": 0,
            "frames": 0,
            "checks": {"same": 0, "asked": 0},
            "clean_new": None,
            "min_clean_labels": None,
        },
    }
    assert _call(api, "GET", "/v1/label/home", groups="datagent")[0] == 403


# --- Label studio with keeping on (plan 2026-12-03-label-studio, Task 16) -----------------------------------------


def _look(*hot):  # a unit vector with weight on the given bins, as text (as tests/test_keep_store.py)
    v = [0.0] * 144
    for i in hot:
        v[i] = 1.0
    n = sum(x * x for x in v) ** 0.5
    return base64.b64encode(bytes(round(x / n * 255) for x in v)).decode()


KEEP_A, KEEP_B = _look(1, 2, 3), _look(100, 101)  # two looks far apart
TH = "TMP-MLK-TH-00"  # a TH pack: no look-alike, so its name is shown and a Right on it is stored plainly
SPOTS = [(100 + 100 * k, 100, 40, 60) for k in range(8)]  # places on the shelf, none overlapping another


def _box(i, xywh, look=KEEP_A, sku="hot160"):  # as tests/test_keep_store.py
    return {"box_id": i, "sku_id": sku, "conf": 0.9, "box": list(xywh), **({"look": look} if look else {})}


def _th(i: int, spot: int, look: str = KEEP_A, sku: str = TH) -> dict:
    """Box i, a TH pack the model named `sku`, at SPOTS[spot]."""
    return _box(i, SPOTS[spot], look, sku)


def _hourly(kind: str, hhmm: str, camera: str = "CAM-S01-A") -> str:
    """The id of the hourly frame of that kind (AUD, TRN) taken at hh:mm on 03/12."""
    return f"{kind}-{camera}-20261203-{hhmm[:2]}"


def _rights(*box_ids: int) -> list[dict]:
    return [{"box_id": i, "verdict": "correct"} for i in box_ids]


def _labelled(audit_id: str, hhmm: str, boxes: list[dict], verdicts: list[dict], missed=(), **fields) -> str:
    """A frame a person labelled, taken at hh:mm, as the label routes store it."""
    who = {"labeled_by": ANN, "labeled_at": f"{STUDIO_DAY}T{hhmm}:30+07:00", "label_rule": "B", "misses_checked": True}
    row = {"status": "done", "missed_json": json.dumps(list(missed)), **who, **fields}
    return _studio_frame(audit_id, hhmm, boxes, verdicts, **row)


def _just_now() -> str:
    """Now in Vietnam time, as the label routes write labeled_at."""
    from datetime import datetime, timedelta, timezone

    return datetime.now(timezone(timedelta(hours=7))).isoformat(timespec="seconds")


def _studio(api, audit_id: str) -> dict:
    status, view = _call(api, "GET", f"/v1/label/frames/{audit_id}")
    assert status == 200
    return view["studio"]


def _kept(box_id: int, answer: str = TH, at: str = "06:20") -> dict:
    return {"box_id": box_id, "state": "kept", "answer": answer, "from_time": at, "by": "you"}


def _put(api, audit_id: str, **body) -> tuple[int, dict]:
    """PUT /label/frames/{id} with these parts of the body (the others empty)."""
    full = {"answers": [], "lost": [], "missed": [], "check": None, **body}
    return _call(api, "PUT", f"/v1/label/frames/{audit_id}", body=full)


def _untouched(audit_id: str) -> None:
    row = _audits()[audit_id]
    assert row["status"] == "pending" and row["verdicts_json"] == "[]" and row["missed_json"] == "[]"
    assert not {"labeled_by", "misses_checked", "checks_json", "lost_json"} & set(row)


def _but(view: dict, *names: str) -> dict:
    return {k: v for k, v in view.items() if k not in names}


@mock_aws
def test_with_keeping_on_a_later_frame_shows_kept_boxes_and_asks_only_the_new_one(monkeypatch: pytest.MonkeyPatch):
    api, _ = _backend(monkeypatch)
    monkeypatch.setenv("LABEL_KEEP", "1")
    person = [
        {"box_id": 1, "verdict": "wrong_sku", "true_sku_id": "original145", "blind": True},
        {"box_id": 2, "verdict": "correct"},
        {"box_id": 3, "verdict": "correct", "blind": True},
    ]
    _labelled(_hourly("TRN", "06:20"), "06:20", [_box(1, SPOTS[0]), _th(2, 1, KEEP_B), _box(3, SPOTS[2])], person)
    boxes = [_box(1, SPOTS[0]), _th(2, 1, KEEP_B), _box(3, SPOTS[2], KEEP_B), _box(4, SPOTS[3])]
    later = _studio_frame(_hourly("AUD", "07:00"), "07:00", boxes)
    status, view = _call(api, "GET", f"/v1/label/frames/{later}")
    assert status == 200
    studio = view["studio"]
    assert set(studio) == STUDIO_KEYS and studio["keeping"] is True
    assert studio["boxes"] == [
        _kept(1, "original145"),  # what the person picked on the earlier can, not the model's name
        _kept(2),
        {"box_id": 3, "state": "ask", "reason": "diff"},  # the same place, another look: no word of what stood there
        {"box_id": 4, "state": "ask", "reason": "new"},
    ]
    assert (studio["lost"], studio["marks"], studio["check"], studio["prefill"]) == ([], [], None, [])
    # the rest of the answer is the frame as keeping off serves it
    monkeypatch.setenv("LABEL_KEEP", "0")
    off = _call(api, "GET", f"/v1/label/frames/{later}")[1]
    assert _but(view, "studio", "frame_url") == _but(off, "studio", "frame_url")
    assert studio["day"] == off["studio"]["day"] and off["studio"]["keeping"] is False


@mock_aws
def test_the_check_box_does_not_carry_its_answer_as_kept_and_names_the_earlier_one(monkeypatch: pytest.MonkeyPatch):
    api, _ = _backend(monkeypatch)
    monkeypatch.setenv("LABEL_KEEP", "1")
    said = [TH, "TMP-MLK-TH-01", "TMP-MLK-TH-02", "TMP-MLK-VNM-01", "TMP-MLK-VNM-02"]  # five packs, five answers
    five = [_th(i + 1, i) for i in range(5)]
    verdicts = [{"box_id": 1, "verdict": "correct"}]
    verdicts += [{"box_id": i + 1, "verdict": "wrong_sku", "true_sku_id": said[i]} for i in range(1, 5)]
    first = _labelled(_hourly("TRN", "06:20"), "06:20", five, verdicts)
    frame = _studio_frame(_hourly("AUD", "07:00"), "07:00", [*five, _th(6, 5)])  # a new pack: a person opens it
    studio = _studio(api, frame)
    check = studio["check"]
    assert check in (1, 2, 3, 4, 5) and _studio(api, frame)["check"] == check  # opened again: the same box
    earlier = said[check - 1]
    assert studio["boxes"] == [
        {"box_id": check, "state": "ask", "reason": "check", "earlier": {"answer": earlier, "from_time": "06:20"}}
        if i + 1 == check
        else _kept(i + 1, said[i])
        for i in range(5)
    ] + [{"box_id": 6, "state": "ask", "reason": "new"}]
    # the person first says something else, then keeps the earlier answer: both are on record
    answers = [{"box_id": 6, "answer": TH}, {"box_id": check, "answer": earlier}]
    status, _ = _put(api, frame, answers=answers, check={"box_id": check, "first": "not_ours"})
    assert status == 200
    row = _audits()[frame]
    assert json.loads(row["checks_json"]) == [
        {
            "box_id": check,
            "earlier": earlier,
            "kept_from": f"{first}#{check}",
            "first": "not_ours",
            "same": False,
            "final": earlier,
        }
    ]
    stored = {v["box_id"]: v for v in json.loads(row["verdicts_json"])}
    assert "kept_from" not in stored[check] and "kept_from" not in stored[6]  # the person's answers
    assert all(stored[i]["kept_from"] == f"{first}#{i}" for i in range(1, 6) if i != check)


@mock_aws
def test_saving_stores_the_persons_answers_bare_and_the_kept_ones_with_kept_from(monkeypatch: pytest.MonkeyPatch):
    api, _ = _backend(monkeypatch)
    monkeypatch.setenv("LABEL_KEEP", "1")
    person = [
        {"box_id": 1, "verdict": "wrong_sku", "true_sku_id": "original145", "blind": True},
        {"box_id": 2, "verdict": "correct"},
        {"box_id": 3, "verdict": "correct"},
    ]
    shelf = [_box(1, SPOTS[0]), _th(2, 1, KEEP_B), _th(3, 2)]
    first = _labelled(_hourly("TRN", "06:20"), "06:20", shelf, person)
    frame = _studio_frame(_hourly("AUD", "07:00"), "07:00", [*shelf, _box(4, SPOTS[3])])
    assert [b["state"] for b in _studio(api, frame)["boxes"]] == ["kept", "kept", "kept", "ask"]
    # box 4 is new; box 3 the person opens and answers again
    answers = [{"box_id": 4, "answer": "cheese145"}, {"box_id": 3, "answer": "not_ours"}]
    status, out = _put(api, frame, answers=answers)
    assert status == 200 and set(out) == {"saved", "closed", "next"} and (out["closed"], out["next"]) == ([], None)
    row = _audits()[frame]
    assert json.loads(row["verdicts_json"]) == [
        # kept: stored as if the person had picked the earlier answer on this box, with where they gave it
        {"box_id": 1, "verdict": "wrong_sku", "true_sku_id": "original145", "blind": True, "kept_from": f"{first}#1"},
        {"box_id": 2, "verdict": "correct", "kept_from": f"{first}#2"},
        # the person's own answers, without a source
        {"box_id": 3, "verdict": "not_product"},
        {"box_id": 4, "verdict": "wrong_sku", "true_sku_id": "cheese145", "blind": True},
    ]
    assert (row["status"], row["misses_checked"], row["label_rule"], row["labeled_by"]) == (
        "done",
        True,
        "B",
        "tester@datagent.io",
    )
    assert row["labeled_at"] and json.loads(row["missed_json"]) == []
    assert not {"keep_closed", "checks_json", "lost_json"} & set(row)
    # the answer is the frame as the studio now serves it: done, every box asked with its answer filled in
    saved = out["saved"]["studio"]
    assert saved["keeping"] is True and saved["boxes"] == _asked(1, 2, 3, 4)
    assert saved["prefill"] == [
        {"box_id": 1, "answer": "original145"},
        {"box_id": 2, "answer": TH},
        {"box_id": 3, "answer": "not_ours"},
        {"box_id": 4, "answer": "cheese145"},
    ]


@mock_aws
def test_saving_closes_the_frames_after_it_that_have_nothing_new_and_names_the_next_one(
    monkeypatch: pytest.MonkeyPatch,
):
    api, _ = _backend(monkeypatch)
    monkeypatch.setenv("LABEL_KEEP", "1")
    shelf = [_th(1, 0), _th(2, 1, KEEP_B)]
    first = _labelled(_hourly("TRN", "06:20"), "06:20", shelf, _rights(1, 2))
    middle = _studio_frame(_hourly("AUD", "07:00"), "07:00", [*shelf, _th(3, 2)])
    third = _studio_frame(_hourly("TRN", "07:20"), "07:20", [*shelf, _th(3, 2)])
    assert _studio(api, third)["boxes"] == _asked(1, 2, 3)  # behind a frame still waiting: no plan, every box asked
    status, out = _put(api, middle, answers=[{"box_id": 3, "answer": "TMP-MLK-TH-01"}])
    assert status == 200 and out["closed"] == [third] and out["next"] is None
    row = _audits()[third]
    assert (row["status"], row["labeled_by"], row["keep_closed"]) == ("done", "keep", True)
    assert "misses_checked" not in row
    assert json.loads(row["verdicts_json"]) == [
        {"box_id": 1, "verdict": "correct", "kept_from": f"{first}#1"},
        {"box_id": 2, "verdict": "correct", "kept_from": f"{first}#2"},
        {"box_id": 3, "verdict": "wrong_sku", "true_sku_id": "TMP-MLK-TH-01", "kept_from": f"{middle}#3"},
    ]
    assert out["saved"]["studio"]["day"][-1] == {
        "audit_id": third,
        "time": "07:20",
        "purpose": "training",
        "status": "kept",
    }
    # on another camera a frame with something new stops the walk, and the save names it as the next one
    cam = "CAM-S01-B"
    _labelled(_hourly("TRN", "06:20", cam), "06:20", shelf, _rights(1, 2), camera_id=cam)
    saved = _studio_frame(_hourly("AUD", "07:00", cam), "07:00", [*shelf, _th(3, 2)], camera_id=cam)
    closes = _studio_frame(_hourly("TRN", "07:20", cam), "07:20", [*shelf, _th(3, 2)], camera_id=cam)
    waits = _studio_frame(_hourly("AUD", "08:00", cam), "08:00", [*shelf, _th(3, 2), _th(4, 3)], camera_id=cam)
    behind = _studio_frame(_hourly("TRN", "08:20", cam), "08:20", [*shelf, _th(3, 2), _th(4, 3)], camera_id=cam)
    status, out = _put(api, saved, answers=[{"box_id": 3, "answer": TH}])
    assert (status, out["closed"], out["next"]) == (200, [closes], waits)
    assert _audits()[behind]["status"] == "pending" and _audits()[waits]["status"] == "pending"


@mock_aws
def test_a_lost_spot_answered_still_becomes_a_mark_with_the_old_product(monkeypatch: pytest.MonkeyPatch):
    api, _ = _backend(monkeypatch)
    monkeypatch.setenv("LABEL_KEEP", "1")
    first = _labelled(_hourly("TRN", "06:20"), "06:20", [_th(1, 0), _th(2, 1, KEEP_B, "TMP-MLK-TH-01")], _rights(1, 2))
    frame = _studio_frame(_hourly("AUD", "07:00"), "07:00", [_th(1, 0)])  # the second pack has no box here now
    later = _studio_frame(_hourly("TRN", "07:20"), "07:20", [_th(1, 0)])
    spot = f"{first}#2"
    studio = _studio(api, frame)
    assert studio["lost"] == [
        {"lost_id": spot, "box": [200, 100, 40, 60], "answer": "TMP-MLK-TH-01", "from_time": "06:20"}
    ]
    assert studio["boxes"] == [_kept(1)]
    status, out = _put(api, frame, lost=[{"lost_id": spot, "result": "still"}])
    assert status == 200
    row = _audits()[frame]
    mark = {"sku_id": "TMP-MLK-TH-01", "x": 220, "y": 130, "kept_from": spot}  # the centre of the old box
    assert json.loads(row["missed_json"]) == [mark]
    assert json.loads(row["lost_json"]) == [  # the earlier answer and where a person gave it, on record
        {"lost_id": spot, "box": [200, 100, 40, 60], "answer": "TMP-MLK-TH-01", "kept_from": spot, "result": "still"}
    ]
    assert "checks_json" not in row
    # from there it is a kept mark: the next frame has nothing new and closes with it
    assert out["closed"] == [later] and json.loads(_audits()[later]["missed_json"]) == [mark]


@mock_aws
def test_a_save_that_misses_a_lost_spots_result_is_refused(monkeypatch: pytest.MonkeyPatch):
    api, _ = _backend(monkeypatch)
    monkeypatch.setenv("LABEL_KEEP", "1")
    first = _labelled(_hourly("TRN", "06:20"), "06:20", [_th(1, 0), _th(2, 1, KEEP_B)], _rights(1, 2))
    frame = _studio_frame(_hourly("AUD", "07:00"), "07:00", [_th(1, 0)])
    status, err = _put(api, frame)
    assert (status, err["error"]) == (409, "PLAN_CHANGED") and f"{first}#2" in err["message"]
    _untouched(frame)


@mock_aws
def test_a_save_against_an_old_plan_answers_409_and_stores_nothing(monkeypatch: pytest.MonkeyPatch):
    api, _ = _backend(monkeypatch)
    monkeypatch.setenv("LABEL_KEEP", "1")
    _labelled(_hourly("TRN", "06:20"), "06:20", [_th(1, 0), _th(2, 1, KEEP_B)], _rights(1, 2))
    earlier = _studio_frame(_hourly("AUD", "07:00"), "07:00", [_th(1, 0), _th(2, 1, KEEP_B), _th(3, 2)])
    frame = _studio_frame(_hourly("TRN", "07:20"), "07:20", [_th(1, 0), _th(2, 2)])  # the pack at SPOTS[1] is gone
    # opened while the frame before it waits: no plan, every box asked and no lost spot
    opened = _studio(api, frame)
    assert opened["boxes"] == _asked(1, 2) and opened["lost"] == []
    # meanwhile someone saves the frame before it: this frame now has a plan with a spot that has no box here
    status, out = _call(
        api,
        "PUT",
        f"/v1/label/frames/{earlier}",
        body={"answers": [{"box_id": 3, "answer": TH}], **NOTHING_ELSE},
        email=BINH,
    )
    assert (status, out["closed"], out["next"]) == (200, [], frame)
    before = _audits()[frame]
    # the answers made for what was opened do not cover that plan: refused, nothing stored
    status, err = _put(api, frame, answers=[{"box_id": 1, "answer": TH}, {"box_id": 2, "answer": TH}])
    assert (status, err["error"]) == (409, "PLAN_CHANGED")
    assert _audits()[frame] == before
    _untouched(frame)


@mock_aws
def test_skipping_a_frame_lets_the_next_one_close_and_says_which_closed_and_what_waits(monkeypatch: pytest.MonkeyPatch):
    api, _ = _backend(monkeypatch)
    monkeypatch.setenv("LABEL_KEEP", "1")
    shelf = [_th(1, 0), _th(2, 1, KEEP_B)]
    first = _labelled(_hourly("TRN", "06:20"), "06:20", shelf, _rights(1, 2))
    blurry = _studio_frame(_hourly("AUD", "07:00"), "07:00", [*shelf, _th(3, 2)])
    after = _studio_frame(_hourly("TRN", "07:20"), "07:20", shelf)
    waits = _studio_frame(_hourly("AUD", "08:00"), "08:00", [*shelf, _th(3, 3)])  # something new: a person's
    status, body = _call(api, "POST", f"/v1/model/audits/{blurry}/skip", body={"reason": "blurry"})
    assert status == 200 and (body["audit_id"], body["status"], body["skip_reason"]) == (blurry, "skipped", "blurry")
    # as a save answers them: the frames the skip let close, and the first one after it that really waits
    assert (body["closed"], body["next"]) == ([after], waits) and "saved" not in body
    row = _audits()[after]
    assert (row["status"], row["labeled_by"], row["keep_closed"]) == ("done", "keep", True)
    assert [v["kept_from"] for v in json.loads(row["verdicts_json"])] == [f"{first}#1", f"{first}#2"]
    # nothing waits after the last frame
    status, body = _call(api, "POST", f"/v1/model/audits/{waits}/skip", body={"reason": "blocked"})
    assert (status, body["closed"], body["next"]) == (200, [], None)


@mock_aws
def test_the_skips_answer_keeps_its_shape_with_keeping_off_and_for_a_frame_that_is_not_hourly(
    monkeypatch: pytest.MonkeyPatch,
):
    api, _ = _backend(monkeypatch)
    shelf = [_th(1, 0), _th(2, 1, KEEP_B)]
    _labelled(_hourly("TRN", "06:20"), "06:20", shelf, _rights(1, 2))
    blurry = _studio_frame(_hourly("AUD", "07:00"), "07:00", [*shelf, _th(3, 2)])
    after = _studio_frame(_hourly("TRN", "07:20"), "07:20", shelf)
    status, body = _call(api, "POST", f"/v1/model/audits/{blurry}/skip", body={"reason": "blurry"})
    assert status == 200 and body["audit_id"] == blurry and not {"saved", "closed", "next"} & set(body)
    assert _audits()[after]["status"] == "pending"  # keeping off: nothing closed
    monkeypatch.setenv("LABEL_KEEP", "1")
    status, body = _call(api, "POST", f"/v1/model/audits/{_review_frame()}/skip", body={"reason": "blurry"})
    assert status == 200 and not {"closed", "next"} & set(body)


@mock_aws
def test_listing_pending_frames_first_closes_what_can_be_closed(monkeypatch: pytest.MonkeyPatch):
    api, _ = _backend(monkeypatch)
    monkeypatch.setenv("LABEL_KEEP", "1")
    shelf = [_th(1, 0), _th(2, 1, KEEP_B)]
    _labelled(_hourly("TRN", "06:20"), "06:20", shelf, _rights(1, 2))
    closable = _studio_frame(_hourly("AUD", "07:00"), "07:00", shelf)  # sampled after the save: nothing new
    waits = _studio_frame(_hourly("TRN", "07:20"), "07:20", [*shelf, _th(3, 2)])
    status, listed = _call(api, "GET", "/v1/model/audits", query={"status": "pending", "days": "0"})
    assert status == 200 and [i["audit_id"] for i in listed["items"]] == [waits]
    assert listed["counts"] == {"pending": 1, "done": 2, "skipped": 0}
    assert _audits()[closable]["keep_closed"] is True
    # the opening page walks every camera's days the same way first, and says keeping is on
    cam = "CAM-S01-B"
    _labelled(_hourly("TRN", "06:20", cam), "06:20", shelf, _rights(1, 2), camera_id=cam)
    other = _studio_frame(_hourly("AUD", "07:00", cam), "07:00", shelf, camera_id=cam)
    home = _home(api)
    assert home["keeping"] is True and home["camera_id"] == "CAM-S01-A"
    assert _audits()[other]["keep_closed"] is True
    assert [j["audit_ids"] for j in home["jobs"]] == [[waits]]
    assert _home(api, camera_id=cam)["jobs"] == []


@mock_aws
def test_with_keeping_on_the_worklist_counts_only_what_will_be_asked(monkeypatch: pytest.MonkeyPatch):
    api, _ = _backend(monkeypatch)
    key_id = _answer_key(api)
    answers = [{"box_id": 1, "answer": "hot160"}, {"box_id": 2, "answer": "cheese145"}]
    for hour in range(10, 19):
        assert _save(api, _frame_to_label(hour), answers, email=ANN)[0] == 200
    (sheet,) = _sheets()
    sheet_boxes = len(json.loads(sheet["ai_boxes_json"]))
    # the sheet joins the shelf job of the day it entered the queue: the day of the frames, not of the wall clock
    _table("test-audits").update_item(
        Key={"store_id": "DEMO-S01", "audit_id": sheet["audit_id"]},
        UpdateExpression="SET sampled_at = :s",
        ExpressionAttributeValues={":s": f"{STUDIO_DAY}T09:00:00+07:00"},
    )
    shelf = [_th(1, 0), _th(2, 1, KEEP_B)]
    _labelled(_hourly("TRN", "06:20"), "06:20", shelf, _rights(1, 2))
    same = _studio_frame(_hourly("AUD", "07:00"), "07:00", shelf)
    new = _studio_frame(_hourly("TRN", "08:00"), "08:00", [*shelf, _th(3, 2)])
    # keeping off: every box of both frames, and the sheet's
    off = [j for j in _home(api, email=ANN)["jobs"] if sheet["audit_id"] in j["audit_ids"]]
    assert [(j["boxes"], j["asks"], j["kept"], j["closed"]) for j in off] == [(2 + 3 + sheet_boxes,) * 2 + (0, 0)]
    monkeypatch.setenv("LABEL_KEEP", "1")
    (job,) = [j for j in _home(api, email=ANN)["jobs"] if sheet["audit_id"] in j["audit_ids"]]
    # the first frame closed by itself on the opening: only the third frame (one new box) waits, and the sheet
    assert _audits()[same]["keep_closed"] is True and job["audit_ids"] == [new, sheet["audit_id"]]
    assert (job["boxes"], job["kept"], job["asks"], job["closed"], job["about"]) == (
        3 + sheet_boxes,
        2,
        1 + sheet_boxes,
        0,
        False,
    )
    assert job["asks"] < job["boxes"] and job["kept"] > 0 and job["minutes"] == 1
    assert "look" not in json.dumps(job) and "kept_from" not in json.dumps(job) and key_id not in json.dumps(job)


@mock_aws
def test_with_label_keep_lost_0_no_lost_spot_is_served(monkeypatch: pytest.MonkeyPatch):
    api, _ = _backend(monkeypatch)
    monkeypatch.setenv("LABEL_KEEP", "1")
    first = _labelled(_hourly("TRN", "06:20"), "06:20", [_th(1, 0), _th(2, 1, KEEP_B)], _rights(1, 2))
    frame = _studio_frame(_hourly("AUD", "07:00"), "07:00", [_th(1, 0)])
    assert [s["lost_id"] for s in _studio(api, frame)["lost"]] == [f"{first}#2"]
    monkeypatch.setenv("LABEL_KEEP_LOST", "0")
    studio = _studio(api, frame)
    assert studio["keeping"] is True and studio["lost"] == [] and studio["boxes"] == [_kept(1)]
    status, err = _put(api, frame, lost=[{"lost_id": f"{first}#2", "result": "gone"}])  # a spot it does not ask
    assert (status, err["error"]) == (409, "PLAN_CHANGED")
    assert _put(api, frame)[0] == 200
    row = _audits()[frame]
    assert "lost_json" not in row and json.loads(row["missed_json"]) == []
    assert [v["kept_from"] for v in json.loads(row["verdicts_json"])] == [f"{first}#1"]


@mock_aws
def test_with_keeping_off_the_same_frames_ask_every_box(monkeypatch: pytest.MonkeyPatch):
    api, _ = _backend(monkeypatch)
    shelf = [_th(1, 0), _th(2, 1, KEEP_B)]
    _labelled(_hourly("TRN", "06:20"), "06:20", shelf, _rights(1, 2))
    frame = _studio_frame(_hourly("AUD", "07:00"), "07:00", [*shelf, _th(3, 2)])
    cam = "CAM-S01-B"
    _labelled(_hourly("TRN", "06:20", cam), "06:20", shelf, _rights(1, 2), camera_id=cam)
    closable = _studio_frame(_hourly("AUD", "07:00", cam), "07:00", shelf, camera_id=cam)
    for value in (None, "0", "true"):  # only "1" turns keeping on
        if value is None:
            monkeypatch.delenv("LABEL_KEEP", raising=False)
        else:
            monkeypatch.setenv("LABEL_KEEP", value)
        studio = _studio(api, frame)
        assert studio["keeping"] is False and studio["boxes"] == _asked(1, 2, 3)
        assert (studio["lost"], studio["marks"], studio["check"], studio["prefill"]) == ([], [], None, [])
        assert _call(api, "GET", "/v1/model/audits", query={"days": "0"})[0] == 200
        assert _home(api)["keeping"] is False
        assert _audits()[closable]["status"] == "pending"
    status, err = _put(api, frame, answers=[{"box_id": 3, "answer": TH}])
    assert (status, err["error"]) == (400, "INVALID_ANSWERS") and "box 1" in err["message"]
    status, out = _put(api, frame, answers=[{"box_id": i, "answer": TH} for i in (1, 2, 3)])
    assert (status, out["closed"], out["next"]) == (200, [], None)
    assert all("kept_from" not in v for v in json.loads(_audits()[frame]["verdicts_json"]))


@mock_aws
def test_a_coverage_mismatch_is_409_and_a_content_error_is_400(monkeypatch: pytest.MonkeyPatch):
    api, _ = _backend(monkeypatch)
    monkeypatch.setenv("LABEL_KEEP", "1")
    first = _labelled(_hourly("TRN", "06:20"), "06:20", [_th(1, 0), _th(2, 1, KEEP_B)], _rights(1, 2))
    frame = _studio_frame(_hourly("AUD", "07:00"), "07:00", [_th(1, 0), _box(2, SPOTS[2])])  # a new can; one lost
    spot = f"{first}#2"
    answers, lost = [{"box_id": 2, "answer": "hot160"}], [{"lost_id": spot, "result": "gone"}]
    mismatches = [
        {"answers": []},  # the asked box
        {"lost": []},  # the lost spot
        {"lost": [*lost, {"lost_id": f"{first}#9", "result": "gone"}]},  # a spot this plan does not have
    ]
    for change in mismatches:
        status, err = _put(api, frame, **{"answers": answers, "lost": lost, **change})
        assert (status, err["error"]) == (409, "PLAN_CHANGED"), change
    content = [
        ({"answers": [{"box_id": 2, "answer": "nope123"}]}, "'nope123'"),
        ({"answers": [{"box_id": 2, "answer": "not_goods"}]}, "box 2 cannot be not goods"),
        ({"answers": [*answers, {"box_id": [2], "answer": "hot160"}]}, "box [2] is not in this frame"),
        ({"lost": [{"lost_id": spot, "result": "maybe"}]}, "still, gone or other"),
        ({"lost": [{"lost_id": spot, "result": "other"}]}, "a product"),
        ({"lost": [{"lost_id": spot, "result": "other", "answer": "nope123"}]}, "a product"),
        ({"lost": [*lost, *lost]}, "more than one result"),
        ({"lost": ["gone"]}, "lost"),
        ({"missed": [{"sku_id": "hot160", "x": "a", "y": 1}]}, "numbers x and y"),
        ({"check": {"box_id": 1, "first": 5}}, "check"),
    ]
    for change, said in content:
        status, err = _put(api, frame, **{"answers": answers, "lost": lost, **change})
        assert (status, err["error"]) == (400, "INVALID_ANSWERS") and said in err["message"], change
    _untouched(frame)
    # with keeping off the same missing answer is the 400 it always was
    monkeypatch.setenv("LABEL_KEEP", "0")
    status, err = _put(api, frame, answers=[])
    assert (status, err["error"]) == (400, "INVALID_ANSWERS")
    monkeypatch.setenv("LABEL_KEEP", "1")
    assert _put(api, frame, answers=answers, lost=lost)[0] == 200
    row = _audits()[frame]
    assert json.loads(row["missed_json"]) == []  # gone: nothing stored for that can
    assert json.loads(row["lost_json"]) == [
        {"lost_id": spot, "box": [200, 100, 40, 60], "answer": TH, "kept_from": spot, "result": "gone"}
    ]


@mock_aws
def test_a_kept_mark_the_person_leaves_keeps_its_source_and_one_they_remove_is_gone(monkeypatch: pytest.MonkeyPatch):
    api, _ = _backend(monkeypatch)
    monkeypatch.setenv("LABEL_KEEP", "1")
    dawn = _labelled(_hourly("TRN", "05:50"), "05:50", [_th(1, 0)], _rights(1))
    left = {"sku_id": "TMP-MLK-TH-01", "x": 600, "y": 130}
    group = {"sku_id": None, "look_alikes": SLIDE, "x": 700, "y": 130}
    removed = {"sku_id": "TMP-MLK-TH-02", "x": 800, "y": 130}
    missed = [left, {**group, "kept_from": f"{dawn}#4"}, {**removed, "kept_from": "AUD-CAM-S01-A-20261202-23"}]
    first = _labelled(_hourly("AUD", "06:20"), "06:20", [_th(1, 0)], _rights(1), missed=missed)
    frame = _studio_frame(_hourly("TRN", "07:00"), "07:00", [_th(1, 0), _th(2, 2)])  # a pack at a new place
    assert _studio(api, frame)["marks"] == [
        {**left, "kept": True, "from_time": "06:20"},
        {**group, "kept": True, "from_time": "05:50"},
        {**removed, "kept": True, "from_time": None},  # kept from a frame of another day: no time to show
    ]
    # the person leaves two of them, removes the third, and marks two cans of their own: one where the removed one
    # was, but another product
    mine = [{"sku_id": TH, "x": 900, "y": 130}, {"sku_id": TH, "x": 800, "y": 130}]
    assert _put(api, frame, answers=[{"box_id": 2, "answer": TH}], missed=[left, group, *mine])[0] == 200
    assert json.loads(_audits()[frame]["missed_json"]) == [
        {**left, "kept_from": first},
        {**group, "kept_from": f"{dawn}#4"},
        *mine,
    ]


@mock_aws
def test_a_lost_spot_answered_other_stores_the_chosen_product_without_a_source(monkeypatch: pytest.MonkeyPatch):
    api, _ = _backend(monkeypatch)
    monkeypatch.setenv("LABEL_KEEP", "1")
    first = _labelled(_hourly("TRN", "06:20"), "06:20", [_th(1, 0), _th(2, 1, KEEP_B)], _rights(1, 2))
    frame = _studio_frame(_hourly("AUD", "07:00"), "07:00", [_th(1, 0)])
    spot = f"{first}#2"
    for wrong in ({}, {"answer": "nope123"}, {"answer": "not_ours"}):  # "other" takes a product of the catalogue
        status, err = _put(api, frame, lost=[{"lost_id": spot, "result": "other", **wrong}])
        assert (status, err["error"]) == (400, "INVALID_ANSWERS"), wrong
    _untouched(frame)
    status, _ = _put(api, frame, lost=[{"lost_id": spot, "result": "other", "answer": "TMP-MLK-TH-02"}])
    assert status == 200
    row = _audits()[frame]
    assert json.loads(row["missed_json"]) == [{"sku_id": "TMP-MLK-TH-02", "x": 220, "y": 130}]
    record = {"lost_id": spot, "box": [200, 100, 40, 60], "answer": TH, "kept_from": spot}
    assert json.loads(row["lost_json"]) == [{**record, "result": "other", "other": "TMP-MLK-TH-02"}]


@mock_aws
def test_a_right_given_with_the_name_shown_on_a_look_alike_box_is_asked_again(monkeypatch: pytest.MonkeyPatch):
    api, _ = _backend(monkeypatch)
    monkeypatch.setenv("LABEL_KEEP", "1")
    # box 1: "Slide Hot & Spicy" called Right while its name was shown (the old audit route, or a machine): a mask,
    # nothing about the flavour (Ruling R24); box 2: the same can picked blind; box 3: a TH pack, whose name is shown
    shown = [{"box_id": 1, "verdict": "correct"}, {"box_id": 2, "verdict": "correct", "blind": True}, *_rights(3)]
    shelf = [_box(1, SPOTS[0]), _box(2, SPOTS[1], KEEP_B), _th(3, 2)]
    _labelled(_hourly("TRN", "06:20"), "06:20", shelf, shown)
    frame = _studio_frame(_hourly("AUD", "07:00"), "07:00", shelf)
    view = _call(api, "GET", f"/v1/label/frames/{frame}")[1]
    boxes = view["studio"]["boxes"]
    assert boxes == [{"box_id": 1, "state": "ask", "reason": "new"}, _kept(2, "hot160"), _kept(3)]
    served = next(b for b in view["ai_boxes"] if b["box_id"] == 1)
    entries = [{k: v for k, v in served.items() if k != "look_alikes"}, boxes[0]]
    entries += [v for v in view["verdicts"] if v["box_id"] == 1] + view["studio"]["marks"] + view["studio"]["lost"]
    assert "hot160" not in json.dumps(entries)
    # nor is the frame closed by the walk: it waits for a person to name that can
    assert _call(api, "GET", "/v1/model/audits", query={"days": "0"})[0] == 200
    assert _audits()[frame]["status"] == "pending"


@mock_aws
def test_a_malformed_row_in_the_day_does_not_break_the_frame(monkeypatch: pytest.MonkeyPatch, capsys):  # R25
    api, _ = _backend(monkeypatch)
    monkeypatch.setenv("LABEL_KEEP", "1")
    shelf = [_th(1, 0), _th(2, 1, KEEP_B)]
    no_place = json.dumps([{"box_id": 1, "sku_id": TH}])
    # camera -> what the 06:40 row holds that cannot be a frame, that row's status, and what any route that reads the
    # row itself answers for it, with keeping on or off (the plain audit route gives the same)
    bad_rows = {
        "CAM-S01-A": ({"verdicts_json": "[1]"}, "done", 500),  # a verdict that is no object
        "CAM-S01-B": ({"ai_boxes_json": '{"a": 1}'}, "done", 500),  # boxes that are no list
        "CAM-S01-C": ({"missed_json": json.dumps([{"sku_id": TH, "y": 130}])}, "done", 200),  # a mark without x
        "CAM-S01-D": ({"ai_boxes_json": no_place}, "done", 200),  # a box without a place
        "CAM-S01-E": ({"ai_boxes_json": no_place}, "pending", 200),  # unreadable and still waiting
        # JSON that does not parse, labelled just now: the opening page reads it (M9: it reads the frames labelled in
        # its last days, whatever today's date)
        "CAM-S01-F": ({"verdicts_json": "[{broken", "labeled_at": _just_now()}, "done", 400),
    }
    days = {}
    for cam, (bad, status, _) in bad_rows.items():
        _labelled(_hourly("TRN", "06:20", cam), "06:20", shelf, _rights(1, 2), camera_id=cam)
        bad_id = _hourly("AUD", "06:40", cam)
        if status == "done":
            _labelled(bad_id, "06:40", shelf, _rights(1, 2), camera_id=cam, **bad)
        else:
            _studio_frame(bad_id, "06:40", shelf, camera_id=cam, **bad)
        frame = _studio_frame(_hourly("TRN", "07:00", cam), "07:00", [*shelf, _th(3, 2)], camera_id=cam)
        closable = _studio_frame(_hourly("AUD", "07:20", cam), "07:20", [*shelf, _th(3, 2)], camera_id=cam)
        days[cam] = (bad_id, frame, closable)
    capsys.readouterr()
    # the queue and the opening page walk every one of these days first
    assert _call(api, "GET", "/v1/model/audits", query={"days": "0"})[0] == 200
    assert _call(api, "GET", "/v1/label/home")[0] == 200
    for cam, (_, frame, closable) in days.items():
        # the rest of the day keeps keeping: the good frame's answers are kept and only the new pack is asked
        studio = _studio(api, frame)
        new = {"box_id": 3, "state": "ask", "reason": "new"}
        assert studio["keeping"] is True and studio["boxes"] == [_kept(1), _kept(2), new], cam
        status, out = _put(api, frame, answers=[{"box_id": 3, "answer": TH}])
        assert (status, out["closed"], out["next"]) == (200, [closable], None), cam
    for cam, (bad_id, _, _) in days.items():
        # the row itself, and its camera's opening page, answer as they do with keeping off: nothing of it is keeping's
        path = f"/v1/label/frames/{bad_id}"
        on, home_on = _call(api, "GET", path), _call(api, "GET", "/v1/label/home", query={"camera_id": cam})
        monkeypatch.setenv("LABEL_KEEP", "0")
        off, home_off = _call(api, "GET", path), _call(api, "GET", "/v1/label/home", query={"camera_id": cam})
        plain = _call(api, "GET", f"/v1/model/audits/{bad_id}")[0]
        monkeypatch.setenv("LABEL_KEEP", "1")
        assert on[0] == off[0] == plain == bad_rows[cam][2], cam
        if on[0] == 200:
            assert on[1]["studio"] == {**off[1]["studio"], "keeping": True}
            assert _but(on[1], "studio", "frame_url") == _but(off[1], "studio", "frame_url")
        else:
            assert on[1] == off[1]
        # the home parses every waiting row and every row labelled in its last days
        assert home_on[0] == home_off[0] == (400 if cam == "CAM-S01-F" else 200), cam
    logged = [json.loads(line) for line in capsys.readouterr().out.splitlines() if line.startswith("{")]
    named = [entry["keep_row_unreadable"] for entry in logged if "keep_row_unreadable" in entry]
    assert set(named) == {bad_id for bad_id, _, _ in days.values()}


@mock_aws
def test_a_kept_answer_shows_the_time_a_person_gave_it_also_through_a_closed_frame(monkeypatch: pytest.MonkeyPatch):
    api, _ = _backend(monkeypatch)
    monkeypatch.setenv("LABEL_KEEP", "1")
    five = [_th(i + 1, i) for i in range(5)]
    _labelled(_hourly("TRN", "06:20"), "06:20", five, _rights(1, 2, 3, 4, 5))  # a person answers at 06:20
    closes = _studio_frame(_hourly("AUD", "06:40"), "06:40", five)
    assert _call(api, "GET", "/v1/model/audits", query={"days": "0"})[0] == 200
    assert _audits()[closes]["keep_closed"] is True  # kept and closed at 06:40
    frame = _studio_frame(_hourly("TRN", "07:10"), "07:10", [*five, _th(6, 5)])
    studio = _studio(api, frame)
    check = studio["check"]
    assert check in (1, 2, 3, 4, 5)
    for entry in studio["boxes"][:5]:  # the newest answer at each place is the 06:40 one, given at 06:20
        shown = entry["earlier"] if entry["box_id"] == check else entry
        assert shown["from_time"] == "06:20", entry


@mock_aws
def test_a_frame_without_a_plan_is_served_as_with_keeping_off(monkeypatch: pytest.MonkeyPatch):
    api, _ = _backend(monkeypatch)
    _labelled(_hourly("TRN", "06:20"), "06:20", [_th(1, 0), _th(2, 1)], _rights(1, 2))
    review = _review_frame()  # 06:55, a "?" can and two the machine accepted
    touched = _studio_frame(_hourly("AUD", "07:00"), "07:00", [_th(1, 0), _th(2, 1)], _rights(1))  # holds an answer
    off = {audit_id: _call(api, "GET", f"/v1/label/frames/{audit_id}")[1] for audit_id in (review, touched)}
    monkeypatch.setenv("LABEL_KEEP", "1")
    for audit_id in (review, touched):
        on = _call(api, "GET", f"/v1/label/frames/{audit_id}")[1]
        assert on["studio"] == {**off[audit_id]["studio"], "keeping": True}
        assert _but(on, "studio", "frame_url") == _but(off[audit_id], "studio", "frame_url")
    assert off[touched]["studio"]["boxes"] == _asked(1, 2)
    assert off[touched]["studio"]["prefill"] == [{"box_id": 1, "answer": TH}]
    # and its save asks every box, as with keeping off
    status, err = _put(api, touched, answers=[{"box_id": 2, "answer": TH}])
    assert (status, err["error"]) == (400, "INVALID_ANSWERS") and "box 1" in err["message"]


@mock_aws
def test_the_look_and_the_source_never_reach_the_browser(monkeypatch: pytest.MonkeyPatch):
    api, _ = _backend(monkeypatch)
    monkeypatch.setenv("LABEL_KEEP", "1")
    person = [{"box_id": 1, "verdict": "wrong_sku", "true_sku_id": "original145", "blind": True}, *_rights(2, 3)]
    mark = {"sku_id": TH, "x": 900, "y": 130}
    shelf = [_box(1, SPOTS[0]), _th(2, 1, KEEP_B)]
    first = _labelled(_hourly("TRN", "06:20"), "06:20", [*shelf, _th(3, 4)], person, missed=[mark])
    frame = _studio_frame(_hourly("AUD", "07:00"), "07:00", [*shelf, _th(3, 2)])  # SPOTS[4] lost, SPOTS[2] new
    after = _studio_frame(_hourly("TRN", "07:20"), "07:20", [*shelf, _th(3, 2)])
    opened = _call(api, "GET", f"/v1/label/frames/{frame}")[1]
    assert opened["studio"]["marks"] and opened["studio"]["lost"]
    lost = [{"lost_id": f"{first}#3", "result": "still"}]
    status, saved = _put(api, frame, answers=[{"box_id": 3, "answer": TH}], lost=lost, missed=[mark])
    assert status == 200 and saved["closed"] == [after]
    answers = [
        opened,
        saved,
        _call(api, "GET", f"/v1/label/frames/{after}")[1],
        _call(api, "GET", f"/v1/model/audits/{after}")[1],
        _call(api, "GET", f"/v1/model/audits/{frame}")[1],
        _call(api, "GET", "/v1/model/audits", query={"days": "0"})[1],
        _home(api),
    ]
    for answer in answers:
        text = json.dumps(answer)
        assert '"look"' not in text and "kept_from" not in text
    # while the table holds both
    row = _audits()[after]
    assert (
        "kept_from" in row["verdicts_json"] and "kept_from" in row["missed_json"] and '"look"' in row["ai_boxes_json"]
    )


# --- A corrected source answer, and the save of a frame already done (plan 2026-12-03-label-studio, Task 17) --------


def _list_walk(api) -> None:
    """GET /model/audits, which with keeping on first closes every frame the system can close."""
    assert _call(api, "GET", "/v1/model/audits", query={"days": "0"})[0] == 200


@mock_aws
def test_saving_a_done_frame_again_moves_what_was_kept_from_it(monkeypatch: pytest.MonkeyPatch, capsys):
    api, _ = _backend(monkeypatch)
    monkeypatch.setenv("LABEL_KEEP", "1")
    shelf = [_box(1, SPOTS[0]), _th(2, 1, KEEP_B)]  # box 1 a Slide can the model named hot160, shown as "?"
    first = _studio_frame(_hourly("TRN", "06:20"), "06:20", shelf)
    kept = [_studio_frame(_hourly(kind, hhmm), hhmm, shelf) for kind, hhmm in (("AUD", "06:40"), ("TRN", "07:10"))]
    answers = [{"box_id": 1, "answer": "hot160"}, {"box_id": 2, "answer": TH}]
    status, out = _put(api, first, answers=answers)
    assert (status, out["closed"]) == (200, kept)
    before = {audit_id: _audits()[audit_id] for audit_id in kept}
    # 06:20 opened again from the day strip: done, every box asked, its answers filled in; box 1 is corrected
    studio = _studio(api, first)
    assert studio["boxes"] == _asked(1, 2) and studio["prefill"] == answers
    capsys.readouterr()
    status, out = _put(api, first, answers=[{"box_id": 1, "answer": "original145"}, answers[1]])
    assert (status, out["closed"], out["next"]) == (200, [], None)
    # one line says which sources were corrected, so a save that dies before they are followed can be finished by hand
    logged = [json.loads(line) for line in capsys.readouterr().out.splitlines() if line.startswith("{")]
    assert [entry for entry in logged if "keep_corrected" in entry] == [
        {"keep_corrected": first, "sources": [f"{first}#1"]}
    ]
    for audit_id in kept:
        row, old = _audits()[audit_id], before[audit_id]
        (one, two), (old_one, old_two) = json.loads(row["verdicts_json"]), json.loads(old["verdicts_json"])
        assert api.keep.answer_of(shelf[0], old_one) == "hot160"
        assert api.keep.answer_of(shelf[0], one) == "original145"  # it follows its source ...
        assert one["kept_from"] == old_one["kept_from"] == f"{first}#1"  # ... which it still names
        assert json.dumps(two) == json.dumps(old_two) and two["kept_from"] == f"{first}#2"  # the rest as it was
        # still the system's frame: who closed it, when, under which rule and with which marks did not move
        assert _but(row, "verdicts_json") == _but(old, "verdicts_json") and row["labeled_by"] == "keep"
    assert _stored_verdicts(first) == [  # the frame corrected holds the person's answers, without a source
        {"box_id": 1, "verdict": "wrong_sku", "true_sku_id": "original145", "blind": True},
        {"box_id": 2, "verdict": "correct"},
    ]


@mock_aws
def test_a_frame_the_system_closed_saved_by_a_person_is_theirs(monkeypatch: pytest.MonkeyPatch):
    api, _ = _backend(monkeypatch)
    monkeypatch.setenv("LABEL_KEEP", "1")
    shelf = [_th(1, 0), _th(2, 1, KEEP_B), _box(3, SPOTS[2])]
    person = [*_rights(1, 2), {"box_id": 3, "verdict": "wrong_sku", "true_sku_id": "cheese145", "blind": True}]
    mark = {"sku_id": "TMP-MLK-TH-02", "x": 900, "y": 130}
    first = _labelled(_hourly("TRN", "06:20"), "06:20", shelf, person, missed=[mark])
    closed = _studio_frame(_hourly("AUD", "06:40"), "06:40", shelf)
    after = _studio_frame(_hourly("TRN", "07:10"), "07:10", shelf)
    _list_walk(api)
    system, stored = _audits()[closed], _stored_verdicts(closed)
    assert (system["labeled_by"], system["keep_closed"]) == ("keep", True) and "misses_checked" not in system
    assert [v["kept_from"] for v in stored] == [f"{first}#1", f"{first}#2", f"{first}#3"]
    following = _audits()[after]
    assert following["keep_closed"] is True
    # a person opens it from the day strip: every box asked, the kept answers filled in, the kept mark shown
    view = _call(api, "GET", f"/v1/label/frames/{closed}")[1]
    prefill = [{"box_id": 1, "answer": TH}, {"box_id": 2, "answer": TH}, {"box_id": 3, "answer": "cheese145"}]
    assert view["studio"]["boxes"] == _asked(1, 2, 3) and view["studio"]["prefill"] == prefill
    assert view["missed"] == [mark]
    # they leave boxes 1 and 3 and the mark as they are, change box 2, and mark a can of their own
    mine = {"sku_id": TH, "x": 1000, "y": 130}
    answers = [prefill[0], {"box_id": 2, "answer": "TMP-MLK-TH-01"}, prefill[2]]
    status, out = _put(api, closed, answers=answers, missed=[*view["missed"], mine])
    assert (status, out["closed"], out["next"]) == (200, [], None)
    row = _audits()[closed]
    assert (row["status"], row["labeled_by"], row["misses_checked"], row["label_rule"]) == (
        "done",
        "tester@datagent.io",
        True,
        "B",
    )
    assert "keep_closed" not in row
    assert json.loads(row["verdicts_json"]) == [
        stored[0],  # left alone: still the kept answer, naming where a person gave it
        {"box_id": 2, "verdict": "wrong_sku", "true_sku_id": "TMP-MLK-TH-01"},  # changed: the person's, no source
        stored[2],
    ]
    assert json.loads(row["missed_json"]) == [{**mark, "kept_from": first}, mine]
    # box 2 was itself kept: the frame after it, kept from the same 06:20 answer, is not touched
    assert _audits()[after] == following
    # and the day strip no longer shows the frame as kept
    assert [d["status"] for d in out["saved"]["studio"]["day"] if d["audit_id"] == closed] == ["done"]


@mock_aws
def test_a_stale_save_on_a_frame_the_system_just_closed_is_409(monkeypatch: pytest.MonkeyPatch):
    api, _ = _backend(monkeypatch)
    monkeypatch.setenv("LABEL_KEEP", "1")
    first = _labelled(_hourly("TRN", "06:20"), "06:20", [_th(1, 0), _th(2, 1, KEEP_B, "TMP-MLK-TH-01")], _rights(1, 2))
    frame = _studio_frame(_hourly("AUD", "06:40"), "06:40", [_th(1, 0)])  # the second pack has no box here now
    spot = f"{first}#2"
    opened = _studio(api, frame)
    assert opened["boxes"] == [_kept(1)] and [s["lost_id"] for s in opened["lost"]] == [spot]
    # meanwhile 06:20 is corrected: that pack was not ours, so 06:40 has nothing left to ask and the system closes it
    status, out = _put(api, first, answers=[{"box_id": 1, "answer": TH}, {"box_id": 2, "answer": "not_ours"}])
    assert (status, out["closed"]) == (200, [frame])
    before = _audits()[frame]
    assert before["keep_closed"] is True
    # the browser still showing the 06:40 it opened saves what it showed: refused, nothing stored
    status, err = _put(api, frame, lost=[{"lost_id": spot, "result": "still"}])
    assert (status, err["error"]) == (409, "PLAN_CHANGED") and "box 1" in err["message"]
    assert _audits()[frame] == before


@mock_aws
def test_the_kept_answers_follow_before_the_walk_so_a_frame_the_correction_frees_closes(
    monkeypatch: pytest.MonkeyPatch,
):
    api, _ = _backend(monkeypatch)
    monkeypatch.setenv("LABEL_KEEP", "1")
    shelf = [_th(1, 0), _th(2, 1, KEEP_B, "TMP-MLK-TH-01")]
    first = _labelled(_hourly("TRN", "06:20"), "06:20", shelf, _rights(1, 2))
    kept = _studio_frame(_hourly("AUD", "06:40"), "06:40", shelf)
    _list_walk(api)
    assert _audits()[kept]["keep_closed"] is True
    frame = _studio_frame(_hourly("TRN", "07:10"), "07:10", [_th(1, 0)])  # the second pack has no box here now
    assert [s["lost_id"] for s in _studio(api, frame)["lost"]] == [f"{kept}#2"]  # asked from what 06:40 kept
    # 06:20 corrected: that pack was not ours. 06:40 follows first, so the walk sees nothing left to ask at 07:10
    status, out = _put(api, first, answers=[{"box_id": 1, "answer": TH}, {"box_id": 2, "answer": "not_ours"}])
    assert (status, out["closed"], out["next"]) == (200, [frame], None)
    assert _stored_verdicts(kept)[1] == {"box_id": 2, "verdict": "not_product", "kept_from": f"{first}#2"}
    assert [v["kept_from"] for v in _stored_verdicts(frame)] == [f"{first}#1"]
    assert json.loads(_audits()[frame]["missed_json"]) == [] and "lost_json" not in _audits()[frame]


@mock_aws
def test_a_persons_save_always_clears_keep_closed(monkeypatch: pytest.MonkeyPatch):
    api, _ = _backend(monkeypatch)
    monkeypatch.setenv("LABEL_KEEP", "1")
    shelf = [_th(1, 0), _th(2, 1, KEEP_B)]
    _labelled(_hourly("TRN", "06:20"), "06:20", shelf, _rights(1, 2))
    # the planned path: a person has 06:40 open (nothing new in it: every box kept) and saves it, and the list's walk
    # closes it between the server's read of the plan and its write
    racing = _studio_frame(_hourly("AUD", "06:40"), "06:40", shelf)
    assert _studio(api, racing)["boxes"] == [_kept(1), _kept(2)]
    planned_save = api._planned_save

    def closed_meanwhile(audit, *args):
        _list_walk(api)
        assert _audits()[audit["audit_id"]]["keep_closed"] is True
        return planned_save(audit, *args)

    monkeypatch.setattr(api, "_planned_save", closed_meanwhile)
    assert _put(api, racing)[0] == 200
    monkeypatch.setattr(api, "_planned_save", planned_save)
    # rows that carry keep_closed and wait again (reopened after the system closed them): the studio's save and the
    # old audit route
    reopened = {"labeled_by": "keep", "keep_closed": True}
    studio = _studio_frame(_hourly("TRN", "07:10"), "07:10", shelf, **reopened)
    old_route = _studio_frame(_hourly("AUD", "07:40"), "07:40", shelf, **reopened)
    assert _put(api, studio, answers=[{"box_id": 1, "answer": TH}, {"box_id": 2, "answer": TH}])[0] == 200
    body = {"verdicts": _rights(1, 2), "missed": [], "misses_checked": True}
    assert _call(api, "PUT", f"/v1/model/audits/{old_route}", body=body)[0] == 200
    for audit_id in (racing, studio, old_route):
        row = _audits()[audit_id]
        assert "keep_closed" not in row, audit_id
        assert (row["status"], row["labeled_by"], row["misses_checked"]) == ("done", "tester@datagent.io", True)


@mock_aws
def test_a_skip_clears_keep_closed(monkeypatch: pytest.MonkeyPatch):
    api, _ = _backend(monkeypatch)
    monkeypatch.setenv("LABEL_KEEP", "1")
    shelf = [_th(1, 0), _th(2, 1, KEEP_B)]
    _labelled(_hourly("TRN", "06:20"), "06:20", shelf, _rights(1, 2))
    closed = [_studio_frame(_hourly(kind, hhmm), hhmm, shelf) for kind, hhmm in (("AUD", "06:40"), ("TRN", "07:10"))]
    _list_walk(api)
    assert all(_audits()[audit_id]["keep_closed"] is True for audit_id in closed)
    for audit_id, keeping in zip(closed, ("1", "0"), strict=True):  # with keeping on and off
        monkeypatch.setenv("LABEL_KEEP", keeping)
        status, body = _call(api, "POST", f"/v1/model/audits/{audit_id}/skip", body={"reason": "blurry"})
        assert (status, body["status"]) == (200, "skipped")
        row = _audits()[audit_id]
        assert "keep_closed" not in row, keeping
        assert (row["status"], row["labeled_by"], row["skip_reason"]) == ("skipped", "tester@datagent.io", "blurry")


@mock_aws
def test_with_keeping_off_a_done_frame_saves_as_before(monkeypatch: pytest.MonkeyPatch):
    api, _ = _backend(monkeypatch)
    monkeypatch.setenv("LABEL_KEEP", "1")
    shelf = [_box(1, SPOTS[0]), _th(2, 1, KEEP_B)]
    first = _studio_frame(_hourly("TRN", "06:20"), "06:20", shelf)
    kept = _studio_frame(_hourly("AUD", "06:40"), "06:40", shelf)
    answers = [{"box_id": 1, "answer": "hot160"}, {"box_id": 2, "answer": TH}]
    assert _put(api, first, answers=answers)[1]["closed"] == [kept]
    could_close = _studio_frame(_hourly("TRN", "07:10"), "07:10", shelf)  # sampled since, nothing new in it
    monkeypatch.setenv("LABEL_KEEP", "0")
    before = _audits()[kept]
    # an answer missing is the 400 it always was
    status, err = _put(api, first, answers=answers[1:])
    assert (status, err["error"]) == (400, "INVALID_ANSWERS") and "box 1" in err["message"]
    # the correction is stored and what was kept from it follows it (I6); nothing is closed and nothing is walked
    status, out = _put(api, first, answers=[{"box_id": 1, "answer": "original145"}, answers[1]])
    assert (status, out["closed"], out["next"]) == (200, [], None)
    assert _stored_verdicts(first)[0] == {
        "box_id": 1,
        "verdict": "wrong_sku",
        "true_sku_id": "original145",
        "blind": True,
    }
    one, two = _stored_verdicts(kept)
    assert api.keep.answer_of(shelf[0], one) == "original145" and one["kept_from"] == f"{first}#1"
    assert two == json.loads(before["verdicts_json"])[1]
    assert _but(_audits()[kept], "verdicts_json") == _but(before, "verdicts_json")  # still the system's frame
    assert _audits()[could_close]["status"] == "pending"
    # the frame the system closed, saved by a person: theirs, and what they left alone is still the kept answer
    followed = _audits()[kept]
    status, out = _put(api, kept, answers=[{"box_id": 1, "answer": "original145"}, answers[1]])
    assert (status, out["closed"], out["next"]) == (200, [], None)
    row = _audits()[kept]
    assert "keep_closed" not in row and (row["labeled_by"], row["misses_checked"]) == ("tester@datagent.io", True)
    assert row["verdicts_json"] == followed["verdicts_json"]
    assert _audits()[could_close]["status"] == "pending"


@mock_aws
def test_correcting_a_review_frames_answer_moves_what_was_kept_from_it_without_a_walk(monkeypatch: pytest.MonkeyPatch):
    api, _ = _backend(monkeypatch)
    monkeypatch.setenv("LABEL_KEEP", "1")
    shelf = [_th(1, 0), _th(2, 1, KEEP_B)]
    review = _labelled(REVIEW, "06:20", shelf, _rights(1, 2), purpose="review")  # a done review frame gives too
    kept = _studio_frame(_hourly("AUD", "06:40"), "06:40", shelf)
    _list_walk(api)
    assert [v["kept_from"] for v in _stored_verdicts(kept)] == [f"{review}#1", f"{review}#2"]
    could_close = _studio_frame(_hourly("TRN", "07:10"), "07:10", shelf)  # sampled since, nothing new in it
    status, out = _put(api, review, answers=[{"box_id": 1, "answer": TH}, {"box_id": 2, "answer": "TMP-MLK-TH-01"}])
    assert (status, out["closed"], out["next"]) == (200, [], None)  # a review frame's save walks nothing, as before
    two = {"box_id": 2, "verdict": "wrong_sku", "true_sku_id": "TMP-MLK-TH-01", "kept_from": f"{review}#2"}
    assert _stored_verdicts(kept) == [{"box_id": 1, "verdict": "correct", "kept_from": f"{review}#1"}, two]
    assert _audits()[could_close]["status"] == "pending"


# --- The whole-branch review's fix wave (final-findings.md) ------------------------------------------------------------

TH1 = "TMP-MLK-TH-01"


class _Watched:
    """The DynamoDB resource, where the audits table keeps every get_item's arguments and the ids every query brings
    back, and counts its scans."""

    def __init__(self, ddb):
        self.ddb, self.gets, self.queried, self.scans = ddb, [], [], 0

    def Table(self, name):  # noqa: N802 - the boto3 name
        table = self.ddb.Table(name)
        if name != "test-audits":
            return table
        watch = self

        class Audits:
            def __getattr__(self, attr):
                return getattr(table, attr)

            def get_item(self, **kwargs):
                watch.gets.append(kwargs)
                return table.get_item(**kwargs)

            def query(self, **kwargs):
                resp = table.query(**kwargs)
                watch.queried += [item["audit_id"] for item in resp.get("Items", [])]
                return resp

            def scan(self, **kwargs):
                watch.scans += 1
                return table.scan(**kwargs)

        return Audits()


def _watch(api, monkeypatch: pytest.MonkeyPatch) -> _Watched:
    real = api._clients
    watched: dict[str, _Watched] = {}

    def clients():
        s3, ddb = real()
        watched.setdefault("w", _Watched(ddb))
        watched["w"].ddb = ddb
        return s3, watched["w"]

    monkeypatch.setattr(api, "_clients", clients)
    clients()
    return watched["w"]


@mock_aws
def test_a_look_back_saved_after_its_frame_changed_is_refused_and_stores_nothing(monkeypatch: pytest.MonkeyPatch):
    api, _ = _backend(monkeypatch)
    monkeypatch.setenv("LABEL_KEEP", "1")
    shelf = [_th(1, 0), _th(2, 1, KEEP_B)]
    first = _labelled(_hourly("TRN", "06:20"), "06:20", shelf, _rights(1, 2))
    second = _studio_frame(_hourly("AUD", "07:00"), "07:00", shelf)
    third = _studio_frame(_hourly("TRN", "07:20"), "07:20", [*shelf, _th(3, 2)])  # waits: something new
    _home(api)  # the walk closes `second`
    assert _audits()[second]["keep_closed"] is True
    # Binh opens `second` from the day strip: a finished frame carries the version of its stored answers
    opened = _studio(api, second)
    version = opened["version"]
    assert re.fullmatch(r"[0-9a-f]{16}", version) and _studio(api, second)["version"] == version
    assert "verdicts_json" not in json.dumps(opened) and "kept_from" not in json.dumps(opened)
    # meanwhile Ann corrects box 1 of `first`, and the kept answer follows into `second`
    assert _put(api, first, answers=[{"box_id": 1, "answer": TH1}, {"box_id": 2, "answer": TH}])[0] == 200
    before = _audits()[second]
    # Binh saves the look back unchanged, with the answers read before the correction: refused, nothing stored
    body = {"answers": opened["prefill"], **NOTHING_ELSE, "version": version}
    status, err = _call(api, "PUT", f"/v1/label/frames/{second}", body=body, email=BINH)
    assert (status, err["error"]) == (409, "FRAME_CHANGED")
    assert _audits()[second] == before
    assert _studio(api, third)["boxes"][0] == _kept(1, TH1)  # what waits keeps the corrected answer
    # read again: the answers as they are now, under another version; saved with it, the frame is Binh's
    again = _studio(api, second)
    assert again["version"] != version and again["prefill"][0] == {"box_id": 1, "answer": TH1}
    body = {"answers": again["prefill"], **NOTHING_ELSE, "version": again["version"]}
    assert _call(api, "PUT", f"/v1/label/frames/{second}", body=body, email=BINH)[0] == 200
    row = _audits()[second]
    assert row["labeled_by"] == BINH and "keep_closed" not in row
    one = {"box_id": 1, "verdict": "wrong_sku", "true_sku_id": TH1, "kept_from": f"{first}#1"}
    assert _stored_verdicts(second)[0] == one  # left alone: still the answer kept from Ann's correction


@mock_aws
def test_only_a_finished_frame_has_a_version_and_a_body_without_one_saves_as_before(monkeypatch: pytest.MonkeyPatch):
    api, _ = _backend(monkeypatch)  # keeping off: the version is checked all the same
    frame = _studio_frame(_hourly("AUD", "07:00"), "07:00", [_th(1, 0)])
    assert "version" not in _studio(api, frame)
    # a waiting frame has no version: one sent with its save is not looked at
    assert _put(api, frame, answers=[{"box_id": 1, "answer": TH}], version="0123456789abcdef")[0] == 200
    version = _studio(api, frame)["version"]
    assert _put(api, frame, answers=[{"box_id": 1, "answer": TH1}], version=version)[0] == 200  # the current one
    before = _audits()[frame]
    status, err = _put(api, frame, answers=[{"box_id": 1, "answer": TH}], version=version)  # now an old one
    assert (status, err["error"]) == (409, "FRAME_CHANGED") and _audits()[frame] == before
    # a body without a version (the old website never calls this route) is saved as today
    assert _put(api, frame, answers=[{"box_id": 1, "answer": TH}])[0] == 200
    assert _stored_verdicts(frame) == [{"box_id": 1, "verdict": "correct"}]
    # a skipped frame is finished too
    skipped = _studio_frame(_hourly("TRN", "07:20"), "07:20", [_th(1, 0)], status="skipped", skip_reason="blurry")
    assert re.fullmatch(r"[0-9a-f]{16}", _studio(api, skipped)["version"])


@mock_aws
def test_the_studios_save_decides_on_the_row_read_strongly_consistent(monkeypatch: pytest.MonkeyPatch):  # M3
    api, _ = _backend(monkeypatch)
    monkeypatch.setenv("LABEL_KEEP", "1")
    shelf = [_th(1, 0), _th(2, 1, KEEP_B)]
    _labelled(_hourly("TRN", "06:20"), "06:20", shelf, _rights(1, 2))
    frame = _studio_frame(_hourly("AUD", "07:00"), "07:00", [*shelf, _th(3, 2)])  # box 3 is new: asked
    ddb = boto3.resource("dynamodb", region_name="ap-southeast-1")
    stale = api._find_audit(ddb, frame)  # pending: what a scan made just before Ann's save can still return
    assert _put(api, frame, answers=[{"box_id": 3, "answer": TH}])[0] == 200  # Ann's save
    before = _audits()[frame]
    find = api._find_audit
    monkeypatch.setattr(api, "_find_audit", lambda d, audit_id: stale if audit_id == frame else find(d, audit_id))
    watch = _watch(api, monkeypatch)
    body = {"answers": [{"box_id": 3, "answer": TH1}], **NOTHING_ELSE}  # made for the frame while it waited
    status, err = _call(api, "PUT", f"/v1/label/frames/{frame}", body=body, email=BINH)
    # the row read by its key says the frame is done: a done frame is asked in full, so the body is for another state
    assert (status, err["error"]) == (409, "PLAN_CHANGED") and _audits()[frame] == before
    assert watch.gets[0] == {"Key": {"store_id": "DEMO-S01", "audit_id": frame}, "ConsistentRead": True}


@mock_aws
def test_a_correction_made_while_keeping_is_off_reaches_the_answers_kept_from_it(monkeypatch: pytest.MonkeyPatch):
    api, _ = _backend(monkeypatch)
    monkeypatch.setenv("LABEL_KEEP", "1")
    shelf = [_th(1, 0), _th(2, 1, KEEP_B)]
    first = _labelled(_hourly("TRN", "06:20"), "06:20", shelf, _rights(1, 2))
    second = _studio_frame(_hourly("AUD", "07:00"), "07:00", shelf)
    could_close = _studio_frame(_hourly("TRN", "07:20"), "07:20", [*shelf, _th(3, 2)])
    _home(api)
    assert _audits()[second]["keep_closed"] is True
    monkeypatch.setenv("LABEL_KEEP", "0")
    status, out = _put(api, first, answers=[{"box_id": 1, "answer": TH1}, {"box_id": 2, "answer": TH}])
    assert (status, out["closed"], out["next"]) == (200, [], None)
    assert _stored_verdicts(second) == [
        {"box_id": 1, "verdict": "wrong_sku", "true_sku_id": TH1, "kept_from": f"{first}#1"},
        {"box_id": 2, "verdict": "correct", "kept_from": f"{first}#2"},
    ]
    row = _audits()[second]
    assert (row["labeled_by"], row["keep_closed"]) == ("keep", True)  # still the system's
    assert _audits()[could_close]["status"] == "pending"  # nothing planned or closed


@mock_aws
def test_with_keeping_off_a_save_reads_the_day_only_to_follow_its_own_changed_answers(monkeypatch: pytest.MonkeyPatch):
    api, _ = _backend(monkeypatch)
    reads = []
    day_frames = api.keep_store.day_frames
    monkeypatch.setattr(api.keep_store, "day_frames", lambda table, *day: reads.append(day) or day_frames(table, *day))
    frame = _studio_frame(_hourly("TRN", "06:20"), "06:20", [_th(1, 0)])
    mark = {"sku_id": TH, "x": 900, "y": 500}
    assert _put(api, frame, answers=[{"box_id": 1, "answer": TH}], missed=[mark])[0] == 200  # a first save
    assert _put(api, frame, answers=[{"box_id": 1, "answer": TH}], missed=[mark])[0] == 200  # again, unchanged
    assert reads == []
    assert _put(api, frame, answers=[{"box_id": 1, "answer": TH1}], missed=[mark])[0] == 200  # an answer changed
    assert _put(api, frame, answers=[{"box_id": 1, "answer": TH1}], missed=[])[0] == 200  # a mark removed
    assert reads == [("DEMO-S01", "CAM-S01-A", STUDIO_DAY)] * 2


@mock_aws
def test_a_mark_removed_or_changed_on_its_source_follows_on_the_frames_that_kept_it(monkeypatch: pytest.MonkeyPatch):
    api, _ = _backend(monkeypatch)
    monkeypatch.setenv("LABEL_KEEP", "1")
    shelf = [_th(1, 0), _th(2, 1, KEEP_B)]
    mark, other = {"sku_id": TH, "x": 900, "y": 500}, {"sku_id": TH, "x": 950, "y": 500}
    first = _labelled(_hourly("TRN", "06:20"), "06:20", shelf, _rights(1, 2), missed=[mark, other])
    second = _studio_frame(_hourly("AUD", "07:00"), "07:00", shelf)
    _home(api)
    assert json.loads(_audits()[second]["missed_json"]) == [{**mark, "kept_from": first}, {**other, "kept_from": first}]
    # on its source the first mark is removed and the second named another product
    both = [{"box_id": 1, "answer": TH}, {"box_id": 2, "answer": TH}]
    assert _put(api, first, answers=both, missed=[{**other, "sku_id": TH1}])[0] == 200
    assert json.loads(_audits()[second]["missed_json"]) == [{**other, "sku_id": TH1, "kept_from": first}]
    row = _audits()[second]
    assert (row["labeled_by"], row["keep_closed"]) == ("keep", True)  # only its kept marks followed
    # with keeping off a removed mark follows too
    monkeypatch.setenv("LABEL_KEEP", "0")
    assert _put(api, first, answers=both, missed=[])[0] == 200
    assert json.loads(_audits()[second]["missed_json"]) == []


@mock_aws
def test_a_kept_group_mark_takes_the_current_group_and_the_frame_saves(monkeypatch: pytest.MonkeyPatch):  # I4
    api, _ = _backend(monkeypatch)
    monkeypatch.setenv("LABEL_KEEP", "1")
    older = {"sku_id": None, "look_alikes": SLIDE[:3], "x": 900, "y": 500}  # marked before the group grew
    first = _labelled(_hourly("TRN", "06:20"), "06:20", [_th(1, 0)], _rights(1), missed=[older])
    frame = _studio_frame(_hourly("AUD", "07:00"), "07:00", [_th(1, 0), _th(2, 2)])  # a new pack: a person opens it
    marks = _studio(api, frame)["marks"]
    assert marks == [{"sku_id": None, "look_alikes": SLIDE, "x": 900, "y": 500, "kept": True, "from_time": "06:20"}]
    sent = [{k: m[k] for k in ("sku_id", "look_alikes", "x", "y")} for m in marks]  # the browser leaves it
    assert _put(api, frame, answers=[{"box_id": 2, "answer": TH}], missed=sent)[0] == 200
    assert json.loads(_audits()[frame]["missed_json"]) == [{**sent[0], "kept_from": first}]


@mock_aws
def test_the_day_strip_reads_only_its_camera_and_day(monkeypatch: pytest.MonkeyPatch):  # M9
    api, _ = _backend(monkeypatch)
    shelf = [_th(1, 0)]
    frame = _studio_frame(_hourly("AUD", "07:00"), "07:00", shelf)
    review = _review_frame()
    elsewhere = [
        _studio_frame("AUD-CAM-S01-A-20261202-07", "07:00", shelf, capture_timestamp="2026-12-02T07:00:00+07:00"),
        _studio_frame(_hourly("TRN", "08:00", "CAM-S01-B"), "08:00", shelf, camera_id="CAM-S01-B"),
    ]
    watch = _watch(api, monkeypatch)
    for keeping in ("0", "1"):
        monkeypatch.setenv("LABEL_KEEP", keeping)
        watch.queried.clear()
        day = _studio(api, frame)["day"]
        assert [d["audit_id"] for d in day] == [review, frame]
        assert set(watch.queried) == {review, frame}, keeping  # no row of another day or camera was read for it
        watch.queried.clear()
        status, out = _put(api, frame, answers=[{"box_id": 1, "answer": TH}])
        assert status == 200 and [d["status"] for d in out["saved"]["studio"]["day"]] == ["pending", "done"]
        assert not set(watch.queried) & set(elsewhere), keeping
        _table("test-audits").update_item(
            Key={"store_id": "DEMO-S01", "audit_id": frame},
            UpdateExpression="SET #s = :p, verdicts_json = :v REMOVE labeled_by, labeled_at, misses_checked, label_rule",
            ExpressionAttributeNames={"#s": "status"},
            ExpressionAttributeValues={":p": "pending", ":v": "[]"},
        )


@mock_aws
def test_the_home_parses_only_waiting_frames_and_frames_labelled_in_its_days(monkeypatch: pytest.MonkeyPatch):  # M9
    api, _ = _backend(monkeypatch)
    _studio_frame(STUDIO_FRAME, "07:00", [HOT_BOX])
    broken = {"verdicts_json": "[{broken"}
    _labelled(_hourly("TRN", "06:20"), "06:20", [HOT_BOX], _rights(1), labeled_at="2026-01-05T08:00:00+07:00", **broken)
    assert _call(api, "GET", "/v1/label/home")[0] == 200  # labelled long before the page's days: not read
    _labelled(_hourly("TRN", "05:20"), "05:20", [HOT_BOX], _rights(1), labeled_at=_just_now(), **broken)
    assert _call(api, "GET", "/v1/label/home")[0] == 400  # one labelled in them is read, as before


@mock_aws
def test_with_keeping_on_a_day_older_than_the_three_newest_costs_every_box(monkeypatch: pytest.MonkeyPatch):  # R37
    api, _ = _backend(monkeypatch)
    monkeypatch.setenv("LABEL_KEEP", "1")
    shelf = [_th(1, 0), _th(2, 1, KEEP_B)]
    for ymd in ("20261130", "20261201", "20261202", "20261203"):
        day = f"{ymd[:4]}-{ymd[4:6]}-{ymd[6:]}"
        _studio_frame(f"TRN-CAM-S01-A-{ymd}-06", "06:20", shelf, capture_timestamp=f"{day}T06:20:00+07:00")
        boxes = [*shelf, _th(3, 2)]
        _studio_frame(f"AUD-CAM-S01-A-{ymd}-07", "07:00", boxes, capture_timestamp=f"{day}T07:00:00+07:00")
    jobs = _home(api)["jobs"]
    assert [(j["day"], j["boxes"], j["asks"], j["kept"], j["about"], j["minutes"]) for j in jobs] == [
        ("2026-12-03", 5, 3, 2, False, 1),
        ("2026-12-02", 5, 3, 2, False, 1),
        ("2026-12-01", 5, 3, 2, False, 1),
        ("2026-11-30", 5, 5, 0, True, 1),
    ]
    monkeypatch.setenv("LABEL_KEEP", "0")
    assert [(j["asks"], j["about"]) for j in _home(api)["jobs"]] == [(5, False)] * 4


@mock_aws
def test_with_hidden_names_the_worklist_estimate_is_what_the_real_saves_then_do(monkeypatch: pytest.MonkeyPatch):
    api, _ = _backend(monkeypatch)
    monkeypatch.setenv("LABEL_KEEP", "1")
    # every can a Slide hot160: a look-alike, so the studio shows each box without its name (the real catalogue)
    slide = [_box(i + 1, SPOTS[i]) for i in range(5)]
    _studio_frame(_hourly("TRN", "06:20"), "06:20", slide)  # asked in full
    _studio_frame(_hourly("AUD", "07:00"), "07:00", slide)  # nothing new: closes
    _studio_frame(_hourly("TRN", "08:00"), "08:00", [*slide, _box(6, SPOTS[5])])  # one new can, and a check
    _studio_frame(_hourly("AUD", "09:00"), "09:00", slide[:4])  # one can has no box: a lost spot
    _studio_frame(_hourly("TRN", "10:00"), "10:00", slide[:4])  # nothing new: closes
    (job,) = _home(api)["jobs"]
    real = {"boxes": 0, "kept": 0, "closed": 0, "asks": 0}
    closed: list[str] = []
    for audit_id in job["audit_ids"]:
        boxes = json.loads(_audits()[audit_id]["ai_boxes_json"])
        real["boxes"] += len(boxes)
        if audit_id in closed:
            real["kept"] += len(boxes)
            continue
        view = _call(api, "GET", f"/v1/label/frames/{audit_id}")[1]
        studio = view["studio"]
        assert all(b["sku_id"] is None for b in view["ai_boxes"])  # no name shown
        named = {b["box_id"]: b["sku_id"] for b in boxes}
        answers = [
            {"box_id": b["box_id"], "answer": b["earlier"]["answer"] if b["reason"] == "check" else named[b["box_id"]]}
            for b in studio["boxes"]
            if b["state"] == "ask"
        ]
        lost = [{"lost_id": s["lost_id"], "result": "gone"} for s in studio["lost"]]
        missed = [{k: m[k] for k in m if k in ("sku_id", "look_alikes", "x", "y")} for m in studio["marks"]]
        check = None
        if studio["check"] is not None:
            check = next(
                {"box_id": a["box_id"], "first": a["answer"]} for a in answers if a["box_id"] == studio["check"]
            )
        status, out = _put(api, audit_id, answers=answers, lost=lost, missed=missed, check=check)
        assert status == 200, out
        real["asks"] += len(answers) + len(lost)
        real["kept"] += sum(1 for b in studio["boxes"] if b["state"] == "kept")
        real["closed"] += len(out["closed"])
        closed += out["closed"]
    assert {k: job[k] for k in real} == real and job["about"] is True
    assert real == {"boxes": 24, "kept": 17, "closed": 2, "asks": 9}  # the day as it was built
