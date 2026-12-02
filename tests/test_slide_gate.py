import dataclasses
import json
import os
import sys
import types

import cv2
import numpy as np
import pytest

from milk.cvoutput import Detection
from training.store_view import slide_gate, slide_train
from training.store_view.label_free import BoxRead, LabelFreeSettings
from training.store_view.labels import to_yolo
from training.store_view.slide_gallery import Gallery
from training.store_view.slide_gate import (
    GATE_FAILED_EXIT,
    S2_SHORT_EXIT,
    Unit,
    gate,
    gate_notes,
    main,
    match,
    metrics,
    s2_known,
    units_from_audit,
    units_from_truth,
)

SLIDE = frozenset({"cheese145", "hot160", "original145", "sourcream150"})
DAY = "2026-12-01"
TS = "2026-12-01T09:00:00+07:00"
REGION = (880, 120, 1520, 720)


def row(box, sku="cheese145", kind="face"):
    return {"box": list(box), "sku": sku, "kind": kind}


def audit(audit_id="AUD-1", ts=TS, boxes=(), verdicts=(), missed=(), status="done", capture_id="CAP-1"):
    return {
        "audit_id": audit_id,
        "status": status,
        "capture_id": capture_id,
        "capture_timestamp": ts,
        "ai_boxes_json": json.dumps(list(boxes)),
        "verdicts_json": json.dumps(list(verdicts)),
        "missed_json": json.dumps(list(missed)),
    }


# --- units and matching ---


def test_truth_rows_are_cans_unless_ignored():
    rows = [
        row((0, 0, 1, 1), "cheese145", "face"),
        row((0, 0, 1, 1), "unknown", "lid"),
        row((0, 0, 1, 1), "hot160", "partial"),
        row((0, 0, 1, 1), "original145", "lower"),
        row((0, 0, 1, 1), "unknown", "ignore"),
    ]
    assert units_from_truth(rows) == [
        Unit((0, 0, 1, 1), None, "cheese145", True),
        Unit((0, 0, 1, 1), None, None, True),
        Unit((0, 0, 1, 1), None, "hot160", True),
        Unit((0, 0, 1, 1), None, "original145", True),
        Unit((0, 0, 1, 1), None, None, False, ignore=True),
    ]


def test_audit_answers_become_cans_masks_and_background():
    boxes = [
        {"box_id": 1, "sku_id": "cheese145", "box": [0, 0, 10, 10]},
        {"box_id": 2, "sku_id": "cheese145", "box": [20, 0, 10, 10]},
        {"box_id": 3, "sku_id": "hot160", "box": [40, 0, 10, 10]},
        {"box_id": 4, "sku_id": "hot160", "box": [60, 0, 10, 10]},
        {"box_id": 5, "sku_id": "hot160", "box": [80, 0, 10, 10]},
        {"box_id": 6, "sku_id": "TMP-MLK-TH-00", "box": [100, 0, 10, 10]},
        {"box_id": 7, "sku_id": None, "box": [120, 0, 10, 10]},
    ]
    verdicts = [
        {"box_id": 1, "verdict": "correct", "blind": True},  # a blind pick: the flavour is known
        {"box_id": 2, "verdict": "correct"},  # Right with the name shown: a can, flavour unknown
        {"box_id": 3, "verdict": "wrong_sku", "true_sku_id": "original145", "blind": True},
        {"box_id": 4, "verdict": "not_product"},  # not a can
        {"box_id": 5, "verdict": "out_of_scope"},  # neither a can nor a false box
        {"box_id": 6, "verdict": "correct"},  # a TH pack is not a Slide can
        {"box_id": 7, "verdict": "correct"},  # goods outside the catalogue: nothing
    ]
    missed = [
        {"sku_id": "sourcream150", "x": 5, "y": 50},
        {"sku_id": None, "look_alikes": sorted(SLIDE), "x": 25, "y": 50},  # flavour not visible
        {"sku_id": "TMP-MLK-TH-00", "x": 45, "y": 50},  # a missed TH pack
    ]
    assert units_from_audit(audit(boxes=boxes, verdicts=verdicts, missed=missed), SLIDE) == [
        Unit((0, 0, 10, 10), None, "cheese145", True),
        Unit((20, 0, 10, 10), None, None, True),
        Unit((40, 0, 10, 10), None, "original145", True),
        Unit((60, 0, 10, 10), None, None, False),
        Unit((80, 0, 10, 10), None, None, False, ignore=True),
        Unit(None, (5.0, 50.0), "sourcream150", True),
        Unit(None, (25.0, 50.0), None, True),
    ]


def test_a_box_matches_the_can_its_centre_lies_in():
    units = units_from_truth([row((0, 0, 10, 10)), row((20, 0, 10, 10), "hot160")])
    result = match([((2, 2, 6, 6), 0.9, "cheese145"), ((12, 2, 6, 6), 0.8, "hot160")], units)
    # (5, 5) lies in the cheese can; (15, 5) lies in no can
    assert result == {
        "found": 1,
        "cans": 2,
        "flavour_right": 1,
        "flavour_known": 1,
        "per_sku": {"cheese145": [1, 1]},
        "sku_units": {"cheese145": 1, "hot160": 1},  # the cans of each known flavour, found or not
        "confusion": {"cheese145": {"cheese145": 1}},
        "extra": [(12, 2, 6, 6)],
    }


def test_the_surer_box_takes_a_can_first_one_to_one():
    units = units_from_truth([row((0, 0, 10, 10))])
    result = match([((2, 2, 6, 6), 0.6, "cheese145"), ((1, 1, 8, 8), 0.9, "hot160")], units)
    assert (result["found"], result["flavour_right"], result["extra"]) == (1, 0, [(2, 2, 6, 6)])


def test_a_box_in_two_cans_takes_the_one_whose_centre_is_nearest():
    units = units_from_truth([row((0, 0, 20, 20), "cheese145"), row((8, 0, 20, 20), "hot160")])
    result = match([((12, 5, 10, 10), 0.9, "hot160")], units)  # centre (17, 10): cans centred at (10, 10), (18, 10)
    assert result["per_sku"] == {"hot160": [1, 1]}


def test_a_missed_point_is_found_by_a_box_around_it():
    units = units_from_audit(audit(missed=[{"sku_id": "hot160", "x": 105, "y": 55}]), SLIDE)
    assert units == [Unit(None, (105.0, 55.0), "hot160", True)]
    around = match([((100, 50, 10, 10), 0.9, "hot160")], units)
    assert (around["found"], around["flavour_right"], around["flavour_known"]) == (1, 1, 1)
    elsewhere = match([((200, 50, 10, 10), 0.9, "hot160")], units)
    assert (elsewhere["found"], elsewhere["cans"], elsewhere["extra"]) == (0, 1, [(200, 50, 10, 10)])
    # a can nobody found still counts towards its flavour's units
    assert metrics([elsewhere])["per_sku"] == {"hot160": {"right": 0, "known": 0, "units": 1}}


def test_flavour_counts_only_known_flavours():
    shown = audit(
        boxes=[{"box_id": 1, "sku_id": "cheese145", "box": [40, 0, 10, 10]}],
        verdicts=[{"box_id": 1, "verdict": "correct"}],  # the name was shown: the flavour stays unknown
    )
    units = units_from_truth([row((0, 0, 10, 10), "cheese145"), row((20, 0, 10, 10), "unknown", "lid")])
    units += units_from_audit(shown, SLIDE)
    boxes = [((0, 0, 10, 10), 0.9, "cheese145"), ((20, 0, 10, 10), 0.8, "hot160"), ((40, 0, 10, 10), 0.7, "hot160")]
    result = match(boxes, units)
    assert (result["found"], result["cans"], result["flavour_right"], result["flavour_known"]) == (3, 3, 1, 1)
    m = metrics([result])
    assert (m["found"], m["flavour"], m["cans"], m["flavour_known"]) == (1.0, 1.0, 3, 1)
    assert m["per_sku"] == {"cheese145": {"right": 1, "known": 1, "units": 1}}


def test_extras_count_only_inside_the_truth_region():
    units = units_from_truth([row((900, 200, 100, 100)), row((1300, 500, 100, 100), "unknown", "ignore")])
    boxes = [
        ((900, 200, 100, 100), 0.9, "cheese145"),  # the can
        ((1000, 600, 50, 50), 0.8, "hot160"),  # centre (1025, 625): an extra inside the region
        ((100, 100, 50, 50), 0.7, "hot160"),  # an extra outside the region
        ((1320, 520, 50, 50), 0.6, "hot160"),  # on the ignore row: not an extra
    ]
    frame = match(boxes, units)
    assert frame["extra"] == [(1000, 600, 50, 50), (100, 100, 50, 50)]
    empty = match([], units)
    assert metrics([frame, empty], REGION)["extra_per_frame"] == 0.5
    assert metrics([frame, empty])["extra_per_frame"] is None  # no region: extras are not measured
    assert metrics([], REGION) == {
        "found": None,
        "flavour": None,
        "cans": 0,
        "flavour_known": 0,
        "per_sku": {},
        "confusion": {},
        "extra_per_frame": None,
        "frames": 0,
    }


def test_match_counts_a_barbecue_can_named_hot():
    units = units_from_truth([row((0, 0, 10, 10), "bbq150"), row((20, 0, 10, 10), "hot160")])
    result = match([((2, 2, 6, 6), 0.9, "hot160"), ((22, 2, 6, 6), 0.8, None)], units)
    assert result["confusion"] == {"bbq150": {"hot160": 1}, "hot160": {"none": 1}}  # a box with no name is "none"
    assert match([], units)["confusion"] == {}  # a can nobody found is no confusion
    unknown = units_from_truth([row((0, 0, 10, 10), "unknown", "lid")])
    assert match([((2, 2, 6, 6), 0.9, "hot160")], unknown)["confusion"] == {}  # only known flavours


def test_metrics_sums_confusions_over_frames():
    units = units_from_truth([row((0, 0, 10, 10), "bbq150")])
    named_hot = match([((2, 2, 6, 6), 0.9, "hot160")], units)
    named_right = match([((2, 2, 6, 6), 0.9, "bbq150")], units)
    m = metrics([named_hot, named_hot, named_right])
    assert m["confusion"] == {"bbq150": {"hot160": 2, "bbq150": 1}}


def test_s2_counts_known_cans_of_done_scoring_and_teaching_frames_of_held_out_days():
    boxes = [{"box_id": 1, "sku_id": "cheese145", "box": [0, 0, 10, 10]}]
    blind = [{"box_id": 1, "verdict": "correct", "blind": True}]
    two_boxes = boxes + [{"box_id": 2, "sku_id": "hot160", "box": [20, 0, 10, 10]}]
    two_blind = blind + [{"box_id": 2, "verdict": "correct", "blind": True}]
    audits = [
        audit("AUD-1", TS, boxes, blind),
        audit("TRN-1", "2026-11-30T18:30:00+00:00", boxes, blind),  # 01:30 on 1/12 in ICT
        audit("AUD-2", "2026-12-01T18:00:00+00:00", two_boxes, two_blind),  # 01:00 on 2/12 in ICT
        audit("AUD-3", TS, boxes, blind, status="pending"),
        audit("REV-1", TS, boxes, blind),
        audit("CHK-1", TS, boxes, blind),
        audit("TRN-2", TS, missed=[{"sku_id": "hot160", "x": 1, "y": 1}]),
        audit("AUD-4", "", boxes, blind),  # no capture time: its day cannot be told
    ]
    assert s2_known(audits, [DAY], SLIDE) == 3


# --- gate C ---


def m_(found=0.9, flavour=0.8, per_sku=None, extra=None):
    return {
        "found": found,
        "flavour": flavour,
        "cans": 100,
        "flavour_known": 80,
        "per_sku": per_sku or {},
        "extra_per_frame": extra,
        "frames": 10,
    }


def release(found=0.9, flavour=0.8, per_sku=None, extras=0.1, night=0.0):
    return {
        "S1": m_(extra=extras),
        "S2": m_(),
        "pooled": m_(found, flavour, per_sku),
        "S3": {"night_per_100": night, "frames": 0 if night is None else 20, "notes": []},
        "TH": {"failures": [], "summary": {}},
    }


def cell(right, known, units):
    return {"right": right, "known": known, "units": units}


def test_first_gate_needs_ten_points_more_flavour():
    live = release(flavour=0.71)
    failures = gate(release(flavour=0.80), live, True, [])
    assert failures == ["flavour 80% vs live 71%, needs 81%"]
    assert "needs" in failures[0]
    assert gate(release(flavour=0.81), live, True, []) == []


def test_first_gate_needs_found_at_least_live():
    live = release(found=0.86, flavour=0.71)
    assert gate(release(found=0.86, flavour=0.95), live, True, []) == []
    assert gate(release(found=0.85, flavour=0.95), live, True, []) == ["found 85% vs live 86%, needs 86%"]


def test_later_gate_allows_two_points_less():
    live = release(found=0.86, flavour=0.71)
    assert gate(release(found=0.84, flavour=0.70), live, False, []) == []
    assert gate(release(found=0.86, flavour=0.68), live, False, []) == ["flavour 68% vs live 71%, needs 69%"]
    assert gate(release(found=0.83, flavour=0.71), live, False, []) == ["found 83% vs live 86%, needs 84%"]


def test_a_flavour_with_fewer_than_20_cans_is_not_judged_alone():
    # the answers' count decides (cans of a known flavour in S1 + S2, "units"), whichever release found them
    live = release(per_sku={"cheese145": cell(10, 10, 25), "hot160": cell(10, 10, 15)})
    new = release(per_sku={"cheese145": cell(9, 10, 25), "hot160": cell(5, 10, 15)})
    # cheese: 25 known cans, of which the live release found only 10, is judged; hot: 15 known cans is not, however far
    # it falls (50% vs 100%)
    assert gate(new, live, False, []) == ["cheese145 flavour 90% vs live 100%, may fall at most 5 points"]
    exactly_five = release(per_sku={"cheese145": cell(19, 20, 25), "hot160": cell(5, 10, 15)})
    assert gate(exactly_five, live, False, []) == []
    lost = release(per_sku={"cheese145": cell(0, 0, 25), "hot160": cell(0, 0, 15)})
    assert gate(lost, live, False, []) == ["cheese145 flavour not measured vs live 100%, may fall at most 5 points"]
    # a flavour the live release found none of has no rate to fall from: noted, not judged
    unseen = release(per_sku={"cheese145": cell(0, 0, 25)})
    assert gate(release(per_sku={"cheese145": cell(5, 10, 25)}), unseen, False, []) == []


def test_a_flavour_the_live_release_matched_on_few_cans_is_noted_not_judged():
    # v3 misses many lower-tier Hot cans: its rate on 2 of 25 cans would fail a better model
    few = release(per_sku={"hot160": cell(2, 2, 25)})
    better = release(per_sku={"hot160": cell(10, 20, 25)})
    assert gate(better, few, False, []) == []
    assert gate_notes(better, few) == ["hot160 not judged: live matched 2 of its cans"]
    twelve = release(per_sku={"hot160": cell(12, 12, 25)})
    assert gate(better, twelve, False, []) == ["hot160 flavour 50% vs live 100%, may fall at most 5 points"]
    assert gate_notes(better, twelve) == []
    # a new release that matched none of 25 answered cans fails, however few the live one matched
    lost = release(per_sku={"hot160": cell(0, 0, 25)})
    assert gate(lost, few, False, []) == ["hot160 flavour not measured vs live 100%, may fall at most 5 points"]
    # under 20 answered cans: neither judged nor noted
    small_live, small_new = release(per_sku={"hot160": cell(2, 2, 15)}), release(per_sku={"hot160": cell(5, 10, 15)})
    assert (gate(small_new, small_live, False, []), gate_notes(small_new, small_live)) == ([], [])


def test_extras_above_0_3_per_frame_fail():
    assert gate(release(extras=0.3), release(), False, []) == []
    assert gate(release(extras=0.4), release(), False, []) == ["extras 0.4 per frame, needs at most 0.3"]


def test_night_boxes_may_exceed_live_by_one_per_100():
    live = release(night=1.0)
    assert gate(release(night=2.0), live, False, []) == []
    assert gate(release(night=3.2), live, False, []) == ["night 3.2 per 100 vs live 1.0, needs at most 2.0"]


def test_th_failures_fail_the_gate():
    failures = gate(release(), release(), False, ["frames: recall 0.800 < 0.85", "segments: recall 0.810 < 0.85"])
    assert failures == ["TH: frames: recall 0.800 < 0.85", "TH: segments: recall 0.810 < 0.85"]


def test_a_number_that_could_not_be_measured_fails():
    nothing = release(found=None, flavour=None, extras=None, night=None)
    # a night without held-out night frames is not judged: S3 notes it instead (R30)
    assert gate(nothing, release(night=None), False, []) == [
        "found not measured",
        "flavour not measured",
        "extras not measured",
    ]


# --- s2-check ---


def blind_rights(n, audit_id, ts=TS, blind=True):
    boxes = [{"box_id": i, "sku_id": "cheese145", "box": [10 * i, 0, 10, 10]} for i in range(n)]
    verdicts = [{"box_id": i, "verdict": "correct", **({"blind": True} if blind else {})} for i in range(n)]
    return audit(audit_id, ts, boxes, verdicts)


def write_json(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data), encoding="utf-8")
    return path


def slide_config(tmp_path):
    return write_json(tmp_path / "config.json", {"groups": {"slide": {"classes": sorted(SLIDE)}}})


def days_file(tmp_path):
    return write_json(tmp_path / "holdout_days.json", [{"day": DAY, "start": "2026-11-30", "drawn_at": TS}])


def test_s2_check_needs_100_known_cans(tmp_path, capsys):
    audits = [
        blind_rights(50, "AUD-1"),
        blind_rights(49, "TRN-1"),
        blind_rights(10, "AUD-2", ts="2026-11-30T09:00:00+07:00"),  # not a held-out day
        {**blind_rights(10, "AUD-3"), "status": "pending"},
        blind_rights(10, "CHK-1"),  # a check sheet
        blind_rights(10, "AUD-4", blind=False),  # Rights given while the name was shown
    ]
    args = ["s2-check", "--audits", str(tmp_path / "audits.json"), "--holdout-days", str(days_file(tmp_path))]
    args += ["--config", str(slide_config(tmp_path)), "--group", "slide", "--min", "100"]
    write_json(tmp_path / "audits.json", audits)
    assert main(args) == S2_SHORT_EXIT
    assert "too few held-out answers (S2: 99 cans with a known flavour, needs 100)" in capsys.readouterr().out
    audits[1] = blind_rights(50, "TRN-1")
    write_json(tmp_path / "audits.json", audits)
    assert main(args) == 0
    assert "S2: 100 cans with a known flavour" in capsys.readouterr().out


# --- run ---

LIVE_ID = "long-store-v1-det+slide-v3"
TH_BOX = (1000, 100, 60, 120)
CAN1, CAN2, CAN3 = (900, 200, 100, 100), (1100, 200, 100, 100), (1300, 200, 100, 100)


def slide(box, sku, conf=0.9):
    return Detection(sku, sku, conf, box)


def th(box, conf=0.9):
    return Detection("TMP-MLK-TH-00", "TH true milk", conf, box)


# Each frame is told apart by its width. 11: the S1 keyframe; 13, 14: the S2 scoring and teaching frames; 17, 18: the
# held-out night; 20, 21: the TH held-out day and negative segments of 25/11. 12, 15, 16, 19, 22 (a TH train segment),
# 24 (a TH held-out transient segment) must never be scored, nor 23 (a TH held-out segment of 23/11 evening) unless
# --th-day names that day.
LIVE_DETS = {
    11: [
        slide(CAN1, "cheese145", 0.9),
        slide(CAN2, "original145", 0.8),
        slide(CAN3, "cheese145", 0.7),
        slide((1320, 520, 50, 50), "hot160", 0.6),  # on the ignore row
        slide((1000, 600, 50, 50), "hot160", 0.5),  # an extra in the truth region
        slide((100, 100, 50, 50), "hot160", 0.4),  # an extra outside it
        th(CAN1, 0.3),  # a milk box is never a Slide box
    ],
    13: [slide(CAN1, "cheese145"), slide((1480, 580, 40, 40), "cheese145")],
    14: [slide(CAN1, "original145")],
    17: [],
    18: [],
    20: [th(TH_BOX)],
    21: [],
}
NEW_DETS = {
    11: [slide(CAN1, "cheese145"), slide(CAN3, "hot160")],
    13: [
        slide(CAN1, "cheese145"),
        slide(CAN2, "original145"),
        slide((1480, 580, 40, 40), "hot160"),
        slide((680, 580, 40, 40), "original145"),
    ],
    14: [slide(CAN1, "cheese145")],
    17: [slide(CAN1, "hot160")],  # one named box on a night frame
    18: [th(CAN1)],
    20: [th(TH_BOX)],
    21: [],
}
NEVER = {width: [slide(CAN1, "cheese145")] for width in (12, 15, 16, 19, 22)}


class FakePipeline:
    def __init__(self, dets, seen):
        self.dets, self.seen = dets, seen

    def detect(self, image):
        self.seen.append(image.shape[1])
        return list(self.dets.get(image.shape[1], []))


@pytest.fixture
def layout(tmp_path, monkeypatch):
    """Everything `run` reads, and a fake load_pipeline that gives each release its own boxes."""
    for key in [k for k in os.environ if k.startswith("MILK_")]:
        monkeypatch.delenv(key)
    monkeypatch.setitem(sys.modules, "torch", types.SimpleNamespace())
    monkeypatch.setattr(slide_train, "_nvidia_smi", lambda: "32607, 1000\n")  # 30.9 GB free
    frames = tmp_path / "frames"
    manifest = []

    def frame(cid, ts, width):
        day = ts[:10]
        (frames / day).mkdir(parents=True, exist_ok=True)
        cv2.imwrite(str(frames / day / f"{cid}.jpg"), np.zeros((8, width, 3), np.uint8))
        manifest.append({"capture_id": cid, "capture_timestamp": ts, "path": f"{day}/{cid}.jpg"})
        if cid.startswith("N"):
            manifest[-1]["display_visible"] = False  # the night frames: the display is dark

    frame("K1", "2026-11-25T10:00:00+07:00", 11)
    frame("K2", "2026-11-24T10:00:00+07:00", 12)
    frame("A1", "2026-12-01T09:00:00+07:00", 13)
    frame("A2", "2026-12-01T10:00:00+07:00", 14)
    frame("A3", "2026-11-30T09:00:00+07:00", 15)
    frame("A4", "2026-12-01T11:00:00+07:00", 16)
    frame("N1", "2026-12-01T02:00:00+07:00", 17)
    frame("N2", "2026-12-01T03:00:00+07:00", 18)
    frame("N3", "2026-11-30T02:00:00+07:00", 19)
    frame("T1", "2026-11-25T11:00:00+07:00", 20)
    frame("T2", "2026-11-25T02:00:00+07:00", 21)
    frame("T3", "2026-11-25T13:00:00+07:00", 22)
    frame("T4", "2026-11-23T19:00:00+07:00", 23)
    frame("T5", "2026-11-25T15:00:00+07:00", 24)
    (frames / "manifest.jsonl").write_text("".join(json.dumps(r) + "\n" for r in manifest), encoding="utf-8")

    truth = write_json(
        tmp_path / "truth.json",
        {
            "K1": [row(CAN1, "cheese145"), row(CAN2, "unknown", "lid"), row(CAN3, "hot160")]
            + [row((1300, 500, 100, 100), "unknown", "ignore")],
            "K2": [row(CAN1, "cheese145")],
        },
    )
    a1_boxes = [
        {"box_id": 1, "sku_id": "cheese145", "box": list(CAN1)},
        {"box_id": 2, "sku_id": "original145", "box": list(CAN2)},
        {"box_id": 3, "sku_id": "TMP-MLK-TH-00", "box": list(CAN3)},
        {"box_id": 4, "sku_id": "hot160", "box": [100, 100, 50, 50]},
    ]
    a1_verdicts = [
        {"box_id": 1, "verdict": "correct", "blind": True},
        {"box_id": 2, "verdict": "correct"},
        {"box_id": 3, "verdict": "correct"},
        {"box_id": 4, "verdict": "not_product"},
    ]
    a1_missed = [
        {"sku_id": "hot160", "x": 1500, "y": 600},
        {"sku_id": None, "look_alikes": sorted(SLIDE), "x": 700, "y": 600},
    ]
    a2_boxes = [{"box_id": 1, "sku_id": "original145", "box": list(CAN1)}]
    a2_verdicts = [{"box_id": 1, "verdict": "wrong_sku", "true_sku_id": "cheese145"}]
    audits = write_json(
        tmp_path / "audits.json",
        [
            audit("AUD-1", "2026-12-01T09:00:00+07:00", a1_boxes, a1_verdicts, a1_missed, capture_id="A1"),
            audit("TRN-1", "2026-12-01T10:00:00+07:00", a2_boxes, a2_verdicts, capture_id="A2"),
            audit("AUD-2", "2026-11-30T09:00:00+07:00", a2_boxes, a2_verdicts, capture_id="A3"),
            audit("AUD-3", "2026-12-01T11:00:00+07:00", a2_boxes, a2_verdicts, status="pending", capture_id="A4"),
        ],
    )
    negatives = tmp_path / "negatives"
    write_json(negatives / "20261201.json", ["N1", "N2"])
    write_json(negatives / "20261130.json", ["N3"])
    th_segments = write_json(
        tmp_path / "th_segments.json",
        [
            {
                "id": "th-1",
                "split": "holdout",
                "kind": "day",
                "members": ["T1"],
                "first_ts": "2026-11-25T11:00:00+07:00",
            },
            {
                "id": "th-2",
                "split": "holdout",
                "kind": "negative",
                "members": ["T2"],
                "first_ts": "2026-11-25T02:00:00+07:00",
            },
            {"id": "th-3", "split": "train", "kind": "day", "members": ["T3"], "first_ts": "2026-11-25T13:00:00+07:00"},
            {
                "id": "th-4",
                "split": "holdout",
                "kind": "day",
                "members": ["T4"],
                "first_ts": "2026-11-23T19:00:00+07:00",
            },
            {
                "id": "th-5",
                "split": "holdout",
                "kind": "transient",
                "members": ["T5"],
                "first_ts": "2026-11-25T15:00:00+07:00",
            },
        ],
    )
    th_labels = tmp_path / "th_labels"
    th_labels.mkdir()
    (th_labels / "T1.txt").write_text("\n".join(to_yolo([list(TH_BOX)], 2560, 1440)) + "\n")
    (th_labels / "T2.txt").write_text("")
    (th_labels / "T3.txt").write_text("\n".join(to_yolo([list(TH_BOX)], 2560, 1440)) + "\n")
    (th_labels / "T4.txt").write_text("\n".join(to_yolo([list(TH_BOX)], 2560, 1440)) + "\n")
    (th_labels / "T5.txt").write_text("\n".join(to_yolo([list(TH_BOX)], 2560, 1440)) + "\n")

    release_json = write_json(
        tmp_path / "releases" / LIVE_ID / "release.json",
        {
            "id": LIVE_ID,
            "kind": "baseline",
            "env": {"MILK_PIPELINE": "long+slide", "MILK_LONG_DIR": "C:/long", "MILK_SLIDE_WEIGHTS": "C:/slide/v3.pt"},
        },
    )
    worker_env = tmp_path / "worker.env"
    worker_env.write_text("# worker settings\nMILK_DEVICE=cpu\nMILK_SLIDE_CONF=0.9\nMILK_SLIDE_WEIGHTS=C:/old.pt\n")
    new_weights = tmp_path / "run" / "train" / "slide.pt"
    new_weights.parent.mkdir(parents=True)
    new_weights.write_bytes(b"weights")

    loads, seen = [], {"live": [], "new": []}
    th_only = {23: [th(TH_BOX)], 24: [th(TH_BOX)]}
    dets = {"live": {**LIVE_DETS, **NEVER, **th_only}, "new": {**NEW_DETS, **NEVER, **th_only}}

    def fake_load_pipeline(kind, models_dir, env=None):
        loads.append((kind, models_dir, {k: v for k, v in env.items() if k.startswith("MILK_")}))
        name = "new" if env["MILK_SLIDE_WEIGHTS"] == str(new_weights.resolve()) else "live"
        return FakePipeline(dets[name], seen[name])

    monkeypatch.setattr("milk.pipeline.load_pipeline", fake_load_pipeline)
    out = tmp_path / "run" / "gate.json"
    argv = ["run", "--live-release", str(release_json), "--new-weights", str(new_weights)]
    argv += ["--env-file", str(worker_env), "--truth", str(truth), "--audits", str(audits)]
    argv += ["--holdout-days", str(days_file(tmp_path)), "--frames", str(frames), "--negatives-dir", str(negatives)]
    argv += ["--th-segments", str(th_segments), "--th-labels", str(th_labels), "--config", str(slide_config(tmp_path))]
    argv += ["--group", "slide", "--truth-region", "880,120,1520,720", "--out", str(out)]
    return types.SimpleNamespace(
        argv=argv,
        out=out,
        loads=loads,
        seen=seen,
        dets=dets,
        release_json=release_json,
        new_weights=new_weights,
        negatives=negatives,
        frames=frames,
        truth=truth,
    )


def test_a_busy_gpu_pauses_the_gate_before_any_release_is_loaded(layout, monkeypatch, capsys):
    """R64: on a GPU the machine's user keeps busy, the gate ran out of memory, failed the run and threw the trained
    weights away; now the stage pauses (exit 3) and the gate runs another night on the same weights."""
    monkeypatch.setattr(slide_train, "_nvidia_smi", lambda: "32607, 20607\n")  # 11.7 GB free
    assert main(layout.argv) == 3  # --min-free-gb defaults to 18, as for training
    assert layout.loads == [] and not layout.out.exists()
    assert "GPU busy: 11.7 GB free, 18 GB needed" in capsys.readouterr().err
    assert main(layout.argv + ["--min-free-gb", "10"]) == GATE_FAILED_EXIT  # the bar is the caller's


@pytest.mark.parametrize("reading", ["", "garbage", "32607"])
def test_unreadable_gpu_memory_fails_the_gate_without_a_pause(layout, monkeypatch, reading):
    monkeypatch.setattr(slide_train, "_nvidia_smi", lambda: reading)
    assert main(layout.argv) == 1 and layout.loads == []


def test_an_error_while_scoring_is_no_pause(layout, monkeypatch):
    def out_of_memory(self, image):
        raise RuntimeError("CUDA out of memory")

    monkeypatch.setattr(FakePipeline, "detect", out_of_memory)
    with pytest.raises(RuntimeError):  # uncaught: the CLI exits 1, and the run fails as before
        main(layout.argv)


def test_run_scores_both_releases_on_the_same_frames(layout):
    assert main(layout.argv) == GATE_FAILED_EXIT
    assert layout.seen["live"] == layout.seen["new"]
    assert sorted(layout.seen["live"]) == [11, 13, 14, 17, 18, 20, 21]
    result = json.loads(layout.out.read_text(encoding="utf-8"))
    live, new = result["live"], result["new"]
    assert live["S1"] == {
        "found": 1.0,
        "flavour": 0.5,
        "cans": 3,
        "flavour_known": 2,
        "per_sku": {"cheese145": cell(1, 1, 1), "hot160": cell(0, 1, 1)},
        "confusion": live["S1"]["confusion"],
        "extra_per_frame": 1.0,
        "frames": 1,
    }
    assert (new["S1"]["found"], new["S1"]["flavour"], new["S1"]["extra_per_frame"]) == (2 / 3, 1.0, 0.0)
    assert (live["S2"]["found"], live["S2"]["flavour"], live["S2"]["cans"], live["S2"]["frames"]) == (0.6, 1 / 3, 5, 2)
    assert (new["S2"]["found"], new["S2"]["flavour"], new["S2"]["flavour_known"]) == (1.0, 1.0, 3)
    assert live["pooled"] == {
        "found": 0.75,
        "flavour": 0.4,
        "cans": 8,
        "flavour_known": 5,
        "per_sku": {"cheese145": cell(2, 3, 3), "hot160": cell(0, 2, 2)},
        "confusion": live["pooled"]["confusion"],
        "extra_per_frame": None,
        "frames": 3,
    }
    assert (new["pooled"]["found"], new["pooled"]["flavour"]) == (0.875, 1.0)
    assert {sku: c["units"] for sku, c in new["pooled"]["per_sku"].items()} == {"cheese145": 3, "hot160": 2}
    assert live["S3"] == {"night_per_100": 0.0, "frames": 2, "notes": []}
    assert new["S3"] == {"night_per_100": 50.0, "frames": 2, "notes": []}
    for r in (live, new):
        assert r["TH"]["failures"] == []
        assert r["TH"]["summary"]["frames"]["frames"] == 2
        assert r["TH"]["summary"]["frames"]["recall"] == 1.0
    assert result["first"] is True
    assert (result["s2_known"], result["s2_scored_known"]) == (3, 3)
    assert result["failures"] == ["night 50.0 per 100 vs live 0.0, needs at most 1.0"]
    assert result["notes"] == []


def test_gate_json_has_the_agreed_shape(layout):
    main(layout.argv)
    result = json.loads(layout.out.read_text(encoding="utf-8"))
    assert set(result) == {"first", "live", "new", "s2_known", "s2_scored_known", "failures", "notes"}
    assert isinstance(result["first"], bool) and isinstance(result["s2_known"], int)
    assert isinstance(result["s2_scored_known"], int)
    assert all(isinstance(f, str) for f in result["failures"] + result["notes"])
    for r in (result["live"], result["new"]):
        assert set(r) == {"S1", "S2", "pooled", "S3", "TH"}
        for name in ("S1", "S2", "pooled"):
            assert set(r[name]) == {
                "found",
                "flavour",
                "cans",
                "flavour_known",
                "per_sku",
                "confusion",
                "extra_per_frame",
                "frames",
            }
            assert all(set(c) == {"right", "known", "units"} for c in r[name]["per_sku"].values())
        assert set(r["S3"]) == {"night_per_100", "frames", "notes"}
        assert all(isinstance(note, str) for note in r["S3"]["notes"])
        assert set(r["TH"]) == {"failures", "summary"}
        assert set(r["TH"]["summary"]) == {"frames", "segments"}


def test_gate_json_carries_both_confusions(layout):
    main(layout.argv)
    result = json.loads(layout.out.read_text(encoding="utf-8"))
    for r in (result["live"], result["new"]):
        pooled = r["pooled"]
        table = pooled["confusion"]
        # every can with a known flavour that was found appears once; the diagonal is the cans named right
        assert sum(n for row_ in table.values() for n in row_.values()) == pooled["flavour_known"]
        assert sum(row_.get(sku, 0) for sku, row_ in table.items()) == sum(
            c["right"] for c in pooled["per_sku"].values()
        )
        assert {sku: sum(row_.values()) for sku, row_ in table.items()} == {
            sku: c["known"] for sku, c in pooled["per_sku"].items() if c["known"]
        }
    assert result["live"]["pooled"]["confusion"]["hot160"] != {"hot160": 2}  # live named a Hot can wrong


def test_each_release_is_loaded_with_its_own_settings(layout):
    main(layout.argv)
    (kind_live, dir_live, live), (kind_new, dir_new, new) = layout.loads
    assert (kind_live, dir_live, kind_new, dir_new) == ("long+slide", "", "long+slide", "")
    # worker.env's own model settings are dropped, its other settings kept, then the release's settings
    assert live == {
        "MILK_DEVICE": "cpu",
        "MILK_PIPELINE": "long+slide",
        "MILK_LONG_DIR": "C:/long",
        "MILK_SLIDE_WEIGHTS": "C:/slide/v3.pt",
        "MILK_MODEL_VERSION": LIVE_ID,
    }
    assert {k: v for k, v in new.items() if k != "MILK_MODEL_VERSION"} == {
        **{k: v for k, v in live.items() if k != "MILK_MODEL_VERSION"},
        "MILK_SLIDE_WEIGHTS": str(layout.new_weights.resolve()),
    }
    assert "MILK_SLIDE_WEIGHTS" not in os.environ  # the process environment is left alone


def test_a_live_release_from_a_training_run_is_held_to_the_later_rules(layout):
    layout.dets["new"][17] = []  # no box on the night
    layout.dets["new"][11] = [slide(CAN1, "original145"), slide(CAN3, "cheese145")]
    layout.dets["new"][13] = [
        slide(CAN1, "cheese145"),
        slide(CAN2, "original145"),
        slide((1480, 580, 40, 40), "original145"),
        slide((680, 580, 40, 40), "original145"),
    ]
    # the new release names 2 of the 5 known flavours right, as the live one does: no gain of 10 points
    assert main(layout.argv) == GATE_FAILED_EXIT
    assert json.loads(layout.out.read_text(encoding="utf-8"))["failures"] == ["flavour 40% vs live 40%, needs 50%"]
    data = json.loads(layout.release_json.read_text(encoding="utf-8"))
    layout.release_json.write_text(json.dumps({**data, "training_run": "train-20261203-2200"}), encoding="utf-8")
    assert main(layout.argv) == 0
    result = json.loads(layout.out.read_text(encoding="utf-8"))
    assert (result["first"], result["failures"]) == (False, [])


def test_a_run_without_held_out_night_frames_is_not_judged_on_the_night(layout):
    note = "night not measured (no held-out night frames)"
    nights = layout.negatives / "20261201.json"
    for no_frames in ("an empty night", "no night file"):
        if no_frames == "an empty night":
            write_json(nights, [])
        else:
            nights.unlink()
        layout.seen["live"].clear()
        assert main(layout.argv) == 0, no_frames  # the new release's box on the night frame is never read
        result = json.loads(layout.out.read_text(encoding="utf-8"))
        assert result["live"]["S3"] == result["new"]["S3"] == {"night_per_100": None, "frames": 0, "notes": [note]}
        assert result["failures"] == []
        assert sorted(layout.seen["live"]) == [11, 13, 14, 20, 21]


def test_th_is_scored_on_the_held_out_segments_of_25_11_only(layout):
    main(layout.argv)
    assert 23 not in layout.seen["live"]  # the held-out TH segment of 23/11 evening
    assert json.loads(layout.out.read_text(encoding="utf-8"))["new"]["TH"]["summary"]["frames"]["frames"] == 2
    layout.seen["live"].clear()
    main(layout.argv + ["--th-day", "2026-11-23"])
    assert (23 in layout.seen["live"], 20 in layout.seen["live"], 21 in layout.seen["live"]) == (True, False, False)


def test_an_s2_frame_that_cannot_be_read_fails_the_gate(layout):
    layout.dets["new"][17] = []  # nothing else fails
    (layout.frames / "2026-12-01" / "A2.jpg").unlink()  # the teaching frame is not in --frames
    assert main(layout.argv) == GATE_FAILED_EXIT
    result = json.loads(layout.out.read_text(encoding="utf-8"))
    assert result["failures"] == ["S2: 1 of 2 frames not read"]
    assert (result["s2_known"], result["s2_scored_known"]) == (3, 2)  # the answers hold 3 known cans, A2 held 1


def test_an_s1_keyframe_without_a_capture_time_or_a_readable_frame_fails_the_gate(layout):
    layout.dets["new"][17] = []  # nothing else fails
    truth = json.loads(layout.truth.read_text(encoding="utf-8"))
    write_json(layout.truth, {**truth, "K8": [row(CAN1)], "K9": [row(CAN1)]})
    (layout.frames / "2026-11-25" / "K8.jpg").write_bytes(b"not a picture")  # in the 25/11 window, unreadable
    with (layout.frames / "manifest.jsonl").open("a", encoding="utf-8") as manifest:  # K9 gets no row: no time
        row_k8 = {"capture_id": "K8", "capture_timestamp": "2026-11-25T12:00:00+07:00", "path": "2026-11-25/K8.jpg"}
        manifest.write(json.dumps(row_k8) + "\n")
    assert main(layout.argv) == GATE_FAILED_EXIT
    assert json.loads(layout.out.read_text(encoding="utf-8"))["failures"] == ["S1: 2 of 3 frames not read"]


# --- the label-free check ---

GALLERY = None  # set by fake_reads: a small saved gallery with a far threshold


@pytest.fixture
def fake_reads(tmp_path, monkeypatch):
    """read_frame answers for every box with the flavour the release gave it; `far` says the crop is near no flavour."""
    saved = tmp_path / "gallery.npz"
    Gallery(np.zeros((2, 144)), np.array(["a", "b"]), np.array(["x", "y"]), "t", far_threshold=0.5).save(saved)
    monkeypatch.setattr(sys.modules[__name__], "GALLERY", saved)
    fake = types.SimpleNamespace(far=False)

    def read_frame(image, boxes, gallery, classes, release, frame):
        return [BoxRead(release, frame, sku, sku, fake.far) for _, sku in boxes if sku in classes]

    monkeypatch.setattr(slide_gate, "read_frame", read_frame)
    return fake


def lf(day, **kw):
    return ["--gallery", str(GALLERY), "--label-free", json.dumps({"day": day, **kw})]


def test_the_label_free_check_reads_the_held_out_days_daytime_frames(layout, fake_reads):
    assert main(layout.argv + lf("2026-12-01", min_read_boxes=1)) == GATE_FAILED_EXIT  # night rule, as before
    block = json.loads(layout.out.read_text())["label_free"]
    assert (block["day"], block["frames"]) == ("2026-12-01", 3)  # A1, A2, A4; never N1, N2
    assert (block["live"]["boxes"], block["new"]["boxes"], block["failures"]) == (4, 6, [])


def test_label_free_failures_join_the_gate_failures(layout, fake_reads):
    fake_reads.far = True
    main(layout.argv + lf("2026-12-01", min_read_boxes=1))
    result = json.loads(layout.out.read_text())
    line = "possible new product: 100% of Slide boxes on 2026-12-01 match no known flavour (limit 10%)"
    assert line in result["failures"] and result["label_free"]["failures"] == [line]


def test_label_free_failures_come_first_so_the_stopped_row_keeps_them(layout, fake_reads):
    from ops.cycle_result import stopped_row
    from ops.cycle_state import RunState

    fake_reads.far = True
    main(layout.argv + lf("2026-12-01", min_read_boxes=1))
    result = json.loads(layout.out.read_text())
    line = "possible new product: 100% of Slide boxes on 2026-12-01 match no known flavour (limit 10%)"
    assert result["failures"] == [line, "night 50.0 per 100 vs live 0.0, needs at most 1.0"]
    outcome = {
        "result": "gate_failed",
        "step": "gate",
        "detail": {**result, "failures": [*result["failures"], "x" * 400]},
    }
    run = RunState(id="train-1", status="done", stage=2, created_at="x", trigger="schedule", outcome=outcome)
    assert stopped_row(run, LIVE_ID, "now")["stopped_reason"].startswith(f"Training train-1: {line}")


def test_a_held_out_day_without_daytime_frames_cannot_be_measured(layout, fake_reads):
    main(layout.argv + lf("2026-11-29"))
    result = json.loads(layout.out.read_text())
    assert result["label_free"]["frames"] == 0
    assert (
        "cannot measure 2026-11-29: the gallery names 0 Slide boxes of the live version (needs 100)"
        in result["failures"]
    )


def test_without_a_held_out_day_the_label_free_check_fails(layout, fake_reads):
    main(layout.argv + lf(None))
    assert "label-free check: no held-out day to measure" in json.loads(layout.out.read_text())["failures"]


def test_a_gallery_without_a_far_threshold_fails_the_label_free_check(layout, fake_reads):
    Gallery(np.zeros((2, 144)), np.array(["a", "b"]), np.array(["x", "y"]), "t").save(GALLERY)
    main(layout.argv + lf("2026-12-01"))
    result = json.loads(layout.out.read_text())
    assert "label-free check: the gallery has no far threshold" in result["failures"]
    assert result["label_free"]["frames"] == 0


def test_the_label_free_frames_reuse_the_gates_detections(layout, fake_reads):
    main(layout.argv + lf("2026-12-01", min_read_boxes=1))
    assert layout.seen["live"] == layout.seen["new"]
    assert sorted(layout.seen["live"]) == [11, 13, 14, 16, 17, 18, 20, 21]  # A4 (16) is new; A1, A2 are read once


def test_the_label_free_check_takes_every_field_of_its_settings(layout, fake_reads):
    every = {**dataclasses.asdict(LabelFreeSettings()), "enabled": True, "frames": 2, "min_read_boxes": 1}
    main(layout.argv + lf("2026-12-01", **every))
    assert json.loads(layout.out.read_text())["label_free"]["frames"] == 2  # at most `frames` frames, evenly spread


def test_an_unknown_label_free_key_is_refused_before_any_work(layout, fake_reads):
    with pytest.raises(SystemExit):
        main(layout.argv + lf("2026-12-01", min_read_box=1))
    assert layout.loads == [] and not layout.out.exists()


def test_label_free_needs_a_gallery(layout, fake_reads):
    with pytest.raises(SystemExit):
        main(layout.argv + ["--label-free", json.dumps({"day": "2026-12-01"})])
    assert layout.loads == []
