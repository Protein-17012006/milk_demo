"""Answers ("what is this unit") and their stored form."""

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
