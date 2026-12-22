"""API: the Model page (label frames, summary, health)."""

from __future__ import annotations

import json
import urllib.parse

import common
import pytest
from backend_loader import load_api, load_ingest
from backend_support import (
    AUDIT_14,
    CHEESE,
    HOT,
    SLIDE_GROUP,
    SOUR,
    TH_OLD,
    TH_SWEET,
    _at,
    _auth_event,
    _backend,
    _call,
    _create_mock_infra,
    _ingest,
    _one_pending_audit,
    _put_shelf,
    _shelf,
    _shelf_plan,
    _table,
    _tick,
)
from moto import mock_aws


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

    api = load_api()
    ingest = load_ingest()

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


# --- Names for the Model page (plan 2026-11-27-website-optimization-batch3, Task 1) ---


@mock_aws
def test_model_summary_names_every_model_label(monkeypatch: pytest.MonkeyPatch):
    api, _ = _backend(monkeypatch)
    names = _call(api, "GET", "/v1/model/summary", query={"days": "0"})[1]["sku_names"]
    assert names["TMP-MLK-TH-01"] == TH_OLD  # a label whose own row no longer shows in /products
    assert names["cheese145"] == CHEESE


@mock_aws
def test_processing_time_is_the_chosen_versions(monkeypatch: pytest.MonkeyPatch):
    api, _ = _backend(monkeypatch)
    for hour, version, ms in (("20261121-13", "v2", 100), ("20261121-14", "v3", 300)):
        _table("test-model-health").put_item(
            Item={
                "camera_id": "CAM-S01-A",
                "hour": hour,
                "captures": 2,
                "model_versions": [version],
                "processing_ms_median": ms,
            }
        )

    def speed(**query) -> float | None:
        status, summary = _call(api, "GET", "/v1/model/summary", query={"days": "0", **query})
        assert status == 200
        return summary["kpis"]["avg_processing_time_ms"]["value"]

    assert (speed(model_version="v2"), speed(model_version="v3"), speed()) == (100, 300, 200)
    assert speed(model_version="v9") is None
