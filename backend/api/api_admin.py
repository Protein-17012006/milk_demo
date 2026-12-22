"""Imports of the SKU Master and the Store List, uploads, a user's settings and the first seed."""

from __future__ import annotations

import json
import os
import time
import uuid
from datetime import datetime
from typing import Any

from api_core import (
    ANALYTICS_BUCKET,
    ICT,
    SKU_MASTER_TABLE,
    STORE_LIST_TABLE,
    USER_PREFS_TABLE,
    _json_response,
    _parse_body,
)
from api_products import public_store
from api_reads import _last_captures, is_recent
from botocore.exceptions import ClientError
from common import DEFAULT_ALIAS_MAP, MILK_FLAG_THRESHOLD, from_dynamodb, scan_all, to_dynamodb_safe

# The columns an import may carry; a new row also gets the defaults below where it carries none
SKU_COLUMNS = (
    "sku_name_vi",
    "sku_name_en",
    "model_alias",
    "brand",
    "manufacturer",
    "category",
    "subcategory",
    "pack_type",
    "pack_size",
    "barcode",
    "image_url",
    "is_active",
)
STORE_COLUMNS = ("store_name", "district", "camera_id", "categories_in_view", "wifi_available", "status")


def as_bool(value: Any) -> bool:
    """A CSV sends text: "false", "0" and "no" in any case are false."""
    if isinstance(value, str):
        return value.strip().lower() not in ("false", "0", "no")
    return bool(value)


def set_columns(table, key: dict[str, Any], columns: dict[str, Any], defaults: dict[str, Any]) -> None:
    """Write these columns of one row and leave every other alone, in one update_item. A column that is absent,
    None or "" is not written; a default is written only where the row has none; updated_at always."""
    given = {k: v for k, v in columns.items() if v is not None and v != ""}
    given["updated_at"] = datetime.now(ICT).isoformat(timespec="seconds")
    sets, names, values = [], {}, {}
    for i, (name, value) in enumerate({**defaults, **given}.items()):
        names[f"#{i}"] = name
        values[f":{i}"] = to_dynamodb_safe(value)
        sets.append(f"#{i} = :{i}" if name in given else f"#{i} = if_not_exists(#{i}, :{i})")
    table.update_item(
        Key=key,
        UpdateExpression="SET " + ", ".join(sets),
        ExpressionAttributeNames=names,
        ExpressionAttributeValues=values,
    )


def _carried(row: dict[str, Any], columns: tuple[str, ...], flag: str) -> dict[str, Any]:
    """The columns of an import row, its true/false column read."""
    out = {name: row.get(name) for name in columns}
    if out[flag] not in (None, ""):
        out[flag] = as_bool(out[flag])
    return out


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
        set_columns(
            tbl,
            {"sku_id": sku_id},
            _carried(row, SKU_COLUMNS, "is_active"),
            {"sku_name_vi": sku_id, "model_alias": "", "is_active": True},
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
        set_columns(
            tbl,
            {"store_id": store_id},
            _carried(row, STORE_COLUMNS, "wifi_available"),
            {
                "store_name": store_id,
                "district": "",
                "camera_id": "",
                "categories_in_view": ["Milk"],
                "wifi_available": True,
                "status": "active",
            },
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


def _handle_get_settings(event: dict[str, Any], user: dict[str, Any], ddb) -> dict[str, Any]:
    """Phase-1 Settings (5 approved sections per NHAT-P01 / doc p.14-15)."""
    prefs = from_dynamodb(ddb.Table(USER_PREFS_TABLE).get_item(Key={"user_sub": user["sub"]}).get("Item") or {})
    stores = scan_all(ddb.Table(STORE_LIST_TABLE))
    try:
        last_by_store = _last_captures(ddb, stores)
    except ClientError as exc:  # a decoration of Settings: the page must still answer
        print(json.dumps({"last_captures_failed": repr(exc)}))
        last_by_store = {}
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
            "stores": [
                public_store(s, last_by_store.get(s["store_id"]), is_recent(last_by_store.get(s["store_id"])))
                for s in stores
            ],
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
    set_columns(
        ddb.Table(STORE_LIST_TABLE),
        {"store_id": "DEMO-S01"},
        {
            "store_name": "Demo Store S01",
            "district": "Ho Chi Minh City",
            "camera_id": "CAM-S01-A",
            "categories_in_view": ["Milk", "Snacks"],
            "wifi_available": True,
            "status": "active",
        },
        {},
    )
    sku_tbl = ddb.Table(SKU_MASTER_TABLE)
    for alias, meta in DEFAULT_ALIAS_MAP.items():
        columns = {name: meta.get(name) for name in (*SKU_COLUMNS, "merged_into")}
        set_columns(sku_tbl, {"sku_id": meta["sku_id"]}, {**columns, "model_alias": alias, "is_active": True}, {})
    return _json_response(200, {"seeded_stores": 1, "seeded_skus": len(DEFAULT_ALIAS_MAP)}, event)
