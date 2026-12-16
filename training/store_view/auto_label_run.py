"""The auto-labeller's commands (auto-label design 5.1, 5.4b). Runs on the counting machine in .venv-label.

propose          each day segment of a split: both sources on up to --per-segment of its frames (never a scoring
                 frame), gallery reads, colours, cans, decisions -> <out>/<segment>.json
queue            the proposals of a split after reusing people's decisions (train-side truth, the clean labels of
                 --rows, the review file): <proposals>/queue.json lists the segments that need a new review frame and
                 the cans a person decides there, at most --cap segments, never one that already has a review frame
labels           the training segments' proposals, people's decisions reused -> grey-masked frames and YOLO labels
                 (class numbers in --class-order, the order of the weights trained on), the missed points of training
                 and comparison frames masked over their segment, the boxes people judged as cans on those frames
                 masked over their segment too where no track labels or masks them (and, where the machine accepted
                 a can there, the person's answer wins), <out>/used_audits.json {audit_id: labeled_by} and
                 <out>/summary.json (the counts; person_relabelled and person_masked: the cans that answer changed);
                 with --mask-ghosts a can dropped as a ghost is grey too, never over a labelled box (default off)
mask-report      what labels --mask-ghosts would do, measured without writing a frame: the median share of --region
                 grey before and after, in --json-out with "stop" (true above 33%); the line printed, exit 0 always
redecide         the decisions of a proposals folder again with another gallery (CPU only): same cans, colours and
                 votes read again -> one file per segment in --out
gate1            the held-out proposals against the hand-drawn truth, people simulated by the truth (design 5.7)
reuse-pairs      how alike the colours of the train-side truth's same-place cans are: the reuse threshold
draft-keyframes  YOLOE alone on some frames, to draw a new keyframe faster (any product group); with
                 --check-labels, the share of already labelled boxes the draft covers

--rows is a group's clean-labels file (clean_labels --group G --out-rows), --missed its missed points (--out-missed).
queue, labels and gate1 read people's files for one product group (--config, --group; auto_label_review.group_inputs):
another product's flavour is never reused nor taught. --class-order names each class of the group once.

python -m training.store_view.auto_label_run propose --config cameras\\CAM-S01-A.json --group slide ^
    --segments S --frames F --prompts-from truth.json --gallery G.npz --slide-weights W --yoloe Y ^
    --split holdout --out DIR
    [--until 05:30] [--keyframes-in truth.json] [--also-frames F [--only-also]]
    (a segment with a file in DIR is not proposed again; exit 3 at --until; --also-frames: the capture ids of a list,
    a benchmark file or a README.json join each segment's sample, scoring frames too; --only-also: only the segments
    that hold one)
python -m training.store_view.auto_label_run redecide --proposals DIR --frames F --gallery G.npz --out DIR2
python -m training.store_view.auto_label_run queue --proposals DIR --truth truth.json --segments S --frames F ^
    --config C [--group slide] [--rows rows.json] [--review review.json] [--cap 20] [--existing-review audits.json]
python -m training.store_view.auto_label_run labels --proposals DIR --frames F --config C --segments S ^
    --truth truth.json --out DIR --class-order original145,sourcream150,cheese145,hot160 [--group slide] ^
    [--rows rows.json] [--missed missed.json] [--review review.json] [--mask-ghosts]
python -m training.store_view.auto_label_run mask-report (the arguments of labels, but --region x0,y0,x1,y1
    --json-out F instead of --out)
python -m training.store_view.auto_label_run gate1 --proposals DIR --truth truth.json --segments S --frames F ^
    --config C [--group slide] [--rows rows.json] [--score-region x0,y0,x1,y1] [--json-out F] [--mask-ghosts]
    (exit 4 when it fails; --mask-ghosts: the labels grey ghosts, so a ghost counts as covered)
python -m training.store_view.auto_label_run reuse-pairs --truth truth.json --segments S --frames F
"""

from __future__ import annotations

import argparse
import dataclasses
import json
import os
from collections import Counter
from collections.abc import Callable
from datetime import datetime, time, timedelta
from pathlib import Path
from statistics import median

import numpy as np

from training.store_view.auto_label import Decision, Track, cluster, decide
from training.store_view.auto_label_gate import GATE1_NOTES, failures, simulate
from training.store_view.auto_label_labels import (
    apply_review,
    mask_report,
    painted_judged,
    people_over_machine,
    segment_judged,
    segment_missed,
    used_audits,
    write_segment,
)
from training.store_view.auto_label_reuse import (
    REUSE_MIN_SIM,
    Precedent,
    pair_stats,
    queue,
    review_precedents,
    suggest_min_sim,
    trn_precedents,
    truth_precedents,
)
from training.store_view.auto_label_review import REVIEW_CAP, cap_queue, far_counts, group_inputs, reviewed_segments
from training.store_view.clean_labels import LabelRow, gallery_rows, load_points
from training.store_view.holdout_days import capture_held_out
from training.store_view.proposers import Proposal, region_prompts
from training.store_view.slide_gallery import (
    Gallery,
    GalleryVote,
    colour,
    crop_of,
    is_far,
    mean_colour,
    read,
)

FRAME_SIZE = (2560, 1440)
UNTIL_EXIT = 3  # propose stopped at --until before every segment was done
GATE1_FAILED_EXIT = 4  # gate1 failed


def load_group(path: Path, name: str) -> dict:
    """One product group of a camera's config: region (x0, y0, x1, y1), classes, prompts {source, keyframes}."""
    cfg = json.loads(Path(path).read_text(encoding="utf-8"))
    g = cfg["groups"][name]
    return {
        "camera": cfg["camera"],
        "region": tuple(g["region"]),
        "classes": list(g["classes"]),
        "prompts": g["prompts"],
    }


def run_segment(
    segment_id: str,
    frame_ids: list[str],
    load: Callable[[str], np.ndarray | None],
    sources,
    gallery: Gallery,
) -> tuple[list[Track], dict[str, Decision], list[str]]:
    """The cans of one segment and their decisions; also the frames that could be read."""
    props: dict[str, list[Proposal]] = {}
    feats: dict[tuple[str, Proposal], np.ndarray] = {}
    used = []
    for cid in frame_ids:
        image = load(cid)
        if image is None:
            continue
        used.append(cid)
        props[cid] = sources.frame(image)
        for p in props[cid]:
            crop = crop_of(image, p.box)
            if crop is not None:
                feats[(cid, p)] = colour(crop)
    tracks = cluster(props, segment_id)
    counts = gallery.counts()
    for t in tracks:
        own = []
        for cid, slot in t.seen.items():
            p = slot.get("A") or slot.get("B")
            if (cid, p) in feats:
                t.votes[cid] = read(gallery, feats[(cid, p)])
                own.append(feats[(cid, p)])
        t.colour = mean_colour(own)
    return tracks, {t.id: decide(t, used, counts, far=is_far(gallery, t.colour)) for t in tracks}, used


def _track_json(t: Track) -> dict:
    return {
        "id": t.id,
        "box": list(t.box),
        "seen": {c: {s: [list(p.box), p.conf, p.sku] for s, p in slot.items()} for c, slot in t.seen.items()},
        "votes": {c: [v.sku, v.share, v.votes, v.none_hit] for c, v in t.votes.items()},
        "colour": None if t.colour is None else [round(float(v), 5) for v in t.colour],
    }


def _segment_json(seg_id: str, keyframe, split: str, frames: list[str], tracks: list[Track], decisions) -> dict:
    return {
        "segment": seg_id,
        "keyframe": keyframe,
        "split": split,
        "frames": frames,
        "tracks": [_track_json(t) for t in tracks],
        "decisions": {k: [d.status, d.sku, d.reason] for k, d in decisions.items()},
    }


def _track_from(d: dict) -> Track:
    t = Track(d["id"], tuple(d["box"]))
    t.seen = {
        c: {s: Proposal(s, tuple(b), conf, sku) for s, (b, conf, sku) in slot.items()} for c, slot in d["seen"].items()
    }
    t.votes = {c: GalleryVote(*v) for c, v in d["votes"].items()}
    t.colour = None if d.get("colour") is None else np.array(d["colour"], dtype=float)
    return t


def load_proposals(folder: Path) -> list[dict]:
    """Each segment file: {segment, keyframe, split, frames, tracks: [Track], decisions: {id: Decision}}."""
    out = []
    for p in sorted(folder.glob("seg-*.json")):
        d = json.loads(p.read_text(encoding="utf-8"))
        d["tracks"] = [_track_from(t) for t in d["tracks"]]
        d["decisions"] = {k: Decision(*v) for k, v in d["decisions"].items()}
        out.append(d)
    return out


def _paths(frames_dir: Path) -> dict[str, Path]:
    return {p.stem: p for p in frames_dir.glob("*/*.jpg")}


def _write_atomic(path: Path, text: str) -> None:
    """A segment file is whole or absent: written beside, then moved over."""
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(text, encoding="utf-8")
    os.replace(tmp, path)


def _proposed(path: Path) -> bool:
    """Whether the segment has a proposal file that reads; a truncated one counts as missing."""
    try:
        json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return False
    return True


def propose(
    segments: list[dict],
    frames_dir: Path,
    sources,
    gallery: Gallery,
    split: str,
    per_segment: int,
    out: Path,
    until: time | None = None,
    keyframes: set[str] | None = None,
    now: Callable[[], datetime] = datetime.now,
    also: frozenset[str] = frozenset(),
    only_also: bool = False,
) -> Counter:
    """Each day segment of the split once: one that already has <out>/<segment>.json is left alone; with keyframes,
    only segments whose keyframe is among them; with until (HH:MM local time, resolved once at the start to today's if still ahead, else tomorrow's: a run begun
    at 23:00 with 05:30 stops at 05:30 next morning), no segment is started at or after that moment (the summary then has "stopped": 1), and one already started finishes and is written.
    The frames of also that a segment holds on disk (scoring frames too) are part of its sample of per_segment frames:
    the rest of the sample is spread over its other frames (never a scoring frame), and the sample only grows past
    per_segment when the segment holds more such frames than that (all of them are kept). With only_also, a segment
    holding none is skipped."""
    import cv2

    from training.store_view.dataset import read_scoring_frames, spread

    scoring = read_scoring_frames(frames_dir)
    paths = _paths(frames_dir)
    out.mkdir(parents=True, exist_ok=True)
    summary: Counter = Counter()
    deadline = None
    if until is not None:
        start = now()
        deadline = datetime.combine(start.date(), until)
        if deadline <= start:
            deadline += timedelta(days=1)
    for seg in segments:
        if seg.get("kind") != "day" or seg.get("split") != split:
            continue
        if keyframes is not None and seg.get("keyframe") not in keyframes:
            continue
        on_disk = [c for c in seg["members"] if c in paths]
        extra = {c for c in on_disk if c in also}
        if only_also and not extra:
            continue
        if _proposed(out / f"{seg['id']}.json"):
            continue
        if deadline is not None and now() >= deadline:
            summary["stopped"] = 1
            break
        rest = set(spread([c for c in on_disk if c not in also and c not in scoring], max(per_segment - len(extra), 0)))
        frame_ids = [c for c in on_disk if c in extra or c in rest]
        tracks, decisions, used = run_segment(
            seg["id"], frame_ids, lambda c: cv2.imread(str(paths[c])), sources, gallery
        )
        body = _segment_json(seg["id"], seg.get("keyframe"), seg["split"], used, tracks, decisions)
        _write_atomic(out / f"{seg['id']}.json", json.dumps(body))
        summary.update(d.status for d in decisions.values())
    return summary


def redecide(proposals: list[dict], load: Callable[[str], np.ndarray | None], gallery: Gallery) -> list[dict]:
    """The proposals' decisions again with another gallery, on the CPU. The cans, their ids, boxes and sightings stay;
    each sighting's colour is read from its crop (the detector's box, else YOLOE's) for the votes and the can's colour,
    then decide() runs as propose ran it. A frame that cannot be read gives no vote."""
    counts = gallery.counts()
    out = []
    for p in proposals:
        votes: dict[str, dict[str, GalleryVote]] = {t.id: {} for t in p["tracks"]}
        own: dict[str, list[np.ndarray]] = {t.id: [] for t in p["tracks"]}
        for cid in sorted({c for t in p["tracks"] for c in t.seen}):  # one frame in memory at a time
            image = load(cid)
            if image is None:
                continue
            for t in p["tracks"]:
                if cid not in t.seen:
                    continue
                crop = crop_of(image, (t.seen[cid].get("A") or t.seen[cid]["B"]).box)
                if crop is not None:
                    feat = colour(crop)
                    votes[t.id][cid] = read(gallery, feat)
                    own[t.id].append(feat)
        tracks = [dataclasses.replace(t, votes=votes[t.id], colour=mean_colour(own[t.id])) for t in p["tracks"]]
        out.append(
            {
                **p,
                "tracks": tracks,
                "decisions": {t.id: decide(t, p["frames"], counts, far=is_far(gallery, t.colour)) for t in tracks},
            }
        )
    return out


def _loader(frames_dir: Path) -> Callable[[str], np.ndarray | None]:
    import cv2

    paths = _paths(frames_dir)
    return lambda cid: cv2.imread(str(paths[cid])) if cid in paths else None


def human_precedents(
    truth_path: Path, segments: list[dict], frames_dir: Path, rows: list[tuple[str, list[int], str, str]] | None
) -> list[Precedent]:
    """People's decisions a can may reuse (design 5.4b): the truth of train-side keyframes and the clean labels of the
    frames people labelled (rows of clean_labels.gallery_rows: capture, box, flavour or "none", capture timestamp).
    Never a scoring frame (AUD), never a held-out keyframe, never a row whose capture is held out (the fixed windows
    and the drawn days; told by the capture id when the row lost its timestamp, and held out when neither tells)."""
    from training.store_view.dataset import read_scoring_frames

    scoring = read_scoring_frames(frames_dir)
    load = _loader(frames_dir)
    truth = json.loads(Path(truth_path).read_text(encoding="utf-8"))
    keys = sorted(
        s["keyframe"]
        for s in segments
        if s.get("kind") == "day"
        and s.get("split") == "train"
        and s.get("keyframe") in truth
        and s["keyframe"] not in scoring
    )
    out = truth_precedents(truth, keys, load)
    if rows:
        kept = [
            (cid, box, label) for cid, box, label, ts in rows if cid not in scoring and not capture_held_out(cid, ts)
        ]
        out += trn_precedents(kept, load)
    return out


def reuse_precedents(
    truth: Path, segments: Path, frames: Path, rows: list[LabelRow], proposals: list[dict], review: dict
) -> list[Precedent]:
    """Everything the queue reuses (design 5.4b): people's decisions (the train-side truth and the group's clean rows)
    and the answers of the review file, both as auto_label_review.group_inputs read them. The queue, labels and gate1
    commands and auto_label_review.push all take them from here, so a pushed review frame agrees with the queue.json it
    was made from."""
    segs = json.loads(Path(segments).read_text(encoding="utf-8"))
    return human_precedents(truth, segs, frames, gallery_rows(rows) or None) + review_precedents(proposals, review)


def _people(args, proposals: list[dict]) -> tuple[list[LabelRow], dict, list[Precedent]]:
    """A command's clean rows, review file and precedents, read for its product group (--config, --group)."""
    _, rows, review = group_inputs(args.config, args.group, args.rows, getattr(args, "review", None))
    return rows, review, reuse_precedents(args.truth, args.segments, args.frames, rows, proposals, review)


def class_order_of(text: str, classes: list[str]) -> list[str]:
    """The class order the labels are numbered in (the model.names of the weights trained on): each of the group's
    classes exactly once."""
    names = [name.strip() for name in text.split(",")]
    if not all(names):
        raise ValueError(f"--class-order {text!r} has an empty name")
    twice = sorted({name for name in names if names.count(name) > 1})
    if twice:
        raise ValueError(f"--class-order names {', '.join(twice)} more than once")
    if set(names) != set(classes):
        missing, others = sorted(set(classes) - set(names)), sorted(set(names) - set(classes))
        raise ValueError(
            f"--class-order must name the group's classes {sorted(classes)}: missing {missing}, not ours {others}"
        )
    return names


def _prompts(group: dict, prompts_from: Path, paths: dict[str, Path]):
    import cv2

    from training.store_view.labels import boxes_of

    data = json.loads(prompts_from.read_text(encoding="utf-8"))
    images, boxes = [], []
    for key in group["prompts"]["keyframes"]:
        if group["prompts"]["source"] == "truth":
            rows = data[key]
        else:  # TH keyframes.json: own boxes plus pack cells
            rows = [{"box": b, "kind": "face"} for b in boxes_of(data[key], *FRAME_SIZE)]
        images.append(cv2.imread(str(paths[key])))
        boxes.append(region_prompts(rows, group["region"]))
    return images, boxes


def window_around(region: tuple[int, int, int, int], size: tuple[int, int] = FRAME_SIZE, side: int = 1280):
    """A side x side window of the frame, at native size, starting at the region's corner and pushed back inside."""
    x0 = max(0, min(region[0], size[0] - side))
    y0 = max(0, min(region[1], size[1] - side))
    return (x0, y0, x0 + side, y0 + side)


def _detector_boxes(model, image, group: dict, conf: float = 0.1) -> list[Proposal]:
    """The group's classes found by a store-view detector on a native-size window around the region."""
    from training.store_view.proposers import in_region

    wx0, wy0, wx1, wy1 = window_around(group["region"], (image.shape[1], image.shape[0]))
    r = model.predict(image[wy0:wy1, wx0:wx1], imgsz=wx1 - wx0, conf=conf, verbose=False)[0]
    out = []
    for (bx0, by0, bx1, by1), c, k in zip(
        r.boxes.xyxy.tolist(), r.boxes.conf.tolist(), r.boxes.cls.tolist(), strict=True
    ):
        p = Proposal("B", (bx0 + wx0, by0 + wy0, bx1 - bx0, by1 - by0), float(c), None)
        if model.names[int(k)] in group["classes"] and in_region(p.box, group["region"]):
            out.append(p)
    return out


def _draft(args) -> None:
    import cv2

    from training.store_view.labels import from_yolo
    from training.store_view.proposers import Sources

    group = load_group(args.config, args.group)
    paths = _paths(args.frames)
    if args.detector:  # a group that has a detector of its own (TH): its boxes beat YOLOE's visual prompts
        from ultralytics import YOLO

        model = YOLO(str(args.detector))

        def find(image):
            return _detector_boxes(model, image, group)
    else:
        images, boxes = _prompts(group, args.prompts_from, paths)
        find = Sources(None, str(args.yoloe), images, boxes, group["region"]).frame
    args.out.mkdir(parents=True, exist_ok=True)
    x0, y0, x1, y1 = group["region"]
    for cid in args.keyframes:
        image = cv2.imread(str(paths[cid]))
        found = find(image)
        (args.out / f"{cid}.json").write_text(json.dumps([[*p.box, p.conf] for p in found]), encoding="utf-8")
        sheet = image.copy()
        for p in found:
            bx, by, bw, bh = (int(round(v)) for v in p.box)
            cv2.rectangle(sheet, (bx, by), (bx + bw, by + bh), (0, 220, 0), 1)
        cv2.imwrite(str(args.out / f"{cid}.jpg"), cv2.resize(sheet[y0:y1, x0:x1], None, fx=3, fy=3))
        line = f"{cid}: {len(found)} draft boxes"
        if args.check_labels and (args.check_labels / f"{cid}.txt").is_file():
            truth = [b for _, b in from_yolo((args.check_labels / f"{cid}.txt").read_text().splitlines(), *FRAME_SIZE)]
            hit = sum(
                any(x <= p.box[0] + p.box[2] / 2 <= x + w and y <= p.box[1] + p.box[3] / 2 <= y + h for p in found)
                for x, y, w, h in truth
            )
            line += f"; covers {hit}/{len(truth)} labelled boxes"
        print(line)


@dataclasses.dataclass
class SegmentInput:
    """One training segment as the labels are made of it: its proposal, the decisions after people's answers (review,
    reuse, people_over_machine), the cans a person's answer changed, and the points and boxes masked over it."""

    segment: dict
    proposal: dict
    decisions: dict
    changed: dict
    own_missed: list
    missed: list
    judged: list


@dataclasses.dataclass
class LabelInputs:
    """What the labels and mask-report commands read: the class order, people's files, the queue's reuse result, the
    scoring frames and frame paths, and each segment's SegmentInput."""

    class_order: list[str]
    rows: list
    points: list
    review: dict
    reused: object
    scoring: set
    paths: dict
    segments: list[SegmentInput]


def _segment_inputs(args) -> LabelInputs:
    """The part labels and mask-report share: people's files read, their decisions applied, each segment's missed
    points and judged boxes found."""
    from training.store_view.dataset import read_scoring_frames

    group = load_group(args.config, args.group)
    try:
        class_order = class_order_of(args.class_order, group["classes"])
    except ValueError as exc:
        raise SystemExit(f"{args.command}: {exc}") from None
    segs = {s["id"]: s for s in json.loads(args.segments.read_text(encoding="utf-8"))}
    points = load_points(args.missed) if args.missed else []
    props = load_proposals(args.proposals)
    rows, review, precedents = _people(args, props)
    for p in props:
        p["decisions"] = apply_review(p["decisions"], review.get(p["segment"], {}))
    r = queue(props, precedents, REUSE_MIN_SIM)
    scoring, paths = read_scoring_frames(args.frames), _paths(args.frames)
    items = []
    for p in props:
        seg = segs[p["segment"]]
        own_missed = segment_missed(points, seg.get("members", []), scoring)
        judged = segment_judged(rows, seg.get("members", []), scoring)
        decisions, changed = people_over_machine(p["tracks"], r.decisions[p["segment"]], judged, class_order)
        missed = review.get(p["segment"], {}).get("missed", []) + [[m.x, m.y] for m in own_missed]
        items.append(SegmentInput(seg, p, decisions, changed, own_missed, missed, judged))
    return LabelInputs(class_order, rows, points, review, r, scoring, paths, items)


def _labels(args) -> None:
    """The labels command (see the module text)."""
    inputs = _segment_inputs(args)
    r, rows, points, review = inputs.reused, inputs.rows, inputs.points, inputs.review
    total: Counter = Counter()
    written: dict[str, list[str]] = {}
    masked: dict[str, list] = {}
    beaten = Counter()  # cans the machine accepted whose label a person's answer changed (R62)
    for item in inputs.segments:
        seg, p, decisions = item.segment, item.proposal, item.decisions
        total += write_segment(
            seg,
            p["frames"],
            inputs.paths,
            p["tracks"],
            decisions,
            inputs.class_order,
            item.missed,
            args.out,
            never=inputs.scoring,
            judged=[row.box for row in item.judged],
            mask_ghosts=args.mask_ghosts,
        )
        written[seg["id"]] = [cid for cid in p["frames"] if (args.out / "labels" / f"{cid}.txt").is_file()]
        answers = [row for said in item.changed.values() for row in said]
        masked[seg["id"]] = [
            *item.own_missed,
            *painted_judged(item.judged, written[seg["id"]], p["tracks"], decisions),
            *answers,
        ]
        if written[seg["id"]]:
            beaten.update(
                "person_relabelled" if decisions[t].status == "accept" else "person_masked" for t in item.changed
            )
    used = used_audits(r.links, rows, points, review, written, masked)
    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / "used_audits.json").write_text(json.dumps(used, indent=1, sort_keys=True), encoding="utf-8")
    summary = {
        **dict(total),
        "person_relabelled": beaten["person_relabelled"],
        "person_masked": beaten["person_masked"],
        "used_audits": len(used),
    }
    (args.out / "summary.json").write_text(json.dumps(summary, indent=1, sort_keys=True), encoding="utf-8")
    print(json.dumps(summary))


MASK_STOP = 1 / 3  # the median frame must not be more than a third grey after the ghosts are greyed (spec 5.4)


def _mask_report(args) -> None:
    """The mask-report command (see the module text): what --mask-ghosts would do, measured on the frames labels would
    write, without writing any."""
    inputs = _segment_inputs(args)
    per_segment, before, after, overlaps = [], [], [], 0
    for item in inputs.segments:
        seg, p, decisions = item.segment, item.proposal, item.decisions
        if seg.get("split") != "train" or any(d.status == "too_short" for d in decisions.values()):
            continue
        frames = [cid for cid in p["frames"] if cid not in inputs.scoring and cid in inputs.paths]
        rep = mask_report(
            frames,
            p["tracks"],
            decisions,
            inputs.class_order,
            item.missed,
            args.region,
            [row.box for row in item.judged],
        )
        per_segment.append(
            {
                "segment": seg["id"],
                "ghosts": rep["ghosts"],
                "median_before": median(rep["before"]) if frames else 0.0,
                "median_after": median(rep["after"]) if frames else 0.0,
                "overlaps": rep["overlaps"],
            }
        )
        before += rep["before"]
        after += rep["after"]
        overlaps += rep["overlaps"]
    result = {
        "segments": per_segment,
        "frames": len(after),
        "median_before": median(before) if before else 0.0,
        "median_after": median(after) if after else 0.0,
        "overlaps": overlaps,
    }
    result["stop"] = result["median_after"] > MASK_STOP
    args.json_out.write_text(json.dumps(result, indent=1), encoding="utf-8")
    print(
        f"median frame: {result['median_before']:.0%} of the Slide region grey before, "
        f"{result['median_after']:.0%} after (stop above {MASK_STOP:.0%})"
    )


def _clock(text: str) -> time:
    try:
        return time.fromisoformat(text)
    except ValueError:
        raise argparse.ArgumentTypeError(f"{text!r} is not HH:MM") from None


def _region(text: str) -> tuple[int, int, int, int]:
    try:
        x0, y0, x1, y1 = (int(v) for v in text.split(","))
    except ValueError:
        raise argparse.ArgumentTypeError(f"{text!r} is not x0,y0,x1,y1") from None
    return x0, y0, x1, y1


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="command", required=True)
    p = sub.add_parser("propose")
    for name in (
        "--config",
        "--segments",
        "--frames",
        "--prompts-from",
        "--gallery",
        "--slide-weights",
        "--yoloe",
        "--out",
    ):
        p.add_argument(name, type=Path, required=True)
    p.add_argument("--group", default="slide")
    p.add_argument("--split", choices=["train", "holdout"], required=True)
    p.add_argument("--per-segment", type=int, default=30)
    p.add_argument("--until", type=_clock, help="HH:MM local time: no segment is started from then on (exit 3)")
    p.add_argument("--keyframes-in", type=Path, help="a truth.json: only segments whose keyframe is a key of it")
    p.add_argument(
        "--also-frames", type=Path, help="capture ids (list, benchmark file or README.json) that join the sample"
    )
    p.add_argument(
        "--only-also", action="store_true", help="propose only the segments that hold an --also-frames frame"
    )
    rd = sub.add_parser("redecide")
    for name in ("--proposals", "--frames", "--gallery", "--out"):
        rd.add_argument(name, type=Path, required=True)
    q = sub.add_parser("queue")
    for name in ("--proposals", "--truth", "--segments", "--frames", "--config"):
        q.add_argument(name, type=Path, required=True)
    q.add_argument("--group", default="slide")
    q.add_argument("--rows", type=Path, help="clean labels (clean_labels --out-rows)")
    q.add_argument("--review", type=Path)
    q.add_argument("--cap", type=int, default=REVIEW_CAP, help="segments that get a review frame, at most")
    q.add_argument("--existing-review", type=Path, help="an audits export: segments with a REV- audit are skipped")
    lab = sub.add_parser("labels")
    for name in ("--proposals", "--frames", "--config", "--segments", "--truth", "--out"):
        lab.add_argument(name, type=Path, required=True)
    lab.add_argument("--rows", type=Path, help="clean labels (clean_labels --out-rows)")
    lab.add_argument("--missed", type=Path, help="their missed points (clean_labels --out-missed)")
    lab.add_argument("--review", type=Path)
    lab.add_argument("--class-order", required=True, help="a,b,c,d: the model.names of the weights trained on")
    lab.add_argument("--group", default="slide")
    lab.add_argument(
        "--mask-ghosts", action="store_true", help="grey the cans dropped as ghosts (never a labelled box)"
    )
    mr = sub.add_parser("mask-report")
    for name in ("--proposals", "--frames", "--config", "--segments", "--truth", "--json-out"):
        mr.add_argument(name, type=Path, required=True)
    mr.add_argument("--rows", type=Path, help="clean labels (clean_labels --out-rows)")
    mr.add_argument("--missed", type=Path, help="their missed points (clean_labels --out-missed)")
    mr.add_argument("--review", type=Path)
    mr.add_argument("--class-order", required=True, help="a,b,c,d: the model.names of the weights trained on")
    mr.add_argument("--group", default="slide")
    mr.add_argument("--region", type=_region, required=True, help="x0,y0,x1,y1 of the Slide region")
    g = sub.add_parser("gate1")
    for name in ("--proposals", "--truth", "--segments", "--frames", "--config"):
        g.add_argument(name, type=Path, required=True)
    g.add_argument("--group", default="slide")
    g.add_argument("--rows", type=Path, help="clean labels (clean_labels --out-rows)")
    g.add_argument("--score-region", type=_region, help="x0,y0,x1,y1: only cans centred in it are scored")
    g.add_argument("--json-out", type=Path, help="the summary and its failures, as JSON")
    g.add_argument(
        "--mask-ghosts",
        action="store_true",
        help="the labels grey ghosts (the loop's switch): a ghost counts as covered",
    )
    rp = sub.add_parser("reuse-pairs")
    for name in ("--truth", "--segments", "--frames"):
        rp.add_argument(name, type=Path, required=True)
    d = sub.add_parser("draft-keyframes")
    for name in ("--config", "--frames", "--out"):
        d.add_argument(name, type=Path, required=True)
    d.add_argument("--prompts-from", type=Path, help="truth.json or keyframes.json (YOLOE drafts)")
    d.add_argument("--yoloe", type=Path)
    d.add_argument("--detector", type=Path, help="the group's own detector (TH: best_store_v1.pt) instead of YOLOE")
    d.add_argument("--group", required=True)
    d.add_argument("--keyframes", nargs="+", required=True)
    d.add_argument("--check-labels", type=Path)
    args = ap.parse_args(argv)

    if args.command == "draft-keyframes":
        _draft(args)
        return
    if args.command == "reuse-pairs":
        segments = json.loads(args.segments.read_text(encoding="utf-8"))
        pairs = pair_stats(human_precedents(args.truth, segments, args.frames, None))
        same = sorted(sim for sim, equal in pairs if equal)
        different = sorted(sim for sim, equal in pairs if not equal)
        if same:
            print(
                f"same label: {len(same)} pairs, percentiles 1/5/50 = "
                + " / ".join(f"{np.percentile(same, q):.4f}" for q in (1, 5, 50))
            )
        print(f"different label: {len(different)} pairs" + (f", most alike {different[-1]:.4f}" if different else ""))
        print(f"suggested REUSE_MIN_SIM {suggest_min_sim(pairs):.4f}")
        return
    if args.command == "gate1":
        props = load_proposals(args.proposals)
        truth = json.loads(args.truth.read_text(encoding="utf-8"))
        summary = simulate(
            props, truth, _people(args, props)[2], REUSE_MIN_SIM, args.score_region, mask_ghosts=args.mask_ghosts
        )
        print(
            "  ".join(
                f"{k} {summary[k]:.3f}" if summary[k] is not None else f"{k} -"
                for k in ("real", "flavour", "coverage", "review_share", "reuse_right")
            ),
            json.dumps(summary["counts"]),
        )
        fails = failures(summary)
        print("gate 1 passed" if not fails else "gate 1 FAILED: " + "; ".join(fails))
        if args.json_out:
            args.json_out.write_text(
                json.dumps({**summary, "failures": fails, "notes": GATE1_NOTES}, indent=1), encoding="utf-8"
            )
        if fails:
            raise SystemExit(GATE1_FAILED_EXIT)
        return
    if args.command == "queue":
        props = load_proposals(args.proposals)
        r = queue(props, _people(args, props)[2], REUSE_MIN_SIM)
        existing = json.loads(args.existing_review.read_text(encoding="utf-8")) if args.existing_review else []
        reviewed = reviewed_segments(existing) & set(r.new_frames)
        far = far_counts(props, r.new_frames)
        kept = cap_queue(r.new_frames, args.cap, reviewed, far)
        (args.proposals / "queue.json").write_text(json.dumps(kept, indent=1), encoding="utf-8")
        reasons = Counter(d.reason.split(":")[0] for ds in r.decisions.values() for d in ds.values())
        print(
            json.dumps(
                {
                    "segments": len(props),
                    "new_frames": len(kept),
                    "already_reviewed": len(reviewed),
                    "over_cap": len(r.new_frames) - len(reviewed) - len(kept),
                    "far": sum(far.get(seg, 0) for seg in kept),
                    "reused": len(r.links),
                    "waiting": reasons["waits"],
                    "conflict": reasons["reuse_conflict"],
                }
            )
        )
        return
    if args.command == "labels":
        _labels(args)
        return
    if args.command == "mask-report":
        _mask_report(args)
        return
    if args.command == "redecide":
        args.out.mkdir(parents=True, exist_ok=True)
        gallery = Gallery.load(args.gallery)
        done: Counter = Counter()
        for p in redecide(load_proposals(args.proposals), _loader(args.frames), gallery):
            body = _segment_json(p["segment"], p["keyframe"], p["split"], p["frames"], p["tracks"], p["decisions"])
            _write_atomic(args.out / f"{p['segment']}.json", json.dumps(body))
            done.update(d.status for d in p["decisions"].values())
        print(json.dumps(dict(done)), "->", args.out)
        return

    if args.only_also and not args.also_frames:
        raise SystemExit("propose: --only-also needs --also-frames")
    also: frozenset[str] = frozenset()
    if args.also_frames:
        from training.store_view.bench_manifest import capture_ids

        try:
            also = frozenset(capture_ids(args.also_frames))
        except (ValueError, OSError) as exc:
            raise SystemExit(f"propose: {exc}") from exc

    import cv2  # noqa: F401  (frames are read inside propose)

    from training.store_view.proposers import Sources

    group = load_group(args.config, args.group)
    paths = _paths(args.frames)
    images, boxes = _prompts(group, args.prompts_from, paths)
    sources = Sources(str(args.slide_weights), str(args.yoloe), images, boxes, group["region"])
    gallery = Gallery.load(args.gallery)
    segments = json.loads(args.segments.read_text(encoding="utf-8"))
    keyframes = set(json.loads(args.keyframes_in.read_text(encoding="utf-8"))) if args.keyframes_in else None
    summary = propose(
        segments,
        args.frames,
        sources,
        gallery,
        args.split,
        args.per_segment,
        args.out,
        args.until,
        keyframes,
        also=also,
        only_also=args.only_also,
    )
    stopped = summary.pop("stopped", 0)
    print(json.dumps(dict(summary)), "->", args.out)
    if stopped:
        print(f"stopped at --until {args.until:%H:%M}: the rest waits for the next run")
        raise SystemExit(UNTIL_EXIT)


if __name__ == "__main__":
    main()
