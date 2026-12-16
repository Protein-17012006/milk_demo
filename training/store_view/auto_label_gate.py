"""Gate 1 (auto-label design 5.7): how good the auto-labeller's own decisions are, on the held-out segments whose
keyframe has a hand-drawn truth. The gallery and the prompts must not have seen those segments.

At the keyframe a can's box is its own box there, else its median box; among the truth rows not yet taken whose box
holds its centre, it matches the one it overlaps most (cans the machine accepted are matched before the others). Two
cans one behind the other hold each other's centres: until 16/12 the first such row was taken, which read the flavour
of one can off the other.

    real          cans the machine accepted on its own (reason "agree") that match a truth row of any kind (ignore and
                  lower tier included); reused and human decisions are scored by reuse_right instead
    flavour       those machine-accepted cans matching a row with a known flavour that have that flavour
    coverage      truth rows (not ignore) matched by a can that is accepted, masked or sent to review; with
                  mask_ghosts also by a can dropped as a ghost, since the labels then grey it instead of teaching it
                  as background (hoang, 16/12)
    review_share  segments that need a new review frame (after reusing decisions, design 5.4b), among segments not too
                  short to decide; without that list, segments with any can sent to review. Reported, not blocking
                  (hoang, 30/11): held-out days cannot reuse answers from held-out captures, so it stays high though the
                  other four pass
    reuse_right   reused decisions that do not name a flavour the truth contradicts (another flavour on a can the
                  truth holds), over reused cans in segments with a truth (hoang, 26/11; narrowed 16/12). A reused
                  "no label" never teaches background (it masks), and a flavour where the truth says unknown (a
                  half-hidden lid) is reported in counts.reuse_kinds, not counted wrong; reuse_kinds splits every
                  mismatch (flavour_swap, flavour_where_no_can, flavour_where_unknown, no_flavour_where_flavour,
                  out_of_scope_vs_not_product). A flavour where the truth has no row is not counted wrong either: the
                  truth can miss a hidden can (run train-20261213-1636 failed on one real Cheese can four keyframes
                  leave out), so each such reuse whose box lies inside the score region (the truth is drawn only
                  there) is listed in reuse_to_check for a person to look at (hoang, 16/12)

simulate() plays the person with the truth: a can on a new review frame of a segment whose keyframe has a truth gets
the truth's label at once, and later segments may reuse it; segments without a truth leave their cans waiting.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Sequence

from training.store_view.auto_label import Decision, Track
from training.store_view.auto_label_labels import is_ghost
from training.store_view.auto_label_reuse import NOT_PRODUCT, OUT_OF_SCOPE, Precedent, queue
from training.store_view.proposers import _iou

GATE1 = {
    "real": (">=", 0.99),
    "flavour": (">=", 0.98),
    "coverage": (">=", 0.95),
    "reuse_right": (">=", 0.99),
}
REVIEW_SHARE_REPORTED_AT = 0.40  # review_share is reported, not blocking; this was its limit (hoang, 30/11)
GATE1_NOTES = [
    f"review_share is reported, not blocking (was <= {REVIEW_SHARE_REPORTED_AT:.2f})",
    "a reused flavour where the truth has no row is not counted wrong; inside the score region it is listed in "
    "reuse_to_check for a person to look at",
]
COVERED = ("accept", "review", "masked")
WRONG_REUSE = ("flavour_swap",)  # a reused label the truth contradicts
TO_CHECK_REUSE = ("flavour_where_no_can",)  # the truth may miss the can: a person looks (hoang, 16/12)


def _ratio(a: int, b: int) -> float | None:
    return a / b if b else None


def _in_region(box, region: tuple[int, int, int, int] | None) -> bool:
    """Whether a box (x, y, w, h) has its centre inside the region (x0, y0, x1, y1); no region holds everything."""
    if region is None:
        return True
    cx, cy = box[0] + box[2] / 2, box[1] + box[3] / 2
    return region[0] <= cx <= region[2] and region[1] <= cy <= region[3]


def _best_row(rows: list[dict], box, taken: Sequence[bool] = ()) -> int | None:
    """The truth row this box overlaps most (IoU), among the rows not taken whose box holds its centre."""
    cx, cy = box[0] + box[2] / 2, box[1] + box[3] / 2
    holding = [
        i
        for i, r in enumerate(rows)
        if not (taken and taken[i])
        and r["box"][0] <= cx <= r["box"][0] + r["box"][2]
        and r["box"][1] <= cy <= r["box"][1] + r["box"][3]
    ]
    return max(holding, key=lambda i: _iou(rows[i]["box"], box), default=None)


def score(
    segments: dict[str, tuple[list[Track], dict[str, Decision]]],
    truth: dict[str, list[dict]],
    keyframe_of: dict[str, str],
    new_frames: set[str] | None = None,
    score_region: tuple[int, int, int, int] | None = None,
    mask_ghosts: bool = False,
) -> dict:
    def covers(d: Decision | None) -> bool:
        return d is not None and (d.status in COVERED or (mask_ghosts and is_ghost(d)))

    n = {
        "accepted": 0,
        "real": 0,
        "flavour_rows": 0,
        "flavour_right": 0,
        "rows": 0,
        "covered": 0,
        "segments": 0,
        "review_segments": 0,
    }
    for sid, (tracks, decisions) in segments.items():
        if any(d.status == "too_short" for d in decisions.values()):
            continue
        n["segments"] += 1
        if new_frames is None:
            n["review_segments"] += any(d.status == "review" for d in decisions.values())
        else:
            n["review_segments"] += sid in new_frames
        key = keyframe_of.get(sid)
        if key not in truth:
            continue
        rows = truth[key]
        taken = [False] * len(rows)
        order = sorted(
            (t for t in tracks if covers(decisions.get(t.id)) and _in_region(t.box_in(key) or t.box, score_region)),
            key=lambda t: decisions[t.id].reason != "agree",
        )
        for t in order:
            d = decisions[t.id]
            hit = _best_row(rows, t.box_in(key) or t.box, taken)
            if hit is not None:
                taken[hit] = True
            if d.status != "accept" or d.reason != "agree":
                continue
            n["accepted"] += 1
            if hit is None:
                continue
            n["real"] += 1
            row = rows[hit]
            if row.get("kind") != "ignore" and row.get("sku") not in (None, "unknown"):
                n["flavour_rows"] += 1
                n["flavour_right"] += d.sku == row["sku"]
        for i, r in enumerate(rows):
            if r.get("kind") != "ignore" and _in_region(r["box"], score_region):
                n["rows"] += 1
                n["covered"] += taken[i]
    return {
        "real": _ratio(n["real"], n["accepted"]),
        "flavour": _ratio(n["flavour_right"], n["flavour_rows"]),
        "coverage": _ratio(n["covered"], n["rows"]),
        "review_share": _ratio(n["review_segments"], n["segments"]),
        "counts": n,
    }


def truth_label(rows: list[dict], box) -> str:
    """The truth's label at a box: the row it overlaps most, among those holding its centre, gives its flavour, or out
    of scope when the row's flavour is unknown or the row is ignore; no row there means not a product."""
    i = _best_row(rows, box)
    if i is None:
        return NOT_PRODUCT
    r = rows[i]
    return OUT_OF_SCOPE if r.get("kind") == "ignore" or r.get("sku") in (None, "unknown") else r["sku"]


def reuse_kind(got: str, want: str) -> str:
    """How a reused label stands against the truth's at that can."""
    none = (NOT_PRODUCT, OUT_OF_SCOPE)
    if got == want:
        return "right"
    if got in none and want in none:
        return "out_of_scope_vs_not_product"
    if got in none:
        return "no_flavour_where_flavour"
    if want == OUT_OF_SCOPE:
        return "flavour_where_unknown"
    if want == NOT_PRODUCT:
        return "flavour_where_no_can"
    return "flavour_swap"


def simulate(
    proposals: list[dict],
    truth: dict[str, list[dict]],
    precedents: Sequence[Precedent],
    min_sim: float,
    score_region: tuple[int, int, int, int] | None = None,
    mask_ghosts: bool = False,
) -> dict:
    """Gate 1 with decisions reused (see the module text). With score_region (x0, y0, x1, y1), a can whose box at the
    keyframe has its centre outside is neither scored nor counted for coverage, nor are truth rows outside. With
    mask_ghosts (the loop's switch, as the labels step gets it), a can dropped as a ghost counts as covered."""

    def box_at(p: dict, t: Track):
        key = p.get("keyframe")
        return t.box_in(key) or t.box

    def human(p: dict, t: Track) -> str | None:
        key = p.get("keyframe")
        return truth_label(truth[key], box_at(p, t)) if key in truth else None

    r = queue(proposals, precedents, min_sim, human)
    summary = score(
        {p["segment"]: (p["tracks"], r.decisions[p["segment"]]) for p in proposals},
        truth,
        {p["segment"]: p["keyframe"] for p in proposals},
        set(r.new_frames),
        score_region,
        mask_ghosts,
    )
    summary["mask_ghosts"] = mask_ghosts
    by_seg = {p["segment"]: p for p in proposals}
    kinds: Counter = Counter()
    to_check = []
    for seg, tid, source, label in r.links:
        p = by_seg[seg]
        if p.get("keyframe") not in truth:
            continue
        t = next(t for t in p["tracks"] if t.id == tid)
        box = box_at(p, t)
        kind = reuse_kind(label, truth_label(truth[p["keyframe"]], box))
        kinds[kind] += 1
        if kind in TO_CHECK_REUSE and _in_region(box, score_region):  # the truth is drawn only inside the region
            to_check.append(
                {
                    "segment": seg,
                    "keyframe": p["keyframe"],
                    "track": tid,
                    "box": [float(v) for v in box],
                    "label": label,
                    "source": source,
                }
            )
    checked = sum(kinds.values())
    right = checked - sum(kinds[k] for k in WRONG_REUSE)
    summary["reuse_right"] = _ratio(right, checked)
    summary["reuse_to_check"] = to_check
    summary["counts"].update(
        new_frames=len(r.new_frames),
        reused=len(r.links),
        waiting=sum(d.reason.startswith("waits:") for ds in r.decisions.values() for d in ds.values()),
        conflict=sum(d.reason == "reuse_conflict" for ds in r.decisions.values() for d in ds.values()),
        reuse_checked=checked,
        reuse_right=right,
        reuse_kinds={k: v for k, v in sorted(kinds.items()) if k != "right"},
        reuse_to_check=len(to_check),
    )
    return summary


def failures(summary: dict) -> list[str]:
    out = []
    for key, (op, limit) in GATE1.items():
        value = summary.get(key)
        if value is None:
            out.append(f"{key} not measured")
        elif op == ">=" and value < limit:
            out.append(f"{key} {value:.3f} < {limit}")
        elif op == "<=" and value > limit:
            out.append(f"{key} {value:.3f} > {limit}")
    return out
