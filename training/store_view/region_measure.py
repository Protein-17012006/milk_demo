"""Measure where Slide cans stand, to size the camera's Slide region (read-only).

python -m training.store_view.region_measure --camera CAM-S01-A --first 2026-11-26 --last 2026-11-29 ^
    --profile default --margin 40

Boxes are the live release's sure (conf >= 0.8) Slide detections in the captures table; points are the missed
points of done TRN-/AUD- audits whose frame was taken on those days. Nothing is written anywhere.
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import date
from pathlib import Path
from typing import Any

import numpy as np

CAPTURES_TABLE = "milk-backend-development-captures"
AUDITS_TABLE = "milk-backend-development-audits"
REGION_NAME = "ap-southeast-1"
SURE = 0.8
MILK_PREFIX = "TMP-MLK"


def region_from(
    points: list[tuple[float, float]],
    boxes: list[tuple[float, float, float, float]],
    margin: int,
    frame: tuple[int, int] = (2560, 1440),
    low: float = 1.0,
    high: float = 99.0,
) -> tuple[int, int, int, int]:
    """Left/top edges at percentile `low`, right/bottom edges at `high`, widened by `margin`, clipped to the frame."""
    xs_lo = [p[0] for p in points] + [b[0] for b in boxes]
    ys_lo = [p[1] for p in points] + [b[1] for b in boxes]
    xs_hi = [p[0] for p in points] + [b[0] + b[2] for b in boxes]
    ys_hi = [p[1] for p in points] + [b[1] + b[3] for b in boxes]
    if not xs_lo:
        raise ValueError("no boxes or points to measure")
    x0 = float(np.percentile(xs_lo, low)) - margin
    y0 = float(np.percentile(ys_lo, low)) - margin
    x1 = float(np.percentile(xs_hi, high)) + margin
    y1 = float(np.percentile(ys_hi, high)) + margin
    return (
        max(0, int(np.floor(x0))),
        max(0, int(np.floor(y0))),
        min(frame[0], int(np.ceil(x1))),
        min(frame[1], int(np.ceil(y1))),
    )


WINDOW = 1280  # the dataset's single training window


def union_region(a: tuple[int, int, int, int], b: tuple[int, int, int, int]) -> tuple[int, int, int, int]:
    return (min(a[0], b[0]), min(a[1], b[1]), max(a[2], b[2]), max(a[3], b[3]))


def fits_window(region: tuple[int, int, int, int], window: int = WINDOW) -> bool:
    return region[2] - region[0] <= window and region[3] - region[1] <= window


def _camera_tag(camera: str) -> str:
    # CAM-S01-A -> S01 (capture ids read CAP-S01-<YYYYMMDD>-<HHMMSS>[-n])
    return camera.split("-")[1]


def read_boxes(table: Any, camera: str, first: date, last: date) -> list[tuple[float, float, float, float]]:
    from boto3.dynamodb.conditions import Key

    tag = _camera_tag(camera)
    lo = f"CAP-{tag}-{first:%Y%m%d}"
    hi = f"CAP-{tag}-{last:%Y%m%d}-999999"
    query: dict[str, Any] = {
        "KeyConditionExpression": Key("camera_id").eq(camera) & Key("capture_id").between(lo, hi),
        "ProjectionExpression": "capture_id, detections_json, display_visible",
    }
    boxes: list[tuple[float, float, float, float]] = []
    while True:
        page = table.query(**query)
        for item in page.get("Items", []):
            if item.get("display_visible", True) is False:
                continue
            for det in json.loads(item.get("detections_json") or "[]"):
                if (
                    not det.get("sku_id")
                    or str(det["sku_id"]).startswith(MILK_PREFIX)
                    or float(det.get("conf", 0)) < SURE
                ):
                    continue
                x, y, w, h = det["box"]
                boxes.append((float(x), float(y), float(w), float(h)))
        if "LastEvaluatedKey" not in page:
            return boxes
        query["ExclusiveStartKey"] = page["LastEvaluatedKey"]


def read_points(table: Any, camera: str, first: date, last: date) -> list[tuple[float, float]]:
    from boto3.dynamodb.conditions import Attr

    scan: dict[str, Any] = {
        "FilterExpression": Attr("camera_id").eq(camera) & Attr("status").eq("done"),
        "ProjectionExpression": "audit_id, capture_timestamp, missed_json, display_visible",
    }
    points: list[tuple[float, float]] = []
    while True:
        page = table.scan(**scan)
        for item in page.get("Items", []):
            if (
                not str(item.get("audit_id", "")).startswith(("TRN-", "AUD-"))
                or item.get("display_visible", True) is False
            ):
                continue
            day = str(item.get("capture_timestamp", ""))[:10]
            if not (first.isoformat() <= day <= last.isoformat()):
                continue
            for m in json.loads(item.get("missed_json") or "[]"):
                points.append((float(m["x"]), float(m["y"])))
        if "LastEvaluatedKey" not in page:
            return points
        scan["ExclusiveStartKey"] = page["LastEvaluatedKey"]


def main(argv: list[str] | None = None) -> int:
    import boto3

    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--camera", required=True)
    p.add_argument("--first", required=True, type=date.fromisoformat)
    p.add_argument("--last", required=True, type=date.fromisoformat)
    p.add_argument("--profile", default=None)
    p.add_argument("--margin", type=int, default=40)
    args = p.parse_args(argv)
    ddb = boto3.Session(profile_name=args.profile, region_name=REGION_NAME).resource("dynamodb")
    boxes = read_boxes(ddb.Table(CAPTURES_TABLE), args.camera, args.first, args.last)
    points = read_points(ddb.Table(AUDITS_TABLE), args.camera, args.first, args.last)
    measured = region_from(points, boxes, args.margin)
    print(f"measured {','.join(map(str, measured))}")
    print(f"sure Slide boxes read: {len(boxes)}; missed points read: {len(points)}")
    cfg = json.loads((Path(__file__).parent / "cameras" / f"{args.camera}.json").read_text(encoding="utf-8"))
    slide = cfg["groups"]["slide"]
    old = tuple(slide.get("truth_region") or slide["region"])
    region = union_region(measured, old)  # type: ignore[arg-type]
    print(f"region {','.join(map(str, region))} (union with the old region {','.join(map(str, old))})")
    if not fits_window(region):
        print(f"error: region is wider or taller than one {WINDOW} window; nothing to write", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
