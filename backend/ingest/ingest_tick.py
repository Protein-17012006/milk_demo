"""What runs for every store each five minutes: the watch, the new checks, then a step of a recompute asked for."""

from __future__ import annotations

import time
from datetime import datetime
from typing import Any

from common import scan_all
from ingest_captures import master_aliases
from ingest_core import STORE_LIST_TABLE
from ingest_recompute import STEP_SECONDS, recompute_step
from ingest_shelf import shelf_store_tick
from ingest_watch import watch_captures


def shelf_tick(s3_client, ddb_resource, now_utc: datetime) -> dict[str, Any]:
    """Each store's new checks, shelf state, events and rollups; returns how many checks each store got. Recomputes
    come after every store's new checks and share STEP_SECONDS: one that is slow or fails costs no store its numbers of
    now. A failure is left to fail the run, so the errors alarm tells of it."""
    aliases = master_aliases(ddb_resource)
    made: dict[str, int] = {}
    out: dict[str, Any] = {"action": "shelf_tick", "stores": made}
    stores = scan_all(ddb_resource.Table(STORE_LIST_TABLE))
    for store in stores:
        store_id = store["store_id"]
        sent = watch_captures(ddb_resource, store, now_utc)  # first: the rest may run long
        if sent:
            out.setdefault("watch", {})[store_id] = sent
        made[store_id] = shelf_store_tick(s3_client, ddb_resource, store, now_utc, aliases)

    started = time.monotonic()
    for store in stores:
        left = STEP_SECONDS - (time.monotonic() - started)
        if left <= 0:  # the next tick goes on
            break
        if store.get("shelf_recompute_requested_at"):
            step = recompute_step(s3_client, ddb_resource, store, now_utc, aliases, seconds=left)
            out.setdefault("recompute", {})[store["store_id"]] = step
    return out
