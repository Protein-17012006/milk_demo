"""Split each finished store day once, so segment ids never change between runs.

`segments.py` numbers segments by position over the whole manifest, so ids shift whenever frames are added. Review
frames are named after the segment id and an existing review audit is never overwritten, hence a day is split once,
its segments are named `seg-YYYYMMDD-nnn`, and the file `<YYYYMMDD>.json` is never written again.

    python -m training.store_view.day_segments --frames C:\\Users\\huyho\\Datagent\\store_frames\\CAM-S01-A ^
        --region 760,0,1200,320 --truth truth.json --out C:\\Users\\huyho\\Datagent\\store_labels\\days

`days.json` holds, per day, the share of sure Slide boxes whose centre is inside the region and whether the day is
usable (the display did not move). `all.json` joins the usable days in time order. Exit 5 when no usable day with a
train-side daytime segment remains.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from collections import defaultdict
from datetime import datetime
from pathlib import Path

import numpy as np

from training.store_view.holdout_days import ICT
from training.store_view.segments import signature, split

HUB_BUCKET = "milk-demo-base-databucket-xh85udq9bhrr"
USABLE_SHARE = 0.9
READABLE_SHARE = 0.95  # a day is written only when at least this share of its frames can be read
EXIT_NO_USABLE_DAY = 5


def segment_day(rows: list[dict], sigs: list[np.ndarray], day: str, truth_keys: set[str]) -> list[dict]:
    """The segments of one store day (`day` = YYYYMMDD), ids `seg-<day>-nnn`; a segment holding a truth key takes the
    earliest such key as its keyframe, its members stay as `split` made them."""
    segments = split(rows, sigs)
    for n, seg in enumerate(segments, start=1):
        seg["id"] = f"seg-{day}-{n:03d}"
        keys = sorted(truth_keys.intersection(seg["members"]))
        if keys:
            seg["keyframe"] = keys[0]
    return segments


def inside_share(
    rows: list[dict],
    region: tuple[int, int, int, int],
    conf: float = 0.8,
    hub_bucket: str = HUB_BUCKET,
) -> float | None:
    """Share of the sure Slide boxes (sku set, not TMP-MLK, conf >= `conf`) of the live release's rows (`bucket` is
    the hub's) whose centre lies in `region`; None when there is no such box."""
    x0, y0, x1, y1 = region
    total = inside = 0
    for row in rows:
        if row.get("bucket") != hub_bucket:
            continue
        for b in row.get("boxes") or []:
            sku = b.get("sku_id")
            if not sku or sku.startswith("TMP-MLK") or b.get("conf", 0) < conf:
                continue
            x, y, w, h = b["box"]
            total += 1
            inside += x0 <= x + w / 2 <= x1 and y0 <= y + h / 2 <= y1
    return inside / total if total else None


def _write_json(path: Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(data, indent=1), encoding="utf-8")
    os.replace(tmp, path)


def _read_days(folder: Path) -> dict:
    path = Path(folder) / "days.json"
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}


def load_all(folder: Path, usable_only: bool = True) -> list[dict]:
    """Segments of the per-day files `<YYYYMMDD>.json` in time order, leaving out days `days.json` marks unusable."""
    folder = Path(folder)
    days = _read_days(folder) if usable_only else {}
    out: list[dict] = []
    for path in sorted(folder.glob("[0-9]" * 8 + ".json")):
        if usable_only and not days.get(path.stem, {}).get("usable", True):
            continue
        out.extend(json.loads(path.read_text(encoding="utf-8")))
    return out


def main(argv: list[str] | None = None) -> None:
    import cv2

    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--frames", type=Path, required=True, help="a camera folder with manifest.jsonl (harvest.py)")
    ap.add_argument("--region", required=True, help="x0,y0,x1,y1 in full-frame pixels")
    ap.add_argument("--truth", type=Path, required=True, help="truth.json, an object keyed by keyframe capture id")
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--today", help="YYYY-MM-DD in ICT; days before it are finished (default: today)")
    args = ap.parse_args(argv)
    region = tuple(int(v) for v in args.region.split(","))
    half = tuple(v // 2 for v in region)  # frames are read at half size: faster, the same look
    today = args.today or datetime.now(ICT).date().isoformat()
    truth_keys = set(json.loads(args.truth.read_text(encoding="utf-8")))

    by_day: dict[str, list[dict]] = defaultdict(list)
    with open(args.frames / "manifest.jsonl", encoding="utf-8") as handle:
        for line in handle:
            row = json.loads(line)
            by_day[row["path"].split("/")[0]].append(row)

    days = _read_days(args.out)
    for day in sorted(by_day):
        key = day.replace("-", "")
        if day >= today or (args.out / f"{key}.json").exists():
            continue
        rows, sigs = [], []
        for row in by_day[day]:
            image = cv2.imread(str(args.frames / row["path"]), cv2.IMREAD_REDUCED_GRAYSCALE_2)
            if image is None:
                continue
            rows.append(row)
            sigs.append(signature(image, half))
        unreadable = len(by_day[day]) - len(rows)
        if unreadable:
            print(f"{key}: {unreadable} of {len(by_day[day])} frames unreadable")
        if not rows or len(rows) < READABLE_SHARE * len(by_day[day]):
            continue  # frames not synced yet: write nothing, try again on the next run
        share = inside_share(rows, region)
        days[key] = {"inside_share": share, "usable": share is None or share >= USABLE_SHARE}
        _write_json(args.out / "days.json", days)  # before the day file: the day file marks the day as done
        _write_json(args.out / f"{key}.json", segment_day(rows, sigs, key, truth_keys))

    _write_json(args.out / "days.json", days)
    everything = load_all(args.out)
    _write_json(args.out / "all.json", everything)
    print(f"{len(days)} days known, {len(everything)} segments of usable days")
    if not any(s["kind"] == "day" and s["split"] == "train" for s in everything):
        print("no usable day")
        sys.exit(EXIT_NO_USABLE_DAY)


if __name__ == "__main__":
    main()
