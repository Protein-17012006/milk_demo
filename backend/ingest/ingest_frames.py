"""The frames drawn for people to label each hour, the frames a training run asks for, and the model's hourly health."""

from __future__ import annotations

import json
import os
import random
import re
import time
from datetime import UTC, datetime, timedelta
from typing import Any

import compare
import label_signals
import shelf
from boto3.dynamodb.conditions import Attr, Key
from botocore.exceptions import ClientError
from common import from_dynamodb, query_all, to_dynamodb_safe
from ingest_core import (
    ANALYTICS_BUCKET,
    AUDITS_TABLE,
    CAPTURE_TTL_DAYS,
    CAPTURES_TABLE,
    CORRECTIONS_TABLE,
    HEALTH_TTL_DAYS,
    ICT,
    MODEL_HEALTH_TABLE,
    MODEL_VERSIONS_TABLE,
    STORE_LIST_TABLE,
    cameras,
    captures_in_hour,
    previous_hour,
)
from model_health import capture_boxes, hour_stats
from model_versions import STATE_ID


def parallel_candidate(ddb_resource, camera_id: str) -> str | None:
    """The release that runs in parallel with the live one on this camera, by the model-versions table: the
    candidate of the state row, when its own row says its parallel run has started. None otherwise."""
    if not MODEL_VERSIONS_TABLE:
        return None
    table = ddb_resource.Table(MODEL_VERSIONS_TABLE)
    state = table.get_item(Key={"camera_id": camera_id, "version_id": STATE_ID}).get("Item") or {}
    version = state.get("candidate")
    if not version:
        return None
    row = table.get_item(Key={"camera_id": camera_id, "version_id": version}).get("Item") or {}
    return str(version) if row.get("status") == "parallel" else None


def _write_frame_audit(
    s3_client,
    table,
    audit_id: str,
    purpose: str,
    pick: dict[str, Any],
    camera_id: str,
    candidate: str | None = None,
    extra: dict[str, Any] | None = None,
) -> str | None:
    """Copies the picked capture's frame to the analytics bucket and writes a pending audit of that purpose, with
    what the worker's display check said of the capture: display_visible, and display_score when the check had one
    (the Model page's display check counts only the frames it judged). Returns the audit id, or None when the audit
    already exists.

    A scoring or comparison frame of a capture that `candidate` (the release running in parallel) has also read
    shows the boxes of both releases as one set (compare.merge_boxes) and keeps the candidate's id; a training
    frame, and any frame the candidate has not read, shows the live release's boxes as always. `extra` is written
    onto the audit as it is (why a training frame was picked)."""
    both = (
        purpose in ("scoring", "compare")
        and bool(candidate)
        and pick.get("candidate_version") == candidate
        and pick.get("candidate_detections_json") is not None
    )
    boxes = compare.frame_boxes(pick, candidate) if both else capture_boxes(pick)
    filename = pick.get("image_filename") or pick["image_key"].rsplit("/", 1)[-1]
    image_key = f"audits/frames/{camera_id}/{pick['capture_timestamp'][:10]}/{filename}"
    s3_client.copy_object(
        Bucket=ANALYTICS_BUCKET, Key=image_key, CopySource={"Bucket": pick["source_bucket"], "Key": pick["image_key"]}
    )
    try:
        table.put_item(
            Item=to_dynamodb_safe(
                {
                    "store_id": pick["store_id"],
                    "audit_id": audit_id,
                    "purpose": purpose,
                    "camera_id": camera_id,
                    "capture_id": pick["capture_id"],
                    "capture_timestamp": pick["capture_timestamp"],
                    "image_key": image_key,
                    "model_version": pick.get("model_version") or "unknown",
                    **({"candidate_version": candidate} if both else {}),
                    "pipeline": pick.get("pipeline", ""),
                    "display_visible": pick.get("display_visible", True) is not False,
                    **({"display_score": pick["display_score"]} if pick.get("display_score") is not None else {}),
                    "status": "pending",
                    "sampled_at": datetime.now(ICT).isoformat(timespec="seconds"),
                    "ai_boxes_json": json.dumps(boxes, separators=(",", ":")),
                    "verdicts_json": "[]",
                    "missed_json": "[]",
                    **(extra or {}),
                }
            ),
            ConditionExpression="attribute_not_exists(audit_id)",
        )
    except ClientError as exc:
        if exc.response.get("Error", {}).get("Code") == "ConditionalCheckFailedException":
            return None
        raise
    return audit_id


def _frames_in_opening_hours(items: list[dict[str, Any]], store: dict[str, Any] | None) -> list[dict[str, Any]]:
    """The captures that have a frame, in id order; with the store's hours known, only those taken while it is open."""
    with_frame = sorted((it for it in items if it.get("image_key")), key=lambda it: it["capture_id"])
    if store and store.get("open_time") and store.get("close_time"):
        with_frame = [
            it
            for it in with_frame
            if shelf.is_open(shelf.bucket_of(it["capture_timestamp"]), store["open_time"], store["close_time"])
        ]
    return with_frame


def sample_compare(
    s3_client,
    ddb_resource,
    camera_id: str,
    items: list[dict[str, Any]],
    hour: str,
    rng: random.Random,
    store: dict[str, Any] | None,
    candidate: str | None,
) -> list[str]:
    """A comparison frame (CMP-<camera>-<YYYYMMDD>-<n>) for one camera-hour, while `candidate` runs in parallel:
    one capture, picked at random among those of the hour that both releases read differently and that is not
    the hour's scoring or training frame. At most compare.CMP_PER_DAY a day, and one an hour however often the
    hour is sampled. Comparison frames are never scored. Returns the audit id created now, if any."""
    if not candidate:
        return []
    differing = [
        it
        for it in _frames_in_opening_hours(items, store)
        if it.get("candidate_version") == candidate and compare.differs(compare.frame_boxes(it, candidate))
    ]
    if not differing:
        return []
    table = ddb_resource.Table(AUDITS_TABLE)
    store_id = differing[0]["store_id"]
    prefix = f"CMP-{camera_id}-{hour[:8]}-"
    today = query_all(table, KeyConditionExpression=Key("store_id").eq(store_id) & Key("audit_id").begins_with(prefix))
    of_this_hour = {it["capture_id"] for it in items}
    if len(today) >= compare.CMP_PER_DAY or any(a.get("capture_id") in of_this_hour for a in today):
        return []
    taken = set()
    for audit_id in (f"AUD-{camera_id}-{hour}", f"TRN-{camera_id}-{hour}"):
        other = table.get_item(Key={"store_id": store_id, "audit_id": audit_id}).get("Item")
        if other:
            taken.add(other.get("capture_id"))
    free = [it for it in differing if it["capture_id"] not in taken]
    if not free:
        return []
    audit_id = f"{prefix}{len(today) + 1}"
    written = _write_frame_audit(s3_client, table, audit_id, "compare", rng.choice(free), camera_id, candidate)
    return [audit_id] if written else []


def pending_requests(ddb_resource, store_id: str) -> list[dict[str, Any]]:
    """Corrections of the store that still ask for the frame of their reading (label_request "pending"), oldest
    first. None when this Lambda is not told the corrections table."""
    if not CORRECTIONS_TABLE:
        return []
    rows = query_all(
        ddb_resource.Table(CORRECTIONS_TABLE),
        KeyConditionExpression=Key("store_id").eq(store_id),
        FilterExpression=Attr("label_request").eq("pending"),
    )
    return sorted((r for r in rows if r.get("capture_id")), key=lambda r: r["correction_id"])


def _close_requests(ddb_resource, rows: list[dict[str, Any]], status: str, **fields: str) -> None:
    """Answers these corrections' requests: "queued" with label_audit_id, or "dropped" with label_request_note."""
    table = ddb_resource.Table(CORRECTIONS_TABLE)
    values = {"label_request": status, **fields}
    for row in rows:
        table.update_item(
            Key={"store_id": row["store_id"], "correction_id": row["correction_id"]},
            UpdateExpression="SET " + ", ".join(f"#{k} = :{k}" for k in values),
            ExpressionAttributeNames={f"#{k}": k for k in values},
            ExpressionAttributeValues={f":{k}": v for k, v in values.items()},
        )
        row["label_request"] = status


_CAPTURE_ID = re.compile(r"CAP-[A-Za-z0-9]+-(?P<day>\d{8})-(?P<time>\d{6})(?:-\d+)?")


def _capture_hour(capture_id: Any) -> str | None:
    """YYYYMMDD-HH of a capture id (CAP-<code>-<YYYYMMDD>-<HHMMSS>[-n]); None when the value is not one."""
    found = _CAPTURE_ID.fullmatch(capture_id) if isinstance(capture_id, str) else None
    return f"{found['day']}-{found['time'][:2]}" if found else None


def _rows_expired(capture_hour: str, hour: str) -> bool:
    """Whether a capture of that hour is older than capture rows are kept, seen from the hour being sampled."""
    taken = datetime.strptime(capture_hour[:8], "%Y%m%d")
    return taken + timedelta(days=CAPTURE_TTL_DAYS) < datetime.strptime(hour[:8], "%Y%m%d")


def _serve_one(
    s3_client,
    ddb_resource,
    camera_id: str,
    store_id: str,
    training_id: str,
    hour: str,
    request: dict[str, Any],
    requests: list[dict[str, Any]],
) -> bool | None:
    """One request against this camera-hour's training slot. None: go on to the next request (this one was
    answered, dropped or left waiting). True: its frame is now the hour's training frame. False: the slot was
    taken meanwhile, so no request is served this hour."""
    capture_id = request["capture_id"]
    same = [r for r in requests if r["capture_id"] == capture_id and r["label_request"] == "pending"]
    capture_hour = _capture_hour(capture_id)
    if capture_hour is None:
        _close_requests(ddb_resource, same, "dropped", label_request_note="the reading has no usable frame")
        return None
    if capture_hour > hour:
        # A reading of a later hour than the one being sampled (the run for hour h happens during h+1): that
        # hour's own run serves it, after its scoring frame is drawn. Served now, the capture could be drawn again
        # as that hour's scoring frame, and one picture would be both a training and a scoring frame.
        return None
    captures = ddb_resource.Table(CAPTURES_TABLE)
    pick = from_dynamodb(captures.get_item(Key={"camera_id": camera_id, "capture_id": capture_id}).get("Item"))
    if not pick:
        # another camera's capture, or a row that has expired (rows live CAPTURE_TTL_DAYS, less than the frames)
        if _rows_expired(capture_hour, hour):
            note = "the reading is older than the captures kept"
            _close_requests(ddb_resource, same, "dropped", label_request_note=note)
        return None
    if not pick.get("image_key") or not shelf.sees_shelf(pick):
        _close_requests(ddb_resource, same, "dropped", label_request_note="the reading has no usable frame")
        return None
    audits = ddb_resource.Table(AUDITS_TABLE)
    existing = query_all(
        audits,
        KeyConditionExpression=Key("store_id").eq(store_id),
        FilterExpression=Attr("capture_id").eq(capture_id),
    )
    if existing:
        _close_requests(ddb_resource, same, "queued", label_audit_id=min(a["audit_id"] for a in existing))
        return None
    why = {"picked_by": "correction", "correction_id": request["correction_id"]}
    try:
        written = _write_frame_audit(s3_client, audits, training_id, "training", pick, camera_id, extra=why)
    except ClientError as exc:
        if exc.response.get("Error", {}).get("Code") not in ("NoSuchKey", "404"):
            raise
        _close_requests(ddb_resource, same, "dropped", label_request_note="the frame is no longer kept")
        return None
    if written:
        _close_requests(ddb_resource, same, "queued", label_audit_id=training_id)
    return bool(written)


def serve_label_request(s3_client, ddb_resource, camera_id: str, store_id: str, training_id: str, hour: str) -> bool:
    """Gives this camera-hour's training frame to the oldest correction that asks for the frame of its reading
    (operations-loop design 5.4): one request an hour, so the day's number of frames does not grow. True when the
    training audit `training_id` was written from a corrected reading's capture.

    A request is left waiting when its capture is another camera's, or was taken in a later hour than `hour`. It
    is dropped, with the reason on the correction, when its reading has no frame a labeller could use, when its
    capture id is not one, or when its capture row has expired. One whose frame is already an audit is answered
    with that audit. Corrections of the same capture are answered together. A request that raises is logged and
    left waiting; the next one is tried."""
    requests = pending_requests(ddb_resource, store_id)
    for request in requests:
        if request["label_request"] != "pending":  # answered with an earlier request of the same capture
            continue
        try:
            served = _serve_one(s3_client, ddb_resource, camera_id, store_id, training_id, hour, request, requests)
        except Exception as exc:  # noqa: BLE001 - one request that cannot be handled must not block the others
            failed = {"label_request_failed": request.get("correction_id"), "camera_id": camera_id, "hour": hour}
            print(json.dumps({**failed, "error": repr(exc)}))
            continue
        if served is not None:
            return served
    return False


def sample_frames(
    s3_client,
    ddb_resource,
    camera_id: str,
    items: list[dict[str, Any]],
    hour: str,
    rng: random.Random,
    store: dict[str, Any] | None,
    candidate: str | None = None,
) -> list[str]:
    """Picks, for one camera-hour, a scoring frame (AUD-, any capture with a frame, at random) and a training frame
    (TRN-, a different capture that sees the shelf: the zone check passed or sure boxes are anywhere in the frame). The training frame follows signals (operations-loop
    design 5.4): the frame of a reading someone corrected, else the frame whose count strays from its sampling
    window, else a random one; the audit says which in picked_by. A capture that is already a frame to label (a
    correction's request can make it one in another hour's run) is drawn for neither: one picture is never both a
    scoring and a training frame. Frames outside the store's opening hours are not sampled. Returns the audit ids
    created now (0, 1 or 2); an existing audit is left alone."""
    with_frame = _frames_in_opening_hours(items, store)
    if not with_frame:
        return []
    table = ddb_resource.Table(AUDITS_TABLE)
    store_id = with_frame[0]["store_id"]
    scoring_id, training_id = f"AUD-{camera_id}-{hour}", f"TRN-{camera_id}-{hour}"
    created: list[str] = []
    audited = {
        a.get("capture_id")
        for a in query_all(
            table,
            KeyConditionExpression=Key("store_id").eq(store_id),
            FilterExpression=Attr("capture_id").begins_with(
                os.path.commonprefix([it["capture_id"] for it in with_frame])
            ),
            ProjectionExpression="capture_id",
        )
    }

    scoring = table.get_item(Key={"store_id": store_id, "audit_id": scoring_id}).get("Item")
    if scoring:
        scoring_capture = scoring.get("capture_id")
    else:
        scoring_capture = None
        free = [it for it in with_frame if it["capture_id"] not in audited]
        if free:
            pick = rng.choice(free)
            scoring_capture = pick["capture_id"]
            if _write_frame_audit(s3_client, table, scoring_id, "scoring", pick, camera_id, candidate):
                created.append(scoring_id)

    if not table.get_item(Key={"store_id": store_id, "audit_id": training_id}).get("Item"):
        try:
            requested = serve_label_request(s3_client, ddb_resource, camera_id, store_id, training_id, hour)
        except Exception as exc:  # noqa: BLE001 - a request that cannot be served must not cost the hour its frame
            print(json.dumps({"label_request_failed": camera_id, "hour": hour, "error": repr(exc)}))
            requested = False
        if requested:
            return [*created, training_id]
        seeing = [
            it
            for it in with_frame
            if shelf.sees_shelf(it) and it["capture_id"] != scoring_capture and it["capture_id"] not in audited
        ]
        if seeing:
            # a window's median is taken over all its frames, the scoring frame included
            jumps = label_signals.count_jumps(with_frame, capture_boxes)
            pick, picked_by = label_signals.pick_training(seeing, jumps, rng)
            if _write_frame_audit(
                s3_client, table, training_id, "training", pick, camera_id, extra={"picked_by": picked_by}
            ):
                created.append(training_id)
    return created


def record_health(ddb_resource, camera_id: str, hour: str, items: list[dict[str, Any]]) -> None:
    """The camera-hour's health row. While a candidate reads the hour too, "candidates" keeps both releases' box counts:
    the captures expire, this row stays."""
    stats = hour_stats(items)
    if not stats["captures"]:
        return
    tally = compare.box_tally(items)
    ddb_resource.Table(MODEL_HEALTH_TABLE).put_item(
        Item=to_dynamodb_safe(
            {
                "camera_id": camera_id,
                "hour": hour,
                **stats,
                **({"candidates": tally} if tally else {}),
                "expires_at": int(time.time()) + HEALTH_TTL_DAYS * 86400,
            }
        )
    )


def _run_hour(s3_client, ddb_resource, hour: str, rng: random.Random, sample: bool = True) -> dict[str, Any]:
    audits, health = [], 0
    for camera_id, store_code in cameras(ddb_resource):
        try:
            items = captures_in_hour(ddb_resource, camera_id, store_code, hour)
            if not items:
                continue
            record_health(ddb_resource, camera_id, hour, items)
            health += 1
            if sample:
                store = from_dynamodb(
                    ddb_resource.Table(STORE_LIST_TABLE).get_item(Key={"store_id": items[0]["store_id"]}).get("Item")
                )
                candidate = parallel_candidate(ddb_resource, camera_id)
                audits.extend(sample_frames(s3_client, ddb_resource, camera_id, items, hour, rng, store, candidate))
                audits.extend(sample_compare(s3_client, ddb_resource, camera_id, items, hour, rng, store, candidate))
        except Exception as exc:  # noqa: BLE001 - one camera failing must not stop the others
            print(json.dumps({"model_page_hour_failed": camera_id, "hour": hour, "error": repr(exc)}))
    return {"hour": hour, "audits": audits, "health_items": health}


def _handle_backfill_health(event: dict[str, Any], s3_client, ddb_resource) -> dict[str, Any]:
    """Health for the `days` x 24 hours ending at `until` (default: the previous hour); no sampling."""
    until = event.get("until") or previous_hour(datetime.now(UTC))
    end = datetime.strptime(until, "%Y%m%d-%H")
    hours = [(end - timedelta(hours=h)).strftime("%Y%m%d-%H") for h in range(int(event.get("days", 7)) * 24)]
    written = sum(_run_hour(s3_client, ddb_resource, h, random.Random(), sample=False)["health_items"] for h in hours)
    return {"action": "backfill_model_health", "hours": len(hours), "health_items": written}
