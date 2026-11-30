"""new_flavour: widen the Slide look-alike group on stored audits; add a SKU Master row once."""

from __future__ import annotations

import json

import boto3
import pytest
from moto import mock_aws

from training.store_view import new_flavour
from training.store_view.new_flavour import apply_widen, put_sku, run_put_sku, run_widen, widen, widen_audit

REGION = "ap-southeast-1"
STORE = "S01"
CAMERA = "CAM-S01-A"
OLD = frozenset({"cheese145", "hot160", "original145", "sourcream150"})
NEW = ["bbq150", "cheese145", "hot160", "original145", "sourcream150"]
ROW = {
    "sku_id": "Slide Barbecue 150g",
    "sku_name_vi": "Slide Barbecue 150g",
    "sku_name_en": "Slide Barbecue 150g",
    "model_alias": "bbq150",
    "brand": "Slide",
    "manufacturer": "Kinh Do",
    "category": "Snacks",
    "subcategory": "Potato Crisps",
    "pack_type": "Can",
    "pack_size": "150 g",
    "barcode": "8934680011204",
    "is_active": True,
}


@pytest.fixture(autouse=True)
def aws(monkeypatch):
    for key in ("AWS_ACCESS_KEY_ID", "AWS_SECRET_ACCESS_KEY", "AWS_SESSION_TOKEN"):
        monkeypatch.setenv(key, "testing")
    monkeypatch.setenv("AWS_DEFAULT_REGION", REGION)
    monkeypatch.delenv("AWS_PROFILE", raising=False)
    with mock_aws():
        yield


@pytest.fixture
def table(aws):
    return boto3.resource("dynamodb", region_name=REGION).create_table(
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


@pytest.fixture
def sku_table(aws):
    return boto3.resource("dynamodb", region_name=REGION).create_table(
        TableName="test-sku-master",
        BillingMode="PAY_PER_REQUEST",
        KeySchema=[{"AttributeName": "sku_id", "KeyType": "HASH"}],
        AttributeDefinitions=[{"AttributeName": "sku_id", "AttributeType": "S"}],
    )


MISSED = [{"sku_id": None, "look_alikes": sorted(OLD), "x": 1, "y": 2}, {"sku_id": "hot160", "x": 3, "y": 4}]
BOXES = [{"box_id": 1, "needs_flavour": True, "look_alikes": sorted(OLD)}, {"box_id": 2, "sku_id": "cheese145"}]


def audit(audit_id="TRN-1", status="pending", **extra):
    row = {
        "store_id": STORE,
        "audit_id": audit_id,
        "camera_id": CAMERA,
        "status": status,
        "missed_json": json.dumps(MISSED),
        "ai_boxes_json": json.dumps(BOXES),
    }
    row.update(extra)
    return row


def get(table, audit_id="TRN-1"):
    return table.get_item(Key={"store_id": STORE, "audit_id": audit_id})["Item"]


def test_widen_takes_only_the_exact_old_group():
    assert widen(["sourcream150", "cheese145", "hot160", "original145"], OLD, NEW) == NEW
    assert widen(["cheese145", "hot160"], OLD, NEW) is None
    assert widen([f"TMP-MLK-VNM-{i:02d}" for i in range(1, 11)], OLD, NEW) is None
    assert widen(None, OLD, NEW) is None


def test_widen_audit_widens_missed_marks_on_any_frame_and_question_boxes_only_on_pending_frames():
    pending = {"status": "pending", "missed_json": json.dumps(MISSED), "ai_boxes_json": json.dumps(BOXES)}
    out = widen_audit(pending, OLD, NEW)
    assert json.loads(out["missed_json"]) == [{**MISSED[0], "look_alikes": NEW}, MISSED[1]]
    assert json.loads(out["ai_boxes_json"])[0]["look_alikes"] == NEW
    assert set(widen_audit({**pending, "status": "done"}, OLD, NEW)) == {"missed_json"}


def test_widen_audit_leaves_other_groups_and_marks_with_a_sku_alone():
    other = [{"sku_id": None, "look_alikes": ["cheese145", "hot160"]}, {"sku_id": "hot160", "look_alikes": sorted(OLD)}]
    boxes = [{"box_id": 1, "look_alikes": sorted(OLD)}, {"box_id": 2, "needs_flavour": True, "look_alikes": ["a", "b"]}]
    row = {"status": "pending", "missed_json": json.dumps(other), "ai_boxes_json": json.dumps(boxes)}
    assert widen_audit(row, OLD, NEW) == {}


def test_widen_audit_without_marks_or_boxes_changes_nothing():
    assert widen_audit({"status": "pending"}, OLD, NEW) == {}


def test_apply_widen_writes_each_changed_audit(table):
    table.put_item(Item=audit("TRN-1"))
    table.put_item(Item=audit("TRN-2", status="done"))
    table.put_item(Item=audit("TRN-3", missed_json="[]", ai_boxes_json="[]"))
    rows = [get(table, i) for i in ("TRN-1", "TRN-2", "TRN-3")]
    assert apply_widen(table, rows, OLD, NEW) == (["TRN-1", "TRN-2"], [])
    assert json.loads(get(table, "TRN-1")["ai_boxes_json"])[0]["look_alikes"] == NEW
    assert json.loads(get(table, "TRN-2")["ai_boxes_json"]) == BOXES
    assert json.loads(get(table, "TRN-2")["missed_json"])[0]["look_alikes"] == NEW


def test_apply_widen_skips_an_audit_changed_after_it_was_read(table):
    table.put_item(Item=audit("TRN-1"))
    read = get(table)
    changed = json.dumps([{"sku_id": "hot160", "x": 9, "y": 9}])
    table.update_item(
        Key={"store_id": STORE, "audit_id": "TRN-1"},
        UpdateExpression="SET missed_json = :v",
        ExpressionAttributeValues={":v": changed},
    )
    assert apply_widen(table, [read], OLD, NEW) == ([], ["TRN-1"])
    item = get(table)
    assert item["missed_json"] == changed
    assert item["ai_boxes_json"] == json.dumps(BOXES)


def test_put_sku_never_overwrites(sku_table):
    assert put_sku(sku_table, ROW) is True
    assert put_sku(sku_table, {**ROW, "brand": "X"}) is False
    assert sku_table.get_item(Key={"sku_id": ROW["sku_id"]})["Item"]["brand"] == "Slide"


def test_widen_dry_run_writes_nothing(table, capsys):
    table.put_item(Item=audit("TRN-1"))
    before = get(table)
    assert run_widen(table, CAMERA, OLD, NEW, do_apply=False) == 0
    assert get(table) == before
    out = capsys.readouterr().out
    assert "TRN-1" in out and "dry run: nothing written (use --apply)" in out


def test_run_widen_apply_writes(table, capsys):
    table.put_item(Item=audit("TRN-1"))
    assert run_widen(table, CAMERA, OLD, NEW, do_apply=True) == 0
    assert json.loads(get(table)["missed_json"])[0]["look_alikes"] == NEW
    assert "widened 1, skipped 0" in capsys.readouterr().out


def test_widen_refuses_groups_that_do_not_widen(table, capsys):
    """R24: --old must be a strict subset of --new; else exit 2, with nothing written."""
    table.put_item(Item=audit("TRN-1"))
    before = get(table)
    missing_one = ["bbq150", "cheese145", "hot160", "original145"]  # sourcream150 left out
    for old, new in ((OLD, sorted(OLD)), (OLD | {"x"}, NEW), (OLD, missing_one), (OLD, ["bbq150"])):
        assert run_widen(table, CAMERA, old, new, do_apply=True) == 2
    assert get(table) == before
    captured = capsys.readouterr()
    assert captured.err.count("is not a strict subset of --new") == 4 and captured.out == ""


def test_widen_main_refuses_before_opening_aws(monkeypatch):
    def no_aws(*args, **kwargs):
        raise AssertionError("AWS was opened")

    monkeypatch.setattr(new_flavour.boto3, "Session", no_aws)
    group = ",".join(sorted(OLD))
    assert new_flavour.main(["widen", "--camera", CAMERA, "--old", group, "--new", group, "--apply"]) == 2


def test_widen_dry_run_prints_the_old_and_the_new_group_once_at_the_top(table, capsys):
    table.put_item(Item=audit("TRN-1"))
    run_widen(table, CAMERA, OLD, NEW, do_apply=False)
    lines = capsys.readouterr().out.splitlines()
    assert lines[:2] == [
        "old group: cheese145, hot160, original145, sourcream150",
        "new group: bbq150, cheese145, hot160, original145, sourcream150",
    ]
    assert sum(line.startswith(("old group", "new group")) for line in lines) == 2


def test_put_sku_dry_run_writes_nothing_and_apply_writes_once(sku_table, capsys):
    assert run_put_sku(sku_table, ROW, do_apply=False) == 0
    assert "Item" not in sku_table.get_item(Key={"sku_id": ROW["sku_id"]})
    assert "dry run: nothing written (use --apply)" in capsys.readouterr().out
    assert run_put_sku(sku_table, ROW, do_apply=True) == 0
    assert sku_table.get_item(Key={"sku_id": ROW["sku_id"]})["Item"]["model_alias"] == "bbq150"
    assert run_put_sku(sku_table, ROW, do_apply=True) == 0
    assert "already exists" in capsys.readouterr().out
