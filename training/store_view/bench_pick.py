"""Pick the archived frames people should label next for the benchmark: per episode (a run of one shelf
arrangement within a day) the frame of median brightness, plus the darkest one when it is far darker than that.

    python -m training.store_view.bench_pick --frames C:\\Users\\huyho\\Datagent\\store_frames\\CAM-S01-A ^
        --segments C:\\Users\\huyho\\_robust_bench\\days --region 860,100,1560,900 ^
        --days 2026-12-04,2026-12-05 --bench bench.json --out picks.json

The segments folder and the region must be the split the benchmark file was imported with (its own days folder).
Brightness is the mean grey level of the region on a half-size read. Frames already in `--bench` are never picked;
episodes of a day `days.json` marks unusable (the display moved) carry the tag `moved`.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from pathlib import Path

import numpy as np

from training.store_view.bench_manifest import day_hour, load, parse_days
from training.store_view.day_segments import load_all

DARK_RATIO = 0.6  # a frame darker than this share of the episode's median frame is picked as well


def luma(grey: np.ndarray, region: tuple[int, int, int, int]) -> float:
    """Mean grey level of the region (x0, y0, x1, y1)."""
    x0, y0, x1, y1 = region
    return float(grey[y0:y1, x0:x1].mean())


def pick(segments: list[dict], lumas: dict[str, float], taken: set[str], moved_days: set[str]) -> list[dict]:
    """Per day segment the median frame, plus the darkest when it is below DARK_RATIO x the median's brightness."""
    rows: list[dict] = []
    for seg in segments:
        if seg["kind"] != "day":
            continue
        ranked = sorted((lumas[c], c) for c in seg["members"] if c in lumas and c not in taken)
        if not ranked:
            continue
        chosen = [(ranked[(len(ranked) - 1) // 2], "median")]
        if ranked[0] != chosen[0][0] and ranked[0][0] < DARK_RATIO * chosen[0][0][0]:
            chosen.append((ranked[0], "dark"))
        for (value, capture_id), why in chosen:
            day, hour = day_hour(capture_id)
            rows.append({
                "capture_id": capture_id,
                "episode": seg["id"],
                "day": day,
                "hour": hour,
                "luma": round(value, 1),
                "why": why,
                "tags": ["moved"] if day in moved_days else [],
            })  # fmt: skip
    return rows


def _read_luma(path: Path, region: tuple[int, int, int, int]) -> float | None:
    import cv2

    image = cv2.imread(str(path), cv2.IMREAD_REDUCED_GRAYSCALE_2)
    if image is None:
        return None
    if image.ndim == 3:  # ultralytics' patched cv2.imread keeps a channel axis on grey images
        image = image[..., 0]
    return luma(image, tuple(v // 2 for v in region))


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--frames", type=Path, required=True, help="a camera folder with manifest.jsonl (harvest.py)")
    ap.add_argument("--segments", type=Path, required=True, help="the folder of per-day segment files")
    ap.add_argument("--region", required=True, help="x0,y0,x1,y1 in full-frame pixels")
    ap.add_argument("--days", required=True, help="comma-separated YYYY-MM-DD days to pick from")
    ap.add_argument("--bench", type=Path, help="the benchmark file: its frames are never picked again")
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args(argv)
    try:
        days = parse_days(args.days)
    except ValueError as err:
        print(err)
        return 1
    region = tuple(int(v) for v in args.region.split(","))
    wanted = {d.replace("-", "") for d in days}

    paths: dict[str, str] = {}
    with open(args.frames / "manifest.jsonl", encoding="utf-8") as handle:
        for line in handle:
            row = json.loads(line)
            if row["path"][:10] in days:
                paths[row["capture_id"]] = row["path"]
    segments = [s for s in load_all(args.segments, usable_only=False) if s["id"].split("-")[1] in wanted]

    lumas: dict[str, float] = {}
    unread: set[str] = set()
    for seg in segments:
        if seg["kind"] != "day":
            continue
        for capture_id in seg["members"]:
            if capture_id in paths and capture_id not in lumas and capture_id not in unread:
                value = _read_luma(args.frames / paths[capture_id], region)
                if value is None:
                    unread.add(capture_id)
                else:
                    lumas[capture_id] = value

    days_file = args.segments / "days.json"
    marks = json.loads(days_file.read_text(encoding="utf-8")) if days_file.exists() else {}
    moved = {f"{k[:4]}-{k[4:6]}-{k[6:]}" for k, v in marks.items() if v.get("usable") is False}
    taken: set[str] = set()
    if args.bench:
        taken = {r["capture_id"] for r in load(args.bench)["records"]}

    picks = pick(segments, lumas, taken, moved)
    args.out.write_text(json.dumps({"region": list(region), "days": days, "picks": picks}, indent=1), encoding="utf-8")
    print("by day:", dict(sorted(Counter(p["day"] for p in picks).items())))
    print("by why:", dict(Counter(p["why"] for p in picks)))
    if unread:
        print(f"unread: {len(unread)} frames")
    return 0


if __name__ == "__main__":
    sys.exit(main())
