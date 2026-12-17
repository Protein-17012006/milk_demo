"""People's decisions, YOLO labels and grey masks of the auto-labeller (training/store_view/auto_label_labels.py)."""

import cv2
import numpy as np
import pytest

from training.store_view.auto_label import Decision, Track
from training.store_view.auto_label_labels import (
    apply_review,
    cut_out,
    frame_labels,
    grey_share,
    mask_report,
    painted_judged,
    people_over_machine,
    segment_judged,
    segment_missed,
    used_audits,
    write_segment,
)
from training.store_view.clean_labels import LabelRow, MissedPoint
from training.store_view.proposers import Proposal

CLASSES = ["cheese145", "hot160", "original145", "sourcream150"]
TS = "2026-11-24T10:00:00+07:00"


def can(tid, frames, box=(1000, 300, 70, 160), median=(990, 300, 70, 160)):
    t = Track(tid, median)
    for cid in frames:
        t.seen[cid] = {"A": Proposal("A", box, 0.9, "cheese145")}
    return t


def test_an_accepted_can_is_written_with_its_own_box_in_that_frame():
    t = can("s-t0", ["C1"])
    lines, masks = frame_labels("C1", [t], {"s-t0": Decision("accept", "cheese145", "agree")}, CLASSES, [])
    assert lines == ["0 0.404297 0.263889 0.027344 0.111111"] and masks == []


def test_a_frame_where_the_can_is_hidden_masks_it_instead_of_labelling():
    t = can("s-t0", ["C1"])
    lines, masks = frame_labels("C2", [t], {"s-t0": Decision("accept", "cheese145", "agree")}, CLASSES, [])
    assert lines == [] and masks == [(990, 300, 70, 160)]


def test_review_and_out_of_scope_are_masked_never_labelled():
    a, b, c = (
        can("s-t0", ["C1"]),
        can("s-t1", ["C1"], box=(1200, 300, 70, 160)),
        can("s-t2", ["C1"], box=(1300, 1, 9, 9)),
    )
    decisions = {
        "s-t0": Decision("review", None, "disagree"),
        "s-t1": Decision("masked", None, "out_of_scope"),
        "s-t2": Decision("drop", None, "ghost"),
    }
    lines, masks = frame_labels("C1", [a, b, c], decisions, CLASSES, [])
    assert lines == [] and masks == [(1000, 300, 70, 160), (1200, 300, 70, 160)]


def test_review_file_turns_a_track_into_the_chosen_flavour():
    decisions = {
        "s-t0": Decision("review", None, "disagree"),
        "s-t1": Decision("review", None, "only_A"),
        "s-t2": Decision("review", None, "no_A_flavour"),
        "s-t3": Decision("accept", "cheese145", "agree"),
    }
    review = {
        "tracks": {
            "s-t0": {"verdict": "sku", "sku": "original145"},
            "s-t1": {"verdict": "not_product"},
            "s-t2": {"verdict": "out_of_scope"},
        },
        "missed": [],
    }
    out = apply_review(decisions, review)
    assert out["s-t0"] == Decision("accept", "original145", "human")
    assert out["s-t1"].status == "drop"
    assert out["s-t2"] == Decision("masked", None, "out_of_scope")
    assert out["s-t3"] == decisions["s-t3"]


def test_missed_points_are_masked():
    _, masks = frame_labels("C1", [], {}, CLASSES, [[1200, 400]], mask_radius=40)
    assert masks == [(1160, 360, 80, 80)]


def test_a_flavour_outside_the_classes_is_an_error():
    with pytest.raises(ValueError):
        frame_labels("C1", [can("s-t0", ["C1"])], {"s-t0": Decision("accept", "pepsi", "human")}, CLASSES, [])


def test_write_segment_skips_scoring_and_holdout_frames(tmp_path):
    paths = {}
    for cid in ("C1", "C2"):
        p = tmp_path / f"{cid}.jpg"
        cv2.imwrite(str(p), np.full((1440, 2560, 3), 200, np.uint8))
        paths[cid] = p
    tracks = [can("s-t0", ["C1", "C2"]), can("s-t1", ["C2"], box=(1200, 300, 70, 160), median=(1200, 300, 70, 160))]
    decisions = {"s-t0": Decision("accept", "cheese145", "agree"), "s-t1": Decision("review", None, "disagree")}
    train = {"id": "s", "split": "train"}
    counts = write_segment(train, ["C1", "C2"], paths, tracks, decisions, CLASSES, [], tmp_path / "out", never={"C1"})
    assert counts["written"] == 1 and counts["skipped_scoring"] == 1
    assert not (tmp_path / "out" / "labels" / "C1.txt").exists()
    assert (tmp_path / "out" / "labels" / "C2.txt").read_text().startswith("0 ")
    img = cv2.imread(str(tmp_path / "out" / "images" / "C2.jpg"))
    assert abs(int(img[380, 1235, 0]) - 127) <= 3 and abs(int(img[380, 1035, 0]) - 200) <= 3  # masked vs labelled
    held = write_segment(
        {"id": "h", "split": "holdout"}, ["C2"], paths, tracks, decisions, CLASSES, [], tmp_path / "o2"
    )
    assert held["skipped_holdout"] == 1 and not (tmp_path / "o2").exists()


def test_a_box_a_person_judged_is_grey_unless_a_track_labels_or_masks_it():
    accepted = can("s-t0", ["C1"])  # labelled with its own box (1000, 300, 70, 160)
    waiting = can("s-t1", ["C1"], box=(1200, 300, 70, 160), median=(1200, 300, 70, 160))
    ghost = can("s-t2", ["C1"], box=(1400, 300, 70, 160), median=(1400, 300, 70, 160))
    decisions = {
        "s-t0": Decision("accept", "cheese145", "agree"),
        "s-t1": Decision("review", None, "disagree"),
        "s-t2": Decision("drop", None, "ghost"),
    }
    judged = [(1005, 310, 60, 140), (1210, 310, 50, 140), (1405, 305, 60, 150), (1600, 300, 70, 160)]
    lines, masks = frame_labels("C1", [accepted, waiting, ghost], decisions, CLASSES, [], judged=judged)
    assert lines == ["0 0.404297 0.263889 0.027344 0.111111"]
    # covered: the first by the label, the second by the waiting can's mask; a dropped can covers nothing
    assert masks == [(1200, 300, 70, 160), (1405, 305, 60, 150), (1600, 300, 70, 160)]


def test_a_persons_answer_beats_a_machine_accepted_can_at_its_box():
    """R62: on the segment's training and comparison frames a person's answer on a box wins over the machine's
    accepted can there: a clean flavour labels it, a mask masks it. Decisions people made stay as they are."""
    places = {f"s-t{i}": (1000 + 200 * i, 300, 70, 160) for i in range(7)}
    tracks = [can(tid, ["C1"], box=box, median=box) for tid, box in places.items()]
    machine = Decision("accept", "cheese145", "agree")
    decisions = {tid: machine for tid in places} | {"s-t1": Decision("accept", "cheese145", "reused:trn:X@1,1")}
    decisions["s-t6"] = Decision("review", None, "disagree")

    def said(audit, i, kind, sku=None):  # an answer on the box at the place of s-t<i>, on training frame T1
        x, y, _, _ = places[f"s-t{i}"]
        return LabelRow(audit, "T1", TS, "ann@x", TS, (x + 5, y + 10, 60, 140), kind, sku)

    rows = [
        said("TRN-A", 0, "flavour", "hot160"),  # the machine said cheese145: relabelled
        said("TRN-A", 1, "flavour", "hot160"),  # a reused decision is a person's: left alone
        said("TRN-A", 2, "flavour", "cheese145"),  # agrees: nothing to change
        said("CMP-B", 3, "mask"),  # a Right with the name shown, or Out of scope: masked
        said("TRN-A", 4, "flavour", "hot160"),
        said("CMP-B", 4, "flavour", "original145"),  # two people disagree: masked
        said("TRN-A", 5, "flavour", "hot160"),
        said("CMP-B", 5, "mask"),  # a clean flavour outweighs a mask on the same can
        said("TRN-A", 6, "flavour", "hot160"),  # not accepted by the machine: the queue and the masks see to it
    ]
    out, changed = people_over_machine(tracks, decisions, rows, CLASSES)
    assert out["s-t0"] == out["s-t5"] == Decision("accept", "hot160", "person")
    assert out["s-t3"] == out["s-t4"] == Decision("masked", None, "person")
    assert [out[t] for t in ("s-t1", "s-t2", "s-t6")] == [decisions[t] for t in ("s-t1", "s-t2", "s-t6")]
    assert sorted(changed) == ["s-t0", "s-t3", "s-t4", "s-t5"]
    assert changed["s-t4"] == rows[4:6]
    assert decisions["s-t0"] == machine  # the input is not changed
    lines, masks = frame_labels("C1", tracks, out, CLASSES, [], judged=[r.box for r in rows])
    assert sorted(line.split()[0] for line in lines) == ["0", "0", "1", "1"]  # s-t1, s-t2 cheese; s-t0, s-t5 hot
    assert (1600, 300, 70, 160) in masks and (1800, 300, 70, 160) in masks


def test_the_cans_people_judged_on_a_segments_training_and_comparison_frames():
    held = "2026-11-25T09:00:00+07:00"
    rows = [
        LabelRow("TRN-A", "T1", TS, "ann@x", TS, (1, 2, 3, 4), "flavour", "hot160"),
        LabelRow("TRN-A", "T1", TS, "ann@x", TS, (5, 6, 7, 8), "mask", None),
        LabelRow("TRN-A", "T1", TS, "ann@x", TS, (9, 9, 9, 9), "background", None),  # Not our SKU: no can
        LabelRow("CMP-B", "C1", TS, "cam@y", TS, (2, 2, 2, 2), "mask", None),
        LabelRow("REV-CAM-S01-A-s", "R1", TS, "binh@y", TS, (3, 3, 3, 3), "flavour", "cheese145"),  # the review file
        LabelRow("TRN-C", "X9", TS, "ann@x", TS, (4, 4, 4, 4), "mask", None),  # a frame of another segment
        LabelRow("TRN-D", "S1", TS, "ann@x", TS, (6, 6, 6, 6), "mask", None),  # a scoring frame (AUD)
        LabelRow("TRN-E", "H1", held, "ann@x", held, (7, 7, 7, 7), "mask", None),  # held out
    ]
    got = segment_judged(rows, ["T1", "C1", "R1", "S1", "H1"], never={"S1"})
    assert [r.box for r in got] == [(1, 2, 3, 4), (5, 6, 7, 8), (2, 2, 2, 2)]


def test_a_judged_box_counts_on_the_frames_where_it_is_painted():
    # s-t0 waits for a person; its own box is at x 1000 in C1 but at x 1100 in C2. s-t1 is labelled in both frames.
    waiting = Track("s-t0", (1050.0, 300.0, 70.0, 160.0))
    waiting.seen = {
        "C1": {"A": Proposal("A", (1000, 300, 70, 160), 0.9, "cheese145")},
        "C2": {"A": Proposal("A", (1100, 300, 70, 160), 0.9, "cheese145")},
    }
    labelled = can("s-t1", ["C1", "C2"], box=(1400, 300, 70, 160), median=(1400, 300, 70, 160))
    decisions = {"s-t0": Decision("review", None, "disagree"), "s-t1": Decision("accept", "cheese145", "agree")}
    covered_in_c1 = LabelRow("TRN-A", "T1", TS, "ann@x", TS, (1005, 310, 60, 140), "mask", None)
    always_covered = LabelRow("TRN-B", "T1", TS, "bob@x", TS, (1405, 310, 60, 140), "flavour", "cheese145")
    no_track = LabelRow("CMP-C", "T2", TS, "cam@y", TS, (1600, 300, 70, 160), "mask", None)
    judged = [covered_in_c1, always_covered, no_track]
    tracks = [waiting, labelled]
    assert painted_judged(judged, ["C1"], tracks, decisions) == [no_track]
    assert painted_judged(judged, ["C1", "C2"], tracks, decisions) == [covered_in_c1, no_track]
    assert painted_judged(judged, [], tracks, decisions) == []  # nothing written, nothing painted


def test_only_the_segments_own_training_and_comparison_points_are_masked():
    points = [
        MissedPoint("TRN-CAM-S01-A-20261124-10", "T1", TS, "ann@x", 50.0, 60.0),
        MissedPoint("CMP-CAM-S01-A-20261124-1", "T2", TS, "cam@y", 1.0, 2.0),
        MissedPoint("REV-CAM-S01-A-s", "T1", TS, "binh@y", 3.0, 4.0),  # the review file brings these
        MissedPoint("TRN-CAM-S01-A-20261124-11", "X9", TS, "ann@x", 5.0, 6.0),  # a frame of another segment
        MissedPoint("TRN-CAM-S01-A-20261124-12", "S1", TS, "ann@x", 7.0, 8.0),  # a scoring frame (AUD)
        MissedPoint("TRN-CAM-S01-A-20261125-09", "H1", "2026-11-25T09:00:00+07:00", "ann@x", 9.0, 9.0),  # held out
    ]
    got = segment_missed(points, ["T1", "T2", "S1", "H1"], never={"S1"})
    assert [m.audit_id for m in got] == ["TRN-CAM-S01-A-20261124-10", "CMP-CAM-S01-A-20261124-1"]


def test_a_held_out_capture_without_its_timestamp_is_never_masked_from():
    """R56 (T5-c): a row or point that lost its capture_timestamp is held out by the time in its capture id, and by
    default when the id tells no time."""
    held, kept = "CAP-S01-20261125-101500", "CAP-S01-20261124-101500"
    members = [held, kept, "T9"]
    rows = [LabelRow(f"TRN-{cid}", cid, "", "ann@x", TS, (1, 2, 3, 4), "mask", None) for cid in members]
    assert [r.capture_id for r in segment_judged(rows, members)] == [kept]
    points = [MissedPoint(f"TRN-{cid}", cid, "", "ann@x", 1.0, 2.0) for cid in members]
    assert [m.capture_id for m in segment_missed(points, members)] == [kept]


def test_used_audits_follow_what_reached_the_written_frames():
    rows = [
        LabelRow("TRN-A", "W1", TS, "ann@x", TS, (1, 2, 3, 4), "mask", None),  # a training frame written
        LabelRow("CMP-B", "W2", TS, "cam@y", TS, (5, 6, 7, 8), "flavour", "hot160"),  # a comparison frame written
        LabelRow("TRN-C", "U1", TS, "dan@z", TS, (9, 9, 9, 9), "flavour", "cheese145"),  # reused on s2 only
    ]
    points = [
        MissedPoint("TRN-D", "M1", TS, "eve@w", 10.0, 10.0),  # masked on s1
        MissedPoint("TRN-E", "M2", TS, "fay@v", 20.0, 20.0),  # masked on s2, which wrote no frame
        MissedPoint("TRN-F", "W2", TS, "hal@t", 30.0, 30.0),  # a missed point only, on a frame written
    ]
    review = {
        "s1": {"tracks": {"s1-t0": {"verdict": "sku", "sku": "hot160"}}, "audit_id": "REV-s1", "labeled_by": "binh@y"},
        "s3": {
            "tracks": {"s3-t0": {"verdict": "sku", "sku": "cheese145"}},
            "audit_id": "REV-s3",
            "labeled_by": "gus@u",
        },
        "s4": {"tracks": {}, "missed": [[1, 1]], "audit_id": "REV-s4", "labeled_by": "ivy@s"},  # nothing written
    }
    links = [("s1", "s1-t1", "review:s3-t0", "cheese145"), ("s2", "s2-t0", "trn:U1@9,9", "cheese145")]
    written = {"s1": ["W1", "W2"], "s2": [], "s3": [], "s4": []}
    masked = {"s1": [points[0]], "s2": [points[1]]}
    assert used_audits(links, rows, points, review, written, masked) == {
        "TRN-A": "ann@x",
        "CMP-B": "cam@y",
        "TRN-D": "eve@w",
        "TRN-F": "hal@t",
        "REV-s1": "binh@y",
        "REV-s3": "gus@u",  # s3 wrote nothing, but its answer was reused on s1
    }


def test_a_reused_training_answer_names_its_own_audit():
    # two audits on one capture: only the clean flavour row became the precedent the link names
    rows = [
        LabelRow("TRN-G", "C7", TS, "ann@x", TS, (10, 10, 20, 40), "flavour", "hot160"),
        LabelRow("CMP-H", "C7", TS, "bob@x", TS, (10, 10, 20, 40), "mask", None),  # a Right with the name shown
        LabelRow("TRN-G", "C7", TS, "ann@x", TS, (40, 10, 20, 40), "flavour", "cheese145"),
    ]
    links = [("s1", "s1-t0", "trn:C7@10,10", "hot160")]
    assert used_audits(links, rows, [], {}, {"s1": ["W1"]}, {}) == {"TRN-G": "ann@x"}


def test_cut_out_keeps_the_area_outside_every_hole():
    area = (0, 0, 10, 10)
    assert cut_out(area, []) == [area] and cut_out(area, [(0, 0, 10, 10)]) == []
    grid = np.zeros((10, 10), bool)
    for x, y, w, h in cut_out(area, [(4, 4, 2, 2), (8, 0, 5, 5)]):
        assert not grid[y : y + h, x : x + w].any()  # pieces do not overlap
        grid[y : y + h, x : x + w] = True
    want = np.ones((10, 10), bool)
    want[4:6, 4:6] = want[0:5, 8:10] = False
    assert (grid == want).all()


def test_grey_share_is_the_union_of_the_masks_inside_the_region():
    region = (0, 0, 10, 10)
    assert grey_share([], region) == 0.0
    assert grey_share([(0, 0, 5, 10), (0, 0, 10, 5)], region) == 0.75  # overlapping masks count once
    assert grey_share([(-5, -5, 10, 10)], region) == 0.25  # a mask half outside counts its inside part


def test_a_ghost_is_grey_where_it_was_seen_else_at_its_median_box():
    ghost = can("s-t2", ["C1"], box=(1300, 300, 60, 150), median=(1290, 300, 60, 150))
    d = {"s-t2": Decision("drop", None, "ghost")}
    assert frame_labels("C1", [ghost], d, CLASSES, [], mask_ghosts=True) == ([], [(1300, 300, 60, 150)])
    assert frame_labels("C2", [ghost], d, CLASSES, [], mask_ghosts=True) == ([], [(1290, 300, 60, 150)])
    assert frame_labels("C1", [ghost], d, CLASSES, []) == ([], [])  # switched off: as before


def test_a_ghost_never_greys_a_labelled_box_of_the_same_frame():
    kept, ghost = can("s-t0", ["C1"], box=(1000, 300, 70, 160)), can("s-t1", ["C1"], box=(1040, 300, 70, 160))
    d = {"s-t0": Decision("accept", "cheese145", "agree"), "s-t1": Decision("drop", None, "ghost")}
    lines, masks = frame_labels("C1", [kept, ghost], d, CLASSES, [], mask_ghosts=True)
    assert len(lines) == 1 and masks == [(1070, 300, 40, 160)]


NEXT_TO_KEPT = (1040, 300, 70, 160)  # overlaps the kept can (1000, 300, 70, 160) from x 1040 to 1070


@pytest.mark.parametrize(
    ("other", "decision", "missed", "judged", "want"),
    [
        (can("s-t1", ["C1"], box=NEXT_TO_KEPT), Decision("review", None, "disagree"), [], [], [(1070, 300, 40, 160)]),
        (
            can("s-t1", ["C1"], box=NEXT_TO_KEPT),
            Decision("masked", None, "out_of_scope"),
            [],
            [],
            [(1070, 300, 40, 160)],
        ),
        (
            can("s-t1", ["C9"], median=NEXT_TO_KEPT),
            Decision("accept", "cheese145", "agree"),
            [],
            [],
            [(1070, 300, 40, 160)],
        ),
        (None, None, [[1080, 380]], [], [(1070, 340, 50, 80)]),
        (None, None, [], [NEXT_TO_KEPT], [(1070, 300, 40, 160)]),
    ],
    ids=["waiting", "out_of_scope", "accepted_but_hidden_here", "missed_point", "judged_box"],
)
def test_no_grey_area_ever_covers_a_labelled_box(other, decision, missed, judged, want):
    """Whatever greys an area (a can waiting for a person or out of scope, an accepted can hidden on this frame, a
    missed point, a box a person judged), the grey is cut around every box with a YOLO line on the frame: grey on a
    taught can tells the detector its pixels are no can (16/12: 7% of the boxes taught were mostly grey)."""
    kept = can("s-t0", ["C1"])  # labelled on C1 with its own box (1000, 300, 70, 160)
    tracks, decisions = [kept], {"s-t0": Decision("accept", "cheese145", "agree")}
    if other is not None:
        tracks.append(other)
        decisions[other.id] = decision
    lines, masks = frame_labels("C1", tracks, decisions, CLASSES, missed, mask_radius=40, judged=judged)
    assert len(lines) == 1 and masks == want


def test_grey_stops_at_every_pixel_a_labelled_box_touches():
    """A box from x 10.6 to 20.3 and y 0.6 to 19.3 is labelled over pixel columns 10 to 20 and rows 0 to 19: the grey is
    cut around all of them (rounding x and w apart made them columns 11 to 20 and rows 1 to 19, and left column 10 and
    row 0 grey under the label, where the count did not look)."""
    kept, waiting = can("s-t0", ["C1"], box=(10.6, 0.6, 9.7, 18.7)), can("s-t1", ["C1"], box=(0, 0, 40, 20))
    d = {"s-t0": Decision("accept", "cheese145", "agree"), "s-t1": Decision("review", None, "disagree")}
    lines, masks = frame_labels("C1", [kept, waiting], d, CLASSES, [])
    assert len(lines) == 1 and sorted(masks) == [(0, 0, 10, 20), (21, 0, 19, 20)]


@pytest.mark.parametrize("reason", ["gallery_none", "human_not_product"])
def test_other_drops_stay_background(reason):
    t = can("s-t0", ["C1"])
    assert frame_labels("C1", [t], {"s-t0": Decision("drop", None, reason)}, CLASSES, [], mask_ghosts=True) == ([], [])


def test_mask_report_measures_the_grey_share_before_and_after():
    kept = can("s-t0", ["C1"], box=(1000, 300, 70, 160))  # median (990, 300, 70, 160): masked on C2
    ghost = can("s-t1", ["C1"], box=(1100, 300, 100, 160), median=(1100, 300, 100, 160))
    d = {"s-t0": Decision("accept", "cheese145", "agree"), "s-t1": Decision("drop", None, "ghost")}
    r = mask_report(["C1", "C2"], [kept, ghost], d, CLASSES, [], (1000, 300, 1200, 460))
    assert r == {"ghosts": 1, "before": [0.0, 0.3], "after": [0.5, 0.8], "overlaps": 0}
    near_kept = can("s-t1", ["C1"], box=(1040, 300, 70, 160))
    assert mask_report(["C1"], [kept, near_kept], d, CLASSES, [], (1000, 300, 1200, 460))["overlaps"] == 1
