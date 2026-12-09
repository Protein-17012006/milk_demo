import hashlib
import json
import sys
import types

import cv2
import numpy as np
import pytest

from training.store_view.bench_predict import (
    check_frames,
    locate,
    main,
    predict,
    release_weights,
    to_rows,
    train_days_of,
)  # fmt: skip


def rec(cid, file=None, sha=None, day="2026-12-04"):
    return {"capture_id": cid, "day": day, "file": file, "sha256": sha, "complete": True, "units": []}


def write(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    cv2.imwrite(str(path), np.full((8, 8, 3), value, np.uint8))
    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_locate_tries_the_named_file_then_the_day_folder(tmp_path):
    a, b = tmp_path / "a", tmp_path / "b"
    write(b / "x.jpg", 1)
    write(a / "2026-12-04" / "CAP-1.jpg", 2)
    assert locate(rec("CAP-9", file="x.jpg"), [a, b]) == b / "x.jpg"
    assert locate(rec("CAP-1"), [a, b]) == a / "2026-12-04" / "CAP-1.jpg"
    assert locate(rec("CAP-2"), [a, b]) is None


def test_predict_reads_every_record_once(tmp_path):
    sha = write(tmp_path / "x.jpg", 7)
    write(tmp_path / "2026-12-04" / "CAP-2.jpg", 9)
    seen = []

    def detect(image):
        seen.append(int(image[0, 0, 0]))
        return [((1, 2, 3, 4), 0.123456, "hot160")]

    out = predict([rec("CAP-1", file="x.jpg", sha=sha), rec("CAP-2")], [tmp_path], detect)
    assert out == {"CAP-1": [[1, 2, 3, 4, 0.1235, "hot160"]], "CAP-2": [[1, 2, 3, 4, 0.1235, "hot160"]]}
    assert len(seen) == 2


def test_a_missing_or_different_frame_stops_before_the_model_runs(tmp_path):
    write(tmp_path / "x.jpg", 7)
    calls = []
    with pytest.raises(ValueError, match="1 of 2 benchmark frames not found"):
        predict([rec("CAP-1", file="x.jpg"), rec("CAP-2")], [tmp_path], calls.append)
    with pytest.raises(ValueError, match="CAP-1: the file is not the benchmark's frame"):
        predict([rec("CAP-1", file="x.jpg", sha="00")], [tmp_path], calls.append)
    assert calls == []


def test_check_frames_stops_before_anything_else(tmp_path):
    sha = write(tmp_path / "x.jpg", 7)
    write(tmp_path / "2026-12-04" / "CAP-2.jpg", 9)
    found = check_frames([rec("CAP-1", file="x.jpg", sha=sha), rec("CAP-2")], [tmp_path])
    assert found == {"CAP-1": tmp_path / "x.jpg", "CAP-2": tmp_path / "2026-12-04" / "CAP-2.jpg"}
    with pytest.raises(ValueError, match="1 of 2 benchmark frames not found"):
        check_frames([rec("CAP-1", file="x.jpg"), rec("CAP-3")], [tmp_path])
    with pytest.raises(ValueError, match="CAP-1: the file is not the benchmark's frame"):
        check_frames([rec("CAP-1", file="x.jpg", sha="00")], [tmp_path])


def test_release_weights_are_the_live_slide_weights_with_their_hash(tmp_path):
    weights = tmp_path / "slide.pt"
    weights.write_bytes(b"weights")
    named = release_weights({"MILK_SLIDE_WEIGHTS": str(weights)})
    assert named == (str(weights), hashlib.sha256(b"weights").hexdigest())
    assert release_weights({"MILK_SLIDE_WEIGHTS": str(tmp_path / "gone.pt")}) == (None, None)
    assert release_weights({"MILK_PIPELINE": "long+slide"}) == (None, None)


def test_an_unreadable_frame_names_its_capture_id(tmp_path):
    write(tmp_path / "x.jpg", 7)
    with pytest.raises(ValueError, match="CAP-1: the frame cannot be read"):
        predict([rec("CAP-1", file="x.jpg")], [tmp_path], lambda image: [], read=lambda path: None)


def test_to_rows():
    assert to_rows([((1, 2, 3, 4), 0.98765, "bbq150")]) == [[1, 2, 3, 4, 0.9877, "bbq150"]]


def test_train_days_are_the_days_of_the_frames_a_set_was_built_from(tmp_path):
    frames = ["CAP-S01-20261130-101500", "CAP-S01-20261122-235959", "CAP-S01-20261130-102000"]
    (tmp_path / "README.json").write_text(json.dumps({"counts": {}, "frames": frames}), encoding="utf-8")
    assert train_days_of(tmp_path / "README.json") == ["2026-11-22", "2026-11-30"]
    (tmp_path / "odd.json").write_text(json.dumps(["not-a-capture"]), encoding="utf-8")
    with pytest.raises(ValueError, match="not-a-capture"):
        train_days_of(tmp_path / "odd.json")


def test_a_bad_train_frames_file_stops_the_command_before_any_model_loads(tmp_path, monkeypatch):
    monkeypatch.setitem(sys.modules, "torch", types.SimpleNamespace())  # main imports it first
    (tmp_path / "bench.json").write_text(json.dumps({"version": 1, "records": []}), encoding="utf-8")
    (tmp_path / "counts.json").write_text(json.dumps({"counts": {}}), encoding="utf-8")
    (tmp_path / "odd.json").write_text(json.dumps(["not-a-capture"]), encoding="utf-8")
    args = ["--bench", str(tmp_path / "bench.json"), "--frames-root", str(tmp_path), "--name", "v4real"]
    args += ["--live-release", str(tmp_path / "no-release" / "release.json"), "--env-file", str(tmp_path / "no.env")]
    args += ["--out", str(tmp_path / "pred.json")]
    # unreadable, not a capture-id file, an id that names no time
    for name, named in (("gone.json", "gone.json"), ("counts.json", "counts.json"), ("odd.json", "not-a-capture")):
        with pytest.raises(SystemExit) as stopped:
            main([*args, "--train-frames", str(tmp_path / name)])
        assert str(stopped.value.code).startswith("predict: ") and named in str(stopped.value.code)
    assert not (tmp_path / "pred.json").exists()
