"""The two routes of the Model page: GET /model/page and GET /model/photos.

Only reading the tables and putting the photo links in; every number is model_page's and the modules it uses. Tables are
read by key. A frame's picture is linked only when model_photos lets it open."""

from __future__ import annotations

from datetime import date, timedelta
from typing import Any

import model_page
import model_photos
import model_versions
import shelf
from api_audits import _sku_choices
from api_core import (
    ADMIN_GROUPS,
    ANALYTICS_BUCKET,
    AUDITS_TABLE,
    MODEL_HEALTH_TABLE,
    MODEL_VERSIONS_TABLE,
    SHELF_TABLE,
    _json_response,
    _now,
    _presign_frame,
)
from api_reads import _display_of, _whole_audit
from boto3.dynamodb.conditions import Key
from common import from_dynamodb, query_all, scan_all

MOST_PHOTO_DAYS = 31  # a wider range is refused, unless it lies within the days of the score
STATUS_FIELDS = "audit_id, capture_timestamp, #s, answer_key"  # what model_photos.closed_days reads


def _compact(day: str) -> str:
    return day.replace("-", "")


def _cameras(ddb) -> tuple[list[str], dict[str, dict[str, dict]]]:
    """(the cameras that have a model-versions row, their rows by version_id)."""
    rows: dict[str, dict[str, dict]] = {}
    if MODEL_VERSIONS_TABLE:
        for row in scan_all(ddb.Table(MODEL_VERSIONS_TABLE)):
            rows.setdefault(row["camera_id"], {})[row["version_id"]] = from_dynamodb(row)
    return sorted(rows), rows


def _health(ddb, camera_id: str, first: str, last: str) -> list[dict]:
    if not MODEL_HEALTH_TABLE:
        return []
    cond = Key("camera_id").eq(camera_id) & Key("hour").between(f"{_compact(first)}-00", f"{_compact(last)}-23")
    return [from_dynamodb(r) for r in query_all(ddb.Table(MODEL_HEALTH_TABLE), KeyConditionExpression=cond)]


def _last_health_hour(ddb, camera_id: str) -> str | None:
    if not MODEL_HEALTH_TABLE:
        return None
    found = ddb.Table(MODEL_HEALTH_TABLE).query(
        KeyConditionExpression=Key("camera_id").eq(camera_id), ScanIndexForward=False, Limit=1
    )
    return next((row["hour"] for row in found.get("Items", [])), None)


def _shelf_rows(ddb, store_id: str | None, prefix: str, first: str, last: str) -> dict[str, dict]:
    """The shelf rows prefix<first>..prefix<last>, keyed without the prefix."""
    if not (SHELF_TABLE and store_id):
        return {}
    cond = Key("store_id").eq(store_id) & Key("key").between(prefix + first, prefix + last)
    rows = query_all(ddb.Table(SHELF_TABLE), KeyConditionExpression=cond)
    return {row["key"][len(prefix) :]: from_dynamodb(row) for row in rows}


def _audit_rows(ddb, store_id: str, prefix: str, first: str, last: str, **wanted) -> list[dict]:
    """The audit rows of one kind (AUD-<camera>- and the like) whose id's day is from `first` to `last`."""
    span = Key("audit_id").between(prefix + _compact(first), f"{prefix}{_compact(last)}~")
    cond = Key("store_id").eq(store_id) & span
    return [from_dynamodb(r) for r in query_all(ddb.Table(AUDITS_TABLE), KeyConditionExpression=cond, **wanted)]


def _frames(ddb, store_id: str | None, camera_id: str, spans: list[tuple[str, str]]) -> list[dict]:
    if not (AUDITS_TABLE and store_id):
        return []
    return [
        _whole_audit(r) for first, last in spans for r in _audit_rows(ddb, store_id, f"AUD-{camera_id}-", first, last)
    ]


def _status_rows(ddb, store_id: str, camera_id: str, first: str, last: str) -> list[dict]:
    """The training, comparison and review frames of the days, only as far as "is one still to be labelled"."""
    wanted = {"ProjectionExpression": STATUS_FIELDS, "ExpressionAttributeNames": {"#s": "status"}}
    rows = _audit_rows(ddb, store_id, f"CMP-{camera_id}-", first, last, **wanted)
    # the frame of a corrected reading has the day it was served in its id, never one before the day of its picture
    rows += _audit_rows(ddb, store_id, f"TRN-{camera_id}-", first, "9999-12-31", **wanted)
    # a review frame's id has no day in it
    cond = Key("store_id").eq(store_id) & Key("audit_id").begins_with(f"REV-{camera_id}-")
    review = query_all(ddb.Table(AUDITS_TABLE), KeyConditionExpression=cond, **wanted)
    return rows + [r for r in review if first <= str(r.get("capture_timestamp", ""))[:10] <= last]


def _may_open(ddb, tables: model_page.Tables, user: dict, first: str, last: str):
    """The test a frame of these days passes before its picture is linked."""
    store_id = (tables.store or {}).get("store_id")
    others = _status_rows(ddb, store_id, tables.camera_id, first, last) if AUDITS_TABLE and store_id else []
    is_admin = bool(ADMIN_GROUPS & set(user["groups"]))
    closed = model_photos.closed_days(tables.frames + others, tables.now, is_admin)
    running = {v for v, row in tables.versions.items() if row.get("status") == "parallel"}
    return lambda frame: model_photos.may_open(frame, closed, running, is_admin)


Ranges = list[tuple[str, str]]  # ranges of days, oldest first


def _labelled(ddb, camera_id: str, cameras: list[str], versions: dict) -> tuple[model_page.Tables, Ranges]:
    """(what both routes read of a camera, the days read): its store and lines, the labelled frames, and the hourly
    health, which says since when the live version runs and so how far back the version before it is needed."""
    store, display = _display_of(ddb, camera_id)
    store_id = (store or {}).get("store_id")
    now = _now()
    newest = model_page.last_day(now, display, None if display else _last_health_hour(ddb, camera_id))
    first, today = model_page.first_day(newest), now.astimezone(shelf.ICT).date().isoformat()
    health = _health(ddb, camera_id, first, today)
    spans = [(first, today)]
    earlier = model_page.earlier_range(first, newest, model_page.read_since_of(versions, health))
    if earlier:
        health = _health(ddb, camera_id, *earlier) + health
        spans.insert(0, earlier)
    tray = {}
    if SHELF_TABLE and store_id:
        key = {"store_id": store_id, "key": f"tray#{camera_id}"}
        tray = from_dynamodb(ddb.Table(SHELF_TABLE).get_item(Key=key).get("Item")) or {}
    tables = model_page.Tables(
        now=now,
        camera_id=camera_id,
        store=store,
        display=display,
        versions=versions,
        frames=_frames(ddb, store_id, camera_id, spans),
        health=health,
        lines=tray.get("lines") or [],
        cameras=cameras,
    )
    return tables, spans


def _add_the_days(ddb, tables: model_page.Tables, spans: Ranges) -> None:
    """The rest of the page: the shelf's hours and days, yesterday's and today's checks, the products, and the frames
    a candidate's verdict counts beside the scoring ones."""
    store = tables.store or {}
    store_id = store.get("store_id")
    today = tables.now.astimezone(shelf.ICT).date()
    yesterday = _compact((today - timedelta(days=1)).isoformat())
    for first, last in ((_compact(a), _compact(b)) for a, b in spans):
        tables.hours.update(_shelf_rows(ddb, store_id, "hour#", f"{first}-00", f"{last}-23"))
        tables.days.update(_shelf_rows(ddb, store_id, "day#", first, last))
    tables.checks = _shelf_rows(ddb, store_id, "check#", f"{yesterday}-0000", f"{today:%Y%m%d}-2359")
    tables.plan = list(store.get("expected_skus") or [])
    tables.names = _sku_choices(ddb)
    if AUDITS_TABLE and store_id:
        prefix = f"CMP-{tables.camera_id}-"
        tables.compared = [_whole_audit(r) for a, b in spans for r in _audit_rows(ddb, store_id, prefix, a, b)]


def _unknown(camera_id: str, event: dict) -> dict:
    return _json_response(404, {"error": "NOT_FOUND", "message": f"No camera {camera_id}."}, event)


def _check_view(s3, check: dict | None) -> dict | None:
    """A five-minute reading as the page shows it: its photo and the boxes on it, no product named. `units` counts
    the boxes of this very photo, so that the number under it is the number of frames on it; the reading itself is the
    middle of several photos. A check from before boxes were kept says its reading."""
    if not check or not check.get("image_key"):
        return None
    boxes = [box for found in (check.get("frame_boxes") or {}).values() for box in found]
    return {
        "taken_at": shelf.bucket_time(check["bucket"]).isoformat(),
        "url": _presign_frame(s3, check["image_key"], check.get("source_bucket", "")),
        "units": len(boxes) if boxes else sum(int(n) for n in (check.get("counts") or {}).values()),
        "boxes": boxes,
    }


def _handle_model_page(event: dict[str, Any], user: dict[str, Any], s3, ddb) -> dict[str, Any]:
    wanted = (event.get("queryStringParameters") or {}).get("camera_id")
    cameras, rows = _cameras(ddb)
    if wanted and cameras and wanted not in cameras:
        return _unknown(wanted, event)
    camera_id = wanted or next(iter(cameras), None)
    if not cameras:
        empty = model_page.Tables(now=_now(), camera_id=camera_id, store=None, display=None)
        return _json_response(200, model_page.build(empty), event)
    tables, spans = _labelled(ddb, camera_id, cameras, rows[camera_id])
    _add_the_days(ddb, tables, spans)
    page = model_page.build(tables)

    if page["groups"]:
        opens = _may_open(ddb, tables, user, page["score"]["from"], page["score"]["to"])
        by_id = {f["audit_id"]: f for f in tables.frames}
        for group in page["groups"]:
            found = next((p for p in group.pop("pictures") if opens(by_id[p["photo"]])), None)
            if found:
                frame = by_id[found["photo"]]
                url = _presign_frame(s3, frame.get("image_key", ""), ANALYTICS_BUCKET)
                found = {**found, "taken_at": frame["capture_timestamp"], "url": url}
            group["picture"] = found
    for question in page["questions"]:
        for name in ("before", "now"):
            if f"{name}_check" in question:
                question[name] = _check_view(s3, question.pop(f"{name}_check"))
    return _json_response(200, page, event)


def _date(value: str | None) -> date | None:
    return date.fromisoformat(value) if value else None


def _handle_model_photos(event: dict[str, Any], user: dict[str, Any], s3, ddb) -> dict[str, Any]:
    params = event.get("queryStringParameters") or {}
    cameras, rows = _cameras(ddb)
    wanted = params.get("camera_id")
    if wanted and cameras and wanted not in cameras:
        return _unknown(wanted, event)
    camera_id = wanted or next(iter(cameras), None)
    try:
        start, end = _date(params.get("from")), _date(params.get("to"))
    except ValueError:
        return _json_response(400, {"error": "INVALID_RANGE", "message": "from and to are dates, YYYY-MM-DD."}, event)
    versions = rows.get(camera_id, {})
    version = params.get("version") or (versions.get(model_versions.STATE_ID) or {}).get("live")
    answer = {"camera_id": camera_id, "version": version, "from": None, "to": None, "held_back": 0, "photos": []}
    if not versions:
        return _json_response(200, answer, event)

    tables, spans = _labelled(ddb, camera_id, cameras, versions)
    views = model_page.labelled_views(tables.frames).get(version, [])
    days = model_page.photo_days(views)
    if days:
        end = end or date.fromisoformat(days[1])
        start = start or date.fromisoformat(days[0])
    if not (start and end):
        return _json_response(200, answer, event)
    if start > end:
        return _json_response(400, {"error": "INVALID_RANGE", "message": "from is after to."}, event)
    first, last = start.isoformat(), end.isoformat()
    of_the_score = bool(days) and days[0] <= first and last <= days[1]
    if (end - start).days >= MOST_PHOTO_DAYS and not of_the_score:
        message = f"Ask for {MOST_PHOTO_DAYS} days at most."
        return _json_response(400, {"error": "RANGE_TOO_LONG", "message": message}, event)
    answer.update({"from": first, "to": last})
    if not any(a <= first and last <= b for a, b in spans):  # days the page does not read
        known = {f["audit_id"] for f in tables.frames}
        found = _frames(ddb, (tables.store or {}).get("store_id"), camera_id, [(first, last)])
        tables.frames += [f for f in found if f["audit_id"] not in known]
        views = model_page.labelled_views(tables.frames).get(version, [])
    opens = _may_open(ddb, tables, user, first, last)
    by_id = {f["audit_id"]: f for f in tables.frames}
    located = model_page.located_by_photo(views, tables.lines)
    inside = [v for v in views if first <= v["capture_timestamp"][:10] <= last]
    for view in sorted(inside, key=lambda v: (v["capture_timestamp"], v["audit_id"])):
        frame = by_id[view["audit_id"]]
        if not opens(frame):
            answer["held_back"] += 1
            continue
        url = _presign_frame(s3, frame.get("image_key", ""), ANALYTICS_BUCKET)
        answer["photos"].append(model_photos.photo_view(view, located[view["audit_id"]], url))
    return _json_response(200, answer, event)
