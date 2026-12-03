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


# --- lost boxes, kept marks, the check, a whole frame's plan ---

import copy  # noqa: E402
import hashlib  # noqa: E402

PREV = _frame(
    "TRN-C-20261203-08",
    "08:20",
    [_box(1, (100, 100, 40, 60)), _box(2, (300, 100, 40, 60)), _box(3, (500, 100, 40, 60))],
    [
        {"box_id": 1, "verdict": "wrong_sku", "true_sku_id": "original145"},
        {"box_id": 2, "verdict": "out_of_scope"},
        {"box_id": 3, "verdict": "not_product"},
    ],
)
NOW = "AUD-C-20261203-09"


def _now(boxes):
    return _frame(NOW, "09:10", boxes, status="pending")


def test_a_product_that_had_a_box_and_now_has_none_is_a_lost_spot():
    spots = keep.lost_spots(_now([]), PREV)
    assert spots == [
        keep.LostSpot("TRN-C-20261203-08#1", (100, 100, 40, 60), "original145", "TRN-C-20261203-08#1", "08:20")
    ]


def test_a_lost_spot_passes_on_the_source_of_a_kept_answer():
    prev = _frame(
        "AUD-C-20261203-08",
        "08:20",
        [_box(4, (100, 100, 40, 60))],
        [{"box_id": 4, "verdict": "wrong_sku", "true_sku_id": "original145", "kept_from": "TRN-C-20261203-06#1"}],
    )
    (spot,) = keep.lost_spots(_now([]), prev)
    assert (spot.lost_id, spot.source) == ("AUD-C-20261203-08#4", "TRN-C-20261203-06#1")


def test_a_box_at_the_same_place_is_not_a_lost_spot():
    assert keep.lost_spots(_now([_box(7, (104, 102, 40, 60), look=B)]), PREV) == []


def test_a_box_that_covers_the_centre_is_not_a_lost_spot_and_the_edge_counts():
    wide = _box(7, (0, 0, 400, 400))  # not the same place, but contains the centre (120, 130)
    assert keep.lost_spots(_now([wide]), PREV) == []
    edge = _box(7, (0, 0, 120, 130))  # centre exactly on the corner
    assert keep.lost_spots(_now([edge]), PREV) == []
    near = _box(7, (0, 0, 119, 130))
    assert len(keep.lost_spots(_now([near]), PREV)) == 1


def test_an_earlier_answer_cant_tell_or_not_ours_is_not_a_lost_spot():
    # boxes 2 (cant_tell) and 3 (not_product on a named box = not_ours) are not products
    assert [s.lost_id for s in keep.lost_spots(_now([]), PREV)] == ["TRN-C-20261203-08#1"]


def test_no_previous_frame_means_no_lost_spots_and_no_kept_marks():
    assert keep.lost_spots(_now([]), None) == []
    assert keep.kept_marks(_now([]), None) == []


def test_a_mark_is_kept_while_no_box_covers_it_and_dropped_when_one_does():
    prev = {
        **PREV,
        "missed": [
            {"sku_id": "hot160", "x": 700, "y": 50},
            {"sku_id": None, "look_alikes": ["a", "b"], "x": 120, "y": 130, "kept_from": "TRN-C-20261203-06"},
            {"sku_id": "cheese145", "x": 900, "y": 50},
        ],
    }
    frame = _now([_box(1, (100, 100, 40, 60)), _box(2, (880, 40, 20, 10))])  # covers the 2nd mark; 3rd on an edge
    assert keep.kept_marks(frame, prev) == [{"sku_id": "hot160", "x": 700, "y": 50, "kept_from": "TRN-C-20261203-08"}]
    assert "kept_from" not in prev["missed"][0]  # the input is not changed
    assert keep.kept_marks(_now([]), prev)[1] == {
        "sku_id": None,
        "look_alikes": ["a", "b"],
        "x": 120,
        "y": 130,
        "kept_from": "TRN-C-20261203-06",
    }


def _five_kept():
    boxes = [_box(i, (100 + 100 * i, 100, 40, 60)) for i in range(1, 6)]
    prev = _frame(
        "TRN-C-20261203-08",
        "08:20",
        boxes,
        [{"box_id": i, "verdict": "wrong_sku", "true_sku_id": "original145"} for i in range(1, 6)],
    )
    return prev, _frame("AUD-C-20261203-09", "09:10", boxes, status="pending")


def test_a_frame_with_five_kept_products_asks_one_of_them_again_the_same_one_each_time():
    prev, frame = _five_kept()
    frame["ai_boxes"].append(_box(9, (900, 100, 40, 60)))  # new: a person opens the frame anyway
    earlier = keep.units_of(prev)
    plan = keep.plan_frame(frame, earlier, prev, CAT)
    index = int(hashlib.sha256(frame["audit_id"].encode()).hexdigest(), 16) % 5
    assert plan.check == index + 1
    assert keep.plan_frame(frame, earlier, prev, CAT).check == plan.check
    asked = [b for b in plan.boxes if b.reason == "check"]
    assert len(asked) == 1 and asked[0].box_id == plan.check and asked[0].reason == "check"
    assert (asked[0].answer, asked[0].source, asked[0].time) == (
        "original145",
        f"TRN-C-20261203-08#{plan.check}",
        "08:20",
    )
    assert sum(b.state == "kept" for b in plan.boxes) == 4
    assert [b.reason for b in plan.boxes if b.box_id == 9] == ["new"]
    assert not plan.held and not keep.nothing_to_ask(plan)


def test_with_four_kept_products_and_a_new_box_there_is_no_check():
    prev, frame = _five_kept()
    prev["ai_boxes"] = prev["ai_boxes"][:4]
    prev["verdicts"] = prev["verdicts"][:4]
    frame["ai_boxes"] = frame["ai_boxes"][:4] + [_box(9, (900, 100, 40, 60))]
    plan = keep.plan_frame(frame, keep.units_of(prev), prev, CAT)
    assert plan.check is None and not plan.held
    assert [b.state for b in plan.boxes] == ["kept"] * 4 + ["ask"]


def test_a_frame_with_nothing_new_has_no_check_and_can_close():
    for count in (5, 12):
        boxes = [_box(i, (100 + 100 * i, 100, 40, 60)) for i in range(1, count + 1)]
        prev = _frame(
            "TRN-C-20261203-08",
            "08:20",
            boxes,
            [{"box_id": i, "verdict": "wrong_sku", "true_sku_id": "original145"} for i in range(1, count + 1)],
        )
        frame = _frame("AUD-C-20261203-09", "09:10", boxes, status="pending")
        plan = keep.plan_frame(frame, keep.units_of(prev), prev, CAT, run_before=0)
        assert plan.check is None and not plan.held
        assert all(b.state == "kept" for b in plan.boxes)
        assert keep.nothing_to_ask(plan)


def test_a_kept_cant_tell_answer_is_never_the_check():
    prev, frame = _five_kept()
    frame["ai_boxes"].append(_box(9, (900, 100, 40, 60)))
    prev["verdicts"] = [{"box_id": i, "verdict": "out_of_scope"} for i in range(1, 6)]
    plan = keep.plan_frame(frame, keep.units_of(prev), prev, CAT)
    assert plan.check is None and not plan.held


def _one_kept():
    prev = _frame(
        "TRN-C-20261203-08",
        "08:20",
        [_box(1, (100, 100, 40, 60))],
        [{"box_id": 1, "verdict": "wrong_sku", "true_sku_id": "original145"}],
    )
    return prev, _frame("AUD-C-20261203-09", "09:10", [_box(1, (100, 100, 40, 60))], status="pending")


def test_the_fifth_frame_in_a_row_that_could_close_is_held():
    prev, frame = _one_kept()
    earlier = keep.units_of(prev)
    held = keep.plan_frame(frame, earlier, prev, CAT, run_before=4)
    assert held.held and held.check == 1
    assert (held.boxes[0].state, held.boxes[0].reason, held.boxes[0].answer) == ("ask", "check", "original145")
    free = keep.plan_frame(frame, earlier, prev, CAT, run_before=3)
    assert not free.held and free.check is None and free.boxes[0].state == "kept"


def test_run_before_four_on_a_frame_with_a_new_box_is_not_held_and_the_check_follows_the_five_kept_rule():
    prev, frame = _five_kept()
    frame["ai_boxes"].append(_box(9, (900, 100, 40, 60)))
    plan = keep.plan_frame(frame, keep.units_of(prev), prev, CAT, run_before=4)
    assert not plan.held and plan.check is not None
    one, one_frame = _one_kept()
    one_frame["ai_boxes"].append(_box(9, (900, 100, 40, 60)))
    plan = keep.plan_frame(one_frame, keep.units_of(one), one, CAT, run_before=4)
    assert not plan.held and plan.check is None


def test_a_frame_that_asks_something_is_not_held_and_a_held_frame_without_candidates_has_no_check():
    prev, frame = _one_kept()
    frame["ai_boxes"].append(_box(2, (800, 100, 40, 60)))  # new: asked anyway
    plan = keep.plan_frame(frame, keep.units_of(prev), prev, CAT, run_before=9)
    assert not plan.held and plan.check is None
    empty = keep.plan_frame(_now([]), [], None, CAT, run_before=4)
    assert empty.held and empty.check is None and not keep.nothing_to_ask(empty)


def test_nothing_to_ask_is_true_for_an_all_kept_plan_false_with_a_lost_spot_and_false_when_held():
    prev, frame = _one_kept()
    earlier = keep.units_of(prev)
    assert keep.nothing_to_ask(keep.plan_frame(frame, earlier, prev, CAT))
    lost_prev = {**prev, "ai_boxes": prev["ai_boxes"] + [_box(2, (800, 100, 40, 60))]}
    lost_prev["verdicts"] = prev["verdicts"] + [{"box_id": 2, "verdict": "wrong_sku", "true_sku_id": "original145"}]
    plan = keep.plan_frame(frame, earlier, lost_prev, CAT)
    assert [s.lost_id for s in plan.lost] == ["TRN-C-20261203-08#2"] and not keep.nothing_to_ask(plan)
    assert not keep.nothing_to_ask(keep.plan_frame(frame, earlier, prev, CAT, run_before=4))
    assert not keep.nothing_to_ask(keep.FramePlan(boxes=[]))


def test_with_lost_on_false_a_lost_box_asks_nothing():
    prev, frame = _one_kept()
    prev["ai_boxes"].append(_box(2, (800, 100, 40, 60)))
    prev["verdicts"].append({"box_id": 2, "verdict": "wrong_sku", "true_sku_id": "original145"})
    earlier = keep.units_of(prev)
    assert keep.plan_frame(frame, earlier, prev, CAT, lost_on=True).lost
    plan = keep.plan_frame(frame, earlier, prev, CAT, lost_on=False)
    assert plan.lost == [] and keep.nothing_to_ask(plan)


def test_lost_spots_and_marks_of_a_product_outside_the_catalogue_are_dropped():
    prev, frame = _one_kept()
    prev["ai_boxes"].append(_box(2, (800, 100, 40, 60)))
    prev["verdicts"].append({"box_id": 2, "verdict": "wrong_sku", "true_sku_id": "gone100"})
    prev["missed"] = [{"sku_id": "gone100", "x": 5, "y": 5}, {"sku_id": None, "look_alikes": ["a"], "x": 6, "y": 6}]
    plan = keep.plan_frame(frame, keep.units_of(prev), prev, CAT)
    assert plan.lost == []
    assert [m["x"] for m in plan.marks] == [6]
    assert all(m["kept_from"] == "TRN-C-20261203-08" for m in plan.marks)


CURRENT = [["bbq150", "cheese145", "hot160", "original145"], ["TMP-MLK-TH-01", "TMP-MLK-TH-02"]]  # look-alike groups


def test_a_kept_flavour_not_visible_mark_carries_its_whole_current_group():  # Ruling R39
    prev, frame = _one_kept()
    # marked when the group had three flavours; Barbecue joined it since
    prev["missed"] = [{"sku_id": None, "look_alikes": ["cheese145", "hot160", "original145"], "x": 6, "y": 6}]
    plan = keep.plan_frame(frame, keep.units_of(prev), prev, CAT, groups=CURRENT)
    assert plan.marks == [
        {
            "sku_id": None,
            "look_alikes": ["bbq150", "cheese145", "hot160", "original145"],
            "x": 6,
            "y": 6,
            "kept_from": "TRN-C-20261203-08",
        }
    ]
    # a mark already of the whole group stays as it is; the groups' order is the order kept
    prev["missed"] = [{"sku_id": None, "look_alikes": ["original145", "bbq150", "hot160", "cheese145"], "x": 6, "y": 6}]
    assert keep.plan_frame(frame, [], prev, CAT, groups=CURRENT).marks[0]["look_alikes"] == CURRENT[0]


def test_a_flavour_not_visible_mark_that_fits_no_current_group_is_not_kept():  # Ruling R39
    prev, frame = _one_kept()
    prev["missed"] = [
        {"sku_id": None, "look_alikes": ["hot160", "TMP-MLK-TH-01"], "x": 1, "y": 1},  # spans two groups
        {"sku_id": None, "look_alikes": ["gone100", "hot160"], "x": 2, "y": 2},  # a product no longer in any group
        {"sku_id": None, "look_alikes": [], "x": 3, "y": 3},  # no labels
        {"sku_id": None, "x": 4, "y": 4},  # no list
        {"sku_id": "hot160", "x": 5, "y": 5},  # a product: the catalogue decides, as before
    ]
    plan = keep.plan_frame(frame, keep.units_of(prev), prev, CAT, groups=CURRENT)
    assert [m["x"] for m in plan.marks] == [5]
    assert keep.plan_frame(frame, [], prev, CAT, groups=[]).marks == [plan.marks[0]]  # no group at all: none kept
    # without groups (callers that do not know them) a mark without a product is kept as it was
    assert [m["x"] for m in keep.plan_frame(frame, [], prev, CAT).marks] == [1, 2, 3, 4, 5]


def test_a_look_is_decoded_once_and_the_cache_gives_the_same_values():  # Ruling R37
    raw = base64.b64decode(A)
    norm = sum(b * b for b in raw) ** 0.5
    keep._decoded.cache_clear()
    first = keep.decode_look(A)
    assert first == tuple(b / norm for b in raw)
    assert keep.decode_look(A) == first and keep.decode_look(B) != first
    info = keep._decoded.cache_info()
    assert (info.misses, info.hits, info.maxsize) == (2, 1, keep.LOOK_CACHE)
    # bad text and no text decode to nothing, cached or not; something that is not text never reaches the cache
    for bad in ("not base64!", "QUJD", None, ["A"], 7):
        assert keep.decode_look(bad) is None and keep.decode_look(bad) is None
    assert keep._decoded.cache_info().currsize == 4


def test_plan_frame_changes_none_of_its_arguments():
    prev, frame = _five_kept()
    prev["missed"] = [{"sku_id": "hot160", "x": 5, "y": 5}]
    earlier = keep.units_of(prev)
    before = copy.deepcopy((prev, frame, earlier, CAT))
    keep.plan_frame(frame, earlier, prev, CAT, run_before=4)
    assert (prev, frame, earlier, CAT) == before


# --- Ruling R24: a Right given while the name was shown is not an answer about the flavour ---


def _hidden(label):  # the look-alike rules: these names are shown hidden
    return label in CAT


def test_a_right_given_with_the_name_shown_on_a_look_alike_box_is_no_unit():
    boxes = [_box(1, (100, 100, 40, 60)), _box(2, (300, 100, 40, 60), sku="TMP-MLK-TH-00")]  # hot160 hidden, TH not

    def units(verdicts, *hidden):
        frame = _frame("TRN-C-20261203-06", "06:20", boxes, verdicts)
        return [(u.source, u.answer) for u in keep.units_of(frame, *hidden)]

    shown = {"box_id": 1, "verdict": "correct"}  # the person (or a machine) saw "hot160" and said Right: a mask
    one = "TRN-C-20261203-06#1"
    assert units([shown], _hidden) == []
    assert units([{**shown, "blind": True}], _hidden) == [(one, "hot160")]  # picked without seeing the name
    assert units([{"box_id": 1, "verdict": "wrong_sku", "true_sku_id": "original145"}], _hidden) == [
        (one, "original145")
    ]
    assert units([{"box_id": 1, "verdict": "not_product"}], _hidden) == [(one, keep.NOT_OURS)]
    assert units([{"box_id": 1, "verdict": "out_of_scope"}], _hidden) == [(one, keep.CANT_TELL)]
    assert units([{"box_id": 2, "verdict": "correct"}], _hidden) == [("TRN-C-20261203-06#2", "TMP-MLK-TH-00")]
    # without the rules, as before
    assert units([shown]) == units([shown], None) == [(one, "hot160")]


def test_a_right_given_with_the_name_shown_on_a_look_alike_box_is_not_a_lost_spot():
    prev = _frame(
        "TRN-C-20261203-08",
        "08:20",
        [_box(1, (100, 100, 40, 60)), _box(2, (300, 100, 40, 60))],
        [{"box_id": 1, "verdict": "correct"}, {"box_id": 2, "verdict": "correct", "blind": True}],
    )
    assert [s.lost_id for s in keep.lost_spots(_now([]), prev, _hidden)] == ["TRN-C-20261203-08#2"]
    assert [s.lost_id for s in keep.lost_spots(_now([]), prev)] == ["TRN-C-20261203-08#1", "TRN-C-20261203-08#2"]
    # the plan of a whole frame passes the rules on to its lost spots
    assert [s.lost_id for s in keep.plan_frame(_now([]), [], prev, CAT, hidden=_hidden).lost] == ["TRN-C-20261203-08#2"]
    assert len(keep.plan_frame(_now([]), [], prev, CAT).lost) == 2
