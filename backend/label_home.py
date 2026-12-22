"""The label page's worklist and what a person's answers did (spec docs/superpowers/specs/2026-12-02-label-studio-design.md
5.6). `jobs` turns the pending frames of one camera into a few jobs, most useful first, each saying how many answers it
needs; `did` counts what a person did in the last days. Frames are whole audits (`_whole_audit` shape: `ai_boxes`,
`verdicts` and `missed` as lists). Nothing here touches AWS, and nothing in a job says that a frame is a check sheet.
"""

from __future__ import annotations

import json
import math
from collections.abc import Callable

import keep
import label_checks

SECONDS_PER_ANSWER = 12
DAYS = 7
ESTIMATE_DAYS = 3  # the newest job days of a camera that get the exact estimate; an older day costs every box
_HOURLY = ("AUD-", "TRN-")
_REVIEW_WAIT = ("review frame", "review frames")


def minutes(asks: int) -> int:
    """How long `asks` answers take, rounded up to whole minutes."""
    return math.ceil(asks * SECONDS_PER_ANSWER / 60)


def _id(frame: dict) -> str:
    return str(frame.get("audit_id", ""))


def _order(frame: dict) -> tuple[str, str]:
    return str(frame.get("capture_timestamp") or ""), _id(frame)


def _day(frame: dict) -> str:
    return str(frame.get("capture_timestamp") or "")[:10]


def _pending(frame: dict) -> bool:
    return frame.get("status") == "pending"


def _hourly(frame: dict) -> bool:
    return _id(frame).startswith(_HOURLY) and not label_checks.is_sheet(frame)


def has_shelf_job(pending: list[dict], holdout: str | None) -> bool:
    """Whether these waiting frames of one camera make a `shelf` job: the only place a check sheet is shown, since a
    sheet on its own would be known for one."""
    return any(_hourly(f) and not (holdout and _day(f) == holdout) for f in pending)


def _far(frames: list[dict]) -> int | None:
    values = [
        f["far_cans"] for f in frames if isinstance(f.get("far_cans"), int) and not isinstance(f["far_cans"], bool)
    ]
    return sum(values) if values else None


def _job(kind: str, day: str | None, frames: list[dict], numbers: dict, due: str | None = None) -> dict:
    return {
        "kind": kind,
        "day": day,
        "audit_ids": [_id(f) for f in frames],
        "frames": len(frames),
        "boxes": numbers["boxes"],
        "kept": numbers["kept"],
        "closed": numbers["closed"],
        "asks": numbers["asks"],
        "about": numbers["about"],
        "minutes": minutes(numbers["asks"]),
        "due": due,
        "far": _far(frames),
    }


def _asked(frames: list[dict], asks_of: Callable[[dict], int]) -> dict:
    boxes = sum(len(f.get("ai_boxes") or []) for f in frames)
    asks = sum(asks_of(f) for f in frames)
    return {"boxes": boxes, "kept": boxes - asks, "closed": 0, "asks": asks, "about": False}


def jobs(
    frames: list[dict],
    training: dict,
    estimate: Callable[[list[dict]], dict],
    asks_of: Callable[[dict], int],
    email: str,
    older: Callable[[list[dict]], dict] | None = None,
) -> list[dict]:
    """The worklist of one camera: `run` (pending review frames), `compare` (pending comparison frames), `test_day`
    (pending hourly frames of the loop's held-out day), then one `shelf` job per other day with pending hourly frames,
    newest day first; a job without a frame is left out. `estimate(day_frames)` gives a day's {"boxes", "kept",
    "closed", "asks", "about"}; with `older`, only the ESTIMATE_DAYS newest days of the test_day and shelf jobs (the
    held-out day among them when it is one of the newest) are estimated, and `older(day_frames)` gives the numbers of
    every older day (Ruling R37: the estimate replans a day, and a backlog must not make the page slow). `asks_of(frame)`
    the boxes the studio asks on one review or comparison frame. A pending check sheet assigned to `email` is the last
    frame of the newest shelf job; without a shelf job, and for anyone else, it is in no job."""
    pending = sorted((f for f in frames if _pending(f)), key=_order)
    run = [f for f in pending if _id(f).startswith("REV-")]
    compare = [f for f in pending if _id(f).startswith("CMP-")]
    holdout = training.get("holdout_day")
    by_day: dict[str, list[dict]] = {}
    for f in pending:
        if _hourly(f):
            by_day.setdefault(_day(f), []).append(f)
    test_day = by_day.pop(holdout, []) if holdout else []
    sheets = sorted(
        (f for f in pending if label_checks.is_sheet(f) and f.get("assigned_to") == email),
        key=lambda f: (str(f.get("sampled_at") or ""), _id(f)),
    )
    if by_day:
        by_day[max(by_day)].extend(sheets)
    waiting = str(training.get("waiting_for") or "")
    due = training.get("until") if waiting.endswith(_REVIEW_WAIT) else None
    newest = sorted({*by_day, *([holdout] if test_day else [])}, reverse=True)[:ESTIMATE_DAYS]

    def cost(day: str, day_frames: list[dict]) -> dict:
        return estimate(day_frames) if older is None or day in newest else older(day_frames)

    out = []
    if run:
        out.append(_job("run", None, run, _asked(run, asks_of), due))
    if compare:
        out.append(_job("compare", None, compare, _asked(compare, asks_of)))
    if test_day:
        out.append(_job("test_day", holdout, test_day, cost(holdout, test_day)))
    for day in sorted(by_day, reverse=True):
        out.append(_job("shelf", day, by_day[day], cost(day, by_day[day])))
    return out


def _checks_of(frame: dict) -> list[dict]:
    raw = frame.get("checks_json", frame.get("checks"))
    if isinstance(raw, str):
        try:
            raw = json.loads(raw)
        except ValueError:
            return []
    return [c for c in raw if isinstance(c, dict)] if isinstance(raw, list) else []


def _kept_from(verdict: dict) -> str | None:
    return verdict.get("kept_from") or None


def _source(kept_from: str) -> tuple[str, str | None]:
    """(audit id, box id text or None) of a `kept_from`: "<audit_id>#<box_id>" or a plain audit id."""
    audit_id, _, box = kept_from.partition("#")
    return audit_id, box or None


def did(frames: list[dict], email: str, training: dict, since: str) -> dict:
    """What `email` did in the days since `since` (ISO text): `answers` are the verdicts and missed marks a person
    gave (not the ones the system kept: `kept_from`) on frames labelled by them; `boxes` and `frames` count the
    frames of any kind (hourly, review, comparison) the person saved holding one of those answers, and the frames
    the system closed holding a verdict kept from such a frame; `scored` is how many of those frames are scoring
    frames (AUD-); `checks` reads those frames' `checks_json`. Check sheets are not counted."""
    recent = [
        f
        for f in frames
        if f.get("status") == "done" and not label_checks.is_sheet(f) and str(f.get("labeled_at") or "") >= since
    ]
    mine = [f for f in recent if f.get("labeled_by") == email]
    answered = [f for f in mine if any(not _kept_from(v) for v in [*f.get("verdicts", []), *f.get("missed", [])])]
    answers = sum(1 for f in mine for v in [*f.get("verdicts", []), *f.get("missed", [])] if not _kept_from(v))
    answered_ids = {_id(f) for f in answered}
    given = {(_id(f), str(v.get("box_id"))) for f in answered for v in f.get("verdicts", []) if not _kept_from(v)}

    def came_from_a_person(verdict: dict, is_mark: bool) -> bool:
        source = _kept_from(verdict)
        if source is None:
            return False
        audit_id, box = _source(source)
        if audit_id not in answered_ids:
            return False
        return is_mark or box is None or (audit_id, box) in given

    closed = [
        f
        for f in recent
        if f.get("labeled_by") == keep.KEPT_BY
        and (
            any(came_from_a_person(v, False) for v in f.get("verdicts", []))
            or any(came_from_a_person(m, True) for m in f.get("missed", []))
        )
    ]
    counted = [*answered, *closed]
    checks = [c for f in answered for c in _checks_of(f)]
    return {
        "days": DAYS,
        "answers": answers,
        "boxes": sum(len(f.get("ai_boxes") or []) for f in counted),
        "frames": len(counted),
        "scored": sum(1 for f in counted if _id(f).startswith("AUD-")),
        "checks": {"same": sum(1 for c in checks if c.get("same") is True), "asked": len(checks)},
        "clean_new": training.get("clean_new"),
        "min_clean_labels": training.get("min_clean_labels"),
    }
