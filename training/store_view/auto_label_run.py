"""The auto-labeller's commands (auto-label design 5.1, 5.4b). Runs on the counting machine in .venv-label
(propose with --sam3: in .venv-sam3).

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
                 <out>/summary.json (the counts; person_relabelled and person_masked: the cans that answer changed;
                 labelled_on_grey: labelled boxes holding a grey pixel, always 0, else exit 1 after the summary);
                 with --mask-ghosts a can dropped as a ghost is grey too (default off). Grey never covers a box
                 with a YOLO line on the same frame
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
    --segments S --frames F --gallery G.npz --slide-weights W --split holdout --out DIR ^
    (--sam3 FOLDER | --yoloe Y --prompts-from truth.json)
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
from collections import Counter
from collections.abc import Callable
from datetime import datetime, time, timedelta
from pathlib import Path

import numpy as np

from training.files import region_arg, write_whole
from training.store_view.auto_label import Decision, Track, cluster, decide, inside_found_can
from training.store_view.auto_label_files import (
    FRAME_SIZE,
    _clock,
    _loader,
    _paths,
    _proposed,
    _segment_json,
    load_group,
    load_proposals,
    window_around,
)
from training.store_view.auto_label_gate import GATE1_NOTES, failures, simulate
from training.store_view.auto_label_reuse import REUSE_MIN_SIM, pair_stats, queue, suggest_min_sim
from training.store_view.auto_label_review import REVIEW_CAP, cap_queue, far_counts, reviewed_segments
from training.store_view.auto_label_write import _labels, _mask_report, _people, human_precedents
from training.store_view.proposers import Proposal, region_prompts
from training.store_view.slide_gallery import Gallery, GalleryVote, colour, crop_of, is_far, mean_colour, read

UNTIL_EXIT = 3  # propose stopped at --until before every segment was done


GATE1_FAILED_EXIT = 4  # gate1 failed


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
    decisions = {t.id: decide(t, used, counts, far=is_far(gallery, t.colour)) for t in tracks}
    return tracks, inside_found_can(tracks, decisions, used), used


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
        write_whole(out / f"{seg['id']}.json", json.dumps(body))
        summary.update(d.status for d in decisions.values())
    return summary


def redecide(proposals: list[dict], load: Callable[[str], np.ndarray | None], gallery: Gallery) -> list[dict]:
    """The proposals' decisions again with another gallery, on the CPU. The cans, their ids, boxes and sightings stay;
    each sighting's colour is read from its crop (the detector's box, else YOLOE's) for the votes and the can's colour,
    then decide() and inside_found_can() run as propose ran them. A frame that cannot be read gives no vote."""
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
        decisions = {t.id: decide(t, p["frames"], counts, far=is_far(gallery, t.colour)) for t in tracks}
        out.append({**p, "tracks": tracks, "decisions": inside_found_can(tracks, decisions, p["frames"])})
    return out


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


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="command", required=True)
    p = sub.add_parser("propose")
    for name in (
        "--config",
        "--segments",
        "--frames",
        "--gallery",
        "--slide-weights",
        "--out",
    ):
        p.add_argument(name, type=Path, required=True)
    b = p.add_mutually_exclusive_group(required=True)
    b.add_argument("--yoloe", type=Path, help="source B: YOLOE's weights, prompted with the boxes of --prompts-from")
    b.add_argument("--sam3", type=Path, help="source B: the folder of SAM 3's weights (no prompts; .venv-sam3)")
    p.add_argument("--prompts-from", type=Path, help="the truth.json that holds YOLOE's prompt keyframes")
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
    mr.add_argument("--region", type=region_arg, required=True, help="x0,y0,x1,y1 of the Slide region")
    g = sub.add_parser("gate1")
    for name in ("--proposals", "--truth", "--segments", "--frames", "--config"):
        g.add_argument(name, type=Path, required=True)
    g.add_argument("--group", default="slide")
    g.add_argument("--rows", type=Path, help="clean labels (clean_labels --out-rows)")
    g.add_argument("--score-region", type=region_arg, help="x0,y0,x1,y1: only cans centred in it are scored")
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
            write_whole(args.out / f"{p['segment']}.json", json.dumps(body))
            done.update(d.status for d in p["decisions"].values())
        print(json.dumps(dict(done)), "->", args.out)
        return

    if args.yoloe and not args.prompts_from:
        raise SystemExit("propose: --yoloe needs --prompts-from")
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
    if args.sam3:
        sources = Sources(str(args.slide_weights), None, [], [], group["region"], sam3=str(args.sam3))
    else:
        images, boxes = _prompts(group, args.prompts_from, _paths(args.frames))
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
