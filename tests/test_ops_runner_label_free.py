"""milk-ops performs the label-free comparison of a loop-made parallel release (spec 5.7): it reads the captures,
starts the comparison as a child process (here a stand-in) without waiting for it, picks up its result on a later turn,
and rewrites the counts of the release's criteria, so that "Put live" opens. The tables are moto's; nothing here
starts a process but the start_child test."""

# ruff: noqa: F811 - the fixtures come from test_ops_runner_cycle and are used by name

from __future__ import annotations

import argparse
import dataclasses
import importlib
import json
import logging
import sys
import time
from datetime import datetime, timedelta
from pathlib import Path
from types import SimpleNamespace

import boto3
import pytest
from test_ops_cycle import flags
from test_ops_runner import CAMERA, ICT, REGION, STATE, ask
from test_ops_runner_cycle import RUN, a_run, quiet, settle, tables, version_row, world  # noqa: F401
from test_release import write_release

import ops.runner as runner_module
from milk import release
from ops.decide import LABEL_FREE_FIRST
from ops.runner import (
    COMPARE_RETRY_S,
    COMPARE_TIMEOUT_S,
    _captures_since,
    _plain,
    captures_reader_for,
    start_child,
)
from training.store_view.label_free import LabelFreeSettings, settings_of

DEFAULT = release.DEFAULT_CRITERIA["detector"]
PASSED = {
    "version": "v2",
    "passed": True,
    "failures": [],
    "where": "2026-12-10 to 2026-12-13",
    "frames": 360,
    "live": {"boxes": 900, "read": 800, "read_share": 0.89, "far_share": 0.04},
    "new": {"boxes": 910, "read": 820, "read_share": 0.9, "far_share": 0.03},
}
LINE = "possible new product: 14% of Slide boxes on 2026-12-10 to 2026-12-13 match no known flavour (limit 10%)"


class Child:
    """Stands in for the comparison's process: it runs until told to end, or until it is killed."""

    def __init__(self, argv: list[str]) -> None:
        self.out = Path(flags(argv)["--out"])
        self.code: int | None = None
        self.killed = False

    def end(self, code: int = 0, result: dict | None = None) -> None:
        """Ends with `code`, having written `result` as the child's --out file (None: nothing written)."""
        if result is not None:
            self.out.write_text(json.dumps(result), encoding="utf-8")
        self.code = code

    def poll(self) -> int | None:
        return self.code

    def kill(self) -> None:
        self.killed = True
        self.code = 1


class Launch:
    """Stands in for start_child: records the command line, the folder and the log file and returns a Child. Unless
    told to keep it running, the child has ended by the time it is returned: with the result written when `code` is
    0, with nothing written otherwise."""

    def __init__(self) -> None:
        self.calls: list[list[str]] = []
        self.cwds: list[Path] = []
        self.logs: list[Path] = []
        self.children: list[Child] = []
        self.code = 0
        self.result: dict = PASSED
        self.keeps_running = False

    def __call__(self, argv: list[str], cwd: Path, log: Path) -> Child:
        self.calls.append(argv)
        self.cwds.append(cwd)
        self.logs.append(log)
        child = Child(argv)
        if not self.keeps_running:
            child.end(self.code, self.result if self.code == 0 else None)
        self.children.append(child)
        return child


CAPTURES = [
    {
        "capture_id": "CAP-S01-20261209-101500",
        "capture_timestamp": "2026-12-09T10:15:00+07:00",
        "detections_json": "[]",
    },
    {
        "capture_id": "CAP-S01-20261209-111500",
        "capture_timestamp": "2026-12-09T11:15:00+07:00",
        "detections_json": "[]",
    },
]


@pytest.fixture
def flagged_candidate(world):
    """v2, made by the loop (its row has label_free_check), runs in parallel since 5 days, with default criteria; the
    manifest's last row is a day old; the comparison's launch and the captures are stand-ins."""
    w = world
    settle(w)
    write_release(w.releases, "v2", env={"MILK_PIPELINE": "null"}, kind="detector", parent="v1")
    path = w.releases / "v2" / "release.json"
    body = json.loads(path.read_text(encoding="utf-8"))
    path.write_text(json.dumps({**body, "label_free_check": True, "training_run": RUN}), encoding="utf-8")
    w.runner.tick()  # registers v2
    w.runner.tick()  # starts it beside v1
    assert version_row(w, "v2")["status"] == "parallel"
    now = datetime.now(ICT)
    w.runner._set("v2", {"parallel_started_at": (now - timedelta(days=5)).isoformat(timespec="seconds")})
    w.layout.frames.mkdir(parents=True)
    last = (now - timedelta(days=1)).isoformat(timespec="seconds")
    manifest = {"capture_id": "CAP-S01-20261209-121500", "capture_timestamp": last}
    w.layout.frames.joinpath("manifest.jsonl").write_text(json.dumps(manifest) + "\n", encoding="utf-8")
    launch = Launch()
    reads: list[tuple] = []

    def read_captures(version, since):
        reads.append((version, since))
        return CAPTURES

    w.runner._launch_child = launch
    w.runner._captures_reader = read_captures
    launch.reads = reads
    launch.world = w
    return launch


def test_a_due_candidate_is_compared_then_its_criteria_are_rewritten(world, flagged_candidate):
    w = world
    assert w.runner.tick() == [("label_free_compare", "v2")]
    (argv,) = flagged_candidate.calls
    assert argv[0] == str(w.layout.python("label"))
    assert argv[argv.index("-m") + 1 : argv.index("-m") + 3] == ["training.store_view.label_free_run", "parallel"]
    got = flags(argv)
    assert got["--candidate"] == "v2" and got["--group"] == "slide" and got["--days"] == "3"
    assert Path(got["--gallery"]) == w.layout.runs / RUN / "gallery.npz"
    assert Path(got["--frames"]) == w.layout.frames and Path(got["--config"]) == w.layout.camera_config
    assert Path(got["--out"]) == w.layout.training / "label_free" / "v2.json"
    assert got["--started-at"] == _plain(version_row(w, "v2"))["parallel_started_at"]
    assert json.loads(got["--settings"])["label_free"]["min_read_boxes"] == 100
    assert flagged_candidate.cwds == [w.layout.repo]
    assert flagged_candidate.logs == [w.layout.training / "label_free" / "v2.json.log"]  # beside the result
    # the captures it read went to the file the child is given
    assert json.loads(Path(got["--captures"]).read_text(encoding="utf-8")) == CAPTURES
    assert flagged_candidate.reads == [("v2", got["--started-at"])]
    assert "label_free" not in version_row(w, "v2")  # nothing is written until the result is read
    w.runner.tick()  # reads the result: passed
    row = _plain(version_row(w, "v2"))
    assert row["criteria_before_label_free"] == DEFAULT
    assert row["criteria"] == {**DEFAULT, "min_days": 0, "min_frames": 0, "min_diff_boxes": 0}
    assert row["label_free"]["passed"] is True
    assert row["label_free"]["frames"] == 360 and row["label_free"]["where"] == PASSED["where"]
    assert row["label_free"]["live"] == PASSED["live"] and row["label_free"]["new"] == PASSED["new"]
    assert row["label_free"]["at"]
    assert row["status"] == "parallel"
    w.runner.tick()
    assert len(flagged_candidate.calls) == 1


def test_the_comparisons_command_line_is_read_by_the_childs_own_parser(world, flagged_candidate, monkeypatch):
    """The seam between the runner and label_free_run: a flag or a settings key one side does not know fails here."""
    w = world
    every = {**dataclasses.asdict(LabelFreeSettings()), "frames": 7, "min_read_boxes": 50, "max_read_drop": 0.35}
    w.layout.settings_file.write_text(json.dumps({"label_free": every}), encoding="utf-8")
    w.runner.tick()
    (argv,) = flagged_candidate.calls
    at = argv.index("-m")
    module, rest = argv[at + 1], argv[at + 2 :]

    class Parsed(Exception):
        pass

    parse = argparse.ArgumentParser.parse_args

    def parsed(self, args=None, namespace=None):
        raise Parsed(parse(self, args, namespace))  # an unknown or missing flag exits in parse() first

    monkeypatch.setattr(argparse.ArgumentParser, "parse_args", parsed)
    with pytest.raises(Parsed) as caught:
        importlib.import_module(module).main(rest)
    args = caught.value.args[0]
    assert (args.command, args.candidate, args.days, args.group) == ("parallel", "v2", 3, "slide")
    assert args.started_at == _plain(version_row(w, "v2"))["parallel_started_at"]
    assert args.out == w.layout.training / "label_free" / "v2.json" and args.frames == w.layout.frames
    assert args.gallery == w.layout.runs / RUN / "gallery.npz" and args.config == w.layout.camera_config
    assert args.captures == w.layout.training / "label_free" / "v2.captures.json"
    got = settings_of(json.loads(args.settings))  # as the child's main reads it: an unknown key is a ValueError
    assert got == LabelFreeSettings(**every) and got.max_read_drop == 0.35


def test_put_live_opens_once_the_comparison_passed(world, flagged_candidate):
    w = world
    w.runner.tick()
    w.runner.tick()
    ask(w.tables.versions, "put_live", "v2")
    w.runner.tick()
    assert version_row(w, "v2")["status"] == "live"


def test_put_live_waits_for_the_comparison(world, flagged_candidate):
    w = world
    ask(w.tables.versions, "put_live", "v2")
    w.runner.tick()
    state = _plain(version_row(w, STATE))
    assert state["last_result"]["ok"] is False and state["last_result"]["message"] == LABEL_FREE_FIRST
    assert version_row(w, "v2")["status"] == "parallel"


def test_a_failed_comparison_stops_the_candidate(world, flagged_candidate):
    w = world
    flagged_candidate.result = {"version": "v2", "passed": False, "failures": [LINE], "where": "x", "frames": 50}
    w.runner.tick()
    restarts = w.worker.restarts
    assert w.runner.tick()[0] == ("stop", "v2", f"label-free check: {LINE}")
    row = version_row(w, "v2")
    assert row["status"] == "stopped" and row["stopped_reason"] == "label-free check: " + LINE
    assert "label_free" not in row
    assert release.read_pointer(w.releases).candidate is None
    assert "candidate" not in version_row(w, STATE)
    assert w.worker.restarts == restarts + 1


def test_a_second_pass_keeps_the_criteria_first_kept(world, flagged_candidate):
    w = world
    w.runner._do_label_free_pass("v2", {**PASSED, "frames": 360})
    w.runner._do_label_free_pass("v2", {**PASSED, "frames": 1})
    row = _plain(version_row(w, "v2"))
    assert row["criteria_before_label_free"] == DEFAULT and row["label_free"]["frames"] == 360
    assert row["criteria"] == {**DEFAULT, "min_days": 0, "min_frames": 0, "min_diff_boxes": 0}


@pytest.mark.parametrize(
    "result",
    [
        {**PASSED, "passed": False},
        {**PASSED, "passed": "true"},
        {**PASSED, "passed": 1},
        {k: v for k, v in PASSED.items() if k != "passed"},
        {**PASSED, "version": "v1x"},
        {**PASSED, "version": None},
    ],
)
def test_a_pass_writes_nothing_unless_its_result_passed_for_this_version(world, flagged_candidate, result):
    w = world
    before = _plain(version_row(w, "v2"))
    assert w.runner._do_label_free_pass("v2", result) is False  # nothing done
    after = _plain(version_row(w, "v2"))
    assert after == before and "label_free" not in after and "criteria_before_label_free" not in after


def test_a_pass_whose_result_names_no_version_is_written(world, flagged_candidate):
    w = world
    w.runner._do_label_free_pass("v2", {k: v for k, v in PASSED.items() if k != "version"})
    row = _plain(version_row(w, "v2"))
    assert row["label_free"]["passed"] is True
    assert row["criteria"] == {**DEFAULT, "min_days": 0, "min_frames": 0, "min_diff_boxes": 0}


def test_a_pass_for_a_row_that_is_not_there_creates_nothing(world, flagged_candidate):
    w = world
    w.runner._do_label_free_pass("v9", PASSED)
    assert version_row(w, "v9") is None


def test_a_compute_that_fails_is_tried_again_after_an_hour(world, flagged_candidate, caplog):
    w, launch = world, flagged_candidate
    launch.code = 1
    w.runner.tick()
    assert len(launch.calls) == 1 and not w.layout.training.joinpath("label_free", "v2.json").exists()
    w.clock.advance(minutes=30)
    with caplog.at_level(logging.WARNING, logger="ops.runner"):
        assert quiet(w.runner.tick()) == []  # the ended child is forgotten and its exit code said; nothing is started
    assert len(launch.calls) == 1
    assert any("v2" in r.getMessage() and "exited with 1" in r.getMessage() for r in caplog.records)
    assert COMPARE_RETRY_S == 3600
    w.clock.advance(minutes=31)
    w.runner.tick()
    assert len(launch.calls) == 2


def test_a_comparison_is_started_once_and_not_again_while_it_runs(world, flagged_candidate):
    w, launch = world, flagged_candidate
    launch.keeps_running = True
    assert w.runner.tick() == [("label_free_compare", "v2")]  # started, and the turn did not wait for it
    for _ in range(19):
        w.clock.advance(minutes=1)
        assert ("label_free_compare", "v2") not in w.runner.tick()
    assert len(launch.calls) == 1 and not launch.children[0].killed  # 19 minutes: within its time


def test_the_result_of_a_running_child_is_picked_up_on_a_later_turn(world, flagged_candidate):
    w, launch = world, flagged_candidate
    launch.keeps_running = True
    w.runner.tick()
    w.clock.advance(minutes=5)
    w.runner.tick()
    assert "label_free" not in version_row(w, "v2")
    launch.children[0].end(0, PASSED)  # the child writes its result and ends between two turns
    w.clock.advance(minutes=1)
    assert w.runner.tick() == [("label_free_pass", "v2", PASSED)]
    assert _plain(version_row(w, "v2"))["label_free"]["passed"] is True and len(launch.calls) == 1


def test_a_child_that_outlasts_its_time_is_killed_and_retried_no_sooner_than_the_retry_time(
    world, flagged_candidate, caplog
):
    w, launch = world, flagged_candidate
    launch.keeps_running = True
    w.runner.tick()
    assert COMPARE_TIMEOUT_S == 20 * 60
    w.clock.advance(minutes=20)
    w.runner.tick()
    assert not launch.children[0].killed  # exactly its time: not yet
    w.clock.advance(minutes=1)
    with caplog.at_level(logging.WARNING, logger="ops.runner"):
        assert quiet(w.runner.tick()) == []
    assert launch.children[0].killed and len(launch.calls) == 1
    assert any("v2" in r.getMessage() and "killed" in r.getMessage() for r in caplog.records)
    w.clock.advance(minutes=38)  # 59 minutes after the start
    w.runner.tick()
    assert len(launch.calls) == 1
    w.clock.advance(minutes=2)  # 61 minutes after the start
    assert w.runner.tick() == [("label_free_compare", "v2")]
    assert len(launch.calls) == 2


def test_an_ended_child_without_a_result_is_retried_after_the_retry_time(world, flagged_candidate, caplog):
    w, launch = world, flagged_candidate
    launch.keeps_running = True
    w.runner.tick()
    launch.children[0].end(0)  # exit 0, but nothing written
    w.clock.advance(minutes=5)
    with caplog.at_level(logging.WARNING, logger="ops.runner"):
        assert quiet(w.runner.tick()) == []
    assert any("v2" in r.getMessage() and "no usable result" in r.getMessage() for r in caplog.records)
    w.clock.advance(minutes=54)  # 59 minutes after the start
    w.runner.tick()
    assert len(launch.calls) == 1
    w.clock.advance(minutes=2)
    w.runner.tick()
    assert len(launch.calls) == 2


@pytest.mark.parametrize("waiting_for", ["the retry time", "the running child"])
def test_a_turn_that_only_waits_for_the_comparison_lets_the_slow_loop_run(world, flagged_candidate, waiting_for):
    w, launch = world, flagged_candidate
    if waiting_for == "the retry time":
        launch.code = 1
    else:
        launch.keeps_running = True
    a_run(w, id="train-20261205-2200", status="failed", ended_at="2026-12-05T23:00:00+07:00", error="x")
    assert w.runner.tick() == [("label_free_compare", "v2")]  # the door did something: the slow loop waits a turn
    assert version_row(w, "train-20261205-2200") is None
    w.clock.advance(minutes=1)
    done = w.runner.tick()  # the comparison is asked for again: nothing to do but wait
    assert done == [("cycle_record", "train-20261205-2200")]  # the slow loop's step really ran
    assert version_row(w, "train-20261205-2200")["status"] == "stopped" and len(launch.calls) == 1


def test_a_result_that_is_not_this_versions_is_overwritten(world, flagged_candidate):
    w = world
    out = w.layout.training / "label_free" / "v2.json"
    out.parent.mkdir(parents=True)
    out.write_text(json.dumps({**PASSED, "version": "v1x"}), encoding="utf-8")
    w.runner.tick()
    assert len(flagged_candidate.calls) == 1
    assert json.loads(out.read_text(encoding="utf-8"))["version"] == "v2"


@pytest.mark.parametrize("found", [{}, {"failures": []}, {"passed": "true", "failures": []}])
def test_a_result_file_that_is_not_usable_is_no_result_and_the_comparison_runs(world, flagged_candidate, found):
    w = world
    out = w.layout.training / "label_free" / "v2.json"
    out.parent.mkdir(parents=True)
    out.write_text(json.dumps(found), encoding="utf-8")
    assert w.runner.tick() == [("label_free_compare", "v2")]  # neither a stop nor "a result is already there"
    assert len(flagged_candidate.calls) == 1 and version_row(w, "v2")["status"] == "parallel"
    assert json.loads(out.read_text(encoding="utf-8")) == PASSED  # the child's result replaced it


def test_a_result_already_there_is_not_compared_again(world, flagged_candidate):
    w = world
    out = w.layout.training / "label_free" / "v2.json"
    out.parent.mkdir(parents=True)
    out.write_text(json.dumps(PASSED), encoding="utf-8")
    w.runner.tick()
    assert flagged_candidate.calls == []
    assert "label_free" in version_row(w, "v2")  # it was read, not computed


def test_a_candidate_that_has_not_run_its_days_is_not_compared(world, flagged_candidate):
    w = world
    w.runner._set("v2", {"parallel_started_at": datetime.now(ICT).isoformat(timespec="seconds")})
    w.runner.tick()
    assert flagged_candidate.calls == []


@pytest.mark.parametrize("last_row", ['{"capture_id": "CAP-S01-2026', "{}", '{"capture_timestamp": "not a time"}'])
def test_a_half_written_manifest_row_does_not_keep_the_door_steps_from_running(world, flagged_candidate, last_row):
    # controller ruling R12: the manifest is appended by another task, a half row is no day for this turn
    w = world
    manifest = w.layout.frames / "manifest.jsonl"
    manifest.write_text(manifest.read_text(encoding="utf-8") + last_row, encoding="utf-8")
    ask(w.tables.versions, "put_live", "v2")
    steps = w.runner.tick()
    assert [s[0] for s in steps] == ["fail"]  # the door's step ran, without an error
    assert _plain(version_row(w, STATE))["last_result"]["message"] == LABEL_FREE_FIRST
    ask(w.tables.versions, "discard", "v2", request_id="r2")  # the candidate is taken out although nothing is read
    assert w.runner.tick() and flagged_candidate.calls == []


@pytest.mark.parametrize("last_row", ['{"capture_timestamp": null}', "[1, 2]"])
def test_a_whole_but_odd_manifest_row_never_ends_the_turn(world, flagged_candidate, caplog, last_row):
    w = world
    manifest = w.layout.frames / "manifest.jsonl"
    manifest.write_text(manifest.read_text(encoding="utf-8") + last_row + "\n", encoding="utf-8")
    ask(w.tables.versions, "put_live", "v2")
    with caplog.at_level(logging.WARNING, logger="ops.runner"):
        steps = w.runner.tick()  # does not raise
    assert [s[0] for s in steps] == ["fail"]  # the door's step ran
    assert _plain(version_row(w, STATE))["last_result"]["message"] == LABEL_FREE_FIRST
    assert any("harvest day not read" in r.getMessage() and "TypeError" in r.getMessage() for r in caplog.records)
    w.runner.tick()
    assert flagged_candidate.calls == []  # no harvest day this turn: no comparison


def test_a_half_written_manifest_row_means_no_harvest_day_so_no_comparison(world, flagged_candidate):
    w = world
    manifest = w.layout.frames / "manifest.jsonl"
    manifest.write_text(manifest.read_text(encoding="utf-8") + '{"capture_id": "CAP-S01-2026', encoding="utf-8")
    w.runner.tick()
    assert flagged_candidate.calls == []
    manifest.write_text(manifest.read_text(encoding="utf-8").rsplit("\n", 1)[0] + "\n", encoding="utf-8")
    w.runner.tick()  # the row is whole again: the comparison starts
    assert len(flagged_candidate.calls) == 1


def test_a_comparison_without_a_training_run_is_said_once_an_hour_not_every_minute(world, flagged_candidate, caplog):
    w = world
    w.runner._set("v2", {}, remove=("training_run",))
    w.runner.tick()
    w.runner.tick()
    assert flagged_candidate.calls == []
    assert sum("label_free_compare" in r.getMessage() and "failed" in r.getMessage() for r in caplog.records) == 1


def test_register_copies_the_label_free_flag(world):
    w = world
    settle(w)
    write_release(w.releases, "v2", env={"MILK_PIPELINE": "null"}, kind="detector", parent="v1")
    path = w.releases / "v2" / "release.json"
    path.write_text(
        json.dumps({**json.loads(path.read_text(encoding="utf-8")), "label_free_check": True}), encoding="utf-8"
    )
    w.runner.tick()
    assert version_row(w, "v2")["label_free_check"] is True
    write_release(w.releases, "v3", env={"MILK_PIPELINE": "null"}, kind="detector", parent="v1")
    w.runner.tick()
    assert "label_free_check" not in version_row(w, "v3")


def test_captures_reader_reads_the_candidates_captures_since_its_start(tables):
    captures = boto3.resource("dynamodb", region_name=REGION).create_table(
        TableName="test-captures",
        BillingMode="PAY_PER_REQUEST",
        KeySchema=[
            {"AttributeName": "camera_id", "KeyType": "HASH"},
            {"AttributeName": "capture_id", "KeyType": "RANGE"},
        ],
        AttributeDefinitions=[
            {"AttributeName": "camera_id", "AttributeType": "S"},
            {"AttributeName": "capture_id", "AttributeType": "S"},
        ],
    )
    boxes = json.dumps([{"sku_id": "hot160", "conf": 0.5, "box": [1, 2, 3, 4]}])

    def put(capture_id, visible, version, **more):
        item = {
            "camera_id": CAMERA,
            "capture_id": capture_id,
            "capture_timestamp": "2026-12-09T10:00:00+07:00",
            "display_visible": visible,
            "candidate_version": version,
            "candidate_detections_json": boxes,
            "detections_json": boxes,
            "something_else": "dropped",
        }
        captures.put_item(Item={**item, **more})

    put("CAP-S01-20261209-101500", True, "v2")
    put("CAP-S01-20261209-231500", False, "v2")  # the night too: every capture of the candidate
    put("CAP-S01-20261209-101501", True, "v3")  # another version's
    put("CAP-S01-20261208-101500", True, "v2")  # before the day the run started
    captures.put_item(Item={"camera_id": CAMERA, "capture_id": "CAP-S01-20261210-101500", "display_visible": True})
    got = captures_reader_for(captures, CAMERA, "S01")("v2", "2026-12-09T09:00:00+07:00")
    assert [c["capture_id"] for c in got] == ["CAP-S01-20261209-101500", "CAP-S01-20261209-231500"]
    assert set(got[0]) == {
        "capture_id",
        "capture_timestamp",
        "display_visible",
        "detections_json",
        "candidate_version",
        "candidate_detections_json",
    }
    assert got[0]["detections_json"] == boxes and got[1]["display_visible"] is False


def test_start_child_returns_at_once_writes_the_log_and_the_child_can_be_killed(tmp_path):
    log_path = tmp_path / "label_free" / "v2.json.log"  # its folder is made
    argv = [sys.executable, "-c", "import time; print('said this', flush=True); time.sleep(60)"]
    began = time.monotonic()
    child = start_child(argv, tmp_path, log_path)
    try:
        assert time.monotonic() - began < 10  # it did not wait for the child's 60 seconds
        deadline = time.monotonic() + 30
        while "said this" not in (log_path.read_text(encoding="utf-8") if log_path.exists() else ""):
            assert time.monotonic() < deadline, "the child wrote nothing to its log"
            time.sleep(0.05)
        assert child.poll() is None  # still running
    finally:
        child.kill()
    assert child.wait(timeout=30) is not None and child.poll() is not None
    assert time.monotonic() - began < 45


def test_main_hands_the_runner_a_captures_reader(monkeypatch, tmp_path):
    made = {}

    class FakeResource:
        def Table(self, name):  # noqa: N802 - boto3's name
            return SimpleNamespace(name=name)

    class Stop(Exception):
        pass

    class FakeRunner:
        def __init__(self, *args, **kwargs):
            made.update(kwargs)
            raise Stop

    monkeypatch.setattr("boto3.resource", lambda *a, **k: FakeResource())
    monkeypatch.setattr(runner_module, "Runner", FakeRunner)
    with pytest.raises(Stop):
        runner_module.main(["--root", str(tmp_path), "--camera", CAMERA, "--store-code", "S01", "--once"])
    assert callable(made["captures_reader"]) and callable(made["night_reader"])


def test_the_shared_captures_query_returns_every_matching_row_of_every_page(tables):
    from boto3.dynamodb.conditions import Attr

    captures = boto3.resource("dynamodb", region_name=REGION).create_table(
        TableName="test-captures-paged",
        BillingMode="PAY_PER_REQUEST",
        KeySchema=[
            {"AttributeName": "camera_id", "KeyType": "HASH"},
            {"AttributeName": "capture_id", "KeyType": "RANGE"},
        ],
        AttributeDefinitions=[
            {"AttributeName": "camera_id", "AttributeType": "S"},
            {"AttributeName": "capture_id", "AttributeType": "S"},
        ],
    )
    for n in range(10):  # rows 0-1 and 8-9 match; rows 2-7 do not, so pages of 2 include empty ones after the filter
        version = "v2" if n < 2 or n > 7 else "v3"
        captures.put_item(
            Item={"camera_id": CAMERA, "capture_id": f"CAP-S01-20261209-1000{n:02d}", "candidate_version": version}
        )

    class Paged:
        """The table, but every query is limited to 2 rows per page."""

        pages = 0

        def query(self, **kwargs):
            self.pages += 1
            return captures.query(Limit=2, **kwargs)

    table = Paged()
    got = _captures_since(
        table, CAMERA, "S01", "2026-12-09T00:00:00+07:00", Attr("candidate_version").eq("v2"), "capture_id"
    )
    assert [c["capture_id"] for c in got] == [f"CAP-S01-20261209-1000{n:02d}" for n in (0, 1, 8, 9)]
    assert table.pages >= 5
