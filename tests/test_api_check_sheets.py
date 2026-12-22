"""API: answer keys, check sheets, the labellers' agreement and their own labels."""

from __future__ import annotations

import json
import re

import pytest
from backend_support import (
    ADMIN,
    ANN,
    BINH,
    BOTH_RIGHT,
    KEY_ANSWERS,
    TRN_14,
    TWO_BOXES,
    _answer_key,
    _audits,
    _backend,
    _call,
    _frame_to_label,
    _label,
    _nine_frames,
    _sheets,
    _table,
    _two_frames_at_14,
)
from moto import mock_aws


def _pending(api, email: str) -> dict:
    status, out = _call(api, "GET", "/v1/model/audits", query={"status": "pending", "days": "0"}, email=email)
    assert status == 200
    return out


@mock_aws
def test_an_admin_marks_a_frame_as_answer_key_and_the_key_keeps_its_answers(monkeypatch: pytest.MonkeyPatch):
    api, _ = _backend(monkeypatch)
    key_id = _answer_key(api)
    row = _audits()[key_id]
    assert (row["answer_key"], row["answer_key_by"]) == (True, ADMIN) and row["answer_key_at"]
    # blind flavours (spec 2026-11-28): the Wrong SKU on the nameless cheese145 box is stored marked blind
    key_verdicts = [KEY_ANSWERS["verdicts"][0], {**KEY_ANSWERS["verdicts"][1], "blind": True}]
    assert json.loads(row["key_verdicts_json"]) == key_verdicts
    assert json.loads(row["key_missed_json"]) == KEY_ANSWERS["missed"]
    assert _label(api, key_id, ANN)[0] == 200  # someone labels the frame again, differently
    row = _audits()[key_id]
    assert json.loads(row["verdicts_json"]) == BOTH_RIGHT["verdicts"]
    assert json.loads(row["key_verdicts_json"]) == key_verdicts
    status, out = _call(
        api, "PUT", f"/v1/model/audits/{key_id}/answer-key", groups="team_admin", body={"on": False}, email=ADMIN
    )
    assert (status, out) == (200, {"audit_id": key_id, "answer_key": False})
    row = _audits()[key_id]
    assert not {"answer_key", "answer_key_by", "answer_key_at", "key_verdicts_json", "key_missed_json"} & set(row)


@mock_aws
def test_only_an_admin_marks_an_answer_key(monkeypatch: pytest.MonkeyPatch):
    api, _ = _backend(monkeypatch)
    frame_id = _frame_to_label(8)
    assert _label(api, frame_id, ANN)[0] == 200
    for groups in ("field_team", "datagent"):
        status, _ = _call(
            api, "PUT", f"/v1/model/audits/{frame_id}/answer-key", groups=groups, body={"on": True}, email=ANN
        )
        assert status == 403
    assert "answer_key" not in _audits()[frame_id]


@mock_aws
def test_a_pending_frame_cannot_be_an_answer_key(monkeypatch: pytest.MonkeyPatch):
    api, _ = _backend(monkeypatch)
    frame_id = _frame_to_label(8)
    status, out = _call(
        api, "PUT", f"/v1/model/audits/{frame_id}/answer-key", groups="team_admin", body={"on": True}, email=ADMIN
    )
    assert (status, out["error"], out["message"]) == (
        400,
        "NOT_A_KEY_FRAME",
        "Only a labelled frame can be an answer key.",
    )
    assert _call(api, "PUT", "/v1/model/audits/TRN-NOPE/answer-key", groups="team_admin", body={"on": True})[0] == 404


@mock_aws
def test_the_tenth_frame_is_a_check_only_in_my_queue(monkeypatch: pytest.MonkeyPatch):
    api, _ = _backend(monkeypatch)
    key_id = _answer_key(api)
    for hour in range(10, 18):
        assert _label(api, _frame_to_label(hour), ANN)[0] == 200
    assert _sheets() == []  # eight frames: not yet
    assert _label(api, _frame_to_label(18), ANN)[0] == 200
    (sheet,) = _sheets()
    assert (sheet["check_of"], sheet["assigned_to"], sheet["status"]) == (key_id, ANN, "pending")
    # alone, the sheet is in no list and no count: it would be the only frame left, and so plainly a check
    assert _pending(api, ANN) == {"items": [], "counts": {"pending": 0, "done": 10, "skipped": 0}}
    waiting = _frame_to_label(19)
    mine = _pending(api, ANN)
    listed = {i["audit_id"]: (i["purpose"], i["n_boxes"]) for i in mine["items"]}
    assert set(listed) == {sheet["audit_id"], waiting} and listed[sheet["audit_id"]] == ("training", 2)
    assert mine["counts"]["pending"] == 2
    theirs = _pending(api, BINH)
    assert [i["audit_id"] for i in theirs["items"]] == [waiting] and theirs["counts"]["pending"] == 1
    path = f"/v1/model/audits/{sheet['audit_id']}"
    assert _call(api, "GET", path, email=BINH)[0] == 404
    assert _label(api, sheet["audit_id"], BINH)[0] == 404
    assert _call(api, "POST", f"{path}/skip", body={"reason": "blurry"}, email=BINH)[0] == 404
    assert _audits()[sheet["audit_id"]]["status"] == "pending"


@mock_aws
def test_the_browser_never_learns_a_frame_is_a_check(monkeypatch: pytest.MonkeyPatch):
    api, _ = _backend(monkeypatch)
    _answer_key(api)
    _nine_frames(api, ANN)
    (sheet,) = _sheets()
    status, view = _call(api, "GET", f"/v1/model/audits/{sheet['audit_id']}", email=ANN)
    assert status == 200
    assert [b["box_id"] for b in view["ai_boxes"]] == [1, 2] and view["verdicts"] == [] and view["missed"] == []
    assert view["purpose"] == "training" and view["status"] == "pending"
    told = {"check_of", "assigned_to", "answer_key", "answer_key_by", "answer_key_at", "key_verdicts", "key_missed"}
    assert not told & set(view)
    status, saved = _label(api, sheet["audit_id"], ANN)
    assert status == 200 and not told & set(saved)
    assert _pending(api, ANN)["items"] == []  # answered: it left the queue like any frame


@mock_aws
def test_a_labeller_with_no_key_left_gets_no_check_and_the_save_still_works(monkeypatch: pytest.MonkeyPatch):
    api, _ = _backend(monkeypatch)
    _answer_key(api, by=ANN)  # the only key is a frame Ann labelled and marked herself
    _nine_frames(api, ANN, groups="team_admin")
    assert _sheets() == []
    _nine_frames(api, BINH)  # the same key suits someone else
    (sheet,) = _sheets()
    assert sheet["assigned_to"] == BINH


@mock_aws
def test_saving_a_check_leaves_the_key_and_the_model_numbers_alone(monkeypatch: pytest.MonkeyPatch):
    api, _ = _backend(monkeypatch)
    key_id = _answer_key(api)
    scored = _frame_to_label(9, kind="AUD")
    assert _label(api, scored, ADMIN, groups="team_admin")[0] == 200
    _nine_frames(api, ANN)
    (sheet,) = _sheets()
    key_before = _audits()[key_id]
    _, summary_before = _call(api, "GET", "/v1/model/summary", query={"days": "0"})
    assert summary_before["n_audits"] == 1
    assert _label(api, sheet["audit_id"], ANN)[0] == 200  # Ann calls both boxes right; the key says box 2 is wrong
    rows = _audits()
    assert rows[key_id] == key_before
    done = rows[sheet["audit_id"]]
    assert (done["status"], done["labeled_by"]) == ("done", ANN)
    assert json.loads(done["verdicts_json"]) == BOTH_RIGHT["verdicts"]
    assert _call(api, "GET", "/v1/model/summary", query={"days": "0"})[1] == summary_before
    assert len(_sheets()) == 1  # answering a check is not one of the nine frames towards the next


@mock_aws
def test_a_check_cannot_be_made_an_answer_key(monkeypatch: pytest.MonkeyPatch):
    api, _ = _backend(monkeypatch)
    _answer_key(api)
    second_admin = "lead@team.vn"
    _nine_frames(api, second_admin, groups="team_admin")
    (sheet,) = _sheets()
    assert _label(api, sheet["audit_id"], second_admin, groups="team_admin")[0] == 200
    status, out = _call(
        api,
        "PUT",
        f"/v1/model/audits/{sheet['audit_id']}/answer-key",
        groups="team_admin",
        body={"on": True},
        email=second_admin,
    )
    assert (status, out["error"], out["message"]) == (400, "NOT_A_KEY_FRAME", "This frame cannot be an answer key.")


def _labellers(api, groups: str = "team_admin", email: str = ADMIN) -> tuple[int, dict]:
    return _call(api, "GET", "/v1/model/labellers", groups=groups, email=email)


@mock_aws
def test_only_an_admin_sees_the_agreement(monkeypatch: pytest.MonkeyPatch):
    api, _ = _backend(monkeypatch)
    _answer_key(api)
    for groups in ("field_team", "datagent"):
        status, out = _labellers(api, groups=groups, email=ANN)
        assert status == 403 and "rows" not in out
    status, out = _labellers(api)
    assert (status, out["rows"], out["check_every"]) == (200, [], 10)


@mock_aws
def test_a_labeller_who_follows_the_models_wrong_name_scores_lower(monkeypatch: pytest.MonkeyPatch):
    api, _ = _backend(monkeypatch)
    key_id = _answer_key(api)
    _nine_frames(api, ANN)
    (sheet,) = _sheets()
    _, before = _labellers(api)
    assert before["rows"] == []  # the sheet waits: nothing to measure yet
    assert [(k["audit_id"], k["answer_key_by"], k["sheets_done"], k["sheets_pending"]) for k in before["keys"]] == [
        (key_id, ADMIN, 0, 1)
    ]
    assert _label(api, sheet["audit_id"], ANN)[0] == 200  # both boxes "right", no missed unit marked
    _, out = _labellers(api)
    (row,) = out["rows"]
    # the key: box 1 right, box 2 is Original, one Hot can missed. Ann agrees on box 1 only: 1 of 3 units
    assert (row["labeller"], row["frames"], row["units"], row["agree"]) == (ANN, 1, 3, 1)
    assert row["agreement"] == pytest.approx(1 / 3) and re.fullmatch(r"\d{4}-W\d{2}", row["week"])
    assert [(k["sheets_done"], k["sheets_pending"]) for k in out["keys"]] == [(1, 0)]


@mock_aws
def test_agreement_is_measured_against_the_key_as_it_was_marked(monkeypatch: pytest.MonkeyPatch):
    api, _ = _backend(monkeypatch)
    key_id = _answer_key(api)
    _nine_frames(api, ANN)
    (sheet,) = _sheets()
    assert _label(api, sheet["audit_id"], ANN, KEY_ANSWERS)[0] == 200  # the very answers of the key
    assert _label(api, key_id, BINH)[0] == 200  # later someone labels the key frame again, another way
    (row,) = _labellers(api)[1]["rows"]
    assert (row["labeller"], row["units"], row["agree"], row["agreement"]) == (ANN, 3, 3, 1.0)


@mock_aws
def test_a_sheet_of_a_frame_that_is_no_longer_a_key_is_not_measured(monkeypatch: pytest.MonkeyPatch):
    api, _ = _backend(monkeypatch)
    key_id = _answer_key(api)
    _nine_frames(api, ANN)
    (sheet,) = _sheets()
    assert _label(api, sheet["audit_id"], ANN)[0] == 200
    off = _call(
        api, "PUT", f"/v1/model/audits/{key_id}/answer-key", groups="team_admin", body={"on": False}, email=ADMIN
    )
    assert off[0] == 200
    assert _labellers(api)[1] == {"rows": [], "keys": [], "check_every": 10, "without_key": [ADMIN, ANN]}


# --- "Your labels" on the Model page: what a labeller did, and whether a live version was trained with it -------


def _my_labels(api, email: str, groups: str = "field_team") -> tuple[int, dict]:
    return _call(api, "GET", "/v1/model/my-labels", groups=groups, email=email)


@mock_aws
def test_my_labels_counts_only_my_frames_and_never_a_check(monkeypatch: pytest.MonkeyPatch):
    api, _ = _backend(monkeypatch)
    _answer_key(api)  # the admin: one training frame, two boxes, one missed unit
    assert _label(api, _frame_to_label(9, kind="AUD"), ANN, KEY_ANSWERS)[0] == 200  # Ann: one scoring frame
    _nine_frames(api, ANN)  # Ann: nine training frames of two boxes, no missed unit
    (sheet,) = _sheets()
    assert _label(api, sheet["audit_id"], ANN, KEY_ANSWERS)[0] == 200  # her check: two boxes and a mark, not counted
    status, out = _my_labels(api, ANN)
    assert status == 200
    assert out == {
        "teaching": {"frames": 9, "boxes": 18, "missed": 0},
        "scoring": {"frames": 1, "boxes": 2, "missed": 1},
        "in_live_version": None,
    }
    assert _my_labels(api, ADMIN, groups="team_admin")[1]["teaching"] == {"frames": 1, "boxes": 2, "missed": 1}
    zero = {"frames": 0, "boxes": 0, "missed": 0}
    assert _my_labels(api, BINH)[1] == {"teaching": zero, "scoring": zero, "in_live_version": None}


def _system_closed(audit_id: str, verdicts: list[dict], missed: list[dict]) -> None:
    """Turns a pending frame into one the system closed: done, labelled by "keep", never looked at by a person."""
    _table("test-audits").update_item(
        Key={"store_id": "DEMO-S01", "audit_id": audit_id},
        UpdateExpression="SET #s = :done, labeled_by = :by, labeled_at = :at, keep_closed = :t, "
        "verdicts_json = :v, missed_json = :m",
        ExpressionAttributeNames={"#s": "status"},
        ExpressionAttributeValues={
            ":done": "done",
            ":by": "keep",
            ":at": "2026-11-21T09:00:00+07:00",
            ":t": True,
            ":v": json.dumps(verdicts),
            ":m": json.dumps(missed),
        },
    )


SOURCE = "TRN-CAM-S01-A-20261121-08#1"


KEPT_KEY_ANSWERS = {
    "verdicts": [{**v, "kept_from": SOURCE} for v in KEY_ANSWERS["verdicts"]],
    "missed": [{**m, "kept_from": SOURCE} for m in KEY_ANSWERS["missed"]],
}


@mock_aws
def test_my_labels_count_only_answers_i_gave(monkeypatch: pytest.MonkeyPatch):
    api, _ = _backend(monkeypatch)
    frame = _frame_to_label(10)
    mine = [{"box_id": 1, "verdict": "correct"}, {"box_id": 2, "verdict": "correct", "kept_from": SOURCE}]
    marks = [
        {"sku_id": "hot160", "x": 900, "y": 500},
        {"sku_id": "hot160", "x": 100, "y": 200, "kept_from": SOURCE},
        {"sku_id": "hot160", "x": 300, "y": 200, "kept_from": SOURCE},
    ]
    _table("test-audits").update_item(
        Key={"store_id": "DEMO-S01", "audit_id": frame},
        UpdateExpression="SET #s = :done, labeled_by = :by, verdicts_json = :v, missed_json = :m",
        ExpressionAttributeNames={"#s": "status"},
        ExpressionAttributeValues={":done": "done", ":by": ANN, ":v": json.dumps(mine), ":m": json.dumps(marks)},
    )
    zero = {"frames": 0, "boxes": 0, "missed": 0}
    assert _my_labels(api, ANN)[1]["teaching"] == {"frames": 1, "boxes": 1, "missed": 1}
    assert _my_labels(api, ANN)[1]["scoring"] == zero


@mock_aws
def test_the_system_is_not_a_labeller_on_the_website(monkeypatch: pytest.MonkeyPatch):
    api, _ = _backend(monkeypatch)
    assert _label(api, _frame_to_label(9), ANN)[0] == 200
    closed = _frame_to_label(10)
    _system_closed(closed, KEPT_KEY_ANSWERS["verdicts"], KEPT_KEY_ANSWERS["missed"])
    zero = {"frames": 0, "boxes": 0, "missed": 0}
    assert _my_labels(api, "keep")[1] == {"teaching": zero, "scoring": zero, "in_live_version": None}
    assert _my_labels(api, ANN)[1]["teaching"] == {"frames": 1, "boxes": 2, "missed": 0}
    assert _labellers(api)[1]["without_key"] == [ANN]  # "keep" is no labeller whose checks have stopped


@mock_aws
def test_the_summary_route_reports_how_much_was_kept(monkeypatch: pytest.MonkeyPatch):
    api, _ = _backend(monkeypatch)
    by_person = _frame_to_label(9, kind="AUD")
    assert _label(api, by_person, ANN, KEY_ANSWERS)[0] == 200
    status, alone = _call(api, "GET", "/v1/model/summary", query={"days": "0"})
    assert status == 200 and alone["kept"] == {"answers": 3, "kept": 0}
    by_system = _frame_to_label(10, kind="AUD")
    _system_closed(by_system, KEPT_KEY_ANSWERS["verdicts"], KEPT_KEY_ANSWERS["missed"])
    status, both = _call(api, "GET", "/v1/model/summary", query={"days": "0"})
    assert status == 200 and both["n_audits"] == 2
    assert both["kept"] == {"answers": 6, "kept": 3}
    kpis, one = both["kpis"], alone["kpis"]
    assert kpis["overall_identification_accuracy"]["n"] == 2 * one["overall_identification_accuracy"]["n"]  # names
    for name in ("unit_count_mae", "missed_sku_rate", "exact_match_rate"):  # counts: the frame a person opened
        assert kpis[name]["n"] == one[name]["n"] > 0, name
    assert both["presence"]["agree"]["n"] == alone["presence"]["agree"]["n"]
    assert "kept_from" not in json.dumps(both)


@mock_aws
def test_the_scored_view_keeps_what_scoring_needs(monkeypatch: pytest.MonkeyPatch):
    api, _ = _backend(monkeypatch)
    verdicts = [
        {"box_id": 1, "verdict": "correct", "kept_from": SOURCE},
        {"box_id": 2, "verdict": "wrong_sku", "true_sku_id": "original145", "kept_from": SOURCE},
    ]
    row = {
        "audit_id": "AUD-CAM-S01-A-20261121-09",
        "store_id": "DEMO-S01",
        "status": "done",
        "labeled_by": "keep",
        "keep_closed": True,
        "ai_boxes_json": json.dumps(TWO_BOXES),
        "verdicts_json": json.dumps(verdicts),
        "missed_json": json.dumps([{"sku_id": "hot160", "x": 900, "y": 500, "kept_from": SOURCE}]),
    }
    plain = api._scored_view(row)
    assert plain["keep_closed"] is True
    assert [v["kept_from"] for v in plain["verdicts"]] == [SOURCE, SOURCE] and plain["missed"][0]["kept_from"] == SOURCE
    # a frame that shows two releases is split first: the live release's side keeps both too
    both_drew = [{**b, "src": "both", "live_sku": b["sku_id"], "cand_sku": b["sku_id"]} for b in TWO_BOXES]
    live = api._scored_view({**row, "candidate_version": "v4", "ai_boxes_json": json.dumps(both_drew)})
    assert live["keep_closed"] is True
    assert [v["kept_from"] for v in live["verdicts"]] == [SOURCE, SOURCE] and live["missed"][0]["kept_from"] == SOURCE


@mock_aws
def test_my_labels_name_the_live_version_once_it_was_trained_with_labels(monkeypatch: pytest.MonkeyPatch):
    api, _ = _backend(monkeypatch)
    versions = _table("test-model-versions")
    versions.put_item(Item={"camera_id": "CAM-S01-A", "version_id": "#state", "live": "slide-v4", "previous": "v3"})
    live = {
        "camera_id": "CAM-S01-A",
        "version_id": "slide-v4",
        "status": "live",
        "created_at": "2026-12-08T10:00:00+07:00",
    }
    versions.put_item(Item=live)
    assert _label(api, _frame_to_label(10), ANN)[0] == 200
    assert _my_labels(api, ANN)[1]["in_live_version"] is None  # live, but not trained with people's labels
    versions.put_item(Item={**live, "decided_at": "2026-12-10T09:00:00+07:00", "label_frames": 60, "labellers": 3})
    assert _my_labels(api, ANN)[1]["in_live_version"] == {
        "version_id": "slide-v4",
        "live_since": "2026-12-10T09:00:00+07:00",
        "label_frames": 60,
    }


@mock_aws
def test_a_viewer_has_no_labels_route(monkeypatch: pytest.MonkeyPatch):
    api, _ = _backend(monkeypatch)
    assert _my_labels(api, "viewer@client.vn", groups="datagent")[0] == 403


# --- Review fixes: a check must read like any frame, and the admin must be told when checks stop ----------------


@mock_aws
def test_what_sets_a_sampled_frame_apart_from_a_check_is_not_sent_to_the_browser(monkeypatch: pytest.MonkeyPatch):
    """Every training frame the hourly rule makes carries picked_by; a check sheet never does."""
    api, ingest = _backend(monkeypatch)
    _two_frames_at_14(ingest)
    ingest.lambda_handler({"action": "sample_audits", "hour": "20261121-14"})
    assert _audits()[TRN_14]["picked_by"] == "random"
    status, view = _call(api, "GET", f"/v1/model/audits/{TRN_14}", email=ANN)
    assert status == 200 and not {"picked_by", "correction_id"} & set(view)


@mock_aws
def test_a_check_joins_the_queue_as_its_newest_frame_not_as_its_oldest(monkeypatch: pytest.MonkeyPatch):
    api, _ = _backend(monkeypatch)
    _answer_key(api)  # the key's frame was taken at 08:07, before every frame Ann labels
    _nine_frames(api, ANN)
    waiting = [_frame_to_label(19), _frame_to_label(20)]
    (sheet,) = _sheets()
    items = {i["audit_id"]: i for i in _pending(api, ANN)["items"]}
    assert set(items) == {sheet["audit_id"], *waiting}
    assert items[sheet["audit_id"]]["capture_timestamp"] < min(items[w]["capture_timestamp"] for w in waiting)
    # queue_at is when the frame entered the queue: the order the labeller gets frames in
    assert items[waiting[0]]["queue_at"] == "2026-11-21T19:59:00+07:00"
    assert items[sheet["audit_id"]]["queue_at"] > max(items[w]["queue_at"] for w in waiting)


@mock_aws
def test_a_check_of_a_scoring_frame_reads_as_one_and_is_never_scored(monkeypatch: pytest.MonkeyPatch):
    api, _ = _backend(monkeypatch)
    key_id = _frame_to_label(9, kind="AUD")
    assert _label(api, key_id, ADMIN, KEY_ANSWERS, groups="team_admin")[0] == 200
    on = _call(api, "PUT", f"/v1/model/audits/{key_id}/answer-key", groups="team_admin", body={"on": True}, email=ADMIN)
    assert on[0] == 200
    _nine_frames(api, ANN)
    (sheet,) = _sheets()
    _frame_to_label(19)  # a frame still waiting: the sheet is listed only beside one
    items = {i["audit_id"]: i["purpose"] for i in _pending(api, ANN)["items"]}
    assert items[sheet["audit_id"]] == "scoring"
    _, before = _call(api, "GET", "/v1/model/summary", query={"days": "0"})
    assert before["n_audits"] == 1
    assert _label(api, sheet["audit_id"], ANN)[0] == 200  # Ann's answers differ from the key's
    assert _call(api, "GET", "/v1/model/summary", query={"days": "0"})[1] == before


@mock_aws
def test_the_check_is_made_from_the_newest_key_that_suits(monkeypatch: pytest.MonkeyPatch):
    api, _ = _backend(monkeypatch)
    _answer_key(api, hour=7)
    newest = _answer_key(api, hour=9)
    _answer_key(api, hour=8)
    _nine_frames(api, ANN)
    (sheet,) = _sheets()
    assert sheet["check_of"] == newest


@mock_aws
def test_the_admin_is_told_who_has_no_answer_key_left(monkeypatch: pytest.MonkeyPatch):
    api, _ = _backend(monkeypatch)
    _answer_key(api)
    assert _labellers(api)[1]["without_key"] == [ADMIN]  # the admin cannot be checked on a key they made
    assert _label(api, _frame_to_label(19), BINH)[0] == 200
    assert _labellers(api)[1]["without_key"] == [ADMIN]  # Binh can still be given the key
    _nine_frames(api, ANN)
    assert len(_sheets()) == 1  # Ann got the only key: none is left for her next check
    assert _labellers(api)[1]["without_key"] == [ADMIN, ANN]
