"""Rebuilds a store's past days after its shelf plan changed, one day at a time, over as many ticks as it needs.

Each day is written before its old events and hours are removed, and the place reached is kept in the shelf table
(item `recompute`). A run that is cut off loses at most the day it was on: the next tick goes on from there, and until
then every other day keeps its numbers, old or new. The tick of the same run has just written today's items, so what is
read of the shelf here is read consistently. (On 29/11/2026 the recompute deleted 15 days first, ran out of its
60 seconds, and left the Dashboard empty.) The five-minute tick goes on as usual in between.
"""

from __future__ import annotations

import time
from collections.abc import Callable
from datetime import datetime, timedelta
from typing import Any

import shelf
from boto3.dynamodb.conditions import Key
from botocore.exceptions import ClientError
from common import from_dynamodb, query_all, to_dynamodb_safe
from ingest_captures import master_aliases
from ingest_core import CAPTURE_TTL_DAYS, ICT, SHELF_EVENTS_TABLE, SHELF_TABLE, STORE_LIST_TABLE, _store_cameras
from ingest_shelf import (
    BOX_KEYS,
    PHOTO_KEYS,
    _apply_check,
    _captures_by_bucket,
    _check_item,
    _event_item,
    _event_photos,
    _last_closed_bucket,
    _shelf_range,
    _write_rollups,
)

PROGRESS_KEY = "recompute"
STEP_SECONDS = 25.0  # no new day is started after this long: a day takes seconds, the Lambda has 60

# what a check knew of the display; checks stored before the display check have none of these
DISPLAY_FIELDS = (
    "captures_visible",
    "measurable",
    "unmeasured_reason",
    "image_key",
    "source_bucket",
    "frame_boxes",
    "positions",
    "confident_by_camera",
    "captures_zone",
)


def _next_day(day: str) -> str:
    return (datetime.strptime(day, "%Y%m%d") + timedelta(days=1)).strftime("%Y%m%d")


def _previous_day(day: str) -> str:
    return (datetime.strptime(day, "%Y%m%d") - timedelta(days=1)).strftime("%Y%m%d")


def _kept_from(now_utc: datetime) -> str:
    """The oldest bucket whose captures, and frames in the hub's bucket, are still there."""
    return shelf.bucket_of((now_utc - timedelta(days=CAPTURE_TTL_DAYS)).isoformat())


def _planned(table, ddb_resource, store: dict[str, Any], cameras, aliases, now_utc: datetime) -> list[str]:
    """The saved plan, else the suggestion: SKUs seen confidently in the last SUGGEST_DAYS days."""
    if store.get("expected_skus"):
        return sorted(store["expected_skus"])
    first = shelf.bucket_of((now_utc - timedelta(days=shelf.SUGGEST_DAYS)).isoformat())
    last = _last_closed_bucket(now_utc)
    cond = _shelf_range(store["store_id"], f"check#{first}", f"check#{last}")
    checks = query_all(table, KeyConditionExpression=cond)
    if not checks and cameras:
        found = _captures_by_bucket(ddb_resource, cameras, max(first, _kept_from(now_utc)), last)
        checks = [shelf.build_check(bucket, captures, aliases) for bucket, captures in found.items()]
    return sorted({sku for check in checks for sku in check.get("confident_skus") or []})


def _begin(table, ddb_resource, store: dict, flag: str, days: int, cameras, aliases, now_utc: datetime) -> dict:
    """The place before the first day. The first day is the oldest one whose checks are all still kept: with
    CHECK_TTL_DAYS kept, a day further back has lost its morning, and its numbers would be rebuilt too low. What is
    left of that day is stepped through and not written, so the first day's first checks have something to differ from.

    Two things carry over from the old state: when SKUs that started before these days started (since), and the
    plan's products that are not in view since before these days. No check replayed holds the move that put them out
    of view, and the arrangements start empty, so started in view an empty place would read out of stock (spec 3).
    Such a product comes back in view the usual way, seen surely in a measured check."""
    day = (now_utc.astimezone(ICT) - timedelta(days=days - 1)).strftime("%Y%m%d")
    first = f"{day}-0000"
    expected = _planned(table, ddb_resource, store, cameras, aliases, now_utc)
    key = {"store_id": store["store_id"], "key": "state"}
    old = from_dynamodb(table.get_item(Key=key, ConsistentRead=True).get("Item")) or {}
    place = {
        "flag": flag,
        "first": first,
        "next_day": day,
        "expected": expected,
        "since": {sku: bucket for sku, bucket in (old.get("since") or {}).items() if bucket < first},
        "skus": {
            sku: state
            for sku, state in (old.get("skus") or {}).items()
            if sku in expected and not shelf.in_view(state) and state.get("not_in_view_since", first) < first
        },
        "arrangements": {},
        "last_measured_bucket": None,
        "checks": 0,
        "unsettled": {},
    }
    before = _previous_day(day)
    _step_checks(_day_checks(ddb_resource, store, before, f"{before}-2355", cameras, aliases, now_utc), store, place)
    return place


def _day_checks(ddb_resource, store: dict, day: str, end: str, cameras, aliases, now_utc: datetime) -> dict[str, dict]:
    """The day's checks up to bucket `end`, by bucket: from captures still kept, older checks as stored."""
    first, frames_from = f"{day}-0000", _kept_from(now_utc)
    table = ddb_resource.Table(SHELF_TABLE)
    cond = _shelf_range(store["store_id"], f"check#{first}", f"check#{end}")
    stored = query_all(table, KeyConditionExpression=cond, ConsistentRead=True)
    checks = {c["bucket"]: c for c in stored}
    if cameras and frames_from <= end:
        found = _captures_by_bucket(ddb_resource, cameras, max(first, frames_from), end)
        for bucket, captures in found.items():
            if first <= bucket <= end:
                checks[bucket] = shelf.build_check(bucket, captures, aliases)
    return checks


def _step_checks(checks: dict[str, dict], store: dict, place: dict) -> tuple[dict[str, dict], list[dict[str, Any]]]:
    """Step the place through the checks in time order. Returns the checks as they are to be stored, and the events
    found, but for those timed before the first day: the days before are left as they are."""
    replayed: dict[str, dict[str, Any]] = {}
    events: list[dict[str, Any]] = []
    for bucket in sorted(checks):
        source = checks[bucket]
        check = {k: source[k] for k in ("bucket", "counts", "captures", "cameras", "confident_skus")}
        check.update({k: source[k] for k in DISPLAY_FIELDS if k in source})
        found, place["last_measured_bucket"] = _apply_check(
            check,
            store,
            place["expected"],
            place["skus"],
            place.get("last_measured_bucket"),  # a None is not stored between steps
            place["since"],
            place["arrangements"],
        )
        replayed[bucket] = check
        events += [event for event in found if event["at"] >= place["first"]]
    return replayed, events


def _unsettled(events: dict[str, dict], skus_state: dict[str, dict]) -> dict[str, dict]:
    """The events the next day may still bring back: a change is timed at the first of two checks in a row, and for
    one timed at its product's last check, the second is the next day's."""
    return {key: e for key, e in events.items() if e["at"] == (skus_state.get(e["sku_id"]) or {}).get("prev_bucket")}


def _replay_day(s3_client, ddb_resource, store: dict, place: dict, last: str, cameras, aliases, now_utc) -> None:
    """Rebuild the day place["next_day"] up to bucket `last`: its checks, then events and rollups. place (the state
    between days) is stepped in memory.

    An event that comes back with the same key keeps the photo keys it had, with no S3 call. A missing photo is
    copied only for events newer than the hub keeps frames: older frames are gone. An old event that the next day may
    still bring back (_unsettled) stays until that day is done, in the table and, with its photos, in the place."""
    store_id, day = store["store_id"], place["next_day"]
    table = ddb_resource.Table(SHELF_TABLE)
    events_table = ddb_resource.Table(SHELF_EVENTS_TABLE)
    end = min(f"{day}-2355", last)
    frames_from = _kept_from(now_utc)

    checks = _day_checks(ddb_resource, store, day, end, cameras, aliases, now_utc)
    in_day = Key("store_id").eq(store_id) & Key("event_key").between(f"{day}-0000", f"{end}~")
    found = query_all(events_table, KeyConditionExpression=in_day, ConsistentRead=True)
    old_events = {event["event_key"]: event for event in found}
    old_events.update(place.get("unsettled") or {})
    replayed, events = _step_checks(checks, store, place)
    for event in events:
        old = old_events.get(event["event_key"], {})
        event.update({k: old[k] for k in PHOTO_KEYS if old.get(k)})
        event.update({k: old[k] for k in BOX_KEYS if k in old})
        if event["at"] >= frames_from:
            event.update(_event_photos(s3_client, ddb_resource, store_id, event, replayed))
    new_keys = {event["event_key"] for event in events}
    gone = {key: event for key, event in old_events.items() if key not in new_keys}
    place["unsettled"] = _unsettled(gone, place["skus"]) if day < last[:8] else {}
    gone = {key: event for key, event in gone.items() if key not in place["unsettled"]}

    with table.batch_writer() as writer:
        for check in replayed.values():
            writer.put_item(Item=_check_item(store_id, check))
    with events_table.batch_writer() as writer:
        for event in events:
            writer.put_item(Item=_event_item(store_id, event))
        for key in gone:
            writer.delete_item(Key={"store_id": store_id, "event_key": key})

    hours = {bucket[:11] for bucket in checks} | {event["at"][:11] for event in events}
    hours |= {event["at"][:11] for event in gone.values() if event["at"][:8] < day}  # an earlier day counted it
    cond = _shelf_range(store_id, f"hour#{day}-00", f"hour#{day}-23")
    rollups = query_all(table, KeyConditionExpression=cond, ConsistentRead=True, **_ONLY_KEY)
    with table.batch_writer() as writer:  # an hour without a check any more must be gone before the day adds up
        for item in rollups:
            if item["key"].split("#", 1)[1] not in hours:
                writer.delete_item(Key={"store_id": store_id, "key": item["key"]})
        if not hours:
            writer.delete_item(Key={"store_id": store_id, "key": f"day#{day}"})
    _write_rollups(ddb_resource, store_id, hours)
    place["checks"] += len(checks)


_ONLY_KEY = {"ProjectionExpression": "store_id, #k", "ExpressionAttributeNames": {"#k": "key"}}


def recompute_step(
    s3_client,
    ddb_resource,
    store: dict[str, Any],
    now_utc: datetime,
    aliases: dict[str, tuple[str, str]] | None = None,
    days: int = shelf.RECOMPUTE_DAYS,
    seconds: float = STEP_SECONDS,
    clock: Callable[[], float] = time.monotonic,
) -> dict[str, Any]:
    """Go on with the recompute the store asks for (shelf_recompute_requested_at), for about `seconds`: at least one
    day, so it always gets on. A plan saved meanwhile (another flag) starts over. After the last day the store's state
    becomes the replayed one, and the request is taken off the store."""
    started = clock()
    store_id, flag = store["store_id"], store["shelf_recompute_requested_at"]
    table = ddb_resource.Table(SHELF_TABLE)
    progress = {"store_id": store_id, "key": PROGRESS_KEY}
    cameras = _store_cameras(ddb_resource, store_id)
    if cameras and aliases is None:
        aliases = master_aliases(ddb_resource)
    place = from_dynamodb(table.get_item(Key=progress, ConsistentRead=True).get("Item"))
    if not place or place.get("flag") != flag:
        place = _begin(table, ddb_resource, store, flag, days, cameras, aliases, now_utc)

    last = _last_closed_bucket(now_utc)
    while True:
        day = place["next_day"]
        _replay_day(s3_client, ddb_resource, store, place, last, cameras, aliases, now_utc)
        if day >= last[:8]:
            break
        place["next_day"] = _next_day(day)
        table.put_item(Item=to_dynamodb_safe({**place, **progress}))
        if clock() - started >= seconds:
            return {"done": False, "checks": place["checks"], "next_day": place["next_day"]}

    state = {k: place.get(k) for k in ("last_measured_bucket", "skus", "since", "arrangements")}
    table.put_item(Item=to_dynamodb_safe({"store_id": store_id, "key": "state", "last_bucket": last, **state}))
    table.delete_item(Key=progress)
    try:
        ddb_resource.Table(STORE_LIST_TABLE).update_item(
            Key={"store_id": store_id},
            UpdateExpression="REMOVE shelf_recompute_requested_at",
            ConditionExpression="shelf_recompute_requested_at = :flag",
            ExpressionAttributeValues={":flag": flag},
        )
    except ClientError as exc:  # saved again meanwhile: the next tick recomputes once more
        if exc.response.get("Error", {}).get("Code") != "ConditionalCheckFailedException":
            raise
    return {"done": True, "checks": place["checks"]}


def shelf_recompute(s3_client, ddb_resource, store_id: str, days: int, now_utc: datetime) -> dict[str, Any]:
    """A recompute asked for by hand: the first step now; the ticks do the rest when one step is not enough."""
    stores = ddb_resource.Table(STORE_LIST_TABLE)
    store = from_dynamodb(stores.get_item(Key={"store_id": store_id}).get("Item"))
    if not store:
        return {"action": "shelf_recompute", "store_id": store_id, "error": "no such store"}
    if not store.get("shelf_recompute_requested_at"):
        store["shelf_recompute_requested_at"] = now_utc.astimezone(ICT).isoformat(timespec="seconds")
        stores.update_item(
            Key={"store_id": store_id},
            UpdateExpression="SET shelf_recompute_requested_at = :at",
            ExpressionAttributeValues={":at": store["shelf_recompute_requested_at"]},
        )
    step = recompute_step(s3_client, ddb_resource, store, now_utc, days=days)
    return {"action": "shelf_recompute", "store_id": store_id, **step}
