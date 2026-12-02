"""Measure a newly trained Slide can detector against the live one, and the gate it must pass before it may become a
candidate (operations loop part 4, spec 5.8, gate C). The gate stops a model that is broken or worse; whether it is
better is for the parallel run and the people judging it (part 1).

The live release and the new one (the live release with MILK_SLIDE_WEIGHTS set to the new weights) read the same
held-out frames through the worker's counting path (milk and Slide merged, long+slide), each loaded with its own
settings the way the worker loads a release:

    S1  the keyframes of the hand-drawn truth inside the two fixed held-out windows. Rows face, lid, partial and lower
        are cans; an ignore row is no can, and a box on it is no extra box.
    S2  the done scoring (AUD-) and teaching (TRN-) frames of the drawn held-out days (ICT). A clean flavour answer is
        a can of that flavour, a Right given while the name was shown a can of unknown flavour
        (clean_labels.answer_kind), Not our SKU no can, Out of scope nothing; a missed point is a can, of its flavour
        when it names one. Only the group's own products count: a TH pack is not a Slide can.
    S3  the night frames of the held-out days (slide_dataset negatives): named Slide boxes per 100 frames. Without
        any such frame the night is not judged; both releases' S3 carry a note saying so.
    TH  evaluate's TH scoring and gate on the TH held-out segments that start on --th-day (25/11, ICT).

An S1 or S2 frame that cannot be scored (not in --frames, unreadable, or a keyframe without a capture time in the
manifest) fails the gate ("S2: N of M frames not read"): the numbers would cover less than the held-out set.

A model box takes a free can when its centre lies in the can's box, or when the can's missed point lies in the model
box: the surer box first, one to one, and the can whose centre is nearest when several are free. Found = cans taken /
cans; flavour = cans taken and named right / cans taken whose flavour is known. S1 and S2 are pooled by adding their
counts; extra boxes are counted on S1 only, inside --truth-region (the truth is drawn there).

    python -m training.store_view.slide_gate s2-check --audits A.json --holdout-days F --config C --group slide ^
        --min 100                                                              (exit 5: too few held-out answers)
    python -m training.store_view.slide_gate run --live-release REL.json --new-weights W --env-file worker.env ^
        --truth T --audits A.json --holdout-days F --frames F --negatives-dir D --th-segments S --th-labels L ^
        --config C --group slide --truth-region x0,y0,x1,y1 [--min-free-gb 18] --out gate.json
        (exit 4: the gate failed; exit 3: less than --min-free-gb of GPU memory free, checked before any release is
        loaded, so the stage pauses and the gate runs another night on the same weights; 1: an error)
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from collections import Counter
from collections.abc import Callable, Mapping
from dataclasses import dataclass, replace
from datetime import datetime
from pathlib import Path

import numpy as np

from training.store_view.clean_labels import answer_kind, look_alikes_of
from training.store_view.evaluate import frame_result, summarize
from training.store_view.evaluate import gate as th_gate
from training.store_view.holdout_days import ICT, is_held_out, read_days
from training.store_view.label_free import LabelFreeSettings, numbers, rules, settings_of
from training.store_view.label_free_run import day_frames, read_frame
from training.store_view.slide_gallery import Gallery

GPU_BUSY_EXIT = 3  # the stage pauses until another night (ops.cycle)
GATE_FAILED_EXIT = 4
S2_SHORT_EXIT = 5
PIPELINE = "long+slide"  # the worker's counting path
S2_PREFIXES = ("AUD-", "TRN-")
FIRST_GAIN = 0.10  # while the live Slide model never learnt from real frames (v3): flavour must gain 10 points
LATER_DROP = 0.02  # afterwards found and flavour may each fall 2 points
SKU_DROP = 0.05  # one flavour may fall 5 points
MIN_PER_SKU = 20  # a flavour is judged on its own from this many of its cans in S1 + S2 (S1 has only 5 Hot cans)
MIN_LIVE_MATCHED = 10  # ... and only when the live release matched this many of them (v3 misses lower-tier Hot cans)
MAX_EXTRA_PER_FRAME = 0.3
NIGHT_MARGIN = 1.0  # named Slide boxes per 100 night frames above the live release's
NIGHT_NOT_MEASURED = "night not measured (no held-out night frames)"
MIN_S2_KNOWN = 100
PER_SEGMENT = 30  # TH frames per held-out segment
TH_DAY = "2026-11-25"  # the TH numbers are those of the 25/11 held-out window (spec 5.8)
EPS = 1e-9  # a number on the bar passes, whatever float sums made of the bar


@dataclass(frozen=True)
class Unit:
    """What a person said is at one place: a can (a box, or a missed point; sku None when its flavour is not known),
    no can (background), or something neither counted nor held against the model (ignore)."""

    box: tuple | None
    point: tuple | None
    sku: str | None
    can: bool
    ignore: bool = False


def units_from_truth(rows: list[dict]) -> list[Unit]:
    """One keyframe of the hand-drawn truth: every row is a can but an ignore row; "unknown" is no flavour."""
    out = []
    for r in rows:
        ignore = r.get("kind") == "ignore"
        sku = None if ignore or r.get("sku") in (None, "unknown") else r["sku"]
        out.append(Unit(tuple(r["box"]), None, sku, not ignore, ignore))
    return out


def units_from_audit(audit: dict, look_alikes: frozenset[str]) -> list[Unit]:
    """The group's cans on one labelled frame; `look_alikes` are the group's products (the Slide flavours)."""
    boxes = {b["box_id"]: b for b in json.loads(audit.get("ai_boxes_json") or "[]")}
    out = []
    for v in json.loads(audit.get("verdicts_json") or "[]"):
        b = boxes.get(v.get("box_id"))
        if b is None:
            continue
        box = tuple(b["box"])
        if v.get("verdict") == "out_of_scope":
            out.append(Unit(box, None, None, False, ignore=True))
            continue
        kind, sku = answer_kind(v, b, look_alikes)
        if kind == "background":
            out.append(Unit(box, None, None, False))
        elif kind == "mask":  # a Right given while the name was shown: a can, its flavour not known
            out.append(Unit(box, None, None, True))
        elif kind == "flavour" and sku in look_alikes:  # another product's flavour (a TH pack) is no Slide can
            out.append(Unit(box, None, sku, True))
    for m in json.loads(audit.get("missed_json") or "[]"):
        sku, point = m.get("sku_id"), (float(m["x"]), float(m["y"]))
        if sku in look_alikes:
            out.append(Unit(None, point, sku, True))
        elif sku is None and look_alikes & set(m.get("look_alikes") or ()):  # "flavour not visible" of the group
            out.append(Unit(None, point, None, True))
    return out


def _centre(box) -> tuple[float, float]:
    return box[0] + box[2] / 2, box[1] + box[3] / 2


def _inside(point, box) -> bool:
    x, y, w, h = box
    return x <= point[0] <= x + w and y <= point[1] <= y + h


def _takes(box, unit: Unit) -> bool:
    return _inside(_centre(box), unit.box) if unit.box is not None else _inside(unit.point, box)


def _distance2(a, b) -> float:
    return (a[0] - b[0]) ** 2 + (a[1] - b[1]) ** 2


def match(boxes: list[tuple[tuple, float, str | None]], units: list[Unit]) -> dict:
    """One frame: model boxes (box x, y, w, h; confidence; sku) against the units. per_sku holds [named right, found]
    for each flavour of the cans found, sku_units the cans of each known flavour, found or not, confusion how often each
    known flavour was called each name ("none" for a box with no name). A box that takes no can
    and does not lie on an ignore unit is an extra box."""
    cans = [u for u in units if u.can]
    ignored = [u.box for u in units if u.ignore and u.box is not None]
    taken = [False] * len(cans)
    found = right = known = 0
    per_sku: dict[str, list[int]] = {}
    confusion: dict[str, dict[str, int]] = {}
    extra = []
    for box, _, sku in sorted(boxes, key=lambda b: -b[1]):
        centre = _centre(box)
        free = [k for k, u in enumerate(cans) if not taken[k] and _takes(box, u)]
        if not free:
            if not any(_inside(centre, b) for b in ignored):
                extra.append(tuple(box))
            continue
        k = min(free, key=lambda k: _distance2(cans[k].point or _centre(cans[k].box), centre))
        taken[k] = True
        found += 1
        if cans[k].sku is not None:
            ok = int(sku == cans[k].sku)
            cell = per_sku.setdefault(cans[k].sku, [0, 0])
            cell[0] += ok
            cell[1] += 1
            right += ok
            known += 1
            named = confusion.setdefault(cans[k].sku, {})
            named[sku or "none"] = named.get(sku or "none", 0) + 1
    return {
        "found": found,
        "cans": len(cans),
        "flavour_right": right,
        "flavour_known": known,
        "per_sku": per_sku,
        "sku_units": dict(Counter(u.sku for u in cans if u.sku is not None)),
        "confusion": confusion,
        "extra": extra,
    }


def _ratio(part: int, whole: int) -> float | None:
    return part / whole if whole else None


def metrics(frames: list[dict], extra_region: tuple | None = None) -> dict:
    """The numbers of a set of matched frames, from summed counts. per_sku gives, for each flavour, the cans found and
    named right ("right"), the cans found ("known") and every can of that flavour the answers hold ("units"). Extra
    boxes are counted only with a region (x0, y0, x1, y1), those whose centre lies in it; without one they are not
    measured (None)."""
    cans, found, right, known = (sum(f[k] for f in frames) for k in ("cans", "found", "flavour_right", "flavour_known"))
    per_sku: dict[str, dict[str, int]] = {}
    confusion: dict[str, dict[str, int]] = {}
    for f in frames:
        for sku, named in f["confusion"].items():
            row = confusion.setdefault(sku, {})
            for name, n in named.items():
                row[name] = row.get(name, 0) + n
        for sku, n in f["sku_units"].items():
            per_sku.setdefault(sku, {"right": 0, "known": 0, "units": 0})["units"] += n
        for sku, (r, k) in f["per_sku"].items():
            cell = per_sku.setdefault(sku, {"right": 0, "known": 0, "units": 0})
            cell["right"] += r
            cell["known"] += k
    extras = None
    if extra_region is not None and frames:
        x0, y0, x1, y1 = extra_region
        inside = sum(x0 <= cx <= x1 and y0 <= cy <= y1 for f in frames for cx, cy in map(_centre, f["extra"]))
        extras = inside / len(frames)
    return {
        "found": _ratio(found, cans),
        "flavour": _ratio(right, known),
        "cans": cans,
        "flavour_known": known,
        "per_sku": dict(sorted(per_sku.items())),
        "confusion": {sku: dict(sorted(named.items())) for sku, named in sorted(confusion.items())},
        "extra_per_frame": extras,
        "frames": len(frames),
    }


def _ict_day(capture_timestamp) -> str | None:
    try:
        return datetime.fromisoformat(capture_timestamp).astimezone(ICT).date().isoformat()
    except (TypeError, ValueError):
        return None


def s2_audits(audits: list[dict], days: list[str]) -> list[dict]:
    """The done scoring and teaching frames captured on a drawn held-out day (the day in ICT)."""
    wanted = set(days)
    return [
        a
        for a in audits
        if str(a.get("audit_id", "")).startswith(S2_PREFIXES)
        and a.get("status") == "done"
        and _ict_day(a.get("capture_timestamp")) in wanted
    ]


def s2_known(audits: list[dict], days: list[str], look_alikes: frozenset[str]) -> int:
    """How many of the group's cans with a known flavour S2 holds."""
    return sum(u.can and u.sku is not None for a in s2_audits(audits, days) for u in units_from_audit(a, look_alikes))


def _pct(value: float) -> str:
    return f"{100 * value:.0f}%"


def _at_least(name: str, value: float | None, live: float | None, bar: float | None) -> list[str]:
    if value is None or bar is None:
        return [f"{name} not measured"]
    if value < bar - EPS:
        return [f"{name} {_pct(value)} vs live {_pct(live)}, needs {_pct(bar)}"]
    return []


def _flavours(got: dict, was: dict, min_per_sku: int) -> tuple[list[str], list[str]]:
    """(failures, notes) of the per-flavour rule on two releases' pooled numbers. A flavour whose answers in S1 + S2
    hold at least `min_per_sku` cans of it ("units", whichever release found them) is judged on its own when the live
    release matched at least MIN_LIVE_MATCHED of them; with fewer the live rate says too little, so it is noted, not
    judged. A new release that matched none of them fails either way."""
    failures, notes = [], []
    for sku in sorted(set(was["per_sku"]) | set(got["per_sku"])):
        old, mine = was["per_sku"].get(sku) or {}, got["per_sku"].get(sku) or {}
        if max(old.get("units", 0), mine.get("units", 0)) < min_per_sku:
            continue
        before = _ratio(old.get("right", 0), old.get("known", 0))
        now = _ratio(mine.get("right", 0), mine.get("known", 0))
        judged = old.get("known", 0) >= MIN_LIVE_MATCHED
        if not judged:
            notes.append(f"{sku} not judged: live matched {old.get('known', 0)} of its cans")
        if now is None or (judged and now < before - SKU_DROP - EPS):
            shown, shown_live = ("not measured" if v is None else _pct(v) for v in (now, before))
            failures.append(f"{sku} flavour {shown} vs live {shown_live}, may fall at most {100 * SKU_DROP:.0f} points")
    return failures, notes


def gate(new: dict, live: dict, first: bool, th_failures: list[str], min_per_sku: int = MIN_PER_SKU) -> list[str]:
    """What fails gate C (spec 5.8), each a short line with its numbers; empty when the new release may become a
    candidate. Found and flavour come from S1 + S2 pooled, a flavour on its own as _flavours says. A night without
    held-out night frames is not judged: S3 notes it."""
    got, was = new["pooled"], live["pooled"]
    found_bar = None if was["found"] is None else was["found"] - (0.0 if first else LATER_DROP)
    flavour_bar = None if was["flavour"] is None else was["flavour"] + (FIRST_GAIN if first else -LATER_DROP)
    failures = _at_least("found", got["found"], was["found"], found_bar)
    failures += _at_least("flavour", got["flavour"], was["flavour"], flavour_bar)
    failures += _flavours(got, was, min_per_sku)[0]
    extras = new["S1"]["extra_per_frame"]
    if extras is None:
        failures.append("extras not measured")
    elif extras > MAX_EXTRA_PER_FRAME + EPS:
        failures.append(f"extras {extras:.1f} per frame, needs at most {MAX_EXTRA_PER_FRAME:.1f}")
    night, night_live = new["S3"]["night_per_100"], live["S3"]["night_per_100"]
    if night is not None and night_live is not None and night > night_live + NIGHT_MARGIN + EPS:
        failures.append(
            f"night {night:.1f} per 100 vs live {night_live:.1f}, needs at most {night_live + NIGHT_MARGIN:.1f}"
        )
    return failures + [f"TH: {f}" for f in th_failures]


def gate_notes(new: dict, live: dict, min_per_sku: int = MIN_PER_SKU) -> list[str]:
    """What the gate left unjudged, and why: the flavours with enough answered cans that the live release matched on
    too few of them (_flavours)."""
    return _flavours(new["pooled"], live["pooled"], min_per_sku)[1]


def not_read(part: str, expected: int, scored: int) -> list[str]:
    """The failure line of a held-out set some of whose frames could not be scored, or nothing."""
    missing = expected - scored
    return [f"{part}: {missing} of {expected} frames not read"] if missing > 0 else []


def _look_alikes(config: Path, group: str) -> frozenset[str]:
    look = look_alikes_of(json.loads(Path(config).read_text(encoding="utf-8")), group)
    if not look:
        raise SystemExit(f"{config}: group {group!r} has fewer than two classes, so no flavour can be judged")
    return look


def _s2_check(args: argparse.Namespace) -> int:
    audits = json.loads(args.audits.read_text(encoding="utf-8"))
    known = s2_known(audits, read_days(args.holdout_days), _look_alikes(args.config, args.group))
    if known < args.min:
        print(f"too few held-out answers (S2: {known} cans with a known flavour, needs {args.min})")
        return S2_SHORT_EXIT
    print(f"S2: {known} cans with a known flavour (needs {args.min})")
    return 0


def release_env(worker_env: Mapping[str, str], release) -> dict[str, str]:
    """The settings a release's pipeline is loaded with, as the worker loads them: the process environment over
    worker.env (config.load_env_file never replaces a variable already set), every model setting taken out, then the
    release's own (release.model_env). Each pipeline gets its own mapping, so nothing passes from one to the other."""
    from milk.release import model_env

    return model_env({**worker_env, **os.environ}, release)


def _pipeline(env: dict[str, str]):
    from milk.pipeline import load_pipeline

    return load_pipeline(PIPELINE, "", env)


def _slide_boxes(dets: list) -> list[tuple[tuple, float, str]]:
    """The named Slide boxes among the counting path's detections (milk names start with TMP-MLK)."""
    return [
        (tuple(d.box), d.confidence, d.sku_id) for d in dets if d.sku_id and not str(d.sku_id).startswith("TMP-MLK")
    ]


def _night(counts: list[int]) -> dict:
    """S3 of one release: named Slide boxes per 100 night frames; without frames the night is not judged, and noted."""
    if not counts:
        return {"night_per_100": None, "frames": 0, "notes": [NIGHT_NOT_MEASURED]}
    return {"night_per_100": 100 * sum(counts) / len(counts), "frames": len(counts), "notes": []}


def label_free_block(
    day: str | None,
    rows: list[dict],
    detect: Callable[[str], dict | None],
    load: Callable[[str], np.ndarray | None],
    gallery: Gallery | None,
    classes: frozenset[str],
    s: LabelFreeSettings,
) -> dict:
    """The label-free check (spec 5.6) on one held-out day: both releases' Slide boxes on the day's daytime frames
    among the rows (the manifest's rows of the frames on disk), read with the colour gallery. `detect` gives each release's detections of
    a frame (the gate's cache, None when it cannot be read), `load` its picture; a frame that gives neither is left out."""
    if day is None:
        failures = ["label-free check: no held-out day to measure"]
    elif gallery is None or gallery.far_threshold is None:
        failures = ["label-free check: the gallery has no far threshold"]
    else:
        failures = []
    if failures:
        return {"day": day, "frames": 0, "live": numbers([], 0), "new": numbers([], 0), "failures": failures}
    on_disk = {r["capture_id"] for r in rows}
    reads: dict[str, list] = {"live": [], "new": []}
    frames = 0
    for r in day_frames(rows, day, s.frames, on_disk):
        cid = r["capture_id"]
        found, image = detect(cid), load(cid)
        if found is None or image is None:
            continue
        frames += 1
        for name, dets in found.items():
            boxes = [(box, sku) for box, _, sku in _slide_boxes(dets)]
            reads[name] += read_frame(image, boxes, gallery, classes, name, cid)
    live, new = numbers(reads["live"], frames), numbers(reads["new"], frames)
    return {"day": day, "frames": frames, "live": live, "new": new, "failures": rules(live, new, day, s)}


def _write_json(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(data, indent=1), encoding="utf-8")
    os.replace(tmp, path)


def _show(value: float | None, digits: int = 3) -> str:
    return "-" if value is None else f"{value:.{digits}f}"


def _label_free_line(block: dict) -> str:
    cells = [
        f"{name} read {_show(block[name]['read_share'], 2)} agree {_show(block[name]['agree_share'], 2)} "
        f"far {_show(block[name]['far_share'], 2)}"
        for name in ("live", "new")
    ]
    return f"label-free {block['day']}: {block['frames']} frames, " + "; ".join(cells)


def _label_free_arg(text: str) -> tuple[str | None, LabelFreeSettings]:
    """--label-free: {"day": "YYYY-MM-DD" | null, ...fields of LabelFreeSettings}; any other key is an error."""
    try:
        block = dict(json.loads(text))
        day = block.pop("day")
        return day, settings_of({"label_free": block})  # an unknown key is a ValueError
    except (ValueError, TypeError, KeyError) as err:
        raise argparse.ArgumentTypeError(f"--label-free: {err!r}") from err


def _gpu_check(args: argparse.Namespace, smi) -> int | None:
    """None when the GPU has --min-free-gb free; else the exit code: GPU_BUSY_EXIT (pause until another night: a busy
    GPU would run the gate out of memory, and a failed run throws its trained weights away), 1 when the memory cannot
    be read. The reading is slide_train's."""
    from training.store_view import slide_train

    try:
        free = slide_train.free_gb((smi or slide_train._nvidia_smi)())
    except slide_train.GpuUnreadable as err:
        print(f"cannot read GPU memory: {err}", file=sys.stderr)
        return 1
    if free < args.min_free_gb:
        print(f"GPU busy: {free} GB free, {args.min_free_gb:g} GB needed", file=sys.stderr)
        return GPU_BUSY_EXIT
    print(f"GPU: {free} GB free")
    return None


def run(args: argparse.Namespace, smi=None) -> int:
    import torch  # noqa: F401  first on Windows

    busy = _gpu_check(args, smi)  # before any release is loaded (R64)
    if busy is not None:
        return busy
    server = str(Path(__file__).resolve().parents[2] / "server")
    if server not in sys.path:
        sys.path.insert(0, server)
    import cv2

    from milk.config import read_env_file
    from milk.release import load_release
    from training.store_view.dataset import KEYFRAME_SIZE, spread
    from training.store_view.labels import from_yolo
    from training.store_view.slide_dataset import read_frame_times

    label_free = getattr(args, "label_free", None)  # (day, settings) when the label-free check is asked for
    gallery = Gallery.load(args.gallery) if label_free else None
    look = _look_alikes(args.config, args.group)
    live = load_release(args.live_release.parent.parent, args.live_release.parent.name)
    first = "training_run" not in json.loads(args.live_release.read_text(encoding="utf-8"))
    weights = str(args.new_weights.resolve())
    new = replace(
        live, id=f"{live.id} (new Slide weights)", parent=live.id, env={**live.env, "MILK_SLIDE_WEIGHTS": weights}
    )
    worker = read_env_file(str(args.env_file))  # the worker's own reader of worker.env
    pipes = {"live": _pipeline(release_env(worker, live)), "new": _pipeline(release_env(worker, new))}

    paths = {p.stem: p for p in args.frames.glob("*/*.jpg")}
    read: dict[str, dict | None] = {}  # capture id -> each release's detections, None without a readable frame
    unscored: Counter = Counter()

    def detect(cid: str, part: str) -> dict | None:
        if cid not in read:
            image = cv2.imread(str(paths[cid])) if cid in paths else None
            read[cid] = None if image is None else {name: pipe.detect(image) for name, pipe in pipes.items()}
        if read[cid] is None:
            unscored[part] += 1
        return read[cid]

    scored: dict[str, dict[str, list]] = {name: {"S1": [], "S2": [], "S3": [], "TH": []} for name in pipes}
    truth = json.loads(args.truth.read_text(encoding="utf-8"))
    times = read_frame_times(args.frames)
    untimed = sum(key not in times for key in truth)  # it may be an S1 keyframe: counted as not read
    s1_keys = sorted(k for k in truth if k in times and is_held_out(times[k], []))  # the two fixed windows only
    for key in s1_keys:
        found = detect(key, "S1")
        for name, dets in (found or {}).items():
            scored[name]["S1"].append(match(_slide_boxes(dets), units_from_truth(truth[key])))

    days = list(dict.fromkeys(read_days(args.holdout_days)))
    audits = json.loads(args.audits.read_text(encoding="utf-8"))
    s2 = s2_audits(audits, days)
    scored_known = 0  # cans with a known flavour on the S2 frames scored
    for a in s2:
        found, units = detect(a["capture_id"], "S2"), units_from_audit(a, look)
        scored_known += sum(u.can and u.sku is not None for u in units) if found is not None else 0
        for name, dets in (found or {}).items():
            scored[name]["S2"].append(match(_slide_boxes(dets), units))
    unread = not_read("S1", len(s1_keys) + untimed, len(scored["new"]["S1"]))
    unread += not_read("S2", len(s2), len(scored["new"]["S2"]))

    nights = [args.negatives_dir / f"{day.replace('-', '')}.json" for day in days]
    night_ids = [cid for f in nights if f.is_file() for cid in json.loads(f.read_text(encoding="utf-8"))]
    for cid in dict.fromkeys(night_ids):
        found = detect(cid, "S3")
        for name, dets in (found or {}).items():
            scored[name]["S3"].append(len(_slide_boxes(dets)))

    for seg in json.loads(args.th_segments.read_text(encoding="utf-8")):
        if seg["split"] != "holdout" or seg["kind"] not in ("day", "negative"):
            continue
        if _ict_day(seg.get("first_ts")) != args.th_day:
            continue
        for cid in spread(seg["members"], args.per_segment):
            label = args.th_labels / f"{cid}.txt"
            if not label.is_file():
                continue
            found = detect(cid, "TH")
            boxes = [box for _, box in from_yolo(label.read_text().splitlines(), *KEYFRAME_SIZE)]
            for name, dets in (found or {}).items():
                scored[name]["TH"].append({**frame_result(cid, seg["id"], dets, boxes), "kind": seg["kind"]})

    block = None
    if label_free:
        day, lf_settings = label_free
        manifest = [
            json.loads(line) for line in (args.frames / "manifest.jsonl").read_text("utf-8").splitlines() if line
        ]
        rows = [r for r in manifest if r["capture_id"] in paths]
        block = label_free_block(
            day,
            rows,
            lambda cid: detect(cid, "LF"),
            lambda cid: cv2.imread(str(paths[cid])),
            gallery,
            frozenset(json.loads(args.config.read_text(encoding="utf-8"))["groups"][args.group]["classes"]),
            lf_settings,
        )

    result: dict = {"first": first}
    for name in ("live", "new"):
        s, summary = scored[name], summarize(scored[name]["TH"])
        result[name] = {
            "S1": metrics(s["S1"], args.truth_region),
            "S2": metrics(s["S2"]),
            "pooled": metrics(s["S1"] + s["S2"]),
            "S3": _night(s["S3"]),
            "TH": {"failures": th_gate(summary), "summary": summary},
        }
    result["s2_known"] = s2_known(audits, days, look)
    result["s2_scored_known"] = scored_known
    result["failures"] = unread + gate(result["new"], result["live"], first, result["new"]["TH"]["failures"])
    result["notes"] = gate_notes(result["new"], result["live"])
    if block is not None:  # its lines go first: the Stopped row keeps only the first 300 characters
        result["label_free"] = block
        result["failures"] = block["failures"] + result["failures"]
    _write_json(args.out, result)

    counts = {part: len(rows) for part, rows in scored["new"].items()}
    print("frames " + "  ".join(f"{part} {n}" for part, n in counts.items()), end="")
    print(f"; not scored: {dict(+unscored)}" if +unscored else "")
    for name in ("live", "new"):
        r = result[name]
        cells = [f"{s} found {_show(r[s]['found'])} flavour {_show(r[s]['flavour'])}" for s in ("S1", "S2", "pooled")]
        cells += [f"extras {_show(r['S1']['extra_per_frame'], 2)}", f"night {_show(r['S3']['night_per_100'], 1)}"]
        cells.append("TH passed" if not r["TH"]["failures"] else "TH FAILED")
        print(f"{name:<5} " + "  ".join(cells))
    print(
        f"first training of this Slide model: {first}; S2 holds {result['s2_known']} cans with a known flavour, "
        f"{scored_known} of them on frames read"
    )
    for note in result["notes"] + result["new"]["S3"]["notes"]:
        print(note)
    if block is not None:
        print(_label_free_line(block))
    print("gate passed" if not result["failures"] else "gate FAILED: " + "; ".join(result["failures"]))
    return GATE_FAILED_EXIT if result["failures"] else 0


def _region(text: str) -> tuple[int, int, int, int]:
    x0, y0, x1, y1 = (int(v) for v in text.split(","))
    return x0, y0, x1, y1


def main(argv: list[str] | None = None, smi=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="command", required=True)
    c = sub.add_parser("s2-check", help="exit 5 when the held-out days hold too few answers")
    for name in ("--audits", "--holdout-days", "--config"):
        c.add_argument(name, type=Path, required=True)
    c.add_argument("--group", default="slide")
    c.add_argument("--min", type=int, default=MIN_S2_KNOWN, help="cans with a known flavour S2 must hold")
    r = sub.add_parser("run", help="score the live and the new release; exit 4 when gate C fails")
    for name in ("--live-release", "--new-weights", "--env-file", "--truth", "--audits", "--holdout-days"):
        r.add_argument(name, type=Path, required=True)
    for name in ("--frames", "--negatives-dir", "--th-segments", "--th-labels", "--config", "--out"):
        r.add_argument(name, type=Path, required=True)
    r.add_argument("--group", default="slide")
    r.add_argument("--truth-region", type=_region, required=True, help="x0,y0,x1,y1: S1 extra boxes count inside it")
    r.add_argument("--per-segment", type=int, default=PER_SEGMENT, help="TH frames per held-out segment")
    r.add_argument("--th-day", default=TH_DAY, help="YYYY-MM-DD: TH is scored on held-out segments starting that day")
    r.add_argument("--min-free-gb", type=float, default=18, help="GPU memory needed free, else exit 3 (pause)")
    r.add_argument("--gallery", type=Path, help="the colour gallery (.npz) the label-free check reads boxes with")
    r.add_argument("--label-free", type=_label_free_arg, help="JSON: the held-out day and the label-free settings")
    args = ap.parse_args(argv)
    if args.command == "run" and args.label_free and args.gallery is None:
        ap.error("--label-free needs --gallery")
    return _s2_check(args) if args.command == "s2-check" else run(args, smi)


if __name__ == "__main__":
    raise SystemExit(main())
