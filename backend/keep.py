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
import math
from collections.abc import Sequence
from dataclasses import dataclass, field

NOT_OURS = "not_ours"
NOT_GOODS = "not_goods"
CANT_TELL = "cant_tell"
KEPT_BY = "keep"

SAME_PLACE = 0.5  # least intersection over union for two boxes to be "at the same place"
SAME_LOOK = 0.755  # least dot product of two unit-length looks to be "the same look"
CHECK_MIN = 5  # used by the check of a frame's kept boxes (a later task)
HOLD_EVERY = 5  # used by the periodic hold of a frame (a later task)

_NOT_PRODUCTS = (NOT_OURS, NOT_GOODS, CANT_TELL)
_LOOK_BYTES = 144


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
    """The 144 values of a box's `look` scaled to unit length; None for no text, bad text or an all-zero vector."""
    if not isinstance(text, str):
        return None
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


def units_of(frame: dict) -> list[Unit]:
    """One Unit per stored box of `frame` whose stored verdict gives an answer (the caller picks the frames)."""
    audit_id = frame.get("audit_id")
    time = (frame.get("capture_timestamp") or "")[11:16]
    verdicts = {v.get("box_id"): v for v in frame.get("verdicts") or []}
    units = []
    for box in frame.get("ai_boxes") or []:
        verdict = verdicts.get(box.get("box_id"))
        if verdict is None:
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
    """The plan for a whole frame; `lost`, `marks`, `check` and `held` are filled by later steps."""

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
