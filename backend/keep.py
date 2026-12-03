"""What a labelled unit is, and how that is stored for the box it was drawn on.

An "answer" says what the unit is: a product's `sku_id`, or one of NOT_OURS (goods, but not one of our products),
NOT_GOODS (not goods at all) or CANT_TELL (cannot be told from the picture). The stored form is the verdict every reader
of the labels already knows (`correct`, `wrong_sku` with `true_sku_id`, `not_product`, `out_of_scope`); which verdict an
answer becomes depends on whether the box carries the model's name. A "?" box (`needs_flavour`: a review frame's can to
decide, or a box two releases named differently) reads like a named box whose name is hidden, never like a box without
a name: Right is not offered on it and `not_product` on it means "not our product" (audit_scoring.validate_labels, the
labeller's verdict cycle). Nothing here touches AWS.
"""

from __future__ import annotations

import base64
import binascii
import functools
import hashlib
import math
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field

NOT_OURS = "not_ours"
NOT_GOODS = "not_goods"
CANT_TELL = "cant_tell"
KEPT_BY = "keep"

SAME_PLACE = 0.5  # least intersection over union for two boxes to be "at the same place"
SAME_LOOK = 0.755  # least dot product of two unit-length looks to be "the same look"
CHECK_MIN = 5  # least kept product answers in a frame for one of them to be asked again (the check)
HOLD_EVERY = 5  # every this-many-th frame in a row that could close by itself is held for a person

_NOT_PRODUCTS = (NOT_OURS, NOT_GOODS, CANT_TELL)
_LOOK_BYTES = 144
# looks decoded in this process, by their text: a plan reads every earlier look of the day again, and the opening page
# plans each waiting frame of a day; about 4.6 kB each, so at most about 19 MB
LOOK_CACHE = 4096


def is_product(answer: str) -> bool:
    """True when the answer names a product rather than one of the three non-product answers."""
    return answer not in _NOT_PRODUCTS


def _without_name(box: dict) -> bool:
    """A box the model drew without a name (UNRECOGNIZED): `sku_id` None and not a "?" box."""
    return box.get("sku_id") is None and not box.get("needs_flavour")


def _right_name(box: dict) -> str | None:
    """The name a Right on this box confirms: the model's name, none on a "?" box or a box without a name."""
    return None if box.get("needs_flavour") else box.get("sku_id")


def answer_of(box: dict, verdict: dict) -> str | None:
    """What the unit is, read back from a stored verdict on `box`; None when the verdict says nothing about it."""
    kind = verdict.get("verdict")
    if kind == "correct":
        if box.get("needs_flavour"):
            return None
        return NOT_OURS if _without_name(box) else box["sku_id"]
    if kind == "wrong_sku":
        return verdict.get("true_sku_id") or None
    if kind == "not_product":
        return NOT_GOODS if _without_name(box) else NOT_OURS
    if kind == "out_of_scope":
        return CANT_TELL
    return None


def verdict_for(box: dict, answer: str) -> dict:
    """The stored verdict for `answer` on `box`: {"box_id", "verdict"} plus "true_sku_id" for wrong_sku."""
    box_id = box["box_id"]
    if answer == CANT_TELL:
        return {"box_id": box_id, "verdict": "out_of_scope"}
    if answer == NOT_GOODS:
        return {"box_id": box_id, "verdict": "not_product"}
    if answer == NOT_OURS:
        return {"box_id": box_id, "verdict": "correct" if _without_name(box) else "not_product"}
    name = _right_name(box)
    if name is not None and answer == name:
        return {"box_id": box_id, "verdict": "correct"}
    return {"box_id": box_id, "verdict": "wrong_sku", "true_sku_id": answer}


def browser_verdict(box: dict, answer: str, nameless: bool) -> dict:
    """The verdict for `answer` on `box` as a browser showing this box would send it: `verdict_for`, except that on a
    box shown without its name (`nameless`: a "?" box, or a name hidden by the look-alike rules) a picked product is
    always Wrong SKU + that product, as a browser that never saw the name sends it. blind_labels.normalise_answers then
    stores it as the audit route does: a Right marked "blind" when it is the model's own name."""
    verdict = verdict_for(box, answer)
    if nameless and verdict["verdict"] == "correct" and is_product(answer):
        return {"box_id": box["box_id"], "verdict": "wrong_sku", "true_sku_id": answer}
    return verdict


# Keeping: a box at the same place (IoU >= SAME_PLACE) with the same look (dot >= SAME_LOOK) as a unit somebody already
# answered earlier that day keeps that answer, and `source` always names where a person gave it. A box at the same
# place that looks different, or at no known place, or without a look, is asked.


def decode_look(text: str | None) -> tuple[float, ...] | None:
    """The 144 values of a box's `look` scaled to unit length; None for no text, bad text or an all-zero vector. The
    same text is decoded once per process (the last LOOK_CACHE texts are remembered)."""
    if not isinstance(text, str):
        return None
    return _decoded(text)


@functools.lru_cache(maxsize=LOOK_CACHE)
def _decoded(text: str) -> tuple[float, ...] | None:
    try:
        raw = base64.b64decode(text, validate=True)
    except (binascii.Error, ValueError):
        return None
    if len(raw) != _LOOK_BYTES:
        return None
    norm = math.sqrt(sum(b * b for b in raw))
    if norm == 0:
        return None
    return tuple(b / norm for b in raw)


def same_place(a: Sequence[float], b: Sequence[float]) -> bool:
    """True when two (x, y, w, h) boxes overlap with an intersection over union of at least SAME_PLACE."""
    ax, ay, aw, ah = a
    bx, by, bw, bh = b
    width = min(ax + aw, bx + bw) - max(ax, bx)
    height = min(ay + ah, by + bh) - max(ay, by)
    if width <= 0 or height <= 0:
        return False
    inter = width * height
    union = aw * ah + bw * bh - inter
    return union > 0 and inter / union >= SAME_PLACE


def same_look(a: Sequence[float] | None, b: Sequence[float] | None) -> bool:
    """True when both looks exist and their dot product is at least SAME_LOOK."""
    if a is None or b is None:
        return False
    return sum(x * y for x, y in zip(a, b, strict=True)) >= SAME_LOOK


@dataclass(frozen=True)
class Unit:
    """One answered unit of a frame: where a person gave the answer, where the box was, its look, answer and time."""

    source: str
    box: tuple[float, float, float, float]
    look: tuple[float, ...] | None
    answer: str
    time: str


def _right_seeing_the_name(box: dict, verdict: dict, hidden: Callable[[str | None], bool] | None) -> bool:
    """A Right given while the name was shown on a box whose name the look-alike rules hide (`hidden`; none when it is
    None): it says only that the can is what the model said, seen with that name, not which flavour it is, so it is a
    mask and not an answer to keep (Ruling R24; as training/store_view/clean_labels.answer_kind and
    blind_labels.serve_verdicts read it). A blind Right, any other verdict, or a box whose name is shown is not one."""
    return (
        hidden is not None
        and verdict.get("verdict") == "correct"
        and not verdict.get("blind")
        and not box.get("needs_flavour")
        and hidden(box.get("sku_id"))
    )


def units_of(frame: dict, hidden: Callable[[str | None], bool] | None = None) -> list[Unit]:
    """One Unit per stored box of `frame` whose stored verdict gives an answer (the caller picks the frames). With
    `hidden` (the look-alike rules: whether a name is shown hidden), a Right given seeing a hidden name gives none."""
    audit_id = frame.get("audit_id")
    time = (frame.get("capture_timestamp") or "")[11:16]
    verdicts = {v.get("box_id"): v for v in frame.get("verdicts") or []}
    units = []
    for box in frame.get("ai_boxes") or []:
        verdict = verdicts.get(box.get("box_id"))
        if verdict is None or _right_seeing_the_name(box, verdict, hidden):
            continue
        answer = answer_of(box, verdict)
        if answer is None:
            continue
        source = verdict.get("kept_from") or f"{audit_id}#{box['box_id']}"
        x, y, w, h = box["box"]
        units.append(Unit(source, (x, y, w, h), decode_look(box.get("look")), answer, time))
    return units


@dataclass
class BoxPlan:
    """What happens to one box: state "kept" (with answer, source, time) or "ask" (reason "new" or "diff")."""

    box_id: int
    state: str
    reason: str | None = None
    answer: str | None = None
    source: str | None = None
    time: str | None = None


@dataclass
class FramePlan:
    """The plan for a whole frame: its boxes, the lost spots, the kept marks, the box asked again (`check`) and `held`."""

    boxes: list[BoxPlan]
    lost: list = field(default_factory=list)
    marks: list = field(default_factory=list)
    check: int | None = None
    held: bool = False


def plan_boxes(frame: dict, earlier: list[Unit], catalog: set[str]) -> list[BoxPlan]:
    """One BoxPlan per box of `frame["ai_boxes"]`; `earlier` is in capture-time order, oldest first."""
    plans = []
    for box in frame.get("ai_boxes") or []:
        box_id = box["box_id"]
        look = decode_look(box.get("look"))
        if look is None:
            plans.append(BoxPlan(box_id, "ask", "new"))
            continue
        here = [u for u in earlier if same_place(box["box"], u.box)]
        match = next((u for u in reversed(here) if same_look(look, u.look)), None)
        if match is None:
            plans.append(BoxPlan(box_id, "ask", "diff" if here else "new"))
        elif is_product(match.answer) and match.answer not in catalog:
            plans.append(BoxPlan(box_id, "ask", "new"))
        else:
            plans.append(BoxPlan(box_id, "kept", None, match.answer, match.source, match.time))
    return plans


@dataclass(frozen=True)
class LostSpot:
    """A product answered in the previous frame at a place where this frame has no box."""

    lost_id: str
    box: tuple[float, float, float, float]
    answer: str
    source: str
    time: str


def _contains(box: Sequence[float], x: float, y: float) -> bool:
    bx, by, bw, bh = box
    return bx <= x <= bx + bw and by <= y <= by + bh


def lost_spots(
    frame: dict, previous: dict | None, hidden: Callable[[str | None], bool] | None = None
) -> list[LostSpot]:
    """One LostSpot per product box of `previous` that `frame` has no box at the same place or over the centre of. With
    `hidden` (as units_of), a box whose answer is a Right given seeing a hidden name is none."""
    if previous is None:
        return []
    here = [b["box"] for b in frame.get("ai_boxes") or []]
    verdicts = {v.get("box_id"): v for v in previous.get("verdicts") or []}
    time = (previous.get("capture_timestamp") or "")[11:16]
    spots = []
    for box in previous.get("ai_boxes") or []:
        verdict = verdicts.get(box.get("box_id"))
        if verdict is None or _right_seeing_the_name(box, verdict, hidden):
            continue
        answer = answer_of(box, verdict)
        if answer is None or not is_product(answer):
            continue
        x, y, w, h = box["box"]
        if any(same_place(b, (x, y, w, h)) or _contains(b, x + w / 2, y + h / 2) for b in here):
            continue
        lost_id = f"{previous.get('audit_id')}#{box['box_id']}"
        spots.append(LostSpot(lost_id, (x, y, w, h), answer, verdict.get("kept_from") or lost_id, time))
    return spots


def kept_marks(frame: dict, previous: dict | None) -> list[dict]:
    """The marks of `previous` that no box of `frame` contains, as new dicts carrying `kept_from`."""
    if previous is None:
        return []
    here = [b["box"] for b in frame.get("ai_boxes") or []]
    marks = []
    for mark in previous.get("missed") or []:
        if any(_contains(b, mark["x"], mark["y"]) for b in here):
            continue
        marks.append({**mark, "kept_from": mark.get("kept_from") or previous.get("audit_id")})
    return marks


def current_mark(mark: dict, groups: Sequence[Sequence[str]] | None) -> dict | None:
    """A kept mark as the current look-alike groups (`groups`: each a list of two or more labels, as
    blind_labels.missed_groups gives them) have it (Ruling R39). A "flavour not visible" mark (no product, its
    `look_alikes` labels) whose labels all fall inside one current group carries that whole group, in the group's
    order; one whose labels fit no group (they span two, or name a product no longer in any) is not kept: None. A mark
    with a product, and any mark when `groups` is None (a caller that does not know them), is returned as it is."""
    if mark.get("sku_id") is not None or groups is None:
        return mark
    labels = mark.get("look_alikes")
    if not isinstance(labels, list) or not labels:
        return None
    group = next((g for g in groups if set(labels) <= set(g)), None)
    return None if group is None else {**mark, "look_alikes": list(group)}


def _ask_again(candidates: list[BoxPlan], audit_id: str) -> int:
    """Turn the candidate chosen by the audit id's hash into a "check" ask (keeping its answer); return its box id."""
    index = int(hashlib.sha256(audit_id.encode()).hexdigest(), 16) % len(candidates)
    chosen = candidates[index]
    chosen.state, chosen.reason = "ask", "check"
    return chosen.box_id


def plan_frame(
    frame: dict,
    earlier: list[Unit],
    previous: dict | None,
    catalog: set[str],
    *,
    lost_on: bool = True,
    run_before: int = 0,
    hidden: Callable[[str | None], bool] | None = None,
    groups: Sequence[Sequence[str]] | None = None,
) -> FramePlan:
    """The plan for a whole frame; `previous` is the newest done hourly frame of the day before it (or None) and
    `run_before` the number of frames closed by the system directly before this one. `hidden` (the look-alike rules)
    goes to lost_spots; `earlier` is expected to be read with the same rules (units_of). A kept mark with a product
    stays while the product is in the catalogue; one without, as the current look-alike `groups` have it
    (current_mark)."""
    boxes = plan_boxes(frame, earlier, catalog)
    lost = [s for s in lost_spots(frame, previous, hidden) if s.answer in catalog] if lost_on else []
    marks = []
    for mark in kept_marks(frame, previous):
        kept = current_mark(mark, groups) if mark.get("sku_id") is None else mark
        if kept is not None and (kept.get("sku_id") is None or kept["sku_id"] in catalog):
            marks.append(kept)
    audit_id = frame["audit_id"]

    found = [b for b in boxes if b.state == "kept" and b.answer is not None and is_product(b.answer)]
    needs_person = bool(lost) or any(b.state == "ask" for b in boxes)
    check = None
    held = False
    if needs_person:
        # the check rides on a frame a person opens anyway
        if len(found) >= CHECK_MIN:
            check = _ask_again(found, audit_id)
    elif run_before >= HOLD_EVERY - 1:
        held = True
        if found:
            check = _ask_again(found, audit_id)
    return FramePlan(boxes, lost, marks, check, held)


def nothing_to_ask(plan: FramePlan) -> bool:
    """True when the frame could close by itself: it has boxes, all kept, no lost spot, and it is not held."""
    return bool(plan.boxes) and all(b.state == "kept" for b in plan.boxes) and not plan.lost and not plan.held
