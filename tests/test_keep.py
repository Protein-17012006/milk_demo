"""Answers ("what is this unit") and their stored form."""

import base64
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

import blind_labels  # noqa: E402
import keep  # noqa: E402

NAMED = {"box_id": 1, "sku_id": "hot160", "box": [0, 0, 10, 10]}
BLANK = {"box_id": 2, "sku_id": None, "box": [0, 0, 10, 10]}
QUESTION = {"box_id": 3, "sku_id": None, "needs_flavour": True, "box": [0, 0, 10, 10]}  # a "?" box


def test_every_answer_survives_a_round_trip_on_the_same_box():
    for box in (NAMED, BLANK):
        for answer in ("hot160", "cheese145", keep.NOT_OURS, keep.CANT_TELL):
            assert keep.answer_of(box, keep.verdict_for(box, answer)) == answer
    assert keep.answer_of(BLANK, keep.verdict_for(BLANK, keep.NOT_GOODS)) == keep.NOT_GOODS


def test_the_stored_form():
    assert keep.verdict_for(NAMED, "hot160") == {"box_id": 1, "verdict": "correct"}
    assert keep.verdict_for(NAMED, "cheese145") == {"box_id": 1, "verdict": "wrong_sku", "true_sku_id": "cheese145"}
    assert keep.verdict_for(BLANK, "cheese145") == {"box_id": 2, "verdict": "wrong_sku", "true_sku_id": "cheese145"}
    assert keep.verdict_for(BLANK, keep.NOT_OURS) == {"box_id": 2, "verdict": "correct"}
    assert keep.verdict_for(NAMED, keep.NOT_OURS) == {"box_id": 1, "verdict": "not_product"}
    assert keep.verdict_for(NAMED, keep.NOT_GOODS)["verdict"] == "not_product"
    assert keep.verdict_for(BLANK, keep.NOT_GOODS)["verdict"] == "not_product"
    assert keep.verdict_for(NAMED, keep.CANT_TELL) == {"box_id": 1, "verdict": "out_of_scope"}


def test_a_question_box_is_a_box_whose_name_is_hidden_not_a_box_without_one():
    assert keep.verdict_for(QUESTION, keep.NOT_OURS) == {"box_id": 3, "verdict": "not_product"}
    assert keep.verdict_for(QUESTION, keep.NOT_GOODS) == {"box_id": 3, "verdict": "not_product"}
    assert keep.verdict_for(QUESTION, "hot160") == {"box_id": 3, "verdict": "wrong_sku", "true_sku_id": "hot160"}
    assert keep.verdict_for(QUESTION, keep.CANT_TELL) == {"box_id": 3, "verdict": "out_of_scope"}
    assert keep.answer_of(QUESTION, {"box_id": 3, "verdict": "not_product"}) == keep.NOT_OURS
    assert keep.answer_of(QUESTION, {"box_id": 3, "verdict": "correct"}) is None  # Right is never offered on it
    for answer in ("hot160", keep.NOT_OURS, keep.CANT_TELL):
        assert keep.answer_of(QUESTION, keep.verdict_for(QUESTION, answer)) == answer
    # a "?" box that still carries a name (none is made so today) is no more Right-able than one without
    named_question = {**NAMED, "needs_flavour": True}
    assert keep.verdict_for(named_question, "hot160") == {"box_id": 1, "verdict": "wrong_sku", "true_sku_id": "hot160"}
    assert keep.answer_of(named_question, {"box_id": 1, "verdict": "correct"}) is None


def test_a_flavour_picked_on_a_box_shown_without_its_name_is_sent_as_wrong_sku():
    picked = {"box_id": 1, "verdict": "wrong_sku", "true_sku_id": "hot160"}
    assert keep.browser_verdict(NAMED, "hot160", nameless=True) == picked
    assert keep.browser_verdict(NAMED, "hot160", nameless=False) == {"box_id": 1, "verdict": "correct"}
    for nameless in (True, False):
        assert keep.browser_verdict(NAMED, "cheese145", nameless) == keep.verdict_for(NAMED, "cheese145")
        assert keep.browser_verdict(NAMED, keep.NOT_OURS, nameless) == {"box_id": 1, "verdict": "not_product"}
        assert keep.browser_verdict(NAMED, keep.CANT_TELL, nameless) == {"box_id": 1, "verdict": "out_of_scope"}
    assert keep.browser_verdict(QUESTION, "hot160", nameless=True) == keep.verdict_for(QUESTION, "hot160")
    assert keep.browser_verdict(BLANK, keep.NOT_OURS, nameless=False) == {"box_id": 2, "verdict": "correct"}
    # only a product becomes a pick: "goods outside the catalogue" on a box without a name stays what it is
    assert keep.browser_verdict(BLANK, keep.NOT_OURS, nameless=True) == {"box_id": 2, "verdict": "correct"}


def test_the_pick_is_stored_as_a_blind_right_the_way_the_audit_route_stores_it():
    slide = blind_labels.LookAlikes(
        groups={"hot160": ("cheese145", "hot160"), "cheese145": ("cheese145", "hot160")},
        rank={"cheese145": 0, "hot160": 1},
    )
    sent = [keep.browser_verdict(NAMED, "hot160", nameless=slide.hidden("hot160"))]
    assert blind_labels.normalise_answers([NAMED], sent, slide) == [{"box_id": 1, "verdict": "correct", "blind": True}]


def test_reading_back_a_verdict_that_says_nothing_gives_none():
    assert keep.answer_of(NAMED, {"box_id": 1, "verdict": "bogus"}) is None
    assert keep.answer_of(NAMED, {"box_id": 1, "verdict": "wrong_sku"}) is None
    assert keep.answer_of(NAMED, {"box_id": 1}) is None


def test_what_counts_as_a_product():
    assert keep.is_product("hot160")
    assert not any(map(keep.is_product, (keep.NOT_OURS, keep.NOT_GOODS, keep.CANT_TELL)))


def test_the_keep_marker():
    assert keep.KEPT_BY == "keep"


def _look(*hot):  # a unit vector with weight on the given bins, as text
    v = [0.0] * 144
    for i in hot:
        v[i] = 1.0
    n = sum(x * x for x in v) ** 0.5
    return base64.b64encode(bytes(round(x / n * 255) for x in v)).decode()


A, B = _look(1, 2, 3), _look(100, 101)


def _frame(audit_id, time, boxes, verdicts=(), status="done"):
    return {
        "audit_id": audit_id,
        "capture_timestamp": f"2026-12-03T{time}:00+07:00",
        "status": status,
        "ai_boxes": list(boxes),
        "verdicts": list(verdicts),
        "missed": [],
    }


def _box(i, xywh, look=A, sku="hot160"):
    return {"box_id": i, "sku_id": sku, "conf": 0.9, "box": list(xywh), **({"look": look} if look else {})}


EARLY = _frame(
    "TRN-C-20261203-06",
    "06:20",
    [_box(1, (100, 100, 40, 60))],
    [{"box_id": 1, "verdict": "wrong_sku", "true_sku_id": "original145"}],
)
CAT = {"hot160", "original145", "cheese145"}


def test_same_place_and_same_look_keeps_the_answer_and_names_where_a_person_gave_it():
    plan = keep.plan_boxes(
        _frame("AUD-C-20261203-07", "07:10", [_box(1, (104, 102, 40, 60))], status="pending"), keep.units_of(EARLY), CAT
    )
    assert plan[0] == keep.BoxPlan(1, "kept", None, "original145", "TRN-C-20261203-06#1", "06:20")


def test_same_place_another_look_is_asked_as_looking_different():
    plan = keep.plan_boxes(
        _frame("AUD-C-20261203-07", "07:10", [_box(1, (104, 102, 40, 60), look=B)], status="pending"),
        keep.units_of(EARLY),
        CAT,
    )
    assert (plan[0].state, plan[0].reason) == ("ask", "diff")


def test_nothing_at_that_place_is_new():
    plan = keep.plan_boxes(
        _frame("AUD-C-20261203-07", "07:10", [_box(1, (400, 100, 40, 60))], status="pending"), keep.units_of(EARLY), CAT
    )
    assert (plan[0].state, plan[0].reason) == ("ask", "new")


def test_a_box_without_a_look_is_asked_and_its_neighbour_is_still_kept():  # Review Focus 1
    boxes = [_box(1, (104, 102, 40, 60), look=None), _box(2, (104, 102, 40, 60))]
    plan = keep.plan_boxes(_frame("AUD-C-20261203-07", "07:10", boxes, status="pending"), keep.units_of(EARLY), CAT)
    assert [(p.state, p.reason) for p in plan] == [("ask", "new"), ("kept", None)]


def test_a_kept_product_that_left_the_catalogue_is_asked():  # Review Focus 3
    plan = keep.plan_boxes(
        _frame("AUD-C-20261203-07", "07:10", [_box(1, (104, 102, 40, 60))], status="pending"),
        keep.units_of(EARLY),
        {"hot160"},
    )
    assert plan[0].state == "ask"


def test_the_newest_matching_answer_wins_and_a_kept_answer_passes_its_source_on():
    middle = _frame(
        "AUD-C-20261203-06",
        "06:40",
        [_box(1, (100, 100, 40, 60))],
        [{"box_id": 1, "verdict": "wrong_sku", "true_sku_id": "original145", "kept_from": "TRN-C-20261203-06#1"}],
    )
    units = keep.units_of(EARLY) + keep.units_of(middle)
    plan = keep.plan_boxes(
        _frame("TRN-C-20261203-07", "07:10", [_box(1, (100, 100, 40, 60))], status="pending"), units, CAT
    )
    assert (plan[0].source, plan[0].time) == ("TRN-C-20261203-06#1", "06:40")


def test_the_limits():
    assert keep.same_place((0, 0, 10, 10), (0, 0, 10, 20)) and not keep.same_place((0, 0, 10, 10), (0, 0, 10, 21))
    assert keep.same_look(keep.decode_look(A), keep.decode_look(A)) and not keep.same_look(
        keep.decode_look(A), keep.decode_look(B)
    )
    assert keep.decode_look(None) is None and keep.decode_look("not base64!") is None
