"""Keeping applied to the audits table (spec docs/superpowers/specs/2026-12-02-label-studio-design.md; the rule itself
is keep.py): which frames of a camera's day take part and in which order, the plan of one frame, the row of a frame the
system closes, and the walk that closes every frame with nothing to ask up to the first one that needs a person.

A frame is a whole audit: the row with ai_boxes_json, verdicts_json and missed_json read into ai_boxes, verdicts and
missed, plus the verdicts_json and missed_json texts it was read with. Its day is capture_timestamp[:10], its camera
camera_id. Only an hourly frame (AUD-, TRN-) that nobody has worked on receives kept answers and closes by itself; a
done frame of every other kind gives. A check sheet takes no part at all.
"""

from __future__ import annotations

import json
from typing import Any

import blind_labels
import keep
import label_checks
from boto3.dynamodb.conditions import Key
from botocore.exceptions import ClientError
from common import from_dynamodb

_HOURLY = ("AUD-", "TRN-")
# What a person, an agent, a re-judge or a label route leaves on a frame: a pending frame carrying any of them (the key
# present, whatever its value) is touched and outside keeping (Ruling R22). Every name of ops/close_frames.py MARKS is
# here (tests/test_keep_store.py checks it), plus what every label route writes beside them.
MARKS = (
    "labeled_by",
    "labeled_at",
    "agent_answers_json",
    "verdicts_before_blind_json",
    "verdicts_before_bbq_json",
    "bbq_answered_at",
    "misses_checked",
    "answer_key",
    "skip_reason",
    "fill_agent_answers_json",
    "fill_answered_at",
    "bbq_agent_answers_json",
    "agent_missed_json",
    "labeled_by_before_blind",
    "rejudge_requested_at",
    "label_rule",
    "keep_closed",
)
_TEXTS = ("verdicts_json", "missed_json")  # the answers as read: the close writes only over these very texts


def is_hourly(frame: dict) -> bool:
    """A scoring or training frame of the hour (AUD-, TRN-), never a check sheet."""
    return str(frame.get("audit_id", "")).startswith(_HOURLY) and not label_checks.is_sheet(frame)


def resolved(frame: dict) -> bool:
    """Done or skipped: nothing more is waiting on it."""
    return frame.get("status") in ("done", "skipped")


def touched(frame: dict) -> bool:
    """Somebody or something has worked on the frame: it holds an answer or a missed mark (Ruling R21), or carries any
    of MARKS (Ruling R22). Keeping neither plans nor closes it: a person answers every box."""
    return bool(frame.get("verdicts")) or bool(frame.get("missed")) or any(name in frame for name in MARKS)


def _frame_of(item: dict[str, Any]) -> dict[str, Any]:
    """A row as a frame: its JSON fields read, the answer texts it was read with and every mark kept (the other JSON
    texts are left out)."""
    row = from_dynamodb(item)
    frame = {k: v for k, v in row.items() if not k.endswith("_json") or k in _TEXTS or k in MARKS}
    frame["ai_boxes"] = json.loads(row.get("ai_boxes_json") or "[]")
    frame["verdicts"] = json.loads(row.get("verdicts_json") or "[]")
    frame["missed"] = json.loads(row.get("missed_json") or "[]")
    return frame


def _query_prefix(table, store_id: str, prefix: str) -> list[dict[str, Any]]:
    """Every row of the store whose audit id starts with `prefix`, page after page."""
    condition = Key("store_id").eq(store_id) & Key("audit_id").begins_with(prefix)
    resp = table.query(KeyConditionExpression=condition)
    items = list(resp.get("Items", []))
    while "LastEvaluatedKey" in resp:
        resp = table.query(KeyConditionExpression=condition, ExclusiveStartKey=resp["LastEvaluatedKey"])
        items.extend(resp.get("Items", []))
    return items


def _order(frame: dict) -> tuple[str, str]:
    return str(frame.get("capture_timestamp") or ""), str(frame.get("audit_id", ""))


def day_frames(table, store_id: str, camera_id: str, day: str) -> list[dict]:
    """The camera's frames of that day (yyyy-mm-dd) of every kind but check sheets, by capture time then audit id. The
    hourly and comparison ids carry camera and day (CMP-<camera>-<yyyymmdd>-n); review rows are read for the camera and
    kept by their day. A row counts only when its own camera_id and day are these (one camera's id may start
    another's)."""
    ymd = day.replace("-", "")
    prefixes = (f"AUD-{camera_id}-{ymd}", f"TRN-{camera_id}-{ymd}", f"CMP-{camera_id}-{ymd}-", f"REV-{camera_id}-")
    frames = [
        _frame_of(item)
        for prefix in prefixes
        for item in _query_prefix(table, store_id, prefix)
        if item.get("camera_id") == camera_id
        and str(item.get("capture_timestamp") or "")[:10] == day
        and not label_checks.is_sheet(item)
    ]
    return sorted(frames, key=_order)


def plan_for(
    frames: list[dict], audit_id: str, catalog: set[str], rule: str, *, lost_on: bool
) -> keep.FramePlan | None:
    """The keep plan of one frame of `frames` (day_frames: one camera, one day, in order), or None when it gets none
    and every box is asked: it is not among them, not hourly, not pending, touched (a label rule, under `rule` or any
    other, is one of the marks), or an hourly frame captured before it is not done or skipped yet."""
    index = next((i for i, f in enumerate(frames) if f.get("audit_id") == audit_id), None)
    if index is None:
        return None
    frame = frames[index]
    if not is_hourly(frame) or frame.get("status") != "pending" or touched(frame):
        return None
    before = [f for f in frames[:index] if not label_checks.is_sheet(f)]
    hourly = [f for f in before if is_hourly(f)]
    if not all(resolved(f) for f in hourly):
        return None
    earlier = [unit for f in before if f.get("status") == "done" for unit in keep.units_of(f)]
    previous = next((f for f in reversed(hourly) if f.get("status") == "done"), None)
    run = 0
    for f in reversed(hourly):  # the frames the system closed directly before this one; any other ends the run
        if f.get("keep_closed") is not True:
            break
        run += 1
    return keep.plan_frame(frame, earlier, previous, catalog, lost_on=lost_on, run_before=run)


def _may_close(frame: dict, plan: keep.FramePlan) -> bool:
    """A pending hourly frame nobody has worked on, with boxes and its display in view, whose plan (of these very
    boxes) has nothing to ask."""
    boxes = frame.get("ai_boxes") or []
    return (
        is_hourly(frame)
        and frame.get("status") == "pending"
        and not touched(frame)
        and bool(boxes)
        and frame.get("display_visible") is not False
        and keep.nothing_to_ask(plan)
        and [b.get("box_id") for b in boxes] == [b.box_id for b in plan.boxes]
    )


def kept_verdict(box: dict, kept: keep.BoxPlan, look_alikes) -> dict:
    """The stored verdict of the answer `kept` gives `box`: stored as if a person had just picked that answer on this
    box (keep.browser_verdict, blind_labels.normalise_answers), and naming where a person gave it (`kept_from`, set
    after the normalising so it is there whatever that does). The system's close and a person's save store a kept
    answer through this one function."""
    nameless = bool(box.get("needs_flavour")) or look_alikes.hidden(box.get("sku_id"))
    sent = keep.browser_verdict(box, kept.answer, nameless)
    (verdict,) = blind_labels.normalise_answers([box], [sent], look_alikes)
    return {**verdict, "kept_from": kept.source}


def close_frame(table, frame: dict, plan: keep.FramePlan, look_alikes, rule: str, now: str) -> bool:
    """Stores the frame as labelled by the system (keep.KEPT_BY) with its plan's kept answers and marks; True when it
    did. Each kept answer is stored as kept_verdict stores it (as if a person had just picked it on that box, naming
    where a person gave it). It never sets misses_checked.
    A frame that may not close, a touched one among them, is left alone (it goes to a person). The write happens only
    if the row is still as it was read: pending, the same verdicts_json and missed_json texts, and none of MARKS on it;
    otherwise False and nothing is changed."""
    if not _may_close(frame, plan):
        return False
    by_id = {b.box_id: b for b in plan.boxes}
    verdicts = [kept_verdict(box, by_id[box["box_id"]], look_alikes) for box in frame["ai_boxes"]]
    missed = list(plan.marks)
    new = {
        "verdicts_json": json.dumps(verdicts, separators=(",", ":")),
        "missed_json": json.dumps(missed, separators=(",", ":")),
        "status": "done",
        "labeled_by": keep.KEPT_BY,
        "labeled_at": now,
        "label_rule": rule,
        "keep_closed": True,
    }
    names = {f"#{name}": name for name in (*new, *MARKS)}
    values: dict[str, Any] = {f":set_{name}": value for name, value in new.items()}
    values[":pending"] = "pending"
    conditions = ["#status = :pending"]
    for name in _TEXTS:
        if frame.get(name) is None:
            conditions.append(f"attribute_not_exists(#{name})")
        else:
            values[f":read_{name}"] = frame[name]
            conditions.append(f"#{name} = :read_{name}")
    conditions += [f"attribute_not_exists(#{mark})" for mark in MARKS]  # none was there when read (not touched)
    try:
        table.update_item(
            Key={"store_id": frame["store_id"], "audit_id": frame["audit_id"]},
            UpdateExpression="SET " + ", ".join(f"#{name} = :set_{name}" for name in new),
            ConditionExpression=" AND ".join(conditions),
            ExpressionAttributeNames=names,
            ExpressionAttributeValues=values,
        )
    except ClientError as exc:
        if exc.response.get("Error", {}).get("Code") == "ConditionalCheckFailedException":
            return False  # someone saved, marked or changed the row since it was read: theirs stands
        raise
    frame.update(
        status="done",
        verdicts=verdicts,
        missed=missed,
        labeled_by=keep.KEPT_BY,
        labeled_at=now,
        label_rule=rule,
        keep_closed=True,
        verdicts_json=new["verdicts_json"],
        missed_json=new["missed_json"],
    )
    return True


def advance_day(
    table, frames: list[dict], catalog: set[str], look_alikes, rule: str, now: str, *, lost_on: bool
) -> list[str]:
    """Walks the pending hourly frames of `frames` (day_frames) in capture order and closes each one that nobody has
    worked on, with boxes, its display in view and nothing to ask; a closed frame counts as done and as closed by the
    system for the next one. The walk stops at the first frame it does not close; a frame that is not pending and
    hourly is passed over and never touched. Returns the audit ids closed, in order."""
    closed: list[str] = []
    for frame in frames:
        if not is_hourly(frame) or frame.get("status") != "pending":
            continue
        plan = plan_for(frames, frame["audit_id"], catalog, rule, lost_on=lost_on)
        if plan is None or not close_frame(table, frame, plan, look_alikes, rule, now):
            break
        closed.append(frame["audit_id"])
    return closed
