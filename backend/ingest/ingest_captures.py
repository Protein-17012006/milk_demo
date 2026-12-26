"""One capture from the hub into the tables: counts under the SKU Master's names, latest stock, review queue, and what
a candidate model read on the same frame."""

from __future__ import annotations

import json
import time
from datetime import datetime, timedelta
from typing import Any

import shelf
from boto3.dynamodb.conditions import Key
from botocore.exceptions import ClientError
from common import (
    UNRECOGNIZED,
    floor_two_decimals,
    from_dynamodb,
    lower_median,
    resolve_sku_alias,
    scan_all,
    sku_master_aliases,
    to_dynamodb_safe,
    validate_capture_payload,
)
from ingest_core import (
    ANALYTICS_BUCKET,
    CAPTURE_TTL_DAYS,
    CAPTURES_TABLE,
    LATEST_STOCK_TABLE,
    REVIEW_QUEUE_TABLE,
    SHELF_TABLE,
    SKU_MASTER_TABLE,
    _aws_clients,
    _now,
)

EXTRA_KEPT_FOR = timedelta(minutes=30)  # SAM 3's last number stands this long without a new answer


def _extra_cans(raw: dict[str, Any]) -> dict[str, Any] | None:
    """How many cans SAM 3 saw and the release missed (server/milk/finder.py): units, None when SAM 3 gave no answer,
    and why when it was not asked or gave none. None when the worker sent nothing, or something that is no count. The
    boxes stay in the capture's file in S3."""
    extra = raw.get("extra_cans")
    if not isinstance(extra, dict) or "units" not in extra:
        return None
    units = extra["units"]
    if units is None:
        return {"units": None, "why": str(extra.get("why") or "no answer")}
    if type(units) is not int or units < 0:  # a bool is an int too
        return None
    return {"units": units, "why": str(extra.get("why") or "")}


def _normalize_record(raw: dict[str, Any], source_bucket: str = "") -> dict[str, Any]:
    rows = raw.get("rows")
    if rows is None and "rows_json" in raw:
        rows = json.loads(raw["rows_json"]) if isinstance(raw["rows_json"], str) else raw["rows_json"]
    log = raw.get("log")
    if log is None and "log_json" in raw:
        log = json.loads(raw["log_json"]) if isinstance(raw["log_json"], str) else raw["log_json"]
    detections = raw.get("detections")
    if detections is None and raw.get("detections_json"):
        detections = (
            json.loads(raw["detections_json"]) if isinstance(raw["detections_json"], str) else raw["detections_json"]
        )

    display_score = raw.get("display_score")
    record = {
        "capture_id": raw.get("capture_id") or (log or {}).get("capture_id", ""),
        "store_id": raw.get("store_id") or (log or {}).get("store_id", ""),
        "camera_id": raw.get("camera_id") or (log or {}).get("camera_id", ""),
        "capture_timestamp": raw.get("capture_timestamp") or (log or {}).get("capture_timestamp", ""),
        "capture_source": raw.get("capture_source") or (log or {}).get("capture_source", "CCTV"),
        "image_filename": raw.get("image_filename") or (log or {}).get("image_filename", ""),
        "image_key": raw.get("image_key", ""),
        "source_bucket": raw.get("source_bucket") or source_bucket,
        "processing_time_ms": int(raw.get("processing_time_ms") or (log or {}).get("processing_time_ms") or 0),
        "latency_ms": int(raw.get("latency_ms") or 0),
        "units_found": int(raw.get("units_found") or (log or {}).get("units_found") or 0),
        "flagged_rows": int(raw.get("flagged_rows") or (log or {}).get("flagged_rows") or 0),
        "faces_blurred": int(raw.get("faces_blurred") or 0),
        "pipeline": raw.get("pipeline", "long"),
        "model_version": raw.get("model_version") or "unknown",
        # what the worker saw of the display: old workers send neither, which means "visible"
        "display_score": float(display_score) if display_score is not None else None,
        "display_visible": bool(raw.get("display_visible", True)),
        "detections": from_dynamodb(detections) if detections is not None else None,
        "extra_cans": _extra_cans(raw),
        "counts": from_dynamodb(raw.get("counts") or {}),
        "rows": from_dynamodb(rows or []),
        "log": from_dynamodb(log or {}),
    }
    return record


def master_aliases(ddb_resource) -> dict[str, tuple[str, str]]:
    """The SKU Master's model labels (common.sku_master_aliases), read once per run, so a product added to the SKU
    Master is counted under its own row with no code change; {} where the table is not configured."""
    if not SKU_MASTER_TABLE:
        return {}
    rows = scan_all(ddb_resource.Table(SKU_MASTER_TABLE), ProjectionExpression="sku_id, sku_name_vi, model_alias")
    return sku_master_aliases(rows)


def _update_stock(
    stock_tbl, record: dict[str, Any], row: dict[str, Any], units: int, prev_item: dict, **fields
) -> None:
    """latest_stock of one product in the store: `units` of it on this capture, with the lower median of the last 3
    captures as the number shown. prev_item is its row until now ({} for a new one)."""
    prev_recent = [int(x) for x in from_dynamodb(prev_item.get("recent_counts", []))]
    recent_counts = (prev_recent + [units])[-3:]
    stock_tbl.put_item(
        Item=to_dynamodb_safe(
            {
                "store_id": record["store_id"],
                "sku_id": row["sku_id"] or UNRECOGNIZED,
                "sku_name": row["sku_name"] or "Unrecognized",
                "model_alias": row.get("model_alias", ""),
                "camera_id": record["camera_id"],
                "reading_id": row["reading_id"],
                "capture_id": record["capture_id"],
                "capture_timestamp": record["capture_timestamp"],
                "capture_source": row["capture_source"],
                "image_filename": row["image_filename"],
                "image_key": record["image_key"],
                "source_bucket": record.get("source_bucket", ""),
                "unit_count": units,
                "smoothed_count": lower_median(recent_counts),
                "recent_counts": recent_counts,
                "confidence_score": row["confidence_score"],
                "detection_method": row["detection_method"],
                "bounding_box_json": json.dumps(row["bounding_box"], separators=(",", ":")),
                "is_flagged": row["is_flagged"],
                "flag_reason": row.get("flag_reason", ""),
                "processing_time_ms": row["processing_time_ms"],
                "faces_blurred": record["faces_blurred"],
                "pipeline": record["pipeline"],
                **fields,
            }
        )
    )


def _update_unnamed(stock_tbl, record: dict[str, Any], own: dict[str, Any] | None) -> None:
    """latest_stock of the units that matched no SKU: the release's own unrecognised row (`own`) and the cans SAM 3
    added. Without an answer SAM 3's last number stands in, EXTRA_KEPT_FOR at most; the release's own units are those of
    this capture either way. For latest_stock only: as a row of the capture the added cans would be flagged, and ask a
    person to look at them every time."""
    key = {"store_id": record["store_id"], "sku_id": UNRECOGNIZED}
    prev_item = stock_tbl.get_item(Key=key).get("Item") or {}
    extra, now, fields = record.get("extra_cans"), record["capture_timestamp"], {}
    if extra and extra["units"] is not None:
        fields = {"extra_units": extra["units"], "extra_at": now}
    elif extra and "extra_at" in prev_item:
        if datetime.fromisoformat(now) - datetime.fromisoformat(prev_item["extra_at"]) <= EXTRA_KEPT_FOR:
            fields = {"extra_units": int(prev_item["extra_units"]), "extra_at": prev_item["extra_at"]}
    row = own or {
        "reading_id": "",
        "sku_id": None,
        "sku_name": None,
        "capture_source": record["capture_source"],
        "image_filename": record["image_filename"],
        "unit_count": 0,
        "confidence_score": 0.0,
        "detection_method": "Visual",
        "bounding_box": [],
        "is_flagged": False,
        "processing_time_ms": record["processing_time_ms"],
    }
    _update_stock(stock_tbl, record, row, row["unit_count"] + fields.get("extra_units", 0), prev_item, **fields)


def ingest_capture(
    record: dict[str, Any],
    s3_client=None,
    ddb_resource=None,
    write_analytics: bool = False,
    aliases: dict[str, tuple[str, str]] | None = None,
) -> dict[str, Any]:
    """Validate, deduplicate, map alias, write captures/latest_stock/review_queue and the camera's display status.
    aliases: the SKU Master's model labels (master_aliases), read here when the caller has not read them."""
    errors = validate_capture_payload(record)
    if errors:
        raise ValueError(f"Invalid capture payload: {'; '.join(errors)}")

    if s3_client is None or ddb_resource is None:
        s3_client, ddb_resource = _aws_clients()
    if aliases is None:
        aliases = master_aliases(ddb_resource)

    captures_tbl = ddb_resource.Table(CAPTURES_TABLE)
    stock_tbl = ddb_resource.Table(LATEST_STOCK_TABLE)
    queue_tbl = ddb_resource.Table(REVIEW_QUEUE_TABLE)

    camera_id = record["camera_id"]
    capture_id = record["capture_id"]
    store_id = record["store_id"]
    capture_ts = record["capture_timestamp"]

    # Map model labels to official packaging product names (hoang 21/11 decision)
    mapped_rows: list[dict[str, Any]] = []
    unrecognized_units = 0
    for r in record["rows"]:
        raw_sku = r.get("sku_id")
        official_sku_id, official_sku_name = resolve_sku_alias(raw_sku, r.get("sku_name"), aliases)
        mapped = dict(r)
        mapped["model_alias"] = raw_sku or ""
        mapped["sku_id"] = official_sku_id
        mapped["sku_name"] = official_sku_name
        mapped["confidence_score"] = floor_two_decimals(float(r.get("confidence_score", 0.0)))
        mapped["unit_count"] = int(r.get("unit_count", 0))
        mapped["is_flagged"] = bool(r.get("is_flagged", False))
        mapped_rows.append(mapped)
        if official_sku_id is None:
            unrecognized_units += mapped["unit_count"]

    # How many cans SAM 3 added, and why when it was not asked or gave no answer
    extra = record.get("extra_cans") or {}
    extra_fields = {f"extra_{k}": extra[k] for k in ("units", "why") if extra.get(k) not in (None, "")}

    # Step 2: Deduplicate by (camera_id, capture_id)
    now_epoch = int(time.time())
    capture_item = to_dynamodb_safe(
        {
            "camera_id": camera_id,
            "capture_id": capture_id,
            "store_id": store_id,
            "capture_timestamp": capture_ts,
            "capture_source": record["capture_source"],
            "image_filename": record["image_filename"],
            "image_key": record["image_key"],
            "source_bucket": record.get("source_bucket", ""),
            "processing_time_ms": record["processing_time_ms"],
            "latency_ms": record["latency_ms"],
            "units_found": record["units_found"],
            "flagged_rows": record["flagged_rows"],
            "unrecognized_units": unrecognized_units,
            "faces_blurred": record["faces_blurred"],
            "pipeline": record["pipeline"],
            "model_version": record.get("model_version") or "unknown",
            "display_visible": record.get("display_visible", True),
            **({"display_score": record["display_score"]} if record.get("display_score") is not None else {}),
            **extra_fields,
            "detections_json": (
                json.dumps(record["detections"], separators=(",", ":"))
                if record.get("detections") is not None
                else None
            ),
            "rows_json": json.dumps(mapped_rows, ensure_ascii=False),
            "log_json": json.dumps(record["log"], ensure_ascii=False),
            "expires_at": now_epoch + CAPTURE_TTL_DAYS * 86400,
        }
    )

    try:
        captures_tbl.put_item(
            Item=capture_item,
            ConditionExpression="attribute_not_exists(capture_id)",
        )
    except ClientError as exc:
        if exc.response.get("Error", {}).get("Code") == "ConditionalCheckFailedException":
            return {"status": "duplicate_skipped", "capture_id": capture_id}
        raise

    # What stands in latest_stock and in the camera's status is compared by time with every later capture. One dated
    # ahead of the clock counts there as taken now: its own time would hold a product that sold out "in stock", SAM 3's
    # last number and the camera's status until that hour has come. Both are ISO in UTC+7, so they compare as text.
    seen_at = min(capture_ts, _now().isoformat(timespec="seconds"))
    seen = {**record, "capture_timestamp": seen_at}

    # Step 4: Update latest_stock (per store_id + sku_id) with lower-median smoothing of last 3 captures. A capture
    # that cannot see the display is kept above but says nothing about the shelf: latest_stock and the review queue
    # stay as the last capture that saw the display left them.
    sees_display = shelf.sees_shelf(capture_item)
    seen_skus: set[str] = set()
    for row in mapped_rows if sees_display else []:
        sku_key = row["sku_id"] or UNRECOGNIZED
        seen_skus.add(sku_key)
        if row["sku_id"] is not None:
            prev_item = stock_tbl.get_item(Key={"store_id": store_id, "sku_id": sku_key}).get("Item") or {}
            _update_stock(stock_tbl, seen, row, row["unit_count"], prev_item)

        # Step 5: Deduplicated review_queue per (camera_id, sku_id, flag_reason)
        if row["is_flagged"]:
            flag_reason = row.get("flag_reason") or ("Unrecognized" if row["sku_id"] is None else "Low Confidence")
            queue_key = f"{camera_id}#{sku_key}#{flag_reason}"
            queue_tbl.put_item(
                Item=to_dynamodb_safe(
                    {
                        "store_id": store_id,
                        "queue_key": queue_key,
                        "camera_id": camera_id,
                        "reading_id": row["reading_id"],
                        "capture_id": capture_id,
                        "capture_timestamp": capture_ts,
                        "sku_id": sku_key,
                        "sku_name": row["sku_name"] or "Unrecognized",
                        "model_alias": row.get("model_alias", ""),
                        "unit_count": row["unit_count"],
                        "confidence_score": row["confidence_score"],
                        "flag_reason": flag_reason,
                        "bounding_box_json": json.dumps(row["bounding_box"], separators=(",", ":")),
                        "image_key": record["image_key"],
                        "source_bucket": record.get("source_bucket", ""),
                        "status": "Chờ duyệt",
                        "updated_at": capture_ts,
                    }
                )
            )

    own = next((r for r in mapped_rows if r["sku_id"] is None), None)
    if sees_display and (own or extra):
        seen_skus.add(UNRECOGNIZED)
        _update_unnamed(stock_tbl, seen, own)

    if sees_display:
        # Nothing is counted down right after a move (this capture's place is far from the arrangement the tick
        # last saw) or for a product the tick marked not in view: its place is outside the frame, not empty.
        state = _shelf_state(ddb_resource, store_id)
        position = shelf.capture_position(capture_item)
        arranged = ((state.get("arrangements") or {}).get(camera_id) or {}).get("position")
        if not (position and arranged and shelf.far_apart(position, arranged)):
            away = frozenset(sku for sku, s in (state.get("skus") or {}).items() if not shelf.in_view(s))
            _count_down_missing(stock_tbl, store_id, camera_id, seen_at, seen_skus, away)

    # Step 6: Whether the camera sees the display, for the website (after the shelf numbers: a retry of this
    # message is skipped as a duplicate, so a failure here must not cost the capture its stock update)
    if SHELF_TABLE:
        _record_display(ddb_resource.Table(SHELF_TABLE), store_id, camera_id, seen_at, sees_display)

    if write_analytics and ANALYTICS_BUCKET:
        _write_official_to_s3(s3_client, record, mapped_rows)

    return {
        "status": "ingested",
        "capture_id": capture_id,
        "skus_updated": len(seen_skus),
        "flagged_rows": record["flagged_rows"],
    }


CANDIDATE_FIELDS = ("camera_id", "capture_id", "candidate_version", "detections")


def ingest_candidate(raw: dict[str, Any], ddb_resource=None) -> dict[str, Any]:
    """A candidate release's boxes for a capture the live release has already read (operations-loop design 5.2):
    kept on that capture's row and nowhere else. Stock, the review queue, the shelf numbers and CV Output
    know only the live release. A result whose capture is not there, or that lacks a field, is skipped and
    logged, never raised: nobody sees a candidate's result, so it must not fill the dead-letter queue."""
    capture_id = raw.get("capture_id") if isinstance(raw, dict) else None
    missing = [f for f in CANDIDATE_FIELDS if not isinstance(raw, dict) or raw.get(f) is None]
    if missing:
        print(json.dumps({"candidate_skipped": capture_id, "reason": f"missing {missing}"}))
        return {"status": "skipped", "reason": f"missing {missing}", "capture_id": capture_id}
    if ddb_resource is None:
        _, ddb_resource = _aws_clients()
    try:
        ddb_resource.Table(CAPTURES_TABLE).update_item(
            Key={"camera_id": raw["camera_id"], "capture_id": capture_id},
            UpdateExpression="SET candidate_version = :v, candidate_detections_json = :d",
            ConditionExpression="attribute_exists(capture_id)",
            ExpressionAttributeValues={
                ":v": str(raw["candidate_version"]),
                ":d": json.dumps(raw["detections"], separators=(",", ":")),
            },
        )
    except ClientError as exc:
        if exc.response.get("Error", {}).get("Code") != "ConditionalCheckFailedException":
            raise
        print(json.dumps({"candidate_skipped": capture_id, "reason": "no capture"}))
        return {"status": "skipped", "reason": "no capture", "capture_id": capture_id}
    return {"status": "stored", "capture_id": capture_id}


def _record_display(table, store_id: str, camera_id: str, capture_ts: str, visible: bool) -> None:
    """Item display#<camera_id> of the shelf table: whether the camera sees the display (visible), since when
    (since), the newest capture that saw it (last_visible_at) and the newest capture applied (updated_at).

    SQS and hub re-sends can deliver an older capture after a newer one, so every update is conditional on
    updated_at: an older capture never moves the status back, it can only move last_visible_at on. The quiet-camera
    e-mail and the lock of the Model page's buttons read this item, so capture_ts must not be ahead of the clock."""
    key = {"store_id": store_id, "key": f"display#{camera_id}"}
    seen = ", last_visible_at = :ts" if visible else ""
    newer = {":ts": capture_ts, ":v": visible}
    updates = [
        # the same status as now: only the times move on
        ("SET updated_at = :ts" + seen, "visible = :v AND updated_at < :ts", newer),
        # the camera's first capture, or the status flips: since starts here
        (
            "SET camera_id = :camera, visible = :v, since = :ts, updated_at = :ts" + seen,
            "attribute_not_exists(updated_at) OR (visible <> :v AND updated_at < :ts)",
            {**newer, ":camera": camera_id},
        ),
    ]
    if visible:  # older than the status, it can still be the newest capture that saw the display
        newest_seen = (
            "attribute_exists(updated_at) AND (attribute_not_exists(last_visible_at) OR last_visible_at < :ts)"
        )
        updates.append(("SET last_visible_at = :ts", newest_seen, {":ts": capture_ts}))
    for update, condition, values in updates:
        try:
            table.update_item(
                Key=key, UpdateExpression=update, ConditionExpression=condition, ExpressionAttributeValues=values
            )
            return
        except ClientError as exc:  # not this case (or a newer capture is in): try the next one
            if exc.response.get("Error", {}).get("Code") != "ConditionalCheckFailedException":
                raise


def _shelf_state(ddb_resource, store_id: str) -> dict[str, Any]:
    """The shelf table's state item of the store (the tick's per-product status and the camera arrangements);
    {} when there is no shelf table or no item yet. A failed read costs the capture nothing but this check."""
    if not SHELF_TABLE:
        return {}
    try:
        item = ddb_resource.Table(SHELF_TABLE).get_item(Key={"store_id": store_id, "key": "state"}).get("Item")
    except ClientError as exc:
        print(json.dumps({"shelf_state_unreadable": store_id, "error": repr(exc)}))
        return {}
    return from_dynamodb(item) if item else {}


def _count_down_missing(
    stock_tbl,
    store_id: str,
    camera_id: str,
    capture_ts: str,
    seen_skus: set[str],
    skip: frozenset[str] = frozenset(),
) -> None:
    """A SKU that this camera showed before but this capture does not is counted as 0 in the smoothing window,
    so it leaves latest_stock after the usual smoothing instead of staying "on shelf" for good.

    Only rows last written by this camera and not from a newer capture change: another camera of the store may watch
    other shelves, and SQS can deliver an older result after a newer one. (Captures dated ahead of the clock share the
    second they came in; the one handled last counts.) The other fields keep the last reading that saw the SKU (when,
    which frame, which boxes). A SKU in `skip` (not in view) is left alone."""
    resp = stock_tbl.query(KeyConditionExpression=Key("store_id").eq(store_id))
    items = resp.get("Items", [])
    while "LastEvaluatedKey" in resp:
        resp = stock_tbl.query(
            KeyConditionExpression=Key("store_id").eq(store_id), ExclusiveStartKey=resp["LastEvaluatedKey"]
        )
        items.extend(resp.get("Items", []))

    for item in from_dynamodb(items):
        if item["sku_id"] in seen_skus or item["sku_id"] in skip or item.get("camera_id") != camera_id:
            continue
        if str(item.get("capture_timestamp", "")) > capture_ts:
            continue
        prev = [int(x) for x in item.get("recent_counts", [])]
        recent = (prev + [0])[-3:]
        if recent == prev:  # already three zeros
            continue
        stock_tbl.update_item(
            Key={"store_id": store_id, "sku_id": item["sku_id"]},
            UpdateExpression="SET unit_count = :zero, recent_counts = :recent, smoothed_count = :smoothed",
            ExpressionAttributeValues={":zero": 0, ":recent": recent, ":smoothed": lower_median(recent)},
        )


def _write_official_to_s3(s3_client, record: dict[str, Any], mapped_rows: list[dict[str, Any]]) -> None:
    """The official capture's rows and log line as JSON lines, one folder a day: the lasting record of what was read
    (a capture's table row goes after CAPTURE_TTL_DAYS)."""
    ts_str = record["capture_timestamp"][:10]  # YYYY-MM-DD
    parts = ts_str.split("-")
    year, month, day = (parts + ["2026", "11", "21"])[:3]
    cap_id = record["capture_id"]

    if mapped_rows:
        cv_body = "\n".join(json.dumps(r, ensure_ascii=False) for r in mapped_rows) + "\n"
        s3_client.put_object(
            Bucket=ANALYTICS_BUCKET,
            Key=f"warehouse/cv_output/year={year}/month={month}/day={day}/{cap_id}.jsonl",
            Body=cv_body.encode("utf-8"),
            ContentType="application/x-ndjson",
        )

    log_body = json.dumps(record["log"], ensure_ascii=False) + "\n"
    s3_client.put_object(
        Bucket=ANALYTICS_BUCKET,
        Key=f"warehouse/capture_log/year={year}/month={month}/day={day}/{cap_id}.jsonl",
        Body=log_body.encode("utf-8"),
        ContentType="application/x-ndjson",
    )
