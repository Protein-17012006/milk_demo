"""Imports of the SKU Master and the Store List, uploads, a user's settings and the first seed."""

from __future__ import annotations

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
from common import DEFAULT_ALIAS_MAP, MILK_FLAG_THRESHOLD, from_dynamodb, scan_all, to_dynamodb_safe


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


def _handle_get_settings(event: dict[str, Any], user: dict[str, Any], ddb) -> dict[str, Any]:
    """Phase-1 Settings (5 approved sections per NHAT-P01 / doc p.14-15)."""
    prefs = from_dynamodb(ddb.Table(USER_PREFS_TABLE).get_item(Key={"user_sub": user["sub"]}).get("Item") or {})
    stores = scan_all(ddb.Table(STORE_LIST_TABLE))
    last_by_store = _last_captures(ddb, stores)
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
