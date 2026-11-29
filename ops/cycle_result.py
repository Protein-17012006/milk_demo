"""What a training run leaves behind: a release folder the part 1 door picks up, or a one-line "Stopped" row.

    python -m ops.cycle_result make --root C:\\Users\\huyho\\Datagent --camera CAM-S01-A --run train-20261203-2200

Standard library only (and milk.release, which is too): this runs in the job runner's venv. A release folder is
never overwritten; making one changes nothing about what is live.
"""

from __future__ import annotations

import argparse
import json
import re
import shutil
from datetime import datetime
from pathlib import Path

from milk import release
from ops.cycle_state import Layout, RunState, read_run

TRAINING_FIELDS = ("label_frames", "labellers", "training_run", "quick_numbers")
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


def label_counts(used_audits: dict[str, str]) -> tuple[int, int]:
    """(frames the labellers answered, distinct labellers)."""
    return len(used_audits), len({who for who in used_audits.values() if who})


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


def write_release(
    releases: Path,
    live: release.Release,
    release_id: str,
    weights: Path,
    run_id: str,
    used_audits: dict,
    gate: dict,
) -> Path:
    folder = Path(releases) / release_id
    if folder.exists():
        raise FileExistsError(f"{folder} exists: a release is never overwritten")
    folder.mkdir(parents=True)
    try:
        target = folder / "slide.pt"
        shutil.copy2(weights, target)
        frames, labellers = label_counts(used_audits)
        body = {
            "id": release_id,
            "parent": live.id,
            "kind": "detector",
            "env": {**live.env, "MILK_SLIDE_WEIGHTS": target.as_posix()},
            "criteria": dict(release.DEFAULT_CRITERIA["detector"]),
            "created_at": datetime.now().astimezone().isoformat(timespec="seconds"),
            "label_frames": frames,
            "labellers": labellers,
            "training_run": run_id,
            "quick_numbers": quick_numbers(gate),
        }
        (folder / release.RELEASE_FILE).write_text(json.dumps(body, indent=1, ensure_ascii=False), encoding="utf-8")
        release.load_release(Path(releases), release_id)  # the worker's own reader must accept what was written
    except BaseException:
        shutil.rmtree(folder, ignore_errors=True)
        raise
    return folder


def _one_line(text: str) -> str:
    return " ".join(str(text).split())[:_REASON_LIMIT]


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
            text = "\n".join(output) if isinstance(output, list) else str(output or "")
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


def make(root: Path, camera: str, run_id: str) -> str:
    layout = Layout(Path(root), camera)
    run_dir = layout.runs / run_id
    read_run(layout, run_id)  # the run must exist
    live = release.load_release(layout.releases, release.read_pointer(layout.releases).live)
    gate = json.loads((run_dir / "gate.json").read_text(encoding="utf-8"))
    used = json.loads((run_dir / "labels" / "used_audits.json").read_text(encoding="utf-8"))
    new_id = next_release_id(live.id, datetime.now().strftime("%Y%m%d"), set(release.release_ids(layout.releases)))
    write_release(layout.releases, live, new_id, run_dir / "train" / "slide.pt", run_id, used, gate)
    (run_dir / "result.json").write_text(json.dumps({"release": new_id}), encoding="utf-8")
    return new_id


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Turn a passed training run into a release folder.")
    sub = parser.add_subparsers(dest="command", required=True)
    cmd = sub.add_parser("make", help="write the release folder and runs/<id>/result.json")
    cmd.add_argument("--root", required=True, type=Path, help="the Datagent root")
    cmd.add_argument("--camera", required=True)
    cmd.add_argument("--run", required=True)
    args = parser.parse_args(argv)
    print(make(args.root, args.camera, args.run))


if __name__ == "__main__":
    main()
