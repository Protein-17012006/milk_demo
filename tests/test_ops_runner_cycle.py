"""The job runner's slow-loop steps (operations-loop part 4): after the door's steps it asks ops.decide.cycle_steps what
is due and carries out the one step it names. The tables are moto's; `launch` is a recorder, so no process starts."""

from __future__ import annotations

import json
import shutil
from datetime import datetime, timedelta
from types import SimpleNamespace

import boto3
import pytest
from botocore.exceptions import ClientError, ReadTimeoutError
from moto import mock_aws
from test_ops_runner import CAMERA, ICT, STATE, Worker, ask, running_in_parallel
from test_release import write_release

import ops.runner as runner_module
from milk import release
from ops.audit_facts import Facts
from ops.cycle_state import Layout, RunState, read_run, write_run
from ops.runner import Runner

REGION = "ap-southeast-1"
NIGHT = datetime(2026, 12, 10, 23, 0, tzinfo=ICT)
DAY = datetime(2026, 12, 10, 12, 0, tzinfo=ICT)
RUN = "train-20261201-2200"
TRAINING = {
    "enabled": True,
    "group": "slide",
    "schedule_days": 14,
    "first_trained_at": "2026-11-21T21:03:14+07:00",
    "min_clean_labels": 300,
    "check_every_minutes": 30,
    "night": ["22:00", "06:00"],
    "holdout_wait_hours": 48,
    "stall_minutes": 10,
    "max_restarts": 2,
    "error_backoff_hours": 24,
}
DRAWN = [{"day": "2026-12-12", "start": "2026-12-11", "drawn_at": "2026-12-10T01:00:00+07:00"}]
PASSED = {"result": "passed", "step": "gate", "detail": {}}
CYCLE_STEPS = {
    "holdout_draw",
    "cycle_start",
    "cycle_launch",
    "cycle_restart",
    "cycle_fail",
    "cycle_record",
    "mark_fed_back",
    "sync_training",
}


def _table(name, hash_key, range_key):
    return boto3.resource("dynamodb", region_name=REGION).create_table(
        TableName=name,
        BillingMode="PAY_PER_REQUEST",
        KeySchema=[{"AttributeName": hash_key, "KeyType": "HASH"}, {"AttributeName": range_key, "KeyType": "RANGE"}],
        AttributeDefinitions=[
            {"AttributeName": hash_key, "AttributeType": "S"},
            {"AttributeName": range_key, "AttributeType": "S"},
        ],
    )


@pytest.fixture
def tables(monkeypatch):
    for key in ("AWS_ACCESS_KEY_ID", "AWS_SECRET_ACCESS_KEY", "AWS_SESSION_TOKEN"):
        monkeypatch.setenv(key, "testing")
    monkeypatch.setenv("AWS_DEFAULT_REGION", REGION)
    monkeypatch.delenv("AWS_PROFILE", raising=False)
    with mock_aws():
        yield SimpleNamespace(
            versions=_table("test-model-versions", "camera_id", "version_id"),
            audits=_table("test-audits", "store_id", "audit_id"),
            corrections=_table("test-corrections", "store_id", "correction_id"),
        )


class Clock:
    """The time of the test: `now` for the slow loop's decisions, `seconds` for the facts' read interval."""

    def __init__(self, now: datetime) -> None:
        self.now = now

    def seconds(self) -> float:
        return self.now.timestamp()

    def advance(self, **kwargs) -> None:
        self.now += timedelta(**kwargs)


@pytest.fixture
def world(tmp_path, tables):
    """A Datagent root with v1 live, the camera config and a runner whose launches are recorded."""
    releases = tmp_path / "releases"
    releases.mkdir()
    write_release(releases, "v1", env={"MILK_PIPELINE": "null"}, kind="baseline")
    release.write_pointer(releases, release.Pointer(live="v1"))
    layout = Layout(tmp_path, CAMERA)
    layout.camera_config.parent.mkdir(parents=True)
    layout.camera_config.write_text(
        json.dumps({"camera": CAMERA, "groups": {"slide": {"classes": ["a", "b"]}}, "training": TRAINING}),
        encoding="utf-8",
    )
    layout.training.mkdir(parents=True)
    layout.holdout_file.write_text(json.dumps(DRAWN), encoding="utf-8")
    clock = Clock(NIGHT)
    launched: list[tuple[list[str], object]] = []
    reads: list[int] = []

    def read_audits():
        reads.append(1)
        return []

    worker = Worker(releases)
    runner = Runner(
        releases,
        CAMERA,
        tables.versions,
        restart=worker.restart,
        confirm_timeout_s=5.0,
        poll_s=0.01,
        clock=clock.seconds,
        layout=layout,
        audits_reader=read_audits,
        corrections_table=tables.corrections,
        launch=lambda argv, cwd: launched.append((argv, cwd)),
        now=lambda: clock.now,
    )
    return SimpleNamespace(
        releases=releases,
        layout=layout,
        clock=clock,
        launched=launched,
        reads=reads,
        worker=worker,
        runner=runner,
        tables=tables,
    )


def settle(w) -> None:
    """One turn of the door alone (init_state, register): the slow loop waits for the next one."""
    layout, w.runner._layout = w.runner._layout, None
    try:
        w.runner.tick()
    finally:
        w.runner._layout = layout


def quiet(steps):
    """The steps without the summary copy, which follows every change of the loop."""
    return [s for s in steps if s[0] != "sync_training"]


def a_run(w, **kw) -> RunState:
    kw.setdefault("created_at", "2026-12-01T22:00:00+07:00")
    kw.setdefault("trigger", "schedule")
    state = RunState(id=kw.pop("id", RUN), stage=kw.pop("stage", 1), status=kw.pop("status", "created"), **kw)
    write_run(w.layout, state)
    return state


def version_row(w, version_id):
    return w.tables.versions.get_item(Key={"camera_id": CAMERA, "version_id": version_id}).get("Item")


def stamp(w) -> str:
    return w.clock.now.isoformat(timespec="seconds")


def test_door_requests_are_carried_out_before_any_training_step(world, tables):
    w = world
    running_in_parallel(w.releases, tables.versions, w.worker)
    ask(tables.versions, "put_live", "v2")
    steps = w.runner.tick()
    assert [s[0] for s in steps] == ["point", "restart_worker", "confirm"]
    assert version_row(w, "v2")["status"] == "live"
    assert not w.launched and not w.layout.runs.exists()
    steps = w.runner.tick()  # the request is answered: now the schedule (overdue) starts a run
    assert [s[0] for s in steps] == ["cycle_start"]
    assert read_run(w.layout, steps[0][1]).status == "created"


def test_a_trigger_writes_a_run_and_launches_it_at_night(world):
    w = world
    settle(w)
    steps = w.runner.tick()
    assert [s[0] for s in steps] == ["cycle_start"]
    run_id = steps[0][1]
    assert run_id == "train-20261210-2300"
    created = read_run(w.layout, run_id)
    assert (created.status, created.stage, created.trigger) == ("created", 1, "schedule")
    assert created.created_at == stamp(w) and not w.launched
    w.clock.advance(minutes=1)
    assert w.runner.tick() == [("cycle_launch", run_id, 1)]
    started = read_run(w.layout, run_id)
    assert started.status == "stage1_running" and started.heartbeat_at == stamp(w)
    ((argv, cwd),) = w.launched
    assert argv == [
        str(w.layout.python("ops")),
        "-m",
        "ops.cycle",
        "--root",
        str(w.layout.root),
        "--camera",
        CAMERA,
        "--run",
        run_id,
        "--stage",
        "1",
    ]
    assert cwd == w.layout.repo
    assert quiet(w.runner.tick()) == []  # running with a fresh heartbeat: nothing for milk-ops to do


def test_a_run_that_failed_its_gate_leaves_a_stopped_row_with_numbers(world):
    w = world
    settle(w)
    pooled = {"found": 0.9, "flavour": 0.71, "cans": 100, "flavour_known": 100, "per_sku": {}}
    detail = {
        "first": False,
        "live": {"pooled": pooled},
        "new": {"pooled": {**pooled, "flavour": 0.7}},
        "s2_known": 100,
        "failures": ["flavour 70% vs live 71%, needs 81%"],
        "notes": [],
    }
    a_run(
        w,
        status="done",
        stage=2,
        stage2_started_at="2026-12-01T22:30:00+07:00",
        base_release="v1",
        ended_at="2026-12-02T03:00:00+07:00",
        outcome={"result": "gate_failed", "step": "gate", "detail": detail},
    )
    assert w.runner.tick() == [("cycle_record", RUN)]
    stopped = version_row(w, RUN)
    assert (stopped["status"], stopped["parent"], stopped["training_run"]) == ("stopped", "v1", RUN)
    assert "flavour 70% vs live 71%, needs 81%" in stopped["stopped_reason"]
    assert float(stopped["quick_numbers"]["flavour"]["new"]) == 0.7
    assert read_run(w.layout, RUN).recorded_at
    assert quiet(w.runner.tick()) == []  # recorded once


def test_a_stopped_row_without_a_base_release_names_the_live_one(world):
    w = world
    settle(w)
    a_run(w, status="failed", step="gate1", error="boom", ended_at="2026-12-02T03:00:00+07:00")
    assert w.runner.tick() == [("cycle_record", RUN)]
    assert version_row(w, RUN)["parent"] == "v1"


def make_fed_back_case(w, with_corrections=True):
    """v2 is live and came from RUN; AUD-1 and AUD-2 were used by it."""
    shutil.rmtree(w.releases / "v1")
    write_release(w.releases, "v2", env={"MILK_PIPELINE": "null"}, kind="detector", parent="v1")
    release.write_pointer(w.releases, release.Pointer(live="v2"))
    settle(w)
    w.tables.versions.update_item(
        Key={"camera_id": CAMERA, "version_id": "v2"},
        UpdateExpression="SET training_run = :r",
        ExpressionAttributeValues={":r": RUN},
    )
    a_run(
        w,
        status="done",
        stage=2,
        stage2_started_at="2026-12-01T22:30:00+07:00",
        base_release="v1",
        outcome=PASSED,
        recorded_at="x",
        ended_at="2026-12-02T04:00:00+07:00",
    )
    labels = w.layout.runs / RUN / "labels"
    labels.mkdir(parents=True)
    (labels / "used_audits.json").write_text(json.dumps({"AUD-1": "ann", "AUD-2": "bob"}), encoding="utf-8")
    if with_corrections:
        for cid, audit in (("c1", "AUD-1"), ("c2", "AUD-2"), ("c3", "AUD-9"), ("c4", None)):
            item = {"store_id": "S01", "correction_id": cid, "fed_back_to_model": False}
            if audit:
                item["label_audit_id"] = audit
            w.tables.corrections.put_item(Item=item)


def correction(w, cid):
    return w.tables.corrections.get_item(Key={"store_id": "S01", "correction_id": cid})["Item"]


def test_fed_back_marks_the_corrections_of_used_frames(world):
    w = world
    make_fed_back_case(w)
    assert w.runner.tick() == [("mark_fed_back", "v2")]
    assert [correction(w, c)["fed_back_to_model"] for c in ("c1", "c2", "c3", "c4")] == [True, True, False, False]
    assert correction(w, "c1")["fed_back_version"] == "v2" and "fed_back_version" not in correction(w, "c3")
    assert json.loads((w.layout.runs / RUN / "fed_back.json").read_text(encoding="utf-8")) == {"marked": 2}
    assert read_run(w.layout, RUN).fed_back_at
    assert "mark_fed_back" not in [s[0] for s in w.runner.tick()]


def test_fed_back_does_not_bring_back_a_correction_deleted_meanwhile(world):
    w = world
    make_fed_back_case(w)
    real_scan = w.tables.corrections.scan

    class Racing:
        """The scan sees c2, then c2 is deleted before it is marked."""

        def scan(self, **kwargs):
            found = real_scan(**kwargs)
            w.tables.corrections.delete_item(Key={"store_id": "S01", "correction_id": "c2"})
            return found

        def __getattr__(self, name):
            return getattr(w.tables.corrections, name)

    w.runner.corrections_table = Racing()
    w.runner.tick()
    assert "Item" not in w.tables.corrections.get_item(Key={"store_id": "S01", "correction_id": "c2"})
    assert json.loads((w.layout.runs / RUN / "fed_back.json").read_text(encoding="utf-8")) == {"marked": 1}


def test_fed_back_without_permission_is_recorded_once(world):
    w = world
    make_fed_back_case(w, with_corrections=False)
    calls = []

    class Denied:
        def scan(self, **kwargs):
            calls.append(kwargs)
            raise ClientError({"Error": {"Code": "AccessDeniedException", "Message": "no"}}, "Scan")

    w.runner.corrections_table = Denied()
    assert w.runner.tick() == [("mark_fed_back", "v2")]
    assert json.loads((w.layout.runs / RUN / "fed_back.json").read_text(encoding="utf-8")) == {"error": "not permitted"}
    assert read_run(w.layout, RUN).fed_back_at
    w.runner.tick()
    w.runner.tick()
    assert len(calls) == 1


@pytest.mark.parametrize("code", ["ResourceNotFoundException", "ValidationException"])
def test_fed_back_with_a_lasting_error_is_recorded_once(world, code):
    """R60: an error that will not go by itself (no such table, a request the table refuses) is said once, like a
    refusal; else, ahead of every other step, it would stall the whole loop."""
    w = world
    make_fed_back_case(w, with_corrections=False)
    calls = []

    class Lasting:
        def scan(self, **kwargs):
            calls.append(kwargs)
            raise ClientError({"Error": {"Code": code, "Message": "no"}}, "Scan")

    w.runner.corrections_table = Lasting()
    assert w.runner.tick() == [("mark_fed_back", "v2")]
    assert json.loads((w.layout.runs / RUN / "fed_back.json").read_text(encoding="utf-8")) == {"error": code}
    assert read_run(w.layout, RUN).fed_back_at
    w.runner.tick()
    assert len(calls) == 1


@pytest.mark.parametrize("code", ["ProvisionedThroughputExceededException", "InternalServerError"])
def test_fed_back_with_a_passing_error_is_tried_again(world, code):
    w = world
    make_fed_back_case(w)

    class Passing:
        def scan(self, **kwargs):
            raise ClientError({"Error": {"Code": code, "Message": "later"}}, "Scan")

    w.runner.corrections_table = Passing()
    assert w.runner.tick() == []
    assert not (w.layout.runs / RUN / "fed_back.json").exists() and not read_run(w.layout, RUN).fed_back_at
    w.runner.corrections_table = w.tables.corrections
    assert w.runner.tick() == [("mark_fed_back", "v2")]


def test_the_training_summary_is_copied_to_the_state_row(world):
    w = world
    w.clock.now = DAY
    a_run(
        w,
        status="done",
        stage=2,
        stage2_started_at="2026-12-09T22:30:00+07:00",
        base_release="v1",
        recorded_at="x",
        outcome=PASSED,
        ended_at="2026-12-10T04:00:00+07:00",
        created_at="2026-12-09T22:00:00+07:00",
    )
    settle(w)
    assert [s[0] for s in w.runner.tick()] == ["sync_training"]
    state = w.tables.versions.get_item(Key={"camera_id": CAMERA, "version_id": STATE})["Item"]
    training = state["training"]
    assert training["enabled"] is True and training["min_clean_labels"] == 300 and training["last_result"]
    assert w.runner.tick() == []  # the same summary is not written again


def test_facts_are_read_at_most_every_30_minutes(world):
    w = world
    settle(w)
    w.runner.tick()
    count = len(w.reads)
    assert count == 1
    w.clock.advance(minutes=1)
    w.runner.tick()
    w.clock.advance(minutes=20)
    w.runner.tick()
    assert len(w.reads) == count
    w.clock.advance(minutes=10)
    w.runner.tick()
    assert len(w.reads) == count + 1


def test_a_failed_facts_read_keeps_the_last_facts_and_is_logged(world, caplog):
    w = world
    settle(w)
    w.runner.tick()
    first = w.runner._facts
    assert first is not None

    def broken():
        w.reads.append(1)
        raise RuntimeError("throttled")

    w.runner._audits_reader = broken
    w.clock.advance(minutes=31)
    w.runner.tick()
    assert w.runner._facts == first and "throttled" in caplog.text


def labelled(audit_id, ts="2026-12-05T10:00:00+07:00"):
    """A done teaching frame with one clean (blind) flavour answer of the world's group."""
    return {
        "audit_id": audit_id,
        "status": "done",
        "capture_id": "CAP-S01-20261205-100000",
        "capture_timestamp": ts,
        "labeled_by": "ann@x",
        "labeled_at": "2026-12-05T11:00:00+07:00",
        "ai_boxes_json": json.dumps([{"box_id": 1, "sku_id": "a", "box": [1, 2, 3, 4]}]),
        "verdicts_json": json.dumps([{"box_id": 1, "verdict": "correct", "blind": True}]),
    }


def test_one_malformed_audit_does_not_leave_the_loop_without_facts(world, caplog):
    """R56 (the review's Minor 1a): it is skipped and counted, and logged once, not on every turn."""
    w = world
    w.runner._audits_reader = lambda: [labelled("TRN-1"), labelled("TRN-2", ts=""), {**labelled("TRN-3"), "x": 1}]
    settle(w)
    with caplog.at_level("WARNING", logger="ops.runner"):
        w.runner.tick()
        w.clock.advance(minutes=1)
        w.runner.tick()
    assert w.runner._facts is not None
    assert (w.runner._facts.clean_new, w.runner._facts.skipped) == (2, 1)
    assert caplog.text.count("1 malformed audit row skipped") == 1


def test_a_corrupt_run_state_does_not_stop_the_door_steps(world, tables, caplog):
    w = world
    running_in_parallel(w.releases, tables.versions, w.worker)
    bad = w.layout.runs / "train-20261201-0000"
    bad.mkdir(parents=True)
    (bad / "state.json").write_text("{not json", encoding="utf-8")
    ask(tables.versions, "put_live", "v2")
    assert [s[0] for s in w.runner.tick()] == ["point", "restart_worker", "confirm"]
    assert w.runner.tick() == []  # the cycle part fails and is logged; nothing escapes
    assert version_row(w, "v2")["status"] == "live" and "cycle part failed" in caplog.text


@pytest.mark.parametrize(
    ("local", "named"),
    [
        ({"label_free": {"enabled": True, "min_read_box": 100}}, "min_read_box"),  # a typo in the label_free block
        ({"label_free": {"enabled": "false"}}, "label_free.enabled"),
        ({"label_free": {"max_read_drop": 1.5}}, "label_free.max_read_drop"),
        ({"close_stale": {"after_days": 0}}, "close_stale.after_days"),
        ({"close_stale": "on"}, "close_stale"),
    ],
)
def test_a_settings_block_that_does_not_read_launches_nothing_and_is_said_once_an_hour(world, caplog, local, named):
    w = world
    settle(w)
    a_run(w)  # created: stage 1 may be launched at any hour
    w.layout.settings_file.write_text(json.dumps(local), encoding="utf-8")
    with caplog.at_level("ERROR", logger="ops.runner"):
        assert w.runner.tick() == []
        w.clock.advance(minutes=30)
        assert w.runner.tick() == []
    assert not w.launched and read_run(w.layout, RUN).status == "created"
    assert sum(named in r.getMessage() for r in caplog.records) == 1  # said once, not on every turn
    caplog.clear()
    w.clock.advance(minutes=31)
    with caplog.at_level("ERROR", logger="ops.runner"):
        assert w.runner.tick() == []
    assert sum(named in r.getMessage() for r in caplog.records) == 1  # said again an hour later
    assert not w.launched
    w.layout.settings_file.unlink()  # mended: the run is launched on the next turn
    w.clock.advance(minutes=1)
    assert w.runner.tick() == [("cycle_launch", RUN, 1)] and len(w.launched) == 1


def test_a_settings_block_that_does_not_read_never_holds_the_doors_steps(world, tables):
    w = world
    w.layout.settings_file.write_text(json.dumps({"label_free": {"enabled": "yes"}}), encoding="utf-8")
    running_in_parallel(w.releases, tables.versions, w.worker)
    ask(tables.versions, "put_live", "v2")
    assert [s[0] for s in w.runner.tick()] == ["point", "restart_worker", "confirm"]
    assert version_row(w, "v2")["status"] == "live"


def test_the_learning_anchor_is_passed_to_facts(world, monkeypatch):
    w = world
    seen = []
    real = runner_module.read_facts

    def spy(audits, look_alikes, after, *args, **kwargs):
        seen.append(after)
        return real(audits, look_alikes, after, *args, **kwargs)

    monkeypatch.setattr(runner_module, "read_facts", spy)
    settle(w)
    w.runner.tick()
    assert seen[-1] is None  # no run has trained
    a_run(
        w,
        id="train-20261201-1000",
        status="done",
        stage=2,
        created_at="2026-12-01T10:00:00+07:00",
        stage2_started_at="2026-12-01T10:30:00+07:00",
        labels_until="2026-12-01T09:00:00+07:00",
        recorded_at="x",
        outcome=PASSED,
    )
    w.clock.advance(minutes=31)
    w.runner.tick()
    assert seen[-1] == "2026-12-01T09:00:00+07:00"  # its labels_until
    a_run(
        w,
        id="train-20261205-1000",
        status="done",
        stage=1,
        created_at="2026-12-05T10:00:00+07:00",
        recorded_at="x",
        outcome={"result": "gate_failed", "step": "gate1", "detail": {}},
    )
    w.clock.advance(minutes=31)
    w.runner.tick()
    assert seen[-1] == "2026-12-05T10:00:00+07:00"  # a gate-1 stop: its created_at


def test_cycle_fail_sets_ended_at(world):
    w = world
    settle(w)
    a_run(w, status="stage1_running", step="proposals", restarts=2, heartbeat_at="2026-12-10T22:00:00+07:00")
    assert w.runner.tick() == [("cycle_fail", RUN, "stalled at proposals")]
    failed = read_run(w.layout, RUN)
    assert failed.status == "failed" and failed.error == "stalled at proposals"
    assert failed.ended_at == stamp(w)


def test_a_stalled_stage_is_restarted_and_counted(world):
    w = world
    settle(w)
    a_run(
        w,
        status="stage2_running",
        stage=2,
        step="train",
        restarts=1,
        heartbeat_at="2026-12-10T22:30:00+07:00",
        stage2_started_at="2026-12-09T22:10:00+07:00",
        base_release="v1",
    )
    assert w.runner.tick() == [("cycle_restart", RUN, 2)]
    restarted = read_run(w.layout, RUN)
    assert (restarted.status, restarted.restarts) == ("stage2_running", 2)
    assert restarted.heartbeat_at == stamp(w)
    assert w.launched[0][0][-2:] == ["--stage", "2"]
    assert quiet(w.runner.tick()) == []


def broken(argv, cwd):
    raise OSError("no python")


def test_a_launch_that_cannot_start_leaves_the_run_as_it_was_and_counts(world):
    w = world
    settle(w)
    a_run(w, status="stage1_paused", step="gate1", heartbeat_at="2026-12-10T21:00:00+07:00")
    w.runner._launch = broken
    assert w.runner.tick() == []
    kept = read_run(w.layout, RUN)
    assert (kept.status, kept.heartbeat_at, kept.error) == ("stage1_paused", "2026-12-10T21:00:00+07:00", None)
    assert kept.restarts == 1  # R61: the next launch is a restart


def test_a_launch_that_keeps_failing_fails_the_run(world):
    """R61 (T15-a): retried every minute for ever, it was a silent stall; after 1 + max_restarts tries it fails."""
    w = world
    settle(w)
    a_run(w, status="stage1_paused", step="gate1", heartbeat_at="2026-12-10T21:00:00+07:00")
    w.runner._launch = broken
    for restarts in (1, 2):
        assert w.runner.tick() == []
        assert (read_run(w.layout, RUN).status, read_run(w.layout, RUN).restarts) == ("stage1_paused", restarts)
        w.clock.advance(minutes=1)
    assert w.runner.tick() == []
    failed = read_run(w.layout, RUN)
    assert (failed.status, failed.error) == ("failed", "could not launch stage 1: OSError: no python")
    assert failed.ended_at == stamp(w) and failed.step == "gate1"
    w.clock.advance(minutes=1)
    assert w.runner.tick() == [("cycle_record", RUN)]
    assert "could not launch stage 1" in version_row(w, RUN)["stopped_reason"]


def test_a_restart_that_cannot_launch_is_counted_once(world):
    w = world
    settle(w)
    stale = "2026-12-10T22:30:00+07:00"  # NIGHT is 23:00: 30 minutes without a beat
    a_run(w, status="stage1_running", step="proposals", restarts=0, heartbeat_at=stale)
    w.runner._launch = broken
    assert w.runner.tick() == []
    kept = read_run(w.layout, RUN)
    assert (kept.status, kept.heartbeat_at, kept.restarts) == ("stage1_running", stale, 1)
    w.clock.advance(minutes=1)
    assert w.runner.tick() == []  # the second restart: none is left after it
    failed = read_run(w.layout, RUN)
    assert (failed.status, failed.restarts) == ("failed", 2)
    assert failed.error == "could not launch stage 1: OSError: no python"


def test_milk_ops_leaves_a_running_stage_alone(world):
    w = world
    settle(w)
    a_run(w, status="stage1_running", step="proposals", heartbeat_at=stamp(w))
    path = w.layout.runs / RUN / "state.json"
    before = path.read_text(encoding="utf-8")
    with pytest.raises(RuntimeError):
        w.runner._do_cycle_fail(RUN, "stalled at proposals")  # a fresh heartbeat: a stage process owns the file
    assert path.read_text(encoding="utf-8") == before


def test_launch_detached_writes_the_stage_log_and_does_not_wait(tmp_path, monkeypatch):
    seen = {}

    class Popen:
        def __init__(self, argv, **kwargs):
            seen["argv"], seen["kwargs"] = argv, kwargs

    monkeypatch.setattr(runner_module.subprocess, "Popen", Popen)
    argv = ["py", "-m", "ops.cycle", "--root", str(tmp_path), "--camera", CAMERA, "--run", RUN, "--stage", "2"]
    runner_module.launch_detached(argv, tmp_path)
    assert seen["argv"] == argv and seen["kwargs"]["cwd"] == tmp_path
    assert (Layout(tmp_path, CAMERA).runs / RUN / "stage2.log").is_file()


def test_main_defaults_the_audits_and_corrections_table_names():
    args = runner_module.parse_args(["--root", "C:/D", "--camera", CAMERA, "--store-code", "S01"])
    assert args.audits_table == "milk-backend-development-audits"
    assert args.corrections_table == "milk-backend-development-corrections"


def test_a_run_without_used_audits_is_recorded_once_and_the_loop_goes_on(world):
    w = world
    make_fed_back_case(w)
    (w.layout.runs / RUN / "labels" / "used_audits.json").unlink()
    assert w.runner.tick() == [("mark_fed_back", "v2")]
    said = json.loads((w.layout.runs / RUN / "fed_back.json").read_text(encoding="utf-8"))
    assert "used_audits.json" in said["error"]
    assert read_run(w.layout, RUN).fed_back_at
    assert "mark_fed_back" not in [s[0] for s in w.runner.tick()]  # the loop goes on to its other steps
    assert correction(w, "c1")["fed_back_to_model"] is False


class FakePopen:
    """Records each try; `fail` says which tries (by index) raise what."""

    def __init__(self, fail=()):
        self.tries, self.fail = [], list(fail)

    def __call__(self, argv, **kwargs):
        self.tries.append(kwargs["creationflags"])
        if len(self.tries) <= len(self.fail) and self.fail[len(self.tries) - 1]:
            raise self.fail[len(self.tries) - 1]


def launch_with(monkeypatch, tmp_path, popen):
    monkeypatch.setattr(runner_module.subprocess, "Popen", popen)
    for name, value in (
        ("DETACHED_PROCESS", 1),
        ("CREATE_NEW_PROCESS_GROUP", 2),
        ("IDLE_PRIORITY_CLASS", 4),
        ("CREATE_BREAKAWAY_FROM_JOB", 8),
    ):
        monkeypatch.setattr(runner_module.subprocess, name, value, raising=False)
    argv = ["py", "-m", "ops.cycle", "--root", str(tmp_path), "--camera", CAMERA, "--run", RUN, "--stage", "1"]
    runner_module.launch_detached(argv, tmp_path)


def test_a_stage_is_launched_away_from_the_tasks_job(monkeypatch, tmp_path, caplog):
    popen = FakePopen()
    with caplog.at_level("INFO", logger="ops.runner"):
        launch_with(monkeypatch, tmp_path, popen)
    assert popen.tries == [1 | 2 | 4 | 8]
    assert "outside the task's job" in caplog.text


def test_a_refused_breakaway_is_tried_again_without_it(monkeypatch, tmp_path, caplog):
    popen = FakePopen(fail=[PermissionError(13, "Access is denied")])
    with caplog.at_level("INFO", logger="ops.runner"):
        launch_with(monkeypatch, tmp_path, popen)
    assert popen.tries == [1 | 2 | 4 | 8, 1 | 2 | 4]
    assert "refused breakaway" in caplog.text and "inside the task's job" in caplog.text


def test_any_other_launch_error_is_raised(monkeypatch, tmp_path):
    popen = FakePopen(fail=[FileNotFoundError(2, "no python")])
    with pytest.raises(FileNotFoundError):
        launch_with(monkeypatch, tmp_path, popen)
    assert len(popen.tries) == 1


def test_stage_2_waits_for_the_review_frames_pushed_after_the_last_read(world):
    """R53 (a): the audit rows were read while stage 1 ran; the review frames it then pushed are not in them, so they
    count as pending and stage 2 does not launch before the cutoff."""
    w = world
    w.clock.now = datetime(2026, 12, 20, 22, 50, tzinfo=ICT)
    settle(w)
    a_run(
        w,
        id="train-20261209-2200",
        status="done",
        stage=2,
        created_at="2026-12-09T22:00:00+07:00",
        stage2_started_at="2026-12-09T22:30:00+07:00",
        ended_at="2026-12-10T04:00:00+07:00",
        outcome=PASSED,
    )
    run = a_run(
        w,
        id="train-20261220-1000",
        status="stage1_running",
        created_at="2026-12-20T10:00:00+07:00",
        heartbeat_at=stamp(w),
    )
    w.runner.tick()  # the audit rows are read now, while stage 1 has pushed nothing
    run.status = "stage1_done"
    run.review_audits = [f"AUD-R{i}" for i in range(20)]
    run.pushed_at, run.cutoff = "2026-12-20T23:00:00+07:00", "2026-12-21T21:00:00+07:00"
    write_run(w.layout, run)
    w.clock.advance(minutes=12)
    assert "cycle_launch" not in [s[0] for s in w.runner.tick()]
    assert read_run(w.layout, run.id).status == "stage1_done"
    assert len(w.reads) == 1  # and the audits table was not read again for it


def test_no_run_starts_right_after_a_gate_1_stop_from_labels_counted_before_it(world, monkeypatch):
    """R53 (b): the cached rows still hold 400 clean labels made before the stopped run; they are counted from the
    run's created_at now, so the labels trigger does not start another run."""
    w = world
    w.clock.now = datetime(2026, 12, 20, 12, 0, tzinfo=ICT)

    def fake(audits, look_alikes, after, *args, **kwargs):  # 400 labels before 2026-12-20, none after
        return Facts(400 if after is None or after < "2026-12-20" else 0, {}, frozenset())

    monkeypatch.setattr(runner_module, "read_facts", fake)
    settle(w)
    run = a_run(
        w,
        id="train-20261220-1000",
        status="stage1_running",
        trigger="labels",
        created_at="2026-12-20T10:00:00+07:00",
        heartbeat_at=stamp(w),
    )
    w.runner.tick()
    run.status, run.ended_at = "done", "2026-12-20T12:01:00+07:00"
    run.outcome = {"result": "gate_failed", "step": "gate1", "detail": {}}
    write_run(w.layout, run)
    seen = []
    for _ in range(3):
        w.clock.advance(minutes=1)
        seen += w.runner.tick()
    assert [s[0] for s in seen if s[0] != "sync_training"] == ["cycle_record"]


def test_a_read_timeout_while_marking_is_tried_again_next_turn(world):
    """I2: a transient AWS error is not recorded as unreadable used_audits.json; the step stays due."""
    w = world
    make_fed_back_case(w)

    class TimingOut:
        def scan(self, **kwargs):
            raise ReadTimeoutError(endpoint_url="https://dynamodb.ap-southeast-1.amazonaws.com/")

    w.runner.corrections_table = TimingOut()
    assert w.runner.tick() == []  # failed and logged
    assert not (w.layout.runs / RUN / "fed_back.json").exists() and not read_run(w.layout, RUN).fed_back_at
    w.runner.corrections_table = w.tables.corrections
    assert w.runner.tick() == [("mark_fed_back", "v2")]
    assert json.loads((w.layout.runs / RUN / "fed_back.json").read_text(encoding="utf-8")) == {"marked": 2}
