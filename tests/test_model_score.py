"""The Model page's score, groups of lost units, products and trust numbers, on four anonymous labelled days."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

import compare
import model_score as ms
from model_page_sample import AGENT, DAYS, PLAN, lines, photos

from training.store_view import agent_answers

NOT_MARKED = ["AUD-CAM-T-20260308-06", "AUD-CAM-T-20260308-07"]


@pytest.fixture(scope="module")
def counted():
    return ms.looked_for_missed(photos())[0]


@pytest.fixture(scope="module")
def located(counted):
    return ms.locate(counted, lines())


def day_of(photo):
    return photo["capture_timestamp"][:10]


def box(sku, x, y, verdict="correct", true=None, i=1):
    return ({"box_id": i, "sku_id": sku, "conf": 0.9, "box": [x - 10, y - 10, 20, 20]}), {
        "box_id": i,
        "verdict": verdict,
        **({"true_sku_id": true} if true else {}),
    }


def photo(day, hour, by="a@example.com", boxes=(), missed=(), **extra):
    pairs = [box(*b, i=i) if isinstance(b, tuple) else b for i, b in enumerate(boxes, start=1)]
    return {
        "audit_id": f"AUD-{day}-{hour:02d}-{by[:1]}",
        "capture_timestamp": f"{day}T{hour:02d}:00:00+07:00",
        "labeled_by": by,
        "misses_checked": True,
        "ai_boxes": [p[0] for p in pairs],
        "verdicts": [p[1] for p in pairs],
        "missed": [{"sku_id": sku, "x": x, "y": y} for sku, x, y in missed],
        **extra,
    }


ONE = (("p1", 100, 100),)  # one box named right


# --- who and what -----------------------------------------------------------------------------------------------


def test_the_agent_name_is_the_one_the_labelling_tool_writes():
    assert ms.AGENT == agent_answers.AGENT == AGENT
    assert ms.labeller_kind({"labeled_by": AGENT}) == "agent"
    assert ms.labeller_kind({"labeled_by": "a@example.com"}) == "person"


def test_goods_are_units_with_a_flavour():
    assert ms.has_goods(photo("2026-03-01", 7, boxes=ONE))
    assert not ms.has_goods(photo("2026-03-01", 7))
    assert not ms.has_goods(photo("2026-03-01", 7, missed=((None, 1, 1),)))


# --- which photos can count missed units ------------------------------------------------------------------------


def test_two_photos_of_the_sample_cannot_count_missed_units():
    kept, dropped = ms.looked_for_missed(photos()[::-1])
    assert [a["audit_id"] for a in dropped] == NOT_MARKED
    assert len(kept) == len(photos()) - 2
    assert [a["capture_timestamp"] for a in kept] == sorted(a["capture_timestamp"] for a in kept)


def test_they_count_again_when_nobody_else_marked_a_missed_unit_that_day():
    alone = [a for a in photos() if not (day_of(a) == "2026-03-08" and a["labeled_by"] == AGENT)]
    kept, dropped = ms.looked_for_missed(alone)
    assert dropped == []
    assert set(NOT_MARKED) <= {a["audit_id"] for a in kept}


def test_three_goods_photos_without_a_mark_are_not_counted():
    three = [photo("2026-03-01", h, boxes=ONE) for h in (7, 8, 9)]
    assert ms.looked_for_missed(three) == ([], three)
    assert ms.looked_for_missed(three[:2]) == (three[:2], [])


@pytest.mark.parametrize("spoil", [{"keep_closed": True}, {"misses_checked": False}])
def test_a_closed_or_unchecked_photo_drops_its_labellers_day(spoil):
    group = [photo("2026-03-01", 7, boxes=ONE, missed=(("p1", 5, 5),)), photo("2026-03-01", 8, boxes=ONE, **spoil)]
    other = photo("2026-03-02", 8, boxes=ONE)
    assert ms.looked_for_missed([*group, other]) == ([other], group)


# --- the score --------------------------------------------------------------------------------------------------


def test_score_of_the_sample(counted):
    s = ms.score(counted)
    assert (s["right"], s["missed"], s["wrong_name"], s["of"]) == (597, 128, 14, 739)
    assert s["per_100"] == [80.8, 17.3, 1.9]
    assert s["likely_by_day"] == [0.7051, 0.8667]
    assert s["too_hidden_to_name"] == 76
    assert (s["photos_with_goods"], s["photos"], s["days"]) == (52, 57, 4)
    assert (s["from"], s["to"]) == (DAYS[0], DAYS[-1])
    assert s["labelled_by"] == {"agent": 52}
    assert s["people"] == 0
    assert ms.state_of(s) == "early"


def test_score_of_nothing():
    s = ms.score([])
    assert (s["right"], s["missed"], s["wrong_name"], s["of"], s["photos"], s["days"]) == (0, 0, 0, 0, 0, 0)
    assert s["per_100"] is None and s["likely_by_day"] is None and s["from"] is None and s["to"] is None
    assert s["labelled_by"] == {} and s["people"] == 0
    assert ms.state_of(s) == "none"


@pytest.mark.parametrize(
    "goods, days, without, asked, state",
    [
        (29, 9, 0, False, "none"),
        (99, 2, 0, False, "none"),
        (30, 3, 0, False, "early"),
        (30, 6, 7, False, "early"),
        (30, 7, 0, False, "full"),
        (30, 7, 8, False, "old"),
        (30, 7, 0, True, "old"),
        (5, 1, 30, True, "none"),
    ],
)
def test_states(goods, days, without, asked, state):
    assert ms.state_of({"photos_with_goods": goods, "days": days}, without, asked) == state


def test_each_day(counted):
    expected = {
        "2026-03-02": (115, 11, 5, 131, 5, 15, 16, 0),
        "2026-03-06": (151, 26, 1, 178, 20, 13, 16, 0),
        "2026-03-07": (214, 35, 3, 252, 40, 15, 16, 0),
        "2026-03-08": (117, 56, 5, 178, 11, 9, 11, 2),
    }
    for day, want in expected.items():
        row = ms.labelled_day([a for a in photos() if day_of(a) == day])
        assert row["state"] == "scored"
        got = tuple(row[k] for k in ("right", "missed", "wrong_name", "of", "too_hidden_to_name"))
        assert got + (row["photos_with_goods"], row["photos"], row["photos_not_marked"]) == want, day
        assert sum(p["of"] for p in row["by_product"].values()) == row["of"]
        assert sum(p["right"] for p in row["by_product"].values()) == row["right"]
        assert row["labelled_by"] == {"agent": row["photos_with_goods"]}


def test_days_without_a_score():
    assert ms.labelled_day([])["state"] == "not_labelled"
    empty = ms.labelled_day([photo("2026-03-01", 7)])
    assert (empty["state"], empty["of"], empty["photos"], empty["photos_not_marked"]) == ("no_goods", None, 1, 0)
    unmarked = ms.labelled_day([photo("2026-03-01", h, boxes=ONE) for h in (7, 8, 9)])
    assert (unmarked["state"], unmarked["right"], unmarked["photos"], unmarked["photos_not_marked"]) == (
        "not_marked",
        None,
        3,
        3,
    )


# --- one round, one labeller ------------------------------------------------------------------------------------


def test_only_the_newest_round_of_two_labellers():
    old = [photo(f"2026-03-0{d}", h, by="a@example.com", boxes=ONE) for d in (1, 2) for h in range(7, 17)]
    new = [photo(f"2026-03-0{d}", h, by="b@example.com", boxes=ONE) for d in (5, 6, 7) for h in range(7, 17)]
    assert ms.one_round([*old, *new]) == new
    # two rounds that are both too small for a score count together: 4 days, 40 photos, two people
    assert ms.one_round([*old, *new[:20]]) == [*old, *new[:20]]


def test_a_day_without_goods_does_not_cut_the_round_and_14_days_at_most():
    held = [photo(f"2026-03-{d:02d}", 7, boxes=ONE) for d in range(1, 21) if d != 15]
    bare = photo("2026-03-15", 7)
    got = ms.one_round([*held, bare])
    assert {day_of(a) for a in got} == {f"2026-03-{d:02d}" for d in range(6, 21)}
    assert bare in got
    assert ms.one_round([]) == []


def shared(day, **by):
    """A day of photos with goods: how many each labeller did (a=7, b=6)."""
    who = [f"{name}@example.com" for name, n in by.items() for _ in range(n)]
    return [photo(day, hour, by=email, boxes=ONE) for hour, email in enumerate(who)]


def test_a_newest_day_that_two_people_shared_waits_outside_the_round():
    # as on 13 December: 44 photos of 52 by one labeller, and the newest day shared
    old = [p for d in (1, 2, 3) for p in shared(f"2026-03-0{d}", a=13)]
    split = shared("2026-03-04", a=5, b=8)
    assert ms.one_round([*old, *split]) == old
    assert ms.score(ms.one_round([*old, *split]))["photos_with_goods"] == 39


def test_85_percent_is_one_labeller_and_less_is_not():
    first = shared("2026-03-01", a=10)
    assert ms.one_round([*first, *shared("2026-03-02", a=7, b=3)]) != first  # 17 of 20
    assert ms.one_round([*first, *shared("2026-03-02", a=6, b=4)]) == first  # 16 of 20
    hundred = [p for d in range(1, 5) for p in shared(f"2026-03-0{d}", a=21, b=4)]  # 84 of 100
    assert not ms.same_labeller(hundred, hundred)


def test_a_round_may_reach_back_over_a_newest_day_that_is_not_one_labellers():
    old, new = shared("2026-03-01", a=16), shared("2026-03-02", a=3, b=1)  # 3 of 4, then 19 of 20
    assert ms.one_round([*old, *new]) == [*old, *new]


def test_an_old_round_does_not_stand_in_for_newer_days_for_ever():
    old = [p for d in range(1, 5) for p in shared(f"2026-03-{d:02d}", a=14)]
    new = [p for d in range(10, 26) for p in shared(f"2026-03-{d:02d}", b=8, c=8)]  # two others share every day
    used = [{day_of(p) for p in ms.one_round([*old, *new[: 16 * n]])} for n in (1, 2, 3, 16)]
    assert used[0] == used[1] == {f"2026-03-0{d}" for d in range(1, 5)}  # one or two such days wait
    assert used[2] == used[0] | {"2026-03-10", "2026-03-11", "2026-03-12"}  # three of them and 30 photos count
    assert used[3] == {f"2026-03-{d}" for d in range(12, 26)}  # the latest 14
    # one day that one person did alone is no round of its own
    alone = shared("2026-03-26", b=15)
    assert len({day_of(p) for p in ms.one_round([*old, *new, *alone])}) == 14


def test_a_new_labellers_round_takes_over_when_it_is_enough_for_a_score():
    old = [p for d in range(1, 5) for p in shared(f"2026-03-0{d}", a=14)]
    new = [p for d in range(5, 8) for p in shared(f"2026-03-0{d}", b=14)]
    assert ms.one_round([*old, *new[:28]]) == old  # two days
    assert ms.one_round([*old, *new]) == new  # three days, 42 photos


def test_two_people_who_take_turns_by_the_day_have_a_score_together():
    days = [p for d in range(1, 9) for p in shared(f"2026-03-0{d}", **{"ab"[d % 2]: 14})]
    assert ms.one_round(days) == days


def test_days_that_are_always_shared_still_have_a_score():
    days = [p for d in range(1, 17) for p in shared(f"2026-03-{d:02d}", a=2, b=2)]
    got = ms.one_round(days)
    assert {day_of(p) for p in got} == {f"2026-03-{d:02d}" for d in range(3, 17)}  # the latest 14
    assert ms.score(got)["people"] == 2 and not ms.same_labeller(got, got)


def test_same_labeller():
    a = [photo("2026-03-01", h, boxes=ONE) for h in range(7, 17)]
    b = [photo("2026-03-02", h, by="b@example.com", boxes=ONE) for h in range(7, 17)]
    assert ms.same_labeller(a, a[:5])
    assert not ms.same_labeller(a, b)
    assert not ms.same_labeller(a, [*a[:8], *b[:2]])
    assert not ms.same_labeller(a, [])


def test_a_unit_only_the_candidate_drew_is_no_mark_of_the_labeller():
    # three photos, not one missed unit marked by hand; on one the person named a box that only the candidate drew
    frames = [photo("2026-03-01", hour, boxes=ONE) for hour in (7, 8, 9)]
    alone, answer = box("p2", 500, 500, "wrong_sku", "p2", i=2)
    both = {"needs_flavour": False, "src": "both"}
    frames[0].update(
        candidate_version="cand-1",
        ai_boxes=[
            {**frames[0]["ai_boxes"][0], **both},
            {**alone, "needs_flavour": True, "src": "cand", "sku_id": None},
        ],
        verdicts=[*frames[0]["verdicts"], answer],
    )
    views = [compare.split_audit(f)[0] for f in frames]
    assert [len(v["missed"]) for v in views] == [1, 0, 0]
    assert ms.looked_for_missed(views) == ([], views)
    # and it does not make another labeller's photos of that day look unmarked
    other = photo("2026-03-01", 12, by="b@example.com", boxes=ONE)
    assert ms.looked_for_missed([*views[:2], other])[0] == [*views[:2], other]
    # once a unit is marked by hand on that day, the candidate's unit counts as missed
    frames[1]["missed"] = [{"sku_id": "p1", "x": 9, "y": 9}]
    views = [compare.split_audit(f)[0] for f in frames]
    assert ms.score(ms.looked_for_missed(views)[0])["missed"] == 2


def test_the_three_numbers_out_of_100_add_up():
    assert ms.of_100(1456, 315, 48) == [80, 17, 3]
    assert ms.of_100(117, 56, 5) == [66, 31, 3]  # 65.7, 31.5, 2.8: rounded one by one they make 101
    assert ms.of_100(180, 27, 14) == [81, 12, 7]  # and here 99
    assert ms.of_100(5, 0, 0) == [100, 0, 0] and ms.of_100(0, 3, 0) == [0, 100, 0]
    assert ms.of_100(0, 0, 0) is None
    assert ms.score([])["of_100"] is None


def test_a_day_whose_units_nobody_could_name_is_no_day_without_goods(counted):
    hidden = [photo("2026-03-03", hour, by=AGENT, missed=((None, 1, 1), (None, 90, 90))) for hour in (7, 8, 9)]
    row = ms.labelled_day(hidden)
    assert (row["state"], row["too_hidden_to_name"], row["right"]) == ("no_goods", 6, None)
    groups = ms.groups(
        ms.locate([*counted, *hidden], [*lines(), {**lines()[0], "from": "2026-03-03", "to": "2026-03-03"}])
    )
    assert list(groups[0]["by_day"]) == list(DAYS)  # no empty column for it


@pytest.mark.parametrize(("units", "hours", "whole_day"), [(10, 3, True), (9, 3, False), (10, 2, False)])
def test_a_product_at_0_all_day_needs_ten_units_in_three_photos(units, hours, whole_day):
    marks = [tuple(("p1", 100 * i, 100) for i in range(units) if i % hours == h) for h in range(hours)]
    day = [photo("2026-03-02", 7 + h, missed=marks[h]) for h in range(hours)]
    keys = {u["group"] for u in ms.locate(day, lines())}
    assert (keys == {"all_day:p1"}) is whole_day


def test_the_weakest_product_needs_thirty_boxes():
    boxes = [("p1", 60 * i, 100, *(("wrong_sku", "p2") if i < 5 else ())) for i in range(30)]
    good = [("p2", 60 * i, 400) for i in range(30)]
    weak = ms.trust([photo("2026-03-01", 7, boxes=[*boxes, *good])], set())["weakest"]
    assert weak == {"sku": "p1", "right": 25, "of": 30}
    assert ms.trust([photo("2026-03-01", 7, boxes=[*boxes[:29], *good])], set())["weakest"]["sku"] == "p2"


@pytest.mark.parametrize(
    ("p1_right", "p2_missed", "without"),
    [
        (30, 4, 100.0),  # 30 of 34 is 88.2: the day would be 11.8 points higher, and 30 units are left
        (29, 4, None),  # 29 are too few to speak of
        (30, 3, None),  # 90.9: less than 10 points
    ],
)
def test_the_limits_of_a_product_that_pulls_a_day_down(p1_right, p2_missed, without):
    boxes = [("p1", 60 * i, 100) for i in range(p1_right)]
    day = [photo("2026-03-01", 7, boxes=boxes, missed=[("p2", 60 * i, 400) for i in range(p2_missed)])]
    got = ms.product_that_pulls(ms.locate(day, []))
    assert got == ({"sku": "p2", "without": without} if without else None)


@pytest.mark.parametrize(("moved", "one_place"), [(45, True), (46, False)])
def test_a_unit_stands_in_one_place_when_it_moves_45_pixels_at_most(moved, one_place):
    day = [photo("2026-03-01", 7, boxes=ONE), photo("2026-03-01", 8, boxes=(("p1", 100 + moved, 100),))]
    assert (len({u["place"] for u in ms.locate(day, [])}) == 1) is one_place


# --- places on the picture --------------------------------------------------------------------------------------


def test_line_for_takes_the_newest_line_that_covers_the_day():
    old = {"from": "2026-03-01", "edge": [], "back": []}
    new = {"from": "2026-03-05", "to": "2026-03-06", "edge": [], "back": []}
    assert ms.line_for([new, old], "2026-03-06") is new
    assert ms.line_for([new, old], "2026-03-07") is old
    assert ms.line_for([new, old], "2026-02-28") is None


def test_zones_also_beyond_both_ends_of_the_lines():
    line = {"edge": [[100, 500], [200, 600], [300, 500]], "back": [[100, 300], [200, 320]]}
    assert ms.zone_of(150, 551, line) == "lower"
    assert ms.zone_of(150, 549, line) == "front"
    assert ms.zone_of(0, 401, line) == "lower"  # the first segment runs on: y 400 at x 0
    assert ms.zone_of(0, 399, line) == "front"
    assert ms.zone_of(400, 401, line) == "lower"  # and the last: y 400 at x 400
    assert ms.zone_of(400, 370, line) == "front"
    assert ms.zone_of(400, 339, line) == "back"  # y 360 at x 400
    assert ms.zone_of(400, 361, line) == "front"
    assert ms.zone_of(0, 279, line) == "back"  # y 280 at x 0


def test_one_unit_keeps_its_place_through_a_day():
    day = [
        photo("2026-03-01", 7, boxes=(("p1", 100, 100), ("p1", 200, 100))),
        photo("2026-03-01", 8, boxes=(("p1", 240, 100), ("p1", 140, 100))),  # 40 px on: the same two units
        photo("2026-03-01", 9, boxes=(("p1", 186, 100),)),  # 46 px from the nearer: a new one
    ]
    assert [u["place"] for u in ms.locate(day, [])] == [
        "20260301-0",
        "20260301-1",
        "20260301-1",
        "20260301-0",
        "20260301-2",
    ]


def test_without_a_line_there_is_no_zone_and_no_split():
    day = [photo("2026-03-01", 7, boxes=(("p1", 1, 1), ("p1", 9, 9, "wrong_sku", "p2")), missed=(("p2", 500, 5),))]
    units = ms.locate(day, [])
    assert [(u["result"], u["zone"], u["group"]) for u in units] == [
        ("right", None, None),
        ("wrong_name", None, "something_else"),
        ("missed", None, None),
    ]
    assert ms.groups(units) is None


def test_a_unit_as_it_is_located():
    day = [photo("2026-03-01", 7, boxes=(("p1", 100, 100, "wrong_sku", "p2"),), missed=((None, 800, 100),))]
    wrong, hidden = ms.locate(day, [])
    assert wrong == {
        "photo": "AUD-2026-03-01-07-a",
        "day": "2026-03-01",
        "hour": 7,
        "x": 100,
        "y": 100,
        "sku": "p2",
        "said": "p1",
        "result": "wrong_name",
        "zone": None,
        "place": "20260301-0",
        "group": "something_else",
    }
    assert (hidden["result"], hidden["sku"], hidden["said"], hidden["group"]) == ("hidden", None, None, None)


# --- groups of lost units ---------------------------------------------------------------------------------------


def test_five_groups_of_the_sample(located):
    got = ms.groups(located)
    assert [g["key"] for g in got] == ["back", "all_day:p6", "lower", "something_else", "front"]
    back, gone, lower, other, front = got

    def numbers(g):
        return g["lost"], g["of"], g["places"], g["photos"], g["too_hidden_here"], [g["by_day"][d] for d in DAYS]

    assert numbers(back) == (51, 199, 14, 32, 72, [[1, 14], [10, 55], [29, 60], [11, 70]])
    assert numbers(gone) == (36, 80, 4, 9, 0, [[0, 0], [0, 0], [0, 44], [36, 36]])
    assert numbers(lower) == (33, 52, 6, 25, 4, [[2, 9], [16, 19], [6, 15], [9, 9]])
    assert numbers(other) == (14, 611, 8, 12, 0, [[5, 120], [1, 152], [3, 217], [5, 122]])
    assert numbers(front) == (8, 408, 2, 6, 0, [[8, 108], [0, 104], [0, 133], [0, 63]])
    assert gone["sku"] == "p6" and gone["zero_days"] == ["2026-03-08"]
    assert back["sku"] is None and "zero_days" not in back and "by_time" not in back
    assert other["by_time"] == {"before_17": [14, 490], "from_17": [0, 121]}
    assert [g["per_100"] for g in got] == [6.9, 4.9, 4.5, 1.9, 1.1]
    assert sum(g["lost"] for g in got) == 142 == 128 + 14


def test_one_day_without_a_line_and_nothing_is_split_by_place(counted):
    assert ms.groups(ms.locate(counted, lines()[1:])) is None
    assert ms.groups([]) == []


def test_pictures_start_at_the_place_lost_most_and_in_its_middle(located):
    got = ms.pictures(located, "back")
    assert len(got) == 51
    assert [p["lost_in"] for p in got] == sorted((p["lost_in"] for p in got), reverse=True)
    assert all(p["there_in"] >= p["lost_in"] for p in got)
    assert set(got[0]) == {"photo", "x", "y", "lost_in", "there_in"}


def test_pictures_order_inside_and_between_places():
    def day(d, lost_hours):
        return [
            photo(d, h, boxes=(("p2", 900, 900),), missed=(("p1", 100, 100),)) if h in lost_hours else photo(d, h)
            for h in range(7, 13)
        ]

    units = ms.locate(
        [*day("2026-03-01", {7, 8, 9, 10, 11}), *day("2026-03-02", {7, 8, 9, 10, 11})],
        [{"from": "2026-03-01", "edge": [[0, 1000], [2560, 1000]], "back": [[0, 0], [2560, 0]]}],
    )
    got = ms.pictures(units, "front")
    order = [9, 10, 8, 11, 7]
    assert [p["photo"] for p in got] == [f"AUD-2026-03-0{d}-{h:02d}-a" for d in (2, 1) for h in order]
    assert (got[0]["x"], got[0]["y"], got[0]["lost_in"], got[0]["there_in"]) == (100, 100, 5, 5)


# --- products, trust, the product that pulls a day ---------------------------------------------------------------


def test_products_of_the_sample(located):
    got = ms.products(located, PLAN)
    assert [(p["sku"], p["of"], p["right"], p["missed"], p["called"], p["days"]) for p in got] == [
        ("p1", 256, 220, 36, {}, 4),
        ("p6", 80, 44, 36, {}, 2),
        ("p2", 137, 104, 27, {"p5": 4, "p4": 2}, 4),
        ("p3", 139, 112, 25, {"p1": 2}, 4),
        ("p4", 107, 98, 3, {"p2": 6}, 4),
        ("p5", 20, 19, 1, {}, 2),
    ]
    assert [p["sku"] for p in got if not p["on_the_shelf_plan"]] == ["p5"]
    assert got[1]["by_day"] == {"2026-03-07": [44, 44], "2026-03-08": [0, 36]}


def test_trust_of_the_sample(counted):
    got = ms.trust(counted, PLAN)
    assert got["named_right"] == [597, 611]
    assert got["weakest"] == {"sku": "p2", "right": 104, "of": 110}
    assert got["boxes_not_judged"] == 24
    assert got["counts_of_one_product_in_one_photo"] == {"exact": 145, "low": 93, "high": 7, "all": 245}
    assert got["said_0_but_it_was_there"] == {"p2": [4, 4], "p6": [9, 41], "p5": [1, 35]}


def test_trust_of_nothing():
    got = ms.trust([], PLAN)
    assert got["named_right"] == [0, 0] and got["weakest"] is None and got["said_0_but_it_was_there"] == {}


def test_the_product_that_pulls_a_day(located):
    got = {d: ms.product_that_pulls([u for u in located if u["day"] == d]) for d in DAYS}
    assert got == {DAYS[0]: None, DAYS[1]: None, DAYS[2]: None, DAYS[3]: {"sku": "p6", "without": 82.4}}
    assert ms.product_that_pulls([]) is None
