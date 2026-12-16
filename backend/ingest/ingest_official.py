"""The official capture of each hour: CV Output and Capture Log files in the analytics bucket, and their backfill."""

from __future__ import annotations

import re
from collections import defaultdict
from datetime import UTC, datetime
from typing import Any

from common import from_dynamodb, resolve_sku_alias
from ingest_captures import _normalize_record, _write_official_to_s3, ingest_capture, master_aliases
from ingest_core import ANALYTICS_BUCKET, cameras, captures_in_hour, previous_hour


def select_best_capture(candidates: list[dict[str, Any]]) -> dict[str, Any] | None:
    """Official hourly capture rule (NHAT-P01 / doc p.9):
    1. Fewest flagged_rows
    2. Highest units_found
    3. Earliest capture_timestamp
    """
    if not candidates:
        return None
    return min(
        candidates,
        key=lambda c: (
            int(c.get("flagged_rows", 0)),
            -int(c.get("units_found", 0)),
            str(c.get("capture_timestamp", "")),
        ),
    )


def _handle_backfill(event: dict[str, Any], s3_client, ddb_resource) -> dict[str, Any]:
    """Backfill latest captures from an existing hub DynamoDB table (read-only)."""
    source_table = event["source_table"]
    source_bucket = event.get("source_bucket", "")
    limit = int(event.get("limit", 30))

    src_tbl = ddb_resource.Table(source_table)
    resp = src_tbl.scan(Limit=limit)
    items = from_dynamodb(resp.get("Items", []))
    # Sort chronologically so latest_stock smoothing ends on the newest capture
    items.sort(key=lambda x: str(x.get("capture_timestamp", "")))

    ingested = 0
    skipped = 0
    # Group by (camera_id, hour) to pick official hourly snapshots for analytics
    by_hour: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
    aliases = master_aliases(ddb_resource)

    for raw in items:
        rec = _normalize_record(raw, source_bucket=source_bucket)
        res = ingest_capture(
            rec, s3_client=s3_client, ddb_resource=ddb_resource, write_analytics=False, aliases=aliases
        )
        if res["status"] == "ingested":
            ingested += 1
        else:
            skipped += 1
        hour_key = rec["capture_timestamp"][:13]
        by_hour[(rec["camera_id"], hour_key)].append(rec)

    official_written = 0
    for group in by_hour.values():
        best = select_best_capture(group)
        if best and ANALYTICS_BUCKET:
            mapped_rows = []
            for r in best["rows"]:
                off_id, off_name = resolve_sku_alias(r.get("sku_id"), r.get("sku_name"), aliases)
                mapped_rows.append({**r, "sku_id": off_id, "sku_name": off_name})
            _write_official_to_s3(s3_client, best, mapped_rows)
            official_written += 1

    return {
        "action": "backfill_from_table",
        "scanned": len(items),
        "ingested": ingested,
        "skipped_duplicates": skipped,
        "official_hourly_written": official_written,
    }


def _handle_hourly_official(s3_client, ddb_resource, hour_prefix: str | None = None) -> dict[str, Any]:
    """Select one official capture per camera for one ICT hour and archive it to S3: the previous hour, or
    hour_prefix (YYYY-MM-DDTHH) when run by hand for a past one. Each camera's captures of the hour are found by
    their id (captures_in_hour), as the Model page finds them: one scan of the whole captures table read only its
    first page, so from 23/11 on the hour was missed and S3 got no official output."""
    if hour_prefix:
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}T\d{2}", hour_prefix):
            raise ValueError(f"hour_prefix must be YYYY-MM-DDTHH, not {hour_prefix!r}")
        hour, id_hour = hour_prefix, f"{hour_prefix[:10].replace('-', '')}-{hour_prefix[11:13]}"
    else:
        id_hour = previous_hour(datetime.now(UTC))
        hour = f"{id_hour[:4]}-{id_hour[4:6]}-{id_hour[6:8]}T{id_hour[9:11]}"

    written = 0
    for camera_id, store_code in cameras(ddb_resource):
        group = [_normalize_record(raw) for raw in captures_in_hour(ddb_resource, camera_id, store_code, id_hour)]
        best = select_best_capture(group)
        if best and ANALYTICS_BUCKET:
            _write_official_to_s3(s3_client, best, best["rows"])
            written += 1

    return {"action": "select_hourly_official", "hour": hour, "official_written": written}
