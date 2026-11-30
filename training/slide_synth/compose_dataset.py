"""Paste rendered can scenes on backgrounds, age them like a security camera, write a YOLO dataset.

  python3 synth/compose_dataset.py SCENES OUT --backgrounds DIR [DIR ...] [--cctv-dataset DIR]
          [--variants 2] [--val-every 10] [--negatives 0.04] [--workers 32] [--preview 20]

SCENES holds what synth/can_scenes.py wrote. For every scene and variant: a random square crop of a
background picture, the render pasted on it with its shadows, every can boxed by the part still in view
and labelled only when a person could still name the flavour (LID_SHOWN of the lid or CAN_SHOWN of the
whole can in view), then the camera wear of the milk dataset: camera() from cctv_dataset/build_dataset.py
(colour cast, blur, noise, lost resolution, JPEG or H.264, time stamp) at levels 2-4. Without
--cctv-dataset the pictures stay clean.

With --props (Long's cctv_dataset/props, added 2026-11-21) a share --occlude of the pictures also gets a hand
reaching for one can or a shopper standing in front of the cans, cut-outs from Long's harder milk dataset; the
covered pixels leave the id map before the boxes are measured, so a can hidden too much is not labelled.

Scenes whose number is a multiple of --val-every, and backgrounds at those positions in sorted order,
go to validation only, so validation shares neither a scene nor a background with training.
Writes OUT/images/{train,val}, OUT/labels/{train,val}, OUT/data.yaml, OUT/meta.csv and, with
--preview, OUT/preview/ with the boxes drawn.
"""
from __future__ import annotations

import argparse
import csv
import json
import pathlib
import sys
from concurrent.futures import ProcessPoolExecutor

import cv2
import numpy as np

LID_SHOWN = 0.6   # share of the lid in view (logo and flavour ring) that is enough to name the flavour
CAN_SHOWN = 0.3   # share of the whole can in view that is enough
MIN_PIXELS = 30
MIN_SIDE = 8
LEVELS = (2, 3, 4)
LEVEL_WEIGHTS = (0.35, 0.45, 0.2)
COLOURS = [(0, 140, 255), (60, 200, 60), (0, 220, 255), (40, 40, 230)]

_BD = None  # Long's build_dataset module, loaded in each worker
_PROPS = None  # {"hands": {split: [(path, meta)]}, "people": {...}} from Long's cctv_dataset/props
CAN_HEIGHT_M = 0.245  # a tall Slide can, about (can_scenes.py builds them 24.5-25.1 cm)


def _init(cctv: str | None, size: int, props: str | None = None) -> None:
    global _BD, _PROPS
    cv2.setNumThreads(1)
    if cctv:
        sys.path.insert(0, cctv)
        import build_dataset as bd  # noqa: PLC0415
        bd.W = bd.H = size  # camera() works on module-wide W x H pictures
        _BD = bd
    if props:
        root = pathlib.Path(props)
        meta = json.loads((root / "props.json").read_text(encoding="utf-8"))
        skip = set((root / "exclude.txt").read_text(encoding="utf-8").split()) if (root / "exclude.txt").exists() else set()
        _PROPS = {}
        for kind in ("hands", "people"):
            _PROPS[kind] = {"train": [], "val": []}
            for m in meta[kind]:
                if pathlib.Path(m["file"]).stem not in skip:
                    _PROPS[kind][m["split"]].append((str(root / kind / m["file"]), m))


# ---------------------------------------------------------------- things in front of the cans (with --props)

def _rotated(rgba: np.ndarray, angle: float, cx: float, cy: float) -> tuple[np.ndarray, float, float]:
    """rgba turned by angle degrees about (cx, cy), on a canvas big enough; returns it and where (cx, cy) went."""
    h, w = rgba.shape[:2]
    m = cv2.getRotationMatrix2D((cx, cy), angle, 1.0)
    corners = np.array([[0, 0, 1], [w, 0, 1], [0, h, 1], [w, h, 1]], np.float64) @ m.T
    x0, y0 = corners.min(0)
    x1, y1 = corners.max(0)
    m[:, 2] -= (x0, y0)
    out = cv2.warpAffine(rgba, m, (int(np.ceil(x1 - x0)), int(np.ceil(y1 - y0))), flags=cv2.INTER_LINEAR,
                         borderMode=cv2.BORDER_CONSTANT, borderValue=(0, 0, 0, 0))
    return out, cx * m[0, 0] + cy * m[0, 1] + m[0, 2], cx * m[1, 0] + cy * m[1, 1] + m[1, 2]


def _paste(canvas: np.ndarray, ids: np.ndarray, rgba: np.ndarray, x: int, y: int, rng: np.random.Generator) -> float:
    """Draw a cut-out with its corner at (x, y): it hides what is behind it in the picture and in the id map.
    Returns how many pixels it covered."""
    h, w = rgba.shape[:2]
    H, W = canvas.shape[:2]
    x0, y0, x1, y1 = max(x, 0), max(y, 0), min(x + w, W), min(y + h, H)
    if x1 <= x0 or y1 <= y0:
        return 0.0
    part = rgba[y0 - y:y1 - y, x0 - x:x1 - x].astype(np.float32)
    alpha = cv2.GaussianBlur(part[..., 3] / 255.0, (0, 0), float(rng.uniform(0.4, 1.0)))[..., None]
    bgr = part[..., :3]
    if _BD is not None:
        around = canvas[y0:y1, x0:x1].reshape(-1, 3).mean(0)
        bgr = _BD.harmonise(bgr, around, rng, strength=float(rng.uniform(0.1, 0.3)))
    canvas[y0:y1, x0:x1] = canvas[y0:y1, x0:x1] * (1 - alpha) + bgr * alpha
    ids[y0:y1, x0:x1][alpha[..., 0] > 0.5] = 0
    return float((alpha > 0.5).sum())


def occlude(canvas: np.ndarray, ids: np.ndarray, meta: dict, split: str, rng: np.random.Generator) -> dict:
    """A hand reaching for one of the cans, or a shopper standing between the camera and the cans, as in
    Long's harder milk dataset (build_hard_dataset.py), using the same cut-outs. Changes canvas and ids."""
    present = [k for k in range(len(meta["cans"])) if (ids == k + 1).sum() >= MIN_PIXELS]
    if not present or _PROPS is None:
        return {}
    k = int(rng.choice(present))
    ys, xs = np.nonzero(ids == k + 1)
    bx0, bx1, by0, by1 = xs.min(), xs.max() + 1, ys.min(), ys.max() + 1
    can_w = float(bx1 - bx0)
    can_h = max(float(by1 - by0), can_w * 3.2)  # a lid only: the can is about 3.2 diameters tall
    kind = "people" if rng.random() < 0.35 else "hands"
    pool = _PROPS[kind][split] or _PROPS[kind]["train"]
    path, m = pool[int(rng.integers(len(pool)))]
    rgba = cv2.imread(path, cv2.IMREAD_UNCHANGED)
    if kind == "hands":
        scale = can_w * float(rng.uniform(0.8, 1.3)) / float(m["forearm"])
        rgba = cv2.resize(rgba, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
        gx, gy = m["grip"][0] * rgba.shape[1], m["grip"][1] * rgba.shape[0]
        rgba, gx, gy = _rotated(rgba, float(rng.uniform(-70, 70)), gx, gy)
        tx, ty = rng.uniform(bx0, bx1), rng.uniform(by0 + 0.2 * (by1 - by0), by1)
        x, y = int(round(tx - gx)), int(round(ty - gy))
    else:
        height = can_h * float(m["real_height"]) / CAN_HEIGHT_M * float(rng.uniform(1.0, 2.2))
        scale = height / rgba.shape[0]
        rgba = cv2.resize(rgba, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
        side = 1 if rng.random() < 0.5 else -1
        cx = (bx0 + bx1) / 2 + side * float(rng.uniform(0.35, 0.75)) * rgba.shape[1]
        x = int(round(cx - rgba.shape[1] / 2))
        y = int(round(by0 - float(rng.uniform(0.1, 0.5)) * rgba.shape[0]))
    covered = _paste(canvas, ids, rgba, x, y, rng)
    return {"kind": kind, "prop": pathlib.Path(path).name, "can": k, "covered_px": int(covered)}


def decode_ids(path: pathlib.Path, step: int, per_red: int) -> np.ndarray:
    im = cv2.imread(str(path), cv2.IMREAD_UNCHANGED)
    r = np.rint(im[..., 2] / step).astype(np.int32)
    g = np.rint(im[..., 1] / step).astype(np.int32)
    return np.where(r > 0, (r - 1) + per_red * g + 1, 0)


def boxes_for(ids: np.ndarray, meta: dict) -> list[tuple]:
    """(class, x0, y0, x1, y1, share of can in view, share of lid in view) for every nameable can."""
    out = []
    for k, can in enumerate(meta["cans"]):
        m = ids == k + 1
        n = int(m.sum())
        if n < MIN_PIXELS:
            continue
        hull = cv2.convexHull(np.array(can["lid"] + can["bottom"], np.float32))
        can_share = n / max(cv2.contourArea(hull), 1.0)
        lid_share = 0.0
        if can["lid_facing"]:
            lid = np.array(can["lid"], np.float32)
            area = cv2.contourArea(lid)
            if area > 4:
                lm = np.zeros(ids.shape, np.uint8)
                cv2.fillPoly(lm, [np.rint(lid).astype(np.int32)], 1)
                lid_share = float((m & (lm > 0)).sum()) / area
        if can_share < CAN_SHOWN and lid_share < LID_SHOWN:
            continue
        widths = m.sum(axis=1)
        rows = widths >= 0.3 * widths.max()  # leave out thin slivers seen between other cans
        ys, xs = np.nonzero(m & rows[:, None])
        x0, x1, y0, y1 = int(xs.min()), int(xs.max()) + 1, int(ys.min()), int(ys.max()) + 1
        if x1 - x0 < MIN_SIDE or y1 - y0 < MIN_SIDE:
            continue
        out.append((can["cls"], x0, y0, x1, y1, round(min(can_share, 1.0), 3), round(min(lid_share, 1.0), 3)))
    return out


def background(path: str, size: int, rng: np.random.Generator) -> np.ndarray:
    img = cv2.imread(path)
    h, w = img.shape[:2]
    s = int(min(h, w) * rng.uniform(0.7, 1.0))
    x, y = int(rng.integers(0, w - s + 1)), int(rng.integers(0, h - s + 1))
    crop = cv2.resize(img[y:y + s, x:x + s], (size, size), interpolation=cv2.INTER_AREA if s > size else cv2.INTER_CUBIC)
    if rng.random() < 0.5:
        crop = crop[:, ::-1]
    return crop.astype(np.float32)


def make(job: dict) -> dict:
    rng = np.random.default_rng(job["seed"])
    size = job["size"]
    canvas = background(job["background"], size, rng)
    boxes = []
    occluder = {}
    if job["scene"]:
        scene = pathlib.Path(job["scene"])
        meta = json.loads(scene.with_suffix(".json").read_text(encoding="utf-8"))
        rgba = cv2.imread(str(scene), cv2.IMREAD_UNCHANGED).astype(np.float32)
        sprite, alpha = rgba[..., :3], rgba[..., 3:4] / 255.0
        sigma = float(rng.uniform(0.3, 1.0))  # renders are sharper than anything a store camera sees
        soft = cv2.GaussianBlur(alpha[..., 0], (0, 0), sigma)[..., None]
        sprite = cv2.GaussianBlur(sprite * alpha, (0, 0), sigma) / np.maximum(soft, 1e-4)
        alpha = soft
        if _BD is not None and alpha.max() > 0:
            shown = alpha[..., 0] > 0.5
            scene_colour = canvas[shown].mean(0) if shown.any() else canvas.reshape(-1, 3).mean(0)
            sprite = _BD.harmonise(sprite, scene_colour, rng, strength=float(rng.uniform(0.1, 0.35)))
        canvas = canvas * (1 - alpha) + sprite * alpha
        ids = decode_ids(scene.with_name(scene.stem + "_ids.png"), meta["id_step"], meta["id_per_red"])
        if job.get("occlude"):
            occluder = occlude(canvas, ids, meta, job["split"], rng)
        boxes = boxes_for(ids, meta)
    if rng.random() < 0.75:  # store cameras run warm, and a stand in the shade comes out darker
        # --warm (default 0.2, the v2-v4 value) caps the warm shift; on 2026-11-21 it was found to turn the pale
        # pink lids that a cool overhead light gives (as in the store) back to orange, so v5 lowers it
        t = float(rng.uniform(-0.06, job.get("warm", 0.2)))
        canvas = canvas * np.array([1 - t, 1.0, 1 + 0.8 * t], np.float32) * float(rng.uniform(0.6, 1.05))
    level = int(rng.choice(LEVELS, p=LEVEL_WEIGHTS))
    if _BD is not None:
        smallest = min((b[4] - b[2] for b in boxes), default=80)
        image, wear = _BD.camera(canvas.astype(np.float32), _BD.LEVELS[level], rng, smallest)
    else:
        image, wear = np.clip(canvas, 0, 255).astype(np.uint8), {}
    out = pathlib.Path(job["out"])
    name = job["name"]
    cv2.imwrite(str(out / "images" / job["split"] / f"{name}.jpg"), image, [cv2.IMWRITE_JPEG_QUALITY, 95])
    lines = [f"{c} {(x0 + x1) / 2 / size:.6f} {(y0 + y1) / 2 / size:.6f} {(x1 - x0) / size:.6f} {(y1 - y0) / size:.6f}"
             for c, x0, y0, x1, y1, _, _ in boxes]
    (out / "labels" / job["split"] / f"{name}.txt").write_text("\n".join(lines) + ("\n" if lines else ""), encoding="utf-8")
    if job["preview"]:
        view = image.copy()
        for c, x0, y0, x1, y1, cs, ls in boxes:
            cv2.rectangle(view, (x0, y0), (x1 - 1, y1 - 1), COLOURS[c % len(COLOURS)], 2)
            cv2.putText(view, f"{c} {cs:.2f}/{ls:.2f}", (x0, max(y0 - 3, 10)), cv2.FONT_HERSHEY_SIMPLEX, 0.4, (255, 255, 255), 1)
        cv2.imwrite(str(out / "preview" / f"{name}.jpg"), view, [cv2.IMWRITE_JPEG_QUALITY, 85])
    return dict(image=name, split=job["split"], scene=pathlib.Path(job["scene"]).stem if job["scene"] else "",
                background=pathlib.Path(job["background"]).name, level=level, boxes=len(boxes),
                occluder=json.dumps(occluder), wear=json.dumps(wear, default=str))


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("scenes", type=pathlib.Path)
    p.add_argument("out", type=pathlib.Path)
    p.add_argument("--backgrounds", nargs="+", required=True,
                   help="folders of pictures, each optionally DIR@WEIGHT: how often it is picked (default 1)")
    p.add_argument("--cctv-dataset", default=None, help="Long's cctv_dataset folder, for camera()")
    p.add_argument("--variants", type=int, default=2)
    p.add_argument("--val-every", type=int, default=10)
    p.add_argument("--negatives", type=float, default=0.04, help="extra pictures with no can, as a share of all")
    p.add_argument("--workers", type=int, default=16)
    p.add_argument("--preview", type=int, default=0)
    p.add_argument("--seed", type=int, default=0)
    p.add_argument("--props", default=None,
                   help="Long's cctv_dataset/props: put a reaching hand or a shopper in front of the cans")
    p.add_argument("--occlude", type=float, default=0.35, help="with --props, the share of pictures that get one")
    p.add_argument("--warm", type=float, default=0.2, help="largest warm colour shift of the whole picture (v2-v4: 0.2)")
    args = p.parse_args()

    scenes = sorted(f for f in args.scenes.glob("*.png") if not f.stem.endswith("_ids"))
    if not scenes:
        sys.exit(f"no scenes in {args.scenes}")
    size = json.loads(scenes[0].with_suffix(".json").read_text(encoding="utf-8"))["size"]
    classes = json.loads(scenes[0].with_suffix(".json").read_text(encoding="utf-8"))["classes"]
    pools = {"train": [], "val": []}  # per split: (weight, pictures) for every folder
    for spec in args.backgrounds:
        folder, _, weight = spec.partition("@")
        bgs = sorted(str(f) for f in pathlib.Path(folder).rglob("*")
                     if f.suffix.lower() in (".jpg", ".jpeg", ".png") and f.parent.name != "depth")
        if len(bgs) < 2:
            sys.exit(f"{folder}: needs at least two pictures, one for validation")
        pools["train"].append((float(weight or 1), [b for i, b in enumerate(bgs) if i % args.val_every]))
        pools["val"].append((float(weight or 1), bgs[::args.val_every]))
    for sub in ("images/train", "images/val", "labels/train", "labels/val") + (("preview",) if args.preview else ()):
        (args.out / sub).mkdir(parents=True, exist_ok=True)

    rng = np.random.default_rng(args.seed)
    jobs = []
    for f in scenes:
        number = int(f.stem.rsplit("_", 1)[1])
        split = "val" if number % args.val_every == 0 else "train"
        for v in range(1 if split == "val" else args.variants):
            jobs.append(dict(scene=str(f), split=split, name=f"{f.stem}_v{v}"))
    for i in range(int(len(jobs) * args.negatives)):
        jobs.append(dict(scene="", split="val" if i % args.val_every == 0 else "train", name=f"empty_{i:05d}"))
    for i, job in enumerate(jobs):
        pool = pools[job["split"]]
        weights = np.array([w for w, _ in pool])
        pictures = pool[int(rng.choice(len(pool), p=weights / weights.sum()))][1]
        job.update(seed=int(rng.integers(2**62)), size=size, out=str(args.out),
                   preview=bool(i < args.preview or (args.preview and job["split"] == "val" and i % 25 == 0)),
                   background=pictures[int(rng.integers(len(pictures)))])
        if args.props and job["scene"]:
            job["occlude"] = bool(rng.random() < args.occlude)
        job["warm"] = args.warm

    rows = []
    with ProcessPoolExecutor(args.workers, initializer=_init, initargs=(args.cctv_dataset, size, args.props)) as pool:
        for k, row in enumerate(pool.map(make, jobs, chunksize=8)):
            rows.append(row)
            if (k + 1) % 500 == 0:
                print(f"{k + 1}/{len(jobs)}", flush=True)
    with open(args.out / "meta.csv", "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    names = "\n".join(f"  {i}: {n}" for i, n in enumerate(classes))
    (args.out / "data.yaml").write_text(f"path: {args.out.resolve()}\ntrain: images/train\nval: images/val\nnames:\n{names}\n",
                                        encoding="utf-8")
    for split in ("train", "val"):
        sel = [r for r in rows if r["split"] == split]
        print(f"{split}: {len(sel)} images, {sum(r['boxes'] for r in sel)} boxes, "
              f"{sum(1 for r in sel if r['boxes'] == 0)} without a can")


if __name__ == "__main__":
    main()
