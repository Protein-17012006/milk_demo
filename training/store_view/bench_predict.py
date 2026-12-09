"""Run a detector release over every frame of the robustness benchmark, through the counting path the worker uses
(milk and Slide merged), and write its boxes to a prediction file that bench_eval reads.

    python -m training.store_view.bench_predict --bench B.json --frames-root R [--frames-root R2] ^
        --live-release REL.json --env-file worker.env [--weights W] --name NAME [--seed N] --out pred.json

The prediction file is {"name", "seed", "release", "weights", "weights_sha256", "boxes"}; boxes maps each capture id to
rows [x, y, w, h, confidence, sku]. Every frame is found and checked against its SHA-256 before the model runs.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from collections.abc import Callable
from dataclasses import replace
from pathlib import Path

import numpy as np

from training.store_view.slide_gate import _pipeline, _slide_boxes, release_env


def locate(record: dict, roots: list[Path]) -> Path | None:
    """The frame: <root>/<file> when it names a file, else <root>/<day>/<capture_id>.jpg; first root that has it"""
    rel = Path(record["file"]) if record.get("file") else Path(record["day"]) / f"{record['capture_id']}.jpg"
    for root in roots:
        if (root / rel).is_file():
            return root / rel
    return None


def _plain(value):
    return value.item() if hasattr(value, "item") else value


def to_rows(boxes: list[tuple[tuple, float, str]]) -> list[list]:
    """[x, y, w, h, confidence to 4 places, sku] for each (box, confidence, sku)."""
    return [[*(_plain(v) for v in box), round(float(conf), 4), sku] for box, conf, sku in boxes]


def predict(
    records: list[dict],
    roots: list[Path],
    detect: Callable[[np.ndarray], list[tuple[tuple, float, str]]],
    read: Callable[[str], np.ndarray | None] | None = None,
) -> dict[str, list[list]]:
    """Each record's detections by capture id. Pass one finds every frame and checks its hash (labelled or not: the
    unlabelled ones are predicted for the labelling to come); pass two reads each image and runs the model."""
    if read is None:
        import cv2

        read = cv2.imread
    paths = {r["capture_id"]: locate(r, roots) for r in records}
    missing = sum(p is None for p in paths.values())
    if missing:
        raise ValueError(f"{missing} of {len(records)} benchmark frames not found")
    for r in records:
        sha = r.get("sha256")
        if sha and hashlib.sha256(paths[r["capture_id"]].read_bytes()).hexdigest() != sha:
            raise ValueError(f"{r['capture_id']}: the file is not the benchmark's frame")
    out: dict[str, list[list]] = {}
    for r in records:
        image = read(str(paths[r["capture_id"]]))
        if image is None:
            raise ValueError(f"{r['capture_id']}: the frame cannot be read")
        out[r["capture_id"]] = to_rows(detect(image))
    return out


def main(argv: list[str] | None = None) -> int:
    import torch  # noqa: F401  first on Windows

    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--bench", type=Path, required=True)
    ap.add_argument("--frames-root", type=Path, action="append", required=True)
    ap.add_argument("--live-release", type=Path, required=True)
    ap.add_argument("--env-file", type=Path, required=True)
    ap.add_argument("--weights", type=Path)
    ap.add_argument("--name", required=True)
    ap.add_argument("--seed", type=int)
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args(argv)

    server = str(Path(__file__).resolve().parents[2] / "server")
    if server not in sys.path:
        sys.path.insert(0, server)
    from milk.config import read_env_file
    from milk.release import load_release

    records = json.loads(args.bench.read_text(encoding="utf-8"))["records"]
    live = load_release(args.live_release.parent.parent, args.live_release.parent.name)
    release = live
    weights = sha = None
    if args.weights:
        weights = str(args.weights.resolve())
        sha = hashlib.sha256(args.weights.read_bytes()).hexdigest()
        release = replace(live, env={**live.env, "MILK_SLIDE_WEIGHTS": weights})
    pipe = _pipeline(release_env(read_env_file(str(args.env_file)), release))
    boxes = predict(records, args.frames_root, lambda image: _slide_boxes(pipe.detect(image)))
    result = {
        "name": args.name,
        "seed": args.seed,
        "release": live.id,
        "weights": weights,
        "weights_sha256": sha,
        "boxes": boxes,
    }
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(result), encoding="utf-8")
    print(f"{len(boxes)} frames, {sum(len(v) for v in boxes.values())} boxes -> {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
