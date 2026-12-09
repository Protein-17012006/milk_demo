import json

import cv2
import numpy as np

from training.store_view.bench_pick import luma, main, pick


def seg(n, members, kind="day", day="20261204"):
    return {"id": f"seg-{day}-{n:03d}", "kind": kind, "members": members}


IDS = [f"CAP-S01-20261204-1{k}0000" for k in range(5)]


def test_luma_is_the_mean_of_the_region():
    grey = np.zeros((10, 10), np.uint8)
    grey[2:4, 2:6] = 200
    assert luma(grey, (2, 2, 6, 4)) == 200.0 and luma(grey, (0, 0, 10, 10)) == 16.0


def test_one_frame_of_median_brightness_per_episode():
    rows = pick([seg(1, IDS[:3])], dict(zip(IDS, [100.0, 90.0, 80.0, 0, 0], strict=True)), set(), set())
    assert [(r["capture_id"], r["why"]) for r in rows] == [(IDS[1], "median")]
    assert rows[0] == {"capture_id": IDS[1], "episode": "seg-20261204-001", "day": "2026-12-04", "hour": 11,
                       "luma": 90.0, "why": "median", "tags": []}  # fmt: skip


def test_the_darkest_frame_is_added_when_far_darker():
    lumas = dict(zip(IDS, [100.0, 90.0, 50.0, 95.0, 85.0], strict=True))
    rows = pick([seg(1, IDS)], lumas, set(), set())
    assert [(r["capture_id"], r["why"]) for r in rows] == [(IDS[1], "median"), (IDS[2], "dark")]  # 50 < 0.6 x 90
    assert len(pick([seg(1, IDS)], {**lumas, IDS[2]: 60.0}, set(), set())) == 1  # 60 is not below 0.6 x 90


def test_taken_frames_other_kinds_and_unread_frames_are_skipped():
    lumas = dict(zip(IDS, [100.0, 90.0, 80.0, 70.0, 60.0], strict=True))
    assert pick([seg(1, IDS[:3], kind="transient"), seg(2, IDS[:3], kind="negative")], lumas, set(), set()) == []
    rows = pick([seg(1, IDS[:3])], lumas, {IDS[1]}, set())
    assert [r["capture_id"] for r in rows] == [IDS[2]]  # of 80 and 100 the lower median is 80
    assert pick([seg(1, ["CAP-S01-20261204-190000"])], lumas, set(), set()) == []  # no brightness read for it


def test_an_episode_of_a_day_the_display_moved_is_tagged():
    lumas = dict(zip(IDS, [100.0] * 5, strict=True))
    assert pick([seg(1, IDS[:1])], lumas, set(), {"2026-12-04"})[0]["tags"] == ["moved"]


def _args(tmp_path, days):
    return ["--frames", str(tmp_path / "frames"), "--segments", str(tmp_path / "days"), "--region", "0,0,20,20",
            "--days", days, "--out", str(tmp_path / "picks.json")]  # fmt: skip


def test_main_refuses_a_bad_day(tmp_path, capsys):
    assert main(_args(tmp_path, "2026-12-04,2026-12-32")) == 1 and not (tmp_path / "picks.json").exists()
    assert "not a day (YYYY-MM-DD): '2026-12-32'" in capsys.readouterr().out


def test_main_counts_the_frames_it_cannot_read(tmp_path, capsys):
    frames, days = tmp_path / "frames" / "2026-12-04", tmp_path / "days"
    frames.mkdir(parents=True)
    days.mkdir()
    cv2.imwrite(str(frames / f"{IDS[0]}.jpg"), np.full((40, 40, 3), 90, np.uint8))
    (frames / f"{IDS[1]}.jpg").write_bytes(b"not a picture")
    rows = [{"capture_id": c, "path": f"2026-12-04/{c}.jpg"} for c in IDS[:2]]
    (tmp_path / "frames" / "manifest.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")
    (days / "20261204.json").write_text(json.dumps([seg(1, IDS[:2])]), encoding="utf-8")
    assert main(_args(tmp_path, "2026-12-04")) == 0
    assert "unread: 1 frames" in capsys.readouterr().out.splitlines()
    picks = json.loads((tmp_path / "picks.json").read_text(encoding="utf-8"))["picks"]
    assert [p["capture_id"] for p in picks] == [IDS[0]]
