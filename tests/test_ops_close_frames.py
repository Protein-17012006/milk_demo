"""milk-ops closes labelling frames that waited too long and that nobody touched (spec 5.8): what may be closed, the
conditional write that never overwrites a person, the dry run, and the once-a-day turn of the job runner. Every table
is moto's; nothing here touches a real one."""

# ruff: noqa: F811 - the fixtures come from test_ops_runner_cycle and are used by name

from __future__ import annotations

import json
import logging
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace

import pytest
from test_ops_runner import CAMERA, ICT, REGION
from test_ops_runner_cycle import TRAINING, _table, a_run, settle, tables, world  # noqa: F401

from ops.audit_facts import scan_audits
from ops.close_frames import (
    MARKS,
    CloseSettings,
    close,
    close_due,
    close_settings,
    main,
    review_cutoffs,
    to_close,
    undecided_parallel,
    untouched,
    untouched_review,
)

NOW = datetime(2026, 12, 10, 12, 0, tzinfo=ICT)
STALE_NOTE = "closed by milk-ops: older than 3 days and nobody had labelled it"
REVIEW_NOTE = "closed by milk-ops: 3 days past its run's cut-off and nobody had answered it"


def frame(kind, day, hour="09", **kw):  # a pending frame as the backend writes it
    return {
        "store_id": "DEMO-S01",
        "audit_id": f"{kind}-CAM-S01-A-{day.replace('-', '')}-{hour}",
        "status": "pending",
        "capture_timestamp": f"{day}T{hour}:00:00+07:00",
        "verdicts_json": "[]",
        "missed_json": "[]",
        **kw,
    }


def ids(picked):
    return [(a["audit_id"], why) for a, why in picked]


def review_frame(**kw):
    return {
        "store_id": "DEMO-S01",
        "audit_id": "REV-CAM-S01-A-seg-20261205-003",
        "status": "pending",
        "missed_json": "[]",
        "verdicts_json": json.dumps([{"box_id": 1, "verdict": "correct"}]),
        "capture_timestamp": "2026-12-05T10:00:00+07:00",
        **kw,
    }


def stored(table, item, camera=CAMERA):
    table.put_item(Item={**item, "camera_id": camera})
    return item


def row_of(table, item):
    return table.get_item(Key={"store_id": item["store_id"], "audit_id": item["audit_id"]}).get("Item")


# --- which frames may be closed -------------------------------------------------------------------------------------


def test_old_untouched_scoring_and_training_frames_are_closed():
    audits = [frame("AUD", "2026-12-06"), frame("TRN", "2026-12-06"), frame("AUD", "2026-12-07")]
    assert ids(to_close(audits, NOW, "2026-12-03", {}, {})) == [
        ("AUD-CAM-S01-A-20261206-09", "stale_frame"),
        ("TRN-CAM-S01-A-20261206-09", "stale_frame"),
    ]


def test_the_age_counts_days_in_ict_and_the_limit_is_settable():
    late = frame("AUD", "2026-12-06", hour="23")  # 23:00 ICT is 16:00 UTC: still the 6th
    assert ids(to_close([late], datetime(2026, 12, 9, 20, 0, tzinfo=ICT), None, {}, {})) == []  # 3 days: not yet
    assert len(to_close([late], datetime(2026, 12, 10, 0, 0, tzinfo=ICT), None, {}, {})) == 1  # 4 days
    utc_now = datetime(2026, 12, 9, 18, 30, tzinfo=UTC)  # the 9th in UTC, 01:30 on the 10th in ICT
    assert len(to_close([late], utc_now, None, {}, {})) == 1  # the clock is read in ICT whatever its offset
    assert to_close([frame("AUD", "2026-12-06")], NOW, None, {}, {}, after_days=5) == []
    assert len(to_close([frame("AUD", "2026-12-06")], NOW, None, {}, {}, after_days=1)) == 1


def test_the_newest_held_out_day_is_kept_and_an_older_one_is_not():
    audits = [frame("AUD", "2026-12-05"), frame("TRN", "2026-11-20")]
    assert ids(to_close(audits, NOW, "2026-12-05", {}, {})) == [("TRN-CAM-S01-A-20261120-09", "stale_frame")]


def test_frames_of_an_undecided_parallel_run_are_kept():
    cmp = frame("CMP", "2026-12-06", candidate_version="v2")
    audits = [frame("AUD", "2026-12-06"), frame("AUD", "2026-12-05"), cmp]
    kept = ids(to_close(audits, NOW, None, {"v2": "2026-12-05T22:00:00+07:00"}, {}))
    assert kept == [("AUD-CAM-S01-A-20261205-09", "stale_frame")]
    assert ("CMP-CAM-S01-A-20261206-09", "stale_frame") in ids(to_close([cmp], NOW, None, {}, {}))


def test_a_parallel_start_is_compared_as_a_time_not_as_text():
    # 2026-12-05T20:00Z is 03:00 on the 6th in ICT: later than a frame of 06T02:00+07:00, earlier than one of 06T04:00
    started = {"v2": "2026-12-05T20:00:00+00:00"}
    early, later = frame("AUD", "2026-12-06", hour="02"), frame("TRN", "2026-12-06", hour="04")
    assert ids(to_close([early, later], NOW, None, started, {})) == [("AUD-CAM-S01-A-20261206-02", "stale_frame")]


def test_a_parallel_run_with_no_readable_start_keeps_every_frame_it_could_cover():
    audits = [frame("AUD", "2026-12-01"), frame("CMP", "2026-12-01", candidate_version="v9")]
    assert to_close(audits, NOW, None, {"v2": ""}, {}) == []
    assert to_close(audits, NOW, None, {"v2": "not a time"}, {}) == []


def test_a_frame_without_a_readable_capture_time_is_never_closed():
    for bad in ("", "yesterday", None):
        assert to_close([{**frame("AUD", "2026-12-01"), "capture_timestamp": bad}], NOW, None, {}, {}) == []
    assert (
        to_close([{k: v for k, v in frame("TRN", "2026-12-01").items() if k != "capture_timestamp"}], NOW, None, {}, {})
        == []
    )


def test_a_review_frame_closes_three_days_after_its_runs_cutoff():
    rev = review_frame()
    cut = {rev["audit_id"]: "2026-12-07T21:00:00+07:00"}
    assert to_close([rev], NOW, None, {}, cut) == []
    assert ids(to_close([rev], NOW.replace(hour=21, minute=1), None, {}, cut)) == [(rev["audit_id"], "stale_review")]
    assert to_close([rev], NOW + timedelta(days=30), None, {}, {}) == []  # its run is not known
    picked = {**rev, "verdicts_json": json.dumps([{"box_id": 1, "verdict": "correct", "blind": True}])}
    assert to_close([picked], NOW + timedelta(days=30), None, {}, cut) == []


def test_a_review_frame_is_not_kept_by_a_held_out_day_or_a_parallel_run():
    rev = review_frame()
    cut = {rev["audit_id"]: "2026-12-01T21:00:00+07:00"}
    assert len(to_close([rev], NOW, "2026-12-05", {"v2": "2026-12-01T00:00:00+07:00"}, cut)) == 1


def test_a_review_frame_with_an_unreadable_cutoff_is_kept():
    rev = review_frame()
    assert to_close([rev], NOW + timedelta(days=30), None, {}, {rev["audit_id"]: "soon"}) == []


def test_other_prefixes_are_never_closed():
    audits = [frame(kind, "2026-12-01") for kind in ("CHK", "XYZ", "aud")]
    audits.append({**frame("AUD", "2026-12-01"), "audit_id": "CAM-S01-A-20261201-09"})
    assert to_close(audits, NOW, None, {}, {}) == []


def test_only_frames_of_the_given_camera_are_considered():
    mine, other = frame("AUD", "2026-12-01"), frame("AUD", "2026-12-01", hour="10")
    mine["camera_id"], other["camera_id"] = "CAM-S01-A", "CAM-S02-A"
    renamed = {**frame("TRN", "2026-12-01"), "audit_id": "TRN-CAM-S02-A-20261201-09", "camera_id": "CAM-S01-A"}
    assert ids(to_close([mine, other, renamed], NOW, None, {}, {}, camera="CAM-S01-A")) == [
        ("AUD-CAM-S01-A-20261201-09", "stale_frame")
    ]


def test_the_marks_hold_every_mark_the_agent_and_rejudge_tools_write():
    # writers: training/store_view/agent_answers.py (fill, merge, review) and training/store_view/rejudge.py
    written = (
        "fill_agent_answers_json",
        "fill_answered_at",
        "bbq_agent_answers_json",
        "agent_missed_json",
        "labeled_by_before_blind",
        "rejudge_requested_at",
    )
    assert set(written) <= set(MARKS)
    assert len(set(MARKS)) == len(MARKS)


@pytest.mark.parametrize("mark", MARKS)
def test_a_frame_with_any_mark_is_never_closed(mark):
    assert to_close([frame("AUD", "2026-12-01", **{mark: "x"})], NOW, None, {}, {}) == []
    assert to_close([frame("AUD", "2026-12-01", **{mark: None})], NOW, None, {}, {}) == []
    rev = review_frame(**{mark: "x"})
    assert to_close([rev], NOW, None, {}, {rev["audit_id"]: "2026-12-01T21:00:00+07:00"}) == []


def test_answered_skipped_or_half_answered_frames_are_never_closed():
    audits = [
        frame("AUD", "2026-12-01", status="done"),
        frame("AUD", "2026-12-01", hour="10", status="skipped"),
        frame("TRN", "2026-12-01", verdicts_json='[{"box_id":1,"verdict":"correct"}]'),
        frame("TRN", "2026-12-01", hour="10", missed_json='[{"sku_id":null,"x":1,"y":2}]'),
        {k: v for k, v in frame("TRN", "2026-12-01", hour="11").items() if k != "status"},
    ]
    assert to_close(audits, NOW, None, {}, {}) == []


def test_untouched_reads_empty_answers_in_every_form_the_table_gives():
    assert untouched(frame("AUD", "2026-12-01"))
    assert untouched({**frame("AUD", "2026-12-01"), "verdicts_json": "", "missed_json": None})
    assert untouched({k: v for k, v in frame("AUD", "2026-12-01").items() if not k.endswith("_json")})
    assert not untouched({**frame("AUD", "2026-12-01"), "verdicts_json": "[ ]x"})
    assert not untouched({**frame("AUD", "2026-12-01"), "status": "done"})


@pytest.mark.parametrize(
    ("verdicts", "expected"),
    [
        ([], True),
        ([{"box_id": 1, "verdict": "correct"}, {"box_id": 2, "verdict": "correct"}], True),
        ([{"box_id": 1, "verdict": "wrong_sku", "true_sku_id": "a"}], False),
        ([{"box_id": 1, "verdict": "correct", "blind": True}], False),
        ([{"box_id": 1, "verdict": "not_product"}], False),
        ([{"verdict": "correct"}], False),
        (["correct"], False),
        ({"box_id": 1, "verdict": "correct"}, False),
    ],
)
def test_untouched_review_allows_only_the_machines_prefilled_rights(verdicts, expected):
    assert untouched_review(review_frame(verdicts_json=json.dumps(verdicts))) is expected


def test_untouched_review_refuses_unreadable_answers_and_missed_points():
    assert not untouched_review(review_frame(verdicts_json="{not json"))
    assert not untouched_review(review_frame(missed_json='[{"sku_id":null,"x":1,"y":2}]'))
    assert not untouched_review(review_frame(status="done"))
    assert not untouched_review(review_frame(labeled_by="ann@example.com"))


def test_undecided_parallel_names_runs_still_waiting_for_their_label_free_result():
    versions = {
        "v2": {"status": "parallel", "parallel_started_at": "2026-12-05T22:00:00+07:00"},
        "v3": {
            "status": "parallel",
            "parallel_started_at": "2026-12-06T22:00:00+07:00",
            "label_free": {"passed": True},
        },
        "v4": {"status": "stopped", "parallel_started_at": "2026-12-04T22:00:00+07:00"},
        "v5": {"status": "live"},
        "v6": {"status": "parallel"},
    }
    got = undecided_parallel(versions)
    assert got["v2"] == "2026-12-05T22:00:00+07:00"
    assert set(got) == {"v2", "v6"}  # v6 has no start on record: it stays in, and keeps what it could cover


def test_review_cutoffs_take_the_latest_cutoff_of_a_frame_in_several_runs():
    runs = [
        _run("r1", ["REV-a", "REV-b"], "2026-12-01T21:00:00+07:00"),
        _run("r2", ["REV-b"], "2026-12-04T21:00:00+07:00"),
        _run("r3", ["REV-c"], None),
        _run("r4", ["REV-d"], "garbled"),
        _run("r5", ["REV-e"], "2026-12-02T14:00:00+00:00"),
    ]
    assert review_cutoffs(runs) == {
        "REV-a": "2026-12-01T21:00:00+07:00",
        "REV-b": "2026-12-04T21:00:00+07:00",
        "REV-e": "2026-12-02T14:00:00+00:00",
    }


def _run(run_id, review, cutoff):
    from ops.cycle_state import RunState

    return RunState(
        id=run_id,
        status="done",
        stage=2,
        created_at="2026-12-01T00:00:00+07:00",
        trigger="schedule",
        review_audits=review,
        cutoff=cutoff,
    )


# --- the settings -----------------------------------------------------------------------------------------------------


def test_the_settings_are_off_by_default_and_read_from_close_stale():
    assert close_settings({}) == CloseSettings(enabled=False, after_days=3, at="12:00")
    assert close_settings({"close_stale": {"enabled": True, "after_days": 5, "at": "07:30"}}) == CloseSettings(
        True, 5, "07:30"
    )
    assert close_settings({"close_stale": {"enabled": True}}).after_days == 3


@pytest.mark.parametrize(
    "block",
    [
        {"enabled": "false"},
        {"enabled": 1},
        {"after_days": 0},
        {"after_days": "3"},
        {"after_days": 2.5},
        {"after_days": True},
        {"at": "noon"},
        {"at": "25:00"},
        {"at": 1200},
        {"after": 3},
    ],
)
def test_a_setting_that_cannot_be_read_exactly_is_refused(block):
    with pytest.raises(ValueError):
        close_settings({"close_stale": block})


@pytest.mark.parametrize("block", [[1], "on", 5, True, False, []])
def test_a_close_stale_block_that_is_not_an_object_is_refused(block):
    with pytest.raises(ValueError, match="close_stale"):
        close_settings({"close_stale": block})
    assert close_settings({"close_stale": None}) == CloseSettings()  # a block written as null: the defaults


def test_close_due_once_a_day_from_its_hour():
    s = CloseSettings(enabled=True)
    assert not close_due(NOW.replace(hour=11, minute=59), None, s) and close_due(NOW, None, s)
    assert not close_due(NOW, "2026-12-10", s) and not close_due(NOW, None, CloseSettings())
    assert close_due(NOW, "2026-12-09", s) and close_due(NOW, "garbage", s)


# --- the write --------------------------------------------------------------------------------------------------------


def test_close_writes_who_when_and_why(tables):
    item = stored(tables.audits, frame("AUD", "2026-12-01"))
    assert close(tables.audits, item, "stale_frame", NOW) is True
    got = row_of(tables.audits, item)
    assert got["status"] == "skipped" and got["skip_reason"] == "other"
    assert got["closed_by"] == "milk-ops" and got["closed_at"] == NOW.isoformat(timespec="seconds")
    assert got["close_reason"] == "stale_frame" and got["skip_note"] == STALE_NOTE
    assert "labeled_by" not in got and got["verdicts_json"] == "[]" and got["camera_id"] == CAMERA


def test_a_review_frame_is_closed_with_its_own_note(tables):
    item = stored(tables.audits, review_frame())
    assert close(tables.audits, item, "stale_review", NOW) is True
    got = row_of(tables.audits, item)
    assert got["skip_note"] == REVIEW_NOTE and got["close_reason"] == "stale_review" and got["status"] == "skipped"
    assert got["verdicts_json"] == item["verdicts_json"]  # what was there is kept


def test_a_frame_answered_after_it_was_read_is_left_alone(tables):
    item = stored(tables.audits, frame("AUD", "2026-12-01"))
    read = row_of(tables.audits, item)
    tables.audits.update_item(  # a person saves between the read and the write
        Key={"store_id": item["store_id"], "audit_id": item["audit_id"]},
        UpdateExpression="SET verdicts_json = :v, #s = :d, labeled_by = :p",
        ExpressionAttributeNames={"#s": "status"},
        ExpressionAttributeValues={":v": '[{"box_id":1,"verdict":"correct"}]', ":d": "done", ":p": "ann@example.com"},
    )
    assert close(tables.audits, read, "stale_frame", NOW) is False
    got = row_of(tables.audits, item)
    assert got["status"] == "done" and got["labeled_by"] == "ann@example.com" and "closed_by" not in got


@pytest.mark.parametrize(
    ("name", "value"),
    [
        ("status", "skipped"),
        ("missed_json", '[{"sku_id":null,"x":1,"y":2}]'),
        ("agent_answers_json", "{}"),
        ("misses_checked", True),
        ("answer_key", True),
        ("bbq_answered_at", "2026-12-09T10:00:00+07:00"),
        ("labeled_by", "ann@example.com"),
    ],
)
def test_any_change_between_the_read_and_the_write_leaves_the_frame_alone(tables, name, value):
    item = stored(tables.audits, frame("TRN", "2026-12-01"))
    read = row_of(tables.audits, item)
    tables.audits.update_item(
        Key={"store_id": item["store_id"], "audit_id": item["audit_id"]},
        UpdateExpression="SET #n = :v",
        ExpressionAttributeNames={"#n": name},
        ExpressionAttributeValues={":v": value},
    )
    before = row_of(tables.audits, item)
    assert close(tables.audits, read, "stale_frame", NOW) is False
    assert row_of(tables.audits, item) == before


@pytest.mark.parametrize("mark", MARKS)
def test_any_mark_written_between_the_read_and_the_write_leaves_the_frame_alone(tables, mark):
    item = stored(tables.audits, frame("AUD", "2026-12-01"))
    read = row_of(tables.audits, item)
    assert untouched(read)
    tables.audits.update_item(
        Key={"store_id": item["store_id"], "audit_id": item["audit_id"]},
        UpdateExpression="SET #n = :v",
        ExpressionAttributeNames={"#n": mark},
        ExpressionAttributeValues={":v": "x"},
    )
    before = row_of(tables.audits, item)
    assert close(tables.audits, read, "stale_frame", NOW) is False
    assert row_of(tables.audits, item) == before


def test_an_untouched_frame_is_closed_by_the_write_that_checks_every_mark(tables):
    item = stored(tables.audits, frame("TRN", "2026-12-01"))
    assert close(tables.audits, row_of(tables.audits, item), "stale_frame", NOW) is True
    assert row_of(tables.audits, item)["status"] == "skipped"


def test_a_frame_read_without_answers_is_not_closed_once_they_appear(tables):
    item = stored(tables.audits, {k: v for k, v in frame("AUD", "2026-12-01").items() if not k.endswith("_json")})
    read = row_of(tables.audits, item)
    tables.audits.update_item(
        Key={"store_id": item["store_id"], "audit_id": item["audit_id"]},
        UpdateExpression="SET verdicts_json = :v",
        ExpressionAttributeValues={":v": '[{"box_id":1,"verdict":"correct"}]'},
    )
    assert close(tables.audits, read, "stale_frame", NOW) is False  # read as absent, no longer absent


def test_a_frame_without_answers_is_closed_when_it_still_has_none(tables):
    item = stored(tables.audits, {k: v for k, v in frame("AUD", "2026-12-01").items() if not k.endswith("_json")})
    assert close(tables.audits, row_of(tables.audits, item), "stale_frame", NOW) is True
    assert row_of(tables.audits, item)["status"] == "skipped"


def test_a_frame_that_is_gone_is_not_closed_and_not_made_up(tables):
    item = frame("AUD", "2026-12-01")
    assert close(tables.audits, item, "stale_frame", NOW) is False
    assert row_of(tables.audits, item) is None


# --- the dry run and the command line ---------------------------------------------------------------------------------


@pytest.fixture
def cli(tmp_path, tables):
    """The tables the command line names for --env test, a root with the held-out days and one run with a cut-off."""
    from ops.cycle_state import Layout, write_run

    audits = _table("milk-backend-test-audits", "store_id", "audit_id")
    versions = _table("milk-backend-test-model-versions", "camera_id", "version_id")
    old = stored(audits, frame("AUD", "2026-12-01"))
    stored(audits, frame("TRN", "2026-12-01", hour="10"))
    stored(audits, frame("AUD", "2026-12-09"))  # recent
    kept = stored(audits, frame("AUD", "2026-12-02"))  # the held-out day
    stored(audits, frame("AUD", "2026-11-20"), camera="CAM-S99-Z")  # another camera's
    rev = stored(audits, review_frame())
    layout = Layout(tmp_path, CAMERA)
    layout.holdout_file.parent.mkdir(parents=True)
    layout.holdout_file.write_text(
        json.dumps(
            [{"day": "2026-11-28", "start": "x", "drawn_at": "x"}, {"day": "2026-12-02", "start": "x", "drawn_at": "x"}]
        ),
        encoding="utf-8",
    )
    write_run(layout, _run("train-1", [rev["audit_id"]], "2026-12-06T21:00:00+07:00"))
    return SimpleNamespace(audits=audits, versions=versions, old=old, kept=kept, rev=rev, root=str(tmp_path))


def argv(c, *extra):
    return ["--root", c.root, "--camera", CAMERA, "--env", "test", "--region", REGION, *extra]


def test_dry_run_lists_and_writes_nothing(cli, capsys):
    before = scan_audits(cli.audits, CAMERA)
    assert main(argv(cli, "--now", "2026-12-10T12:00:00+07:00")) == 0
    out = capsys.readouterr().out
    assert cli.old["audit_id"] in out and "stale_frame" in out and cli.rev["audit_id"] in out
    assert cli.kept["audit_id"] not in out and "20261209" not in out and "S99" not in out
    assert "dry run: nothing written (use --apply)" in out
    assert "AUD: 1" in out and "TRN: 1" in out and "REV: 1" in out
    assert scan_audits(cli.audits, CAMERA) == before
    assert row_of(cli.audits, cli.old)["status"] == "pending"


def test_apply_closes_what_the_dry_run_listed(cli, capsys):
    assert main(argv(cli, "--now", "2026-12-10T12:00:00+07:00", "--apply")) == 0
    out = capsys.readouterr().out
    assert "dry run" not in out
    assert row_of(cli.audits, cli.old)["closed_by"] == "milk-ops"
    assert row_of(cli.audits, cli.rev)["close_reason"] == "stale_review"
    assert row_of(cli.audits, cli.kept)["status"] == "pending"
    other = cli.audits.scan()["Items"]
    assert sorted(i["audit_id"] for i in other if i["status"] == "pending") == sorted(
        [cli.kept["audit_id"], "AUD-CAM-S01-A-20261209-09", "AUD-CAM-S01-A-20261120-09"]
    )


def camera_config(c, close_stale):
    from ops.cycle_state import Layout

    path = Layout(Path(c.root), CAMERA).camera_config
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"camera": CAMERA, "training": {"close_stale": close_stale}}), encoding="utf-8")


@pytest.mark.parametrize("block", [{"after_days": 0}, {"enabled": "false"}, {"after": 3}, "on", [1]])
def test_apply_with_a_close_stale_block_that_does_not_read_is_an_error_and_writes_nothing(cli, capsys, block):
    camera_config(cli, block)
    before = scan_audits(cli.audits, CAMERA)
    assert main(argv(cli, "--now", "2026-12-10T12:00:00+07:00", "--apply")) != 0
    said = capsys.readouterr()
    assert "close_stale" in said.err and "nothing written" in said.err
    assert scan_audits(cli.audits, CAMERA) == before


def test_the_dry_run_with_a_close_stale_block_that_does_not_read_lists_with_the_defaults_and_says_so(cli, capsys):
    camera_config(cli, {"after_days": 0})
    assert main(argv(cli, "--now", "2026-12-10T12:00:00+07:00")) == 0
    out = capsys.readouterr().out
    said = [line for line in out.splitlines() if "close_stale" in line]
    assert len(said) == 1 and "after_days" in said[0] and "defaults" in said[0]
    assert cli.old["audit_id"] in out and "AUD: 1" in out  # listed after the default 3 days
    assert "dry run: nothing written (use --apply)" in out


def test_apply_with_a_close_stale_block_that_reads_uses_its_days(cli, capsys):
    camera_config(cli, {"enabled": False, "after_days": 30, "at": "12:00"})
    assert main(argv(cli, "--now", "2026-12-10T12:00:00+07:00", "--apply")) == 0
    assert "close_stale" not in capsys.readouterr().out
    assert row_of(cli.audits, cli.old)["status"] == "pending"  # 9 days old: within 30


def test_a_parallel_release_row_keeps_its_frames_in_the_dry_run(cli, capsys):
    cli.versions.put_item(
        Item={
            "camera_id": CAMERA,
            "version_id": "v2",
            "status": "parallel",
            "parallel_started_at": "2026-11-30T22:00:00+07:00",
        }
    )
    main(argv(cli, "--now", "2026-12-10T12:00:00+07:00"))
    out = capsys.readouterr().out
    assert cli.old["audit_id"] not in out  # captured 12-01 09:00, after the start
    assert cli.rev["audit_id"] in out  # a review frame is not held by a parallel run


# --- the job runner's turn --------------------------------------------------------------------------------------------

AT_NOON = datetime(2026, 12, 10, 12, 1, tzinfo=ICT)


def close_stale_on(w, **block):
    config = json.loads(w.layout.camera_config.read_text(encoding="utf-8"))
    config["training"] = {
        **TRAINING,
        "enabled": False,
        "close_stale": {"enabled": True, "after_days": 3, "at": "12:00", **block},
    }
    w.layout.camera_config.write_text(json.dumps(config), encoding="utf-8")


class Scans:
    """The audits table the runner scans: counts the scans and can be made to fail."""

    def __init__(self, table):
        self.table, self.count, self.fail = table, 0, False

    def scan(self, **kwargs):
        self.count += 1
        if self.fail:
            raise RuntimeError("the audits table is away")
        return self.table.scan(**kwargs)

    def update_item(self, **kwargs):
        return self.table.update_item(**kwargs)


def ready(w, **block):
    close_stale_on(w, **block)
    settle(w)
    spy = Scans(w.tables.audits)
    w.runner._audits_reader = lambda: scan_audits(w.tables.audits, CAMERA)
    w.runner._audits_table = spy
    return spy


def closed_file(w):
    path = w.layout.training / "close_frames.json"
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else None


def test_milk_ops_closes_stale_frames_once_a_day_from_12_00(world):
    w = world
    scans = ready(w)
    old = stored(w.tables.audits, frame("AUD", "2026-12-01"))
    w.clock.now = AT_NOON.replace(hour=11, minute=59)
    w.runner.tick()
    assert row_of(w.tables.audits, old)["status"] == "pending" and scans.count == 0 and closed_file(w) is None
    w.clock.now = AT_NOON
    w.runner.tick()
    assert row_of(w.tables.audits, old)["status"] == "skipped"
    done = closed_file(w)
    assert done["day"] == "2026-12-10" and done["at"] == "2026-12-10T12:01:00+07:00"
    assert done["closed"] == [old["audit_id"]] and done["left"] == []
    newer = stored(w.tables.audits, frame("TRN", "2026-12-02"))
    w.clock.advance(hours=3)
    w.runner.tick()
    assert row_of(w.tables.audits, newer)["status"] == "pending" and scans.count == 1  # once that day
    w.clock.advance(days=1)
    w.runner.tick()
    assert row_of(w.tables.audits, newer)["status"] == "skipped" and closed_file(w)["day"] == "2026-12-11"


def test_a_close_turn_that_ran_but_closed_nothing_is_not_repeated_that_day(world):
    w = world
    scans = ready(w)
    w.clock.now = AT_NOON
    w.runner.tick()
    assert closed_file(w)["closed"] == [] and scans.count == 1
    late = stored(w.tables.audits, frame("AUD", "2026-12-01"))
    w.clock.advance(hours=2)
    w.runner.tick()
    assert scans.count == 1 and row_of(w.tables.audits, late)["status"] == "pending"


def test_the_close_turn_reads_the_audits_fresh_not_the_copy_the_facts_hold(world):
    w = world
    scans = ready(w)
    w.clock.now = AT_NOON
    held = []
    w.runner._audits_reader = lambda: held  # what the facts would see: an old, empty copy
    stored(w.tables.audits, frame("AUD", "2026-12-01"))
    w.runner.tick()
    assert scans.count == 1 and len(closed_file(w)["closed"]) == 1


def test_a_frame_saved_between_the_scan_and_the_write_is_left_and_named(world):
    w = world
    scans = ready(w)
    a = stored(w.tables.audits, frame("AUD", "2026-12-01"))
    b = stored(w.tables.audits, frame("TRN", "2026-12-01"))
    real_scan = scans.scan

    def scan_then_a_person_saves_one(**kwargs):
        page = real_scan(**kwargs)
        w.tables.audits.update_item(
            Key={"store_id": b["store_id"], "audit_id": b["audit_id"]},
            UpdateExpression="SET #s = :d, labeled_by = :p",
            ExpressionAttributeNames={"#s": "status"},
            ExpressionAttributeValues={":d": "done", ":p": "ann@example.com"},
        )
        return page

    scans.scan = scan_then_a_person_saves_one
    w.clock.now = AT_NOON
    w.runner.tick()
    assert row_of(w.tables.audits, a)["status"] == "skipped"
    assert row_of(w.tables.audits, b)["status"] == "done" and "closed_by" not in row_of(w.tables.audits, b)
    done = closed_file(w)
    assert done["closed"] == [a["audit_id"]] and done["left"] == [b["audit_id"]]
    w.clock.advance(hours=1)
    w.runner.tick()
    assert scans.count == 1  # it ran: not repeated that day


def test_the_close_turn_is_off_unless_the_camera_config_turns_it_on(world):
    w = world
    scans = ready(w)
    config = json.loads(w.layout.camera_config.read_text(encoding="utf-8"))
    config["training"]["close_stale"] = {"enabled": False, "after_days": 3, "at": "12:00"}
    w.layout.camera_config.write_text(json.dumps(config), encoding="utf-8")
    old = stored(w.tables.audits, frame("AUD", "2026-12-01"))
    w.clock.now = AT_NOON
    w.runner.tick()
    assert scans.count == 0 and row_of(w.tables.audits, old)["status"] == "pending" and closed_file(w) is None


def test_a_runner_without_an_audits_table_closes_nothing(world):
    w = world
    close_stale_on(w)
    settle(w)
    old = stored(w.tables.audits, frame("AUD", "2026-12-01"))
    w.clock.now = AT_NOON
    w.runner.tick()
    assert row_of(w.tables.audits, old)["status"] == "pending" and closed_file(w) is None


def test_the_runner_closes_only_frames_of_its_own_camera_and_known_prefixes(world):
    w = world
    ready(w)
    mine = stored(w.tables.audits, frame("AUD", "2026-12-01"))
    theirs = stored(w.tables.audits, frame("AUD", "2026-12-01", hour="10"), camera="CAM-S02-A")
    check = stored(w.tables.audits, frame("CHK", "2026-12-01"))
    w.clock.now = AT_NOON
    w.runner.tick()
    assert row_of(w.tables.audits, mine)["status"] == "skipped"
    assert (
        row_of(w.tables.audits, theirs)["status"] == "pending" and row_of(w.tables.audits, check)["status"] == "pending"
    )


def test_the_runner_keeps_the_held_out_day_and_the_frames_of_a_parallel_run(world):
    w = world
    ready(w)
    w.layout.holdout_file.write_text(
        json.dumps([{"day": "2026-12-02", "start": "2026-12-01", "drawn_at": "2026-12-01T01:00:00+07:00"}]),
        encoding="utf-8",
    )
    kept = stored(w.tables.audits, frame("AUD", "2026-12-02"))
    cmp = stored(w.tables.audits, frame("CMP", "2026-12-01", candidate_version="v2"))
    gone = stored(w.tables.audits, frame("TRN", "2026-12-01"))
    w.tables.versions.put_item(
        Item={
            "camera_id": CAMERA,
            "version_id": "v2",
            "status": "parallel",
            "kind": "detector",
            "parallel_started_at": "2026-12-01T22:00:00+07:00",
        }
    )
    w.clock.now = AT_NOON
    w.runner.tick()
    states = {a["audit_id"]: row_of(w.tables.audits, a)["status"] for a in (kept, cmp, gone)}
    assert states == {kept["audit_id"]: "pending", cmp["audit_id"]: "pending", gone["audit_id"]: "skipped"}


def test_the_runner_closes_a_review_frame_past_its_runs_cutoff(world):
    w = world
    ready(w)
    rev = stored(w.tables.audits, review_frame())
    a_run(
        w, id="train-20261201-2200", status="done", review_audits=[rev["audit_id"]], cutoff="2026-12-06T21:00:00+07:00"
    )
    w.clock.now = AT_NOON
    w.runner.tick()
    assert row_of(w.tables.audits, rev)["close_reason"] == "stale_review"


def test_a_close_turn_that_raises_is_logged_never_stops_the_loop_and_waits_an_hour(world, caplog):
    w = world
    scans = ready(w)
    old = stored(w.tables.audits, frame("AUD", "2026-12-01"))
    turns = []
    real = w.runner._cycle_turn
    w.runner._cycle_turn = lambda *a, **k: turns.append(1) or real(*a, **k)
    scans.fail = True
    w.clock.now = AT_NOON
    with caplog.at_level(logging.ERROR, logger="ops.runner"):
        w.runner.tick()  # does not raise
    assert scans.count == 1 and turns == [1] and any("close" in r.getMessage().lower() for r in caplog.records)
    assert closed_file(w) is None
    w.clock.advance(minutes=30)
    w.runner.tick()
    assert scans.count == 1 and turns == [1, 1]  # the slow loop still has its turn every time
    scans.fail = False
    w.clock.advance(minutes=31)
    w.runner.tick()
    assert scans.count == 2 and row_of(w.tables.audits, old)["status"] == "skipped"
    assert closed_file(w)["closed"] == [old["audit_id"]]


def test_a_bad_close_setting_is_logged_and_closes_nothing(world, caplog):
    w = world
    scans = ready(w, after_days=0)
    old = stored(w.tables.audits, frame("AUD", "2026-12-01"))
    w.clock.now = AT_NOON
    with caplog.at_level(logging.ERROR, logger="ops.runner"):
        w.runner.tick()
    assert scans.count == 0 and row_of(w.tables.audits, old)["status"] == "pending" and caplog.records


def test_a_close_that_fails_midway_closes_the_rest_next_time_and_never_a_touched_one(world):
    w = world
    scans = ready(w)
    a = stored(w.tables.audits, frame("AUD", "2026-12-01"))
    b = stored(w.tables.audits, frame("AUD", "2026-12-01", hour="10"))
    real = scans.update_item
    calls = []

    def flaky(**kwargs):
        calls.append(1)
        if len(calls) == 2:
            raise RuntimeError("throttled")
        return real(**kwargs)

    scans.update_item = flaky
    w.clock.now = AT_NOON
    w.runner.tick()
    assert [row_of(w.tables.audits, x)["status"] for x in (a, b)] == ["skipped", "pending"]
    assert closed_file(w) is None
    scans.update_item = real
    w.clock.advance(minutes=61)
    w.runner.tick()
    assert [row_of(w.tables.audits, x)["status"] for x in (a, b)] == ["skipped", "skipped"]
    assert closed_file(w)["closed"] == [b["audit_id"]]


def test_main_gives_the_runner_its_audits_table():
    import inspect

    import ops.runner as runner_module

    assert "audits_table=audits," in inspect.getsource(runner_module.main)


def test_camera_config_has_closing_off():
    from pathlib import Path

    path = Path(__file__).resolve().parent.parent / "training/store_view/cameras/CAM-S01-A.json"
    training = json.loads(path.read_text(encoding="utf-8"))["training"]
    assert training["close_stale"] == {"enabled": False, "after_days": 3, "at": "12:00"}
    assert close_settings(training) == CloseSettings()
