"""Shelf events: the two photos, their boxes, and the verdicts people give."""

from __future__ import annotations

import json

import boto3
import pytest
from backend_support import (
    CHEESE,
    HOT,
    NOW,
    SOUR,
    TH_SWEET,
    _at,
    _backend,
    _call,
    _cheese_then_empty,
    _ingest,
    _kpi,
    _put_shelf,
    _shelf,
    _shelf_plan,
    _table,
    _tick,
)
from moto import mock_aws

# --- Confirming shelf events, with their photos ---

OOS_KEY = f"20261121-1410#{CHEESE}#OOS"


VERDICT_PATH = "/v1/shelf-events/verdict"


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
    items = _call(api, "GET", "/v1/shelf-events", groups="field_team")[1]["items"]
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
    items = _call(api, "GET", "/v1/shelf-events", groups="field_team")[1]["items"]
    assert [(i["event_key"], i["verdict"]) for i in items] == [(OOS_KEY, "unsure")]
    items = _call(api, "GET", "/v1/shelf-events", groups="datagent")[1]["items"]
    assert [i["event_key"] for i in items] == [OOS_KEY] and "verdict" not in items[0]  # what the team said is theirs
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
