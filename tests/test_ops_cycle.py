"""The stage process of a training run: resumable steps, GPU only at night, pause and outcome exits, the run record."""

from __future__ import annotations

import argparse
import functools
import importlib
import io
import itertools
import json
import os
import subprocess
import sys
import threading
import time
from dataclasses import asdict, replace
from datetime import datetime, timedelta
from pathlib import Path

import pytest
from test_release import write_release

from milk import release
from ops import cycle, cycle_process, cycle_record, cycle_result, cycle_steps
from ops.cycle_state import Layout, RunState, load_settings, read_run, write_run
from training.store_view.holdout_days import ICT
from training.store_view.label_free import settings_of

REPO = Path(__file__).resolve().parents[1]
CAMERA = "CAM-S01-A"
RUN_ID = "train-20261130-2200"
LIVE = "long-store-v1-det+slide-v3"
LIVE_WEIGHTS = "C:/Users/huyho/Datagent/slide_pilot/runs_v3/best.pt"
NAMES = ["original145", "sourcream150", "cheese145", "hot160"]  # v3's model.names, not the config's order
NEW_RELEASE = "long-store-v1-det+slide-v4real-20261202"
NIGHT1 = "2026-11-30T23:00:00+07:00"
NIGHT2 = "2026-12-01T23:00:00+07:00"
SETTINGS = {
    "group": "slide",
    "night": ["22:00", "06:00"],
    "review_cap": 20,
    "review_cutoff": "21:00",
    "min_s2_units": 100,
    "per_segment": 30,
    "train_hours": 4,
    "train_deadline": "05:30",
    "vram_gb": 16,
    "min_free_gb": 18,
    "synthetic_ratio": 1.0,
    "min_gallery_cans": {"bbq150": 20},
}
STAGE1_STEPS = [
    "harvest",
    "segments",
    "audits",
    "rows",
    "gallery",
    "gallery_check",
    "propose_train",
    "propose_holdout",
    "negatives",
    "redecide_train",
    "redecide_holdout",
    "gate1",
    "review_prev",
    "queue",
    "push",
]
STAGE2_STEPS = [
    "harvest2",
    "audits2",
    "rows2",
    "names",
    "review_export",
    "labels",
    "s2_check",
    "dataset",
    "train",
    "negatives2",  # R63: the nights since stage 1, so S3 holds the newest held-out night
    "gate",
    "result",
]
OPS_STEPS = ["harvest", "audits", "rows", "harvest2", "audits2", "rows2", "result"]
WORKER_STEPS = ["names", "train", "gate"]
VENVS = {
    name: "ops" if name in OPS_STEPS else "worker" if name in WORKER_STEPS else "label"
    for name in STAGE1_STEPS + STAGE2_STEPS
}


def make_layout(tmp_path, status="created", done=()):
    layout = Layout(tmp_path / "Datagent", CAMERA)
    layout.camera_config.parent.mkdir(parents=True)
    group = {"region": [818, 113, 1520, 720], "truth_region": [880, 120, 1520, 720], "classes": sorted(NAMES)}
    config = {"camera": CAMERA, "groups": {"slide": group}, "training": SETTINGS}
    layout.camera_config.write_text(json.dumps(config), encoding="utf-8")
    env = {"MILK_PIPELINE": "long+slide", "MILK_SLIDE_WEIGHTS": LIVE_WEIGHTS}
    write_release(layout.releases, LIVE, env=env, kind="baseline")
    release.write_pointer(layout.releases, release.Pointer(live=LIVE))
    run = RunState(
        id=RUN_ID,
        status=status,
        stage=1,
        created_at="2026-11-30T21:30:00+07:00",
        trigger="labels",
        done=list(done),
    )
    write_run(layout, run)
    return layout


def writes(name, data):
    """A step's effect: the JSON file it writes in the run folder."""

    def effect(run_dir):
        path = run_dir / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(data), encoding="utf-8")

    return effect


PUSHED = {"created": ["REV-CAM-S01-A-seg-20261130-004"], "audits": ["REV-a", "REV-b"], "at": "2026-11-30T23:00:00"}
EFFECTS = {
    "push": writes("pushed.json", PUSHED),
    "names": writes("names.json", NAMES),
    "result": writes("result.json", {"release": NEW_RELEASE}),
}


def current(layout):
    """The run's state as another process reads it (the heartbeat may be replacing the file right then)."""
    for _ in range(100):
        try:
            return read_run(layout, RUN_ID)
        except (OSError, ValueError):
            time.sleep(0.01)
    return read_run(layout, RUN_ID)


class Steps:
    """A fake `call`: records the step it is asked to run (the state's `step`), its argv, cwd, env and timeout, runs
    the step's effect (the files a real step writes) and returns the scripted exit code and output (default 0)."""

    def __init__(self, layout, script=None, effects=None):
        self.layout = layout
        self.script = dict(script or {})
        self.effects = {**EFFECTS, **(effects or {})}
        self.runs = []
        self.timeouts = {}

    def __call__(self, argv, cwd, env, timeout_s=None):
        step = current(self.layout).step
        self.runs.append((step, list(argv), cwd, dict(env)))
        self.timeouts[step] = timeout_s
        if step in self.effects:
            self.effects[step](self.layout.runs / RUN_ID)
        return self.script.get(step, (0, f"{step} ok"))

    @property
    def names(self):
        return [name for name, *_ in self.runs]

    def argv(self, step):
        """What followed `python -m` for the step's last run."""
        return [argv for name, argv, *_ in self.runs if name == step][-1][2:]


def test_the_names_step_passes_the_classes_in_config_order_and_the_new_class_base(tmp_path):
    layout = make_layout(tmp_path)
    order = ["bbq150", "cheese145", "hot160", "original145", "sourcream150"]
    config = json.loads(layout.camera_config.read_text(encoding="utf-8"))
    config["groups"]["slide"]["classes"] = order
    layout.camera_config.write_text(json.dumps(config), encoding="utf-8")
    settings = {**SETTINGS, "new_class_base": "slide_synth/base_bbq150/slide.pt"}
    argv = cycle_steps._base_names(layout, replace(read_run(layout, RUN_ID), base_release=LIVE), settings)[2:]
    assert flags(argv)["--classes"] == ",".join(order)  # the config's list order, not a set's
    assert flags(argv)["--new-class-base"] == str(layout.root / "slide_synth/base_bbq150/slide.pt")
    assert flags(argv)["--out-base"] == str(layout.runs / RUN_ID / "base.json")


def test_the_train_step_uses_base_json_and_falls_back_to_the_base_release(tmp_path):
    layout = make_layout(tmp_path)
    state = replace(read_run(layout, RUN_ID), base_release=LIVE)
    assert (
        cycle_steps.train_base(layout, state)
        == LIVE_WEIGHTS
        == flags(cycle_steps._train(layout, state, SETTINGS))["--base"]
    )
    writes("base.json", {"weights": "D:/base/slide.pt", "reason": "classes not in the live weights: bbq150"})(
        layout.runs / RUN_ID
    )
    assert cycle_steps.train_base(layout, state) == "D:/base/slide.pt"
    assert flags(cycle_steps._train(layout, state, SETTINGS))["--base"] == "D:/base/slide.pt"


def test_dataset_takes_the_synthetic_sets_from_the_config(tmp_path):
    layout = make_layout(tmp_path)
    writes("names.json", NAMES)(layout.runs / RUN_ID)
    state = replace(read_run(layout, RUN_ID), base_release=LIVE)
    sets = ["slide_synth/dataset_v2", "slide_synth/dataset_v3", "slide_synth/dataset_bbq"]
    settings = {**SETTINGS, "synthetic": sets}
    argv = cycle_steps._dataset(layout, state, settings)
    assert flags(argv)["--synthetic"] == ",".join(str(layout.root / p) for p in sets)
    assert cycle_steps.synthetic_sets(layout, settings) == [layout.root / p for p in sets]


def test_dataset_keeps_the_two_default_sets_without_config(tmp_path):
    layout = make_layout(tmp_path)
    writes("names.json", NAMES)(layout.runs / RUN_ID)
    state = replace(read_run(layout, RUN_ID), base_release=LIVE)
    assert "synthetic" not in SETTINGS
    argv = cycle_steps._dataset(layout, state, SETTINGS)
    assert flags(argv)["--synthetic"] == ",".join(str(p) for p in layout.synthetic)
    assert cycle_steps.synthetic_sets(layout, SETTINGS) == layout.synthetic


def test_dataset_asks_for_real_boxes_of_the_classes_the_gallery_must_hold(tmp_path):
    """R16: the classes of min_gallery_cans (a new flavour) need a real box; synthetic boxes alone fail the check."""
    layout = make_layout(tmp_path)
    writes("names.json", NAMES)(layout.runs / RUN_ID)
    state = replace(read_run(layout, RUN_ID), base_release=LIVE)
    assert flags(cycle_steps._dataset(layout, state, SETTINGS))["--need-real"] == "bbq150"
    two = {**SETTINGS, "min_gallery_cans": {"bbq150": 20, "chili150": 5}}
    assert flags(cycle_steps._dataset(layout, state, two))["--need-real"] == "bbq150,chili150"
    without = {k: v for k, v in SETTINGS.items() if k != "min_gallery_cans"}
    for settings in (without, {**SETTINGS, "min_gallery_cans": {}}):
        assert "--need-real" not in cycle_steps._dataset(layout, state, settings)


def test_dataset_is_strict_about_the_synthetic_sets_the_config_names(tmp_path):
    """R22: when the config names the synthetic sets, one missing or unusable is a data error, not a print."""
    layout = make_layout(tmp_path)
    writes("names.json", NAMES)(layout.runs / RUN_ID)
    state = replace(read_run(layout, RUN_ID), base_release=LIVE)
    settings = {**SETTINGS, "synthetic": ["slide_synth/dataset_v3", "slide_synth/dataset_bbq"]}
    assert flags(cycle_steps._dataset(layout, state, settings))["--strict-synthetic"] is True
    assert "--strict-synthetic" not in cycle_steps._dataset(layout, state, SETTINGS)


def at(text):
    moment = datetime.fromisoformat(text)
    return lambda: moment


def run(layout, stage, steps, clock=NIGHT1, **kwargs):
    return cycle.run_stage(layout, RUN_ID, stage, SETTINGS, call=steps, now=at(clock), **kwargs)


def flags(argv):
    """The --name value pairs of a command line; a bare --name is True."""
    out, i = {}, 0
    while i < len(argv):
        if argv[i].startswith("--"):
            if i + 1 < len(argv) and not argv[i + 1].startswith("--"):
                out[argv[i]] = argv[i + 1]
                i += 2
                continue
            out[argv[i]] = True
        i += 1
    return out


def test_steps_already_done_are_skipped(tmp_path):
    layout = make_layout(tmp_path, status="stage1_running", done=["harvest", "segments", "audits"])
    steps = Steps(layout)
    state = run(layout, 1, steps)
    assert steps.names == STAGE1_STEPS[3:]
    assert state.status == "stage1_done" and state.done == STAGE1_STEPS
    assert read_run(layout, RUN_ID) == state


def test_a_gpu_step_waits_for_the_night(tmp_path):
    layout = make_layout(tmp_path)
    steps = Steps(layout)
    state = run(layout, 1, steps, clock="2026-11-30T14:00:00+07:00")
    assert steps.names == STAGE1_STEPS[:6]  # harvest, segments, audits, rows, gallery and its check run by day
    assert (state.status, state.step, state.done) == ("stage1_paused", "propose_train", STAGE1_STEPS[:6])
    assert state.heartbeat_at == "2026-11-30T14:00:00+07:00" and state.error is None
    later = run(layout, 1, steps, clock=NIGHT1)
    assert steps.names == STAGE1_STEPS and later.status == "stage1_done"
    assert {s.name for s in cycle_steps.STAGE1 + cycle_steps.STAGE2 if s.gpu} == {
        "propose_train",
        "propose_holdout",
        "negatives",
        "train",
        "negatives2",
        "gate",
    }


def test_a_gpu_step_does_not_start_after_its_start_limit(tmp_path):
    """A stop time that has passed reads as the next day's (R19): a proposer started at 05:50 with --until 05:45, or a
    training started at 05:35 with --deadline 05:30, would run through the day. The gate starts by 05:15 (R43)."""
    layout = make_layout(tmp_path, status="stage1_paused", done=STAGE1_STEPS[:6])
    steps = Steps(layout)
    paused = run(layout, 1, steps, clock="2026-12-01T05:50:00+07:00")
    assert (paused.status, paused.step, steps.names) == ("stage1_paused", "propose_train", [])

    layout2 = make_layout(tmp_path / "b", status="stage2_paused", done=STAGE1_STEPS + STAGE2_STEPS[:8])
    steps2 = Steps(layout2)
    paused = run(layout2, 2, steps2, clock="2026-12-01T05:35:00+07:00")
    assert (paused.status, paused.step, steps2.names) == ("stage2_paused", "train", [])
    paused = run(layout2, 2, steps2, clock="2026-12-02T05:20:00+07:00")  # train and negatives2 start, the gate not
    assert (paused.status, paused.step, steps2.names) == ("stage2_paused", "gate", ["train", "negatives2"])
    done = run(layout2, 2, steps2, clock="2026-12-03T05:10:00+07:00")
    assert steps2.names == ["train", "negatives2", "gate", "result"] and done.status == "done"
    layout4 = make_layout(tmp_path / "d", status="stage2_paused", done=STAGE1_STEPS + STAGE2_STEPS[:9])
    steps4 = Steps(layout4)
    paused = run(layout4, 2, steps4, clock="2026-12-01T05:50:00+07:00")  # negatives2 starts by 05:45 (R63)
    assert (paused.status, paused.step, steps4.names) == ("stage2_paused", "negatives2", [])

    layout3 = make_layout(tmp_path / "c", status="stage2_paused", done=STAGE1_STEPS + STAGE2_STEPS[:10])
    steps3 = Steps(layout3)
    settings = {**SETTINGS, "gate_latest_start": "04:00"}
    paused = cycle.run_stage(layout3, RUN_ID, 2, settings, call=steps3, now=at("2026-12-01T04:30:00+07:00"))
    assert (paused.status, paused.step, steps3.names) == ("stage2_paused", "gate", [])


def test_exit_3_pauses_the_stage(tmp_path):
    layout = make_layout(tmp_path)
    steps = Steps(layout, script={"propose_train": (3, "stopped at --until 05:45: the rest waits for the next run")})
    state = run(layout, 1, steps, clock=NIGHT1)
    assert (state.status, state.step) == ("stage1_paused", "propose_train")
    assert "propose_train" not in state.done and state.error is None and state.outcome is None
    steps.script = {}
    again = run(layout, 1, steps, clock=NIGHT2)
    assert steps.names == STAGE1_STEPS[:7] + STAGE1_STEPS[6:]  # the next night goes on from propose_train
    assert again.status == "stage1_done"

    busy_gpu = make_layout(tmp_path / "b", status="stage1_done", done=STAGE1_STEPS)
    steps = Steps(busy_gpu, script={"train": (3, "GPU busy: 12.0 GB free, 18 GB needed")})
    state = run(busy_gpu, 2, steps, clock=NIGHT2)
    assert (state.status, state.step, state.error, state.ended_at) == ("stage2_paused", "train", None, None)


def test_a_harvest_that_gives_up_on_the_lock_pauses_the_stage(tmp_path):
    """R72: harvest exits 3 when another harvest holds the lock too long; the stage waits for a later night."""
    layout = make_layout(tmp_path)
    steps = Steps(layout, script={"harvest": (3, "harvest: another harvest holds the lock")})
    state = run(layout, 1, steps, clock=NIGHT1)
    assert (state.status, state.step, state.error) == ("stage1_paused", "harvest", None)
    assert "harvest" not in state.done


def test_exit_4_ends_the_run_with_its_numbers(tmp_path):
    layout = make_layout(tmp_path)
    numbers = {"real": 0.97, "flavour": 0.8, "counts": {"cans": 40}, "failures": ["flavour 0.800 < 0.900"]}
    steps = Steps(
        layout,
        script={"gate1": (4, "gate 1 FAILED: flavour 0.800 < 0.900")},
        effects={"gate1": writes("gate1.json", numbers)},
    )
    state = run(layout, 1, steps)
    assert steps.names == STAGE1_STEPS[:12]  # no review frame is pushed after a failed gate 1
    assert (state.status, state.ended_at) == ("done", NIGHT1)
    assert state.outcome == {"result": "gate_failed", "step": "gate1", "detail": numbers}
    row = cycle_result.stopped_row(state, LIVE, NIGHT1)
    assert row["stopped_reason"] == f"Training {RUN_ID}: gate 1: flavour 0.800 < 0.900"

    layout2 = make_layout(tmp_path / "b", status="stage1_done", done=STAGE1_STEPS)
    gate = {"first": True, "failures": ["flavour 74% vs live 71%, needs 81%"], "s2_known": 140}
    steps = Steps(layout2, script={"gate": (4, "gate FAILED")}, effects={"gate": writes("gate.json", gate)})
    state = run(layout2, 2, steps, clock=NIGHT2)
    assert state.outcome == {"result": "gate_failed", "step": "gate", "detail": gate}
    assert "result" not in steps.names


def test_exit_5_ends_the_run_with_what_the_data_check_found(tmp_path):
    layout = make_layout(tmp_path, status="stage1_done", done=STAGE1_STEPS)
    errors = ["class hot160 has no box", "CAP-S01-20261125-101500 is a scoring frame"]
    steps = Steps(
        layout,
        script={"dataset": (5, "data check FAILED")},
        effects={"dataset": writes("dataset/check.json", errors)},
    )
    state = run(layout, 2, steps, clock=NIGHT2)
    assert state.status == "done" and "train" not in steps.names
    assert state.outcome == {"result": "data_failed", "step": "dataset", "detail": {"failures": errors}}

    layout2 = make_layout(tmp_path / "b", status="stage1_done", done=STAGE1_STEPS)
    line = "too few held-out answers (S2: 64 cans with a known flavour, needs 100)"
    state = run(layout2, 2, Steps(layout2, script={"s2_check": (5, line)}), clock=NIGHT2)
    assert state.outcome == {"result": "data_failed", "step": "s2_check", "detail": {"output": line}}
    assert line in cycle_result.stopped_row(state, LIVE, NIGHT2)["stopped_reason"]

    layout3 = make_layout(tmp_path / "c")
    state = run(layout3, 1, Steps(layout3, script={"segments": (5, "3 days known, 0 segments\nno usable day")}))
    assert state.outcome["result"] == "data_failed" and state.outcome["step"] == "segments"


def test_a_crash_fails_the_run_with_the_step_and_its_output(tmp_path):
    layout = make_layout(tmp_path, status="stage1_done", done=STAGE1_STEPS)
    cause = "ValueError: --class-order names cheese145 more than once"
    frames = "".join(
        f'  File "C:\\Users\\huyho\\Datagent\\milk_demo\\training\\x{n}.py", line {n}, in f\n' for n in range(9)
    )
    tail = "Traceback (most recent call last):\n" + frames + cause
    steps = Steps(layout, script={"labels": (1, tail)})
    state = run(layout, 2, steps, clock=NIGHT2)
    assert steps.names == STAGE2_STEPS[:6]
    assert (state.status, state.step) == ("failed", "labels")
    assert state.error == f"{cause}\n{tail}"  # the cause first, then the last 20 lines; the step is in `step` (R37)
    assert state.ended_at == NIGHT2 and state.outcome is None
    reason = cycle_result.stopped_row(state, LIVE, NIGHT2)["stopped_reason"]
    assert reason.startswith(f"Training {RUN_ID} stopped at labels: {cause}")  # the step named once

    silent = make_layout(tmp_path / "b")
    state = run(silent, 1, Steps(silent, script={"harvest": (1, "")}))
    assert (state.step, state.error) == ("harvest", "exit 1 without output")


def test_stage2_does_not_start_before_stage1_is_done(tmp_path):
    """It would train on labels nobody proposed."""
    layout = make_layout(tmp_path, status="stage1_paused", done=STAGE1_STEPS[:6])
    before = read_run(layout, RUN_ID)
    steps = Steps(layout)
    with pytest.raises(ValueError, match="stage 1 is not done"):
        run(layout, 2, steps, clock=NIGHT2)
    assert steps.names == [] and read_run(layout, RUN_ID) == before


def test_a_step_that_cannot_start_fails_the_run(tmp_path):
    layout = make_layout(tmp_path, status="stage1_done", done=[*STAGE1_STEPS, "harvest2", "audits2", "rows2", "names"])
    state = run(layout, 2, Steps(layout), clock=NIGHT2)  # names is done but its names.json is gone
    assert (state.status, state.step) == ("failed", "labels") and "names.json" in state.error

    layout2 = make_layout(tmp_path / "b")

    def no_python(argv, cwd, env, timeout_s=None):
        raise FileNotFoundError(2, "The system cannot find the file specified")

    state = cycle.run_stage(layout2, RUN_ID, 1, SETTINGS, call=no_python, now=at(NIGHT1))
    assert (state.status, state.step) == ("failed", "harvest")
    assert state.error.startswith("FileNotFoundError")

    layout3 = make_layout(tmp_path / "c", status="stage1_done", done=STAGE1_STEPS)
    (layout3.releases / "live.json").unlink()  # stage 2 cannot tell which release it trains from
    steps = Steps(layout3)
    state = run(layout3, 2, steps, clock=NIGHT2)
    assert (state.status, state.step, steps.names) == ("failed", "start", [])
    assert state.error.startswith("ValueError: ") and "live.json" in state.error


def test_stage1_sets_the_cutoff_to_21_00_the_next_day(tmp_path):
    layout = make_layout(tmp_path)
    state = run(layout, 1, Steps(layout), clock="2026-11-30T23:30:00+07:00")
    assert (state.status, state.step) == ("stage1_done", None)
    assert state.pushed_at == "2026-11-30T23:30:00+07:00"
    assert state.cutoff == "2026-12-01T21:00:00+07:00"
    assert state.review_audits == ["REV-a", "REV-b"]  # every review frame of the queue, pushed now or before (R14)


@pytest.mark.parametrize(
    ("pushed", "cutoff"),
    [
        ("2026-11-30T23:30:00+07:00", "2026-12-01T21:00:00+07:00"),  # the night, before midnight: the next day
        ("2026-12-01T03:10:00+07:00", "2026-12-01T21:00:00+07:00"),  # the same night after midnight: that day
        ("2026-12-01T06:30:00+07:00", "2026-12-02T21:00:00+07:00"),  # after the night: the next day
        ("2026-11-30T16:30:00+00:00", "2026-12-01T21:00:00+07:00"),  # 23:30 in ICT, written in UTC
    ],
)
def test_the_cutoff_is_21_00_of_the_day_after_the_night_of_the_push(pushed, cutoff):
    got = cycle.review_cutoff(datetime.fromisoformat(pushed), ("22:00", "06:00"), "21:00")
    assert got.isoformat() == cutoff


def test_heartbeat_is_written_while_a_step_runs(tmp_path):
    layout = make_layout(tmp_path)
    start, ticks = datetime(2026, 11, 30, 23, 0, tzinfo=ICT), itertools.count()
    beats = []

    def clock():
        return start + timedelta(seconds=next(ticks))

    def harvest_waits_for_a_beat(run_dir):
        first = current(layout)
        deadline = time.monotonic() + 10
        while time.monotonic() < deadline:
            seen = current(layout)
            if seen.heartbeat_at != first.heartbeat_at:
                beats.append((first, seen))
                return
            time.sleep(0.01)

    steps = Steps(layout, effects={"harvest": harvest_waits_for_a_beat})
    state = cycle.run_stage(layout, RUN_ID, 1, SETTINGS, call=steps, now=clock, beat_every_s=0.01)
    assert beats, "no heartbeat was written while harvest ran"
    first, seen = beats[0]
    assert (first.status, first.step) == ("stage1_running", "harvest")  # written before the step starts
    assert (seen.status, seen.step) == ("stage1_running", "harvest") and seen.heartbeat_at > first.heartbeat_at
    assert state.status == "stage1_done"


def test_steps_get_the_held_out_days_file_in_their_environment(tmp_path, monkeypatch):
    monkeypatch.setenv("AWS_PROFILE", "milk")  # what run-ops.ps1 gives milk-ops, and milk-ops the stage
    layout = make_layout(tmp_path)
    steps = Steps(layout)
    run(layout, 1, steps, clock=NIGHT1)
    run(layout, 2, steps, clock=NIGHT2)
    assert steps.names == STAGE1_STEPS + STAGE2_STEPS
    for name, argv, cwd, env in steps.runs:
        assert env["MILK_HOLDOUT_DAYS"] == str(layout.holdout_file), name
        assert env["PYTHONUNBUFFERED"] == "1" and env["AWS_PROFILE"] == "milk"
        assert cwd == layout.repo
        assert argv[:2] == [str(layout.python(VENVS[name])), "-m"], name


def test_every_command_parses_with_its_own_cli(tmp_path, monkeypatch):
    """Each step's argv goes through the real argparse of the module it runs: no unknown or missing flag."""
    layout = make_layout(tmp_path)
    steps = Steps(layout)
    run(layout, 1, steps, clock=NIGHT1)
    cycle.run_stage(layout, RUN_ID, 2, {**SETTINGS, "bench_file": "bench.json"}, call=steps, now=at(NIGHT2))
    sam3 = make_layout(tmp_path / "sam3")
    with_sam3 = Steps(sam3)
    cycle.run_stage(sam3, RUN_ID, 1, {**SETTINGS, "box_source": "sam3"}, call=with_sam3, now=at(NIGHT1))

    class Parsed(Exception):
        pass

    parse = argparse.ArgumentParser.parse_args

    def parsed(self, args=None, namespace=None):
        raise Parsed(parse(self, args, namespace))

    monkeypatch.setattr(argparse.ArgumentParser, "parse_args", parsed)
    commands = [steps.argv(name) for name in STAGE1_STEPS + STAGE2_STEPS]
    for module, *rest in [*commands, with_sam3.argv("propose_train"), with_sam3.argv("propose_holdout")]:
        with pytest.raises(Parsed):
            importlib.import_module(module).main(rest)


LABELLER = "long-store-v1-det+slide-v4real-20261208"
LABELLER_WEIGHTS = "C:/Users/huyho/Datagent/releases/long-store-v1-det+slide-v4real-20261208/slide.pt"


def labeller_layout(tmp_path, env=None):
    layout = make_layout(tmp_path)
    env = {"MILK_PIPELINE": "long+slide", "MILK_SLIDE_WEIGHTS": LABELLER_WEIGHTS} if env is None else env
    write_release(layout.releases, LABELLER, env=env, kind="baseline")
    return layout


def test_the_proposers_use_the_label_release_and_its_own_folders(tmp_path):
    layout = labeller_layout(tmp_path)
    steps = Steps(layout)
    cycle.run_stage(layout, RUN_ID, 1, {**SETTINGS, "label_release": LABELLER}, call=steps, now=at(NIGHT1))
    proposals = layout.training / "proposals"
    train, holdout = flags(steps.argv("propose_train")), flags(steps.argv("propose_holdout"))
    assert train["--slide-weights"] == holdout["--slide-weights"] == LABELLER_WEIGHTS
    assert train["--out"] == str(proposals / f"slide@{LABELLER}")
    assert holdout["--out"] == str(proposals / f"slide_holdout@{LABELLER}")
    assert flags(steps.argv("redecide_train"))["--proposals"] == train["--out"]
    assert flags(steps.argv("redecide_holdout"))["--proposals"] == holdout["--out"]
    # the audit row keeps the live release's id, though the boxes come from the label release (open point)
    assert flags(steps.argv("push"))["--model-version"] == LIVE


def test_review_answers_are_placed_once_a_label_release_is_or_was_used(tmp_path):
    layout = labeller_layout(tmp_path)
    state = read_run(layout, RUN_ID)
    export = cycle_steps._review_export("audits.json", "review_prev.json")
    read_by_queue = flags(cycle_steps._queue(layout, state, SETTINGS))["--proposals"]
    assert "--proposals" not in flags(export(layout, state, SETTINGS))
    assert not cycle_steps.places_answers(layout, SETTINGS)
    with_release = export(layout, state, {**SETTINGS, "label_release": LABELLER})
    assert flags(with_release)["--proposals"] == read_by_queue and with_release[-2] == "--proposals"
    (layout.proposals / f"{SETTINGS['group']}@{LABELLER}").mkdir(parents=True)
    assert flags(export(layout, state, SETTINGS))["--proposals"] == read_by_queue  # the way back is placed too


def test_the_review_export_with_proposals_parses_with_its_own_cli(tmp_path, monkeypatch):
    layout = labeller_layout(tmp_path)
    steps = Steps(layout)
    cycle.run_stage(layout, RUN_ID, 1, {**SETTINGS, "label_release": LABELLER}, call=steps, now=at(NIGHT1))

    class Parsed(Exception):
        pass

    parse = argparse.ArgumentParser.parse_args

    def parsed(self, args=None, namespace=None):
        raise Parsed(parse(self, args, namespace))

    monkeypatch.setattr(argparse.ArgumentParser, "parse_args", parsed)
    module, *rest = steps.argv("review_prev")
    assert "--proposals" in rest
    with pytest.raises(Parsed) as caught:
        importlib.import_module(module).main(rest)
    assert str(caught.value.args[0].proposals) == flags(steps.argv("queue"))["--proposals"]


@pytest.mark.parametrize("env", [{"MILK_PIPELINE": "long+slide"}, "missing"])
def test_a_label_release_without_slide_weights_fails_the_run_and_never_uses_the_live_ones(tmp_path, env):
    layout = make_layout(tmp_path) if env == "missing" else labeller_layout(tmp_path, env)
    steps = Steps(layout)
    state = cycle.run_stage(layout, RUN_ID, 1, {**SETTINGS, "label_release": LABELLER}, call=steps, now=at(NIGHT1))
    assert (state.status, state.step) == ("failed", "propose_train") and "propose_train" not in steps.names
    assert LABELLER in state.error and "label_release" in state.error


def test_dataset_passes_the_benchmark_file_only_when_the_settings_name_it(tmp_path):
    layout = make_layout(tmp_path)
    writes("names.json", NAMES)(layout.runs / RUN_ID)
    state = replace(read_run(layout, RUN_ID), base_release=LIVE)
    assert "--bench" not in flags(cycle_steps._dataset(layout, state, SETTINGS))
    relative = flags(cycle_steps._dataset(layout, state, {**SETTINGS, "bench_file": "_robust_bench/bench.json"}))
    assert relative["--bench"] == str(layout.root / "_robust_bench" / "bench.json")
    assert list(relative)[-1] == "--out"


def test_dataset_passes_closed_stall_hours_and_light_only_when_the_settings_name_them(tmp_path):
    layout = make_layout(tmp_path)
    writes("names.json", NAMES)(layout.runs / RUN_ID)
    state = replace(read_run(layout, RUN_ID), base_release=LIVE)
    plain = flags(cycle_steps._dataset(layout, state, SETTINGS))
    assert not {"--negative-windows", "--night", "--light"} & set(plain)
    settings = {**SETTINGS, "closed_stall_hours": ["22:30", "05:00"], "light_share": 0.5}
    named = flags(cycle_steps._dataset(layout, state, settings))
    assert named["--negative-windows"] == "whole" and named["--night"] == "22:30,05:00" and named["--light"] == "0.5"
    assert named["--night"] != ",".join(SETTINGS["night"])  # not the hours the loop may use the GPU
    assert list(named)[-1] == "--out"
    only_light = flags(cycle_steps._dataset(layout, state, {**SETTINGS, "light_share": 0.25}))
    assert only_light["--light"] == "0.25" and "--negative-windows" not in only_light and "--night" not in only_light
    text = flags(cycle_steps._dataset(layout, state, {**SETTINGS, "closed_stall_hours": "22:30-05:00"}))
    assert text["--night"] == "22:30-05:00"  # passed as it is: the build command stops on it
    numbers = flags(cycle_steps._dataset(layout, state, {**SETTINGS, "closed_stall_hours": [22, 5]}))
    assert numbers["--night"] == "22,5"  # a list of non-strings reaches the build's own message
    off = flags(cycle_steps._dataset(layout, state, {**SETTINGS, "closed_stall_hours": None, "light_share": None}))
    assert not {"--negative-windows", "--night", "--light"} & set(off)  # null: the key is off
    half = flags(cycle_steps._dataset(layout, state, {**SETTINGS, "closed_stall_hours": None, "light_share": 0.5}))
    assert half["--light"] == "0.5" and "--night" not in half


def test_the_run_record_names_the_label_release(tmp_path):
    """The run's own value (its state), whatever the settings file says when the record is written."""
    layout = labeller_layout(tmp_path)
    state = read_run(layout, RUN_ID)

    def record():
        return json.loads(cycle_record.write_run_record(layout, state, "abc").read_text(encoding="utf-8"))

    assert "label_release" not in record()
    layout.settings_file.write_text(json.dumps({"label_release": LABELLER}), encoding="utf-8")
    assert "label_release" not in record()  # the settings name one, the run labels with the live release
    state.label_release = LABELLER
    assert record()["label_release"] == LABELLER
    layout.settings_file.write_text(json.dumps({"label_release": "other-release"}), encoding="utf-8")
    assert record()["label_release"] == LABELLER
    layout.settings_file.unlink()
    assert record()["label_release"] == LABELLER


def stage1_with(layout, steps, clock, release=None):
    """Stage 1 started as milk-ops starts it: with the settings as loaded then, the settings file naming `release` or
    no label release at all."""
    if release is None:
        layout.settings_file.unlink(missing_ok=True)
    else:
        layout.settings_file.write_text(json.dumps({"label_release": release}), encoding="utf-8")
    return cycle.run_stage(layout, RUN_ID, 1, load_settings(layout), call=steps, now=at(clock))


def test_a_run_keeps_the_label_release_its_stage_1_started_with(tmp_path):
    """The proposers ran with the label release; the setting is removed before the next night: the rest of the run
    reads the release's own folders and places the review answers, and the record names the release."""
    layout = labeller_layout(tmp_path)
    steps = Steps(layout, script={"negatives": (3, "stopped at --until 05:45")})
    paused = stage1_with(layout, steps, NIGHT1, LABELLER)
    assert (paused.status, paused.step, paused.label_release) == ("stage1_paused", "negatives", LABELLER)
    assert {"propose_train", "propose_holdout"} <= set(paused.done)
    steps.script = {}
    done = stage1_with(layout, steps, NIGHT2)
    r = layout.runs / RUN_ID
    assert (done.status, done.label_release) == ("stage1_done", LABELLER)
    assert flags(steps.argv("redecide_train"))["--proposals"] == str(layout.proposals / f"slide@{LABELLER}")
    assert flags(steps.argv("redecide_holdout"))["--proposals"] == str(layout.proposals / f"slide_holdout@{LABELLER}")
    assert flags(steps.argv("review_prev"))["--proposals"] == str(r / "proposals")
    assert json.loads((r / "run.json").read_text(encoding="utf-8"))["label_release"] == LABELLER
    run(layout, 2, steps, clock="2026-12-02T23:00:00+07:00")  # stage 2 too
    assert flags(steps.argv("review_export"))["--proposals"] == str(r / "proposals")
    assert json.loads((r / "run.json").read_text(encoding="utf-8"))["label_release"] == LABELLER


def test_a_run_that_started_without_a_label_release_keeps_the_live_one(tmp_path):
    """Steps are done without the setting; it is set before the next start: the run goes on with the live release and
    the shared folders, and its record names no label release."""
    layout = labeller_layout(tmp_path)
    steps = Steps(layout)
    by_day = stage1_with(layout, steps, "2026-11-30T14:00:00+07:00")  # the steps before the proposers run by day
    assert (by_day.done, by_day.label_release) == (STAGE1_STEPS[:6], None)
    done = stage1_with(layout, steps, NIGHT1, LABELLER)
    assert (done.status, done.label_release) == ("stage1_done", None)
    train, holdout = flags(steps.argv("propose_train")), flags(steps.argv("propose_holdout"))
    assert train["--slide-weights"] == holdout["--slide-weights"] == LIVE_WEIGHTS
    assert train["--out"] == str(layout.proposals / "slide")
    assert holdout["--out"] == str(layout.proposals / "slide_holdout")
    assert flags(steps.argv("redecide_train"))["--proposals"] == train["--out"]
    assert flags(steps.argv("redecide_holdout"))["--proposals"] == holdout["--out"]
    assert "--proposals" not in steps.argv("review_prev")
    assert "label_release" not in json.loads((layout.runs / RUN_ID / "run.json").read_text(encoding="utf-8"))


def test_a_run_with_no_step_done_takes_the_label_release_of_its_next_start(tmp_path):
    """Nothing that depends on the setting has run yet, so the start that does the first step fixes it."""
    layout = labeller_layout(tmp_path)
    steps = Steps(layout, script={"harvest": (3, "harvest: another harvest holds the lock")})
    paused = stage1_with(layout, steps, NIGHT1)
    assert (paused.status, paused.done, paused.label_release) == ("stage1_paused", [], None)
    steps.script = {}
    done = stage1_with(layout, steps, NIGHT2, LABELLER)
    assert (done.status, done.label_release) == ("stage1_done", LABELLER)
    assert flags(steps.argv("propose_train"))["--slide-weights"] == LABELLER_WEIGHTS
    assert flags(steps.argv("redecide_holdout"))["--proposals"] == str(layout.proposals / f"slide_holdout@{LABELLER}")
    assert flags(steps.argv("review_prev"))["--proposals"] == str(layout.runs / RUN_ID / "proposals")


def test_with_box_source_sam3_both_proposers_run_sam3_in_its_own_venv(tmp_path):
    """hoang 16/12: SAM 3 finds the boxes, the fewest cans missed. Everything else of the stage stays as it is."""
    layout = make_layout(tmp_path)
    steps = Steps(layout)
    cycle.run_stage(layout, RUN_ID, 1, {**SETTINGS, "box_source": "sam3"}, call=steps, now=at(NIGHT1))
    assert steps.names == STAGE1_STEPS
    for name, argv, _, _ in steps.runs:
        venv = "sam3" if name in ("propose_train", "propose_holdout") else VENVS[name]
        assert argv[0] == str(layout.python(venv)), name
    for name, folder in (("propose_train", "slide"), ("propose_holdout", "slide_holdout")):
        got = flags(steps.argv(name))
        assert got["--sam3"] == str(layout.sam3) and "--yoloe" not in got and "--prompts-from" not in got
        assert got["--slide-weights"] == LIVE_WEIGHTS and got["--out"] == str(layout.training / "proposals" / folder)
    assert flags(steps.argv("negatives"))["--yoloe"] == str(layout.yoloe)


def test_box_source_yoloe_or_null_is_the_loop_of_before(tmp_path):
    for n, value in enumerate(("yoloe", None)):
        layout = make_layout(tmp_path / str(n))
        steps = Steps(layout)
        cycle.run_stage(layout, RUN_ID, 1, {**SETTINGS, "box_source": value}, call=steps, now=at(NIGHT1))
        _, argv, _, _ = next(r for r in steps.runs if r[0] == "propose_train")
        assert argv[0] == str(layout.python("label")) and flags(steps.argv("propose_train"))["--yoloe"]


def test_an_unknown_box_source_fails_the_run_and_never_falls_back(tmp_path):
    layout = make_layout(tmp_path)
    steps = Steps(layout)
    state = cycle.run_stage(layout, RUN_ID, 1, {**SETTINGS, "box_source": "sam4"}, call=steps, now=at(NIGHT1))
    assert (state.status, state.step) == ("failed", "propose_train") and "propose_train" not in steps.names
    assert "box_source" in state.error and "sam4" in state.error


def test_stage1_commands_carry_their_inputs(tmp_path):
    layout = make_layout(tmp_path)
    steps = Steps(layout)
    run(layout, 1, steps, clock=NIGHT1)
    r, t = layout.runs / RUN_ID, layout.training
    segments, until = str(t / "segments" / "slide" / "all.json"), "05:45"

    assert steps.argv("harvest") == [
        "training.store_view.harvest",
        "--camera",
        CAMERA,
        "--auto-range",
        "--out",
        str(layout.root / "store_frames"),
        "--profile",
        "milk",
    ]
    assert flags(steps.argv("segments")) == {
        "--frames": str(layout.frames),
        "--region": "818,113,1520,720",
        "--truth": str(layout.truth),
        "--out": str(t / "segments" / "slide"),
    }
    assert steps.argv("audits") == ["ops.audit_facts", "export", "--camera", CAMERA, "--out", str(r / "audits.json")]
    assert flags(steps.argv("rows"))["--out-rows"] == str(r / "rows.json")
    gallery = flags(steps.argv("gallery"))
    assert gallery["--exclude-holdout"] is True and gallery["--rows"] == str(r / "rows.json")

    train = flags(steps.argv("propose_train"))
    assert train["--split"] == "train" and train["--until"] == until and "--keyframes-in" not in train
    assert train["--slide-weights"] == LIVE_WEIGHTS and train["--yoloe"] == str(layout.yoloe)
    assert train["--gallery"] == str(r / "gallery.npz") and train["--out"] == str(t / "proposals" / "slide")
    assert train["--segments"] == segments and train["--per-segment"] == "30"
    holdout = flags(steps.argv("propose_holdout"))
    assert holdout["--split"] == "holdout" and holdout["--keyframes-in"] == str(layout.truth)
    assert holdout["--out"] == str(t / "proposals" / "slide_holdout") and holdout["--until"] == until
    negatives = flags(steps.argv("negatives"))
    assert negatives["--until"] == until and negatives["--per-night"] == "20"
    assert negatives["--out-dir"] == str(layout.negatives_dir)

    assert flags(steps.argv("redecide_train"))["--out"] == str(r / "proposals")
    assert flags(steps.argv("redecide_holdout"))["--proposals"] == str(t / "proposals" / "slide_holdout")
    gate1 = flags(steps.argv("gate1"))
    assert gate1["--score-region"] == "880,120,1520,720" and gate1["--json-out"] == str(r / "gate1.json")
    assert gate1["--proposals"] == str(r / "proposals_holdout") and gate1["--group"] == "slide"
    assert flags(steps.argv("review_prev"))["--audits-file"] == str(r / "audits.json")
    queue = flags(steps.argv("queue"))
    assert queue["--review"] == str(r / "review_prev.json") and queue["--cap"] == "20"
    assert queue["--existing-review"] == str(r / "audits.json") and queue["--config"] == str(layout.camera_config)
    push = flags(steps.argv("push"))
    assert push["--review"] == str(r / "review_prev.json") and push["--model-version"] == LIVE
    assert push["--out-json"] == str(r / "pushed.json") and push["--camera"] == CAMERA
    assert "--analytics-bucket" not in push  # the push finds the backend's bucket itself
    assert push["--table"] == "milk-backend-development-audits"


def test_stage2_trains_from_the_live_weights_in_their_class_order(tmp_path):
    layout = make_layout(tmp_path, status="stage1_done", done=STAGE1_STEPS)
    steps = Steps(layout)
    state = run(layout, 2, steps, clock=NIGHT2)
    r, order = layout.runs / RUN_ID, ",".join(NAMES)
    assert steps.names == STAGE2_STEPS  # harvest2 first: the held-out day's frames are on disk before the gate (R33)
    assert steps.argv("harvest2") == [
        "training.store_view.harvest",
        "--camera",
        CAMERA,
        "--auto-range",
        "--out",
        str(layout.root / "store_frames"),
        "--profile",
        "milk",
    ]
    assert flags(steps.argv("audits2"))["--out"] == str(r / "audits2.json")
    assert flags(steps.argv("rows2"))["--out-missed"] == str(r / "missed2.json")
    assert flags(steps.argv("names")) == {
        "--base": LIVE_WEIGHTS,
        "--out": str(r / "names.json"),
        "--classes": ",".join(sorted(NAMES)),
        "--out-base": str(r / "base.json"),
    }  # no new_class_base in the settings: no --new-class-base
    assert flags(steps.argv("review_export"))["--out"] == str(r / "review.json")
    labels = flags(steps.argv("labels"))
    assert labels["--class-order"] == order and labels["--rows"] == str(r / "rows2.json")
    assert labels["--missed"] == str(r / "missed2.json") and labels["--review"] == str(r / "review.json")
    s2 = flags(steps.argv("s2_check"))
    assert s2["--min"] == "100" and s2["--holdout-days"] == str(layout.holdout_file)
    dataset = flags(steps.argv("dataset"))
    assert dataset["--names"] == order and "--previous" not in dataset  # no earlier run
    assert dataset["--synthetic"] == ",".join(str(p) for p in layout.synthetic)
    assert dataset["--region"] == "818,113,1520,720" and dataset["--out"] == str(r / "dataset")
    assert flags(steps.argv("train")) == {
        "--data": str(r / "dataset" / "data.yaml"),
        "--base": LIVE_WEIGHTS,
        "--out": str(r / "train"),
        "--hours": "4",
        "--min-hours": "4",  # min_train_hours absent: the full train_hours (R58)
        "--deadline": "05:30",
        "--vram-gb": "16",
        "--min-free-gb": "18",
        "--batch": "8",  # train_batch absent (R65)
    }
    negatives = flags(steps.argv("negatives2"))  # stage 1's command again, for the nights since (R63)
    assert steps.argv("negatives2")[:2] == ["training.store_view.slide_dataset", "negatives"]
    assert negatives["--until"] == "05:45" and negatives["--per-night"] == "20"
    assert negatives["--out-dir"] == str(layout.negatives_dir) and negatives["--frames"] == str(layout.frames)
    gate = flags(steps.argv("gate"))
    assert gate["--min-free-gb"] == "18"  # R64: a busy GPU pauses the gate as it pauses training
    assert gate["--live-release"] == str(layout.releases / LIVE / "release.json")
    assert gate["--new-weights"] == str(r / "train" / "slide.pt") and gate["--truth-region"] == "880,120,1520,720"
    assert gate["--env-file"] == str(layout.worker_env) and gate["--th-segments"] == str(layout.th_segments)
    assert steps.argv("result") == [
        "ops.cycle_result",
        "make",
        "--root",
        str(layout.root),
        "--camera",
        CAMERA,
        "--run",
        RUN_ID,
    ]
    assert state.status == "done" and state.step is None and state.ended_at == NIGHT2
    assert state.outcome == {"result": "passed", "step": "result", "detail": {"release": NEW_RELEASE}}
    assert (state.stage, state.stage2_started_at, state.base_release) == (2, NIGHT2, LIVE)
    assert state.labels_until == NIGHT2  # the export of stage 2: new clean labels count from here


def test_training_needs_the_hours_the_settings_ask_for(tmp_path):
    layout = make_layout(tmp_path, status="stage1_done", done=STAGE1_STEPS)
    steps = Steps(layout)
    settings = {**SETTINGS, "min_train_hours": 3, "train_batch": 4}
    cycle.run_stage(layout, RUN_ID, 2, settings, call=steps, now=at(NIGHT2))
    train = flags(steps.argv("train"))
    assert (train["--min-hours"], train["--batch"]) == ("3", "4")


def test_the_dataset_is_compared_with_the_latest_earlier_set_that_passed(tmp_path):
    layout = make_layout(tmp_path, status="stage1_done", done=STAGE1_STEPS)

    def earlier(run_id, passed):
        done = ["dataset"] if passed else []
        write_run(layout, RunState(id=run_id, status="done", stage=2, created_at="x", trigger="schedule", done=done))
        readme = layout.runs / run_id / "dataset" / "README.json"
        readme.parent.mkdir(parents=True)
        readme.write_text(json.dumps({"boxes_per_class": {"original145": 100}}), encoding="utf-8")
        return readme

    good = earlier("train-20261115-2200", passed=True)
    earlier("train-20261120-2200", passed=False)  # its check failed: it says nothing of the labels before
    earlier("train-20261214-2200", passed=True)  # not earlier than this run
    corrupt = earlier("train-20261122-2200", passed=True).parent.parent / "state.json"
    corrupt.write_text("[]", encoding="utf-8")  # a state that cannot be read is no measure either
    steps = Steps(layout)
    run(layout, 2, steps, clock=NIGHT2)
    assert flags(steps.argv("dataset"))["--previous"] == str(good)


def test_stage2_records_its_start_and_base_release_once(tmp_path):
    layout = make_layout(tmp_path, status="stage1_done", done=STAGE1_STEPS)
    steps = Steps(layout, script={"train": (3, "GPU busy")})
    paused = run(layout, 2, steps, clock=NIGHT2)
    assert (paused.stage2_started_at, paused.base_release) == (NIGHT2, LIVE)
    write_release(layout.releases, "other", env={"MILK_SLIDE_WEIGHTS": "C:/other.pt"}, kind="detector")
    release.write_pointer(layout.releases, release.Pointer(live="other", previous=LIVE))
    steps.script = {}
    done = run(layout, 2, steps, clock="2026-12-02T23:00:00+07:00")
    assert (done.status, done.stage2_started_at, done.base_release) == ("done", NIGHT2, LIVE)


def test_stage2_trains_from_its_base_release_whatever_live_json_says_meanwhile(tmp_path):
    """R44: a roll-back while stage 2 waits must not make it train from one release and name another as parent."""
    layout = make_layout(tmp_path, status="stage1_done", done=STAGE1_STEPS)
    steps = Steps(layout, script={"audits2": (3, "paused")})
    assert run(layout, 2, steps, clock=NIGHT2).base_release == LIVE  # read once, as stage 2 starts
    write_release(layout.releases, "other", env={"MILK_SLIDE_WEIGHTS": "C:/other.pt"}, kind="detector")
    release.write_pointer(layout.releases, release.Pointer(live="other", previous=LIVE))
    steps.script = {"train": (3, "GPU busy")}
    run(layout, 2, steps, clock="2026-12-02T23:00:00+07:00")
    assert flags(steps.argv("names"))["--base"] == LIVE_WEIGHTS
    (layout.releases / "live.json").unlink()  # no stage 2 step reads it again
    steps.script = {}
    done = run(layout, 2, steps, clock="2026-12-03T23:00:00+07:00")
    assert (done.status, done.base_release) == ("done", LIVE)
    assert flags(steps.argv("train"))["--base"] == LIVE_WEIGHTS
    assert flags(steps.argv("gate"))["--live-release"] == str(layout.releases / LIVE / "release.json")


def test_a_failed_note_never_undoes_a_step_that_succeeded(tmp_path, monkeypatch):
    """steps.json is bookkeeping: a note that cannot be written leaves the step done (else a restart would run it, and
    the result step, again)."""
    layout = make_layout(tmp_path)
    note = cycle._note_attempt

    def failing(run_dir, step, **fields):
        if step in ("harvest", "push") or "ended_at" in fields:
            raise PermissionError(13, "steps.json is open in another program")
        note(run_dir, step, **fields)

    monkeypatch.setattr(cycle, "_note_attempt", failing)
    state = run(layout, 1, Steps(layout))
    assert (state.status, state.done) == ("stage1_done", STAGE1_STEPS)
    assert read_run(layout, RUN_ID).done == STAGE1_STEPS


def test_a_run_that_ended_is_not_run_again(tmp_path):
    for status in ("done", "failed"):
        layout = make_layout(tmp_path / status, status=status, done=STAGE1_STEPS[:10])
        steps = Steps(layout)
        assert run(layout, 1, steps).status == status and steps.names == []


def test_the_run_record_gathers_inputs_and_numbers(tmp_path):
    layout = make_layout(tmp_path)
    r, segments = layout.runs / RUN_ID, layout.training / "segments" / "slide"
    gate = {
        "first": True,
        "live": {"pooled": {"found": 0.86, "flavour": 0.71}},
        "new": {"pooled": {"found": 0.9, "flavour": 0.83}},
        "s2_known": 140,
        "failures": [],
    }
    readme = {
        "counts": {"real_train_labelled": 40, "synthetic_train": 40},
        "boxes_per_class": {"original145": 120, "sourcream150": 300, "cheese145": 90, "hot160": 25},
        "frames": ["CAP-S01-20261130-101500", "CAP-S01-20261130-102000"],
    }
    used = {"TRN-CAM-S01-A-1": "alice", "TRN-CAM-S01-A-2": "bob", "REV-CAM-S01-A-seg-20261130-001": "alice"}
    used["CMP-CAM-S01-A-1"] = "carol"
    rows = [
        {"audit_id": "TRN-CAM-S01-A-1", "kind": "flavour", "sku": "hot160"},
        {"audit_id": "TRN-CAM-S01-A-2", "kind": "flavour", "sku": "hot160"},
        {"audit_id": "REV-CAM-S01-A-seg-20261130-001", "kind": "flavour", "sku": "cheese145"},
        {"audit_id": "TRN-CAM-S01-A-2", "kind": "mask", "sku": None},
    ]
    days = {"20261130": {"inside_share": 0.97, "usable": True}, "20261128": {"inside_share": 0.41, "usable": False}}
    for name, data in (
        ("gate.json", gate),
        ("dataset/README.json", readme),
        ("labels/used_audits.json", used),
        ("labels/summary.json", {"written": 40, "person_relabelled": 2, "person_masked": 1, "used_audits": 4}),
        ("rows2.json", rows),
        ("missed2.json", [{"x": 1}, {"x": 2}]),
        ("pushed.json", PUSHED),
        ("audits2.json", [{"audit_id": "REV-a", "status": "done"}, {"audit_id": "REV-b", "status": "pending"}]),
    ):
        writes(name, data)(r)
    writes("days.json", days)(segments)
    writes("all.json", [{"id": f"seg-20261130-00{n}", "kind": "day", "split": "train"} for n in (1, 2, 3)])(segments)
    state = read_run(layout, RUN_ID)
    state.cutoff, state.outcome = "2026-12-01T21:00:00+07:00", {"result": "passed", "step": "result", "detail": {}}

    path = cycle_record.write_run_record(layout, state, "abc123")
    record = json.loads(path.read_text(encoding="utf-8"))
    assert path == r / "run.json"
    assert (record["id"], record["group"], record["trigger"], record["commit"]) == (RUN_ID, "slide", "labels", "abc123")
    assert record["gate"]["new"]["pooled"]["flavour"] == 0.83 and record["gate"]["first"] is True
    assert record["dataset"]["boxes_per_class"] == readme["boxes_per_class"]
    assert record["dataset"]["counts"]["synthetic_train"] == 40
    assert record["used_audits"]["count"] == {"CMP": 1, "REV": 1, "TRN": 2}
    assert record["used_audits"]["ids"]["TRN"] == ["TRN-CAM-S01-A-1", "TRN-CAM-S01-A-2"]
    assert (record["used_audits"]["label_frames"], record["used_audits"]["labellers"]) == (4, 3)
    labels = record["labels"]
    assert labels["by_kind"] == {"flavour": 3, "mask": 1} and labels["by_class"] == {"cheese145": 1, "hot160": 2}
    assert labels["by_source"] == {"REV": 1, "TRN": 3} and labels["missed_points"] == 2
    assert (record["labels_written"]["person_relabelled"], record["labels_written"]["person_masked"]) == (2, 1)
    assert record["segments"]["dropped_days"] == ["20261128"]
    assert record["segments"]["days"]["20261130"] == {"inside_share": 0.97, "usable": True, "segments": 3}
    assert record["review"]["answered"] == ["REV-a"] and record["review"]["cutoff"] == state.cutoff
    assert record["region"] == [818, 113, 1520, 720] and record["outcome"] == state.outcome
    assert "base_weights" not in record  # no base.json: the run trained from the base release
    writes("base.json", {"weights": "D:/base/slide.pt", "reason": "classes not in the live weights: bbq150"})(r)
    record = json.loads(cycle_record.write_run_record(layout, state, "abc123").read_text(encoding="utf-8"))
    assert record["base_weights"] == "D:/base/slide.pt"
    assert record["base_reason"] == "classes not in the live weights: bbq150"
    assert "train" not in record and "gate1" not in record  # files not there yet are left out


def test_the_record_is_written_at_the_end_of_every_stage(tmp_path, monkeypatch):
    monkeypatch.setattr(cycle, "head_commit", lambda repo: "abc123")
    layout = make_layout(tmp_path)
    run(layout, 1, Steps(layout), clock="2026-11-30T14:00:00+07:00")  # paused by day
    record = json.loads((layout.runs / RUN_ID / "run.json").read_text(encoding="utf-8"))
    assert (record["status"], record["step"], record["commit"]) == ("stage1_paused", "propose_train", "abc123")
    harvest = record["steps"]["harvest"]
    assert len(harvest) == 1 and harvest[0]["exit"] == 0
    assert harvest[0]["started_at"] == harvest[0]["ended_at"] == "2026-11-30T14:00:00+07:00"
    assert "propose_train" not in record["steps"]  # it never started

    run(layout, 1, Steps(layout, script={"propose_train": (1, "CUDA error")}), clock=NIGHT1)
    record = json.loads((layout.runs / RUN_ID / "run.json").read_text(encoding="utf-8"))
    assert (record["status"], record["step"], record["error"]) == ("failed", "propose_train", "CUDA error")
    assert record["steps"]["propose_train"][0]["exit"] == 1


def test_run_idle_returns_the_exit_code_and_the_last_20_lines(tmp_path, capsys):
    script = "import os, sys\nfor i in range(30): print('line', i)\nprint(os.environ['MARK'], file=sys.stderr)\n"
    script += "open('here.txt', 'w').close()\nsys.exit(7)"
    env = {**os.environ, "MARK": "the end", "PYTHONUNBUFFERED": "1"}
    code, tail = cycle_process.run_idle([sys.executable, "-c", script], tmp_path, env)
    lines = tail.splitlines()
    assert code == 7 and len(lines) == 20
    assert lines[0] == "line 11" and lines[-1] == "the end"  # stderr too
    assert (tmp_path / "here.txt").exists()  # it ran in the folder given
    assert "line 0" in capsys.readouterr().out  # the whole output goes on to this process's log


def test_run_idle_starts_steps_at_idle_priority_on_windows(tmp_path, monkeypatch):
    seen = {}

    class FakePopen:
        def __init__(self, argv, **kwargs):
            seen.update(kwargs, argv=argv)
            self.stdout = io.StringIO("one\ntwo\n")

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

        def wait(self):
            return 0

    monkeypatch.setattr(cycle_process.subprocess, "Popen", FakePopen)
    monkeypatch.setattr(cycle_process.sys, "platform", "win32")
    assert cycle_process.run_idle(["python", "-m", "x"], tmp_path, {"A": "1"}) == (0, "one\ntwo")
    assert seen["creationflags"] == 0x40 and seen["cwd"] == tmp_path and seen["env"] == {"A": "1"}
    assert seen["start_new_session"] is False  # POSIX only: there the step gets a process group of its own


@pytest.mark.parametrize(
    ("clock", "proposers", "train", "gate"),
    [
        ("22:00", 8.75, 8.5, 6),  # killed at 06:45, 06:30, and after 6 h (07:00 would come later)
        ("02:00", 4.75, 4.5, 5),  # the gate: 07:00 comes first
        ("04:30", 2.25, 2.0, 2.5),
    ],
)
def test_each_step_is_killed_at_its_own_time(tmp_path, clock, proposers, train, gate):
    """R38: the proposers and the night's negatives an hour after their --until, training an hour after its
    --deadline, any other step after step_timeout_hours; R43: the gate at 07:00 or after step_timeout_hours."""
    layout = make_layout(tmp_path)
    steps = Steps(layout)
    run(layout, 1, steps, clock=f"2026-11-30T{clock}:00+07:00")
    run(layout, 2, steps, clock=f"2026-12-01T{clock}:00+07:00")
    hour = 3600
    for name in ("propose_train", "propose_holdout", "negatives", "negatives2"):
        assert steps.timeouts[name] == proposers * hour, name
    assert steps.timeouts["train"] == train * hour and steps.timeouts["gate"] == gate * hour
    for name in ("harvest", "gate1", "push", "labels", "dataset", "result"):
        assert steps.timeouts[name] == 6 * hour, name  # step_timeout_hours absent: 6 h


def test_step_timeout_hours_is_no_floor_for_the_night_s_steps(tmp_path):
    layout = make_layout(tmp_path)
    steps = Steps(layout)
    settings = {**SETTINGS, "step_timeout_hours": 10}
    cycle.run_stage(layout, RUN_ID, 1, settings, call=steps, now=at("2026-11-30T22:00:00+07:00"))
    cycle.run_stage(layout, RUN_ID, 2, settings, call=steps, now=at("2026-12-01T22:00:00+07:00"))
    hour = 3600
    assert steps.timeouts["harvest"] == steps.timeouts["result"] == 10 * hour
    assert steps.timeouts["propose_train"] == 8.75 * hour and steps.timeouts["train"] == 8.5 * hour
    assert steps.timeouts["gate"] == 9 * hour  # 07:00 comes before 10 h


def test_a_step_past_its_timeout_is_killed_and_fails_the_run(tmp_path, monkeypatch):
    layout = make_layout(tmp_path)
    killed, pids = threading.Event(), []

    class Hanging:
        """A step that never ends by itself: its output stops until it is killed."""

        pid = 4242

        def __init__(self, argv, **kwargs):
            self.stdout = self.lines()

        def lines(self):
            yield "harvest: 3 days to fetch\n"
            killed.wait(30)

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

        def poll(self):
            return 1 if killed.is_set() else None

        def wait(self):
            return 1

    def kill(pid):
        pids.append(pid)
        killed.set()

    monkeypatch.setattr(cycle_process.subprocess, "Popen", Hanging)
    settings = {**SETTINGS, "step_timeout_hours": 0.0001}  # 0.36 s
    call = functools.partial(cycle_process.run_idle, kill=kill)
    state = cycle.run_stage(layout, RUN_ID, 1, settings, call=call, now=at(NIGHT1), beat_every_s=0.01)
    assert (state.status, state.step, state.error) == ("failed", "harvest", "timed out after 0.0001 h")
    assert state.ended_at == NIGHT1
    assert pids == [4242]  # the step's own pid: kill_tree ends it with every process it started
    assert not [t for t in threading.enumerate() if t.name == "heartbeat"]  # the heartbeat stopped with the step
    reason = cycle_result.stopped_row(state, LIVE, NIGHT1)["stopped_reason"]
    assert reason == f"Training {RUN_ID} stopped at harvest: timed out after 0.0001 h"


def test_run_idle_kills_the_whole_step_at_its_timeout(tmp_path):
    """A venv's python.exe runs the real interpreter as its child, and a step may start more: all of them must end,
    else the step's output pipe stays open and the stage waits on it."""
    grandchild = "import time; open('grandchild.txt', 'w').close(); time.sleep(120)"
    script = f"import subprocess, sys, time\nsubprocess.Popen([sys.executable, '-c', {grandchild!r}])\ntime.sleep(120)"
    started = time.monotonic()
    with pytest.raises(cycle_process.StepTimedOut):
        cycle_process.run_idle(
            [sys.executable, "-c", script], tmp_path, {**os.environ, "PYTHONUNBUFFERED": "1"}, timeout_s=3
        )
    assert (tmp_path / "grandchild.txt").exists()  # it had started before the kill
    assert time.monotonic() - started < 60  # had the grandchild lived, its pipe would have kept this for 120 s


def test_the_stage_process_imports_neither_numpy_nor_cv2():
    """It runs in milk-ops' venv (.venv-ops), which has boto3 and the standard library only."""
    code = "import sys, ops.cycle; print(sorted(m for m in ('numpy', 'cv2', 'ultralytics') if m in sys.modules))"
    done = subprocess.run([sys.executable, "-c", code], cwd=REPO, capture_output=True, text=True, check=True)
    assert done.stdout.strip() == "[]"


def test_the_commit_comes_from_git_or_is_empty(tmp_path):
    commit = cycle_record.head_commit(REPO)
    assert len(commit) == 40 and int(commit, 16) >= 0
    assert cycle_record.head_commit(tmp_path) == ""


SHA = "0123456789abcdef0123456789abcdef01234567"


def without_git(monkeypatch):
    def missing(*args, **kwargs):
        raise FileNotFoundError(2, "git is not on PATH")

    monkeypatch.setattr(cycle_record.subprocess, "run", missing)


@pytest.mark.parametrize(
    ("files", "found"),
    [
        ({"HEAD": "ref: refs/heads/main\n", "refs/heads/main": f"{SHA}\n"}, SHA),  # a branch, its ref file
        ({"HEAD": "ref: refs/heads/main\n", "packed-refs": f"# pack-refs\n{SHA} refs/heads/main\n"}, SHA),
        ({"HEAD": f"{SHA}\n"}, SHA),  # detached
        ({"HEAD": "ref: refs/heads/gone\n"}, ""),
        ({"HEAD": "not a commit\n"}, ""),
    ],
)
def test_without_git_on_path_the_commit_is_read_from_the_git_folder(tmp_path, monkeypatch, files, found):
    """R65 (the review's Minor 11): the stage runs as SYSTEM, whose PATH may have no git."""
    for name, text in files.items():
        (tmp_path / ".git" / name).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / ".git" / name).write_text(text, encoding="utf-8")
    without_git(monkeypatch)
    assert cycle_record.head_commit(tmp_path) == found


def test_the_cli_runs_one_stage_with_the_camera_settings(tmp_path, monkeypatch):
    layout = make_layout(tmp_path)
    seen = {}

    def fake(lay, run_id, stage, settings, **kwargs):
        seen.update(layout=lay, run=run_id, stage=stage, settings=settings)
        state = read_run(lay, run_id)
        state.status = "failed"
        return state

    monkeypatch.setattr(cycle, "run_stage", fake)
    argv = ["--root", str(layout.root), "--camera", CAMERA, "--run", RUN_ID, "--stage", "2"]
    assert cycle.main(argv) == 1
    assert seen == {"layout": layout, "run": RUN_ID, "stage": 2, "settings": load_settings(layout)}


def test_gallery_check_runs_right_after_the_gallery(tmp_path):
    names = [s.name for s in cycle_steps.STAGE1]
    assert names[names.index("gallery") + 1] == "gallery_check"
    layout = make_layout(tmp_path)
    argv = cycle_steps._gallery_check(layout, read_run(layout, RUN_ID), SETTINGS)
    assert argv[:2] == ["training.store_view.slide_gallery", "check"]
    assert flags(argv)["--gallery"] == str(layout.runs / RUN_ID / "gallery.npz")
    assert argv[argv.index("--min") + 1] == "bbq150=20"
    plain = cycle_steps._gallery_check(
        layout, read_run(layout, RUN_ID), {k: v for k, v in SETTINGS.items() if k != "min_gallery_cans"}
    )
    assert "--min" not in plain


DRAWN = [
    {"day": "2026-11-30", "start": "2026-11-29", "drawn_at": "2026-11-28T22:01:00+07:00"},
    {"day": "2026-12-03", "start": "2026-12-02", "drawn_at": "2026-12-01T23:05:00+07:00"},  # after stage 2 began
]
SWITCHES_ON = {**SETTINGS, "mask_ghosts": True, "label_free": {"enabled": True}}


def run_both_stages(layout, settings, steps):
    layout.holdout_file.parent.mkdir(parents=True, exist_ok=True)
    layout.holdout_file.write_text(json.dumps(DRAWN), encoding="utf-8")
    cycle.run_stage(layout, RUN_ID, 1, settings, call=steps, now=at(NIGHT1))
    cycle.run_stage(layout, RUN_ID, 2, settings, call=steps, now=at(NIGHT2))


def test_the_switches_reach_their_steps_only_when_on(tmp_path):
    off = make_layout(tmp_path / "off")
    steps = Steps(off)
    run_both_stages(off, SETTINGS, steps)
    assert "--mask-ghosts" not in steps.argv("labels") and "--mask-ghosts" not in steps.argv("gate1")
    assert not {"--gallery", "--label-free"} & set(flags(steps.argv("gate")))
    assert "--label-free-check" not in steps.argv("result")

    on = make_layout(tmp_path / "on")
    steps = Steps(on)
    run_both_stages(on, SWITCHES_ON, steps)
    gate = flags(steps.argv("gate"))
    lf = json.loads(gate["--label-free"])
    assert lf["day"] == "2026-11-30" and lf["min_read_boxes"] == 100  # the drawn day before stage 2 began; defaults
    assert lf == {"day": "2026-11-30", **asdict(settings_of(SWITCHES_ON))}
    assert gate["--gallery"].endswith("gallery.npz") and gate["--gallery"].startswith(str(on.runs / RUN_ID))
    assert "--mask-ghosts" in steps.argv("labels") and "--label-free-check" in steps.argv("result")

    only_mask = make_layout(tmp_path / "mask")
    steps = Steps(only_mask)
    run_both_stages(only_mask, {**SETTINGS, "mask_ghosts": True}, steps)
    assert "--mask-ghosts" in steps.argv("labels") and "--mask-ghosts" in steps.argv("gate1")  # gate 1 counts it
    assert "--gallery" not in flags(steps.argv("gate")) and "--label-free-check" not in steps.argv("result")


def test_the_label_free_day_is_null_when_no_day_was_drawn_before_stage_2(tmp_path):
    layout = make_layout(tmp_path)
    steps = Steps(layout)
    run_both_stages(layout, SWITCHES_ON, steps)
    layout.holdout_file.write_text("[]", encoding="utf-8")
    state = read_run(layout, RUN_ID)
    assert json.loads(flags(cycle_steps._gate(layout, state, SWITCHES_ON))["--label-free"])["day"] is None


def test_every_command_parses_with_the_switches_on(tmp_path, monkeypatch):
    layout = make_layout(tmp_path)
    steps = Steps(layout)
    run_both_stages(layout, SWITCHES_ON, steps)

    class Parsed(Exception):
        pass

    parse = argparse.ArgumentParser.parse_args

    def parsed(self, args=None, namespace=None):
        raise Parsed(parse(self, args, namespace))

    monkeypatch.setattr(argparse.ArgumentParser, "parse_args", parsed)
    seen = {}
    for name in ("gate1", "labels", "gate", "result"):
        module, *rest = steps.argv(name)
        with pytest.raises(Parsed) as caught:
            importlib.import_module(module).main(rest)
        seen[name] = caught.value.args[0]
    assert seen["gate1"].mask_ghosts is True and seen["labels"].mask_ghosts is True
    assert seen["gate"].gallery
    day, parsed_settings = seen["gate"].label_free  # the gate's own parser read the JSON
    assert day == "2026-11-30" and parsed_settings == settings_of(SWITCHES_ON)
    assert seen["result"].label_free_check is True


def two_stages(layout, first, second, steps):
    """Stage 1 with one set of settings, stage 2 a day later with another (the switch flipped between them)."""
    layout.holdout_file.parent.mkdir(parents=True, exist_ok=True)
    layout.holdout_file.write_text(json.dumps(DRAWN), encoding="utf-8")
    cycle.run_stage(layout, RUN_ID, 1, first, call=steps, now=at(NIGHT1))
    cycle.run_stage(layout, RUN_ID, 2, second, call=steps, now=at(NIGHT2))


def test_the_labels_keep_the_ghost_mask_gate_1_counted_with(tmp_path):
    # review 16/12: each stage reads the settings again, so a switch flipped between the stages must not make the labels
    # differ from what gate 1 counted (a ghost counted as covered but taught as background, or the other way round)
    for counted, later in ((True, False), (False, True)):
        layout = make_layout(tmp_path / str(counted))
        steps = Steps(layout, effects={"gate1": writes("gate1.json", {"mask_ghosts": counted, "failures": []})})
        two_stages(layout, {**SETTINGS, "mask_ghosts": counted}, {**SETTINGS, "mask_ghosts": later}, steps)
        assert ("--mask-ghosts" in steps.argv("gate1")) is counted
        assert ("--mask-ghosts" in steps.argv("labels")) is counted


def test_a_gate1_json_without_the_ghost_mask_leaves_the_labels_to_the_setting(tmp_path):
    layout = make_layout(tmp_path)
    steps = Steps(layout, effects={"gate1": writes("gate1.json", {"failures": []})})  # written by older code
    two_stages(layout, SETTINGS, {**SETTINGS, "mask_ghosts": True}, steps)
    assert "--mask-ghosts" in steps.argv("labels")


def test_only_a_true_switch_turns_the_ghost_mask_on(tmp_path):
    layout = make_layout(tmp_path)
    steps = Steps(layout)
    typed = {**SETTINGS, "mask_ghosts": "false"}  # a string typed by hand is not true
    two_stages(layout, typed, typed, steps)
    assert "--mask-ghosts" not in steps.argv("gate1") and "--mask-ghosts" not in steps.argv("labels")


def test_camera_config_has_the_new_switches_off():
    path = REPO / "training/store_view/cameras/CAM-S01-A.json"
    training = json.loads(path.read_text(encoding="utf-8"))["training"]
    assert training["mask_ghosts"] is False and training["label_free"]["enabled"] is False
    assert settings_of(training) == settings_of({})  # the config's numbers are the defaults of the code
    assert training["label_free"] == asdict(settings_of({}))
