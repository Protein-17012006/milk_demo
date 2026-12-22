"""The worker's main loop with a candidate release beside the live one, run for a few seconds on a stand-in camera
and a stand-in hub. Real clock, short sampling windows (0.8 s every 2 s)."""

from __future__ import annotations

import json
import time
from dataclasses import replace
from types import SimpleNamespace

import numpy as np
import pytest
from conftest import BUCKET
from test_release import write_release

from milk import candidate, counter, release
from milk.cvoutput import Detection
from milk.stream import Frame


class Finished(Exception):
    """Raised by the stand-ins when the test's time is up: it ends counter.main()."""


class Clock:
    def __init__(self):
        now = time.time()
        # stop half a second before a window opens, at least one whole window from now
        self.stop_at = (now // 2 + 2) * 2 - 0.5

    def over(self) -> bool:
        return time.time() >= self.stop_at


class Camera:
    """Stands in for the stream reader: a new grey frame every 50 ms, each of its own shade."""

    connected, last_error, stream_info = True, None, {}

    def __init__(self, clock):
        self._clock, self._seq = clock, 0

    def start(self):
        pass

    def stop(self):
        pass

    def newer_than(self, seq, timeout):
        if self._clock.over():
            raise Finished
        time.sleep(0.05)
        self._seq += 1
        image = np.full((120, 160, 3), self._seq % 250, np.uint8)
        return Frame(image=image, received_at=time.time(), seq=self._seq)


class Hub:
    def __init__(self, clock):
        self._clock = clock
        self.posts: list[tuple[str, dict]] = []

    def post(self, path, payload):
        if self._clock.over():
            raise Finished
        self.posts.append((path, payload))
        return True

    def of(self, path):
        return [payload for p, payload in self.posts if p == path]


class ShadePipeline:
    """Draws one box whose x is the shade of the frame it was given: two pipelines that saw the same pixels draw the
    same box."""

    def __init__(self, name, fail=False):
        self.name, self.fail, self.device = name, fail, "cpu"

    def detect(self, image):
        if self.fail:
            raise RuntimeError("the candidate broke")
        return [Detection("original145", "Slide Original 145g", 0.9, (int(image[0, 0, 0]), 10, 20, 30))]


def run_worker(tmp_path, monkeypatch, candidate_pipeline, box_looks=False, results_bucket="", live_env=None):
    write_release(tmp_path, "v1", env={"MILK_PIPELINE": "null", **(live_env or {})}, kind="baseline")
    write_release(tmp_path, "v2", env={"MILK_PIPELINE": "null"}, kind="rules", parent="v1")
    release.write_pointer(tmp_path, release.Pointer(live="v1", candidate="v2"))
    settings = {
        "MILK_RELEASES_DIR": str(tmp_path),
        "MILK_PIPELINE": "null",
        "MILK_MODEL_VERSION": "set-by-hand",
        "MILK_SAMPLE_EVERY_S": "2",
        "MILK_SAMPLE_FOR_S": "0.8",
        "MILK_PERSIST_EVERY_S": "0.2",
        "MILK_SMOOTH_WINDOW": "1",
        "MILK_YUNET": str(tmp_path / "no-face-model.onnx"),
        "MILK_PERSON_MODEL": "",
        "MILK_HUB_URL": "http://hub.invalid",
        "MILK_INTERNAL_TOKEN": "token",
        "MILK_RESULTS_BUCKET": results_bucket,
    }
    for key, value in settings.items():
        monkeypatch.setenv(key, value)
    for key in ("MILK_ENV_FILE", "MILK_ROI", "MILK_DISPLAY_ZONE", "MILK_MAX_FPS", "MILK_SAM3_ROOT"):
        monkeypatch.delenv(key, raising=False)
    if box_looks:
        monkeypatch.setenv("MILK_BOX_LOOKS", "1")
    else:
        monkeypatch.delenv("MILK_BOX_LOOKS", raising=False)
    clock = Clock()
    hub = Hub(clock)
    monkeypatch.setattr(counter, "LatestFrameReader", lambda *args, **kwargs: Camera(clock))
    monkeypatch.setattr(counter, "HubClient", lambda *args, **kwargs: hub)
    monkeypatch.setattr(counter, "load_pipeline", lambda kind, models_dir, env=None: ShadePipeline("live"))
    monkeypatch.setattr(candidate, "load_pipeline", lambda kind, models_dir, env=None: candidate_pipeline)
    monkeypatch.setattr(counter, "CANDIDATE_MARGIN_S", 0.2)
    with pytest.raises(Finished):
        counter.main([])
    return hub


def test_the_candidate_reads_the_frames_the_live_release_stored_and_never_the_other_way(tmp_path, monkeypatch):
    hub = run_worker(tmp_path, monkeypatch, ShadePipeline("candidate"))
    stored = [p["record"] for p in hub.of("/internal/persist")]
    read_again = hub.of("/internal/candidate")
    assert len(stored) >= 2
    assert {r["model_version"] for r in stored} == {"v1"}
    assert [c["capture_id"] for c in read_again] == [r["capture_id"] for r in stored]
    assert {c["candidate_version"] for c in read_again} == {"v2"}
    for record, again in zip(stored, read_again, strict=True):
        assert again["detections"][0]["box"] == record["detections"][0]["box"]  # the same pixels
        assert again["capture_timestamp"] == record["capture_timestamp"]
        assert "candidate" not in json.dumps(record)  # nothing of the candidate rides on the live record
    order = [(path, p.get("capture_id") or p.get("record", {}).get("capture_id")) for path, p in hub.posts]
    for again in read_again:
        cid = again["capture_id"]
        assert order.index(("/internal/persist", cid)) < order.index(("/internal/candidate", cid))
    status = json.loads((tmp_path / release.CANDIDATE_STATUS_FILE).read_text(encoding="utf-8"))
    assert (status["candidate"], status["late"], status["errors"], status["stopped"]) == ("v2", 0, 0, None)
    assert status["windows"] >= 1
    started = release.read_worker_status(tmp_path)
    assert (started["live"], started["candidate"]) == ("v1", "v2")


def test_with_a_results_bucket_the_captures_go_to_s3_and_nothing_to_the_hub(tmp_path, monkeypatch, aws):
    s3, _ = aws
    hub = run_worker(tmp_path, monkeypatch, ShadePipeline("candidate"), results_bucket=BUCKET)
    assert hub.posts == []
    keys = [o["Key"] for o in s3.list_objects_v2(Bucket=BUCKET).get("Contents", [])]
    live = [k for k in keys if k.endswith(".json") and not k.endswith(".candidate.json")]
    assert len(live) >= 2 and all(k.startswith("results/") for k in live)
    again = [k.replace(".candidate.json", ".json") for k in keys if k.endswith(".candidate.json")]
    assert again == live
    record = json.loads(s3.get_object(Bucket=BUCKET, Key=live[0])["Body"].read())
    assert record["model_version"] == "v1" and record["detections"]


def test_a_candidate_that_breaks_stops_itself_and_the_live_release_goes_on(tmp_path, monkeypatch):
    hub = run_worker(tmp_path, monkeypatch, ShadePipeline("candidate", fail=True))
    stored = [p["record"] for p in hub.of("/internal/persist")]
    assert len(stored) >= 2 and all(r["detections"] for r in stored)
    assert hub.of("/internal/candidate") == []
    status = json.loads((tmp_path / release.CANDIDATE_STATUS_FILE).read_text(encoding="utf-8"))
    assert status["stopped"] == "error: RuntimeError"
    windows = {r["capture_id"][:-2] for r in stored}  # captures of more than one moment: counting went on
    assert len(windows) >= 1


class FakeFinder:
    """Counts two missed cans on every frame, and remembers what it was shown."""

    def __init__(self):
        self.seen = []

    def extra(self, image, detections):
        self.seen.append((image.shape, int(image[0, 0, 0]), [list(d.box) for d in detections]))
        return {"units": 2, "boxes": [[1, 2, 3, 4, 0.9], [5, 6, 7, 8, 0.8]], "ms": 190}


def test_the_missed_cans_ride_on_every_stored_capture_and_change_nothing_else(tmp_path, monkeypatch):
    def stored(sub, finder):
        (tmp_path / sub).mkdir()
        monkeypatch.setattr(counter, "open_finder", lambda raw, zone, root: finder)
        black = SimpleNamespace(blur=lambda image: (np.zeros_like(image), 1))
        monkeypatch.setattr(counter, "load_blurrer", lambda *args: black)
        hub = run_worker(tmp_path / sub, monkeypatch, ShadePipeline("candidate"))
        return [p["record"] for p in hub.of("/internal/persist")]

    finder = FakeFinder()
    off, on = stored("off", None), stored("on", finder)
    assert off and on
    assert not any("extra_cans" in r for r in off)
    assert all(set(r) - set(o) == {"extra_cans"} and set(o) <= set(r) for r, o in zip(on, off, strict=False))
    assert all(r["extra_cans"]["units"] == 2 for r in on)
    for record, (shape, shade, boxes) in zip(on, finder.seen, strict=True):
        assert shape == (120, 160, 3)
        assert boxes == [d["box"] for d in record["detections"]]
        assert shade == boxes[0][0] != 0  # the frame as the model read it, before any blur
        assert record["units_found"] == 1 and record["counts"] == {"original145": 1}
        assert [r["unit_count"] for r in record["rows"]] == [1] and record["flagged_rows"] == 0


def test_the_finder_gets_the_whole_frame_in_frame_pixels_and_starts_when_the_worker_is_up(tmp_path, monkeypatch):
    finder, asked = FakeFinder(), []

    def open_finder(raw, zone, root):
        asked.append((raw, zone, root, release.read_worker_status(tmp_path) is not None))
        return finder

    real = counter.config.load

    def load(env_file):
        return replace(
            real(env_file), roi=(0.25, 0.5, 0.5, 0.5), display_zone=(0.1, 0.1, 0.8, 0.8), sam3_root="D:/sam3"
        )

    monkeypatch.setattr(counter, "open_finder", open_finder)
    monkeypatch.setattr(counter.config, "load", load)
    hub = run_worker(tmp_path, monkeypatch, ShadePipeline("candidate"), live_env={"MILK_SLIDE_FINDER": "sam3"})
    assert asked == [("sam3", (0.1, 0.1, 0.8, 0.8), "D:/sam3", True)]
    stored = [p["record"] for p in hub.of("/internal/persist")]
    assert stored and len(finder.seen) == len(stored)
    for record, (shape, shade, boxes) in zip(stored, finder.seen, strict=True):
        assert shape == (120, 160, 3)  # the region the models read is 80 x 60, from 40, 60
        assert boxes == [[shade + 40, 70, 20, 30]] == [d["box"] for d in record["detections"]]


@pytest.mark.parametrize(("zone", "missing"), [(None, "MILK_DISPLAY_ZONE"), ("0.1,0.1,0.8,0.8", "MILK_SAM3_ROOT")])
def test_the_live_release_asks_for_the_finder_and_a_machine_without_it_counts_on(tmp_path, monkeypatch, zone, missing):
    real = counter.config.load

    def load(env_file):
        return replace(real(env_file), display_zone=counter.config._roi(zone))

    monkeypatch.setattr(counter.config, "load", load)
    hub = run_worker(tmp_path, monkeypatch, ShadePipeline("candidate"), live_env={"MILK_SLIDE_FINDER": "sam3"})
    stored = [p["record"] for p in hub.of("/internal/persist")]
    assert stored and all(r["detections"] for r in stored)
    assert {json.dumps(r["extra_cans"]) for r in stored} == {
        json.dumps({"units": None, "why": f"not set up: {missing}"})
    }


def test_a_look_that_cannot_be_computed_costs_the_frame_nothing(tmp_path, monkeypatch):
    def broken(image, detections):
        raise ValueError("no cv2")

    (tmp_path / "off").mkdir()
    (tmp_path / "broken").mkdir()
    off = [
        p["record"]
        for p in run_worker(tmp_path / "off", monkeypatch, ShadePipeline("candidate")).of("/internal/persist")
    ]
    monkeypatch.setattr(counter, "with_looks", broken)
    hub = run_worker(tmp_path / "broken", monkeypatch, ShadePipeline("candidate"), box_looks=True)
    got = [p["record"] for p in hub.of("/internal/persist")]
    assert got and not any("look" in d for r in got for d in r["detections"])
    moment = ("capture_id", "capture_timestamp", "processing_time_ms", "reading_id", "image_filename", "bounding_box")

    def settled(record):
        return (
            [{k: v for k, v in r.items() if k not in moment} for r in record["rows"]],
            record["counts"],
            {k: v for k, v in record["log"].items() if k not in moment},
        )

    assert settled(got[0]) == settled(off[0])


def test_the_switch_puts_a_look_on_every_stored_box_and_changes_nothing_else(tmp_path, monkeypatch):
    def stored(box_looks, sub):
        hub = run_worker(tmp_path / sub, monkeypatch, ShadePipeline("candidate"), box_looks=box_looks)
        return hub, [p["record"] for p in hub.of("/internal/persist")]

    (tmp_path / "off").mkdir()
    (tmp_path / "on").mkdir()
    hub_off, off = stored(False, "off")
    hub_on, on = stored(True, "on")
    assert off and on
    assert not any("look" in d for r in off for d in r["detections"])
    assert not any("look" in d for c in hub_off.of("/internal/candidate") for d in c["detections"])
    for record in on:
        for d in record["detections"]:
            if d["box"][0] < 150:  # a box at least 4 px wide inside the 160 px frame
                assert len(d["look"]) == 192
    assert all(
        len(d["look"]) == 192 for c in hub_on.of("/internal/candidate") for d in c["detections"] if d["box"][0] < 150
    )

    def settled(record):  # what a look must not change: the rows, the counts and the log line, but for their moment
        moment = (
            "capture_id",
            "capture_timestamp",
            "processing_time_ms",
            "reading_id",
            "image_filename",
            "bounding_box",  # where the shade-drawn box stands depends on which frame the run was on
        )
        return (
            [{k: v for k, v in r.items() if k not in moment} for r in record["rows"]],
            record["counts"],
            {k: v for k, v in record["log"].items() if k not in moment},
        )

    assert settled(on[0]) == settled(off[0])
