"""Closes the labelling frames that waited too long and that nobody touched (self-labelling design 5.8).

Pending frames never expire, so the queue only grows. milk-ops sets an old, untouched pending frame to `skipped`, as
if a person had pressed Skip, and writes who closed it, when and why. A frame that anyone has touched in any way (an
answer, a missed point, a label, an agent's mark) is never closed, and the write is conditional on the frame still
being exactly as it was read, so a person who saves between the read and the write wins.

    python -m ops.close_frames --root R --camera C [--env development] [--region ap-southeast-1] [--apply]

Without --apply it only lists what it would close. A `close_stale` block that does not read stops --apply before
anything is written; the dry run then lists by the default days and says so. Standard library plus boto3 (imported
when a table is opened).
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from dataclasses import dataclass, fields
from datetime import datetime, timedelta
from pathlib import Path

from ops.audit_facts import REGION, _plain, scan_audits
from ops.cycle_state import Layout, RunState, list_runs, load_settings
from training.store_view.holdout_days import ICT, read_days

CLOSED_BY = "milk-ops"
STALE_FRAME, STALE_REVIEW = "stale_frame", "stale_review"
NOTES = {
    STALE_FRAME: "closed by milk-ops: older than 3 days and nobody had labelled it",
    STALE_REVIEW: "closed by milk-ops: 3 days past its run's cut-off and nobody had answered it",
}
SCORING_KINDS = ("AUD", "TRN")  # closed after their own age
COMPARE_KIND, REVIEW_KIND = "CMP", "REV"
KINDS = (*SCORING_KINDS, COMPARE_KIND, REVIEW_KIND)  # any other prefix (CHK, ...) is never closed
# What a person or an agent leaves on a frame. A frame with any of them (the key present, whatever its value) is
# touched: never closed, and not closed by a write that finds one that was not there when the frame was read. The
# agent's and the re-judge's marks are written by training/store_view/agent_answers.py and rejudge.py.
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
)
ANSWERS = ("verdicts_json", "missed_json")
_EMPTY = (None, "", "[]")
_CLOCK = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$")
_NEVER = ""  # the start of a parallel run that names none: stands for "could cover any frame"


@dataclass(frozen=True)
class CloseSettings:
    enabled: bool = False
    after_days: int = 3
    at: str = "12:00"


def close_settings(settings: dict) -> CloseSettings:
    """The `close_stale` block of the settings over the defaults. A block that does not read exactly (not an object, an
    unknown key, a text for a switch, fewer than one day, a clock that is not HH:MM) is a ValueError: never guessed at."""
    block = settings.get("close_stale")
    if block is None:
        block = {}
    if not isinstance(block, dict):
        raise ValueError(f"close_stale must be an object of settings, not {block!r}")
    known = {f.name for f in fields(CloseSettings)}
    unknown = sorted(str(key) for key in set(block) - known)
    if unknown:
        raise ValueError(f"unknown close_stale setting(s): {', '.join(unknown)}")
    found = CloseSettings(**block)
    if not isinstance(found.enabled, bool):
        raise ValueError(f"close_stale.enabled must be true or false, not {found.enabled!r}")
    if not isinstance(found.after_days, int) or isinstance(found.after_days, bool) or found.after_days < 1:
        raise ValueError(f"close_stale.after_days must be a whole number of at least 1, not {found.after_days!r}")
    if not isinstance(found.at, str) or not _CLOCK.match(found.at):
        raise ValueError(f"close_stale.at must be a clock time HH:MM, not {found.at!r}")
    return found


def close_due(now: datetime, last_day: str | None, s: CloseSettings) -> bool:
    """Whether the turn is due: switched on, the clock at or past `s.at`, and not yet run on the day of `now`."""
    return s.enabled and now.strftime("%H:%M") >= s.at and last_day != now.date().isoformat()


def _empty(audit: dict, name: str) -> bool:
    return audit.get(name) in _EMPTY


def _pending_and_unmarked(audit: dict) -> bool:
    return audit.get("status") == "pending" and _empty(audit, "missed_json") and not any(m in audit for m in MARKS)


def untouched(audit: dict) -> bool:
    """A pending frame with no answer, no missed point and none of the marks."""
    return _pending_and_unmarked(audit) and _empty(audit, "verdicts_json")


def _machine_answers(text) -> bool:
    """Whether `text` is empty or only the review push's own answers: a Right on a box and nothing else."""
    if text in _EMPTY:
        return True
    try:
        answers = json.loads(text)
    except (TypeError, ValueError):
        return False
    return isinstance(answers, list) and all(
        isinstance(a, dict) and set(a) == {"box_id", "verdict"} and a["verdict"] == "correct" for a in answers
    )


def untouched_review(audit: dict) -> bool:
    """As `untouched`, but a review frame is pushed with a Right on each box the machine accepted: those answers, and
    only those, are not a person's."""
    return _pending_and_unmarked(audit) and _machine_answers(audit.get("verdicts_json"))


def undecided_parallel(versions: dict[str, dict]) -> dict[str, str]:
    """{version: parallel_started_at} of the releases running in parallel whose label-free comparison has not passed.
    A start that the row does not give is kept as "", which to_close reads as covering every frame."""
    return {
        v: str(row.get("parallel_started_at") or _NEVER)
        for v, row in versions.items()
        if row.get("status") == "parallel" and "label_free" not in row
    }


def _time(text) -> datetime | None:
    """A timestamp with an offset; None when it is not one."""
    try:
        t = datetime.fromisoformat(text)
    except (TypeError, ValueError):
        return None
    return t if t.utcoffset() is not None else None


def review_cutoffs(runs: list[RunState]) -> dict[str, str]:
    """{review audit id: the cut-off of its run}; a frame in several runs takes the latest. A cut-off that is missing
    or does not read names no frame: its frames are not closed."""
    latest: dict[str, tuple[datetime, str]] = {}
    for run in runs:
        t = _time(run.cutoff)
        if t is None:
            continue
        for audit_id in run.review_audits:
            if audit_id not in latest or t > latest[audit_id][0]:
                latest[audit_id] = (t, run.cutoff)
    return {audit_id: text for audit_id, (_, text) in latest.items()}


def _kind(audit: dict, camera: str | None) -> str | None:
    audit_id = str(audit.get("audit_id", ""))
    for kind in KINDS:
        if audit_id.startswith(f"{kind}-" if camera is None else f"{kind}-{camera}-"):
            return kind if camera is None or audit.get("camera_id") == camera else None
    return None


def to_close(
    audits: list[dict],
    now: datetime,
    newest_holdout: str | None,
    parallel: dict[str, str],
    cutoffs: dict[str, str],
    after_days: int = 3,
    camera: str | None = None,
) -> list[tuple[dict, str]]:
    """The frames to close and why, in the order given (spec 5.8). Days are days in ICT. A frame whose time does not
    read is kept; so is one that a parallel run (or a run whose start does not read) could cover."""
    today = now.astimezone(ICT).date()
    started = [_time(s) for s in parallel.values()]
    picked: list[tuple[dict, str]] = []
    for audit in audits:
        kind = _kind(audit, camera)
        if kind == REVIEW_KIND:
            cutoff = _time(cutoffs.get(audit.get("audit_id")))
            if cutoff is not None and now > cutoff + timedelta(days=after_days) and untouched_review(audit):
                picked.append((audit, STALE_REVIEW))
            continue
        if kind is None:
            continue
        taken = _time(audit.get("capture_timestamp"))
        if taken is None or (today - taken.astimezone(ICT).date()).days <= after_days:
            continue
        if any(s is None or s <= taken for s in started) or not untouched(audit):
            continue
        if kind == COMPARE_KIND:
            if audit.get("candidate_version") in parallel:
                continue
        elif taken.astimezone(ICT).date().isoformat() == newest_holdout:
            continue
        picked.append((audit, STALE_FRAME))
    return picked


def _same_as_read(audit: dict, name: str, names: dict, values: dict) -> str:
    """The condition that `name` is still what it was when the frame was read."""
    names[f"#{name}"] = name
    if name not in audit:
        return f"attribute_not_exists(#{name})"
    if audit[name] is None:
        values[":null"] = "NULL"
        return f"attribute_type(#{name}, :null)"
    values[f":{name}"] = audit[name]
    return f"#{name} = :{name}"


def close(table, audit: dict, reason: str, now: datetime) -> bool:
    """Sets a frame to skipped, by `milk-ops`, when it is still exactly as it was read: pending, its answers the same
    text (or still absent) and none of the marks on it. False when it changed meanwhile or is gone."""
    from botocore.exceptions import ClientError

    names: dict[str, str] = {"#status": "status"}
    values: dict = {":pending": "pending"}
    conditions = ["#status = :pending"]
    conditions += [_same_as_read(audit, name, names, values) for name in ANSWERS]
    for mark in MARKS:
        names[f"#{mark}"] = mark
        conditions.append(f"attribute_not_exists(#{mark})")
    stamp = now.isoformat(timespec="seconds")
    new = {
        "status": "skipped",
        "skip_reason": "other",
        "closed_by": CLOSED_BY,
        "closed_at": stamp,
        "close_reason": reason,
        "skip_note": NOTES[reason],
    }
    for name, value in new.items():
        names[f"#{name}"] = name
        values[f":set_{name}"] = value
    try:
        table.update_item(
            Key={"store_id": audit["store_id"], "audit_id": audit["audit_id"]},
            UpdateExpression="SET " + ", ".join(f"#{name} = :set_{name}" for name in new),
            ConditionExpression=" AND ".join(conditions),
            ExpressionAttributeNames=names,
            ExpressionAttributeValues=values,
        )
    except ClientError as exc:
        if exc.response.get("Error", {}).get("Code") == "ConditionalCheckFailedException":
            return False
        raise
    return True


def plan(
    audits: list[dict], versions: dict[str, dict], layout: Layout, now: datetime, after_days: int, camera: str
) -> list[tuple[dict, str]]:
    """The frames to close, with the held-out days, the runs and the parallel releases read as they are now."""
    days = read_days(layout.holdout_file)
    return to_close(
        audits,
        now,
        max(days) if days else None,
        undecided_parallel(versions),
        review_cutoffs(list_runs(layout)),
        after_days,
        camera,
    )


def apply(table, picked: list[tuple[dict, str]], now: datetime) -> tuple[list[str], list[str]]:
    """Closes each frame by its own conditional write. Returns the ids closed and the ids left (changed meanwhile)."""
    closed: list[str] = []
    left: list[str] = []
    for audit, reason in picked:
        (closed if close(table, audit, reason, now) else left).append(audit["audit_id"])
    return closed, left


def _versions(table, camera: str) -> dict[str, dict]:
    from boto3.dynamodb.conditions import Key

    kwargs = {"KeyConditionExpression": Key("camera_id").eq(camera)}
    rows: dict[str, dict] = {}
    while True:
        page = table.query(**kwargs)
        rows.update({item["version_id"]: _plain(item) for item in page.get("Items", [])})
        if not page.get("LastEvaluatedKey"):
            return rows
        kwargs["ExclusiveStartKey"] = page["LastEvaluatedKey"]


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="ops.close_frames", description=__doc__.split("\n\n")[0])
    p.add_argument("--root", required=True, type=Path, help="the counting machine's folder")
    p.add_argument("--camera", required=True)
    p.add_argument("--env", default="development")
    p.add_argument("--region", default=REGION)
    p.add_argument("--apply", action="store_true", help="close the frames; without it nothing is written")
    p.add_argument("--now", help="the time to judge by (ISO with offset), for a what-if; default: now")
    args = p.parse_args(argv)
    now = datetime.fromisoformat(args.now) if args.now else datetime.now(ICT)
    if now.utcoffset() is None:
        p.error("--now needs an offset, e.g. 2026-12-10T12:00:00+07:00")
    layout = Layout(args.root, args.camera)
    after_days = CloseSettings().after_days
    try:
        settings = load_settings(layout)
    except (OSError, ValueError):
        settings = None  # the config is not needed to look; its block is judged only when it is read
    if settings is not None:
        try:
            after_days = close_settings(settings).after_days
        except ValueError as exc:
            if args.apply:  # never closes by a number it guessed
                print(f"close_stale settings do not read: {exc}; nothing written", file=sys.stderr)
                return 1
            print(f"close_stale settings do not read: {exc}; listed with the defaults (after_days {after_days})")

    import boto3

    dynamodb = boto3.resource("dynamodb", region_name=args.region)
    audits_table = dynamodb.Table(f"milk-backend-{args.env}-audits")
    versions = _versions(dynamodb.Table(f"milk-backend-{args.env}-model-versions"), args.camera)
    picked = plan(scan_audits(audits_table, args.camera), versions, layout, now, after_days, args.camera)

    counts = dict.fromkeys(KINDS, 0)
    for audit, reason in picked:
        counts[str(audit["audit_id"]).split("-", 1)[0]] += 1
        taken = _time(audit.get("capture_timestamp"))
        day = taken.astimezone(ICT).date().isoformat() if taken else "-"
        print(f"{audit['audit_id']}  {day}  {reason}")
    print("  ".join(f"{kind}: {n}" for kind, n in counts.items()) + f"  (total {len(picked)})")
    if not args.apply:
        print("dry run: nothing written (use --apply)")
        return 0
    closed, left = apply(audits_table, picked, now)
    print(f"closed {len(closed)}, left {len(left)} (changed since they were read)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
