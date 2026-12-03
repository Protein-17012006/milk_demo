"""What a training run leaves behind: a release folder the part 1 door picks up, or a one-line "Stopped" row.

    python -m ops.cycle_result make --root C:\\Users\\huyho\\Datagent --camera CAM-S01-A --run train-20261203-2200

Standard library only (and milk.release, which is too): this runs in the job runner's venv. A release folder is
never overwritten; making one changes nothing about what is live. A run makes at most one release: `make` run again
for the same run returns the release it made before. The folder is put together in the run's folder and renamed into
releases/, so it is there complete or not at all (the door registers every folder of releases/ holding a release.json).
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import time
from datetime import datetime
from pathlib import Path

from milk import release
from ops.cycle_state import Layout, RunState, read_run

TRAINING_FIELDS = ("label_frames", "labellers", "training_run", "quick_numbers", "label_free_check")
STAGING_DIR = "release.staging"  # in the run's folder: where its release is put together before it is moved
RESULT_FILE = "result.json"
_REASON_LIMIT = 300  # as ops.runner cuts the reasons it writes
_SLIDE_PART = re.compile(r"\+slide-v(\d+)(real-\d+(?:-\d+)?)?$")


def next_release_id(live_id: str, day: str, existing: set[str]) -> str:
    """The live id with its `+slide-…` part replaced: v3 -> v4real-<day>, v<n>real-<d> -> v<n+1>real-<day>."""
    match = _SLIDE_PART.search(live_id)
    if match:
        base = live_id[: match.start()]
        number = int(match.group(1)) + 1 if match.group(2) else 4  # the first real-data release follows synthetic v3
    else:
        base, number = live_id, 4
    candidate = f"{base}+slide-v{number}real-{day}"
    taken, n = candidate, 1
    while taken in existing:
        n += 1
        taken = f"{candidate}-{n}"
    return taken


SYSTEM_LABELLER = "keep"  # the system's name on the frames it closed: backend/keep.KEPT_BY (a test keeps them equal)


def label_counts(used_audits: dict[str, str]) -> tuple[int, int]:
    """(frames answered, distinct people who labelled them). A frame the system closed counts as a frame; the system
    is not a person."""
    return len(used_audits), len({who for who in used_audits.values() if who and who != SYSTEM_LABELLER})


def _round(value):
    return None if value is None else round(value, 3)


def quick_numbers(gate: dict) -> dict:
    live, new = gate["live"]["pooled"], gate["new"]["pooled"]
    return {
        "first": gate["first"],
        "found": {"live": _round(live.get("found")), "new": _round(new.get("found"))},
        "flavour": {"live": _round(live.get("flavour")), "new": _round(new.get("flavour"))},
        "s2_known": gate.get("s2_known"),
        "notes": list(gate.get("notes") or []),
    }


def _rename(source: Path, target: Path, tries: int = 10, wait_s: float = 0.5) -> None:
    """os.rename, tried again while Windows refuses it (a virus scan of the new weights can hold the folder a moment)."""
    for attempt in range(tries):
        try:
            os.rename(source, target)
            return
        except PermissionError:
            if attempt == tries - 1:
                raise
            time.sleep(wait_s)


def write_release(
    releases: Path,
    base: release.Release,
    release_id: str,
    weights: Path,
    run_id: str,
    used_audits: dict,
    gate: dict,
    staging: Path,
    label_free_check: bool = False,
) -> Path:
    """The release folder of a run that passed: the base release's settings with its new weights. It is put together
    under `staging` (on the same volume, outside releases/), whatever an earlier attempt left there removed first, and
    renamed into releases/ once complete; release.json names the weights at their final place."""
    folder = Path(releases) / release_id
    if folder.exists():
        raise FileExistsError(f"{folder} exists: a release is never overwritten")
    staging = Path(staging)
    shutil.rmtree(staging, ignore_errors=True)
    part = staging / release_id
    part.mkdir(parents=True)
    try:
        shutil.copy2(weights, part / "slide.pt")
        frames, labellers = label_counts(used_audits)
        body = {
            "id": release_id,
            "parent": base.id,
            "kind": "detector",
            "env": {**base.env, "MILK_SLIDE_WEIGHTS": (folder / "slide.pt").as_posix()},
            "criteria": dict(release.DEFAULT_CRITERIA["detector"]),
            "created_at": datetime.now().astimezone().isoformat(timespec="seconds"),
            "label_frames": frames,
            "labellers": labellers,
            "training_run": run_id,
            "quick_numbers": quick_numbers(gate),
        }
        if label_free_check:  # milk-ops compares this release without labels
            body["label_free_check"] = True
        (part / release.RELEASE_FILE).write_text(json.dumps(body, indent=1, ensure_ascii=False), encoding="utf-8")
        release.load_release(staging, release_id)  # the worker's own reader must accept what was written
        folder.parent.mkdir(parents=True, exist_ok=True)
        _rename(part, folder)
    finally:
        shutil.rmtree(staging, ignore_errors=True)
    return folder


def made_by(releases: Path, run_id: str, named: str | None = None) -> str | None:
    """The release the run made already: the one `named` (its result.json's), else any of releases/, whose release.json
    loads and names the run as its training_run; None when there is none."""
    for release_id in ([named] if named else []) + release.release_ids(releases):
        try:
            release.load_release(releases, release_id)
            raw = json.loads((Path(releases) / release_id / release.RELEASE_FILE).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if raw.get("training_run") == run_id:
            return release_id
    return None


def _one_line(text: str) -> str:
    return " ".join(str(text).split())[:_REASON_LIMIT]


def _last_line_first(output: str) -> str:
    """A step's output with its last line first, as cycle._failure puts an error: that line says why (the CLI's
    error, "no usable day"), and the row's 300 characters would lose it after the other lines (R65)."""
    lines = [line for line in output.splitlines() if line.strip()]
    return output if len(lines) < 2 else f"{lines[-1]}\n{output}"


def stopped_row(run: RunState, live_id: str, now: str) -> dict:
    """The Model page's row for a run that did not make a release, saying why with the numbers."""
    outcome = run.outcome or {}
    if run.status == "failed" or not outcome:
        reason = f"Training {run.id} stopped at {run.step}: {run.error}"
        numbers = None
    else:
        detail = outcome.get("detail") or {}
        step = outcome.get("step")
        failures = detail.get("failures")
        if failures:
            text = "; ".join(str(f) for f in failures)
        else:
            output = detail.get("output")
            text = _last_line_first("\n".join(output) if isinstance(output, list) else str(output or ""))
        reason = f"Training {run.id}: " + ("gate 1: " if step == "gate1" else "") + text
        numbers = quick_numbers(detail) if step == "gate" and "live" in detail and "new" in detail else None
    row = {
        "status": "stopped",
        "kind": "detector",
        "parent": live_id,
        "created_at": now,
        "training_run": run.id,
        "stopped_reason": _one_line(reason),
    }
    if numbers is not None:
        row["quick_numbers"] = numbers
    return row


def _result_release(run_dir: Path) -> str | None:
    try:
        return json.loads((run_dir / RESULT_FILE).read_text(encoding="utf-8")).get("release")
    except (OSError, ValueError, AttributeError):
        return None


def _write_result(run_dir: Path, release_id: str) -> None:
    path = run_dir / RESULT_FILE
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps({"release": release_id}), encoding="utf-8")
    os.replace(tmp, path)


def make(root: Path, camera: str, run_id: str, label_free_check: bool = False) -> str:
    """The run's release (made now, or the one it made before) and runs/<id>/result.json naming it. Its parent and
    settings are the run's base release, the one stage 2 trained from (R44), whatever is live now."""
    layout = Layout(Path(root), camera)
    run_dir = layout.runs / run_id
    run = read_run(layout, run_id)
    made = made_by(layout.releases, run_id, _result_release(run_dir))
    if made is None:
        if not run.base_release:
            raise ValueError(f"{run_id} has no base release: its stage 2 never started")
        base = release.load_release(layout.releases, run.base_release)
        gate = json.loads((run_dir / "gate.json").read_text(encoding="utf-8"))
        used = json.loads((run_dir / "labels" / "used_audits.json").read_text(encoding="utf-8"))
        taken = {p.name for p in layout.releases.iterdir()}  # a folder without release.json takes its name too
        made = next_release_id(base.id, datetime.now().strftime("%Y%m%d"), taken)
        weights = run_dir / "train" / "slide.pt"
        # the gate's own record decides: it holds a label_free block only when it ran the check, and the switch may
        # have been turned on after the gate ran
        checked = label_free_check and "label_free" in gate
        write_release(layout.releases, base, made, weights, run_id, used, gate, run_dir / STAGING_DIR, checked)
    _write_result(run_dir, made)
    return made


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Turn a passed training run into a release folder.")
    sub = parser.add_subparsers(dest="command", required=True)
    cmd = sub.add_parser("make", help="write the release folder and runs/<id>/result.json")
    cmd.add_argument("--root", required=True, type=Path, help="the Datagent root")
    cmd.add_argument("--camera", required=True)
    cmd.add_argument("--run", required=True)
    cmd.add_argument("--label-free-check", action="store_true", help="the release was compared without labels")
    args = parser.parse_args(argv)
    print(make(args.root, args.camera, args.run, args.label_free_check))


if __name__ == "__main__":
    main()
