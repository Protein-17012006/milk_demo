"""The Slide training set and the night negatives (training/store_view/slide_dataset.py)."""

import json
from datetime import datetime

import cv2
import numpy as np
import pytest

from training.store_view import slide_dataset as sd
from training.store_view.holdout_days import ICT

REGION = (818, 113, 1520, 720)
NAMES = ["original145", "sourcream150", "cheese145", "hot160"]
HUB = sd.HUB_BUCKET


def _frame(path, value=0):
    path.parent.mkdir(parents=True, exist_ok=True)
    cv2.imwrite(str(path), np.full((1440, 2560, 3), value, np.uint8))


def _yolo(cls, x, y, w, h):
    return f"{cls} {(x + w / 2) / 2560:.6f} {(y + h / 2) / 1440:.6f} {w / 2560:.6f} {h / 1440:.6f}\n"


def _setup(tmp_path, cids, boxes=None):
    frames, labels = tmp_path / "frames", tmp_path / "labels"
    rows = []
    for cid in cids:
        day = "2026-11-2" + cid[-1]
        _frame(frames / day / f"{cid}.jpg", 200)
        _frame(labels / "images" / f"{cid}.jpg", 200)
        (labels / "labels").mkdir(parents=True, exist_ok=True)
        (labels / "labels" / f"{cid}.txt").write_text((boxes or {}).get(cid, _yolo(0, 900, 200, 100, 100)))
        rows.append(
            {
                "capture_id": cid,
                "capture_timestamp": f"{day}T10:00:00+07:00",
                "path": f"{day}/{cid}.jpg",
                "audit_ids": [],
            }
        )
    (frames / "manifest.jsonl").parent.mkdir(parents=True, exist_ok=True)
    (frames / "manifest.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))
    return frames, labels, rows


def _seg(sid, members):
    return {"id": sid, "kind": "day", "split": "train", "members": members, "first_ts": "x"}


@pytest.fixture(autouse=True)
def _no_holdout(monkeypatch):
    monkeypatch.setattr(sd, "holdout", lambda ts: False)


def test_one_window_per_frame_and_the_outside_is_grey(tmp_path):
    frames, labels, _ = _setup(tmp_path, ["CAP-1", "CAP-2"])
    out = tmp_path / "out"
    summary = sd.build(labels, [_seg("seg-1", ["CAP-1", "CAP-2"])], frames, REGION, [], [], NAMES, out, share=0)
    images = sorted((out / "images" / "train").glob("real_*.jpg"))
    assert len(images) == 2
    img = cv2.imread(str(images[0]))
    assert img.shape[:2] == (1280, 1280)
    assert abs(int(img[1200, 1200, 0]) - 127) <= 2  # frame (1200+x0, 1200+y0)? window starts at 818,113: outside
    assert img[300, 300, 0] > 150  # inside the region
    line = (out / "labels" / "train" / (images[0].stem + ".txt")).read_text().split()
    assert line[0] == "0" and 0 < float(line[1]) < 1
    assert summary["boxes_per_class"]["original145"] == 2 and summary["frames"] == ["CAP-1", "CAP-2"]


def test_mask_outside_keeps_the_margin():
    img = np.full((100, 100, 3), 200, np.uint8)
    out = sd.mask_outside(img, (40, 40, 60, 60), 10)
    assert out[30, 30, 0] == 200 and out[29, 30, 0] == 127 and out[70, 70, 0] == 127 and img[0, 0, 0] == 200


def test_val_is_chosen_by_segment(tmp_path):
    cids = [f"CAP-{i}" for i in range(1, 9)]
    frames, labels, _ = _setup(tmp_path, cids)
    segs = [_seg(f"seg-2026112{k}-001", cids[2 * k - 2 : 2 * k]) for k in range(1, 5)]
    out = tmp_path / "out"
    sd.build(labels, segs, frames, REGION, [], [], NAMES, out, share=0.5)
    part_of = {}
    for part in ("train", "val"):
        for p in (out / "images" / part).glob("real_*.jpg"):
            part_of[p.name.split("_")[1]] = part
    assert len(part_of) == 8
    seg_parts = {tuple(part_of[c] for c in seg["members"]) for seg in segs}
    assert all(a == b for a, b in seg_parts)  # both members of a segment share a part
    assert {a for a, _ in seg_parts} == {"train", "val"}


def test_rebuild_leaves_no_trace_of_a_frame_that_became_held_out(tmp_path, monkeypatch):
    frames, labels, _ = _setup(tmp_path, ["CAP-1", "CAP-2"])
    segs = [_seg("seg-1", ["CAP-1", "CAP-2"])]
    out = tmp_path / "out"
    sd.build(labels, segs, frames, REGION, [], [], NAMES, out, share=0)
    (out / "check.json").write_text("[]")
    assert list(out.rglob("real_CAP-2_*"))
    monkeypatch.setattr(sd, "holdout", lambda ts: ts.startswith("2026-11-22"))
    sd.build(labels, segs, frames, REGION, [], [], NAMES, out, share=0)
    assert not list(out.rglob("real_CAP-2_*")) and list(out.rglob("real_CAP-1_*"))
    assert not (out / "check.json").exists()


def test_build_refuses_an_out_with_a_foreign_file(tmp_path):
    frames, labels, _ = _setup(tmp_path, ["CAP-1"])
    out = tmp_path / "out"
    out.mkdir()
    (out / "notes.txt").write_text("mine")
    with pytest.raises(SystemExit, match="notes.txt"):
        sd.build(labels, [_seg("seg-1", ["CAP-1"])], frames, REGION, [], [], NAMES, out, share=0)
    assert (out / "notes.txt").read_text() == "mine" and sorted(p.name for p in out.iterdir()) == ["notes.txt"]


def test_a_real_label_class_outside_names_fails_the_check(tmp_path):
    bad = _yolo(7, 900, 200, 100, 100) + _yolo(-1, 900, 400, 100, 100) + _yolo(0, 900, 600, 100, 100)
    frames, labels, _ = _setup(tmp_path, ["CAP-1"], {"CAP-1": bad})
    summary = sd.build(labels, [_seg("seg-1", ["CAP-1"])], frames, REGION, [], [], NAMES, tmp_path / "out", share=0)
    errors = sd.check(summary, None, set(), lambda t: False, {"CAP-1": "2026-11-21T10:00:00+07:00"}, NAMES)
    assert any("CAP-1" in e and "label class 7 not in names" in e for e in errors)
    assert any("label class -1 not in names" in e for e in errors)


def test_a_synthetic_label_class_outside_names_is_skipped_and_counted(tmp_path):
    frames, labels, _ = _setup(tmp_path, ["CAP-1"])
    v3 = tmp_path / "v3"
    _synth(v3, 3, NAMES, cls=1)
    (v3 / "labels" / "train" / "s0.txt").write_text(_yolo(-1, 10, 10, 20, 20))
    (v3 / "labels" / "train" / "s1.txt").write_text(_yolo(9, 10, 10, 20, 20))
    out = tmp_path / "out"
    summary = sd.build(labels, [_seg("seg-1", ["CAP-1"])], frames, REGION, [], [v3], NAMES, out, synthetic_ratio=5)
    assert summary["counts"]["synthetic_skipped_class"] == 2 and summary["counts"]["synthetic_train"] == 1


def test_class_ids_follow_the_names_given(tmp_path):
    frames, labels, _ = _setup(tmp_path, ["CAP-1"], {"CAP-1": _yolo(2, 900, 200, 100, 100)})
    out = tmp_path / "out"
    summary = sd.build(labels, [_seg("seg-1", ["CAP-1"])], frames, REGION, [], [], NAMES, out, share=0)
    assert (out / "data.yaml").read_text().split("names:\n")[1].split() == [
        "0:", "original145", "1:", "sourcream150", "2:", "cheese145", "3:", "hot160",
    ]  # fmt: skip
    assert "train: images/train" in (out / "data.yaml").read_text()
    assert summary["boxes_per_class"]["cheese145"] == 1
    assert json.loads((out / "README.json").read_text())["boxes_per_class"]["cheese145"] == 1


def test_a_class_without_a_real_box_is_warned_about(tmp_path, capsys):
    """R65 (the review's Minor 12): synthetic boxes keep the data check passing, yet such a class learns nothing of the
    store. README.json (so run.json too) holds the real boxes per class and a warning, and the build prints it."""
    frames, labels, _ = _setup(tmp_path, ["CAP-1"])  # one original145 box
    v3 = tmp_path / "v3"
    _synth(v3, 3, NAMES, cls=3)  # hot160, synthetic only
    segments = tmp_path / "segments"
    segments.mkdir()
    (segments / "20261121.json").write_text(json.dumps([_seg("seg-1", ["CAP-1"])]))
    out = tmp_path / "out"
    args = ["build", "--labels", str(labels), "--segments-dir", str(segments), "--frames", str(frames)]
    args += ["--region", ",".join(map(str, REGION)), "--negatives-dir", str(tmp_path / "none"), "--share", "0"]
    with pytest.raises(SystemExit):  # sourcream150 and cheese145 have no box at all: the check fails
        sd.main([*args, "--synthetic", str(v3), "--names", ",".join(NAMES), "--out", str(out)])
    readme = json.loads((out / "README.json").read_text())
    assert readme["boxes_per_class"] == {"original145": 1, "sourcream150": 0, "cheese145": 0, "hot160": 0}
    assert readme["warnings"] == [f"class {name} has 0 real boxes" for name in NAMES[1:]]
    printed = capsys.readouterr().out
    assert "warning: class hot160 has 0 real boxes" in printed


def _synth(root, n, names=None, cls=1):
    for part in ("train", "val"):
        (root / "images" / part).mkdir(parents=True)
        (root / "labels" / part).mkdir(parents=True)
    for i in range(n):
        cv2.imwrite(str(root / "images" / "train" / f"s{i}.jpg"), np.zeros((64, 64, 3), np.uint8))
        (root / "labels" / "train" / f"s{i}.txt").write_text(_yolo(cls, 10, 10, 20, 20).replace("0.", "0."))
    if names:
        (root / "data.yaml").write_text("names:\n" + "".join(f"  {i}: {v}\n" for i, v in enumerate(names)))


def test_synthetic_images_are_capped_by_the_ratio(tmp_path):
    frames, labels, _ = _setup(tmp_path, ["CAP-1", "CAP-2"])
    v2, other = tmp_path / "v2", tmp_path / "other"
    _synth(v2, 10, NAMES)
    _synth(other, 10, ["a", "b", "c", "d"])  # other names: not used
    out = tmp_path / "out"
    summary = sd.build(
        labels, [_seg("seg-1", ["CAP-1", "CAP-2"])], frames, REGION, [], [v2, other], NAMES, out, synthetic_ratio=1.5
    )
    assert len(list((out / "images" / "train").glob("synth_*.jpg"))) == 3
    assert summary["synthetic_boxes_per_class"]["sourcream150"] == 3
    again = sd.build(
        labels,
        [_seg("seg-1", ["CAP-1", "CAP-2"])],
        frames,
        REGION,
        [],
        [v2],
        NAMES,
        tmp_path / "o2",
        synthetic_ratio=1.5,
    )
    assert (
        sorted(p.name for p in (tmp_path / "o2" / "images" / "train").glob("synth_*"))
        == sorted(p.name for p in (out / "images" / "train").glob("synth_*"))
        and again["counts"]["synthetic_train"] == 3
    )


def test_negatives_are_cut_the_same_way_with_empty_labels(tmp_path):
    frames, labels, _ = _setup(tmp_path, ["CAP-1"])
    _frame(frames / "2026-11-23" / "NEG-3.jpg", 90)
    (frames / "manifest.jsonl").write_text(
        (frames / "manifest.jsonl").read_text()
        + json.dumps({"capture_id": "NEG-3", "capture_timestamp": "2026-11-23T02:00:00+07:00", "audit_ids": []})
        + "\n"
    )
    out = tmp_path / "out"
    summary = sd.build(labels, [_seg("seg-1", ["CAP-1"])], frames, REGION, ["NEG-3"], [], NAMES, out, share=0)
    neg = next((out / "images" / "train").glob("real_NEG-3_*.jpg"))
    assert (out / "labels" / "train" / (neg.stem + ".txt")).read_text() == ""
    assert abs(int(cv2.imread(str(neg))[1200, 1200, 0]) - 127) <= 2
    assert summary["counts"]["real_train_negative"] == 1


def test_build_leaves_out_scoring_and_held_out_frames(tmp_path, monkeypatch):
    frames, labels, rows = _setup(tmp_path, ["CAP-1", "CAP-2", "CAP-3"])
    rows[0]["audit_ids"] = ["AUD-9"]
    (frames / "manifest.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))
    monkeypatch.setattr(sd, "holdout", lambda ts: ts.startswith("2026-11-22"))
    out = tmp_path / "out"
    summary = sd.build(
        labels, [_seg("seg-1", ["CAP-1", "CAP-2", "CAP-3"])], frames, REGION, [], [], NAMES, out, share=0
    )
    assert summary["frames"] == ["CAP-3"]
    assert summary["counts"]["skipped_scoring"] == 1 and summary["counts"]["skipped_holdout"] == 1


def test_check_fails_on_a_scoring_or_held_out_frame():
    summary = {
        "frames": ["CAP-1", "CAP-2", "CAP-3"],
        "boxes_per_class": dict.fromkeys(NAMES, 5),
        "synthetic_boxes_per_class": {},
    }
    ts = {
        "CAP-1": "2026-11-20T10:00:00+07:00",
        "CAP-2": "2026-11-25T10:00:00+07:00",
        "CAP-3": "2026-11-20T11:00:00+07:00",
    }
    errors = sd.check(summary, None, {"CAP-1"}, lambda t: t.startswith("2026-11-25"), ts, NAMES)
    assert len(errors) == 2 and "CAP-1" in errors[0] and "CAP-2" in errors[1]
    assert sd.check(summary, None, set(), lambda t: False, ts, NAMES) == []


def test_check_fails_when_a_class_has_no_box_or_halves():
    ts = {}
    summary = {
        "frames": [],
        "boxes_per_class": {"original145": 10, "sourcream150": 4, "cheese145": 0, "hot160": 0},
        "synthetic_boxes_per_class": {"hot160": 50},
    }
    previous = {"boxes_per_class": {"original145": 10, "sourcream150": 10, "cheese145": 0, "hot160": 100}}
    errors = sd.check(summary, previous, set(), lambda t: False, ts, NAMES)
    # cheese145 has no box at all; sourcream150 4 < 10/2; hot160 real 0 < 100/2 although synthetic boxes exist
    assert len(errors) == 3
    assert any("cheese145" in e and "no box" in e for e in errors)
    assert any("sourcream150" in e for e in errors) and any("hot160" in e for e in errors)


def _night_frames(tmp_path):
    frames = tmp_path / "frames"
    rows = []
    sure = {"sku_id": "SL-1", "conf": 0.9, "box": [1, 1, 2, 2]}
    spec = [
        # (id, day, visible, bucket, boxes, pixel)
        ("N1", "2026-11-26", False, HUB, [], 10),  # empty by YOLOE
        ("N2", "2026-11-26", False, HUB, [], 250),  # YOLOE finds something
        ("N3", "2026-11-26", True, HUB, [], 10),  # display visible
        ("N4", "2026-11-26", False, "other", [], 10),  # not the hub
        ("N5", "2026-11-26", False, HUB, [sure] * 3, 10),  # 3 sure boxes
        ("N6", "2026-11-26", False, HUB, [sure] * 2, 20),  # 2 sure boxes: still a candidate
        ("T1", "2026-11-29", False, HUB, [], 10),  # today
    ]
    for cid, day, visible, bucket, boxes, px in spec:
        _frame(frames / day / f"{cid}.jpg", px)
        rows.append(
            {
                "capture_id": cid,
                "capture_timestamp": f"{day}T02:00:00+07:00",
                "path": f"{day}/{cid}.jpg",
                "display_visible": visible,
                "bucket": bucket,
                "boxes": boxes,
            }
        )
    (frames / "manifest.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))
    return frames


def _count(image):
    return int(image[0, 0, 0] > 100)


def test_negatives_keep_only_frames_yoloe_finds_empty(tmp_path):
    frames, out = _night_frames(tmp_path), tmp_path / "nights"
    now = datetime(2026, 11, 29, 22, 0, tzinfo=ICT)
    result = sd.night_negatives(frames, out, _count, per_night=20, now=lambda: now)
    assert json.loads((out / "20261126.json").read_text()) == ["N1", "N6"]
    assert not (out / "20261129.json").exists() and result["stopped"] is False
    # a night with a file is not done again
    (out / "20261126.json").write_text("[]")
    sd.night_negatives(frames, out, lambda i: pytest.fail("again"), now=lambda: now)


def test_negatives_stop_at_until(tmp_path):
    frames, out = _night_frames(tmp_path), tmp_path / "nights"
    now = datetime(2026, 11, 29, 22, 0, tzinfo=ICT)
    until = sd.resolve_until("05:30", now)
    assert until == datetime(2026, 11, 30, 5, 30, tzinfo=ICT)
    assert sd.resolve_until("23:00", now) == datetime(2026, 11, 29, 23, 0, tzinfo=ICT)
    late = datetime(2026, 11, 30, 5, 30, tzinfo=ICT)
    result = sd.night_negatives(frames, out, _count, until=until, now=lambda: late)
    assert result["stopped"] is True and not list(out.glob("*.json"))


def test_a_night_with_an_unreadable_frame_is_written_on_a_later_run(tmp_path, capsys):
    frames, out = _night_frames(tmp_path), tmp_path / "nights"
    now = datetime(2026, 11, 29, 22, 0, tzinfo=ICT)
    good = (frames / "2026-11-26" / "N6.jpg").read_bytes()
    (frames / "2026-11-26" / "N6.jpg").write_bytes(b"not an image")
    sd.night_negatives(frames, out, _count, now=lambda: now)
    assert not (out / "20261126.json").exists() and "20261126: 1 of 3 frames unreadable" in capsys.readouterr().out
    (frames / "2026-11-26" / "N6.jpg").write_bytes(good)
    sd.night_negatives(frames, out, _count, now=lambda: now)
    assert json.loads((out / "20261126.json").read_text()) == ["N1", "N6"]


N4 = NAMES
N5 = N4 + ["bbq150"]


def test_names_prefix_ok():
    assert sd.names_prefix_ok(N4, N5) and sd.names_prefix_ok(N5, N5)
    assert not sd.names_prefix_ok(list(reversed(N4)), N5)
    assert not sd.names_prefix_ok(None, N5) and not sd.names_prefix_ok([], N5)
    assert not sd.names_prefix_ok(N5, N4)


def test_build_keeps_a_four_flavour_synthetic_set_for_five_flavours(tmp_path):
    frames, labels, _ = _setup(tmp_path, ["CAP-1", "CAP-2"])
    v3 = tmp_path / "v3"
    _synth(v3, 10, N4)
    out = tmp_path / "out"
    summary = sd.build(
        labels, [_seg("seg-1", ["CAP-1", "CAP-2"])], frames, REGION, [], [v3], N5, out, synthetic_ratio=1.5
    )
    assert len(list((out / "images" / "train").glob("synth_*.jpg"))) == 3
    assert list(summary["synthetic_boxes_per_class"]) == N5
    assert summary["synthetic_boxes_per_class"]["sourcream150"] == 3
    assert summary["synthetic_boxes_per_class"]["bbq150"] == 0


def test_a_class_new_to_this_set_is_not_compared_with_the_previous_set():
    assert (
        sd.check(
            {"boxes_per_class": dict.fromkeys(N5, 50), "synthetic_boxes_per_class": {}},
            {"boxes_per_class": dict.fromkeys(N4, 60)},
            set(),
            lambda ts: False,
            {},
            N5,
        )
        == []
    )


def test_a_class_that_needs_real_boxes_fails_the_check_on_synthetic_boxes_alone():
    """R16 (spec 5.6.6): a new class with no real box stops the run, synthetic boxes or not. The old flavours keep the
    rule that synthetic boxes count."""
    summary = {
        "frames": [],
        "boxes_per_class": {**dict.fromkeys(N4, 20), "hot160": 0, "bbq150": 0},
        "synthetic_boxes_per_class": {"hot160": 40, "bbq150": 40},
    }
    need = frozenset({"bbq150"})
    assert sd.check(summary, None, set(), lambda ts: False, {}, N5, need_real=need) == ["class bbq150 has no real box"]
    assert sd.check(summary, None, set(), lambda ts: False, {}, N5) == []
    none_at_all = {**summary, "synthetic_boxes_per_class": {"hot160": 40}}
    assert sd.check(none_at_all, None, set(), lambda ts: False, {}, N5, need_real=need) == [
        "class bbq150 has no real box"
    ]
    assert sd.check(summary, None, set(), lambda ts: False, {}, N4, need_real=need) == [
        "class bbq150 has no real box"
    ]  # a listed class the names lack has no real box either


FIVE = _yolo(0, 900, 200, 60, 60) + _yolo(1, 1000, 200, 60, 60) + _yolo(2, 1100, 200, 60, 60)
FIVE += _yolo(3, 1200, 200, 60, 60)  # one real box of each old flavour


def _build_cli(tmp_path, *extra):
    """The build command on one frame with a real box of each old flavour; README.json, check.json or None."""
    frames, labels, _ = _setup(tmp_path, ["CAP-1"], {"CAP-1": FIVE})
    segments = tmp_path / "segments"
    segments.mkdir(exist_ok=True)
    (segments / "20261121.json").write_text(json.dumps([_seg("seg-1", ["CAP-1"])]))
    out = tmp_path / "out"
    args = ["build", "--labels", str(labels), "--segments-dir", str(segments), "--frames", str(frames)]
    args += ["--region", ",".join(map(str, REGION)), "--negatives-dir", str(tmp_path / "none"), "--out", str(out)]
    try:
        sd.main([*args, *extra])
    except SystemExit as exc:
        assert exc.code == sd.DATA_CHECK_FAILED_EXIT
    readme = json.loads((out / "README.json").read_text())
    check = json.loads((out / "check.json").read_text()) if (out / "check.json").exists() else None
    return readme, check


def test_build_needs_a_real_box_of_each_class_given_to_need_real(tmp_path):
    bbq = tmp_path / "bbq"
    _synth(bbq, 3, N5, cls=4)  # Barbecue on synthetic images only
    extra = ["--synthetic", str(bbq), "--names", ",".join(N5)]
    readme, check = _build_cli(tmp_path, *extra, "--need-real", "bbq150")
    assert readme["boxes_per_class"]["bbq150"] == 0 and readme["synthetic_boxes_per_class"]["bbq150"] == 1
    assert check == ["class bbq150 has no real box"]
    assert _build_cli(tmp_path, *extra)[1] is None


def test_build_records_the_synthetic_sets_used_and_skipped(tmp_path):
    """R22: README.json says which synthetic sets were used and which were skipped, and why."""
    frames, labels, _ = _setup(tmp_path, ["CAP-1"])
    good, bad, missing = tmp_path / "good", tmp_path / "bad", tmp_path / "missing"
    _synth(good, 2, NAMES)
    _synth(bad, 2, list(reversed(NAMES)))
    out = tmp_path / "out"
    summary = sd.build(labels, [_seg("seg-1", ["CAP-1"])], frames, REGION, [], [good, bad, missing], NAMES, out)
    skipped = [
        {"path": str(bad), "reason": f"names {list(reversed(NAMES))} are unusable: not the first ones of {NAMES}"},
        {"path": str(missing), "reason": "is missing"},
    ]
    assert summary["synthetic_used"] == [str(good)] and summary["synthetic_skipped"] == skipped
    readme = json.loads((out / "README.json").read_text())
    assert readme["synthetic_used"] == [str(good)] and readme["synthetic_skipped"] == skipped


def test_check_fails_on_a_skipped_synthetic_set_only_when_strict():
    unusable = "names ['a', 'b'] are unusable: not the first ones of ['original145']"
    summary = {
        "frames": [],
        "boxes_per_class": dict.fromkeys(NAMES, 5),
        "synthetic_boxes_per_class": {},
        "synthetic_skipped": [
            {"path": "D:/s/dataset_bbq", "reason": "is missing"},
            {"path": "D:/s/x", "reason": unusable},
        ],
    }
    assert sd.check(summary, None, set(), lambda ts: False, {}, NAMES) == []
    assert sd.check(summary, None, set(), lambda ts: False, {}, NAMES, strict_synthetic=True) == [
        "synthetic set D:/s/dataset_bbq is missing",
        f"synthetic set D:/s/x {unusable}",
    ]


def test_build_cli_fails_on_a_missing_synthetic_set_only_with_strict_synthetic(tmp_path):
    missing = tmp_path / "dataset_bbq"
    extra = ["--synthetic", str(missing), "--names", ",".join(NAMES)]
    readme, check = _build_cli(tmp_path, *extra)
    assert check is None and readme["synthetic_skipped"] == [{"path": str(missing), "reason": "is missing"}]
    readme, check = _build_cli(tmp_path, *extra, "--strict-synthetic")
    assert check == [f"synthetic set {missing} is missing"] and readme["synthetic_used"] == []


def test_synth_mix_lists_every_set_and_the_five_names(tmp_path):
    sets = [tmp_path / "a", tmp_path / "b", tmp_path / "c"]
    _synth(sets[0], 1, N4)
    _synth(sets[1], 1, N5)
    _synth(sets[2], 1, N5)
    out = sd.synth_mix(sets, sets[1:], N5, tmp_path / "mix")
    assert out == tmp_path / "mix" / "data.yaml"
    text = out.read_text()
    assert text.count("images/train") == 3 and text.count("images/val") == 2
    for s in sets:
        assert f"- {(s / 'images' / 'train').resolve().as_posix()}" in text
    assert [sd.read_names(out)] == [N5]
    assert "  4: bbq150" in text


def test_synth_mix_refuses_a_set_in_another_order(tmp_path):
    good, bad = tmp_path / "good", tmp_path / "bad"
    _synth(good, 1, N5)
    _synth(bad, 1, list(reversed(N4)))
    with pytest.raises(ValueError, match="bad"):
        sd.synth_mix([good, bad], [good], N5, tmp_path / "mix")


def test_synth_mix_cli(tmp_path):
    a = tmp_path / "a"
    _synth(a, 1, N5)
    out = tmp_path / "mix"
    sd.main(["synth-mix", "--train", str(a), "--val", str(a), "--names", ",".join(N5), "--out", str(out)])
    assert sd.read_names(out / "data.yaml") == N5


def test_build_leaves_out_benchmark_frames_labelled_or_negative(tmp_path):
    frames, labels, _ = _setup(tmp_path, ["CAP-1", "CAP-2", "CAP-3", "CAP-4"])
    summary = sd.build(labels, [_seg("seg-1", ["CAP-1", "CAP-2"])], frames, REGION, ["CAP-3", "CAP-4"], [], NAMES,
                       tmp_path / "out", share=0, bench=frozenset({"CAP-2", "CAP-4"}))  # fmt: skip
    assert summary["frames"] == ["CAP-1", "CAP-3"] and summary["counts"]["skipped_bench"] == 2


def test_without_a_benchmark_file_the_counts_have_no_bench_key(tmp_path):
    frames, labels, _ = _setup(tmp_path, ["CAP-1"])
    summary = sd.build(labels, [_seg("seg-1", ["CAP-1"])], frames, REGION, [], [], NAMES, tmp_path / "out", share=0)
    assert "skipped_bench" not in summary["counts"]


def test_check_fails_on_a_benchmark_frame():
    summary = {"frames": ["CAP-1", "CAP-2"], "boxes_per_class": dict.fromkeys(NAMES, 5),
               "synthetic_boxes_per_class": {}}  # fmt: skip
    ts = dict.fromkeys(["CAP-1", "CAP-2"], "2026-11-20T10:00:00+07:00")
    errors = sd.check(summary, None, set(), lambda t: False, ts, NAMES, bench=frozenset({"CAP-2"}))
    assert errors == ["CAP-2 is a benchmark frame"]


def test_the_build_command_takes_a_benchmark_file(tmp_path):
    (tmp_path / "bench.json").write_text(json.dumps({"records": [{"capture_id": "CAP-1"}]}))
    readme, check = _build_cli(tmp_path, "--names", ",".join(NAMES), "--bench", str(tmp_path / "bench.json"))
    assert readme["frames"] == [] and readme["counts"]["skipped_bench"] == 1
    assert check == [f"class {name} has no box" for name in NAMES]


def test_the_build_command_refuses_a_benchmark_file_it_cannot_read_before_it_clears_anything(tmp_path):
    names = ["--names", ",".join(NAMES)]
    readme, _ = _build_cli(tmp_path, *names)
    (tmp_path / "bad.json").write_text("{}")
    args = ["build", "--labels", str(tmp_path / "labels"), "--segments-dir", str(tmp_path / "segments")]
    args += ["--frames", str(tmp_path / "frames"), "--region", ",".join(map(str, REGION))]
    args += ["--negatives-dir", str(tmp_path / "none"), "--out", str(tmp_path / "out"), *names]
    with pytest.raises(SystemExit, match="bad.json"):
        sd.main([*args, "--bench", str(tmp_path / "bad.json")])
    assert json.loads((tmp_path / "out" / "README.json").read_text()) == readme
