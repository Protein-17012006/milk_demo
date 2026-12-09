"""The robustness benchmark file: labelled camera frames, each with its day, hour, episode (a run of frames that show
the same shelf arrangement, from the day segments) and its units (can boxes or points). Later steps score a detector
against these records. The file is {version, camera, region, sealed_days, train_days, records}: `region` is the area
inside which a complete frame's labels are complete (None: the whole frame). Every command reads it through load().

    import-team: the team's labelled frames (their own JSON layout) -> the benchmark file, checked

    python -m training.store_view.bench_manifest import-team --team FRAMES.json --segments DAYS_DIR \\
        [--holdout-days FILE] [--train-days D1,D2] [--frames CAMERA_DIR] --out bench.json

    add-labels: a file of freshly made labels -> more records in the benchmark file (--replace takes corrected labels)

    python -m training.store_view.bench_manifest add-labels --bench B.json --labels L.json --segments DAYS_DIR \\
        --out B2.json [--replace]
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
from collections.abc import Iterable
from datetime import date, datetime
from pathlib import Path

from training.store_view.day_segments import load_all
from training.store_view.holdout_days import capture_held_out, capture_time, read_days

VERSION = 1
CAMERA = "CAM-S01-A"
TEAM_SOURCE = "team-20261209"
TEAM_COMPLETE = ("prior_human_reference",)  # plus every group whose name starts with "night"
RECORD_KEYS = ("capture_id", "day", "hour", "episode", "set", "source", "complete", "tags", "file", "sha256", "units")
UNIT_KEYS = ("box", "point", "sku", "can", "ignore", "tier", "visible", "tags")


_AUDIT_ID = re.compile(r"AUD-.+-(\d{8})-(\d{2})")  # AUD-<camera>-<YYYYMMDD>-<HH>, a scoring-audit id
_DAY = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")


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


def _is_day(text: str) -> bool:
    if not _DAY.fullmatch(text):
        return False
    try:
        date.fromisoformat(text)
    except ValueError:
        return False
    return True


def parse_days(text: str) -> list[str]:
    """Comma-separated YYYY-MM-DD days, sorted and without repeats; empty items are dropped."""
    items = [item.strip() for item in text.split(",")]
    for item in items:
        if item and not _is_day(item):
            raise ValueError(f"not a day (YYYY-MM-DD): '{item}'")
    return sorted({item for item in items if item})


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


def _team_capture_id(row: dict, archived: dict[str, str] | None) -> str:
    """The row's capture id; a scoring-audit id whose sha256 is in `archived` is that archived capture."""
    capture_id = row["capture_id"]
    if _audit(capture_id) and archived and row.get("sha256") in archived:
        return archived[row["sha256"]]
    return capture_id


def _of_sealed_day(row: dict, sealed_days: set[str], archived: dict[str, str] | None) -> bool:
    return day_hour(_team_capture_id(row, archived))[0] in sealed_days


def _exposure(capture_id: str, day: str, train_days: set[str]) -> str:
    """train-day when the detector trained on the frame's day and the frame lies outside the loop's fixed held-out
    windows (never trained on, even on a training day); an audit id tells no time, so its day alone decides."""
    if day in train_days and (_audit(capture_id) or not capture_held_out(capture_id, None, [])):
        return "train-day"
    return "not-train-day"


def import_team(
    frames: dict,
    segments: list[dict],
    sealed_days: set[str],
    train_days: set[str],
    archived: dict[str, str] | None = None,
) -> list[dict]:
    """The team's labelled frames as benchmark records, in the file's order. A frame listed under a scoring-audit id
    whose sha256 is in `archived` (sha256 -> capture id) is imported as that archived capture. A frame of a sealed day
    is left out: the team used these frames to choose a model, so they cannot be sealed, and a day is never split
    between the sets."""
    out = []
    for row in frames["records"]:
        if _of_sealed_day(row, sealed_days, archived):
            continue
        group = row["group"]
        capture_id = _team_capture_id(row, archived)
        day, _ = day_hour(capture_id)
        out.append(
            record(
                capture_id,
                _team_units(row["units"]),
                segments,
                sealed_days,
                TEAM_SOURCE,
                group in TEAM_COMPLETE or group.startswith("night"),
                [group, _exposure(capture_id, day, train_days)],
                row.get("file"),
                row.get("sha256"),
            )
        )
    return out


def _cans(units: list[dict]) -> int:
    """The units that are cans: can true and ignore false."""
    return sum(1 for u in units if u.get("can") and not u.get("ignore"))


def frames_fingerprint(records: list[dict]) -> str:
    """The sha256 of the frames a file holds: capture ids and image hashes only, in any order of the records. A
    prediction depends on the images alone, so it stays valid when the labels are edited."""
    pairs = sorted(([r["capture_id"], r["sha256"]] for r in records), key=lambda pair: pair[0])
    return hashlib.sha256(json.dumps(pairs).encode()).hexdigest()


def _texts(value) -> bool:
    return isinstance(value, list) and all(isinstance(item, str) for item in value)


def _numbers(value, count: int) -> bool:
    return (
        isinstance(value, (list, tuple))
        and len(value) == count
        and all(isinstance(v, (int, float)) and not isinstance(v, bool) for v in value)
    )


def _unit_problems(name: str, unit) -> list[str]:
    if not isinstance(unit, dict):
        return [f"{name} is not an object"]
    problems = [f"{name}: missing {key}" for key in UNIT_KEYS if key not in unit]
    problems += [f"{name}: {k} is not a bool" for k in ("can", "ignore") if k in unit and not isinstance(unit[k], bool)]
    if "tags" in unit and not _texts(unit["tags"]):
        problems.append(f"{name}: tags is not a list of text")
    for key, allowed in (("tier", ("upper", "lower")), ("visible", ("clear", "partial", "hidden"))):
        if unit.get(key) is not None and unit[key] not in allowed:
            problems.append(f"{name}: {key} {unit[key]!r}")
    if unit.get("box") is not None and not _numbers(unit["box"], 4):
        problems.append(f"{name}: box is not four numbers")
    if unit.get("point") is not None and not _numbers(unit["point"], 2):
        problems.append(f"{name}: point is not two numbers")
    if unit.get("box") is None and unit.get("point") is None:
        problems.append(f"{name} has neither a box nor a point")
    return problems


def validate(manifest: dict) -> list[str]:
    """What is wrong with the benchmark file; an empty list when it is sound."""
    problems = []
    if manifest.get("version") != VERSION:
        problems.append(f"version {manifest.get('version')!r}, expected {VERSION}")
    region = manifest.get("region")
    if region is not None and not (_numbers(region, 4) and region[0] < region[2] and region[1] < region[3]):
        problems.append(f"region {region!r}: expected [x0, y0, x1, y1] with x0 < x1 and y0 < y1")
    records = manifest.get("records", [])
    seen: set[str] = set()
    images: dict[str, str] = {}
    for index, rec in enumerate(records):
        name = rec.get("capture_id", f"record {index}")
        problems += [f"{name}: missing {key}" for key in RECORD_KEYS if key not in rec]
        if "capture_id" in rec:
            if name in seen:
                problems.append(f"{name} is listed twice")
            seen.add(name)
        sha = rec.get("sha256")
        if sha is not None:
            if sha in images:
                problems.append(f"{sha[:12]}: one image under {images[sha]} and {name}")
            else:
                images[sha] = name
        if "complete" in rec and not isinstance(rec["complete"], bool):
            problems.append(f"{name}: complete is not a bool")
        if "tags" in rec and not _texts(rec["tags"]):
            problems.append(f"{name}: tags is not a list of text")
        for i, unit in enumerate(rec.get("units") or []):
            problems += _unit_problems(f"{name} unit {i}", unit)
    for field, label in (("day", "day"), ("episode", "episode")):
        sets: dict[str, set[str]] = {}
        for rec in records:
            if field in rec and "set" in rec:
                sets.setdefault(rec[field], set()).add(rec["set"])
        for name, which in sets.items():
            if len(which) > 1:
                problems.append(f"{label} {name} has records in both sets")
    return problems


def load(path: Path) -> dict:
    """The benchmark file, checked by validate(): a file with problems is a ValueError that names the first five. A file
    written before the header keys loads with no region and no days."""
    manifest = json.loads(Path(path).read_text(encoding="utf-8"))
    problems = validate(manifest)
    if problems:
        raise ValueError(f"{path}: " + "; ".join(problems[:5]))
    manifest.setdefault("region", None)
    manifest.setdefault("sealed_days", [])
    manifest.setdefault("train_days", [])
    return manifest


def capture_ids(path: Path) -> list[str]:
    """The capture ids a file names, each once, in order: a JSON list of ids, a benchmark file (its records'
    capture_id) or a dataset README.json (its "frames"). Anything else is a ValueError. It does not validate()."""
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    ids = None
    if isinstance(data, list):
        ids = data
    elif isinstance(data, dict) and isinstance(data.get("records"), list):
        ids = [r.get("capture_id") if isinstance(r, dict) else None for r in data["records"]]
    elif isinstance(data, dict) and isinstance(data.get("frames"), list):
        ids = data["frames"]
    if ids is None or not all(isinstance(c, str) for c in ids):
        raise ValueError(f"{path}: not a list of capture ids, a benchmark file or a dataset README")
    return list(dict.fromkeys(ids))


def _summary(records: list[dict]) -> list[str]:
    """Frames, cans, episodes and days of each set that has records, then the frames no segment held."""
    lines = []
    for name in ("dev", "sealed"):
        rows = [r for r in records if r["set"] == name]
        if rows:
            cans = sum(_cans(r["units"]) for r in rows)
            episodes, days = len({r["episode"] for r in rows}), len({r["day"] for r in rows})
            lines.append(f"set {name}: {len(rows)} frames, {cans} cans, {episodes} episodes, {days} days")
    fallback = [r for r in records if r["episode"].startswith("day-")]
    lines.append(f"fallback episodes: {len(fallback)} frames, {sum(_cans(r['units']) for r in fallback)} cans")
    return lines


def _labels_problem(labels: dict) -> str | None:
    """What is wrong with a labels file ({source, records}); None when it is one."""
    if not isinstance(labels, dict) or not isinstance(labels.get("source"), str) or not labels["source"]:
        return "the labels file has no source"
    if not isinstance(labels.get("records"), list):
        return "the labels file has no records"
    checks = (
        ("capture_id", lambda v: isinstance(v, str)),
        ("complete", lambda v: isinstance(v, bool)),
        ("units", lambda v: isinstance(v, list)),
    )
    for index, rec in enumerate(labels["records"]):
        for key, ok in checks:
            if not isinstance(rec, dict) or not ok(rec.get(key)):
                return f"labels record {index}: missing or wrong {key}"
        if "tags" in rec and not _texts(rec["tags"]):
            return f"labels record {index}: missing or wrong tags"
        for i, unit in enumerate(rec["units"]):
            if not isinstance(unit, dict):
                return f"labels record {index}: unit {i} is not an object"
            if "tags" in unit and not _texts(unit["tags"]):
                return f"labels record {index}: unit {i}: wrong tags"
    return None


def add_labels(manifest: dict, labels: dict, segments: list[dict], replace: bool = False) -> dict:
    """A new benchmark file: the old records, then the labels file's records (a frame already in the file is an error;
    with `replace` it is replaced in place when it came from the same source)."""
    problem = _labels_problem(labels)
    if problem:
        raise ValueError(problem)
    source, train, sealed = labels["source"], set(manifest["train_days"]), set(manifest["sealed_days"])
    records = list(manifest["records"])
    position = {rec["capture_id"]: i for i, rec in enumerate(records)}
    listed: set[str] = set()
    appended = []
    for row in labels["records"]:
        capture_id = row["capture_id"]
        if capture_id in listed:
            raise ValueError(f"{capture_id} is listed twice in the labels file")
        listed.add(capture_id)
        if capture_id in position:
            old = records[position[capture_id]]["source"]
            if not replace:
                raise ValueError(f"{capture_id} is already in the benchmark (source {old})")
            if old != source:
                raise ValueError(f"{capture_id} belongs to source {old}, not {source}")
        day, _ = day_hour(capture_id)
        tags = [t for t in row.get("tags", []) if t not in ("train-day", "not-train-day")]
        units = [
            {
                **{key: unit[key] for key in ("box", "point", "sku", "can", "ignore") if key in unit},
                "tier": unit.get("tier"),
                "visible": unit.get("visible"),
                "tags": list(unit.get("tags", [])),
            }
            for unit in row["units"]
        ]
        new = record(
            capture_id,
            units,
            segments,
            sealed,
            source,
            row["complete"],
            [*tags, _exposure(capture_id, day, train)],
            row.get("file"),
            row.get("sha256"),
        )
        if capture_id in position:
            records[position[capture_id]] = new
        else:
            appended.append(new)
    return {**manifest, "records": records + appended}


def _add_labels(args) -> int:
    try:
        manifest = load(args.bench)
        labels = json.loads(args.labels.read_text(encoding="utf-8"))
        segments = load_all(args.segments, usable_only=False)
        merged = add_labels(manifest, labels, segments, args.replace)
    except ValueError as err:
        print(err)
        return 1
    problems = validate(merged)
    for problem in problems:
        print(problem)
    if problems:
        return 1
    old = {rec["capture_id"] for rec in manifest["records"]}
    ids = {row["capture_id"] for row in labels["records"]}
    rows = [rec for rec in merged["records"] if rec["capture_id"] in ids]
    replaced = sum(1 for rec in rows if rec["capture_id"] in old)
    temporary = args.out.with_name(args.out.name + ".tmp")
    temporary.write_text(json.dumps(merged, indent=1, ensure_ascii=False), encoding="utf-8")
    os.replace(temporary, args.out)
    print(f"added {len(rows)} frames, {sum(_cans(r['units']) for r in rows)} cans (replaced {replaced})")
    for line in _summary(merged["records"]):
        print(line)
    return 0


def _import_team(args) -> int:
    try:
        train = parse_days(args.train_days)
    except ValueError as err:
        print(err)
        return 1
    if args.holdout_days and not args.holdout_days.is_file():
        print(f"holdout days file not found: {args.holdout_days}")
        return 1
    frames = json.loads(args.team.read_text(encoding="utf-8"))
    segments = load_all(args.segments, usable_only=False)
    sealed = set(read_days(args.holdout_days)) if args.holdout_days else set()
    audit_rows = [r for r in frames["records"] if _audit(r["capture_id"])]
    archived = None
    if args.frames:
        archived = archive_hashes(args.frames, {day_hour(r["capture_id"])[0] for r in audit_rows})
    roi = frames.get("roi")
    manifest = {
        "version": VERSION,
        "camera": CAMERA,
        "region": None if roi is None else [int(v) for v in roi],
        "sealed_days": sorted(sealed),
        "train_days": train,
        "records": import_team(frames, segments, sealed, set(train), archived),
    }
    left_out = [r for r in frames["records"] if _of_sealed_day(r, sealed, archived)]
    kept = [r for r in frames["records"] if not _of_sealed_day(r, sealed, archived)]
    groups: dict[str, list[int]] = {}
    for src, rec in zip(kept, manifest["records"], strict=True):
        counts = groups.setdefault(src["group"], [0, 0])
        counts[0] += 1
        counts[1] += _cans(rec["units"])
    for name, (n_frames, n_cans) in groups.items():
        print(f"{name}: {n_frames} frames, {n_cans} cans")
    if args.frames:
        matched = sum(1 for r in audit_rows if r.get("sha256") in archived)
        print(f"audit ids: {matched} of {len(audit_rows)} matched to an archived capture")
    left_cans = sum(_cans(_team_units(r["units"])) for r in left_out)
    print(f"left out (sealed day, already used for selection): {len(left_out)} frames, {left_cans} cans")
    for line in _summary(manifest["records"]):
        print(line)
    if not segments:
        print(f"no segments in {args.segments}: every frame falls to its day")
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
    p = sub.add_parser("add-labels", help="a file of freshly made labels -> more records in the benchmark file")
    p.add_argument("--bench", type=Path, required=True, help="the benchmark file to extend")
    p.add_argument("--labels", type=Path, required=True, help="the labels JSON ({source, records})")
    p.add_argument("--segments", type=Path, required=True, help="the folder of per-day segment files")
    p.add_argument("--out", type=Path, required=True, help="may be the same path as --bench")
    p.add_argument("--replace", action="store_true", help="replace frames of the same source already in the file")
    p.set_defaults(run=_add_labels)
    args = ap.parse_args(argv)
    return args.run(args)


if __name__ == "__main__":
    sys.exit(main())
