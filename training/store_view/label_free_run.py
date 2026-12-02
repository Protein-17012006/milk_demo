"""Read every Slide box with the colour gallery, measure whole days, compare a parallel release (spec 5.6, 5.7).

label_free.py holds the arithmetic and the rules; this module opens the pictures. A box is read by the colour of its
crop against the colour gallery: `read_sku` is the flavour the gallery names (None when it is not sure enough) and `far`
says the crop is near no known flavour.

    python -m training.store_view.label_free_run days --frames F --gallery G --config C [--group slide] ^
        --first 2026-11-24 --last 2026-11-30 [--settings JSON] --out days.json
    python -m training.store_view.label_free_run parallel --captures captures.json --frames F --gallery G --config C ^
        [--group slide] --candidate V --started-at 2026-12-10T22:00:00+07:00 --days 3 [--settings JSON] --out p.json

`days` measures each day with the boxes the live release drew at capture time (the manifest's `boxes`) and with the
gallery without that day's own crops; it prints one line a day. `parallel` reads the captures of a candidate release's
parallel run (their `detections_json` is the live release's, `candidate_detections_json` the candidate's), writes the
result through a temporary file and exits 0 once written; `passed` in the file says whether it held. Daytime frames
are the rows or captures whose `display_visible` is not False.
"""

from __future__ import annotations

import argparse
import json
import os
from collections import defaultdict
from collections.abc import Callable
from datetime import date, datetime, timedelta
from pathlib import Path

import numpy as np

from training.store_view.auto_label_run import load_group
from training.store_view.dataset import spread
from training.store_view.harvest import frame_relpath
from training.store_view.holdout_days import ICT, capture_time
from training.store_view.label_free import BoxRead, LabelFreeSettings, numbers, rules, settings_of
from training.store_view.slide_gallery import Gallery, colour, crop_of, is_far, named, read

Box = tuple[tuple, str | None]


def read_frame(
    image: np.ndarray, boxes: list[Box], gallery: Gallery, classes: frozenset[str], release: str, frame: str
) -> list[BoxRead]:
    """One row per box of the group's classes whose crop can be read; any other box is left out."""
    out = []
    for box, sku in boxes:
        if sku not in classes:
            continue
        crop = crop_of(image, box)
        if crop is None:
            continue
        feature = colour(crop)
        out.append(BoxRead(release, frame, sku, named(read(gallery, feature)), is_far(gallery, feature)))
    return out


def _time_of(row: dict) -> datetime | None:
    return capture_time(row.get("capture_id"), row.get("capture_timestamp"))


def _ict_day(row: dict) -> str | None:
    t = _time_of(row)
    return t.astimezone(ICT).date().isoformat() if t is not None else None


def _in_time_order(rows: list[dict]) -> list[dict]:
    timed = [(t, r) for r in rows if (t := _time_of(r)) is not None]
    return [r for _, r in sorted(timed, key=lambda pair: pair[0])]


def _daytime(row: dict) -> bool:
    return row.get("display_visible") is not False


def day_frames(rows: list[dict], day: str, n: int, on_disk: set[str]) -> list[dict]:
    """The manifest rows of one ICT day that saw the display and are on disk: in time order, at most n, evenly spread."""
    mine = [r for r in rows if _ict_day(r) == day and _daytime(r) and r["capture_id"] in on_disk]
    return spread(_in_time_order(mine), n)


def _boxes_of(value) -> list[Box]:
    items = json.loads(value) if isinstance(value, str) else (value or [])
    return [(tuple(d["box"]), d.get("sku_id")) for d in items]


def measure_days(
    rows: list[dict],
    load: Callable[[str], np.ndarray | None],
    gallery: Gallery,
    classes: frozenset[str],
    days: list[str],
    s: LabelFreeSettings,
) -> dict[str, dict]:
    """Per day: the live release's boxes (the manifest's) read with the gallery that has none of that day's crops.
    A frame that cannot be loaded is left out of the day's frame count."""
    everything = {r["capture_id"] for r in rows}
    out = {}
    for day in days:
        own_day_left_out = gallery.without_day(day)
        reads: list[BoxRead] = []
        frames = 0
        for r in day_frames(rows, day, s.frames, everything):
            image = load(r["capture_id"])
            if image is None:
                continue
            frames += 1
            reads += read_frame(image, _boxes_of(r.get("boxes")), own_day_left_out, classes, "live", r["capture_id"])
        live = numbers(reads, frames)
        out[day] = {"frames": frames, "live": live, "failures": rules(live, None, day, s)}
    return out


def parallel_result(
    captures: list[dict],
    load: Callable[[str], np.ndarray | None],
    gallery: Gallery,
    classes: frozenset[str],
    candidate: str,
    started_at: str,
    days: int,
    s: LabelFreeSettings,
) -> dict:
    """The live release and the candidate read on the same frames of a parallel run's window: s.frames captures a day,
    evenly spread; a frame that cannot be read is left out."""
    start = datetime.fromisoformat(started_at)
    end = start + timedelta(days=days)
    where = f"{start.astimezone(ICT).date().isoformat()} to {end.astimezone(ICT).date().isoformat()}"
    per_day: dict[str, list[dict]] = defaultdict(list)
    for c in captures:
        t = _time_of(c)
        if (
            c.get("candidate_version") == candidate
            and c.get("candidate_detections_json")
            and _daytime(c)
            and t is not None
            and start <= t < end
        ):
            per_day[t.astimezone(ICT).date().isoformat()].append(c)
    live_reads: list[BoxRead] = []
    new_reads: list[BoxRead] = []
    frames = 0
    for day in sorted(per_day):
        for c in spread(_in_time_order(per_day[day]), s.frames):
            image = load(c["capture_id"])
            if image is None:
                continue
            frames += 1
            live_reads += read_frame(
                image, _boxes_of(c.get("detections_json")), gallery, classes, "live", c["capture_id"]
            )
            new_reads += read_frame(
                image, _boxes_of(c["candidate_detections_json"]), gallery, classes, candidate, c["capture_id"]
            )
    live, new = numbers(live_reads, frames), numbers(new_reads, frames)
    failures = rules(live, new, where, s)
    return {
        "version": candidate,
        "where": where,
        "frames": frames,
        "live": live,
        "new": new,
        "failures": failures,
        "passed": not failures,
    }


def _manifest(frames_dir: Path) -> list[dict]:
    path = frames_dir / "manifest.jsonl"
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def _loader(frames_dir: Path, paths: dict[str, str]) -> Callable[[str], np.ndarray | None]:
    import cv2

    def load(capture_id: str) -> np.ndarray | None:
        rel = paths.get(capture_id)
        return cv2.imread(str(frames_dir / rel)) if rel and (frames_dir / rel).is_file() else None

    return load


def _write_atomic(path: Path, text: str) -> None:
    """The result file is whole or absent: written beside, then moved over."""
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(text, encoding="utf-8")
    os.replace(tmp, path)


def _pct(x: float | None) -> str:
    return "-" if x is None else f"{100 * x:.0f}%"


def _table(result: dict[str, dict]) -> str:
    lines = [f"{'day':<12}{'frames':>7}{'boxes':>7}{'read':>7}{'read%':>7}{'agree%':>8}{'far%':>6}  failures"]
    for day, r in result.items():
        n = r["live"]
        lines.append(
            f"{day:<12}{r['frames']:>7}{n['boxes']:>7}{n['read']:>7}{_pct(n['read_share']):>7}"
            f"{_pct(n['agree_share']):>8}{_pct(n['far_share']):>6}  {len(r['failures'])}"
        )
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="command", required=True)
    d = sub.add_parser("days")
    p = sub.add_parser("parallel")
    for sp in (d, p):
        for name in ("--frames", "--gallery", "--config", "--out"):
            sp.add_argument(name, type=Path, required=True)
        sp.add_argument("--group", default="slide")
        sp.add_argument("--settings", help="a JSON object; its label_free block overrides the defaults")
    d.add_argument("--first", type=date.fromisoformat, required=True)
    d.add_argument("--last", type=date.fromisoformat, required=True)
    p.add_argument("--captures", type=Path, required=True)
    p.add_argument("--candidate", required=True)
    p.add_argument("--started-at", required=True)
    p.add_argument("--days", type=int, required=True)
    args = ap.parse_args(argv)

    s = settings_of(json.loads(args.settings) if args.settings else {})
    classes = frozenset(load_group(args.config, args.group)["classes"])
    gallery = Gallery.load(args.gallery)
    rows = _manifest(args.frames)
    paths = {r["capture_id"]: r["path"] for r in rows}
    if args.command == "days":
        on_disk = {cid for cid, rel in paths.items() if (args.frames / rel).is_file()}
        days = [(args.first + timedelta(days=i)).isoformat() for i in range((args.last - args.first).days + 1)]
        usable = [r for r in rows if r["capture_id"] in on_disk]
        result = measure_days(usable, _loader(args.frames, paths), gallery, classes, days, s)
        _write_atomic(args.out, json.dumps(result, indent=2))
        print(_table(result))
        return
    captures = json.loads(args.captures.read_text(encoding="utf-8"))
    for c in captures:
        paths.setdefault(c["capture_id"], frame_relpath(c["capture_id"], c["capture_timestamp"]))
    result = parallel_result(
        captures, _loader(args.frames, paths), gallery, classes, args.candidate, args.started_at, args.days, s
    )
    _write_atomic(args.out, json.dumps(result, indent=2))
    print(f"{result['where']}: {result['frames']} frames, {'passed' if result['passed'] else 'FAILED'}")
    for line in result["failures"]:
        print("  " + line)


if __name__ == "__main__":
    main()
