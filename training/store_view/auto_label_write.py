"""The last commands of auto_label_run: `labels` writes the training labels, `mask-report` measures the ghost mask first."""

from __future__ import annotations

import dataclasses
import json
from collections import Counter
from pathlib import Path
from statistics import median

from training.store_view.auto_label_files import _loader, _paths, load_group, load_proposals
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
    queue,
    review_precedents,
    trn_precedents,
    truth_precedents,
)
from training.store_view.auto_label_review import group_inputs
from training.store_view.clean_labels import LabelRow, gallery_rows, load_points
from training.store_view.holdout_days import capture_held_out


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
        "labelled_on_grey": total["labelled_on_grey"],  # Counter's += drops a 0, and the 0 is the news here
        "person_relabelled": beaten["person_relabelled"],
        "person_masked": beaten["person_masked"],
        "used_audits": len(used),
    }
    (args.out / "summary.json").write_text(json.dumps(summary, indent=1, sort_keys=True), encoding="utf-8")
    print(json.dumps(summary))
    if summary["labelled_on_grey"]:
        raise SystemExit(
            f"labels: {summary['labelled_on_grey']} labelled boxes hold grey pixels; a grey can teaches the detector "
            "it is no can, so these frames must not be trained on"
        )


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
