"""milk-ops performs the label-free comparison of a loop-made parallel release (spec 5.7): it reads the captures,
runs the comparison as a child process (here a recorder), and rewrites the counts of the release's criteria, so that
"Put live" opens. The tables are moto's; nothing here starts a process but the two run_child tests."""

# ruff: noqa: F811 - the fixtures come from test_ops_runner_cycle and are used by name

from __future__ import annotations

import json
import sys
from datetime import datetime, timedelta
from pathlib import Path
from types import SimpleNamespace

import boto3
import pytest
from test_ops_cycle import flags
from test_ops_runner import CAMERA, ICT, REGION, STATE, ask
from test_ops_runner_cycle import RUN, settle, tables, version_row, world  # noqa: F401
from test_release import write_release

import ops.runner as runner_module
from milk import release
from ops.decide import LABEL_FREE_FIRST
from ops.runner import COMPARE_RETRY_S, _captures_since, _plain, captures_reader_for, run_child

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


class Compute:
    """Stands in for run_child: records the command line and, unless told to fail, writes the --out file."""

    def __init__(self) -> None:
        self.calls: list[list[str]] = []
        self.cwds: list[Path] = []
        self.timeouts: list[float] = []
        self.code = 0
        self.result: dict = PASSED

    def __call__(self, argv: list[str], cwd: Path, timeout_s: float) -> int:
        self.calls.append(argv)
        self.cwds.append(cwd)
        self.timeouts.append(timeout_s)
        if self.code == 0:
            Path(flags(argv)["--out"]).write_text(json.dumps(self.result), encoding="utf-8")
        return self.code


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
    manifest's last row is a day old; the comparison and the captures are stand-ins."""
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
    compute = Compute()
    reads: list[tuple] = []

    def read_captures(version, since):
        reads.append((version, since))
        return CAPTURES

    w.runner._compute = compute
    w.runner._captures_reader = read_captures
    compute.reads = reads
    compute.world = w
    return compute


def test_a_due_candidate_is_compared_then_its_criteria_are_rewritten(world, flagged_candidate):
    w = world
    w.runner.tick()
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
    assert flagged_candidate.cwds == [w.layout.repo] and flagged_candidate.timeouts == [runner_module.COMPARE_TIMEOUT_S]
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


def test_a_pass_for_a_row_that_is_not_there_creates_nothing(world, flagged_candidate):
    w = world
    w.runner._do_label_free_pass("v9", PASSED)
    assert version_row(w, "v9") is None


def test_a_compute_that_fails_is_tried_again_after_an_hour(world, flagged_candidate):
    w, compute = world, flagged_candidate
    compute.code = 1
    w.runner.tick()
    assert len(compute.calls) == 1 and not w.layout.training.joinpath("label_free", "v2.json").exists()
    w.clock.advance(minutes=30)
    w.runner.tick()
    assert len(compute.calls) == 1
    assert COMPARE_RETRY_S == 3600
    w.clock.advance(minutes=31)
    w.runner.tick()
    assert len(compute.calls) == 2


def test_the_wait_for_a_retry_does_not_hold_back_the_slow_loop(world, flagged_candidate):
    w, compute = world, flagged_candidate
    compute.code = 1
    w.runner.tick()
    done = w.runner.tick()  # the comparison is asked for again, but it is not due
    assert ("label_free_compare", "v2") not in done and len(compute.calls) == 1


def test_a_result_that_is_not_this_versions_is_overwritten(world, flagged_candidate):
    w = world
    out = w.layout.training / "label_free" / "v2.json"
    out.parent.mkdir(parents=True)
    out.write_text(json.dumps({**PASSED, "version": "v1x"}), encoding="utf-8")
    w.runner.tick()
    assert len(flagged_candidate.calls) == 1
    assert json.loads(out.read_text(encoding="utf-8"))["version"] == "v2"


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


def test_run_child_returns_the_exit_code_and_keeps_the_output_beside_the_result(tmp_path):
    out = tmp_path / "label_free" / "v2.json"
    argv = [sys.executable, "-c", "import sys; print('said this'); sys.exit(3)", "--out", str(out)]
    assert run_child(argv, tmp_path, 60) == 3
    assert "said this" in out.with_name("v2.json.log").read_text(encoding="utf-8")


def test_run_child_kills_a_child_that_outlasts_its_time(tmp_path):
    out = tmp_path / "v2.json"
    argv = [sys.executable, "-c", "import time; time.sleep(60)", "--out", str(out)]
    started = datetime.now()
    assert run_child(argv, tmp_path, 0.5) == -1
    assert datetime.now() - started < timedelta(seconds=30)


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
