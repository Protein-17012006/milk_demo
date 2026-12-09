import random

import pytest

from training.store_view.bench_eval import Can, match_cans, score, unit_of
from training.store_view.slide_gate import Unit, match


def rec(cid, units, complete=True, tags=(), episode="seg-20261204-001"):
    return {
        "capture_id": cid, "day": "2026-12-04", "hour": 10, "episode": episode, "set": "dev", "source": "t",
        "complete": complete, "tags": list(tags), "file": None, "sha256": None, "units": units,
    }  # fmt: skip


def u(box=None, point=None, sku="hot160", can=True, ignore=False, tier=None, visible=None, tags=()):
    return {"box": box, "point": point, "sku": sku, "can": can, "ignore": ignore, "tier": tier, "visible": visible,
            "tags": list(tags)}  # fmt: skip


def test_two_points_in_one_model_box_are_one_find():
    units = [Unit(None, (12.0, 20.0), "hot160", True), Unit(None, (22.0, 20.0), "hot160", True)]
    cans, extra = match_cans([((10, 10, 20, 20), 0.9, "hot160")], units)
    assert cans == [(False, None), (True, "hot160")] and extra == []  # the point nearer the box centre (20, 20)


def test_the_surer_box_takes_the_can_and_the_other_is_extra():
    units = [Unit((0, 0, 40, 40), None, "hot160", True)]
    cans, extra = match_cans([((10, 10, 10, 10), 0.4, "hot160"), ((12, 12, 10, 10), 0.8, "bbq150")], units)
    assert cans == [(True, "bbq150")] and extra == [(10, 10, 10, 10)]


def test_a_box_on_an_ignore_unit_is_not_extra():
    units = [Unit((0, 0, 40, 40), None, None, False, ignore=True)]
    assert match_cans([((10, 10, 10, 10), 0.9, "hot160")], units) == ([], [])


def test_per_can_results_add_up_to_the_gate_numbers():
    rng = random.Random(3)
    for _ in range(200):
        units = []
        for _ in range(rng.randint(0, 6)):
            x, y = rng.randint(0, 200), rng.randint(0, 200)
            kind = rng.choice(["box", "point", "ignore", "background"])
            sku = rng.choice(["hot160", "bbq150", None])
            if kind == "box":
                units.append(Unit((x, y, 30, 60), None, sku, True))
            elif kind == "point":
                units.append(Unit(None, (float(x), float(y)), sku, True))
            elif kind == "ignore":
                units.append(Unit((x, y, 30, 60), None, None, False, ignore=True))
            else:
                units.append(Unit((x, y, 30, 60), None, None, False))
        boxes = [
            ((rng.randint(0, 200), rng.randint(0, 200), 30, 60), rng.random(), rng.choice(["hot160", "bbq150"]))
            for _ in range(rng.randint(0, 6))
        ]
        cans, extra = match_cans(boxes, units)
        gate = match(boxes, units)
        truth = [x for x in units if x.can]
        assert sum(found for found, _ in cans) == gate["found"] and len(cans) == gate["cans"]
        assert sorted(extra) == sorted(gate["extra"])
        right = sum(f and c.sku is not None and n == c.sku for (f, n), c in zip(cans, truth, strict=True))
        assert right == gate["flavour_right"]


def test_score_gives_one_row_per_can_and_per_frame():
    records = [
        rec("CAP-S01-20261204-100000", [u(box=[0, 0, 40, 40], tier="lower", visible="partial", tags=["x"]),
                                        u(box=[100, 0, 40, 40], sku="bbq150")], tags=["g"]),
        rec("CAP-S01-20261204-230000", [], tags=["night"]),
        rec("CAP-S01-20261208-120000", [], complete=False),  # not labelled yet: in no number
    ]  # fmt: skip
    boxes = {
        "CAP-S01-20261204-100000": [[10, 10, 10, 10, 0.9, "bbq150"], [300, 300, 10, 10, 0.5, "hot160"]],
        "CAP-S01-20261204-230000": [[5, 5, 10, 10, 0.3, "hot160"]],
    }
    cans, frames = score(records, boxes)
    assert cans == [
        Can("CAP-S01-20261204-100000", "2026-12-04", 10, "seg-20261204-001", "dev", "hot160", "lower", "partial",
            ("g", "x"), True, "bbq150"),
        Can("CAP-S01-20261204-100000", "2026-12-04", 10, "seg-20261204-001", "dev", "bbq150", None, None,
            ("g",), False, None),
    ]  # fmt: skip
    day, night = frames
    assert (day["complete"], day["empty"], day["extra"], day["named"]) == (True, False, 1, 2)
    assert day["counts"] == {"bbq150": [1, 1], "hot160": [1, 1]}
    assert (night["empty"], night["extra"], night["named"], night["tags"]) == (True, 1, 1, ("night",))


def test_a_missing_prediction_stops_the_scoring():
    records = [rec("CAP-S01-20261204-100000", [u(box=[0, 0, 40, 40])]), rec("CAP-S01-20261204-100500", [])]
    with pytest.raises(ValueError, match="1 of 2 benchmark frames have no prediction"):
        score(records, {"CAP-S01-20261204-100000": []})


def test_unit_of_makes_the_gate_unit():
    assert unit_of(u(box=[1, 2, 3, 4])) == Unit((1, 2, 3, 4), None, "hot160", True, False)
    assert unit_of(u(point=[5, 6], sku=None)) == Unit(None, (5.0, 6.0), None, True, False)


def test_an_incomplete_frame_with_cans_is_scored():
    record = rec("CAP-S01-20261204-100000", [u(box=[0, 0, 40, 40])], complete=False)
    cans, frames = score([record], {record["capture_id"]: [[10, 10, 10, 10, 0.9, "hot160"]]})
    assert [(c.capture_id, c.found) for c in cans] == [("CAP-S01-20261204-100000", True)]
    assert (frames[0]["complete"], frames[0]["empty"]) == (False, False)


def test_an_incomplete_frame_is_never_empty():
    records = [
        rec("CAP-S01-20261204-100000", [u(box=[0, 0, 40, 40], sku=None, can=False, ignore=True)], complete=False),
        rec("CAP-S01-20261204-100500", [u(box=[0, 0, 40, 40], sku=None, can=False)], complete=False),
        rec("CAP-S01-20261204-101000", [u(box=[0, 0, 40, 40], sku=None, can=False)], complete=True),
    ]  # fmt: skip
    boxes = {r["capture_id"]: [[200, 200, 10, 10, 0.9, "hot160"]] for r in records}
    _, frames = score(records, boxes)
    assert [f["empty"] for f in frames] == [False, False, True]
