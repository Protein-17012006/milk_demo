"""The Dashboard's numbers (spec docs/superpowers/specs/2026-11-24-dashboard-shelf-metrics-design.md): KPIs, trends,
shelf events and their verdicts."""

from __future__ import annotations

from collections import defaultdict
from datetime import datetime, timedelta
from typing import Any

import shelf
from api_core import (
    ANALYTICS_BUCKET,
    ICT,
    LATEST_STOCK_TABLE,
    SHELF_EVENTS_TABLE,
    SHELF_TABLE,
    SKU_MASTER_TABLE,
    _json_response,
    _now,
    _parse_body,
    _presign_frame,
    in_team,
)
from api_products import _load_products_catalog, _no_reliability, _not_in_view_by_store, _reliability_by_name
from api_reads import _display_statuses, _done_audits, _hours, _last_captures, _processing_times, _stores_for, is_recent
from api_shelf_plan import _shelf_plan_view
from audit_scoring import by_day, kpis
from boto3.dynamodb.conditions import Key
from botocore.exceptions import ClientError
from common import MILK_FLAG_THRESHOLD, UNRECOGNIZED, from_dynamodb, query_all, scan_all, to_dynamodb_safe


def _model_counts(ddb, stores: list[dict[str, Any]], unrecognized_units: int) -> dict[str, Any]:
    """The part of /kpi that is about the model and the worker: the team's."""
    # Per A7 (doc p.7): avg_processing_time_ms = mean of one value per capture, here of the last 24 hours
    read_times = _processing_times(ddb, stores)
    proc_times = [ms for ms in read_times if ms > 0]  # 0 = unknown
    return {
        "unrecognized_units": unrecognized_units,
        "avg_processing_time_ms": round(sum(proc_times) / len(proc_times)) if proc_times else 0,
        "captures_count": len(read_times),
        "flag_threshold": MILK_FLAG_THRESHOLD,
    }


def _handle_kpi(event: dict[str, Any], user: dict[str, Any], ddb) -> dict[str, Any]:
    products, unrecognized_units, total_stores = _load_products_catalog(ddb)
    every_store = _stores_for(ddb, {})
    params = event.get("queryStringParameters") or {}
    hidden = _not_in_view_by_store(ddb, _stores_for(ddb, params))
    if hidden or params.get("store_id") or _category_skus(ddb, params.get("category")) is not None:
        total_units = _on_shelf_units(ddb, params, hidden)  # the Dashboard's Store and Category filters
    else:
        total_units = sum(p["unit_count"] for p in products)

    return _json_response(
        200,
        {
            "active_stores_monitored": sum(map(is_recent, _last_captures(ddb, every_store).values())),
            "total_stores": total_stores,
            "total_on_shelf_units": total_units,
            **(_model_counts(ddb, every_store, unrecognized_units) if in_team(user) else {}),
            "top_50_scope_note": TOP_50_NOTE,
            "displays": _display_statuses(ddb, _stores_for(ddb, params)),
            **_shelf_kpis(ddb, params),
        },
        event,
    )


def _on_shelf_units(ddb, params: dict[str, Any], hidden: dict[str, dict[str, dict[str, Any]]]) -> int:
    """Units on the shelf now for the chosen stores and category, from the latest reading of each SKU; a product
    whose place is not in view (hidden: store -> SKU -> info) is left out."""
    stores = {s["store_id"] for s in _stores_for(ddb, params)}
    skus = _category_skus(ddb, params.get("category"))
    return sum(
        int(row.get("smoothed_count", row.get("unit_count", 0)))
        for row in scan_all(ddb.Table(LATEST_STOCK_TABLE))
        if row["sku_id"] != UNRECOGNIZED
        and row.get("store_id") in stores
        and (skus is None or row["sku_id"] in skus)
        and row["sku_id"] not in hidden.get(row.get("store_id"), {})
    )


# --- Dashboard shelf numbers (spec docs/superpowers/specs/2026-11-24-dashboard-shelf-metrics-design.md) -------

TOP_50_NOTE = "All SKUs: Datagent has not sent a top-50 list yet"


ALERT_TYPES = {"OOS", "LOW_STOCK", "DEPLETED"}


ALERT_MIN_VERIFIED = 10


VERDICTS = {"right", "wrong", "unsure"}


TREND_METRICS = {"total_stock", "oos", "accuracy", "restock_volume", "osa"}


def _r(value: float | None, digits: int) -> float | None:
    return None if value is None else round(value, digits)


def _days_param(params: dict[str, Any], default: int = 14) -> int:
    try:
        days = int(params.get("days") or default)
    except ValueError:
        days = default
    return max(1, min(days, shelf.ROLLUP_TTL_DAYS))


def _category_skus(ddb, category: str | None) -> set[str] | None:
    """SKUs of one SKU master category; None means every SKU."""
    if not category or category.lower() == "all":
        return None
    return {s["sku_id"] for s in scan_all(ddb.Table(SKU_MASTER_TABLE)) if (s.get("category") or "") == category}


def _windows(days: int) -> tuple[list[str], list[str]]:
    """Rollup keys of the current period and of the previous one of the same length: hour# keys of today and of
    yesterday up to this hour for 1 day, else day# keys ending today."""
    now = _now()
    if days == 1:
        yesterday = now - timedelta(days=1)
        hours = range(now.hour + 1)
        return [f"hour#{now:%Y%m%d}-{h:02d}" for h in hours], [f"hour#{yesterday:%Y%m%d}-{h:02d}" for h in hours]
    current = [f"day#{now - timedelta(days=i):%Y%m%d}" for i in range(days - 1, -1, -1)]
    previous = [f"day#{now - timedelta(days=i):%Y%m%d}" for i in range(2 * days - 1, days - 1, -1)]
    return current, previous


def _rollups_by_key(ddb, stores: list[dict[str, Any]], keys: list[str]) -> dict[str, list[dict[str, Any]]]:
    """The stores' rollup items for the given keys (all hour# or all day#), grouped by key."""
    wanted, found = set(keys), defaultdict(list)
    if not keys:
        return found
    for store in stores:
        cond = Key("store_id").eq(store["store_id"]) & Key("key").between(min(keys), max(keys))
        for item in query_all(ddb.Table(SHELF_TABLE), KeyConditionExpression=cond):
            if item["key"] in wanted:
                found[item["key"]].append(item)
    return found


def _days_with_checks(rollups: dict[str, list[dict[str, Any]]]) -> int:
    """Days (UTC+7) that have a counted check among these hour# or day# rollups."""
    return len(
        {key.split("#", 1)[1][:8] for key, items in rollups.items() if any(int(i.get("checks", 0)) for i in items)}
    )


def _point_label(key: str) -> str:
    """day#20261127 → 2026-11-27; hour#20261128-09 → 20261128-09."""
    kind, value = key.split("#", 1)
    return f"{value[:4]}-{value[4:6]}-{value[6:8]}" if kind == "day" else value


def _with_hours(stores: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [s for s in stores if s.get("open_time") and s.get("close_time")]


def _oos_now(ddb, stores: list[dict[str, Any]], skus: set[str] | None) -> dict[str, Any]:
    """Expected SKUs whose shelf state is OOS at the last check."""
    count, as_of = 0, None
    for store in stores:
        state = from_dynamodb(
            ddb.Table(SHELF_TABLE).get_item(Key={"store_id": store["store_id"], "key": "state"}).get("Item")
        )
        if not state:
            continue
        expected = set(_shelf_plan_view(ddb, store, team=False)["expected_skus"])
        for sku, st in (state.get("skus") or {}).items():
            if sku in expected and (skus is None or sku in skus) and (st or {}).get("status") == "OOS":
                count += 1
        as_of = max(as_of or "", state.get("last_bucket") or "") or None
    if as_of is None:
        return {"count": None, "as_of": None, "blocked_reason": "no_checks"}
    return {"count": count, "as_of": as_of, "blocked_reason": None}


def _first_bucket_of(key: str) -> str:
    """The first 5-minute bucket of a rollup key: day#20261127 → 20261127-0000, hour#20261128-09 → 20261128-0900."""
    kind, value = key.split("#", 1)
    return f"{value}-0000" if kind == "day" else f"{value}00"


def _first_counted(ddb, store_id: str) -> str | None:
    """The first bucket of the store's oldest hour# rollup, the hour it was first counted in; None when it has none.
    One Query that reads one key."""
    resp = ddb.Table(SHELF_TABLE).query(
        KeyConditionExpression=Key("store_id").eq(store_id) & Key("key").begins_with("hour#"),
        ProjectionExpression="#k",
        ExpressionAttributeNames={"#k": "key"},
        ScanIndexForward=True,
        Limit=1,
    )
    items = resp.get("Items", [])
    return _first_bucket_of(items[0]["key"]) if items else None


def _coverage(ddb, open_stores: list[dict[str, Any]], current: dict[str, Any], window_start: str) -> dict[str, float]:
    """Hours measured, hours the display was out of view, and hours the stores were open up to the last closed check.
    window_start is the first rollup key of the window (_windows). A store's open hours start at the later of the
    window start and the hour it was first counted: hours before its camera existed were never there to measure. A
    store never counted adds none."""
    last = shelf.add_buckets(shelf.bucket_of(_now().isoformat()), -1)
    open_checks = 0
    for s in open_stores:
        counted_from = _first_counted(ddb, s["store_id"])
        if counted_from is None:
            continue
        first = max(_first_bucket_of(window_start), counted_from)
        if first <= last:
            open_checks += shelf.open_buckets(s["open_time"], s["close_time"], first, last)
    return {
        "measured_hours": _hours(current["store_checks"]),
        "open_hours": _hours(open_checks),
        "display_away_hours": _hours(current["unmeasured_checks"]),
    }


def _event_floor(days: int) -> str:
    return (_now() - timedelta(days=days - 1)).strftime("%Y%m%d") + "-0000"


def _events_of(ddb, store_id: str, first: str) -> list[dict[str, Any]]:
    """A store's shelf events from `first` on. Event keys start with a digit; verdict# items sort after them."""
    cond = Key("store_id").eq(store_id) & Key("event_key").between(first, "9")
    return query_all(ddb.Table(SHELF_EVENTS_TABLE), KeyConditionExpression=cond)


def _verdicts_of(ddb, store_id: str) -> dict[str, dict[str, Any]]:
    """The store's verdicts by the event_key they are about."""
    cond = Key("store_id").eq(store_id) & Key("event_key").begins_with("verdict#")
    items = query_all(ddb.Table(SHELF_EVENTS_TABLE), KeyConditionExpression=cond)
    return {i["event_key"][len("verdict#") :]: i for i in items}


def _alert_accuracy(ddb, stores: list[dict[str, Any]], days: int, skus: set[str] | None) -> dict[str, Any]:
    """How often alerts were confirmed right: right / (right + wrong) over the events still in the range that
    have a verdict, of the SKUs given (a category; None for every SKU), as the events list filters them. Unsure is
    counted apart, not in the share or in the threshold."""
    by_type: dict[str, dict[str, int]] = {}
    for store in stores:
        verdicts = _verdicts_of(ddb, store["store_id"])
        if not verdicts:
            continue
        for item in _events_of(ddb, store["store_id"], _event_floor(days)):
            if skus is not None and item["sku_id"] not in skus:
                continue
            verdict = (verdicts.get(item["event_key"]) or {}).get("verdict")
            if verdict in VERDICTS:
                counts = by_type.setdefault(item["type"], {"right": 0, "wrong": 0, "unsure": 0})
                counts[verdict] += 1
    right = sum(c["right"] for c in by_type.values())
    wrong = sum(c["wrong"] for c in by_type.values())
    n = right + wrong
    enough = n >= ALERT_MIN_VERIFIED
    return {
        "value": _r(right / n, 4) if enough else None,
        "n": n,
        "unsure": sum(c["unsure"] for c in by_type.values()),
        "by_type": by_type,
        "blocked_reason": None if enough else "few_verified",
    }


def _shelf_kpis(ddb, params: dict[str, Any]) -> dict[str, Any]:
    """OSA, restock rate, out-of-stock now and top-50 accuracy for the Dashboard filters (days, store_id,
    category). A number the data cannot give is None with a blocked_reason."""
    days = _days_param(params)
    stores = _stores_for(ddb, params)
    skus = _category_skus(ddb, params.get("category"))
    open_stores = _with_hours(stores)
    out: dict[str, Any] = {"days": days}
    if not open_stores:
        blocked = {"blocked_reason": "no_hours"}
        out["osa"] = {"value": None, "previous": None, **blocked}
        rate = {"units_per_day": None, "previous_units_per_day": None, "change_pct": None, "measured_days": 0}
        out["restock_rate"] = {**rate, **blocked}
        out["oos_now"] = {"count": None, "as_of": None, **blocked}
        out["coverage"] = None
        out["period"] = {"oos_started": None, "avg_units": None}
    else:
        current_keys, previous_keys = _windows(days)
        current_rollups = _rollups_by_key(ddb, open_stores, current_keys)
        previous_rollups = _rollups_by_key(ddb, open_stores, previous_keys)
        current = shelf.totals([i for v in current_rollups.values() for i in v], skus)
        previous = shelf.totals([i for v in previous_rollups.values() for i in v], skus)
        out["osa"] = {
            "value": _r(current["osa"], 4),
            "previous": _r(previous["osa"], 4),
            "blocked_reason": None if current["osa"] is not None else "no_checks",
        }
        # per day that has a counted check: a camera that ran 5 of the 14 days restocked over 5 days, not 14
        measured_days, previous_days = _days_with_checks(current_rollups), _days_with_checks(previous_rollups)
        # and only when these SKUs were counted: a category that was out of view has no rate, not a rate of 0
        rate = current["restock_units"] / measured_days if measured_days and current["checks"] else None
        previous_rate = previous["restock_units"] / previous_days if previous_days and previous["checks"] else None
        change = shelf.change_pct(rate, previous_rate)
        reason = "no_checks" if rate is None else ("no_previous" if change is None else None)
        out["restock_rate"] = {
            "units_per_day": _r(rate, 1),
            "previous_units_per_day": _r(previous_rate, 1),
            "change_pct": change,
            "measured_days": measured_days,
            "blocked_reason": reason,
        }
        out["oos_now"] = _oos_now(ddb, open_stores, skus)
        out["coverage"] = _coverage(ddb, open_stores, current, current_keys[0])
        counted = bool(current["checks"])
        out["period"] = {
            "oos_started": current["oos_started"] if counted else None,
            "avg_units": _r(current["avg_total_units"], 1) if counted else None,
        }
    out["alert_accuracy"] = _alert_accuracy(ddb, stores, days, skus)
    audits = _done_audits(ddb, stores, days)
    value = kpis(audits, [])["sku_identification_accuracy"]["value"] if audits else None
    out["top_50_sku_accuracy"] = {
        "value": value,
        "n_frames": len(audits),
        "scope_note": TOP_50_NOTE,
        "blocked_reason": None if value is not None else "no_labels",
    }
    return out


def _handle_reports_trends(event: dict[str, Any], ddb) -> dict[str, Any]:
    """One point per day (per hour for days=1) of the chosen metric; None where nothing was counted."""
    params = event.get("queryStringParameters") or {}
    metric = params.get("metric") or "total_stock"
    if metric not in TREND_METRICS:
        return _json_response(400, {"error": "INVALID_METRIC", "allowed": sorted(TREND_METRICS)}, event)
    days = _days_param(params)
    stores = _stores_for(ddb, params)
    keys, _ = _windows(days)
    if metric == "accuracy":
        dates = sorted({_point_label(k)[:10] if k.startswith("day#") else _now().strftime("%Y-%m-%d") for k in keys})
        accuracy = {d["day"]: d["overall_identification_accuracy"] for d in by_day(_done_audits(ddb, stores, days))}
        points = [{"t": date, "value": accuracy.get(date), "unmeasured_hours": None} for date in dates]
    else:
        skus = _category_skus(ddb, params.get("category"))
        by_key = _rollups_by_key(ddb, _with_hours(stores), keys)
        points = []
        for key in keys:
            t = shelf.totals(by_key.get(key, []), skus)
            value = None
            if t["checks"]:  # of the chosen SKUs: the store's own checks say nothing of a category out of view
                value = {
                    "total_stock": _r(t["avg_total_units"], 1),
                    "osa": _r(t["osa"], 4),
                    "oos": t["oos_started"],
                    "restock_volume": t["restock_units"],
                }[metric]
            points.append({"t": _point_label(key), "value": value, "unmeasured_hours": _hours(t["unmeasured_checks"])})
    return _json_response(200, {"metric": metric, "days": days, "points": points}, event)


def _handle_shelf_events(event: dict[str, Any], user: dict[str, Any], ddb) -> dict[str, Any]:
    """Shelf events newest first, filtered by kind (all, alerts, restocked), store and category, a page at a time.
    What somebody answered about an event (verdict) is told to the team only."""
    params = event.get("queryStringParameters") or {}
    days = _days_param(params)
    kind = params.get("kind") or "all"
    try:
        limit = max(1, min(int(params.get("limit") or 20), 200))
    except ValueError:
        limit = 20
    stores = _stores_for(ddb, params)
    master = {s["sku_id"]: s for s in scan_all(ddb.Table(SKU_MASTER_TABLE))}
    skus = _category_skus(ddb, params.get("category"))
    first = _event_floor(days)
    reliability = _reliability_by_name(ddb, stores, list(master.values()))
    items = []
    for store in stores:
        verdicts = _verdicts_of(ddb, store["store_id"]) if in_team(user) else {}
        for item in _events_of(ddb, store["store_id"], first):
            if kind == "alerts" and item["type"] not in ALERT_TYPES:
                continue
            if kind == "restocked" and item["type"] != "RESTOCKED":
                continue
            if skus is not None and item["sku_id"] not in skus:
                continue
            item.pop("expires_at", None)
            if item["event_key"] in verdicts:
                item["verdict"] = verdicts[item["event_key"]]["verdict"]
            item["store_name"] = store.get("store_name") or store["store_id"]
            item["sku_name"] = (master.get(item["sku_id"]) or {}).get("sku_name_vi") or item["sku_id"]
            item["badge"] = (reliability.get(item["sku_id"]) or _no_reliability())["badge"]
            if item["badge"] == "low":
                item["uncertain"] = True
            items.append(item)
    items.sort(key=lambda e: (e["event_key"], e["store_id"]), reverse=True)
    cursor = params.get("cursor") or ""
    if cursor:
        items = [e for e in items if f"{e['event_key']}|{e['store_id']}" < cursor]
    page = items[:limit]
    next_cursor = f"{page[-1]['event_key']}|{page[-1]['store_id']}" if len(items) > limit else None
    return _json_response(200, {"items": page, "next_cursor": next_cursor}, event)


def _find_event(ddb, store_id: str, event_key: str) -> dict[str, Any] | None:
    if not store_id or not event_key or event_key.startswith("verdict#"):
        return None
    item = ddb.Table(SHELF_EVENTS_TABLE).get_item(Key={"store_id": store_id, "event_key": event_key}).get("Item")
    return from_dynamodb(item) if item else None


def _handle_shelf_event_photos(event: dict[str, Any], s3, ddb) -> dict[str, Any]:
    """Short-lived links to an event's two photos; null for a photo that was never kept or has expired. With
    them the boxes of the event's product in each photo ([x, y, width, height]); [] when it was not in view, and
    for events written before boxes were kept."""
    params = event.get("queryStringParameters") or {}
    found = _find_event(ddb, params.get("store_id") or "", params.get("event_key") or "")
    if not found:
        return _json_response(404, {"error": "EVENT_NOT_FOUND"}, event)
    urls = {}
    for name in ("before", "after"):
        key = found.get(f"photo_{name}_key") or ""
        urls[f"{name}_url"] = None
        if key and _object_exists(s3, key):
            urls[f"{name}_url"] = _presign_frame(s3, key, ANALYTICS_BUCKET)
        urls[f"{name}_boxes"] = found.get(f"boxes_{name}") or []
    return _json_response(200, urls, event)


def _object_exists(s3, key: str) -> bool:
    try:
        s3.head_object(Bucket=ANALYTICS_BUCKET, Key=key)
    except ClientError:
        return False
    return True


def _handle_put_shelf_event_verdict(event: dict[str, Any], user: dict[str, Any], ddb) -> dict[str, Any]:
    """The team says whether a shelf event was right. Body only: event keys hold spaces and '&'."""
    body = _parse_body(event)
    store_id, event_key, verdict = body.get("store_id"), body.get("event_key"), body.get("verdict")
    if not (isinstance(store_id, str) and isinstance(event_key, str) and store_id and event_key):
        return _json_response(400, {"error": "MISSING_FIELDS", "required": ["store_id", "event_key", "verdict"]}, event)
    if verdict not in VERDICTS:
        return _json_response(400, {"error": "INVALID_VERDICT", "allowed": sorted(VERDICTS)}, event)
    found = _find_event(ddb, store_id, event_key)
    if not found:
        return _json_response(404, {"error": "EVENT_NOT_FOUND"}, event)
    item = {
        "store_id": store_id,
        "event_key": f"verdict#{event_key}",
        "verdict": verdict,
        "verified_by": user["email"] or user["sub"],
        "verified_at": datetime.now(ICT).isoformat(timespec="seconds"),
        "type": found["type"],
        "sku_id": found["sku_id"],
        "at": found["at"],
    }
    ddb.Table(SHELF_EVENTS_TABLE).put_item(Item=to_dynamodb_safe(item))
    return _json_response(200, {"event_key": event_key, "verdict": verdict, "verified_by": item["verified_by"]}, event)


def _handle_reports_series(event: dict[str, Any], ddb) -> dict[str, Any]:
    """Per day: average units of the expected SKUs per counted check, the largest check total, and the checks."""
    params = event.get("queryStringParameters") or {}
    days = max(2, _days_param(params, default=shelf.ROLLUP_TTL_DAYS))
    skus = _category_skus(ddb, params.get("category"))
    keys, _ = _windows(days)
    by_key = _rollups_by_key(ddb, _stores_for(ddb, params), keys)
    series = []
    for key in keys:
        items = by_key.get(key, [])
        t = shelf.totals(items, skus)
        if t["store_checks"]:
            series.append(
                {
                    "date": _point_label(key),
                    "avg_units": _r(t["avg_total_units"], 1),
                    "max_units": max(int(i.get("max_total", 0)) for i in items),
                    "checks": t["store_checks"],
                    "unmeasured_hours": _hours(t["unmeasured_checks"]),
                }
            )
    return _json_response(200, {"series": series}, event)
