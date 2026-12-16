"""Ingestion / Result Writer Lambda (Platform B — NHAT-P01).

Receives captures from:
1. SQS queue subscribed to S3 Event notifications for results/<camera>/<date>/<capture_id>.json
2. Direct invocation:
   - {"action": "ingest_record", "record": {...}, "source_bucket": "..."}
   - {"action": "backfill_from_table", "source_table": "...", "source_bucket": "...", "limit": 50}
   - {"action": "select_hourly_official"} (EventBridge hourly); with "hour_prefix": "YYYY-MM-DDTHH" by hand,
     the official capture of that past hour only
   - {"action": "shelf_tick", "now": <ISO, optional>} (EventBridge every 5 minutes: Dashboard shelf metrics, and an
     e-mail when an open store stops sending captures)
   - {"action": "shelf_recompute", "store_id": "...", "days": 15, "now": <ISO, optional>}
"""

from __future__ import annotations

import json
import random
from datetime import UTC, datetime
from typing import Any

import shelf
from ingest_captures import _normalize_record, ingest_candidate, ingest_capture, master_aliases
from ingest_core import PHOTO_S3_CONFIG, _aws_clients, _now_of, previous_hour
from ingest_frames import _handle_backfill_health, _run_hour
from ingest_official import _handle_backfill, _handle_hourly_official
from ingest_recompute import shelf_recompute
from ingest_tick import shelf_tick


def lambda_handler(event: dict[str, Any], _context: Any = None) -> dict[str, Any]:
    shelf_run = event.get("action") in ("shelf_tick", "shelf_recompute")  # these copy event photos
    s3_client, ddb_resource = _aws_clients(PHOTO_S3_CONFIG if shelf_run else None)

    # 0. Dashboard shelf metrics: EventBridge every 5 minutes, or a recompute run by hand
    if event.get("action") == "shelf_tick":
        return shelf_tick(s3_client, ddb_resource, _now_of(event))
    if event.get("action") == "shelf_recompute":
        days = int(event.get("days") or shelf.RECOMPUTE_DAYS)
        return shelf_recompute(s3_client, ddb_resource, event["store_id"], days, _now_of(event))

    # 1. EventBridge hourly run: first the Model page's frame to label and hourly health, then the official capture
    #    of the hour. By hand with hour_prefix: the official capture of that past hour only (its frames to label
    #    were the scheduled run's job)
    if event.get("source") == "aws.events" or event.get("action") == "select_hourly_official":
        if event.get("hour_prefix") and event.get("source") != "aws.events":
            return _handle_hourly_official(s3_client, ddb_resource, str(event["hour_prefix"]))
        model_page = _run_hour(s3_client, ddb_resource, previous_hour(datetime.now(UTC)), random.Random())
        return {**_handle_hourly_official(s3_client, ddb_resource), "model_page": model_page}

    if event.get("action") == "sample_audits":
        hour = event.get("hour") or previous_hour(datetime.now(UTC))
        return {"action": "sample_audits", **_run_hour(s3_client, ddb_resource, hour, random.Random())}

    if event.get("action") == "backfill_model_health":
        return _handle_backfill_health(event, s3_client, ddb_resource)

    # 2. Direct backfill invocation
    if event.get("action") == "backfill_from_table":
        return _handle_backfill(event, s3_client, ddb_resource)

    # 3. Direct single record invocation
    if event.get("action") == "ingest_record":
        rec = _normalize_record(event["record"], source_bucket=event.get("source_bucket", ""))
        return ingest_capture(
            rec, s3_client=s3_client, ddb_resource=ddb_resource, write_analytics=bool(event.get("official"))
        )

    # 4. SQS batch wrapping S3 Event notifications; the SKU Master's labels are read once per batch, on its first capture
    processed = []
    aliases: dict[str, tuple[str, str]] | None = None
    for sqs_record in event.get("Records", []):
        body = json.loads(sqs_record["body"])
        s3_events = body.get("Records", [])
        for s3_ev in s3_events:
            bucket = s3_ev["s3"]["bucket"]["name"]
            key = s3_ev["s3"]["object"]["key"]
            if not key.startswith("results/") or not key.endswith(".json"):
                continue
            obj = s3_client.get_object(Bucket=bucket, Key=key)
            raw = json.loads(obj["Body"].read().decode("utf-8"))
            if key.endswith(".candidate.json"):  # a candidate release's boxes for a capture, not a capture
                processed.append(ingest_candidate(raw, ddb_resource))
                continue
            rec = _normalize_record(raw, source_bucket=bucket)
            if aliases is None:
                aliases = master_aliases(ddb_resource)
            processed.append(ingest_capture(rec, s3_client=s3_client, ddb_resource=ddb_resource, aliases=aliases))

    return {"processed": len(processed), "results": processed}
