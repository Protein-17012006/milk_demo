"""Ingest: the recompute of past days, one day at a time over several ticks."""

from __future__ import annotations

from datetime import UTC, datetime
from types import SimpleNamespace

import boto3
import pytest
from backend_support import (
    CHEESE,
    HOT,
    _backend,
    _cheese_then_empty,
    _event_keys,
    _ingest,
    _put_shelf,
    _shelf,
    _shelf_plan,
    _table,
    _tick,
)
from moto import mock_aws

ASKED = "2026-11-21T14:22:30+07:00"
DAYS = ("20261117", "20261118", "20261119", "20261120")


def _stored_days() -> None:
    """Four past days as ticks left them, two hours each: Cheese there at 14:00, gone at 15:00, back at 15:10. Hot was
    never counted and is not on the plan yet."""
    for day in DAYS:
        for minute, units in (("1400", 5), ("1405", 5), ("1500", 0), ("1505", 0), ("1510", 5), ("1515", 5)):
            fields = {"bucket": f"{day}-{minute}", "counts": {CHEESE: units}, "captures": 1, "cameras": ["CAM-S01-A"]}
            _put_shelf(f"check#{day}-{minute}", **fields, confident_skus=[CHEESE] if units else [])


def _ask(expected=(CHEESE, HOT), at=ASKED) -> None:
    joined = {"shelf_plan_updated_at": "2026-11-18T00:00:00+07:00"}
    _shelf_plan(expected=expected, **joined, shelf_recompute_requested_at=at)


def _store() -> dict:
    return _table("test-store-list").get_item(Key={"store_id": "DEMO-S01"})["Item"]


def _everything() -> tuple:
    """What the website reads: the shelf table but for the place kept between steps, and the events."""
    shelf = {i["key"]: i for i in _table("test-shelf").scan()["Items"] if i["key"] != "recompute"}
    events = {i["event_key"]: i for i in _table("test-shelf-events").scan()["Items"]}
    return shelf, events


def _one_day_a_step(monkeypatch: pytest.MonkeyPatch, ingest) -> None:
    real = ingest.recompute_step
    monkeypatch.setattr(ingest, "recompute_step", lambda *args, **kw: real(*args, **{**kw, "seconds": 0}))


@mock_aws
def test_a_recompute_over_many_ticks_ends_as_one_done_at_once(monkeypatch: pytest.MonkeyPatch):
    _, ingest = _backend(monkeypatch)
    _stored_days()
    _cheese_then_empty(ingest)
    _ask()
    _tick(ingest)
    at_once = _everything()
    assert len(at_once[1]) == 9  # each past day Cheese went out and came back; today it went out
    assert [HOT in at_once[0][f"day#{day}"]["skus"] for day in DAYS] == [False, True, True, True]  # joined 18/11

    _ask(at="2026-11-21T14:22:40+07:00")
    _one_day_a_step(monkeypatch, ingest)
    ticks = 0
    while "shelf_recompute_requested_at" in _store():
        _tick(ingest)
        ticks += 1
        assert ticks < 20
    assert ticks == 15  # RECOMPUTE_DAYS
    assert _everything() == at_once
    assert _shelf("recompute") is None


@mock_aws
def test_between_two_steps_every_day_keeps_its_numbers(monkeypatch: pytest.MonkeyPatch):
    # 29/11: the recompute deleted 15 days before it wrote any, and ran out of its 60 seconds
    _, ingest = _backend(monkeypatch)
    _stored_days()
    _cheese_then_empty(ingest)
    _ask(expected=(CHEESE,))
    _tick(ingest)
    rollups = {k for k in _everything()[0] if k.startswith(("day#", "hour#"))}
    events = set(_event_keys())

    _ask()
    _one_day_a_step(monkeypatch, ingest)
    for _ in range(12):
        _tick(ingest)
        assert rollups <= set(_everything()[0])
        assert events <= set(_event_keys())
    assert "shelf_recompute_requested_at" in _store()


@mock_aws
def test_a_recompute_cut_off_inside_a_day_goes_on_from_that_day(monkeypatch: pytest.MonkeyPatch):
    _, ingest = _backend(monkeypatch)
    _stored_days()
    _cheese_then_empty(ingest)
    _ask()
    _tick(ingest)
    at_once = _everything()

    _ask(at="2026-11-21T14:22:40+07:00")
    real, calls = ingest._write_rollups, []

    def cut_off(ddb, store_id, hours):
        calls.append(hours)
        if len(calls) == 13:  # 19/11: its checks and events are written, its rollups are not
            raise TimeoutError("the Lambda's time is up")
        return real(ddb, store_id, hours)

    monkeypatch.setattr(ingest, "_write_rollups", cut_off)
    with pytest.raises(TimeoutError):
        _tick(ingest)
    assert _shelf("recompute")["next_day"] == "20261119"
    _tick(ingest)
    assert "shelf_recompute_requested_at" not in _store()
    assert _everything() == at_once


@mock_aws
def test_a_plan_saved_during_a_recompute_starts_it_over(monkeypatch: pytest.MonkeyPatch):
    _, ingest = _backend(monkeypatch)
    _stored_days()
    _ask()
    _one_day_a_step(monkeypatch, ingest)
    for _ in range(14):
        _tick(ingest)
    assert HOT in _shelf("day#20261119")["skus"]
    _ask(expected=(CHEESE,), at="2026-11-21T15:00:00+07:00")
    _tick(ingest)
    assert _shelf("recompute")["next_day"] == "20261108"
    for _ in range(14):
        _tick(ingest)
    assert "shelf_recompute_requested_at" not in _store()
    assert HOT not in _shelf("day#20261119")["skus"]


@mock_aws
def test_the_tick_goes_on_while_a_recompute_is_under_way(monkeypatch: pytest.MonkeyPatch):
    _, ingest = _backend(monkeypatch)
    _shelf_plan()
    _cheese_then_empty(ingest)
    _tick(ingest)
    _ask(expected=(CHEESE,))
    _one_day_a_step(monkeypatch, ingest)
    for hhmmss in ("142010", "142510"):
        _ingest(ingest, "CAM-S01-A", hhmmss, [("cheese145", 4)])
    _tick(ingest, now="2026-11-21T14:32:00+07:00")
    assert "shelf_recompute_requested_at" in _store()
    assert _shelf("state")["last_bucket"] == "20261121-1425"
    assert _event_keys() == [f"20261121-1410#{CHEESE}#OOS", f"20261121-1420#{CHEESE}#RESTOCKED"]


def _stored(bucket: str, units: int) -> None:
    fields = {"bucket": bucket, "counts": {CHEESE: units}, "captures": 1, "cameras": ["CAM-S01-A"]}
    _put_shelf(f"check#{bucket}", **fields, confident_skus=[CHEESE] if units else [])


def _old_event(at: str, kind: str, **fields) -> None:
    item = {"store_id": "DEMO-S01", "event_key": f"{at}#{CHEESE}#{kind}", "at": at, "type": kind, "sku_id": CHEESE}
    _table("test-shelf-events").put_item(Item={**item, "delta": -5, "level_before": 5, "level_after": 0, **fields})


@mock_aws
def test_an_event_confirmed_the_next_morning_keeps_its_photos_and_is_never_missing(monkeypatch: pytest.MonkeyPatch):
    # real data, 04/12: gone at the day's last check, confirmed by the next day's first one
    _, ingest = _backend(monkeypatch)
    for bucket, units in (("20261119-2145", 5), ("20261119-2150", 5), ("20261119-2155", 0)):
        _stored(bucket, units)
    for bucket in ("20261120-0600", "20261120-0605"):
        _stored(bucket, 0)
    photos = {"photo_before_key": "kept-before.jpg", "photo_after_key": "kept-after.jpg"}
    boxes = {"boxes_before": [[1, 2, 3, 4]], "boxes_after": []}
    _old_event("20261119-2155", "OOS", **photos, **boxes)
    _old_event("20261119-2155", "LOW_STOCK")  # the new plan's replay does not find this one
    _ask(expected=(CHEESE,))
    _one_day_a_step(monkeypatch, ingest)
    seen = []
    while "shelf_recompute_requested_at" in _store():
        _tick(ingest)
        seen.append(_event_keys())
        assert len(seen) < 20
    key = f"20261119-2155#{CHEESE}#OOS"
    assert all(key in keys for keys in seen)
    assert seen[-1] == [key]
    event = _table("test-shelf-events").get_item(Key={"store_id": "DEMO-S01", "event_key": key})["Item"]
    assert {k: event[k] for k in (*photos, *boxes)} == {**photos, **boxes}
    assert _shelf("hour#20261119-21")["skus"][CHEESE]["oos_started"] == 1
    assert _shelf("day#20261119")["skus"][CHEESE]["oos_started"] == 1


@mock_aws
def test_the_first_day_starts_from_the_day_before_which_is_left_alone(monkeypatch: pytest.MonkeyPatch):
    _, ingest = _backend(monkeypatch)
    for bucket, units in (("20261118-2145", 5), ("20261118-2150", 5), ("20261119-0600", 0), ("20261119-0605", 0)):
        _stored(bucket, units)
    _put_shelf("day#20261118", checks=190, max_total=20, confident_skus=[CHEESE], skus={})
    _old_event("20261118-2150", "LOW_STOCK")
    _shelf_plan()
    asked = {"action": "shelf_recompute", "store_id": "DEMO-S01", "days": 3, "now": "2026-11-21T14:22:00+07:00"}
    assert ingest.lambda_handler(asked)["done"]
    assert _event_keys() == [f"20261118-2150#{CHEESE}#LOW_STOCK", f"20261119-0600#{CHEESE}#OOS"]
    assert _shelf("day#20261118")["checks"] == 190


@mock_aws
def test_a_day_whose_checks_have_started_to_expire_is_left_alone(monkeypatch: pytest.MonkeyPatch):
    # checks are kept 15 days: on 21/11 at 14:22 the morning of 06/11 is gone, the afternoon is not
    _, ingest = _backend(monkeypatch)
    _put_shelf("day#20261106", checks=190, max_total=20, confident_skus=[CHEESE], skus={})
    fields = {"bucket": "20261106-1500", "counts": {CHEESE: 5}, "captures": 1, "cameras": ["CAM-S01-A"]}
    _put_shelf("check#20261106-1500", **fields, confident_skus=[CHEESE])
    _cheese_then_empty(ingest)
    _ask()
    _tick(ingest)
    assert _shelf("day#20261106")["checks"] == 190


@mock_aws
def test_an_hour_and_a_day_without_checks_lose_their_old_numbers(monkeypatch: pytest.MonkeyPatch):
    _, ingest = _backend(monkeypatch)
    _stored_days()
    old = {"checks": 12, "max_total": 9, "confident_skus": [CHEESE], "skus": {}}
    for key in ("hour#20261120-09", "hour#20261115-09", "day#20261115"):
        _put_shelf(key, **old)
    _ask(expected=(CHEESE,))
    _tick(ingest)
    assert [_shelf(k) for k in ("hour#20261120-09", "hour#20261115-09", "day#20261115")] == [None, None, None]
    assert _shelf("day#20261120")["checks"] == 6


@mock_aws
def test_a_recompute_asked_by_hand_is_finished_by_the_ticks(monkeypatch: pytest.MonkeyPatch):
    _, ingest = _backend(monkeypatch)
    _stored_days()
    _cheese_then_empty(ingest)
    _shelf_plan()
    _one_day_a_step(monkeypatch, ingest)
    asked = {"action": "shelf_recompute", "store_id": "DEMO-S01", "days": 3, "now": "2026-11-21T14:22:00+07:00"}
    assert ingest.lambda_handler(asked)["next_day"] == "20261120"
    _tick(ingest)
    assert "shelf_recompute_requested_at" in _store()
    _tick(ingest)
    assert "shelf_recompute_requested_at" not in _store()
    assert _shelf("day#20261118") is None  # three days asked: 19, 20 and 21
    assert _shelf("day#20261119")["checks"] == 6


@mock_aws
def test_a_recompute_of_a_store_that_is_not_there_makes_none(monkeypatch: pytest.MonkeyPatch):
    _, ingest = _backend(monkeypatch)
    out = ingest.lambda_handler({"action": "shelf_recompute", "store_id": "NOPE"})
    assert out["error"] == "no such store"
    assert "Item" not in _table("test-store-list").get_item(Key={"store_id": "NOPE"})


@mock_aws
def test_a_recompute_that_fails_costs_no_store_its_numbers_of_now(monkeypatch: pytest.MonkeyPatch):
    _, ingest = _backend(monkeypatch)
    _cheese_then_empty(ingest)
    _ask(expected=(CHEESE,))

    def broken(*_args, **_kw):
        raise TimeoutError("a day that cannot be read")

    monkeypatch.setattr(ingest, "recompute_step", broken)
    with pytest.raises(TimeoutError):  # the run still fails, so the errors alarm tells of it
        _tick(ingest)
    assert _event_keys() == [f"20261121-1410#{CHEESE}#OOS"]
    assert _shelf("day#20261121")["checks"] == 4


@mock_aws
def test_the_recomputes_of_one_tick_share_its_time(monkeypatch: pytest.MonkeyPatch):
    _, ingest = _backend(monkeypatch)
    _ask()
    _table("test-store-list").put_item(Item={**_store(), "store_id": "DEMO-S02"})
    now, given = [0.0], []
    monkeypatch.setattr(ingest, "time", SimpleNamespace(monotonic=lambda: now[0]))

    def step(_s3, _ddb, store, _now, _aliases, seconds):
        given.append(seconds)
        now[0] += takes
        return {"done": False, "checks": 0}

    monkeypatch.setattr(ingest, "recompute_step", step)
    takes = 10.0
    _tick(ingest)
    assert given == [25.0, 15.0]
    given.clear()
    takes = 30.0  # the first used it all: the second store's turn is the next tick
    _tick(ingest)
    assert given == [25.0]


@mock_aws
def test_totals_are_added_up_from_consistent_reads(monkeypatch: pytest.MonkeyPatch):
    _, ingest = _backend(monkeypatch)
    _stored_days()
    _cheese_then_empty(ingest)
    _ask()
    reads, real = [], ingest.query_all

    def query_all(table, **kw):
        if table.name in ("test-shelf", "test-shelf-events"):
            reads.append(kw.get("ConsistentRead"))
        return real(table, **kw)

    monkeypatch.setattr(ingest, "query_all", query_all)
    ingest._write_rollups(boto3.resource("dynamodb"), "DEMO-S01", {"20261120-14"})
    assert reads == [True] * 3
    reads.clear()
    store = {**_store(), "expected_skus": [CHEESE, HOT]}
    ingest.recompute_step(
        boto3.client("s3"), boto3.resource("dynamodb"), store, datetime(2026, 11, 21, 7, 22, tzinfo=UTC)
    )
    assert len(reads) > 15 and all(reads)
