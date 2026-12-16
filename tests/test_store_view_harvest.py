"""Gathering store frames for training (training/store_view/harvest.py): one manifest row per capture."""

import json
import subprocess
import sys
import time
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path

import pytest

from tests.conftest import BUCKET, REGION, TABLE
from training.store_view import harvest
from training.store_view.harvest import (
    audit_ids_by_capture,
    capture_prefix,
    frame_relpath,
    merge_manifest,
    merge_rows,
    next_range,
    rows_from_audits,
    rows_from_captures,
)

HUB = "milk-demo-base-databucket-test"
ANALYTICS = "milk-backend-development-test"


def capture(capture_id, ts, **extra):
    item = {
        "camera_id": "CAM-S01-A",
        "capture_id": capture_id,
        "capture_timestamp": ts,
        "image_key": f"frames/CAM-S01-A/{ts[:10]}/{capture_id}.jpg",
        "source_bucket": HUB,
        "detections_json": '[{"sku_id": "cheese145", "conf": 0.9, "box": [10, 20, 30, 40]}]',
    }
    item.update(extra)
    return item


def audit(audit_id, capture_id, ts):
    return {
        "audit_id": audit_id,
        "camera_id": "CAM-S01-A",
        "capture_id": capture_id,
        "capture_timestamp": ts,
        "image_key": f"audits/frames/CAM-S01-A/{ts[:10]}/{capture_id}.jpg",
        "display_visible": True,
        "ai_boxes_json": '[{"box_id": 1, "sku_id": "hot160", "conf": 0.5, "box": [1, 2, 3, 4]}]',
    }


def test_frame_relpath_uses_the_ict_day():
    # 05:00 in Vietnam is still the day before in UTC: the folder must follow the store's own day
    assert frame_relpath("CAP-S01-20261125-050000", "2026-11-25T05:00:00+07:00") == (
        "2026-11-25/CAP-S01-20261125-050000.jpg"
    )


def test_capture_prefix_follows_the_store_of_the_camera():
    assert capture_prefix("CAM-S01-A") == "CAP-S01-"
    assert capture_prefix("CAM-S02-B") == "CAP-S02-"


def test_captures_without_a_frame_are_left_out():
    rows = rows_from_captures([capture("CAP-S01-20261124-120000", "2026-11-24T12:00:00+07:00", image_key="")])
    assert rows == []


def test_capture_rows_carry_what_training_needs():
    item = capture(
        "CAP-S01-20261124-120000", "2026-11-24T12:00:00+07:00", display_visible=False, display_score=Decimal("0.42")
    )
    (row,) = rows_from_captures([item])
    assert row["capture_id"] == "CAP-S01-20261124-120000"
    assert (row["bucket"], row["image_key"]) == (HUB, "frames/CAM-S01-A/2026-11-24/CAP-S01-20261124-120000.jpg")
    assert row["display_visible"] is False and row["display_score"] == 0.42
    assert row["boxes"] == [{"sku_id": "cheese145", "conf": 0.9, "box": [10, 20, 30, 40]}]
    assert row["audit_ids"] == [] and row["path"] == "2026-11-24/CAP-S01-20261124-120000.jpg"


def test_missing_display_fields_mean_the_display_was_seen():
    # captures from before the display check (24/11 19:03) carry no display_visible: they saw the display
    (row,) = rows_from_captures([capture("CAP-S01-20261123-120000", "2026-11-23T12:00:00+07:00")])
    assert row["display_visible"] is True and row["display_score"] is None


def test_merge_keeps_one_row_per_capture_and_lists_its_audits():
    ts = "2026-11-24T12:00:13+07:00"
    hub = rows_from_captures([capture("CAP-S01-20261124-120013-4", ts)])
    audits = rows_from_audits(
        [
            audit("AUD-CAM-S01-A-20261124-12", "CAP-S01-20261124-120013-4", ts),
            audit("TRN-CAM-S01-A-20261124-12", "CAP-S01-20261124-120013-4", ts),
        ],
        ANALYTICS,
    )
    (row,) = merge_rows(hub, audits)
    assert row["bucket"] == HUB
    assert row["audit_ids"] == ["AUD-CAM-S01-A-20261124-12", "TRN-CAM-S01-A-20261124-12"]


def test_an_audit_frame_whose_hub_copy_expired_is_kept():
    ts = "2026-11-23T12:49:00+07:00"
    audits = rows_from_audits([audit("AUD-CAM-S01-A-20261123-12", "CAP-S01-20261123-124900", ts)], ANALYTICS)
    (row,) = merge_rows([], audits)
    assert (row["bucket"], row["image_key"]) == (
        ANALYTICS,
        "audits/frames/CAM-S01-A/2026-11-23/CAP-S01-20261123-124900.jpg",
    )
    assert row["audit_ids"] == ["AUD-CAM-S01-A-20261123-12"]
    assert row["boxes"] == [{"box_id": 1, "sku_id": "hot160", "conf": 0.5, "box": [1, 2, 3, 4]}]


def test_merged_rows_come_out_in_time_order():
    later = capture("CAP-S01-20261124-130000", "2026-11-24T13:00:00+07:00")
    earlier = capture("CAP-S01-20261124-120000", "2026-11-24T12:00:00+07:00")
    rows = merge_rows(rows_from_captures([later, earlier]), [])
    assert [r["capture_id"] for r in rows] == ["CAP-S01-20261124-120000", "CAP-S01-20261124-130000"]


def _row(capture_id, day, audit_ids=()):
    return {
        "capture_id": capture_id,
        "capture_timestamp": f"{day}T12:00:00+07:00",
        "audit_ids": list(audit_ids),
        "path": f"{day}/{capture_id}.jpg",
    }


def test_merge_keeps_every_row_and_takes_the_fetched_row_of_a_capture_found_again():
    """R66: a union by capture id. Rows already there stay, a capture found again takes its fetched row, new rows are
    added, nothing is dropped; every row's audit ids are read again."""
    old = [_row("CAP-S01-20261125-120000", "2026-11-25"), _row("CAP-S01-20261130-100000", "2026-11-30", ["TRN-old"])]
    again = {**_row("CAP-S01-20261130-100000", "2026-11-30"), "bucket": "analytics"}
    fetched = [again, _row("CAP-S01-20261130-110000", "2026-11-30")]
    audit_ids = {"CAP-S01-20261125-120000": ["AUD-1"], "CAP-S01-20261130-110000": ["TRN-2"]}
    rows = merge_manifest(old, fetched, audit_ids)
    assert [r["capture_id"] for r in rows] == [
        "CAP-S01-20261125-120000",
        "CAP-S01-20261130-100000",
        "CAP-S01-20261130-110000",
    ]
    assert rows[1]["bucket"] == "analytics"  # found again: its fetched row
    assert [r["audit_ids"] for r in rows] == [["AUD-1"], [], ["TRN-2"]]
    assert old[0]["audit_ids"] == [] and "bucket" not in old[1]  # the inputs are not changed


def test_a_day_listed_again_after_its_capture_rows_expired_keeps_every_row():
    """R66: the captures table keeps a row 7 days; a re-list of an older day finds only its labelled frames' copies.
    Replacing the day's rows by them dropped its other frames from the manifest (R59 as first written)."""
    day = "2026-11-26"
    old = [_row(f"CAP-S01-20261126-1{m}0000", day) for m in range(5)]  # frames on disk
    labelled = {**_row("CAP-S01-20261126-120000", day), "bucket": "analytics"}  # the only one listed again
    rows = merge_manifest(old, [labelled], {})
    assert [r["capture_id"] for r in rows] == [r["capture_id"] for r in old]
    assert rows[2]["bucket"] == "analytics"


def test_merge_sorts_by_time_and_clears_audit_ids_no_longer_listed():
    old = [_row("CAP-S01-20261125-130000", "2026-11-25", ["AUD-gone"])]
    rows = merge_manifest(old, [_row("CAP-S01-20261124-120000", "2026-11-24")], {})
    assert [r["capture_id"] for r in rows] == ["CAP-S01-20261124-120000", "CAP-S01-20261125-130000"]
    assert rows[1]["audit_ids"] == []


def test_audit_ids_by_capture_collects_every_audit_of_a_capture():
    audits = [
        audit("AUD-A", "CAP-1", "2026-11-24T12:00:00+07:00"),
        audit("TRN-B", "CAP-1", "2026-11-24T12:00:00+07:00"),
    ]
    assert audit_ids_by_capture(audits) == {"CAP-1": ["AUD-A", "TRN-B"]}


def test_next_range_starts_at_the_last_day_so_a_half_harvested_day_is_completed():
    """R59/R66: HUYHOANG's manifest was written 26/11 14:47; the rest of 26/11 is fetched by listing that day again."""
    rows = [_row("a", "2026-11-25"), _row("b", "2026-11-26")]
    assert next_range(rows, date(2026, 11, 30)) == ("2026-11-26", "2026-11-29")


def test_next_range_lists_yesterday_again_and_is_none_once_the_manifest_reaches_today():
    assert next_range([_row("a", "2026-11-29")], date(2026, 11, 30)) == ("2026-11-29", "2026-11-29")
    assert next_range([_row("a", "2026-11-30")], date(2026, 11, 30)) is None


def test_next_range_starts_at_first_without_a_manifest():
    assert next_range([], date(2026, 11, 25)) == ("2026-11-22", "2026-11-24")


# ---- main(), end to end on a fake AWS (moto): the glue that keeps scoring frames out of training ----

CAM = "CAM-S01-A"


@pytest.mark.parametrize(
    "argv",
    [
        [],
        ["--first", "2026-11-22"],
        ["--last", "2026-11-25"],
        ["--auto-range", "--first", "2026-11-22"],
        ["--auto-range", "--first", "2026-11-22", "--last", "2026-11-25"],
    ],
)
def test_bad_range_flags_stop_before_any_aws_call(argv, tmp_path):
    with pytest.raises(SystemExit) as exc:
        harvest.main([*argv, "--out", str(tmp_path)])
    assert exc.value.code == 2


@pytest.fixture
def fake_store(aws, monkeypatch, tmp_path):
    s3, captures = aws
    import boto3

    audits = boto3.resource("dynamodb", region_name=REGION).create_table(
        TableName="milk-test-audits",
        BillingMode="PAY_PER_REQUEST",
        AttributeDefinitions=[{"AttributeName": "audit_id", "AttributeType": "S"}],
        KeySchema=[{"AttributeName": "audit_id", "KeyType": "HASH"}],
    )
    monkeypatch.setattr(harvest, "CAPTURES_TABLE", TABLE)
    monkeypatch.setattr(harvest, "AUDITS_TABLE", "milk-test-audits")
    monkeypatch.setenv("MILK_ANALYTICS_BUCKET", BUCKET)

    class Clock(datetime):
        @classmethod
        def now(cls, tz=None):
            return datetime(2026, 11, 30, 9, 0, tzinfo=tz)

    monkeypatch.setattr(harvest, "datetime", Clock)

    def put_capture(cid, day, hour="100000", with_frame=True):
        ts = f"{day}T{hour[:2]}:{hour[2:4]}:{hour[4:]}+07:00"
        key = f"frames/{CAM}/{day}/{cid}.jpg"
        captures.put_item(
            Item={
                "camera_id": CAM,
                "capture_id": cid,
                "capture_timestamp": ts,
                "image_key": key,
                "source_bucket": BUCKET,
            }
        )
        if with_frame:
            s3.put_object(Bucket=BUCKET, Key=key, Body=b"jpg")
        return ts

    def put_audit(audit_id, cid, ts):
        audits.put_item(
            Item={"audit_id": audit_id, "camera_id": CAM, "capture_id": cid, "capture_timestamp": ts, "image_key": ""}
        )

    return put_capture, put_audit, tmp_path


def _run(out):
    harvest.main(["--camera", CAM, "--auto-range", "--out", str(out), "--region", REGION])
    folder = out / CAM
    rows = [json.loads(x) for x in (folder / "manifest.jsonl").read_text(encoding="utf-8").splitlines()]
    assert not (folder / "manifest.jsonl.tmp").exists()
    return rows


def _old_row(cid, day, audit_ids):
    return {
        "capture_id": cid,
        "capture_timestamp": f"{day}T09:00:00+07:00",
        "path": f"{day}/{cid}.jpg",
        "audit_ids": audit_ids,
    }


def _write_old(out, rows):
    folder = out / CAM
    folder.mkdir(parents=True)
    (folder / "manifest.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")


def test_auto_range_completes_the_last_day_fetches_the_missing_ones_and_merges(fake_store):
    put_capture, put_audit, out = fake_store
    old25, old26 = "CAP-S01-20261125-090000", "CAP-S01-20261126-090000"
    _write_old(out, [_old_row(old25, "2026-11-25", ["AUD-stale"]), _old_row(old26, "2026-11-26", [])])
    put_audit("AUD-new", old25, "2026-11-25T09:00:00+07:00")  # an old frame turned scoring: must be listed now
    # 26/11, the manifest's last day, was harvested at 14:47: its afternoon is fetched now. old26 is no longer in the
    # captures table (it keeps a row 7 days), and stays.
    afternoon = "CAP-S01-20261126-150000"
    put_capture(afternoon, "2026-11-26", hour="150000")
    ts27 = put_capture("CAP-S01-20261127-100000", "2026-11-27")
    put_capture("CAP-S01-20261128-100000", "2026-11-28", with_frame=False)  # S3 key is gone
    put_capture("CAP-S01-20261129-235500", "2026-11-29", hour="235500")  # last day (yesterday)
    put_capture("CAP-S01-20261130-010000", "2026-11-30")  # today: not fetched yet
    put_audit("AUD-27", "CAP-S01-20261127-100000", ts27)

    rows = _run(out)

    assert [r["capture_id"] for r in rows] == [
        old25,
        old26,
        afternoon,
        "CAP-S01-20261127-100000",
        "CAP-S01-20261129-235500",
    ]
    assert [r["audit_ids"] for r in rows] == [["AUD-new"], [], [], ["AUD-27"], []]
    assert (out / CAM / "2026-11-26" / f"{afternoon}.jpg").is_file()
    assert (out / CAM / "2026-11-27" / "CAP-S01-20261127-100000.jpg").is_file()
    assert (out / CAM / "2026-11-29" / "CAP-S01-20261129-235500.jpg").is_file()


def test_an_explicit_range_adds_its_days_and_keeps_every_other_day(fake_store):
    """R66: --first/--last wrote a manifest of only the days asked for, wiping every other day's rows."""
    put_capture, _, out = fake_store
    kept = [
        _old_row("CAP-S01-20261125-090000", "2026-11-25", []),
        _old_row("CAP-S01-20261126-090000", "2026-11-26", []),
    ]
    _write_old(out, kept)
    put_capture("CAP-S01-20261127-100000", "2026-11-27")
    harvest.main(
        ["--camera", CAM, "--first", "2026-11-27", "--last", "2026-11-27", "--out", str(out), "--region", REGION]
    )
    rows = [json.loads(x) for x in (out / CAM / "manifest.jsonl").read_text(encoding="utf-8").splitlines()]
    assert [r["capture_id"] for r in rows] == [
        "CAP-S01-20261125-090000",
        "CAP-S01-20261126-090000",
        "CAP-S01-20261127-100000",
    ]


def test_auto_range_with_no_missing_day_still_refreshes_every_audit_list(fake_store):
    _, put_audit, out = fake_store
    a, b = "CAP-S01-20261128-090000", "CAP-S01-20261129-090000"
    _write_old(out, [_old_row(a, "2026-11-28", ["AUD-gone"]), _old_row(b, "2026-11-29", [])])
    put_audit("AUD-b", b, "2026-11-29T09:00:00+07:00")
    put_audit("TRN-b", b, "2026-11-29T09:00:00+07:00")

    rows = _run(out)

    assert [r["capture_id"] for r in rows] == [a, b]
    assert rows[0]["audit_ids"] == []
    assert sorted(rows[1]["audit_ids"]) == ["AUD-b", "TRN-b"]


# ---- one harvest at a time (R67): the daily task and a stage's harvest share the camera folder ----

REPO = Path(__file__).resolve().parents[1]


def test_a_second_harvest_waits_for_the_lock_then_pauses(tmp_path, capsys):
    """R67: two harvests at once would each write the manifest they read, and one would lose the other's rows. The
    second waits for the first (60 minutes by default), then stops with a clear message, before any AWS call."""
    assert harvest.LOCK_WAIT_MIN == 60
    with harvest.harvest_lock(tmp_path / CAM, wait_s=0) as held:
        assert held == tmp_path / CAM / ".harvest.lock"
        started = time.monotonic()
        with pytest.raises(SystemExit) as stop:
            harvest.main(["--camera", CAM, "--auto-range", "--out", str(tmp_path), "--lock-wait-min", "0.01"])
        waited = time.monotonic() - started
    assert stop.value.code == 3  # R72: a pause (ops/cycle.py PAUSE_EXITS), not a failure
    assert waited >= 0.5  # it waited its 0.6 s before giving up
    assert "another harvest holds" in capsys.readouterr().err
    with harvest.harvest_lock(tmp_path / CAM, wait_s=0):  # free again once its holder let it go
        pass


def test_the_lock_holds_across_processes_and_goes_with_its_holder(tmp_path):
    folder = tmp_path / CAM
    code = (
        "import sys, time\nfrom pathlib import Path\nfrom training.store_view.harvest import harvest_lock\n"
        "with harvest_lock(Path(sys.argv[1]), wait_s=0):\n    print('held', flush=True)\n    time.sleep(120)\n"
    )
    holder = subprocess.Popen([sys.executable, "-c", code, str(folder)], cwd=REPO, stdout=subprocess.PIPE, text=True)
    try:
        assert holder.stdout.readline().strip() == "held"
        with pytest.raises(harvest.HarvestBusy):
            with harvest.harvest_lock(folder, wait_s=0.2, poll_s=0.05):
                pass
    finally:
        holder.kill()  # no clean exit: the OS lets the lock go with the process
        holder.wait()
    with harvest.harvest_lock(folder, wait_s=10, poll_s=0.05):
        pass


def test_a_normal_harvest_takes_and_leaves_the_lock(fake_store):
    put_capture, _, out = fake_store
    put_capture("CAP-S01-20261129-100000", "2026-11-29")
    _run(out)
    assert (out / CAM / ".harvest.lock").is_file()
    with harvest.harvest_lock(out / CAM, wait_s=0):  # left free
        pass


# ---- R71: one bad audit does not stop the harvest ----


@pytest.mark.parametrize("bad_ts", ["", "not a time", "2026-11-27T10:00:00"])  # empty, garbage, no offset
def test_an_audit_without_a_usable_timestamp_is_skipped_and_named(fake_store, bad_ts, capsys):
    put_capture, put_audit, out = fake_store
    ts = put_capture("CAP-S01-20261127-100000", "2026-11-27")
    put_audit("AUD-good", "CAP-S01-20261127-100000", ts)
    put_audit("AUD-bad", "CAP-S01-20261127-110000", bad_ts)

    rows = _run(out)

    assert [(r["capture_id"], r["audit_ids"]) for r in rows] == [("CAP-S01-20261127-100000", ["AUD-good"])]
    printed = capsys.readouterr().out
    assert "AUD-bad" in printed and "AUD-good" not in printed


# ---- R73: the manifest write survives a reader holding the file ----


def test_the_manifest_write_retries_while_a_reader_holds_the_file(tmp_path, monkeypatch):
    calls = []
    real = harvest.os.replace

    def flaky(src, dst):
        calls.append(1)
        if len(calls) <= 2:
            raise PermissionError("in use")
        real(src, dst)

    monkeypatch.setattr(harvest.os, "replace", flaky)
    monkeypatch.setattr(harvest.time, "sleep", lambda s: None)
    path = tmp_path / "manifest.jsonl"
    harvest._write_manifest(path, [{"capture_id": "a"}])
    assert len(calls) == 3 and json.loads(path.read_text(encoding="utf-8")) == {"capture_id": "a"}


def test_the_manifest_write_gives_up_after_ten_tries(tmp_path, monkeypatch):
    calls, naps = [], []

    def never(src, dst):
        calls.append(1)
        raise PermissionError("in use")

    monkeypatch.setattr(harvest.os, "replace", never)
    monkeypatch.setattr(harvest.time, "sleep", naps.append)
    with pytest.raises(PermissionError):
        harvest._write_manifest(tmp_path / "manifest.jsonl", [])
    assert len(calls) == 10 and naps == [0.5] * 9


def test_the_label_bucket_is_named_after_the_account_unless_the_setting_names_it(aws, monkeypatch):
    import boto3

    monkeypatch.delenv("MILK_ANALYTICS_BUCKET", raising=False)
    session = boto3.Session(region_name=REGION)
    account = session.client("sts").get_caller_identity()["Account"]
    assert harvest.analytics_bucket(session) == f"milk-backend-development-{account}"
    monkeypatch.setenv("MILK_ANALYTICS_BUCKET", "another")
    assert harvest.analytics_bucket(session) == "another"
