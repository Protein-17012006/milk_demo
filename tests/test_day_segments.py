"""Splitting each finished store day once, with segment ids that carry the day (training/store_view/day_segments.py)."""

import json
from datetime import datetime, timedelta

import cv2
import numpy as np
import pytest

from training.store_view.day_segments import inside_share, load_all, main, segment_day

RNG = np.random.default_rng(11)
A = RNG.normal(size=3072).astype(np.float32)
B = RNG.normal(size=3072).astype(np.float32)
HUB = "milk-demo-base-databucket-xh85udq9bhrr"
REGION = (760, 0, 1200, 320)
IMG = np.random.default_rng(3).integers(0, 255, size=(48, 64), dtype=np.uint8)


def box(x, conf=0.9, sku="SLD-ORIGINAL", w=50):
    return {"sku_id": sku, "conf": conf, "box": [x, 10, w, 20]}


def rows_of(start, looks, step_s=60, boxes=None, bucket=HUB, visible=True):
    t0 = datetime.fromisoformat(start)
    rows, sigs = [], []
    for k, look in enumerate(looks):
        t = t0 + timedelta(seconds=k * step_s)
        cid = f"CAP-S01-{t:%Y%m%d-%H%M%S}"
        rows.append(
            {
                "capture_id": cid,
                "capture_timestamp": t.isoformat(),
                "display_visible": visible,
                "bucket": bucket,
                "boxes": boxes or [],
                "path": f"{t:%Y-%m-%d}/{cid}.jpg",
            }
        )
        sigs.append(look)
    return rows, sigs


def write_day(root, start, n, boxes, visible=True):
    """n frames of one look on disk under root/<day>/, and their manifest rows."""
    rows, _ = rows_of(start, [None] * n, boxes=boxes, visible=visible)
    for row in rows:
        path = root / row["path"]
        path.parent.mkdir(parents=True, exist_ok=True)
        assert cv2.imwrite(str(path), IMG)
    return rows


def write_manifest(root, rows):
    (root / "manifest.jsonl").write_text("\n".join(json.dumps(r) for r in rows) + "\n", encoding="utf-8")


def run_cli(root, out, region="0,0,64,48", today="2026-12-02"):
    (root / "truth.json").write_text("{}", encoding="utf-8")
    argv = ["--frames", str(root), "--region", region, "--truth", str(root / "truth.json"), "--out", str(out)]
    return main([*argv, "--today", today])


def test_ids_carry_the_day_and_count_from_one():
    rows, sigs = rows_of("2026-11-30T10:00:00+07:00", [A] * 3 + [B] * 3)
    segs = segment_day(rows, sigs, "20261130", set())
    assert [s["id"] for s in segs] == ["seg-20261130-001", "seg-20261130-002"]


def test_a_truth_keyframe_becomes_the_segment_keyframe():
    rows, sigs = rows_of("2026-11-30T10:00:00+07:00", [A] * 4)
    truth = {rows[3]["capture_id"], rows[2]["capture_id"]}
    (seg,) = segment_day(rows, sigs, "20261130", truth)
    assert seg["keyframe"] == rows[2]["capture_id"]  # the earliest key
    assert seg["members"] == [r["capture_id"] for r in rows]  # members stay as split made them


def test_a_day_already_written_is_never_split_again(tmp_path):
    out = tmp_path / "out"
    rows = write_day(tmp_path, "2026-11-30T10:00:00+07:00", 4, [box(10)])
    write_manifest(tmp_path, rows)
    run_cli(tmp_path, out)
    first = (out / "20261130.json").read_bytes()
    assert json.loads(first)[0]["id"] == "seg-20261130-001"
    early = write_day(tmp_path, "2026-11-30T09:00:00+07:00", 1, [box(10)])
    write_manifest(tmp_path, early + rows)
    run_cli(tmp_path, out)
    assert (out / "20261130.json").read_bytes() == first


def test_today_is_not_finished(tmp_path):
    out = tmp_path / "out"
    write_manifest(tmp_path, write_day(tmp_path, "2026-12-02T10:00:00+07:00", 4, [box(10)]))
    with pytest.raises(SystemExit) as stop:
        run_cli(tmp_path, out)
    assert stop.value.code == 5
    assert not (out / "20261202.json").exists()


def test_inside_share_counts_only_sure_slide_boxes_of_the_live_release():
    boxes = [
        box(900),  # counts, inside
        box(200),  # counts, outside
        box(900, conf=0.5),  # not sure
        box(200, sku="TMP-MLK-1"),  # not a Slide box
        {"sku_id": None, "conf": 0.9, "box": [1, 1, 2, 2]},  # no sku
    ]
    live, _ = rows_of("2026-11-30T10:00:00+07:00", [A], boxes=boxes)
    other, _ = rows_of("2026-11-30T11:00:00+07:00", [A], boxes=[box(900)] * 3, bucket="other-bucket")
    assert inside_share(live + other, REGION) == pytest.approx(0.5)
    assert inside_share(other, REGION) is None
    assert inside_share([], REGION) is None


def test_a_day_whose_display_left_the_region_is_not_usable(tmp_path):
    out = tmp_path / "out"
    moved = [box(130, conf=0.95, w=400)]  # the cabinet moved on 28/11: x 130-530, outside the region
    write_manifest(tmp_path, write_day(tmp_path, "2026-11-30T10:00:00+07:00", 4, moved))
    with pytest.raises(SystemExit):
        run_cli(tmp_path, out, region="0,0,40,30")
    days = json.loads((out / "days.json").read_text(encoding="utf-8"))
    assert days["20261130"] == {"inside_share": 0.0, "usable": False}


def test_load_all_leaves_out_unusable_days(tmp_path):
    for day, start in (("20261129", "2026-11-29T10:00:00+07:00"), ("20261130", "2026-11-30T10:00:00+07:00")):
        rows, sigs = rows_of(start, [A] * 3)
        (tmp_path / f"{day}.json").write_text(json.dumps(segment_day(rows, sigs, day, set())), encoding="utf-8")
    days = {"20261129": {"inside_share": 1.0, "usable": True}, "20261130": {"inside_share": 0.1, "usable": False}}
    (tmp_path / "days.json").write_text(json.dumps(days), encoding="utf-8")
    assert [s["id"] for s in load_all(tmp_path)] == ["seg-20261129-001"]
    assert [s["id"] for s in load_all(tmp_path, usable_only=False)] == ["seg-20261129-001", "seg-20261130-001"]


def test_no_usable_day_stops_with_exit_5(tmp_path, capsys):
    out = tmp_path / "out"
    moved = [box(130, conf=0.95, w=400)]  # the cabinet moved on 28/11: x 130-530, outside the region
    write_manifest(tmp_path, write_day(tmp_path, "2026-11-30T10:00:00+07:00", 4, moved))
    with pytest.raises(SystemExit) as stop:
        run_cli(tmp_path, out, region="0,0,40,30")
    assert stop.value.code == 5
    assert "no usable day" in capsys.readouterr().out
    assert json.loads((out / "all.json").read_text(encoding="utf-8")) == []


def test_a_finished_usable_day_exits_zero_and_writes_all(tmp_path):
    out = tmp_path / "out"
    write_manifest(tmp_path, write_day(tmp_path, "2026-11-30T10:00:00+07:00", 4, [box(10)]))
    assert run_cli(tmp_path, out) is None  # main returned, no SystemExit
    assert [s["id"] for s in json.loads((out / "all.json").read_text(encoding="utf-8"))] == ["seg-20261130-001"]


def test_a_night_only_day_has_negative_segments_and_stops_with_exit_5(tmp_path):
    out = tmp_path / "out"
    write_manifest(tmp_path, write_day(tmp_path, "2026-11-30T23:00:00+07:00", 4, [], visible=False))
    with pytest.raises(SystemExit) as stop:
        run_cli(tmp_path, out)
    assert stop.value.code == 5
    (seg,) = json.loads((out / "20261130.json").read_text(encoding="utf-8"))
    assert seg["kind"] == "negative"


def test_a_day_with_a_held_out_window_keeps_those_frames_held_out():
    rows, sigs = rows_of("2026-11-23T17:57:00+07:00", [A] * 7)  # 17:57-18:03; the window opens at 18:00
    before, inside = segment_day(rows, sigs, "20261123", set())
    assert (before["split"], inside["split"]) == ("train", "holdout")
    assert set(before["members"]).isdisjoint(inside["members"])


def _unlink(root, rows):
    for row in rows:
        (root / row["path"]).unlink()


def test_a_day_with_one_unreadable_frame_of_twenty_is_written_and_counted(tmp_path, capsys):
    out = tmp_path / "out"
    rows = write_day(tmp_path, "2026-11-30T10:00:00+07:00", 20, [box(10)])
    write_manifest(tmp_path, rows)
    _unlink(tmp_path, rows[-1:])
    run_cli(tmp_path, out)
    assert "20261130: 1 of 20 frames unreadable" in capsys.readouterr().out
    (seg,) = json.loads((out / "20261130.json").read_text(encoding="utf-8"))
    assert len(seg["members"]) == 19


def test_a_day_with_five_unreadable_frames_of_twenty_waits_for_a_later_run(tmp_path, capsys):
    out = tmp_path / "out"
    rows = write_day(tmp_path, "2026-11-30T10:00:00+07:00", 20, [box(10)])
    write_manifest(tmp_path, rows)
    _unlink(tmp_path, rows[:5])
    with pytest.raises(SystemExit):
        run_cli(tmp_path, out)
    assert "20261130: 5 of 20 frames unreadable" in capsys.readouterr().out
    assert not (out / "20261130.json").exists()
    assert "20261130" not in json.loads((out / "days.json").read_text(encoding="utf-8"))
    write_day(tmp_path, "2026-11-30T10:00:00+07:00", 5, [box(10)])  # the frames arrive
    run_cli(tmp_path, out)
    (seg,) = json.loads((out / "20261130.json").read_text(encoding="utf-8"))
    assert len(seg["members"]) == 20


def test_a_day_with_no_readable_frame_is_not_written(tmp_path):
    out = tmp_path / "out"
    rows = write_day(tmp_path, "2026-11-30T10:00:00+07:00", 4, [box(10)])
    write_manifest(tmp_path, rows)
    _unlink(tmp_path, rows)
    with pytest.raises(SystemExit):
        run_cli(tmp_path, out)
    assert not (out / "20261130.json").exists()
