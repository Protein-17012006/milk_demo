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

NOT_OURS = "not_ours"
NOT_GOODS = "not_goods"
CANT_TELL = "cant_tell"
KEPT_BY = "keep"

_NOT_PRODUCTS = (NOT_OURS, NOT_GOODS, CANT_TELL)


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
