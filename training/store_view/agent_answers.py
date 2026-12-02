"""Turn an AI agent's blind flavour answers on box crops into stored audit answers.

The agent answers on crops (answers JSON: crop name -> a model label, "unsure", "not_product" or "out_of_scope"); the
map JSON (list of {crop, audit_id, store_id, box_id}) says which box of which audit each crop is. Four modes, all a dry
run unless --apply, all one conditional write per audit:

  merge     the new flavour (--label) has appeared in a group (--group) of look-alikes. A sure pick of the new flavour
            replaces Not our SKU / Out of scope and fills a missing answer; against a person's answer naming another
            flavour of the group it masks the box (Out of scope) and lists it as a conflict. An answer naming another
            flavour that is no person's claim is replaced too: a Right given while the name was shown on a look-alike
            box (a mask), or the 30/11 agent's own pick for the box in agent_answers_json. Other picks only fill
            boxes with no answer. The answers before the first merge are kept in verdicts_before_bbq_json, the picks
            in bbq_agent_answers_json (agent_answers_json keeps the 30/11 agent pass). A reopened re-judge frame
            (pending, rejudge_requested_at) left with an answer on every box is done under the agent's name in the
            same write, as on 30/11; a review frame (REV-) stays pending for the missed-can check (review). Each
            audit's line names its status, and the last line says how many answers of the label land on done frames
            (the colour gallery reads those) and on pending ones.
  complete  a pending frame whose every box has a pick is finished under the agent's name and label rule B (hidden =
            the flavours whose name the agent must not have been shown; their answers are stored blind). With --day
            (a store day in ICT; needs --camera, whose audits are scanned) the day's pending AUD-/TRN- frames without
            a box are finished too, with no answer, and each pending AUD-/TRN- frame of the day that stays pending is
            listed with the reason.
  fill      a pending frame keeps every answer it holds and gets one only on each box without an answer, from the
            agent's pick (built as complete builds it; --hidden as there). Picks on boxes already answered are ignored.
            The added picks go to fill_agent_answers_json (agent_answers_json and the merge's records stay as they
            are). A frame left with an answer on every box is done under the agent's name in the same write, as in
            complete; a review frame (REV-) stays pending for the missed-can check (review).
  review    a review frame (REV-) that is pending, has an answer on every box and no missed point yet gets the agent's
            missed-can points (points JSON: audits -> audit_id, store_id, points of x, y and an optional sku_id; no
            sku_id = the flavour cannot be seen, stored with the group as look-alikes) and is done under the agent's
            name and label rule B in the same write. "points": [] finishes a frame with nothing missed. A person's
            missed points are never replaced. This mode has no crops: no --answers / --map.

merge refuses scoring (AUD-) and check (CHK-) frames; complete takes scoring (AUD-) and teaching (TRN-) frames only;
fill takes any frame but a check sheet (CHK-); review takes review (REV-) frames only.
A crop missing from the map stops merge, complete and fill with a one-line error (exit 2) before anything is read.

    python -m training.store_view.agent_answers merge --answers A.json --map M.json --label bbq150 \
        --group bbq150,cheese145,hot160,original145,sourcream150 [--profile default] [--apply]
    python -m training.store_view.agent_answers complete --answers A.json --map M.json \
        --hidden bbq150,cheese145,hot160,original145,sourcream150 [--day 2026-12-03 --camera CAM-S01-A] \
        [--profile default] [--apply]
    python -m training.store_view.agent_answers fill --answers A.json --map M.json \
        --hidden bbq150,cheese145,hot160,original145,sourcream150 [--profile default] [--apply]
    python -m training.store_view.agent_answers review --points P.json \
        --group bbq150,cheese145,hot160,original145,sourcream150 [--profile default] [--apply]
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import boto3
from botocore.exceptions import ClientError

from ops.audit_facts import scan_audits
from training.store_view.clean_labels import answer_kind
from training.store_view.holdout_days import ICT

REGION = "ap-southeast-1"
DEFAULT_TABLE = "milk-backend-development-audits"
AGENT = "claude-agent@milk-ops"
LABEL_RULE = "B"  # the backend's rule now: a done scoring frame without it is offered for relabelling (handler.py)
NOT_A_FLAVOUR = frozenset({"not_product", "out_of_scope"})
REVIEW_PREFIX = "REV-"
COMPLETE_PREFIXES = ("AUD-", "TRN-")  # the frames complete finishes: scoring and teaching
MERGE_REFUSED_PREFIXES = ("AUD-", "CHK-")  # merge never touches scoring frames or people's check sheets
CHECK_PREFIX = "CHK-"  # people's check sheets: fill never touches them
BAD_INPUT_EXIT = 2


def picks_by_audit(answers: dict[str, str], rmap: list[dict]) -> dict[str, dict[int, str | None]]:
    """Group the agent's answers by audit and box id; "unsure" becomes None. A crop not in the map is an error."""
    where = {r["crop"]: r for r in rmap}
    out: dict[str, dict[int, str | None]] = defaultdict(dict)
    for crop, pick in answers.items():
        if crop not in where:
            raise ValueError(f"crop {crop!r} is not in the map")
        out[where[crop]["audit_id"]][where[crop]["box_id"]] = None if pick == "unsure" else pick
    return dict(out)


def _box_key(key: str) -> int | str:
    """A box id from a JSON object key: the number when it is one, as box ids are stored."""
    try:
        return int(key)
    except ValueError:
        return key


def earlier_agent_picks(audit: dict) -> dict[int | str, str | None]:
    """The 30/11 agent's own picks on an audit (its agent_answers_json: box id -> pick, "unsure" or null), by box id;
    "unsure" and null become None. ValueError when the record cannot be read."""
    text = audit.get("agent_answers_json")
    if not text:
        return {}
    record = json.loads(text)
    if not isinstance(record, dict):
        raise ValueError("agent_answers_json is not an object of box id -> pick")
    return {_box_key(k): None if v in (None, "unsure") else v for k, v in record.items()}


def _called(verdict: dict | None, box: dict) -> str | None:
    """The product a saved answer names for the box, or None when it names none (no answer, Not our SKU, ...)."""
    if verdict is None:
        return None
    if verdict.get("verdict") == "correct":
        return box.get("sku_id")
    if verdict.get("verdict") == "wrong_sku":
        return verdict.get("true_sku_id")
    return None


def _blind_answer(box: dict, pick: str) -> dict:
    if pick == box.get("sku_id"):
        return {"box_id": box["box_id"], "verdict": "correct", "blind": True}
    return {"box_id": box["box_id"], "verdict": "wrong_sku", "true_sku_id": pick, "blind": True}


def _no_claim(old: dict, box: dict, group: frozenset[str], earlier: dict) -> bool:
    """Whether a saved answer naming a flavour is no person's flavour claim (R18): a mask (a Right given while the name
    was shown, on a look-alike box: clean_labels.answer_kind), or the 30/11 agent's own pick for the box."""
    if answer_kind(old, box, group)[0] == "mask":
        return True
    pick = earlier.get(box["box_id"])
    return pick is not None and _called(old, box) == pick


def merge_new_flavour(
    boxes: list[dict],
    verdicts: list[dict],
    picks: dict[int, str | None],
    label: str,
    group: frozenset[str],
    earlier_agent: dict[int | str, str | None] | None = None,
) -> tuple[list[dict], list[int]]:
    """The answers after merging the agent's picks, and the boxes turned into Out of scope by a conflict.
    `earlier_agent` is the 30/11 agent's picks on the audit (earlier_agent_picks): an answer equal to its pick for a
    box, like a mask, is no person's claim, so a sure pick of `label` replaces it instead of conflicting."""
    earlier = earlier_agent or {}
    for box_id, pick in picks.items():
        if pick is not None and pick not in group and pick not in NOT_A_FLAVOUR:
            raise ValueError(f"box {box_id}: pick {pick!r} is outside the group")
    saved = {v["box_id"]: v for v in verdicts}
    out = list(verdicts)
    added: list[dict] = []
    conflicts: list[int] = []
    for box in boxes:
        box_id = box["box_id"]
        pick = picks.get(box_id)
        if pick is None or pick in NOT_A_FLAVOUR:
            continue
        old = saved.get(box_id)
        if pick == label:
            called = _called(old, box)
            other_flavour = called in group and called != label
            if other_flavour and not _no_claim(old, box, group, earlier):
                out[out.index(old)] = {"box_id": box_id, "verdict": "out_of_scope"}
                conflicts.append(box_id)
            elif old is None or old.get("verdict") in NOT_A_FLAVOUR or other_flavour:
                new = {"box_id": box_id, "verdict": "wrong_sku", "true_sku_id": label, "blind": True}
                if old is None:
                    added.append(new)
                else:
                    out[out.index(old)] = new
        elif old is None:
            added.append(_blind_answer(box, pick))
    return out + added, conflicts


def _pick_answer(box: dict, pick: str, hidden: frozenset[str]) -> dict:
    """The answer a sure pick makes for the box. A pick that cannot be placed (a typo, a flavour on a box that is not
    a hidden one) raises ValueError."""
    if pick in NOT_A_FLAVOUR:
        return {"box_id": box["box_id"], "verdict": pick}
    blind = box.get("sku_id") in hidden or bool(box.get("needs_flavour"))
    if pick != box.get("sku_id") and not (blind and pick in hidden):
        raise ValueError(f"box {box['box_id']}: pick {pick!r} cannot be placed on this box")
    answer = _blind_answer(box, pick)
    if not blind:
        del answer["blind"]
    return answer


def complete_frame(boxes: list[dict], picks: dict[int, str | None], hidden: frozenset[str]) -> list[dict] | None:
    """Every box answered from the agent's picks, or None when a box has no pick. A pick that cannot be placed
    (a typo, a flavour on a box that is not a hidden one) raises ValueError and refuses the whole frame."""
    out = []
    for box in boxes:
        pick = picks.get(box["box_id"])
        if pick is None:
            return None
        out.append(_pick_answer(box, pick, hidden))
    return out


def fill_frame(
    boxes: list[dict], verdicts: list[dict], picks: dict[int, str | None], hidden: frozenset[str]
) -> tuple[list[dict], dict[int, str]]:
    """(the answers after filling, {box id: pick} of the boxes that got a new answer). A box that has an answer keeps
    it, whatever its pick says; a box without one gets the answer complete_frame would build from its pick, or stays
    without one when it has no pick. Stored answers keep their order; new ones follow in box order. A pick that
    cannot be placed raises ValueError and refuses the whole frame."""
    answered = {v.get("box_id") for v in verdicts}
    out = list(verdicts)
    added: dict[int, str] = {}
    for box in boxes:
        pick = picks.get(box["box_id"])
        if box["box_id"] in answered or pick is None:
            continue
        out.append(_pick_answer(box, pick, hidden))
        added[box["box_id"]] = pick
    return out, added


def _dump(value) -> str:
    return json.dumps(value, separators=(",", ":"))


def _record(picks: dict[int, str | None]) -> str:
    return _dump({str(b): p for b, p in sorted(picks.items(), key=lambda kv: str(kv[0]))})


def _conditional(audit: dict, require_pending: bool) -> tuple[str, dict, dict]:
    """Condition on the audit still holding the answers (and status) it was read with."""
    names = {"#s": "status"}
    values: dict = {}
    parts = []
    if require_pending:
        parts.append("#s = :pending")
        values[":pending"] = "pending"
    elif "status" in audit:
        parts.append("#s = :status")
        values[":status"] = audit["status"]
    else:
        parts.append("attribute_not_exists(#s)")
    if "verdicts_json" in audit:
        parts.append("verdicts_json = :read")
        values[":read"] = audit["verdicts_json"]
    else:
        parts.append("attribute_not_exists(verdicts_json)")
    return " AND ".join(parts), names, values


def _update(table, audit: dict, expression: str, condition: tuple[str, dict, dict], values: dict) -> bool:
    cond, names, cond_values = condition
    try:
        table.update_item(
            Key={"store_id": audit["store_id"], "audit_id": audit["audit_id"]},
            UpdateExpression=expression,
            ConditionExpression=cond,
            ExpressionAttributeNames=names,
            ExpressionAttributeValues={**cond_values, **values},
        )
    except ClientError as e:
        if e.response["Error"]["Code"] != "ConditionalCheckFailedException":
            raise
        return False
    return True


def write_merge(table, audit: dict, verdicts: list[dict], picks: dict, now: str, finish: bool = False) -> bool:
    """Store the merged answers; the first answers stay in verdicts_before_bbq_json and the picks go to
    bbq_agent_answers_json (agent_answers_json, the record of the 30/11 agent pass, is never written). With `finish`
    (a reopened re-judge frame answered on every box, finishes()) the same write marks the frame done the 30/11 way
    (R76): labeled_by the agent, the labeller before it kept in labeled_by_before_blind unless that is already set,
    label_rule B, labeled_at now. False if the audit changed."""
    expression = (
        "SET verdicts_json = :new, bbq_agent_answers_json = :rec, bbq_answered_at = :now, "
        "verdicts_before_bbq_json = if_not_exists(verdicts_before_bbq_json, :old)"
    )
    values = {":new": _dump(verdicts), ":rec": _record(picks), ":now": now, ":old": audit.get("verdicts_json", "[]")}
    cond, names, cond_values = _conditional(audit, require_pending=False)
    if finish:
        expression += ", #s = :done, labeled_by = :by, labeled_at = :now, label_rule = :rule"
        values.update({":done": "done", ":by": AGENT, ":rule": LABEL_RULE})
        if "labeled_by" in audit:
            expression += ", labeled_by_before_blind = if_not_exists(labeled_by_before_blind, :before)"
            values[":before"] = audit["labeled_by"]
        cond += " AND attribute_exists(rejudge_requested_at)"
    return _update(table, audit, expression, (cond, names, cond_values), values)


def finishes(audit: dict, boxes: list[dict], verdicts: list[dict]) -> bool:
    """Whether merged answers finish the frame (R76): a re-judge frame still pending (rejudge_requested_at) with an
    answer on every box. A review frame (REV-) never does: its missed-can check stays with a person (R78)."""
    return (
        audit.get("status") == "pending"
        and bool(audit.get("rejudge_requested_at"))
        and not str(audit.get("audit_id", "")).startswith(REVIEW_PREFIX)
        and {b["box_id"] for b in boxes} <= {v.get("box_id") for v in verdicts}
    )


def write_complete(table, audit: dict, verdicts: list[dict], picks: dict, now: str) -> bool:
    """Finish a pending frame under the agent's name and the current label rule. False if it is not pending any more
    or changed."""
    return _update(
        table,
        audit,
        "SET #s = :done, verdicts_json = :new, labeled_by = :by, labeled_at = :now, label_rule = :rule, "
        "agent_answers_json = :rec",
        _conditional(audit, require_pending=True),
        {
            ":done": "done",
            ":new": _dump(verdicts),
            ":by": AGENT,
            ":now": now,
            ":rule": LABEL_RULE,
            ":rec": _record(picks),
        },
    )


def _unanswered(boxes: list[dict], verdicts: list[dict]) -> int:
    """How many boxes have no answer."""
    return len({b["box_id"] for b in boxes} - {v.get("box_id") for v in verdicts})


def fill_finishes(audit: dict, boxes: list[dict], verdicts: list[dict]) -> bool:
    """Whether filled answers finish the frame: it is pending, it is not a review frame (REV-: its missed-can check
    stays with a person, R78), and every box has an answer."""
    return (
        audit.get("status") == "pending"
        and not str(audit.get("audit_id", "")).startswith(REVIEW_PREFIX)
        and not _unanswered(boxes, verdicts)
    )


def write_fill(table, audit: dict, verdicts: list[dict], added: dict, now: str, finish: bool = False) -> bool:
    """Store the filled answers and the picks that were added (fill_agent_answers_json); no earlier record is
    written. With `finish` the same write marks the frame done under the agent's name as write_complete does, the
    labeller before it kept in labeled_by_before_blind unless that is already set. False if the audit is not pending
    any more or changed."""
    expression = "SET verdicts_json = :new, fill_agent_answers_json = :rec, fill_answered_at = :now"
    values = {":new": _dump(verdicts), ":rec": _record(added), ":now": now}
    if finish:
        expression += ", #s = :done, labeled_by = :by, labeled_at = :now, label_rule = :rule"
        values.update({":done": "done", ":by": AGENT, ":rule": LABEL_RULE})
        if "labeled_by" in audit:
            expression += ", labeled_by_before_blind = if_not_exists(labeled_by_before_blind, :before)"
            values[":before"] = audit["labeled_by"]
    return _update(table, audit, expression, _conditional(audit, require_pending=True), values)


def _is_number(value) -> bool:
    return isinstance(value, int | float) and not isinstance(value, bool)


def missed_entries(points: list[dict], boxes: list[dict], group: list[str]) -> list[dict]:
    """The agent's missed points in the stored shape: {"sku_id": label, "x", "y"}, or, when the flavour cannot be seen
    (no sku_id), {"sku_id": None, "look_alikes": the group in the order given, "x", "y"}. ValueError when a point
    cannot be stored: x or y is no number, the sku_id is outside the group, or the point lies inside a stored box
    (that can has a box, it is not missed)."""
    out = []
    for point in points:
        x, y = point.get("x"), point.get("y")
        if not _is_number(x) or not _is_number(y):
            raise ValueError(f"point {point!r} needs a number x and a number y")
        sku = point.get("sku_id")
        if sku is not None and sku not in group:
            raise ValueError(f"point ({x}, {y}): sku_id {sku!r} is outside the group")
        for box in boxes:
            if not box.get("box"):  # a box without geometry cannot hold a point
                continue
            x0, y0, w, h = box["box"]
            if x0 <= x <= x0 + w and y0 <= y <= y0 + h:
                raise ValueError(f"point ({x}, {y}) lies inside box {box['box_id']}: that can has a box, not missed")
        if sku is None:
            out.append({"sku_id": None, "look_alikes": list(group), "x": x, "y": y})
        else:
            out.append({"sku_id": sku, "x": x, "y": y})
    return out


def write_review(table, audit: dict, missed: list[dict], now: str) -> bool:
    """Store the agent's missed points and mark the review frame done under the agent's name and label rule B (the
    labeller before it kept in labeled_by_before_blind unless that is already set). No answer is written. False if the
    frame is not pending any more or its answers or missed points changed since it was read."""
    expression = (
        "SET #s = :done, missed_json = :m, misses_checked = :true, labeled_by = :by, labeled_at = :now, "
        "label_rule = :rule, agent_missed_json = :m"
    )
    values = {":done": "done", ":m": _dump(missed), ":true": True, ":by": AGENT, ":now": now, ":rule": LABEL_RULE}
    if "labeled_by" in audit:
        expression += ", labeled_by_before_blind = if_not_exists(labeled_by_before_blind, :before)"
        values[":before"] = audit["labeled_by"]
    cond, names, cond_values = _conditional(audit, require_pending=True)
    if "missed_json" in audit:
        cond += " AND missed_json = :read_missed"
        cond_values[":read_missed"] = audit["missed_json"]
    else:
        cond += " AND attribute_not_exists(missed_json)"
    return _update(table, audit, expression, (cond, names, cond_values), values)


def _audits(answers: dict, rmap: list[dict]) -> list[tuple[str, str, dict]] | None:
    """(audit_id, store_id, picks) for each audit in the answers, in audit order; None, after printing a one-line
    error, when a crop is not in the map (then nothing is read or written)."""
    try:
        grouped = picks_by_audit(answers, rmap)
    except ValueError as e:
        print(f"error: {e}; nothing read or written", file=sys.stderr)
        return None
    stores = {r["audit_id"]: r["store_id"] for r in rmap}
    return [(audit_id, stores[audit_id], picks) for audit_id, picks in sorted(grouped.items())]


def pending_frames_of_day(audits: list[dict], day: str) -> list[dict]:
    """The pending scoring and teaching frames (AUD-, TRN-) whose capture_timestamp falls on `day` (YYYY-MM-DD, the
    store day in ICT), in audit order. A frame whose capture time cannot be read is on no day, as in ops.audit_facts."""
    out = []
    for a in audits:
        if a.get("status") != "pending" or not str(a.get("audit_id", "")).startswith(COMPLETE_PREFIXES):
            continue
        try:
            on = datetime.fromisoformat(a.get("capture_timestamp") or "").astimezone(ICT).date().isoformat()
        except (TypeError, ValueError):
            continue
        if on == day:
            out.append(a)
    return sorted(out, key=lambda a: a["audit_id"])


def _no_boxes(audit: dict) -> bool:
    """Whether the frame has no box (ai_boxes_json "[]" or absent); boxes that cannot be read are not none."""
    try:
        return not json.loads(audit.get("ai_boxes_json") or "[]")
    except ValueError:
        return False


def _read(table, store: str, audit_id: str) -> dict | None:
    return table.get_item(Key={"store_id": store, "audit_id": audit_id}, ConsistentRead=True).get("Item")


def _run(table, jobs, do_apply, refuse, decide, write) -> tuple[dict[str, str], list[tuple[dict, list[dict], Any]]]:
    """Shared loop over the jobs (audit_id, store_id, picks): refuse(audit_id) -> why the mode never takes such an
    audit, or None (asked before it is read); decide(audit, boxes, picks) -> (new answers, note, extra), (None, note,
    extra) when nothing changes, or a reason string; prints a line per audit with its status; write(table, audit,
    answers, picks, extra) when --apply. Returns (audit id -> why it was skipped, [(audit, answers, extra)] of the
    audits written or, in a dry run, to be written)."""
    skipped: dict[str, str] = {}
    written: list[tuple[dict, list[dict], Any]] = []

    def skip(audit_id: str, reason: str, audit: dict | None = None) -> None:
        skipped[audit_id] = reason
        print(f"skipped {audit_id}" + (f" ({audit.get('status')})" if audit else "") + f": {reason}")

    for audit_id, store, picks in jobs:
        refused = refuse(audit_id)
        if refused:
            skip(audit_id, f"refused, {refused}")
            continue
        audit = _read(table, store, audit_id)
        if audit is None:
            skip(audit_id, "not in the table")
            continue
        boxes = json.loads(audit.get("ai_boxes_json") or "[]")
        gone = sorted(str(b) for b in set(picks) - {b["box_id"] for b in boxes})
        if gone:
            skip(audit_id, f"box {', '.join(gone)} is not on the audit any more", audit)
            continue
        try:
            result = decide(audit, boxes, picks)
        except ValueError as e:
            skip(audit_id, f"refused, {e}", audit)
            continue
        if isinstance(result, str):
            skip(audit_id, result, audit)
            continue
        verdicts, note, extra = result
        print(f"{audit_id} ({audit.get('status')}): {note}")
        if verdicts is None:
            continue
        if not do_apply or write(table, audit, verdicts, picks, extra):
            written.append((audit, verdicts, extra))
        else:
            skip(audit_id, "changed meanwhile (condition failed)", audit)
    if not do_apply:
        print("dry run: nothing written (use --apply)")
    else:
        print(f"written {len(written)}, skipped {len(skipped)}")
    return skipped, written


def run_merge(
    table, answers: dict, rmap: list[dict], label: str, group: frozenset[str], do_apply: bool, now: str
) -> int:
    jobs = _audits(answers, rmap)
    if jobs is None:
        return BAD_INPUT_EXIT

    def refuse(audit_id):
        if audit_id.startswith(MERGE_REFUSED_PREFIXES):
            return "merge takes no scoring (AUD-) or check (CHK-) frame"
        return None

    def decide(audit, boxes, picks):
        if audit.get("bbq_answered_at"):
            return "already merged"
        old = json.loads(audit.get("verdicts_json") or "[]")
        new, conflicts = merge_new_flavour(boxes, old, picks, label, group, earlier_agent_picks(audit))
        changed = [v for v in new if v not in old]
        if not changed:
            return None, "no answer changes", None
        finish = finishes(audit, boxes, new)
        by_id = {b["box_id"]: b for b in boxes}
        named = sum(1 for v in changed if _called(v, by_id.get(v["box_id"], {})) == label)
        note = f"{len(changed)} answers change"
        if conflicts:
            note += f"; conflict on box {', '.join(str(b) for b in conflicts)} (set to Out of scope)"
        if finish:
            note += "; every box answered: done under the agent's name"
        return new, note, (finish, named)

    def write(table, audit, verdicts, picks, extra):
        return write_merge(table, audit, verdicts, picks, now, finish=extra[0])

    _, written = _run(table, jobs, do_apply, refuse, decide, write)
    totals: Counter = Counter()
    for audit, _, (finish, named) in written:
        totals["done" if finish else str(audit.get("status"))] += named
    others = "".join(f", {n} on {s} frames" for s, n in sorted(totals.items()) if s not in ("done", "pending"))
    print(
        f"{label} answers {'written' if do_apply else 'to write'}: {totals['done']} on done frames, "
        f"{totals['pending']} on pending frames{others}"
    )
    return 0


def run_complete(
    table,
    answers: dict,
    rmap: list[dict],
    hidden: frozenset[str],
    do_apply: bool,
    now: str,
    day: str | None = None,
    camera: str | None = None,
) -> int:
    """Finish the frames the answers cover. With `day` (and `camera`, whose audits are scanned) the day's pending
    AUD-/TRN- frames without a box are finished too, and each one of the day that stays pending is listed."""
    jobs = _audits(answers, rmap)
    if jobs is None:
        return BAD_INPUT_EXIT
    frames: list[dict] = []
    if day is not None:
        if not camera:
            print("error: --day needs --camera: the day's frames are read from the camera's audits", file=sys.stderr)
            return BAD_INPUT_EXIT
        frames = pending_frames_of_day(scan_audits(table, camera), day)
        answered = {audit_id for audit_id, _, _ in jobs}
        jobs += [(a["audit_id"], a["store_id"], {}) for a in frames if a["audit_id"] not in answered and _no_boxes(a)]
        jobs.sort(key=lambda job: job[0])

    def refuse(audit_id):
        if not audit_id.startswith(COMPLETE_PREFIXES):
            return "complete takes scoring (AUD-) and teaching (TRN-) frames only"
        return None

    def decide(audit, boxes, picks):
        if audit.get("status") != "pending":
            return f"status is {audit.get('status')}, not pending"
        done = complete_frame(boxes, picks, hidden)
        if done is None:
            return "a box has no sure answer; the frame stays pending"
        return done, f"completed with {len(done)} answers", None

    def write(table, audit, verdicts, picks, _):
        return write_complete(table, audit, verdicts, picks, now)

    skipped, written = _run(table, jobs, do_apply, refuse, decide, write)
    if day is not None:
        completed = {a["audit_id"] for a, _, _ in written}
        stay = [a["audit_id"] for a in frames if a["audit_id"] not in completed]
        print(
            f"{day}: {len(frames)} pending AUD-/TRN- frames; {len(frames) - len(stay)} "
            f"{'completed' if do_apply else 'to complete'}, {len(stay)} stay pending"
        )
        for audit_id in stay:
            print(f"  stays pending {audit_id}: {skipped.get(audit_id, 'no answers in the file')}")
    return 0


def run_fill(table, answers: dict, rmap: list[dict], hidden: frozenset[str], do_apply: bool, now: str) -> int:
    """Add the agent's answers to the boxes without one on pending frames (no check sheet), and finish the frames
    left with an answer on every box (fill_finishes)."""
    jobs = _audits(answers, rmap)
    if jobs is None:
        return BAD_INPUT_EXIT

    def refuse(audit_id):
        if audit_id.startswith(CHECK_PREFIX):
            return "fill takes no check (CHK-) frame"
        return None

    def decide(audit, boxes, picks):
        if audit.get("status") != "pending":
            return f"status is {audit.get('status')}, not pending"
        old = json.loads(audit.get("verdicts_json") or "[]")
        new, added = fill_frame(boxes, old, picks, hidden)
        finish = fill_finishes(audit, boxes, new)
        if not added and not finish:
            return None, "no answer changes", None
        answered = {v.get("box_id") for v in old}
        ignored = sum(1 for box_id, pick in picks.items() if pick is not None and box_id in answered)
        note = f"{len(added)} answers added"
        if ignored:
            note += f"; {ignored} picks ignored (box already answered)"
        left = _unanswered(boxes, new)
        if finish:
            note += "; every box answered: done under the agent's name"
        elif not left:
            note += "; review frame: stays pending for the missed-can check"
        else:
            note += f"; {left} boxes still without an answer: stays pending"
        return new, note, (added, finish)

    def write(table, audit, verdicts, picks, extra):
        return write_fill(table, audit, verdicts, extra[0], now, finish=extra[1])

    _, written = _run(table, jobs, do_apply, refuse, decide, write)
    finished = sum(1 for _, _, (_, finish) in written if finish)
    print(f"frames {'finished' if do_apply else 'to finish'}: {finished}")
    return 0


def run_review(table, jobs: list[dict], group: list[str], do_apply: bool, now: str) -> int:
    """Finish the review (REV-) frames the jobs name ({audit_id, store_id, points}) with the agent's missed points: a
    frame must be pending, have an answer on every box and no missed point stored. One conditional write per audit."""
    skipped = written = total = 0

    def skip(audit_id: str, reason: str, audit: dict | None = None) -> None:
        nonlocal skipped
        skipped += 1
        print(f"skipped {audit_id}" + (f" ({audit.get('status')})" if audit else "") + f": {reason}")

    for job in jobs:
        audit_id = job["audit_id"]
        if not audit_id.startswith(REVIEW_PREFIX):
            skip(audit_id, "refused, review takes review (REV-) frames only")
            continue
        audit = _read(table, job["store_id"], audit_id)
        if audit is None:
            skip(audit_id, "not in the table")
            continue
        if audit.get("status") != "pending":
            skip(audit_id, f"status is {audit.get('status')}, not pending", audit)
            continue
        boxes = json.loads(audit.get("ai_boxes_json") or "[]")
        left = _unanswered(boxes, json.loads(audit.get("verdicts_json") or "[]"))
        if left:
            skip(audit_id, f"{left} boxes without an answer", audit)
            continue
        try:
            stored = json.loads(audit.get("missed_json") or "[]")
        except ValueError:
            stored = None  # not readable: not known to be empty, so never replaced
        if stored != []:
            skip(audit_id, "the frame already has missed points", audit)
            continue
        try:
            missed = missed_entries(job.get("points", []), boxes, group)
        except ValueError as e:
            skip(audit_id, f"refused, {e}", audit)
            continue
        print(f"{audit_id} (pending): done with {len(missed)} missed points")
        if do_apply and not write_review(table, audit, missed, now):
            skip(audit_id, "changed meanwhile (condition failed)", audit)
            continue
        written += 1
        total += len(missed)
    print("dry run: nothing written (use --apply)" if not do_apply else f"written {written}, skipped {skipped}")
    print(f"missed points {'written' if do_apply else 'to write'}: {total}")
    return 0


def _set(text: str) -> frozenset[str]:
    return frozenset(s for s in text.split(",") if s)


def _day(text: str) -> str:
    """A day YYYY-MM-DD, for argparse."""
    try:
        return date.fromisoformat(text).isoformat()
    except ValueError:
        raise argparse.ArgumentTypeError(f"{text!r} is not a day YYYY-MM-DD") from None


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="command", required=True)
    parsers = {}
    for name in ("merge", "complete", "fill", "review"):
        p = parsers[name] = sub.add_parser(name)
        if name == "review":
            p.add_argument("--points", required=True)
        else:
            p.add_argument("--answers", required=True)
            p.add_argument("--map", required=True)
        p.add_argument("--profile", default="default")
        p.add_argument("--table", default=DEFAULT_TABLE)
        p.add_argument("--apply", action="store_true")
        if name in ("merge", "review"):
            if name == "merge":
                p.add_argument("--label", required=True)
            p.add_argument("--group", required=True)
        else:
            p.add_argument("--hidden", required=True)
        if name == "complete":
            p.add_argument(
                "--day",
                type=_day,
                help="YYYY-MM-DD (ICT): also finish the day's pending AUD-/TRN- frames without a box, and list the "
                "day's frames that stay pending",
            )
            p.add_argument("--camera", help="with --day: the camera whose audits are scanned for the day's frames")
    args = ap.parse_args(argv)
    if args.command == "complete" and args.day and not args.camera:
        parsers["complete"].error("--day needs --camera")
    if args.command == "review":
        jobs = json.loads(Path(args.points).read_text(encoding="utf-8"))["audits"]
    else:
        answers = json.loads(Path(args.answers).read_text(encoding="utf-8"))
        rmap = json.loads(Path(args.map).read_text(encoding="utf-8"))
        if _audits(answers, rmap) is None:  # before AWS is opened
            return BAD_INPUT_EXIT
    table = boto3.Session(profile_name=args.profile, region_name=REGION).resource("dynamodb").Table(args.table)
    now = datetime.now(timezone(timedelta(hours=7))).isoformat(timespec="seconds")
    if args.command == "review":
        return run_review(table, jobs, [s for s in args.group.split(",") if s], args.apply, now)
    if args.command == "merge":
        return run_merge(table, answers, rmap, args.label, _set(args.group), args.apply, now)
    if args.command == "fill":
        return run_fill(table, answers, rmap, _set(args.hidden), args.apply, now)
    return run_complete(table, answers, rmap, _set(args.hidden), args.apply, now, args.day, args.camera)


if __name__ == "__main__":
    raise SystemExit(main())
