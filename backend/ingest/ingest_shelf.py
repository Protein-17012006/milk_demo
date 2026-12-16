"""A store's shelf every five minutes (spec docs/superpowers/specs/2026-11-24-dashboard-shelf-metrics-design.md):
checks, events with their photos, hourly and daily rollups. Past days: ingest_recompute."""

from __future__ import annotations

import hashlib
import heapq
import json
from collections import defaultdict
from collections.abc import Mapping
from datetime import datetime, timedelta
from typing import Any

import shelf
from boto3.dynamodb.conditions import Key
from botocore.exceptions import BotoCoreError, ClientError
from common import from_dynamodb, query_all, to_dynamodb_safe
from ingest_core import (
    ANALYTICS_BUCKET,
    CAPTURE_TTL_DAYS,
    CAPTURES_TABLE,
    ICT,
    SHELF_EVENTS_TABLE,
    SHELF_TABLE,
    _store_cameras,
)


def _shelf_range(store_id: str, first: str, last: str):
    return Key("store_id").eq(store_id) & Key("key").between(first, last)


def _last_closed_bucket(now_utc: datetime) -> str:
    """The latest bucket that closed at least SETTLE_MINUTES ago, so captures arriving late are in it."""
    return shelf.bucket_of((now_utc - timedelta(minutes=shelf.BUCKET_MINUTES + shelf.SETTLE_MINUTES)).isoformat())


def _captures_by_bucket(ddb_resource, cameras: list[tuple[str, str]], first: str, last: str) -> dict[str, list]:
    """Captures of the store's cameras from bucket `first` through bucket `last`, by bucket (ids CAP-<code>-...)."""
    table = ddb_resource.Table(CAPTURES_TABLE)
    end = (shelf.bucket_time(last) + timedelta(minutes=shelf.BUCKET_MINUTES - 1)).strftime("%Y%m%d-%H%M")
    by_bucket: dict[str, list] = defaultdict(list)
    for camera_id, code in cameras:
        cond = Key("camera_id").eq(camera_id) & Key("capture_id").between(
            f"CAP-{code}-{first}00", f"CAP-{code}-{end}59~"
        )
        for item in query_all(table, KeyConditionExpression=cond):
            by_bucket[shelf.bucket_of(item["capture_timestamp"])].append(item)
    return by_bucket


def _first_capture_bucket(ddb_resource, cameras: list[tuple[str, str]], since: str) -> str | None:
    table = ddb_resource.Table(CAPTURES_TABLE)
    firsts = []
    for camera_id, code in cameras:
        cond = Key("camera_id").eq(camera_id) & Key("capture_id").between(f"CAP-{code}-{since}00", f"CAP-{code}-~")
        items = from_dynamodb(table.query(KeyConditionExpression=cond, Limit=1).get("Items", []))
        if items:
            firsts.append(shelf.bucket_of(items[0]["capture_timestamp"]))
    return min(firsts) if firsts else None


def _expected_skus(ddb_resource, store: dict[str, Any], now_utc: datetime) -> list[str]:
    """The saved list, else the suggestion: SKUs seen confidently in the last SUGGEST_DAYS days (day rollups)."""
    if store.get("expected_skus"):
        return sorted(store["expected_skus"])
    today = now_utc.astimezone(ICT)
    first = (today - timedelta(days=shelf.SUGGEST_DAYS - 1)).strftime("%Y%m%d")
    days = query_all(
        ddb_resource.Table(SHELF_TABLE),
        KeyConditionExpression=_shelf_range(store["store_id"], f"day#{first}", f"day#{today.strftime('%Y%m%d')}"),
    )
    return sorted({sku for day in days for sku in day.get("confident_skus") or []})


def _plan_joined(store: dict[str, Any]) -> dict[str, str]:
    """SKU -> the bucket where it joined the saved plan. A plan saved before join times were kept gives each of its
    SKUs the time of its last save; a suggested plan has no join times."""
    joined = store.get("expected_since") or {}
    last_save = store.get("shelf_plan_updated_at")
    out = {}
    for sku in store.get("expected_skus") or []:
        at = joined.get(sku) or last_save
        if at:
            out[sku] = shelf.bucket_of(at)
    return out


def _apply_check(
    check: dict,
    store: dict,
    plan: list[str],
    skus_state: dict,
    last_measured: str | None,
    since: dict[str, str],
    arrangements: dict[str, dict],
) -> tuple[list[dict[str, Any]], str | None]:
    """Mark the check open or not and record the SKUs it was counted against: the plan's SKUs that have started
    (shelf.expected_at; since is updated). An open, measured check follows where each camera's cans stand
    (arrangements, changed in place): a move marks the products not seen at the new place as not in view
    (check["arrangement_changed"]), and check["not_in_view"] lists the expected products that are not in view.
    Each expected product that is in view steps its state, with the gap since the last measured check if there is
    one; any other check leaves the state and the arrangements alone. Returns the events and the last measured
    bucket. Checks stored before measurable existed were measured."""
    check["open"] = shelf.is_open(check["bucket"], store.get("open_time"), store.get("close_time"))
    expected = check["expected"] = shelf.expected_at(check, plan, since, _plan_joined(store))
    if not (check["open"] and check.get("measurable", True)):
        return [], last_measured
    moved = shelf.step_arrangements(arrangements, check)
    if moved:
        shelf.move_skus(skus_state, moved, check)
        check["arrangement_changed"] = True
    shelf.see_skus(skus_state, check, expected)
    check["not_in_view"] = [sku for sku in expected if not shelf.in_view(skus_state.get(sku))]
    if not expected:
        return [], last_measured
    gap = shelf.gap_between(last_measured, check["bucket"])
    events = []
    for sku in expected:
        if sku in check["not_in_view"]:
            continue
        state, event = shelf.step_state(skus_state.get(sku), int(check["counts"].get(sku, 0)), check["bucket"], gap)
        skus_state[sku] = state
        if event is not None:
            events.append({**event, "sku_id": sku, "event_key": f"{event['at']}#{sku}#{event['type']}"})
    return events, check["bucket"]


def _expires(start: datetime, days: int) -> int:
    return int((start + timedelta(days=days)).timestamp())


def _check_item(store_id: str, check: dict) -> dict:
    expires = _expires(shelf.bucket_time(check["bucket"]), shelf.CHECK_TTL_DAYS)
    return to_dynamodb_safe({**check, "store_id": store_id, "key": f"check#{check['bucket']}", "expires_at": expires})


def _event_item(store_id: str, event: dict) -> dict:
    return to_dynamodb_safe(
        {**event, "store_id": store_id, "expires_at": _expires(shelf.bucket_time(event["at"]), shelf.ROLLUP_TTL_DAYS)}
    )


def _head_exists(s3_client, bucket: str, key: str) -> bool:
    try:
        s3_client.head_object(Bucket=bucket, Key=key)
    except ClientError as exc:
        if exc.response.get("Error", {}).get("Code") in ("404", "NoSuchKey", "NotFound"):
            return False
        raise
    return True


def _copy_photo(s3_client, source: dict, dest_key: str) -> str | None:
    """Copy one check's frame next to the event; the key when the photo is there, None when it cannot be kept
    (the frame expired, no frame was saved, or S3 refused): the event is still written without that photo."""
    try:
        if _head_exists(s3_client, ANALYTICS_BUCKET, dest_key):
            return dest_key
        if not (source.get("image_key") and source.get("source_bucket")):
            return None
        s3_client.copy_object(
            Bucket=ANALYTICS_BUCKET,
            Key=dest_key,
            CopySource={"Bucket": source["source_bucket"], "Key": source["image_key"]},
        )
        return dest_key
    except (ClientError, BotoCoreError) as exc:  # a timeout or a dropped connection too: no photo, the tick goes on
        print(json.dumps({"event_photo_failed": dest_key, "error": repr(exc)}))
        return None


BEFORE_LOOKBACK = 24  # checks looked through for a "before" photo: two hours of 5-minute checks


PHOTO_KEYS = ("photo_before_key", "photo_after_key")


# the event's product in each photo: its boxes in the frame the photo was copied from ([] when it is not in view)
BOX_KEYS = ("boxes_before", "boxes_after")


Checks = Mapping[str, dict[str, Any]]  # the checks of the day a recompute replays, by bucket


def _gives_before_photo(check: dict[str, Any]) -> bool:
    """An open, measured check with a frame (old items without the open or measurable field were both)."""
    return bool(check.get("measurable", True) and check.get("open", True) and check.get("image_key"))


def _before_check(table, store_id: str, event: dict[str, Any], checks: Checks | None = None) -> dict[str, Any] | None:
    """The check the event's "before" photo comes from. After a gap that is the last measured check before it
    (gap_from, where level_before was read), when it kept a frame; otherwise the newest open, measured check with a
    frame among the BEFORE_LOOKBACK checks before that point. checks: the day a recompute is replaying, looked at
    before the stored items; None reads the stored items only (the tick)."""
    bound = event["at"]
    if event.get("after_gap") and event.get("gap_from"):
        bound = event["gap_from"]
        exact = (checks or {}).get(bound)
        if exact is None:
            exact = from_dynamodb(table.get_item(Key={"store_id": store_id, "key": f"check#{bound}"}).get("Item"))
        if exact and exact.get("image_key"):
            return exact
    earlier = [checks[b] for b in heapq.nlargest(BEFORE_LOOKBACK, (b for b in checks if b < bound))] if checks else []
    if len(earlier) < BEFORE_LOOKBACK:  # the days before the one being replayed are stored
        before = min(bound, min(checks)) if checks else bound
        resp = table.query(
            KeyConditionExpression=Key("store_id").eq(store_id) & Key("key").lt(f"check#{before}"),
            ScanIndexForward=False,
            Limit=BEFORE_LOOKBACK - len(earlier),
        )
        earlier += [c for c in from_dynamodb(resp.get("Items", [])) if str(c["key"]).startswith("check#")]
    return next((c for c in earlier if _gives_before_photo(c)), None)


def _event_photos(
    s3_client, ddb_resource, store_id: str, event: dict[str, Any], checks: Checks | None = None
) -> dict[str, str]:
    """Copy the photos a shelf event does not have yet (hub frames expire after 7 days): the check of the event
    (after) and the last measured check with a frame before it (before). Returns photo_before_key and
    photo_after_key of the photos copied now, or found already copied, each left out when there is no photo; and
    with each photo boxes_before / boxes_after, the event's product in that frame (from the check's frame_boxes).

    checks: the day a recompute is replaying, by bucket. It writes the day's check items in a batch, so until the
    batch is sent the table holds the old items (or none) and the photos must come from the checks in memory; the
    days before are stored. None reads the stored items, which the tick has just written."""
    wanted = [name for name in ("before", "after") if not event.get(f"photo_{name}_key")]
    if not ANALYTICS_BUCKET or not wanted:
        return {}
    table = ddb_resource.Table(SHELF_TABLE)
    digest = hashlib.sha1(event["event_key"].encode("utf-8")).hexdigest()[:16]
    prefix = f"shelf-events/frames/{store_id}/{digest}"
    sources: dict[str, dict[str, Any] | None] = {}
    try:
        if "after" in wanted:
            sources["after"] = (checks or {}).get(event["at"])
            if sources["after"] is None:
                item = table.get_item(Key={"store_id": store_id, "key": f"check#{event['at']}"}).get("Item")
                sources["after"] = from_dynamodb(item)
        if "before" in wanted:
            sources["before"] = _before_check(table, store_id, event, checks)
    except (ClientError, BotoCoreError) as exc:
        print(json.dumps({"event_photo_failed": event["event_key"], "error": repr(exc)}))
        return {}
    out: dict[str, str] = {}
    for name in wanted:
        source = sources[name] or {}
        key = _copy_photo(s3_client, source, f"{prefix}-{name}.jpg")
        if key:
            out[f"photo_{name}_key"] = key
            out[f"boxes_{name}"] = (source.get("frame_boxes") or {}).get(event["sku_id"]) or []
    return out


def _write_rollups(ddb_resource, store_id: str, hours: set[str]) -> None:
    """Rebuild hour# from the hour's checks and events, then day# from the day's hours. SET, so reruns agree. They were
    written a moment ago, so the reads are consistent ones: a past day added up from older items would stay wrong."""
    table = ddb_resource.Table(SHELF_TABLE)
    events_table = ddb_resource.Table(SHELF_EVENTS_TABLE)
    for hour in sorted(hours):
        cond = _shelf_range(store_id, f"check#{hour}00", f"check#{hour}59")
        checks = query_all(table, KeyConditionExpression=cond, ConsistentRead=True)
        cond = Key("store_id").eq(store_id) & Key("event_key").between(f"{hour}00", f"{hour}59~")
        events = query_all(events_table, KeyConditionExpression=cond, ConsistentRead=True)
        start = datetime.strptime(hour, "%Y%m%d-%H").replace(tzinfo=ICT)
        item = {**shelf.rollup(checks, events), "store_id": store_id, "key": f"hour#{hour}"}
        table.put_item(Item=to_dynamodb_safe({**item, "expires_at": _expires(start, shelf.ROLLUP_TTL_DAYS)}))
    for day in sorted({hour[:8] for hour in hours}):
        cond = _shelf_range(store_id, f"hour#{day}-00", f"hour#{day}-23")
        hour_items = query_all(table, KeyConditionExpression=cond, ConsistentRead=True)
        start = datetime.strptime(day, "%Y%m%d").replace(tzinfo=ICT)
        item = {**shelf.merge(hour_items), "store_id": store_id, "key": f"day#{day}"}
        table.put_item(Item=to_dynamodb_safe({**item, "expires_at": _expires(start, shelf.ROLLUP_TTL_DAYS)}))


def shelf_store_tick(
    s3_client,
    ddb_resource,
    store: dict[str, Any],
    now_utc: datetime,
    aliases: dict[str, tuple[str, str]] | None = None,
) -> int:
    """Work the store's closed buckets after the last one done (at most MAX_BUCKETS_PER_TICK); returns checks made.
    aliases: the SKU Master's model labels, so boxes are named as ingest named the rows."""
    store_id = store["store_id"]
    cameras = _store_cameras(ddb_resource, store_id)
    if not cameras:
        return 0
    table = ddb_resource.Table(SHELF_TABLE)
    state_item = from_dynamodb(table.get_item(Key={"store_id": store_id, "key": "state"}).get("Item"))
    if state_item:
        first = shelf.add_buckets(state_item["last_bucket"], 1)
    else:
        since = shelf.bucket_of((now_utc - timedelta(days=CAPTURE_TTL_DAYS)).isoformat())
        first = _first_capture_bucket(ddb_resource, cameras, since)
        if first is None:
            return 0
    last = min(_last_closed_bucket(now_utc), shelf.add_buckets(first, shelf.MAX_BUCKETS_PER_TICK - 1))
    if first > last:
        return 0

    by_bucket = _captures_by_bucket(ddb_resource, cameras, first, last)
    expected = _expected_skus(ddb_resource, store, now_utc)
    skus_state = dict((state_item or {}).get("skus") or {})
    since = dict((state_item or {}).get("since") or {})
    arrangements = dict((state_item or {}).get("arrangements") or {})
    last_measured = (state_item or {}).get("last_measured_bucket")
    events_table = ddb_resource.Table(SHELF_EVENTS_TABLE)
    hours: set[str] = set()
    made = 0
    bucket = first
    while bucket <= last:
        if by_bucket.get(bucket):
            check = shelf.build_check(bucket, by_bucket[bucket], aliases)
            events, last_measured = _apply_check(check, store, expected, skus_state, last_measured, since, arrangements)
            table.put_item(Item=_check_item(store_id, check))
            for event in events:
                event.update(_event_photos(s3_client, ddb_resource, store_id, event))
                events_table.put_item(Item=_event_item(store_id, event))
                hours.add(event["at"][:11])
            hours.add(bucket[:11])
            made += 1
        bucket = shelf.add_buckets(bucket, 1)

    state = to_dynamodb_safe(
        {
            "store_id": store_id,
            "key": "state",
            "last_bucket": last,
            "last_measured_bucket": last_measured,
            "skus": skus_state,
            "since": since,
            "arrangements": arrangements,
        }
    )
    try:  # only one run moves a store's state on; an overlapping run stops here
        if state_item:
            table.put_item(
                Item=state,
                ConditionExpression="last_bucket = :old",
                ExpressionAttributeValues={":old": state_item["last_bucket"]},
            )
        else:
            table.put_item(
                Item=state, ConditionExpression="attribute_not_exists(#k)", ExpressionAttributeNames={"#k": "key"}
            )
    except ClientError as exc:
        if exc.response.get("Error", {}).get("Code") == "ConditionalCheckFailedException":
            return 0
        raise
    _write_rollups(ddb_resource, store_id, hours)
    return made
