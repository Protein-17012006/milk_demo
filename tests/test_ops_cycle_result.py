"""What a training run leaves behind: a release folder for the part 1 door, or a stopped row with numbers."""

from __future__ import annotations

import json

import pytest
from test_release import write_release

from milk import release
from ops import cycle_result
from ops.cycle_state import Layout, RunState, read_run, write_run

LIVE = "long-store-v1-det+slide-v3"
RUN_ID = "train-20261203-2200"


def test_ids_follow_the_live_release():
    assert cycle_result.next_release_id(LIVE, "20261203", set()) == "long-store-v1-det+slide-v4real-20261203"
    assert (
        cycle_result.next_release_id("long-store-v1-det+slide-v4real-20261203", "20261217", set())
        == "long-store-v1-det+slide-v5real-20261217"
    )
    assert cycle_result.next_release_id("plain", "20261203", set()) == "plain+slide-v4real-20261203"


def test_a_taken_id_gets_a_suffix():
    first = "long-store-v1-det+slide-v4real-20261203"
    assert cycle_result.next_release_id(LIVE, "20261203", {first}) == first + "-2"
    assert cycle_result.next_release_id(LIVE, "20261203", {first, first + "-2"}) == first + "-3"


def gate(failures=None, first=False):
    def m(found, flavour):
        return {"found": found, "flavour": flavour, "cans": 100, "flavour_known": 100, "per_sku": {}}

    return {
        "first": first,
        "live": {"pooled": m(0.9123456, 0.71)},
        "new": {"pooled": m(0.93, None)},
        "s2_known": 140,
        "s2_scored_known": 120,
        "failures": failures or [],
        "notes": ["note"],
    }


def make_live(base):
    releases = base / "releases"
    write_release(
        releases,
        LIVE,
        env={"MILK_PIPELINE": "long+slide", "MILK_SLIDE_WEIGHTS": "C:/old/slide.pt", "MILK_SLIDE_CONF": "0.3"},
        kind="baseline",
    )
    return releases, release.load_release(releases, LIVE)


def test_the_release_carries_its_weights_and_training_fields(tmp_path):
    releases, live = make_live(tmp_path)
    weights = tmp_path / "slide.pt"
    weights.write_bytes(b"weights")
    used = {f"AUD-{i}": f"person{i % 3}" for i in range(60)}
    folder = cycle_result.write_release(releases, live, "new-id", weights, RUN_ID, used, gate())
    assert (folder / "slide.pt").read_bytes() == b"weights"
    raw = json.loads((folder / "release.json").read_text(encoding="utf-8"))
    assert raw["kind"] == "detector" and raw["parent"] == LIVE
    assert raw["env"]["MILK_SLIDE_WEIGHTS"] == (folder / "slide.pt").as_posix()
    assert "\\" not in raw["env"]["MILK_SLIDE_WEIGHTS"]
    assert raw["env"]["MILK_SLIDE_CONF"] == "0.3" and raw["env"]["MILK_PIPELINE"] == "long+slide"
    assert raw["criteria"] == release.DEFAULT_CRITERIA["detector"]
    assert (raw["label_frames"], raw["labellers"], raw["training_run"]) == (60, 3, RUN_ID)
    assert raw["quick_numbers"]["found"] == {"live": 0.912, "new": 0.93}
    assert raw["created_at"][-6] in "+-"
    assert release.load_release(releases, "new-id").parent == LIVE


def test_a_release_folder_is_never_overwritten(tmp_path):
    releases, live = make_live(tmp_path)
    weights = tmp_path / "slide.pt"
    weights.write_bytes(b"weights")
    cycle_result.write_release(releases, live, "new-id", weights, RUN_ID, {}, gate())
    weights.write_bytes(b"other")
    with pytest.raises(FileExistsError):
        cycle_result.write_release(releases, live, "new-id", weights, RUN_ID, {}, gate())
    assert (releases / "new-id" / "slide.pt").read_bytes() == b"weights"
    with pytest.raises(FileExistsError):
        cycle_result.write_release(releases, live, LIVE, weights, RUN_ID, {}, gate())


def run_with(outcome=None, status="done", step="gate", error=None):
    return RunState(
        id=RUN_ID,
        status=status,
        stage=2,
        created_at="2026-12-03T22:00:00+07:00",
        trigger="schedule",
        step=step,
        outcome=outcome,
        error=error,
    )


def test_stopped_row_says_why_with_numbers():
    failed = gate(["flavour 74% vs live 71%, needs 81%", "found 90% vs live 91%, needs 89%"])
    run = run_with({"result": "gate_failed", "step": "gate", "detail": failed})
    row = cycle_result.stopped_row(run, LIVE, "2026-12-04T05:00:00+07:00")
    assert row["status"] == "stopped" and row["kind"] == "detector" and row["parent"] == LIVE
    assert row["created_at"] == "2026-12-04T05:00:00+07:00" and row["training_run"] == RUN_ID
    assert row["stopped_reason"].startswith(f"Training {RUN_ID}: ")
    assert "flavour 74% vs live 71%, needs 81%" in row["stopped_reason"]
    assert row["quick_numbers"]["flavour"] == {"live": 0.71, "new": None}

    gate1 = run_with({"result": "gate_failed", "step": "gate1", "detail": {"failures": ["reuse 0.8"]}}, step="gate1")
    row = cycle_result.stopped_row(gate1, LIVE, "t")
    assert row["stopped_reason"] == f"Training {RUN_ID}: gate 1: reuse 0.8" and "quick_numbers" not in row

    data = run_with({"result": "data_failed", "step": "data", "detail": {"failures": ["too few frames", "bad box"]}})
    reason = cycle_result.stopped_row(data, LIVE, "t")["stopped_reason"]
    assert "too few frames" in reason and "bad box" in reason

    out = run_with({"result": "data_failed", "step": "data", "detail": {"output": "line one\nline two"}})
    reason = cycle_result.stopped_row(out, LIVE, "t")["stopped_reason"]
    assert "\n" not in reason and "line two" in reason


def test_a_failed_run_says_where_it_stopped():
    run = run_with(status="failed", step="train", error="CUDA out of memory\nmore")
    reason = cycle_result.stopped_row(run, LIVE, "t")["stopped_reason"]
    assert reason.startswith(f"Training {RUN_ID} stopped at train: ")
    assert "\n" not in reason
    long_run = run_with(status="failed", step="train", error="x" * 1000)
    assert len(cycle_result.stopped_row(long_run, LIVE, "t")["stopped_reason"]) <= 300


def test_make_writes_the_release_and_result(tmp_path, capsys):
    root = tmp_path / "Datagent"
    releases, _ = make_live(root)
    release.write_pointer(releases, release.Pointer(live=LIVE))
    layout = Layout(root, "CAM-S01-A")
    write_run(layout, run_with())
    run_dir = layout.runs / RUN_ID
    (run_dir / "train").mkdir()
    (run_dir / "train" / "slide.pt").write_bytes(b"w")
    (run_dir / "labels").mkdir()
    (run_dir / "labels" / "used_audits.json").write_text(json.dumps({"AUD-1": "a", "AUD-2": "b"}), encoding="utf-8")
    (run_dir / "gate.json").write_text(json.dumps(gate()), encoding="utf-8")
    cycle_result.main(["make", "--root", str(root), "--camera", "CAM-S01-A", "--run", RUN_ID])
    new_id = capsys.readouterr().out.strip()
    assert new_id.startswith("long-store-v1-det+slide-v4real-")
    assert json.loads((run_dir / "result.json").read_text(encoding="utf-8")) == {"release": new_id}
    assert release.load_release(releases, new_id).kind == "detector"
    assert read_run(layout, RUN_ID).id == RUN_ID
