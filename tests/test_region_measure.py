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


class _FakeTable:
    def __init__(self, items):
        self.items = items

    def query(self, **_):
        return {"Items": self.items}


def _item(visible, x):
    det = [{"sku_id": "S", "conf": 0.9, "box": [x, 100, 50, 50]}]
    item = {"capture_id": "c", "detections_json": json.dumps(det)}
    if visible is not None:
        item["display_visible"] = visible
    return item


def test_captures_with_the_display_not_visible_are_left_out():
    from datetime import date

    from training.store_view.region_measure import read_boxes

    table = _FakeTable([_item(False, 130), _item(True, 900), _item(None, 1000)])
    boxes = read_boxes(table, "CAM-S01-A", date(2026, 11, 26), date(2026, 11, 29))
    assert [b[0] for b in boxes] == [900.0, 1000.0]


def test_a_region_wider_than_one_window_is_refused():
    from training.store_view.region_measure import fits_window, union_region

    assert fits_window(union_region((900, 100, 1300, 600), (880, 120, 1520, 720)))
    assert not fits_window(union_region((133, 114, 1369, 633), (880, 120, 1520, 720)))


def test_boxes_without_a_sku_are_not_counted():
    from datetime import date

    from training.store_view.region_measure import read_boxes

    def det(**kw):
        return {"conf": 0.9, "box": [500, 100, 50, 50], **kw}

    dets = [det(), det(sku_id=None), det(sku_id=""), det(sku_id="TMP-MLK-1"), det(sku_id="S")]
    table = _FakeTable([{"capture_id": "c", "detections_json": json.dumps(dets)}])
    assert len(read_boxes(table, "CAM-S01-A", date(2026, 11, 26), date(2026, 11, 29))) == 1


class _FakeScan:
    # The camera and the done status are filtered by DynamoDB (FilterExpression); the rest is read here.
    def __init__(self, items):
        self.items = items

    def scan(self, **_):
        return {"Items": self.items}


def _audit(audit_id, ts, x, visible=None):
    item = {
        "audit_id": audit_id,
        "capture_timestamp": ts,
        "missed_json": json.dumps([{"sku_id": None, "x": x, "y": 5}]),
    }
    if visible is not None:
        item["display_visible"] = visible
    return item


def test_points_come_only_from_trn_and_aud_audits_on_the_days_with_the_display_in_view():
    from datetime import date

    from training.store_view.region_measure import read_points

    table = _FakeScan(
        [
            _audit("TRN-1", "2026-11-26T10:00:00+07:00", 1),
            _audit("AUD-1", "2026-11-29T23:00:00+07:00", 2),
            _audit("TRN-2", "2026-11-27T10:00:00+07:00", 3, visible=True),
            _audit("TRN-3", "2026-11-28T10:00:00+07:00", 4, visible=False),
            _audit("REV-1", "2026-11-28T10:00:00+07:00", 5),
            _audit("CMP-1", "2026-11-28T10:00:00+07:00", 6),
            _audit("TRN-4", "2026-11-25T23:59:59+07:00", 7),
            _audit("TRN-5", "2026-11-30T00:00:00+07:00", 8),
        ]
    )
    points = read_points(table, "CAM-S01-A", date(2026, 11, 26), date(2026, 11, 29))
    assert sorted(p[0] for p in points) == [1.0, 2.0, 3.0]
