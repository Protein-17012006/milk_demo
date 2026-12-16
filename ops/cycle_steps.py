"""The steps of the two stages of a training run: for each step its command line, its venv, and when it may start and
must end. ops/cycle.py runs them (what the settings mean is in its docstring)."""

from __future__ import annotations

import glob
import json
from collections.abc import Callable
from dataclasses import asdict, dataclass
from pathlib import Path

from milk import release
from ops.cycle_state import Layout, RunState, read_run
from training.store_view.harvest import AUDITS_TABLE
from training.store_view.holdout_days import read_entries
from training.store_view.label_free import held_out_day_for, settings_of

DEFAULT_GATE_LATEST_START = "05:15"  # settings gate_latest_start: the gate starts no later, to end by 06:00 (R43)


KILL_GRACE_MIN = 60  # a step that stops itself at its --until or --deadline is killed this long after it (R38)


NIGHT_STOP_MARGIN_MIN = 15  # night work starts nothing new this long before the night ends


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
    venv: str | Callable[[dict], str]  # a function of the settings for the proposers (box_source)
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


def box_source(settings: dict) -> str:
    """Setting box_source: the model that finds the proposers' boxes, "yoloe" (also when absent or null) or "sam3"."""
    source = settings.get("box_source") or "yoloe"
    if source not in ("yoloe", "sam3"):
        raise ValueError(f"setting box_source is {source!r}: expected 'yoloe' or 'sam3'")
    return source


def _propose_venv(settings: dict) -> str:
    return "sam3" if box_source(settings) == "sam3" else "label"


def _propose(split: str):
    def args(layout, state, settings):
        folder = proposals_dir(layout, settings, "" if split == "train" else "_holdout")
        argv = [
            *("training.store_view.auto_label_run", "propose", *_group(layout, settings)),
            *("--segments", _all_segments(layout, settings), "--frames", str(layout.frames)),
            *("--gallery", _r(layout, state, "gallery.npz")),
            *("--slide-weights", label_weights(layout, settings), "--split", split),
        ]
        if box_source(settings) == "sam3":
            argv += ["--sam3", str(layout.sam3)]
        else:
            argv += ["--yoloe", str(layout.yoloe), "--prompts-from", str(layout.truth)]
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
        *(*_group(layout, settings), "--camera", layout.camera),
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
    Step("propose_train", True, _propose_venv, _propose("train"), start_by=night_until, stops_at=night_until),
    Step("propose_holdout", True, _propose_venv, _propose("holdout"), start_by=night_until, stops_at=night_until),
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
