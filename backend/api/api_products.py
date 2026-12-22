"""The products of a store: catalogue, one product, stores, search, the review queue and a person's correction."""

from __future__ import annotations

import json
import re
import urllib.parse
import uuid
from collections import defaultdict
from datetime import datetime
from typing import Any

import shelf
from api_audits import _choices_of
from api_core import (
    AUDITS_TABLE,
    CORRECTIONS_TABLE,
    ICT,
    LATEST_STOCK_TABLE,
    REVIEW_QUEUE_TABLE,
    SHELF_TABLE,
    SKU_MASTER_TABLE,
    STORE_LIST_TABLE,
    _json_response,
    _now,
    _parse_body,
    _presign_frame,
    in_team,
)
from api_reads import _display_statuses, _done_audits, _last_captures, _shelf_states, _stores_for, is_recent
from api_shelf_plan import _suggested_skus
from audit_scoring import sku_reliability
from botocore.exceptions import ClientError
from common import (
    MILK_FLAG_THRESHOLD,
    UNRECOGNIZED,
    compute_validation_result,
    from_dynamodb,
    scan_all,
    to_dynamodb_safe,
)

CatalogTables = tuple[list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]]]


def _catalog_tables(ddb) -> CatalogTables:
    """The three tables a product list is made of: latest_stock, sku_master, store_list."""
    return (
        scan_all(ddb.Table(LATEST_STOCK_TABLE)),
        scan_all(ddb.Table(SKU_MASTER_TABLE)),
        scan_all(ddb.Table(STORE_LIST_TABLE)),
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


# What a viewer's answer is made of (website tidy design, rule 10): codes, confidence and reading ids are the team's
STORE_FIELDS = (
    "store_id",
    "store_name",
    "district",
    "address",
    "camera_id",
    "status",
    "categories_in_view",
    "last_capture_timestamp",
    "has_recent_capture",
    "open_time",
    "close_time",
)
VIEWER_CV_FIELDS = (
    "store_id",
    "camera_id",
    "capture_timestamp",
    "frame_presigned_url",
    "unit_count",
    "smoothed_count",
    "bounding_box",
    "faces_blurred",
)
TEAM_ITEM_FIELDS = ("model_alias", "confidence_score", "is_flagged", "flag_reason", "reading_id", "capture_id")


def public_store(store: dict[str, Any], last_at: str | None, recent: bool) -> dict[str, Any]:
    """A store as /stores and /settings send it: the named fields only, None where the row has none."""
    row = {**store, "last_capture_timestamp": last_at, "has_recent_capture": recent}
    return {field: row.get(field) for field in STORE_FIELDS}


def _viewers_row(product: dict[str, Any]) -> dict[str, Any]:
    return {k: v for k, v in product.items() if k not in TEAM_ITEM_FIELDS}


def _handle_get_products(event: dict[str, Any], user: dict[str, Any], s3, ddb) -> dict[str, Any]:
    params = event.get("queryStringParameters") or {}
    q = (params.get("q") or "").strip().lower()
    category = params.get("category") or ""
    status_filter = params.get("status") or ""
    sort_by = params.get("sort") or "stock_desc"
    team = in_team(user)
    if not team:  # a viewer is not told what is flagged or how sure the model was, so neither filters nor sorts
        status_filter = ""
        sort_by = "stock_desc" if sort_by == "confidence_desc" else sort_by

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
            alias = p["model_alias"] if team else ""
            haystack = " ".join(
                str(x or "") for x in (p["sku_id"], p["sku_name"], alias, p["barcode"], p["brand"])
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
    if not team:
        filtered = [_viewers_row(p) for p in filtered]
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


def _validation(ddb, sku_id: str) -> dict[str, Any]:
    """What a person said about this product's readings: the team's part of the card."""
    corrections = [c for c in scan_all(ddb.Table(CORRECTIONS_TABLE)) if c.get("sku_id") == sku_id]
    queue_items = [q for q in scan_all(ddb.Table(REVIEW_QUEUE_TABLE)) if q.get("sku_id") == sku_id]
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
    return {
        "result": compute_validation_result(sku_match_ok, discrepancy),
        "status": status_label,
        "expected_label": (latest_correction or {}).get("corrected_sku_id") or sku_id,
        "mismatch_type": discrepancy or "None",
        "reviewed_at": (latest_correction or {}).get("correction_date"),
        "accuracy": None,  # populated once human_audit runs
    }


def _handle_get_product_detail(sku_id_raw: str, event: dict[str, Any], user: dict[str, Any], s3, ddb) -> dict[str, Any]:
    # Decision 21/11: sku_id can contain spaces & Vietnamese accents -> URL decode
    sku_id = urllib.parse.unquote(sku_id_raw)
    master = from_dynamodb(ddb.Table(SKU_MASTER_TABLE).get_item(Key={"sku_id": sku_id}).get("Item"))
    stock_items = [item for item in scan_all(ddb.Table(LATEST_STOCK_TABLE)) if item.get("sku_id") == sku_id]

    if not master and not stock_items:
        return _json_response(404, {"error": "NOT_FOUND", "sku_id": sku_id}, event)

    latest = max(stock_items, key=lambda r: str(r.get("capture_timestamp", ""))) if stock_items else None

    bboxes = []
    if latest and latest.get("bounding_box_json"):
        bboxes = json.loads(latest["bounding_box_json"])

    frame_url = _presign_frame(
        s3,
        (latest or {}).get("image_key", ""),
        (latest or {}).get("source_bucket", ""),
    )

    body = {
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
    }
    if in_team(user):
        body["validation"] = _validation(ddb, sku_id)
    else:
        body["cv_output"] = {k: body["cv_output"][k] for k in VIEWER_CV_FIELDS}
        body["product_information"] = {k: v for k, v in body["product_information"].items() if k != "model_alias"}
    return _json_response(200, body, event)


def _handle_get_stores(event: dict[str, Any], ddb) -> dict[str, Any]:
    stores = scan_all(ddb.Table(STORE_LIST_TABLE))
    last_by_store = _last_captures(ddb, stores)

    enriched = [
        public_store(st, last_by_store.get(st["store_id"]), is_recent(last_by_store.get(st["store_id"])))
        for st in stores
    ]

    return _json_response(
        200,
        {
            "items": enriched,
            "total": len(enriched),
            "active_monitored": sum(1 for s in enriched if s["has_recent_capture"]),
        },
        event,
    )


def _handle_search(event: dict[str, Any], user: dict[str, Any], ddb) -> dict[str, Any]:
    team = in_team(user)
    q = ((event.get("queryStringParameters") or {}).get("q") or "").strip().lower()
    products, _, _ = _load_products_catalog(ddb)
    if q:
        products = [
            p
            for p in products
            if q
            in f"{p['sku_id']} {p['sku_name']} {p.get('model_alias', '') if team else ''} {p.get('barcode', '')} {p.get('brand', '')}".lower()
        ]
    products.sort(key=lambda x: x["unit_count"], reverse=True)
    found = products[:10] if team else [_viewers_row(p) for p in products[:10]]
    return _json_response(200, {"products": found, "total": len(products)}, event)


def _handle_review_queue(event: dict[str, Any], s3, ddb) -> dict[str, Any]:
    status_filter = (event.get("queryStringParameters") or {}).get("status") or ""
    items = scan_all(ddb.Table(REVIEW_QUEUE_TABLE))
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
