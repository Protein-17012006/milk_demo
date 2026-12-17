"""People's decisions on the auto-labeller's cans, and the labels written from them (auto-label design 5.5-5.6).

The review file (written by the Model page's Review frames, part 2) holds, per segment, a verdict for each track a
person looked at, the points of cans the machine missed, and the review frame's audit and who labelled it:

    {"<segment id>": {"tracks": {"<track id>": {"verdict": "sku", "sku": "original145"}}, "missed": [[x, y]],
                      "audit_id": "REV-<camera>-<segment id>", "labeled_by": "<email>"}}

verdict "sku" names the flavour, "not_product" drops the box, "out_of_scope" leaves the can unlabelled (status
"masked"). A can the labels do not name must never look like background to the detector, so it is painted grey (127)
on the copy of the frame: cans still under review, out of scope, hidden in that very frame, and the missed points:
those of the segment's review frame and those people marked on its training and comparison frames (part 4, Task 5).
A box a person judged as a can on one of the segment's training or comparison frames is grey too, like a missed
point, on every frame written of the segment where no track labels or masks it; where a can the machine accepted
stands there, the person's answer wins (people_over_machine). Grey never covers a can the labels name: each grey area
is cut around every pixel a box with a YOLO line on that frame touches (until 17/12/2026 only a ghost's was, and 7% of
the boxes taught were mostly grey). YOLO class numbers follow the class order of the weights the labels will train
(model.names), not the camera config.
"""

from __future__ import annotations

import math
from collections import Counter
from pathlib import Path

from training.store_view.auto_label import Decision, Track
from training.store_view.clean_labels import LabelRow, MissedPoint
from training.store_view.holdout_days import capture_held_out
from training.store_view.labels import to_yolo

FRAME_SIZE = (2560, 1440)
GREY = 127
GHOST_REASON = "ghost"  # the reason of auto_label.decide's drop of a can seen too seldom
LABELLED_FRAMES = ("TRN-", "CMP-")  # frames people labelled in full; a review frame's answers come in the review file


def apply_review(decisions: dict[str, Decision], review: dict) -> dict[str, Decision]:
    out = dict(decisions)
    for tid, v in (review or {}).get("tracks", {}).items():
        verdict = v.get("verdict")
        if verdict == "sku":
            out[tid] = Decision("accept", v["sku"], "human")
        elif verdict == "not_product":
            out[tid] = Decision("drop", None, "human_not_product")
        elif verdict == "out_of_scope":
            out[tid] = Decision("masked", None, "out_of_scope")
    return out


def _int_box(box) -> tuple[int, int, int, int]:
    return tuple(int(round(v)) for v in box)


def _outer_box(box) -> tuple[int, int, int, int]:
    """The whole pixels a box (x, y, w, h) touches, as (x, y, w, h): its edges rounded outward."""
    x0, y0 = math.floor(box[0]), math.floor(box[1])
    return x0, y0, math.ceil(box[0] + box[2]) - x0, math.ceil(box[1] + box[3]) - y0


def frame_labels(
    capture_id: str,
    tracks: list[Track],
    decisions: dict[str, Decision],
    class_order: list[str],
    missed: list[list[float]],
    mask_radius: int = 40,
    size: tuple[int, int] = FRAME_SIZE,
    judged=(),
    mask_ghosts: bool = False,
) -> tuple[list[str], list[tuple[int, int, int, int]]]:
    """YOLO lines (class number = the flavour's place in class_order) and grey areas (x, y, w, h) of one frame. judged
    are the boxes people judged as a can on the segment's training and comparison frames: one whose centre lies in no
    box of a track labelled or masked on this frame is painted grey too, so a can a person saw never becomes
    background. With mask_ghosts, a can dropped as a ghost is grey too (spec 5.4), at its box where the machine saw it
    on this frame, else at its median box. Cans dropped for another reason stay background. Every grey area is cut
    around each box that has a YOLO line here: grey never covers a labelled can."""
    return _frame(capture_id, tracks, decisions, class_order, missed, mask_radius, size, judged, mask_ghosts)[:2]


def _frame(capture_id, tracks, decisions, class_order, missed, mask_radius, size, judged, mask_ghosts):
    """frame_labels, with the boxes that got a YOLO line as a third item: (x, y, w, h), every whole pixel the box
    touches (edges rounded outward)."""
    lines: list[str] = []
    labelled: list[tuple[int, int, int, int]] = []
    grey: list[tuple[int, int, int, int]] = []
    for t in tracks:
        d = decisions.get(t.id)
        if d is None or d.status == "drop":
            continue
        own = t.box_in(capture_id)
        if d.status == "accept":
            if d.sku not in class_order:
                raise ValueError(f"{t.id}: flavour {d.sku!r} is not in the class order {class_order}")
            if own is not None:
                lines += to_yolo([list(own)], *size, cls=class_order.index(d.sku))
                labelled.append(_outer_box(own))
                continue
        grey.append(_int_box(own if own is not None else t.box))
    for x, y in missed:
        grey.append((int(round(x)) - mask_radius, int(round(y)) - mask_radius, 2 * mask_radius, 2 * mask_radius))
    covering = covering_boxes(capture_id, tracks, decisions)
    grey += [_int_box(box) for box in judged if uncovered(box, covering)]
    if mask_ghosts:
        grey += [ghost_area(t, capture_id) for t in tracks if is_ghost(decisions.get(t.id))]
    return lines, [piece for area in grey for piece in cut_out(area, labelled)], labelled


def _pixels(box) -> tuple[slice, slice]:
    """The rows and columns of an image that a box (x, y, w, h) covers, cut at the image's top and left edges."""
    x, y, w, h = box
    return slice(max(y, 0), max(y + h, 0)), slice(max(x, 0), max(x + w, 0))


def is_ghost(d: Decision | None) -> bool:
    return d is not None and d.status == "drop" and d.reason == GHOST_REASON


def ghost_area(t: Track, capture_id: str) -> tuple[int, int, int, int]:
    """Where a ghost can is greyed on a frame: its box there if the machine saw it, else its median box."""
    own = t.box_in(capture_id)
    return _int_box(own if own is not None else t.box)


def cut_out(area: tuple[int, int, int, int], holes: list[tuple[int, int, int, int]]) -> list[tuple[int, int, int, int]]:
    """The part of area (x, y, w, h) outside every hole, as rectangles that do not overlap."""
    pieces = [area]
    for hx, hy, hw, hh in holes:
        rest = []
        for x, y, w, h in pieces:
            ix0, iy0, ix1, iy1 = max(x, hx), max(y, hy), min(x + w, hx + hw), min(y + h, hy + hh)
            if ix0 >= ix1 or iy0 >= iy1:
                rest.append((x, y, w, h))
                continue
            rest += [
                (x, y, w, iy0 - y),  # above the hole
                (x, iy1, w, y + h - iy1),  # below it
                (x, iy0, ix0 - x, iy1 - iy0),  # left of it
                (ix1, iy0, x + w - ix1, iy1 - iy0),  # right of it
            ]
        pieces = [r for r in rest if r[2] > 0 and r[3] > 0]
    return pieces


def grey_share(masks: list[tuple[int, int, int, int]], region: tuple[int, int, int, int]) -> float:
    """The share of region (x0, y0, x1, y1) that the union of the grey areas (x, y, w, h) covers."""
    import numpy as np

    x0, y0, x1, y1 = region
    grid = np.zeros((max(y1 - y0, 0), max(x1 - x0, 0)), bool)
    if not grid.size:
        return 0.0
    for x, y, w, h in masks:
        grid[max(y - y0, 0) : max(y + h - y0, 0), max(x - x0, 0) : max(x + w - x0, 0)] = True
    return float(grid.mean())


def mask_report(
    capture_ids: list[str],
    tracks: list[Track],
    decisions: dict[str, Decision],
    class_order: list[str],
    missed: list[list[float]],
    region: tuple[int, int, int, int],
    judged=(),
) -> dict:
    """What greying the ghosts would do to these frames (spec 5.4), measured before the switch is turned on: ghosts
    (cans dropped as ghosts), before and after (the grey share of region on each frame without and with mask_ghosts)
    and overlaps (pairs of a frame and a ghost whose area touches a box with a YOLO line on that frame)."""
    before, after, overlaps = [], [], 0
    ghosts = [t for t in tracks if is_ghost(decisions.get(t.id))]
    for cid in capture_ids:
        before.append(grey_share(frame_labels(cid, tracks, decisions, class_order, missed, judged=judged)[1], region))
        masks_after = frame_labels(cid, tracks, decisions, class_order, missed, judged=judged, mask_ghosts=True)[1]
        after.append(grey_share(masks_after, region))
        labelled = [t.box_in(cid) for t in tracks if (d := decisions.get(t.id)) and d.status == "accept"]
        for g in ghosts:
            gx, gy, gw, gh = ghost_area(g, cid)
            overlaps += any(
                b is not None and gx < b[0] + b[2] and b[0] < gx + gw and gy < b[1] + b[3] and b[1] < gy + gh
                for b in labelled
            )
    return {"ghosts": len(ghosts), "before": before, "after": after, "overlaps": overlaps}


def covering_boxes(capture_id: str, tracks: list[Track], decisions: dict[str, Decision]) -> list[tuple]:
    """The box of each track labelled or masked on this frame (frame_labels): an accepted can seen here by its own
    box, any other can by the grey area painted for it. A dropped can covers nothing."""
    out = []
    for t in tracks:
        d = decisions.get(t.id)
        if d is None or d.status == "drop":
            continue
        own = t.box_in(capture_id)
        out.append(own if d.status == "accept" and own is not None else _int_box(own if own is not None else t.box))
    return out


def uncovered(box, covering: list[tuple]) -> bool:
    """Whether a judged box's centre lies in none of the covering boxes: then it is painted grey."""
    return not any(_holds(c, box) for c in covering)


def painted_judged(judged: list[LabelRow], frames: list[str], tracks: list[Track], decisions) -> list[LabelRow]:
    """The judged boxes (segment_judged) painted grey on at least one of these frames, the frames written of their
    segment: those answers went into a mask of the training set (spec 5.10)."""
    covers = [covering_boxes(cid, tracks, decisions) for cid in frames]
    return [row for row in judged if any(uncovered(row.box, covering) for covering in covers)]


def _holds(outer, box) -> bool:
    """Whether the centre of box lies in outer (both x, y, w, h)."""
    cx, cy = box[0] + box[2] / 2, box[1] + box[3] / 2
    return outer[0] <= cx <= outer[0] + outer[2] and outer[1] <= cy <= outer[1] + outer[3]


MACHINE_ACCEPT = "agree"  # the reason of auto_label.decide's accept; people's accepts say "human" or "reused:..."
PERSON = "person"


def people_over_machine(
    tracks: list[Track], decisions: dict[str, Decision], judged: list[LabelRow], class_order: list[str]
) -> tuple[dict[str, Decision], dict[str, list[LabelRow]]]:
    """A person's answer on the segment's training and comparison frames (judged, segment_judged) wins over a can the
    machine accepted at that box (R62): a clean flavour other than the machine's labels it, a mask masks it, on every
    frame written of the segment. The answers whose box centre lies in one can (its own box on the answer's frame,
    else its median box) are read together: one clean flavour outweighs masks, two different flavours mask the can.
    Decisions people made (review answers, reused ones) stay as they are. Returns the decisions with those cans
    changed, and the answers that changed each can."""
    out = dict(decisions)
    changed: dict[str, list[LabelRow]] = {}
    for t in tracks:
        d = decisions.get(t.id)
        if d is None or d.status != "accept" or d.reason != MACHINE_ACCEPT:
            continue
        said = [r for r in judged if _holds(t.box_in(r.capture_id) or t.box, r.box)]
        flavours = {r.sku for r in said if r.kind == "flavour"}
        if not said or flavours == {d.sku}:
            continue
        sku = next(iter(flavours)) if len(flavours) == 1 else None
        out[t.id] = Decision("accept", sku, PERSON) if sku in class_order else Decision("masked", None, PERSON)
        changed[t.id] = said
    return out, changed


def write_segment(
    segment: dict,
    frames: list[str],
    paths: dict[str, Path],
    tracks: list[Track],
    decisions: dict[str, Decision],
    class_order: list[str],
    missed: list[list[float]],
    out: Path,
    never: set[str] = frozenset(),
    mask_radius: int = 40,
    judged=(),
    mask_ghosts: bool = False,
) -> Counter:
    """A grey-masked copy and a YOLO label file for each frame of a training segment; never a scoring frame, nothing
    from a held-out segment, nothing from a segment too short to decide. judged are the boxes people judged as a can on
    the segment's training and comparison frames (segment_judged): like the missed points, each is checked on every
    frame written (see frame_labels). mask_ghosts greys the cans dropped as ghosts too. labelled_on_grey counts the
    labelled boxes that hold a grey pixel once painted: frame_labels makes it 0, and the labels command stops if not."""
    import cv2
    import numpy as np

    counts: Counter = Counter()
    if segment.get("split") != "train":
        counts["skipped_holdout"] += len(frames)
        return counts
    if any(d.status == "too_short" for d in decisions.values()):
        counts["skipped_too_short"] += len(frames)
        return counts
    for cid in frames:
        if cid in never:
            counts["skipped_scoring"] += 1
            continue
        if cid not in paths:
            counts["skipped_missing"] += 1
            continue
        image = cv2.imread(str(paths[cid]))
        if image is None:
            counts["skipped_unreadable"] += 1
            continue
        size = (image.shape[1], image.shape[0])
        lines, masks, labelled = _frame(
            cid, tracks, decisions, class_order, missed, mask_radius, size, judged, mask_ghosts
        )
        painted = np.zeros(image.shape[:2], bool)
        for box in masks:
            image[_pixels(box)] = GREY
            painted[_pixels(box)] = True
        counts["labelled_on_grey"] += sum(bool(painted[_pixels(box)].any()) for box in labelled)
        (out / "images").mkdir(parents=True, exist_ok=True)
        (out / "labels").mkdir(parents=True, exist_ok=True)
        cv2.imwrite(str(out / "images" / f"{cid}.jpg"), image, [cv2.IMWRITE_JPEG_QUALITY, 95])
        (out / "labels" / f"{cid}.txt").write_text("".join(f"{line}\n" for line in lines), encoding="utf-8")
        counts["written"] += 1
    return counts


def segment_missed(points: list[MissedPoint], members, never: set[str] = frozenset()) -> list[MissedPoint]:
    """The missed points people marked on the training and comparison frames of a segment (its members): the
    arrangement holds for the whole segment, so each is masked on every frame written of it. Never a point of a
    scoring frame or of a held-out capture (capture_held_out: placed by the capture id when its timestamp is lost)."""
    own = set(members)
    return [
        m
        for m in points
        if m.audit_id.startswith(LABELLED_FRAMES)
        and m.capture_id in own
        and m.capture_id not in never
        and not capture_held_out(m.capture_id, m.capture_timestamp)
    ]


def segment_judged(rows: list[LabelRow], members, never: set[str] = frozenset()) -> list[LabelRow]:
    """The boxes people judged as a can (flavour and mask rows) on the training and comparison frames of a segment (its
    members), checked on every frame written of it like the missed points. Never a box of a scoring frame or of a
    held-out capture (capture_held_out, as segment_missed)."""
    own = set(members)
    return [
        r
        for r in rows
        if r.audit_id.startswith(LABELLED_FRAMES)
        and r.kind in ("flavour", "mask")
        and r.capture_id in own
        and r.capture_id not in never
        and not capture_held_out(r.capture_id, r.capture_timestamp)
    ]


def used_audits(
    links: list[tuple[str, str, str, str]],
    rows: list[LabelRow],
    points: list[MissedPoint],
    review: dict,
    written: dict[str, list[str]],
    masked: dict[str, list[MissedPoint | LabelRow]],
) -> dict[str, str]:
    """{audit_id: labeled_by} of the frames people labelled whose answers reached the labels written (part 4, Task 5),
    counting only segments that wrote a frame: the training frame each reused decision came from (a link from
    "trn:<capture>@x,y", the clean row it was made of), the review frame of each segment whose review entry was applied
    there or reused there ("review:<track id>"), every training or comparison frame written as a training image, and
    the frame of every missed point masked and of every judged box painted grey. The truth is not an audit, so it
    never appears.

    links come from the queue (segment, track, source, label); written maps each segment to its frames written; masked
    maps each segment to the missed points masked on it (segment_missed), the judged boxes painted on its frames
    written (painted_judged) and the answers that took the place of the machine's decision (people_over_machine)."""
    shaped = {seg for seg, frames in written.items() if frames}
    made_of: dict[str, list[LabelRow]] = {}
    for r in rows:
        if r.kind in ("flavour", "background"):  # the rows precedents are made of
            made_of.setdefault(f"trn:{r.capture_id}@{r.box[0]},{r.box[1]}", []).append(r)
    owner = {tid: seg for seg, entry in review.items() for tid in entry.get("tracks", {})}
    out: dict[str, str] = {}

    def review_frame(seg: str | None) -> None:
        entry = review.get(seg) or {}
        if entry.get("audit_id"):
            out[entry["audit_id"]] = entry.get("labeled_by", "")

    for seg, _, source, _ in links:
        if seg not in shaped:
            continue
        for r in made_of.get(source, []):
            out[r.audit_id] = r.labeled_by
        if source.startswith("review:"):
            review_frame(owner.get(source.removeprefix("review:")))
    for seg in shaped:
        review_frame(seg)
        for m in masked.get(seg, []):
            out[m.audit_id] = m.labeled_by
    images = {cid for seg in shaped for cid in written[seg]}
    for a in (*rows, *points):
        if a.capture_id in images and a.audit_id.startswith(LABELLED_FRAMES):
            out[a.audit_id] = a.labeled_by
    return out
