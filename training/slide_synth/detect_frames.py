"""Run a trained can detector on camera frames: numbered boxes drawn, counts per class.

  python3 synth/detect_frames.py WEIGHTS OUT FRAME [FRAME ...] [--imgsz 2560] [--conf 0.25]
          [--crop X0 Y0 X1 Y1] [--zoom 2]

--imgsz is the size the longer side is scaled to. With 2560 a 2560x1440 store frame keeps its own
pixels, so cans there (60-75 px wide) are as large as in the 1280x1280 training pictures (40-110 px).
Writes OUT/FRAME.jpg (the whole frame, or only --crop enlarged by --zoom) with every box numbered,
OUT/detections.csv (frame, number, class, confidence, box) and OUT/counts.csv (frame, count per class).
"""
import argparse
import csv
import pathlib

import cv2
from ultralytics import YOLO

COLOURS = [(0, 140, 255), (60, 200, 60), (0, 220, 255), (40, 40, 230), (200, 120, 40), (200, 60, 200)]


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("weights")
    p.add_argument("out", type=pathlib.Path)
    p.add_argument("frames", nargs="+")
    p.add_argument("--imgsz", type=int, default=2560)
    p.add_argument("--conf", type=float, default=0.25)
    p.add_argument("--crop", type=int, nargs=4, default=None)
    p.add_argument("--zoom", type=float, default=2.0)
    args = p.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    model = YOLO(args.weights)
    names = model.names
    det_rows, count_rows = [], []
    for f in args.frames:
        img = cv2.imread(f)
        res = model.predict(img, imgsz=args.imgsz, conf=args.conf, max_det=500, verbose=False)[0]
        counts = {names[i]: 0 for i in sorted(names)}
        x0, y0 = (args.crop[0], args.crop[1]) if args.crop else (0, 0)
        view = img[args.crop[1]:args.crop[3], args.crop[0]:args.crop[2]].copy() if args.crop else img.copy()
        z = args.zoom if args.crop else 1.0
        if z != 1.0:
            view = cv2.resize(view, None, fx=z, fy=z, interpolation=cv2.INTER_CUBIC)
        order = sorted(range(len(res.boxes)), key=lambda i: (float(res.boxes.xyxy[i][1]), float(res.boxes.xyxy[i][0])))
        for n, i in enumerate(order, 1):
            c = int(res.boxes.cls[i])
            conf = float(res.boxes.conf[i])
            bx0, by0, bx1, by1 = (float(v) for v in res.boxes.xyxy[i])
            counts[names[c]] += 1
            det_rows.append(dict(frame=pathlib.Path(f).name, n=n, cls=names[c], conf=round(conf, 3),
                                 x0=round(bx0), y0=round(by0), x1=round(bx1), y1=round(by1)))
            pt0 = (int((bx0 - x0) * z), int((by0 - y0) * z))
            pt1 = (int((bx1 - x0) * z), int((by1 - y0) * z))
            colour = COLOURS[c % len(COLOURS)]
            cv2.rectangle(view, pt0, pt1, colour, 2)
            label = f"{n}:{names[c][:4]} {conf:.2f}"
            cv2.putText(view, label, (pt0[0] + 1, pt0[1] + 13), cv2.FONT_HERSHEY_SIMPLEX, 0.45, (0, 0, 0), 3)
            cv2.putText(view, label, (pt0[0] + 1, pt0[1] + 13), cv2.FONT_HERSHEY_SIMPLEX, 0.45, colour, 1)
        cv2.imwrite(str(args.out / (pathlib.Path(f).stem + ".jpg")), view, [cv2.IMWRITE_JPEG_QUALITY, 90])
        count_rows.append(dict(frame=pathlib.Path(f).name, **counts))
        print(pathlib.Path(f).name, counts, flush=True)
    for name, rows in (("detections.csv", det_rows), ("counts.csv", count_rows)):
        if rows:
            with open(args.out / name, "w", newline="") as fh:
                w = csv.DictWriter(fh, fieldnames=list(rows[0]))
                w.writeheader()
                w.writerows(rows)


if __name__ == "__main__":
    main()
