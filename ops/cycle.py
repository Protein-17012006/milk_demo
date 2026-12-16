"""One stage of a slow-loop training run (operations loop part 4, spec 5.3), on the counting machine.

    python -m ops.cycle --root C:\\Users\\huyho\\Datagent --camera CAM-S01-A --run train-20261130-2200 --stage 1

milk-ops starts it detached at Idle priority; a person may run a stage by hand the same way. Each step is one
`python -m ...` command in its own venv (.venv-ops, .venv-label or the worker's .venv), run from the repo at Idle
priority with the held-out days file in MILK_HOLDOUT_DAYS. A step that is done is never run again, so a stage started
again, after a pause or a restart of the machine, goes on from its first step not done. A step that uses the GPU starts
only at night, and not after its start limit. Exit codes of a step: 0 done; 3 the stage pauses until another night
(the night is over, the GPU is busy); 4 a gate failed, 5 the data failed: the run is done with that outcome; any other
code fails the run. While a step runs, the heartbeat in state.json is renewed every minute (milk-ops restarts a stage
whose heartbeat stopped); a step running past its kill time (kill_hours) is killed with every process it started and
fails the run. Stage 2 reads live.json once, when it starts: it trains from that release, its base, to the end.
Every run of a stage ends by writing the run's record, runs/<id>/run.json (spec 5.11). Four optional settings, absent
by default (a `null` value means the key is off). `label_release`: the proposers use that release's Slide weights and its own folders proposals/<group>@<release>
and proposals/<group>_holdout@<release>. The value is fixed for a run when its stage 1 first starts (no step done yet,
kept in state.json); a change takes effect at the next run. Review answers are then placed by position on the run's own
proposals folder (runs/<id>/proposals), and they keep being placed by position after the setting is removed for as long
as a folder proposals/<group>@... exists, so that folder is not a cache and must not be deleted by hand. `bench_file`
names a benchmark file (a path under the root) that the dataset step passes as --bench, so benchmark frames stay out of
the training set. `closed_stall_hours`: ["22:00", "06:00"] writes the closed-stall negative frames of those hours as
whole windows (its own key: the `night` setting is the loop's GPU hours and may be widened for scheduling).
`light_share` adds light-changed copies of the training frames.

This process never writes live.json, never restarts the worker and never writes DynamoDB: only the steps it launches
read AWS, and only push writes to it (the review frames). Standard library only, like milk-ops' venv: no numpy, cv2 or
torch here.
"""

from __future__ import annotations

import argparse
import glob
import json
import os
import re
import signal
import subprocess
import sys
import threading
import time
from collections import Counter, defaultdict, deque
from collections.abc import Callable, Iterable
from dataclasses import asdict, dataclass
from datetime import datetime, timedelta
from pathlib import Path

from milk import release
from ops.cycle_result import label_counts
from ops.cycle_state import Layout, RunState, in_night, load_settings, read_run, write_run
from training.store_view.harvest import ANALYTICS_BUCKET, AUDITS_TABLE
from training.store_view.holdout_days import HOLDOUT_DAYS_ENV, ICT, read_entries
from training.store_view.label_free import held_out_day_for, settings_of

PAUSE_EXITS = {3}
OUTCOME_EXITS = {4: "gate_failed", 5: "data_failed"}
IDLE_PRIORITY_CLASS = 0x00000040  # subprocess.IDLE_PRIORITY_CLASS, defined on Windows only
TAIL_LINES = 20
DEFAULT_STEP_TIMEOUT_HOURS = 6  # settings step_timeout_hours: a step running longer is killed and fails the run (R38)
DEFAULT_GATE_LATEST_START = "05:15"  # settings gate_latest_start: the gate starts no later, to end by 06:00 (R43)
KILL_GRACE_MIN = 60  # a step that stops itself at its --until or --deadline is killed this long after it (R38)
NIGHT_STOP_MARGIN_MIN = 15  # night work starts nothing new this long before the night ends
STEPS_FILE = "steps.json"  # each step's attempts: when they started and ended, and their exit codes
RECORD_FILE = "run.json"
_ENDED = ("done", "failed")
_SEGMENT_DAY = re.compile(r"^seg-(\d{8})-")


@dataclass(frozen=True)
class Step:
    """One command of a stage. `args` gives what follows `python -m`; it is built only when the step is about to run,
    since a step's inputs exist once the steps before it are done. `detail` is the step's JSON file in the run folder,
    the outcome's numbers when it exits 4 or 5. `stamp` names the state field set to the time the step finished.

    When a step may start and when it is killed are separate (R38, R43): `start_by` (GPU steps) is the clock time from
    which it may not start; `stops_at` is its own stop time, its --until or --deadline, and it is killed an hour after
    it; `killed_by` is a clock time it is killed at unless step_timeout_hours kills it first. Without either it is
    killed after step_timeout_hours."""

    name: str
    gpu: bool
    venv: str
    args: Callable[[Layout, RunState, dict], list[str]]
    detail: str | None = None
    start_by: Callable[[dict], str] | None = None
    stops_at: Callable[[dict], str] | None = None
    killed_by: Callable[[dict], str] | None = None
    stamp: str | None = None


def _clock_plus(clock: str, minutes: int) -> str:
    hour, minute = (int(v) for v in clock.split(":"))
    total = (hour * 60 + minute + minutes) % (24 * 60)
    return f"{total // 60:02d}:{total % 60:02d}"


def night_until(settings: dict) -> str:
    """The clock time night work starts nothing new from: 15 minutes before the night ends (05:45 for 06:00)."""
    return _clock_plus(settings["night"][1], -NIGHT_STOP_MARGIN_MIN)


def _train_deadline(settings: dict) -> str:
    return settings["train_deadline"]


def _gate_latest_start(settings: dict) -> str:
    return settings.get("gate_latest_start", DEFAULT_GATE_LATEST_START)


def _after_the_night(settings: dict) -> str:
    """An hour after the night ends (07:00): a gate still running then is killed."""
    return _clock_plus(settings["night"][1], KILL_GRACE_MIN)


def live_id(layout: Layout) -> str:
    return release.read_pointer(layout.releases).live


def release_weights(layout: Layout, release_id: str) -> str:
    """MILK_SLIDE_WEIGHTS of a release."""
    found = release.load_release(layout.releases, release_id)
    weights = found.env.get("MILK_SLIDE_WEIGHTS")
    if not weights:
        raise ValueError(f"the release {found.id} sets no MILK_SLIDE_WEIGHTS")
    return weights


def live_weights(layout: Layout) -> str:
    """Stage 1: the live release's Slide weights, read when a step needs them (the proposers)."""
    return release_weights(layout, live_id(layout))


def label_weights(layout: Layout, settings: dict) -> str:
    """The Slide weights the proposers label with: the `label_release` setting's release when it is set, else the live
    one. A label release that is missing or sets no weights is an error: never the live weights instead."""
    release_id = settings.get("label_release")
    if not release_id:
        return live_weights(layout)
    try:
        return release_weights(layout, release_id)
    except (OSError, ValueError) as exc:
        raise ValueError(f"label_release {release_id}: {exc}") from exc


def proposals_dir(layout: Layout, settings: dict, suffix: str) -> Path:
    """Where the proposers write (and redecide reads): proposals/<group><suffix>, with @<label_release> appended when
    that setting is set, so a run labelled by another release never mixes with the live release's proposals."""
    label = f"@{settings['label_release']}" if settings.get("label_release") else ""
    return layout.proposals / f"{settings['group']}{suffix}{label}"


def base_release(state: RunState) -> str:
    """Stage 2's release: the one live when stage 2 started (R44). No stage 2 step reads live.json again, so names,
    training, gate and the new release's parent all agree after a roll-back meanwhile."""
    if not state.base_release:
        raise ValueError(f"{state.id} has no base release: stage 2 did not start")
    return state.base_release


def base_weights(state: RunState, layout: Layout) -> str:
    """Stage 2: the Slide weights of the base release, which the run trains from."""
    return release_weights(layout, base_release(state))


def train_base(layout: Layout, state: RunState) -> str:
    """The weights a run trains from: the names step's choice (base.json) when it wrote one, else the base release's
    Slide weights."""
    path = layout.runs / state.id / "base.json"
    if path.is_file():
        return json.loads(path.read_text(encoding="utf-8"))["weights"]
    return base_weights(state, layout)


def _r(layout: Layout, state: RunState, name: str) -> str:
    """A file of the run's folder."""
    return str(layout.runs / state.id / name)


def _segments(layout: Layout, settings: dict) -> Path:
    return layout.training / "segments" / settings["group"]


def _all_segments(layout: Layout, settings: dict) -> str:
    return str(_segments(layout, settings) / "all.json")


def _box(layout: Layout, settings: dict, key: str) -> str:
    """The group's `region` or `truth_region` in the camera config, as x0,y0,x1,y1."""
    group = json.loads(layout.camera_config.read_text(encoding="utf-8"))["groups"][settings["group"]]
    return ",".join(str(int(v)) for v in group[key])


def _group(layout: Layout, settings: dict) -> list[str]:
    return ["--config", str(layout.camera_config), "--group", settings["group"]]


def _names(layout: Layout, state: RunState) -> str:
    """The base weights' class names (the names step's names.json), in index order, comma-joined."""
    return ",".join(json.loads((layout.runs / state.id / "names.json").read_text(encoding="utf-8")))


def previous_set(layout: Layout, run_id: str) -> Path | None:
    """The README.json of the training set of the latest run before `run_id` whose set passed its data check (its
    dataset step is done). A set that failed the check says nothing of what the labels gave before: compared with it,
    a label pipeline that halved a class would pass from the second run on."""
    if not layout.runs.is_dir():
        return None
    found = None
    for folder in sorted(p for p in layout.runs.iterdir() if p.name < run_id):
        readme = folder / "dataset" / "README.json"
        if readme.is_file() and _set_passed(layout, folder.name):
            found = readme
    return found


def _set_passed(layout: Layout, run_id: str) -> bool:
    try:
        return "dataset" in read_run(layout, run_id).done
    except (OSError, ValueError, TypeError, AttributeError):  # an unreadable run is no measure either
        return False


def _harvest(layout, state, settings):
    # harvest writes <out>/<camera>/, the frames folder
    out = str(layout.frames.parent)
    return ["training.store_view.harvest", "--camera", layout.camera, "--auto-range", "--out", out, "--profile", "milk"]


def _day_segments(layout, state, settings):
    return [
        "training.store_view.day_segments",
        *("--frames", str(layout.frames), "--region", _box(layout, settings, "region")),
        *("--truth", str(layout.truth), "--out", str(_segments(layout, settings))),
    ]


def _audit_export(out: str):
    def args(layout, state, settings):
        return ["ops.audit_facts", "export", "--camera", layout.camera, "--out", _r(layout, state, out)]

    return args


def _clean_rows(audits: str, rows: str, missed: str):
    def args(layout, state, settings):
        return [
            "training.store_view.clean_labels",
            *("--audits", _r(layout, state, audits), *_group(layout, settings)),
            *("--out-rows", _r(layout, state, rows), "--out-missed", _r(layout, state, missed)),
        ]

    return args


def _gallery(layout, state, settings):
    return [
        *("training.store_view.slide_gallery", "build", "--truth", str(layout.truth)),
        *("--segments", _all_segments(layout, settings), "--frames", str(layout.frames)),
        *("--rows", _r(layout, state, "rows.json"), "--exclude-holdout", "--out", _r(layout, state, "gallery.npz")),
    ]


def _gallery_check(layout, state, settings):
    argv = ["training.store_view.slide_gallery", "check", "--gallery", _r(layout, state, "gallery.npz")]
    for label, need in settings.get("min_gallery_cans", {}).items():
        argv += ["--min", f"{label}={need}"]
    return argv


def _propose(split: str):
    def args(layout, state, settings):
        folder = proposals_dir(layout, settings, "" if split == "train" else "_holdout")
        argv = [
            *("training.store_view.auto_label_run", "propose", *_group(layout, settings)),
            *("--segments", _all_segments(layout, settings), "--frames", str(layout.frames)),
            *("--prompts-from", str(layout.truth), "--gallery", _r(layout, state, "gallery.npz")),
            *("--slide-weights", label_weights(layout, settings), "--yoloe", str(layout.yoloe), "--split", split),
        ]
        if split == "holdout":
            argv += ["--keyframes-in", str(layout.truth)]
        argv += ["--out", str(folder), "--until", night_until(settings)]
        if "per_segment" in settings:
            argv += ["--per-segment", str(settings["per_segment"])]
        return argv

    return args


def _negatives(layout, state, settings):
    return [
        *("training.store_view.slide_dataset", "negatives", "--frames", str(layout.frames)),
        *(*_group(layout, settings), "--prompts-from", str(layout.truth), "--yoloe", str(layout.yoloe)),
        *("--out-dir", str(layout.negatives_dir), "--per-night", "20", "--until", night_until(settings)),
    ]


def _redecide(suffix: str, out: str):
    def args(layout, state, settings):
        source = proposals_dir(layout, settings, suffix)
        return [
            *("training.store_view.auto_label_run", "redecide", "--proposals", str(source)),
            *("--frames", str(layout.frames), "--gallery", _r(layout, state, "gallery.npz")),
            *("--out", _r(layout, state, out)),
        ]

    return args


def _gate1(layout, state, settings):
    argv = [
        *("training.store_view.auto_label_run", "gate1", "--proposals", _r(layout, state, "proposals_holdout")),
        *("--truth", str(layout.truth), "--segments", _all_segments(layout, settings), "--frames", str(layout.frames)),
        *("--rows", _r(layout, state, "rows.json"), *_group(layout, settings)),
        *("--score-region", _box(layout, settings, "truth_region"), "--json-out", _r(layout, state, "gate1.json")),
    ]
    if settings.get("mask_ghosts") is True:  # the labels grey the ghosts, so gate 1 counts them covered (hoang, 16/12)
        argv += ["--mask-ghosts"]
    return argv


def mask_ghosts_of(layout: Layout, state: RunState, settings: dict) -> bool:
    """The ghost mask of a run's labels: the one its gate 1 counted with (gate1.json), so a switch flipped between the
    stages never makes the labels differ from what the gate measured; the setting when gate1.json does not say."""
    try:
        counted = json.loads(Path(_r(layout, state, "gate1.json")).read_text(encoding="utf-8")).get("mask_ghosts")
    except (OSError, ValueError, AttributeError):
        counted = None
    return counted if isinstance(counted, bool) else settings.get("mask_ghosts") is True


def places_answers(layout: Layout, settings: dict) -> bool:
    """Whether review answers must be placed by position (auto_label_review export --proposals): a label release is
    set, or a folder <group>@<release> exists, so a label release was used on this machine before. The answers given
    then carry the ids of its proposals, so going back to the live folder needs the placing too."""
    if settings.get("label_release"):
        return True
    return layout.proposals.is_dir() and any(layout.proposals.glob(f"{glob.escape(settings['group'])}@*"))


def _review_export(audits: str, out: str):
    def args(layout, state, settings):
        argv = [
            *("training.store_view.auto_label_review", "export", "--audits-file", _r(layout, state, audits)),
            *(*_group(layout, settings), "--out", _r(layout, state, out)),
        ]
        if places_answers(layout, settings):
            argv += ["--proposals", _r(layout, state, "proposals")]
        return argv

    return args


def _queue(layout, state, settings):
    return [
        *("training.store_view.auto_label_run", "queue", "--proposals", _r(layout, state, "proposals")),
        *("--truth", str(layout.truth), "--segments", _all_segments(layout, settings), "--frames", str(layout.frames)),
        *("--rows", _r(layout, state, "rows.json"), "--review", _r(layout, state, "review_prev.json")),
        *(*_group(layout, settings), "--cap", str(settings["review_cap"])),
        *("--existing-review", _r(layout, state, "audits.json")),
    ]


def _push(layout, state, settings):
    return [
        *("training.store_view.auto_label_review", "push", "--proposals", _r(layout, state, "proposals")),
        *("--frames", str(layout.frames), "--truth", str(layout.truth), "--segments", _all_segments(layout, settings)),
        *("--rows", _r(layout, state, "rows.json"), "--review", _r(layout, state, "review_prev.json")),
        *(*_group(layout, settings), "--camera", layout.camera, "--analytics-bucket", ANALYTICS_BUCKET),
        *("--table", AUDITS_TABLE, "--model-version", live_id(layout), "--out-json", _r(layout, state, "pushed.json")),
    ]


def _base_names(layout, state, settings):
    # the config's own list order, so the command line is the same every night (R5); the step compares them as sets
    config = json.loads(layout.camera_config.read_text(encoding="utf-8"))["groups"][settings["group"]]
    argv = [
        *("training.store_view.slide_train", "names", "--base", base_weights(state, layout)),
        *("--out", _r(layout, state, "names.json"), "--classes", ",".join(config["classes"])),
        *("--out-base", _r(layout, state, "base.json")),
    ]
    if "new_class_base" in settings:
        argv += ["--new-class-base", str(layout.root / settings["new_class_base"])]
    return argv


def _labels(layout, state, settings):
    argv = [
        *("training.store_view.auto_label_run", "labels", "--proposals", _r(layout, state, "proposals")),
        *("--frames", str(layout.frames), *_group(layout, settings), "--segments", _all_segments(layout, settings)),
        *("--truth", str(layout.truth), "--rows", _r(layout, state, "rows2.json")),
        *("--missed", _r(layout, state, "missed2.json"), "--review", _r(layout, state, "review.json")),
        *("--class-order", _names(layout, state), "--out", _r(layout, state, "labels")),
    ]
    if mask_ghosts_of(layout, state, settings):  # the switch is off by default; gate 1 fixed it for this run
        argv += ["--mask-ghosts"]
    return argv


def _s2_check(layout, state, settings):
    return [
        *("training.store_view.slide_gate", "s2-check", "--audits", _r(layout, state, "audits2.json")),
        *("--holdout-days", str(layout.holdout_file), *_group(layout, settings)),
        *("--min", str(settings["min_s2_units"])),
    ]


def synthetic_sets(layout: Layout, settings: dict) -> list[Path]:
    """The synthetic training sets: the camera config's `synthetic` paths (relative to the root), else the two old ones."""
    if "synthetic" in settings:
        return [layout.root / p for p in settings["synthetic"]]
    return layout.synthetic


def _dataset(layout, state, settings):
    argv = [
        *("training.store_view.slide_dataset", "build", "--labels", _r(layout, state, "labels")),
        *("--segments-dir", str(_segments(layout, settings)), "--frames", str(layout.frames)),
        *("--region", _box(layout, settings, "region"), "--negatives-dir", str(layout.negatives_dir)),
        *("--synthetic", ",".join(str(p) for p in synthetic_sets(layout, settings)), "--names", _names(layout, state)),
    ]
    previous = previous_set(layout, state.id)
    if previous is not None:
        argv += ["--previous", str(previous)]
    if "synthetic_ratio" in settings:
        argv += ["--synthetic-ratio", str(settings["synthetic_ratio"])]
    if settings.get("min_gallery_cans"):  # a new flavour: 0 real boxes stops the run, synthetic boxes or not (R16)
        argv += ["--need-real", ",".join(settings["min_gallery_cans"])]
    if "synthetic" in settings:  # the config names the sets: one missing or unusable is a data error (R22)
        argv += ["--strict-synthetic"]
    if settings.get("bench_file"):  # benchmark frames stay out of the training set; a relative path is under the root
        argv += ["--bench", str(layout.root / settings["bench_file"])]
    hours = settings.get("closed_stall_hours")  # null counts as absent
    if hours is not None:  # the closed-stall frames of those hours as whole windows (not the GPU night)
        text = ",".join(map(str, hours)) if isinstance(hours, (list, tuple)) else str(hours)  # a bad value: refused
        argv += ["--negative-windows", "whole", "--night", text]
    if settings.get("light_share") is not None:  # light-changed copies of the training frames
        argv += ["--light", str(settings["light_share"])]
    return argv + ["--out", _r(layout, state, "dataset")]


def _train(layout, state, settings):
    # a run trains its full hours or waits for another night (R58): min_train_hours, by default train_hours
    hours = settings["train_hours"]
    return [
        *("training.store_view.slide_train", "--data", _r(layout, state, "dataset/data.yaml")),
        *("--base", train_base(layout, state), "--out", _r(layout, state, "train")),
        *("--hours", str(hours), "--min-hours", str(settings.get("min_train_hours", hours))),
        *("--deadline", settings["train_deadline"]),
        *("--vram-gb", str(settings["vram_gb"]), "--min-free-gb", str(settings["min_free_gb"])),
        *("--batch", str(settings.get("train_batch", 8))),
    ]


def _gate(layout, state, settings):
    argv = [
        *("training.store_view.slide_gate", "run"),
        *("--live-release", str(layout.releases / base_release(state) / release.RELEASE_FILE)),
        *("--new-weights", _r(layout, state, "train/slide.pt"), "--env-file", str(layout.worker_env)),
        *("--truth", str(layout.truth), "--audits", _r(layout, state, "audits2.json")),
        *("--holdout-days", str(layout.holdout_file), "--frames", str(layout.frames)),
        *("--negatives-dir", str(layout.negatives_dir), "--th-segments", str(layout.th_segments)),
        *("--th-labels", str(layout.th_labels), "--truth-region", _box(layout, settings, "truth_region")),
        *("--min-free-gb", str(settings["min_free_gb"])),  # else exit 3: a busy GPU pauses the gate (R64)
        *(*_group(layout, settings), "--out", _r(layout, state, "gate.json")),
    ]
    label_free = settings_of(settings)
    if label_free.enabled:  # the gate runs the label-free check whenever it is given the two arguments
        day = held_out_day_for(read_entries(layout.holdout_file), state.stage2_started_at)
        argv += ["--gallery", _r(layout, state, "gallery.npz")]
        argv += ["--label-free", json.dumps({"day": day, **asdict(label_free)})]
    return argv


def _result(layout, state, settings):
    argv = ["ops.cycle_result", "make", "--root", str(layout.root), "--camera", layout.camera, "--run", state.id]
    if settings_of(settings).enabled:  # the release says it was compared without labels
        argv += ["--label-free-check"]
    return argv


STAGE1: list[Step] = [
    Step("harvest", False, "ops", _harvest),
    Step("segments", False, "label", _day_segments),
    Step("audits", False, "ops", _audit_export("audits.json")),
    Step("rows", False, "ops", _clean_rows("audits.json", "rows.json", "missed.json")),
    Step("gallery", False, "label", _gallery),
    Step("gallery_check", False, "label", _gallery_check),
    Step("propose_train", True, "label", _propose("train"), start_by=night_until, stops_at=night_until),
    Step("propose_holdout", True, "label", _propose("holdout"), start_by=night_until, stops_at=night_until),
    Step("negatives", True, "label", _negatives, start_by=night_until, stops_at=night_until),
    Step("redecide_train", False, "label", _redecide("", "proposals")),
    Step("redecide_holdout", False, "label", _redecide("_holdout", "proposals_holdout")),
    Step("gate1", False, "label", _gate1, detail="gate1.json"),
    Step("review_prev", False, "label", _review_export("audits.json", "review_prev.json")),  # R1
    Step("queue", False, "label", _queue),
    Step("push", False, "label", _push, stamp="pushed_at"),
]
STAGE2: list[Step] = [
    Step("harvest2", False, "ops", _harvest),  # the held-out day's frames are on disk before the gate (R33)
    Step("audits2", False, "ops", _audit_export("audits2.json"), stamp="labels_until"),
    Step("rows2", False, "ops", _clean_rows("audits2.json", "rows2.json", "missed2.json")),
    Step("names", False, "worker", _base_names),  # R9: .venv-ops cannot read model.names
    Step("review_export", False, "label", _review_export("audits2.json", "review.json")),
    Step("labels", False, "label", _labels),
    Step("s2_check", False, "label", _s2_check),
    Step("dataset", False, "label", _dataset, detail="dataset/check.json"),
    Step("train", True, "worker", _train, start_by=_train_deadline, stops_at=_train_deadline),
    # R63: the nights since stage 1 (the newest held-out night among them), so the gate's S3 holds them
    Step("negatives2", True, "label", _negatives, start_by=night_until, stops_at=night_until),
    Step("gate", True, "worker", _gate, detail="gate.json", start_by=_gate_latest_start, killed_by=_after_the_night),
    Step("result", False, "ops", _result),
]


def review_cutoff(pushed_at: datetime, night: Iterable[str], at: str) -> datetime:
    """When the review frames stop being waited for: `at` (21:00) of the day after the night they were pushed in.
    Pushed in the night after midnight, that is the push's own day; before midnight, or outside the night, the next."""
    start, end = night
    pushed = pushed_at.astimezone(ICT)
    day = pushed.date()
    if not (in_night(pushed, (start, end)) and pushed.strftime("%H:%M") < end):
        day += timedelta(days=1)
    hour, minute = (int(v) for v in at.split(":"))
    return datetime(day.year, day.month, day.day, hour, minute, tzinfo=ICT)


def step_env(layout: Layout) -> dict[str, str]:
    """Every step's environment: this process's (the machine's AWS profile among it), the held-out days file that
    holdout() reads (held-out days never enter training), unbuffered UTF-8 output."""
    extra = {HOLDOUT_DAYS_ENV: str(layout.holdout_file), "PYTHONUNBUFFERED": "1", "PYTHONIOENCODING": "utf-8"}
    return {**os.environ, **extra}


def _echo(text: str) -> None:
    """Into this process's output (milk-ops keeps it in runs/<id>/stage<N>.log), whatever its code page."""
    out = sys.stdout
    if out is None:
        return
    try:
        out.write(text)
    except UnicodeEncodeError:
        encoding = out.encoding or "ascii"
        out.write(text.encode(encoding, "replace").decode(encoding))
    out.flush()


class StepTimedOut(Exception):
    """A step ran past its time and was killed, with every process it had started."""


def kill_tree(pid: int) -> None:
    """Ends a step and every process it started: a venv's python.exe runs the real interpreter as its child, and
    training starts data-loading workers. Windows: taskkill /T /F; elsewhere the step's process group (run_idle starts
    it in a session of its own), else the process."""
    if sys.platform == "win32":
        try:
            subprocess.run(["taskkill", "/T", "/F", "/PID", str(pid)], capture_output=True, timeout=60, check=False)
        except (OSError, subprocess.SubprocessError):
            try:
                os.kill(pid, signal.SIGTERM)  # TerminateProcess: the step itself at least
            except OSError:
                pass
        return
    try:
        os.killpg(pid, signal.SIGKILL)
    except OSError:
        try:
            os.kill(pid, signal.SIGKILL)
        except OSError:
            pass


def run_idle(
    argv: list[str],
    cwd: Path,
    env: dict,
    timeout_s: float | None = None,
    kill: Callable[[int], None] = kill_tree,
) -> tuple[int, str]:
    """Runs one step at Idle priority (on Windows), passing its output on; returns its exit code and the last 20 lines
    of its output (stderr included). Past `timeout_s` the step's process tree is killed (`kill` with the step's pid)
    and StepTimedOut is raised."""
    tail: deque[str] = deque(maxlen=TAIL_LINES)
    windows = sys.platform == "win32"
    timed_out = threading.Event()
    with subprocess.Popen(
        argv,
        cwd=cwd,
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        encoding="utf-8",
        errors="replace",
        creationflags=IDLE_PRIORITY_CLASS if windows else 0,
        start_new_session=not windows,  # its own process group, which kill_tree ends as a whole
    ) as proc:

        def expire() -> None:
            if proc.poll() is None:
                timed_out.set()
                kill(proc.pid)

        timer = None if timeout_s is None else threading.Timer(timeout_s, expire)
        if timer is not None:
            timer.daemon = True
            timer.start()
        try:
            for line in proc.stdout:  # ends once every process holding the pipe has ended
                _echo(line)
                tail.append(line.rstrip("\r\n"))
            code = proc.wait()
        finally:
            if timer is not None:
                timer.cancel()
                timer.join()
    if timed_out.is_set():
        raise StepTimedOut(f"killed after {timeout_s:g} s")
    return code, "\n".join(tail)


def _retrying(write: Callable[[], None], tries: int = 10, wait_s: float = 0.2) -> None:
    """On Windows a file cannot be replaced while another process has it open (milk-ops reads state.json every
    minute): PermissionError until it is closed, so try again."""
    for attempt in range(tries):
        try:
            write()
            return
        except PermissionError:
            if attempt == tries - 1:
                raise
            time.sleep(wait_s)


def _write_json(path: Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(data, indent=1, ensure_ascii=False), encoding="utf-8")
    _retrying(lambda: os.replace(tmp, path))


def _note_attempt(run_dir: Path, step: str, **fields) -> None:
    """steps.json: a new attempt of the step when `fields` has started_at, else the last attempt completed."""
    path = run_dir / STEPS_FILE
    try:
        steps = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        steps = {}
    attempts = steps.setdefault(step, [])
    if "started_at" in fields or not attempts:
        attempts.append(fields)
    else:
        attempts[-1].update(fields)
    _write_json(path, steps)


def _iso(moment: datetime) -> str:
    return moment.astimezone(ICT).isoformat(timespec="seconds")


def _describe(exc: BaseException) -> str:
    return f"{type(exc).__name__}: {exc}"


def _fail(state: RunState, step: str, message: str, at: str) -> None:
    """The run failed at `step`; `error` is what went wrong only, the step being in `step` (R37)."""
    state.status, state.step, state.error, state.ended_at = "failed", step, message, at


def _next_clock(after: datetime, clock: str) -> datetime:
    """The next time the clock reads `clock` (HH:MM) after `after`."""
    hour, minute = (int(v) for v in clock.split(":"))
    at = after.replace(hour=hour, minute=minute, second=0, microsecond=0)
    return at if at > after else at + timedelta(days=1)


def kill_hours(step: Step, settings: dict, start: datetime) -> float:
    """How long a step started at `start` may run before it is killed (R38, R43): one that stops itself at its
    --until or --deadline, until an hour after that time (06:45 for the proposers, 06:30 for training); the gate,
    until an hour after the night or step_timeout_hours, whichever comes first; any other, step_timeout_hours."""
    if step.stops_at is not None:
        kill = _next_clock(start, step.stops_at(settings)) + timedelta(minutes=KILL_GRACE_MIN)
        return (kill - start).total_seconds() / 3600
    hours = float(settings.get("step_timeout_hours", DEFAULT_STEP_TIMEOUT_HOURS))
    if step.killed_by is not None:
        hours = min(hours, (_next_clock(start, step.killed_by(settings)) - start).total_seconds() / 3600)
    return hours


def _failure(code: int | None, output: str) -> str:
    """What a failed step says: its last line first (the exception or the CLI's error, what a Stopped row's 300
    characters can show), then its last 20 lines."""
    lines = [line for line in output.splitlines() if line.strip()]
    if not lines:
        return f"exit {code} without output"
    return output if len(lines) == 1 else f"{lines[-1]}\n{output}"


def _detail(run_dir: Path, step: Step, output: str) -> dict:
    """The numbers behind an outcome: the step's JSON file (a list is its failures), else its last output lines."""
    if step.detail:
        try:
            data = json.loads((run_dir / step.detail).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            data = None
        if isinstance(data, dict):
            return data
        if isinstance(data, list):
            return {"failures": [str(item) for item in data]}
    return {"output": output}


def _with_heartbeat(run: Callable[[], tuple[int, str]], beat: Callable[[], None], every_s: float) -> tuple[int, str]:
    stop = threading.Event()

    def beating() -> None:
        while not stop.wait(every_s):
            try:
                beat()
            except Exception as exc:  # a missed beat must not end the step; the next one tries again
                print(f"heartbeat not written: {_describe(exc)}", file=sys.stderr)

    thread = threading.Thread(target=beating, name="heartbeat", daemon=True)
    thread.start()
    try:
        return run()
    finally:
        stop.set()
        thread.join()


def _attempt(layout, state, step, settings, call, now, every_s, save, env) -> tuple[int | None, str]:
    """Builds the step's command and runs it with a heartbeat; (None, reason) when it could not be run."""
    run_dir = layout.runs / state.id
    try:
        argv = [str(layout.python(step.venv)), "-m", *step.args(layout, state, settings)]
    except Exception as exc:  # an input the steps before should have made is missing or unreadable
        return None, _describe(exc)
    start = now()
    started, hours = _iso(start), kill_hours(step, settings, start)
    _bookkeeping(lambda: _note_attempt(run_dir, step.name, started_at=started, argv=argv))
    _echo(f"[{started}] {step.name}: {' '.join(argv)}\n")

    def beat() -> None:
        state.heartbeat_at = _iso(now())
        save()

    try:
        code, output = _with_heartbeat(lambda: call(argv, layout.repo, env, timeout_s=hours * 3600), beat, every_s)
    except StepTimedOut:  # the heartbeat stopped with the step
        code, output = None, f"timed out after {hours:.3g} h"
    except Exception as exc:  # the venv's python is missing, say
        code, output = None, _describe(exc)
    ended = _iso(now())
    _bookkeeping(lambda: _note_attempt(run_dir, step.name, ended_at=ended, exit=code))
    _echo(f"[{ended}] {step.name}: exit {code}\n")
    return code, output


def _bookkeeping(write: Callable[[], None]) -> None:
    """A note for the run's record (steps.json): best-effort, as a failed note must never undo a step that succeeded
    (it would leave the step not done, and a restart would run it again)."""
    try:
        write()
    except Exception as exc:
        print(f"steps.json not written: {_describe(exc)}", file=sys.stderr)


def _stage(layout, state, stage, settings, call, now, every_s, save) -> None:
    run_dir, steps = layout.runs / state.id, STAGE1 if stage == 1 else STAGE2
    state.stage, state.status, state.heartbeat_at = stage, f"stage{stage}_running", _iso(now())
    if stage == 1 and not state.done:  # nothing has used the label release yet: this start fixes it for the run
        state.label_release = settings.get("label_release") or None
    settings = {k: v for k, v in settings.items() if k != "label_release"}  # every step sees the run's own value
    if state.label_release:
        settings["label_release"] = state.label_release
    if stage == 2 and state.stage2_started_at is None:
        try:
            state.base_release = live_id(layout)  # the release this training starts from
        except Exception as exc:
            _fail(state, "start", _describe(exc), _iso(now()))
            save()
            return
        state.stage2_started_at = state.heartbeat_at
    save()
    env = step_env(layout)
    for step in steps:
        if step.name in state.done:
            continue
        state.step, state.heartbeat_at = step.name, _iso(now())
        if step.gpu:
            start, end = settings["night"]
            if not in_night(now(), (start, step.start_by(settings) if step.start_by else end)):
                state.status = f"stage{stage}_paused"  # until a night
                save()
                return
        save()
        code, output = _attempt(layout, state, step, settings, call, now, every_s, save, env)
        state.heartbeat_at = _iso(now())
        if code == 0:
            if step.stamp:
                setattr(state, step.stamp, state.heartbeat_at)
            state.done.append(step.name)
            save()
            continue
        if code in PAUSE_EXITS:
            state.status = f"stage{stage}_paused"
        elif code in OUTCOME_EXITS:
            outcome = {"result": OUTCOME_EXITS[code], "step": step.name, "detail": _detail(run_dir, step, output)}
            state.status, state.outcome, state.ended_at = "done", outcome, state.heartbeat_at
        else:
            _fail(state, step.name, _failure(code, output), state.heartbeat_at)
        save()
        return
    try:
        if stage == 1:
            pushed = json.loads((run_dir / "pushed.json").read_text(encoding="utf-8"))
            state.review_audits = [str(a) for a in pushed["audits"]]  # pushed now or by an earlier attempt (R14)
            state.pushed_at = state.pushed_at or _iso(now())
            cutoff = review_cutoff(
                datetime.fromisoformat(state.pushed_at), settings["night"], settings["review_cutoff"]
            )
            state.status, state.cutoff = "stage1_done", _iso(cutoff)
        else:
            made = json.loads((run_dir / "result.json").read_text(encoding="utf-8"))["release"]
            state.outcome = {"result": "passed", "step": "result", "detail": {"release": made}}
            state.status, state.ended_at = "done", _iso(now())
        state.step = None
    except Exception as exc:  # what the stage's last step wrote cannot be read
        _fail(state, steps[-1].name, _describe(exc), _iso(now()))
    save()


def run_stage(
    layout: Layout,
    run_id: str,
    stage: int,
    settings: dict,
    call: Callable[..., tuple[int, str]] = run_idle,
    now: Callable[[], datetime] = lambda: datetime.now(ICT),
    beat_every_s: float = 60,
) -> RunState:
    """Runs the steps of `stage` that are not done, then writes the run's record; returns the state it leaves. A run
    that ended (done or failed) is never run again; stage 2 does not start before stage 1 is done (it would train on
    labels nobody proposed), and the state is left as it was."""
    if stage not in (1, 2):
        raise ValueError(f"stage {stage!r}: a run has stages 1 and 2")
    state = read_run(layout, run_id)
    if stage == 2 and state.status not in _ENDED and STAGE1[-1].name not in state.done:
        raise ValueError(f"{run_id}: stage 1 is not done, so stage 2 cannot start")
    lock = threading.Lock()  # the heartbeat writes from its own thread

    def save() -> None:
        with lock:
            _retrying(lambda: write_run(layout, state))

    try:
        if state.status not in _ENDED:
            _stage(layout, state, stage, settings, call, now, beat_every_s, save)
    finally:
        try:
            write_run_record(layout, state, head_commit(layout.repo))
        except Exception as exc:
            print(f"run record not written: {_describe(exc)}", file=sys.stderr)
    return state


def head_commit(repo: Path) -> str:
    """The commit the code runs from (git rev-parse HEAD), or "" when it cannot be told. The stage runs as SYSTEM, which
    git would not trust with a repo another user owns, hence safe.directory for this one command; and SYSTEM's PATH
    may have no git, so then .git/HEAD is read (R65)."""
    if not (Path(repo) / ".git").exists():
        return ""
    try:
        done = subprocess.run(
            ["git", "-c", "safe.directory=*", "-C", str(repo), "rev-parse", "HEAD"],
            capture_output=True,
            text=True,
            timeout=60,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):  # no git on PATH (or it hung): the files tell
        return _read_head(Path(repo) / ".git")
    return done.stdout.strip() if done.returncode == 0 else ""


_SHA = re.compile(r"[0-9a-f]{40}")


def _read_head(git: Path) -> str:
    """HEAD's commit from the files of a .git folder: HEAD itself when detached, else the ref file it names, else that
    ref in packed-refs; "" when none of them tells."""
    try:
        head = (git / "HEAD").read_text(encoding="utf-8").strip()
        if not head.startswith("ref:"):
            return head if _SHA.fullmatch(head) else ""
        ref = head.removeprefix("ref:").strip()
        if (git / ref).is_file():
            found = (git / ref).read_text(encoding="utf-8").strip()
            return found if _SHA.fullmatch(found) else ""
        if (git / "packed-refs").is_file():
            for line in (git / "packed-refs").read_text(encoding="utf-8").splitlines():
                sha, _, name = line.partition(" ")
                if name.strip() == ref and _SHA.fullmatch(sha):
                    return sha
    except OSError:
        pass
    return ""


def _count(values: Iterable) -> dict:
    return dict(sorted(Counter(values).items()))


def _audit_type(audit_id: str) -> str:
    return str(audit_id).split("-", 1)[0]  # TRN, REV or CMP


def _segment_day(segment: dict) -> str:
    match = _SEGMENT_DAY.match(str(segment.get("id", "")))
    return match.group(1) if match else "?"


def _segment_summary(days: dict, segments: list[dict]) -> dict:
    per_day = Counter(_segment_day(s) for s in segments)
    return {
        "segments": len(segments),
        "by_kind": _count(f"{s.get('kind')}/{s.get('split')}" for s in segments),
        "days": {d: {**days.get(d, {}), "segments": per_day.get(d, 0)} for d in sorted(set(days) | set(per_day))},
        "dropped_days": sorted(d for d, v in days.items() if not v.get("usable", True)),
    }


def _row_summary(name: str, rows: list[dict], missed: list | None) -> dict:
    return {
        "file": name,
        "rows": len(rows),
        "by_kind": _count(r.get("kind") for r in rows),
        "by_class": _count(r["sku"] for r in rows if r.get("kind") == "flavour" and r.get("sku")),
        "by_source": _count(_audit_type(r.get("audit_id", "")) for r in rows),
        "missed_points": None if missed is None else len(missed),
    }


def _used_summary(used: dict[str, str]) -> dict:
    ids: dict[str, list[str]] = defaultdict(list)
    for audit_id in sorted(used):
        ids[_audit_type(audit_id)].append(audit_id)
    frames, labellers = label_counts(used)
    return {
        "count": {kind: len(v) for kind, v in sorted(ids.items())},
        "ids": dict(sorted(ids.items())),
        "label_frames": frames,
        "labellers": labellers,
    }


def write_run_record(layout: Layout, state: RunState, commit: str) -> Path:
    """runs/<id>/run.json (spec 5.11), gathered from the run's files. A file not written yet is left out, so the
    record grows as the run goes on; one that cannot be read is named under "unreadable"."""
    run_dir = layout.runs / state.id
    unreadable: list[str] = []

    def load(path: Path):
        if not path.is_file():
            return None
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            unreadable.append(str(path))
            return None

    try:
        group = load_settings(layout)["group"]
        config = json.loads(layout.camera_config.read_text(encoding="utf-8"))["groups"][group]
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        group, config = None, {}
    record: dict = {
        "id": state.id,
        "group": group,
        "trigger": state.trigger,
        "status": state.status,
        "stage": state.stage,
        "step": state.step,
        "created_at": state.created_at,
        "stage2_started_at": state.stage2_started_at,
        "ended_at": state.ended_at,
        "commit": commit,
        "base_release": state.base_release,
        "labels_until": state.labels_until,
        "region": config.get("region"),
        "truth_region": config.get("truth_region"),
        "steps": load(run_dir / STEPS_FILE) or {},
    }
    if group:
        segments_dir = layout.training / "segments" / group
        days, segments = load(segments_dir / "days.json"), load(segments_dir / "all.json")
        if days is not None or segments is not None:
            record["segments"] = _segment_summary(days or {}, segments or [])
    names = load(run_dir / "names.json")
    if names is not None:
        record["names"] = names
    base = load(run_dir / "base.json")
    if isinstance(base, dict) and base.get("weights"):
        record["base_weights"] = base["weights"]
        if base.get("reason"):
            record["base_reason"] = base["reason"]
    rows_name = "rows2.json" if (run_dir / "rows2.json").is_file() else "rows.json"
    rows = load(run_dir / rows_name)
    if rows is not None:
        record["labels"] = _row_summary(rows_name, rows, load(run_dir / rows_name.replace("rows", "missed")))
    used = load(run_dir / "labels" / "used_audits.json")
    if used is not None:
        record["used_audits"] = _used_summary(used)
    pushed = load(run_dir / "pushed.json")
    if pushed is not None:
        audits = load(run_dir / "audits2.json")
        done = None if audits is None else {a.get("audit_id") for a in audits if a.get("status") == "done"}
        answered = None if done is None else sorted(a for a in pushed.get("audits", []) if a in done)
        record["review"] = {
            "pushed": pushed,
            "pushed_at": state.pushed_at,
            "cutoff": state.cutoff,
            "answered": answered,
        }
    for key, name in (
        ("labels_written", "labels/summary.json"),  # with the cans a person's answer took from the machine (R62)
        ("dataset", "dataset/README.json"),
        ("data_check", "dataset/check.json"),
        ("train", "train/train.json"),
        ("gate1", "gate1.json"),
        ("gate", "gate.json"),
        ("result", "result.json"),
    ):
        value = load(run_dir / name)
        if value is not None:
            record[key] = value
    if state.label_release:  # the run's own value, not what the settings say now
        record["label_release"] = state.label_release
    record.update(outcome=state.outcome, error=state.error)
    if unreadable:
        record["unreadable"] = unreadable
    path = run_dir / RECORD_FILE
    _write_json(path, record)
    return path


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run one stage of a slow-loop training run.")
    parser.add_argument("--root", required=True, type=Path, help="the Datagent root")
    parser.add_argument("--camera", required=True)
    parser.add_argument("--run", required=True)
    parser.add_argument("--stage", required=True, type=int, choices=(1, 2))
    args = parser.parse_args(argv)
    layout = Layout(args.root, args.camera)
    state = run_stage(layout, args.run, args.stage, load_settings(layout))
    _echo(f"{state.id}: {state.status}" + (f" at {state.step}" if state.step else "") + "\n")
    return 1 if state.status == "failed" else 0


if __name__ == "__main__":
    raise SystemExit(main())
