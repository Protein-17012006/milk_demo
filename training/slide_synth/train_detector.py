"""Train a YOLO detector on a dataset written by compose_dataset.py, then score it on the validation images.

  python3 synth/train_detector.py DATASET RUN_DIR [--model yolo26s.pt] [--hours 1.0] [--imgsz 1280] [--batch 12]

Trains for a fixed time (Ultralytics picks the number of passes to fit it), copies the best weights to
RUN_DIR/best.pt and writes RUN_DIR/scores.json (precision, recall, mAP50, mAP50-95, overall and per class).
Start it outside the terminal so a closed session does not stop it, for example
  systemd-run --user --unit=slide-train --collect -p WorkingDirectory=$PWD python3 synth/train_detector.py ...
"""
import argparse
import json
import pathlib
import shutil

from ultralytics import YOLO


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("dataset", type=pathlib.Path)
    p.add_argument("run_dir", type=pathlib.Path)
    p.add_argument("--model", default="yolo26s.pt")
    p.add_argument("--hours", type=float, default=1.0)
    p.add_argument("--imgsz", type=int, default=1280)
    p.add_argument("--batch", type=int, default=12)
    p.add_argument("--workers", type=int, default=12)
    args = p.parse_args()
    data = str((args.dataset / "data.yaml").resolve())
    run_dir = args.run_dir.resolve()

    model = YOLO(args.model)
    try:
        model.train(data=data, imgsz=args.imgsz, time=args.hours, batch=args.batch, workers=args.workers,
                    project=str(run_dir), name="train", exist_ok=True, seed=0, plots=True)
    except Exception as err:  # keep whatever was learnt before a failure
        print("training stopped early:", repr(err), flush=True)
    weights = run_dir / "train" / "weights"
    best = weights / "best.pt" if (weights / "best.pt").exists() else weights / "last.pt"
    shutil.copy2(best, run_dir / "best.pt")

    m = YOLO(str(run_dir / "best.pt")).val(data=data, imgsz=args.imgsz, batch=16, workers=8, plots=False,
                                           project=str(run_dir), name="val", exist_ok=True, verbose=False)
    names = m.names
    scores = {"all": {"precision": float(m.box.mp), "recall": float(m.box.mr), "mAP50": float(m.box.map50),
                      "mAP50-95": float(m.box.map)}, "per_class": {}}
    for i, c in enumerate(m.box.ap_class_index):
        p_, r_, ap50, ap = m.box.class_result(i)
        scores["per_class"][names[int(c)]] = {"precision": float(p_), "recall": float(r_), "mAP50": float(ap50),
                                              "mAP50-95": float(ap)}
    (run_dir / "scores.json").write_text(json.dumps(scores, indent=2))
    print(json.dumps(scores, indent=2), flush=True)


if __name__ == "__main__":
    main()
