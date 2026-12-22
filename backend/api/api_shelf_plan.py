"""The shelf plan of a store (spec docs/superpowers/specs/2026-11-24-dashboard-shelf-metrics-design.md)."""

from __future__ import annotations

from datetime import timedelta
from typing import Any

import shelf
from api_core import SHELF_TABLE, SKU_MASTER_TABLE, STORE_LIST_TABLE, _json_response, _now, _parse_body, in_team
from api_reads import _store_item
from boto3.dynamodb.conditions import Key
from common import query_all, scan_all


def _shelf_days(ddb, store_id: str, first_day: str, last_day: str) -> list[dict[str, Any]]:
    """day# rollups of a store from first_day through last_day (YYYYMMDD), oldest first."""
    cond = Key("store_id").eq(store_id) & Key("key").between(f"day#{first_day}", f"day#{last_day}")
    return query_all(ddb.Table(SHELF_TABLE), KeyConditionExpression=cond)


def _suggested_skus(ddb, store_id: str) -> list[dict[str, str]]:
    """SKUs seen with a box at 0.70 or more in the last SUGGEST_DAYS days, with the last day each was seen."""
    today = _now()
    first = (today - timedelta(days=shelf.SUGGEST_DAYS - 1)).strftime("%Y%m%d")
    last_seen: dict[str, str] = {}
    for day in _shelf_days(ddb, store_id, first, today.strftime("%Y%m%d")):
        date = day["key"][4:]
        for sku in day.get("confident_skus") or []:
            last_seen[sku] = max(last_seen.get(sku, ""), f"{date[:4]}-{date[4:6]}-{date[6:]}")
    return [{"sku_id": sku, "last_seen": last_seen[sku]} for sku in sorted(last_seen)]


def _shelf_plan_view(ddb, store: dict[str, Any], team: bool) -> dict[str, Any]:
    """The plan of a store; who saved it is told to the team only."""
    suggested = _suggested_skus(ddb, store["store_id"])
    saved = sorted(store.get("expected_skus") or [])
    return {
        "store_id": store["store_id"],
        "open_time": store.get("open_time"),
        "close_time": store.get("close_time"),
        "expected_skus": saved or [s["sku_id"] for s in suggested],
        "source": "saved" if saved else "suggested",
        "suggested": suggested,
        **({"updated_by": store.get("shelf_plan_updated_by")} if team else {}),
        "updated_at": store.get("shelf_plan_updated_at"),
    }


def _handle_get_shelf_plan(store_id: str, event: dict[str, Any], user: dict[str, Any], ddb) -> dict[str, Any]:
    store = _store_item(ddb, store_id)
    if not store:
        return _json_response(404, {"error": "STORE_NOT_FOUND"}, event)
    return _json_response(200, _shelf_plan_view(ddb, store, in_team(user)), event)


def _handle_put_shelf_plan(store_id: str, event: dict[str, Any], user: dict[str, Any], ddb) -> dict[str, Any]:
    """team_admin saves opening hours and expected SKUs; the next shelf_tick recomputes the last 15 days. A body
    without expected_skus saves the hours only; an empty list goes back to the suggestion."""
    store = _store_item(ddb, store_id)
    if not store:
        return _json_response(404, {"error": "STORE_NOT_FOUND"}, event)
    body = _parse_body(event)
    open_time, close_time = str(body.get("open_time") or ""), str(body.get("close_time") or "")
    if not shelf.valid_hours(open_time, close_time):
        return _json_response(400, {"error": "INVALID_HOURS"}, event)
    plan_sent = "expected_skus" in body
    skus = body.get("expected_skus") or []
    if not isinstance(skus, list) or not all(isinstance(s, str) for s in skus):
        return _json_response(400, {"error": "INVALID_SKUS"}, event)
    known = {s["sku_id"] for s in scan_all(ddb.Table(SKU_MASTER_TABLE))}
    unknown = sorted({s for s in skus if s not in known})
    if unknown:
        return _json_response(400, {"error": "UNKNOWN_SKU", "skus": unknown}, event)
    if plan_sent and not skus and store.get("expected_skus") and not _suggested_skus(ddb, store_id):
        message = f"Nothing was seen in the last {shelf.SUGGEST_DAYS} days, so an empty list would wipe the saved plan."
        return _json_response(400, {"error": "NOTHING_SEEN", "message": message}, event)
    now_iso = _now().isoformat(timespec="seconds")
    values = {
        ":o": open_time,
        ":c": close_time,
        ":by": user["email"],
        ":at": now_iso,
    }
    update = "SET open_time = :o, close_time = :c, shelf_plan_updated_by = :by, shelf_plan_updated_at = :at, "
    update += "shelf_recompute_requested_at = :at"
    if skus:
        # when each SKU joined the plan: the shelf numbers count it from then, or from its first count if earlier.
        # A SKU of a plan saved before join times were kept joined at that plan's last save.
        joined = store.get("expected_since") or {}
        before = set(store.get("expected_skus") or [])
        last_save = store.get("shelf_plan_updated_at") or now_iso
        update += ", expected_skus = :skus, expected_since = :since"
        values[":skus"] = sorted(set(skus))
        values[":since"] = {s: joined.get(s) or (last_save if s in before else now_iso) for s in values[":skus"]}
    elif plan_sent:  # an empty list means: use the suggestion again
        update += " REMOVE expected_skus, expected_since"
    ddb.Table(STORE_LIST_TABLE).update_item(
        Key={"store_id": store_id}, UpdateExpression=update, ExpressionAttributeValues=values
    )
    return _json_response(200, _shelf_plan_view(ddb, _store_item(ddb, store_id), in_team(user)), event)
