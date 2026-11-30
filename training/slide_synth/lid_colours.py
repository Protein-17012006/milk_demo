"""Lid ring colours: real store frames (answer-key lids) versus training pictures; and what a model calls
the hot and unknown lids.   python3 lid_colours.py WEIGHTS DATASET_DIR"""
import collections
import glob
import json
import random
import sys

import cv2
import numpy as np
from ultralytics import YOLO

random.seed(0)
NAMES = ["original145", "sourcream150", "cheese145", "hot160"]
SKIP = ("161432", "160932")


def ring_hsv(img):
    """Colour of the lid's flavour ring: the band between 0.7 and 0.95 of the ellipse that fills the crop,
    every pixel (no saturation cut: in the store light the ring is pale, and a cut leaves only the navy logo).
    Returns (hue as the angle of the mean hue vector, mean S, mean V) or None."""
    if img.size == 0 or min(img.shape[:2]) < 8:
        return None
    h, w = img.shape[:2]
    yy, xx = np.mgrid[0:h, 0:w]
    r = np.hypot((xx - (w - 1) / 2) / (w / 2), (yy - (h - 1) / 2) / (h / 2))
    band = (r > 0.7) & (r < 0.95)
    hsv = cv2.cvtColor(img, cv2.COLOR_BGR2HSV)[band].astype(float)
    if len(hsv) < 20:
        return None
    ang = hsv[:, 0] * np.pi / 90  # OpenCV hue 0-180 -> radians
    wgt = hsv[:, 1]  # grey pixels say nothing about hue
    hue = (np.degrees(np.arctan2((np.sin(ang) * wgt).sum(), (np.cos(ang) * wgt).sum())) % 360) / 2
    return np.array([hue, hsv[:, 1].mean(), hsv[:, 2].mean()])


def shrink(b, f=0.0):
    x0, y0, x1, y1 = b
    w, h = x1 - x0, y1 - y0
    return int(x0 + f * w), int(y0 + f * h), int(x1 - f * w), int(y1 - f * h)


def main():
    weights, dataset = sys.argv[1], sys.argv[2]
    keys = {"old": json.load(open("gt_store_view.json"))["cans"], "new": json.load(open("gt_store_view_1609.json"))["cans"]}
    frames = [f for f in sorted(glob.glob("test_frames/*")) if f.rsplit("_", 1)[-1][:6] not in SKIP]
    real = collections.defaultdict(list)
    for f in frames:
        key = keys["new" if f.rsplit("_", 1)[-1][:6] >= "161900" else "old"]
        img = cv2.imread(f)
        for e in key:
            if e["kind"] == "lid":
                x0, y0, x1, y1 = shrink(e["box"])
                s = ring_hsv(img[y0:y1, x0:x1])
                if s is not None:
                    real[e["cls"]].append(s)
    train = collections.defaultdict(list)
    files = sorted(glob.glob(f"{dataset}/labels/train/*.txt"))
    for lf in random.sample(files, min(800, len(files))):
        img = None
        for line in open(lf):
            c, x, y, w, h = line.split()
            c = int(c)
            x, y, w, h = (float(v) * 1280 for v in (x, y, w, h))
            if h > 0.8 * w or len(train[NAMES[c]]) >= 400:
                continue
            if img is None:
                img = cv2.imread(lf.replace("labels", "images").replace(".txt", ".jpg"))
            x0, y0, x1, y1 = shrink((x - w / 2, y - h / 2, x + w / 2, y + h / 2))
            s = ring_hsv(img[max(0, y0):y1, max(0, x0):x1])
            if s is not None:
                train[NAMES[c]].append(s)
    print("lid ring colour, median over lids (OpenCV H 0-180, S, V); n = lid crops")
    print("flavour        |   real  H    S    V    n |  train  H    S    V    n")
    for n in NAMES + ["unknown"]:
        cells = []
        for src in (real, train):
            a = np.array(src[n]) if src[n] else None
            cells.append("   none" if a is None else
                         f"{np.median(a[:, 0]):8.0f} {np.median(a[:, 1]):4.0f} {np.median(a[:, 2]):4.0f} {len(a):4d}")
        print(f"{n:14s} | {cells[0]} | {cells[1]}")
    # can sides: label-visible key boxes against tall training boxes; whole box, median H, mean S, mean V
    def body(img):
        if img.size == 0:
            return None
        hsv = cv2.cvtColor(img, cv2.COLOR_BGR2HSV).reshape(-1, 3).astype(float)
        return np.array([np.median(hsv[:, 0]), hsv[:, 1].mean(), hsv[:, 2].mean()])
    rb, tb = collections.defaultdict(list), collections.defaultdict(list)
    for f in frames[::3]:
        key = keys["new" if f.rsplit("_", 1)[-1][:6] >= "161900" else "old"]
        img = cv2.imread(f)
        for e in key:
            if e["kind"] == "label" and e["id"] not in ("G1", "G2", "N8", "N9", "L3"):
                x0, y0, x1, y1 = e["box"]
                s = body(img[y0:y1, x0:x1])
                if s is not None:
                    rb[e["cls"]].append(s)
    for lf in random.sample(files, min(500, len(files))):
        img = None
        for line in open(lf):
            c, x, y, w, h = line.split()
            c = int(c)
            x, y, w, h = (float(v) * 1280 for v in (x, y, w, h))
            if h < 1.4 * w or len(tb[NAMES[c]]) >= 300:
                continue
            if img is None:
                img = cv2.imread(lf.replace("labels", "images").replace(".txt", ".jpg"))
            s = body(img[max(0, int(y - h / 2)):int(y + h / 2), max(0, int(x - w / 2)):int(x + w / 2)])
            if s is not None:
                tb[NAMES[c]].append(s)
    print("can side colour (whole box: median H, mean S, mean V)")
    print("flavour        |   real  H    S    V    n |  train  H    S    V    n")
    for n in NAMES:
        cells = []
        for src in (rb, tb):
            a = np.array(src[n]) if src[n] else None
            cells.append("   none" if a is None else
                         f"{np.median(a[:, 0]):8.0f} {np.mean(a[:, 1]):4.0f} {np.mean(a[:, 2]):4.0f} {len(a):4d}")
        print(f"{n:14s} | {cells[0]} | {cells[1]}")
    if weights == "-":
        return
    model = YOLO(weights)
    calls = collections.defaultdict(collections.Counter)
    for f in frames:
        key = keys["new" if f.rsplit("_", 1)[-1][:6] >= "161900" else "old"]
        res = model.predict(cv2.imread(f), imgsz=2560, conf=0.25, verbose=False)[0]
        for e in key:
            if e["kind"] != "lid" or e["cls"] not in ("unknown", "hot160"):
                continue
            b0 = e["box"]
            for c, s, b in zip(res.boxes.cls, res.boxes.conf, res.boxes.xyxy):
                px, py = float(b[0] + b[2]) / 2, float(b[1] + b[3]) / 2
                if b0[0] <= px <= b0[2] and b0[1] <= py <= b0[3]:
                    calls[f"{e['id']} {e['cls']}"][model.names[int(c)]] += 1
    print("what the model calls the hot and unknown lids (class: count):")
    for k, v in sorted(calls.items()):
        print(" ", k, dict(v))


if __name__ == "__main__":
    main()
