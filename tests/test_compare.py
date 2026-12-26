"""The live release against a candidate on the same frames (operations-loop design 5.2).

Boxes are x, y, w, h in frame pixels. Every expected value was worked out by hand from the boxes below."""

from __future__ import annotations

import json

import compare
import model_health
import pytest
from audit_scoring import comparison_rows, frame_tallies


def box(box_id, sku, conf, xywh):
    return {"box_id": box_id, "sku_id": sku, "conf": conf, "box": xywh}


LIVE = [box(1, "original145", 0.9, [100, 100, 60, 120]), box(2, "cheese145", 0.8, [300, 100, 60, 120])]
CAND = [
    box(1, "original145", 0.7, [104, 102, 60, 120]),
    box(2, "hot160", 0.9, [302, 98, 60, 120]),
    box(3, "cheese145", 0.6, [500, 100, 60, 120]),
]


def merged_audit(live, cand, verdicts, missed=()):
    return {
        "audit_id": "AUD-CAM-S01-A-20261127-10",
        "capture_timestamp": "2026-11-27T10:05:00+07:00",
        "model_version": "v1",
        "candidate_version": "v2",
        "status": "done",
        "ai_boxes": compare.merge_boxes(live, cand),
        "verdicts": [
            {"box_id": box_id, "verdict": verdict, **({"true_sku_id": true} if true else {})}
            for box_id, (verdict, true) in verdicts.items()
        ],
        "missed": list(missed),
    }


def verdicts_of(audit):
    return {v["box_id"]: v["verdict"] for v in audit["verdicts"]}


def test_merge_pairs_one_to_one_and_hides_disputed_names():
    merged = compare.merge_boxes(LIVE, CAND)
    assert [(b["src"], b["sku_id"], b["needs_flavour"]) for b in merged] == [
        ("both", "original145", False),
        ("both", None, True),
        ("cand", None, True),
    ]
    assert [b["box"] for b in merged][:2] == [[100, 100, 60, 120], [300, 100, 60, 120]]
    assert (merged[1]["live_sku"], merged[1]["cand_sku"]) == ("cheese145", "hot160")
    assert [b["box_id"] for b in merged] == [1, 2, 3]


def test_two_candidate_boxes_on_one_can_leave_one_unpaired():
    cand = [box(1, "original145", 0.9, [100, 100, 60, 120]), box(2, "original145", 0.5, [110, 104, 60, 120])]
    merged = compare.merge_boxes(LIVE[:1], cand)
    assert [b["src"] for b in merged] == ["both", "cand"]
    assert merged == compare.merge_boxes(LIVE[:1], list(reversed(cand)))


def test_a_candidate_box_across_two_live_boxes_pairs_with_one_only():
    live = [box(1, "hot160", 0.9, [100, 100, 60, 120]), box(2, "hot160", 0.8, [160, 100, 60, 120])]
    cand = [box(1, "hot160", 0.9, [125, 100, 70, 120])]  # covers 35 px of the first, 35 px of the second
    merged = compare.merge_boxes(live, cand)
    assert sorted(b["src"] for b in merged) == ["both", "live"]


def test_boxes_that_barely_touch_are_two_objects():
    live = [box(1, "hot160", 0.9, [100, 100, 60, 120])]
    cand = [box(1, "hot160", 0.9, [140, 100, 60, 120])]  # shares 20 of 60 px: a third, under SAME_PLACE
    assert [b["src"] for b in compare.merge_boxes(live, cand)] == ["live", "cand"]


def test_merged_boxes_are_numbered_top_to_bottom_then_left_to_right():
    live = [box(1, "hot160", 0.9, [400, 300, 60, 120]), box(2, "hot160", 0.8, [100, 300, 60, 120])]
    cand = [box(1, "hot160", 0.9, [250, 50, 60, 120])]
    merged = compare.merge_boxes(live, cand)
    assert [(b["box_id"], b["box"][0]) for b in merged] == [(1, 250), (2, 100), (3, 400)]


def test_differs_only_when_a_box_is_disputed():
    assert compare.differs(compare.merge_boxes(LIVE, CAND))
    assert not compare.differs(compare.merge_boxes(LIVE, LIVE))
    assert not compare.differs(LIVE)


def test_capture_boxes_know_only_the_live_release():
    item = {
        "detections_json": json.dumps([{"sku_id": "original145", "conf": 0.9, "box": [1, 2, 3, 4]}]),
        "candidate_version": "v2",
        "candidate_detections_json": json.dumps([{"sku_id": "hot160", "conf": 0.9, "box": [50, 60, 30, 40]}]),
    }
    assert model_health.capture_boxes(item) == [
        {"box_id": 1, "sku_id": "original145", "conf": 0.9, "box": [1, 2, 3, 4]}
    ]


def test_frame_boxes_merge_only_for_the_candidate_running_in_parallel():
    item = {
        "detections_json": json.dumps([{"sku_id": "original145", "conf": 0.9, "box": [100, 100, 60, 120]}]),
        "candidate_version": "v2",
        "candidate_detections_json": json.dumps([{"sku_id": "hot160", "conf": 0.9, "box": [100, 100, 60, 120]}]),
    }
    assert [b["src"] for b in compare.frame_boxes(item, "v2")] == ["both"]
    assert compare.frame_boxes(item, "v3") == model_health.capture_boxes(item)
    assert compare.frame_boxes(item, None) == model_health.capture_boxes(item)


def test_a_capture_the_candidate_never_read_gives_the_live_boxes():
    item = {"detections_json": json.dumps([{"sku_id": "original145", "conf": 0.9, "box": [1, 2, 3, 4]}])}
    assert compare.frame_boxes(item, "v2") == [{"box_id": 1, "sku_id": "original145", "conf": 0.9, "box": [1, 2, 3, 4]}]


def test_a_candidate_that_saw_nothing_disputes_every_live_box():
    item = {
        "detections_json": json.dumps([{"sku_id": "original145", "conf": 0.9, "box": [100, 100, 60, 120]}]),
        "candidate_version": "v2",
        "candidate_detections_json": "[]",
    }
    assert [(b["src"], b["needs_flavour"]) for b in compare.frame_boxes(item, "v2")] == [("live", True)]


def test_public_boxes_carry_nothing_about_who_drew_them():
    public = compare.public_boxes(compare.merge_boxes(LIVE, CAND))
    assert [sorted(b) for b in public] == [["box", "box_id", "conf", "needs_flavour", "sku_id"]] * 3
    assert [b["sku_id"] for b in public] == ["original145", None, None]


def test_split_audit_gives_each_side_its_own_verdicts():
    audit = merged_audit(
        LIVE, CAND, verdicts={1: ("correct", None), 2: ("wrong_sku", "hot160"), 3: ("wrong_sku", "cheese145")}
    )
    live, cand = compare.split_audit(audit)
    assert verdicts_of(live) == {1: "correct", 2: "wrong_sku"}
    assert [m["sku_id"] for m in live["missed"]] == ["cheese145"]
    assert (live["missed"][0]["x"], live["missed"][0]["y"]) == (530, 160)
    assert verdicts_of(cand) == {1: "correct", 2: "correct", 3: "correct"}
    assert cand["missed"] == []
    assert [b["sku_id"] for b in live["ai_boxes"]] == ["original145", "cheese145"]
    assert [b["sku_id"] for b in cand["ai_boxes"]] == ["original145", "hot160", "cheese145"]
    assert (live["model_version"], cand["model_version"]) == ("v1", "v2")


def test_split_audit_says_whether_a_person_marked_a_missed_unit_by_hand():
    answers = {1: ("correct", None), 2: ("wrong_sku", "hot160"), 3: ("wrong_sku", "cheese145")}
    live, cand = compare.split_audit(merged_audit(LIVE, CAND, verdicts=answers))
    assert live["missed"] and (live["marked_missed"], cand["marked_missed"]) == (False, False)
    mark = [{"sku_id": "hot160", "x": 5, "y": 5}]
    live, cand = compare.split_audit(merged_audit(LIVE, CAND, verdicts=answers, missed=mark))
    assert (live["marked_missed"], cand["marked_missed"]) == (True, True)


def test_split_audit_keeps_not_product_and_out_of_scope_for_the_side_that_drew_the_box():
    audit = merged_audit(
        LIVE, CAND, verdicts={1: ("correct", None), 2: ("not_product", None), 3: ("out_of_scope", None)}
    )
    live, cand = compare.split_audit(audit)
    assert verdicts_of(live) == {1: "correct", 2: "not_product"}
    assert verdicts_of(cand) == {1: "correct", 2: "not_product", 3: "out_of_scope"}
    assert live["missed"] == [] and cand["missed"] == []


def test_split_audit_keeps_the_misses_a_person_marked_for_both_sides():
    missed = [{"sku_id": "hot160", "x": 900, "y": 400}]
    audit = merged_audit(LIVE, LIVE, verdicts={1: ("correct", None), 2: ("correct", None)}, missed=missed)
    live, cand = compare.split_audit(audit)
    assert live["missed"] == missed and cand["missed"] == missed


def test_split_audit_of_a_frame_without_a_candidate_is_the_frame_itself():
    audit = {"audit_id": "AUD-x", "ai_boxes": LIVE, "verdicts": [{"box_id": 1, "verdict": "correct"}], "missed": []}
    live, cand = compare.split_audit(audit)
    assert live is audit and cand is None


def test_an_unlabelled_merged_frame_splits_into_boxes_without_verdicts():
    audit = {**merged_audit(LIVE, CAND, verdicts={}), "status": "pending"}
    live, cand = compare.split_audit(audit)
    assert (live["verdicts"], cand["verdicts"]) == ([], [])
    assert (len(live["ai_boxes"]), len(cand["ai_boxes"])) == (2, 3)


def test_the_live_side_of_an_undisputed_frame_scores_like_the_frame_did_before():
    verdicts = [
        {"box_id": 1, "verdict": "correct"},
        {"box_id": 2, "verdict": "wrong_sku", "true_sku_id": "original145"},
    ]
    missed = [{"sku_id": "hot160", "x": 900, "y": 400}]
    classic = {
        "audit_id": "AUD-CAM-S01-A-20261127-10",
        "capture_timestamp": "2026-11-27T10:05:00+07:00",
        "ai_boxes": LIVE,
        "verdicts": verdicts,
        "missed": missed,
    }
    merged = {**classic, "candidate_version": "v2", "ai_boxes": compare.merge_boxes(LIVE, LIVE)}
    live, _cand = compare.split_audit(merged)
    assert comparison_rows(live) == comparison_rows(classic)
    assert frame_tallies(live) == frame_tallies(classic)


# --- the verdict of a parallel run ------------------------------------------------------------------------------

DETECTOR = {"min_days": 3, "min_frames": 30, "min_diff_boxes": 0, "alpha": 0.05, "max_sku_drop": 0.05}
GALLERY = {"min_days": 1, "min_frames": 0, "min_diff_boxes": 30, "alpha": 0.05, "max_sku_drop": 0.05}


def judged(audit_id, version, cand_only=0, live_only=0, day="2026-11-27", status="done"):
    """A labelled frame on which both releases drew one Original can alike, the candidate alone drew `cand_only`
    real Cheese cans and the live release alone drew `live_only` real Cheese cans."""
    live = [box(1, "original145", 0.9, [100, 100, 60, 120])]
    cand = [box(1, "original145", 0.9, [100, 100, 60, 120])]
    live += [box(10 + n, "cheese145", 0.8, [300 + 100 * n, 100, 60, 120]) for n in range(live_only)]
    cand += [box(20 + n, "cheese145", 0.8, [300 + 100 * n, 400, 60, 120]) for n in range(cand_only)]
    boxes = compare.merge_boxes(live, cand) if version else live
    verdicts = [
        {"box_id": b["box_id"], "verdict": "wrong_sku", "true_sku_id": "cheese145"}
        if b.get("needs_flavour")
        else {"box_id": b["box_id"], "verdict": "correct"}
        for b in boxes
    ]
    audit = {
        "audit_id": audit_id,
        "status": status,
        "capture_timestamp": f"{day}T10:05:00+07:00",
        "model_version": "v1",
        "ai_boxes": boxes,
        "verdicts": verdicts,
        "missed": [],
    }
    return {**audit, "candidate_version": version} if version else audit


def test_exact_binomial():
    assert compare.binomial_two_sided(0, 6) == pytest.approx(0.03125)
    assert compare.binomial_two_sided(2, 10) == pytest.approx(0.109375)
    assert compare.binomial_two_sided(8, 10) == pytest.approx(0.109375)
    assert compare.binomial_two_sided(5, 10) == 1.0
    assert compare.binomial_two_sided(0, 0) == 1.0


def test_tally_counts_the_boxes_only_one_release_got_right():
    t = compare.tally([judged("AUD-CAM-S01-A-20261127-10", "v2", cand_only=2, live_only=1)], "v2")
    assert (t["frames"], t["days"], t["cand_wins"], t["live_wins"]) == (1, 1, 2, 1)
    assert t["per_sku"] == {
        "original145": {"units": 1, "live_right": 1, "cand_right": 1},
        "cheese145": {"units": 3, "live_right": 1, "cand_right": 2},
    }


def test_tally_ignores_frames_of_another_candidate_frames_without_one_and_unlabelled_frames():
    audits = [
        judged("AUD-CAM-S01-A-20261127-10", "v2", cand_only=2),
        judged("AUD-CAM-S01-A-20261127-11", "v3", cand_only=5),
        judged("AUD-CAM-S01-A-20261127-12", None),
        judged("AUD-CAM-S01-A-20261127-13", "v2", cand_only=4, status="pending"),
        judged("TRN-CAM-S01-A-20261127-10", "v2", cand_only=7),
    ]
    t = compare.tally(audits, "v2")
    assert (t["frames"], t["cand_wins"], t["live_wins"]) == (1, 2, 0)


def test_a_comparison_frame_adds_its_boxes_but_is_not_a_judged_frame():
    audits = [
        judged("AUD-CAM-S01-A-20261127-10", "v2", cand_only=1),
        judged("CMP-CAM-S01-A-20261127-1", "v2", cand_only=3, day="2026-11-28"),
    ]
    t = compare.tally(audits, "v2")
    assert (t["frames"], t["days"], t["cand_wins"]) == (1, 1, 4)


def test_tally_counts_days_of_judged_frames():
    audits = [
        judged("AUD-CAM-S01-A-20261127-10", "v2"),
        judged("AUD-CAM-S01-A-20261127-11", "v2"),
        judged("AUD-CAM-S01-A-20261128-10", "v2", day="2026-11-28"),
    ]
    t = compare.tally(audits, "v2")
    assert (t["frames"], t["days"], t["cand_wins"], t["live_wins"]) == (3, 2, 0, 0)


def test_a_judged_frame_with_no_judged_box_and_no_missed_unit_is_not_a_judged_frame():
    # 29/11: seven of the fifteen judged frames of a parallel run showed an empty table (the display packed away);
    # they told nothing about either release, yet made up the judged frames and days a verdict waits for
    empty = {**judged("AUD-CAM-S01-A-20261128-15", "v2", day="2026-11-28"), "ai_boxes": [], "verdicts": []}
    out_of_scope = judged("AUD-CAM-S01-A-20261129-07", "v2", day="2026-11-29")
    out_of_scope["verdicts"] = [{"box_id": v["box_id"], "verdict": "out_of_scope"} for v in out_of_scope["verdicts"]]
    t = compare.tally([judged("AUD-CAM-S01-A-20261127-10", "v2"), empty, out_of_scope], "v2")
    assert (t["frames"], t["days"]) == (1, 1)


def test_a_frame_whose_only_evidence_is_a_missed_unit_is_a_judged_frame():
    audit = {
        **judged("AUD-CAM-S01-A-20261127-10", "v2"),
        "ai_boxes": [],
        "verdicts": [],
        "missed": [{"sku_id": "hot160", "x": 10, "y": 20}],
    }
    t = compare.tally([audit], "v2")
    assert (t["frames"], t["days"]) == (1, 1)
    assert t["per_sku"] == {"hot160": {"units": 1, "live_right": 0, "cand_right": 0}}


def test_a_box_called_not_a_product_is_a_win_for_the_release_that_did_not_draw_it():
    audit = merged_audit(
        LIVE, CAND, verdicts={1: ("correct", None), 2: ("not_product", None), 3: ("not_product", None)}
    )
    t = compare.tally([audit], "v2")
    assert (t["cand_wins"], t["live_wins"]) == (0, 1)  # box 2: both drew it; box 3: only the candidate drew it


def test_an_out_of_scope_box_counts_for_no_one():
    audit = merged_audit(
        LIVE, CAND, verdicts={1: ("correct", None), 2: ("out_of_scope", None), 3: ("out_of_scope", None)}
    )
    t = compare.tally([audit], "v2")
    assert (t["cand_wins"], t["live_wins"]) == (0, 0)
    assert t["per_sku"] == {"original145": {"units": 1, "live_right": 1, "cand_right": 1}}


def test_a_can_both_releases_missed_is_a_unit_neither_got_right():
    missed = [{"sku_id": "hot160", "x": 900, "y": 400}]
    audit = merged_audit(LIVE, LIVE, verdicts={1: ("correct", None), 2: ("correct", None)}, missed=missed)
    t = compare.tally([audit], "v2")
    assert t["per_sku"]["hot160"] == {"units": 1, "live_right": 0, "cand_right": 0}
    assert (t["cand_wins"], t["live_wins"]) == (0, 0)


def test_verdict_waits_until_the_criteria_are_met():
    t = {"frames": 12, "days": 2, "cand_wins": 9, "live_wins": 0, "per_sku": {}}
    v = compare.verdict(t, DETECTOR)
    assert v["state"] == "waiting" and v["missing"] == ["1 more day", "18 more judged frames"]


def test_a_gallery_change_waits_for_thirty_boxes_the_two_read_differently():
    t = {"frames": 4, "days": 1, "cand_wins": 20, "live_wins": 2, "per_sku": {}}
    v = compare.verdict(t, GALLERY)
    assert v["state"] == "waiting" and v["missing"] == ["8 more judged boxes that the two versions read differently"]


def test_verdict_better_worse_and_no_difference():
    base = {"frames": 40, "days": 4, "per_sku": {}}
    assert compare.verdict({**base, "cand_wins": 9, "live_wins": 1}, DETECTOR)["state"] == "better"
    assert compare.verdict({**base, "cand_wins": 1, "live_wins": 9}, DETECTOR)["state"] == "worse"
    assert compare.verdict({**base, "cand_wins": 4, "live_wins": 3}, DETECTOR)["state"] == "no_difference"
    same = compare.verdict({**base, "cand_wins": 0, "live_wins": 0}, DETECTOR)
    assert (same["state"], same["p"], same["missing"], same["sku_drops"]) == ("no_difference", 1.0, [], [])


def test_one_product_six_points_down_makes_it_worse():
    per_sku = {"Slide Original 145g": {"units": 50, "live_right": 45, "cand_right": 42}}
    t = {"frames": 40, "days": 4, "cand_wins": 12, "live_wins": 2, "per_sku": per_sku}
    v = compare.verdict(t, DETECTOR)
    assert v["state"] == "worse" and v["sku_drops"] == ["Slide Original 145g"]


def test_five_points_down_is_allowed_and_a_product_with_few_units_is_not_judged():
    per_sku = {
        "five down": {"units": 20, "live_right": 19, "cand_right": 18},
        "few units": {"units": 9, "live_right": 9, "cand_right": 0},
    }
    t = {"frames": 40, "days": 4, "cand_wins": 12, "live_wins": 2, "per_sku": per_sku}
    v = compare.verdict(t, DETECTOR)
    assert v["state"] == "better" and v["sku_drops"] == []


def test_without_criteria_the_verdict_waits_and_says_so():
    v = compare.verdict({"frames": 40, "days": 4, "cand_wins": 9, "live_wins": 0, "per_sku": {}}, None)
    assert v["state"] == "waiting" and v["missing"] == ["criteria"]


def test_a_flavour_not_visible_is_evidence_for_the_frame_and_no_product_row():
    audit = {
        **judged("AUD-CAM-S01-A-20261127-10", "v2"),
        "ai_boxes": [],
        "verdicts": [],
        "missed": [
            {"sku_id": None, "look_alikes": ["cheese145", "hot160", "original145", "sourcream150"], "x": 1, "y": 2}
        ],
    }
    t = compare.tally([audit], "v2")
    assert (t["frames"], t["days"], t["per_sku"]) == (1, 1, {})
    json.dumps(t)  # no None key


def test_a_merged_box_keeps_a_look_and_the_public_boxes_have_none():
    live = [{"box_id": 1, "sku_id": "hot160", "conf": 0.9, "box": [10, 10, 40, 60], "look": "TElWRQ=="}]
    cand = [{"box_id": 1, "sku_id": "cheese145", "conf": 0.8, "box": [11, 10, 40, 60], "look": "Q0FORA=="}]
    merged = compare.merge_boxes(live, cand)
    assert merged[0]["look"] == "TElWRQ=="  # the live release's when both drew the box
    assert compare.merge_boxes([], cand)[0]["look"] == "Q0FORA=="
    assert all("look" not in b for b in compare.public_boxes(merged))


# --- the boxes of both releases, photo by photo, for the Model page ----------------------------------------------


def capture(live, cand, version="v2", **fields):
    """A capture row: `live` and `cand` are the names of the boxes each release drew (None: a box with no name)."""

    def boxes(names):
        return json.dumps([{"sku_id": n, "conf": 0.9, "box": [10 + 60 * i, 20, 50, 80]} for i, n in enumerate(names)])

    read = {} if cand is None else {"candidate_version": version, "candidate_detections_json": boxes(cand)}
    return {"detections_json": boxes(live), **read, **fields}


def test_box_tally_counts_named_boxes_with_the_shelf_in_view_and_on_the_empty_table():
    captures = [
        capture(["hot160", "hot160"], ["hot160", "cheese145", None]),
        capture(["hot160", None], ["hot160"]),
        capture([], ["hot160"], display_visible=False),
        capture(["hot160"], None),  # the new release has not read it
        capture(["hot160"], [], version="v3"),
    ]
    assert compare.box_tally(captures) == {
        "v2": {"shelf": [2, 3, 3], "empty": [1, 0, 1], "unclear": [0, 0, 0]},
        "v3": {"shelf": [1, 1, 0], "empty": [0, 0, 0], "unclear": [0, 0, 0]},
    }
    assert compare.box_tally([capture(["hot160"], None)]) == {}


def test_box_tally_does_not_take_a_shelf_the_live_release_does_not_see_for_the_empty_table():
    # 08/12: 81 of 227 photos had the shelf, a weak zone score and no sure box of the live release. Counted as the
    # empty table, the boxes a better release drew on real cans read as boxes drawn on nothing
    weak = {"display_visible": True, "display_score": 0.7}
    captures = [
        capture(["hot160"], ["hot160", "cheese145"], **weak),  # a sure box: the shelf is there
        capture([], ["hot160", "cheese145"], **weak),
        capture([], ["hot160"], display_visible=False, display_score=0.3),
        capture(["hot160"] * 3, ["hot160"], display_visible=False, display_score=0.3),  # the shelf stands elsewhere
    ]
    assert compare.box_tally(captures)["v2"] == {"shelf": [2, 4, 3], "empty": [1, 0, 1], "unclear": [1, 0, 2]}


def test_total_boxes_adds_the_hours_of_one_release():
    rows = [
        {"hour": "20261121-14", "candidates": {"v2": {"shelf": [2, 3, 3], "empty": [1, 0, 1]}}},
        {"hour": "20261121-15", "candidates": {"v2": {"shelf": [1, 2, 4], "empty": [0, 0, 0]}}},
        {"hour": "20261121-16"},  # no new release then
        {"hour": "20261121-17", "candidates": {"v3": {"shelf": [9, 9, 9], "empty": [9, 9, 9]}}},
    ]
    assert compare.total_boxes(rows, "v2") == {
        "shelf_in_view": {"photos": 3, "live_boxes": 5, "candidate_boxes": 7},
        "empty_table": {"photos": 1, "live_boxes": 0, "candidate_boxes": 1},
        "unclear": None,  # rows from before this kind was kept apart
    }
    assert compare.total_boxes(rows[1:2], "v2")["empty_table"] is None  # no photo of the empty table: no zeros
    rows[1]["candidates"]["v2"]["unclear"] = [2, 0, 5]
    assert compare.total_boxes(rows, "v2")["unclear"] == {"photos": 2, "live_boxes": 0, "candidate_boxes": 5}
    assert compare.total_boxes(rows, "v4") is None
