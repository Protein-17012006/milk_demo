"""Score a can detector on the real store frames, per kind of can, against the agent's answer keys.

  python3 synth/eval_real.py WEIGHTS FRAMES_DIR GT_OLD GT_NEW [--imgsz 2560] [--conf 0.25] [--out scores.json]
      [--unknown-as LABEL]

GT_OLD (gt_store_view.json) holds for frames up to 16:04 on 2026-11-20, GT_NEW (gt_store_view_1609.json)
from 16:19 on; 16:09 and 16:14 are left out because a person stands in front of the stand.

Every key entry is one can. Groups:
  front     label in view on the stand (scored: right flavour / wrong flavour / missed)
  occluded  label partly hidden by the box in front (L3)
  glass     the two cans on the lower shelf, behind the cabinet glass (G1 G2, N8 N9)
  lid       only the lid in view, flavour known
  unknown   a lid of a flavour without a model: any detection there is a false alarm
  unknown as LABEL
            with --unknown-as LABEL, when the model has that class: the unknown cans, scored as cans of LABEL in a
            group of their own, so front, lid, glass and occluded still compare with a model without LABEL (v3)
  partial   not scored; a detection there is neither right nor wrong
A detection belongs to the key entry it overlaps most (IoU >= 0.3, or its centre inside the box); the best
scoring detection of an entry decides it. Detections that belong to no entry count as false alarms.
"""
from __future__ import annotations

import argparse
import collections
import json
import pathlib

import cv2
from ultralytics import YOLO

GLASS = {"G1", "G2", "N8", "N9"}
OCCLUDED = {"L3"}
SKIP = {"161432", "160932"}  # 16:14 and 16:09: a person in front of the stand
NEW_FROM = "161900"


def group(entry: dict) -> str:
    if entry["kind"] == "partial":
        return "partial"
    if entry.get("was_unknown"):  # --unknown-as: kept apart from the groups a model without the class is scored on
        return f"unknown as {entry['cls']}"
    if entry["cls"] == "unknown":
        return "unknown"
    if entry["id"] in GLASS:
        return "glass"
    if entry["id"] in OCCLUDED:
        return "occluded"
    return "lid" if entry["kind"] == "lid" else "front"


def iou(a, b) -> float:
    ix = max(0.0, min(a[2], b[2]) - max(a[0], b[0]))
    iy = max(0.0, min(a[3], b[3]) - max(a[1], b[1]))
    inter = ix * iy
    union = (a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - inter
    return inter / union if union else 0.0


def inside(box, pt) -> bool:
    return box[0] <= pt[0] <= box[2] and box[1] <= pt[1] <= box[3]


def score_frame(dets: list[tuple], key: list[dict]) -> tuple[dict, list]:
    """dets: (cls, conf, box). Returns per-entry outcome and the detections that belong to no entry."""
    owner = {}
    for i, (_, _, b) in enumerate(dets):
        centre = ((b[0] + b[2]) / 2, (b[1] + b[3]) / 2)
        best, best_v = None, 0.0
        for e in key:
            v = iou(b, e["box"])
            if v < 0.3 and inside(e["box"], centre):
                v = 0.3
            if v >= 0.3 and v > best_v:
                best, best_v = e["id"], v
        owner[i] = best
    outcome, stray = {}, []
    for e in key:
        mine = [dets[i] for i, o in owner.items() if o == e["id"]]
        if not mine:
            outcome[e["id"]] = "missed"
        else:
            cls = max(mine, key=lambda d: d[1])[0]
            outcome[e["id"]] = "right" if cls == e["cls"] else f"wrong:{cls}"
    for i, o in owner.items():
        if o is None:
            stray.append(dets[i])
    return outcome, stray


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("weights")
    p.add_argument("frames", type=pathlib.Path)
    p.add_argument("gt_old", type=pathlib.Path)
    p.add_argument("gt_new", type=pathlib.Path)
    p.add_argument("--imgsz", type=int, default=2560)
    p.add_argument("--conf", type=float, default=0.25)
    p.add_argument("--out", type=pathlib.Path, default=None)
    p.add_argument("--unknown-as", metavar="LABEL", default=None,
                   help="score answer-key cans of class unknown as cans of LABEL when the model has that class, "
                        "in a group of their own ('unknown as LABEL')")
    args = p.parse_args()
    keys = {"old": json.loads(args.gt_old.read_text(encoding="utf-8"))["cans"],
            "new": json.loads(args.gt_new.read_text(encoding="utf-8"))["cans"]}
    model = YOLO(args.weights)
    names = model.names
    if args.unknown_as and args.unknown_as in names.values():
        for key in keys.values():
            key[:] = [{**e, "cls": args.unknown_as, "was_unknown": True} if e["cls"] == "unknown" else e
                      for e in key]
    elif args.unknown_as:
        print(f"note: the model has no class {args.unknown_as}; unknown cans stay false-alarm areas")
    tally = collections.defaultdict(collections.Counter)  # (arrangement, group) -> outcome counts
    per_entry = collections.defaultdict(collections.Counter)
    strays = collections.Counter()
    frames = sorted(f for f in args.frames.iterdir() if f.suffix.lower() in (".png", ".jpg"))
    used = []
    for f in frames:
        hhmmss = f.stem.rsplit("_", 1)[-1]
        if hhmmss in SKIP:
            continue
        arrangement = "new" if hhmmss >= NEW_FROM else "old"
        res = model.predict(cv2.imread(str(f)), imgsz=args.imgsz, conf=args.conf, max_det=500, verbose=False)[0]
        dets = [(names[int(c)], float(s), [float(v) for v in b])
                for c, s, b in zip(res.boxes.cls, res.boxes.conf, res.boxes.xyxy)]
        outcome, stray = score_frame(dets, keys[arrangement])
        for e in keys[arrangement]:
            g = group(e)
            if g == "partial":
                continue
            o = outcome[e["id"]]
            if g == "unknown":
                o = "quiet" if o == "missed" else "false_alarm"
            tally[(arrangement, g)][o.split(":")[0]] += 1
            per_entry[f"{arrangement}:{e['id']}:{e['cls']}"][o] += 1
        strays[arrangement] += len(stray)
        used.append((f.name, arrangement))
    n_old = sum(1 for _, a in used if a == "old")
    n_new = len(used) - n_old
    print(f"weights {args.weights}  imgsz {args.imgsz}  conf {args.conf}")
    print(f"frames: old arrangement {n_old}, new arrangement {n_new}")
    width = max([9, *(len(g) for _, g in tally)])  # "unknown as bbq150" is wider than the other groups
    print(f"{'arrangement':12s} {'group':{width}s} {'right':>6s} {'wrong':>6s} {'missed':>6s}  share right")
    for (a, g), c in sorted(tally.items()):
        if g == "unknown":
            print(f"{a:12s} {g:{width}s} false alarms {c['false_alarm']} of {c['false_alarm'] + c['quiet']}")
            continue
        total = c["right"] + c["wrong"] + c["missed"]
        print(f"{a:12s} {g:{width}s} {c['right']:6d} {c['wrong']:6d} {c['missed']:6d}  {c['right'] / total:6.0%}")
    for a in ("old", "new"):
        n = n_old if a == "old" else n_new
        print(f"{a:12s} detections on no can of the key: {strays[a]} ({strays[a] / max(n, 1):.1f} per frame)")
    print("per can (outcome counts):")
    for k, c in sorted(per_entry.items()):
        print(f"  {k:28s} {dict(c)}")
    if args.out:
        args.out.write_text(json.dumps({"tally": {f"{a}:{g}": dict(c) for (a, g), c in tally.items()},
                                        "per_entry": {k: dict(c) for k, c in per_entry.items()},
                                        "strays": dict(strays), "frames": used}, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
