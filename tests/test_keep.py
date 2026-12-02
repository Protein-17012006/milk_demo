"""Answers ("what is this unit") and their stored form."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

import keep  # noqa: E402

NAMED = {"box_id": 1, "sku_id": "hot160", "box": [0, 0, 10, 10]}
BLANK = {"box_id": 2, "sku_id": None, "box": [0, 0, 10, 10]}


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


def test_reading_back_a_verdict_that_says_nothing_gives_none():
    assert keep.answer_of(NAMED, {"box_id": 1, "verdict": "bogus"}) is None
    assert keep.answer_of(NAMED, {"box_id": 1, "verdict": "wrong_sku"}) is None
    assert keep.answer_of(NAMED, {"box_id": 1}) is None


def test_what_counts_as_a_product():
    assert keep.is_product("hot160")
    assert not any(map(keep.is_product, (keep.NOT_OURS, keep.NOT_GOODS, keep.CANT_TELL)))


def test_the_keep_marker():
    assert keep.KEPT_BY == "keep"
