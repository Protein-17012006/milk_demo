"""What a person said about a reading: the review queue, a correction, and the card's validation."""

from __future__ import annotations

import json
import re
import uuid
from datetime import datetime
from typing import Any

from api_core import (
    CORRECTIONS_TABLE,
    ICT,
    REVIEW_QUEUE_TABLE,
    _json_response,
    _parse_body,
    _presign_frame,
)
from common import compute_validation_result, scan_all, to_dynamodb_safe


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
