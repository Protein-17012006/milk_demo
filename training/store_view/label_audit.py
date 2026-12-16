"""What the auto-labeller does with each hand-checked can of the benchmark: a what-if on the labeller's own output.

    python -m training.store_view.label_audit --bench bench.json --region x0,y0,x1,y1 --name NAME --out DIR
        --proposals DIR --frames DIR --config FILE --segments FILE --truth FILE --class-order a,b,c,d
        [--group slide] [--rows FILE] [--missed FILE] [--review FILE] [--mask-ghosts] [--sealed]

It reads the labeller's inputs as `auto_label_run labels` does and runs the same label code (auto_label_labels.
frame_labels) on the benchmark frames the labeller would write, so the numbers are what a dataset build would make of
them. It writes no label and no image: only audit-NAME.json and audit-NAME.md in --out (-sealed after the name with
--sealed, which audits the sealed records instead of the dev records). A review file is only right for the proposals it
was exported with (`auto_label_review export --proposals` on these very proposals): the answers of another export land
on other cans without an error.

Every real can of the benchmark ends in one of these statuses:

    labelled    a label of the labeller took the can (its flavour is compared with the truth)
    greyed      the can lies in a grey mask: the detector is told nothing about it
    background  nothing marks the can: the detector is taught it is background
    outside     the can lies outside the kept region (--region) grown by MARGIN: the dataset build drops it
    unused      the labeller never writes the frame (no segment, a night or transient segment, not in the proposal's
                sample, a segment too short to decide): the reason is kept, and it is never counted as background

A greyed or background can names the decision of the track that covers it (its status and the kind of its reason, the
part before the first colon), or no_track.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

from training.files import region_arg
from training.store_view.auto_label import Decision, Track
from training.store_view.auto_label_labels import FRAME_SIZE, frame_labels
from training.store_view.auto_label_write import LabelInputs, _segment_inputs
from training.store_view.bench_eval import Can, _in_region, _slices, _where, markdown, match_cans, unit_of
from training.store_view.bench_manifest import load
from training.store_view.labels import from_yolo
from training.store_view.slide_gate import _centre, _inside

STATUSES = ("labelled", "greyed", "background", "outside", "unused")
MARGIN = 40  # the dataset build keeps a label and the pixels this far outside the region

LIMITS = (
    "The 60% window clip of the dataset build is not modelled: a can the build would cut at a window's edge is still "
    "counted as it stands here.",
    "People's answers only exist for the days they cover: a can on another day is audited without them.",
    "The audit sample differs from the real one by the benchmark frames: only a benchmark frame the proposal sampled "
    "is audited, and the real run's frames are other than the benchmark's.",
)


@dataclass(frozen=True)
class Fate:
    can: Can  # found = the can has a label; named = that label's flavour
    status: str  # one of STATUSES
    reason: str | None  # unused: why; greyed, background: "<status>:<reason kind>" of the covering track, or "no_track"


def _grown(keep: tuple[int, int, int, int]) -> tuple[int, int, int, int]:
    x0, y0, x1, y1 = keep
    return x0 - MARGIN, y0 - MARGIN, x1 - x0 + 2 * MARGIN, y1 - y0 + 2 * MARGIN


def _can_of(record: dict, unit: dict, found: bool, named: str | None) -> Can:
    return Can(record["capture_id"], record["day"], record["hour"], record["episode"], record["set"], unit["sku"],
               unit["tier"], unit["visible"], (*record["tags"], *unit["tags"]), found, named)  # fmt: skip


def _blame(capture_id: str, place, tracks: list[Track], decisions: dict[str, Decision]) -> str:
    """The decision of the smallest track whose area on this frame holds the place (the first of equals)."""
    best = None
    for t in tracks:
        box = t.box_in(capture_id) or t.box
        if _inside(place, box) and (best is None or box[2] * box[3] < best[0]):
            best = (box[2] * box[3], t)
    if best is None:
        return "no_track"
    d = decisions.get(best[1].id)
    return "undecided" if d is None else f"{d.status}:{d.reason.split(':')[0]}"


def frame_fates(
    record: dict,
    lines: list[str],
    masks: list[tuple[int, int, int, int]],
    tracks: list[Track],
    decisions: dict[str, Decision],
    class_order: list[str],
    keep: tuple[int, int, int, int],
    bench_region: list[int] | None,
) -> tuple[list[Fate], Counter]:
    """One audited frame: the fate of each can of the record and the count of the labels kept on it."""
    grown = _grown(keep)
    boxes = [
        (tuple(box), 1.0, class_order[cls])
        for cls, box in from_yolo(lines, *FRAME_SIZE)
        if _inside(_centre(box), grown)
    ]
    results, extra = match_cans(boxes, [unit_of(u) for u in record["units"]])
    cans = [u for u in record["units"] if u["can"]]
    fates = []
    for unit, (found, named) in zip(cans, results, strict=True):
        place = _where(unit)
        if not _inside(place, grown):
            status, reason, found, named = "outside", None, False, None
        elif found:
            status, reason = "labelled", None
        else:
            named = None
            status = "greyed" if any(_inside(place, m) for m in masks) else "background"
            reason = _blame(record["capture_id"], place, tracks, decisions)
        fates.append(Fate(_can_of(record, unit, found, named), status, reason))
    counts: Counter = Counter()
    matched = sum(found for found, _ in results)
    off_can = sum(record["complete"] and _in_region(_centre(box), bench_region) for box in extra)
    for key, n in (
        ("on_can", matched),
        ("off_can", off_can),
        ("unverified", len(extra) - off_can),
        ("on_ignore", len(boxes) - matched - len(extra)),
    ):
        if n:
            counts[key] = n
    return fates, counts


def _unused_reason(cid: str, items: list, segments: list[dict]) -> str:
    if any(cid in item.segment.get("members", []) and _too_short(item) for item in items):
        return "too_short"
    segment = next((s for s in segments if cid in s.get("members", [])), None)
    if segment is None:
        return "no_segment"
    return "not_sampled" if segment.get("kind") == "day" else f"kind:{segment.get('kind')}"


def _too_short(item) -> bool:
    return any(d.status == "too_short" for d in item.decisions.values())


def audit(
    records: list[dict],
    inputs: LabelInputs,
    segments: list[dict],
    keep: tuple[int, int, int, int],
    bench_region: list[int] | None,
    mask_ghosts: bool,
) -> tuple[list[Fate], Counter]:
    """Every record that holds a can, in order: the fates of its cans, and the labels of the audited frames."""
    sampled = {cid: item for item in inputs.segments for cid in item.proposal["frames"]}
    fates: list[Fate] = []
    labels: Counter = Counter()
    for record in records:
        cid = record["capture_id"]
        item = sampled.get(cid)
        if item is not None and not _too_short(item):
            lines, masks = frame_labels(
                cid,
                item.proposal["tracks"],
                item.decisions,
                inputs.class_order,
                item.missed,
                judged=[row.box for row in item.judged],
                mask_ghosts=mask_ghosts,
            )
            got, counted = frame_fates(
                record, lines, masks, item.proposal["tracks"], item.decisions, inputs.class_order, keep, bench_region
            )
            fates += got
            labels += counted
        elif any(u["can"] for u in record["units"]):
            why = _unused_reason(cid, inputs.segments, segments)
            fates += [Fate(_can_of(record, u, False, None), "unused", why) for u in record["units"] if u["can"]]
    return fates, labels


def table(fates: list[Fate]) -> dict[str, dict]:
    """One row per slice of the cans ("all" first, the others in alphabetical order): the count of each status and the
    flavour of the labels. No fates give {}."""
    groups = _slices(fates, can_of=lambda f: f.can)
    rows = {}
    for name in ["all", *sorted(n for n in groups if n != "all")] if groups else []:
        group = groups[name]
        known = [f for f in group if f.status == "labelled" and f.can.sku is not None]
        rows[name] = {
            "days": len({f.can.day for f in group}),
            "episodes": len({f.can.episode for f in group}),
            "cans": len(group),
            **{status: sum(f.status == status for f in group) for status in STATUSES},
            "flavour_known": len(known),
            "flavour_right": sum(f.can.named == f.can.sku for f in known),
        }
    return rows


def blame(fates: list[Fate]) -> dict[str, dict[str, int]]:
    """For the greyed and the background cans: how many each reason covers, the largest first."""
    out: dict[str, dict[str, int]] = {}
    for status in ("greyed", "background"):
        counts = Counter(f.reason for f in fates if f.status == status)
        out[status] = dict(sorted(counts.items(), key=lambda kv: (-kv[1], str(kv[0]))))
    return out


def _count_table(title: str, counts: dict, head: str) -> str:
    lines = [f"## {title}", "", f"| {head} | cans |", "| --- | --- |"]
    lines += [f"| {key} | {n} |" for key, n in counts.items()] or ["| - | 0 |"]
    return "\n".join(lines) + "\n"


def _text(data: dict) -> str:
    parts = [
        f"# Label audit {data['name']}",
        f"bench {data['bench']['sha256']} ({data['bench']['set']}, {data['bench']['records']} records with cans), "
        f"region {data['region']}, mask_ghosts {data['mask_ghosts']}, proposals {data['proposals']}\n",
        markdown("cans by slice", data["slices"]),
    ]
    for status, counts in data["blame"].items():
        parts.append(_count_table(f"{status} cans by the covering track", counts, "decision"))
    parts.append(_count_table("unused cans by reason", data["unused"], "reason"))
    parts.append(_count_table("labels kept", data["labels"], "label"))
    parts.append("## Limits\n\n" + "\n".join(LIMITS) + "\n")
    return "\n".join(parts)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    for name in ("--proposals", "--frames", "--config", "--segments", "--truth", "--bench", "--out"):
        ap.add_argument(name, type=Path, required=True)
    ap.add_argument("--rows", type=Path, help="clean labels (clean_labels --out-rows)")
    ap.add_argument("--missed", type=Path, help="their missed points (clean_labels --out-missed)")
    ap.add_argument(
        "--review", type=Path, help="the review file of auto_label_review export --proposals on these very proposals"
    )
    ap.add_argument("--class-order", required=True, help="a,b,c,d: the model.names of the weights trained on")
    ap.add_argument("--group", default="slide")
    ap.add_argument("--mask-ghosts", action="store_true", help="grey the cans dropped as ghosts (never a labelled box)")
    ap.add_argument("--region", type=region_arg, required=True, help="x0,y0,x1,y1: the kept region")
    ap.add_argument("--name", required=True)
    ap.add_argument("--sealed", action="store_true", help="audit the sealed records instead of the dev records")
    args = ap.parse_args(argv)
    args.command = "label_audit"
    bench = load(args.bench)
    which = "sealed" if args.sealed else "dev"
    records = [r for r in bench["records"] if r["set"] == which]
    inputs = _segment_inputs(args)
    segments = json.loads(args.segments.read_text(encoding="utf-8"))
    fates, labels = audit(records, inputs, segments, args.region, bench["region"], args.mask_ghosts)
    data = {
        "name": args.name,
        "bench": {
            "sha256": hashlib.sha256(args.bench.read_bytes()).hexdigest(),
            "set": which,
            "records": sum(any(u["can"] for u in r["units"]) for r in records),
        },
        "proposals": str(args.proposals),
        "mask_ghosts": args.mask_ghosts,
        "region": list(args.region),
        "slices": table(fates),
        "blame": blame(fates),
        "unused": dict(sorted(Counter(f.reason for f in fates if f.status == "unused").items())),
        "labels": dict(labels),
    }
    stem = f"audit-{args.name}" + ("-sealed" if args.sealed else "")
    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / f"{stem}.json").write_text(json.dumps(data, indent=2), encoding="utf-8")
    (args.out / f"{stem}.md").write_text(_text(data), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
