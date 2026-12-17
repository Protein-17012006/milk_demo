"""The auto-labeller's commands and camera config (training/store_view/auto_label_run.py)."""

import dataclasses
import json
from collections import Counter
from datetime import datetime, time

import cv2
import numpy as np
import pytest

from training.store_view import clean_labels
from training.store_view.auto_label import Decision, Track
from training.store_view.auto_label_files import _segment_json, _track_from, _track_json, load_group
from training.store_view.auto_label_labels import apply_review
from training.store_view.auto_label_review import review_file
from training.store_view.auto_label_run import main, propose, redecide, run_segment
from training.store_view.auto_label_write import human_precedents
from training.store_view.clean_labels import LabelRow, MissedPoint, save_points, save_rows
from training.store_view.dataset import spread
from training.store_view.holdout_days import HOLDOUT_DAYS_ENV, reload_holdout_days
from training.store_view.proposers import Proposal
from training.store_view.slide_gallery import Gallery, GalleryVote, colour

YELLOW, GREEN, BLUE = (40, 200, 230), (60, 190, 60), (200, 90, 40)  # BGR
CAN1, CAN2 = (10, 10, 20, 40), (40, 10, 20, 40)


def scene():
    img = np.full((64, 80, 3), 128, np.uint8)
    img[10:50, 10:30] = YELLOW
    img[10:50, 40:60] = GREEN
    return img


def patch(bgr):
    p = np.zeros((40, 20, 3), np.uint8)
    p[:] = bgr
    return colour(p)


def gallery():
    feats = [patch(YELLOW)] * 25 + [patch(GREEN)] * 25 + [patch(BLUE)] * 25
    labels = ["cheese145"] * 50 + ["original145"] * 25
    return Gallery(np.stack(feats), np.array(labels), np.array(["S"] * 75), "x", None)


class FakeSources:
    """Both sources agree there are two cans; the detector calls the green one original145."""

    def frame(self, image):
        return [
            Proposal("A", CAN1, 0.9, "cheese145"),
            Proposal("B", CAN1, 0.8, None),
            Proposal("A", CAN2, 0.9, "original145"),
            Proposal("B", CAN2, 0.8, None),
        ]


def test_run_segment_with_fake_sources_accepts_an_agreed_can_and_reviews_a_disputed_one():
    frames = [f"F{i}" for i in range(6)]
    tracks, decisions, used = run_segment("s1", frames, lambda cid: scene(), FakeSources(), gallery())
    assert used == frames and len(tracks) == 2
    by_box = {t.box: decisions[t.id] for t in tracks}
    assert by_box[CAN1].status == "accept" and by_box[CAN1].sku == "cheese145"
    assert by_box[CAN2].status == "review" and by_box[CAN2].reason == "disagree"


PIECE = (18, 10, 20, 40)  # 60% inside CAN1, IoU 0.43: its own track, a box over part of the can and the shelf beside it


class PieceSources(FakeSources):
    """FakeSources, and SAM 3 alone also draws PIECE in every frame."""

    def frame(self, image):
        return super().frame(image) + [Proposal("B", PIECE, 0.7, None)]


def test_a_box_mostly_inside_a_can_the_detector_found_waits_for_a_person_marked_inside_can():
    frames = [f"F{i}" for i in range(6)]
    tracks, decisions, _ = run_segment("s1", frames, lambda cid: scene(), PieceSources(), gallery())
    by_box = {t.box: decisions[t.id] for t in tracks}
    assert len(tracks) == 3 and by_box[PIECE] == Decision("review", None, "inside_can")
    assert by_box[CAN1] == Decision("accept", "cheese145", "agree")
    proposal = {"segment": "s1", "keyframe": "F0", "split": "train", "frames": frames, "tracks": tracks}
    after = redecide([{**proposal, "decisions": {}}], lambda cid: scene(), gallery())[0]
    assert {t.box: after["decisions"][t.id] for t in after["tracks"]}[PIECE] == Decision("review", None, "inside_can")


def two_tone_scene():
    """Grey-world turns a one-colour crop grey, so each can here has two colours: yellow over blue, green over red."""
    img = scene()
    img[30:50, 10:30] = BLUE
    img[30:50, 40:60] = (40, 40, 200)
    return img


def test_run_segment_gives_each_can_the_colour_of_its_boxes():
    img = two_tone_scene()
    own1, own2 = colour(img[10:50, 10:30]), colour(img[10:50, 40:60])
    assert float(own1 @ own2) < 0.9
    tracks, _, _ = run_segment("seg-1", ["C1", "C2"], lambda c: two_tone_scene(), FakeSources(), gallery())
    by_box = {tuple(t.box): t for t in tracks}
    assert float(by_box[CAN1].colour @ own1) > 0.99
    assert float(by_box[CAN2].colour @ own2) > 0.99


def test_a_track_round_trips_with_and_without_colour():
    t = Track("s-t0", (1.0, 2.0, 3.0, 4.0))
    t.colour = patch(YELLOW)
    back = _track_from(json.loads(json.dumps(_track_json(t))))
    assert np.allclose(back.colour, t.colour, atol=1e-4)
    old = _track_json(t)
    del old["colour"]
    assert _track_from(old).colour is None


def test_propose_skips_scoring_frames_and_writes_one_file_per_segment(tmp_path):
    frames = tmp_path / "frames" / "2026-11-24"
    frames.mkdir(parents=True)
    members = {"seg-1": [f"A{i}" for i in range(6)], "seg-2": [f"B{i}" for i in range(6)]}
    for cid in members["seg-1"] + members["seg-2"]:
        cv2.imwrite(str(frames / f"{cid}.jpg"), scene())
    rows = [
        {"capture_id": c, "audit_ids": ["AUD-CAM-S01-A-20261124-08"] if c == "A3" else []} for c in members["seg-1"]
    ]
    (tmp_path / "frames" / "manifest.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))
    segments = [
        {"id": sid, "kind": "day", "split": "train", "keyframe": m[0], "members": m} for sid, m in members.items()
    ] + [{"id": "seg-3", "kind": "day", "split": "holdout", "keyframe": "H0", "members": ["H0"]}]
    out = tmp_path / "out"
    summary = propose(segments, tmp_path / "frames", FakeSources(), gallery(), "train", 30, out)
    assert sorted(p.name for p in out.glob("seg-*.json")) == ["seg-1.json", "seg-2.json"]
    seg1 = json.loads((out / "seg-1.json").read_text())
    assert "A3" not in seg1["frames"] and len(seg1["frames"]) == 5
    assert not (out / "review.json").exists()  # the queue command builds the review list (plan 2026-11-26)
    assert summary["accept"] == 2 and summary["review"] == 2


def test_config_classes_come_from_the_file_not_the_code(tmp_path):
    cfg = {
        "camera": "CAM-X",
        "groups": {
            "slide": {"region": [1, 2, 3, 4], "classes": ["x", "y"], "prompts": {"source": "truth", "keyframes": ["K"]}}
        },
    }
    (tmp_path / "c.json").write_text(json.dumps(cfg))
    g = load_group(tmp_path / "c.json", "slide")
    assert g["classes"] == ["x", "y"] and g["region"] == (1, 2, 3, 4) and g["prompts"]["keyframes"] == ["K"]


def test_the_detector_window_is_native_size_and_holds_the_region():
    from training.store_view.auto_label_files import window_around

    assert window_around((760, 0, 1200, 320)) == (760, 0, 2040, 1280)
    assert window_around((880, 120, 1520, 720)) == (880, 120, 2160, 1400)
    assert window_around((2400, 1300, 2500, 1400)) == (1280, 160, 2560, 1440)  # pushed back inside the frame


def write_frames(root, ids, aud=(), image=None):
    day = root / "2026-11-24"
    day.mkdir(parents=True, exist_ok=True)
    for cid in ids:
        cv2.imwrite(str(day / f"{cid}.jpg"), two_tone_scene() if image is None else image)
    rows = [{"capture_id": c, "audit_ids": ["AUD-CAM-S01-A-20261124-08"] if c in aud else ["TRN-X"]} for c in ids]
    (root / "manifest.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))


def test_human_precedents_never_use_held_out_truth_or_scoring_frames(tmp_path):
    frames = tmp_path / "frames"
    write_frames(frames, ["K_train", "K_hold", "C_aud", "C_hold", "C_ok"], aud={"C_aud"})
    rows = [{"box": list(CAN1), "sku": "cheese145", "kind": "face"}]
    truth = tmp_path / "truth.json"
    truth.write_text(json.dumps({"K_train": rows, "K_hold": rows, "C_aud": rows}))
    segments = [
        {"id": "s1", "kind": "day", "split": "train", "keyframe": "K_train", "members": ["K_train"]},
        {"id": "s2", "kind": "day", "split": "holdout", "keyframe": "K_hold", "members": ["K_hold"]},
        {"id": "s3", "kind": "day", "split": "train", "keyframe": "C_aud", "members": ["C_aud"]},
    ]
    clean = [
        ("C_aud", list(CAN1), "cheese145", "2026-11-24T10:00:00+07:00"),
        ("C_hold", list(CAN1), "cheese145", "2026-11-25T10:00:00+07:00"),
        ("C_ok", list(CAN1), "cheese145", "2026-11-24T11:00:00+07:00"),
    ]
    ps = human_precedents(truth, segments, frames, clean)
    assert sorted(p.source for p in ps) == ["trn:C_ok@10,10", "truth:K_train#0"]


@pytest.fixture
def drawn_day(tmp_path, monkeypatch):
    """27/11 held out as the drawn day of a cycle (the days file that holdout() reads)."""
    days = tmp_path / "holdout_days.json"
    days.write_text(json.dumps([{"day": "2026-11-27", "start": "2026-11-26", "drawn_at": "2026-11-26T10:00:00+07:00"}]))
    monkeypatch.setenv(HOLDOUT_DAYS_ENV, str(days))
    reload_holdout_days()
    yield "2026-11-27"
    monkeypatch.undo()
    reload_holdout_days()


def test_precedents_never_come_from_a_held_out_capture(tmp_path, drawn_day):
    frames = tmp_path / "frames"
    write_frames(frames, ["C_drawn", "C_ok"])
    (tmp_path / "truth.json").write_text("{}")
    clean = [
        ("C_drawn", list(CAN1), "cheese145", f"{drawn_day}T10:00:00+07:00"),
        ("C_ok", list(CAN1), "cheese145", "2026-11-26T10:00:00+07:00"),
    ]
    ps = human_precedents(tmp_path / "truth.json", [], frames, clean)
    assert [p.source for p in ps] == ["trn:C_ok@10,10"]


def test_a_held_out_capture_without_its_timestamp_never_becomes_a_precedent(tmp_path):
    """R56 (T5-c): a 25/11 capture whose audit row lost its capture_timestamp is held out by the time in its id; a
    capture whose time cannot be told at all is held out too."""
    frames = tmp_path / "frames"
    held, kept = "CAP-S01-20261125-101500", "CAP-S01-20261124-101500"
    write_frames(frames, [held, kept, "K9"])
    (tmp_path / "truth.json").write_text("{}")
    clean = [(cid, list(CAN1), "cheese145", "") for cid in (held, kept, "K9")]
    ps = human_precedents(tmp_path / "truth.json", [], frames, clean)
    assert [p.source for p in ps] == [f"trn:{kept}@10,10"]


def seg_file(folder, seg, first, colour_of):
    t = Track(f"{seg}-t0", tuple(float(v) for v in CAN1))
    t.seen = {first: {"B": Proposal("B", CAN1, 0.8, None)}}
    t.colour = colour_of
    body = {
        "segment": seg,
        "keyframe": first,
        "split": "train",
        "frames": [first],
        "tracks": [_track_json(t)],
        "decisions": {t.id: ["review", None, "disagree"]},
    }
    (folder / f"{seg}.json").write_text(json.dumps(body))


def test_queue_command_writes_only_new_frames(tmp_path):
    frames, props = tmp_path / "frames", tmp_path / "props"
    write_frames(frames, ["A1", "B1"])
    props.mkdir()
    yellow = colour(two_tone_scene()[10:50, 10:30])
    seg_file(props, "seg-1", "A1", yellow)
    seg_file(props, "seg-2", "B1", yellow)
    (tmp_path / "truth.json").write_text("{}")
    (tmp_path / "segments.json").write_text("[]")
    main(
        [
            "queue",
            "--proposals",
            str(props),
            "--truth",
            str(tmp_path / "truth.json"),
            "--segments",
            str(tmp_path / "segments.json"),
            "--frames",
            str(frames),
            "--config",
            str(slide_config(tmp_path)),
        ]
    )
    assert json.loads((props / "queue.json").read_text()) == {"seg-1": ["seg-1-t0"]}


def test_labels_command_labels_a_can_a_human_decided_on_a_train_keyframe(tmp_path):
    frames, props, out = tmp_path / "frames", tmp_path / "props", tmp_path / "out"
    write_frames(frames, ["K1", "A1"])
    props.mkdir()
    seg_file(props, "seg-1", "A1", colour(two_tone_scene()[10:50, 10:30]))
    (tmp_path / "truth.json").write_text(
        json.dumps({"K1": [{"box": list(CAN1), "sku": "original145", "kind": "face"}]})
    )
    segments = [
        {"id": "seg-0", "kind": "day", "split": "train", "keyframe": "K1", "members": ["K1"]},
        {"id": "seg-1", "kind": "day", "split": "train", "keyframe": "A1", "members": ["A1"]},
    ]
    (tmp_path / "segments.json").write_text(json.dumps(segments))
    cfg = {
        "camera": "CAM-X",
        "groups": {
            "slide": {
                "region": [0, 0, 80, 64],
                "classes": ["cheese145", "original145"],
                "prompts": {"source": "truth", "keyframes": ["K1"]},
            }
        },
    }
    (tmp_path / "c.json").write_text(json.dumps(cfg))
    main(
        [
            "labels",
            "--proposals",
            str(props),
            "--frames",
            str(frames),
            "--config",
            str(tmp_path / "c.json"),
            "--segments",
            str(tmp_path / "segments.json"),
            "--truth",
            str(tmp_path / "truth.json"),
            "--out",
            str(out),
            "--class-order",
            "cheese145,original145",
        ]
    )
    assert (out / "labels" / "A1.txt").read_text().startswith("1 ")


def run_queue(tmp_path, props, frames, *extra):
    (tmp_path / "truth.json").write_text("{}")
    (tmp_path / "segments.json").write_text("[]")
    args = ["--proposals", str(props), "--truth", str(tmp_path / "truth.json"), "--frames", str(frames)]
    args += ["--segments", str(tmp_path / "segments.json"), "--config", str(slide_config(tmp_path))]
    main(["queue", *args, *extra])
    return json.loads((props / "queue.json").read_text())


def test_queue_command_skips_segments_that_have_a_review_frame_and_keeps_the_cap(tmp_path):
    # one can to review on each of three days: seg-1 already has a review frame (pending), one place is left
    frames, props = tmp_path / "frames", tmp_path / "props"
    firsts = [f"CAP-S01-{day}-100000-1" for day in ("20261124", "20261126", "20261127")]
    write_frames(frames, firsts)
    props.mkdir()
    yellow = colour(two_tone_scene()[10:50, 10:30])
    for n, first in enumerate(firsts, start=1):
        seg_file(props, f"seg-{n}", first, yellow)
    assert run_queue(tmp_path, props, frames) == {f"seg-{n}": [f"seg-{n}-t0"] for n in (1, 2, 3)}
    audits = tmp_path / "audits.json"
    audits.write_text(json.dumps([{"audit_id": "REV-CAM-S01-A-seg-1", "segment_id": "seg-1", "status": "pending"}]))
    got = run_queue(tmp_path, props, frames, "--existing-review", str(audits), "--cap", "1")
    assert got == {"seg-2": ["seg-2-t0"]}


def test_queue_command_keeps_the_segment_with_a_far_can(tmp_path):
    # two segments of one review can each, same day, different places: seg-1 would win the tie by id, but seg-2's can
    # is "far" from every known flavour, so with room for one frame seg-2 is asked and seg-1 waits for the next run
    frames, props = tmp_path / "frames", tmp_path / "props"
    write_frames(frames, ["CAP-S01-20261124-100000-1", "CAP-S01-20261124-100100-1"])
    write_proposal(props, "seg-1", ["CAP-S01-20261124-100000-1"], [(CAN1, None, ["review", None, "disagree"])])
    write_proposal(props, "seg-2", ["CAP-S01-20261124-100100-1"], [(CAN2, None, ["review", None, "far"])])
    assert run_queue(tmp_path, props, frames, "--cap", "1") == {"seg-2": ["seg-2-t0"]}


SLIDE_CLASSES = ["cheese145", "hot160", "original145", "sourcream150"]  # the camera config's order (alphabetical)
SLIDE = frozenset(SLIDE_CLASSES)  # the Slide group: classes and look-alikes
V3_ORDER = "original145,sourcream150,cheese145,hot160"  # model.names of the Slide v3 weights


def write_proposal(folder, seg, frames, cans=()):
    """A train segment's proposal; each can is (box, colour, [status, sku, reason]) and YOLOE sees it in every frame."""
    folder.mkdir(exist_ok=True)
    tracks, decisions = [], {}
    for i, (box, colour_of, decision) in enumerate(cans):
        t = Track(f"{seg}-t{i}", tuple(float(v) for v in box))
        t.seen = {f: {"B": Proposal("B", box, 0.8, None)} for f in frames}
        t.colour = colour_of
        tracks.append(_track_json(t))
        decisions[t.id] = decision
    body = {"segment": seg, "keyframe": frames[0], "split": "train", "frames": frames}
    (folder / f"{seg}.json").write_text(json.dumps({**body, "tracks": tracks, "decisions": decisions}))


def slide_config(tmp_path):
    group = {"region": [0, 0, 200, 200], "classes": SLIDE_CLASSES, "prompts": {"source": "truth", "keyframes": []}}
    (tmp_path / "c.json").write_text(json.dumps({"camera": "CAM-S01-A", "groups": {"slide": group}}))
    return tmp_path / "c.json"


def run_labels(tmp_path, frames, props, segments, *extra, class_order=V3_ORDER):
    config = slide_config(tmp_path)
    (tmp_path / "truth.json").write_text("{}")
    (tmp_path / "segments.json").write_text(json.dumps(segments))
    out = tmp_path / "out"
    args = ["--proposals", str(props), "--frames", str(frames), "--config", str(config)]
    args += ["--segments", str(tmp_path / "segments.json"), "--truth", str(tmp_path / "truth.json")]
    args += [] if class_order is None else ["--class-order", class_order]
    main(["labels", *args, "--out", str(out), *extra])
    return out


def day_segment(seg, members):
    return {"id": seg, "kind": "day", "split": "train", "keyframe": members[0], "members": members}


def test_labels_use_the_base_weights_class_order(tmp_path):
    # the config lists the flavours alphabetically (cheese145 first); the labels follow the weights trained on
    frames, props = tmp_path / "frames", tmp_path / "props"
    write_frames(frames, ["A1"])
    write_proposal(props, "seg-1", ["A1"], [(CAN1, None, ["accept", "cheese145", "agree"])])
    out = run_labels(tmp_path, frames, props, [day_segment("seg-1", ["A1"])], class_order=V3_ORDER)
    assert (out / "labels" / "A1.txt").read_text().startswith("2 ")


@pytest.mark.parametrize(
    ("order", "named"),
    [
        (None, ()),  # no --class-order at all
        ("original145,original145,sourcream150,cheese145,hot160", ("original145",)),  # a class twice
        ("original145,sourcream150,cheese145", ("hot160",)),  # a class missing
        ("original145,,sourcream150,cheese145,hot160", ("empty",)),  # an empty name
        ("original145,sourcream150,cheese145,hot160,pepsi", ("pepsi",)),  # not a class of the group
    ],
)
def test_labels_needs_each_class_of_the_group_once_in_the_weights_order(tmp_path, order, named):
    frames, props = tmp_path / "frames", tmp_path / "props"
    write_frames(frames, ["A1"])
    write_proposal(props, "seg-1", ["A1"], [(CAN1, None, ["accept", "cheese145", "agree"])])
    with pytest.raises(SystemExit) as stop:
        run_labels(tmp_path, frames, props, [day_segment("seg-1", ["A1"])], class_order=order)
    assert stop.value.code not in (0, None) and all(word in str(stop.value.code) for word in named)
    assert not (tmp_path / "out").exists()  # stopped before writing anything


def test_a_missed_point_on_a_training_frame_masks_its_segment(tmp_path):
    # a can the model missed, marked on a training frame of seg-1 (T1, not one of the frames written): the arrangement
    # holds for the whole segment, so it is grey on every frame written of seg-1, and nowhere in seg-2
    frames, props = tmp_path / "frames", tmp_path / "props"
    write_frames(frames, ["A1", "A2", "B1"], image=np.full((200, 200, 3), 255, np.uint8))
    write_proposal(props, "seg-1", ["A1", "A2"])
    write_proposal(props, "seg-2", ["B1"])
    point = MissedPoint("TRN-CAM-S01-A-20261124-10", "T1", "2026-11-24T10:00:00+07:00", "ann@x", 100.0, 100.0)
    save_points(tmp_path / "missed.json", [point])
    segments = [day_segment("seg-1", ["A1", "T1", "A2"]), day_segment("seg-2", ["B1"])]
    out = run_labels(tmp_path, frames, props, segments, "--missed", str(tmp_path / "missed.json"))
    for cid in ("A1", "A2"):
        image = cv2.imread(str(out / "images" / f"{cid}.jpg"))
        assert abs(int(image[100, 100, 0]) - 127) <= 4 and int(image[10, 10, 0]) >= 250
    assert int(cv2.imread(str(out / "images" / "B1.jpg"))[100, 100, 0]) >= 250


def capture(hhmm):
    return f"CAP-S01-20261130-{hhmm}00-1"


def stamp(hhmm):
    return f"2026-11-30T{hhmm[:2]}:{hhmm[2:]}:00+07:00"


def test_used_audits_name_every_frame_that_shaped_the_labels(tmp_path):
    # seg-001's can takes the flavour ann gave on a training frame of the same day (13:00); binh decided seg-002's can
    # on its review frame; carol's answer, at another place on a frame of a segment that writes nothing, shaped nothing
    c12, c13, f1, f2 = capture("1200"), capture("1300"), capture("1400"), capture("1500")
    frames, props = tmp_path / "frames", tmp_path / "props"
    write_frames(frames, [c12, c13, f1, f2])
    scene_now = two_tone_scene()
    yellow, green = colour(scene_now[10:50, 10:30]), colour(scene_now[10:50, 40:60])
    write_proposal(props, "seg-20261130-001", [f1], [(CAN1, yellow, ["review", None, "disagree"])])
    write_proposal(props, "seg-20261130-002", [f2], [(CAN2, green, ["review", None, "no_A_flavour"])])
    save_rows(
        tmp_path / "rows.json",
        [
            LabelRow(
                "TRN-CAM-S01-A-20261130-13", c13, stamp("1300"), "ann@x", stamp("1310"), CAN1, "flavour", "cheese145"
            ),
            LabelRow(
                "TRN-CAM-S01-A-20261130-12",
                c12,
                stamp("1200"),
                "carol@z",
                stamp("1210"),
                (62, 50, 10, 10),
                "flavour",
                "hot160",
            ),
        ],
    )
    asked = {"box_id": 1, "track_id": "seg-20261130-002-t0", "sku_id": None, "conf": 0.0, "box": list(CAN2)}
    rev = {
        "audit_id": "REV-CAM-S01-A-seg-20261130-002",
        "segment_id": "seg-20261130-002",
        "status": "done",
        "labeled_by": "binh@y",
        "ai_boxes_json": json.dumps([{**asked, "needs_flavour": True}]),
        "verdicts_json": json.dumps(
            [{"box_id": 1, "verdict": "wrong_sku", "true_sku_id": "original145", "blind": True}]
        ),
        "missed_json": "[]",
    }
    (tmp_path / "review.json").write_text(json.dumps(review_file([rev], SLIDE, SLIDE)))
    segments = [day_segment(f"seg-20261130-00{n}", m) for n, m in enumerate([[c12], [c13, f1], [f2]])]
    extra = ["--rows", str(tmp_path / "rows.json"), "--review", str(tmp_path / "review.json")]
    out = run_labels(tmp_path, frames, props, segments, *extra)
    assert json.loads((out / "used_audits.json").read_text()) == {
        "TRN-CAM-S01-A-20261130-13": "ann@x",
        "REV-CAM-S01-A-seg-20261130-002": "binh@y",
    }
    assert (out / "labels" / f"{f1}.txt").read_text().startswith("2 ")  # ann's cheese145, in the v3 order
    assert (out / "labels" / f"{f2}.txt").read_text().startswith("0 ")  # binh's original145


def test_a_th_answer_at_a_slide_cans_place_never_becomes_a_slide_label(tmp_path):
    # a Right on a TH box (TH has no look-alikes, so it is a clean flavour) on a training frame of the same day, at the
    # place and colour of a Slide can waiting for review: the slide rows file leaves it out, so labels never meets a
    # flavour outside the class order, and the can stays masked for a person
    th_frame, f1 = capture("1000"), capture("1100")
    frames, props = tmp_path / "frames", tmp_path / "props"
    write_frames(frames, [th_frame, f1])
    yellow = colour(two_tone_scene()[10:50, 10:30])
    write_proposal(props, "seg-20261130-001", [f1], [(CAN1, yellow, ["review", None, "no_A_flavour"])])
    th_box = {"box_id": 1, "sku_id": "TMP-MLK-TH-00", "conf": 0.9, "box": list(CAN1)}
    th_right = {
        "audit_id": "TRN-CAM-S01-A-20261130-10",
        "status": "done",
        "capture_id": th_frame,
        "capture_timestamp": stamp("1000"),
        "labeled_by": "ann@x",
        "labeled_at": stamp("1005"),
        "ai_boxes_json": json.dumps([th_box]),
        "verdicts_json": json.dumps([{"box_id": 1, "verdict": "correct"}]),
        "missed_json": "[]",
    }
    (tmp_path / "audits.json").write_text(json.dumps([th_right]))
    args = ["--audits", str(tmp_path / "audits.json"), "--config", str(slide_config(tmp_path)), "--group", "slide"]
    clean_labels.main([*args, "--out-rows", str(tmp_path / "rows.json"), "--out-missed", str(tmp_path / "m.json")])
    segments = [day_segment("seg-20261130-001", [th_frame, f1])]
    out = run_labels(tmp_path, frames, props, segments, "--rows", str(tmp_path / "rows.json"))
    assert (out / "labels" / f"{f1}.txt").read_text() == ""
    assert abs(int(cv2.imread(str(out / "images" / f"{f1}.jpg"))[20, 20, 1]) - 127) <= 4  # the can is grey (masked)


def test_a_review_answer_naming_a_th_pack_masks_the_can_and_labels_runs(tmp_path):
    # a review frame's "?" box offers every product: binh named a TH pack on seg-001's can. The answer is out of scope,
    # so the can is grey there, and the same can later that day (seg-002) reuses the mask, never the TH flavour
    f1, f2 = capture("1400"), capture("1500")
    frames, props = tmp_path / "frames", tmp_path / "props"
    write_frames(frames, [f1, f2])
    yellow = colour(two_tone_scene()[10:50, 10:30])
    write_proposal(props, "seg-20261130-001", [f1], [(CAN1, yellow, ["review", None, "no_A_flavour"])])
    write_proposal(props, "seg-20261130-002", [f2], [(CAN1, yellow, ["review", None, "no_A_flavour"])])
    asked = {"box_id": 1, "track_id": "seg-20261130-001-t0", "sku_id": None, "conf": 0.0, "box": list(CAN1)}
    th_pick = {"box_id": 1, "verdict": "wrong_sku", "true_sku_id": "TMP-MLK-TH-00", "blind": True}
    rev = {
        "audit_id": "REV-CAM-S01-A-seg-20261130-001",
        "segment_id": "seg-20261130-001",
        "status": "done",
        "labeled_by": "binh@y",
        "ai_boxes_json": json.dumps([{**asked, "needs_flavour": True}]),
        "verdicts_json": json.dumps([th_pick]),
        "missed_json": "[]",
    }
    (tmp_path / "review.json").write_text(json.dumps(review_file([rev], SLIDE, SLIDE)))
    segments = [day_segment("seg-20261130-001", [f1]), day_segment("seg-20261130-002", [f2])]
    out = run_labels(tmp_path, frames, props, segments, "--review", str(tmp_path / "review.json"))
    for cid in (f1, f2):
        assert (out / "labels" / f"{cid}.txt").read_text() == ""
        assert abs(int(cv2.imread(str(out / "images" / f"{cid}.jpg"))[20, 20, 1]) - 127) <= 4


def test_a_can_a_person_judged_is_grey_on_every_frame_written_of_its_segment(tmp_path):
    # on T1, a training frame of seg-1, a person marked a can where no track is: like a missed point it turns grey on
    # every frame written of seg-1 (T1 and A1) and nowhere in seg-2; the can a track labels keeps its label, no patch
    frames, props = tmp_path / "frames", tmp_path / "props"
    write_frames(frames, ["T1", "A1", "B1"], image=np.full((200, 200, 3), 255, np.uint8))
    labelled = (20, 20, 40, 80)
    write_proposal(props, "seg-1", ["T1", "A1"], [(labelled, None, ["accept", "cheese145", "agree"])])
    write_proposal(props, "seg-2", ["B1"])
    ts = "2026-11-24T10:00:00+07:00"
    rows = [
        LabelRow("TRN-CAM-S01-A-20261124-10", "T1", ts, "ann@x", ts, (120, 20, 40, 80), "mask", None),
        LabelRow("TRN-CAM-S01-A-20261124-10", "T1", ts, "ann@x", ts, labelled, "flavour", "cheese145"),
    ]
    save_rows(tmp_path / "rows.json", rows)
    segments = [day_segment("seg-1", ["T1", "A1"]), day_segment("seg-2", ["B1"])]
    out = run_labels(tmp_path, frames, props, segments, "--rows", str(tmp_path / "rows.json"))
    for cid in ("T1", "A1"):
        image = cv2.imread(str(out / "images" / f"{cid}.jpg"))
        assert abs(int(image[60, 140, 0]) - 127) <= 4  # the marked can, no track there
        assert int(image[60, 40, 0]) >= 250  # the labelled can
        assert (out / "labels" / f"{cid}.txt").read_text() == "2 0.200000 0.300000 0.200000 0.400000\n"
    assert int(cv2.imread(str(out / "images" / "B1.jpg"))[60, 140, 0]) >= 250


def test_used_audits_name_a_judged_box_painted_on_another_frame(tmp_path):
    # ann marked a can on T1, a training frame of seg-1 that is not written: it is painted on A1, so her answer went
    # into a mask (spec 5.10). bob's box on T2 lies under the can a track labels on A1: never painted, not counted
    frames, props = tmp_path / "frames", tmp_path / "props"
    write_frames(frames, ["A1"], image=np.full((200, 200, 3), 255, np.uint8))
    labelled = (20, 20, 40, 80)
    write_proposal(props, "seg-1", ["A1"], [(labelled, None, ["accept", "cheese145", "agree"])])
    ts = "2026-11-24T10:00:00+07:00"
    rows = [
        LabelRow("TRN-CAM-S01-A-20261124-10", "T1", ts, "ann@x", ts, (120, 20, 40, 80), "mask", None),
        LabelRow("TRN-CAM-S01-A-20261124-11", "T2", ts, "bob@x", ts, labelled, "flavour", "cheese145"),
    ]
    save_rows(tmp_path / "rows.json", rows)
    segments = [day_segment("seg-1", ["T1", "T2", "A1"])]
    out = run_labels(tmp_path, frames, props, segments, "--rows", str(tmp_path / "rows.json"))
    assert abs(int(cv2.imread(str(out / "images" / "A1.jpg"))[60, 140, 0]) - 127) <= 4  # ann's can, painted
    assert json.loads((out / "used_audits.json").read_text()) == {"TRN-CAM-S01-A-20261124-10": "ann@x"}


def test_a_persons_flavour_on_a_training_frame_beats_the_machines_on_every_frame_of_the_segment(tmp_path):
    """R62 (T5-d): the machine accepted both cans as cheese145; on T1 (a training frame of the segment, not written)
    ann picked hot160 blind for the first and bob gave Out of scope on the second. The first is hot160 on every frame
    written, the second grey; summary.json counts both, and their audits count as used."""
    frames, props = tmp_path / "frames", tmp_path / "props"
    write_frames(frames, ["A1", "A2"], image=np.full((200, 200, 3), 255, np.uint8))
    first, second = (20, 20, 40, 80), (120, 20, 40, 80)
    accepted = ["accept", "cheese145", "agree"]
    write_proposal(props, "seg-1", ["A1", "A2"], [(first, None, accepted), (second, None, accepted)])
    ts = "2026-11-24T10:00:00+07:00"
    rows = [
        LabelRow("TRN-CAM-S01-A-20261124-10", "T1", ts, "ann@x", ts, first, "flavour", "hot160"),
        LabelRow("TRN-CAM-S01-A-20261124-11", "T1", ts, "bob@x", ts, second, "mask", None),
    ]
    save_rows(tmp_path / "rows.json", rows)
    out = run_labels(
        tmp_path, frames, props, [day_segment("seg-1", ["T1", "A1", "A2"])], "--rows", str(tmp_path / "rows.json")
    )
    for cid in ("A1", "A2"):
        assert (out / "labels" / f"{cid}.txt").read_text() == "3 0.200000 0.300000 0.200000 0.400000\n"  # hot160
        assert abs(int(cv2.imread(str(out / "images" / f"{cid}.jpg"))[60, 140, 0]) - 127) <= 4
    summary = json.loads((out / "summary.json").read_text())
    assert (summary["person_relabelled"], summary["person_masked"], summary["written"]) == (1, 1, 2)
    assert json.loads((out / "used_audits.json").read_text()) == {
        "TRN-CAM-S01-A-20261124-10": "ann@x",
        "TRN-CAM-S01-A-20261124-11": "bob@x",
    }


def propose_setup(tmp_path, n=3):
    frames = tmp_path / "frames" / "2026-11-24"
    frames.mkdir(parents=True)
    segments = []
    for k in range(1, n + 1):
        members = [f"S{k}F{i}" for i in range(6)]
        for cid in members:
            cv2.imwrite(str(frames / f"{cid}.jpg"), scene())
        segments.append({"id": f"seg-{k}", "kind": "day", "split": "train", "keyframe": members[0], "members": members})
    (tmp_path / "frames" / "manifest.jsonl").write_text("")
    return segments, tmp_path / "frames", tmp_path / "out"


class CountingSources(FakeSources):
    def __init__(self):
        self.calls = 0

    def frame(self, image):
        self.calls += 1
        return super().frame(image)


def test_a_segment_already_proposed_is_left_alone(tmp_path):
    segments, frames, out = propose_setup(tmp_path, 2)
    out.mkdir()
    (out / "seg-1.json").write_text('{"kept": true}')
    sources = CountingSources()
    propose(segments, frames, sources, gallery(), "train", 30, out)
    assert json.loads((out / "seg-1.json").read_text()) == {"kept": True}
    assert (out / "seg-2.json").is_file() and sources.calls == 6  # only seg-2's six frames reached the models


def run_until(tmp_path, readings, until, n=4):
    segments, frames, out = propose_setup(tmp_path, n)
    clock = iter(readings)  # the first reading is the start, then one before each segment
    summary = propose(
        segments, frames, FakeSources(), gallery(), "train", 30, out, until=until, now=lambda: next(clock)
    )
    return sorted(p.name for p in out.glob("seg-*.json")), summary


def test_propose_stops_before_the_next_segment_at_until_the_next_morning(tmp_path):
    day, nxt = datetime(2026, 11, 29), datetime(2026, 11, 30)
    readings = [
        day.replace(hour=23),
        day.replace(hour=23, minute=30),
        nxt.replace(hour=2),
        nxt.replace(hour=5, minute=30),
    ]
    done, summary = run_until(tmp_path, readings, time(5, 30))
    assert done == ["seg-1.json", "seg-2.json"] and summary["stopped"] == 1


def test_propose_with_until_later_the_same_day_stops_that_day(tmp_path):
    day = datetime(2026, 11, 30)
    readings = [day.replace(hour=4), day.replace(hour=4, minute=10), day.replace(hour=5, minute=30)]
    done, summary = run_until(tmp_path, readings, time(5, 30))
    assert done == ["seg-1.json"] and summary["stopped"] == 1


def test_a_truncated_segment_file_is_proposed_again_and_no_tmp_is_left(tmp_path):
    segments, frames, out = propose_setup(tmp_path, 2)
    out.mkdir()
    (out / "seg-1.json").write_text('{"segment": "seg-1", "tra')  # a crash mid-write
    propose(segments, frames, FakeSources(), gallery(), "train", 30, out)
    assert json.loads((out / "seg-1.json").read_text())["segment"] == "seg-1"
    assert sorted(p.name for p in out.iterdir()) == ["seg-1.json", "seg-2.json"]


def test_propose_keeps_only_the_segments_of_the_keyframes_given(tmp_path):
    segments, frames, out = propose_setup(tmp_path, 3)
    propose(segments, frames, FakeSources(), gallery(), "train", 30, out, keyframes={"S2F0"})
    assert [p.name for p in out.glob("seg-*.json")] == ["seg-2.json"]


def thin_gallery():
    """Ten cheese crops: fewer than the 20 a flavour needs before the labeller trusts it."""
    feats = [patch(YELLOW)] * 10 + [patch(GREEN)] * 25
    labels = np.array(["cheese145"] * 10 + ["original145"] * 25)
    return Gallery(np.stack(feats), labels, np.array(["S"] * 35), "x", None)


def proposal_of(frames, gal):
    tracks, decisions, used = run_segment("seg-1", frames, lambda cid: scene(), FakeSources(), gal)
    return {
        "segment": "seg-1",
        "keyframe": frames[0],
        "split": "train",
        "frames": used,
        "tracks": tracks,
        "decisions": decisions,
    }


def test_redecide_keeps_track_ids_and_reads_the_new_gallery():
    frames = [f"F{i}" for i in range(6)]
    before = proposal_of(frames, thin_gallery())
    can1 = next(t for t in before["tracks"] if t.box == CAN1)
    assert before["decisions"][can1.id].reason == "thin_gallery"
    after = redecide([before], lambda cid: scene(), gallery())[0]
    assert [(t.id, t.box, t.seen) for t in after["tracks"]] == [(t.id, t.box, t.seen) for t in before["tracks"]]
    assert after["decisions"][can1.id].status == "accept" and after["decisions"][can1.id].sku == "cheese145"
    assert before["decisions"][can1.id].reason == "thin_gallery"  # the input is not changed


def test_a_late_review_answer_applies_in_the_next_run():
    frames = [f"F{i}" for i in range(6)]
    first = proposal_of(frames, gallery())
    can2 = next(t for t in first["tracks"] if t.box == CAN2)
    assert first["decisions"][can2.id].status == "review"
    review = {"tracks": {can2.id: {"verdict": "sku", "sku": "original145"}}}  # answered after run 1, by its track id
    second = redecide([first], lambda cid: scene(), gallery())[0]
    assert second["decisions"][can2.id].status == "review"
    decided = apply_review(second["decisions"], review)[can2.id]
    assert (decided.status, decided.sku, decided.reason) == ("accept", "original145", "human")


def test_a_can_far_from_every_known_flavour_is_reviewed_not_accepted():
    frames = [f"F{i}" for i in range(6)]
    far_off = dataclasses.replace(gallery(), far_threshold=1.01)  # every nearness is below 1.01
    tracks, decisions, _ = run_segment("s1", frames, lambda cid: scene(), FakeSources(), far_off)
    can1 = next(t for t in tracks if t.box == CAN1)
    assert decisions[can1.id] == Decision("review", None, "far")
    after = redecide([proposal_of(frames, gallery())], lambda cid: scene(), far_off)[0]  # proposal_of's ids are seg-1-*
    after_can1 = next(t for t in after["tracks"] if t.box == CAN1)
    assert after["decisions"][after_can1.id] == Decision("review", None, "far")


def test_redecide_command_writes_one_file_per_segment(tmp_path):
    frames, props = tmp_path / "frames", tmp_path / "props"
    ids = [f"F{i}" for i in range(6)]
    write_frames(frames, ids, image=scene())
    props.mkdir()
    p = proposal_of(ids, thin_gallery())
    (props / "seg-1.json").write_text(
        json.dumps(_segment_json(p["segment"], p["keyframe"], p["split"], p["frames"], p["tracks"], p["decisions"]))
    )
    g = gallery()
    g.sources = np.array([f"S{i}" for i in range(len(g.labels))])  # saved, each crop is its own can
    g.save(tmp_path / "g.npz")
    args = ["--proposals", str(props), "--frames", str(frames), "--gallery", str(tmp_path / "g.npz")]
    main(["redecide", *args, "--out", str(tmp_path / "out")])
    got = json.loads((tmp_path / "out" / "seg-1.json").read_text())
    assert got["keyframe"] == "F0" and sorted(v[0] for v in got["decisions"].values()) == ["accept", "review"]
    assert [t["id"] for t in got["tracks"]] == [t.id for t in p["tracks"]]
    assert [f.name for f in (tmp_path / "out").iterdir()] == ["seg-1.json"]  # no .tmp left


FAR = (150, 150, 20, 40)  # a can outside the truth region (0, 0, 100, 100)


def gate1_args(tmp_path, truth_rows, cans):
    """A holdout segment, keyframe K, whose cans are each (box, accepted sku); six frames, both sources agree."""
    frames, props = tmp_path / "frames", tmp_path / "props"
    write_frames(frames, ["K"])
    props.mkdir()
    tracks, decisions = [], {}
    for i, (box, sku) in enumerate(cans):
        t = Track(f"seg-1-t{i}", tuple(float(v) for v in box))
        ids = ["K"] + [f"F{n}" for n in range(5)]
        t.seen = {c: {"A": Proposal("A", box, 0.9, sku), "B": Proposal("B", box, 0.8, None)} for c in ids}
        t.votes = {c: GalleryVote(sku, 1.0, 10, False) for c in ids}
        tracks.append(_track_json(t))
        decisions[t.id] = ["accept", sku, "agree"]
    body = {"segment": "seg-1", "keyframe": "K", "split": "holdout", "frames": ["K"] + [f"F{n}" for n in range(5)]}
    (props / "seg-1.json").write_text(json.dumps({**body, "tracks": tracks, "decisions": decisions}))
    (tmp_path / "truth.json").write_text(json.dumps({"K": truth_rows}))
    (tmp_path / "segments.json").write_text("[]")
    args = ["gate1", "--proposals", str(props), "--truth", str(tmp_path / "truth.json")]
    return args + [
        "--segments",
        str(tmp_path / "segments.json"),
        "--frames",
        str(frames),
        "--config",
        str(slide_config(tmp_path)),
    ]


def test_gate1_ignores_tracks_outside_the_truth_region(tmp_path):
    rows = [
        {"box": list(CAN1), "sku": "cheese145", "kind": "face"},
        {"box": list(FAR), "sku": "hot160", "kind": "face"},
    ]
    args = gate1_args(tmp_path, rows, [(CAN1, "cheese145"), (FAR, "original145")])  # the far can is wrong
    everything, region = tmp_path / "all.json", tmp_path / "region.json"
    with pytest.raises(SystemExit):
        main([*args, "--json-out", str(everything)])
    with pytest.raises(SystemExit):
        main([*args, "--score-region", "0,0,100,100", "--json-out", str(region)])
    assert json.loads(everything.read_text())["flavour"] == 0.5
    got = json.loads(region.read_text())
    assert (got["flavour"], got["real"], got["coverage"], got["counts"]["rows"]) == (1.0, 1.0, 1.0, 1)


def test_gate1_counts_a_ghost_as_covered_only_with_mask_ghosts(tmp_path):
    rows = [{"box": list(CAN1), "sku": "cheese145", "kind": "face"}]
    args = gate1_args(tmp_path, rows, [(CAN1, "cheese145")])
    props = tmp_path / "props" / "seg-1.json"
    seg = json.loads(props.read_text())
    seg["decisions"] = {k: ["drop", None, "ghost"] for k in seg["decisions"]}  # the labeller dropped it as a ghost
    props.write_text(json.dumps(seg))
    plain, masked = tmp_path / "plain.json", tmp_path / "masked.json"
    with pytest.raises(SystemExit):
        main([*args, "--json-out", str(plain)])
    with pytest.raises(SystemExit):  # real stays unmeasured: nothing was accepted by the machine
        main([*args, "--mask-ghosts", "--json-out", str(masked)])
    assert json.loads(plain.read_text())["coverage"] == 0.0
    got = json.loads(masked.read_text())
    assert got["coverage"] == 1.0 and got["mask_ghosts"] is True


def test_gate1_exits_4_when_it_fails(tmp_path):
    # a can where the truth has none: real 0; and nothing was reused, so reuse_right is not measured
    args = gate1_args(tmp_path, [], [(CAN1, "cheese145")])
    out = tmp_path / "s.json"
    with pytest.raises(SystemExit) as exc:
        main([*args, "--json-out", str(out)])
    assert exc.value.code == 4
    assert any(f.startswith("real") for f in json.loads(out.read_text())["failures"])


def test_gate1_passes_with_a_high_review_share_reported(tmp_path, monkeypatch, capsys):
    from training.store_view import auto_label_run

    args = gate1_args(tmp_path, [{"box": list(CAN1), "sku": "cheese145", "kind": "face"}], [(CAN1, "cheese145")])
    summary = {"real": 1.0, "flavour": 1.0, "coverage": 1.0, "review_share": 0.9, "reuse_right": 1.0, "counts": {}}
    monkeypatch.setattr(auto_label_run, "simulate", lambda *a, **k: summary)  # the four blocking numbers all pass
    out = tmp_path / "s.json"
    main([*args, "--json-out", str(out)])  # returns, no SystemExit
    got = json.loads(out.read_text())
    assert got["review_share"] == 0.9 and got["failures"] == []
    assert any("review_share is reported, not blocking" in n for n in got["notes"])
    assert "review_share 0.900" in capsys.readouterr().out


def test_gate1_exits_0_when_it_passes(tmp_path, monkeypatch):
    from training.store_view import auto_label_run

    args = gate1_args(tmp_path, [{"box": list(CAN1), "sku": "cheese145", "kind": "face"}], [(CAN1, "cheese145")])
    monkeypatch.setattr(auto_label_run, "failures", lambda summary: [])  # reuse_right needs reused cans to be measured
    out = tmp_path / "s.json"
    main([*args, "--json-out", str(out)])  # returns, no SystemExit
    assert json.loads(out.read_text())["failures"] == []


def test_labels_command_masks_ghosts_only_when_asked(tmp_path):
    frames, props = tmp_path / "frames", tmp_path / "props"
    write_frames(frames, ["A1"])
    cans = [(CAN1, None, ["accept", "cheese145", "agree"]), (CAN2, None, ["drop", None, "ghost"])]
    write_proposal(props, "seg-1", ["A1"], cans)
    segments = [day_segment("seg-1", ["A1"])]
    out = run_labels(tmp_path, frames, props, segments, "--mask-ghosts")
    grey = cv2.imread(str(out / "images" / "A1.jpg"))
    assert all(abs(int(v) - 127) <= 4 for v in grey[30, 50])  # inside the ghost (CAN2), every channel
    assert (out / "labels" / "A1.txt").read_text().startswith("2 ")  # the accepted can is still labelled
    assert not all(abs(int(v) - 127) <= 4 for v in grey[30, 20])  # the labelled can (CAN1) is not greyed
    (tmp_path / "out").rename(tmp_path / "out-on")
    out = run_labels(tmp_path, frames, props, segments)
    plain = cv2.imread(str(out / "images" / "A1.jpg"))
    assert not all(abs(int(v) - 127) <= 4 for v in plain[30, 50])  # switched off: the ghost stays as photographed
    assert (plain != cv2.imread(str(tmp_path / "out-on" / "images" / "A1.jpg"))).any()


WAITING_ON_CAN1 = (20, 10, 20, 40)  # a can waiting for a person, its left half over CAN1 (10, 10, 20, 40)


def test_labels_never_grey_a_labelled_can_and_say_so_in_the_summary(tmp_path):
    frames, props = tmp_path / "frames", tmp_path / "props"
    write_frames(frames, ["A1"], image=np.full((64, 80, 3), 255, np.uint8))
    cans = [(CAN1, None, ["accept", "cheese145", "agree"]), (WAITING_ON_CAN1, None, ["review", None, "disagree"])]
    write_proposal(props, "seg-1", ["A1"], cans)
    out = run_labels(tmp_path, frames, props, [day_segment("seg-1", ["A1"])])
    image = cv2.imread(str(out / "images" / "A1.jpg"))
    assert int(image[30, 22].min()) >= 240  # CAN1 where the waiting can overlaps it: as photographed
    assert all(abs(int(v) - 127) <= 4 for v in image[30, 35])  # the waiting can beyond CAN1: grey
    assert (out / "labels" / "A1.txt").read_text().startswith("2 ")
    assert json.loads((out / "summary.json").read_text())["labelled_on_grey"] == 0


def test_labels_stop_when_a_labelled_box_holds_grey(tmp_path, monkeypatch):
    """The check behind labelled_on_grey: were the cut around labelled boxes ever lost, the labels command stops
    instead of handing such frames to training, after writing its summary."""
    from training.store_view import auto_label_labels

    monkeypatch.setattr(auto_label_labels, "cut_out", lambda area, holes: [area])  # the cut lost
    frames, props = tmp_path / "frames", tmp_path / "props"
    write_frames(frames, ["A1"])
    cans = [(CAN1, None, ["accept", "cheese145", "agree"]), (WAITING_ON_CAN1, None, ["review", None, "disagree"])]
    write_proposal(props, "seg-1", ["A1"], cans)
    with pytest.raises(SystemExit) as stop:
        run_labels(tmp_path, frames, props, [day_segment("seg-1", ["A1"])])
    assert stop.value.code not in (0, None) and "grey" in str(stop.value.code)
    assert json.loads((tmp_path / "out" / "summary.json").read_text())["labelled_on_grey"] == 1


WAITING_ON_CAN2 = (50, 10, 20, 40)  # a can waiting for a person, its left half over CAN2 (40, 10, 20, 40)


def test_labels_check_every_labelled_box_of_a_frame_for_grey(tmp_path, monkeypatch):
    """labelled_on_grey looks at each labelled box, not only the first: were the cut lost around the second of two
    labelled cans, the labels command still stops."""
    from training.store_view import auto_label_labels

    cut = auto_label_labels.cut_out
    monkeypatch.setattr(auto_label_labels, "cut_out", lambda area, holes: cut(area, holes[:1]))  # none around CAN2
    frames, props = tmp_path / "frames", tmp_path / "props"
    write_frames(frames, ["A1"])
    cans = [
        (CAN1, None, ["accept", "cheese145", "agree"]),
        (CAN2, None, ["accept", "original145", "agree"]),
        (WAITING_ON_CAN2, None, ["review", None, "disagree"]),
    ]
    write_proposal(props, "seg-1", ["A1"], cans)
    with pytest.raises(SystemExit) as stop:
        run_labels(tmp_path, frames, props, [day_segment("seg-1", ["A1"])])
    assert "grey" in str(stop.value.code)
    assert json.loads((tmp_path / "out" / "summary.json").read_text())["labelled_on_grey"] == 1


def run_mask_report(tmp_path, frames, props, segments, region):
    config = slide_config(tmp_path)
    (tmp_path / "truth.json").write_text("{}")
    (tmp_path / "segments.json").write_text(json.dumps(segments))
    report = tmp_path / "report.json"
    args = ["--proposals", str(props), "--frames", str(frames), "--config", str(config), "--class-order", V3_ORDER]
    args += ["--segments", str(tmp_path / "segments.json"), "--truth", str(tmp_path / "truth.json")]
    main(["mask-report", *args, "--region", region, "--json-out", str(report)])
    return json.loads(report.read_text())


def test_mask_report_command_says_stop_above_a_third(tmp_path, capsys):
    frames, props = tmp_path / "frames", tmp_path / "props"
    write_frames(frames, ["A1", "A2"])
    ghost = ((0, 0, 100, 40), None, ["drop", None, "ghost"])  # 40% of the 100 x 100 region on every frame
    write_proposal(props, "seg-1", ["A1", "A2"], [ghost])
    write_proposal(props, "seg-2", ["B1"], [ghost, (CAN1, None, ["too_short", None, "too_short"])])  # not measured
    segments = [day_segment("seg-1", ["A1", "A2"]), day_segment("seg-2", ["B1"])]
    report = run_mask_report(tmp_path, frames, props, segments, "0,0,100,100")
    assert report["stop"] is True and report["frames"] == 2
    assert report["median_before"] == 0.0 and report["median_after"] == 0.4 and report["overlaps"] == 0
    assert report["segments"] == [
        {"segment": "seg-1", "ghosts": 1, "median_before": 0.0, "median_after": 0.4, "overlaps": 0}
    ]
    assert "median frame: 0% of the Slide region grey before, 40% after (stop above 33%)" in capsys.readouterr().out
    small = run_mask_report(tmp_path, frames, props, segments, "0,0,100,200")  # the same ghost is 20% of this region
    assert small["stop"] is False and small["median_after"] == 0.2


def frames_of(out, seg="seg-1"):
    return json.loads((out / f"{seg}.json").read_text())["frames"]


def test_also_frames_join_the_sample_and_the_sample_keeps_its_size(tmp_path):
    segments, frames, out = propose_setup(tmp_path, 1)
    propose(segments, frames, FakeSources(), gallery(), "train", 3, out, also=frozenset({"S1F1", "S1F4", "nowhere"}))
    assert frames_of(out) == ["S1F0", "S1F1", "S1F4"]


def test_a_scoring_frame_named_by_also_frames_is_sampled(tmp_path):
    segments, frames, out = propose_setup(tmp_path, 1)
    row = {"capture_id": "S1F2", "audit_ids": ["AUD-CAM-S01-A-20261124-08"]}
    (frames / "manifest.jsonl").write_text(json.dumps(row) + "\n")
    propose(segments, frames, FakeSources(), gallery(), "train", 30, out, also=frozenset({"S1F2"}))
    assert frames_of(out) == [f"S1F{i}" for i in range(6)]


def test_more_also_frames_than_the_sample_size_are_all_kept(tmp_path):
    segments, frames, out = propose_setup(tmp_path, 1)
    also = frozenset(f"S1F{i}" for i in range(5))
    propose(segments, frames, FakeSources(), gallery(), "train", 3, out, also=also)
    assert frames_of(out) == sorted(also)


def test_only_also_proposes_just_the_segments_that_hold_such_a_frame(tmp_path):
    segments, frames, out = propose_setup(tmp_path, 3)
    also = frozenset({"S2F0", "gone"})
    propose(segments, frames, FakeSources(), gallery(), "train", 30, out, also=also, only_also=True)
    assert sorted(p.name for p in out.glob("seg-*.json")) == ["seg-2.json"]


def test_without_also_frames_the_sample_is_the_one_of_before(tmp_path):
    segments, frames, out = propose_setup(tmp_path, 1)
    propose(segments, frames, FakeSources(), gallery(), "train", 4, out)
    assert frames_of(out) == spread([f"S1F{i}" for i in range(6)], 4)


def test_only_also_without_also_frames_is_refused_before_any_model_loads(tmp_path):
    args = ["propose", "--config", "c", "--segments", "s", "--frames", "f", "--prompts-from", "p", "--gallery", "g"]
    args += ["--slide-weights", "w", "--yoloe", "y", "--out", str(tmp_path / "o"), "--split", "train", "--only-also"]
    with pytest.raises(SystemExit, match="--only-also needs --also-frames"):
        main(args)


PROPOSE = ["propose", "--config", "c", "--segments", "s", "--frames", "f", "--gallery", "g", "--slide-weights", "w"]
PROPOSE += ["--out", "o", "--split", "holdout"]


def test_propose_takes_one_box_source(capsys):
    for sources in ([], ["--yoloe", "y", "--sam3", "d", "--prompts-from", "p"]):
        with pytest.raises(SystemExit):
            main([*PROPOSE, *sources])
        assert "--sam3" in capsys.readouterr().err


def test_yoloe_without_its_prompt_keyframes_is_refused_before_any_model_loads():
    with pytest.raises(SystemExit, match="--yoloe needs --prompts-from"):
        main([*PROPOSE, "--yoloe", "y"])


def test_propose_with_sam3_needs_no_prompts_and_hands_its_folder_to_the_sources(tmp_path, monkeypatch):
    import training.store_view.auto_label_run as run
    import training.store_view.proposers as proposers

    region, got = [818, 113, 1520, 720], {}
    monkeypatch.setattr(run, "load_group", lambda config, group: {"region": region})
    monkeypatch.setattr(run, "_paths", lambda frames: {})
    monkeypatch.setattr(run, "_prompts", lambda *a: pytest.fail("the prompt keyframes are YOLOE's"))
    monkeypatch.setattr(run.Gallery, "load", lambda path: gallery())
    monkeypatch.setattr(run, "propose", lambda *a, **k: Counter(segments=0))
    monkeypatch.setattr(proposers, "Sources", lambda *a, **k: got.update(args=a, **k))
    (tmp_path / "s.json").write_text("[]")
    main([*PROPOSE, "--segments", str(tmp_path / "s.json"), "--sam3", "weights"])
    assert got == {"args": ("w", None, [], [], region), "sam3": "weights"}


def test_also_frames_that_are_no_capture_id_file_are_refused_before_any_model_loads(tmp_path):
    odd = tmp_path / "odd.json"
    odd.write_text(json.dumps({"counts": {}}))  # neither a list of ids, nor a benchmark file, nor a README.json
    args = ["propose", "--config", "c", "--segments", "s", "--frames", "f", "--prompts-from", "p", "--gallery", "g"]
    args += ["--slide-weights", "w", "--yoloe", "y", "--out", str(tmp_path / "o"), "--split", "train"]
    with pytest.raises(SystemExit) as stopped:
        main([*args, "--also-frames", str(odd)])
    assert stopped.value.code == f"propose: {odd}: not a list of capture ids, a benchmark file or a dataset README"
