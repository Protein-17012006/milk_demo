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
    cids = [f"CAP-{i}" for i in range(1, 7)]
    frames, labels, _ = _setup(tmp_path, cids)
    segs = [_seg(f"seg-2026112{i}-001", [c]) for i, c in zip(range(1, 7), cids, strict=True)]
    out = tmp_path / "out"
    sd.build(labels, segs, frames, REGION, [], [], NAMES, out, share=0.5)
    val = {p.name.split("_")[1] for p in (out / "images" / "val").glob("real_*.jpg")}
    train = {p.name.split("_")[1] for p in (out / "images" / "train").glob("real_*.jpg")}
    assert val and train and not val & train and len(val | train) == 6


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
