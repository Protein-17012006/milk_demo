"""Re-judge: old teaching frames whose look-alike Slide answers followed the model's name are reopened blind."""

from __future__ import annotations

import json

import boto3
import pytest
from moto import mock_aws

from training.store_view.rejudge import apply, needs_rejudge, plan, run

REGION = "ap-southeast-1"
STORE = "S01"
CAMERA = "CAM-S01-A"
LOOK = frozenset({"original145", "cheese145"})
NOW = "2026-11-29T22:30:00+07:00"

BOXES = [
    {"box_id": "b1", "box": [1, 2, 3, 4], "sku_id": "cheese145"},
    {"box_id": "b2", "box": [5, 6, 7, 8], "sku_id": "original145"},
    {"box_id": "b3", "box": [9, 9, 9, 9], "sku_id": "cheese145", "needs_flavour": True},
    {"box_id": "b4", "box": [2, 2, 2, 2], "sku_id": "hot160"},
    {"box_id": "b5", "box": [3, 3, 3, 3], "sku_id": "cheese145"},
]
VERDICTS = [
    {"box_id": "b1", "verdict": "correct"},  # non-blind Right on a look-alike: masks
    {"box_id": "b2", "verdict": "correct", "blind": True},  # blind: fine
    {"box_id": "b3", "verdict": "correct"},  # a question box: fine
    {"box_id": "b4", "verdict": "correct"},  # not a look-alike: fine
    {"box_id": "b5", "verdict": "wrong_sku", "true_sku_id": "original145"},  # fine
]


def audit(audit_id="TRN-1", status="done", verdicts=VERDICTS, **extra):
    row = {
        "store_id": STORE,
        "audit_id": audit_id,
        "camera_id": CAMERA,
        "status": status,
        "ai_boxes_json": json.dumps(BOXES),
        "verdicts_json": json.dumps(verdicts),
        "missed_json": json.dumps([{"x": 1, "y": 2}]),
    }
    row.update(extra)
    return row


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


def get(table, audit_id="TRN-1"):
    return table.get_item(Key={"store_id": STORE, "audit_id": audit_id})["Item"]


def test_only_non_blind_rights_on_look_alike_boxes_need_rejudging():
    assert needs_rejudge(audit(), LOOK)
    assert needs_rejudge(audit("CMP-1"), LOOK)
    only_fine = [v for v in VERDICTS if v["box_id"] != "b1"]
    assert not needs_rejudge(audit(verdicts=only_fine), LOOK)
    assert not needs_rejudge(audit(status="pending"), LOOK)
    assert not needs_rejudge(audit("AUD-1"), LOOK)
    assert not needs_rejudge(audit("REV-1"), LOOK)
    assert not needs_rejudge(audit(), frozenset())
    assert plan([audit("TRN-2"), audit("TRN-1"), audit("TRN-3", verdicts=only_fine)], LOOK) == ["TRN-1", "TRN-2"]


def test_a_question_box_right_is_not_rejudged():
    only_question = [{"box_id": "b3", "verdict": "correct"}]
    assert not needs_rejudge(audit(verdicts=only_question), LOOK)


def test_dry_run_changes_nothing(table, capsys):
    table.put_item(Item=audit("TRN-1"))
    table.put_item(Item=audit("TRN-2", verdicts=[{"box_id": "b2", "verdict": "correct", "blind": True}]))
    before = table.scan()["Items"]
    config = {"groups": {"slide": {"classes": sorted(LOOK)}}}
    code = run(table, CAMERA, config, "slide", do_apply=False, now=NOW)
    assert code == 0
    assert sorted(table.scan()["Items"], key=lambda i: i["audit_id"]) == sorted(before, key=lambda i: i["audit_id"])
    out = capsys.readouterr().out
    assert "TRN-1" in out and "TRN-2" not in out
    assert "1 " in out


def test_dry_run_lists_each_frame_with_its_time_and_the_answers_it_loses(table, capsys):
    """R65 (T16-a): the owner's second OK needs to see what each frame loses, not ids alone."""
    table.put_item(Item=audit("TRN-1", capture_timestamp="2026-11-26T10:15:00+07:00"))
    two = [{"box_id": "b1", "verdict": "correct"}, {"box_id": "b2", "verdict": "correct"}]
    table.put_item(Item=audit("CMP-2", verdicts=two))  # no capture time on the row
    config = {"groups": {"slide": {"classes": sorted(LOOK)}}}
    assert run(table, CAMERA, config, "slide", do_apply=False, now=NOW) == 0
    lines = capsys.readouterr().out.splitlines()
    assert "CMP-2  ?  remove b1 cheese145, b2 original145; keep 0" in lines
    assert "TRN-1  2026-11-26T10:15:00+07:00  remove b1 cheese145; keep 4" in lines
    assert "2 frames of 2 audits need a blind answer again" in lines


def test_apply_keeps_the_old_answers_and_reopens_the_frame(table):
    table.put_item(Item=audit("TRN-1"))
    reopened, skipped = apply(table, STORE, ["TRN-1"], NOW, LOOK)
    assert (reopened, skipped) == (["TRN-1"], [])
    item = get(table)
    assert item["status"] == "pending"
    assert item["verdicts_before_blind_json"] == json.dumps(VERDICTS)
    assert item["rejudge_requested_at"] == NOW


def test_apply_removes_only_the_answers_being_rejudged(table):
    table.put_item(Item=audit("TRN-1"))
    apply(table, STORE, ["TRN-1"], NOW, LOOK)
    item = get(table)
    assert json.loads(item["verdicts_json"]) == [v for v in VERDICTS if v["box_id"] != "b1"]
    assert item["missed_json"] == json.dumps([{"x": 1, "y": 2}])


def test_apply_skips_a_frame_changed_meanwhile(table):
    table.put_item(Item=audit("TRN-1", status="pending"))
    table.put_item(Item=audit("TRN-2", verdicts_before_blind_json="[]"))
    table.put_item(Item=audit("TRN-3"))
    reopened, skipped = apply(table, STORE, ["TRN-1", "TRN-2", "TRN-3", "TRN-missing"], NOW, LOOK)
    assert reopened == ["TRN-3"]
    assert skipped == ["TRN-1", "TRN-2", "TRN-missing"]
    assert get(table, "TRN-2")["verdicts_before_blind_json"] == "[]"
    assert get(table, "TRN-1")["status"] == "pending"


def test_apply_skips_a_frame_whose_answers_changed_after_it_was_read(table, monkeypatch):
    table.put_item(Item=audit("TRN-1"))
    changed = json.dumps([{"box_id": "b1", "verdict": "correct", "blind": True}])
    real_get = table.get_item

    def get_then_change(**kwargs):
        got = real_get(**kwargs)
        table.update_item(
            Key=kwargs["Key"],
            UpdateExpression="SET verdicts_json = :v",
            ExpressionAttributeValues={":v": changed},
        )
        return got

    monkeypatch.setattr(table, "get_item", get_then_change)
    reopened, skipped = apply(table, STORE, ["TRN-1"], NOW, LOOK)
    assert (reopened, skipped) == ([], ["TRN-1"])
    item = real_get(Key={"store_id": STORE, "audit_id": "TRN-1"})["Item"]
    assert item["status"] == "done" and item["verdicts_json"] == changed
    assert "verdicts_before_blind_json" not in item
