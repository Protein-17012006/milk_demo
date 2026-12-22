"""The SAM 3 helper process of the counting worker (training/store_view/sam3_serve.py)."""

from __future__ import annotations

import io
import json
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest

from training.store_view.sam3_serve import serve

ROOT = Path(__file__).resolve().parents[1]


def shade(value: int, h: int = 40, w: int = 50) -> np.ndarray:
    return np.full((h, w, 3), value, np.uint8)


def asked(*pictures: np.ndarray) -> bytes:
    return b"".join(json.dumps({"w": p.shape[1], "h": p.shape[0]}).encode() + b"\n" + p.tobytes() for p in pictures)


class FakeModel:
    """One can whose left edge is the picture's shade."""

    def __init__(self):
        self.seen = []

    def find(self, picture):
        self.seen.append((picture.shape, int(picture[0, 0, 0])))
        x = float(picture[0, 0, 0])
        return [[x, 20.04, x + 60, 180.04]], [0.87654]


def test_it_answers_the_pictures_in_order_with_x_y_width_height_and_score():
    model, answers = FakeModel(), io.BytesIO()
    serve(model, io.BytesIO(asked(shade(10), shade(40, h=30, w=70))), answers)
    ready, first, second = (json.loads(line) for line in answers.getvalue().splitlines())
    assert ready == {"ready": True}
    assert first["boxes"] == [[10.0, 20.0, 60.0, 160.0, 0.877]]
    assert second["boxes"][0][0] == 40.0
    assert first["ms"] >= 0
    assert model.seen[1:] == [((40, 50, 3), 10), ((30, 70, 3), 40)]


def test_it_has_read_one_picture_before_it_says_ready():
    # the first picture after a load is slow: the worker must not pay for it with a capture
    answers = io.BytesIO()

    class Slow(FakeModel):
        def find(self, picture):
            self.said_before = answers.getvalue()
            return super().find(picture)

    model = Slow()
    serve(model, io.BytesIO(b""), answers)
    assert len(model.seen) == 1 and model.said_before == b""
    assert answers.getvalue() == b'{"ready": true}\n'


def test_a_picture_cut_in_the_middle_ends_it_without_an_answer():
    model, answers = FakeModel(), io.BytesIO()
    serve(model, io.BytesIO(asked(shade(10))[:-1]), answers)
    assert len(answers.getvalue().splitlines()) == 1  # ready, nothing else


def test_a_model_that_breaks_ends_the_process_instead_of_answering_wrong():
    class Broken(FakeModel):
        def find(self, picture):
            if self.seen:
                raise RuntimeError("CUDA out of memory")
            return super().find(picture)

    with pytest.raises(RuntimeError, match="out of memory"):
        serve(Broken(), io.BytesIO(asked(shade(10))), io.BytesIO())


CHATTY = """
import numpy as np
from training.store_view import sam3_boxes, sam3_serve

class Chatty:
    def __init__(self, folder):
        print("loading", folder)
    def find(self, picture):
        print("a library that prints")
        return [[float(picture[0, 0, 0]), 0.0, 5.0, 5.0]], [0.9]

sam3_boxes.Sam3Boxes = Chatty
sam3_serve.main(["--weights", "nowhere"])
"""


def test_as_a_process_what_a_library_prints_never_mixes_with_the_answers_and_it_ends_with_its_stdin():
    done = subprocess.run(
        [sys.executable, "-c", CHATTY], input=asked(shade(3), shade(4)), capture_output=True, cwd=ROOT, timeout=60
    )
    assert done.returncode == 0, done.stderr.decode()
    lines = [json.loads(line) for line in done.stdout.splitlines()]
    assert lines[0] == {"ready": True}
    assert [answer["boxes"][0][0] for answer in lines[1:]] == [3.0, 4.0]
    assert b"a library that prints" in done.stderr
