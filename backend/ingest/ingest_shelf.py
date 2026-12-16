"""The shelf every five minutes (spec docs/superpowers/specs/2026-11-24-dashboard-shelf-metrics-design.md): checks,
events with their photos, hourly and daily rollups, and the recompute of past days."""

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
from common import from_dynamodb, query_all, scan_all, to_dynamodb_safe
from ingest_captures import master_aliases
from ingest_core import (
    ANALYTICS_BUCKET,
    CAPTURE_TTL_DAYS,
    CAPTURES_TABLE,
    ICT,
    SHELF_EVENTS_TABLE,
    SHELF_TABLE,
    STORE_LIST_TABLE,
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


Checks = Mapping[str, dict[str, Any]]  # a recompute's checks by bucket, as it replays them


def _gives_before_photo(check: dict[str, Any]) -> bool:
    """An open, measured check with a frame (old items without the open or measurable field were both)."""
    return bool(check.get("measurable", True) and check.get("open", True) and check.get("image_key"))


def _before_check(table, store_id: str, event: dict[str, Any], checks: Checks | None = None) -> dict[str, Any] | None:
    """The check the event's "before" photo comes from. After a gap that is the last measured check before it
    (gap_from, where level_before was read), when it kept a frame; otherwise the newest open, measured check with a
    frame among the BEFORE_LOOKBACK checks before that point. checks: the recompute's checks, read instead of the
    stored items; None reads the stored items (the tick)."""
    bound = event["at"]
    if event.get("after_gap") and event.get("gap_from"):
        bound = event["gap_from"]
        if checks is not None:
            exact = checks.get(bound)
        else:
            exact = from_dynamodb(table.get_item(Key={"store_id": store_id, "key": f"check#{bound}"}).get("Item"))
        if exact and exact.get("image_key"):
            return exact
    if checks is not None:
        earlier = [checks[b] for b in heapq.nlargest(BEFORE_LOOKBACK, (b for b in checks if b < bound))]
    else:
        resp = table.query(
            KeyConditionExpression=Key("store_id").eq(store_id) & Key("key").lt(f"check#{bound}"),
            ScanIndexForward=False,
            Limit=BEFORE_LOOKBACK,
        )
        earlier = [c for c in from_dynamodb(resp.get("Items", [])) if str(c["key"]).startswith("check#")]
    return next((c for c in earlier if _gives_before_photo(c)), None)


def _event_photos(
    s3_client, ddb_resource, store_id: str, event: dict[str, Any], checks: Checks | None = None
) -> dict[str, str]:
    """Copy the photos a shelf event does not have yet (hub frames expire after 7 days): the check of the event
    (after) and the last measured check with a frame before it (before). Returns photo_before_key and
    photo_after_key of the photos copied now, or found already copied, each left out when there is no photo; and
    with each photo boxes_before / boxes_after, the event's product in that frame (from the check's frame_boxes).

    checks: the recompute's checks by bucket. It writes its check items in a batch, so until the batch is sent the
    table holds the old items (or none) and the photos must come from the checks it is replaying. None reads the
    stored items, which the tick has just written."""
    wanted = [name for name in ("before", "after") if not event.get(f"photo_{name}_key")]
    if not ANALYTICS_BUCKET or not wanted:
        return {}
    table = ddb_resource.Table(SHELF_TABLE)
    digest = hashlib.sha1(event["event_key"].encode("utf-8")).hexdigest()[:16]
    prefix = f"shelf-events/frames/{store_id}/{digest}"
    sources: dict[str, dict[str, Any] | None] = {}
    try:
        if "after" in wanted:
            if checks is not None:
                sources["after"] = checks.get(event["at"])
            else:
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
    """Rebuild hour# from the hour's checks and events, then day# from the day's hours. SET, so reruns agree."""
    table = ddb_resource.Table(SHELF_TABLE)
    events_table = ddb_resource.Table(SHELF_EVENTS_TABLE)
    for hour in sorted(hours):
        checks = query_all(table, KeyConditionExpression=_shelf_range(store_id, f"check#{hour}00", f"check#{hour}59"))
        cond = Key("store_id").eq(store_id) & Key("event_key").between(f"{hour}00", f"{hour}59~")
        events = query_all(events_table, KeyConditionExpression=cond)
        start = datetime.strptime(hour, "%Y%m%d-%H").replace(tzinfo=ICT)
        item = {**shelf.rollup(checks, events), "store_id": store_id, "key": f"hour#{hour}"}
        table.put_item(Item=to_dynamodb_safe({**item, "expires_at": _expires(start, shelf.ROLLUP_TTL_DAYS)}))
    for day in sorted({hour[:8] for hour in hours}):
        hour_items = query_all(table, KeyConditionExpression=_shelf_range(store_id, f"hour#{day}-00", f"hour#{day}-23"))
        start = datetime.strptime(day, "%Y%m%d").replace(tzinfo=ICT)
        item = {**shelf.merge(hour_items), "store_id": store_id, "key": f"day#{day}"}
        table.put_item(Item=to_dynamodb_safe({**item, "expires_at": _expires(start, shelf.ROLLUP_TTL_DAYS)}))


def _shelf_store_tick(
    s3_client,
    ddb_resource,
    store: dict[str, Any],
    now_utc: datetime,
    aliases: dict[str, tuple[str, str]] | None = None,
) -> int:
    """Work the store's closed buckets after the last one done (at most MAX_BUCKETS_PER_TICK); returns checks made.
    aliases: the SKU Master's model labels, so boxes are named as ingest named the rows."""
    store_id = store["store_id"]
    flag = store.get("shelf_recompute_requested_at")
    if flag:
        done = shelf_recompute(s3_client, ddb_resource, store_id, shelf.RECOMPUTE_DAYS, now_utc, aliases)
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
        return done["checks"]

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


def shelf_tick(s3_client, ddb_resource, now_utc: datetime) -> dict[str, Any]:
    """Every 5 minutes: each store's new checks, shelf state, events and rollups."""
    stores = scan_all(ddb_resource.Table(STORE_LIST_TABLE))
    aliases = master_aliases(ddb_resource)
    return {
        "action": "shelf_tick",
        "stores": {s["store_id"]: _shelf_store_tick(s3_client, ddb_resource, s, now_utc, aliases) for s in stores},
    }


def shelf_recompute(
    s3_client,
    ddb_resource,
    store_id: str,
    days: int,
    now_utc: datetime,
    aliases: dict[str, tuple[str, str]] | None = None,
) -> dict[str, Any]:
    """Rebuild a store's last `days` days with its current shelf plan: checks from captures still kept, older
    checks as stored, then state, events and rollups replayed from scratch. Two things carry over from the old
    state: when SKUs that started before these days started (since), and the plan's products that are not in view
    since before these days, as stored (the move that put them out of view is in none of the checks replayed).

    An event that comes back with the same key keeps the photo keys it had, with no S3 call. A missing photo is
    copied from the checks being replayed, and only for events newer than the hub keeps frames (CAPTURE_TTL_DAYS):
    older frames are gone, and the 60 s Lambda must not spend its time on them."""
    store = from_dynamodb(ddb_resource.Table(STORE_LIST_TABLE).get_item(Key={"store_id": store_id}).get("Item"))
    store = store or {"store_id": store_id}
    table = ddb_resource.Table(SHELF_TABLE)
    events_table = ddb_resource.Table(SHELF_EVENTS_TABLE)
    now_ict = now_utc.astimezone(ICT)
    first = (now_ict - timedelta(days=days)).strftime("%Y%m%d") + "-0000"
    last = _last_closed_bucket(now_utc)

    checks = {
        c["bucket"]: c
        for c in query_all(table, KeyConditionExpression=_shelf_range(store_id, f"check#{first}", f"check#{last}"))
    }
    cameras = _store_cameras(ddb_resource, store_id)
    if cameras:
        if aliases is None:
            aliases = master_aliases(ddb_resource)
        kept_from = max(first, shelf.bucket_of((now_utc - timedelta(days=CAPTURE_TTL_DAYS)).isoformat()))
        for bucket, caps in _captures_by_bucket(ddb_resource, cameras, kept_from, last).items():
            if first <= bucket <= last:
                checks[bucket] = shelf.build_check(bucket, caps, aliases)

    stale = query_all(table, KeyConditionExpression=_shelf_range(store_id, f"day#{first[:8]}", f"day#{last[:8]}"))
    stale += query_all(table, KeyConditionExpression=_shelf_range(store_id, f"hour#{first[:11]}", f"hour#{last[:11]}"))
    old_events = query_all(
        events_table, KeyConditionExpression=Key("store_id").eq(store_id) & Key("event_key").between(first, f"{last}~")
    )
    kept_photos = {
        e["event_key"]: {**{k: e[k] for k in PHOTO_KEYS if e.get(k)}, **{k: e[k] for k in BOX_KEYS if k in e}}
        for e in old_events
    }
    # SKUs that started before these days stay started; the others start again from the checks replayed
    old_state = from_dynamodb(table.get_item(Key={"store_id": store_id, "key": "state"}).get("Item")) or {}
    since = {sku: bucket for sku, bucket in (old_state.get("since") or {}).items() if bucket < first}
    frames_from = shelf.bucket_of((now_utc - timedelta(days=CAPTURE_TTL_DAYS)).isoformat())
    with table.batch_writer() as writer:
        for item in [*stale, {"key": "state"}]:
            writer.delete_item(Key={"store_id": store_id, "key": item["key"]})
    with events_table.batch_writer() as writer:
        for item in old_events:
            writer.delete_item(Key={"store_id": store_id, "event_key": item["event_key"]})

    if store.get("expected_skus"):
        expected = sorted(store["expected_skus"])
    else:
        suggest_from = shelf.bucket_of((now_utc - timedelta(days=shelf.SUGGEST_DAYS)).isoformat())
        expected = sorted({s for b, c in checks.items() if b >= suggest_from for s in c.get("confident_skus") or []})

    # A product not in view since before these days stays so, as stored: no check replayed holds its move, and the
    # arrangements start empty, so started in view its empty place would read out of stock (spec 3). It comes back
    # in view the usual way, seen surely in a measured check.
    skus_state: dict[str, Any] = {
        sku: state
        for sku, state in (old_state.get("skus") or {}).items()
        if sku in expected and not shelf.in_view(state) and state.get("not_in_view_since", first) < first
    }
    arrangements: dict[str, dict] = {}
    last_measured: str | None = None
    hours: set[str] = set()
    replayed: dict[str, dict[str, Any]] = {}  # the checks as this run writes them, for the event photos
    # what a check knew of the display; checks stored before the display check have none of these
    display_fields = (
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
    with table.batch_writer() as writer, events_table.batch_writer() as event_writer:
        for bucket in sorted(checks):
            stored = checks[bucket]
            check = {k: stored[k] for k in ("bucket", "counts", "captures", "cameras", "confident_skus")}
            check.update({k: stored[k] for k in display_fields if k in stored})
            events, last_measured = _apply_check(check, store, expected, skus_state, last_measured, since, arrangements)
            replayed[bucket] = check
            for event in events:
                event.update(kept_photos.get(event["event_key"], {}))
                if event["at"] >= frames_from:
                    event.update(_event_photos(s3_client, ddb_resource, store_id, event, replayed))
                event_writer.put_item(Item=_event_item(store_id, event))
                hours.add(event["at"][:11])
            writer.put_item(Item=_check_item(store_id, check))
            hours.add(bucket[:11])
    state = {"store_id": store_id, "key": "state", "last_bucket": last, "last_measured_bucket": last_measured}
    table.put_item(Item=to_dynamodb_safe({**state, "skus": skus_state, "since": since, "arrangements": arrangements}))
    _write_rollups(ddb_resource, store_id, hours)
    return {"action": "shelf_recompute", "store_id": store_id, "checks": len(checks), "hours": len(hours)}
