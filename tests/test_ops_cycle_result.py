"""What a training run leaves behind: a release folder for the part 1 door, or a stopped row with numbers."""

from __future__ import annotations

import json
from dataclasses import replace
from datetime import datetime
from pathlib import Path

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
    staging = tmp_path / "run" / "release.staging"
    folder = cycle_result.write_release(releases, live, "new-id", weights, RUN_ID, used, gate(), staging)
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
    assert not staging.exists()  # put together there, then moved whole


def test_a_release_folder_is_never_overwritten(tmp_path):
    releases, live = make_live(tmp_path)
    weights = tmp_path / "slide.pt"
    weights.write_bytes(b"weights")
    staging = tmp_path / "staging"
    cycle_result.write_release(releases, live, "new-id", weights, RUN_ID, {}, gate(), staging)
    weights.write_bytes(b"other")
    with pytest.raises(FileExistsError):
        cycle_result.write_release(releases, live, "new-id", weights, RUN_ID, {}, gate(), staging)
    assert (releases / "new-id" / "slide.pt").read_bytes() == b"weights"
    with pytest.raises(FileExistsError):
        cycle_result.write_release(releases, live, LIVE, weights, RUN_ID, {}, gate(), staging)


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


def test_a_stopped_row_puts_the_last_output_line_first():
    """R65 (the review's Minor 9): the last line says why ("no usable day"); after 19 lines the 300-character cut lost
    it. The cycle's own errors already lead with it (cycle._failure)."""
    output = "\n".join([f"day 202611{20 + n}: 0 segments of {n} frames, inside share 0.41" for n in range(9)])
    out = run_with({"result": "data_failed", "step": "segments", "detail": {"output": output + "\nno usable day"}})
    reason = cycle_result.stopped_row(out, LIVE, "t")["stopped_reason"]
    assert reason.startswith(f"Training {RUN_ID}: no usable day ") and len(reason) <= 300
    listed = run_with({"result": "data_failed", "step": "segments", "detail": {"output": ["first", "", "last"]}})
    assert cycle_result.stopped_row(listed, LIVE, "t")["stopped_reason"] == f"Training {RUN_ID}: last first last"
    one = run_with({"result": "data_failed", "step": "s2_check", "detail": {"output": "too few held-out answers"}})
    assert cycle_result.stopped_row(one, LIVE, "t")["stopped_reason"] == f"Training {RUN_ID}: too few held-out answers"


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
    write_run(layout, replace(run_with(), base_release=LIVE))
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


def passed_run(tmp_path, base=LIVE):
    """A run whose gate passed, as stage 2 leaves it before its result step: base release, weights, labels, gate."""
    root = tmp_path / "Datagent"
    releases, _ = make_live(root)
    release.write_pointer(releases, release.Pointer(live=LIVE))
    layout = Layout(root, "CAM-S01-A")
    write_run(layout, replace(run_with(), base_release=base))
    run_dir = layout.runs / RUN_ID
    (run_dir / "train").mkdir()
    (run_dir / "train" / "slide.pt").write_bytes(b"w")
    (run_dir / "labels").mkdir()
    (run_dir / "labels" / "used_audits.json").write_text(json.dumps({"TRN-1": "a"}), encoding="utf-8")
    (run_dir / "gate.json").write_text(json.dumps(gate()), encoding="utf-8")
    return layout, run_dir


def made_by_the_run(releases):
    def run_of(release_id):
        return json.loads((releases / release_id / "release.json").read_text(encoding="utf-8")).get("training_run")

    return [rid for rid in release.release_ids(releases) if run_of(rid) == RUN_ID]


def result_of(run_dir):
    return json.loads((run_dir / "result.json").read_text(encoding="utf-8"))


def test_make_run_twice_for_one_run_makes_one_release(tmp_path):
    layout, run_dir = passed_run(tmp_path)
    first = cycle_result.make(layout.root, "CAM-S01-A", RUN_ID)
    again = cycle_result.make(layout.root, "CAM-S01-A", RUN_ID)  # the result step run again after a lost done mark
    assert again == first and made_by_the_run(layout.releases) == [first]
    assert result_of(run_dir) == {"release": first}


def test_make_finds_its_release_when_result_json_was_not_written(tmp_path):
    layout, run_dir = passed_run(tmp_path)
    first = cycle_result.make(layout.root, "CAM-S01-A", RUN_ID)
    (run_dir / "result.json").unlink()  # a crash between the folder's move and result.json
    assert cycle_result.make(layout.root, "CAM-S01-A", RUN_ID) == first
    assert made_by_the_run(layout.releases) == [first] and result_of(run_dir) == {"release": first}


def test_a_result_json_naming_another_release_is_not_reused(tmp_path):
    layout, run_dir = passed_run(tmp_path)
    (run_dir / "result.json").write_text(json.dumps({"release": LIVE}), encoding="utf-8")  # not trained by this run
    made = cycle_result.make(layout.root, "CAM-S01-A", RUN_ID)
    assert made != LIVE and made_by_the_run(layout.releases) == [made] and result_of(run_dir) == {"release": made}


def test_make_after_a_crash_left_a_staging_folder(tmp_path):
    layout, run_dir = passed_run(tmp_path)
    day = datetime.now().strftime("%Y%m%d")
    leftover = run_dir / cycle_result.STAGING_DIR / f"long-store-v1-det+slide-v4real-{day}"
    leftover.mkdir(parents=True)
    (leftover / "slide.pt").write_bytes(b"half")
    made = cycle_result.make(layout.root, "CAM-S01-A", RUN_ID)
    assert made == f"long-store-v1-det+slide-v4real-{day}"  # the leftover blocks no id
    assert (layout.releases / made / "slide.pt").read_bytes() == b"w"
    assert not (run_dir / cycle_result.STAGING_DIR).exists()


def test_a_folder_without_release_json_never_blocks_the_id(tmp_path):
    layout, _ = passed_run(tmp_path)
    day = datetime.now().strftime("%Y%m%d")
    stale = layout.releases / f"long-store-v1-det+slide-v4real-{day}"
    stale.mkdir()  # left half-made by an older writer: the door does not list it, but its name is taken
    assert cycle_result.make(layout.root, "CAM-S01-A", RUN_ID) == stale.name + "-2"


def test_a_release_folder_appears_complete_or_not_at_all(tmp_path, monkeypatch):
    layout, run_dir = passed_run(tmp_path)
    copy, seen = cycle_result.shutil.copy2, []

    def copying(src, dst):
        seen.append((Path(dst), release.release_ids(layout.releases)))
        return copy(src, dst)

    monkeypatch.setattr(cycle_result.shutil, "copy2", copying)
    made = cycle_result.make(layout.root, "CAM-S01-A", RUN_ID)
    ((dst, listed),) = seen
    assert run_dir / cycle_result.STAGING_DIR in dst.parents  # put together in the run's folder
    assert listed == [LIVE]  # nothing of it in releases/ while the weights were copied
    raw = json.loads((layout.releases / made / "release.json").read_text(encoding="utf-8"))
    assert raw["env"]["MILK_SLIDE_WEIGHTS"] == (layout.releases / made / "slide.pt").as_posix()

    broken, broken_dir = passed_run(tmp_path / "b")
    (broken_dir / "train" / "slide.pt").unlink()
    with pytest.raises(FileNotFoundError):
        cycle_result.make(broken.root, "CAM-S01-A", RUN_ID)
    assert {p.name for p in broken.releases.iterdir()} == {LIVE, "live.json"}
    assert not (broken_dir / cycle_result.STAGING_DIR).exists() and not (broken_dir / "result.json").exists()


def test_make_takes_parent_and_settings_from_the_base_release(tmp_path):
    layout, _ = passed_run(tmp_path)
    write_release(layout.releases, "rolled-back-to", env={"MILK_SLIDE_WEIGHTS": "C:/x.pt"}, kind="detector")
    release.write_pointer(layout.releases, release.Pointer(live="rolled-back-to", previous=LIVE))  # mid-run
    made = cycle_result.make(layout.root, "CAM-S01-A", RUN_ID)
    raw = json.loads((layout.releases / made / "release.json").read_text(encoding="utf-8"))
    assert raw["parent"] == LIVE and raw["env"]["MILK_SLIDE_CONF"] == "0.3"  # the base release's settings (R44)
    assert made.startswith("long-store-v1-det+slide-v4real-")


def test_make_needs_the_base_release(tmp_path):
    layout, _ = passed_run(tmp_path, base=None)
    with pytest.raises(ValueError, match="no base release"):
        cycle_result.make(layout.root, "CAM-S01-A", RUN_ID)
    assert release.release_ids(layout.releases) == [LIVE]


def test_a_release_made_with_the_label_free_check_says_so(tmp_path):
    assert "label_free_check" in cycle_result.TRAINING_FIELDS
    releases, live = make_live(tmp_path)
    weights = tmp_path / "slide.pt"
    weights.write_bytes(b"weights")
    used = {"AUD-1": "a"}
    plain = cycle_result.write_release(releases, live, "plain", weights, RUN_ID, used, gate(), tmp_path / "s1")
    assert "label_free_check" not in json.loads((plain / "release.json").read_text(encoding="utf-8"))
    checked = cycle_result.write_release(
        releases, live, "checked", weights, RUN_ID, used, gate(), tmp_path / "s2", label_free_check=True
    )
    assert json.loads((checked / "release.json").read_text(encoding="utf-8"))["label_free_check"] is True
    assert release.load_release(releases, "checked").parent == LIVE


def make_with_gate(tmp_path, gate_extra, asked):
    layout, run_dir = passed_run(tmp_path)
    (run_dir / "gate.json").write_text(json.dumps({**gate(), **gate_extra}), encoding="utf-8")
    new_id = cycle_result.make(layout.root, "CAM-S01-A", RUN_ID, label_free_check=asked)
    return json.loads((layout.releases / new_id / "release.json").read_text(encoding="utf-8"))


def test_make_carries_the_flag_when_asked_and_the_gate_ran_the_check(tmp_path):
    assert make_with_gate(tmp_path, {"label_free": {"day": "2026-11-30"}}, True)["label_free_check"] is True


def test_make_leaves_the_flag_out_when_the_gate_did_not_run_the_check(tmp_path):
    assert "label_free_check" not in make_with_gate(tmp_path, {}, True)  # switch turned on after the gate ran


def test_make_leaves_the_flag_out_when_not_asked(tmp_path):
    assert "label_free_check" not in make_with_gate(tmp_path, {"label_free": {"day": "2026-11-30"}}, False)


def test_make_carries_the_flag_through_the_cli(tmp_path, capsys):
    layout, run_dir = passed_run(tmp_path)
    (run_dir / "gate.json").write_text(json.dumps({**gate(), "label_free": {"day": "d"}}), encoding="utf-8")
    cycle_result.main(
        ["make", "--root", str(layout.root), "--camera", "CAM-S01-A", "--run", RUN_ID, "--label-free-check"]
    )
    new_id = capsys.readouterr().out.strip()
    raw = json.loads((layout.releases / new_id / "release.json").read_text(encoding="utf-8"))
    assert raw["label_free_check"] is True and result_of(run_dir) == {"release": new_id}


def test_make_without_the_flag_leaves_the_key_out(tmp_path):
    layout, _ = passed_run(tmp_path)
    new_id = cycle_result.make(layout.root, "CAM-S01-A", RUN_ID)
    assert "label_free_check" not in json.loads((layout.releases / new_id / "release.json").read_text(encoding="utf-8"))


def test_the_system_is_not_one_of_the_people_a_release_was_trained_by():
    from ops.cycle_result import label_counts

    assert label_counts({"TRN-1": "ann@x", "TRN-2": "ann@x", "TRN-3": "keep"}) == (3, 1)
    assert label_counts({"TRN-1": "keep", "TRN-2": "keep"}) == (2, 0)


def test_the_systems_name_is_the_one_the_backend_uses():
    import sys
    from pathlib import Path

    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
    import keep

    from ops.cycle_result import SYSTEM_LABELLER

    assert SYSTEM_LABELLER == keep.KEPT_BY
