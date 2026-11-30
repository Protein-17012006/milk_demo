"""Fine-tune the live Slide can detector overnight, from the live weights, on the dataset slide_dataset built.

    python -m training.store_view.slide_train --data D/data.yaml --base live.pt --out OUT
        [--hours 4] [--min-hours 4] [--deadline 05:30] [--vram-gb 16] [--min-free-gb 18] [--batch 8]
    python -m training.store_view.slide_train names --base live.pt --out names.json
    python -m training.store_view.slide_train val --weights W --data D --out val.json   (mAP50 per class)

The counting worker shares the GPU, so this process caps its own VRAM and does not start when less than
`--min-free-gb` is free, or when fewer than `--min-hours` (default: `--hours`) are left before `--deadline` (the next
time that clock reads, less a margin): a run trains its full hours or waits for another night. Exit codes: 0 trained;
2 the data.yaml names differ from the base weights' names (--allow-appended-classes lets it add classes after them); 3 GPU busy or not enough time left (train.json says why).
Hue and saturation are never jittered: the Slide flavours differ by colour.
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


class GpuUnreadable(Exception):
    """GPU memory could not be read (nvidia-smi missing or failing, malformed output, torch without CUDA)."""


def free_gb(smi_csv: str) -> float:
    """GiB free on GPU 0 from `nvidia-smi --query-gpu=memory.total,memory.used --format=csv,noheader,nounits`."""
    lines = [ln for ln in smi_csv.splitlines() if ln.strip()]
    if not lines:
        raise GpuUnreadable("nvidia-smi printed nothing")
    try:
        total, used = (float(v) for v in lines[0].split(","))
    except ValueError:
        raise GpuUnreadable(f"unexpected nvidia-smi line {lines[0]!r}") from None
    return round((total - used) / 1024, 1)


def hours_left(now: datetime, deadline: time, cap: float, margin_min: int = 45) -> float:
    """Hours until the next time the clock reads `deadline` (today's if later than now, else tomorrow's), less the
    margin, at most `cap`; 0 when nothing is left."""
    end = datetime.combine(now.date(), deadline, tzinfo=now.tzinfo)
    if end <= now:
        end += timedelta(days=1)
    hours = (end - now).total_seconds() / 3600 - margin_min / 60
    return min(cap, hours) if hours > 0 else 0.0


def train_run(
    data_yaml: Path, base: Path, out: Path, hours: float, vram_gb: float, batch: int = 8, seed: int = 0
) -> tuple[Path | None, str | None]:
    """Fine-tune `base`; returns (out/slide.pt or None, repr of the error that stopped the run or None). When the run
    raises half-way, the best (else last) checkpoint it wrote is still kept."""
    import torch  # first: see server/milk/torch_first.py
    from ultralytics import YOLO

    try:
        total_gb = torch.cuda.get_device_properties(0).total_memory / 1024**3
        torch.cuda.set_per_process_memory_fraction(min(1.0, vram_gb / total_gb))
    except Exception as err:
        raise GpuUnreadable(str(err)) from err
    stopped = None
    try:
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
    except Exception as err:  # CUDA OOM, a dataloader error: keep what was learnt so far
        stopped = repr(err)
    weights = Path(out) / "train" / "weights"
    chosen = next((w for w in (weights / "best.pt", weights / "last.pt") if w.exists()), None)
    if chosen is None:
        return None, stopped
    result = Path(out) / "slide.pt"
    shutil.copyfile(chosen, result)
    return result, stopped


def train(data_yaml: Path, base: Path, out: Path, hours: float, vram_gb: float, batch: int = 8, seed: int = 0) -> Path:
    """Fine-tune `base` on `data_yaml` for at most `hours`; the best weights (else the last) become out/slide.pt."""
    result, stopped = train_run(data_yaml, base, out, hours, vram_gb, batch, seed)
    if result is None:
        raise RuntimeError(f"training left no checkpoint: {stopped}")
    return result


def base_names(base: Path) -> list[str]:
    """The class names of the weights, in index order."""
    import torch  # noqa: F401  (first: see server/milk/torch_first.py)
    from ultralytics import YOLO

    names = YOLO(str(base)).names
    return [names[i] for i in sorted(names)] if isinstance(names, dict) else list(names)


def names_match(data_names: list[str], base_names: list[str], appended: bool) -> bool:
    """Equal names, or (appended) the base names are the shorter, first part of the data names."""
    if data_names == base_names:
        return True
    return appended and len(base_names) < len(data_names) and data_names[: len(base_names)] == base_names


def per_class_map(weights: Path, data: Path, out: Path) -> dict[str, float | None]:
    """Validate `weights` on `data` at 1280 and write {class name: mAP50} to `out`; a class with no val
    instances gets None (null)."""
    import torch  # noqa: F401  (first: see server/milk/torch_first.py)
    from ultralytics import YOLO

    model = YOLO(str(weights))
    results = model.val(data=str(data), imgsz=1280, plots=False)
    names = model.names
    names = [names[i] for i in sorted(names)] if isinstance(names, dict) else list(names)
    # ap50 has one entry per class present in the val labels, in ap_class_index order, not one per class id
    found = {int(i): float(ap) for i, ap in zip(results.box.ap_class_index, results.box.ap50, strict=True)}
    scores = {n: found.get(i) for i, n in enumerate(names)}
    Path(out).parent.mkdir(parents=True, exist_ok=True)
    Path(out).write_text(json.dumps(scores, indent=1), encoding="utf-8")
    return scores


def _nvidia_smi() -> str:
    try:
        return subprocess.run(SMI_QUERY, capture_output=True, text=True, check=True).stdout
    except (OSError, subprocess.CalledProcessError) as err:
        raise GpuUnreadable(str(err)) from err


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

    if argv[:1] == ["val"]:
        p = argparse.ArgumentParser(prog="slide_train val")
        p.add_argument("--weights", type=Path, required=True)
        p.add_argument("--data", type=Path, required=True)
        p.add_argument("--out", type=Path, required=True)
        a = p.parse_args(argv[1:])
        per_class_map(a.weights, a.data, a.out)
        return 0

    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--data", type=Path, required=True)
    p.add_argument("--base", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--hours", type=float, default=4)
    p.add_argument("--min-hours", type=float, help="hours that must be left before the deadline; default --hours")
    p.add_argument("--deadline", default="05:30", help="HH:MM, the next time the clock reads it")
    p.add_argument("--vram-gb", type=float, default=16)
    p.add_argument("--min-free-gb", type=float, default=18)
    p.add_argument("--batch", type=int, default=8)
    p.add_argument(
        "--allow-appended-classes", action="store_true", help="data.yaml may add classes after the base weights' own"
    )
    a = p.parse_args(argv)

    names = base_names(a.base)
    data_names = read_names(a.data)
    if not names_match(data_names, names, a.allow_appended_classes):
        print(f"data.yaml names {data_names} differ from the base weights' names {names}", file=sys.stderr)
        raise SystemExit(NAMES_DIFFER_EXIT)

    a.out.mkdir(parents=True, exist_ok=True)
    hours = hours_left(now or datetime.now(), time.fromisoformat(a.deadline), a.hours)
    info = {"hours": hours, "epochs": None, "batch": a.batch, "names": names, "base": str(a.base), "free_gb": None}

    def fail(reason: str, code: int) -> None:
        info["reason"] = reason
        (a.out / "train.json").write_text(json.dumps(info, indent=2), encoding="utf-8")
        print(reason, file=sys.stderr)
        raise SystemExit(code)

    try:
        free = free_gb(smi())
    except GpuUnreadable as err:
        fail(f"cannot read GPU memory: {err}", 1)
    info["free_gb"] = free
    min_hours = a.hours if a.min_hours is None else a.min_hours
    reason = None
    if free < a.min_free_gb:
        reason = f"GPU busy: {free} GB free, {a.min_free_gb} GB needed"
    elif hours <= 0:
        reason = f"no time left before {a.deadline}"
    elif hours < min_hours:
        reason = f"{hours:.2f} h left before {a.deadline} (less the margin), {min_hours:g} h needed"
    if reason:
        fail(reason, GPU_BUSY_EXIT)

    (a.out / "train.json").write_text(json.dumps(info, indent=2), encoding="utf-8")
    try:
        result, stopped = train_run(a.data, a.base, a.out, hours, a.vram_gb, a.batch)
    except GpuUnreadable as err:
        fail(f"cannot read GPU memory: {err}", 1)
    info["epochs"] = _epochs(a.out)
    if stopped:
        info["stopped_early"] = stopped
    (a.out / "train.json").write_text(json.dumps(info, indent=2), encoding="utf-8")
    if result is None:
        print(f"training stopped with no checkpoint: {stopped}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
