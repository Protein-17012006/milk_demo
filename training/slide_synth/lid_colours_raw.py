"""Lid ring colour straight from can_scenes.py renders (before compose_dataset.py), per flavour.
  python3 lid_colours_raw.py SCENES_DIR"""
import collections
import glob
import json
import sys

import cv2
import numpy as np

sys.path.insert(0, __file__.rsplit("/", 1)[0])
from lid_colours import ring_hsv  # noqa: E402


def main():
    out = collections.defaultdict(list)
    for jf in sorted(glob.glob(f"{sys.argv[1]}/*.json")):
        meta = json.load(open(jf))
        img = cv2.imread(jf[:-5] + ".png", cv2.IMREAD_UNCHANGED)
        if img is None:
            continue
        bgr = img[..., :3].astype(np.float32)
        a = img[..., 3:4].astype(np.float32) / 255
        bgr = (bgr * a + 128 * (1 - a)).astype(np.uint8)  # over mid grey
        for can in meta["cans"]:
            if not can["lid_facing"]:
                continue
            pts = np.array(can["lid"])
            x0, y0 = pts.min(0).astype(int)
            x1, y1 = pts.max(0).astype(int)
            if x0 < 0 or y0 < 0 or x1 >= bgr.shape[1] or y1 >= bgr.shape[0] or x1 - x0 < 20:
                continue
            s = ring_hsv(bgr[y0:y1, x0:x1])
            if s is not None:
                out[can["name"]].append(s)
    for n, v in sorted(out.items()):
        a = np.array(v)
        print(f"{n:14s} H {np.median(a[:, 0]):4.0f}  S {np.median(a[:, 1]):4.0f}  V {np.median(a[:, 2]):4.0f}  n {len(a)}")


if __name__ == "__main__":
    main()
