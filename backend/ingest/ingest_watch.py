"""Tells the team by e-mail when an open store stops sending captures, and when they are back.

The dead-letter alarm only sees captures that failed. When the camera, the hub or the counting machine stops, nothing
arrives, so nothing fails: this looks at the time of the newest capture instead.
"""

from __future__ import annotations

import json
import os
from datetime import datetime, timedelta
from typing import Any

import boto3
import shelf
from boto3.dynamodb.conditions import Key
from botocore.config import Config
from common import from_dynamodb, query_all
from ingest_core import ICT, REGION, SHELF_TABLE

ALERT_TOPIC_ARN = os.environ.get("ALERT_TOPIC_ARN", "")  # unset: nothing is watched
QUIET_MINUTES = 20  # four readings missed in a row; one or two a day is normal
WATCH_KEY = "alert#no-captures"
# one try and 7 s at most: the tick has 60 s for the shelf, and an e-mail that did not go out is tried at the next one
SEND_CONFIG = Config(connect_timeout=2, read_timeout=5, retries={"total_max_attempts": 1})


def newest_capture(table, store_id: str) -> datetime | None:
    """When the newest capture of any of the store's cameras was taken (ingest keeps it on their display# items)."""
    cond = Key("store_id").eq(store_id) & Key("key").begins_with("display#")
    times = [item["updated_at"] for item in query_all(table, KeyConditionExpression=cond) if item.get("updated_at")]
    return max((datetime.fromisoformat(t) for t in times), default=None)


def _send(subject: str, text: str) -> None:
    sns = boto3.client("sns", region_name=REGION, config=SEND_CONFIG)
    sns.publish(TopicArn=ALERT_TOPIC_ARN, Subject=subject, Message=text)


def _quiet_text(store_id: str, newest: datetime, minutes: int) -> str:
    return (
        f"Cửa hàng {store_id} không có ảnh mới đã {minutes} phút.\n"
        f"Ảnh cuối chụp lúc {newest:%H:%M ngày %d/%m/%Y}.\n\n"
        "Kiểm lần lượt:\n"
        "1. Hub trên AWS có đang bật không (lịch bật 05:45).\n"
        "2. Máy GPU có bật và có mạng không; task milk-worker có đang chạy không.\n"
        "3. Camera ở cửa hàng có điện và mạng không.\n\n"
        "Sẽ có một email nữa khi ảnh về lại."
    )


def watch_captures(ddb_resource, store: dict[str, Any], now_utc: datetime) -> str | None:
    """One e-mail a day for a store that is quiet in its opening hours, one when it sends again. Returns "quiet" or
    "back" when an e-mail went out. Nothing here may cost the tick its numbers: a failure is logged."""
    if not ALERT_TOPIC_ARN:
        return None
    try:
        return _watch(ddb_resource.Table(SHELF_TABLE), store, now_utc.astimezone(ICT))
    except Exception as exc:  # noqa: BLE001
        print(json.dumps({"watch_failed": store.get("store_id"), "error": repr(exc)}))
        return None


def _watch(table, store: dict[str, Any], now: datetime) -> str | None:
    store_id = store["store_id"]
    newest = newest_capture(table, store_id)
    if newest is None:  # no camera has ever sent anything: nothing has stopped
        return None
    newest = newest.astimezone(ICT)
    key = {"store_id": store_id, "key": WATCH_KEY}
    told = from_dynamodb(table.get_item(Key=key).get("Item"))
    # captures kept back while the line was down come in late: newer than the one told of, but not yet "back"
    sends_again = now - newest < timedelta(minutes=QUIET_MINUTES)
    if told and sends_again and newest > datetime.fromisoformat(told["newest"]):
        _send(
            f"Milk: images are back from store {store_id}",
            f"Cửa hàng {store_id} đã gửi ảnh lại, ảnh mới nhất lúc {newest:%H:%M ngày %d/%m/%Y}.",
        )
        table.delete_item(Key=key)
        return "back"

    if not shelf.is_open(shelf.bucket_of(now.isoformat()), store.get("open_time"), store.get("close_time")):
        return None
    opened = datetime.strptime(f"{now:%Y%m%d} {store['open_time']}", "%Y%m%d %H:%M").replace(tzinfo=ICT)
    minutes = int((now - max(newest, opened)).total_seconds() // 60)
    if minutes < QUIET_MINUTES or (told and told["day"] == f"{now:%Y%m%d}"):
        return None
    _send(f"Milk: no new image from store {store_id} for {minutes} minutes", _quiet_text(store_id, newest, minutes))
    expires = int((now + timedelta(days=shelf.CHECK_TTL_DAYS)).timestamp())
    table.put_item(Item={**key, "newest": newest.isoformat(), "day": f"{now:%Y%m%d}", "expires_at": expires})
    return "quiet"
