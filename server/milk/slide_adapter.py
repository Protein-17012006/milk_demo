"""Adapter for the Slide snack-can detector of HOANG-P09 (YOLO26s, four flavours, trained on renders).

The model returns one box per can with its flavour, so there is no database look-up as in the milk
pipeline: the box class is the SKU and the YOLO score is the confidence. Settings:

    MILK_SLIDE_WEIGHTS  detector weights (default ~/Desktop/Datagent/slide_pilot/runs_v3/best.pt, the model
                        chosen for the demo on 2026-11-22)
    MILK_SLIDE_IMGSZ    input size of the longer side (default 2560: a 2560x1440 store frame keeps its own
                        pixels, so cans are as large as in the training pictures)
    MILK_SLIDE_CONF     YOLO confidence threshold (default 0.25, as in the evaluation on the store frames)
    MILK_SLIDE_TOP_EDGE boxes whose top lies within this many pixels of the top of the image are left out (default
                        0: none). The detectors trained on store frames (v4real, V5, R1) draw boxes on the first
                        row of the frame over the closed stall at night; the display starts 113 px lower, so no can
                        of it reaches there. A release names it: one that does not reads as before.
    MILK_SLIDE_FINDER   "sam3": the worker also counts the cans this detector misses (finder.py). Only checked here, so
                        that a release that mistypes it stops as a candidate
    MILK_DEVICE         "cuda" or "cpu"

The class names of the model (original145, sourcream150, cheese145, hot160) are written as sku_id, as the
milk pipeline writes its TMP-MLK-* labels; product names come from skus.json. Mapping them to Datagent's
SKU (the product name) is the backend's alias table.
"""

from __future__ import annotations

import math
import os
from collections.abc import Mapping
from pathlib import Path

import numpy as np

from .catalog import SKUS, product_names  # noqa: F401 - both stay importable from here
from .cvoutput import Detection
from .finder import wanted
from .pipeline import dedupe

DEFAULT_WEIGHTS = "~/Desktop/Datagent/slide_pilot/runs_v3/best.pt"
TOP_EDGE_MAX = 32.0  # px: a box whose top lies further from the edge than this does not touch it


def to_detections(classes, scores, boxes_xyxy, names: dict[int, str], product: dict[str, str]) -> list[Detection]:
    """YOLO output (class index, score, x0 y0 x1 y1) as Detections with x, y, width, height boxes, one per can:
    the model's repeated boxes for one can are dropped (pipeline.dedupe)."""
    out = []
    for c, s, b in zip(classes, scores, boxes_xyxy, strict=False):
        label = names[int(c)]
        x0, y0, x1, y1 = (float(v) for v in b)
        out.append(Detection(label, product.get(label, label), float(s), (x0, y0, x1 - x0, y1 - y0)))
    return dedupe(out)


def top_edge_px(raw: str | None) -> float:
    """MILK_SLIDE_TOP_EDGE as a number of pixels; left out or empty is 0 (off). Anything else than a number from 0
    to TOP_EDGE_MAX is refused when the pipeline is loaded, so a mistyped release stops as a candidate instead of
    reading on with the rule off or, for "nan" or a large number, with the cans of the display gone."""
    if raw is None or not raw.strip():
        return 0.0
    try:
        px = float(raw)
    except ValueError:
        px = math.nan
    if not (math.isfinite(px) and 0 <= px <= TOP_EDGE_MAX):
        raise ValueError(f"MILK_SLIDE_TOP_EDGE must be a number of pixels from 0 to {TOP_EDGE_MAX:g}, not {raw!r}")
    return px


def off_top_edge(dets: list[Detection], px: float) -> list[Detection]:
    """`dets` without the boxes whose top lies within `px` pixels of the top of the image the model read: what the
    frame cuts off there is not a whole can. 0 leaves every box."""
    if px <= 0:
        return dets
    return [d for d in dets if d.box[1] > px]


class SlidePipeline:
    name = "slide"

    def __init__(self, models_dir: str = "", env: Mapping[str, str] | None = None) -> None:
        from ultralytics import YOLO  # imported lazily: needs torch

        # a release's own settings (a candidate loaded beside the live one), or the process environment
        env = os.environ if env is None else env
        self._top_edge = top_edge_px(env.get("MILK_SLIDE_TOP_EDGE"))  # before the weights: a wrong value costs no load
        wanted(env.get("MILK_SLIDE_FINDER"))
        weights = Path(env.get("MILK_SLIDE_WEIGHTS") or DEFAULT_WEIGHTS).expanduser()
        if not weights.is_file():
            raise FileNotFoundError(f"Slide weights not found: {weights}; set MILK_SLIDE_WEIGHTS")
        self._model = YOLO(str(weights))
        self._imgsz = int(env.get("MILK_SLIDE_IMGSZ", "2560"))
        self._conf = float(env.get("MILK_SLIDE_CONF", "0.25"))
        self.device = env.get("MILK_DEVICE") or ("cuda" if _cuda() else "cpu")
        self._product = product_names()
        self._model.predict(
            np.full((720, 1280, 3), 128, np.uint8),
            imgsz=self._imgsz,
            conf=self._conf,
            device=self.device,
            verbose=False,
        )  # load onto the GPU now, not on the first frame

    def detect(self, image: np.ndarray) -> list[Detection]:
        res = self._model.predict(
            image, imgsz=self._imgsz, conf=self._conf, max_det=500, device=self.device, verbose=False
        )[0]
        found = to_detections(
            res.boxes.cls.tolist(), res.boxes.conf.tolist(), res.boxes.xyxy.tolist(), self._model.names, self._product
        )
        return off_top_edge(found, self._top_edge)


def _cuda() -> bool:
    try:
        import torch

        return torch.cuda.is_available()
    except Exception:  # noqa: BLE001
        return False
