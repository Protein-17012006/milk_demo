"""What keeping would have done on days people labelled in full (spec 2026-12-02-label-studio-design.md, 5.9).

Before keeping is switched on (LABEL_KEEP=1) this replays the rule of backend/keep.py over an export of the audits
table: for every camera-day, each hourly frame (AUD-, TRN-) a person saved is planned against the answers of the frames
captured before it that day (keep.plan_boxes), and what the plan would have kept is compared with what the person really
answered on that box. It reads files and prints; it touches no table, no bucket and no network, and writes no file.

    python scripts/keep_measure.py --audits FILE.json [--masters FILE.json] [--camera ID] [--from YYYY-MM-DD]

The last line is PASS or BELOW, the numbers read against the spec; the decision to switch on is not the script's.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

import blind_labels  # noqa: E402
import keep  # noqa: E402
import label_checks  # noqa: E402
from common import DEFAULT_ALIAS_MAP  # noqa: E402

MIN_KEPT_SHARE = 0.75
MAX_SAME_PERSON_SWAP = 0.02
MIN_DAYS = 2
_HOURLY = ("AUD-", "TRN-")
_COLUMNS = (
    ("day", None),
    ("frames", "frames"),
    ("boxes", "boxes"),
    ("with look", "with_look"),
    ("kept", "kept"),
    ("kept share", "kept_share"),
    ("compared", "compared"),
    ("kept same", "kept_same"),
    ("same share", "kept_same_share"),
    ("swapped", "flavour_swapped"),
    ("swapped share", "flavour_swapped_share"),
    ("same-person pairs", "same_person_pairs"),
    ("same-person swapped share", "same_person_flavour_swapped_share"),
)


def _share(part: int, whole: int) -> float | None:
    return round(part / whole, 3) if whole else None


def _order(frame: dict) -> tuple[str, str]:
    return str(frame.get("capture_timestamp") or ""), str(frame.get("audit_id", ""))


def _is_target(frame: dict) -> bool:
    """A done hourly frame a person saved: not closed by the system."""
    hourly = str(frame.get("audit_id", "")).startswith(_HOURLY)
    return hourly and not frame.get("keep_closed") and frame.get("labeled_by") != keep.KEPT_BY


def _own_answers(frame: dict, hidden) -> dict[str, str]:
    """Source ("<audit id>#<box id>") -> the answer a person gave on that box of `frame`; an answer that was itself kept
    (`kept_from`) is left out, so comparing with it would be circular."""
    own = {**frame, "verdicts": [v for v in frame.get("verdicts") or [] if not v.get("kept_from")]}
    return {u.source: u.answer for u in keep.units_of(own, hidden)}


def _replay_day(frames: list[dict], look_alikes, catalog: set[str] | None, tally: dict) -> None:
    """Adds the counts of one camera-day (`frames` in capture order) to `tally`. `kept` counts every box the plan keeps,
    the box asked again as a check (one kept product on a frame with at least keep.CHECK_MIN kept products) among them,
    so it overstates what keeping saves by at most one box per such frame; `compared` the kept boxes that also have an
    answer of a person's own to compare with. The day counts in `days` only when a box of its targets has a look: a
    day from before the worker sent looks adds to frames and boxes, never to the days the spec asks for (5.9)."""
    hidden = look_alikes.hidden
    done = [f for f in frames if f.get("status") == "done" and not label_checks.is_sheet(f)]
    units = [keep.units_of(f, hidden) for f in done]
    if catalog is None:
        catalog = {u.answer for each in units for u in each if keep.is_product(u.answer)}
    by_id = {f.get("audit_id"): f for f in done}
    for index, frame in enumerate(done):
        if not _is_target(frame):
            continue
        tally["frames"] += 1
        earlier = [u for each in units[:index] for u in each]
        stored = _own_answers(frame, hidden)
        for box, plan in zip(frame.get("ai_boxes") or [], keep.plan_boxes(frame, earlier, catalog), strict=True):
            tally["boxes"] += 1
            if keep.decode_look(box.get("look")) is not None:
                tally["with_look"] += 1
                tally["days"].add((frame.get("camera_id"), str(frame.get("capture_timestamp"))[:10]))
            if plan.state != "kept":
                continue
            tally["kept"] += 1
            mine = stored.get(f"{frame.get('audit_id')}#{box['box_id']}")
            if mine is None:
                continue
            tally["compared"] += 1
            tally["kept_same"] += plan.answer == mine
            swapped = (
                plan.answer != mine
                and keep.is_product(plan.answer)
                and keep.is_product(mine)
                and mine in look_alikes.groups.get(plan.answer, ())
            )
            tally["flavour_swapped"] += swapped
            giver = by_id.get(str(plan.source).partition("#")[0])
            if giver is not None and giver.get("labeled_by") and giver.get("labeled_by") == frame.get("labeled_by"):
                tally["same_person_pairs"] += 1
                tally["same_person_swapped"] += swapped


def _counts(frames: list[dict], look_alikes, catalog: set[str] | None) -> dict:
    """The counts of the replay over `frames` (see measure), with the days as a number."""
    tally = {
        "days": set(),
        "frames": 0,
        "boxes": 0,
        "with_look": 0,
        "kept": 0,
        "compared": 0,
        "kept_same": 0,
        "flavour_swapped": 0,
        "same_person_pairs": 0,
        "same_person_swapped": 0,
    }
    groups: dict[tuple, list[dict]] = {}
    for frame in sorted(frames, key=_order):
        day = str(frame.get("capture_timestamp") or "")[:10]
        if day:
            groups.setdefault((frame.get("camera_id"), day), []).append(frame)
    for day_frames in groups.values():
        _replay_day(day_frames, look_alikes, catalog, tally)
    return {**tally, "days": len(tally["days"])}


def _result(c: dict) -> dict:
    return {
        "days": c["days"],
        "frames": c["frames"],
        "boxes": c["boxes"],
        "with_look": c["with_look"],
        "kept": c["kept"],
        "kept_share": _share(c["kept"], c["with_look"]),
        "compared": c["compared"],
        "kept_same": c["kept_same"],
        "kept_same_share": _share(c["kept_same"], c["compared"]),
        "flavour_swapped": c["flavour_swapped"],
        "flavour_swapped_share": _share(c["flavour_swapped"], c["compared"]),
        "same_person_pairs": c["same_person_pairs"],
        "same_person_flavour_swapped_share": _share(c["same_person_swapped"], c["same_person_pairs"]),
    }


def measure(frames: list[dict], look_alikes=blind_labels.NONE, catalog: set[str] | None = None) -> dict:
    """Replays keeping over `frames`: audits rows shaped as keep_store._frame_of shapes them (frame_of), of any cameras
    and days; only the frames of a frame's own camera-day give to it. `look_alikes` (blind_labels.LookAlikes) says which
    Rights are masks and which answers are look-alikes of each other; `catalog` is the labels a kept answer may name
    (None: every product answer found in the frames). `days` counts the camera-days whose targets have a box with a
    look. `kept` is every box of the targets the plan keeps, `compared`
    those of them with a person's own answer; `kept_share` is kept / with_look, the other shares are over `compared`
    (the same-person one over its pairs). A share is rounded to three decimals and None when nothing was measured."""
    return _result(_counts(frames, look_alikes, catalog))


def _judge(c: dict) -> tuple[list[str], bool]:
    """The threshold lines and whether the counts meet the spec (5.9), read on the unrounded fractions."""
    lines, passed = [], True
    if c["days"] >= MIN_DAYS:
        lines.append(f"days with looks: {c['days']} (needs >= {MIN_DAYS}) ok")
    else:
        passed = False
        lines.append(f"days with looks: {c['days']} of {MIN_DAYS} needed")
    checks = (
        ("kept share", c["kept"], c["with_look"], f">= {MIN_KEPT_SHARE}", lambda v: v >= MIN_KEPT_SHARE),
        (
            "same-person flavour swapped share",
            c["same_person_swapped"],
            c["same_person_pairs"],
            f"<= {MAX_SAME_PERSON_SWAP}",
            lambda v: v <= MAX_SAME_PERSON_SWAP,
        ),
    )
    for name, part, whole, rule, holds in checks:
        if not whole:
            passed = False
            lines.append(f"{name}: could not be measured (nothing to measure it on); needs {rule}")
            continue
        ok = holds(part / whole)
        passed = passed and ok
        lines.append(f"{name}: {part / whole:.3f} (needs {rule}) {'ok' if ok else 'below'}")
    return lines, passed


# --- rows, as the table export holds them -------------------------------------------------------------------------


def _is_number(value) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _objects(row: dict, name: str) -> list[dict]:
    """The field `name` of the row as a list of objects: the stored text or an already parsed list."""
    value = row.get(name)
    if value is None:
        return []
    if isinstance(value, str):
        value = json.loads(value or "[]")
    if not isinstance(value, list) or not all(isinstance(entry, dict) for entry in value):
        raise ValueError(f"{name} is not a list of objects")
    return value


def frame_of(row: dict) -> dict:
    """An audits row as a frame (as keep_store._frame_of shapes it): ai_boxes, verdicts and missed read from their
    `*_json` fields. ValueError when the row cannot be one."""
    if not isinstance(row, dict) or not row.get("audit_id"):
        raise ValueError("a row without an audit_id")
    frame = {k: v for k, v in row.items() if k not in ("ai_boxes_json", "verdicts_json", "missed_json")}
    frame["ai_boxes"] = _objects(row, "ai_boxes_json")
    frame["verdicts"] = _objects(row, "verdicts_json")
    frame["missed"] = _objects(row, "missed_json")
    for box in frame["ai_boxes"]:
        place = box.get("box")
        if not isinstance(box.get("box_id"), int) or isinstance(box.get("box_id"), bool):
            raise ValueError("a box without an integer box_id")
        if not (isinstance(place, (list, tuple)) and len(place) == 4 and all(_is_number(v) for v in place)):
            raise ValueError("a box without four numbers")
    if not all(isinstance(v.get("box_id"), int) and not isinstance(v.get("box_id"), bool) for v in frame["verdicts"]):
        raise ValueError("a verdict without an integer box_id")
    if not all(_is_number(m.get("x")) and _is_number(m.get("y")) for m in frame["missed"]):
        raise ValueError("a missed mark without numbers x and y")
    return frame


def _read_list(path: str) -> list:
    """The JSON list in the file `path`; ValueError with one plain line when it cannot be read or is not a list."""
    try:
        value = json.loads(Path(path).read_text(encoding="utf-8-sig"))
    except (OSError, ValueError) as exc:
        raise ValueError(
            f"{path}: not readable as JSON ({type(exc).__name__}); a JSON list of rows is expected"
        ) from exc
    if not isinstance(value, list):
        raise ValueError(f"{path}: a JSON list of rows is expected")
    return value


def _catalog_of(masters: list[dict]) -> set[str]:
    """The labels the API offers (handler._choices_of, whose module reads the environment at import, so rebuilt here):
    the model_alias of the SKU Master rows, then the built-in table."""
    return {m["model_alias"] for m in masters if m.get("model_alias")} | set(DEFAULT_ALIAS_MAP)


# --- output -------------------------------------------------------------------------------------------------------


def _table(rows: list[tuple[str, dict]]) -> list[str]:
    cells = [[name for name, _ in _COLUMNS]]
    for label, result in rows:
        cells.append([label] + ["-" if result[key] is None else str(result[key]) for _, key in _COLUMNS[1:]])
    widths = [max(len(line[i]) for line in cells) for i in range(len(_COLUMNS))]
    return [
        "  ".join(
            text.ljust(w) if i == 0 else text.rjust(w) for i, (text, w) in enumerate(zip(line, widths, strict=True))
        )
        for line in cells
    ]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Measure what keeping would have done on labelled days.")
    parser.add_argument("--audits", required=True, help="export of the audits table: a JSON list of rows")
    parser.add_argument("--masters", help="export of the SKU Master table: a JSON list of rows")
    parser.add_argument("--camera", help="the camera to measure (needed when the rows have several)")
    parser.add_argument("--from", dest="first_day", help="leave out days before this one (YYYY-MM-DD)")
    args = parser.parse_args(argv)

    try:
        rows = _read_list(args.audits)
        masters = _read_list(args.masters) if args.masters else []
        if not all(isinstance(m, dict) for m in masters):
            raise ValueError(f"{args.masters}: a JSON list of rows (objects) is expected")
    except ValueError as exc:
        print(exc)
        return 2
    frames, unreadable = [], 0
    for row in rows:
        try:
            frames.append(frame_of(row))
        except (ValueError, TypeError):
            unreadable += 1
    cameras = sorted({str(f.get("camera_id")) for f in frames})
    if args.camera is None and len(cameras) > 1:
        print(f"The rows are of several cameras ({', '.join(cameras)}): pass --camera ID.")
        return 2
    if args.camera is not None and args.camera not in cameras:
        print(f"No row of camera {args.camera} in {args.audits}.")
        return 2
    frames = [
        f
        for f in frames
        if (args.camera is None or str(f.get("camera_id")) == args.camera)
        and (args.first_day is None or str(f.get("capture_timestamp") or "")[:10] >= args.first_day)
    ]

    if not args.masters:
        print("No SKU Master given: built-in alias table only.")
    if unreadable:
        print(f"{unreadable} rows could not be read and are left out.")
    look_alikes = blind_labels.look_alike_groups(masters, DEFAULT_ALIAS_MAP)
    catalog = _catalog_of(masters)

    by_day: dict[str, list[dict]] = {}
    for frame in frames:
        by_day.setdefault(str(frame.get("capture_timestamp") or "")[:10], []).append(frame)
    rows = []
    for day in sorted(by_day):
        result = measure(by_day[day], look_alikes, catalog)
        if result["frames"]:
            rows.append((day, result))
    counts = _counts(frames, look_alikes, catalog)
    rows.append(("total", _result(counts)))
    print("\n".join(_table(rows)))
    lines, passed = _judge(counts)
    print("\n".join(lines))
    print("PASS" if passed else "BELOW")
    return 0


if __name__ == "__main__":
    sys.exit(main())
