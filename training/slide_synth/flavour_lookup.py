"""A second opinion on each detection's flavour, the way Long's recogniser checks his YOLO: the nearest
vectors among crops of the training pictures, made with his embedding model. His code is only imported;
nothing is written into his databases.

  python synth/flavour_lookup.py DATASET DETECTIONS.csv FRAMES_DIR --carton-recognition DIR
         [--per-class 400] [--k 15] [--types]

Reference vectors: up to --per-class crops of every class, cut from the training pictures of DATASET by
their labels, and as many 'none' crops, random boxes from the pictures without a can. Every detection in
DETECTIONS.csv (from detect_frames.py) is cut from its frame in FRAMES_DIR the same way and compared
with all references; the --k nearest vote, weighted by similarity. Writes lookup.csv next to
DETECTIONS.csv: YOLO's class, the vote, the share of the vote and the best similarity.
"""
import argparse
import csv
import pathlib
import random
import sys
from collections import defaultdict

import cv2
import numpy as np


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("dataset", type=pathlib.Path)
    p.add_argument("detections", type=pathlib.Path)
    p.add_argument("frames", type=pathlib.Path)
    p.add_argument("--carton-recognition", required=True, help="Long's carton_recognition folder (embedder.py)")
    p.add_argument("--per-class", type=int, default=400)
    p.add_argument("--k", type=int, default=15)
    p.add_argument("--types", action="store_true", help="use his type model (embedder_types.pt)")
    args = p.parse_args()
    sys.path.insert(0, args.carton_recognition)
    from embedder import Embedder, crop_box  # noqa: PLC0415

    names = {}
    for line in (args.dataset / "data.yaml").read_text().split("names:\n")[1].splitlines():
        if ":" in line:
            i, n = line.split(":", 1)
            names[int(i)] = n.strip()
    rng = random.Random(0)
    labels = sorted((args.dataset / "labels" / "train").glob("*.txt"))
    rng.shuffle(labels)
    crops, tags, have = [], [], defaultdict(int)
    for lf in labels:
        if all(have[n] >= args.per_class for n in list(names.values()) + ["none"]):
            break
        image = cv2.imread(str(args.dataset / "images" / "train" / (lf.stem + ".jpg")))
        h, w = image.shape[:2]
        rows = [r.split() for r in lf.read_text().splitlines() if r.strip()]
        if not rows and have["none"] < args.per_class:
            for _ in range(8):
                bw = rng.uniform(40, 150)
                bh = bw * rng.uniform(0.5, 3.0)
                x0, y0 = rng.uniform(0, w - bw), rng.uniform(0, max(1, h - bh))
                crops.append(crop_box(image, (x0, y0, x0 + bw, y0 + bh)))
                tags.append("none")
                have["none"] += 1
        for c, cx, cy, bw, bh in rows:
            n = names[int(c)]
            if have[n] >= args.per_class or float(bw) * w < 20:
                continue
            cx, cy, bw, bh = float(cx) * w, float(cy) * h, float(bw) * w, float(bh) * h
            crops.append(crop_box(image, (cx - bw / 2, cy - bh / 2, cx + bw / 2, cy + bh / 2)))
            tags.append(n)
            have[n] += 1
    print("reference crops:", dict(have), flush=True)
    emb = Embedder(types=args.types)
    ref = emb.embed(crops)
    tags = np.array(tags)

    rows = list(csv.DictReader(open(args.detections)))
    frames = {}
    q = []
    for r in rows:
        if r["frame"] not in frames:
            frames[r["frame"]] = cv2.imread(str(args.frames / r["frame"]))
        q.append(crop_box(frames[r["frame"]], tuple(float(r[k]) for k in ("x0", "y0", "x1", "y1"))))
    vec = emb.embed(q)
    sim = vec @ ref.T
    out = []
    for r, s in zip(rows, sim):
        top = np.argsort(-s)[:args.k]
        votes = defaultdict(float)
        for i in top:
            votes[tags[i]] += float(s[i])
        best = max(votes, key=votes.get)
        out.append(dict(frame=r["frame"], n=r["n"], yolo=r["cls"], lookup=best,
                        share=round(votes[best] / sum(votes.values()), 2), best_sim=round(float(s[top[0]]), 3)))
    with open(args.detections.with_name("lookup.csv"), "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(out[0]))
        w.writeheader()
        w.writerows(out)
    agree = sum(o["yolo"] == o["lookup"] for o in out)
    print(f"{len(out)} detections: lookup names the same flavour as YOLO for {agree}, "
          f"'none' for {sum(o['lookup'] == 'none' for o in out)}", flush=True)


if __name__ == "__main__":
    main()
