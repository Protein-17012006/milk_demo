"""Agent answers: Barbecue picks merged into stored audits with the conflict rule; a frame completed from them."""

from __future__ import annotations

import json

import boto3
import pytest
from moto import mock_aws

from training.store_view import agent_answers
from training.store_view.agent_answers import (
    AGENT,
    complete_frame,
    earlier_agent_picks,
    fill_frame,
    merge_new_flavour,
    missed_entries,
    picks_by_audit,
    run_complete,
    run_fill,
    run_merge,
    run_review,
    write_complete,
    write_fill,
    write_merge,
    write_review,
)

REGION = "ap-southeast-1"
STORE = "S01"
NOW = "2026-11-30T22:00:00+07:00"
G = frozenset({"bbq150", "cheese145", "hot160", "original145", "sourcream150"})
HIDDEN_BOX = {"box_id": 1, "sku_id": "hot160"}
QUESTION_BOX = {"box_id": 2, "needs_flavour": True, "look_alikes": sorted(G)}


def test_sure_barbecue_replaces_not_our_sku_and_out_of_scope_and_fills_a_missing_answer():
    out, conflicts = merge_new_flavour(
        [HIDDEN_BOX, QUESTION_BOX, {"box_id": 3, "sku_id": "cheese145"}],
        [{"box_id": 1, "verdict": "not_product"}, {"box_id": 2, "verdict": "out_of_scope"}],
        {1: "bbq150", 2: "bbq150", 3: "bbq150"},
        "bbq150",
        G,
    )
    assert sorted(v["box_id"] for v in out) == [1, 2, 3]
    assert all(
        v == {"box_id": v["box_id"], "verdict": "wrong_sku", "true_sku_id": "bbq150", "blind": True} for v in out
    )
    assert conflicts == []


def test_sure_barbecue_on_a_box_a_person_called_another_flavour_is_masked_and_listed():
    out, conflicts = merge_new_flavour(
        [HIDDEN_BOX], [{"box_id": 1, "verdict": "correct", "blind": True}], {1: "bbq150"}, "bbq150", G
    )
    assert out == [{"box_id": 1, "verdict": "out_of_scope"}] and conflicts == [1]


def test_sure_barbecue_on_a_wrong_sku_answer_naming_another_flavour_is_masked_and_listed():
    saved = [{"box_id": 1, "verdict": "wrong_sku", "true_sku_id": "original145", "blind": True}]
    out, conflicts = merge_new_flavour([HIDDEN_BOX], saved, {1: "bbq150"}, "bbq150", G)
    assert out == [{"box_id": 1, "verdict": "out_of_scope"}] and conflicts == [1]


def test_sure_barbecue_keeps_an_answer_that_already_says_barbecue_or_names_a_product_outside_the_group():
    saved = [{"box_id": 1, "verdict": "wrong_sku", "true_sku_id": "bbq150", "blind": True}]
    assert merge_new_flavour([HIDDEN_BOX], saved, {1: "bbq150"}, "bbq150", G) == (saved, [])
    other = [{"box_id": 1, "verdict": "wrong_sku", "true_sku_id": "TMP-MLK-TH-00"}]
    assert merge_new_flavour([HIDDEN_BOX], other, {1: "bbq150"}, "bbq150", G) == (other, [])


BBQ = {"box_id": 1, "verdict": "wrong_sku", "true_sku_id": "bbq150", "blind": True}


def test_sure_barbecue_replaces_a_right_given_while_the_name_was_shown():
    """R18 (a): a non-blind Right on a look-alike box only marks a can (clean_labels.answer_kind "mask"), like the
    Right that push pre-fills on a review frame for a machine-accepted can. It is no person's flavour claim."""
    assert merge_new_flavour([HIDDEN_BOX], [{"box_id": 1, "verdict": "correct"}], {1: "bbq150"}, "bbq150", G) == (
        [BBQ],
        [],
    )


def test_sure_barbecue_replaces_the_earlier_agents_own_pick():
    """R18 (b): an answer that equals the 30/11 agent's own pick for the box (agent_answers_json) is no person's
    flavour claim."""
    right = [{"box_id": 1, "verdict": "correct", "blind": True}]
    assert merge_new_flavour([HIDDEN_BOX], right, {1: "bbq150"}, "bbq150", G, {1: "hot160"}) == ([BBQ], [])
    other = [{"box_id": 1, "verdict": "wrong_sku", "true_sku_id": "original145", "blind": True}]
    assert merge_new_flavour([HIDDEN_BOX], other, {1: "bbq150"}, "bbq150", G, {1: "original145"}) == ([BBQ], [])


def test_a_persons_blind_flavour_still_conflicts():
    right = [{"box_id": 1, "verdict": "correct", "blind": True}]
    masked = ([{"box_id": 1, "verdict": "out_of_scope"}], [1])
    for earlier in (None, {}, {1: None}, {1: "original145"}, {2: "hot160"}):
        assert merge_new_flavour([HIDDEN_BOX], right, {1: "bbq150"}, "bbq150", G, earlier) == masked


def test_earlier_agent_picks_reads_the_30_11_record():
    audit = {"agent_answers_json": '{"1":"hot160","2":"unsure","3":null}'}
    assert earlier_agent_picks(audit) == {1: "hot160", 2: None, 3: None}
    assert earlier_agent_picks({}) == {}
    with pytest.raises(ValueError):
        earlier_agent_picks({"agent_answers_json": "[1]"})
    with pytest.raises(ValueError):
        earlier_agent_picks({"agent_answers_json": "not json"})


def test_another_flavour_pick_fills_a_missing_answer_blind():
    out, conflicts = merge_new_flavour(
        [HIDDEN_BOX, {"box_id": 3, "sku_id": "cheese145"}], [], {1: "hot160", 3: "original145"}, "bbq150", G
    )
    assert out == [
        {"box_id": 1, "verdict": "correct", "blind": True},
        {"box_id": 3, "verdict": "wrong_sku", "true_sku_id": "original145", "blind": True},
    ]
    assert conflicts == []


def test_unsure_and_other_flavour_picks_keep_a_saved_answer():
    saved = [{"box_id": 1, "verdict": "wrong_sku", "true_sku_id": "original145", "blind": True}]
    assert merge_new_flavour([HIDDEN_BOX], saved, {1: None}, "bbq150", G) == (saved, [])
    assert merge_new_flavour([HIDDEN_BOX], saved, {1: "hot160"}, "bbq150", G) == (saved, [])


def test_a_pick_outside_the_group_is_refused():
    with pytest.raises(ValueError):
        merge_new_flavour([HIDDEN_BOX], [], {1: "bbq_150"}, "bbq150", G)


def test_complete_frame_needs_an_answer_for_every_box():
    assert complete_frame([HIDDEN_BOX, QUESTION_BOX], {1: "hot160"}, G) is None
    assert complete_frame([HIDDEN_BOX, QUESTION_BOX], {1: "hot160", 2: None}, G) is None


def test_complete_frame_marks_hidden_boxes_blind_and_keeps_a_th_right_plain():
    th = {"box_id": 9, "sku_id": "TMP-MLK-TH-00"}
    assert complete_frame([HIDDEN_BOX, th], {1: "hot160", 9: "TMP-MLK-TH-00"}, G) == [
        {"box_id": 1, "verdict": "correct", "blind": True},
        {"box_id": 9, "verdict": "correct"},
    ]


def test_complete_frame_handles_question_boxes_and_the_two_not_product_kinds():
    boxes = [QUESTION_BOX, {"box_id": 3, "sku_id": "cheese145"}, {"box_id": 4, "sku_id": "hot160"}]
    got = complete_frame(boxes, {2: "bbq150", 3: "not_product", 4: "out_of_scope"}, G)
    assert got == [
        {"box_id": 2, "verdict": "wrong_sku", "true_sku_id": "bbq150", "blind": True},
        {"box_id": 3, "verdict": "not_product"},
        {"box_id": 4, "verdict": "out_of_scope"},
    ]


def test_picks_by_audit_groups_by_audit_and_turns_unsure_into_none():
    rmap = [
        {"crop": "a.jpg", "audit_id": "TRN-1", "store_id": STORE, "box_id": 1},
        {"crop": "b.jpg", "audit_id": "TRN-1", "store_id": STORE, "box_id": 2},
        {"crop": "c.jpg", "audit_id": "TRN-2", "store_id": STORE, "box_id": 1},
    ]
    got = picks_by_audit({"a.jpg": "bbq150", "b.jpg": "unsure", "c.jpg": "not_product"}, rmap)
    assert got == {"TRN-1": {1: "bbq150", 2: None}, "TRN-2": {1: "not_product"}}


def test_picks_by_audit_refuses_a_crop_missing_from_the_map():
    with pytest.raises(ValueError):
        picks_by_audit({"v0001.jpg": "bbq150"}, [])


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


def put(table, audit_id="TRN-1", status="pending", verdicts=None, **extra):
    row = {
        "store_id": STORE,
        "audit_id": audit_id,
        "status": status,
        "ai_boxes_json": json.dumps([HIDDEN_BOX, {"box_id": 3, "sku_id": "cheese145"}]),
        "missed_json": "[]",
        **extra,
    }
    if verdicts is not None:
        row["verdicts_json"] = json.dumps(verdicts)
    table.put_item(Item=row)
    return row


def get(table, audit_id="TRN-1"):
    return table.get_item(Key={"store_id": STORE, "audit_id": audit_id})["Item"]


def rmap_for(*box_ids, audit_id="TRN-1"):
    return [{"crop": f"{audit_id}-{b}.jpg", "audit_id": audit_id, "store_id": STORE, "box_id": b} for b in box_ids]


def answers_for(rmap, *picks):
    return {r["crop"]: p for r, p in zip(rmap, picks, strict=True)}


def test_an_audit_whose_box_is_gone_is_skipped(table, capsys):
    row = put(table, verdicts=[{"box_id": 1, "verdict": "not_product"}])
    rmap = rmap_for(1, 7)
    code = run_merge(table, answers_for(rmap, "bbq150", "bbq150"), rmap, "bbq150", G, True, NOW)
    assert code == 0
    assert get(table) == row
    assert "skipped" in capsys.readouterr().out


def test_an_audit_with_a_refused_pick_is_skipped(table, capsys):
    row = put(table)
    rmap = rmap_for(1)
    run_merge(table, answers_for(rmap, "bbq_150"), rmap, "bbq150", G, True, NOW)
    assert get(table) == row
    assert "skipped" in capsys.readouterr().out


def test_a_dry_run_writes_nothing_and_says_what_would_change(table, capsys):
    row = put(table, verdicts=[{"box_id": 1, "verdict": "correct", "blind": True}])
    rmap = rmap_for(1)
    assert run_merge(table, answers_for(rmap, "bbq150"), rmap, "bbq150", G, False, NOW) == 0
    out = capsys.readouterr().out
    assert get(table) == row
    assert "TRN-1" in out and "conflict" in out and "dry run: nothing written (use --apply)" in out


def test_merge_with_apply_stores_the_answers_and_the_old_ones(table):
    old = [{"box_id": 1, "verdict": "not_product"}]
    put(table, verdicts=old)
    rmap = rmap_for(1, 3)
    run_merge(table, answers_for(rmap, "bbq150", "unsure"), rmap, "bbq150", G, True, NOW)
    row = get(table)
    assert json.loads(row["verdicts_json"]) == [
        {"box_id": 1, "verdict": "wrong_sku", "true_sku_id": "bbq150", "blind": True}
    ]
    assert json.loads(row["verdicts_before_bbq_json"]) == old
    assert json.loads(row["bbq_agent_answers_json"]) == {"1": "bbq150", "3": None}
    assert "agent_answers_json" not in row
    assert row["bbq_answered_at"] == NOW and row["status"] == "pending"


def test_merge_keeps_the_earlier_agent_record_and_stores_its_picks_apart(table):
    """R14: agent_answers_json holds the 30/11 agent pass record; the merge's picks go to bbq_agent_answers_json."""
    earlier = '{"1":"hot160","3":"unsure"}'
    put(table, verdicts=[{"box_id": 1, "verdict": "not_product"}], agent_answers_json=earlier)
    rmap = rmap_for(1, 3)
    run_merge(table, answers_for(rmap, "bbq150", "original145"), rmap, "bbq150", G, True, NOW)
    row = get(table)
    assert row["agent_answers_json"] == earlier
    assert json.loads(row["bbq_agent_answers_json"]) == {"1": "bbq150", "3": "original145"}
    assert json.loads(row["verdicts_json"]) == [
        {"box_id": 1, "verdict": "wrong_sku", "true_sku_id": "bbq150", "blind": True},
        {"box_id": 3, "verdict": "wrong_sku", "true_sku_id": "original145", "blind": True},
    ]


def test_merge_on_a_review_frame_replaces_the_prefilled_right_and_the_earlier_agents_pick(table, capsys):
    """R18 on a REV frame as 30/11 left it: box 1 keeps push's pre-filled Right (the agent was unsure), box 3 holds
    the agent's blind Cheese. A sure Barbecue replaces both, with no conflict."""
    verdicts = [{"box_id": 1, "verdict": "correct"}, {"box_id": 3, "verdict": "correct", "blind": True}]
    put(table, "REV-1", verdicts=verdicts, agent_answers_json='{"1":"unsure","3":"cheese145"}')
    rmap = rmap_for(1, 3, audit_id="REV-1")
    run_merge(table, answers_for(rmap, "bbq150", "bbq150"), rmap, "bbq150", G, True, NOW)
    assert json.loads(get(table, "REV-1")["verdicts_json"]) == [BBQ, {**BBQ, "box_id": 3}]
    assert "conflict" not in capsys.readouterr().out


def test_merge_refuses_an_audit_whose_earlier_agent_record_cannot_be_read(table, capsys):
    row = put(table, verdicts=[{"box_id": 1, "verdict": "correct", "blind": True}], agent_answers_json="not json")
    rmap = rmap_for(1)
    run_merge(table, answers_for(rmap, "bbq150"), rmap, "bbq150", G, True, NOW)
    assert get(table) == row
    assert "refused" in capsys.readouterr().out


REOPENED = "2026-11-30T09:00:00+07:00"


def test_merge_prints_each_status_and_the_barbecue_totals(table, capsys):
    """R17 (a): the gallery reads done frames only, so the merge says on which frames its Barbecue answers land."""
    put(table, "TRN-1", status="done", verdicts=[{"box_id": 1, "verdict": "not_product"}])
    put(table, "TRN-2", verdicts=[])
    rmap = rmap_for(1, audit_id="TRN-1") + rmap_for(1, 3, audit_id="TRN-2")
    answers = answers_for(rmap, "bbq150", "bbq150", "original145")
    run_merge(table, answers, rmap, "bbq150", G, False, NOW)
    out = capsys.readouterr().out
    assert "TRN-1 (done): 1 answers change" in out and "TRN-2 (pending): 2 answers change" in out
    assert "bbq150 answers to write: 1 on done frames, 1 on pending frames" in out
    run_merge(table, answers, rmap, "bbq150", G, True, NOW)
    assert "bbq150 answers written: 1 on done frames, 1 on pending frames" in capsys.readouterr().out


def test_merge_finishes_a_reopened_rejudge_frame_answered_on_every_box(table, capsys):
    """R17 (c): a re-judge frame the merge leaves with an answer on every box is done the 30/11 way (R76)."""
    kept = [{"box_id": 1, "verdict": "correct", "blind": True}]
    put(table, verdicts=kept, labeled_by="ann@x", rejudge_requested_at=REOPENED, agent_answers_json='{"3":"unsure"}')
    rmap = rmap_for(3)
    run_merge(table, answers_for(rmap, "bbq150"), rmap, "bbq150", G, False, NOW)
    out = capsys.readouterr().out
    assert "TRN-1 (pending): 1 answers change; every box answered: done under the agent's name" in out
    assert get(table)["status"] == "pending"
    run_merge(table, answers_for(rmap, "bbq150"), rmap, "bbq150", G, True, NOW)
    row = get(table)
    assert row["status"] == "done" and row["labeled_by"] == AGENT and row["labeled_by_before_blind"] == "ann@x"
    assert row["label_rule"] == "B" and row["labeled_at"] == NOW
    assert json.loads(row["verdicts_json"]) == [*kept, {**BBQ, "box_id": 3}]
    assert "bbq150 answers written: 1 on done frames, 0 on pending frames" in capsys.readouterr().out


def test_finishing_keeps_a_labeller_before_blind_already_recorded(table):
    put(table, verdicts=[], labeled_by="ann@x", labeled_by_before_blind="bob@x", rejudge_requested_at=REOPENED)
    rmap = rmap_for(1, 3)
    run_merge(table, answers_for(rmap, "bbq150", "hot160"), rmap, "bbq150", G, True, NOW)
    row = get(table)
    assert row["status"] == "done" and row["labeled_by_before_blind"] == "bob@x"


def test_merge_leaves_a_rejudge_frame_with_an_unanswered_box_pending(table):
    put(table, verdicts=[], labeled_by="ann@x", rejudge_requested_at=REOPENED)
    rmap = rmap_for(1)
    run_merge(table, answers_for(rmap, "bbq150"), rmap, "bbq150", G, True, NOW)
    row = get(table)
    assert row["status"] == "pending" and row["labeled_by"] == "ann@x"
    assert "label_rule" not in row and "labeled_by_before_blind" not in row
    assert json.loads(row["verdicts_json"]) == [BBQ]


def test_merge_leaves_a_review_frame_pending_with_every_box_answered(table):
    """R78: the missed-can check of a review frame stays with a person."""
    put(table, "REV-1", verdicts=[{"box_id": 1, "verdict": "correct"}], rejudge_requested_at=REOPENED)
    rmap = rmap_for(3, audit_id="REV-1")
    run_merge(table, answers_for(rmap, "bbq150"), rmap, "bbq150", G, True, NOW)
    row = get(table, "REV-1")
    assert row["status"] == "pending" and "labeled_by" not in row and "label_rule" not in row
    assert json.loads(row["verdicts_json"]) == [{"box_id": 1, "verdict": "correct"}, {**BBQ, "box_id": 3}]


def test_write_merge_keeps_the_first_saved_answers(table):
    first = [{"box_id": 1, "verdict": "not_product"}]
    put(table, verdicts=first)
    assert write_merge(table, get(table), [{"box_id": 1, "verdict": "out_of_scope"}], {1: "bbq150"}, NOW)
    assert write_merge(table, get(table), [{"box_id": 1, "verdict": "correct"}], {1: "hot160"}, NOW)
    row = get(table)
    assert json.loads(row["verdicts_before_bbq_json"]) == first
    assert json.loads(row["verdicts_json"]) == [{"box_id": 1, "verdict": "correct"}]


def test_write_merge_works_on_an_audit_with_no_answers_yet(table):
    put(table)
    assert write_merge(table, get(table), [{"box_id": 1, "verdict": "correct"}], {1: "hot160"}, NOW)
    assert json.loads(get(table)["verdicts_before_bbq_json"]) == []


def test_write_merge_skips_an_audit_changed_meanwhile(table):
    put(table, verdicts=[{"box_id": 1, "verdict": "not_product"}])
    stale = get(table)
    table.update_item(
        Key={"store_id": STORE, "audit_id": "TRN-1"},
        UpdateExpression="SET verdicts_json = :v",
        ExpressionAttributeValues={":v": "[]"},
    )
    changed = get(table)
    assert not write_merge(table, stale, [{"box_id": 1, "verdict": "out_of_scope"}], {1: "bbq150"}, NOW)
    assert get(table) == changed


def test_write_complete_skips_a_frame_saved_meanwhile(table):
    put(table)
    stale = get(table)
    table.update_item(
        Key={"store_id": STORE, "audit_id": "TRN-1"},
        UpdateExpression="SET #s = :d",
        ExpressionAttributeNames={"#s": "status"},
        ExpressionAttributeValues={":d": "done"},
    )
    saved = get(table)
    assert not write_complete(table, stale, [{"box_id": 1, "verdict": "correct"}], {1: "hot160"}, NOW)
    assert get(table) == saved


def test_complete_with_apply_marks_the_frame_done_under_the_agent(table):
    put(table)
    rmap = rmap_for(1, 3)
    code = run_complete(table, answers_for(rmap, "hot160", "original145"), rmap, G, True, NOW)
    assert code == 0
    row = get(table)
    assert row["status"] == "done" and row["labeled_by"] == AGENT and row["labeled_at"] == NOW
    assert json.loads(row["verdicts_json"]) == [
        {"box_id": 1, "verdict": "correct", "blind": True},
        {"box_id": 3, "verdict": "wrong_sku", "true_sku_id": "original145", "blind": True},
    ]
    assert json.loads(row["agent_answers_json"]) == {"1": "hot160", "3": "original145"}


def test_complete_finishes_a_pending_scoring_frame_under_the_current_label_rule(table):
    """R13: the backend counts a done AUD frame without label_rule "B" as labelled under an older rule, and the Model
    page offers it for relabelling. A live pending frame holds verdicts_json "[]": the condition's `= :read` branch."""
    put(table, "AUD-1", verdicts=[])
    rmap = rmap_for(1, 3, audit_id="AUD-1")
    assert run_complete(table, answers_for(rmap, "hot160", "cheese145"), rmap, G, True, NOW) == 0
    row = get(table, "AUD-1")
    assert row["status"] == "done" and row["labeled_by"] == AGENT and row["label_rule"] == "B"
    assert json.loads(row["verdicts_json"]) == [
        {"box_id": 1, "verdict": "correct", "blind": True},
        {"box_id": 3, "verdict": "correct", "blind": True},
    ]


def test_complete_leaves_a_frame_with_an_unanswered_box_pending(table, capsys):
    row = put(table)
    rmap = rmap_for(1, 3)
    run_complete(table, answers_for(rmap, "hot160", "unsure"), rmap, G, True, NOW)
    assert get(table) == row
    assert "skipped" in capsys.readouterr().out


def test_complete_dry_run_writes_nothing(table, capsys):
    row = put(table)
    rmap = rmap_for(1, 3)
    run_complete(table, answers_for(rmap, "hot160", "hot160"), rmap, G, False, NOW)
    assert get(table) == row
    assert "dry run: nothing written (use --apply)" in capsys.readouterr().out


CAMERA = "CAM-S01-A"
DAY = "2026-12-03"


def frame(table, audit_id, ts, boxes=None, **extra):
    """A pending frame of the camera captured at `ts`; boxes None leaves ai_boxes_json out."""
    row = {
        "store_id": STORE,
        "audit_id": audit_id,
        "camera_id": CAMERA,
        "status": "pending",
        "capture_timestamp": ts,
        "missed_json": "[]",
        "verdicts_json": "[]",
        **extra,
    }
    if boxes is not None:
        row["ai_boxes_json"] = json.dumps(boxes)
    table.put_item(Item=row)
    return row


def test_complete_with_a_day_finishes_its_pending_frames_without_a_box(table, capsys):
    """R15: stage 2 waits for every AUD frame of the held-out day, and a frame without a box has nothing to answer."""
    frame(table, "AUD-1", "2026-12-03T10:00:00+07:00", [])
    frame(table, "TRN-2", "2026-12-02T17:30:00+00:00")  # 00:30 on 03/12 in ICT; no ai_boxes_json
    other_day = frame(table, "AUD-3", "2026-12-03T18:00:00+00:00", [])  # 01:00 on 04/12 in ICT
    done = frame(table, "AUD-4", "2026-12-03T11:00:00+07:00", [], status="done")
    review = frame(table, "REV-5", "2026-12-03T11:00:00+07:00", [])
    assert run_complete(table, {}, [], G, False, NOW, day=DAY, camera=CAMERA) == 0
    out = capsys.readouterr().out
    assert "AUD-1 (pending): completed with 0 answers" in out and "TRN-2 (pending): completed with 0 answers" in out
    assert "2026-12-03: 2 pending AUD-/TRN- frames; 2 to complete, 0 stay pending" in out
    assert get(table, "AUD-1")["status"] == "pending"
    assert run_complete(table, {}, [], G, True, NOW, day=DAY, camera=CAMERA) == 0
    for audit_id in ("AUD-1", "TRN-2"):
        row = get(table, audit_id)
        assert row["status"] == "done" and row["labeled_by"] == AGENT and row["label_rule"] == "B"
        assert row["labeled_at"] == NOW and row["verdicts_json"] == "[]" and row["agent_answers_json"] == "{}"
    assert get(table, "AUD-3") == other_day and get(table, "AUD-4") == done and get(table, "REV-5") == review
    assert "2026-12-03: 2 pending AUD-/TRN- frames; 2 completed, 0 stay pending" in capsys.readouterr().out


def test_complete_with_a_day_lists_the_frames_that_stay_pending(table, capsys):
    two = [HIDDEN_BOX, {"box_id": 3, "sku_id": "cheese145"}]
    frame(table, "AUD-1", "2026-12-03T10:00:00+07:00", [HIDDEN_BOX])  # boxes, but no answers in the file
    frame(table, "AUD-2", "2026-12-03T10:05:00+07:00", two)  # an unsure box
    frame(table, "AUD-3", "2026-12-03T10:10:00+07:00", [HIDDEN_BOX])  # a pick it cannot place
    frame(table, "TRN-4", "2026-12-03T10:15:00+07:00", [HIDDEN_BOX])  # answered
    frame(table, "AUD-5", "2026-12-04T10:00:00+07:00", [HIDDEN_BOX])  # another day
    rmap = rmap_for(1, 3, audit_id="AUD-2") + rmap_for(1, audit_id="AUD-3") + rmap_for(1, audit_id="TRN-4")
    answers = answers_for(rmap, "hot160", "unsure", "bbq_150", "hot160")
    for apply, word in ((False, "to complete"), (True, "completed")):
        run_complete(table, answers, rmap, G, apply, NOW, day=DAY, camera=CAMERA)
        listing = capsys.readouterr().out.split(f"{DAY}: ")[1].splitlines()
        assert listing == [
            f"4 pending AUD-/TRN- frames; 1 {word}, 3 stay pending",
            "  stays pending AUD-1: no answers in the file",
            "  stays pending AUD-2: a box has no sure answer; the frame stays pending",
            "  stays pending AUD-3: refused, box 1: pick 'bbq_150' cannot be placed on this box",
        ]
    assert get(table, "TRN-4")["status"] == "done" and get(table, "AUD-1")["status"] == "pending"


class SavedMeanwhile:
    """The table, with each frame saved by a person right after the command read it."""

    def __init__(self, table):
        self.table = table

    def get_item(self, **kwargs):
        item = self.table.get_item(**kwargs)
        self.table.update_item(
            Key=kwargs["Key"],
            UpdateExpression="SET #s = :d, labeled_by = :p",
            ExpressionAttributeNames={"#s": "status"},
            ExpressionAttributeValues={":d": "done", ":p": "ann@x"},
        )
        return item

    def __getattr__(self, name):
        return getattr(self.table, name)


def test_complete_with_a_day_lists_a_frame_changed_meanwhile(table, capsys):
    frame(table, "AUD-1", "2026-12-03T10:00:00+07:00", [])
    run_complete(SavedMeanwhile(table), {}, [], G, True, NOW, day=DAY, camera=CAMERA)
    assert "  stays pending AUD-1: changed meanwhile (condition failed)" in capsys.readouterr().out
    assert get(table, "AUD-1")["labeled_by"] == "ann@x"


def test_complete_with_a_day_needs_the_camera(table, tmp_path, capsys, monkeypatch):
    row = frame(table, "AUD-1", "2026-12-03T10:00:00+07:00", [])
    assert run_complete(table, {}, [], G, True, NOW, day=DAY) == 2
    assert get(table, "AUD-1") == row and "--camera" in capsys.readouterr().err
    monkeypatch.setattr(agent_answers.boto3, "Session", no_aws)
    files = write_inputs(tmp_path, {}, [])
    for extra in (["--day", DAY], ["--day", "03/12", "--camera", CAMERA]):
        with pytest.raises(SystemExit) as exit_:
            agent_answers.main(["complete", *files, "--hidden", ",".join(sorted(G)), *extra])
        assert exit_.value.code == 2


def no_aws(*args, **kwargs):
    raise AssertionError("AWS was opened")


def write_inputs(tmp_path, answers, rmap):
    (tmp_path / "answers.json").write_text(json.dumps(answers), encoding="utf-8")
    (tmp_path / "map.json").write_text(json.dumps(rmap), encoding="utf-8")
    return ["--answers", str(tmp_path / "answers.json"), "--map", str(tmp_path / "map.json")]


def test_complete_takes_only_scoring_and_teaching_frames(table, capsys):
    ids = ("REV-1", "CMP-2", "CHK-3")
    rows = [put(table, audit_id) for audit_id in ids]
    rmap = [r for audit_id in ids for r in rmap_for(1, 3, audit_id=audit_id)]
    run_complete(table, answers_for(rmap, *["hot160", "cheese145"] * len(ids)), rmap, G, True, NOW)
    assert [get(table, audit_id) for audit_id in ids] == rows
    out = capsys.readouterr().out
    assert all(f"skipped {audit_id}: refused, " in out for audit_id in ids)


def test_merge_refuses_scoring_and_check_frames(table, capsys):
    ids = ("AUD-1", "CHK-2")
    rows = [put(table, audit_id, verdicts=[{"box_id": 1, "verdict": "not_product"}]) for audit_id in ids]
    rmap = [r for audit_id in ids for r in rmap_for(1, audit_id=audit_id)]
    run_merge(table, answers_for(rmap, "bbq150", "bbq150"), rmap, "bbq150", G, True, NOW)
    assert [get(table, audit_id) for audit_id in ids] == rows
    out = capsys.readouterr().out
    assert all(f"skipped {audit_id}: refused, " in out for audit_id in ids)


def test_a_crop_missing_from_the_map_stops_with_one_line_and_exit_2(table, tmp_path, capsys, monkeypatch):
    row = put(table)
    rmap = rmap_for(1)
    answers = {**answers_for(rmap, "bbq150"), "v0001.jpg": "bbq150"}
    assert run_merge(table, answers, rmap, "bbq150", G, True, NOW) == 2
    assert run_complete(table, answers, rmap, G, True, NOW, day=DAY, camera=CAMERA) == 2
    assert get(table) == row
    line = "error: crop 'v0001.jpg' is not in the map; nothing read or written"
    assert capsys.readouterr().err.splitlines() == [line, line]
    monkeypatch.setattr(agent_answers.boto3, "Session", no_aws)
    files = write_inputs(tmp_path, answers, rmap)
    assert agent_answers.main(["merge", *files, "--label", "bbq150", "--group", ",".join(sorted(G))]) == 2
    assert agent_answers.main(["complete", *files, "--hidden", ",".join(sorted(G))]) == 2
    assert capsys.readouterr().err.splitlines() == [line, line]


def test_complete_frame_refuses_a_pick_it_cannot_place():
    th = {"box_id": 9, "sku_id": "TMP-MLK-TH-00"}
    with pytest.raises(ValueError):
        complete_frame([HIDDEN_BOX], {1: "bbq_150"}, G)
    with pytest.raises(ValueError):
        complete_frame([QUESTION_BOX], {2: "bbq_150"}, G)
    with pytest.raises(ValueError):
        complete_frame([th], {9: "hot160"}, G)
    assert complete_frame([th], {9: "not_product"}, G) == [{"box_id": 9, "verdict": "not_product"}]


def test_complete_with_a_typo_pick_is_refused_and_leaves_the_audit_pending(table, capsys):
    row = put(table)
    rmap = rmap_for(1, 3)
    run_complete(table, answers_for(rmap, "hot160", "bbq_150"), rmap, G, True, NOW)
    assert get(table) == row
    assert "refused" in capsys.readouterr().out


def test_merge_runs_once_per_audit_so_a_rerun_keeps_a_conflict_mask(table, capsys):
    put(table, verdicts=[{"box_id": 1, "verdict": "correct", "blind": True}])
    rmap = rmap_for(1)
    answers = answers_for(rmap, "bbq150")
    run_merge(table, answers, rmap, "bbq150", G, True, NOW)
    masked = get(table)
    assert json.loads(masked["verdicts_json"]) == [{"box_id": 1, "verdict": "out_of_scope"}]
    capsys.readouterr()
    run_merge(table, answers, rmap, "bbq150", G, True, "2026-11-30T23:00:00+07:00")
    assert get(table) == masked
    assert "already merged" in capsys.readouterr().out


# fill: answers only where there is none


TH_BOX = {"box_id": 3, "sku_id": "TMP-MLK-TH-00"}
PERSONS = {"box_id": 1, "verdict": "wrong_sku", "true_sku_id": "original145"}


def test_fill_frame_keeps_stored_answers_and_adds_the_missing_ones():
    picks = {1: "bbq150", 2: "out_of_scope", 3: "TMP-MLK-TH-00"}
    out, added = fill_frame([HIDDEN_BOX, QUESTION_BOX, TH_BOX], [PERSONS], picks, G)
    assert out == [
        PERSONS,
        {"box_id": 2, "verdict": "out_of_scope"},
        {"box_id": 3, "verdict": "correct"},
    ]
    assert added == {2: "out_of_scope", 3: "TMP-MLK-TH-00"}


def test_fill_frame_leaves_a_box_without_a_pick_unanswered():
    out, added = fill_frame([HIDDEN_BOX, QUESTION_BOX, TH_BOX], [], {1: None, 3: "TMP-MLK-TH-00"}, G)
    assert out == [{"box_id": 3, "verdict": "correct"}] and added == {3: "TMP-MLK-TH-00"}


def test_fill_frame_refuses_a_pick_it_cannot_place():
    with pytest.raises(ValueError):
        fill_frame([TH_BOX], [], {3: "hot160"}, G)
    with pytest.raises(ValueError):
        fill_frame([HIDDEN_BOX], [], {1: "bbq_150"}, G)


def test_fill_with_apply_finishes_a_rejudge_frame_and_keeps_the_records(table, capsys):
    put(
        table,
        verdicts=[PERSONS],
        labeled_by="a@x",
        rejudge_requested_at=REOPENED,
        agent_answers_json='{"1":"hot160"}',
        bbq_agent_answers_json='{"1":"hot160"}',
    )
    table.update_item(
        Key={"store_id": STORE, "audit_id": "TRN-1"},
        UpdateExpression="SET ai_boxes_json = :b",
        ExpressionAttributeValues={":b": json.dumps([HIDDEN_BOX, QUESTION_BOX])},
    )
    rmap = rmap_for(1, 2)
    assert run_fill(table, answers_for(rmap, "bbq150", "out_of_scope"), rmap, G, True, NOW) == 0
    row = get(table)
    assert row["status"] == "done" and row["labeled_by"] == AGENT and row["labeled_by_before_blind"] == "a@x"
    assert row["label_rule"] == "B" and row["labeled_at"] == NOW and row["fill_answered_at"] == NOW
    assert row["agent_answers_json"] == '{"1":"hot160"}' and row["bbq_agent_answers_json"] == '{"1":"hot160"}'
    assert "bbq_answered_at" not in row and "verdicts_before_bbq_json" not in row
    assert row["fill_agent_answers_json"] == '{"2":"out_of_scope"}'
    assert json.loads(row["verdicts_json"]) == [PERSONS, {"box_id": 2, "verdict": "out_of_scope"}]
    out = capsys.readouterr().out
    assert "TRN-1 (pending): 1 answers added; 1 picks ignored (box already answered); every box answered: " in out
    assert "done under the agent's name" in out and "written 1, skipped 0" in out and "frames finished: 1" in out


def test_fill_leaves_a_frame_with_an_unanswered_box_pending_but_stores_the_new_answers(table, capsys):
    put(table, verdicts=[], labeled_by="a@x")
    rmap = rmap_for(1, 3)
    run_fill(table, answers_for(rmap, "hot160", "unsure"), rmap, G, True, NOW)
    row = get(table)
    assert row["status"] == "pending" and row["labeled_by"] == "a@x" and "label_rule" not in row
    assert json.loads(row["verdicts_json"]) == [{"box_id": 1, "verdict": "correct", "blind": True}]
    assert row["fill_agent_answers_json"] == '{"1":"hot160"}' and row["fill_answered_at"] == NOW
    out = capsys.readouterr().out
    assert "TRN-1 (pending): 1 answers added; 1 boxes still without an answer: stays pending" in out
    assert "frames finished: 0" in out


def test_fill_never_finishes_a_review_frame(table, capsys):
    put(table, "REV-1", verdicts=[], rejudge_requested_at=REOPENED)
    rmap = rmap_for(1, 3, audit_id="REV-1")
    run_fill(table, answers_for(rmap, "hot160", "cheese145"), rmap, G, True, NOW)
    row = get(table, "REV-1")
    assert row["status"] == "pending" and "labeled_by" not in row and "label_rule" not in row
    assert (
        len(json.loads(row["verdicts_json"])) == 2
        and row["fill_agent_answers_json"] == '{"1":"hot160","3":"cheese145"}'
    )
    out = capsys.readouterr().out
    assert "2 answers added; review frame: stays pending for the missed-can check" in out
    assert "frames finished: 0" in out


def test_fill_finishes_a_frame_whose_every_box_was_already_answered(table, capsys):
    both = [{"box_id": 1, "verdict": "correct", "blind": True}, {"box_id": 3, "verdict": "not_product"}]
    put(table, verdicts=both, labeled_by="a@x")
    rmap = rmap_for(1)
    run_fill(table, answers_for(rmap, "original145"), rmap, G, True, NOW)
    row = get(table)
    assert row["status"] == "done" and row["labeled_by"] == AGENT and row["label_rule"] == "B"
    assert json.loads(row["verdicts_json"]) == both and row["fill_agent_answers_json"] == "{}"
    assert "0 answers added; 1 picks ignored (box already answered); every box answered" in capsys.readouterr().out


def test_fill_dry_run_writes_nothing(table, capsys):
    row = put(table, verdicts=[{"box_id": 1, "verdict": "correct", "blind": True}])
    rmap = rmap_for(3)
    run_fill(table, answers_for(rmap, "cheese145"), rmap, G, False, NOW)
    assert get(table) == row
    out = capsys.readouterr().out
    assert "dry run: nothing written (use --apply)" in out and "frames to finish: 1" in out


def test_fill_skips_a_frame_changed_meanwhile(table):
    put(table, verdicts=[PERSONS])
    stale = get(table)
    table.update_item(
        Key={"store_id": STORE, "audit_id": "TRN-1"},
        UpdateExpression="SET verdicts_json = :v",
        ExpressionAttributeValues={":v": "[]"},
    )
    changed = get(table)
    assert not write_fill(table, stale, [PERSONS, {"box_id": 3, "verdict": "out_of_scope"}], {3: "out_of_scope"}, NOW)
    assert get(table) == changed


def test_fill_refuses_check_sheets_and_skips_frames_that_are_not_pending(table, capsys):
    chk = put(table, "CHK-1")
    done = put(table, "TRN-2", status="done")
    rmap = rmap_for(1, audit_id="CHK-1") + rmap_for(1, audit_id="TRN-2")
    run_fill(table, answers_for(rmap, "hot160", "hot160"), rmap, G, True, NOW)
    assert get(table, "CHK-1") == chk and get(table, "TRN-2") == done
    out = capsys.readouterr().out
    assert "skipped CHK-1: refused, fill takes no check (CHK-) frame" in out
    assert "skipped TRN-2 (done): status is done, not pending" in out
    assert "written 0, skipped 2" in out and "frames finished: 0" in out


# ---- review: the agent's missed-can points finish a review frame ----

FIVE = ["bbq150", "cheese145", "hot160", "original145", "sourcream150"]
ANSWERED = [{"box_id": 1, "verdict": "correct", "blind": True}, {"box_id": 3, "verdict": "not_product"}]


def review_job(*points, audit_id="REV-1"):
    return [{"audit_id": audit_id, "store_id": STORE, "points": list(points)}]


def test_missed_entries_shape_a_named_and_an_unnamed_point():
    points = [{"x": 1200, "y": 240, "sku_id": "sourcream150"}, {"x": 990.5, "y": 410}]
    out = missed_entries(points, [{"box_id": 1, "box": [100, 100, 50, 50]}], FIVE)
    assert out == [
        {"sku_id": "sourcream150", "x": 1200, "y": 240},
        {"sku_id": None, "look_alikes": FIVE, "x": 990.5, "y": 410},
    ]


def test_missed_entries_refuse_a_point_inside_a_box_a_label_outside_the_group_and_a_point_without_numbers():
    boxes = [{"box_id": 1, "box": [100, 100, 50, 50]}]
    with pytest.raises(ValueError, match="box 1"):
        missed_entries([{"x": 120, "y": 120}], boxes, FIVE)
    with pytest.raises(ValueError, match="TMP-MLK-TH-00"):
        missed_entries([{"x": 1, "y": 1, "sku_id": "TMP-MLK-TH-00"}], boxes, FIVE)
    with pytest.raises(ValueError):
        missed_entries([{"x": "a", "y": 1}], boxes, FIVE)
    with pytest.raises(ValueError):
        missed_entries([{"x": 1}], boxes, FIVE)


def test_review_with_apply_finishes_an_answered_review_frame(table):
    put(table, "REV-1", verdicts=ANSWERED, labeled_by="a@x")
    boxes = [{"box_id": 1, "box": [0, 0, 10, 10]}, {"box_id": 3, "box": [20, 0, 10, 10]}]
    table.update_item(
        Key={"store_id": STORE, "audit_id": "REV-1"},
        UpdateExpression="SET ai_boxes_json = :b",
        ExpressionAttributeValues={":b": json.dumps(boxes)},
    )
    before = get(table, "REV-1")
    run_review(table, review_job({"x": 500, "y": 40, "sku_id": "hot160"}, {"x": 90, "y": 40}), FIVE, True, NOW)
    row = get(table, "REV-1")
    want = [
        {"sku_id": "hot160", "x": 500, "y": 40},
        {"sku_id": None, "look_alikes": FIVE, "x": 90, "y": 40},
    ]
    assert row["status"] == "done" and row["labeled_by"] == AGENT and row["label_rule"] == "B"
    assert row["labeled_by_before_blind"] == "a@x" and row["misses_checked"] is True
    assert json.loads(row["missed_json"]) == want and row["agent_missed_json"] == row["missed_json"]
    assert row["verdicts_json"] == before["verdicts_json"]


def test_review_finishes_a_frame_with_no_missed_point(table):
    put(table, "REV-1", verdicts=ANSWERED)
    run_review(table, review_job(), FIVE, True, NOW)
    row = get(table, "REV-1")
    assert row["status"] == "done" and row["missed_json"] == "[]" and row["misses_checked"] is True


def test_review_skips_a_frame_with_a_box_without_an_answer(table, capsys):
    row = put(table, "REV-1", verdicts=ANSWERED[:1])
    run_review(table, review_job(), FIVE, True, NOW)
    assert get(table, "REV-1") == row
    assert "skipped REV-1 (pending): 1 boxes without an answer" in capsys.readouterr().out


def test_review_never_replaces_missed_points_already_stored(table, capsys):
    row = put(table, "REV-1", verdicts=ANSWERED, missed_json='[{"sku_id":"hot160","x":5,"y":5}]')
    run_review(table, review_job({"x": 500, "y": 40}), FIVE, True, NOW)
    assert get(table, "REV-1") == row
    assert "skipped REV-1 (pending): the frame already has missed points" in capsys.readouterr().out


def test_review_takes_review_frames_only_and_only_pending_ones(table, capsys):
    trn = put(table, "TRN-1", verdicts=ANSWERED)
    done = put(table, "REV-2", status="done", verdicts=ANSWERED)
    run_review(table, review_job(audit_id="TRN-1") + review_job(audit_id="REV-2"), FIVE, True, NOW)
    assert get(table, "TRN-1") == trn and get(table, "REV-2") == done
    out = capsys.readouterr().out
    assert "skipped TRN-1: refused, review takes review (REV-) frames only" in out
    assert "skipped REV-2 (done): status is done, not pending" in out


def test_review_dry_run_writes_nothing(table, capsys):
    row = put(table, "REV-1", verdicts=ANSWERED)
    run_review(table, review_job({"x": 500, "y": 40}, {"x": 600, "y": 40, "sku_id": "bbq150"}), FIVE, False, NOW)
    assert get(table, "REV-1") == row
    out = capsys.readouterr().out
    assert "REV-1 (pending): done with 2 missed points" in out
    assert "dry run: nothing written (use --apply)" in out and "missed points to write: 2" in out


def test_write_review_skips_a_frame_changed_meanwhile(table):
    put(table, "REV-1", verdicts=ANSWERED)
    stale = get(table, "REV-1")
    key = {"store_id": STORE, "audit_id": "REV-1"}
    table.update_item(
        Key=key, UpdateExpression="SET missed_json = :m", ExpressionAttributeValues={":m": '[{"x":1,"y":1}]'}
    )
    changed = get(table, "REV-1")
    assert not write_review(table, stale, [], NOW)
    assert get(table, "REV-1") == changed
    table.update_item(
        Key=key,
        UpdateExpression="SET missed_json = :m, verdicts_json = :v",
        ExpressionAttributeValues={":m": "[]", ":v": "[]"},
    )
    again = get(table, "REV-1")
    assert not write_review(table, {**again, "verdicts_json": json.dumps(ANSWERED)}, [], NOW)
    assert get(table, "REV-1") == again


def test_review_refuses_a_point_inside_a_box_and_leaves_the_frame_pending(table, capsys):
    row = put(table, "REV-1", verdicts=ANSWERED)
    table.update_item(
        Key={"store_id": STORE, "audit_id": "REV-1"},
        UpdateExpression="SET ai_boxes_json = :b",
        ExpressionAttributeValues={
            ":b": json.dumps([{"box_id": 1, "box": [0, 0, 10, 10]}, {"box_id": 3, "box": [20, 0, 10, 10]}])
        },
    )
    row = get(table, "REV-1")
    run_review(table, review_job({"x": 5, "y": 5}), FIVE, True, NOW)
    assert get(table, "REV-1") == row
    assert "skipped REV-1 (pending): refused, " in capsys.readouterr().out
