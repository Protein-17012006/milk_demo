"""The Model page's days without labels (backend/model_days.py): which version ran which hours, units per photo,
readings and the three rules. The series are real ones; the answers were worked out by other code."""

from __future__ import annotations

from datetime import datetime

import pytest
from model_days import (
    falls,
    falls_by_hour,
    gone,
    live_since,
    questions,
    readings_of,
    rows,
    running_since,
    signs,
    spans,
    units_of_hour,
)
from shelf import ICT

DEC_9 = (
    [None] * 8
    + [int(x) for x in "17 13 13 2 1 2 2".split()]
    + [None] * 12
    + [
        int(x)
        for x in "2 3 2 3 2 2 2 2 2 2 3 2 2 3 2 2 3 2 2 2 3 2 2 2 2 2 2 2 3 3 2 2 3 2 3 2 2 3 2 3 2 2 2 3 2 2".split()
    ]
)
DEC_12 = [None] * 9 + [
    int(x)
    for x in (
        "14 25 16 16 15 15 9 8 8 8 8 8 8 8 8 7 8 7 8 7 8 7 8 8 8 7 8 8 8 7 7 8 7 7 7 7 8 7 7 8 8 8 8 8 8 "
        "7 7 7 7 7 8 8 8 8 8 8 8 8 8 8 8 8 8 8"
    ).split()
]


def clock(i: int) -> str:
    """The i-th five-minute reading from 06:00."""
    return f"{6 + i // 12:02d}:{i % 12 * 5:02d}"


def series(values: list) -> list[tuple]:
    return [(clock(i), v) for i, v in enumerate(values)]


def check(i: int, total: int | None, day: str = "20261225", **more) -> dict:
    """A check# row, five-minute slot i from 06:00; None: the shelf is not in the photo."""
    bucket = f"{day}-{clock(i).replace(':', '')}"
    return {
        "bucket": bucket,
        "open": True,
        "measurable": total is not None,
        "counts": {} if total is None else {"a": total},
        "image_key": f"frames/{bucket}.jpg",
        **more,
    }


def health(hour: str, *versions: str, median: float = 8) -> dict:
    return {"hour": hour, "model_versions": list(versions), "units_median": median}


def hour_row(seen: int, unmeasured: int = 0, units: int = 0) -> dict:
    return {
        "checks": seen,
        "unmeasured_checks": unmeasured,
        "skus": {"a": {"units_sum": units, "available": seen, "checks": seen}},
    }


# ---- which version ran which hours --------------------------------------------------------------------------------


def test_a_shared_hour_belongs_to_the_version_already_running():
    got = spans(
        [health("20261210-09", "v3"), health("20261210-10", "v3"), health("20261210-11", "r1", "v3")]
        + [health("20261210-12", "r1"), health("20261210-13", "r1")]
    )
    assert got == [
        {"version": "v3", "started": None, "hours": ["20261210-09", "20261210-10", "20261210-11"]},
        {"version": "r1", "started": "20261210-11", "hours": ["20261210-12", "20261210-13"]},
    ]


def test_a_change_with_no_shared_hour_starts_at_the_new_versions_first_hour():
    got = spans([health("20261210-10", "v3"), health("20261210-11", "r1")])
    assert [(s["version"], s["started"]) for s in got] == [("v3", None), ("r1", "20261210-11")]


def test_a_half_hour_trial_that_was_rolled_back_does_not_cut_the_span():
    got = spans([health("20261210-10", "v3"), health("20261210-11", "r1", "v3"), health("20261210-12", "v3")])
    assert got == [{"version": "v3", "started": None, "hours": ["20261210-10", "20261210-11", "20261210-12"]}]


def test_a_rollback_makes_three_spans_and_the_last_one_dates_the_version():
    got = spans(
        [health("20261201-10", "v3"), health("20261202-10", "r1", "v3"), health("20261202-11", "r1")]
        + [health("20261203-10", "r1", "v3"), health("20261203-11", "v3")]
    )
    assert [s["version"] for s in got] == ["v3", "r1", "v3"]
    row = {"live_from": "2026-11-26T09:00:00+07:00"}
    assert live_since("v3", got, row) == "2026-12-03T10:00:00+07:00"


def test_live_since_prefers_live_from_inside_the_started_hour():
    got = spans([health("20261210-10", "v3"), health("20261210-11", "r1", "v3"), health("20261210-12", "r1")])
    assert live_since("r1", got, {"live_from": "2026-12-10T04:40:00+00:00"}) == "2026-12-10T04:40:00+00:00"
    assert live_since("r1", got, {"live_from": "2026-12-09T11:40:00+07:00"}) == "2026-12-10T11:00:00+07:00"
    assert live_since("v3", got, {"live_from": "2026-11-26T09:00:00+07:00"}) == "2026-11-26T09:00:00+07:00"
    assert live_since("v3", got, {"decided_at": "d", "created_at": "c"}) == "d"
    assert live_since("v3", got, {"created_at": "c"}) == "c"
    assert live_since("v3", got, None) is None
    assert live_since("new", got, {"decided_at": "d"}) == "d"


# ---- units per photo of one hour ----------------------------------------------------------------------------------


def test_units_of_an_hour():
    # 3 of 12 readings saw the shelf: the middle number is mixed with photos of an empty table, so it is not used
    assert units_of_hour(health("h", "r1", median=0), hour_row(3, 9, units=45)) == 15.0
    assert units_of_hour(health("h", "r1", median=0), hour_row(3, 9, units=45), [13, 17, 14]) == 14
    assert units_of_hour(health("h", "r1", median=11.5), hour_row(9, 3, units=45)) == 11.5
    assert units_of_hour(health("h", "r1", median=11.5), hour_row(2, 10, units=45)) is None
    assert units_of_hour(None, hour_row(12, units=100)) == 8.3
    assert units_of_hour(health("h", "r1"), None) is None


# ---- the fall rule ------------------------------------------------------------------------------------------------


def test_readings_of_checks():
    checks = [check(1, None), check(0, 3, counts={"a": 3, "b": 2}), check(2, 4, open=False)]
    assert readings_of(checks) == [("06:00", 5), ("06:05", None), ("06:10", None)]


def test_a_real_fall_that_had_not_ended_by_noon():
    assert falls(series(DEC_9), "06:00", "21:30") == [{"at": "06:55", "from": 13, "to": 2, "back": None}]


def test_a_shelf_that_really_emptied_but_not_by_half_is_quiet():
    assert falls(series(DEC_12), "06:00", "21:30") == []


def test_two_falls_back_to_back_are_one():
    values = [7] * 6 + [4] * 3 + [1] * 7 + [16] * 2
    assert falls(series(values), "06:00", "21:30") == [{"at": "06:30", "from": 7, "to": 1, "back": "07:20"}]


def test_readings_outside_the_hours_given_do_not_count():
    assert falls(series(DEC_9), "06:00", "06:50") == []


@pytest.mark.parametrize(
    "by_hour, want",
    [
        (
            dict(zip(range(6, 21), [11.2, 1.7, 2, 2, 2, 3, 2, 2, 2, 3, 2, 2, 2, 3, 5.8], strict=True)),
            [{"at": "07:00", "from": 11.2, "to": 1.85, "back": "20:00"}],
        ),
        (
            {6: 6.7, **dict.fromkeys(range(7, 13), 8), 13: 7, 14: 8, 15: 7, 16: 7, 17: 1, 18: 1},
            [{"at": "17:00", "from": 7, "to": 1, "back": None}],
        ),
        ({6: 15.0, 7: 9, **dict.fromkeys(range(8, 19), 8), 19: 7, 20: 7, 21: 7.0}, []),
    ],
    ids=["9 Dec", "8 Dec", "12 Dec"],
)
def test_falls_by_hour(by_hour, want):
    assert falls_by_hour({str(h): v for h, v in by_hour.items()}) == want
    assert falls_by_hour({**by_hour, 22: None}) == want


# ---- a product that went ------------------------------------------------------------------------------------------


def day_row(**skus) -> dict:
    return {"skus": {name: {"available": a, "checks": n, "units_sum": a} for name, (a, n) in skus.items()}}


def test_gone():
    assert gone({"TH"}, day_row(TH=(136, 171)), day_row(TH=(2, 122))) == [
        {"sku": "TH", "today": [2, 122], "yesterday": [136, 171]}
    ]
    assert gone({"TH"}, day_row(TH=(12, 174)), day_row(TH=(0, 173))) == []  # it was hardly there the day before
    assert gone({"O"}, day_row(O=(125, 151)), day_row(O=(4, 53))) == [
        {"sku": "O", "today": [4, 53], "yesterday": [125, 151]}
    ]
    assert gone({"O"}, day_row(O=(125, 151)), day_row(O=(0, 23))) == []  # too few checks today to say
    assert gone({"O"}, None, day_row(O=(4, 53))) == []
    assert gone({"O"}, day_row(O=(125, 151)), None) == []


def test_gone_keeps_to_the_plan_and_puts_the_least_seen_first():
    yesterday = day_row(a=(30, 30), b=(30, 30), c=(30, 30))
    today = day_row(a=(3, 30), b=(0, 30), c=(0, 30))
    assert [g["sku"] for g in gone({"a", "b"}, yesterday, today)] == ["b", "a"]


# ---- one row a day ------------------------------------------------------------------------------------------------


def two_days():
    """v3 until 11:00 on the 24th, r1 after it; the 25th has one hour with health and one only with checks."""
    hh = [health("20261224-10", "v3", median=10), health("20261224-11", "r1", "v3", median=12)]
    hh += [health("20261224-12", "r1", median=13), health("20261224-23", "r1")]  # 23:00 is past closing
    hh += [health("20261225-06", "r1", median=14)]
    hours = {
        "20261224-10": hour_row(12),
        "20261224-11": hour_row(10, 2),
        "20261224-12": hour_row(3, 9, units=45),
        "20261224-13": hour_row(0, 12),
        "20261225-06": hour_row(12),
        "20261226-06": hour_row(12),
    }
    checks = [check(i, 14) for i in range(12)]  # 06:00 to 06:55
    checks += [check(i, t) for i, t in zip(range(12, 18), [9, 9, 9, 9, None, None], strict=True)]  # 07:00 to 07:25
    checks += [check(24, 5)]  # 08:00, an hour that is not over
    return hh, hours, checks


def test_right_after_a_roll_back_the_version_runs_since_then_and_not_since_its_first_time():
    row = {"live_from": "2026-11-26T15:30:00+07:00", "created_at": "2026-11-26T09:00:00+07:00"}
    hh = [health("20261225-06", "v3"), health("20261225-07", "r1"), health("20261225-08", "r1")]
    since = []
    for more in (None, health("20261225-09", "r1", "v3"), health("20261225-10", "v3")):  # rolled back at 09:05
        hh += [more] if more else []
        since.append(running_since("v3", hh, row))
    assert since == ["2026-12-25T09:00:00+07:00"] * 3
    # a version put live a moment ago has no hour yet: the row says when it was asked for
    assert running_since("new", hh, {"decided_at": "2026-12-25T11:20:00+07:00"}) == "2026-12-25T11:20:00+07:00"
    assert running_since("v3", [], row) == row["live_from"]
    # an old trial of half an hour is not the hour it came back
    tried = [health("20261201-06", "v3"), health("20261202-06", "r1"), health("20261202-07", "r1", "v3")]
    tried += [health("20261203-06", "r1")]
    assert running_since("v3", tried, row) == "2026-12-03T07:00:00+07:00"


def test_rows_newest_first_and_the_later_version_of_a_day_first():
    hh, hours, checks = two_days()
    now = datetime(2026, 12, 25, 8, 30, tzinfo=ICT)
    got = rows(hh, hours, now, "06:00", "22:00", checks)
    assert [(r["day"], r["version"], r["today"]) for r in got] == [
        ("2026-12-25", "r1", True),
        ("2026-12-24", "r1", False),
        ("2026-12-24", "v3", False),
    ]
    today, new, old = got
    assert today["units_by_hour"] == {"6": 14.0, "7": 9.0}
    assert (today["readings"], today["shelf_in_view"]) == (18, 16)
    assert (today["last_units"], today["last_units_at"]) == (5, "08:00")
    assert new["units_by_hour"] == {"12": 15.0, "13": None}
    assert (new["readings"], new["shelf_in_view"], new["units_middle_hour"]) == (24, 3, 15.0)
    assert old["units_by_hour"] == {"10": 10.0, "11": 12.0}
    assert (old["readings"], old["shelf_in_view"], old["units_middle_hour"]) == (24, 22, 11.0)
    assert "last_units" not in old


def test_after_a_roll_back_the_version_that_runs_now_is_first():
    # A until 08:00, B from then on, back to A at 10:00
    ran = {6: "A", 7: "A", 8: "B", 9: "B", 10: "A", 11: "A", 12: "A"}
    hh = [health(f"20261225-{h:02d}", v, median=2 if v == "B" else 12) for h, v in ran.items()]
    hh += [health(f"20261224-{h:02d}", "A", median=12) for h in range(6, 21)]
    hours = {row["hour"]: hour_row(12) for row in hh}
    checks = [check(i, 12) for i in range(88)]  # up to 13:15
    got = rows(hh, hours, datetime(2026, 12, 25, 13, 20, tzinfo=ICT), "06:00", "22:00", checks)
    assert [(r["day"][-2:], r["version"]) for r in got] == [("25", "A"), ("25", "B"), ("24", "A")]
    assert (got[0]["last_units"], got[0]["last_units_at"]) == (12, "13:15") and "last_units" not in got[1]
    sign = signs(got, hours)
    assert (sign["until"], sign["units_per_photo"]) == ("13:00", {"value": 12.0, "usual": [12.0, 12.0]})


@pytest.mark.parametrize("known", [True, False])
@pytest.mark.parametrize(("clock_now", "health_until"), [("10:40", 8), ("11:40", 9), ("12:40", 10)])
def test_in_the_first_hours_after_a_roll_back_now_is_the_version_that_is_back(known, clock_now, health_until):
    # A until 08:00, B from then on, back to A at 10:05. The health row of an hour comes about an hour later
    ran = {6: ("A",), 7: ("A",), 8: ("B",), 9: ("B",), 10: ("A", "B")}
    hh = [health(f"20261225-{h:02d}", *v, median=2 if v == ("B",) else 12) for h, v in ran.items() if h <= health_until]
    now = datetime.fromisoformat(f"2026-12-25T{clock_now}:00+07:00")
    slots = (now.hour - 6) * 12 + now.minute // 5 - 1
    checks = [check(i, 2 if 24 <= i < 49 else 12) for i in range(slots)]
    hours = {f"20261225-{h:02d}": hour_row(12) for h in range(6, now.hour)}
    since = "2026-12-25T10:05:20+07:00" if known else running_since("A", hh, None)
    got = rows(hh, hours, now, "06:00", "22:00", checks, live="A", since=since)
    assert [r["version"] for r in got] == ["A", "B"]
    assert got[0]["last_units"] == 12 and "last_units" not in got[1]
    assert set(got[0]["units_by_hour"]) >= {"6", "7"} and set(got[1]["units_by_hour"]) >= {"8", "9"}
    if known:
        assert set(got[0]["units_by_hour"]) == {"6", "7", *(["11"] if now.hour > 11 else [])}


def test_a_version_put_live_a_moment_ago_has_a_row_for_what_it_counts_now():
    hh = [health(f"20261225-{h:02d}", "old", median=12) for h in range(6, 9)]
    checks = [check(i, 12 if i < 49 else 15) for i in range(56)]  # new since 10:05, now 10:40
    hours = {f"20261225-{h:02d}": hour_row(12) for h in range(6, 10)}
    now = datetime(2026, 12, 25, 10, 40, tzinfo=ICT)
    got = rows(hh, hours, now, "06:00", "22:00", checks, live="new", since="2026-12-25T10:05:20+07:00")
    assert [(r["version"], r.get("last_units")) for r in got] == [("new", 15), ("old", None)]
    assert (got[0]["units_by_hour"], got[0]["readings"], got[0]["units_middle_hour"]) == ({}, 0, None)
    assert set(got[1]["units_by_hour"]) == {"6", "7", "8", "9"}


def test_rows_keep_to_the_opening_hours():
    hh = [health(f"20261224-{h:02d}", "r1") for h in range(5, 23)]
    hours = {row["hour"]: hour_row(12) for row in hh}
    now = datetime(2026, 12, 25, 5, 0, tzinfo=ICT)
    for opens, closes, first, last in (("06:00", "22:00", 6, 21), ("07:00", "21:30", 7, 21), (None, None, 6, 21)):
        (row,) = rows(hh, hours, now, opens, closes, [])
        assert [int(h) for h in row["units_by_hour"]] == list(range(first, last + 1))


def test_after_midnight_with_no_reading_there_is_no_row_for_today():
    hh, hours, _ = two_days()
    got = rows(hh[:4], hours, datetime(2026, 12, 25, 0, 30, tzinfo=ICT), None, None, [])
    assert [r["day"] for r in got] == ["2026-12-24", "2026-12-24"]


def test_a_day_without_health_is_no_row_and_the_days_stand_still():
    hh, hours, _ = two_days()
    idle = {**hours, "20261228-10": hour_row(0, 0)}
    week = rows(hh, idle, datetime(2027, 1, 1, 12, 0, tzinfo=ICT), "06:00", "22:00", [])
    month = rows(hh, idle, datetime(2027, 1, 24, 12, 0, tzinfo=ICT), "06:00", "22:00", [])
    assert week == month
    assert week[0]["day"] == "2026-12-25"


def test_today_before_its_first_health_row_takes_the_last_spans_version():
    hh, hours, checks = two_days()
    got = rows(hh[:4], hours, datetime(2026, 12, 25, 7, 5, tzinfo=ICT), "06:00", "22:00", checks[:12])
    assert (got[0]["day"], got[0]["version"], got[0]["units_by_hour"]) == ("2026-12-25", "r1", {"6": 14.0})


# ---- the questions ------------------------------------------------------------------------------------------------


def day_checks(values: list, day: str = "20261209") -> list[dict]:
    return [check(i, v, day) for i, v in enumerate(values)]


def test_a_fall_and_a_product_gone_are_two_questions():
    checks = day_checks(DEC_9)
    # yesterday the product was counted from 11:30 to 12:05 but for 12:00, the time of the last reading today
    before = [check(i, 9, "20261208", counts={"a": 6} if i == 72 else {"O": 3, "a": 6}) for i in range(66, 74)]
    got = questions(checks, before, {"O"}, day_row(O=(125, 151)), day_row(O=(4, 53)), "06:00", "22:00")
    assert got == [
        {
            "rule": "fell_by_half",
            "at": "06:55",
            "from": 13,
            "to": 2,
            "before_check": checks[10],
            "now_check": checks[-1],
        },
        {
            "rule": "product_gone",
            "sku": "O",
            "today": [4, 53],
            "yesterday": [125, 151],
            "before_check": before[5],  # 11:55: the same light as now
            "now_check": checks[-1],
        },
    ]


def test_an_empty_shelf_is_asked_about_only_when_no_fall_is():
    quiet = day_checks([1, 1, 1, 0, 0])
    got = questions(quiet, [], set(), None, None, None, None)
    pictures = {"before_check": quiet[2], "now_check": quiet[-1]}
    assert got == [{"rule": "nothing_on_the_shelf", "at": "06:15", **pictures}]
    # nothing since opening: the last photo with goods is yesterday's
    before = [check(5, 7, "20261224"), check(6, None, "20261224")]
    assert questions(day_checks([0, 0]), before, set(), None, None, None, None)[0]["before_check"] == before[0]
    fallen = day_checks([10] * 6 + [0] * 6)
    assert [q["rule"] for q in questions(fallen, [], set(), None, None, None, None)] == ["fell_by_half"]


def test_a_picture_is_of_a_check_that_kept_its_photo():
    checks = day_checks([10] * 6 + [2] * 6)
    for i in (5, 11):
        checks[i]["image_key"] = None
    (got,) = questions(checks, [], set(), None, None, None, None)
    assert (got["before_check"], got["now_check"]) == (checks[4], checks[10])


def test_a_fall_that_is_over_or_comes_at_closing_time_asks_nothing():
    back = day_checks([10] * 6 + [2] * 6 + [9, 9])
    assert questions(back, [], set(), None, None, "06:00", "22:00") == []
    once = day_checks([10] * 6 + [2] * 6 + [9, 2, 2])  # one reading above half the old level is not back
    assert len(questions(once, [], set(), None, None, "06:00", "22:00")) == 1
    evening = [check(i, 10 if i < 186 else 2) for i in range(170, 192)]  # 21:30, the shelf is put away
    assert questions(evening, [], set(), None, None, "06:00", "22:00") == []
    before_that = [check(i, 10 if i < 174 else 2) for i in range(160, 185)]  # 20:30 is no closing time
    assert len(questions(before_that, [], set(), None, None, "06:00", "22:00")) == 1
    early = [check(i, 10 if i < 6 else 2) for i in range(14)]  # down at 06:30, when the store opens
    assert len(questions(early, [], set(), None, None, "06:15", "22:00")) == 1
    assert questions(early, [], set(), None, None, "06:30", "22:00") == []


def test_one_unit_left_is_not_nothing_on_the_shelf():
    assert questions(day_checks([1, 1, 1]), [], set(), None, None, None, None) == []


@pytest.mark.parametrize(
    ("values", "asked"),
    [
        ([10] * 6 + [5] * 6, True),  # down to exactly half
        ([10] * 6 + [6] * 6, False),
        ([4] * 6 + [2] * 6, True),  # from four units on
        ([3] * 6 + [1] * 6, False),
        ([10] * 6 + [2] * 5, False),  # five readings are not six
        ([10] * 3 + [2] * 6, True),  # three before are enough
        ([10] * 2 + [2] * 6, False),
    ],
)
def test_the_limits_of_a_fall(values, asked):
    assert bool(falls(series(values), "06:00", "21:30")) is asked


def test_a_fall_ends_above_half_of_the_old_level_and_not_at_half():
    (still,) = falls(series([10] * 6 + [2] * 6 + [5, 5, 5]), "06:00", "21:30")
    (over,) = falls(series([10] * 6 + [2] * 6 + [6, 6, 6]), "06:00", "21:30")
    assert (still["back"], over["back"]) == (None, "07:00")


@pytest.mark.parametrize(
    ("was", "now", "asked"),
    [
        ((12, 24), (3, 24), True),  # exactly half the checks, and 24 of them
        ((11, 24), (3, 24), False),
        ((15, 20), (0, 24), False),
        ((90, 100), (15, 100), True),  # exactly 15 of 100
        ((90, 100), (16, 100), False),
        ((90, 100), (0, 23), False),
    ],
)
def test_the_limits_of_a_product_gone(was, now, asked):
    assert bool(gone({"a"}, day_row(a=was), day_row(a=now))) is asked


def test_at_most_two_questions_and_none_without_a_check_today():
    yesterday = day_row(a=(30, 30), b=(30, 30))
    today = day_row(a=(0, 30), b=(0, 30))
    assert len(questions(day_checks([0]), [], {"a", "b"}, yesterday, today, "06:00", "22:00")) == 2
    assert questions([], day_checks([5]), {"a", "b"}, yesterday, today, "06:00", "22:00") == []


# ---- signs that need no labels ------------------------------------------------------------------------------------


def signs_case():
    now = datetime(2026, 12, 25, 23, 0, tzinfo=ICT)
    hh, hours = [], {}
    # ten days of r1 and one older day of v3; the last day stops after 07:00
    for n, day in enumerate(range(8, 19)):
        version = "v3" if day == 8 else "r1"
        for h in (6, 7, 8):
            if day == 18 and h == 8:
                continue
            key = f"202612{day:02d}-{h:02d}"
            hh.append(health(key, version, median=n if h < 8 else 100))
            hours[key] = hour_row(12) if h == 8 else hour_row(n, 12 - n, units=n * n)
    return rows(hh, hours, now, "06:00", "22:00", []), hours


def test_signs_set_the_newest_day_beside_the_same_hours_of_up_to_eight_days_before():
    got = signs(*signs_case())  # hours 6 and 7 only: the 8 o'clock of the other days is left out
    assert got == {
        "day": "2026-12-18",
        "today": False,
        "until": "08:00",
        "shelf_in_view": {"value": [20, 24], "usual": [4, 18]},
        "units_per_photo": {"value": 10.0, "usual": [3.0, 9.0]},
        "usual_from": "2026-12-10",
        "usual_to": "2026-12-17",
    }


def test_signs_with_no_day_before_and_with_no_row():
    now = datetime(2026, 12, 18, 23, 0, tzinfo=ICT)
    hours = {"20261218-06": hour_row(12)}
    only = rows([health("20261218-06", "r1", median=14)], hours, now, "06:00", "22:00", [])
    got = signs(only, hours)
    assert got["shelf_in_view"] == {"value": [12, 12], "usual": None}
    assert got["units_per_photo"] == {"value": 14.0, "usual": None}
    assert got["usual_from"] is None and got["usual_to"] is None
    assert signs([], {}) is None


def test_a_day_the_machine_hardly_read_is_no_usual_day():
    # the 16th: two readings all morning; the 17th: nine tenths of today's
    read = {"16": hour_row(2), "17": hour_row(10, 1), "18": hour_row(11, 1)}
    hours = {f"202612{day}-{h:02d}": row for day, row in read.items() for h in (6, 7)}
    hh = [health(key, "r1") for key in hours]
    got = signs(rows(hh, hours, datetime(2026, 12, 18, 23, 0, tzinfo=ICT), "06:00", "22:00", []), hours)
    assert got["shelf_in_view"] == {"value": [22, 24], "usual": [20, 20]}


def test_the_shelf_in_view_is_a_sign_of_the_whole_day_whichever_version_ran():
    # the 17th changed version at 07:00: its row has one hour of r1, the shelf was seen in both
    now = datetime(2026, 12, 18, 23, 0, tzinfo=ICT)
    seen_by_hour = {6: 9, 7: 12}  # of 12 readings each
    hours = {f"202612{day}-{h:02d}": hour_row(n, 12 - n) for day in (17, 18) for h, n in seen_by_hour.items()}
    versions = [("20261217-06", "v3"), ("20261217-07", "r1"), ("20261218-06", "r1"), ("20261218-07", "r1")]
    got = signs(rows([health(*v, median=14) for v in versions], hours, now, "06:00", "22:00", []), hours)
    assert got["shelf_in_view"] == {"value": [21, 24], "usual": [21, 21]}
    assert (got["usual_from"], got["usual_to"]) == ("2026-12-17", "2026-12-17")
