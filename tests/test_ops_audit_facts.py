"""What the audits table says: new clean labels, held-out scoring frames pending, review frames not done."""

from __future__ import annotations

import json

import boto3
import pytest
from moto import mock_aws

from ops.audit_facts import Facts, export, facts, scan_audits

REGION = "ap-southeast-1"
CAMERA = "CAM-S01-A"
LOOK = frozenset({"original145", "cheese145"})


def teaching(audit_id, sku, labeled_at, ts="2026-11-26T10:00:00+07:00", status="done"):
    return {
        "audit_id": audit_id,
        "capture_id": "CAP-" + audit_id,
        "capture_timestamp": ts,
        "labeled_by": "u",
        "labeled_at": labeled_at,
        "status": status,
        "ai_boxes_json": json.dumps([{"box_id": "b1", "box": [1, 2, 3, 4], "sku_id": sku}]),
        "verdicts_json": json.dumps([{"box_id": "b1", "verdict": "correct", "blind": True}]),
    }


def test_facts_count_clean_flavour_rows_after_the_last_cut():
    audits = [
        teaching("TRN-1", "original145", "2026-11-27T10:00:00+07:00"),
        teaching("TRN-2", "cheese145", "2026-11-29T10:00:00+07:00"),
        teaching("TRN-3", "cheese145", "2026-11-30T10:00:00+07:00"),
        teaching("TRN-4", "cheese145", "2026-11-30T11:00:00+07:00", ts="2026-11-28T10:00:00+07:00"),  # held out day
    ]
    f = facts(audits, LOOK, "2026-11-28T00:00:00+07:00", ["2026-11-28"])
    assert f.clean_new == 2
    assert facts(audits, LOOK, None, ["2026-11-28"]).clean_new == 3


def test_facts_count_only_the_groups_classes():
    audits = [
        teaching("TRN-1", "original145", "2026-11-27T10:00:00+07:00"),
        teaching("TRN-2", "hot160", "2026-11-27T10:00:00+07:00"),
    ]
    assert facts(audits, frozenset(), None, []).clean_new == 2
    assert facts(audits, frozenset(), None, [], classes=frozenset({"original145"})).clean_new == 1


def test_facts_report_pending_scoring_frames_on_held_out_days():
    audits = [
        {"audit_id": "AUD-1", "capture_timestamp": "2026-11-28T09:00:00+07:00", "status": "pending"},
        {"audit_id": "AUD-2", "capture_timestamp": "2026-11-28T09:30:00+07:00", "status": "done"},
        {"audit_id": "AUD-3", "capture_timestamp": "2026-11-28T09:40:00+07:00", "status": "pending"},
        {"audit_id": "AUD-4", "capture_timestamp": "2026-11-27T23:59:00+07:00", "status": "pending"},
        {"audit_id": "TRN-5", "capture_timestamp": "2026-11-28T09:40:00+07:00", "status": "pending"},
    ]
    f = facts(audits, LOOK, None, ["2026-11-28", "2026-12-01"])
    assert f.holdout_pending == {"2026-11-28": 2, "2026-12-01": 0}


def test_facts_skip_a_malformed_audit_and_count_it():
    """R56 (the review's Minor 1a): an empty capture time, bad JSON or an unreadable scoring-frame time used to raise,
    which left the runner without facts on every turn: no labels trigger and no stage 2."""
    audits = [
        teaching("TRN-1", "original145", "2026-11-27T10:00:00+07:00"),
        teaching("TRN-2", "cheese145", "2026-11-27T10:00:00+07:00", ts=""),
        {**teaching("TRN-3", "cheese145", "2026-11-27T10:00:00+07:00"), "verdicts_json": "{not json"},
        {"audit_id": "AUD-1", "capture_timestamp": "garbage", "status": "pending"},
        {"audit_id": "AUD-2", "capture_timestamp": "2026-11-28T09:00:00+07:00", "status": "pending"},
    ]
    f = facts(audits, LOOK, None, ["2026-11-28"])
    assert (f.clean_new, f.holdout_pending, f.skipped) == (1, {"2026-11-28": 1}, 3)
    assert facts(audits[:1], LOOK, None, []).skipped == 0


def test_facts_report_review_frames_not_done():
    audits = [
        {"audit_id": "REV-1", "status": "done"},
        {"audit_id": "REV-2", "status": "pending"},
    ]
    f = facts(audits, LOOK, None, [], review_audits=frozenset({"REV-1", "REV-2", "REV-3"}))
    assert f.review_pending == frozenset({"REV-2", "REV-3"})
    assert isinstance(f, Facts)


@pytest.fixture
def table(monkeypatch):
    for key in ("AWS_ACCESS_KEY_ID", "AWS_SECRET_ACCESS_KEY", "AWS_SESSION_TOKEN"):
        monkeypatch.setenv(key, "testing")
    monkeypatch.setenv("AWS_DEFAULT_REGION", REGION)
    monkeypatch.delenv("AWS_PROFILE", raising=False)
    with mock_aws():
        yield boto3.resource("dynamodb", region_name=REGION).create_table(
            TableName="test-audits",
            BillingMode="PAY_PER_REQUEST",
            KeySchema=[
                {"AttributeName": "store_id", "KeyType": "HASH"},
                {"AttributeName": "audit_id", "KeyType": "RANGE"},
            ],
            AttributeDefinitions=[
                {"AttributeName": "store_id", "AttributeType": "S"},
                {"AttributeName": "audit_id", "AttributeType": "S"},
            ],
        )


def test_scan_audits_reads_every_page(table, tmp_path):
    pad = "x" * 3000  # about 3.6 MB: a scan needs more than one page
    with table.batch_writer() as w:
        for i in range(1200):
            w.put_item(Item={"store_id": "S01", "audit_id": f"AUD-{i:05d}", "camera_id": CAMERA, "n": i, "pad": pad})
        w.put_item(Item={"store_id": "S01", "audit_id": "AUD-other", "camera_id": "CAM-X"})
    rows = scan_audits(table, CAMERA)
    assert len(rows) == 1200
    assert all(r["camera_id"] == CAMERA for r in rows)
    assert isinstance(rows[0]["n"], int)
    out = tmp_path / "audits.json"
    assert export(table, CAMERA, out) == 1200
    assert len(json.loads(out.read_text("utf-8"))) == 1200


def test_the_count_behind_clean_new_counts_a_system_closed_frame_like_a_persons():
    by_person = teaching("TRN-1", "cheese145", "2026-11-29T10:00:00+07:00")
    kept = {"box_id": "b1", "verdict": "correct", "blind": True, "kept_from": "TRN-0#b1"}
    by_system = {
        **teaching("TRN-2", "cheese145", "2026-11-29T10:00:00+07:00"),
        "labeled_by": "keep",
        "keep_closed": True,
        "verdicts_json": json.dumps([kept]),
    }
    assert facts([by_person], LOOK, None, []).clean_new == 1
    assert facts([by_system], LOOK, None, []).clean_new == 1
    assert facts([by_person, by_system], LOOK, "2026-11-28T00:00:00+07:00", []).clean_new == 2
