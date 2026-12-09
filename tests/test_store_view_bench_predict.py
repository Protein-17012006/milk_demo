import hashlib

import cv2
import numpy as np
import pytest

from training.store_view.bench_predict import locate, predict, to_rows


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


def test_an_unreadable_frame_names_its_capture_id(tmp_path):
    write(tmp_path / "x.jpg", 7)
    with pytest.raises(ValueError, match="CAP-1: the frame cannot be read"):
        predict([rec("CAP-1", file="x.jpg")], [tmp_path], lambda image: [], read=lambda path: None)


def test_to_rows():
    assert to_rows([((1, 2, 3, 4), 0.98765, "bbq150")]) == [[1, 2, 3, 4, 0.9877, "bbq150"]]
