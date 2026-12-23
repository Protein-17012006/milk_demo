"""API: products, corrections, the reliability badge, cameras that cannot see the display."""

from __future__ import annotations

import json
import urllib.parse

import pytest
from backend_support import (
    AUDIT_14,
    CHEESE,
    HOT,
    NOW,
    TH_MERGED,
    TH_OLD,
    _at,
    _auth_event,
    _backend,
    _call,
    _ingest,
    _kpi,
    _one_pending_audit,
    _put_shelf,
    _rollup_item,
    _shelf_plan,
    _table,
)
from botocore.exceptions import ClientError
from moto import mock_aws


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
    kpi = _kpi(api, groups="field_team")
    assert (kpi["osa"]["value"], kpi["osa"]["blocked_reason"]) == (None, "no_hours")
    assert kpi["restock_rate"]["blocked_reason"] == "no_hours" and kpi["oos_now"]["blocked_reason"] == "no_hours"
    assert "total_on_shelf_units" in kpi and "captures_count" in kpi


@mock_aws
def test_products_still_answer_when_the_display_status_cannot_be_read(monkeypatch: pytest.MonkeyPatch):
    api, _ = _backend(monkeypatch)
    status, body = _call(api, "GET", "/v1/products", groups="datagent")
    assert status == 200 and body["items"]
    for shelf_table in ("", "no-such-table"):  # unset, and a table that does not exist
        monkeypatch.setattr(api, "SHELF_TABLE", shelf_table)
        status, body = _call(api, "GET", "/v1/products", groups="datagent")
        assert status == 200 and body["items"] and body["displays"] == []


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
    real_query = api.query_all

    def spy(table, **kwargs):
        items = real_query(table, **kwargs)
        if table.name == "test-audits":
            read.extend(i["audit_id"] for i in items)
        return items

    def no_scan(table, **kwargs):
        assert table.name != "test-audits", "the audits table must not be scanned"
        return real_scan(table, **kwargs)

    real_scan = api.scan_all
    monkeypatch.setattr(api, "query_all", spy)
    monkeypatch.setattr(api, "scan_all", no_scan)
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
    body = _call(api, "GET", "/v1/products", groups="field_team")[1]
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


# --- What a viewer gets (website tidy, batch 1) ---


def _put_checked_queue_item(api, ingest) -> None:
    """A flagged reading of Hot that a team member corrected: the queue row and the correction both carry an address."""
    _ingest(ingest, "CAM-S01-A", "140010", [("hot160", 1)], with_frame=True, flagged=("hot160",))
    (item,) = _table("test-review-queue").scan()["Items"]
    body = {
        "store_id": "DEMO-S01",
        "queue_key": item["queue_key"],
        "reading_id": item["reading_id"],
        "capture_id": item["capture_id"],
        "sku_id": HOT,
        "corrected_sku_id": CHEESE,
        "action": "correct",
    }
    assert _call(api, "POST", "/v1/corrections", groups="field_team", body=body)[0] == 201


@mock_aws
def test_a_viewer_never_gets_an_address(monkeypatch: pytest.MonkeyPatch):
    api, ingest = _backend(monkeypatch)
    _shelf_plan(shelf_plan_updated_by="admin@datagent.io")
    _put_checked_queue_item(api, ingest)
    for path in (
        "/v1/stores",
        "/v1/settings",
        "/v1/stores/DEMO-S01/shelf-plan",
        "/v1/products",
        f"/v1/products/{HOT}",
        "/v1/search",
    ):
        status, body = _call(api, "GET", path, groups="datagent")
        assert status == 200, path
        if path == "/v1/settings":
            del body["account"]["email"]  # the caller's own
        assert "@" not in json.dumps(body), path


@mock_aws
def test_stores_send_the_named_fields_only(monkeypatch: pytest.MonkeyPatch):
    api, _ = _backend(monkeypatch)
    _shelf_plan(shelf_plan_updated_by="admin@datagent.io", address="1 Test Street")
    for groups in ("datagent", "field_team"):
        (store,) = _call(api, "GET", "/v1/stores", groups=groups)[1]["items"]
        (in_settings,) = _call(api, "GET", "/v1/settings", groups=groups)[1]["stores"]
        assert set(store) == set(api.STORE_FIELDS) == set(in_settings)
        assert (store["address"], store["open_time"]) == ("1 Test Street", "06:00")
        assert store == in_settings
    (bare,) = _call(api, "GET", "/v1/stores", groups="datagent")[1]["items"]
    assert bare["last_capture_timestamp"] is None and bare["has_recent_capture"] is False


@mock_aws
def test_the_review_queue_is_the_teams(monkeypatch: pytest.MonkeyPatch):
    api, _ = _backend(monkeypatch)
    status, body = _call(api, "GET", "/v1/review-queue", groups="datagent")
    assert (status, body["error"]) == (403, "FORBIDDEN")
    assert _call(api, "GET", "/v1/review-queue", groups="field_team")[0] == 200


# every key the team's card carries today, less the raw `stores` and `corrections` rows
TEAM_CARD_KEYS = {"sku_id", "in_sku_master", "product_information", "cv_output", "validation"}
TEAM_CV_KEYS = {
    "reading_id",
    "capture_id",
    "store_id",
    "camera_id",
    "capture_timestamp",
    "capture_source",
    "image_filename",
    "image_key",
    "frame_presigned_url",
    "unit_count",
    "smoothed_count",
    "confidence_score",
    "detection_method",
    "bounding_box",
    "is_flagged",
    "flag_reason",
    "processing_time_ms",
    "faces_blurred",
}


@mock_aws
def test_a_viewers_card_has_no_confidence_code_or_validation(monkeypatch: pytest.MonkeyPatch):
    api, ingest = _backend(monkeypatch)
    _put_checked_queue_item(api, ingest)
    read: list[str] = []
    real_scan = api.scan_all
    monkeypatch.setattr(api, "scan_all", lambda table, **kw: read.append(table.name) or real_scan(table, **kw))
    status, body = _call(api, "GET", f"/v1/products/{HOT}", groups="datagent")
    assert status == 200
    assert set(body) == TEAM_CARD_KEYS - {"validation"}
    assert set(body["cv_output"]) == set(api.VIEWER_CV_FIELDS)
    assert set(body["product_information"]) == set(api.VIEWER_INFO_FIELDS)
    assert not {"test-corrections", "test-review-queue"} & set(read)
    status, body = _call(api, "GET", f"/v1/products/{HOT}", groups="field_team")
    assert status == 200 and set(body) == TEAM_CARD_KEYS
    assert set(body["cv_output"]) == TEAM_CV_KEYS
    assert body["product_information"]["model_alias"] == "hot160"


@mock_aws
def test_a_viewers_list_has_no_confidence_or_code(monkeypatch: pytest.MonkeyPatch):
    api, ingest = _backend(monkeypatch)
    _ingest(ingest, "CAM-S01-A", "140010", [("cheese145", 5), ("hot160", 2)], flagged=("hot160",))

    def rows(groups: str, **query) -> list[dict]:
        return _call(api, "GET", "/v1/products", groups=groups, query=query)[1]["items"]

    team_only = {"model_alias", "confidence_score", "is_flagged", "flag_reason", "reading_id", "capture_id"}
    plain = rows("datagent")
    assert plain and not any(team_only & set(p) for p in plain)
    assert not any(set(p) - set(api.VIEWER_ITEM_FIELDS) for p in plain)
    assert "processing_time_ms" not in api.VIEWER_ITEM_FIELDS
    frames = {g: _call(api, "GET", "/v1/products", groups=g)[1]["frames"] for g in ("datagent", "field_team")}
    assert frames["datagent"] and not any("capture_id" in f for f in frames["datagent"])
    assert all(f["capture_id"] for f in frames["field_team"])
    of_a_row = team_only - {"reading_id"}  # a catalogue row has never carried a reading id
    assert all(of_a_row <= set(p) for p in rows("field_team"))
    for query in ({"status": "flagged"}, {"status": "validated"}, {"sort": "confidence_desc"}, {"q": "hot160"}):
        got = [p["sku_id"] for p in rows("datagent", **query)]
        assert got == ([] if "q" in query else [p["sku_id"] for p in plain]), query
    assert [p["sku_id"] for p in rows("field_team", status="flagged")] == [HOT]
    assert HOT in [p["sku_id"] for p in rows("field_team", q="hot160")]
    found = _call(api, "GET", "/v1/search", groups="datagent")[1]["products"]
    assert found and not any(team_only & set(p) for p in found)
    assert _call(api, "GET", "/v1/search", groups="datagent", query={"q": "hot160"})[1]["total"] == 0
    assert _call(api, "GET", "/v1/search", groups="field_team", query={"q": "hot160"})[1]["total"] == 1


@mock_aws
def test_a_doubtful_unit_off_the_plan_does_not_look_like_stock_to_a_viewer(monkeypatch: pytest.MonkeyPatch):
    """A viewer is not told what is flagged, so the page cannot leave the unit out: the answer does."""
    api, ingest = _backend(monkeypatch)
    _shelf_plan(expected=(CHEESE,))
    _ingest(ingest, "CAM-S01-A", "140010", [("cheese145", 5), ("hot160", 2)], flagged=("hot160",))

    def units(groups: str) -> dict[str, int]:
        return {p["sku_id"]: p["unit_count"] for p in _call(api, "GET", "/v1/products", groups=groups)[1]["items"]}

    assert units("field_team")[HOT] == 2
    assert (units("datagent")[HOT], units("datagent")[CHEESE]) == (0, 5)
    # nor does the shelf photo name it, or its own card outline it: every part of the site says the same
    named = {
        g: _call(api, "GET", "/v1/products", groups=g)[1]["frames"][0]["products"] for g in ("datagent", "field_team")
    }
    assert [p["sku_id"] for p in named["datagent"]] == [CHEESE]
    assert [p["sku_id"] for p in named["field_team"]] == [CHEESE, HOT]
    hot = f"/v1/products/{urllib.parse.quote(HOT)}"
    card = _call(api, "GET", hot, groups="datagent")[1]["cv_output"]
    assert (card["unit_count"], card["smoothed_count"], card["bounding_box"]) == (0, 0, [])
    assert _call(api, "GET", hot, groups="field_team")[1]["cv_output"]["unit_count"] == 2

    _shelf_plan(expected=(CHEESE, HOT))  # on the plan it is the shelf's number, the one the Dashboard counts
    assert units("datagent")[HOT] == 2
    assert _call(api, "GET", hot, groups="datagent")[1]["cv_output"]["unit_count"] == 2


@mock_aws
def test_the_teams_own_counts_are_not_sent_to_a_viewer(monkeypatch: pytest.MonkeyPatch):
    api, ingest = _backend(monkeypatch)
    _ingest(ingest, "CAM-S01-A", "140010", [("cheese145", 5)])
    team_only = {"/v1/products": {"unrecognized_units", "flag_threshold"}}
    team_only["/v1/kpi"] = {"unrecognized_units", "flag_threshold", "avg_processing_time_ms", "captures_count"}
    for path, fields in team_only.items():
        assert not fields & set(_call(api, "GET", path, groups="datagent")[1]), path
        assert fields <= set(_call(api, "GET", path, groups="field_team")[1]), path


@mock_aws
def test_a_display_says_its_last_photo_and_the_opening_hours(monkeypatch: pytest.MonkeyPatch):
    api, ingest = _backend(monkeypatch)
    _ingest(ingest, "CAM-S01-A", "140010", [("cheese145", 2)], display_visible=True)
    _shelf_plan()
    (item,) = _table("test-shelf").query(
        KeyConditionExpression="store_id = :s AND begins_with(#k, :d)",
        ExpressionAttributeNames={"#k": "key"},
        ExpressionAttributeValues={":s": "DEMO-S01", ":d": "display#"},
    )["Items"]
    (shown,) = _call(api, "GET", "/v1/products", groups="datagent")[1]["displays"]
    assert shown["updated_at"] == item["updated_at"] == "2026-11-21T14:00:10+07:00"
    assert (shown["open_time"], shown["close_time"]) == ("06:00", "22:00")
    _table("test-shelf").put_item(Item={"store_id": "DEMO-S01", "key": "display#CAM-S01-A"})
    _table("test-store-list").update_item(Key={"store_id": "DEMO-S01"}, UpdateExpression="REMOVE open_time, close_time")
    (bare,) = _call(api, "GET", "/v1/products", groups="datagent")[1]["displays"]
    assert (bare["updated_at"], bare["open_time"], bare["close_time"]) == (None, None, None)


@mock_aws
def test_a_preflight_is_remembered_for_two_hours(monkeypatch: pytest.MonkeyPatch):
    api, _ = _backend(monkeypatch)
    answer = api.lambda_handler(_auth_event("OPTIONS", "/v1/products"))
    assert answer["headers"]["Access-Control-Max-Age"] == "7200"


@mock_aws
def test_settings_answer_when_the_shelf_table_cannot_be_read(monkeypatch: pytest.MonkeyPatch):
    api, ingest = _backend(monkeypatch)
    _ingest(ingest, "CAM-S01-A", "140010", [("cheese145", 2)])

    def refuse(*_args):
        raise ClientError({"Error": {"Code": "ProvisionedThroughputExceededException", "Message": "x"}}, "Query")

    monkeypatch.setattr(api, "_last_captures", refuse)
    status, body = _call(api, "GET", "/v1/settings")
    (store,) = body["stores"]
    assert (status, store["last_capture_timestamp"], store["has_recent_capture"]) == (200, None, False)
