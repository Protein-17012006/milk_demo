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
from boto3.dynamodb.conditions import Attr, Key
from botocore.exceptions import ClientError
from common import compute_validation_result, query_all, scan_all, to_dynamodb_safe

# POST /corrections `action` -> the status its queue row takes, and the `answer` the product card shows
_STATUS = {"confirm": "Đã xác nhận", "correct": "Đã sửa", "unsure": "Không chắc", "not_ours": "Không phải hàng mình"}
_ANSWER = {"confirm": "right", "correct": "wrong", "unsure": "unsure", "not_ours": "not_ours"}


def _real_reading_id(value: Any) -> str:
    """The reading id as the worker names it, else "": where the website has no reading it sends a dash or makes
    one up from the capture id (RD-CAP-...), and one capture holds the readings of many products."""
    if isinstance(value, str) and value.startswith("RD-") and not value.startswith("RD-CAP-"):
        return value
    return ""


def _of_reading(table, store_id: str, reading_id: str) -> list[dict[str, Any]]:
    """The rows of one store's table that are about this reading."""
    if not store_id or not reading_id:
        return []
    cond = Key("store_id").eq(store_id)
    return query_all(table, KeyConditionExpression=cond, FilterExpression=Attr("reading_id").eq(reading_id))


def _validation(ddb, store_id: str, sku_id: str, reading_id: str) -> dict[str, Any]:
    """What a person said about the reading on the card, and nothing about any other: the team's part of the card.
    A correction row, withdrawn or not, holds the reading's answer; without one, its queue row does."""
    corrections = _of_reading(ddb.Table(CORRECTIONS_TABLE), store_id, reading_id)
    queued = _of_reading(ddb.Table(REVIEW_QUEUE_TABLE), store_id, reading_id)
    row = max(
        corrections,
        key=lambda c: (
            str(c.get("answered_at") or c.get("correction_date", "")),
            c["correction_id"].endswith(reading_id),
        ),
        default={},
    )
    status = queued[0].get("status") if queued else None
    answer, reviewed_at = None, None
    if row:
        answer = row.get("answer") or "wrong"  # a row from before answers were kept is a correction
        reviewed_at = row.get("answered_at") or row.get("correction_date")
        status = next(_STATUS[action] for action, name in _ANSWER.items() if name == answer)
    else:
        # "wrong" comes from a correction row only: without one there is nothing to say what was right
        answer = next((_ANSWER[a] for a, name in _STATUS.items() if a != "correct" and name == status), None)
        if answer:
            reviewed_at = queued[0].get("reviewed_at")
    correction = row if answer == "wrong" else {}
    discrepancy = correction.get("discrepancy_category")
    return {
        "result": compute_validation_result(correction.get("sku_match_correct"), discrepancy),
        "status": status,
        "expected_label": correction.get("corrected_sku_id") or sku_id,
        "mismatch_type": discrepancy or "None",
        "reviewed_at": reviewed_at,
        "accuracy": None,  # populated once human_audit runs
        "reading_id": reading_id if answer else None,
        "answer": answer,
        "corrected_unit_count": correction.get("corrected_unit_count"),
        "label_request": row.get("label_request"),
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


def _answer_queue_row(ddb, store_id: str, queue_key: str, reading_id: str, **fields: str) -> dict[str, Any]:
    """Write an answer on a queue row and return the row. A row that has moved on to another reading is left
    waiting (empty result): the answer was not about that one."""
    values = {f":{k}": v for k, v in fields.items()}
    condition = {}
    if reading_id:
        condition = {"ConditionExpression": "reading_id = :rid"}
        values[":rid"] = reading_id
    try:
        return ddb.Table(REVIEW_QUEUE_TABLE).update_item(
            Key={"store_id": store_id, "queue_key": queue_key},
            UpdateExpression="SET " + ", ".join(f"#{k} = :{k}" for k in fields),
            ExpressionAttributeNames={f"#{k}": k for k in fields},
            ExpressionAttributeValues=values,
            ReturnValues="ALL_NEW",
            **condition,
        )["Attributes"]
    except ClientError as exc:
        if exc.response["Error"]["Code"] != "ConditionalCheckFailedException":
            raise
        return {}


def _withdraw(table, rows: list[dict[str, Any]], answer: str, email: str, now_iso: str) -> None:
    """A later answer to the same reading: these corrections no longer stand, and a frame not yet in line for them
    is no longer asked for. The API may not delete a correction, so the row keeps the new answer."""
    for row in rows:
        key = {"store_id": row["store_id"], "correction_id": row["correction_id"]}
        table.update_item(
            Key=key,
            UpdateExpression="SET withdrawn = :w, answer = :a, answered_at = :t, answered_by = :u",
            ExpressionAttributeValues={":w": True, ":a": answer, ":t": now_iso, ":u": email},
        )
        if row.get("label_request") == "pending":
            try:
                table.update_item(
                    Key=key,
                    UpdateExpression="SET label_request = :w",
                    ConditionExpression="label_request = :p",
                    ExpressionAttributeValues={":w": "withdrawn", ":p": "pending"},
                )
            except ClientError as exc:  # ingest put the frame in line since the row was read: it stays there
                if exc.response["Error"]["Code"] != "ConditionalCheckFailedException":
                    raise


def _handle_post_correction(event: dict[str, Any], user: dict[str, Any], ddb) -> dict[str, Any]:
    """One answer about one reading. Without a queue_key no queue row is written, so confirm, unsure and not_ours
    then keep nothing unless they withdraw a correction: the card sends the key of the row it answers."""
    body = _parse_body(event)
    store_id = body.get("store_id") or "DEMO-S01"
    queue_key = body.get("queue_key", "")
    sku_id = body.get("sku_id", "")
    action = body.get("action", "correct")  # "correct" (default), "confirm", "unsure" or "not_ours"
    reading_id = _real_reading_id(body.get("reading_id"))
    now_iso = datetime.now(ICT).isoformat(timespec="seconds")
    table = ddb.Table(CORRECTIONS_TABLE)

    if action in ("confirm", "unsure", "not_ours"):  # no correction: the queue row, and an earlier one is withdrawn
        row = {}
        if queue_key:
            fields = {"status": _STATUS[action], "reviewed_by": user["email"], "reviewed_at": now_iso}
            row = _answer_queue_row(ddb, store_id, queue_key, reading_id, **fields)
        answered = reading_id or _real_reading_id(row.get("reading_id"))
        earlier = _of_reading(table, store_id, answered)
        if queue_key and reading_id and not row and not earlier:  # the queue moved on: nothing took the answer
            message = "A newer reading of this product is waiting. Look at that one."
            return _json_response(409, {"error": "READING_REPLACED", "message": message}, event)
        _withdraw(table, earlier, _ANSWER[action], user["email"], now_iso)
        return _json_response(200, {"status": _STATUS[action], "reviewed_at": now_iso}, event)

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
    # one row per reading: a later correction overwrites it
    correction_id = f"COR-{reading_id}" if reading_id else ""
    if not correction_id:
        correction_id = f"COR-{datetime.now(ICT).strftime('%Y%m%d%H%M%S')}-{uuid.uuid4().hex[:6]}"
    earlier = _of_reading(table, store_id, reading_id)
    kept = {}
    for old in earlier:  # a frame already put in line (or found unusable) for this capture is not asked for again
        if old.get("capture_id") == capture_id and old.get("label_request") in ("queued", "dropped"):
            kept = {k: old[k] for k in ("label_request", "label_audit_id", "label_request_note") if k in old}
    label_request = kept.get("label_request", label_request)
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
            "answer": "wrong",
            "fed_back_to_model": False,
            "label_request": label_request,
            **kept,
        }
    )
    table.put_item(Item=corr_item)
    others = [old for old in earlier if old["correction_id"] != correction_id]
    _withdraw(table, others, "wrong", user["email"], now_iso)

    if queue_key:
        fields = {
            "status": _STATUS["correct"],
            "reviewed_by": user["email"],
            "reviewed_at": now_iso,
            "correction_id": correction_id,
        }
        _answer_queue_row(ddb, store_id, queue_key, reading_id, **fields)

    return _json_response(
        201,
        {
            "correction_id": correction_id,
            "status": _STATUS["correct"],
            "correction_date": now_iso,
            "label_request": label_request,
        },
        event,
    )
