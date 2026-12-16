"""Review frames on the Model page for the cans the auto-labeller left to people (auto-label design 5.5), and people's
decisions back as the review file that `auto_label_run labels --review` reads.

A segment the queue (`queue.json`) lists gets one review frame: the frame of the segment that shows most of its cans
to review. Its boxes are the cans a person must decide (needs_flavour, a "?" box: no flavour shown, no Right offered,
the group's flavours to pick from) and the cans already accepted, by the machine or by reuse. Those are stored with
their flavour and a Right, but with blind labels the labeller shows a look-alike can without its name and the backend
leaves out a stored Right that carries no `blind` (one given with the name shown; backend blind_labels:
serve_boxes, serve_verdicts), so a person picks the flavour of every Slide can and that answer wins over the machine's (part 4 spec 5.5: no pre-filled Right). Cans waiting on another
segment's frame and cans already masked get no box. At most REVIEW_CAP segments get a frame each run, never one that
already has a review frame (part 4 spec 5.3 step 7). The answers are read for one product group (--config, --group):
only those that teach a flavour of the group give a flavour.

    python -m training.store_view.auto_label_review push --proposals P --frames F --truth T --segments S ^
        --config C [--group slide] [--rows rows.json] [--review review.json] --camera CAM-S01-A ^
        [--analytics-bucket B] --table milk-backend-development-audits --model-version V [--out-json pushed.json]
    python -m training.store_view.auto_label_review export --config C [--group slide] ^
        (--table milk-backend-development-audits | --audits-file audits.json) --out review.json ^
        [--proposals P]

An answer is stored by segment and track id, and a track id is the order in which `propose` first met the can, so
proposals made again (another detector, another sample) number the cans differently and an answer applied by id lands
on another can. `export --proposals P` (with --audits-file) therefore puts each answer on the can of P that lies where
the person answered: the track of P whose box on the review frame overlaps the answered box by at least PLACE_IOU, the
closest pairs first, each answer and can used once; an answer with no can there is left out. The count line says how
many were placed.
"""

from __future__ import annotations

import argparse
import json
from collections import Counter
from collections.abc import Mapping
from datetime import datetime, timedelta, timezone
from pathlib import Path

from training.store_view.auto_label import FAR, Decision
from training.store_view.clean_labels import (
    LabelRow,
    answer_kind,
    group_classes,
    group_rows,
    load_rows,
    look_alikes_of,
)
from training.store_view.proposers import _iou

STORE_ID = "DEMO-S01"
REGION_NAME = "ap-southeast-1"
ICT = timezone(timedelta(hours=7))
REVIEW_CAP = 5  # review frames at most per run (self-labelling spec 5.5)
PLACE_IOU = 0.5  # an answer goes to the can whose box on the review frame overlaps the answered box at least this much


def audit_id(camera: str, segment: str) -> str:
    return f"REV-{camera}-{segment}"


def group_of(config: Path, group: str) -> tuple[frozenset[str], frozenset[str]]:
    """The classes and the look-alikes of a camera config's product group; an error when the group has no classes."""
    cfg = json.loads(Path(config).read_text(encoding="utf-8"))
    classes = group_classes(cfg, group)
    if not classes:
        raise ValueError(f"{config}: group {group!r} has no classes")
    return classes, look_alikes_of(cfg, group)


def group_choices(config: Path, group: str) -> list[str]:
    """The flavours a "?" box of the group offers, in the camera config's order; none when the group has no
    look-alikes (one class: nothing to pick between)."""
    cfg = json.loads(Path(config).read_text(encoding="utf-8"))
    return sorted(look_alikes_of(cfg, group), key=list(cfg["groups"][group]["classes"]).index)


def group_review(review: dict, classes: frozenset[str]) -> dict:
    """A review file read for one product group: an answer naming a flavour outside its classes is out of scope."""
    out = {}
    for seg, entry in review.items():
        tracks = {
            tid: {"verdict": "out_of_scope"} if v.get("verdict") == "sku" and v.get("sku") not in classes else v
            for tid, v in (entry.get("tracks") or {}).items()
        }
        out[seg] = {**entry, "tracks": tracks}
    return out


def group_inputs(
    config: Path, group: str, rows: Path | None, review: Path | None
) -> tuple[frozenset[str], list[LabelRow], dict]:
    """People's files read for one product group: the group's classes, the clean rows (clean_labels --out-rows) with
    another product's flavour left out, and the review file with an answer naming one out of scope. The queue, labels
    and gate1 commands and push all read them here, so no command meets a flavour the group does not have."""
    classes, _ = group_of(config, group)
    clean = group_rows(load_rows(rows), classes) if rows else []
    answers = json.loads(Path(review).read_text(encoding="utf-8")) if review else {}
    return classes, clean, group_review(answers, classes)


def reviewed_segments(audits: list[dict]) -> set[str]:
    """The segments that already have a review frame: a REV- audit, pending or done."""
    return {a["segment_id"] for a in audits if str(a.get("audit_id", "")).startswith("REV-") and a.get("segment_id")}


def far_counts(proposals: list[dict], new_frames: dict[str, list[str]]) -> dict[str, int]:
    """For each segment of the queue, how many of its cans the machine itself judged far from every known flavour.
    Counted from the proposals' own decisions: queue may since have changed a can's reason to reuse_conflict."""
    out: dict[str, int] = {}
    for p in proposals:
        queued = set(new_frames.get(p["segment"], ()))
        n = sum(1 for t, d in p["decisions"].items() if t in queued and d.reason == FAR)
        if n:
            out[p["segment"]] = n
    return out


def cap_queue(
    new_frames: dict[str, list[str]],
    limit: int,
    skip: set[str] = frozenset(),
    far: dict[str, int] | None = None,
) -> dict[str, list[str]]:
    """The segments of the queue that get a review frame this run: never one in skip, at most limit of them. Those
    with far cans come first, the most far cans first, then those with the most cans to decide, ties by segment id.
    The cans of the others stay undecided, so the labels mask them; they are not asked."""
    far = far or {}
    ranked = sorted(
        (seg for seg in new_frames if seg not in skip), key=lambda seg: (-far.get(seg, 0), -len(new_frames[seg]), seg)
    )
    kept = set(ranked[: max(limit, 0)])
    return {seg: tracks for seg, tracks in new_frames.items() if seg in kept}


def pick_frame(proposal: dict, track_ids: list[str]) -> str:
    """The frame of the segment that shows the most of these cans; on a tie the one nearest the segment's middle."""
    frames = proposal["frames"]
    wanted = [t for t in proposal["tracks"] if t.id in set(track_ids)]
    middle = (len(frames) - 1) / 2

    def rank(i: int) -> tuple[int, float, int]:
        return -sum(1 for t in wanted if frames[i] in t.seen), abs(i - middle), i

    return frames[min(range(len(frames)), key=rank)]


def review_boxes(
    proposal: dict,
    decisions: dict[str, Decision],
    track_ids: list[str],
    frame: str,
    look_alikes: list[str] = (),
    looks: Mapping[str, str] | None = None,
) -> tuple[list[dict], list[dict]]:
    """The boxes of the review frame and the stored verdicts (a Right on each accepted can; the labeller does not show
    it on a look-alike can, see the module text). A "?" box carries `look_alikes`, the flavours to pick from: the
    backend finds a "?" box's choices from the names it was drawn with, and a review box has none (R65). `looks` maps
    a track id to the look (look_text) of its box in this frame; a box whose track is in it carries `look`, the rest
    (and every box when `looks` is None) have no such key."""
    boxes: list[dict] = []
    verdicts: list[dict] = []
    for t in proposal["tracks"]:
        own = t.box_in(frame)
        if own is None:
            continue
        box = [int(round(v)) for v in own]
        d = decisions.get(t.id)
        if t.id in track_ids:
            asked = {"box_id": len(boxes) + 1, "track_id": t.id, "sku_id": None, "conf": 0.0, "box": box}
            asked["needs_flavour"] = True
            if look_alikes:
                asked["look_alikes"] = list(look_alikes)
            if looks and t.id in looks:
                asked["look"] = looks[t.id]
            boxes.append(asked)
        elif d is not None and d.status == "accept":
            boxes.append({"box_id": len(boxes) + 1, "track_id": t.id, "sku_id": d.sku, "conf": 1.0, "box": box})
            if looks and t.id in looks:
                boxes[-1]["look"] = looks[t.id]
            verdicts.append({"box_id": len(boxes), "verdict": "correct"})
    return boxes, verdicts


def review_item(
    proposal: dict,
    decisions: dict[str, Decision],
    track_ids: list[str],
    camera: str,
    manifest_row: dict,
    image_key: str,
    model_version: str,
    look_alikes: list[str] = (),
    looks: Mapping[str, str] | None = None,
) -> dict:
    """The pending audit row of one segment's review frame, shaped like the ingest's sampled frames."""
    boxes, verdicts = review_boxes(proposal, decisions, track_ids, manifest_row["capture_id"], look_alikes, looks)
    return {
        "store_id": STORE_ID,
        "audit_id": audit_id(camera, proposal["segment"]),
        "purpose": "review",
        "segment_id": proposal["segment"],
        "camera_id": camera,
        "capture_id": manifest_row["capture_id"],
        "capture_timestamp": manifest_row["capture_timestamp"],
        "image_key": image_key,
        "model_version": model_version,
        "pipeline": "auto-label",
        "display_visible": True,
        "status": "pending",
        "sampled_at": datetime.now(ICT).isoformat(timespec="seconds"),
        "ai_boxes_json": json.dumps(boxes, separators=(",", ":")),
        "verdicts_json": json.dumps(verdicts, separators=(",", ":")),
        "missed_json": "[]",
    }


def review_file(audits: list[dict], classes: frozenset[str], look_alikes: frozenset[str]) -> dict:
    """People's decisions on the done review frames of one product group, by segment and can (auto_label_labels'
    review file). A Right or Wrong SKU is read by the clean-label rules (clean_labels.answer_kind, the group's
    look-alikes): an answer that teaches a flavour gives it when it is one of the group's classes and out of scope
    otherwise (a TH pack named on a Slide can: masked, never taught); a Right given while the name was shown only marks
    a can, so it gives nothing and the machine's decision stays. Not our SKU and Out of scope stay as they are. Missed
    points become [x, y]; each segment also names its review frame's audit and who labelled it. Other audits, and
    review frames not done, are left out."""
    out: dict = {}
    for a in audits:
        if not str(a.get("audit_id", "")).startswith("REV-") or a.get("status") != "done":
            continue
        boxes = {b["box_id"]: b for b in json.loads(a.get("ai_boxes_json") or "[]")}
        tracks = {}
        for v in json.loads(a.get("verdicts_json") or "[]"):
            b = boxes.get(v.get("box_id"))
            if b is None or not b.get("track_id"):
                continue
            verdict = v.get("verdict")
            if verdict in ("not_product", "out_of_scope"):
                tracks[b["track_id"]] = {"verdict": verdict}
                continue
            kind, sku = answer_kind(v, b, look_alikes)
            if kind == "flavour":
                tracks[b["track_id"]] = (
                    {"verdict": "sku", "sku": sku} if sku in classes else {"verdict": "out_of_scope"}
                )
        missed = [[m["x"], m["y"]] for m in json.loads(a.get("missed_json") or "[]")]
        out[a["segment_id"]] = {
            "tracks": tracks,
            "missed": missed,
            "audit_id": a["audit_id"],
            "labeled_by": a.get("labeled_by", ""),
        }
    return out


def placed(review: dict, audits: list[dict], proposals: list[dict]) -> tuple[dict, Counter]:
    """The review file with every answer given to the can of `proposals` that lies where the person answered (track
    ids do not survive proposals made again), and the counts: placed (the answer found its can), unplaced (the
    segment has a proposal but no can lies there, or the audit has no box or no frame for the answer) and no_proposal
    (every answer of a segment without a proposal). The answered box is the audit's box of that track id, the frame
    the audit's capture_id; a can lies there when its box on that frame (else its usual box) has an IoU of at least
    PLACE_IOU with it. Pairs are taken from the highest IoU down (ties: the answer's order, then the can's), each
    answer and can once. An answer that is not placed is left out, never kept under its old id."""
    by_audit = {a.get("audit_id"): a for a in audits}
    by_segment = {p["segment"]: p for p in proposals}
    counts: Counter = Counter()
    out: dict = {}
    for segment, entry in review.items():
        proposal = by_segment.get(segment)
        answers = list(entry["tracks"].items())
        if proposal is None:
            counts["no_proposal"] += len(answers)
            out[segment] = {**entry, "tracks": {}}
            continue
        audit = by_audit.get(entry.get("audit_id")) or {}
        frame = audit.get("capture_id")
        boxes = {b.get("track_id"): b.get("box") for b in json.loads(audit.get("ai_boxes_json") or "[]")}
        pairs = []
        for i, (track_id, _) in enumerate(answers):
            box = boxes.get(track_id)
            if not box or not frame:
                continue
            for j, t in enumerate(proposal["tracks"]):
                iou = _iou(box, t.box_in(frame) or t.box)
                if iou >= PLACE_IOU:
                    pairs.append((-iou, i, j))
        taken: dict[int, int] = {}
        used: set[int] = set()
        for _, i, j in sorted(pairs):
            if i not in taken and j not in used:
                taken[i] = j
                used.add(j)
        tracks = {}
        for i, (_, answer) in enumerate(answers):
            if i in taken:
                tracks[proposal["tracks"][taken[i]].id] = answer
                counts["placed"] += 1
            else:
                counts["unplaced"] += 1
        out[segment] = {**entry, "tracks": tracks}
    return out, counts


def _manifest(frames_dir: Path) -> dict[str, dict]:
    path = frames_dir / "manifest.jsonl"
    rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
    return {r["capture_id"]: r for r in rows}


COPY_FALLBACK = ("404", "NoSuchKey", "403", "AccessDenied")  # S3 says 403 for a missing key without s3:ListBucket


def _put_frame(s3, row: dict, frames_dir: Path, bucket: str, key: str) -> bool:
    """The review frame into the analytics bucket: copied from where the manifest says it is, else, once the hub has
    dropped it (it keeps frames 30 days), the copy harvest kept (`path` in the camera folder: the same bytes). S3
    answers that copy 404, or 403 when the caller may not list the hub bucket (R68). False when neither exists; any
    other error of the copy is raised, and so is a refused upload of the harvested copy."""
    from botocore.exceptions import ClientError

    try:
        s3.copy_object(Bucket=bucket, Key=key, CopySource={"Bucket": row["bucket"], "Key": row["image_key"]})
        return True
    except ClientError as exc:
        if exc.response.get("Error", {}).get("Code") not in COPY_FALLBACK:
            raise
    kept = Path(frames_dir) / row["path"] if row.get("path") else None
    if kept is None or not kept.is_file():
        return False
    with open(kept, "rb") as body:
        s3.put_object(Bucket=bucket, Key=key, Body=body, ContentType="image/jpeg")
    return True


def frame_looks(proposal: dict, frame: str, picture: Path) -> dict[str, str]:
    """The look of every track the frame shows, by track id, cut from the frame's picture; {} when the picture is not
    on disk or cannot be read. A box under 4 px on a side has no look."""
    import cv2

    from training.store_view.slide_gallery import crop_of, look_text

    image = cv2.imread(str(picture)) if Path(picture).is_file() else None
    if image is None:
        return {}
    out: dict[str, str] = {}
    for t in proposal["tracks"]:
        own = t.box_in(frame)
        crop = crop_of(image, own) if own is not None else None
        if crop is not None:
            out[t.id] = look_text(crop)
    return out


def push(
    proposals_dir: Path,
    queue_json: Path,
    frames_dir: Path,
    truth: Path,
    segments: Path,
    rows: Path | None,
    review: Path | None,
    config: Path,
    group: str,
    camera: str,
    analytics_bucket: str,
    table_name: str,
    model_version: str,
    s3,
    ddb,
) -> dict[str, list[str]]:
    """One pending review frame per segment of queue.json: the decisions are those the queue command computes, from the
    same files read the same way (group_inputs, then auto_label_run.reuse_precedents: the clean rows, the train-side
    truth and the review file), so the boxes agree with queue.json; the frame is copied from the hub bucket to the
    analytics bucket like a sampled frame, or uploaded from the harvested copy once the hub dropped it (_put_frame). An
    audit that already exists, pending or done, is left alone. Returns {"created": the audit ids created now,
    "audits": the review audit of every segment of queue.json, created now or before, "skipped": the segments whose
    frame is neither in the hub nor on disk, which get no review frame (their cans stay undecided, so the labels mask
    them)}: a push run again after a restart creates nothing and still names the run's review frames."""
    from botocore.exceptions import ClientError

    from training.store_view.auto_label_files import load_proposals
    from training.store_view.auto_label_reuse import REUSE_MIN_SIM, queue
    from training.store_view.auto_label_write import reuse_precedents
    from training.store_view.dataset import read_scoring_frames

    props = {p["segment"]: p for p in load_proposals(proposals_dir)}
    _, clean, answered = group_inputs(config, group, rows, review)
    listed = list(props.values())
    decided = queue(listed, reuse_precedents(truth, segments, frames_dir, clean, listed, answered), REUSE_MIN_SIM)
    manifest, scoring = _manifest(frames_dir), read_scoring_frames(frames_dir)
    choices = group_choices(config, group)
    table = ddb.Table(table_name)
    created, audits, skipped = [], [], []
    for seg, track_ids in json.loads(Path(queue_json).read_text(encoding="utf-8")).items():
        frame = pick_frame(props[seg], track_ids)
        if frame in scoring:
            raise ValueError(f"{seg}: {frame} is a scoring frame (AUD) and can never be a review frame")
        row = manifest[frame]
        key = f"audits/frames/{camera}/{row['capture_timestamp'][:10]}/{row['image_key'].rsplit('/', 1)[-1]}"
        if not _put_frame(s3, row, frames_dir, analytics_bucket, key):
            skipped.append(seg)
            continue
        picture = Path(frames_dir) / row["path"] if row.get("path") else Path("")
        looks = frame_looks(props[seg], frame, picture)
        item = review_item(
            props[seg], decided.decisions[seg], track_ids, camera, row, key, model_version, choices, looks
        )
        try:
            table.put_item(Item=item, ConditionExpression="attribute_not_exists(audit_id)")
            created.append(item["audit_id"])
        except ClientError as exc:
            if exc.response.get("Error", {}).get("Code") != "ConditionalCheckFailedException":
                raise
        audits.append(item["audit_id"])
    return {"created": created, "audits": audits, "skipped": skipped}


def export(table_name: str, ddb, classes: frozenset[str], look_alikes: frozenset[str]) -> dict:
    """The review file of one product group from every review frame of the audits table (only done ones give
    decisions)."""
    from boto3.dynamodb.conditions import Attr

    table = ddb.Table(table_name)
    kw = {"FilterExpression": Attr("audit_id").begins_with("REV-")}
    resp = table.scan(**kw)
    items = list(resp["Items"])
    while "LastEvaluatedKey" in resp:
        resp = table.scan(ExclusiveStartKey=resp["LastEvaluatedKey"], **kw)
        items += resp["Items"]
    return review_file(items, classes, look_alikes)


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="command", required=True)
    p = sub.add_parser("push")
    for name in ("--proposals", "--frames", "--truth", "--segments"):
        p.add_argument(name, type=Path, required=True)
    p.add_argument("--queue", type=Path, help="default: <proposals>/queue.json")
    p.add_argument("--rows", type=Path, help="clean labels (clean_labels --out-rows)")
    p.add_argument("--review", type=Path, help="the review file of the frames already answered (export)")
    for name in ("--camera", "--table", "--model-version"):
        p.add_argument(name, required=True)
    p.add_argument("--analytics-bucket", help="default: harvest.analytics_bucket")
    p.add_argument("--out-json", type=Path, help="writes the created and existing review audits and the time")
    e = sub.add_parser("export")
    source = e.add_mutually_exclusive_group(required=True)
    source.add_argument("--table")
    source.add_argument("--audits-file", type=Path, help="an audits export (a JSON list), read instead of DynamoDB")
    e.add_argument("--out", type=Path, required=True)
    e.add_argument("--proposals", type=Path, help="put each answer on the can of these proposals where it was given")
    for command in (p, e):
        command.add_argument("--config", type=Path, required=True, help="the camera config: the group's classes")
        command.add_argument("--group", default="slide")
    args = ap.parse_args(argv)
    if args.command == "export":
        if args.proposals and not args.audits_file:
            raise SystemExit("export: --proposals needs --audits-file")
        if args.proposals and not any(args.proposals.glob("seg-*.json")):  # every answer would lose its can
            raise SystemExit(f"export: no proposals in {args.proposals}")
        classes, look_alikes = group_of(args.config, args.group)
        counts = None
        if args.audits_file:
            audits = json.loads(args.audits_file.read_text(encoding="utf-8"))
            decisions = review_file(audits, classes, look_alikes)
            if args.proposals:
                from training.store_view.auto_label_files import load_proposals

                decisions, counts = placed(decisions, audits, load_proposals(args.proposals))
        else:
            import boto3

            decisions = export(args.table, boto3.resource("dynamodb", region_name=REGION_NAME), classes, look_alikes)
        args.out.write_text(json.dumps(decisions, indent=1), encoding="utf-8")
        print(f"{len(decisions)} done review frames -> {args.out}")
        if counts is not None:
            line = (
                f"{counts['placed']} placed, {counts['unplaced']} unplaced, {counts['no_proposal']} without a proposal"
            )
            print(f"answers placed on {args.proposals}: {line}")
        return
    import boto3

    from training.store_view.harvest import analytics_bucket

    pushed = push(
        args.proposals,
        args.queue or args.proposals / "queue.json",
        args.frames,
        args.truth,
        args.segments,
        args.rows,
        args.review,
        args.config,
        args.group,
        args.camera,
        args.analytics_bucket or analytics_bucket(boto3.Session(region_name=REGION_NAME)),
        args.table,
        args.model_version,
        boto3.client("s3", region_name=REGION_NAME),
        boto3.resource("dynamodb", region_name=REGION_NAME),
    )
    record = {**pushed, "at": datetime.now(ICT).isoformat(timespec="seconds")}
    if args.out_json:
        args.out_json.write_text(json.dumps(record, indent=1), encoding="utf-8")
    print(json.dumps(record))


if __name__ == "__main__":
    main()
