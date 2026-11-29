"""Fine-tune the live Slide can detector overnight, from the live weights, on the dataset slide_dataset built.

    python -m training.store_view.slide_train --data D/data.yaml --base live.pt --out OUT
        [--hours 4] [--deadline 05:30] [--vram-gb 16] [--min-free-gb 18] [--batch 8]
    python -m training.store_view.slide_train names --base live.pt --out names.json

The counting worker shares the GPU, so this process caps its own VRAM and does not start when less than
`--min-free-gb` is free, or when the run would not finish before `--deadline` (the next time that clock reads, less a
margin). Exit codes: 0 trained; 2 the data.yaml names differ from the base weights' names; 3 GPU busy or no time left
(train.json says why). Hue and saturation are never jittered: the Slide flavours differ by colour.
"""

from __future__ import annotations

import argparse
import csv
import json
import shutil
import subprocess
import sys
from datetime import datetime, time, timedelta
from pathlib import Path

from training.store_view.slide_dataset import read_names

GPU_BUSY_EXIT = 3
NAMES_DIFFER_EXIT = 2
SMI_QUERY = ["nvidia-smi", "--query-gpu=memory.total,memory.used", "--format=csv,noheader,nounits"]


def free_gb(smi_csv: str) -> float:
    """GiB free on GPU 0 from `nvidia-smi --query-gpu=memory.total,memory.used --format=csv,noheader,nounits`."""
    line = next(ln for ln in smi_csv.splitlines() if ln.strip())
    total, used = (float(v) for v in line.split(","))
    return round((total - used) / 1024, 1)


def hours_left(now: datetime, deadline: time, cap: float, margin_min: int = 45) -> float:
    """Hours until the next time the clock reads `deadline` (today's if later than now, else tomorrow's), less the
    margin, at most `cap`; 0 when nothing is left."""
    end = datetime.combine(now.date(), deadline, tzinfo=now.tzinfo)
    if end <= now:
        end += timedelta(days=1)
    hours = (end - now).total_seconds() / 3600 - margin_min / 60
    return min(cap, hours) if hours > 0 else 0.0


def train(data_yaml: Path, base: Path, out: Path, hours: float, vram_gb: float, batch: int = 8, seed: int = 0) -> Path:
    """Fine-tune `base` on `data_yaml` for at most `hours`; the best weights (else the last) become out/slide.pt."""
    import torch  # first: see server/milk/torch_first.py
    from ultralytics import YOLO

    total_gb = torch.cuda.get_device_properties(0).total_memory / 1024**3
    torch.cuda.set_per_process_memory_fraction(min(1.0, vram_gb / total_gb))
    YOLO(str(base)).train(
        data=str(data_yaml),
        imgsz=1280,
        time=hours,
        batch=batch,
        hsv_h=0.0,
        hsv_s=0.0,
        seed=seed,
        deterministic=True,
        workers=8,
        project=str(out),
        name="train",
        exist_ok=True,
        plots=False,
    )
    weights = Path(out) / "train" / "weights"
    chosen = weights / "best.pt" if (weights / "best.pt").exists() else weights / "last.pt"
    result = Path(out) / "slide.pt"
    shutil.copyfile(chosen, result)
    return result


def base_names(base: Path) -> list[str]:
    """The class names of the weights, in index order."""
    import torch  # noqa: F401  (first: see server/milk/torch_first.py)
    from ultralytics import YOLO

    names = YOLO(str(base)).names
    return [names[i] for i in sorted(names)] if isinstance(names, dict) else list(names)


def _nvidia_smi() -> str:
    return subprocess.run(SMI_QUERY, capture_output=True, text=True, check=True).stdout


def _epochs(out: Path) -> int | None:
    results = Path(out) / "train" / "results.csv"
    if not results.exists():
        return None
    with results.open(newline="", encoding="utf-8") as f:
        return max(sum(1 for _ in csv.reader(f)) - 1, 0)


def main(argv: list[str] | None = None, now: datetime | None = None, smi=_nvidia_smi) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv[:1] == ["names"]:
        p = argparse.ArgumentParser(prog="slide_train names")
        p.add_argument("--base", type=Path, required=True)
        p.add_argument("--out", type=Path, required=True)
        a = p.parse_args(argv[1:])
        a.out.parent.mkdir(parents=True, exist_ok=True)
        a.out.write_text(json.dumps(base_names(a.base)), encoding="utf-8")
        return 0

    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--data", type=Path, required=True)
    p.add_argument("--base", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--hours", type=float, default=4)
    p.add_argument("--deadline", default="05:30", help="HH:MM, the next time the clock reads it")
    p.add_argument("--vram-gb", type=float, default=16)
    p.add_argument("--min-free-gb", type=float, default=18)
    p.add_argument("--batch", type=int, default=8)
    a = p.parse_args(argv)

    names = base_names(a.base)
    if read_names(a.data) != names:
        print(f"data.yaml names {read_names(a.data)} differ from the base weights' names {names}", file=sys.stderr)
        raise SystemExit(NAMES_DIFFER_EXIT)

    a.out.mkdir(parents=True, exist_ok=True)
    free = free_gb(smi())
    hours = hours_left(now or datetime.now(), time.fromisoformat(a.deadline), a.hours)
    info = {"hours": hours, "epochs": None, "batch": a.batch, "names": names, "base": str(a.base), "free_gb": free}
    reason = None
    if free < a.min_free_gb:
        reason = f"GPU busy: {free} GB free, {a.min_free_gb} GB needed"
    elif hours <= 0:
        reason = f"no time left before {a.deadline}"
    if reason:
        info["reason"] = reason
        (a.out / "train.json").write_text(json.dumps(info, indent=2), encoding="utf-8")
        print(reason, file=sys.stderr)
        raise SystemExit(GPU_BUSY_EXIT)

    (a.out / "train.json").write_text(json.dumps(info, indent=2), encoding="utf-8")
    train(a.data, a.base, a.out, hours, a.vram_gb, a.batch)
    info["epochs"] = _epochs(a.out)
    (a.out / "train.json").write_text(json.dumps(info, indent=2), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
