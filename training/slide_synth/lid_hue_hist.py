"""Share of lids per hue band, real frames against a training set.  python3 lid_hue_hist.py DATASET_DIR"""
import collections
import glob
import json
import random
import sys

import cv2
import numpy as np

sys.path.insert(0, __file__.rsplit("/", 1)[0])
from lid_colours import NAMES, SKIP, ring_hsv  # noqa: E402

BANDS = [("pink 300-4", lambda h: h >= 150 or h < 2), ("red 4-24", lambda h: 2 <= h < 12),
         ("orange 24-44", lambda h: 12 <= h < 22), ("yellow 44-70", lambda h: 22 <= h < 35),
         ("green 70-160", lambda h: 35 <= h < 80), ("cyan/blue 160-260", lambda h: 80 <= h < 130),
         ("violet 260-300", lambda h: 130 <= h < 150)]


def bands(hues):
    out = []
    for name, f in BANDS:
        out.append(sum(1 for h in hues if f(h)) / max(len(hues), 1))
    return out


def main():
    random.seed(0)
    keys = {"old": json.load(open("gt_store_view.json"))["cans"], "new": json.load(open("gt_store_view_1609.json"))["cans"]}
    real = collections.defaultdict(list)
    for f in sorted(glob.glob("test_frames/*")):
        t = f.rsplit("_", 1)[-1][:6]
        if t in SKIP:
            continue
        img = cv2.imread(f)
        for e in keys["new" if t >= "161900" else "old"]:
            if e["kind"] == "lid":
                x0, y0, x1, y1 = e["box"]
                s = ring_hsv(img[y0:y1, x0:x1])
                if s is not None:
                    real[e["cls"]].append(s[0])
    train = collections.defaultdict(list)
    files = sorted(glob.glob(f"{sys.argv[1]}/labels/train/*.txt"))
    for lf in random.sample(files, min(800, len(files))):
        img = None
        for line in open(lf):
            c, x, y, w, h = line.split()
            x, y, w, h = (float(v) * 1280 for v in (x, y, w, h))
            if h > 0.8 * w:
                continue
            if img is None:
                img = cv2.imread(lf.replace("labels", "images").replace(".txt", ".jpg"))
            s = ring_hsv(img[max(0, int(y - h / 2)):int(y + h / 2), max(0, int(x - w / 2)):int(x + w / 2)])
            if s is not None:
                train[NAMES[int(c)]].append(s[0])
    print("share of lids per hue band:   " + " | ".join(n for n, _ in BANDS))
    for n in NAMES + ["unknown"]:
        for label, src in (("real ", real), ("train", train)):
            if src[n]:
                print(f"{label} {n:13s} n={len(src[n]):4d}  " + "  ".join(f"{v:5.0%}" for v in bands(src[n])))


if __name__ == "__main__":
    main()
