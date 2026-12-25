"""Table reads that several routes share: stores and their cameras, the display's state, scoring frames."""

from __future__ import annotations

import json
from datetime import timedelta
from typing import Any

import compare
import shelf
from api_core import AUDITS_TABLE, CAPTURES_TABLE, LATEST_STOCK_TABLE, SHELF_TABLE, STORE_LIST_TABLE, _now
from boto3.dynamodb.conditions import Key
from botocore.exceptions import ClientError
from common import from_dynamodb, query_all, scan_all


def _shelf_states(ddb, stores: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    """Each store's shelf `state` item (one get_item per store). A decoration of /products and /kpi: a store whose
    state cannot be read is logged and left out, as if nothing in it were out of view."""
    states: dict[str, dict[str, Any]] = {}
    if not SHELF_TABLE:
        return states
    for store in stores:
        try:
            item = ddb.Table(SHELF_TABLE).get_item(Key={"store_id": store["store_id"], "key": "state"}).get("Item")
        except ClientError as exc:
            print(json.dumps({"shelf_state_failed": store.get("store_id"), "error": repr(exc)}))
            continue
        if item:
            states[store["store_id"]] = from_dynamodb(item)
    return states


def _stores_for(ddb, params: dict[str, Any]) -> list[dict[str, Any]]:
    wanted = params.get("store_id")
    return [s for s in scan_all(ddb.Table(STORE_LIST_TABLE)) if not wanted or s["store_id"] == wanted]


def _is_scoring(audit: dict[str, Any]) -> bool:
    """Only scoring frames (AUD-) count in the metrics; training (TRN-) and review frames (REV-) never do."""
    return str(audit.get("audit_id", "")).startswith("AUD-")


def _purpose(audit: dict[str, Any]) -> str:
    """The audit's purpose; an old audit without one is judged by its id."""
    if str(audit.get("audit_id", "")).startswith("CMP-"):
        return "compare"
    return audit.get("purpose") or ("scoring" if _is_scoring(audit) else "training")


def _store_cameras(ddb, store_id: str) -> list[str]:
    """Cameras of one store, from its latest_stock rows (one Query)."""
    rows = query_all(ddb.Table(LATEST_STOCK_TABLE), KeyConditionExpression=Key("store_id").eq(store_id))
    return sorted({r["camera_id"] for r in rows if r.get("camera_id")})


def _scoring_audits_of(ddb, store_id: str, first_day: str | None, last_day: str) -> list[dict[str, Any]]:
    """The scoring audits (AUD-) of one store, read by key. Ids are AUD-<camera>-<YYYYMMDD>-<HH>, so with
    `first_day` set (YYYYMMDD, ICT) only that camera's ids from that day through `last_day` are read; without it, or
    when the store's cameras are unknown, every AUD- id of the store. Training audits (TRN-) are never read."""
    table = ddb.Table(AUDITS_TABLE)
    store = Key("store_id").eq(store_id)
    cameras = _store_cameras(ddb, store_id) if first_day else []
    if not cameras:
        return query_all(table, KeyConditionExpression=store & Key("audit_id").begins_with("AUD-"))
    items: list[dict[str, Any]] = []
    for camera in cameras:
        low, high = f"AUD-{camera}-{first_day}", f"AUD-{camera}-{last_day}~"  # "~" sorts after any hour suffix
        items.extend(query_all(table, KeyConditionExpression=store & Key("audit_id").between(low, high)))
    return items


def _done_audits(ddb, stores: list[dict[str, Any]], days: int) -> list[dict[str, Any]]:
    """Done scoring audits of these stores whose frame was taken in the last `days` days: from now minus `days`
    up to now. Every caller passes 1 or more (with 0 nothing older than now would be kept)."""
    now = _now()
    since = (now - timedelta(days=days)).isoformat(timespec="seconds")
    first_day = (now - timedelta(days=days)).strftime("%Y%m%d") if days > 0 else None
    last_day = now.strftime("%Y%m%d")
    out = []
    for store in stores:
        for a in _scoring_audits_of(ddb, store["store_id"], first_day, last_day):
            if a.get("status") == "done" and _is_scoring(a) and str(a.get("capture_timestamp", "")) >= since:
                out.append(_scored_view(a))
    return out


def _hours(checks: int) -> float:
    """Hours of that many 5-minute checks, 1 decimal."""
    return round(checks * shelf.BUCKET_MINUTES / 60, 1)


CAPTURES_KEPT_DAYS = 7  # the ingest's CAPTURE_TTL_DAYS: a store without a capture for longer is not active


def _last_captures(ddb, stores: list[dict[str, Any]]) -> dict[str, str]:
    """Each store's newest capture time, whatever its age; a store that never sent one is left out. Ingest keeps it
    on the cameras' display# items: one small query a store, where the captures table took a scan of 30 MB."""
    newest: dict[str, str] = {}
    for store in stores:
        cond = Key("store_id").eq(store["store_id"]) & Key("key").begins_with("display#")
        rows = query_all(ddb.Table(SHELF_TABLE), KeyConditionExpression=cond)
        last = max((str(r.get("updated_at") or "") for r in rows), default="")
        if last:
            newest[store["store_id"]] = last
    return newest


def is_recent(at: str | None) -> bool:
    """A capture of the last CAPTURES_KEPT_DAYS days: its store counts as active."""
    since = (_now() - timedelta(days=CAPTURES_KEPT_DAYS)).isoformat(timespec="seconds")
    return bool(at) and at >= since  # both ISO in UTC+7, so they compare as text


def _processing_times(ddb, stores: list[dict[str, Any]], hours: int = 24) -> list[int]:
    """processing_time_ms of every capture of these stores in the last `hours` hours, found by capture id
    (CAP-<store code>-<YYYYMMDD>-<HHMMSS>), not by a scan."""
    start = (_now() - timedelta(hours=hours)).strftime("%Y%m%d-%H%M%S")
    times: list[int] = []
    for store in stores:
        rows = query_all(ddb.Table(LATEST_STOCK_TABLE), KeyConditionExpression=Key("store_id").eq(store["store_id"]))
        ids = {r["camera_id"]: str(r.get("capture_id", "")).split("-") for r in rows if r.get("camera_id")}
        for camera, parts in ids.items():
            if len(parts) < 3 or parts[0] != "CAP":
                continue
            found = Key("capture_id").between(f"CAP-{parts[1]}-{start}", f"CAP-{parts[1]}-~")
            captures = query_all(
                ddb.Table(CAPTURES_TABLE),
                KeyConditionExpression=Key("camera_id").eq(camera) & found,
                ProjectionExpression="processing_time_ms",
            )
            times += [int(c.get("processing_time_ms") or 0) for c in captures]
    return times


def _display_statuses(ddb, stores: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """One row per camera: does it see the display cabinet, since when, and when it last did."""
    if not SHELF_TABLE:
        return []
    rows = []
    for store in stores:
        cond = Key("store_id").eq(store["store_id"]) & Key("key").begins_with("display#")
        try:
            items = query_all(ddb.Table(SHELF_TABLE), KeyConditionExpression=cond)
        except ClientError as exc:  # a decoration of /products: the list must still answer
            print(json.dumps({"display_status_failed": store["store_id"], "error": repr(exc)}))
            return []
        for item in items:
            rows.append(
                {
                    "camera_id": item.get("camera_id") or item["key"].split("#", 1)[1],
                    "store_id": store["store_id"],
                    "visible": item.get("visible", True) is not False,
                    "since": item.get("since"),
                    "last_visible_at": item.get("last_visible_at"),
                    "updated_at": item.get("updated_at"),
                    "open_time": store.get("open_time"),
                    "close_time": store.get("close_time"),
                }
            )
    return sorted(rows, key=lambda r: (r["store_id"], r["camera_id"]))


# --- Shelf plan per store (spec docs/superpowers/specs/2026-11-24-dashboard-shelf-metrics-design.md) ----------


def _store_item(ddb, store_id: str) -> dict[str, Any] | None:
    return from_dynamodb(ddb.Table(STORE_LIST_TABLE).get_item(Key={"store_id": store_id}).get("Item"))


def _display_of(ddb, camera_id: str) -> tuple[dict[str, Any] | None, dict[str, Any] | None]:
    """(store, display) of a camera: the store whose display#<camera> item in the shelf table is the newest, and that
    item (a camera that moved leaves its old one behind). Without one (or without a shelf table), the store whose row
    names the camera, and None."""
    stores = _stores_for(ddb, {})
    found = []
    for store in stores if SHELF_TABLE else []:
        key = {"store_id": store["store_id"], "key": f"display#{camera_id}"}
        item = ddb.Table(SHELF_TABLE).get_item(Key=key).get("Item")
        if item:
            found.append((from_dynamodb(store), from_dynamodb(item)))
    if found:
        return max(found, key=lambda pair: str(pair[1].get("updated_at") or ""))
    return next((from_dynamodb(s) for s in stores if s.get("camera_id") == camera_id), None), None


# --- Model page (spec docs/superpowers/specs/2026-11-23-model-quality-page-design.md) -------------------------


def _whole_audit(item: dict[str, Any]) -> dict[str, Any]:
    """The audit as stored, its JSON fields read. On a frame that shows two releases, each box still says which
    release drew it: this never leaves the backend (see _audit_view and _scored_view)."""
    out = {k: v for k, v in item.items() if not k.endswith("_json")}
    out["purpose"] = _purpose(item)
    out["ai_boxes"] = json.loads(item.get("ai_boxes_json") or "[]")
    out["verdicts"] = json.loads(item.get("verdicts_json") or "[]")
    out["missed"] = json.loads(item.get("missed_json") or "[]")
    return out


def _scored_view(item: dict[str, Any]) -> dict[str, Any]:
    """The audit as the live release is scored on it. A frame that shows two releases is split first, so the
    live release is held to its own boxes and names, and a real unit only the candidate found is one the live
    release missed."""
    return compare.split_audit(_whole_audit(item))[0]
