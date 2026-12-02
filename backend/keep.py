"""What a labelled unit is, and how that is stored for the box it was drawn on.

An "answer" says what the unit is: a product's `sku_id`, or one of NOT_OURS (goods, but not one of our products),
NOT_GOODS (not goods at all) or CANT_TELL (cannot be told from the picture). The stored form is the verdict every reader
of the labels already knows (`correct`, `wrong_sku` with `true_sku_id`, `not_product`, `out_of_scope`); which verdict an
answer becomes depends on whether the box carries the model's name. Nothing here touches AWS.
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


def answer_of(box: dict, verdict: dict) -> str | None:
    """What the unit is, read back from a stored verdict on `box`; None when the verdict says nothing about it."""
    named = box.get("sku_id") is not None
    kind = verdict.get("verdict")
    if kind == "correct":
        return box["sku_id"] if named else NOT_OURS
    if kind == "wrong_sku":
        return verdict.get("true_sku_id") or None
    if kind == "not_product":
        return NOT_OURS if named else NOT_GOODS
    if kind == "out_of_scope":
        return CANT_TELL
    return None


def verdict_for(box: dict, answer: str) -> dict:
    """The stored verdict for `answer` on `box`: {"box_id", "verdict"} plus "true_sku_id" for wrong_sku."""
    named = box.get("sku_id") is not None
    box_id = box["box_id"]
    if answer == CANT_TELL:
        return {"box_id": box_id, "verdict": "out_of_scope"}
    if answer == NOT_GOODS:
        return {"box_id": box_id, "verdict": "not_product"}
    if answer == NOT_OURS:
        return {"box_id": box_id, "verdict": "not_product" if named else "correct"}
    if named and answer == box["sku_id"]:
        return {"box_id": box_id, "verdict": "correct"}
    return {"box_id": box_id, "verdict": "wrong_sku", "true_sku_id": answer}
