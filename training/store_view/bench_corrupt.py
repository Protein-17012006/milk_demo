"""Controlled damaged copies of the benchmark's frames: darker, lower contrast, warmer, cooler, blurred, noisy, heavily
compressed, a cast shadow, each at three strengths, so a model's loss under each kind of change can be measured.

    python -m training.store_view.bench_corrupt --bench B.json --frames-root R [--frames-root R2] --out DIR

Writes `<out>/<family>-<level>/<capture id>.jpg` and `<out>/bench-corrupt.json`, a benchmark file of the copies (each
record's sha256 is that of its damaged file; region and day lists are the source file's). Every source frame is
checked against its sha256 before any copy is written. The shadow's edge is one straight line that crosses the
benchmark's region (the whole frame when the file has no region), so it falls over the cans being counted.
`jpeg` and `shadow` are held out: never use them as training augmentation.
The copies are written as JPEG quality 95, so the nominal quality of the `jpeg` family is approximate.
"""

from __future__ import annotations

import argparse
import copy
import hashlib
import json
import sys
from collections.abc import Sequence
from pathlib import Path

import numpy as np

from training.store_view.bench_manifest import VERSION, load
from training.store_view.bench_predict import check_frames

FAMILIES = ("gamma_dark", "low_contrast", "warm", "cool", "blur", "noise", "jpeg", "shadow")
HELD_OUT = ("jpeg", "shadow")
LEVELS = {
    "gamma_dark": (1.5, 2.2, 3.0),
    "low_contrast": (0.7, 0.5, 0.35),
    "warm": (0.10, 0.20, 0.30),
    "cool": (0.10, 0.20, 0.30),
    "blur": (1.0, 2.0, 3.0),
    "noise": (8, 16, 24),
    "jpeg": (40, 25, 15),
    "shadow": (0.5, 0.35, 0.25),
}
OUT_QUALITY = 95


def _to_u8(values: np.ndarray) -> np.ndarray:
    return np.clip(np.rint(values), 0, 255).astype(np.uint8)


def _tint(image: np.ndarray, red: float, blue: float) -> np.ndarray:
    out = image.astype(np.float64)
    out[..., 2] *= red
    out[..., 0] *= blue
    return _to_u8(out)


def corrupt(
    image: np.ndarray, family: str, level: int, seed: int = 0, region: Sequence[float] | None = None
) -> np.ndarray:
    """A damaged copy of a BGR uint8 image (same size and type); `level` is 1 (mild) to 3 (strong).

    `region` is `(x0, y0, x1, y1)` in pixels; only `shadow` uses it (the frame when None): the shadow covers every
    pixel under a line that starts 35% down the region's left side and falls 30% of its height across its width."""
    if family not in LEVELS:
        raise ValueError(f"unknown corruption family {family!r}")
    if level not in (1, 2, 3):
        raise ValueError(f"level {level!r}: expected 1, 2 or 3")
    value = LEVELS[family][level - 1]
    if family == "gamma_dark":
        return _to_u8(255 * (image / 255.0) ** value)
    if family == "low_contrast":
        mean = image.mean()
        return _to_u8(mean + value * (image - mean))
    if family == "warm":
        return _tint(image, 1 + value, 1 - value)
    if family == "cool":
        return _tint(image, 1 - value, 1 + value)
    if family == "blur":
        import cv2

        return cv2.GaussianBlur(image, (0, 0), value)
    if family == "noise":
        return _to_u8(image + np.random.default_rng(seed).normal(0, value, image.shape))
    if family == "jpeg":
        import cv2

        ok, buf = cv2.imencode(".jpg", image, [cv2.IMWRITE_JPEG_QUALITY, value])
        if not ok:
            raise ValueError("the image cannot be JPEG-encoded")
        return cv2.imdecode(buf, cv2.IMREAD_COLOR)
    height, width = image.shape[:2]
    x0, y0, x1, y1 = region if region is not None else (0, 0, width, height)
    ys, xs = np.mgrid[0:height, 0:width]
    below = ys > y0 + 0.35 * (y1 - y0) + 0.30 * (y1 - y0) * (xs - x0) / (x1 - x0)
    out = image.astype(np.float64)
    out[below] *= value
    return _to_u8(out)


def corrupted_records(records: list[dict]) -> list[dict]:
    """Per complete dev record, in order, one copy for each family and level, with sha256 None until written."""
    out = []
    for rec in records:
        if rec["set"] != "dev" or not rec["complete"]:
            continue
        for family in FAMILIES:
            for level in (1, 2, 3):
                name = f"{family}-{level}"
                copy_ = copy.deepcopy(rec)
                copy_.update(
                    capture_id=f"{rec['capture_id']}~{name}",
                    file=f"{name}/{rec['capture_id']}.jpg",
                    sha256=None,
                    tags=[*rec["tags"], f"corrupt:{name}"],
                )
                out.append(copy_)
    return out


def main(argv: list[str] | None = None) -> int:
    import cv2

    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--bench", type=Path, required=True)
    ap.add_argument("--frames-root", type=Path, action="append", required=True)
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args(argv)
    bench = load(args.bench)
    sources = [(rec, copies) for rec in bench["records"] if (copies := corrupted_records([rec]))]
    paths = check_frames([rec for rec, _ in sources], args.frames_root)
    derived = []
    region = bench.get("region")
    for rec, copies in sources:
        image = cv2.imread(str(paths[rec["capture_id"]]))
        if image is None:
            raise ValueError(f"{rec['capture_id']}: the frame cannot be read")
        seed = int(hashlib.sha256(rec["capture_id"].encode()).hexdigest()[:8], 16)
        for item in copies:
            family, level = item["file"].split("/")[0].rsplit("-", 1)
            target = args.out / item["file"]
            target.parent.mkdir(parents=True, exist_ok=True)
            ok, buf = cv2.imencode(
                ".jpg", corrupt(image, family, int(level), seed, region), [cv2.IMWRITE_JPEG_QUALITY, OUT_QUALITY]
            )
            if not ok:
                raise ValueError(f"{item['capture_id']}: the copy cannot be JPEG-encoded")
            target.write_bytes(buf.tobytes())
            item["sha256"] = hashlib.sha256(target.read_bytes()).hexdigest()
            derived.append(item)
    header = {key: bench[key] for key in ("camera", "region", "sealed_days", "train_days")}
    manifest = {"version": VERSION, **header, "records": derived}
    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / "bench-corrupt.json").write_text(json.dumps(manifest, indent=1, ensure_ascii=False), encoding="utf-8")
    print(f"{len(derived)} damaged copies of {len(derived) // (len(FAMILIES) * 3)} frames in {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
