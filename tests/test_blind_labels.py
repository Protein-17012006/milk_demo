"""Boxes shown without the model's name, and the answers people give on them (spec
docs/superpowers/specs/2026-11-28-blind-flavour-labels-design.md)."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

from blind_labels import (  # noqa: E402
    NONE,
    find_group,
    group_name,
    look_alike_groups,
    missed_groups,
    normalise_answers,
    serve_boxes,
    serve_verdicts,
)

TH = "TH true MILK Sữa Tươi Tiệt Trùng 180ml (Có đường + Ít đường)"


def row(alias: str, name: str, brand: str | None = "Slide", category: str = "Snacks", **extra) -> dict:
    """One SKU master row as the table holds it."""
    return {"model_alias": alias, "sku_id": name, "brand": brand, "category": category, **extra}


MASTERS = [
    row("original145", "Slide Original 145g"),
    row("cheese145", "Slide Cheese 145g"),
    row("hot160", "Slide Hot & Spicy 160g"),
    row("sourcream150", "Slide Sour Cream & Onion 150g"),
    row("TMP-MLK-TH-00", TH, brand="TH true MILK", category="Milk"),
    row("TMP-MLK-TH-01", "TH true MILK Có Đường 180ml", brand="TH true MILK", category="Milk", merged_into=TH),
    row("TMP-MLK-TH-02", "TH true MILK Ít Đường 180ml", brand="TH true MILK", category="Milk", merged_into=TH),
]
# product-name order: Cheese, Hot & Spicy, Original, Sour Cream & Onion
SLIDE = ["cheese145", "hot160", "original145", "sourcream150"]
LOOK = look_alike_groups(MASTERS, {})


def test_flavours_of_one_brand_hide_their_name_and_a_merged_brand_does_not():
    assert all(LOOK.hidden(s) for s in SLIDE) and LOOK.choices("hot160") == SLIDE
    assert not LOOK.hidden("TMP-MLK-TH-00") and not LOOK.hidden("TMP-MLK-TH-01") and not LOOK.hidden(None)


def test_a_product_no_longer_sold_or_without_a_brand_stands_alone():
    look = look_alike_groups(
        [
            row("cheese145", "Slide Cheese 145g", is_active=False),
            row("hot160", "Slide Hot & Spicy 160g"),
            row("x1", "X", brand=None),
        ],
        {},
    )
    assert not look.hidden("hot160") and not look.hidden("x1") and not look.hidden("cheese145")


def test_labels_the_master_lacks_come_from_the_default_table():
    defaults = {"original145": {"sku_id": "Slide Original 145g", "brand": "Slide", "category": "Snacks"}}
    assert look_alike_groups([row("hot160", "Slide Hot & Spicy 160g")], defaults).choices("hot160") == [
        "hot160",
        "original145",
    ]


def test_a_named_slide_box_is_served_without_its_name():
    boxes = [
        {"box_id": 1, "sku_id": "hot160", "conf": 0.9, "box": [1, 2, 3, 4]},
        {"box_id": 2, "sku_id": "TMP-MLK-TH-00", "conf": 0.8, "box": [5, 6, 7, 8]},
    ]
    served = serve_boxes(boxes, LOOK)
    assert served[0] == {
        "box_id": 1,
        "sku_id": None,
        "conf": 0.9,
        "box": [1, 2, 3, 4],
        "needs_flavour": True,
        "look_alikes": SLIDE,
    }
    assert served[1] == boxes[1] and boxes[0]["sku_id"] == "hot160"


def test_a_disputed_box_gets_the_flavours_of_both_names():
    box = {
        "box_id": 3,
        "sku_id": None,
        "needs_flavour": True,
        "src": "both",
        "live_sku": "TMP-MLK-TH-00",
        "cand_sku": "hot160",
        "conf": 0.7,
        "box": [0, 0, 1, 1],
    }
    assert serve_boxes([box], LOOK)[0]["look_alikes"] == [*SLIDE, "TMP-MLK-TH-00"]


def test_with_blind_off_nothing_changes():
    boxes = [{"box_id": 1, "sku_id": "hot160", "conf": 0.9, "box": [1, 2, 3, 4]}]
    assert serve_boxes(boxes, NONE) == boxes
    assert serve_verdicts(boxes, [{"box_id": 1, "verdict": "correct"}], NONE) == [{"box_id": 1, "verdict": "correct"}]


def test_a_picked_flavour_is_stored_as_the_model_right_or_wrong_and_marked_blind():
    boxes = [{"box_id": i, "sku_id": "hot160"} for i in (1, 2, 3)] + [{"box_id": 4, "sku_id": "TMP-MLK-TH-00"}]
    got = normalise_answers(
        boxes,
        [
            {"box_id": 1, "verdict": "wrong_sku", "true_sku_id": "hot160"},
            {"box_id": 2, "verdict": "wrong_sku", "true_sku_id": "original145"},
            {"box_id": 3, "verdict": "out_of_scope"},
            {"box_id": 4, "verdict": "correct"},
        ],
        LOOK,
    )
    assert got == [
        {"box_id": 1, "verdict": "correct", "blind": True},
        {"box_id": 2, "verdict": "wrong_sku", "true_sku_id": "original145", "blind": True},
        {"box_id": 3, "verdict": "out_of_scope", "blind": True},
        {"box_id": 4, "verdict": "correct"},
    ]


def test_a_right_from_a_browser_that_saw_the_name_is_kept_without_the_mark():
    assert normalise_answers([{"box_id": 1, "sku_id": "hot160"}], [{"box_id": 1, "verdict": "correct"}], LOOK) == [
        {"box_id": 1, "verdict": "correct"}
    ]


def test_naming_the_model_own_name_as_the_right_sku_means_right_even_with_blind_off():
    assert normalise_answers(
        [{"box_id": 1, "sku_id": "hot160"}], [{"box_id": 1, "verdict": "wrong_sku", "true_sku_id": "hot160"}], NONE
    ) == [{"box_id": 1, "verdict": "correct"}]


def test_an_answer_on_a_disputed_box_is_marked_blind_and_never_turned_into_right():
    got = normalise_answers(
        [{"box_id": 1, "sku_id": None, "needs_flavour": True}],
        [{"box_id": 1, "verdict": "wrong_sku", "true_sku_id": "hot160"}],
        LOOK,
    )
    assert got == [{"box_id": 1, "verdict": "wrong_sku", "true_sku_id": "hot160", "blind": True}]


def test_reopening_shows_only_answers_given_without_the_name():
    boxes = [{"box_id": i, "sku_id": "hot160"} for i in (1, 2, 3)] + [{"box_id": 4, "sku_id": "TMP-MLK-TH-00"}]
    stored = [
        {"box_id": 1, "verdict": "correct", "blind": True},
        {"box_id": 2, "verdict": "wrong_sku", "true_sku_id": "original145", "blind": True},
        {"box_id": 3, "verdict": "correct"},  # given while the name showed
        {"box_id": 4, "verdict": "correct"},
    ]
    assert serve_verdicts(boxes, stored, LOOK) == [
        {"box_id": 1, "verdict": "wrong_sku", "true_sku_id": "hot160", "blind": True},
        {"box_id": 2, "verdict": "wrong_sku", "true_sku_id": "original145", "blind": True},
        {"box_id": 4, "verdict": "correct"},
    ]


def test_a_missed_can_can_be_marked_with_each_group_of_two_or_more():
    assert missed_groups(LOOK) == [{"look_alikes": SLIDE, "name": "Slide — flavour not visible"}]  # TH stands alone


def test_a_group_is_found_whatever_the_order_of_its_labels():
    assert find_group(LOOK, list(reversed(SLIDE))) == SLIDE
    assert find_group(LOOK, ["cheese145", "hot160"]) is None  # not a whole group
    assert find_group(LOOK, ["TMP-MLK-TH-00"]) is None  # one product is no group
    assert group_name(LOOK, SLIDE) == "Slide — flavour not visible"
    assert group_name(LOOK, ["no-such-label"]) == "Flavour not visible"
