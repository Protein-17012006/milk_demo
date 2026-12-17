"""The training set of the Slide can detector, and the night frames that stand for "nothing on the shelf".

build        one 1280 window per labelled frame (window_around the region), the outside of the region grey but for the
             boxes labelled there (a can taught is never grey), plus verified-empty night frames as negatives and a
             capped sample of the synthetic sets. Class numbers follow
             --names (the model.names of the weights trained on); a synthetic set whose data.yaml names are not the first ones of
             --names is not used. synth-mix writes a data.yaml of synthetic sets only (--train A,B --val B --names ... --out DIR). Scoring frames (AUD-) and held-out time never enter; `check` fails when one is there anyway (exit 5,
             check.json). Writes data.yaml and README.json (counts, boxes_per_class = real boxes only,
             synthetic_boxes_per_class, frames = every real frame used, warnings: each class with 0 real boxes,
             printed too). A class of --need-real (a new flavour) with 0 real boxes fails the check even when
             synthetic boxes are there (spec 5.6.6); the other classes pass on synthetic boxes, with the warning.
             A --synthetic set missing on disk or with unusable names is skipped and printed; README.json lists
             synthetic_used and synthetic_skipped (with the reason); with --strict-synthetic each skip fails the check.
             --bench FILE (a benchmark file, a list of ids or a dataset README.json) leaves those frames out, labelled
             or negative (counts.skipped_bench, only when one was skipped); `check` fails when one is in the set.
             --negative-windows whole (default region = as above) writes a closed-stall night frame as three whole
             1280 windows of the frame (its top-left and top-right, and one bottom corner, left or right in turn),
             nothing painted grey, with empty labels: the detector sees the rest of the scene (cooler, jar, floor)
             as background. A closed-stall frame is one inside --night (HH:MM,HH:MM, ICT,
             may wrap midnight; needed with whole), called "display not visible" by the worker, with no can-shaped
             Slide box (height >= half the width) in the live reading; every other frame is cut as before.
             README.json then also holds negative_windows, night and closed_stall_frames.
             --light SHARE (0..1, default 0) writes, for about that share of the labelled train windows, one extra
             copy with the same labels (name~dark or name~flat), darker with noise or flatter, hue and saturation
             untouched; the choice depends on the capture id alone. README.json then holds light and real_train_light.
negatives    per finished store day without <out-dir>/<YYYYMMDD>.json: frames with the display out of view, rows of the
             hub, fewer than 3 sure Slide boxes in the live release's reading, spread to --per-night, kept when YOLOE
             proposes nothing in the region. Held-out days are written too (the gate uses them). --until HH:MM: no
             night is started from then on (exit 3).

python -m training.store_view.slide_dataset negatives --frames F --config cameras\\CAM-S01-A.json --group slide ^
    --prompts-from truth.json --yoloe Y --out-dir D [--per-night 20] [--until 05:30]
python -m training.store_view.slide_dataset build --labels L --segments-dir S --frames F --region 818,113,1520,720 ^
    --negatives-dir D --synthetic dataset_v2,dataset_v3 --names original145,sourcream150,cheese145,hot160 ^
    [--previous PREV\\README.json] [--need-real bbq150] [--strict-synthetic] [--bench BENCH.json] ^
    [--negative-windows whole --night 22:00,06:00] [--light 0.3] --out OUT
"""

from __future__ import annotations

import argparse
import json
import math
import random
import re
import shutil
import zlib
from collections import Counter
from collections.abc import Callable
from datetime import datetime, time, timedelta
from pathlib import Path

import numpy as np

from training.files import region_arg, write_whole
from training.store_view import train_light
from training.store_view.auto_label_files import window_around
from training.store_view.bench_manifest import capture_ids
from training.store_view.dataset import (
    _link_or_copy,
    assign,
    clip_to_window,
    read_scoring_frames,
    spread,
)
from training.store_view.day_segments import HUB_BUCKET, load_all
from training.store_view.holdout_days import ICT, holdout
from training.store_view.labels import from_yolo, to_yolo

DATA_CHECK_FAILED_EXIT = 5
PAUSE_EXIT = 3
GREY = 127
WINDOW = 1280
SURE_CONF = 0.8
SURE_LIMIT = 3  # a frame with this many sure Slide boxes in the live reading is not empty


def mask_outside(image: np.ndarray, keep: tuple[int, int, int, int], margin: int, boxes=()) -> np.ndarray:
    """A copy of the image with everything outside `keep` widened by `margin` painted grey (127), except the labelled
    boxes (x, y, w, h), which keep their pixels: a can taught must never be grey."""
    h, w = image.shape[:2]
    x0, y0, x1, y1 = keep
    x0, y0, x1, y1 = max(x0 - margin, 0), max(y0 - margin, 0), min(x1 + margin, w), min(y1 + margin, h)
    out = np.full_like(image, GREY)
    out[y0:y1, x0:x1] = image[y0:y1, x0:x1]
    for bx, by, bw, bh in boxes:
        part = slice(max(by, 0), max(by + bh, 0)), slice(max(bx, 0), max(bx + bw, 0))
        out[part] = image[part]
    return out


def read_frame_times(frames_dir: Path) -> dict[str, str]:
    """capture_id -> capture_timestamp from the camera folder's manifest."""
    manifest = Path(frames_dir) / "manifest.jsonl"
    rows = [json.loads(line) for line in manifest.read_text(encoding="utf-8").splitlines() if line.strip()]
    return {r["capture_id"]: r["capture_timestamp"] for r in rows}


def _read_rows(frames_dir: Path) -> dict[str, dict]:
    """capture_id -> the whole manifest row."""
    manifest = Path(frames_dir) / "manifest.jsonl"
    rows = [json.loads(line) for line in manifest.read_text(encoding="utf-8").splitlines() if line.strip()]
    return {r["capture_id"]: r for r in rows}


def parse_night(text: str) -> tuple[time, time]:
    """'22:00,06:00' -> (22:00, 06:00); ValueError on anything but two different HH:MM clocks."""
    parts = text.split(",")
    if len(parts) != 2 or not all(re.fullmatch(r"\d{2}:\d{2}", p.strip()) for p in parts):
        raise ValueError(f"night must be two HH:MM clocks, 'HH:MM,HH:MM' (got {text!r})")
    start, end = (time.fromisoformat(p.strip()) for p in parts)
    if start == end:
        raise ValueError(f"night must start and end at different clocks (got {text!r})")
    return start, end


def _night_arg(text: str) -> tuple[time, time]:
    """parse_night for argparse: its own message is the reason shown."""
    try:
        return parse_night(text)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(str(exc)) from exc


def in_night(timestamp: str | None, night: tuple[time, time]) -> bool:
    """The capture time, in ICT, lies in [night[0], night[1]) (a start after the end wraps midnight)."""
    try:
        moment = datetime.fromisoformat(timestamp)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return False
    if moment.tzinfo is None:
        return False
    clock = moment.astimezone(ICT).time()
    start, end = night
    return start <= clock < end if start <= end else clock >= start or clock < end


def has_can_shaped_box(row: dict) -> bool:
    """A Slide box (any confidence) at least half as high as wide; what cannot be read counts as one."""
    boxes = row.get("boxes")
    if boxes is None:
        return False
    if not isinstance(boxes, list):
        return True
    for b in boxes:
        if not isinstance(b, dict):
            return True
        sku = b.get("sku_id")
        if not sku or (isinstance(sku, str) and sku.startswith("TMP-MLK")):
            continue
        if not isinstance(sku, str):
            return True
        try:
            values = list(b["box"])
            _, _, w, h = values
        except (KeyError, TypeError, ValueError):
            return True
        if not all(isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v) for v in values):
            return True
        if w <= 0 or h < 0 or h >= 0.5 * w:
            return True
    return False


def closed_stall(row: dict | None, night: tuple[time, time]) -> bool:
    """The stall is provably closed: at night, the worker called the display not visible, no can-shaped box."""
    return (
        row is not None
        and row.get("display_visible") is False
        and in_night(row.get("capture_timestamp"), night)
        and not has_can_shaped_box(row)
    )


def closed_windows(capture_id: str, size: tuple[int, int], side: int = WINDOW) -> list[tuple[int, int, int, int]]:
    """The two top windows and one bottom corner (left if the capture id's crc32 is even, else right).

    Windows that coincide are listed once."""
    w, h = size
    x1, y1 = max(w - side, 0), max(h - side, 0)
    starts = [(0, 0), (x1, 0), (0, y1) if zlib.crc32(capture_id.encode()) % 2 == 0 else (x1, y1)]
    return list(dict.fromkeys((x, y, min(x + side, w), min(y + side, h)) for x, y in starts))


def read_names(data_yaml: Path) -> list[str] | None:
    """The `names` of a data.yaml (list, inline list or `i: name` lines), in class order; None when there are none."""
    text = data_yaml.read_text(encoding="utf-8")
    m = re.search(r"^names:[ 	]*(.*)$", text, re.M)
    if not m:
        return None
    rest = m.group(1).strip()
    if rest.startswith("["):
        return [v.strip().strip("'\"") for v in rest.strip("[]").split(",") if v.strip()]
    if rest.startswith("{"):
        pairs = [p.split(":", 1) for p in rest.strip("{}").split(",") if ":" in p]
        return [v.strip().strip("'\"") for _, v in sorted(pairs, key=lambda p: int(p[0]))]
    pairs = []
    for line in text[m.end() :].splitlines():
        item = re.match(r"^\s+(?:(\d+):\s*|-\s+)(.+?)\s*$", line)
        if not item:
            if line.strip():
                break
            continue
        pairs.append((int(item.group(1)) if item.group(1) else len(pairs), item.group(2).strip("'\"")))
    return [v for _, v in sorted(pairs)]


def names_prefix_ok(set_names: list[str] | None, names: list[str]) -> bool:
    """Whether a set's class names are non-empty and the first ones of `names` (equal also passes): its class ids
    mean the same in the longer order."""
    return bool(set_names) and list(names[: len(set_names)]) == list(set_names)


def _usable_synthetic(synthetic: list[Path], names: list[str]) -> tuple[list[Path], list[dict]]:
    """The synthetic sets to use, and the ones skipped as {"path", "reason"}: missing on disk, or with data.yaml names
    that are not the first ones of `names` (their class ids would mean other classes). Each skip is printed. A set
    without a data.yaml is used, as before."""
    usable: list[Path] = []
    skipped: list[dict] = []
    for d in map(Path, synthetic):
        yaml = d / "data.yaml"
        if not d.is_dir():
            reason = "is missing"
        elif yaml.is_file() and not names_prefix_ok(read_names(yaml), names):
            reason = f"names {read_names(yaml)} are unusable: not the first ones of {names}"
        else:
            usable.append(d)
            continue
        print(f"synthetic set {d} {reason}; not used")
        skipped.append({"path": str(d), "reason": reason})
    return usable, skipped


def _class_ok(line: str, n_classes: int) -> bool:
    """Whether a label line starts with an integer class id in 0..n_classes-1."""
    try:
        return 0 <= int(line.split()[0]) < n_classes
    except (ValueError, IndexError):
        return False


def _synthetic_pool(dirs: list[Path], n_classes: int) -> tuple[list[tuple[Path, Path | None]], int]:
    """(image, label) of every train image of the synthetic sets; images with a class id out of range are left out."""
    pool, bad = [], 0
    for d in dirs:
        for image in sorted((d / "images" / "train").glob("*.jpg")):
            label = d / "labels" / "train" / f"{image.stem}.txt"
            if label.is_file() and any(
                not _class_ok(line, n_classes) for line in label.read_text().splitlines() if line.strip()
            ):
                bad += 1
                continue
            pool.append((image, label if label.is_file() else None))
    return pool, bad


OUTPUTS = ("images", "labels", "data.yaml", "README.json", "check.json")


def _clear_outputs(out: Path) -> None:
    """Start from an empty --out: refuse a directory holding anything but a set's own outputs, else remove those."""
    if not out.exists():
        return
    for entry in sorted(out.iterdir()):
        if entry.name not in OUTPUTS:
            raise SystemExit(f"build: {entry} is not an output of this command; use an empty or earlier --out")
    for name in OUTPUTS:
        target = out / name
        if target.is_dir():
            shutil.rmtree(target)
        elif target.exists():
            target.unlink()


def build(
    labels_dir: Path,
    segments: list[dict],
    frames_dir: Path,
    region: tuple[int, int, int, int],
    negatives: list[str],
    synthetic: list[Path],
    names: list[str],
    out: Path,
    share: float = 0.1,
    seed: int = 0,
    synthetic_ratio: float = 1.0,
    margin: int = 40,
    bench: frozenset[str] = frozenset(),
    negative_windows: str = "region",
    night: tuple[time, time] | None = None,
    light: float = 0.0,
) -> dict:
    import cv2

    if negative_windows not in ("region", "whole"):
        raise ValueError(f"negative_windows must be 'region' or 'whole', not {negative_windows!r}")
    whole = negative_windows == "whole"
    if whole and night is None:
        raise ValueError("negative_windows 'whole' needs a night window")
    if not 0 <= light <= 1:
        raise ValueError(f"light must be a share from 0 to 1 (got {light!r})")

    rng = random.Random(seed)
    labels_dir, frames_dir, out = Path(labels_dir), Path(frames_dir), Path(out)
    _clear_outputs(out)
    scoring = read_scoring_frames(frames_dir)
    times = read_frame_times(frames_dir)
    manifest_rows = _read_rows(frames_dir) if whole else {}
    counts: Counter = Counter()
    closed: list[str] = []
    if light > 0:
        counts["real_train_light"] += 0
    if whole:
        counts["negative_whole_frames"] += 0
        counts["negative_whole_windows"] += 0

    def allowed(cid: str) -> bool:
        if cid in scoring:
            return False
        if cid in bench:
            counts["skipped_bench"] += 1
            return False
        if cid not in times or holdout(times[cid]):
            counts["skipped_holdout"] += 1
            return False
        return True

    parts = assign(segments, share, never=scoring)
    counts["skipped_scoring"] = sum(  # assign leaves them out already; counted here
        cid in scoring
        for s in segments
        if s["split"] == "train" and s["kind"] in ("day", "negative")
        for cid in s["members"]
    )
    jobs: list[tuple[str, str, Path, bool]] = []  # capture id, part, image path, has labels
    raw = {p.stem: p for p in frames_dir.glob("*/*.jpg")}
    seen: set[str] = set()
    for seg in segments:
        for cid in seg["members"]:
            if cid not in parts or cid in seen:
                continue
            label_file, image_file = labels_dir / "labels" / f"{cid}.txt", labels_dir / "images" / f"{cid}.jpg"
            if not label_file.is_file() or not image_file.is_file():
                counts["skipped_no_file"] += 1
                continue
            if allowed(cid):
                seen.add(cid)
                jobs.append((cid, parts[cid], image_file, True))
    for cid in dict.fromkeys(negatives):
        if cid in seen:
            continue
        if cid not in raw:
            counts["skipped_no_file"] += 1
            continue
        if allowed(cid):
            seen.add(cid)
            jobs.append((cid, "train", raw[cid], False))

    for part in ("train", "val"):
        (out / "images" / part).mkdir(parents=True, exist_ok=True)
        (out / "labels" / part).mkdir(parents=True, exist_ok=True)
    real_boxes: Counter = Counter()
    frames: list[str] = []
    bad_classes: list[str] = []
    keep_x0, keep_y0, keep_x1, keep_y1 = region
    for cid, part, image_path, labelled in jobs:
        image = cv2.imread(str(image_path))
        if image is None:
            counts["skipped_unreadable"] += 1
            continue
        h, w = image.shape[:2]
        win = window_around(region, (w, h), WINDOW)
        lines: list[str] = []
        taught: list[list[int]] = []
        if labelled:
            raw_lines = (labels_dir / "labels" / f"{cid}.txt").read_text().splitlines()
            good = []
            for line in raw_lines:
                if line.strip() and not _class_ok(line, len(names)):
                    bad_classes.append(f"{cid}: label class {line.split()[0]} not in names")
                elif line.strip():
                    good.append(line)
            boxes = from_yolo(good, w, h)
            inside = [
                (cls, b)
                for cls, b in boxes
                if keep_x0 - margin <= b[0] + b[2] / 2 <= keep_x1 + margin
                and keep_y0 - margin <= b[1] + b[3] / 2 <= keep_y1 + margin
            ]
            for cls, b in inside:
                for clipped in clip_to_window([b], win, 0.6):
                    lines += to_yolo([clipped], win[2] - win[0], win[3] - win[1], cls)
                    real_boxes[names[cls]] += 1
                    taught.append(b)
        if not labelled and whole and closed_stall(manifest_rows.get(cid), night):  # type: ignore[arg-type]
            windows = closed_windows(cid, (w, h))
            crops = [(f"real_{cid}_{x0}_{y0}", image[y0:y1, x0:x1]) for x0, y0, x1, y1 in windows]
            closed.append(cid)
            counts["negative_whole_frames"] += 1
            counts["negative_whole_windows"] += len(windows)
        else:
            crops = [
                (
                    f"real_{cid}_{win[0]}_{win[1]}",
                    mask_outside(image, region, margin, taught)[win[1] : win[3], win[0] : win[2]],
                )
            ]
        for name, crop in crops:
            cv2.imwrite(str(out / "images" / part / f"{name}.jpg"), crop, [cv2.IMWRITE_JPEG_QUALITY, 95])
            (out / "labels" / part / f"{name}.txt").write_text("".join(f"{line}\n" for line in lines))
            if labelled and part == "train" and light > 0 and (spec := train_light.choose(cid, light)):
                copy_name = f"{name}~{spec['kind']}"
                changed = train_light.apply(crop, spec)
                cv2.imwrite(str(out / "images" / part / f"{copy_name}.jpg"), changed, [cv2.IMWRITE_JPEG_QUALITY, 95])
                (out / "labels" / part / f"{copy_name}.txt").write_text("".join(f"{line}\n" for line in lines))
                counts["real_train_light"] += 1
                counts[f"light_{spec['kind']}"] += 1
        counts[f"real_{part}_{'labelled' if labelled else 'negative'}"] += 1
        frames.append(cid)

    synth_boxes: Counter = Counter()
    synthetic_used, synthetic_skipped = _usable_synthetic(synthetic, names)
    pool, bad = _synthetic_pool(synthetic_used, len(names))
    counts["synthetic_skipped_class"] = bad
    take = min(len(pool), round(synthetic_ratio * (counts["real_train_labelled"] + counts["real_train_negative"])))
    for image, label in (pool[i] for i in sorted(rng.sample(range(len(pool)), take))):
        stem = f"synth_{image.parent.parent.parent.name}_{image.stem}"
        _link_or_copy(image.resolve(), out / "images" / "train" / f"{stem}.jpg")
        text = label.read_text() if label else ""
        (out / "labels" / "train" / f"{stem}.txt").write_text(text if not text or text.endswith("\n") else text + "\n")
        for line in text.splitlines():
            if line.strip():
                synth_boxes[names[int(line.split()[0])]] += 1
        counts["synthetic_train"] += 1

    rows = "".join(f"  {i}: {n}\n" for i, n in enumerate(names))
    (out / "data.yaml").write_text(f"path: {out.resolve()}\ntrain: images/train\nval: images/val\nnames:\n{rows}")
    summary = {
        "counts": dict(sorted(counts.items())),
        "boxes_per_class": {n: real_boxes[n] for n in names},
        "synthetic_boxes_per_class": {n: synth_boxes[n] for n in names},
        "synthetic_used": [str(d) for d in synthetic_used],
        "synthetic_skipped": synthetic_skipped,
        "frames": frames,
        "bad_classes": bad_classes,
        # the check passes on synthetic boxes alone, but such a class learns nothing of the store (R65)
        "warnings": [f"class {n} has 0 real boxes" for n in names if not real_boxes[n]],
    }
    if whole:
        summary |= {
            "negative_windows": negative_windows,
            "night": [t.strftime("%H:%M") for t in night],  # type: ignore[union-attr]
            "closed_stall_frames": closed,
        }
    if light > 0:
        summary["light"] = {"share": light, "weights": train_light.WEIGHTS, "ranges": train_light.RANGES}
    (out / "README.json").write_text(json.dumps(summary, indent=1), encoding="utf-8")
    return summary


def check(
    summary: dict,
    previous: dict | None,
    scoring: set[str],
    is_holdout: Callable[[str], bool],
    frame_ts: dict[str, str],
    names: list[str],
    need_real: frozenset[str] = frozenset(),
    strict_synthetic: bool = False,
    bench: frozenset[str] = frozenset(),
) -> list[str]:
    """What is wrong with a built set: a scoring or held-out frame in it, a class without a box (real and synthetic
    boxes count, except for a class of `need_real`, a new flavour, which needs a real one: spec 5.6.6), a class with
    under half the real boxes of the previous set; with `strict_synthetic` (the camera config names the sets), a
    synthetic set the build skipped as missing or unusable."""
    errors = list(summary.get("bad_classes", []))
    for cid in summary.get("frames", []):
        if cid in bench:
            errors.append(f"{cid} is a benchmark frame")
        elif cid in scoring:
            errors.append(f"{cid} is a scoring frame")
        elif cid not in frame_ts:
            errors.append(f"{cid} has no capture time, so it cannot be told from held-out time")
        elif is_holdout(frame_ts[cid]):
            errors.append(f"{cid} ({frame_ts[cid]}) is held-out time")
    real, synth = summary.get("boxes_per_class", {}), summary.get("synthetic_boxes_per_class", {})
    before = (previous or {}).get("boxes_per_class", {})
    for name in names:
        if name in need_real and real.get(name, 0) == 0:
            errors.append(f"class {name} has no real box")
        elif real.get(name, 0) + synth.get(name, 0) == 0:
            errors.append(f"class {name} has no box")
        elif before.get(name, 0) > 0 and real.get(name, 0) < before[name] / 2:
            errors.append(f"class {name} has {real.get(name, 0)} real boxes, under half of {before[name]} before")
    errors += [f"class {name} has no real box" for name in sorted(need_real - set(names))]
    if strict_synthetic:
        errors += [f"synthetic set {s['path']} {s['reason']}" for s in summary.get("synthetic_skipped", [])]
    return errors


def _sure_count(row: dict) -> int:
    n = 0
    for b in row.get("boxes") or []:
        sku = b.get("sku_id")
        n += bool(sku) and not sku.startswith("TMP-MLK") and b.get("conf", 0) >= SURE_CONF
    return n


def resolve_until(text: str, now: datetime) -> datetime:
    """HH:MM today if it is still ahead of `now`, else tomorrow."""
    at = datetime.combine(now.date(), time.fromisoformat(text), tzinfo=now.tzinfo)
    return at if at > now else at + timedelta(days=1)


def night_negatives(
    frames_dir: Path,
    out_dir: Path,
    count: Callable[[np.ndarray], int],
    per_night: int = 20,
    until: datetime | None = None,
    now: Callable[[], datetime] = lambda: datetime.now(ICT),
    hub_bucket: str = HUB_BUCKET,
) -> dict:
    """Write <out_dir>/<YYYYMMDD>.json (capture ids) for each finished day without one; `count` is the number of
    YOLOE proposals in the region of one frame. Stops before a night when `now() >= until`."""
    import cv2

    frames_dir, out_dir = Path(frames_dir), Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    today = now().astimezone(ICT).date().isoformat()
    manifest = [
        json.loads(line)
        for line in (frames_dir / "manifest.jsonl").read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    by_day: dict[str, list[dict]] = {}
    for row in manifest:
        by_day.setdefault(row["path"].split("/")[0], []).append(row)
    done, stopped = {}, False
    for day in sorted(by_day):
        target = out_dir / f"{day.replace('-', '')}.json"
        if day >= today or target.exists():
            continue
        if until is not None and now() >= until:
            stopped = True
            break
        candidates = [
            r
            for r in by_day[day]
            if r.get("display_visible") is False and r.get("bucket") == hub_bucket and _sure_count(r) < SURE_LIMIT
        ]
        kept, unreadable = [], 0
        chosen = spread([r["capture_id"] for r in candidates], per_night)
        for cid in chosen:
            path = next(r["path"] for r in candidates if r["capture_id"] == cid)
            image = cv2.imread(str(frames_dir / path))
            try:
                if image is None:
                    unreadable += 1
                elif count(image) == 0:
                    kept.append(cid)
            except Exception:  # noqa: BLE001  (a failing read of one frame leaves the night for the next run)
                unreadable += 1
        if unreadable:
            print(f"{day.replace('-', '')}: {unreadable} of {len(chosen)} frames unreadable")
            continue
        write_whole(target, json.dumps(kept))
        done[day] = len(kept)
    return {"nights": done, "stopped": stopped}


def synth_mix(train_sets: list[Path], val_sets: list[Path], names: list[str], out: Path) -> Path:
    """Write <out>/data.yaml training on the synthetic sets alone: their train images, their val images, `names`.
    A set whose names are not the first ones of `names` raises ValueError."""
    for d in [*train_sets, *val_sets]:
        yaml = Path(d) / "data.yaml"
        set_names = read_names(yaml) if yaml.is_file() else None
        if not names_prefix_ok(set_names, names):
            raise ValueError(f"synthetic set {d}: names {set_names} are not the first ones of {names}")
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)

    def lines(key: str, sets: list[Path], part: str) -> str:
        return f"{key}:\n" + "".join(f"  - {(Path(d) / 'images' / part).resolve().as_posix()}\n" for d in sets)

    rows = "".join(f"  {i}: {n}\n" for i, n in enumerate(names))
    target = out / "data.yaml"
    target.write_text(f"{lines('train', train_sets, 'train')}{lines('val', val_sets, 'val')}names:\n{rows}")
    return target


def _synth_mix(args) -> None:
    paths = lambda text: [Path(p) for p in text.split(",") if p]  # noqa: E731
    print(synth_mix(paths(args.train), paths(args.val), args.names.split(","), args.out))


def _negatives(args) -> None:
    from training.store_view.auto_label_files import _paths, load_group
    from training.store_view.auto_label_run import _prompts
    from training.store_view.proposers import Sources

    group = load_group(args.config, args.group)
    images, boxes = _prompts(group, args.prompts_from, _paths(args.frames))
    sources = Sources(None, str(args.yoloe), images, boxes, group["region"])
    until = resolve_until(args.until, datetime.now(ICT)) if args.until else None
    result = night_negatives(args.frames, args.out_dir, lambda image: len(sources.frame(image)), args.per_night, until)
    print(json.dumps(result["nights"]), "->", args.out_dir)
    if result["stopped"]:
        print(f"stopped at --until {args.until}: the rest waits for the next run")
        raise SystemExit(PAUSE_EXIT)


def _build(args) -> None:
    names = args.names.split(",")
    try:
        bench = frozenset(capture_ids(args.bench)) if args.bench else frozenset()
    except (ValueError, OSError) as exc:
        raise SystemExit(f"build: {exc}") from exc
    segments = load_all(args.segments_dir)
    negatives = [
        cid
        for path in sorted(args.negatives_dir.glob("[0-9]" * 8 + ".json"))
        for cid in json.loads(path.read_text(encoding="utf-8"))
    ]
    synthetic = [Path(p) for p in args.synthetic.split(",") if p]
    summary = build(
        args.labels,
        segments,
        args.frames,
        args.region,
        negatives,
        synthetic,
        names,
        args.out,
        args.share,
        args.seed,
        args.synthetic_ratio,
        args.margin,
        bench,
        args.negative_windows,
        args.night,
        args.light,
    )
    previous = json.loads(args.previous.read_text(encoding="utf-8")) if args.previous else None
    need_real = frozenset(s for s in args.need_real.split(",") if s)
    scoring, frame_ts = read_scoring_frames(args.frames), read_frame_times(args.frames)
    errors = check(summary, previous, scoring, holdout, frame_ts, names, need_real, args.strict_synthetic, bench)
    print(json.dumps({k: summary[k] for k in ("counts", "boxes_per_class", "synthetic_boxes_per_class")}, indent=1))
    for warning in summary["warnings"]:
        print(f"warning: {warning}")
    if errors:
        (args.out / "check.json").write_text(json.dumps(errors, indent=1), encoding="utf-8")
        print("data check FAILED: " + "; ".join(errors))
        raise SystemExit(DATA_CHECK_FAILED_EXIT)


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="command", required=True)
    b = sub.add_parser("build")
    for name in ("--labels", "--segments-dir", "--frames", "--negatives-dir", "--out"):
        b.add_argument(name, type=Path, required=True)
    b.add_argument("--region", type=region_arg, required=True)
    b.add_argument("--synthetic", default="", help="DIR[,DIR]")
    b.add_argument("--names", required=True, help="a,b,c,d: the model.names of the weights trained on")
    b.add_argument("--previous", type=Path, help="the README.json of the previous set")
    b.add_argument(
        "--need-real",
        default="",
        help="LABEL[,LABEL]: classes the check fails without a real box (synthetic ones do not count)",
    )
    b.add_argument(
        "--strict-synthetic",
        action="store_true",
        help="a --synthetic set that is missing or whose names are unusable fails the check (else it is only printed)",
    )
    b.add_argument(
        "--bench", type=Path, help="a benchmark file: its frames never enter the set (the check fails if one does)"
    )
    b.add_argument(
        "--negative-windows",
        choices=("region", "whole"),
        default="region",
        help="whole: a closed-stall night frame is written as three whole 1280 windows, nothing grey (needs --night)",
    )
    b.add_argument("--night", type=_night_arg, help="HH:MM,HH:MM (ICT, may wrap midnight): the night of whole")
    b.add_argument("--light", type=float, default=0.0, help="SHARE (0..1): a light-changed copy of that share of train")
    b.add_argument("--share", type=float, default=0.1)
    b.add_argument("--seed", type=int, default=0)
    b.add_argument("--synthetic-ratio", type=float, default=1.0)
    b.add_argument("--margin", type=int, default=40)
    n = sub.add_parser("negatives")
    for name in ("--frames", "--config", "--prompts-from", "--yoloe", "--out-dir"):
        n.add_argument(name, type=Path, required=True)
    n.add_argument("--group", default="slide")
    n.add_argument("--per-night", type=int, default=20)
    n.add_argument("--until", help="HH:MM: no night is started from then on (exit 3)")
    m = sub.add_parser("synth-mix", help="a data.yaml of synthetic sets only")
    m.add_argument("--train", required=True, help="DIR[,DIR]")
    m.add_argument("--val", required=True, help="DIR[,DIR]")
    m.add_argument("--names", required=True, help="a,b,c,d,e")
    m.add_argument("--out", type=Path, required=True)
    args = ap.parse_args(argv)
    if args.command == "build" and args.negative_windows == "whole" and args.night is None:
        ap.error("--negative-windows whole needs --night HH:MM,HH:MM")
    if args.command == "build" and args.night is not None and args.negative_windows != "whole":
        ap.error("--night needs --negative-windows whole")
    if args.command == "build" and not 0 <= args.light <= 1:
        ap.error(f"--light must be a share from 0 to 1 (got {args.light})")
    {"build": _build, "negatives": _negatives, "synth-mix": _synth_mix}[args.command](args)


if __name__ == "__main__":
    main()
