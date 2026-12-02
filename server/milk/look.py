"""The colour of a box as text: the worker's "look", the same computation as the training loop's slide_gallery.

A look is the unit 144-vector of the box's middle colours, each value x 255 rounded to a byte, as base64 (192
characters). The backend compares looks to tell whether a box in one frame is the same can as a box in an earlier one.
The worker's import path has no `training`, so the computation is repeated here; tests/test_look.py keeps the two equal.
"""

from __future__ import annotations

import base64
import dataclasses
from collections.abc import Sequence

import numpy as np

from milk.cvoutput import Detection


def _grey_world(img: np.ndarray) -> np.ndarray:
    m = img.reshape(-1, 3).mean(axis=0)
    return np.clip(img * (m.mean() / np.maximum(m, 1)), 0, 255).astype(np.uint8)


def colour(crop: np.ndarray) -> np.ndarray:
    """Unit 144-vector of the crop's middle colours."""
    import cv2

    h, w = crop.shape[:2]
    mid = _grey_world(crop[int(h * 0.15) : int(h * 0.85), int(w * 0.2) : int(w * 0.8)])
    hsv = cv2.cvtColor(mid, cv2.COLOR_BGR2HSV)
    hist = cv2.calcHist([hsv], [0, 1], None, [18, 8], [0, 180, 0, 256]).ravel()
    hist = np.sqrt(hist / max(float(hist.sum()), 1.0))
    return hist / max(float(np.linalg.norm(hist)), 1e-9)


def _crop_of(image: np.ndarray, box: Sequence[int]) -> np.ndarray | None:
    x, y, w, h = (int(round(v)) for v in box)
    crop = image[max(y, 0) : y + h, max(x, 0) : x + w]
    return crop if crop.size and crop.shape[0] >= 4 and crop.shape[1] >= 4 else None


def look_text(image: np.ndarray, box: Sequence[int]) -> str | None:
    """The look of the box (x, y, width, height) in the image; None when the box is under 4 px on a side."""
    crop = _crop_of(image, box)
    if crop is None:
        return None
    return base64.b64encode(np.round(colour(crop) * 255).astype(np.uint8).tobytes()).decode("ascii")


def with_looks(image: np.ndarray, detections: list[Detection]) -> list[Detection]:
    """The same detections, each with its look; boxes, names and counts are untouched."""
    return [dataclasses.replace(d, look=look_text(image, d.box)) for d in detections]
