"""Both Lambdas on moto tables, and the small steps the backend tests share (a capture, a tick, a labelled frame, a call)."""

from __future__ import annotations

import base64
import json

import boto3
import common
import pytest
from backend_loader import load_api, load_ingest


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
    api = load_api()
    ingest = load_ingest()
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
    extra_cans=None,
) -> dict:
    """Ingest one hub result of store DEMO-S01 taken on 21/11 at hhmmss (may carry a -2 suffix); counts are
    (model label, units), a label of None being boxes the release could not name. with_frame puts a fake frame in the hub bucket, as the hub does. display_visible sets
    the worker's field (False also sets a low display_score); None leaves it out, as old workers did. display_score
    sets the worker's score, as a worker that has learnt the display sends it. Rows of the labels in flagged are
    flagged Low Confidence (0.5), as the worker flags them. extra_cans is the worker's field of that name; None leaves
    it out, as a worker without the finder does."""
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
            "confidence_score": 0.0 if label is None else 0.5 if label in flagged else 0.9,
            "detection_method": "Visual",
            "bounding_box": [[10 + 60 * k, 20, 50, 80] for k in range(units)],
            "is_flagged": label is None or label in flagged,
            "flag_reason": "Unrecognized" if label is None else "Low Confidence" if label in flagged else "",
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
    if extra_cans is not None:
        record["extra_cans"] = extra_cans
    normalized = ingest._normalize_record(record, source_bucket="test-hub-bucket")
    done = ingest.ingest_capture(normalized)
    assert done["status"] == "ingested"
    return done


def _table(name: str):
    return boto3.resource("dynamodb", region_name="ap-southeast-1").Table(name)


LOOK_A = "A" * 192  # a look as the worker sends it: 144 bytes as base64


LOOK_B = "B" * 192


def _units(api) -> dict[str, int]:
    resp = api.lambda_handler(_auth_event("GET", "/v1/products"))
    assert resp["statusCode"] == 200
    return {p["sku_id"]: p["unit_count"] for p in json.loads(resp["body"])["items"]}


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


SLIDE_GROUP = ["cheese145", "hot160", "original145", "sourcream150"]  # product-name order of the seeded masters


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


def _view(sku: str) -> dict:
    """What the shelf state says of a product's place: in view or not, since when, and what was seen there last."""
    state = _shelf("state")["skus"][sku]
    return {k: state.get(k) for k in ("in_view", "not_in_view_since", "last_seen_units", "last_seen_at")}


def _at(api, monkeypatch: pytest.MonkeyPatch, iso: str) -> None:
    from datetime import datetime

    monkeypatch.setattr(api, "_now", lambda: datetime.fromisoformat(iso))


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


def _kpi(api, groups: str = "datagent", **query) -> dict:
    status, body = _call(api, "GET", "/v1/kpi", groups=groups, query=query)
    assert status == 200
    return body


TH_OLD = "TH true MILK Sữa Tươi Tiệt Trùng Có Đường 180ml"


TH_MERGED = "TH true MILK Sữa Tươi Tiệt Trùng 180ml (Có đường + Ít đường)"


# --- Model page: present or absent, by time of day, check level, display check (reliability spec 1.2c) ---

SOUR = "Slide Sour Cream & Onion 150g"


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


def _candidate(hhmmss: str, version: str = "v2", boxes: int = 3, camera_id: str = "CAM-S01-A") -> dict:
    return {
        "camera_id": camera_id,
        "capture_id": f"CAP-S01-20261121-{hhmmss}",
        "capture_timestamp": f"2026-11-21T{hhmmss[:2]}:{hhmmss[2:4]}:{hhmmss[4:6]}+07:00",
        "candidate_version": version,
        "processing_time_ms": 300,
        "detections": [{"sku_id": "hot160", "conf": 0.9, "box": [10 + 60 * k, 20, 50, 80]} for k in range(boxes)],
    }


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


# --- Blind flavours (spec 2026-11-28-blind-flavour-labels-design) ---------------------------------------------------

SLIDE = ["cheese145", "hot160", "original145", "sourcream150"]  # the Slide flavours, in product-name order


NO_MISSES = {"missed": [], "misses_checked": True}


# --- Label studio: one frame, keeping off (plan 2026-12-03-label-studio, Task 6) -------------------------------------

STUDIO_DAY = "2026-12-03"


STUDIO_FRAME = "AUD-CAM-S01-A-20261203-07"


REVIEW = "REV-CAM-S01-A-seg-20261203-001"


HOT_BOX = {"box_id": 1, "sku_id": "hot160", "conf": 0.9, "box": [10, 20, 50, 80]}  # a look-alike: shown without name


TH_BOX = {"box_id": 2, "sku_id": "TMP-MLK-TH-00", "conf": 0.9, "box": [70, 20, 50, 80]}  # no look-alike: name shown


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


# --- Label studio: the opening page's data, keeping off (plan 2026-12-03-label-studio, Task 7) ---------------------


def _home(api, email: str = "tester@datagent.io", **query) -> dict:
    status, body = _call(api, "GET", "/v1/label/home", query=query or None, email=email)
    assert status == 200
    return body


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


def _but(view: dict, *names: str) -> dict:
    return {k: v for k, v in view.items() if k not in names}
