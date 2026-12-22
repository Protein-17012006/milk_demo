"""The counting worker's SAM 3 helper: finds the cans of one picture at a time, asked and answered over stdin and stdout.

The worker (server/milk/finder.py) starts it as a process of its own, in .venv-sam3: SAM 3 needs transformers 5, which
the worker's venv does not have, and whatever goes wrong here must not stop the count. One line of JSON each way:

    it says     {"ready": true}                                 once the weights are loaded and a first picture is read
    it is asked {"w": 740, "h": 640}, then w * h * 3 bytes      the picture, BGR
    it answers  {"boxes": [[x, y, w, h, score], ...], "ms": 190}   in that picture's pixels

It ends when its stdin closes, so it does not outlive the worker (one that is still loading finishes that first). An
error ends it too, with the traceback in the worker's log: the worker starts a new one.

    python -m training.store_view.sam3_serve --weights <folder of SAM 3's weights>
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
from typing import BinaryIO

import numpy as np

from training.store_view import sam3_boxes

BLANK = (640, 740)  # height and width of the first, empty picture: about the size of a display zone


def _say(answers: BinaryIO, message: dict) -> None:
    answers.write(json.dumps(message).encode("ascii") + b"\n")
    answers.flush()


def serve(model, asked: BinaryIO, answers: BinaryIO) -> None:
    """Answers every picture until `asked` ends. The first picture after a load is slow, so one is read before "ready"."""
    model.find(np.full((*BLANK, 3), 128, np.uint8))
    _say(answers, {"ready": True})
    while line := asked.readline():
        size = json.loads(line)
        height, width = int(size["h"]), int(size["w"])
        pixels = asked.read(height * width * 3)
        if len(pixels) < height * width * 3:
            return  # the worker went away in the middle of a picture
        started = time.perf_counter()
        boxes, scores = model.find(np.frombuffer(pixels, np.uint8).reshape(height, width, 3))
        found = [
            [round(x0, 1), round(y0, 1), round(x1 - x0, 1), round(y1 - y0, 1), round(float(score), 3)]
            for (x0, y0, x1, y1), score in zip(boxes, scores, strict=True)
        ]
        _say(answers, {"boxes": found, "ms": round((time.perf_counter() - started) * 1000)})


def _stdout_for_answers_only() -> BinaryIO:
    """The process's stdout, kept for the answers: whatever a library prints from now on goes to stderr instead."""
    own = os.fdopen(os.dup(1), "wb")
    os.dup2(2, 1)
    return own


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--weights", required=True, help="the folder of SAM 3's weights")
    args = ap.parse_args(argv)
    answers = _stdout_for_answers_only()
    serve(sam3_boxes.Sam3Boxes(args.weights), sys.stdin.buffer, answers)


if __name__ == "__main__":
    main()
