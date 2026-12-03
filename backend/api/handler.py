"""Serverless REST API Lambda for Project A Shelf Analytics (Platform B — NHAT-P01).

Serves all /v1/* endpoints behind AWS WAF + API Gateway REST API + Cognito Authorizer.
Enforces Cognito group RBAC:
  - datagent:   read products/stores/reports/KPI/review-queue + export CSV
  - field_team: datagent permissions + submit corrections + presigned uploads
  - team_admin: all permissions + import SKU Master / Store List + admin seed
  - no group:   403 PENDING_ROLE_ASSIGNMENT (for self-registered /register users)
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import time
import urllib.parse
import uuid
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from typing import Any

import blind_labels
import boto3
import compare
import keep
import keep_store
import label_agreement
import label_checks
import label_home
import model_versions
import shelf
from audit_scoring import (
    SKIP_REASONS,
    by_day,
    check_level,
    display_agreement,
    kpis,
    sku_reliability,
    summarize,
    validate_labels,
)
from boto3.dynamodb.conditions import Attr, Key
from botocore.exceptions import ClientError
from common import (
    CAPTURE_LOG_COLUMNS,
    CV_OUTPUT_COLUMNS,
    DEFAULT_ALIAS_MAP,
    MILK_FLAG_THRESHOLD,
    UNRECOGNIZED,
    compute_validation_result,
    csv_rows,
    from_dynamodb,
    to_csv,
    to_dynamodb_safe,
)

ICT = timezone(timedelta(hours=7))

REGION = os.environ.get("AWS_REGION", "ap-southeast-1")
CAPTURES_TABLE = os.environ.get("CAPTURES_TABLE", "")
LATEST_STOCK_TABLE = os.environ.get("LATEST_STOCK_TABLE", "")
REVIEW_QUEUE_TABLE = os.environ.get("REVIEW_QUEUE_TABLE", "")
SKU_MASTER_TABLE = os.environ.get("SKU_MASTER_TABLE", "")
STORE_LIST_TABLE = os.environ.get("STORE_LIST_TABLE", "")
CORRECTIONS_TABLE = os.environ.get("CORRECTIONS_TABLE", "")
USER_PREFS_TABLE = os.environ.get("USER_PREFS_TABLE", "")
ANALYTICS_BUCKET = os.environ.get("ANALYTICS_BUCKET", "")
HUB_BUCKET = os.environ.get("HUB_BUCKET", "")
AUDITS_TABLE = os.environ.get("AUDITS_TABLE", "")
MODEL_HEALTH_TABLE = os.environ.get("MODEL_HEALTH_TABLE", "")
MODEL_VERSIONS_TABLE = os.environ.get("MODEL_VERSIONS_TABLE", "")
SHELF_TABLE = os.environ.get("SHELF_TABLE", "")
SHELF_EVENTS_TABLE = os.environ.get("SHELF_EVENTS_TABLE", "")
ALLOWED_ORIGINS = {
    o.strip()
    for o in os.environ.get(
        "ALLOWED_ORIGINS",
        "https://main.d2k8euxy0yoiv8.amplifyapp.com,http://localhost:3000",
    ).split(",")
    if o.strip()
}

VALID_GROUPS = {"datagent", "field_team", "team_admin"}
WRITE_CORRECTION_GROUPS = {"field_team", "team_admin"}
ADMIN_GROUPS = {"team_admin"}


def _clients():
    s3 = boto3.client("s3", region_name=REGION)
    ddb = boto3.resource("dynamodb", region_name=REGION)
    return s3, ddb


def _cors_headers(event: dict[str, Any]) -> dict[str, str]:
    headers = event.get("headers") or {}
    origin = headers.get("origin") or headers.get("Origin") or ""
    allow_origin = origin if origin in ALLOWED_ORIGINS else next(iter(ALLOWED_ORIGINS), "*")
    return {
        "Access-Control-Allow-Origin": allow_origin,
        "Access-Control-Allow-Headers": "Authorization,Content-Type",
        "Access-Control-Allow-Methods": "GET,POST,PUT,OPTIONS",
        "Vary": "Origin",
    }


def _json_response(
    status_code: int,
    payload: Any,
    event: dict[str, Any],
    content_type: str = "application/json; charset=utf-8",
    extra_headers: dict[str, str] | None = None,
) -> dict[str, Any]:
    hdrs = {"Content-Type": content_type, **_cors_headers(event)}
    if extra_headers:
        hdrs.update(extra_headers)
    body = payload if isinstance(payload, str) else json.dumps(payload, ensure_ascii=False)
    return {"statusCode": status_code, "headers": hdrs, "body": body}


def _extract_user(event: dict[str, Any]) -> dict[str, Any]:
    claims = event.get("requestContext", {}).get("authorizer", {}).get("claims", {})
    raw_groups = claims.get("cognito:groups", "")
    if isinstance(raw_groups, list):
        groups = [g for g in raw_groups if g]
    elif isinstance(raw_groups, str) and raw_groups.strip():
        # API Gateway REST Cognito authorizer passes comma-separated string
        cleaned = raw_groups.strip().strip("[]")
        groups = [g.strip().strip('"').strip("'") for g in cleaned.split(",") if g.strip()]
    else:
        groups = []
    return {
        "sub": claims.get("sub", ""),
        "email": claims.get("email", claims.get("cognito:username", "")),
        "groups": groups,
    }


def _require_groups(user: dict[str, Any], allowed: set[str], event: dict[str, Any]) -> dict[str, Any] | None:
    if not user["groups"]:
        return _json_response(
            403,
            {
                "error": "PENDING_ROLE_ASSIGNMENT",
                "message": "Your account has been created and is waiting for team_admin to assign a Cognito group.",
            },
            event,
        )
    if not set(user["groups"]).intersection(allowed):
        return _json_response(
            403,
            {
                "error": "FORBIDDEN",
                "message": f"Required role: one of {sorted(allowed)}",
            },
            event,
        )
    return None


def _presign_frame(s3_client, image_key: str, source_bucket: str = "") -> str | None:
    if not image_key:
        return None
    bucket = source_bucket or HUB_BUCKET or ANALYTICS_BUCKET
    if not bucket:
        return None
    try:
        return s3_client.generate_presigned_url(
            "get_object",
            Params={"Bucket": bucket, "Key": image_key},
            ExpiresIn=900,
        )
    except Exception:
        return None


def _parse_body(event: dict[str, Any]) -> dict[str, Any]:
    raw = event.get("body") or "{}"
    if isinstance(raw, dict):
        return raw
    return json.loads(raw)


def _scan_all(table, **kwargs) -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []
    resp = table.scan(**kwargs)
    items.extend(resp.get("Items", []))
    while "LastEvaluatedKey" in resp:
        resp = table.scan(ExclusiveStartKey=resp["LastEvaluatedKey"], **kwargs)
        items.extend(resp.get("Items", []))
    return from_dynamodb(items)


def _query_all(table, **kwargs) -> list[dict[str, Any]]:
    resp = table.query(**kwargs)
    items = resp.get("Items", [])
    while "LastEvaluatedKey" in resp:
        resp = table.query(ExclusiveStartKey=resp["LastEvaluatedKey"], **kwargs)
        items.extend(resp.get("Items", []))
    return from_dynamodb(items)


def _now() -> datetime:
    """Current time in ICT; tests replace it."""
    return datetime.now(ICT)


CatalogTables = tuple[list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]]]


def _catalog_tables(ddb) -> CatalogTables:
    """The three tables a product list is made of: latest_stock, sku_master, store_list."""
    return (
        _scan_all(ddb.Table(LATEST_STOCK_TABLE)),
        _scan_all(ddb.Table(SKU_MASTER_TABLE)),
        _scan_all(ddb.Table(STORE_LIST_TABLE)),
    )


def _plan_skus(ddb, stores: list[dict[str, Any]]) -> set[str]:
    """SKUs on the shelf plan of any of these stores: the saved list, else the suggested one. A saved plan costs no
    read; a plan that cannot be read counts as none, so the product list still answers."""
    plan: set[str] = set()
    for store in stores:
        saved = store.get("expected_skus") or []
        if saved:
            plan.update(saved)
            continue
        if not SHELF_TABLE:
            continue  # no shelf numbers at all: nothing can be suggested
        try:
            plan.update(s["sku_id"] for s in _suggested_skus(ddb, store["store_id"]))
        except ClientError as exc:
            print(json.dumps({"plan_skus_failed": store.get("store_id"), "error": repr(exc)}))
    return plan


def _latest_frames(s3, stock_items: list[dict[str, Any]], sku_map: dict[str, dict[str, Any]]) -> list[dict[str, Any]]:
    """Per camera, the newest capture among its stock rows: a signed link to its frame (None when none was stored)
    and, for each product counted in that very capture, its boxes. The numbers a viewer reads come from this frame."""
    by_camera: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in stock_items:
        if row.get("camera_id") and row.get("capture_id"):
            by_camera[str(row["camera_id"])].append(row)
    frames = []
    for camera_id in sorted(by_camera):
        rows = by_camera[camera_id]
        newest = max(rows, key=lambda r: str(r.get("capture_timestamp", "")))
        products = []
        for row in rows:
            if row["capture_id"] != newest["capture_id"] or row["sku_id"] == UNRECOGNIZED:
                continue
            boxes = json.loads(row["bounding_box_json"]) if row.get("bounding_box_json") else []
            if boxes:
                name = (sku_map.get(row["sku_id"]) or {}).get("sku_name_vi") or row.get("sku_name") or row["sku_id"]
                products.append({"sku_id": row["sku_id"], "sku_name": name, "boxes": boxes})
        products.sort(key=lambda p: str(p["sku_name"]).lower())
        frames.append(
            {
                "store_id": newest.get("store_id"),
                "camera_id": camera_id,
                "capture_id": newest["capture_id"],
                "capture_timestamp": newest.get("capture_timestamp"),
                "frame_presigned_url": _presign_frame(s3, newest.get("image_key", ""), newest.get("source_bucket", "")),
                "faces_blurred": int(newest.get("faces_blurred") or 0),
                "products": products,
            }
        )
    return frames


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


def _not_in_view_by_store(
    ddb, stores: list[dict[str, Any]], states: dict[str, dict[str, Any]] | None = None
) -> dict[str, dict[str, dict[str, Any]]]:
    """store_id -> {SKU -> {since, last_units, last_at}} of the products whose place is not in view, times as ISO."""
    if states is None:
        states = _shelf_states(ddb, stores)
    out: dict[str, dict[str, dict[str, Any]]] = {}
    for store_id, state in states.items():
        hidden = {}
        for sku, st in (state.get("skus") or {}).items():
            view = shelf.view_of(st)
            if view:
                hidden[sku] = {
                    "since": shelf.bucket_time(view["since"]).isoformat() if view["since"] else None,
                    "last_units": view["last_units"],
                    "last_at": shelf.bucket_time(view["last_at"]).isoformat() if view["last_at"] else None,
                }
        if hidden:
            out[store_id] = hidden
    return out


def _merge_not_in_view(
    by_store: dict[str, dict[str, dict[str, Any]]], states: dict[str, dict[str, Any]]
) -> dict[str, dict[str, Any]]:
    """SKU -> info across stores: not in view when some store says so and no store has it in view; the info comes
    from the store whose "since" is newest."""
    merged: dict[str, dict[str, Any]] = {}
    for hidden in by_store.values():
        for sku, info in hidden.items():
            if any(
                shelf.in_view((st.get("skus") or {}).get(sku))
                for st in states.values()
                if sku in (st.get("skus") or {})
            ):
                continue
            if sku not in merged or str(info["since"] or "") > str(merged[sku]["since"] or ""):
                merged[sku] = info
    return merged


def _load_products_catalog(
    ddb,
    tables: CatalogTables | None = None,
    plan: set[str] | None = None,
    not_in_view: dict[str, dict[str, Any]] | None = None,
) -> tuple[list[dict[str, Any]], int, int]:
    """Aggregate latest_stock across stores, enriched with sku_master & store_list.

    plan: the SKUs on the shelf plan (_plan_skus). When given, each product says whether it is on the plan and, if
    so, how its stock stands by the shelf rule; a plan SKU that was never seen is listed at 0 units.
    not_in_view: SKU -> {since, last_units, last_at} of plan products whose place is outside the frame; such a product
    says NOT_IN_VIEW instead of a stock status."""
    stock_items, sku_items, store_items = tables or _catalog_tables(ddb)

    sku_map = {s["sku_id"]: s for s in sku_items}
    total_stores = max(len(store_items), len({x["store_id"] for x in stock_items}) or 1)

    grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
    unrecognized_max = 0
    for item in stock_items:
        if item["sku_id"] == UNRECOGNIZED:
            unrecognized_max += int(item.get("smoothed_count", item.get("unit_count", 0)))
            continue
        grouped[item["sku_id"]].append(item)

    all_sku_ids = sorted(set(sku_map.keys()) | set(grouped.keys()) | (plan or set()))
    products: list[dict[str, Any]] = []

    for sku_id in all_sku_ids:
        master = sku_map.get(sku_id)
        rows = grouped.get(sku_id, [])
        total_units = sum(int(r.get("smoothed_count", r.get("unit_count", 0))) for r in rows)
        if (master or {}).get("merged_into") and total_units == 0:
            continue  # counted under another row now: listed only while it still has units of its own
        stores_avail = sum(1 for r in rows if int(r.get("smoothed_count", r.get("unit_count", 0))) > 0)

        # Unit-weighted average confidence across stores (per doc p.11)
        weight_sum = sum(int(r.get("unit_count", 0)) for r in rows)
        if weight_sum > 0:
            weighted_conf = (
                sum(float(r.get("confidence_score", 0.0)) * int(r.get("unit_count", 0)) for r in rows) / weight_sum
            )
        elif rows:
            weighted_conf = sum(float(r.get("confidence_score", 0.0)) for r in rows) / len(rows)
        else:
            weighted_conf = 0.0

        latest_row = max(rows, key=lambda r: str(r.get("capture_timestamp", ""))) if rows else None
        is_flagged = bool(latest_row.get("is_flagged")) if latest_row else False

        products.append(
            {
                "sku_id": sku_id,
                "sku_name": (master or {}).get("sku_name_vi") or (latest_row or {}).get("sku_name") or sku_id,
                "sku_name_en": (master or {}).get("sku_name_en"),
                "model_alias": (master or {}).get("model_alias") or (latest_row or {}).get("model_alias") or "",
                "brand": (master or {}).get("brand"),
                "manufacturer": (master or {}).get("manufacturer"),
                "category": (master or {}).get("category"),
                "subcategory": (master or {}).get("subcategory"),
                "pack_type": (master or {}).get("pack_type"),
                "pack_size": (master or {}).get("pack_size"),
                "barcode": (master or {}).get("barcode"),
                "image_url": (master or {}).get("image_url"),
                "in_sku_master": master is not None,
                "unit_count": total_units,
                "confidence_score": round(weighted_conf, 2),
                "is_flagged": is_flagged,
                "flag_reason": (latest_row or {}).get("flag_reason", ""),
                "stores_available": stores_avail,
                "stores_total": total_stores,
                "capture_id": (latest_row or {}).get("capture_id"),
                "capture_timestamp": (latest_row or {}).get("capture_timestamp"),
                "processing_time_ms": (latest_row or {}).get("processing_time_ms", 0),
            }
        )
        if plan is not None:
            on_plan = sku_id in plan
            products[-1]["in_shelf_plan"] = on_plan
            products[-1]["stock_status"] = shelf.status_of(total_units) if on_plan else None
            if on_plan and sku_id in (not_in_view or {}):
                products[-1]["stock_status"] = "NOT_IN_VIEW"
                products[-1]["not_in_view"] = not_in_view[sku_id]

    return products, unrecognized_max, total_stores


def _handle_get_products(event: dict[str, Any], s3, ddb) -> dict[str, Any]:
    params = event.get("queryStringParameters") or {}
    q = (params.get("q") or "").strip().lower()
    category = params.get("category") or ""
    status_filter = params.get("status") or ""
    sort_by = params.get("sort") or "stock_desc"

    tables = _catalog_tables(ddb)
    stock_items, sku_items, store_items = tables
    states = _shelf_states(ddb, store_items)
    not_in_view = _merge_not_in_view(_not_in_view_by_store(ddb, store_items, states), states)
    products, unrecognized_units, total_stores = _load_products_catalog(
        ddb, tables, _plan_skus(ddb, store_items), not_in_view
    )

    filtered = []
    for p in products:
        if category and category.lower() != "all" and (p.get("category") or "").lower() != category.lower():
            continue
        if status_filter and status_filter.lower() != "all":
            if status_filter.lower() == "flagged" and not p["is_flagged"]:
                continue
            if status_filter.lower() == "validated" and p["is_flagged"]:
                continue
        if q:
            haystack = " ".join(
                str(x or "") for x in (p["sku_id"], p["sku_name"], p["model_alias"], p["barcode"], p["brand"])
            ).lower()
            if q not in haystack:
                continue
        filtered.append(p)

    if sort_by == "stock_asc":
        filtered.sort(key=lambda x: x["unit_count"])
    elif sort_by == "confidence_desc":
        filtered.sort(key=lambda x: x["confidence_score"], reverse=True)
    elif sort_by == "name_asc":
        filtered.sort(key=lambda x: x["sku_name"].lower())
    else:
        filtered.sort(key=lambda x: x["unit_count"], reverse=True)

    reliability = _reliability_by_name(ddb, _stores_for(ddb, params), products)
    for p in filtered:
        p["reliability"] = reliability.get(p["sku_id"]) or _no_reliability()
    return _json_response(
        200,
        {
            "items": filtered,
            "total": len(filtered),
            "unrecognized_units": unrecognized_units,
            "stores_total": total_stores,
            "flag_threshold": MILK_FLAG_THRESHOLD,
            "displays": _display_statuses(ddb, _stores_for(ddb, params)),
            # when the numbers were read, and the frame they were read from (with each product's boxes)
            "as_of": max((str(r.get("capture_timestamp") or "") for r in stock_items), default="") or None,
            "frames": _latest_frames(s3, stock_items, {s["sku_id"]: s for s in sku_items}),
        },
        event,
    )


RELIABILITY_DAYS = 14  # one Datagent cycle
# sku_reliability per (sorted store ids, 5-minute ICT slot) in a warm container: Products re-reads every 15 s and
# would rerun the bootstrap each time. Only the current slot is kept; badges can lag the labelling by 5 minutes.
_RELIABILITY_CACHE: dict[tuple[tuple[str, ...], str], dict[str, dict[str, Any]]] = {}


def _no_reliability() -> dict[str, Any]:
    """The badge of a SKU no scoring frame has anything on: not enough samples, and no number."""
    return {
        "badge": "insufficient",
        "named_right": None,
        "found_right": None,
        "true_units": 0,
        "frames": 0,
        "confused_as": None,
    }


def _reliability_by_label(ddb, stores: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    """sku_reliability of the stores' done scoring frames of the last RELIABILITY_DAYS days, kept for the current
    5-minute ICT slot (_RELIABILITY_CACHE); the first call of a new slot drops the older ones. A read that fails
    raises and keeps nothing."""
    slot = shelf.bucket_of(_now().isoformat())
    key = (tuple(sorted(s["store_id"] for s in stores)), slot)
    if key not in _RELIABILITY_CACHE:
        rows = sku_reliability(_done_audits(ddb, stores, RELIABILITY_DAYS))
        for old in [k for k in _RELIABILITY_CACHE if k[1] != slot]:
            del _RELIABILITY_CACHE[old]
        _RELIABILITY_CACHE[key] = rows
    return _RELIABILITY_CACHE[key]


def _reliability_by_name(ddb, stores: list[dict[str, Any]], masters: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    """Reliability badge per product name from the last RELIABILITY_DAYS days of done scoring frames, computed with
    the same code as the Model page and kept for 5 minutes (_reliability_by_label). `confused_as` is turned from a
    model label to a product name, by `masters` (SKU Master rows the caller already loaded: no second read of them).
    A decoration of /products and /shelf-events: when the frames cannot be read, every SKU shows as not enough
    samples and the lists still answer."""
    if not AUDITS_TABLE:
        return {}
    try:
        by_label = _reliability_by_label(ddb, stores)
    except ClientError as exc:
        print(json.dumps({"reliability_failed": repr(exc)}))
        return {}
    name_of = _choices_of(masters)
    out = {}
    for label, row in by_label.items():
        confused = row["confused_as"]
        out[name_of.get(label, label)] = {**row, "confused_as": name_of.get(confused, confused) if confused else None}
    return out


def _handle_get_product_detail(sku_id_raw: str, event: dict[str, Any], s3, ddb) -> dict[str, Any]:
    # Decision 21/11: sku_id can contain spaces & Vietnamese accents -> URL decode
    sku_id = urllib.parse.unquote(sku_id_raw)
    master = from_dynamodb(ddb.Table(SKU_MASTER_TABLE).get_item(Key={"sku_id": sku_id}).get("Item"))
    stock_items = [item for item in _scan_all(ddb.Table(LATEST_STOCK_TABLE)) if item.get("sku_id") == sku_id]
    corrections = [c for c in _scan_all(ddb.Table(CORRECTIONS_TABLE)) if c.get("sku_id") == sku_id]
    queue_items = [q for q in _scan_all(ddb.Table(REVIEW_QUEUE_TABLE)) if q.get("sku_id") == sku_id]

    if not master and not stock_items:
        return _json_response(404, {"error": "NOT_FOUND", "sku_id": sku_id}, event)

    latest = max(stock_items, key=lambda r: str(r.get("capture_timestamp", ""))) if stock_items else None
    latest_correction = max(corrections, key=lambda c: str(c.get("correction_date", ""))) if corrections else None
    latest_queue = queue_items[0] if queue_items else None

    if latest_correction:
        status_label = "Đã sửa"
    elif latest_queue:
        status_label = latest_queue.get("status", "Chờ duyệt")
    else:
        status_label = "Đã xác nhận"

    discrepancy = (latest_correction or {}).get("discrepancy_category")
    sku_match_ok = (latest_correction or {}).get("sku_match_correct")
    result_label = compute_validation_result(sku_match_ok, discrepancy)

    bboxes = []
    if latest and latest.get("bounding_box_json"):
        bboxes = json.loads(latest["bounding_box_json"])

    frame_url = _presign_frame(
        s3,
        (latest or {}).get("image_key", ""),
        (latest or {}).get("source_bucket", ""),
    )

    return _json_response(
        200,
        {
            "sku_id": sku_id,
            "in_sku_master": master is not None,
            "product_information": master
            or {
                "sku_id": sku_id,
                "sku_name_vi": (latest or {}).get("sku_name", sku_id),
                "brand": None,
                "manufacturer": None,
                "category": None,
                "pack_type": None,
                "pack_size": None,
                "barcode": None,
            },
            "cv_output": {
                "reading_id": (latest or {}).get("reading_id"),
                "capture_id": (latest or {}).get("capture_id"),
                "store_id": (latest or {}).get("store_id"),
                "camera_id": (latest or {}).get("camera_id"),
                "capture_timestamp": (latest or {}).get("capture_timestamp"),
                "capture_source": (latest or {}).get("capture_source", "CCTV"),
                "image_filename": (latest or {}).get("image_filename"),
                "image_key": (latest or {}).get("image_key"),
                "frame_presigned_url": frame_url,
                "unit_count": (latest or {}).get("unit_count", 0),
                "smoothed_count": (latest or {}).get("smoothed_count", 0),
                "confidence_score": (latest or {}).get("confidence_score", 0.0),
                "detection_method": "Visual",
                "bounding_box": bboxes,
                "is_flagged": (latest or {}).get("is_flagged", False),
                "flag_reason": (latest or {}).get("flag_reason", ""),
                "processing_time_ms": (latest or {}).get("processing_time_ms", 0),
                "faces_blurred": (latest or {}).get("faces_blurred", 0),
            },
            "validation": {
                "result": result_label,
                "status": status_label,
                "expected_label": (latest_correction or {}).get("corrected_sku_id") or sku_id,
                "mismatch_type": discrepancy or "None",
                "reviewed_at": (latest_correction or {}).get("correction_date"),
                "accuracy": None,  # populated once human_audit runs
            },
            "stores": stock_items,
            "corrections": corrections,
        },
        event,
    )


def _handle_get_stores(event: dict[str, Any], ddb) -> dict[str, Any]:
    stores = _scan_all(ddb.Table(STORE_LIST_TABLE))
    # only the two fields used: the full items (rows, boxes) are ~18 MB and took ~9 s per call to read
    captures = _scan_all(ddb.Table(CAPTURES_TABLE), ProjectionExpression="store_id, capture_timestamp")
    last_by_store: dict[str, str] = {}
    for c in captures:
        sid = c.get("store_id", "")
        ts = str(c.get("capture_timestamp", ""))
        if ts > last_by_store.get(sid, ""):
            last_by_store[sid] = ts

    enriched = []
    for st in stores:
        sid = st["store_id"]
        enriched.append(
            {
                **st,
                "last_capture_timestamp": last_by_store.get(sid),
                "has_recent_capture": sid in last_by_store,
            }
        )

    return _json_response(
        200,
        {
            "items": enriched,
            "total": len(enriched),
            "active_monitored": sum(1 for s in enriched if s["has_recent_capture"]),
        },
        event,
    )


def _handle_search(event: dict[str, Any], ddb) -> dict[str, Any]:
    q = ((event.get("queryStringParameters") or {}).get("q") or "").strip().lower()
    products, _, _ = _load_products_catalog(ddb)
    if q:
        products = [
            p
            for p in products
            if q
            in f"{p['sku_id']} {p['sku_name']} {p.get('model_alias', '')} {p.get('barcode', '')} {p.get('brand', '')}".lower()
        ]
    products.sort(key=lambda x: x["unit_count"], reverse=True)
    return _json_response(200, {"products": products[:10], "total": len(products)}, event)


def _handle_review_queue(event: dict[str, Any], s3, ddb) -> dict[str, Any]:
    status_filter = (event.get("queryStringParameters") or {}).get("status") or ""
    items = _scan_all(ddb.Table(REVIEW_QUEUE_TABLE))
    if status_filter and status_filter.lower() != "all":
        items = [i for i in items if (i.get("status") or "").lower() == status_filter.lower()]
    items.sort(key=lambda x: str(x.get("capture_timestamp", "")), reverse=True)

    for item in items:
        item["bounding_box"] = json.loads(item.get("bounding_box_json") or "[]")
        item["frame_presigned_url"] = _presign_frame(s3, item.get("image_key", ""), item.get("source_bucket", ""))

    return _json_response(200, {"items": items, "total": len(items)}, event)


# CAP-<store code>-<YYYYMMDD>-<HHMMSS>[-n], as the hub names captures
_CAPTURE_ID = re.compile(r"CAP-[A-Za-z0-9]{1,16}-\d{8}-\d{6}(?:-\d{1,3})?")


def _handle_post_correction(event: dict[str, Any], user: dict[str, Any], ddb) -> dict[str, Any]:
    body = _parse_body(event)
    store_id = body.get("store_id") or "DEMO-S01"
    queue_key = body.get("queue_key", "")
    sku_id = body.get("sku_id", "")
    action = body.get("action", "correct")  # "correct" or "confirm"
    now_iso = datetime.now(ICT).isoformat(timespec="seconds")

    if action == "confirm":
        if queue_key:
            ddb.Table(REVIEW_QUEUE_TABLE).update_item(
                Key={"store_id": store_id, "queue_key": queue_key},
                UpdateExpression="SET #s = :st, reviewed_by = :u, reviewed_at = :t",
                ExpressionAttributeNames={"#s": "status"},
                ExpressionAttributeValues={":st": "Đã xác nhận", ":u": user["email"], ":t": now_iso},
            )
        return _json_response(200, {"status": "Đã xác nhận", "reviewed_at": now_iso}, event)

    # A correction that changes nothing is not saved (operations-loop design 5.4): Confirm is the answer then.
    same_sku = (body.get("corrected_sku_id") or sku_id) == sku_id
    no_category = (body.get("discrepancy_category") or "None") == "None"
    if same_sku and no_category and body.get("corrected_unit_count") is None:
        return _json_response(
            400,
            {
                "error": "NOTHING_CHANGED",
                "message": "Nothing was changed. Use Confirm to accept the reading as it is.",
            },
            event,
        )

    # With the capture known, the correction asks for its frame: the hourly rule gives it a training slot. Only a
    # real capture id asks (a card without a reading sends "—"): a request for anything else could never be served.
    capture_id = body.get("capture_id")
    label_request = "pending" if isinstance(capture_id, str) and _CAPTURE_ID.fullmatch(capture_id) else None
    correction_id = f"COR-{datetime.now(ICT).strftime('%Y%m%d%H%M%S')}-{uuid.uuid4().hex[:6]}"
    corr_item = to_dynamodb_safe(
        {
            "store_id": store_id,
            "correction_id": correction_id,
            "reading_id": body.get("reading_id", ""),
            "capture_id": body.get("capture_id", ""),
            "sku_id": sku_id,
            "corrected_sku_id": body.get("corrected_sku_id") or sku_id,
            "corrected_unit_count": body.get("corrected_unit_count"),
            "discrepancy_category": body.get("discrepancy_category") or "Wrong SKU",
            "sku_match_correct": bool(body.get("sku_match_correct", False)),
            "notes": body.get("notes", ""),
            "reviewer_email": user["email"],
            "correction_date": now_iso,
            "fed_back_to_model": False,
            **({"label_request": label_request} if label_request else {}),
        }
    )
    ddb.Table(CORRECTIONS_TABLE).put_item(Item=corr_item)

    if queue_key:
        ddb.Table(REVIEW_QUEUE_TABLE).update_item(
            Key={"store_id": store_id, "queue_key": queue_key},
            UpdateExpression="SET #s = :st, reviewed_by = :u, reviewed_at = :t, correction_id = :cid",
            ExpressionAttributeNames={"#s": "status"},
            ExpressionAttributeValues={
                ":st": "Đã sửa",
                ":u": user["email"],
                ":t": now_iso,
                ":cid": correction_id,
            },
        )

    return _json_response(
        201,
        {
            "correction_id": correction_id,
            "status": "Đã sửa",
            "correction_date": now_iso,
            "label_request": label_request,
        },
        event,
    )


def _handle_import_sku_master(event: dict[str, Any], ddb) -> dict[str, Any]:
    body = _parse_body(event)
    items = body.get("items", [])
    if not isinstance(items, list):
        return _json_response(400, {"error": "items must be a list"}, event)

    tbl = ddb.Table(SKU_MASTER_TABLE)
    written = 0
    for row in items:
        sku_id = row.get("sku_id") or row.get("sku_name_vi")
        if not sku_id:
            continue
        tbl.put_item(
            Item=to_dynamodb_safe(
                {
                    "sku_id": sku_id,
                    "sku_name_vi": row.get("sku_name_vi") or sku_id,
                    "sku_name_en": row.get("sku_name_en"),
                    "model_alias": row.get("model_alias", ""),
                    "brand": row.get("brand"),
                    "manufacturer": row.get("manufacturer"),
                    "category": row.get("category"),
                    "subcategory": row.get("subcategory"),
                    "pack_type": row.get("pack_type"),
                    "pack_size": row.get("pack_size"),
                    "barcode": row.get("barcode"),
                    "image_url": row.get("image_url"),
                    "is_active": bool(row.get("is_active", True)),
                    "updated_at": datetime.now(ICT).isoformat(timespec="seconds"),
                }
            )
        )
        written += 1

    return _json_response(200, {"imported": written}, event)


def _handle_import_store_list(event: dict[str, Any], ddb) -> dict[str, Any]:
    body = _parse_body(event)
    items = body.get("items", [])
    if not isinstance(items, list):
        return _json_response(400, {"error": "items must be a list"}, event)

    tbl = ddb.Table(STORE_LIST_TABLE)
    written = 0
    for row in items:
        store_id = row.get("store_id")
        if not store_id:
            continue
        tbl.put_item(
            Item=to_dynamodb_safe(
                {
                    "store_id": store_id,
                    "store_name": row.get("store_name") or store_id,
                    "district": row.get("district", ""),
                    "camera_id": row.get("camera_id", ""),
                    "categories_in_view": row.get("categories_in_view", ["Milk"]),
                    "wifi_available": bool(row.get("wifi_available", True)),
                    "status": row.get("status", "active"),
                    "updated_at": datetime.now(ICT).isoformat(timespec="seconds"),
                }
            )
        )
        written += 1

    return _json_response(200, {"imported": written}, event)


def _handle_presigned_upload(event: dict[str, Any], user: dict[str, Any], s3) -> dict[str, Any]:
    body = _parse_body(event)
    upload_type = body.get("type", "human_audit")  # human_audit | phone_capture | sd_card
    filename = os.path.basename(body.get("filename") or f"upload-{int(time.time())}.csv")
    content_type = body.get("content_type") or "application/octet-stream"
    date_part = datetime.now(ICT).strftime("%Y-%m-%d")
    key = f"uploads/{upload_type}/{date_part}/{uuid.uuid4().hex[:8]}_{filename}"

    url = s3.generate_presigned_url(
        "put_object",
        Params={"Bucket": ANALYTICS_BUCKET, "Key": key, "ContentType": content_type},
        ExpiresIn=600,
    )
    return _json_response(
        200,
        {"upload_url": url, "s3_key": key, "expires_in": 600, "requested_by": user["email"]},
        event,
    )


EXPORT_MAX_DAYS = 7  # the ingest keeps a capture for 7 days (CAPTURE_TTL_DAYS), so a longer range has nothing more
EXPORT_LINK_SECONDS = 600
# kind -> (the capture attribute that holds its lines, the CSV columns)
EXPORT_SOURCES = {"cv-output": ("rows_json", CV_OUTPUT_COLUMNS), "capture-log": ("log_json", CAPTURE_LOG_COLUMNS)}


def _export_day(value: str) -> datetime | None:
    """A real day written exactly as YYYY-MM-DD, or None."""
    try:
        day = datetime.strptime(value, "%Y-%m-%d")
    except ValueError:
        return None
    return day if day.strftime("%Y-%m-%d") == value else None


def _handle_export_csv(kind: str, event: dict[str, Any], s3, ddb) -> dict[str, Any]:
    """The CV Output or the capture log as CSV, for the ICT days `from`..`to` (both included; `date` is one day).

    With `link=1` the file goes to S3 and the answer is a download link: an API answer over 6 MB is refused by
    Lambda, and a week of CV Output is larger than that. Without dates every capture is read, as before.
    """
    params = event.get("queryStringParameters") or {}
    camera = params.get("camera") or ""
    first = params.get("from") or params.get("to") or params.get("date") or ""
    last = params.get("to") or params.get("from") or params.get("date") or ""
    field, columns = EXPORT_SOURCES[kind]

    # only the attributes the file needs: whole items (boxes, detections) are several times larger and slower to read
    scan: dict[str, Any] = {"ProjectionExpression": f"camera_id, capture_timestamp, {field}"}
    if first:
        first_day, last_day = _export_day(first), _export_day(last)
        if first_day is None or last_day is None:
            return _json_response(400, {"error": "INVALID_DATE", "message": "Days are written YYYY-MM-DD."}, event)
        if first_day > last_day:
            return _json_response(400, {"error": "INVALID_RANGE", "message": "from is after to."}, event)
        if (last_day - first_day).days + 1 > EXPORT_MAX_DAYS:
            return _json_response(
                400,
                {
                    "error": "RANGE_TOO_LONG",
                    "max_days": EXPORT_MAX_DAYS,
                    "message": f"At most {EXPORT_MAX_DAYS} days per file.",
                },
                event,
            )
        # capture_timestamp is ISO in UTC+7, so the days compare as text
        day_after = (last_day + timedelta(days=1)).strftime("%Y-%m-%d")
        scan["FilterExpression"] = Attr("capture_timestamp").gte(first) & Attr("capture_timestamp").lt(day_after)

    captures = _scan_all(ddb.Table(CAPTURES_TABLE), **scan)
    if camera:
        captures = [c for c in captures if c.get("camera_id") == camera]
    captures.sort(key=lambda c: str(c.get("capture_timestamp", "")))

    # one capture at a time: a list of every row of a week would not fit in the Lambda's memory
    parts = [to_csv([], columns, bom=True)]
    rows = 0
    for capture in captures:
        if not capture.get(field):
            continue
        loaded = json.loads(capture[field])
        records = loaded if isinstance(loaded, list) else [loaded]
        rows += len(records)
        parts.append(csv_rows(records, columns))
    csv_text = "".join(parts)

    span = "all" if not first else first if first == last else f"{first}_{last}"
    filename = f"{kind}_{span}.csv"
    if (params.get("link") or "") != "1":
        return _json_response(
            200,
            csv_text,
            event,
            content_type="text/csv; charset=utf-8",
            extra_headers={"Content-Disposition": f'attachment; filename="{filename}"'},
        )

    body = csv_text.encode("utf-8")
    key = f"exports/{kind}/{uuid.uuid4().hex}/{filename}"
    s3.put_object(Bucket=ANALYTICS_BUCKET, Key=key, Body=body, ContentType="text/csv; charset=utf-8")
    url = s3.generate_presigned_url(
        "get_object",
        Params={
            "Bucket": ANALYTICS_BUCKET,
            "Key": key,
            "ResponseContentDisposition": f'attachment; filename="{filename}"',
            "ResponseContentType": "text/csv; charset=utf-8",
        },
        ExpiresIn=EXPORT_LINK_SECONDS,
    )
    return _json_response(
        200,
        {
            "url": url,
            "filename": filename,
            "rows": rows,
            "bytes": len(body),
            "from": first or None,
            "to": last or None,
            "expires_in": EXPORT_LINK_SECONDS,
        },
        event,
    )


def _handle_kpi(event: dict[str, Any], ddb) -> dict[str, Any]:
    products, unrecognized_units, total_stores = _load_products_catalog(ddb)
    # only the two fields used: the full items (rows, boxes) are ~18 MB and took ~9 s per call to read
    captures = _scan_all(ddb.Table(CAPTURES_TABLE), ProjectionExpression="store_id, processing_time_ms")
    active_stores = len({c.get("store_id") for c in captures if c.get("store_id")})

    # Per A7 (doc p.7): avg_processing_time_ms = mean of one value per capture from capture_log
    proc_times = [int(c.get("processing_time_ms", 0)) for c in captures if int(c.get("processing_time_ms", 0)) > 0]
    avg_proc_ms = round(sum(proc_times) / len(proc_times)) if proc_times else 0
    params = event.get("queryStringParameters") or {}
    hidden = _not_in_view_by_store(ddb, _stores_for(ddb, params))
    if hidden or params.get("store_id") or _category_skus(ddb, params.get("category")) is not None:
        total_units = _on_shelf_units(ddb, params, hidden)  # the Dashboard's Store and Category filters
    else:
        total_units = sum(p["unit_count"] for p in products)

    return _json_response(
        200,
        {
            "active_stores_monitored": active_stores,
            "total_stores": total_stores,
            "total_on_shelf_units": total_units,
            "unrecognized_units": unrecognized_units,
            "avg_processing_time_ms": avg_proc_ms,
            "top_50_scope_note": TOP_50_NOTE,
            "captures_count": len(captures),
            "flag_threshold": MILK_FLAG_THRESHOLD,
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
        for row in _scan_all(ddb.Table(LATEST_STOCK_TABLE))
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


def _stores_for(ddb, params: dict[str, Any]) -> list[dict[str, Any]]:
    wanted = params.get("store_id")
    return [s for s in _scan_all(ddb.Table(STORE_LIST_TABLE)) if not wanted or s["store_id"] == wanted]


def _category_skus(ddb, category: str | None) -> set[str] | None:
    """SKUs of one SKU master category; None means every SKU."""
    if not category or category.lower() == "all":
        return None
    return {s["sku_id"] for s in _scan_all(ddb.Table(SKU_MASTER_TABLE)) if (s.get("category") or "") == category}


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
        for item in _query_all(ddb.Table(SHELF_TABLE), KeyConditionExpression=cond):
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
    rows = _query_all(ddb.Table(LATEST_STOCK_TABLE), KeyConditionExpression=Key("store_id").eq(store_id))
    return sorted({r["camera_id"] for r in rows if r.get("camera_id")})


def _scoring_audits_of(ddb, store_id: str, first_day: str | None, last_day: str) -> list[dict[str, Any]]:
    """The scoring audits (AUD-) of one store, read by key. Ids are AUD-<camera>-<YYYYMMDD>-<HH>, so with
    `first_day` set (YYYYMMDD, ICT) only that camera's ids from that day through `last_day` are read; without it, or
    when the store's cameras are unknown, every AUD- id of the store. Training audits (TRN-) are never read."""
    table = ddb.Table(AUDITS_TABLE)
    store = Key("store_id").eq(store_id)
    cameras = _store_cameras(ddb, store_id) if first_day else []
    if not cameras:
        return _query_all(table, KeyConditionExpression=store & Key("audit_id").begins_with("AUD-"))
    items: list[dict[str, Any]] = []
    for camera in cameras:
        low, high = f"AUD-{camera}-{first_day}", f"AUD-{camera}-{last_day}~"  # "~" sorts after any hour suffix
        items.extend(_query_all(table, KeyConditionExpression=store & Key("audit_id").between(low, high)))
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


def _oos_now(ddb, stores: list[dict[str, Any]], skus: set[str] | None) -> dict[str, Any]:
    """Expected SKUs whose shelf state is OOS at the last check."""
    count, as_of = 0, None
    for store in stores:
        state = from_dynamodb(
            ddb.Table(SHELF_TABLE).get_item(Key={"store_id": store["store_id"], "key": "state"}).get("Item")
        )
        if not state:
            continue
        expected = set(_shelf_plan_view(ddb, store)["expected_skus"])
        for sku, st in (state.get("skus") or {}).items():
            if sku in expected and (skus is None or sku in skus) and (st or {}).get("status") == "OOS":
                count += 1
        as_of = max(as_of or "", state.get("last_bucket") or "") or None
    if as_of is None:
        return {"count": None, "as_of": None, "blocked_reason": "no_checks"}
    return {"count": count, "as_of": as_of, "blocked_reason": None}


def _hours(checks: int) -> float:
    """Hours of that many 5-minute checks, 1 decimal."""
    return round(checks * shelf.BUCKET_MINUTES / 60, 1)


def _display_statuses(ddb, stores: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """One row per camera: does it see the display cabinet, since when, and when it last did."""
    if not SHELF_TABLE:
        return []
    rows = []
    for store in stores:
        cond = Key("store_id").eq(store["store_id"]) & Key("key").begins_with("display#")
        try:
            items = _query_all(ddb.Table(SHELF_TABLE), KeyConditionExpression=cond)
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
                }
            )
    return sorted(rows, key=lambda r: (r["store_id"], r["camera_id"]))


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
    return _query_all(ddb.Table(SHELF_EVENTS_TABLE), KeyConditionExpression=cond)


def _verdicts_of(ddb, store_id: str) -> dict[str, dict[str, Any]]:
    """The store's verdicts by the event_key they are about."""
    cond = Key("store_id").eq(store_id) & Key("event_key").begins_with("verdict#")
    items = _query_all(ddb.Table(SHELF_EVENTS_TABLE), KeyConditionExpression=cond)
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
        rate = current["restock_units"] / measured_days if measured_days else None
        previous_rate = previous["restock_units"] / previous_days if previous_days else None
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
            if t["store_checks"]:
                value = {
                    "total_stock": _r(t["avg_total_units"], 1),
                    "osa": _r(t["osa"], 4),
                    "oos": t["oos_started"],
                    "restock_volume": t["restock_units"],
                }[metric]
            points.append({"t": _point_label(key), "value": value, "unmeasured_hours": _hours(t["unmeasured_checks"])})
    return _json_response(200, {"metric": metric, "days": days, "points": points}, event)


def _handle_shelf_events(event: dict[str, Any], ddb) -> dict[str, Any]:
    """Shelf events newest first, filtered by kind (all, alerts, restocked), store and category, a page at a time."""
    params = event.get("queryStringParameters") or {}
    days = _days_param(params)
    kind = params.get("kind") or "all"
    try:
        limit = max(1, min(int(params.get("limit") or 20), 200))
    except ValueError:
        limit = 20
    stores = _stores_for(ddb, params)
    master = {s["sku_id"]: s for s in _scan_all(ddb.Table(SKU_MASTER_TABLE))}
    skus = _category_skus(ddb, params.get("category"))
    first = _event_floor(days)
    reliability = _reliability_by_name(ddb, stores, list(master.values()))
    items = []
    for store in stores:
        verdicts = _verdicts_of(ddb, store["store_id"])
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


def _handle_get_settings(event: dict[str, Any], user: dict[str, Any], ddb) -> dict[str, Any]:
    """Phase-1 Settings (5 approved sections per NHAT-P01 / doc p.14-15)."""
    prefs = from_dynamodb(ddb.Table(USER_PREFS_TABLE).get_item(Key={"user_sub": user["sub"]}).get("Item") or {})
    stores = _scan_all(ddb.Table(STORE_LIST_TABLE))
    return _json_response(
        200,
        {
            "account": {
                "email": user["email"],
                "groups": user["groups"],
                "readonly": True,
            },
            "preferences": {
                "date_format": prefs.get("date_format", "DD MMM YYYY, HH:mm"),
                "default_landing": prefs.get("default_landing", "Home"),
            },
            "timezone": {"value": "Asia/Ho_Chi_Minh (UTC+7)", "readonly": True},
            "flag_threshold": {"value": MILK_FLAG_THRESHOLD, "readonly": True},
            "stores": stores,
        },
        event,
    )


def _handle_put_settings(event: dict[str, Any], user: dict[str, Any], ddb) -> dict[str, Any]:
    body = _parse_body(event)
    date_format = body.get("date_format", "DD MMM YYYY, HH:mm")
    default_landing = body.get("default_landing", "Home")
    now_iso = datetime.now(ICT).isoformat(timespec="seconds")

    ddb.Table(USER_PREFS_TABLE).put_item(
        Item={
            "user_sub": user["sub"],
            "email": user["email"],
            "date_format": date_format,
            "default_landing": default_landing,
            "updated_at": now_iso,
        }
    )
    return _json_response(
        200,
        {"date_format": date_format, "default_landing": default_landing, "updated_at": now_iso},
        event,
    )


def _handle_seed_initial_data(event: dict[str, Any], ddb) -> dict[str, Any]:
    """Seed initial DEMO-S01 store and 16 SKUs (12 milk + 4 Slide snacks per doc p.8)."""
    now_iso = datetime.now(ICT).isoformat(timespec="seconds")
    ddb.Table(STORE_LIST_TABLE).put_item(
        Item=to_dynamodb_safe(
            {
                "store_id": "DEMO-S01",
                "store_name": "Demo Store S01",
                "district": "Ho Chi Minh City",
                "camera_id": "CAM-S01-A",
                "categories_in_view": ["Milk", "Snacks"],
                "wifi_available": True,
                "status": "active",
                "updated_at": now_iso,
            }
        )
    )
    sku_tbl = ddb.Table(SKU_MASTER_TABLE)
    for alias, meta in DEFAULT_ALIAS_MAP.items():
        sku_tbl.put_item(
            Item=to_dynamodb_safe(
                {
                    "sku_id": meta["sku_id"],
                    "sku_name_vi": meta["sku_name_vi"],
                    "sku_name_en": meta["sku_name_en"],
                    "model_alias": alias,
                    "brand": meta["brand"],
                    "manufacturer": meta["manufacturer"],
                    "category": meta["category"],
                    "subcategory": meta["subcategory"],
                    "pack_type": meta["pack_type"],
                    "pack_size": meta["pack_size"],
                    "barcode": None,
                    "image_url": meta.get("image_url"),
                    "merged_into": meta.get("merged_into"),
                    "is_active": True,
                    "updated_at": now_iso,
                }
            )
        )
    return _json_response(200, {"seeded_stores": 1, "seeded_skus": len(DEFAULT_ALIAS_MAP)}, event)


# --- Shelf plan per store (spec docs/superpowers/specs/2026-11-24-dashboard-shelf-metrics-design.md) ----------


def _store_item(ddb, store_id: str) -> dict[str, Any] | None:
    return from_dynamodb(ddb.Table(STORE_LIST_TABLE).get_item(Key={"store_id": store_id}).get("Item"))


def _shelf_days(ddb, store_id: str, first_day: str, last_day: str) -> list[dict[str, Any]]:
    """day# rollups of a store from first_day through last_day (YYYYMMDD), oldest first."""
    cond = Key("store_id").eq(store_id) & Key("key").between(f"day#{first_day}", f"day#{last_day}")
    return _query_all(ddb.Table(SHELF_TABLE), KeyConditionExpression=cond)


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


def _shelf_plan_view(ddb, store: dict[str, Any]) -> dict[str, Any]:
    suggested = _suggested_skus(ddb, store["store_id"])
    saved = sorted(store.get("expected_skus") or [])
    return {
        "store_id": store["store_id"],
        "open_time": store.get("open_time"),
        "close_time": store.get("close_time"),
        "expected_skus": saved or [s["sku_id"] for s in suggested],
        "source": "saved" if saved else "suggested",
        "suggested": suggested,
        "updated_by": store.get("shelf_plan_updated_by"),
        "updated_at": store.get("shelf_plan_updated_at"),
    }


def _handle_get_shelf_plan(store_id: str, event: dict[str, Any], ddb) -> dict[str, Any]:
    store = _store_item(ddb, store_id)
    if not store:
        return _json_response(404, {"error": "STORE_NOT_FOUND"}, event)
    return _json_response(200, _shelf_plan_view(ddb, store), event)


def _handle_put_shelf_plan(store_id: str, event: dict[str, Any], user: dict[str, Any], ddb) -> dict[str, Any]:
    """team_admin saves opening hours and expected SKUs; the next shelf_tick recomputes the last 15 days."""
    store = _store_item(ddb, store_id)
    if not store:
        return _json_response(404, {"error": "STORE_NOT_FOUND"}, event)
    body = _parse_body(event)
    open_time, close_time = str(body.get("open_time") or ""), str(body.get("close_time") or "")
    if not shelf.valid_hours(open_time, close_time):
        return _json_response(400, {"error": "INVALID_HOURS"}, event)
    skus = body.get("expected_skus") or []
    if not isinstance(skus, list) or not all(isinstance(s, str) for s in skus):
        return _json_response(400, {"error": "INVALID_SKUS"}, event)
    known = {s["sku_id"] for s in _scan_all(ddb.Table(SKU_MASTER_TABLE))}
    unknown = sorted({s for s in skus if s not in known})
    if unknown:
        return _json_response(400, {"error": "UNKNOWN_SKU", "skus": unknown}, event)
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
    else:  # an empty list means: use the suggestion again
        update += " REMOVE expected_skus, expected_since"
    ddb.Table(STORE_LIST_TABLE).update_item(
        Key={"store_id": store_id}, UpdateExpression=update, ExpressionAttributeValues=values
    )
    return _json_response(200, _shelf_plan_view(ddb, _store_item(ddb, store_id)), event)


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


# What the browser is never told about a frame: that it is a check sheet, whose it is, or that it is an answer key
# (operations-loop design 5.4: a labeller is not told which frame has a known answer)
# picked_by and correction_id are left out for the same reason: every sampled training frame has picked_by and a
# check sheet never does.
_NOT_TOLD = (
    "check_of",
    "assigned_to",
    "answer_key",
    "answer_key_by",
    "answer_key_at",
    "picked_by",
    "correction_id",
)


def _without_source(entries: list[dict]) -> list[dict]:
    """Verdicts or marks without `kept_from`: where a kept answer was given stays on the server (spec 5.5)."""
    return [{k: v for k, v in entry.items() if k != "kept_from"} for entry in entries]


def _audit_view(item: dict[str, Any], look: blind_labels.LookAlikes = blind_labels.NONE) -> dict[str, Any]:
    """The audit as the browser gets it: no box says which release drew it or carries its look, no answer or mark says
    where a kept answer came from, and nothing says the frame is a check sheet or an answer key. With `look`
    (_look_alikes), a box named as a product that has look-alikes shows no name and only the answers given without the
    name are shown again (spec 2026-11-28-blind-flavour-labels-design)."""
    out = _whole_audit(item)
    stored = out["ai_boxes"]
    out["verdicts"] = _without_source(blind_labels.serve_verdicts(stored, out["verdicts"], look))
    out["missed"] = _without_source(out["missed"])
    out["ai_boxes"] = compare.public_boxes(blind_labels.serve_boxes(stored, look))
    for name in _NOT_TOLD:
        out.pop(name, None)
    return out


def _scored_view(item: dict[str, Any]) -> dict[str, Any]:
    """The audit as the live release is scored on it. A frame that shows two releases is split first, so the
    live release is held to its own boxes and names, and a real unit only the candidate found is one the live
    release missed."""
    return compare.split_audit(_whole_audit(item))[0]


def _find_audit(ddb, audit_id: str) -> dict[str, Any] | None:
    found = [a for a in _scan_all(ddb.Table(AUDITS_TABLE)) if a.get("audit_id") == audit_id]
    return found[0] if found else None


def _in_my_queue(audit: dict[str, Any], user: dict[str, Any]) -> bool:
    """Every frame is everyone's, except a check sheet: that one exists for its labeller alone."""
    return not label_checks.is_sheet(audit) or audit.get("assigned_to") == user["email"]


def _find_my_audit(ddb, audit_id: str, user: dict[str, Any]) -> dict[str, Any] | None:
    """The audit, unless it is another labeller's check sheet: to anyone else that sheet does not exist."""
    audit = _find_audit(ddb, audit_id)
    return audit if audit and _in_my_queue(audit, user) else None


def _assign_check(ddb, user: dict[str, Any]) -> None:
    """After a labeller saved a frame: when their next frame is due to be a check (label_checks.due) and an answer
    key suits them, puts a check sheet of the newest such key in their queue. Never fails the save."""
    try:
        audits = _scan_all(ddb.Table(AUDITS_TABLE))
        email = user["email"]
        if not label_checks.due(audits, email):
            return
        keys = label_checks.eligible_keys(audits, email)
        if not keys:
            return
        now_iso = datetime.now(ICT).isoformat(timespec="seconds")
        sheet = label_checks.sheet_for(label_checks.newest_key(keys), email, now_iso, uuid.uuid4().hex[:8])
        ddb.Table(AUDITS_TABLE).put_item(Item=to_dynamodb_safe(sheet))
    except Exception as exc:  # noqa: BLE001 - the labels are saved; a check that cannot be made is only logged
        print(json.dumps({"check_sheet_failed": repr(exc)}))


def _within_days(ts: str, days: int) -> bool:
    if days <= 0:
        return True
    try:
        return datetime.fromisoformat(ts) >= datetime.now(ICT) - timedelta(days=days)
    except ValueError:
        return False


def _choices_of(masters: list[dict[str, Any]]) -> dict[str, str]:
    """Model label -> official product name from rows carrying `model_alias` and `sku_id`, the built-in alias table
    for the rest."""
    choices = {s["model_alias"]: s["sku_id"] for s in masters if s.get("model_alias")}
    for label, entry in DEFAULT_ALIAS_MAP.items():
        choices.setdefault(label, entry["sku_id"])
    return choices


def _sku_choices(ddb) -> dict[str, str]:
    """Model label -> official product name: SKU Master first, the built-in alias table for the rest."""
    return _choices_of(_scan_all(ddb.Table(SKU_MASTER_TABLE)))


def _look_alikes(masters: list[dict[str, Any]]) -> blind_labels.LookAlikes:
    """Which boxes the labeller sees without the model's name: the look-alike groups of the catalogue (SKU Master
    first, the built-in alias table for the rest), or none when LABEL_BLIND_FLAVOURS is "0"."""
    if os.environ.get("LABEL_BLIND_FLAVOURS", "1") == "0":
        return blind_labels.NONE
    return blind_labels.look_alike_groups(masters, DEFAULT_ALIAS_MAP)


# The labelling rule frames are saved under. A (24/11): Slide cans on the display's top tray. B (25/11, spec
# 2026-11-25-th-store-view): every unit of the store's shelf plan whose face, lid or top shows, so the TH packs too.
LABEL_RULE = "B"


def _before_current_rule(audit: dict[str, Any]) -> bool:
    """A done scoring frame labelled under an older rule (label_rule not LABEL_RULE): its numbers follow that rule
    until the team relabels it."""
    return audit.get("status") == "done" and _is_scoring(audit) and audit.get("label_rule") != LABEL_RULE


# --- Keeping (spec 2026-12-02-label-studio-design 5.2-5.4, 5.10; the rule is keep.py, the table keep_store.py) -------
# Off unless the API Lambda's LABEL_KEEP is "1" (template parameter LabelKeep). Then a box keeps the answer a person
# gave earlier that day at the same place with the same look, only new or changed spots are asked, and the frames that
# have nothing to ask are closed by the system: after a save or a skip, and before the queue or the opening page is
# read. A row that cannot be a frame (bad JSON, a box without a place, ...) is left out of its day where the day is
# read (keep_store.day_frames logs it; Ruling R25): the rest of the day keeps keeping, and that frame is served and
# saved as with keeping off. Nothing else is caught here: a programming error surfaces as a 500 with its traceback.


def _keep_switches() -> tuple[bool, bool]:
    """(keeping on, "no box here now" questions on), read at request time: keeping only when LABEL_KEEP is "1"; with
    it the lost-box questions, unless LABEL_KEEP_LOST is "0"."""
    on = os.environ.get("LABEL_KEEP") == "1"
    return on, on and os.environ.get("LABEL_KEEP_LOST", "1") != "0"


def _day_of(audit: dict[str, Any]) -> tuple[str, str, str]:
    """(store, camera, day) of a frame: the camera-day keeping reads it with."""
    return audit["store_id"], str(audit.get("camera_id") or ""), str(audit.get("capture_timestamp") or "")[:10]


def _keep_plan(ddb, audit: dict[str, Any], masters: list[dict[str, Any]], lost_on: bool):
    """(the keep plan of a pending hourly frame, its day's frames as read, the day's rows as read): keep_store.plan_for
    on the frame's camera-day, with the catalogue, the look-alikes and the rule a save uses. (None, [], None) when there
    is nothing to read (it would get no plan: then every box is asked, as with keeping off); a plan of None, the day
    read, also for a row that cannot be a frame (frames_of leaves it out)."""
    if not keep_store.is_hourly(audit) or audit.get("status") != "pending":
        return None, [], None  # plan_for gives none: nothing to read
    store_id, camera_id, day = _day_of(audit)
    rows = keep_store.day_rows(ddb.Table(AUDITS_TABLE), store_id, camera_id, day)
    frames = keep_store.frames_of(rows)
    catalog, look = set(_choices_of(masters)), _look_alikes(masters)
    plan = keep_store.plan_for(frames, audit["audit_id"], catalog, LABEL_RULE, lost_on=lost_on, look_alikes=look)
    return plan, frames, rows


def _day_following(
    ddb,
    store_id: str,
    camera_id: str,
    day: str,
    masters: list[dict[str, Any]],
    source: str | None = None,
    corrections=(),
    moved=(),
) -> list[dict]:
    """One camera-day's frames (keep_store.day_frames), read now, after what was kept from the frame `source` has
    followed the answers a person changed on it (keep_store.follow, with the look-alikes a save uses): `corrections`
    (box source, new answer) and `moved` (x, y, the product of the mark there now or None); the frames follow what was
    written."""
    table = ddb.Table(AUDITS_TABLE)
    frames = keep_store.day_frames(table, store_id, camera_id, day)
    if source is not None and (corrections or moved):
        keep_store.follow(table, frames, source, boxes=corrections, marks=moved, look_alikes=_look_alikes(masters))
    return frames


def _walk_day(
    ddb,
    store_id: str,
    camera_id: str,
    day: str,
    masters: list[dict[str, Any]],
    lost_on: bool,
    source: str | None = None,
    corrections=(),
    moved=(),
):
    """Closes what one camera-day can close now (keep_store.advance_day, with the catalogue, look-alikes and rule a save
    uses), once what was kept from the answers a person changed on the frame `source` has followed them
    (_day_following), so nothing closes with an answer a person has just changed: (the audit ids closed, in order; the
    day's frames after the walk)."""
    now = datetime.now(ICT).isoformat(timespec="seconds")
    frames = _day_following(ddb, store_id, camera_id, day, masters, source, corrections, moved)
    catalog, look = set(_choices_of(masters)), _look_alikes(masters)
    closed = keep_store.advance_day(ddb.Table(AUDITS_TABLE), frames, catalog, look, LABEL_RULE, now, lost_on=lost_on)
    return closed, frames


def _walk_waiting_days(
    ddb, audits: list[dict[str, Any]], masters=None, switches: tuple[bool, bool] | None = None
) -> tuple[list[str], dict[tuple[str, str, str], list[dict]]]:
    """With keeping on: walks every camera-day that has a pending hourly frame among `audits` (rows already read), so
    nobody is handed a frame the system can close: (the audit ids closed, each walked camera-day's frames as they are
    after the walk, by (store, camera, day)). Nothing, and no frames, with keeping off. `masters` (a function giving
    the SKU Master rows) and `switches` (_keep_switches) are the caller's when it has them already."""
    keeping, lost_on = switches or _keep_switches()
    days = sorted(
        {_day_of(a) for a in audits if a.get("status") == "pending" and keep_store.is_hourly(a)} if keeping else set()
    )
    if not days:
        return [], {}
    rows = masters() if masters else _scan_all(ddb.Table(SKU_MASTER_TABLE))
    closed: list[str] = []
    read: dict[tuple[str, str, str], list[dict]] = {}
    for day in days:
        ids, read[day] = _walk_day(ddb, *day, rows, lost_on)
        closed += ids
    return closed, read


def _close_waiting_days(ddb, audits: list[dict[str, Any]]) -> list[str]:
    """_walk_waiting_days, the audit ids it closed."""
    return _walk_waiting_days(ddb, audits)[0]


def _handle_model_audits(event: dict[str, Any], user: dict[str, Any], ddb) -> dict[str, Any]:
    """Audits of the last `days` days (0: all), newest first, optionally of one status; old_rule=1 keeps only the
    frames labelled under an older rule, for the Model page's "Relabel them". counts are always those of the range.
    A check sheet is listed, and counted, for its own labeller only; it reads like any frame of its purpose. With
    keeping on, the frames of the range the system can close are closed first and the list is read again."""
    params = event.get("queryStringParameters") or {}
    status = params.get("status") or ""
    days = int(params.get("days") or 7)
    old_rule = params.get("old_rule") in ("1", "true")

    def in_range() -> list[dict[str, Any]]:
        return [
            a
            for a in _scan_all(ddb.Table(AUDITS_TABLE))
            if _in_my_queue(a, user) and _within_days(str(a.get("capture_timestamp", "")), days)
        ]

    audits = in_range()
    if _close_waiting_days(ddb, audits):
        audits = in_range()
    counts = {s: sum(1 for a in audits if a.get("status") == s) for s in ("pending", "done", "skipped")}
    chosen = sorted(
        (a for a in audits if (not status or a.get("status") == status) and (not old_rule or _before_current_rule(a))),
        key=lambda a: str(a.get("capture_timestamp", "")),
        reverse=True,
    )
    items = [
        {
            "audit_id": a["audit_id"],
            "camera_id": a.get("camera_id"),
            "capture_id": a.get("capture_id"),
            "capture_timestamp": a.get("capture_timestamp"),
            "model_version": a.get("model_version"),
            "purpose": _purpose(a),
            "status": a.get("status"),
            "n_boxes": len(json.loads(a.get("ai_boxes_json") or "[]")),
            "labeled_by": a.get("labeled_by"),
            "label_rule": a.get("label_rule"),
            # when the frame entered the queue: the labeller gets frames in this order, so a check sheet comes
            # as the newest frame, whatever the age of its picture
            "queue_at": a.get("sampled_at") or a.get("capture_timestamp"),
        }
        for a in chosen
    ]
    return _json_response(200, {"items": items, "counts": counts}, event)


def _labeller_view(audit: dict[str, Any], masters: list[dict[str, Any]], s3) -> dict[str, Any]:
    """One frame as a labeller opens it (GET /model/audits/{id}): _audit_view with the look-alikes of the catalogue,
    the "flavour not visible" groups, a link to the picture and the products to pick from."""
    look = _look_alikes(masters)
    view = _audit_view(audit, look)
    view["missed_groups"] = blind_labels.missed_groups(look)
    view["frame_url"] = _presign_frame(s3, audit.get("image_key", ""), ANALYTICS_BUCKET)
    view["sku_choices"] = sorted(
        ({"label": label, "name": name} for label, name in _choices_of(masters).items()), key=lambda c: c["name"]
    )
    return view


def _handle_model_audit_get(audit_id: str, event: dict[str, Any], user: dict[str, Any], s3, ddb) -> dict[str, Any]:
    audit = _find_my_audit(ddb, audit_id, user)
    if not audit:
        return _json_response(404, {"error": "NOT_FOUND", "audit_id": audit_id}, event)
    return _json_response(200, _labeller_view(audit, _scan_all(ddb.Table(SKU_MASTER_TABLE)), s3), event)


def _set_audit(ddb, audit: dict[str, Any], values: dict[str, Any], remove: tuple[str, ...] = ()) -> dict[str, Any]:
    names = {f"#{k}": k for k in values}
    expr = "SET " + ", ".join(f"#{k} = :{k}" for k in values)
    if remove:
        expr += " REMOVE " + ", ".join(remove)
    table = ddb.Table(AUDITS_TABLE)
    key = {"store_id": audit["store_id"], "audit_id": audit["audit_id"]}
    table.update_item(
        Key=key,
        UpdateExpression=expr,
        ExpressionAttributeNames=names,
        ExpressionAttributeValues={f":{k}": v for k, v in values.items()},
    )
    return from_dynamodb(table.get_item(Key=key)["Item"])


def _handle_model_audit_put(audit_id: str, event: dict[str, Any], user: dict[str, Any], ddb) -> dict[str, Any]:
    audit = _find_my_audit(ddb, audit_id, user)
    if not audit:
        return _json_response(404, {"error": "NOT_FOUND", "audit_id": audit_id}, event)
    body = _parse_body(event)
    verdicts, missed = body.get("verdicts"), body.get("missed")
    if not isinstance(verdicts, list) or not isinstance(missed, list):
        return _json_response(400, {"error": "INVALID_LABELS", "message": "verdicts and missed must be lists"}, event)
    if body.get("misses_checked") is not True:
        return _json_response(
            400,
            {
                "error": "INVALID_LABELS",
                "message": "misses_checked must be true: check for cans the model missed",
            },
            event,
        )
    masters = _scan_all(ddb.Table(SKU_MASTER_TABLE))
    look = _look_alikes(masters)
    stored_boxes = json.loads(audit.get("ai_boxes_json") or "[]")
    errors = _labels_errors(stored_boxes, verdicts, missed, masters, look)
    if errors:
        return _json_response(400, {"error": "INVALID_LABELS", "message": "; ".join(errors)}, event)
    # a flavour picked on a box shown without its name is stored as Right or Wrong SKU, marked blind
    clean_verdicts = blind_labels.normalise_answers(
        stored_boxes,
        [
            {
                "box_id": v["box_id"],
                "verdict": v["verdict"],
                **({"true_sku_id": v["true_sku_id"]} if v["verdict"] == "wrong_sku" else {}),
            }
            for v in verdicts
        ],
        look,
    )
    saved = _store_labels(ddb, audit, user, clean_verdicts, _clean_missed(missed, look))
    return _json_response(200, _audit_view(saved, look), event)


def _labels_errors(
    stored_boxes: list[dict], verdicts: list[dict], missed: list[dict], masters: list[dict[str, Any]], look
) -> list[str]:
    """What stops a labelling from being saved (both label routes): validate_labels against the catalogue and its
    "flavour not visible" groups, and a missed point without numbers x and y."""
    groups = [g["look_alikes"] for g in blind_labels.missed_groups(look)]
    errors = validate_labels(stored_boxes, verdicts, missed, set(_choices_of(masters)), groups=groups)
    if any(not isinstance(m.get("x"), (int, float)) or not isinstance(m.get("y"), (int, float)) for m in missed):
        errors.append("every missed point needs numbers x and y")
    return errors


def _clean_missed(missed: list[dict], look: blind_labels.LookAlikes) -> list[dict]:
    """The missed points as they are stored: a product and x, y, or a "flavour not visible" group in its order."""
    return [
        {"sku_id": m["sku_id"], "x": m["x"], "y": m["y"]}
        if m.get("sku_id") is not None
        else {
            "sku_id": None,
            "look_alikes": blind_labels.find_group(look, m["look_alikes"]),
            "x": m["x"],
            "y": m["y"],
        }
        for m in missed
    ]


def _store_labels(
    ddb,
    audit: dict[str, Any],
    user: dict[str, Any],
    verdicts: list[dict],
    missed: list[dict],
    extra: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Saves a person's labelling of a frame (both label routes) and returns the stored row; then, unless the frame
    is a check sheet, puts a check in their queue when one is due. `extra`: more fields to write (a save under a keep
    plan writes checks_json and lost_json). The frame becomes the person's: whatever the row held when they read it,
    `keep_closed` goes (the system may close a frame between a person's read and their write; their save wins, and
    the row must not go on saying the system closed it)."""
    saved = _set_audit(
        ddb,
        audit,
        {
            "verdicts_json": json.dumps(verdicts, separators=(",", ":")),
            "missed_json": json.dumps(missed, separators=(",", ":")),
            "status": "done",
            "label_rule": LABEL_RULE,
            "misses_checked": True,
            "labeled_by": user["email"],
            "labeled_at": datetime.now(ICT).isoformat(timespec="seconds"),
            **(extra or {}),
        },
        remove=("skip_reason", "skip_note", "keep_closed"),
    )
    if not label_checks.is_sheet(saved):  # answering a check is not a frame towards the next one
        _assign_check(ddb, user)
    return saved


# --- Label studio, one frame (spec docs/superpowers/specs/2026-12-02-label-studio-design.md; keeping off) ----------
# The studio asks "what is this unit?" for each box (backend/keep.py) and stores the answers in the shape the audit
# route stores verdicts in, so every reader of the labels keeps working.


def _machine_answers_stay(audit: dict[str, Any]) -> bool:
    """A review or comparison frame nobody has labelled yet: an answer the machine stored there, where the browser may
    see it, is kept and not asked. A labelled frame and a check sheet are asked in full."""
    labelled = audit.get("status") == "done" or label_checks.is_sheet(audit)
    return _purpose(audit) in ("review", "compare") and not labelled


def _studio_boxes(audit: dict[str, Any], view: dict[str, Any]) -> tuple[list[dict], list[dict]]:
    """(studio.boxes, studio.prefill) of a frame. Answers are read from what _audit_view serves (`view`): a served
    verdict on its served box, so an answer the browser may not see (the machine's flavour of a look-alike) is never
    kept or prefilled. On a review or comparison frame nobody has labelled, a box with such an answer is kept by the
    machine and every other box is asked, "unsure" on a "?" box; on any other frame every box is asked and the answers
    are prefilled."""
    served = {b["box_id"]: b for b in view["ai_boxes"]}
    shown: dict[Any, str] = {}
    for verdict in view["verdicts"]:
        box = served.get(verdict.get("box_id"))
        answer = keep.answer_of(box, verdict) if box else None
        if answer is not None:
            shown[box["box_id"]] = answer
    stored = json.loads(audit.get("ai_boxes_json") or "[]")
    if not _machine_answers_stay(audit):
        prefill = [{"box_id": b["box_id"], "answer": shown[b["box_id"]]} for b in stored if b["box_id"] in shown]
        return [{"box_id": b["box_id"], "state": "ask", "reason": "ask"} for b in stored], prefill
    boxes = [
        {"box_id": b["box_id"], "state": "kept", "answer": shown[b["box_id"]], "from_time": None, "by": "machine"}
        if b["box_id"] in shown
        else {"box_id": b["box_id"], "state": "ask", "reason": "unsure" if b.get("needs_flavour") else "ask"}
        for b in stored
    ]
    return boxes, []


def _studio_day(audits: list[dict[str, Any]], audit: dict[str, Any], user: dict[str, Any]) -> list[dict]:
    """The frames of this frame's camera and day (capture_timestamp[:10]) in capture order, for the studio's day
    strip. A check sheet is never listed as itself, so nothing tells a frame is a check or puts its key's answers
    beside it: the user's own sheet of one of these frames (its `check_of`) takes that frame's place whatever the
    sheet's status, with the sheet's audit id and the sheet's own status (pending, done or skipped; a sheet is never
    `kept`), so the slot shows what the user did there and opens their own answers (Ruling R35). Of two sheets of one
    key the newest stands in (sampled_at, then audit id). Anyone else's sheet leaves the key as it is."""
    day = str(audit.get("capture_timestamp") or "")[:10]
    mine: dict[Any, dict[str, Any]] = {}
    for a in sorted(
        (a for a in audits if label_checks.is_sheet(a) and a.get("assigned_to") == user["email"]),
        key=lambda a: (str(a.get("sampled_at") or ""), str(a["audit_id"])),
    ):
        mine[a.get("check_of")] = a  # the newest last: it stands in
    frames = sorted(
        (
            a
            for a in audits
            if not label_checks.is_sheet(a)
            and a.get("camera_id") == audit.get("camera_id")
            and str(a.get("capture_timestamp") or "")[:10] == day
        ),
        key=lambda a: (str(a.get("capture_timestamp") or ""), str(a["audit_id"])),
    )
    out = []
    for a in frames:
        sheet = mine.get(a["audit_id"])
        out.append(
            {
                "audit_id": sheet["audit_id"] if sheet else a["audit_id"],
                "time": str(a.get("capture_timestamp") or "")[11:16],
                "purpose": _purpose(a),
                "status": sheet.get("status") if sheet else ("kept" if a.get("keep_closed") else a.get("status")),
            }
        )
    return out


def _studio_products(masters: list[dict[str, Any]]) -> list[dict]:
    """What a box can be answered as: each product of the catalogue (_choices_of: label -> product name) with the photo
    of the SKU Master row of that name (the table's key), null when the row has none or there is no row."""
    rows = {m.get("sku_id"): m for m in masters}
    return sorted(
        (
            {"label": label, "name": name, "image_url": (rows.get(name) or {}).get("image_url")}
            for label, name in _choices_of(masters).items()
        ),
        key=lambda p: (p["name"], p["label"]),
    )


_STRIP_FRAME = ("purpose", "status", "keep_closed")  # what the day strip reads of a frame (and its camera and day)
_STRIP_SHEET = ("audit_id", "check_of", "assigned_to", "sampled_at", "status")  # and of a check sheet


def _strip_rows(ddb, audit: dict[str, Any], rows: list[dict] | None = None) -> list[dict[str, Any]]:
    """What the day strip (_studio_day) is built from: the rows of the frame's camera-day, read by the prefixes keeping
    reads a day by (keep_store.day_rows; `rows` when keeping read them already), and the store's check sheets (read by
    their own prefix), each with only what the strip reads."""
    table = ddb.Table(AUDITS_TABLE)
    store_id, camera_id, day = _day_of(audit)
    if rows is None:
        rows = keep_store.day_rows(table, store_id, camera_id, day, attributes=_STRIP_FRAME)
    sheets = _query_all(
        table,
        KeyConditionExpression=Key("store_id").eq(store_id) & Key("audit_id").begins_with(label_checks.SHEET_PREFIX),
        ProjectionExpression=", ".join(f"#s{i}" for i in range(len(_STRIP_SHEET))),
        ExpressionAttributeNames={f"#s{i}": name for i, name in enumerate(_STRIP_SHEET)},
        ConsistentRead=True,
    )
    return from_dynamodb(rows) + sheets


def _answers_version(audit: dict[str, Any]) -> str:
    """A short hash of the frame's stored answer texts (verdicts_json, missed_json): it changes whenever they do, and
    tells nothing of them (Ruling R38)."""
    texts = json.dumps([audit.get("verdicts_json"), audit.get("missed_json")])
    return hashlib.sha256(texts.encode("utf-8")).hexdigest()[:16]


def _studio_view(audit: dict[str, Any], masters: list[dict[str, Any]], user: dict[str, Any], s3, ddb) -> dict:
    """GET /label/frames/{id}: the frame as the audit route serves it, the products, and the studio's part. With
    keeping on, a frame keeping has a plan for (_keep_plan) shows that plan's boxes, lost spots, kept marks and check
    (keep_store.studio_part); any other frame is served as with keeping off. A frame that is not waiting (done or
    skipped) carries `version` (_answers_version), which a save of it sends back."""
    view = _labeller_view(audit, masters, s3)
    boxes, prefill = _studio_boxes(audit, view)
    keeping, lost_on = _keep_switches()
    plan, frames, rows = _keep_plan(ddb, audit, masters, lost_on) if keeping else (None, [], None)
    view["products"] = _studio_products(masters)
    view["studio"] = {
        "keeping": keeping,
        "boxes": boxes,
        "lost": [],
        "marks": [],
        "check": None,
        "day": _studio_day(_strip_rows(ddb, audit, rows), audit, user),
        "prefill": prefill,
    }
    if keep_store.resolved(audit):
        view["studio"]["version"] = _answers_version(audit)
    if plan is not None:  # a planned frame is pending and untouched: nothing to prefill
        view["studio"].update(keep_store.studio_part(plan, frames), prefill=[])
    return view


def _studio_verdicts(
    audit: dict[str, Any],
    boxes: list[dict],
    answers: list[dict],
    catalog: set[str],
    look: blind_labels.LookAlikes,
    standing: dict[Any, dict] | None = None,
) -> tuple[list[dict], list[str]]:
    """(the verdicts a studio save stores, in box order; what is wrong with the answers). Each answer becomes the
    verdict a browser showing its box would send (keep.browser_verdict: a box shown without its name is a "?" box or
    a hidden look-alike, as serve_boxes decides) and is stored as the audit route stores it (normalise_answers). A box
    the studio kept (`boxes`) and the body leaves alone keeps its stored verdict, or with `standing` (box id -> verdict:
    the answers keeping fills in) the verdict given there. Refused: a box asked and not answered, a product not in the
    catalogue, "not goods" on any box but one drawn without a name."""
    stored = json.loads(audit.get("ai_boxes_json") or "[]")
    by_id = {b["box_id"]: b for b in stored}
    kept = {b["box_id"] for b in boxes if b["state"] == "kept"}
    errors: list[str] = []
    seen: set = set()
    sent: list[dict] = []
    for item in answers:
        box_id, answer = item.get("box_id"), item.get("answer")
        box = by_id.get(box_id) if isinstance(box_id, int) else None
        if box is None:
            errors.append(f"box {box_id} is not in this frame")
            continue
        if box_id in seen:
            errors.append(f"box {box_id} has more than one answer")
            continue
        seen.add(box_id)
        if not isinstance(answer, str) or not answer:
            errors.append(f"box {box_id} has no answer")
        elif keep.is_product(answer) and answer not in catalog:
            errors.append(f"box {box_id}: unknown product {answer!r}")
        elif answer == keep.NOT_GOODS and (box.get("sku_id") is not None or box.get("needs_flavour")):
            errors.append(f"box {box_id} cannot be not goods: only a box drawn without a name can")
        else:
            nameless = bool(box.get("needs_flavour")) or look.hidden(box.get("sku_id"))
            sent.append(keep.browser_verdict(box, answer, nameless))
    errors += [f"box {b['box_id']} has no answer" for b in stored if b["box_id"] not in seen | kept]
    answered = {v["box_id"]: v for v in blind_labels.normalise_answers(stored, sent, look)}
    if standing is None:  # the verdict stored on the row (the machine's, on a review or comparison frame)
        standing = {v.get("box_id"): v for v in json.loads(audit.get("verdicts_json") or "[]")}
    stays = answered.keys() | kept
    verdicts = [answered.get(b["box_id"]) or standing[b["box_id"]] for b in stored if b["box_id"] in stays]
    return verdicts, errors


def _handle_label_frame_get(audit_id: str, event: dict[str, Any], user: dict[str, Any], s3, ddb) -> dict[str, Any]:
    audit = _find_my_audit(ddb, audit_id, user)
    if not audit:
        return _json_response(404, {"error": "NOT_FOUND", "audit_id": audit_id}, event)
    return _json_response(200, _studio_view(audit, _scan_all(ddb.Table(SKU_MASTER_TABLE)), user, s3, ddb), event)


def _planned_save(
    audit: dict[str, Any], body: dict[str, Any], plan: keep.FramePlan, masters: list[dict[str, Any]], look
) -> tuple[int, dict[str, Any]]:
    """A person's save of a frame keeping has a plan for (the plan read from the table now): (200, {"verdicts",
    "missed", "extra"} to store) or the refusal. 409 PLAN_CHANGED, nothing stored, when the body does not cover the
    plan: it was made for another one. 400 INVALID_ANSWERS for a wrong answer, lost result, check or mark. An answer
    the person gave (to an asked box, or again to a kept one) is stored as today, without `kept_from`; every kept box
    the body leaves alone gets its kept answer as the system's close stores it (keep_store.kept_verdict)."""
    answers, missed, lost, check = body["answers"], body["missed"], body["lost"], body.get("check")
    if not all(isinstance(item, dict) and isinstance(item.get("lost_id"), str) for item in lost):
        return 400, {"error": "INVALID_ANSWERS", "message": "each lost result must be an object with its lost_id"}
    gaps = keep_store.plan_changed(plan, answers, lost)
    if gaps:
        message = "the frame's questions changed since it was opened: " + "; ".join(gaps)
        return 409, {"error": "PLAN_CHANGED", "message": message}
    stored = json.loads(audit.get("ai_boxes_json") or "[]")
    catalog = set(_choices_of(masters))
    states = [{"box_id": b.box_id, "state": b.state} for b in plan.boxes]
    kept = keep_store.kept_verdicts(stored, plan, look)
    verdicts, errors = _studio_verdicts(audit, states, answers, catalog, look, kept)
    errors += keep_store.body_errors(lost, check, catalog)
    if errors:  # the missed points still say what is wrong with them
        errors += _labels_errors([], [], missed, masters, look)
    else:
        errors = _labels_errors(stored, verdicts, missed, masters, look)
    if errors:
        return 400, {"error": "INVALID_ANSWERS", "message": "; ".join(errors)}
    given = {item["box_id"]: item["answer"] for item in answers}
    marks = keep_store.saved_marks(plan, _clean_missed(missed, look), lost)
    return 200, {"verdicts": verdicts, "missed": marks, "extra": keep_store.save_fields(plan, given, lost, check)}


def _resaved(
    audit: dict[str, Any], answers: list[dict], verdicts: list[dict], marks: list[dict]
) -> tuple[list[dict], list[dict], list[tuple[str, str]], list]:
    """A person's save of a frame already done (a person's, or one the system closed), its answers checked: (the
    verdicts and marks to store, the corrected sources, the moved marks). What the person left alone of what was kept
    stays kept, `kept_from` included (keep_store.resaved_verdicts, resaved_marks); the rest is theirs. The corrected
    sources are (source, new answer) of each answer given on this frame that they changed (keep_store.corrected_sources),
    the moved marks (x, y, the product there now or None) each mark they had placed on it that they removed or named
    another product (keep_store.corrected_marks): what was kept from them follows. A check sheet gives nothing, so it
    has neither."""
    boxes = json.loads(audit.get("ai_boxes_json") or "[]")
    stored = json.loads(audit.get("verdicts_json") or "[]")
    stored_marks = json.loads(audit.get("missed_json") or "[]")
    given = {item["box_id"]: item["answer"] for item in answers}
    sheet = label_checks.is_sheet(audit)
    corrected = [] if sheet else keep_store.corrected_sources(audit["audit_id"], boxes, stored, given)
    moved = [] if sheet else keep_store.corrected_marks(stored_marks, marks)
    return (
        keep_store.resaved_verdicts(boxes, stored, given, verdicts),
        keep_store.resaved_marks(stored_marks, marks),
        corrected,
        moved,
    )


def _row_now(ddb, audit: dict[str, Any]) -> dict[str, Any] | None:
    """The frame's row read again by its key, strongly consistent (None when it is gone): found by a scan, which may
    return a row as it was before a save made just now, it is this read that a save decides on (M3)."""
    key = {"store_id": audit["store_id"], "audit_id": audit["audit_id"]}
    item = ddb.Table(AUDITS_TABLE).get_item(Key=key, ConsistentRead=True).get("Item")
    return from_dynamodb(item) if item else None


def _handle_label_frame_put(audit_id: str, event: dict[str, Any], user: dict[str, Any], s3, ddb) -> dict[str, Any]:
    """Saves a person's answers ({"answers": [{"box_id", "answer"}], "lost", "missed", "check", "version"}) in the shape
    the audit route saves verdicts in, the missed cans checked; answers {"saved": the GET view, "closed", "next"}. The
    frame's row is read again by its key, strongly consistent, and that row decides everything (_row_now). A frame
    that is not waiting (done or skipped) is saved only while its stored answers are those of the `version` the body
    sends back (the one its GET served): otherwise 409 FRAME_CHANGED, nothing stored (someone changed them, or a
    corrected source moved a kept answer, while it was open). A body without `version` is saved as before: the old
    website never calls this route, and a frame that was waiting when opened had none. With keeping on, a frame keeping
    has a plan for is saved under that plan (_planned_save). A frame already done (a person's, or one the system
    closed) is answered in full, as the studio asks it (with keeping on, a body that does not answer every box, or that
    gives a lost result, was made for an older state of the frame: 409 PLAN_CHANGED, nothing stored), keeps as kept
    what the person left alone of what was kept (_resaved), and becomes theirs; what was kept from each answer and mark
    of the frame the person changed then follows it (keep_store.follow), with keeping on or off. With keeping on, after
    the save of an hourly frame its day is walked: `closed` are the frames the system closed, `next` the first hourly
    frame after this one still waiting (null when none). The kept answers follow before the walk, so it closes nothing
    with an answer just changed. With keeping off nothing is planned, closed or walked, and the day is read only to
    follow a changed answer or mark."""
    found = _find_my_audit(ddb, audit_id, user)
    audit = _row_now(ddb, found) if found else None
    if not audit:
        return _json_response(404, {"error": "NOT_FOUND", "audit_id": audit_id}, event)
    body = _parse_body(event)
    answers, missed, lost = body.get("answers"), body.get("missed"), body.get("lost", [])
    if not all(isinstance(part, list) for part in (answers, missed, lost)) or not all(
        isinstance(item, dict) for item in answers + missed
    ):
        message = "answers, lost and missed must be lists; each answer and each missed point an object"
        return _json_response(400, {"error": "INVALID_ANSWERS", "message": message}, event)
    version = body.get("version")
    if keep_store.resolved(audit) and version is not None and version != _answers_version(audit):
        message = "the frame's answers changed since it was opened"
        return _json_response(409, {"error": "FRAME_CHANGED", "message": message}, event)
    masters = _scan_all(ddb.Table(SKU_MASTER_TABLE))
    look = _look_alikes(masters)
    keeping, lost_on = _keep_switches()
    plan = _keep_plan(ddb, audit, masters, lost_on)[0] if keeping else None
    corrected: list[tuple[str, str]] = []
    moved: list = []
    if plan is not None:
        status, out = _planned_save(audit, {**body, "lost": lost}, plan, masters, look)
        if status != 200:
            return _json_response(status, out, event)
        saved = _store_labels(ddb, audit, user, out["verdicts"], out["missed"], out["extra"])
    else:
        stored = json.loads(audit.get("ai_boxes_json") or "[]")
        done = audit.get("status") == "done"
        gaps = keep_store.resave_gaps(stored, answers, lost) if keeping and done else []
        if gaps:
            message = "the frame's questions changed since it was opened: " + "; ".join(gaps)
            return _json_response(409, {"error": "PLAN_CHANGED", "message": message}, event)
        boxes, _ = _studio_boxes(audit, _audit_view(audit, look))
        verdicts, errors = _studio_verdicts(audit, boxes, answers, set(_choices_of(masters)), look)
        if lost:
            errors.append("no lost spot is asked on this frame")
        if errors:  # the missed points still say what is wrong with them
            errors += _labels_errors([], [], missed, masters, look)
        else:
            errors = _labels_errors(stored, verdicts, missed, masters, look)
        if errors:
            return _json_response(400, {"error": "INVALID_ANSWERS", "message": "; ".join(errors)}, event)
        marks = _clean_missed(missed, look)
        if done:
            verdicts, marks, corrected, moved = _resaved(audit, answers, verdicts, marks)
        saved = _store_labels(ddb, audit, user, verdicts, marks)
    closed, following = [], None  # keeping off, or a frame that is not hourly: nothing is walked
    if corrected or moved:  # saved, not yet followed: should the request die here, this says what to re-derive
        places = {"marks": [[x, y] for x, y, _ in moved]} if moved else {}
        print(json.dumps({"keep_corrected": audit_id, "sources": [source for source, _ in corrected], **places}))
    if keeping and keep_store.is_hourly(saved):
        closed, frames = _walk_day(ddb, *_day_of(saved), masters, lost_on, audit_id, corrected, moved)
        following = keep_store.next_waiting(frames, audit_id)
    elif corrected or moved:  # keeping off, or a review or comparison frame: what was kept from it follows; no walk
        _day_following(ddb, *_day_of(saved), masters, audit_id, corrected, moved)
    out = {"saved": _studio_view(saved, masters, user, s3, ddb), "closed": closed, "next": following}
    return _json_response(200, out, event)


LABEL_HOME_DAYS = label_home.DAYS


def _handle_label_home(event: dict[str, Any], user: dict[str, Any], ddb) -> dict[str, Any]:
    """GET /label/home: the opening page's worklist of one camera (`camera_id`, else the first one with an audit) and
    what the user's answers did in the last days. A review or comparison frame asks the boxes its studio view asks;
    with keeping off every other pending frame asks all its boxes. With keeping on, the frames the system can close
    (every camera's) are closed first and the audits read again, and the ESTIMATE_DAYS newest job days of the camera
    get the exact estimate (keep_store.estimate_day); an older day costs every box and says "about" (Ruling R37). The
    SKU Master and the switches are read once; of the camera's rows only those the page reads are parsed: the waiting
    ones and those labelled in its last LABEL_HOME_DAYS days."""
    keeping, lost_on = _keep_switches()
    read: dict[str, Any] = {}

    def masters() -> list[dict[str, Any]]:  # the SKU Master, read at most once in this request
        if "masters" not in read:
            read["masters"] = _scan_all(ddb.Table(SKU_MASTER_TABLE))
        return read["masters"]

    def look() -> blind_labels.LookAlikes:
        if "look" not in read:
            read["look"] = _look_alikes(masters())
        return read["look"]

    audits = [a for a in _scan_all(ddb.Table(AUDITS_TABLE)) if _in_my_queue(a, user)]
    closed, walked = _walk_waiting_days(ddb, audits, masters, (keeping, lost_on))
    if closed:
        audits = [a for a in _scan_all(ddb.Table(AUDITS_TABLE)) if _in_my_queue(a, user)]
    cameras = sorted({a["camera_id"] for a in audits if a.get("camera_id")})
    camera_id = (event.get("queryStringParameters") or {}).get("camera_id") or (cameras[0] if cameras else None)
    mine = [a for a in audits if a.get("camera_id") == camera_id] if camera_id else []
    state = {}
    if camera_id:
        key = {"camera_id": camera_id, "version_id": model_versions.STATE_ID}
        state = from_dynamodb(ddb.Table(MODEL_VERSIONS_TABLE).get_item(Key=key).get("Item")) or {}
    training = state.get("training") or {}
    raw = {a["audit_id"]: a for a in mine}

    def asks_of(frame: dict[str, Any]) -> int:
        item = raw[frame["audit_id"]]
        boxes, _ = _studio_boxes(item, _audit_view(item, look()))
        return sum(1 for b in boxes if b["state"] == "ask")

    def every_box(job_frames: list[dict[str, Any]], about: bool = False) -> dict[str, Any]:  # each box an ask
        boxes = sum(len(f["ai_boxes"]) for f in job_frames)
        return {"boxes": boxes, "kept": 0, "closed": 0, "asks": boxes, "about": about}

    def older(job_frames: list[dict[str, Any]]) -> dict[str, Any]:  # a day older than the newest few: not replanned
        return every_box(job_frames, about=True)

    def added(one: dict[str, Any], other: dict[str, Any]) -> dict[str, Any]:
        return {k: (one[k] or other[k]) if k == "about" else one[k] + other[k] for k in one}

    def estimate(job_frames: list[dict[str, Any]]) -> dict[str, Any]:
        """With keeping on, what a job will cost: its camera-day walked as the real walk will (keep_store.estimate_day),
        plus every box of its check sheets (they neither give nor receive kept answers) and of a frame its day did not
        read. A job whose day was not walked, and keeping off: every box."""
        total = every_box([f for f in job_frames if not keep_store.is_hourly(f)])
        by_day: dict[tuple[str, str, str], list[dict[str, Any]]] = {}
        for f in job_frames:
            if keep_store.is_hourly(f):
                by_day.setdefault(_day_of(raw[f["audit_id"]]), []).append(f)
        for key, group in by_day.items():
            day_frames = walked.get(key)
            seen = {f["audit_id"] for f in day_frames or []}
            total = added(total, every_box([f for f in group if f["audit_id"] not in seen]))
            if day_frames is not None:
                catalog = set(_choices_of(masters()))
                total = added(total, keep_store.estimate_day(day_frames, catalog, look(), LABEL_RULE, lost_on=lost_on))
        return total

    since = (datetime.now(ICT) - timedelta(days=LABEL_HOME_DAYS)).isoformat(timespec="seconds")
    frames = []
    for a in mine:
        if a.get("status") != "pending" and str(a.get("labeled_at") or "") < since:
            continue  # neither waiting nor labelled in the page's days: nothing on the page reads it (M9)
        whole = _whole_audit(a)
        whole["checks_json"] = a.get("checks_json")
        frames.append(whole)
    body = {
        "camera_id": camera_id,
        "cameras": cameras,
        "keeping": keeping,
        "jobs": label_home.jobs(frames, training, estimate, asks_of, user["email"], older=older if keeping else None),
        "did": label_home.did(frames, user["email"], training, since),
    }
    return _json_response(200, body, event)


_KEY_FIELDS = ("answer_key", "answer_key_by", "answer_key_at", "key_verdicts_json", "key_missed_json")


def _handle_model_answer_key(audit_id: str, event: dict[str, Any], user: dict[str, Any], ddb) -> dict[str, Any]:
    """A team admin vouches for a labelled frame's answers ({"on": true}) or takes that back ({"on": false}). The
    key keeps a copy of the answers as they are now: labelling the frame again later does not move the key."""
    denied = _require_groups(user, ADMIN_GROUPS, event)
    if denied:
        return denied
    audit = _find_my_audit(ddb, audit_id, user)
    if not audit:
        return _json_response(404, {"error": "NOT_FOUND", "audit_id": audit_id}, event)
    on = _parse_body(event).get("on")
    if not isinstance(on, bool):
        return _json_response(400, {"error": "INVALID_BODY", "message": "on must be true or false"}, event)
    if on:
        reason = label_checks.can_be_key(audit)
        if reason:
            return _json_response(400, {"error": "NOT_A_KEY_FRAME", "message": reason}, event)
        _set_audit(
            ddb,
            audit,
            {
                "answer_key": True,
                "answer_key_by": user["email"],
                "answer_key_at": datetime.now(ICT).isoformat(timespec="seconds"),
                "key_verdicts_json": audit.get("verdicts_json") or "[]",
                "key_missed_json": audit.get("missed_json") or "[]",
            },
        )
    else:
        ddb.Table(AUDITS_TABLE).update_item(
            Key={"store_id": audit["store_id"], "audit_id": audit["audit_id"]},
            UpdateExpression="REMOVE " + ", ".join(_KEY_FIELDS),
        )
    return _json_response(200, {"audit_id": audit_id, "answer_key": on}, event)


def _given(answers_json: str | None) -> int:
    """How many of the stored answers (verdicts or marks) a person gave: those kept from an earlier one are not."""
    return sum(1 for x in json.loads(answers_json or "[]") if not x.get("kept_from"))


def _label_tally(audits: list[dict[str, Any]]) -> dict[str, int]:
    """Frames a person saved, and the answers they gave on them (a kept answer is not theirs)."""
    return {
        "frames": len(audits),
        "boxes": sum(_given(a.get("verdicts_json")) for a in audits),
        "missed": sum(_given(a.get("missed_json")) for a in audits),
    }


def _live_version_with_labels(ddb, camera_ids: list[str]) -> dict[str, Any] | None:
    """The live release of one of these cameras that was trained with people's labels (its row carries
    label_frames, written by the training run), or None: no live release has used a label yet."""
    if not MODEL_VERSIONS_TABLE:
        return None
    table = ddb.Table(MODEL_VERSIONS_TABLE)
    for camera_id in camera_ids:
        state = table.get_item(Key={"camera_id": camera_id, "version_id": model_versions.STATE_ID}).get("Item") or {}
        if not state.get("live"):
            continue
        row = from_dynamodb(table.get_item(Key={"camera_id": camera_id, "version_id": state["live"]}).get("Item"))
        if row and row.get("label_frames"):
            return {
                "version_id": row["version_id"],
                "live_since": row.get("decided_at") or row.get("created_at"),
                "label_frames": row["label_frames"],
            }
    return None


def _handle_model_my_labels(event: dict[str, Any], user: dict[str, Any], ddb) -> dict[str, Any]:
    """What the signed-in labeller has labelled, and whether a live release was trained with people's labels
    (operations-loop design 5.4: a labeller sees where their labels are). teaching counts training, review and
    comparison frames; scoring frames only measure the model and are never used to train it. Check sheets are not
    counted: they are not labels of the store's frames."""
    mine = [
        a
        for a in _scan_all(ddb.Table(AUDITS_TABLE))
        if a.get("status") == "done"
        and a.get("labeled_by") == user["email"]
        and a.get("labeled_by") != keep.KEPT_BY  # the system is not a labeller
        and not label_checks.is_sheet(a)
    ]
    teaching = [a for a in mine if _purpose(a) in ("training", "review", "compare")]
    cameras = sorted({a["camera_id"] for a in teaching if a.get("camera_id")})
    return _json_response(
        200,
        {
            "teaching": _label_tally(teaching),
            "scoring": _label_tally([a for a in mine if _is_scoring(a)]),
            "in_live_version": _live_version_with_labels(ddb, cameras),
        },
        event,
    )


def _handle_model_labellers(event: dict[str, Any], user: dict[str, Any], ddb) -> dict[str, Any]:
    """For team admins only: each labeller's agreement with the answer keys on the check sheets they answered, by
    week, and the answer keys there are with how many sheets each has had. A sheet whose frame is no longer a key
    is left out: nobody vouches for those answers any more."""
    denied = _require_groups(user, ADMIN_GROUPS, event)
    if denied:
        return denied
    audits = _scan_all(ddb.Table(AUDITS_TABLE))
    keys = {a["audit_id"]: a for a in audits if a.get("answer_key") is True and not label_checks.is_sheet(a)}
    sheets = [a for a in audits if label_checks.is_sheet(a) and a.get("check_of") in keys]
    pairs = [
        (
            {
                "key_verdicts": json.loads(keys[s["check_of"]].get("key_verdicts_json") or "[]"),
                "key_missed": json.loads(keys[s["check_of"]].get("key_missed_json") or "[]"),
            },
            _whole_audit(s),
        )
        for s in sheets
        if s.get("status") == "done"
    ]
    key_rows = [
        {
            "audit_id": k["audit_id"],
            "capture_timestamp": k.get("capture_timestamp"),
            "answer_key_by": k.get("answer_key_by"),
            "answer_key_at": k.get("answer_key_at"),
            "sheets_done": sum(1 for s in sheets if s["check_of"] == k["audit_id"] and s.get("status") == "done"),
            "sheets_pending": sum(1 for s in sheets if s["check_of"] == k["audit_id"] and s.get("status") == "pending"),
        }
        for k in sorted(keys.values(), key=lambda k: str(k.get("answer_key_at", "")), reverse=True)
    ]
    return _json_response(
        200,
        {
            "rows": label_agreement.weekly(pairs),
            "keys": key_rows,
            "check_every": label_checks.CHECK_EVERY,
            # labellers whose checks have stopped: no key is left that they did not label, mark or get already
            "without_key": label_checks.without_key(audits),
        },
        event,
    )


def _handle_model_audit_skip(audit_id: str, event: dict[str, Any], user: dict[str, Any], ddb) -> dict[str, Any]:
    """Skips a frame with a reason; answers the frame as the audit route serves it. With keeping on, the day of a
    skipped hourly frame is walked (the frames behind it may close now) and the answer also says what a save says:
    `closed`, the frames the system closed, and `next`, the first hourly frame after this one still waiting (null when
    none); otherwise the answer is the frame alone, as before."""
    audit = _find_my_audit(ddb, audit_id, user)
    if not audit:
        return _json_response(404, {"error": "NOT_FOUND", "audit_id": audit_id}, event)
    body = _parse_body(event)
    if body.get("reason") not in SKIP_REASONS:
        return _json_response(
            400, {"error": "INVALID_REASON", "message": f"reason must be one of {list(SKIP_REASONS)}"}, event
        )
    saved = _set_audit(
        ddb,
        audit,
        {
            "status": "skipped",
            "skip_reason": body["reason"],
            "skip_note": str(body.get("note") or "")[:500],
            "labeled_by": user["email"],
            "labeled_at": datetime.now(ICT).isoformat(timespec="seconds"),
        },
        remove=("keep_closed",),  # a person's skip: the row no longer says the system closed it
    )
    masters = _scan_all(ddb.Table(SKU_MASTER_TABLE))
    keeping, lost_on = _keep_switches()
    out = _audit_view(saved, _look_alikes(masters))
    if keeping and keep_store.is_hourly(saved):  # the frames behind it may close now
        closed, frames = _walk_day(ddb, *_day_of(saved), masters, lost_on)
        out = {**out, "closed": closed, "next": keep_store.next_waiting(frames, audit_id)}
    return _json_response(200, out, event)


def _hour_within_days(hour: str, days: int) -> bool:
    if days <= 0:
        return True
    try:
        start = datetime.strptime(hour, "%Y%m%d-%H").replace(tzinfo=ICT)
    except ValueError:
        return False
    return start >= datetime.now(ICT) - timedelta(days=days)


def _expected_labels(ddb, store_ids: set[str], label_of: dict[str, str]) -> dict[str, set[str]]:
    """Per store, the model labels of the SKUs it must carry: its saved shelf plan, else the suggestion, as the
    Dashboard counts them. Kept apart, so that a frame is never held to another store's SKUs. A suggestion that cannot
    be read gives none: the Model page must still answer."""
    plans: dict[str, set[str]] = {}
    for store_id in sorted(store_ids):
        names = list((_store_item(ddb, store_id) or {}).get("expected_skus") or [])
        if not names and SHELF_TABLE:
            try:
                names = [s["sku_id"] for s in _suggested_skus(ddb, store_id)]
            except ClientError as exc:
                print(json.dumps({"model_summary_plan_failed": store_id, "error": repr(exc)}))
        plans[store_id] = {label_of.get(name, name) for name in names}
    return plans


def _checks_of(ddb, audits: list[dict[str, Any]]) -> dict[tuple[str, str], dict[str, Any]]:
    """The check# items of the audits' 5-minute buckets, by (store_id, key): one Query per store over the range of
    its audits' buckets (the Lambda role may Query the shelf table, not BatchGetItem), projected to the fields the
    comparison reads. A store whose checks cannot be read has none: the Model page still answers."""
    wanted: dict[str, set[str]] = defaultdict(set)
    for a in audits:
        wanted[a["store_id"]].add(f"check#{shelf.bucket_of(a['capture_timestamp'])}")
    if not SHELF_TABLE:
        return {}
    names = {"#k": "key", "#c": "counts", "#m": "measurable", "#cam": "cameras"}
    found: dict[tuple[str, str], dict[str, Any]] = {}
    for store_id, keys in sorted(wanted.items()):
        cond = Key("store_id").eq(store_id) & Key("key").between(min(keys), max(keys))
        try:
            items = _query_all(
                ddb.Table(SHELF_TABLE),
                KeyConditionExpression=cond,
                ProjectionExpression=", ".join(names),
                ExpressionAttributeNames=names,
            )
        except ClientError as exc:
            print(json.dumps({"model_summary_checks_failed": store_id, "error": repr(exc)}))
            continue
        found.update({(store_id, item["key"]): item for item in items if item["key"] in keys})
    return found


def _check_pairs(
    audits: list[dict[str, Any]], checks: dict[tuple[str, str], dict[str, Any]], label_of: dict[str, str]
) -> list[tuple[dict[str, Any], dict[str, int]]]:
    """Each audit with the counts, by model label, of the check that holds it. Left out: no check, a check that was
    not measurable (an old item without the field was), and a check counted from other cameras too (a store-wide sum
    is not one frame's truth)."""
    pairs = []
    for a in audits:
        check = checks.get((a["store_id"], f"check#{shelf.bucket_of(a['capture_timestamp'])}"))
        if not check or check.get("measurable", True) is False:
            continue
        if (check.get("cameras") or [a.get("camera_id")]) != [a.get("camera_id")]:
            continue
        counts: dict[str, int] = defaultdict(int)
        for name, units in (check.get("counts") or {}).items():
            counts[label_of.get(name, name)] += int(units)
        pairs.append((a, dict(counts)))
    return pairs


def _against_the_shelf(
    ddb, audits: list[dict[str, Any]]
) -> tuple[dict[str, set[str]], list[tuple[dict, dict[str, int]]]]:
    """Per store, the model labels it must carry, and the audits paired with their 5-minute checks."""
    label_of = {name: label for label, name in sorted(_sku_choices(ddb).items())}
    plans = _expected_labels(ddb, {a["store_id"] for a in audits}, label_of)
    return plans, _check_pairs(audits, _checks_of(ddb, audits), label_of)


def _handle_model_summary(event: dict[str, Any], ddb) -> dict[str, Any]:
    params = event.get("queryStringParameters") or {}
    days = int(params.get("days") or 7)
    version = params.get("model_version") or "all"
    scoring = [
        a
        for a in _scan_all(ddb.Table(AUDITS_TABLE))
        if _is_scoring(a) and _within_days(str(a.get("capture_timestamp", "")), days)
    ]
    done = [a for a in scoring if a.get("status") == "done"]
    latest: dict[str, str] = {}
    for a in done:
        v = a.get("model_version") or "unknown"
        latest[v] = max(latest.get(v, ""), str(a.get("capture_timestamp", "")))
    in_version = [a for a in scoring if version == "all" or (a.get("model_version") or "unknown") == version]
    chosen = [_scored_view(a) for a in in_version if a.get("status") == "done"]
    health = [h for h in _scan_all(ddb.Table(MODEL_HEALTH_TABLE)) if _hour_within_days(str(h.get("hour", "")), days)]
    processing = [
        float(h["processing_ms_median"])
        for h in health
        if "processing_ms_median" in h
        for _ in range(int(h.get("captures", 0)))
    ]
    old_rule_frames = sum(1 for a in done if _before_current_rule(a))
    plans, pairs = _against_the_shelf(ddb, chosen)  # each frame is held to its own store's plan
    masters = _scan_all(ddb.Table(SKU_MASTER_TABLE))
    look = _look_alikes(masters)
    result = summarize(chosen, processing, plans)
    result["missed_flavour_not_visible"] = [
        {**entry, "name": blind_labels.group_name(look, entry["look_alikes"])}
        for entry in result["missed_flavour_not_visible"]
    ]
    return _json_response(
        200,
        {
            **result,
            "check_level": check_level(pairs, plans),
            "display_check": display_agreement(in_version),
            "old_rule_frames": old_rule_frames,
            "model_versions": sorted(latest, key=lambda v: latest[v], reverse=True),
            "range": {"days": days, "model_version": version},
            # model label -> product name, also for labels whose own row no longer shows in the product list
            "sku_names": _choices_of(masters),
        },
        event,
    )


def _handle_model_health(event: dict[str, Any], ddb) -> dict[str, Any]:
    params = event.get("queryStringParameters") or {}
    days = int(params.get("days") or 7)
    items = sorted(
        (h for h in _scan_all(ddb.Table(MODEL_HEALTH_TABLE)) if _hour_within_days(str(h.get("hour", "")), days)),
        key=lambda h: (str(h.get("hour", "")), str(h.get("camera_id", ""))),
    )
    return _json_response(200, {"items": items}, event)


def _run_audits(ddb, camera_id: str, version: dict[str, Any]) -> list[dict[str, Any]]:
    """The scoring and comparison frames of one camera from the day a release's parallel run started, read by
    key (ids are AUD-/CMP-<camera>-<YYYYMMDD>-…). The audits table keeps every frame for good and this is asked
    for by every open Model page, so it is never scanned here."""
    newest = (
        ddb.Table(CAPTURES_TABLE)
        .query(KeyConditionExpression=Key("camera_id").eq(camera_id), ScanIndexForward=False, Limit=1)
        .get("Items", [])
    )
    if not newest:
        return []
    store = Key("store_id").eq(newest[0]["store_id"])
    since = str(version.get("parallel_started_at") or version.get("created_at") or "")[:10].replace("-", "")
    table = ddb.Table(AUDITS_TABLE)
    items: list[dict[str, Any]] = []
    for kind in ("AUD", "CMP"):
        low, high = f"{kind}-{camera_id}-{since}", f"{kind}-{camera_id}-~"
        items.extend(_query_all(table, KeyConditionExpression=store & Key("audit_id").between(low, high)))
    return items


def _candidate_report(ddb, camera_id: str, version: dict[str, Any]) -> dict[str, Any]:
    """How a candidate stands against the live release, from the frames people have labelled that show both."""
    version_id = version["version_id"]
    audits = [
        _whole_audit(a)
        for a in _run_audits(ddb, camera_id, version)
        if a.get("candidate_version") == version_id and a.get("camera_id") == camera_id
    ]
    counted = compare.tally(audits, version_id)
    criteria = version.get("criteria")
    return {
        "version": version_id,
        "status": version.get("status"),
        "tally": counted,
        "verdict": compare.verdict(counted, criteria),
        "criteria": criteria,
    }


def _handle_model_versions(event: dict[str, Any], ddb) -> dict[str, Any]:
    """Per camera: the live release, the one before it, the candidate and how its parallel run stands, the request
    in hand, and every release there has been (newest first). No box and no frame is in this answer."""
    wanted = (event.get("queryStringParameters") or {}).get("camera_id")
    by_camera: dict[str, dict[str, dict[str, Any]]] = defaultdict(dict)
    for row in _scan_all(ddb.Table(MODEL_VERSIONS_TABLE)):
        by_camera[row["camera_id"]][row["version_id"]] = row
    cameras = []
    for camera_id in sorted(by_camera):
        if wanted and camera_id != wanted:
            continue
        rows = by_camera[camera_id]
        state = {k: v for k, v in rows.get(model_versions.STATE_ID, {}).items() if k not in ("camera_id", "version_id")}
        versions = sorted(
            (r for version_id, r in rows.items() if version_id != model_versions.STATE_ID),
            key=lambda r: (str(r.get("created_at", "")), r["version_id"]),
            reverse=True,
        )
        candidate = rows.get(state.get("candidate") or "")
        cameras.append(
            {
                "camera_id": camera_id,
                "state": state,
                "versions": versions,
                "candidate": _candidate_report(ddb, camera_id, candidate) if candidate else None,
            }
        )
    return _json_response(200, {"cameras": cameras}, event)


def _handle_model_version_request(event: dict[str, Any], user: dict[str, Any], ddb) -> dict[str, Any]:
    """A team admin asks for a candidate to be put live or discarded, or for a roll-back. The request is written on
    the camera's state row; the job runner on the counting machine carries it out and writes last_result. Whether
    it may be asked is model_versions.can's call, and one request is in hand at a time."""
    denied = _require_groups(user, ADMIN_GROUPS, event)
    if denied:
        return denied
    body = _parse_body(event)
    camera_id, action, version_id = body.get("camera_id"), body.get("action"), body.get("version_id")
    if action not in model_versions.ACTIONS:
        return _json_response(400, {"error": "UNKNOWN_ACTION", "message": f"Unknown action: {action}."}, event)
    table = ddb.Table(MODEL_VERSIONS_TABLE)
    key = {"camera_id": str(camera_id or ""), "version_id": model_versions.STATE_ID}
    state = from_dynamodb(table.get_item(Key=key).get("Item")) if camera_id else None
    if not state:
        return _json_response(404, {"error": "NOT_FOUND", "message": "No model versions for this camera."}, event)
    version, verdict_state = None, None
    if action != "rollback":
        found = table.get_item(Key={"camera_id": camera_id, "version_id": str(version_id or "")}) if version_id else {}
        version = from_dynamodb(found.get("Item"))
        if not version:
            return _json_response(404, {"error": "NOT_FOUND", "message": "No such version on this camera."}, event)
        if action == "put_live":
            verdict_state = _candidate_report(ddb, camera_id, version)["verdict"]["state"]
    reason = model_versions.can(action, state, version, verdict_state)
    if reason:
        return _json_response(409, {"error": "NOT_ALLOWED", "message": reason}, event)
    now = datetime.now(ICT)
    request = {
        "id": f"REQ-{now.strftime('%Y%m%d%H%M%S')}-{uuid.uuid4().hex[:6]}",
        "action": action,
        **({"version_id": version_id} if action != "rollback" else {}),
        "by": user["email"],
        "at": now.isoformat(timespec="seconds"),
    }
    try:
        table.update_item(
            Key=key,
            UpdateExpression="SET #r = :r",
            # no request yet, or the runner has answered the one that is there
            ConditionExpression="attribute_not_exists(#r) OR attribute_type(#r, :null) OR #l.#rid = #r.#id",
            ExpressionAttributeNames={"#r": "request", "#l": "last_result", "#rid": "request_id", "#id": "id"},
            ExpressionAttributeValues={":r": request, ":null": "NULL"},
        )
    except ClientError as exc:
        if exc.response.get("Error", {}).get("Code") != "ConditionalCheckFailedException":
            raise
        return _json_response(409, {"error": "NOT_ALLOWED", "message": "Another request is still running."}, event)
    return _json_response(202, {"request": request}, event)


def _route_model(method: str, route_path: str, event: dict[str, Any], user: dict[str, Any], s3, ddb):
    if method == "GET" and route_path == "/model/summary":
        return _handle_model_summary(event, ddb)
    if method == "GET" and route_path == "/model/health":
        return _handle_model_health(event, ddb)
    if method == "GET" and route_path == "/model/versions":
        return _handle_model_versions(event, ddb)
    if method == "POST" and route_path == "/model/versions/request":
        return _handle_model_version_request(event, user, ddb)
    if method == "GET" and route_path == "/model/labellers":
        return _handle_model_labellers(event, user, ddb)
    if method == "GET" and route_path == "/model/my-labels":
        return _handle_model_my_labels(event, user, ddb)
    parts = route_path.strip("/").split("/")  # model, audits, <id>, skip
    if parts[:2] == ["model", "audits"]:
        if len(parts) == 2 and method == "GET":
            return _handle_model_audits(event, user, ddb)
        if len(parts) == 3 and method == "GET":
            return _handle_model_audit_get(parts[2], event, user, s3, ddb)
        if len(parts) == 3 and method == "PUT":
            return _handle_model_audit_put(parts[2], event, user, ddb)
        if len(parts) == 4 and parts[3] == "answer-key" and method == "PUT":
            return _handle_model_answer_key(parts[2], event, user, ddb)
        if len(parts) == 4 and parts[3] == "skip" and method == "POST":
            return _handle_model_audit_skip(parts[2], event, user, ddb)
    return _json_response(404, {"error": "ROUTE_NOT_FOUND", "method": method, "path": route_path}, event)


def _route_label(method: str, route_path: str, event: dict[str, Any], user: dict[str, Any], s3, ddb):
    parts = route_path.strip("/").split("/")  # label, frames, <id> | label, home
    if parts == ["label", "home"] and method == "GET":
        return _handle_label_home(event, user, ddb)
    if len(parts) == 3 and parts[:2] == ["label", "frames"]:
        if method == "GET":
            return _handle_label_frame_get(parts[2], event, user, s3, ddb)
        if method == "PUT":
            return _handle_label_frame_put(parts[2], event, user, s3, ddb)
    return _json_response(404, {"error": "ROUTE_NOT_FOUND", "method": method, "path": route_path}, event)


def lambda_handler(event: dict[str, Any], _context: Any = None) -> dict[str, Any]:
    method = (event.get("httpMethod") or "GET").upper()
    path = event.get("path") or "/"
    # Strip optional stage prefix (/v1) if present
    if path.startswith("/v1/"):
        route_path = path[3:]
    elif path == "/v1":
        route_path = "/"
    else:
        route_path = path

    if method == "OPTIONS":
        return _json_response(204, "", event)

    # Public health endpoint
    if method == "GET" and route_path == "/health":
        return _json_response(
            200,
            {
                "status": "ok",
                "service": "milk-backend-api",
                "region": REGION,
                "flag_threshold": MILK_FLAG_THRESHOLD,
            },
            event,
        )

    user = _extract_user(event)

    # /me allows checking current Cognito group status (even if pending assignment)
    if method == "GET" and route_path == "/me":
        return _json_response(
            200,
            {
                "sub": user["sub"],
                "email": user["email"],
                "groups": user["groups"],
                "approved": bool(user["groups"]),
            },
            event,
        )

    # All other endpoints require an assigned Cognito group
    denied = _require_groups(user, VALID_GROUPS, event)
    if denied:
        return denied

    s3, ddb = _clients()

    try:
        if route_path.startswith(("/model/", "/label/")):  # the team's pages: the Model page and the label studio
            err = _require_groups(user, WRITE_CORRECTION_GROUPS, event)
            if err:
                return err
            route = _route_label if route_path.startswith("/label/") else _route_model
            return route(method, route_path, event, user, s3, ddb)

        if method == "GET" and route_path == "/products":
            return _handle_get_products(event, s3, ddb)

        if method == "GET" and route_path.startswith("/products/"):
            sku_param = route_path[len("/products/") :]
            return _handle_get_product_detail(sku_param, event, s3, ddb)

        if method == "GET" and route_path == "/stores":
            return _handle_get_stores(event, ddb)

        if route_path.startswith("/stores/") and route_path.endswith("/shelf-plan"):
            store_id = urllib.parse.unquote(route_path[len("/stores/") : -len("/shelf-plan")])
            if method == "GET":
                return _handle_get_shelf_plan(store_id, event, ddb)
            if method == "PUT":
                err = _require_groups(user, ADMIN_GROUPS, event)
                if err:
                    return err
                return _handle_put_shelf_plan(store_id, event, user, ddb)

        if method == "GET" and route_path == "/search":
            return _handle_search(event, ddb)

        if method == "GET" and route_path == "/review-queue":
            return _handle_review_queue(event, s3, ddb)

        if method == "POST" and route_path == "/corrections":
            err = _require_groups(user, WRITE_CORRECTION_GROUPS, event)
            if err:
                return err
            return _handle_post_correction(event, user, ddb)

        if method == "POST" and route_path == "/uploads":
            err = _require_groups(user, WRITE_CORRECTION_GROUPS, event)
            if err:
                return err
            return _handle_presigned_upload(event, user, s3)

        if method == "POST" and route_path == "/imports/sku-master":
            err = _require_groups(user, ADMIN_GROUPS, event)
            if err:
                return err
            return _handle_import_sku_master(event, ddb)

        if method == "POST" and route_path == "/imports/store-list":
            err = _require_groups(user, ADMIN_GROUPS, event)
            if err:
                return err
            return _handle_import_store_list(event, ddb)

        if method == "POST" and route_path == "/admin/seed":
            err = _require_groups(user, ADMIN_GROUPS, event)
            if err:
                return err
            return _handle_seed_initial_data(event, ddb)

        if method == "GET" and route_path == "/exports/cv-output.csv":
            return _handle_export_csv("cv-output", event, s3, ddb)

        if method == "GET" and route_path == "/exports/capture-log.csv":
            return _handle_export_csv("capture-log", event, s3, ddb)

        if method == "GET" and route_path == "/kpi":
            return _handle_kpi(event, ddb)

        if method == "GET" and route_path == "/reports/series":
            return _handle_reports_series(event, ddb)

        if method == "GET" and route_path == "/reports/trends":
            return _handle_reports_trends(event, ddb)

        if method == "GET" and route_path == "/shelf-events":
            return _handle_shelf_events(event, ddb)

        if method == "GET" and route_path == "/shelf-events/photos":
            return _handle_shelf_event_photos(event, s3, ddb)

        if method == "PUT" and route_path == "/shelf-events/verdict":
            err = _require_groups(user, WRITE_CORRECTION_GROUPS, event)
            if err:
                return err
            return _handle_put_shelf_event_verdict(event, user, ddb)

        if method == "GET" and route_path == "/settings":
            return _handle_get_settings(event, user, ddb)

        if method == "PUT" and route_path == "/settings":
            return _handle_put_settings(event, user, ddb)

        return _json_response(404, {"error": "ROUTE_NOT_FOUND", "method": method, "path": route_path}, event)

    except json.JSONDecodeError:
        return _json_response(400, {"error": "INVALID_JSON"}, event)
    except Exception as exc:  # noqa: BLE001
        return _json_response(500, {"error": "INTERNAL_ERROR", "detail": str(exc)}, event)
