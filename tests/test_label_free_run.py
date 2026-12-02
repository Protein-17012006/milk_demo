import dataclasses
import json

import cv2
import numpy as np
from test_auto_label_run import CAN1, CAN2, two_tone_scene

from training.store_view.label_free import BoxRead, LabelFreeSettings
from training.store_view.label_free_run import day_frames, main, parallel_result, read_frame
from training.store_view.slide_gallery import Gallery, colour

SLIDE = frozenset({"cheese145", "hot160", "original145", "sourcream150"})


def _gallery():
    """30 crops of CAN1 labelled cheese145, cut on two days; the far threshold is high, so CAN2's colours are far."""
    feat = colour(two_tone_scene()[10:50, 10:30])
    sources = [f"CAP-S-{('20261124', '20261125')[i % 2]}-08{i:04d}" for i in range(30)]
    return Gallery(np.stack([feat] * 30), np.array(["cheese145"] * 30), np.array(sources), "x", None, None, 0.95)


G = _gallery()


def row(cid, ts, visible=True, boxes=((CAN1, "cheese145"),)):
    return {
        "capture_id": cid,
        "capture_timestamp": ts,
        "display_visible": visible,
        "path": f"{ts[:10]}/{cid}.jpg",
        "boxes": [{"box": list(b), "sku_id": s} for b, s in boxes],
    }


def capture(cid, ts, version="v2", visible=True, live=((CAN1, "cheese145"),), new=((CAN1, "cheese145"),)):
    def dets(boxes):
        return json.dumps([{"box": list(b), "sku_id": s} for b, s in boxes])

    return {
        "capture_id": cid,
        "capture_timestamp": ts,
        "display_visible": visible,
        "candidate_version": version,
        "detections_json": dets(live),
        "candidate_detections_json": dets(new),
    }


def test_read_frame_reads_each_slide_box_with_the_gallery():
    reads = read_frame(
        two_tone_scene(),
        [(CAN1, "cheese145"), (CAN2, "original145"), (CAN1, "TMP-MLK-TH-00"), ((0, 0, 2, 2), "cheese145")],
        G,
        SLIDE,
        "live",
        "F1",
    )
    assert len(reads) == 2  # the TH box and the 2-pixel box are left out
    assert reads[0] == BoxRead("live", "F1", "cheese145", "cheese145", False)
    assert (reads[1].sku, reads[1].far) == ("original145", True)


def _ids(found):
    return [r["capture_id"] for r in found]


def test_day_frames_take_the_days_daytime_frames_on_disk():
    rows = [
        row("C1", "2026-12-01T08:00:00+07:00"),
        row("C2", "2026-12-01T09:00:00+07:00", visible=False),
        row("C3", "2026-12-01T10:00:00+07:00"),
        row("C4", "2026-12-02T09:00:00+07:00"),
        row("C5", "2026-11-30T23:30:00+00:00"),  # 06:30 on 01/12 in ICT
    ]
    assert _ids(day_frames(rows, "2026-12-01", 10, {"C1", "C2", "C3", "C4", "C5"})) == ["C5", "C1", "C3"]
    assert _ids(day_frames(rows, "2026-12-01", 10, {"C1"})) == ["C1"]
    assert _ids(day_frames(rows, "2026-12-01", 2, {"C1", "C3", "C5"})) == ["C5", "C3"]  # evenly spread down to n


def test_parallel_result_reads_the_window_with_both_releases():
    started = "2026-12-10T22:00:00+07:00"
    caps = [
        capture("C1", "2026-12-11T09:00:00+07:00"),
        capture("C2", "2026-12-12T09:00:00+07:00", live=[(CAN1, "original145")]),
        capture("C0", "2026-12-10T21:00:00+07:00"),
        capture("C9", "2026-12-14T09:00:00+07:00"),
        capture("C3", "2026-12-12T10:00:00+07:00", version="v1x"),
        capture("C4", "2026-12-12T11:00:00+07:00", visible=False),
    ]
    s, load = LabelFreeSettings(min_read_boxes=1), lambda cid: two_tone_scene()
    r = parallel_result(caps, load, G, SLIDE, "v2", started, 3, s)
    assert (r["frames"], r["where"]) == (2, "2026-12-10 to 2026-12-13")
    assert (r["live"]["agree_share"], r["new"]["agree_share"], r["passed"]) == (0.5, 1.0, True)
    assert r["version"] == "v2" and r["failures"] == []
    r = parallel_result(caps, load, dataclasses.replace(G, far_threshold=1.01), SLIDE, "v2", started, 3, s)
    assert r["failures"] == [
        "possible new product: 100% of Slide boxes on 2026-12-10 to 2026-12-13 match no known flavour (limit 10%)"
    ]
    assert r["passed"] is False


def test_parallel_result_takes_the_settings_frames_a_day_and_skips_unreadable_frames():
    caps = [capture(f"C{h}", f"2026-12-11T{h:02d}:00:00+07:00") for h in range(8, 13)]
    caps.append(capture("C20", "2026-12-12T09:00:00+07:00"))
    started = "2026-12-10T22:00:00+07:00"
    s = LabelFreeSettings(min_read_boxes=1, frames=2)
    r = parallel_result(caps, lambda cid: two_tone_scene(), G, SLIDE, "v2", started, 3, s)
    assert r["frames"] == 3  # two of the five on 11/12, the one on 12/12
    r = parallel_result(caps, lambda cid: None, G, SLIDE, "v2", started, 3, s)
    assert r["frames"] == 0 and r["passed"] is False


def _write_frames(tmp_path, rows, missing=()):
    frames = tmp_path / "frames"
    frames.mkdir(exist_ok=True)
    for r in rows:
        if r["capture_id"] not in missing:
            (frames / r["path"][:10]).mkdir(parents=True, exist_ok=True)
            cv2.imwrite(str(frames / r["path"]), two_tone_scene())
    (frames / "manifest.jsonl").write_text("\n".join(json.dumps(r) for r in rows) + "\n")
    return frames


def _config(tmp_path):
    group = {"region": [0, 0, 200, 200], "classes": sorted(SLIDE), "prompts": {"source": "truth", "keyframes": []}}
    (tmp_path / "c.json").write_text(json.dumps({"camera": "CAM-S01-A", "groups": {"slide": group}}))
    return tmp_path / "c.json"


def _days_args(tmp_path, frames, first, last, out):
    return [
        *("days", "--frames", str(frames), "--gallery", str(tmp_path / "g.npz")),
        *("--config", str(_config(tmp_path)), "--first", first, "--last", last, "--out", str(out)),
    ]


def test_days_command_measures_each_day_with_a_gallery_without_that_day(tmp_path, capsys):
    rows = [
        row("CAP-S-20261124-080000", "2026-11-24T08:00:00+07:00"),
        row("CAP-S-20261124-090000", "2026-11-24T09:00:00+07:00"),
        row("CAP-S-20261125-090000", "2026-11-25T09:00:00+07:00", visible=False),
    ]
    frames = _write_frames(tmp_path, rows)
    only_24 = dataclasses.replace(G, sources=np.array([f"CAP-S-20261124-08{i:04d}" for i in range(30)]))
    only_24.save(tmp_path / "g.npz")
    out = tmp_path / "days.json"
    main(_days_args(tmp_path, frames, "2026-11-24", "2026-11-25", out))
    data = json.loads(out.read_text())
    assert data["2026-11-24"]["live"]["boxes"] == 2 and data["2026-11-24"]["live"]["read"] == 0  # its own day left out
    assert data["2026-11-24"]["frames"] == 2
    assert data["2026-11-25"]["frames"] == 0
    assert data["2026-11-25"]["failures"] == [
        "cannot measure 2026-11-25: the gallery names 0 Slide boxes of the live version (needs 100)"
    ]
    printed = capsys.readouterr().out
    assert "2026-11-24" in printed and "2026-11-25" in printed
    assert not list(tmp_path.glob("*.tmp"))


def test_days_command_leaves_out_frames_that_are_not_on_disk(tmp_path):
    rows = [
        row("CAP-S-20261124-080000", "2026-11-24T08:00:00+07:00"),
        row("CAP-S-20261124-090000", "2026-11-24T09:00:00+07:00"),
    ]
    frames = _write_frames(tmp_path, rows, missing={"CAP-S-20261124-090000"})
    G.save(tmp_path / "g.npz")
    out = tmp_path / "days.json"
    main(_days_args(tmp_path, frames, "2026-11-24", "2026-11-24", out))
    assert json.loads(out.read_text())["2026-11-24"]["frames"] == 1


def test_parallel_command_writes_its_result(tmp_path):
    caps = [
        capture("CAP-S-20261211-090000", "2026-12-11T09:00:00+07:00"),
        capture("CAP-S-20261212-090000", "2026-12-12T09:00:00+07:00", live=[(CAN1, "original145")]),
    ]
    frames = _write_frames(tmp_path, [row(c["capture_id"], c["capture_timestamp"]) for c in caps])
    (tmp_path / "captures.json").write_text(json.dumps(caps))
    G.save(tmp_path / "g.npz")
    out = tmp_path / "parallel.json"
    main(
        [
            *("parallel", "--captures", str(tmp_path / "captures.json"), "--frames", str(frames)),
            *("--gallery", str(tmp_path / "g.npz"), "--config", str(_config(tmp_path)), "--candidate", "v2"),
            *("--started-at", "2026-12-10T22:00:00+07:00", "--days", "3", "--out", str(out)),
            *("--settings", json.dumps({"label_free": {"min_read_boxes": 1}})),
        ]
    )
    data = json.loads(out.read_text())
    assert (data["version"], data["frames"], data["passed"], data["failures"]) == ("v2", 2, True, [])
    assert data["where"] == "2026-12-10 to 2026-12-13"
    assert (data["live"]["agree_share"], data["new"]["agree_share"]) == (0.5, 1.0)
    assert not list(tmp_path.glob("*.tmp"))
