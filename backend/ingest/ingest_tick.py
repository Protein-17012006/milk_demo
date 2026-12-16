"""What runs for every store each five minutes: a step of a recompute that was asked for, the new checks, the watch."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from common import scan_all
from ingest_captures import master_aliases
from ingest_core import STORE_LIST_TABLE
from ingest_recompute import recompute_step
from ingest_shelf import shelf_store_tick
from ingest_watch import watch_captures


def shelf_tick(s3_client, ddb_resource, now_utc: datetime) -> dict[str, Any]:
    """Each store's new checks, shelf state, events and rollups; returns how many checks each store got."""
    aliases = master_aliases(ddb_resource)
    made: dict[str, int] = {}
    out: dict[str, Any] = {"action": "shelf_tick", "stores": made}
    for store in scan_all(ddb_resource.Table(STORE_LIST_TABLE)):
        store_id = store["store_id"]
        sent = watch_captures(ddb_resource, store, now_utc)  # first: the rest may run long
        if sent:
            out.setdefault("watch", {})[store_id] = sent
        if store.get("shelf_recompute_requested_at"):
            step = recompute_step(s3_client, ddb_resource, store, now_utc, aliases)
            out.setdefault("recompute", {})[store_id] = step
            if step["done"]:  # the last day it replayed reaches the newest closed bucket
                made[store_id] = step["checks"]
                continue
        made[store_id] = shelf_store_tick(s3_client, ddb_resource, store, now_utc, aliases)
    return out
