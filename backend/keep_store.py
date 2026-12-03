"""Keeping applied to the audits table (spec docs/superpowers/specs/2026-12-02-label-studio-design.md; the rule itself
is keep.py): which frames of a camera's day take part and in which order, the plan of one frame, the row of a frame the
system closes, the walk that closes every frame with nothing to ask up to the first one that needs a person, and the
kept answers that follow a source answer a person corrected (rederive). Then, without the table, a planned frame as
the studio shows it and what a person's save of it, or of a frame already done, stores (the API Lambda's
PUT /label/frames reads and writes the rows).

A frame is a whole audit: the row with ai_boxes_json, verdicts_json and missed_json read into ai_boxes, verdicts and
missed, plus the verdicts_json and missed_json texts it was read with. Its day is capture_timestamp[:10], its camera
camera_id. Only an hourly frame (AUD-, TRN-) that nobody has worked on receives kept answers and closes by itself; a
done frame of every other kind gives. A check sheet takes no part at all.
"""

from __future__ import annotations

import copy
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


def _number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _objects(audit_id: str, row: dict[str, Any], name: str) -> list[dict]:
    """The JSON field `name` of the row read: a list of objects, or ValueError naming the audit id."""
    try:
        value = json.loads(row.get(name) or "[]")
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{audit_id}: {name} does not parse ({exc})") from exc
    if not isinstance(value, list) or not all(isinstance(entry, dict) for entry in value):
        raise ValueError(f"{audit_id}: {name} is not a list of objects")
    return value


def _frame_of(item: dict[str, Any]) -> dict[str, Any]:
    """A row as a frame: its JSON fields read, the answer texts it was read with and every mark kept (the other JSON
    texts are left out). ValueError naming the audit id when the row cannot be a frame (Ruling R25): a JSON field that
    does not parse, ai_boxes, verdicts or missed that is not a list of objects, a box without an integer box_id or a
    box of four numbers, a verdict without an integer box_id, a mark without numbers x and y. Other fields are not
    checked."""
    row = from_dynamodb(item)
    audit_id = str(row.get("audit_id"))
    frame = {k: v for k, v in row.items() if not k.endswith("_json") or k in _TEXTS or k in MARKS}
    frame["ai_boxes"] = _objects(audit_id, row, "ai_boxes_json")
    frame["verdicts"] = _objects(audit_id, row, "verdicts_json")
    frame["missed"] = _objects(audit_id, row, "missed_json")
    for box in frame["ai_boxes"]:
        place = box.get("box")
        if not (isinstance(box.get("box_id"), int) and not isinstance(box.get("box_id"), bool)):
            raise ValueError(f"{audit_id}: a box without an integer box_id")
        if not (isinstance(place, (list, tuple)) and len(place) == 4 and all(_number(v) for v in place)):
            raise ValueError(f"{audit_id}: box {box['box_id']} has no box of four numbers")
    if not all(isinstance(v.get("box_id"), int) and not isinstance(v.get("box_id"), bool) for v in frame["verdicts"]):
        raise ValueError(f"{audit_id}: a verdict without an integer box_id")
    if not all(_number(m.get("x")) and _number(m.get("y")) for m in frame["missed"]):
        raise ValueError(f"{audit_id}: a missed mark without numbers x and y")
    return frame


def _query_prefix(table, store_id: str, prefix: str, **read: Any) -> list[dict[str, Any]]:
    """Every row of the store whose audit id starts with `prefix`, page after page, read strongly consistent: a save's
    plan, the walk after it and every close decide on this read, often made milliseconds after a write (a person's
    save, a close), and an eventually consistent read could return a row as it was before that write. `read`: more
    arguments of the query (a projection)."""
    condition = Key("store_id").eq(store_id) & Key("audit_id").begins_with(prefix)
    resp = table.query(KeyConditionExpression=condition, ConsistentRead=True, **read)
    items = list(resp.get("Items", []))
    while "LastEvaluatedKey" in resp:
        start = resp["LastEvaluatedKey"]
        resp = table.query(KeyConditionExpression=condition, ConsistentRead=True, ExclusiveStartKey=start, **read)
        items.extend(resp.get("Items", []))
    return items


def _order(frame: dict) -> tuple[str, str]:
    return str(frame.get("capture_timestamp") or ""), str(frame.get("audit_id", ""))


def day_prefixes(camera_id: str, day: str) -> tuple[str, ...]:
    """The audit-id prefixes a camera's frames of one day (yyyy-mm-dd) are read by: the hourly and comparison ids carry
    camera and day (CMP-<camera>-<yyyymmdd>-n); review ids carry only the camera, so their rows are kept by their day."""
    ymd = day.replace("-", "")
    return (f"AUD-{camera_id}-{ymd}", f"TRN-{camera_id}-{ymd}", f"CMP-{camera_id}-{ymd}-", f"REV-{camera_id}-")


_DAY_KEYS = ("audit_id", "camera_id", "capture_timestamp")  # what tells a row is of the day and not a check sheet


def day_rows(table, store_id: str, camera_id: str, day: str, attributes: tuple[str, ...] | None = None) -> list[dict]:
    """The rows of the camera's frames of that day (day_prefixes), check sheets left out, as read (strongly
    consistent). A row counts only when its own camera_id and day are these (one camera's id may start another's).
    With `attributes` only those are read, plus what tells the row's camera and day; without, every attribute."""
    read: dict[str, Any] = {}
    if attributes is not None:
        names = list(dict.fromkeys((*_DAY_KEYS, *attributes)))
        read["ProjectionExpression"] = ", ".join(f"#a{i}" for i in range(len(names)))
        read["ExpressionAttributeNames"] = {f"#a{i}": name for i, name in enumerate(names)}
    rows = []
    for prefix in day_prefixes(camera_id, day):
        for item in _query_prefix(table, store_id, prefix, **read):
            if (
                item.get("camera_id") != camera_id
                or str(item.get("capture_timestamp") or "")[:10] != day
                or label_checks.is_sheet(item)
            ):
                continue
            rows.append(item)
    return rows


def frames_of(rows: list[dict]) -> list[dict]:
    """The rows (day_rows, every attribute) as frames, by capture time then audit id. A row that cannot be a frame
    (_frame_of) is left out, with one JSON line logged naming it (Ruling R25): it neither gives nor receives kept
    answers and holds no frame back; a person sees it as with keeping off."""
    frames = []
    for item in rows:
        try:
            frames.append(_frame_of(item))
        except ValueError as exc:
            print(json.dumps({"keep_row_unreadable": item.get("audit_id"), "error": str(exc)}))
    return sorted(frames, key=_order)


def day_frames(table, store_id: str, camera_id: str, day: str) -> list[dict]:
    """The camera's frames of that day (yyyy-mm-dd) of every kind but check sheets, by capture time then audit id
    (day_rows read as frames_of reads them)."""
    return frames_of(day_rows(table, store_id, camera_id, day))


def _groups(look_alikes) -> list[list[str]] | None:
    """The current look-alike groups a "flavour not visible" mark may name, as validate_labels reads them."""
    return None if look_alikes is None else [g["look_alikes"] for g in blind_labels.missed_groups(look_alikes)]


def plan_for(
    frames: list[dict], audit_id: str, catalog: set[str], rule: str, *, lost_on: bool, look_alikes=None
) -> keep.FramePlan | None:
    """The keep plan of one frame of `frames` (day_frames: one camera, one day, in order), or None when it gets none
    and every box is asked: it is not among them, not hourly, not pending, touched (a label rule, under `rule` or any
    other, is one of the marks), or an hourly frame captured before it is not done or skipped yet. `look_alikes`
    (blind_labels.LookAlikes; None hides no name): a Right given seeing a hidden name is neither kept nor a lost spot
    (Ruling R24), and a kept "flavour not visible" mark takes its current group or is not kept (keep.current_mark,
    Ruling R39), so what a close or a save stores of it passes validate_labels."""
    hidden = None if look_alikes is None else look_alikes.hidden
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
    earlier = [unit for f in before if f.get("status") == "done" for unit in keep.units_of(f, hidden)]
    previous = next((f for f in reversed(hourly) if f.get("status") == "done"), None)
    run = 0
    for f in reversed(hourly):  # the frames the system closed directly before this one; any other ends the run
        if f.get("keep_closed") is not True:
            break
        run += 1
    return keep.plan_frame(
        frame, earlier, previous, catalog, lost_on=lost_on, run_before=run, hidden=hidden, groups=_groups(look_alikes)
    )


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


def stored_verdict(box: dict, answer: str, look_alikes) -> dict:
    """The verdict a save stores for `answer` on `box`, as if a person had just picked it there (keep.browser_verdict,
    blind_labels.normalise_answers): the one place that turns an answer into a stored verdict, for a kept answer
    (kept_verdict) and for the answer a person gives (estimate_day)."""
    nameless = bool(box.get("needs_flavour")) or look_alikes.hidden(box.get("sku_id"))
    sent = keep.browser_verdict(box, answer, nameless)
    (verdict,) = blind_labels.normalise_answers([box], [sent], look_alikes)
    return verdict


def kept_verdict(box: dict, kept: keep.BoxPlan, look_alikes) -> dict:
    """The stored verdict of the answer `kept` gives `box`: stored as if a person had just picked that answer on this
    box (stored_verdict), and naming where a person gave it (`kept_from`, set after the normalising so it is there
    whatever that does). The system's close and a person's save store a kept answer through this one function."""
    return {**stored_verdict(box, kept.answer, look_alikes), "kept_from": kept.source}


def _as_read(frame: dict, values: dict[str, Any]) -> list[str]:
    """The conditions that the row still holds the answer texts (verdicts_json, missed_json) `frame` was read with,
    their values added to `values`; a text the row did not have must still be missing."""
    conditions = []
    for name in _TEXTS:
        if frame.get(name) is None:
            conditions.append(f"attribute_not_exists(#{name})")
        else:
            values[f":read_{name}"] = frame[name]
            conditions.append(f"#{name} = :read_{name}")
    return conditions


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
    conditions = ["#status = :pending", *_as_read(frame, values)]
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
        plan = plan_for(frames, frame["audit_id"], catalog, rule, lost_on=lost_on, look_alikes=look_alikes)
        if plan is None or not close_frame(table, frame, plan, look_alikes, rule, now):
            break
        closed.append(frame["audit_id"])
    return closed


def _product_for(box: dict, catalog: set[str]) -> str:
    """The product the simulated person gives an asked box: its own name when that is in the catalogue, else the first
    product of the catalogue; keep.CANT_TELL when there is none."""
    if box.get("sku_id") in catalog:
        return box["sku_id"]
    return min(catalog) if catalog else keep.CANT_TELL


def estimate_day(frames: list[dict], catalog: set[str], look_alikes, rule: str, *, lost_on: bool) -> dict:
    """What the pending hourly frames of one camera-day (`frames`: day_frames) will ask of people, walking them as
    advance_day and the studio would if every asked box were answered with a product: {"boxes", "kept", "closed",
    "asks", "about"}. A frame that would close counts its boxes as kept and `closed`; any other is opened by a person:
    its boxes count, the kept ones as `kept`, `asks` grows by the asked boxes (the check among them) and the lost spots,
    and the simulated person answers it (a lost spot: gone) so the next frame is planned after it. A frame that gets no
    plan (touched, for one) asks every box. `about` is true when a lost spot was counted: it depends on answers not
    given yet. Done and skipped frames count in none; the table and `frames` are never changed (a copy is walked)."""
    look = look_alikes or blind_labels.NONE
    day = copy.deepcopy(frames)
    out = {"boxes": 0, "kept": 0, "closed": 0, "asks": 0, "about": False}
    for frame in day:
        if not is_hourly(frame) or frame.get("status") != "pending":
            continue
        plan = plan_for(day, frame["audit_id"], catalog, rule, lost_on=lost_on, look_alikes=look)
        boxes = frame.get("ai_boxes") or []
        out["boxes"] += len(boxes)
        if plan is not None and _may_close(frame, plan):
            out["closed"] += 1
            out["kept"] += len(boxes)
            by_id = {b.box_id: b for b in plan.boxes}
            frame.update(
                status="done",
                verdicts=[kept_verdict(box, by_id[box["box_id"]], look) for box in boxes],
                missed=list(plan.marks),
                labeled_by=keep.KEPT_BY,
                label_rule=rule,
                keep_closed=True,
            )
            continue
        planned = {b.box_id: b for b in plan.boxes} if plan is not None else {}
        verdicts = []
        for box in boxes:
            entry = planned.get(box["box_id"])
            if entry is not None and entry.state == "kept":
                out["kept"] += 1
                verdicts.append(kept_verdict(box, entry, look))
                continue
            out["asks"] += 1
            answer = entry.answer if entry is not None and entry.reason == "check" else _product_for(box, catalog)
            verdicts.append(stored_verdict(box, answer, look))
        if plan is not None and plan.lost:
            out["asks"] += len(plan.lost)
            out["about"] = True
        frame.update(
            status="done",
            verdicts=verdicts,
            missed=list(plan.marks) if plan is not None else frame.get("missed") or [],
            labeled_by="estimate",
        )
    return out


# A kept answer is a function of its source (spec 5.4, "Sửa một câu gốc về sau"): when a person changes the answer
# a source gives, everything of the day kept from it is stored again for the new answer. It stays a kept answer: its
# frame is not labelled anew. A kept mark follows its source the same way (Ruling R40).

Moved = tuple[Any, Any, dict | None]  # (x, y, the product of the mark there now, or None: removed)


def _product(mark: dict) -> dict:
    """What a mark says is there: {"sku_id"}, or {"sku_id": None, "look_alikes"} for a "flavour not visible" mark."""
    if mark.get("sku_id") is None:
        return {"sku_id": None, "look_alikes": mark.get("look_alikes")}
    return {"sku_id": mark["sku_id"]}


def _renamed(mark: dict, product: dict) -> dict:
    """`mark` at its place, with `kept_from` and everything else it holds, saying `product` is there."""
    rest = {k: v for k, v in mark.items() if k not in ("sku_id", "look_alikes", "x", "y")}
    return {**product, "x": mark["x"], "y": mark["y"], **rest}


def _following(
    frame: dict, answers: dict[str, str], source_frame: str, moved: dict[tuple, dict | None], look_alikes
) -> tuple[list[dict], list[dict]] | None:
    """(verdicts, missed) of `frame` following its sources, or None when nothing changes. `answers`: box source
    ("<audit_id>#<box_id>") -> its new answer: each verdict kept from such a source is stored again for that answer on
    the frame's own box (kept_verdict; `kept_from` unchanged), and each mark made from a lost spot of it ("still
    there", `kept_from` the box source) takes the answer as its product when it is a product, and goes when it is not
    (Ruling R40). `moved`: (x, y) -> the product now there (or None) of a mark a person placed on `source_frame`: each
    mark kept from that frame (`kept_from` its audit id) at that very place takes that product, or goes. Every other
    verdict and mark is the very object it was."""
    boxes = {box["box_id"]: box for box in frame.get("ai_boxes") or []}
    verdicts = []
    for v in frame.get("verdicts") or []:
        source = v.get("kept_from")
        if source in answers and v.get("box_id") in boxes:
            plan = keep.BoxPlan(v["box_id"], "kept", answer=answers[source], source=source)
            v = kept_verdict(boxes[v["box_id"]], plan, look_alikes)
        verdicts.append(v)
    missed = []
    for m in frame.get("missed") or []:
        source = m.get("kept_from")
        if source in answers:
            if not keep.is_product(answers[source]):
                continue
            m = {**m, "sku_id": answers[source]}
        elif source == source_frame and (m.get("x"), m.get("y")) in moved:
            product = moved[(m["x"], m["y"])]
            if product is None:
                continue
            m = _renamed(m, product)
        missed.append(m)
    if verdicts == (frame.get("verdicts") or []) and missed == (frame.get("missed") or []):
        return None
    return verdicts, missed


def _follow(table, frame: dict, change) -> bool | None:
    """Stores what `frame` kept as following its sources (`change(frame)`: _following), writing only the answer texts
    that change and only if the row still holds the texts `frame` was read with; then `frame` follows the table. True
    when written, False when nothing changes, None when the row changed since it was read (nothing written)."""
    following = change(frame)
    if following is None:
        return False
    verdicts, missed = following
    new = {}
    if verdicts != (frame.get("verdicts") or []):
        new["verdicts_json"] = _text(verdicts)
    if missed != (frame.get("missed") or []):
        new["missed_json"] = _text(missed)
    values: dict[str, Any] = {f":set_{name}": value for name, value in new.items()}
    conditions = _as_read(frame, values)
    try:
        table.update_item(
            Key={"store_id": frame["store_id"], "audit_id": frame["audit_id"]},
            UpdateExpression="SET " + ", ".join(f"#{name} = :set_{name}" for name in new),
            ConditionExpression=" AND ".join(conditions),
            ExpressionAttributeNames={f"#{name}": name for name in _TEXTS},
            ExpressionAttributeValues=values,
        )
    except ClientError as exc:
        if exc.response.get("Error", {}).get("Code") == "ConditionalCheckFailedException":
            return None
        raise
    frame.update(verdicts=verdicts, missed=missed, **new)
    return True


def _read_again(table, frame: dict) -> dict | None:
    """The frame's row read again, as day_frames reads it (strongly consistent: it comes right after another writer's
    write made a conditional write fail, and an older copy would make the one more try fail on it too); None when it is
    gone or cannot be a frame any more."""
    key = {"store_id": frame["store_id"], "audit_id": frame["audit_id"]}
    item = table.get_item(Key=key, ConsistentRead=True).get("Item")
    if item is None:
        return None
    try:
        return _frame_of(item)
    except ValueError:
        return None


def follow(
    table,
    frames: list[dict],
    source_frame: str,
    *,
    boxes: list[tuple[str, str]] | tuple = (),
    marks: list[Moved] | tuple = (),
    look_alikes=blind_labels.NONE,
) -> list[str]:
    """After a person saved the done frame `source_frame` again and changed answers given on it: `boxes` (box source,
    new answer: corrected_sources) and `marks` (x, y, the product there now or None: corrected_marks). On every frame
    of `frames` (day_frames: one camera's day) but `source_frame` itself, what was kept from those answers follows them
    (_following): a kept verdict is stored again for the new answer on that frame's own box (kept_verdict: right, wrong
    or blind as that box's name demands; `kept_from` unchanged), a "still there" mark takes the new product or goes
    when the answer is no product, a kept mark of a corrected mark takes its new product or goes; nothing else changes
    by a byte. Only the answer texts are written: status, labeled_by, labeled_at and every other field stay, as a kept
    answer following its source is no new act of labelling (a frame the system closed stays the system's).
    Each frame is written only if its row still holds the answer texts it was read with. When it does not, the row is
    read again and the write tried once more; if that fails too, the frame is left as it is and one JSON line names
    it. A frame written, or read again, follows the table in `frames`. Returns the audit ids changed, in order. The
    answers are the caller's to check (products of the catalogue)."""
    answers = dict(boxes)
    moved = {(x, y): product for x, y, product in marks}

    def change(frame: dict):
        return _following(frame, answers, source_frame, moved, look_alikes)

    changed = []
    for frame in frames:
        if frame.get("audit_id") == source_frame:
            continue
        written = _follow(table, frame, change)
        if written is None:  # the row changed since it was read: once more, on the row as it is now
            fresh = _read_again(table, frame)
            if fresh is not None:
                frame.clear()
                frame.update(fresh)
                written = _follow(table, frame, change)
            if written is None:
                named = [source for source, _ in boxes] + ([f"{source_frame} marks"] if marks else [])
                print(json.dumps({"keep_rederive_left": frame.get("audit_id"), "source": ", ".join(named)}))
                continue
        if written:
            changed.append(frame["audit_id"])
    return changed


def rederive(table, frames: list[dict], source: str, answer: str, look_alikes) -> list[str]:
    """After a person changed what the source `source` ("<audit_id>#<box_id>") says to `answer`: follow, for that one
    answer, on every frame of `frames` but the source's own. Returns the audit ids changed, in order."""
    return follow(table, frames, source.partition("#")[0], boxes=[(source, answer)], look_alikes=look_alikes)


def next_waiting(frames: list[dict], audit_id: str) -> str | None:
    """The first pending hourly frame of `frames` (day_frames) captured after `audit_id`; None when there is none or
    `audit_id` is not among them."""
    index = next((i for i, f in enumerate(frames) if f.get("audit_id") == audit_id), None)
    if index is None:
        return None
    return next((f["audit_id"] for f in frames[index + 1 :] if is_hourly(f) and f.get("status") == "pending"), None)


# --- A planned frame in the studio, and a person's save of it (no table) ----------------------------------------------
# The browser is told what a person answered and when, never a look or a `kept_from`; it sends only what the person did
# (spec 5.5), and the server fills in every kept answer when it stores the save.

LOST_RESULTS = ("still", "gone", "other")


def _time(frame: dict) -> str | None:
    return str(frame.get("capture_timestamp") or "")[11:16] or None


def studio_part(plan: keep.FramePlan, frames: list[dict]) -> dict:
    """The studio's boxes, lost spots, kept marks and check of a planned frame. A kept box shows the answer a person gave
    and when; the check box is asked and names that answer only under `earlier`; an asked box says only why it is
    asked. `from_time` of a kept box, the check and a kept mark is the capture time of the frame where a person gave
    the answer (the frame its source names, looked up in `frames`, its day); a box whose source frame is not among
    them shows the time of the frame its answer was read from, a mark none."""
    times = {f.get("audit_id"): _time(f) for f in frames}

    def given_at(b: keep.BoxPlan) -> str | None:
        source = str(b.source or "").partition("#")[0]
        return times[source] if source in times else (b.time or None)

    boxes = []
    for b in plan.boxes:
        if b.state == "kept":
            boxes.append(
                {"box_id": b.box_id, "state": "kept", "answer": b.answer, "from_time": given_at(b), "by": "you"}
            )
        elif b.reason == "check":
            earlier = {"answer": b.answer, "from_time": given_at(b)}
            boxes.append({"box_id": b.box_id, "state": "ask", "reason": "check", "earlier": earlier})
        else:
            boxes.append({"box_id": b.box_id, "state": "ask", "reason": b.reason})
    lost = [
        {"lost_id": s.lost_id, "box": list(s.box), "answer": s.answer, "from_time": s.time or None} for s in plan.lost
    ]
    marks = [
        {
            "sku_id": m.get("sku_id"),
            **({"look_alikes": m["look_alikes"]} if "look_alikes" in m else {}),
            "x": m["x"],
            "y": m["y"],
            "kept": True,
            "from_time": times.get(str(m.get("kept_from") or "").partition("#")[0]),
        }
        for m in plan.marks
    ]
    return {"boxes": boxes, "lost": lost, "marks": marks, "check": plan.check}


def plan_changed(plan: keep.FramePlan, answers: list[dict], lost: list[dict]) -> list[str]:
    """What shows that a save's body was made for another plan of the frame (someone saved an earlier frame since the
    browser read it): an asked box (the check among them) the body does not answer, a lost spot it gives no result
    for, a lost spot the plan does not have. Empty when the body covers the plan; answering a kept box too is fine."""
    answered = {item.get("box_id") for item in answers if isinstance(item.get("box_id"), int)}
    given = [item.get("lost_id") for item in lost]
    planned = [s.lost_id for s in plan.lost]
    gaps = [
        f"box {b.box_id} is asked and has no answer"
        for b in plan.boxes
        if b.state == "ask" and b.box_id not in answered
    ]
    gaps += [f"lost spot {lost_id} has no result" for lost_id in planned if lost_id not in given]
    gaps += [f"lost spot {lost_id} is not asked" for lost_id in dict.fromkeys(given) if lost_id not in planned]
    return gaps


def _a_product(answer: Any, catalog: set[str]) -> bool:
    return isinstance(answer, str) and keep.is_product(answer) and answer in catalog


def body_errors(lost: list[dict], check: Any, catalog: set[str]) -> list[str]:
    """What is wrong with the lost results and the check of a body that covers its plan: a spot given more than one
    result, a result that is not still, gone or other, "other" without a product of the catalogue, a check that is not
    null or a box id with a first answer."""
    errors: list[str] = []
    seen: set[str] = set()
    for item in lost:
        lost_id, result = item["lost_id"], item.get("result")
        if lost_id in seen:
            errors.append(f"lost spot {lost_id} has more than one result")
            continue
        seen.add(lost_id)
        if result not in LOST_RESULTS:
            errors.append(f"lost spot {lost_id}: the result must be still, gone or other")
        elif result == "other" and not _a_product(item.get("answer"), catalog):
            errors.append(f"lost spot {lost_id}: other needs a product of the catalogue")
    if check is not None:
        first = check.get("first") if isinstance(check, dict) else None
        if not isinstance(first, str) or not first or (keep.is_product(first) and first not in catalog):
            errors.append("the check must be null or a box id with its first answer")
    return errors


def kept_verdicts(boxes: list[dict], plan: keep.FramePlan, look_alikes) -> dict[int, dict]:
    """Box id -> the stored verdict (kept_verdict) of each box of `boxes` (the frame's stored boxes) the plan keeps."""
    kept = {b.box_id: b for b in plan.boxes if b.state == "kept"}
    return {
        box["box_id"]: kept_verdict(box, kept[box["box_id"]], look_alikes) for box in boxes if box["box_id"] in kept
    }


def _same_mark(kept: dict, mark: dict) -> bool:
    return all(kept.get(k) == mark.get(k) for k in ("x", "y", "sku_id", "look_alikes"))


def _left_alone(kept: list[dict], marks: list[dict]) -> list[dict]:
    """`marks` (the body's, as they are stored), each one that is a mark of `kept` left by the person (the same place
    and product; each kept mark claimed once) carrying that mark's `kept_from`."""
    unclaimed = list(kept)
    out = []
    for mark in marks:
        match = next((k for k in unclaimed if _same_mark(k, mark)), None)
        if match is None:
            out.append(mark)
            continue
        unclaimed = [k for k in unclaimed if k is not match]
        out.append({**mark, "kept_from": match["kept_from"]})
    return out


def saved_marks(plan: keep.FramePlan, marks: list[dict], lost: list[dict]) -> list[dict]:
    """missed_json of a save under the plan. `marks` are the body's marks as they are stored: one at the place of a kept
    mark of the plan, with its product, is that mark left by the person and keeps its `kept_from`; a kept mark the body
    does not have is gone. Then, in the plan's order, one mark per lost spot answered still (at the centre of its box,
    rounded, with its product and `kept_from` its source) or other (there, the product chosen, no `kept_from`); none
    for gone. `lost` covers the plan."""
    out = _left_alone(plan.marks, marks)
    results = {item["lost_id"]: item for item in lost}
    for spot in plan.lost:
        item = results[spot.lost_id]
        x, y, w, h = spot.box
        place = {"x": round(x + w / 2), "y": round(y + h / 2)}
        if item["result"] == "still":
            out.append({"sku_id": spot.answer, **place, "kept_from": spot.source})
        elif item["result"] == "other":
            out.append({"sku_id": item["answer"], **place})
    return out


def save_fields(plan: keep.FramePlan, given: dict[int, str], lost: list[dict], check: Any) -> dict[str, str]:
    """The records a save under the plan writes beside the answers, as JSON text: checks_json when the plan has a check
    ({"box_id", "earlier", "kept_from", "first", "same", "final"}: `first` the body's first answer when its check names
    that box, else the answer given; `final` the answer stored, `given[box id]`), lost_json when it has lost spots
    ({"lost_id", "box", "answer", "kept_from": where a person gave that answer, "result"} and "other": the product
    chosen). Stored only: the browser never reads either. `lost` covers the plan."""
    fields = {}
    if plan.check is not None:
        box = next(b for b in plan.boxes if b.box_id == plan.check)
        final = given[box.box_id]
        first = check["first"] if isinstance(check, dict) and check.get("box_id") == box.box_id else final
        entry = {"box_id": box.box_id, "earlier": box.answer, "kept_from": box.source}
        fields["checks_json"] = _text([{**entry, "first": first, "same": first == box.answer, "final": final}])
    if plan.lost:
        results = {item["lost_id"]: item for item in lost}
        records = []
        for spot in plan.lost:
            item = results[spot.lost_id]
            record = {"lost_id": spot.lost_id, "box": list(spot.box), "answer": spot.answer, "kept_from": spot.source}
            record["result"] = item["result"]
            records.append({**record, "other": item["answer"]} if item["result"] == "other" else record)
        fields["lost_json"] = _text(records)
    return fields


def _text(value: Any) -> str:
    return json.dumps(value, separators=(",", ":"))


# --- A person's save of a frame already done (no table) ---------------------------------------------------------------
# A done frame (a person's, or one the system closed) has no plan: the studio asks every box again with the stored
# answers filled in. What the person leaves alone of what was kept stays kept; what they change is theirs; and what was
# kept from an answer given on this frame follows the change (rederive, run by the caller).


def resave_gaps(boxes: list[dict], answers: list[dict], lost: list) -> list[str]:
    """What shows that the save of a done frame was made for another state of it (a browser that opened it while it
    still waited, before the system or someone else finished it): a stored box (`boxes`) the body does not answer, as
    the studio asks every box of a done frame, or a lost result, which only a frame still waiting can ask. Empty when
    the body answers every box and gives none."""
    answered = {item.get("box_id") for item in answers if isinstance(item.get("box_id"), int)}
    gaps = [f"box {b['box_id']} is asked and has no answer" for b in boxes if b["box_id"] not in answered]
    if lost:
        gaps.append("no lost spot is asked on this frame")
    return gaps


def _left_as_kept(box: dict, stored: dict | None, given: dict[int, str]) -> bool:
    """A kept answer (a stored verdict with `kept_from`) that the body gives again on its box."""
    return (
        stored is not None and bool(stored.get("kept_from")) and given.get(box["box_id"]) == keep.answer_of(box, stored)
    )


def resaved_verdicts(boxes: list[dict], stored: list[dict], given: dict[int, str], verdicts: list[dict]) -> list[dict]:
    """The verdicts a person's save of a done frame stores: `verdicts` (the person's answers as any save stores them,
    one per box answered), except that where the stored verdict was kept (`kept_from`) and the body gives the same
    answer (keep.answer_of on the stored box) that stored verdict stays as it is, `kept_from` included. `boxes` and
    `stored` are the frame's stored boxes and verdicts, `given` the body's answers by box id."""
    by_id = {box["box_id"]: box for box in boxes}
    before = {v.get("box_id"): v for v in stored}
    out = []
    for verdict in verdicts:
        box_id = verdict["box_id"]
        out.append(before[box_id] if _left_as_kept(by_id[box_id], before.get(box_id), given) else verdict)
    return out


def resaved_marks(stored: list[dict], marks: list[dict]) -> list[dict]:
    """missed_json of a person's save of a done frame: the body's `marks` (as they are stored), each one that is the same
    (x, y and product) as a stored mark carrying `kept_from` keeping that `kept_from`; the others are the person's."""
    return _left_alone([m for m in stored if m.get("kept_from")], marks)


def corrected_sources(
    audit_id: str, boxes: list[dict], stored: list[dict], given: dict[int, str]
) -> list[tuple[str, str]]:
    """(source, new answer) for each box of the done frame `audit_id` whose stored verdict was an answer given on this
    frame (no `kept_from`) and that the body answers differently: what was kept from it follows (rederive). A box that
    was itself kept and is changed is only a new answer of this frame: what was kept elsewhere names its own source."""
    before = {v.get("box_id"): v for v in stored}
    out = []
    for box in boxes:
        old, new = before.get(box["box_id"]), given.get(box["box_id"])
        if old is None or old.get("kept_from") or new is None:
            continue
        was = keep.answer_of(box, old)
        if was is not None and new != was:
            out.append((f"{audit_id}#{box['box_id']}", new))
    return out


def corrected_marks(stored: list[dict], marks: list[dict]) -> list[Moved]:
    """(x, y, the product of the mark at that place now, or None) for each mark a person placed on a done frame (one of
    `stored`, its stored marks, without `kept_from`) that the body's `marks` (as they are stored) no longer has as it
    was: None when no mark of the body is at its place (removed), else what the body's first mark there says (another
    product). A mark kept elsewhere from this frame sits at that very place and follows it (follow). A mark that was
    itself kept, changed here, is only a new answer of this frame: what was kept elsewhere names its own source."""
    out: list[Moved] = []
    seen: set[tuple] = set()
    for mark in stored:
        place = (mark.get("x"), mark.get("y"))
        if mark.get("kept_from") or place in seen:
            continue
        seen.add(place)
        there = [_product(m) for m in marks if (m.get("x"), m.get("y")) == place]
        if _product(mark) not in there:
            out.append((*place, there[0] if there else None))
    return out
