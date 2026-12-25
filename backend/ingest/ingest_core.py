"""What the ingest Lambda's parts share: settings from the environment, AWS clients, table reads, cameras and hours."""

from __future__ import annotations

import os
from datetime import UTC, datetime, timedelta, timezone
from typing import Any

import boto3
from boto3.dynamodb.conditions import Key
from botocore.config import Config
from common import from_dynamodb, query_all, scan_all

ICT = timezone(timedelta(hours=7))


REGION = os.environ.get("AWS_REGION", "ap-southeast-1")


CAPTURES_TABLE = os.environ.get("CAPTURES_TABLE", "")


LATEST_STOCK_TABLE = os.environ.get("LATEST_STOCK_TABLE", "")


REVIEW_QUEUE_TABLE = os.environ.get("REVIEW_QUEUE_TABLE", "")


SKU_MASTER_TABLE = os.environ.get("SKU_MASTER_TABLE", "")


ANALYTICS_BUCKET = os.environ.get("ANALYTICS_BUCKET", "")


CAPTURE_TTL_DAYS = int(os.environ.get("CAPTURE_TTL_DAYS", "7"))


AUDITS_TABLE = os.environ.get("AUDITS_TABLE", "")


# Corrections that ask for the frame of their reading; unset, the hourly rule serves no request
CORRECTIONS_TABLE = os.environ.get("CORRECTIONS_TABLE", "")


MODEL_HEALTH_TABLE = os.environ.get("MODEL_HEALTH_TABLE", "")


HEALTH_TTL_DAYS = 90


SHELF_TABLE = os.environ.get("SHELF_TABLE", "")


SHELF_EVENTS_TABLE = os.environ.get("SHELF_EVENTS_TABLE", "")


STORE_LIST_TABLE = os.environ.get("STORE_LIST_TABLE", "")


MODEL_VERSIONS_TABLE = os.environ.get("MODEL_VERSIONS_TABLE", "")


# The shelf tick and the recompute copy event photos inside this Lambda's 60 s: a hung S3 call gives up fast
PHOTO_S3_CONFIG = Config(connect_timeout=3, read_timeout=10, retries={"max_attempts": 2})


def _aws_clients(s3_config: Config | None = None):
    s3 = boto3.client("s3", region_name=REGION, config=s3_config)
    ddb = boto3.resource("dynamodb", region_name=REGION)
    return s3, ddb


# --- Model page: one random frame per camera-hour to label, and hourly health (spec 2026-11-23) ---------------


def previous_hour(now_utc: datetime) -> str:
    """The last full clock hour in ICT before `now_utc`, as YYYYMMDD-HH (the schedule is not on the hour)."""
    return (now_utc.astimezone(ICT) - timedelta(hours=1)).strftime("%Y%m%d-%H")


def cameras(ddb_resource) -> list[tuple[str, str]]:
    """(camera_id, store code) of every camera that has stock rows; the code comes from CAP-<code>-... ids."""
    found: dict[str, str] = {}
    for item in scan_all(ddb_resource.Table(LATEST_STOCK_TABLE), ProjectionExpression="camera_id, capture_id"):
        parts = str(item.get("capture_id", "")).split("-")
        if item.get("camera_id") and len(parts) > 2 and parts[0] == "CAP":
            found.setdefault(item["camera_id"], parts[1])
    return sorted(found.items())


def captures_in_hour(ddb_resource, camera_id: str, store_code: str, hour: str) -> list[dict[str, Any]]:
    """Captures of one camera in one ICT hour, found by their id (CAP-S01-20261123-13...), not by a scan."""
    table = ddb_resource.Table(CAPTURES_TABLE)
    cond = Key("camera_id").eq(camera_id) & Key("capture_id").begins_with(f"CAP-{store_code}-{hour}")
    resp = table.query(KeyConditionExpression=cond)
    items = resp.get("Items", [])
    while "LastEvaluatedKey" in resp:
        resp = table.query(KeyConditionExpression=cond, ExclusiveStartKey=resp["LastEvaluatedKey"])
        items.extend(resp.get("Items", []))
    return from_dynamodb(items)


# --- Dashboard shelf metrics (spec docs/superpowers/specs/2026-11-24-dashboard-shelf-metrics-design.md) ---


def _now() -> datetime:
    """Current time in ICT; tests replace it."""
    return datetime.now(ICT)


def _now_of(event: dict[str, Any]) -> datetime:
    raw = event.get("now")
    return datetime.fromisoformat(raw).astimezone(UTC) if raw else datetime.now(UTC)


def _store_cameras(ddb_resource, store_id: str) -> list[tuple[str, str]]:
    """(camera_id, store code) of one store's cameras, from its latest_stock rows, as cameras() does."""
    found: dict[str, str] = {}
    rows = query_all(ddb_resource.Table(LATEST_STOCK_TABLE), KeyConditionExpression=Key("store_id").eq(store_id))
    for item in rows:
        parts = str(item.get("capture_id", "")).split("-")
        if item.get("camera_id") and len(parts) > 2 and parts[0] == "CAP":
            found.setdefault(item["camera_id"], parts[1])
    return sorted(found.items())
