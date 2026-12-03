"""Keeping applied to the audits table: a camera's day in order, a frame with nothing to ask closed, the walk."""

import base64
import copy
import importlib.util
import json
import sys
from pathlib import Path

import boto3
import pytest
from moto import mock_aws

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

import audit_scoring
import blind_labels
import keep
import keep_store

from ops import close_frames

REGION = "ap-southeast-1"
STORE, CAM, DAY = "DEMO-S01", "CAM-S01-A", "2026-12-03"
RULE, NOW = "B", "2026-12-03T09:30:00+07:00"
CAT = {"hot160", "original145", "cheese145"}
NONE = blind_labels.NONE
_SLIDE = ("cheese145", "hot160", "original145")
SLIDE = blind_labels.LookAlikes(groups=dict.fromkeys(_SLIDE, _SLIDE), rank={label: i for i, label in enumerate(_SLIDE)})


def _look(*hot):  # a unit vector with weight on the given bins, as text
    v = [0.0] * 144
    for i in hot:
        v[i] = 1.0
    n = sum(x * x for x in v) ** 0.5
    return base64.b64encode(bytes(round(x / n * 255) for x in v)).decode()


A, B = _look(1, 2, 3), _look(100, 101)


def _box(i, xywh, look=A, sku="hot160"):
    return {"box_id": i, "sku_id": sku, "conf": 0.9, "box": list(xywh), **({"look": look} if look else {})}


P1, P2, P3 = (100, 100, 40, 60), (300, 100, 40, 60), (500, 100, 40, 60)
TWO = [_box(1, P1, A), _box(2, P2, B)]
NEW = [*TWO, _box(3, P3, A)]  # a can at a place nobody answered that day
PERSON = [{"box_id": 1, "verdict": "wrong_sku", "true_sku_id": "original145"}, {"box_id": 2, "verdict": "correct"}]
MARK = {"sku_id": "hot160", "x": 900, "y": 50}


@pytest.fixture
def table(monkeypatch):
    for key in ("AWS_ACCESS_KEY_ID", "AWS_SECRET_ACCESS_KEY", "AWS_SESSION_TOKEN"):
        monkeypatch.setenv(key, "testing")
    monkeypatch.setenv("AWS_DEFAULT_REGION", REGION)
    monkeypatch.delenv("AWS_PROFILE", raising=False)
    with mock_aws():
        yield boto3.resource("dynamodb", region_name=REGION).create_table(
            TableName="test-audits",
            BillingMode="PAY_PER_REQUEST",
            KeySchema=[
                {"AttributeName": "store_id", "KeyType": "HASH"},
                {"AttributeName": "audit_id", "KeyType": "RANGE"},
            ],
            AttributeDefinitions=[
                {"AttributeName": "store_id", "AttributeType": "S"},
                {"AttributeName": "audit_id", "AttributeType": "S"},
            ],
        )


def _id(kind, hhmm, camera=CAM):
    """The id of the hourly frame of that kind (AUD, TRN) taken at hh:mm on DAY."""
    return f"{kind}-{camera}-{DAY.replace('-', '')}-{hhmm[:2]}"


def put(table, audit_id, hhmm, boxes=TWO, verdicts=(), *, status="pending", missed=(), camera=CAM, day=DAY, **fields):
    """Writes one frame's row (ai_boxes_json, verdicts_json, missed_json as text) taken at hh:mm; returns its id."""
    row = {
        "store_id": STORE,
        "audit_id": audit_id,
        "camera_id": camera,
        "capture_timestamp": f"{day}T{hhmm}:00+07:00",
        "status": status,
        "display_visible": True,
        "ai_boxes_json": json.dumps(list(boxes)),
        "verdicts_json": json.dumps(list(verdicts)),
        "missed_json": json.dumps(list(missed)),
        **fields,
    }
    table.put_item(Item=row)
    return audit_id


def _done(table, audit_id, hhmm, boxes=TWO, verdicts=PERSON, **fields):
    """A frame a person labelled, as the label routes store it."""
    who = {"labeled_by": "ann@x", "labeled_at": f"{DAY}T{hhmm}:30+07:00", "label_rule": RULE, "misses_checked": True}
    return put(table, audit_id, hhmm, boxes, verdicts, status="done", **{**who, **fields})


def _person_saves(table, audit_id, verdicts, who="bob@x"):
    """A person's save of the row, as the label routes write it."""
    table.update_item(
        Key={"store_id": STORE, "audit_id": audit_id},
        UpdateExpression="SET #s = :s, verdicts_json = :v, labeled_by = :b, labeled_at = :a, misses_checked = :m",
        ExpressionAttributeNames={"#s": "status"},
        ExpressionAttributeValues={
            ":s": "done",
            ":v": json.dumps(verdicts, separators=(",", ":")),
            ":b": who,
            ":a": "2026-12-03T09:29:00+07:00",
            ":m": True,
        },
    )


def row(table, audit_id):
    return table.get_item(Key={"store_id": STORE, "audit_id": audit_id})["Item"]


def _verdicts(table, audit_id):
    return json.loads(row(table, audit_id)["verdicts_json"])


def _frames(table, camera=CAM):
    return keep_store.day_frames(table, STORE, camera, DAY)


def _walk(table, look=NONE, camera=CAM):
    return keep_store.advance_day(table, _frames(table, camera), CAT, look, RULE, NOW, lost_on=True)


def _in(frames, audit_id):
    return next(f for f in frames if f["audit_id"] == audit_id)


def _handler():
    """The API Lambda's module, for what PUT /label/frames stores (keep_store must not import it)."""
    spec = importlib.util.spec_from_file_location("keep_store_api_handler", ROOT / "backend" / "api" / "handler.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_the_walk_closes_frames_with_nothing_new_and_stops_at_the_first_that_needs_a_person(table):
    person = _done(table, _id("TRN", "06:20"), "06:20", missed=[MARK])
    kept = put(table, _id("AUD", "06:40"), "06:40")
    new = put(table, _id("TRN", "07:10"), "07:10", NEW)
    after = put(table, _id("AUD", "07:25"), "07:25")
    frames = _frames(table)
    assert keep_store.advance_day(table, frames, CAT, NONE, RULE, NOW, lost_on=True) == [kept]

    closed = row(table, kept)
    assert closed["status"] == "done" and closed["labeled_by"] == keep.KEPT_BY == "keep"
    assert closed["keep_closed"] is True and closed["labeled_at"] == NOW and closed["label_rule"] == RULE
    assert "misses_checked" not in closed
    verdicts = json.loads(closed["verdicts_json"])
    assert verdicts == [
        {"box_id": 1, "verdict": "wrong_sku", "true_sku_id": "original145", "kept_from": f"{person}#1"},
        {"box_id": 2, "verdict": "correct", "kept_from": f"{person}#2"},
    ]
    assert all(v["kept_from"] for v in verdicts)
    assert closed["verdicts_json"] == json.dumps(verdicts, separators=(",", ":"))  # written compactly
    assert json.loads(closed["missed_json"]) == [{**MARK, "kept_from": person}]
    # the frame with a new can waits for a person, and the one after it waits behind it
    for audit_id in (new, after):
        assert row(table, audit_id)["status"] == "pending" and row(table, audit_id)["verdicts_json"] == "[]"
    assert keep_store.plan_for(frames, after, CAT, RULE, lost_on=True) is None
    # the caller's list follows the table
    mine = _in(frames, kept)
    assert (mine["status"], mine["labeled_by"], mine["keep_closed"]) == ("done", "keep", True)
    assert mine["verdicts"] == verdicts and mine["verdicts_json"] == closed["verdicts_json"]
    assert mine["missed"] == [{**MARK, "kept_from": person}]
    # walking again changes nothing
    assert _walk(table) == []


def test_a_skipped_frame_lets_the_walk_continue(table):
    person = _done(table, _id("TRN", "06:20"), "06:20")
    # skipped with a product answered where the later frames have no box: had it been taken as the previous frame,
    # that can would be a lost spot and the walk would stop
    odd = [*PERSON, {"box_id": 3, "verdict": "wrong_sku", "true_sku_id": "original145"}]
    skipped = put(table, _id("AUD", "06:40"), "06:40", NEW, odd, status="skipped", skip_reason="blurry")
    later = put(table, _id("TRN", "07:10"), "07:10")
    last = put(table, _id("AUD", "07:40"), "07:40")
    before = row(table, skipped)
    assert _walk(table) == [later, last]
    assert row(table, skipped) == before
    assert [v["kept_from"] for v in _verdicts(table, last)] == [f"{person}#1", f"{person}#2"]


def test_a_frame_with_no_box_and_a_frame_with_the_display_out_of_view_are_never_closed(table):  # Review Focus 4
    for camera, odd in (("CAM-S01-A", {"boxes": []}), ("CAM-S01-B", {"display_visible": False})):
        _done(table, _id("TRN", "06:20", camera), "06:20", camera=camera)
        stuck = put(table, _id("AUD", "06:40", camera), "06:40", camera=camera, **odd)
        after = put(table, _id("TRN", "07:10", camera), "07:10", camera=camera)
        frames = _frames(table, camera)
        assert keep_store.advance_day(table, frames, CAT, NONE, RULE, NOW, lost_on=True) == []
        for audit_id in (stuck, after):
            assert row(table, audit_id)["status"] == "pending" and "labeled_by" not in row(table, audit_id)
        # handed in directly, it is not closed either; the frame out of view would otherwise have nothing to ask
        plan = keep_store.plan_for(frames, stuck, CAT, RULE, lost_on=True)
        assert keep.nothing_to_ask(plan) is ("display_visible" in odd)
        assert keep_store.close_frame(table, _in(frames, stuck), plan, NONE, RULE, NOW) is False
        assert row(table, stuck)["status"] == "pending"


def test_a_frame_is_not_planned_while_an_earlier_one_waits(table):
    done = _done(table, _id("TRN", "05:20"), "05:20")
    first = put(table, _id("TRN", "06:20"), "06:20", NEW)
    second = put(table, _id("AUD", "06:40"), "06:40")
    frames = _frames(table)
    assert keep_store.plan_for(frames, second, CAT, RULE, lost_on=True) is None
    plan = keep_store.plan_for(frames, first, CAT, RULE, lost_on=True)
    assert [(b.state, b.reason) for b in plan.boxes] == [("kept", None), ("kept", None), ("ask", "new")]
    # nor a frame that is labelled already, one that is not of the day, or one labelled under another rule
    assert keep_store.plan_for(frames, done, CAT, RULE, lost_on=True) is None
    assert keep_store.plan_for(frames, "AUD-NOPE", CAT, RULE, lost_on=True) is None
    older = [{**f, "label_rule": "A"} if f["audit_id"] == first else f for f in frames]
    assert keep_store.plan_for(older, first, CAT, RULE, lost_on=True) is None
    assert _walk(table) == [] and row(table, second)["status"] == "pending"


def test_review_frames_give_but_never_receive(table):
    review = _done(table, f"REV-{CAM}-seg-20261203-001", "06:20", purpose="review")
    waiting_review = put(table, f"REV-{CAM}-seg-20261203-002", "06:22", purpose="review")
    compared = _done(
        table,
        f"CMP-{CAM}-20261203-1",
        "06:25",
        verdicts=[{"box_id": 2, "verdict": "wrong_sku", "true_sku_id": "cheese145"}],
    )
    waiting_compare = put(table, f"CMP-{CAM}-20261203-2", "06:30", candidate_version="v4")
    hourly = put(table, _id("AUD", "06:40"), "06:40")
    frames = _frames(table)
    assert [f["audit_id"] for f in frames] == [review, waiting_review, compared, waiting_compare, hourly]
    # a review or comparison frame still waiting does not hold the hourly frames back
    assert _walk(table) == [hourly]
    assert _verdicts(table, hourly) == [
        {"box_id": 1, "verdict": "wrong_sku", "true_sku_id": "original145", "kept_from": f"{review}#1"},
        {"box_id": 2, "verdict": "wrong_sku", "true_sku_id": "cheese145", "kept_from": f"{compared}#2"},
    ]
    for audit_id in (waiting_review, waiting_compare):
        assert keep_store.plan_for(frames, audit_id, CAT, RULE, lost_on=True) is None
        assert not keep_store.is_hourly(_in(frames, audit_id))
        assert row(table, audit_id)["status"] == "pending" and "labeled_by" not in row(table, audit_id)


def test_the_fifth_frame_in_a_row_is_left_for_a_person(table):
    assert keep.HOLD_EVERY == 5
    person = _done(table, _id("TRN", "06:20"), "06:20")
    times = (("AUD", "06:40"), ("TRN", "07:10"), ("AUD", "07:40"), ("TRN", "08:10"), ("AUD", "08:40"))
    ids = [put(table, _id(kind, hhmm), hhmm) for kind, hhmm in times]
    assert _walk(table) == ids[:4]
    # a kept answer passes on where a person gave it, through every frame the system closed
    assert [v["kept_from"] for v in _verdicts(table, ids[3])] == [f"{person}#1", f"{person}#2"]
    held = keep_store.plan_for(_frames(table), ids[4], CAT, RULE, lost_on=True)
    assert held.held and held.check in (1, 2) and not keep.nothing_to_ask(held)
    assert row(table, ids[4])["status"] == "pending"
    # once a person has answered it, the run starts again
    _person_saves(table, ids[4], PERSON)
    following = put(table, _id("TRN", "09:10"), "09:10")
    assert _walk(table) == [following]


def test_a_skipped_frame_ends_a_run_of_closed_frames(table):
    _done(table, _id("TRN", "06:20"), "06:20")
    ids = [put(table, _id(kind, hhmm), hhmm) for kind, hhmm in (("AUD", "06:40"), ("TRN", "07:10"), ("AUD", "07:40"))]
    ids.append(put(table, _id("TRN", "08:10"), "08:10"))
    put(table, _id("AUD", "08:40"), "08:40", status="skipped", skip_reason="blurry")
    last = put(table, _id("TRN", "09:10"), "09:10")
    assert _walk(table) == [*ids, last]  # four closed, a skipped one, then the run counts from nothing


def test_a_close_that_lost_the_race_changes_nothing(table):  # Review Focus 2
    _done(table, _id("TRN", "06:20"), "06:20")
    raced = put(table, _id("AUD", "06:40"), "06:40")
    frames = _frames(table)  # read before the person saves
    plan = keep_store.plan_for(frames, raced, CAT, RULE, lost_on=True)
    assert keep.nothing_to_ask(plan)
    _person_saves(table, raced, [{"box_id": 1, "verdict": "correct"}, {"box_id": 2, "verdict": "out_of_scope"}])
    saved = row(table, raced)
    assert keep_store.close_frame(table, _in(frames, raced), plan, NONE, RULE, NOW) is False
    assert row(table, raced) == saved
    assert saved["labeled_by"] == "bob@x" and "keep_closed" not in saved
    assert _in(frames, raced)["status"] == "pending" and "keep_closed" not in _in(frames, raced)
    assert keep_store.advance_day(table, frames, CAT, NONE, RULE, NOW, lost_on=True) == []
    assert row(table, raced) == saved
    # a row still waiting whose answers changed after it was read is not written over either
    waiting = put(table, _id("TRN", "07:10"), "07:10")
    frames = _frames(table)
    plan = keep_store.plan_for(frames, waiting, CAT, RULE, lost_on=True)
    assert keep.nothing_to_ask(plan)
    table.update_item(
        Key={"store_id": STORE, "audit_id": waiting},
        UpdateExpression="SET verdicts_json = :v",
        ExpressionAttributeValues={":v": '[{"box_id":1,"verdict":"correct"}]'},
    )
    changed = row(table, waiting)
    assert keep_store.close_frame(table, _in(frames, waiting), plan, NONE, RULE, NOW) is False
    assert row(table, waiting) == changed
    # nor one skipped after it was read, its answers still the text that was read
    other = "CAM-S01-B"
    _done(table, _id("TRN", "06:20", other), "06:20", camera=other)
    gone = put(table, _id("AUD", "06:40", other), "06:40", camera=other)
    frames = _frames(table, other)
    plan = keep_store.plan_for(frames, gone, CAT, RULE, lost_on=True)
    assert keep.nothing_to_ask(plan)
    table.update_item(
        Key={"store_id": STORE, "audit_id": gone},
        UpdateExpression="SET #s = :s, skip_reason = :r",
        ExpressionAttributeNames={"#s": "status"},
        ExpressionAttributeValues={":s": "skipped", ":r": "blurry"},
    )
    skipped = row(table, gone)
    assert skipped["verdicts_json"] == _in(frames, gone)["verdicts_json"] == "[]"
    assert keep_store.close_frame(table, _in(frames, gone), plan, NONE, RULE, NOW) is False
    assert row(table, gone) == skipped


def _hand_plan(frames, audit_id):
    """The plan keep.plan_frame gives a frame from the done frames before it, built by hand (plan_for gives none)."""
    i = next(i for i, f in enumerate(frames) if f["audit_id"] == audit_id)
    done = [f for f in frames[:i] if f["status"] == "done"]
    return keep.plan_frame(frames[i], [u for f in done for u in keep.units_of(f)], done[-1] if done else None, CAT)


def _holds_something(table, **stored):
    """A pending hourly frame with everything keepable whose row already holds `stored` (verdicts, missed), and one
    after it: no plan, neither is closed, the first row stays as it was, and the walk stops there (R21, R22)."""
    _done(table, _id("TRN", "06:20"), "06:20")
    holding = put(table, _id("AUD", "06:40"), "06:40", **stored)
    after = put(table, _id("TRN", "07:10"), "07:10")
    frames = _frames(table)
    assert keep_store.plan_for(frames, holding, CAT, RULE, lost_on=True) is None  # a person answers every box
    plan = _hand_plan(frames, holding)
    assert keep.nothing_to_ask(plan)
    before = row(table, holding)
    assert keep_store.close_frame(table, _in(frames, holding), plan, NONE, RULE, NOW) is False
    assert row(table, holding) == before
    assert keep_store.advance_day(table, frames, CAT, NONE, RULE, NOW, lost_on=True) == []
    assert row(table, holding) == before
    assert row(table, after)["status"] == "pending" and "labeled_by" not in row(table, after)


def test_a_pending_frame_that_already_holds_answers_is_not_closed(table):  # R21
    _holds_something(table, verdicts=[{"box_id": 1, "verdict": "correct"}])


def test_a_pending_frame_that_already_holds_a_missed_mark_is_not_closed(table):  # R21
    _holds_something(table, missed=[MARK])


def test_a_reopened_frame_a_person_already_labelled_is_never_closed(table):  # R22
    _done(table, _id("AUD", "06:20"), "06:20")
    # as rejudge.apply leaves a person's frame whose every answer it dropped: pending again, answers "[]", missed "[]"
    reopened = put(
        table,
        _id("TRN", "06:40"),
        "06:40",
        labeled_by="ann@x",
        labeled_at="2026-12-03T06:45:00+07:00",
        misses_checked=True,
        rejudge_requested_at="2026-12-03T09:00:00+07:00",
        verdicts_before_blind_json=json.dumps(PERSON),
    )
    after = put(table, _id("AUD", "07:10"), "07:10")
    frames = _frames(table)
    assert keep_store.plan_for(frames, reopened, CAT, RULE, lost_on=True) is None
    plan = _hand_plan(frames, reopened)
    assert keep.nothing_to_ask(plan)
    before = row(table, reopened)
    assert (before["verdicts_json"], before["missed_json"]) == ("[]", "[]")
    assert keep_store.close_frame(table, _in(frames, reopened), plan, NONE, RULE, NOW) is False
    assert keep_store.advance_day(table, frames, CAT, NONE, RULE, NOW, lost_on=True) == []
    assert row(table, reopened) == before
    assert before["labeled_by"] == "ann@x" and before["misses_checked"] is True
    assert row(table, after)["status"] == "pending" and "labeled_by" not in row(table, after)


def test_a_mark_written_between_the_read_and_the_close_stops_the_close(table):  # R21, R22
    cases = (
        ("CAM-S01-A", "labeled_by", "bob@x"),
        ("CAM-S01-B", "missed_json", json.dumps([MARK])),
        ("CAM-S01-C", "rejudge_requested_at", NOW),
    )
    for camera, name, value in cases:
        _done(table, _id("TRN", "06:20", camera), "06:20", camera=camera)
        waiting = put(table, _id("AUD", "06:40", camera), "06:40", camera=camera)
        frames = _frames(table, camera)
        plan = keep_store.plan_for(frames, waiting, CAT, RULE, lost_on=True)
        assert keep.nothing_to_ask(plan)
        table.update_item(
            Key={"store_id": STORE, "audit_id": waiting},
            UpdateExpression="SET #n = :v",
            ExpressionAttributeNames={"#n": name},
            ExpressionAttributeValues={":v": value},
        )
        written = row(table, waiting)
        assert written["status"] == "pending" and written["verdicts_json"] == "[]"
        assert keep_store.close_frame(table, _in(frames, waiting), plan, NONE, RULE, NOW) is False, name
        assert row(table, waiting) == written


def test_a_mark_stored_as_json_text_is_read_onto_the_frame(table):  # R22: _frame_of keeps every mark
    _done(table, _id("TRN", "06:20"), "06:20")
    filled = put(table, _id("AUD", "06:40"), "06:40", fill_agent_answers_json='{"1":"hot160"}')
    frames = _frames(table)
    assert _in(frames, filled)["fill_agent_answers_json"] == '{"1":"hot160"}' and keep_store.touched(
        _in(frames, filled)
    )
    assert keep_store.plan_for(frames, filled, CAT, RULE, lost_on=True) is None
    assert _walk(table) == [] and row(table, filled)["status"] == "pending"


def test_the_touched_marks_cover_the_loops_own_list():
    assert set(close_frames.MARKS) <= set(keep_store.MARKS)


@pytest.mark.parametrize("mark", (*close_frames.MARKS, "label_rule", "keep_closed"))
def test_a_pending_frame_with_any_mark_gets_no_plan_and_is_not_closed(mark):  # R22, the key present whatever its value
    def frame(audit_id, hhmm, status, verdicts, **fields):
        return {
            "store_id": STORE,
            "audit_id": audit_id,
            "camera_id": CAM,
            "capture_timestamp": f"{DAY}T{hhmm}:00+07:00",
            "status": status,
            "display_visible": True,
            "ai_boxes": TWO,
            "verdicts": verdicts,
            "missed": [],
            "verdicts_json": json.dumps(verdicts),
            "missed_json": "[]",
            **fields,
        }

    source = frame(_id("TRN", "06:20"), "06:20", "done", PERSON)
    for value in ("x", None):
        marked = frame(_id("AUD", "06:40"), "06:40", "pending", [], **{mark: value})
        assert keep_store.touched(marked)
        assert keep_store.plan_for([source, marked], marked["audit_id"], CAT, RULE, lost_on=True) is None
        plan = _hand_plan([source, marked], marked["audit_id"])
        assert keep.nothing_to_ask(plan)
        assert keep_store.close_frame(None, marked, plan, NONE, RULE, NOW) is False  # refused before any write
    assert not keep_store.touched(frame(_id("AUD", "06:40"), "06:40", "pending", []))


def test_day_frames_keeps_to_one_camera_and_one_day(table):
    ours = [
        put(table, _id("TRN", "06:20"), "06:20"),
        put(table, _id("AUD", "06:20"), "06:20"),  # the same minute: by id
        put(table, f"REV-{CAM}-seg-20261203-001", "06:30", purpose="review"),
        put(table, f"CMP-{CAM}-20261203-1", "07:05"),
        _done(table, _id("TRN", "07:10"), "07:10"),
    ]
    put(table, f"AUD-{CAM}-20261202-23", "23:10", day="2026-12-02")  # the day before
    put(table, f"REV-{CAM}-seg-20261202-004", "22:00", day="2026-12-02", purpose="review")
    put(table, f"CMP-{CAM}-20261202-3", "21:00", day="2026-12-02")
    put(table, _id("AUD", "06:20", "CAM-S01-B"), "06:20", camera="CAM-S01-B")  # another camera
    put(table, "REV-CAM-S01-B-seg-20261203-001", "06:30", camera="CAM-S01-B", purpose="review")
    put(table, "CHK-1a2b3c4d", "06:20", check_of=ours[0], assigned_to="ann@x")  # a check sheet of the day
    table.put_item(Item={"store_id": "OTHER-S02", "audit_id": _id("AUD", "06:40"), "camera_id": CAM})  # another store
    reads = _Reads(table)
    frames = keep_store.day_frames(reads, STORE, CAM, DAY)
    assert [f["audit_id"] for f in frames] == [ours[1], ours[0], ours[2], ours[3], ours[4]]
    # comparison frames are read by their day: one of another day is not even read
    assert ours[3] in reads.ids and f"CMP-{CAM}-20261202-3" not in reads.ids
    last = frames[-1]
    assert (last["ai_boxes"], last["verdicts"], last["missed"]) == (TWO, PERSON, [])
    assert (last["verdicts_json"], last["missed_json"]) == (json.dumps(PERSON), "[]") and "ai_boxes_json" not in last
    # a camera whose id starts another camera's id reads none of that camera's frames
    assert keep_store.day_frames(table, STORE, "CAM-S01", DAY) == []


class _Reads:
    """The table, keeping the ids every query brings back and the arguments of every query; with `limit`, every query
    answers that many items at most, as a partition past 1 MB answers in pages."""

    def __init__(self, table, limit=None):
        self.table, self.limit, self.queries, self.ids, self.calls = table, limit, 0, [], []

    def query(self, **kwargs):
        self.queries += 1
        self.calls.append(kwargs)
        resp = self.table.query(**kwargs, **({"Limit": self.limit} if self.limit else {}))
        self.ids += [item["audit_id"] for item in resp.get("Items", [])]
        return resp


def test_day_frames_follows_pagination(table):
    ids = [
        put(table, _id("TRN", "06:20"), "06:20"),
        put(table, f"REV-{CAM}-seg-20261203-001", "06:30", purpose="review"),
        put(table, _id("AUD", "06:40"), "06:40"),
        put(table, f"CMP-{CAM}-20261203-1", "07:05"),
        put(table, f"CMP-{CAM}-20261203-2", "07:06"),
        put(table, _id("TRN", "07:10"), "07:10"),
    ]
    small = _Reads(table, limit=1)
    assert [f["audit_id"] for f in keep_store.day_frames(small, STORE, CAM, DAY)] == ids
    assert small.queries > 4  # more than one page per prefix


def test_every_read_of_a_day_is_strongly_consistent(table):
    # a save's plan, the walk after it and close_frame's decisions rest on this read, made milliseconds after a write:
    # an eventually consistent read could still return a row as it was before that write
    put(table, _id("TRN", "06:20"), "06:20")
    put(table, f"REV-{CAM}-seg-20261203-001", "06:30", purpose="review")
    put(table, _id("AUD", "06:40"), "06:40")
    put(table, f"CMP-{CAM}-20261203-1", "07:05")
    for reads in (_Reads(table), _Reads(table, limit=1)):  # one page per prefix, and every page of many
        assert len(keep_store.day_frames(reads, STORE, CAM, DAY)) == 4
        assert reads.calls and all(call.get("ConsistentRead") is True for call in reads.calls), reads.calls
    assert any("ExclusiveStartKey" in call for call in reads.calls)  # the later pages were read that way too


def test_a_kept_flavour_on_a_hidden_name_box_is_stored_as_a_blind_right_with_kept_from(table):  # R3, R10
    question = {"box_id": 3, "sku_id": None, "needs_flavour": True, "conf": 0.0, "box": list(P3), "look": A}
    boxes = [_box(1, P1, A), _box(2, P2, B), question]  # boxes 1 and 2 named hot160, a look-alike: shown without it
    answers = [
        {"box_id": 1, "answer": "hot160"},
        {"box_id": 2, "answer": "cheese145"},
        {"box_id": 3, "answer": "original145"},
    ]
    asked = [{"box_id": a["box_id"], "state": "ask"} for a in answers]
    blank = {"ai_boxes_json": json.dumps(boxes), "verdicts_json": "[]"}
    # what PUT /label/frames stores for these picks
    as_saved, errors = _handler()._studio_verdicts(blank, asked, answers, CAT, SLIDE)
    assert errors == [] and as_saved[0] == {"box_id": 1, "verdict": "correct", "blind": True}
    person = _done(table, _id("TRN", "06:20"), "06:20", boxes, as_saved)
    kept = put(table, _id("AUD", "06:40"), "06:40", boxes)
    assert _walk(table, SLIDE) == [kept]
    stored = _verdicts(table, kept)
    assert stored == [{**v, "kept_from": f"{person}#{v['box_id']}"} for v in as_saved]
    assert stored == [
        {"box_id": 1, "verdict": "correct", "blind": True, "kept_from": f"{person}#1"},
        {"box_id": 2, "verdict": "wrong_sku", "true_sku_id": "cheese145", "blind": True, "kept_from": f"{person}#2"},
        {"box_id": 3, "verdict": "wrong_sku", "true_sku_id": "original145", "blind": True, "kept_from": f"{person}#3"},
    ]


def test_kept_from_is_on_the_stored_verdict_whatever_normalise_answers_does_with_unknown_keys(table, monkeypatch):
    real = blind_labels.normalise_answers
    known = ("box_id", "verdict", "true_sku_id", "blind")

    def strict(boxes, verdicts, look):  # a normalise_answers that keeps no key it does not know
        return [{k: v for k, v in answer.items() if k in known} for answer in real(boxes, verdicts, look)]

    monkeypatch.setattr(blind_labels, "normalise_answers", strict)
    person = _done(table, _id("TRN", "06:20"), "06:20")
    kept = put(table, _id("AUD", "06:40"), "06:40")
    assert _walk(table) == [kept]
    assert [v["kept_from"] for v in _verdicts(table, kept)] == [f"{person}#1", f"{person}#2"]


def test_check_sheets_take_no_part(table):  # R13
    person = _done(table, _id("TRN", "06:20"), "06:20")
    # a labeller's answered sheet, newer than the person's frame: were it a source, its answers would be kept
    other = [
        {"box_id": 1, "verdict": "wrong_sku", "true_sku_id": "cheese145"},
        {"box_id": 2, "verdict": "out_of_scope"},
    ]
    answered = _done(table, "CHK-1a2b3c4d", "06:30", verdicts=other, labeled_by="bob@x", check_of=person)
    waiting = put(table, "CHK-5e6f7a8b", "06:35", check_of=person, assigned_to="cy@x")
    hourly = put(table, _id("AUD", "06:40"), "06:40")
    frames = _frames(table)
    assert [f["audit_id"] for f in frames] == [person, hourly]
    # even handed in with the day's frames, a sheet neither gives nor is planned or closed
    sheets = []
    for audit_id in (answered, waiting):
        r = row(table, audit_id)
        sheets.append({**r, **{k: json.loads(r[f"{k}_json"]) for k in ("ai_boxes", "verdicts", "missed")}})
    mixed = sorted([*frames, *sheets], key=lambda f: (f["capture_timestamp"], f["audit_id"]))
    plan = keep_store.plan_for(mixed, hourly, CAT, RULE, lost_on=True)
    assert [(b.answer, b.source) for b in plan.boxes] == [("original145", f"{person}#1"), ("hot160", f"{person}#2")]
    assert keep_store.plan_for(mixed, waiting, CAT, RULE, lost_on=True) is None
    assert not keep_store.is_hourly(sheets[1])
    assert keep_store.close_frame(table, sheets[1], plan, NONE, RULE, NOW) is False
    assert row(table, waiting)["status"] == "pending" and "labeled_by" not in row(table, waiting)
    assert _walk(table) == [hourly]
    assert [v["kept_from"] for v in _verdicts(table, hourly)] == [f"{person}#1", f"{person}#2"]
    assert row(table, waiting)["status"] == "pending"


# --- A planned frame in the studio, and a person's save of it (Task 16): pure, no table ------------------------------

SRC, OLDER = _id("TRN", "06:20"), _id("AUD", "05:40")
GROUP_MARK = {"sku_id": None, "look_alikes": list(_SLIDE), "x": 1, "y": 2}


def _studio_plan():
    """A plan with an entry of every kind, built by hand: box 1 kept, box 2 the check (both answered at SRC, 06:20, and
    read from a frame the system closed at 06:40), boxes 3 and 4 asked, one lost spot whose answer was itself kept from
    OLDER, a kept mark from SRC and one kept from a frame of another day."""
    boxes = [
        keep.BoxPlan(1, "kept", None, "original145", f"{SRC}#1", "06:40"),
        keep.BoxPlan(2, "ask", "check", "hot160", f"{SRC}#2", "06:40"),
        keep.BoxPlan(3, "ask", "new"),
        keep.BoxPlan(4, "ask", "diff"),
    ]
    lost = [keep.LostSpot(f"{SRC}#5", (500, 100, 40, 60), "cheese145", f"{OLDER}#5", "06:20")]
    marks = [{**MARK, "kept_from": SRC}, {**GROUP_MARK, "kept_from": "AUD-CAM-S01-A-20261202-23#1"}]
    return keep.FramePlan(boxes, lost, marks, check=2)


def test_a_plan_as_the_studio_shows_it():
    frames = [{"audit_id": SRC, "capture_timestamp": f"{DAY}T06:20:00+07:00"}]
    part = keep_store.studio_part(_studio_plan(), frames)
    assert part == {
        "boxes": [
            {"box_id": 1, "state": "kept", "answer": "original145", "from_time": "06:20", "by": "you"},
            {"box_id": 2, "state": "ask", "reason": "check", "earlier": {"answer": "hot160", "from_time": "06:20"}},
            {"box_id": 3, "state": "ask", "reason": "new"},
            {"box_id": 4, "state": "ask", "reason": "diff"},
        ],
        "lost": [{"lost_id": f"{SRC}#5", "box": [500, 100, 40, 60], "answer": "cheese145", "from_time": "06:20"}],
        "marks": [
            {**MARK, "kept": True, "from_time": "06:20"},
            {**GROUP_MARK, "kept": True, "from_time": None},  # kept from a frame that is not of this day
        ],
        "check": 2,
    }
    assert "kept_from" not in json.dumps(part) and OLDER not in json.dumps(part)
    # every from_time is the time of the frame where a person gave the answer; a box whose source frame is not among
    # the day's frames shows the time of the frame it was read from
    alone = keep_store.studio_part(_studio_plan(), [])
    assert (alone["boxes"][0]["from_time"], alone["boxes"][1]["earlier"]["from_time"]) == ("06:40", "06:40")


def test_a_body_covers_a_plan_only_with_every_asked_box_and_every_lost_spot():
    plan = _studio_plan()
    answers = [{"box_id": i, "answer": "hot160"} for i in (2, 3, 4)]
    lost = [{"lost_id": f"{SRC}#5", "result": "gone"}]
    assert keep_store.plan_changed(plan, answers, lost) == []
    assert keep_store.plan_changed(plan, [*answers, {"box_id": 1, "answer": "cheese145"}], lost) == []  # again
    assert keep_store.plan_changed(plan, answers[1:], [{"lost_id": "X#1", "result": "gone"}]) == [
        "box 2 is asked and has no answer",
        f"lost spot {SRC}#5 has no result",
        "lost spot X#1 is not asked",
    ]


def test_the_marks_and_the_records_a_save_stores_under_a_plan():
    plan = _studio_plan()
    moved = {"sku_id": "cheese145", "x": MARK["x"], "y": MARK["y"]}  # where a kept mark was, but another product
    given = {2: "cheese145", 3: "hot160", 4: "not_ours"}
    for result, chosen, extra in (
        ("still", {}, [{"sku_id": "cheese145", "x": 520, "y": 130, "kept_from": f"{OLDER}#5"}]),
        ("other", {"answer": "hot160"}, [{"sku_id": "hot160", "x": 520, "y": 130}]),
        ("gone", {}, []),
    ):
        lost = [{"lost_id": f"{SRC}#5", "result": result, **chosen}]
        # the group mark the person left keeps its source; the kept mark they removed is gone; theirs has none
        marks = keep_store.saved_marks(plan, [GROUP_MARK, moved], lost)
        assert marks == [{**GROUP_MARK, "kept_from": "AUD-CAM-S01-A-20261202-23#1"}, moved, *extra]
        fields = keep_store.save_fields(plan, given, lost, {"box_id": 2, "first": "hot160"})
        # the earlier answer and its source (the answer was itself kept, from OLDER) are on record
        entry = {"lost_id": f"{SRC}#5", "box": [500, 100, 40, 60], "answer": "cheese145", "kept_from": f"{OLDER}#5"}
        entry["result"] = result
        assert json.loads(fields["lost_json"]) == [{**entry, **({"other": "hot160"} if chosen else {})}]
        assert json.loads(fields["checks_json"]) == [
            {
                "box_id": 2,
                "earlier": "hot160",
                "kept_from": f"{SRC}#2",
                "first": "hot160",
                "same": True,
                "final": "cheese145",
            }
        ]
    # no first answer sent for the check: the answer given is the first one
    check = json.loads(keep_store.save_fields(plan, given, lost, None)["checks_json"])[0]
    assert (check["first"], check["same"], check["final"]) == ("cheese145", False, "cheese145")
    # a plan without a check or lost spots stores neither record
    assert keep_store.save_fields(keep.FramePlan(plan.boxes[:1]), {}, [], None) == {}


def test_a_right_given_with_the_name_shown_on_a_look_alike_box_gives_nothing_to_keep(table):  # R24
    # box 1: a Right given seeing the name "hot160" (a look-alike): a mask, nothing about the flavour; box 2: a Right
    # picked blind
    shown = [{"box_id": 1, "verdict": "correct"}, {"box_id": 2, "verdict": "correct", "blind": True}]
    person = _done(table, _id("TRN", "06:20"), "06:20", TWO, shown)
    later = put(table, _id("AUD", "06:40"), "06:40")
    frames = _frames(table)
    plan = keep_store.plan_for(frames, later, CAT, RULE, lost_on=True, look_alikes=SLIDE)
    assert [(b.state, b.reason, b.source) for b in plan.boxes] == [("ask", "new", None), ("kept", None, f"{person}#2")]
    # with no name hidden (blind flavours off) both are kept, as before
    plan = keep_store.plan_for(frames, later, CAT, RULE, lost_on=True, look_alikes=NONE)
    assert [b.state for b in plan.boxes] == ["kept", "kept"]
    # the walk reads the rules it is given: with them the frame waits for a person, without them it closes
    assert _walk(table, SLIDE) == [] and row(table, later)["status"] == "pending"
    assert _walk(table, NONE) == [later]


def test_day_frames_leaves_an_unreadable_row_out_and_says_which(table, capsys):  # R25
    good = put(table, _id("TRN", "06:20"), "06:20")
    unreadable = {
        _id("AUD", "06:40"): {"verdicts_json": "[{broken"},  # JSON that does not parse
        _id("TRN", "07:10"): {"verdicts_json": "[1]"},  # a verdict that is no object
        _id("AUD", "07:40"): {"ai_boxes_json": '{"a": 1}'},  # boxes that are no list
        _id("TRN", "08:10"): {"ai_boxes_json": json.dumps([{"box_id": "1", "box": list(P1)}])},  # id not an integer
        _id("AUD", "08:40"): {"ai_boxes_json": json.dumps([{"box_id": 1, "box": [1, 2, 3]}])},  # three numbers
        _id("TRN", "09:10"): {"verdicts_json": json.dumps([{"verdict": "correct"}])},  # a verdict without box_id
        _id("AUD", "09:40"): {"missed_json": json.dumps([{"sku_id": "hot160", "x": "a", "y": 5}])},  # x no number
    }
    for audit_id, fields in unreadable.items():
        put(table, audit_id, f"{audit_id[-2:]}:40", **fields)
    capsys.readouterr()
    assert [f["audit_id"] for f in _frames(table)] == [good]
    lines = [json.loads(line) for line in capsys.readouterr().out.splitlines()]
    assert sorted(line["keep_row_unreadable"] for line in lines) == sorted(unreadable)  # one line for each
    assert all(line["keep_row_unreadable"] in line["error"] for line in lines)


def test_an_unreadable_pending_row_between_two_good_frames_does_not_block_the_walk(table):  # R25
    person = _done(table, _id("TRN", "06:20"), "06:20")
    stuck = put(table, _id("AUD", "06:40"), "06:40", ai_boxes_json='{"a": 1}')
    after = put(table, _id("TRN", "07:10"), "07:10")
    before = row(table, stuck)
    assert _walk(table) == [after]
    assert row(table, stuck) == before  # neither closed nor given anything: a person sees it as with keeping off
    assert [v["kept_from"] for v in _verdicts(table, after)] == [f"{person}#1", f"{person}#2"]


def test_the_next_frame_is_the_first_pending_hourly_one_after(table):
    _done(table, _id("TRN", "06:20"), "06:20")
    saved = _done(table, _id("AUD", "06:40"), "06:40")
    put(table, f"REV-{CAM}-seg-20261203-001", "06:50", purpose="review")  # not hourly
    put(table, _id("TRN", "07:10"), "07:10", status="skipped", skip_reason="blurry")
    following = put(table, _id("AUD", "07:40"), "07:40")
    put(table, _id("TRN", "08:10"), "08:10")
    frames = _frames(table)
    assert keep_store.next_waiting(frames, saved) == following
    assert keep_store.next_waiting(frames, following) == _id("TRN", "08:10")
    assert keep_store.next_waiting(frames, _id("TRN", "08:10")) is None
    assert keep_store.next_waiting(frames, "AUD-NOPE") is None


# --- A corrected source answer moves what was kept from it (Task 17) --------------------------------------------------


def _but(item, *names):
    return {k: v for k, v in item.items() if k not in names}


def _compact(value):
    return json.dumps(value, separators=(",", ":"))


def test_a_corrected_answer_reaches_the_frames_that_kept_it_and_no_other_verdict(table):
    person = _done(table, _id("TRN", "06:20"), "06:20", missed=[MARK])  # box 1 original145, box 2 hot160
    kept = [put(table, _id("AUD", "06:40"), "06:40"), put(table, _id("TRN", "07:10"), "07:10")]
    assert _walk(table) == kept
    # a frame a person labelled later with answers of their own at the same places: nothing in it was kept
    own = _done(table, _id("AUD", "07:40"), "07:40", verdicts=[{"box_id": 1, "verdict": "correct"}, PERSON[1]])
    # the person corrects box 1 of 06:20: original145 -> cheese145
    _person_saves(table, person, [{"box_id": 1, "verdict": "wrong_sku", "true_sku_id": "cheese145"}, PERSON[1]])
    rows = {audit_id: row(table, audit_id) for audit_id in (person, *kept, own)}
    frames = _frames(table)
    assert keep_store.rederive(table, frames, f"{person}#1", "cheese145", NONE) == kept
    for audit_id in kept:
        after = row(table, audit_id)
        one, two = json.loads(after["verdicts_json"])
        old_two = json.loads(rows[audit_id]["verdicts_json"])[1]
        assert one == {"box_id": 1, "verdict": "wrong_sku", "true_sku_id": "cheese145", "kept_from": f"{person}#1"}
        # the other verdict is the very text it was, and nothing else of the row moved: still the system's, at the
        # same time, with the same marks
        assert two == old_two == {"box_id": 2, "verdict": "correct", "kept_from": f"{person}#2"}
        assert _compact(two) in after["verdicts_json"] and _compact(two) in rows[audit_id]["verdicts_json"]
        assert _but(after, "verdicts_json") == _but(rows[audit_id], "verdicts_json")
        assert (after["labeled_by"], after["keep_closed"]) == (keep.KEPT_BY, True)
        # the caller's list follows the table
        mine = _in(frames, audit_id)
        assert mine["verdicts"] == [one, two] and mine["verdicts_json"] == after["verdicts_json"]
    for audit_id in (person, own):  # the source's own frame and a person's answers are not touched
        assert row(table, audit_id) == rows[audit_id]
    # done once, it is done: a second call changes nothing
    assert keep_store.rederive(table, frames, f"{person}#1", "cheese145", NONE) == []
    assert keep_store.rederive(table, _frames(table), f"{person}#1", "cheese145", NONE) == []


def test_a_kept_answer_becomes_right_or_wrong_for_the_box_it_sits_on(table):
    # at 06:40 the model named the can at box 1's place original145: the person's "hot160" sits there as Wrong SKU
    renamed = [_box(1, P1, A, "original145"), _box(2, P2, B)]
    blind_right = {"box_id": 1, "verdict": "correct", "blind": True}  # picked without seeing the name
    cant_tell = {"box_id": 2, "verdict": "out_of_scope"}
    for camera, look, blind in (("CAM-S01-A", NONE, {}), ("CAM-S01-B", SLIDE, {"blind": True})):
        source = _done(table, _id("TRN", "06:20", camera), "06:20", camera=camera, verdicts=[blind_right, cant_tell])
        later = put(table, _id("AUD", "06:40", camera), "06:40", renamed, camera=camera)
        assert _walk(table, look, camera) == [later]
        wrong = {"box_id": 1, "verdict": "wrong_sku", "true_sku_id": "hot160", **blind, "kept_from": f"{source}#1"}
        assert _verdicts(table, later)[0] == wrong
        # the person corrects 06:20's box 1 to original145: on a box named original145 that is Right
        corrected = {**blind_right, "verdict": "wrong_sku", "true_sku_id": "original145"}
        _person_saves(table, source, [corrected, cant_tell])
        assert keep_store.rederive(table, _frames(table, camera), f"{source}#1", "original145", look) == [later]
        right = _verdicts(table, later)[0]
        assert right == {"box_id": 1, "verdict": "correct", **blind, "kept_from": f"{source}#1"}
        assert keep.answer_of(renamed[0], right) == "original145"


def test_a_still_there_mark_follows_a_corrected_product_and_goes_when_it_is_no_product(table):  # Ruling R40
    person = _done(table, _id("TRN", "06:20"), "06:20")  # box 1 original145, box 2 hot160
    one = {"box_id": 1, "verdict": "wrong_sku", "true_sku_id": "original145", "kept_from": f"{person}#1"}
    two = {"box_id": 2, "verdict": "correct", "kept_from": f"{person}#2"}
    still = {"sku_id": "hot160", "x": 320, "y": 130, "kept_from": f"{person}#2"}  # box 2's spot, answered still there
    copied = {"sku_id": "hot160", "x": 900, "y": 50, "kept_from": person}  # a mark kept from the frame
    mine = {"sku_id": "cheese145", "x": 700, "y": 50}  # a person's own
    closed = {"status": "done", "labeled_by": keep.KEPT_BY, "keep_closed": True, "label_rule": RULE}
    gone = put(table, _id("AUD", "06:40"), "06:40", [_box(1, P1, A)], [one], missed=[still, copied, mine], **closed)
    back = put(table, _id("TRN", "07:10"), "07:10", TWO, [one, two], **closed)
    frames = _frames(table)
    assert keep_store.rederive(table, frames, f"{person}#2", "cheese145", NONE) == [gone, back]
    assert _verdicts(table, gone) == [one]
    assert json.loads(row(table, gone)["missed_json"]) == [{**still, "sku_id": "cheese145"}, copied, mine]
    assert _in(frames, gone)["missed"] == [{**still, "sku_id": "cheese145"}, copied, mine]
    assert _verdicts(table, back) == [one, {**two, "verdict": "wrong_sku", "true_sku_id": "cheese145"}]
    # corrected again, to "not ours": the kept verdict follows, and the mark that said a product still stands there
    # goes; the frame stays the system's
    before = row(table, gone)
    assert keep_store.rederive(table, frames, f"{person}#2", keep.NOT_OURS, NONE) == [gone, back]
    assert json.loads(row(table, gone)["missed_json"]) == [copied, mine]
    assert _but(row(table, gone), "missed_json") == _but(before, "missed_json")
    assert _verdicts(table, back) == [one, {"box_id": 2, "verdict": "not_product", "kept_from": f"{person}#2"}]


def test_a_mark_removed_or_renamed_on_its_source_follows_on_the_frames_that_kept_it(table):  # M1, Ruling R40
    # 06:20: a person marked three cans; 06:40 and 07:10 kept all three (06:40 closed by the system, 07:10 a person's
    # own frame, with a mark of their own at the same place as one of 06:20's)
    a = {"sku_id": "hot160", "x": 900, "y": 50}
    b = {"sku_id": "cheese145", "x": 950, "y": 50}
    c = {"sku_id": None, "look_alikes": list(_SLIDE), "x": 1000, "y": 50}
    person = _done(table, _id("TRN", "06:20"), "06:20", missed=[a, b, c])
    kept = [{**m, "kept_from": person} for m in (a, b, c)]
    other = {"sku_id": "original145", "x": 900, "y": 50, "kept_from": "AUD-CAM-S01-A-20261202-23"}  # another source
    closed = {"status": "done", "labeled_by": keep.KEPT_BY, "keep_closed": True, "label_rule": RULE}
    system = put(table, _id("AUD", "06:40"), "06:40", TWO, PERSON, missed=kept, **closed)
    own = _done(table, _id("TRN", "07:10"), "07:10", missed=[*kept, other, dict(a)])
    rows = {audit_id: row(table, audit_id) for audit_id in (person, system, own)}
    # the person saves 06:20 again: `a` removed, `b` now original145, `c` left as it was, and one new mark
    new = {"sku_id": "hot160", "x": 10, "y": 10}
    body = [{**b, "sku_id": "original145"}, c, new]
    moved = keep_store.corrected_marks(json.loads(rows[person]["missed_json"]), body)
    assert moved == [(900, 50, None), (950, 50, {"sku_id": "original145"})]
    frames = _frames(table)
    assert keep_store.follow(table, frames, person, marks=moved, look_alikes=NONE) == [system, own]
    renamed = {**kept[1], "sku_id": "original145"}
    assert json.loads(row(table, system)["missed_json"]) == [renamed, kept[2]]
    assert json.loads(row(table, own)["missed_json"]) == [renamed, kept[2], other, a]  # theirs and others' stay
    for audit_id in (system, own):  # only the marks moved: who labelled it, and when, did not
        assert _but(row(table, audit_id), "missed_json") == _but(rows[audit_id], "missed_json")
    assert row(table, person) == rows[person]  # the source's own frame is the caller's to store
    assert _in(frames, system)["missed"] == [renamed, kept[2]]  # the caller's list follows the table
    # a group mark renamed to a product, and a product mark to a group
    body = [
        {"sku_id": "cheese145", "x": 1000, "y": 50},
        {"sku_id": None, "look_alikes": list(_SLIDE), "x": 950, "y": 50},
    ]
    assert keep_store.corrected_marks([c, b], body) == [
        (1000, 50, {"sku_id": "cheese145"}),
        (950, 50, {"sku_id": None, "look_alikes": list(_SLIDE)}),
    ]
    # marks that were themselves kept, and marks left as they were, are no correction
    assert keep_store.corrected_marks(kept, []) == [] and keep_store.corrected_marks([a, c], [a, c]) == []


def test_the_frame_whose_answer_was_corrected_is_never_followed_by_rederive(table):
    # contrived: the source's own row holds a verdict and a mark naming that very source; the guard leaves the row to
    # the save that corrected it
    me = _id("TRN", "06:20")
    person = _done(
        table,
        me,
        "06:20",
        verdicts=[PERSON[0], {**PERSON[1], "kept_from": f"{me}#2"}],
        missed=[
            {"sku_id": "hot160", "x": 320, "y": 130, "kept_from": f"{me}#2"},  # under box 2: not kept onward
            {"sku_id": "hot160", "x": 330, "y": 135, "kept_from": me},
        ],
    )
    kept = put(table, _id("AUD", "06:40"), "06:40")
    assert _walk(table) == [kept]
    before = row(table, person)
    assert keep_store.rederive(table, _frames(table), f"{person}#2", keep.NOT_OURS, NONE) == [kept]
    assert row(table, person) == before
    moved = [(330, 135, None)]
    assert keep_store.follow(table, _frames(table), person, marks=moved, look_alikes=NONE) == []
    assert row(table, person) == before


def test_a_kept_group_mark_is_stored_with_its_current_group_and_what_a_close_stores_validates(table):  # R39
    blind = [
        {"box_id": 1, "verdict": "wrong_sku", "true_sku_id": "original145", "blind": True},
        {"box_id": 2, "verdict": "correct", "blind": True},
    ]
    older = {"sku_id": None, "look_alikes": ["cheese145", "hot160"], "x": 900, "y": 50}  # before original145 joined
    person = _done(table, _id("TRN", "06:20"), "06:20", verdicts=blind, missed=[older])
    kept = put(table, _id("AUD", "06:40"), "06:40")
    assert _walk(table, SLIDE) == [kept]
    stored = json.loads(row(table, kept)["missed_json"])
    assert stored == [{"sku_id": None, "look_alikes": list(_SLIDE), "x": 900, "y": 50, "kept_from": person}]
    frame = _in(_frames(table), kept)
    groups = [g["look_alikes"] for g in blind_labels.missed_groups(SLIDE)]
    assert audit_scoring.validate_labels(frame["ai_boxes"], frame["verdicts"], frame["missed"], CAT, groups) == []
    # a mark of a group that is gone from the catalogue is not kept: the next frame neither shows nor stores it
    put(table, _id("TRN", "07:10"), "07:10", TWO, blind, status="done", missed=[{**older, "look_alikes": ["x", "y"]}])
    after = put(table, _id("AUD", "07:40"), "07:40")
    assert _walk(table, SLIDE) == [after]
    assert json.loads(row(table, after)["missed_json"]) == []


def test_the_day_is_read_by_the_same_prefixes_with_only_the_attributes_asked_for(table):  # M9
    ids = [
        put(table, _id("TRN", "06:20"), "06:20"),
        put(table, f"REV-{CAM}-seg-20261203-001", "06:30", purpose="review"),
        put(table, _id("AUD", "06:40"), "06:40", ai_boxes_json='{"a": 1}'),  # a row that cannot be a frame
        put(table, f"CMP-{CAM}-20261203-1", "07:05"),
    ]
    put(table, "CHK-1a2b", "06:50", check_of=ids[0])  # a check sheet: not one of the day's frames
    put(table, _id("TRN", "06:20", "CAM-S01-B"), "06:20", camera="CAM-S01-B")
    put(table, f"REV-{CAM}-seg-20261202-001", "06:30", day="2026-12-02", purpose="review")
    assert keep_store.day_prefixes(CAM, DAY) == (
        f"AUD-{CAM}-20261203",
        f"TRN-{CAM}-20261203",
        f"CMP-{CAM}-20261203-",
        f"REV-{CAM}-",
    )
    reads = _Reads(table)
    rows = keep_store.day_rows(reads, STORE, CAM, DAY, attributes=("audit_id", "status"))
    assert sorted(r["audit_id"] for r in rows) == sorted(ids)  # the unreadable one too: it is a row of the day
    assert all(set(r) <= {"audit_id", "status", "camera_id", "capture_timestamp"} for r in rows)
    assert all(call.get("ConsistentRead") is True for call in reads.calls)
    assert [f["audit_id"] for f in keep_store.frames_of(keep_store.day_rows(table, STORE, CAM, DAY))] == [
        f["audit_id"] for f in _frames(table)
    ]


class _Underneath:
    """The table, where somebody else adds a mark to the row `audit_id` just before each of the first `times` writes
    made to that row through this wrapper (so each of those writes finds the row changed since it was read)."""

    def __init__(self, table, audit_id, times):
        self.table, self.audit_id, self.left, self.marks, self.gets = table, audit_id, times, [], []

    def __getattr__(self, name):
        return getattr(self.table, name)

    def get_item(self, **kwargs):
        self.gets.append(kwargs)
        return self.table.get_item(**kwargs)

    def update_item(self, **kwargs):
        if kwargs["Key"]["audit_id"] == self.audit_id and self.left:
            self.left -= 1
            self.marks.append({"sku_id": "cheese145", "x": 600 + 10 * len(self.marks), "y": 50})
            self.table.update_item(
                Key=kwargs["Key"],
                UpdateExpression="SET missed_json = :m",
                ExpressionAttributeValues={":m": json.dumps(self.marks)},
            )
        return self.table.update_item(**kwargs)


def _kept_twice(table):
    """06:20 a person's frame; 06:40 and 07:10 closed by the system with its answers kept. (source of box 1, closed)."""
    person = _done(table, _id("TRN", "06:20"), "06:20")
    kept = [put(table, _id("AUD", "06:40"), "06:40"), put(table, _id("TRN", "07:10"), "07:10")]
    assert _walk(table) == kept
    _person_saves(table, person, [{"box_id": 1, "verdict": "wrong_sku", "true_sku_id": "cheese145"}, PERSON[1]])
    return f"{person}#1", kept


def test_rederive_retries_once_when_a_row_changed_underneath(table, capsys):
    source, kept = _kept_twice(table)
    frames = _frames(table)
    busy = _Underneath(table, kept[0], times=1)
    capsys.readouterr()
    assert keep_store.rederive(busy, frames, source, "cheese145", NONE) == kept
    assert busy.left == 0 and capsys.readouterr().out == ""
    for audit_id in kept:
        assert _verdicts(table, audit_id)[0] == {
            "box_id": 1,
            "verdict": "wrong_sku",
            "true_sku_id": "cheese145",
            "kept_from": source,
        }
    # what the other writer added stands beside the answer that followed, in the table and in the caller's list
    assert json.loads(row(table, kept[0])["missed_json"]) == busy.marks
    mine = _in(frames, kept[0])
    assert mine["missed"] == busy.marks and mine["missed_json"] == row(table, kept[0])["missed_json"]
    assert mine["verdicts_json"] == row(table, kept[0])["verdicts_json"]


def test_the_retry_reads_the_row_strongly_consistent(table):
    # it reads right after another writer's write made the condition fail: an eventually consistent read could return
    # the very version that just failed, and the one more try would then fail on it too
    source, kept = _kept_twice(table)
    read_as = [{"Key": {"store_id": STORE, "audit_id": kept[0]}, "ConsistentRead": True}]
    busy = _Underneath(table, kept[0], times=1)
    assert keep_store.rederive(busy, _frames(table), source, "cheese145", NONE) == kept  # the retry that succeeds
    assert busy.gets == read_as
    again = _Underneath(table, kept[0], times=2)
    again.marks = list(busy.marks)  # its marks go on from there, so each of its writes finds the row changed
    assert keep_store.rederive(again, _frames(table), source, "hot160", NONE) == [kept[1]]  # the retry that gives up
    assert again.gets == read_as


def test_rederive_leaves_a_row_that_keeps_changing_and_says_so(table, capsys):
    source, kept = _kept_twice(table)
    frames = _frames(table)
    busy = _Underneath(table, kept[0], times=2)
    capsys.readouterr()
    assert keep_store.rederive(busy, frames, source, "cheese145", NONE) == [kept[1]]
    assert busy.left == 0
    left = row(table, kept[0])
    assert _verdicts(table, kept[0])[0]["true_sku_id"] == "original145"  # left as it was, the other writer's mark kept
    assert json.loads(left["missed_json"]) == busy.marks and left["labeled_by"] == keep.KEPT_BY
    assert _verdicts(table, kept[1])[0]["true_sku_id"] == "cheese145"  # the frames after it are not held back
    lines = [json.loads(line) for line in capsys.readouterr().out.splitlines()]
    assert lines == [{"keep_rederive_left": kept[0], "source": source}]


def test_a_done_frame_saved_again_keeps_what_the_person_left_alone():
    """The pure pieces of a person's save of a done frame: which stored verdicts and marks stay, which boxes are
    corrected sources, and what shows the body was made for another state of the frame."""
    boxes = [_box(1, P1), _box(2, P2), _box(3, P3)]
    stored = [
        {"box_id": 1, "verdict": "correct", "kept_from": "SRC#1"},  # kept: hot160
        {"box_id": 2, "verdict": "wrong_sku", "true_sku_id": "cheese145", "kept_from": "SRC#2"},  # kept: cheese145
        {"box_id": 3, "verdict": "out_of_scope"},  # this frame's own answer: can't tell
    ]
    given = {1: "hot160", 2: "original145", 3: "original145"}
    theirs = [
        {"box_id": 1, "verdict": "correct"},
        {"box_id": 2, "verdict": "wrong_sku", "true_sku_id": "original145"},
        {"box_id": 3, "verdict": "wrong_sku", "true_sku_id": "original145"},
    ]
    # box 1 left alone stays kept, kept_from and all; boxes 2 and 3 changed are the person's
    assert keep_store.resaved_verdicts(boxes, stored, given, theirs) == [stored[0], theirs[1], theirs[2]]
    # only box 3 was an answer given on this frame: box 2 was kept, so what was kept from SRC#2 is not touched
    assert keep_store.corrected_sources("F", boxes, stored, given) == [("F#3", "original145")]
    assert keep_store.corrected_sources("F", boxes, stored, {**given, 3: keep.CANT_TELL}) == []
    # a mark the person left (same place and product) keeps its source; a moved, changed or new one is theirs
    kept_mark = {**MARK, "kept_from": "SRC"}
    group = {**GROUP_MARK, "kept_from": "SRC#4"}
    body = [dict(MARK), {**MARK, "x": 901}, dict(GROUP_MARK), {"sku_id": "cheese145", "x": 900, "y": 50}]
    assert keep_store.resaved_marks([kept_mark, group, {"sku_id": "hot160", "x": 5, "y": 5}], body) == [
        kept_mark,
        body[1],
        group,
        body[3],
    ]
    assert keep_store.resaved_marks([kept_mark], [dict(MARK), dict(MARK)]) == [kept_mark, MARK]  # claimed once
    # the studio asks every box of a done frame, and no lost spot
    answers = [{"box_id": i, "answer": a} for i, a in given.items()]
    assert keep_store.resave_gaps(boxes, answers, []) == []
    assert keep_store.resave_gaps(boxes, answers[1:], [{"lost_id": "SRC#5", "result": "still"}]) == [
        "box 1 is asked and has no answer",
        "no lost spot is asked on this frame",
    ]


# --- The estimate of a day's cost (plan 2026-12-03-label-studio, Task 19) --------------------------------------------

SPOTS = [(100 + 200 * k, 100, 40, 60) for k in range(6)]  # places on the shelf, none overlapping another


def _five(n):
    return [_box(i + 1, SPOTS[i], A) for i in range(n)]


def _estimate_day(frames, look=NONE, catalog=CAT, lost_on=True):
    return keep_store.estimate_day(frames, catalog, look, RULE, lost_on=lost_on)


def _a_five_frame_day(table):
    """06:20 asked in full, 07:00 the same shelf (closes by itself), 08:00 one new box (and, with five kept products, a
    check), 09:00 two boxes of the one before gone (lost spots), 10:00 the shelf of 09:00 again (closes by itself)."""
    full, short = _five(5), _five(5)[:4]
    ids = [_id("TRN", "06:20"), _id("AUD", "07:00"), _id("TRN", "08:00"), _id("AUD", "09:00"), _id("TRN", "10:00")]
    put(table, ids[0], "06:20", full)
    put(table, ids[1], "07:00", full)
    put(table, ids[2], "08:00", [*full, _box(6, SPOTS[5], A)])
    put(table, ids[3], "09:00", short)
    put(table, ids[4], "10:00", short)
    return ids


def _person_answers(frame, plan):
    """What a person answers on a frame planned as `plan`: a product for each asked box (its own name), the earlier
    answer on the check, the kept ones as they were kept; returns (verdicts, asks counted)."""
    kept = {b.box_id: b for b in plan.boxes if b.state == "kept"} if plan else {}
    verdicts, asks = [], len(plan.lost) if plan else 0
    for box in frame["ai_boxes"]:
        if box["box_id"] in kept:
            verdicts.append(keep_store.kept_verdict(box, kept[box["box_id"]], NONE))
            continue
        asks += 1
        answer = (
            next(b.answer for b in plan.boxes if b.box_id == box["box_id"])
            if plan and plan.check == box["box_id"]
            else box["sku_id"]
        )
        verdicts.append(keep.verdict_for(box, answer))
    return verdicts, asks


def _really_walk(table):
    """The day for real: close what closes, plan the first frame still waiting, count what it asks, save a person's
    answers for it, again; the same numbers as estimate_day."""
    out = {"boxes": 0, "kept": 0, "closed": 0, "asks": 0}
    while True:
        for audit_id in _walk(table):
            out["closed"] += 1
            out["boxes"] += len(_in(_frames(table), audit_id)["ai_boxes"])
            out["kept"] += len(_in(_frames(table), audit_id)["ai_boxes"])
        frames = _frames(table)
        waiting = next((f for f in frames if keep_store.is_hourly(f) and f["status"] == "pending"), None)
        if waiting is None:
            return out
        plan = keep_store.plan_for(frames, waiting["audit_id"], CAT, RULE, lost_on=True, look_alikes=NONE)
        verdicts, asks = _person_answers(waiting, plan)
        out["boxes"] += len(waiting["ai_boxes"])
        out["asks"] += asks
        out["kept"] += len(waiting["ai_boxes"]) - (asks - (len(plan.lost) if plan else 0))
        _person_saves(table, waiting["audit_id"], verdicts)
        if plan and plan.marks:
            table.update_item(
                Key={"store_id": STORE, "audit_id": waiting["audit_id"]},
                UpdateExpression="SET missed_json = :m",
                ExpressionAttributeValues={":m": json.dumps(plan.marks)},
            )


def test_the_estimate_matches_what_the_walk_then_does_when_every_asked_box_turns_out_to_be_a_product(table):
    _a_five_frame_day(table)
    estimate = _estimate_day(_frames(table))
    real = _really_walk(table)
    assert {k: estimate[k] for k in real} == real
    # the day is what it was built to be: asked in full (5), closed, a new box and a check (2), two lost spots (2), closed
    assert estimate == {"boxes": 24, "kept": 17, "closed": 2, "asks": 9, "about": True}


def test_the_estimate_changes_nothing_it_was_given(table):
    _a_five_frame_day(table)
    frames = _frames(table)
    before = copy.deepcopy(frames)
    stored = table.scan()["Items"]
    _estimate_day(frames)
    assert frames == before and table.scan()["Items"] == stored


def test_about_is_set_only_when_a_lost_spot_was_counted(table):
    put(table, _id("TRN", "06:20"), "06:20", _five(3), [keep.verdict_for(b, "hot160") for b in _five(3)], status="done")
    put(table, _id("AUD", "07:00"), "07:00", _five(2))  # two boxes of the three are gone
    with_lost = _estimate_day(_frames(table))
    assert (with_lost["about"], with_lost["asks"], with_lost["closed"]) == (True, 1, 0)
    assert _estimate_day(_frames(table), lost_on=False)["about"] is False
    put(table, _id("AUD", "07:00"), "07:00", _five(3))  # all three still there
    plain = _estimate_day(_frames(table))
    assert (plain["about"], plain["asks"], plain["closed"], plain["kept"]) == (False, 0, 1, 3)


def test_a_held_frame_costs_what_it_asks(table):
    put(table, _id("TRN", "06:00"), "06:00", TWO, PERSON, status="done", labeled_by="ann@x")
    for hour in range(7, 7 + keep.HOLD_EVERY):  # HOLD_EVERY - 1 frames close, the next one is held for a person
        put(table, _id("AUD", f"{hour:02d}:00"), f"{hour:02d}:00", TWO)
    estimate = _estimate_day(_frames(table))
    assert estimate["closed"] == keep.HOLD_EVERY - 1
    assert (estimate["boxes"], estimate["asks"], estimate["kept"]) == (2 * keep.HOLD_EVERY, 1, 2 * keep.HOLD_EVERY - 1)
    assert estimate["about"] is False


def test_the_estimate_of_a_touched_frame_asks_every_box_and_done_frames_count_in_nothing(table):
    put(table, _id("TRN", "06:20"), "06:20", TWO, PERSON, status="done", labeled_by="ann@x")
    put(table, _id("AUD", "07:00"), "07:00", TWO, status="skipped")
    put(table, _id("TRN", "08:00"), "08:00", NEW, labeled_by="agent")  # a mark: nothing is kept on it
    assert _estimate_day(_frames(table)) == {"boxes": 3, "kept": 0, "closed": 0, "asks": 3, "about": False}
    assert _estimate_day([]) == {"boxes": 0, "kept": 0, "closed": 0, "asks": 0, "about": False}
    assert _estimate_day(_frames(table), catalog=set())["asks"] == 3
