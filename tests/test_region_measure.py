import json
from pathlib import Path

from training.store_view.region_measure import region_from

CONFIG = Path(__file__).resolve().parents[1] / "training" / "store_view" / "cameras" / "CAM-S01-A.json"


def test_region_covers_boxes_and_points_with_a_margin():
    boxes = [(1000.0, 300.0, 100.0, 100.0)] * 50 + [(1200.0, 500.0, 100.0, 100.0)] * 50
    points = [(900.0, 400.0), (1300.0, 650.0)] * 10
    x0, y0, x1, y1 = region_from(points, boxes, margin=40)
    assert (x0, y0, x1, y1) == (900 - 40, 300 - 40, 1300 + 40, 650 + 40)
    assert all(isinstance(v, int) for v in (x0, y0, x1, y1))


def test_region_stays_inside_the_frame():
    boxes = [(5.0, 3.0, 20.0, 20.0), (2500.0, 1400.0, 50.0, 30.0)]
    x0, y0, x1, y1 = region_from([], boxes, margin=40, low=0.0, high=100.0)
    assert (x0, y0, x1, y1) == (0, 0, 2560, 1440)


def test_the_camera_config_has_a_training_block_that_is_off():
    cfg = json.loads(CONFIG.read_text(encoding="utf-8"))
    assert cfg["training"]["enabled"] is False
    slide = cfg["groups"]["slide"]
    assert slide["truth_region"] == [880, 120, 1520, 720]
    r, t = slide["region"], slide["truth_region"]
    assert r[0] <= t[0] and r[1] <= t[1] and r[2] >= t[2] and r[3] >= t[3]
