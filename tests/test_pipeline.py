import json
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from milk.cvoutput import Detection
from milk.pipeline import CombinedPipeline, NullPipeline, apart, load_pipeline, merge
from milk.slide_adapter import off_top_edge, product_names, to_detections, top_edge_px


def det(sku, box, conf=0.9):
    return Detection(sku, sku, conf, box)


def test_merge_drops_a_milk_box_lying_on_a_slide_can():
    milk = [det(None, (100, 100, 60, 150)), det("TMP-MLK-TH-01", (400, 100, 40, 80))]
    slide = [det("hot160", (104, 96, 62, 160))]
    out = merge(milk, slide)
    assert [d.sku_id for d in out] == ["TMP-MLK-TH-01", "hot160"]


def test_merge_keeps_boxes_that_only_touch():
    milk = [det("TMP-MLK-VNM-01", (100, 100, 50, 100))]
    slide = [det("cheese145", (140, 100, 50, 100))]  # 10 of 50 px wide shared: 20% of the smaller box
    assert len(merge(milk, slide)) == 2


def test_merge_judges_by_the_smaller_box():
    # a lid box (small) inside a carton box (large): most of the lid is covered, so they are one object
    milk = [det(None, (100, 100, 80, 200))]
    slide = [det("sourcream150", (110, 110, 60, 35))]
    assert [d.sku_id for d in merge(milk, slide)] == ["sourcream150"]


def test_apart_gives_only_the_first_models_boxes_that_lie_on_nothing_of_the_second():
    seen = [det(None, (100, 100, 60, 150)), det(None, (400, 100, 60, 150))]
    named = [det("hot160", (104, 96, 62, 160))]
    assert apart(seen, named) == seen[1:]
    assert apart(seen, []) == seen
    assert merge(seen, named) == seen[1:] + named


class Fixed:
    def __init__(self, name, dets, device="cuda"):
        self.name, self._dets, self.device = name, dets, device

    def detect(self, image):
        return list(self._dets)


def test_combined_pipeline_names_and_merges_in_order():
    p = CombinedPipeline(
        [Fixed("long", [det(None, (0, 0, 50, 100))]), Fixed("slide", [det("hot160", (2, 2, 50, 100))])]
    )
    assert p.name == "long+slide"
    assert p.device == "cuda"
    assert [d.sku_id for d in p.detect(None)] == ["hot160"]


def test_load_pipeline_parts():
    assert isinstance(load_pipeline("null", ""), NullPipeline)
    both = load_pipeline("null + null", "")
    assert isinstance(both, CombinedPipeline) and both.name == "null+null"
    with pytest.raises(ValueError):
        load_pipeline("milk", "")


def test_to_detections_turns_corners_into_width_and_height():
    names = {0: "original145", 3: "hot160"}
    out = to_detections([3.0], [0.87], [[10.0, 20.0, 70.0, 180.0]], names, {"hot160": "Slide Hot & Spicy 160g"})
    assert out == [Detection("hot160", "Slide Hot & Spicy 160g", 0.87, (10.0, 20.0, 60.0, 160.0))]


def test_to_detections_keeps_one_box_for_a_can_found_as_two_flavours():
    # store frame 23/11 12:57:45: one can came back as hot160 and as original145 on the same box
    names = {0: "original145", 3: "hot160"}
    out = to_detections([3.0, 0.0], [0.61, 0.87], [[947, 326, 1021, 492], [947, 326, 1021, 491]], names, {})
    assert out == [Detection("original145", "original145", 0.87, (947.0, 326.0, 74.0, 165.0))]


def test_to_detections_keeps_one_box_for_a_can_found_twice():
    # store frame 23/11 12:56:54: one lid came back twice as cheese145, one pixel apart
    names = {2: "cheese145"}
    out = to_detections([2.0, 2.0], [0.80, 0.85], [[957, 210, 1026, 256], [957, 210, 1026, 257]], names, {})
    assert out == [Detection("cheese145", "cheese145", 0.85, (957.0, 210.0, 69.0, 47.0))]


def test_to_detections_keeps_neighbouring_cans():
    # two cans side by side: 20 of 60 px wide shared, IoU 0.2, as close as neighbours got on 23/11
    names = {1: "sourcream150"}
    out = to_detections([1.0, 1.0], [0.9, 0.8], [[100, 100, 160, 250], [140, 100, 200, 250]], names, {})
    assert [d.box for d in out] == [(100.0, 100.0, 60.0, 150.0), (140.0, 100.0, 60.0, 150.0)]


def test_off_top_edge_drops_the_boxes_that_touch_the_top_of_the_image():
    # R1 on the closed stall, 08/12 night: boxes 89-230 px wide whose top is the first row of the frame
    dets = [
        det("hot160", (500.0, 0.0, 200.0, 90.0)),
        det("original145", (900.0, 300.0, 70.0, 100.0)),
        det("bbq150", (100.0, 1.6, 100.0, 60.0)),
        det("cheese145", (300.0, 2.0, 90.0, 50.0)),  # on the limit: dropped
        det("cheese145", (700.0, 2.4, 90.0, 50.0)),  # just under it: kept
        det("sourcream150", (1200.0, 113.0, 68.0, 100.0)),  # the first row of the display
    ]
    out = off_top_edge(dets, 2.0)
    assert [d.box[0] for d in out] == [900.0, 700.0, 1200.0]


def test_off_top_edge_of_zero_drops_nothing():
    dets = [det("hot160", (500.0, 0.0, 200.0, 90.0)), det("original145", (900.0, 300.0, 70.0, 100.0))]
    assert off_top_edge(dets, 0.0) == dets


def test_top_edge_setting_is_a_number_of_pixels_and_off_when_left_out():
    assert top_edge_px(None) == 0.0
    assert top_edge_px("") == 0.0
    assert top_edge_px(" ") == 0.0
    assert top_edge_px("0") == 0.0
    assert top_edge_px("-0") == 0.0
    assert top_edge_px(" 2 ") == 2.0
    assert top_edge_px("2.5") == 2.5
    assert top_edge_px("32") == 32.0
    # a large number would take the cans of the display too (its first row starts at y = 113)
    for bad in ("-1", "nan", "inf", "infinity", "1e309", "two", "2px", "33", "200", "99999"):
        with pytest.raises(ValueError, match="MILK_SLIDE_TOP_EDGE"):
            top_edge_px(bad)


class _Column:
    def __init__(self, rows):
        self._rows = rows

    def tolist(self):
        return self._rows


class _FakeYolo:
    """Stands in for ultralytics.YOLO: a box on the top edge of the image, the same object once more a little
    lower and less sure (the duplicate step drops it in favour of the first), and one can lower down."""

    names = {0: "original145", 3: "hot160"}

    def __init__(self, weights):
        self.weights = weights

    def predict(self, image, **settings):
        boxes = SimpleNamespace(
            cls=_Column([3.0, 3.0, 0.0]),
            conf=_Column([0.9, 0.6, 0.8]),
            xyxy=_Column([[500.0, 0.0, 700.0, 90.0], [500.0, 3.0, 700.0, 90.0], [900.0, 300.0, 970.0, 400.0]]),
        )
        return [SimpleNamespace(boxes=boxes)]


def _slide_pipeline(monkeypatch, tmp_path, **settings):
    from milk.slide_adapter import SlidePipeline

    monkeypatch.setitem(sys.modules, "ultralytics", SimpleNamespace(YOLO=_FakeYolo))
    weights = tmp_path / "slide.pt"
    weights.write_bytes(b"")
    return SlidePipeline(env={"MILK_SLIDE_WEIGHTS": str(weights), "MILK_DEVICE": "cpu", **settings})


def test_slide_pipeline_reads_every_box_when_the_release_names_no_top_edge(monkeypatch, tmp_path):
    found = _slide_pipeline(monkeypatch, tmp_path).detect(None)
    assert [d.sku_id for d in found] == ["hot160", "original145"]


def test_slide_pipeline_drops_top_edge_boxes_when_the_release_asks(monkeypatch, tmp_path):
    # the rule works on the boxes left by the duplicate step, as it was measured: the less sure copy of the
    # top-edge object (top at 3 px) must not come back once the surer one is dropped
    found = _slide_pipeline(monkeypatch, tmp_path, MILK_SLIDE_TOP_EDGE="2").detect(None)
    assert [(d.sku_id, d.box) for d in found] == [("original145", (900.0, 300.0, 70.0, 100.0))]


def test_slide_pipeline_reads_the_top_edge_of_the_live_release_from_the_process_environment(monkeypatch, tmp_path):
    from milk.slide_adapter import SlidePipeline

    monkeypatch.setitem(sys.modules, "ultralytics", SimpleNamespace(YOLO=_FakeYolo))
    weights = tmp_path / "slide.pt"
    weights.write_bytes(b"")
    monkeypatch.setenv("MILK_SLIDE_WEIGHTS", str(weights))
    monkeypatch.setenv("MILK_DEVICE", "cpu")
    monkeypatch.delenv("MILK_SLIDE_TOP_EDGE", raising=False)
    assert [d.sku_id for d in SlidePipeline().detect(None)] == ["hot160", "original145"]
    monkeypatch.setenv("MILK_SLIDE_TOP_EDGE", "2")
    assert [d.sku_id for d in SlidePipeline().detect(None)] == ["original145"]


def test_slide_pipeline_refuses_a_top_edge_that_is_not_a_number(monkeypatch, tmp_path):
    with pytest.raises(ValueError, match="MILK_SLIDE_TOP_EDGE"):
        _slide_pipeline(monkeypatch, tmp_path, MILK_SLIDE_TOP_EDGE="top")


def test_slide_pipeline_refuses_a_mistyped_finder(monkeypatch, tmp_path):
    # the worker starts the finder of the live release only: without this check a candidate would hide the mistake
    assert _slide_pipeline(monkeypatch, tmp_path, MILK_SLIDE_FINDER="sam3")
    with pytest.raises(ValueError, match="MILK_SLIDE_FINDER"):
        _slide_pipeline(monkeypatch, tmp_path, MILK_SLIDE_FINDER="sam-3")


def test_slide_pipeline_refuses_a_wrong_top_edge_before_it_loads_the_weights(monkeypatch, tmp_path):
    loaded = []

    class Counted(_FakeYolo):
        def __init__(self, weights):
            loaded.append(weights)

    from milk.slide_adapter import SlidePipeline

    monkeypatch.setitem(sys.modules, "ultralytics", SimpleNamespace(YOLO=Counted))
    weights = tmp_path / "slide.pt"
    weights.write_bytes(b"")
    with pytest.raises(ValueError):
        SlidePipeline(env={"MILK_SLIDE_WEIGHTS": str(weights), "MILK_DEVICE": "cpu", "MILK_SLIDE_TOP_EDGE": "200"})
    assert loaded == []


def test_every_slide_class_has_a_product_name():
    product = product_names()
    for label in ("original145", "sourcream150", "cheese145", "hot160"):
        assert product[label].startswith("Slide ")


def test_skus_json_ids_are_unique():
    skus = json.loads((Path(__file__).resolve().parents[1] / "server" / "milk" / "skus.json").read_text("utf-8"))
    ids = [s["id"] for s in skus]
    assert len(ids) == len(set(ids))


def test_load_pipeline_passes_the_mapping(monkeypatch):
    from milk import pipeline

    seen = {}

    def one(kind, models_dir, env=None):
        seen[kind] = env
        return NullPipeline()

    monkeypatch.setattr(pipeline, "_one", one)
    pipeline.load_pipeline("long+slide", "", env={"MILK_LONG_TILE": "1280"})
    assert seen == {"long": {"MILK_LONG_TILE": "1280"}, "slide": {"MILK_LONG_TILE": "1280"}}
    pipeline.load_pipeline("long", "")
    assert seen["long"] is None


def test_one_hands_the_mapping_to_each_adapter(monkeypatch):
    from milk import long_adapter, pipeline, slide_adapter

    got = {}

    class Fake:
        name = "fake"

        def __init__(self, models_dir="", env=None):
            got[type(self).__name__] = env

    monkeypatch.setattr(long_adapter, "LongPipeline", type("Long", (Fake,), {}))
    monkeypatch.setattr(slide_adapter, "SlidePipeline", type("Slide", (Fake,), {}))
    env = {"MILK_LONG_TILE": "1280"}
    pipeline._one("long", "", env)
    pipeline._one("slide", "", env)
    assert got == {"Long": env, "Slide": env}
