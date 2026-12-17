"""The auto-labeller's core (auto-label design 5.3-5.4): the boxes of a segment gathered into cans, and the decision
for each can. Pure functions; models and files live in auto_label_run.py.

Within a day segment the arrangement does not change, so a can stands in one place: its boxes from both sources and
every frame are gathered by position into a Track. A box joins the track it overlaps best when they are the same can:
IoU >= 0.5, or the smaller box lies (80% of it) inside the larger, as a body-only box from the detector does inside
YOLOE's lid-and-body box.

A box only YOLOE or SAM 3 draws, lying mostly (half of it) inside a can the detector found, is a piece of that can or a
strip beside it: it still waits for a person, but its reason (inside_can) says so, for the counts and for any later
step that names cans by itself (auto-label design 5.4, 17/12/2026).
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field

import numpy as np

from training.store_view.proposers import Proposal
from training.store_view.slide_gallery import MIN_IMAGES, GalleryVote

PRESENT_BOTH = 0.30  # both sources see the can in at least this share of the segment's frames
PRESENT_B_ONLY = 0.60  # or YOLOE alone sees it this often (a lid the detector misses)
GHOST = 0.30  # seen in fewer frames than this: not a can
STABLE = 0.80  # a source's flavour holds in at least this share of the frames it read the can
MIN_FRAMES = 5  # fewer frames than this in a segment: nothing is decided
FAR = "far"  # the can's colour is far from every known flavour: a person looks, whatever the sources say
INSIDE_SHARE = 0.5  # a box at least this share inside the detector's box of a found can is a piece of it
INSIDE_CAN = "inside_can"


def _inter(a, b) -> float:
    ix = max(0.0, min(a[0] + a[2], b[0] + b[2]) - max(a[0], b[0]))
    iy = max(0.0, min(a[1] + a[3], b[1] + b[3]) - max(a[1], b[1]))
    return ix * iy


def _inside(a, b) -> float:
    """The share of box a that lies inside box b."""
    return _inter(a, b) / max(a[2] * a[3], 1e-9)


def _overlap(a, b) -> tuple[float, float]:
    inter = _inter(a, b)
    area_a, area_b = a[2] * a[3], b[2] * b[3]
    return inter / max(area_a + area_b - inter, 1e-9), inter / max(min(area_a, area_b), 1e-9)


def same_can(a_box, b_box) -> bool:
    iou, inside = _overlap(a_box, b_box)
    return iou >= 0.5 or inside >= 0.8


@dataclass
class Track:
    id: str
    box: tuple[float, float, float, float]
    seen: dict[str, dict[str, Proposal]] = field(default_factory=dict)
    votes: dict[str, GalleryVote] = field(default_factory=dict)
    colour: np.ndarray | None = None  # mean colour of the boxes the track uses (auto-label design 5.4b)

    def proposals(self) -> list[Proposal]:
        return [p for slot in self.seen.values() for p in slot.values()]

    def box_in(self, capture_id: str) -> tuple[float, float, float, float] | None:
        """The track's own box in that frame: the detector's, else YOLOE's; None when it was not seen there."""
        slot = self.seen.get(capture_id, {})
        p = slot.get("A") or slot.get("B")
        return p.box if p else None


def cluster(frames: dict[str, list[Proposal]], segment_id: str) -> list[Track]:
    """The cans of a segment, frames taken in time order (capture ids sort by time); each source keeps its surer box
    per frame; a track's box is the median of all its boxes."""
    tracks: list[Track] = []
    for cid in sorted(frames):
        touched = set()
        for p in sorted(frames[cid], key=lambda p: -p.conf):
            matches = [(t, _overlap(p.box, t.box)[0]) for t in tracks if same_can(p.box, t.box)]
            if matches:
                track = max(matches, key=lambda m: m[1])[0]
            else:
                track = Track(f"{segment_id}-t{len(tracks)}", tuple(float(v) for v in p.box))
                tracks.append(track)
            slot = track.seen.setdefault(cid, {})
            if p.source not in slot:
                slot[p.source] = p
                touched.add(track.id)
        for track in tracks:
            if track.id in touched:
                boxes = np.array([p.box for p in track.proposals()], dtype=float)
                track.box = tuple(float(v) for v in np.median(boxes, axis=0))
    return tracks


@dataclass(frozen=True)
class Decision:
    status: str  # "accept", "review", "drop", "too_short" or "masked" (grey in the labels)
    sku: str | None
    reason: str


def decide(track: Track, frames: list[str], gallery_counts: dict[str, int], far: bool = False) -> Decision:
    """Accept a can only when independent sources agree: the detector and YOLOE that a can is there (or YOLOE alone,
    often, with the gallery not calling it a non-product), and the detector and the gallery on its flavour, each
    steadily. A can far from every known flavour (far) is never accepted: it may be a new product. Everything else
    goes to a person, or is dropped as a ghost."""
    n = len(frames)
    if n < MIN_FRAMES:
        return Decision("too_short", None, "too_short")
    a_frames = [c for c in frames if "A" in track.seen.get(c, {})]
    b_frames = [c for c in frames if "B" in track.seen.get(c, {})]
    if len(set(a_frames) | set(b_frames)) / n < GHOST:
        return Decision("drop", None, "ghost")
    a_frac, b_frac = len(a_frames) / n, len(b_frames) / n
    if a_frac < PRESENT_BOTH and b_frac >= PRESENT_B_ONLY:
        none = sum(1 for c in b_frames if track.votes.get(c) and track.votes[c].none_hit)
        if none >= len(b_frames) / 2:
            return Decision("drop", None, "gallery_none")
        return Decision("review", None, FAR if far else "no_A_flavour")
    if far:
        return Decision("review", None, FAR)
    if a_frac < PRESENT_BOTH:
        return Decision("review", None, "weak")
    if b_frac < PRESENT_BOTH:
        return Decision("review", None, "only_A")
    a_sku, a_n = Counter(track.seen[c]["A"].sku for c in a_frames).most_common(1)[0]
    if gallery_counts.get(a_sku, 0) < MIN_IMAGES:
        return Decision("review", None, "thin_gallery")
    read = [track.votes[c].sku for c in frames if c in track.seen and c in track.votes]
    g_sku, g_n = Counter(read).most_common(1)[0] if read else (None, 0)
    if g_sku is None:
        return Decision("review", None, "gallery_unsure")
    if g_sku != a_sku:
        return Decision("review", None, "disagree")
    if a_n / len(a_frames) >= STABLE and g_n / len(read) >= STABLE:
        return Decision("accept", a_sku, "agree")
    return Decision("review", None, "unstable")


def _found(track: Track, frames: list[str]) -> bool:
    """The detector sees the can in at least PRESENT_BOTH of the segment's frames."""
    return sum("A" in track.seen.get(c, {}) for c in frames) >= PRESENT_BOTH * len(frames)


def inside_found_can(tracks: list[Track], decisions: dict[str, Decision], frames: list[str]) -> dict[str, Decision]:
    """The decisions, with the reason of each can under review that the detector barely sees (in under PRESENT_BOTH of
    the segment's frames) and whose box lies INSIDE_SHARE inside the detector's own box of a found can (one it sees in
    PRESENT_BOTH of the frames), in at least half the frames it is seen, set to INSIDE_CAN: a piece of that can, or a
    strip beside it. It still waits for a person; a can far from every flavour keeps its reason FAR, which orders the
    queue. The input is not changed."""
    found = [s for s in tracks if _found(s, frames)]
    out = dict(decisions)
    for t in tracks:
        d = decisions.get(t.id)
        if d is None or d.status != "review" or d.reason == FAR or _found(t, frames):
            continue
        seen = [c for c in frames if c in t.seen]
        inside = sum(
            any(_inside(t.box_in(c), s.seen[c]["A"].box) >= INSIDE_SHARE for s in found if "A" in s.seen.get(c, {}))
            for c in seen
        )
        if 2 * inside >= len(seen) > 0:
            out[t.id] = Decision("review", None, INSIDE_CAN)
    return out
