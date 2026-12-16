"""Where the slow loop's files live, which settings apply, and what state each training run is in."""

from __future__ import annotations

import json
from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path

import pytest

from ops.cycle_result import stopped_row
from ops.cycle_state import (
    STATUSES,
    Layout,
    RunState,
    in_night,
    list_runs,
    load_settings,
    new_run_id,
    read_run,
    stop_run,
    write_run,
)
from training.store_view.holdout_days import ICT

CAMERA = "CAM-S01-A"


def make_layout(tmp_path, repo_block=None):
    layout = Layout(tmp_path, CAMERA)
    layout.camera_config.parent.mkdir(parents=True)
    layout.camera_config.write_text(
        json.dumps({"camera": CAMERA, "training": repo_block or {"schedule_days": 14, "min_clean_labels": 300}}),
        encoding="utf-8",
    )
    return layout


def test_settings_from_the_repo_then_the_local_file(tmp_path):
    layout = make_layout(tmp_path)
    assert load_settings(layout) == {"schedule_days": 14, "min_clean_labels": 300}
    layout.settings_file.parent.mkdir(parents=True)
    layout.settings_file.write_text(json.dumps({"min_clean_labels": 100, "enabled": True}), encoding="utf-8")
    assert load_settings(layout) == {"schedule_days": 14, "min_clean_labels": 100, "enabled": True}


def test_layout_paths(tmp_path):
    layout = Layout(tmp_path, CAMERA)
    assert layout.training == tmp_path / "training" / CAMERA
    assert layout.runs == layout.training / "runs"
    assert layout.segments_dir == layout.training / "segments" / "slide"
    assert layout.frames == tmp_path / "store_frames" / CAMERA
    assert layout.truth == tmp_path / "store_labels" / "slide" / "truth.json"
    assert layout.yoloe == tmp_path / "_sam3" / "yoloe-11l-seg.pt"
    assert layout.sam3 == tmp_path / "_sam3" / "sam3"
    assert layout.synthetic == [tmp_path / "slide_synth" / "dataset_v2", tmp_path / "slide_synth" / "dataset_v3"]
    assert layout.camera_config == tmp_path / "milk_demo" / "training" / "store_view" / "cameras" / f"{CAMERA}.json"
    assert layout.python("ops") == tmp_path / ".venv-ops" / "Scripts" / "python.exe"
    assert layout.python("label") == tmp_path / ".venv-label" / "Scripts" / "python.exe"
    assert layout.python("sam3") == tmp_path / ".venv-sam3" / "Scripts" / "python.exe"
    assert layout.python("worker") == tmp_path / ".venv" / "Scripts" / "python.exe"
    with pytest.raises(ValueError):
        layout.python("other")


def test_run_state_round_trips_and_writes_atomically(tmp_path):
    layout = Layout(tmp_path, CAMERA)
    state = RunState(
        id="train-20261130-2200",
        status="created",
        stage=1,
        created_at="2026-11-30T21:00:00+07:00",
        trigger="schedule",
        review_audits=["REV-1"],
        outcome={"gate": "pass"},
    )
    write_run(layout, state)
    path = layout.runs / state.id / "state.json"
    assert path.exists() and not path.with_name("state.json.tmp").exists()
    assert read_run(layout, state.id) == state
    path.write_text(json.dumps({**json.loads(path.read_text("utf-8")), "future_key": 1}), encoding="utf-8")
    assert read_run(layout, state.id) == state
    assert "fed_back_at" in RunState.__dataclass_fields__
    assert "created" in STATUSES and "failed" in STATUSES


def test_a_run_keeps_its_label_release_and_an_older_state_file_reads_as_none(tmp_path):
    layout = Layout(tmp_path, CAMERA)
    pinned = replace(_run("stage1_paused"), label_release="long-store-v1-det+slide-v4real-20261208")
    write_run(layout, pinned)
    assert read_run(layout, pinned.id) == pinned
    path = layout.runs / pinned.id / "state.json"
    older = {k: v for k, v in json.loads(path.read_text("utf-8")).items() if k != "label_release"}
    path.write_text(json.dumps(older), encoding="utf-8")  # written before the field existed
    assert read_run(layout, pinned.id).label_release is None


def test_list_runs_in_id_order(tmp_path):
    layout = Layout(tmp_path, CAMERA)
    for rid in ("train-20261203-2200", "train-20261201-2200", "train-20261202-2200"):
        write_run(layout, RunState(id=rid, status="created", stage=1, created_at="x", trigger="manual"))
    (layout.runs / "train-20261130-2200").mkdir()  # no state.json: not a run
    assert [r.id for r in list_runs(layout)] == ["train-20261201-2200", "train-20261202-2200", "train-20261203-2200"]
    assert list_runs(Layout(tmp_path / "none", CAMERA)) == []


def test_new_run_id():
    assert new_run_id(datetime(2026, 11, 30, 22, 5, tzinfo=ICT)) == "train-20261130-2205"


@pytest.mark.parametrize(
    ("hhmm", "expected"),
    [
        ("21:59", False),
        ("22:00", True),
        ("23:59", True),
        ("00:00", True),
        ("05:59", True),
        ("06:00", False),
        ("12:00", False),
    ],
)
def test_in_night_crosses_midnight(hhmm, expected):
    h, m = map(int, hhmm.split(":"))
    assert in_night(datetime(2026, 11, 30, h, m, tzinfo=ICT), ("22:00", "06:00")) is expected


def test_in_night_same_day_window():
    assert in_night(datetime(2026, 11, 30, 3, 0), ("01:00", "05:00")) is True
    assert in_night(datetime(2026, 11, 30, 5, 0), ("01:00", "05:00")) is False


def test_python_path_is_a_path():
    assert isinstance(Layout(Path("C:/x"), CAMERA).python("ops"), Path)


def _run(status, run_id="train-20261130-2200"):
    return RunState(id=run_id, status=status, stage=1, created_at="2026-11-30T21:00:00+07:00", trigger="schedule")


def test_stop_run_ends_a_waiting_run_as_failed_with_the_reason(tmp_path):
    layout = Layout(tmp_path, CAMERA)
    write_run(layout, _run("stage1_paused"))
    now = datetime(2026, 11, 30, 10, 0, 5, 999, tzinfo=UTC)
    out = stop_run(layout, "train-20261130-2200", "stopped by hand: base model not ready", now)
    assert out.status == "failed"
    assert out.error == "stopped by hand: base model not ready"
    assert out.ended_at == "2026-11-30T17:00:05+07:00"
    assert read_run(layout, out.id) == out


def test_stop_run_names_the_step_so_the_stopped_row_reads_well(tmp_path):
    """R19: the Model page's Stopped row says "stopped at <step>", and a waiting run has none (or the paused one)."""
    layout = Layout(tmp_path, CAMERA)
    now = datetime(2026, 11, 30, 10, 0, tzinfo=ICT)
    for step in (None, "propose_train"):
        write_run(layout, replace(_run("stage1_paused"), step=step))
        out = stop_run(layout, "train-20261130-2200", "replaced by the 5-flavour run", now)
        assert out.step == "stopped by hand" and read_run(layout, out.id).step == "stopped by hand"
        reason = stopped_row(out, "live-1", "2026-11-30T10:00:00+07:00")["stopped_reason"]
        assert reason == "Training train-20261130-2200 stopped at stopped by hand: replaced by the 5-flavour run"


def test_stop_run_refuses_a_running_or_ended_run(tmp_path):
    layout = Layout(tmp_path, CAMERA)
    now = datetime(2026, 11, 30, 10, 0, tzinfo=ICT)
    for status in ("stage1_running", "stage2_running", "done", "failed"):
        write_run(layout, _run(status))
        with pytest.raises(ValueError):
            stop_run(layout, "train-20261130-2200", "x", now)
        assert read_run(layout, "train-20261130-2200").status == status


def test_camera_config_has_barbecue_and_its_training_settings():
    config = json.loads(
        (Path(__file__).resolve().parent.parent / "training/store_view/cameras/CAM-S01-A.json").read_text("utf-8")
    )
    assert config["groups"]["slide"]["classes"] == ["bbq150", "cheese145", "hot160", "original145", "sourcream150"]
    training = config["training"]
    assert training["new_class_base"] == "slide_synth/base_bbq150/slide.pt"
    assert training["synthetic"] == ["slide_synth/dataset_v2", "slide_synth/dataset_v3", "slide_synth/dataset_bbq"]
    assert training["min_gallery_cans"] == {"bbq150": 20}
    skus = [
        json.loads(line.strip().rstrip(","))
        for line in (Path(__file__).resolve().parent.parent / "server/milk/skus.json").read_text("utf-8").splitlines()
        if line.strip().startswith('{"id"')
    ]
    assert any(row["id"] == "bbq150" and row["name"] == "Slide Thịt nướng 150g" for row in skus)
