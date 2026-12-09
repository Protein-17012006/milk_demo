"""The robustness benchmark file: labelled camera frames, each with its day, hour, episode (a run of frames that show
the same shelf arrangement, from the day segments) and its units (can boxes or points). Later steps score a detector
against these records.

    import-team: the team's labelled frames (their own JSON layout) -> the benchmark file, checked

    python -m training.store_view.bench_manifest import-team --team FRAMES.json --segments DAYS_DIR \\
        [--holdout-days FILE] [--train-days D1,D2] [--frames CAMERA_DIR] --out bench.json
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from collections.abc import Iterable
from datetime import datetime
from pathlib import Path

from training.store_view.day_segments import load_all
from training.store_view.holdout_days import capture_time, read_days

VERSION = 1
CAMERA = "CAM-S01-A"
TEAM_SOURCE = "team-20261209"
TEAM_COMPLETE = ("prior_human_reference",)  # plus every group whose name starts with "night"


_AUDIT_ID = re.compile(r"AUD-.+-(\d{8})-(\d{2})")  # AUD-<camera>-<YYYYMMDD>-<HH>, a scoring-audit id


def _audit(capture_id: str) -> tuple[str, int] | None:
    """The (YYYYMMDD, hour) of a scoring-audit id; None when the id is not one or names no real day and hour."""
    found = _AUDIT_ID.fullmatch(capture_id)
    if not found or int(found.group(2)) > 23:
        return None
    try:
        datetime.strptime(found.group(1), "%Y%m%d")
    except ValueError:
        return None
    return found.group(1), int(found.group(2))


def _time(capture_id: str) -> datetime:
    when = capture_time(capture_id, None)
    if when is None:
        raise ValueError(f"capture id {capture_id!r} carries no time")
    return when


def day_hour(capture_id: str) -> tuple[str, int]:
    """The ICT day (YYYY-MM-DD) and hour a capture id or a scoring-audit id names."""
    audit = _audit(capture_id)
    if audit:
        day = audit[0]
        return f"{day[:4]}-{day[4:6]}-{day[6:]}", audit[1]
    when = _time(capture_id)
    return when.date().isoformat(), when.hour


def episode_of(capture_id: str, segments: list[dict]) -> str:
    """The segment that lists the frame, else the first segment of its day whose span holds it, else the day."""
    for seg in segments:
        if capture_id in seg["members"]:
            return seg["id"]
    audit = _audit(capture_id)
    if audit:
        return f"day-{audit[0]}-other"  # an audit id tells an hour, not a time: no guess by span
    when = _time(capture_id)
    day = when.strftime("%Y%m%d")
    for seg in segments:
        if seg["id"].split("-")[1] == day and datetime.fromisoformat(seg["first_ts"]) <= when <= datetime.fromisoformat(
            seg["last_ts"]
        ):
            return seg["id"]
    return f"day-{day}-other"


def archive_hashes(camera_dir: Path, days: Iterable[str]) -> dict[str, str]:
    """sha256 (hex) -> capture id (the file's stem) of every `<camera_dir>/<YYYY-MM-DD>/*.jpg` of the given days."""
    found: dict[str, str] = {}
    for day in sorted(set(days)):
        for path in sorted((Path(camera_dir) / day).glob("*.jpg")):
            found[hashlib.sha256(path.read_bytes()).hexdigest()] = path.stem
    return found


def record(
    capture_id: str,
    units: list[dict],
    segments: list[dict],
    sealed_days: set[str],
    source: str,
    complete: bool,
    tags: list[str],
    file: str | None = None,
    sha256: str | None = None,
) -> dict:
    day, hour = day_hour(capture_id)
    return {
        "capture_id": capture_id,
        "day": day,
        "hour": hour,
        "episode": episode_of(capture_id, segments),
        "set": "sealed" if day in sealed_days else "dev",
        "source": source,
        "complete": complete,
        "tags": tags,
        "file": file,
        "sha256": sha256,
        "units": units,
    }


def _identity(unit: dict) -> tuple:
    box, point = unit.get("box"), unit.get("point")
    return (
        tuple(box) if box is not None else None,
        tuple(point) if point is not None else None,
        unit.get("sku"),
        unit.get("can"),
        unit.get("ignore"),
    )


def _team_units(lists: dict) -> list[dict]:
    """One unit per distinct can across the record's named lists, tagged with every list that holds it."""
    has_lower = any(name.endswith("lower") for name in lists)
    found: dict[tuple, dict] = {}
    for name, items in lists.items():
        for item in items:
            key = _identity(item)
            if key not in found:
                found[key] = {
                    "box": item.get("box"),
                    "point": item.get("point"),
                    "sku": item.get("sku"),
                    "can": item.get("can"),
                    "ignore": item.get("ignore"),
                    "tier": "upper" if has_lower else None,
                    "visible": None,
                    "tags": [],
                }
            found[key]["tags"].append(name)
            if name.endswith("lower"):
                found[key]["tier"] = "lower"
    return list(found.values())


def import_team(
    frames: dict,
    segments: list[dict],
    sealed_days: set[str],
    train_days: set[str],
    archived: dict[str, str] | None = None,
) -> list[dict]:
    """The team's labelled frames as benchmark records, in the file's order. A frame listed under a scoring-audit id
    whose sha256 is in `archived` (sha256 -> capture id) is imported as that archived capture."""
    out = []
    for row in frames["records"]:
        group = row["group"]
        capture_id = row["capture_id"]
        if _audit(capture_id) and archived and row.get("sha256") in archived:
            capture_id = archived[row["sha256"]]
        day, _ = day_hour(capture_id)
        tags = [group] + (["train-day"] if day in train_days else [])
        out.append(
            record(
                capture_id,
                _team_units(row["units"]),
                segments,
                sealed_days,
                TEAM_SOURCE,
                group in TEAM_COMPLETE or group.startswith("night"),
                tags,
                row.get("file"),
                row.get("sha256"),
            )
        )
    return out


def validate(manifest: dict) -> list[str]:
    """What is wrong with the benchmark file; an empty list when it is sound."""
    problems = []
    if manifest.get("version") != VERSION:
        problems.append(f"version {manifest.get('version')!r}, expected {VERSION}")
    records = manifest.get("records", [])
    seen: set[str] = set()
    for rec in records:
        if rec["capture_id"] in seen:
            problems.append(f"{rec['capture_id']} is listed twice")
        seen.add(rec["capture_id"])
        for i, unit in enumerate(rec["units"]):
            if unit.get("box") is None and unit.get("point") is None:
                problems.append(f"{rec['capture_id']} unit {i} has neither a box nor a point")
    for field, label in (("day", "day"), ("episode", "episode")):
        sets: dict[str, set[str]] = {}
        for rec in records:
            sets.setdefault(rec[field], set()).add(rec["set"])
        for name, which in sets.items():
            if len(which) > 1:
                problems.append(f"{label} {name} has records in both sets")
    return problems


def _import_team(args) -> int:
    frames = json.loads(args.team.read_text(encoding="utf-8"))
    segments = load_all(args.segments, usable_only=False)
    sealed = set(read_days(args.holdout_days)) if args.holdout_days else set()
    train = {d for d in args.train_days.split(",") if d}
    audit_rows = [r for r in frames["records"] if _audit(r["capture_id"])]
    archived = None
    if args.frames:
        archived = archive_hashes(args.frames, {day_hour(r["capture_id"])[0] for r in audit_rows})
    manifest = {"version": VERSION, "camera": CAMERA, "records": import_team(frames, segments, sealed, train, archived)}
    groups: dict[str, list[int]] = {}
    for src, rec in zip(frames["records"], manifest["records"], strict=True):
        counts = groups.setdefault(src["group"], [0, 0])
        counts[0] += 1
        counts[1] += len(rec["units"])
    for name, (n_frames, n_cans) in groups.items():
        print(f"{name}: {n_frames} frames, {n_cans} cans")
    if args.frames:
        matched = sum(1 for r in audit_rows if r.get("sha256") in archived)
        print(f"audit ids: {matched} of {len(audit_rows)} matched to an archived capture")
    problems = validate(manifest)
    for problem in problems:
        print(problem)
    if problems:
        return 1
    args.out.write_text(json.dumps(manifest, indent=1, ensure_ascii=False), encoding="utf-8")
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("import-team", help="the team's labelled frames -> the benchmark file")
    p.add_argument("--team", type=Path, required=True, help="the team's frames JSON ({roi, records})")
    p.add_argument("--segments", type=Path, required=True, help="the folder of per-day segment files")
    p.add_argument("--holdout-days", type=Path, help="holdout days file: its days make the sealed set")
    p.add_argument("--train-days", default="", help="comma-separated YYYY-MM-DD days the detector trained on")
    p.add_argument("--frames", type=Path, help="the archive's camera folder: audit-id frames are matched by sha256")
    p.add_argument("--out", type=Path, required=True)
    p.set_defaults(run=_import_team)
    args = ap.parse_args(argv)
    return args.run(args)


if __name__ == "__main__":
    sys.exit(main())
