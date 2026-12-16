"""API: the label studio with keeping off (one frame and the day strip)."""

from __future__ import annotations

import json

import label_checks
import pytest
from backend_support import (
    ADMIN,
    ANN,
    BINH,
    HOT_BOX,
    LOOK_A,
    LOOK_B,
    NO_MISSES,
    NOTHING_ELSE,
    OREO,
    OREO_ROW,
    PRIVATE,
    QUESTION_BOX,
    REVIEW,
    SLIDE,
    STUDIO_FRAME,
    STUDIO_KEYS,
    TH_BOX,
    _answer_key,
    _asked,
    _audits,
    _backend,
    _call,
    _frame_to_label,
    _review_frame,
    _save,
    _sheets,
    _stored_verdicts,
    _studio_frame,
    _table,
)
from moto import mock_aws

UNNAMED_BOX = {"box_id": 3, "sku_id": None, "conf": 0.4, "box": [130, 20, 50, 80]}


@mock_aws
def test_the_studio_view_asks_every_box_while_keeping_is_off(monkeypatch: pytest.MonkeyPatch):
    api, _ = _backend(monkeypatch)
    assert _call(api, "POST", "/v1/imports/sku-master", groups="team_admin", body={"items": [OREO_ROW]})[0] == 200
    frame = _studio_frame(STUDIO_FRAME, "07:00", [{**HOT_BOX, "look": LOOK_A}, {**TH_BOX, "look": LOOK_B}, UNNAMED_BOX])
    status, body = _call(api, "GET", f"/v1/label/frames/{frame}")
    assert status == 200
    studio = body["studio"]
    assert set(studio) == STUDIO_KEYS and studio["keeping"] is False
    assert (studio["lost"], studio["marks"], studio["check"], studio["prefill"]) == ([], [], None, [])
    assert studio["boxes"] == _asked(1, 2, 3)
    # everything the audit route serves, served the same way: the look-alike's name hidden, no look
    model = _call(api, "GET", f"/v1/model/audits/{frame}")[1]
    assert {k: v for k, v in body.items() if k not in ("products", "studio", "frame_url")} == {
        k: v for k, v in model.items() if k != "frame_url"
    }
    assert body["frame_url"] and [b["sku_id"] for b in body["ai_boxes"]] == [None, "TMP-MLK-TH-00", None]
    text = json.dumps(body)
    assert all("look" not in b for b in body["ai_boxes"]) and '"look"' not in text
    assert LOOK_A not in text and LOOK_B not in text
    products = {p["label"]: p for p in body["products"]}
    assert set(products) == {c["label"] for c in body["sku_choices"]}
    assert products["hot160"] == {
        "label": "hot160",
        "name": "Slide Hot & Spicy 160g",
        "image_url": "/images/products/slide-hot-spicy-160g.png",
    }
    assert products["oreo137"] == {"label": "oreo137", "name": OREO, "image_url": None}  # its row has no photo


@mock_aws
def test_a_review_frame_keeps_only_the_machine_answers_the_browser_may_see(monkeypatch: pytest.MonkeyPatch):
    api, _ = _backend(monkeypatch)
    status, body = _call(api, "GET", f"/v1/label/frames/{_review_frame()}")
    assert status == 200
    boxes = {b["box_id"]: b for b in body["studio"]["boxes"]}
    assert boxes[1] == {"box_id": 1, "state": "ask", "reason": "ask"}  # the machine's flavour of a look-alike: asked
    assert boxes[2] == {"box_id": 2, "state": "ask", "reason": "unsure"}
    assert boxes[3] == {"box_id": 3, "state": "kept", "answer": "TMP-MLK-TH-00", "from_time": None, "by": "machine"}
    assert body["studio"]["prefill"] == [] and [v["box_id"] for v in body["verdicts"]] == [3]
    # the machine's flavour of box 1 is nowhere; its box offers the whole group to pick from, as every Slide box does
    first = next(b for b in body["ai_boxes"] if b["box_id"] == 1)
    assert first["sku_id"] is None and first["look_alikes"] == SLIDE
    entries = [{k: v for k, v in first.items() if k != "look_alikes"}, boxes[1]]
    entries += [v for v in body["verdicts"] if v["box_id"] == 1]
    entries += [p for p in body["studio"]["prefill"] if p["box_id"] == 1]
    assert "sourcream150" not in json.dumps(entries)


@mock_aws
def test_a_comparison_frame_asks_the_boxes_the_two_versions_read_differently_as_unsure(monkeypatch):
    api, _ = _backend(monkeypatch)
    boxes = [  # both versions drew box 1 as a TH pack; box 2 they named differently, as compare.merge_boxes stores it
        {**TH_BOX, "box_id": 1, "src": "both", "live_sku": "TMP-MLK-TH-00", "cand_sku": "TMP-MLK-TH-00"},
        {**QUESTION_BOX, "box_id": 2, "src": "both", "live_sku": "hot160", "cand_sku": "cheese145"},
    ]
    frame = _studio_frame("CMP-CAM-S01-A-20261203-07", "07:00", boxes, purpose="scoring", candidate_version="v4")
    status, body = _call(api, "GET", f"/v1/label/frames/{frame}")
    assert status == 200 and body["purpose"] == "compare"
    assert body["studio"]["boxes"] == [
        {"box_id": 1, "state": "ask", "reason": "ask"},
        {"box_id": 2, "state": "ask", "reason": "unsure"},
    ]
    assert all(not PRIVATE & set(b) for b in body["ai_boxes"]) and body["ai_boxes"][1]["look_alikes"] == SLIDE


@mock_aws
def test_saving_answers_stores_the_old_shape(monkeypatch: pytest.MonkeyPatch):
    api, _ = _backend(monkeypatch)
    was_skipped = {"status": "skipped", "skip_reason": "blurry", "skip_note": "steam"}
    frame = _studio_frame(STUDIO_FRAME, "07:00", [HOT_BOX, TH_BOX], **was_skipped)
    twin = _studio_frame("AUD-CAM-S01-A-20261203-08", "08:00", [HOT_BOX, TH_BOX], **was_skipped)
    missed = [{"sku_id": "hot160", "x": 10, "y": 20}]
    answers = [{"box_id": 1, "answer": "hot160"}, {"box_id": 2, "answer": "cant_tell"}]
    status, out = _save(api, frame, answers, missed=missed)
    assert status == 200 and set(out) == {"saved", "closed", "next"} and (out["closed"], out["next"]) == ([], None)
    # the answer is the frame as the studio now serves it: done, every box asked again with its answer filled in
    view = _call(api, "GET", f"/v1/label/frames/{frame}")[1]
    assert {k: v for k, v in out["saved"].items() if k != "frame_url"} == {
        k: v for k, v in view.items() if k != "frame_url"
    }
    assert view["status"] == "done" and view["studio"]["boxes"] == _asked(1, 2)
    assert view["studio"]["prefill"] == answers
    row = _audits()[frame]
    assert row["status"] == "done" and row["misses_checked"] is True and row["label_rule"] == "B"
    assert row["labeled_by"] == "tester@datagent.io" and row["labeled_at"]
    assert json.loads(row["verdicts_json"]) == [
        {"box_id": 1, "verdict": "correct", "blind": True},
        {"box_id": 2, "verdict": "out_of_scope"},
    ]
    assert json.loads(row["missed_json"]) == missed
    # the same row as the audit route writes for the same answers sent as verdicts
    old = [{"box_id": 1, "verdict": "wrong_sku", "true_sku_id": "hot160"}, {"box_id": 2, "verdict": "out_of_scope"}]
    body = {"verdicts": old, "missed": missed, "misses_checked": True}
    assert _call(api, "PUT", f"/v1/model/audits/{twin}", body=body)[0] == 200
    twin_row = _audits()[twin]
    assert set(row) == set(twin_row) and not {"skip_reason", "skip_note"} & set(row)
    same = ("verdicts_json", "missed_json", "status", "label_rule", "misses_checked", "labeled_by")
    assert {k: row[k] for k in same} == {k: twin_row[k] for k in same}


@mock_aws
def test_a_missing_answer_is_refused_and_nothing_is_stored(monkeypatch: pytest.MonkeyPatch):
    api, _ = _backend(monkeypatch)
    frame = _studio_frame(STUDIO_FRAME, "07:00", [HOT_BOX, TH_BOX])
    status, err = _save(api, frame, [{"box_id": 1, "answer": "hot160"}])
    assert (status, err["error"]) == (400, "INVALID_ANSWERS")
    assert "box 2" in err["message"] and "box 1" not in err["message"]
    row = _audits()[frame]
    assert row["status"] == "pending" and row["verdicts_json"] == "[]" and "labeled_by" not in row


@mock_aws
def test_an_answer_the_box_cannot_take_is_refused(monkeypatch: pytest.MonkeyPatch):
    api, _ = _backend(monkeypatch)
    frame = _studio_frame(STUDIO_FRAME, "07:00", [HOT_BOX, TH_BOX, UNNAMED_BOX, QUESTION_BOX])
    # "not goods" only on a box drawn without a name; a product only from the catalogue
    wrong = [
        {"box_id": 1, "answer": "not_goods"},
        {"box_id": 2, "answer": "not_goods"},
        {"box_id": 3, "answer": "nope123"},
        {"box_id": 4, "answer": "not_goods"},
    ]
    status, err = _save(api, frame, wrong)
    assert (status, err["error"]) == (400, "INVALID_ANSWERS")
    assert all(said in err["message"] for said in ("box 1", "box 2", "box 4", "'nope123'"))
    assert "no answer" not in err["message"] and _audits()[frame]["status"] == "pending"
    right = [
        {"box_id": 1, "answer": "not_ours"},
        {"box_id": 2, "answer": "not_ours"},
        {"box_id": 3, "answer": "not_goods"},
        {"box_id": 4, "answer": "not_ours"},
    ]
    assert _save(api, frame, right)[0] == 200
    assert _stored_verdicts(frame) == [
        {"box_id": 1, "verdict": "not_product", "blind": True},
        {"box_id": 2, "verdict": "not_product"},
        {"box_id": 3, "verdict": "not_product"},
        {"box_id": 4, "verdict": "not_product", "blind": True},
    ]
    # read back, each box says what the person answered
    assert _call(api, "GET", f"/v1/label/frames/{frame}")[1]["studio"]["prefill"] == right


@mock_aws
def test_a_flavour_picked_on_a_nameless_box_is_stored_as_today(monkeypatch: pytest.MonkeyPatch):
    api, _ = _backend(monkeypatch)
    cheese = {**TH_BOX, "sku_id": "cheese145"}
    frame = _studio_frame(STUDIO_FRAME, "07:00", [HOT_BOX, cheese])
    twin = _studio_frame("AUD-CAM-S01-A-20261203-08", "08:00", [HOT_BOX, cheese])
    assert _save(api, frame, [{"box_id": 1, "answer": "hot160"}, {"box_id": 2, "answer": "original145"}])[0] == 200
    # as test_a_picked_flavour_is_stored_as_right_or_wrong_and_marked_blind stores the same picks
    assert _stored_verdicts(frame) == [
        {"box_id": 1, "verdict": "correct", "blind": True},
        {"box_id": 2, "verdict": "wrong_sku", "true_sku_id": "original145", "blind": True},
    ]
    picks = [
        {"box_id": 1, "verdict": "wrong_sku", "true_sku_id": "hot160"},
        {"box_id": 2, "verdict": "wrong_sku", "true_sku_id": "original145"},
    ]
    assert _call(api, "PUT", f"/v1/model/audits/{twin}", body={"verdicts": picks, **NO_MISSES})[0] == 200
    assert _stored_verdicts(frame) == _stored_verdicts(twin)
    # with blind flavours off the box shows its name, and the same pick is a plain Right, as the audit route stores it
    monkeypatch.setenv("LABEL_BLIND_FLAVOURS", "0")
    named = _studio_frame("AUD-CAM-S01-A-20261203-09", "09:00", [HOT_BOX, cheese])
    assert _save(api, named, [{"box_id": 1, "answer": "hot160"}, {"box_id": 2, "answer": "original145"}])[0] == 200
    assert _stored_verdicts(named) == [
        {"box_id": 1, "verdict": "correct"},
        {"box_id": 2, "verdict": "wrong_sku", "true_sku_id": "original145"},
    ]


@mock_aws
def test_a_review_frame_saved_in_the_studio_keeps_the_machine_answer_nobody_was_asked(monkeypatch: pytest.MonkeyPatch):
    api, _ = _backend(monkeypatch)
    frame = _review_frame()
    status, err = _save(api, frame, [{"box_id": 2, "answer": "original145"}])
    assert status == 400 and "box 1" in err["message"] and "box 3" not in err["message"]
    status, out = _save(api, frame, [{"box_id": 1, "answer": "sourcream150"}, {"box_id": 2, "answer": "original145"}])
    assert status == 200
    assert _stored_verdicts(frame) == [
        {"box_id": 1, "verdict": "correct", "blind": True},
        {"box_id": 2, "verdict": "wrong_sku", "true_sku_id": "original145", "blind": True},
        {"box_id": 3, "verdict": "correct"},
    ]
    # done, the frame is answered: every box is asked again with its answer filled in
    studio = out["saved"]["studio"]
    assert studio["boxes"] == _asked(1, 2, 3)
    assert studio["prefill"] == [
        {"box_id": 1, "answer": "sourcream150"},
        {"box_id": 2, "answer": "original145"},
        {"box_id": 3, "answer": "TMP-MLK-TH-00"},
    ]
    # a kept box the person answers anyway takes the person's answer
    again = _review_frame("REV-CAM-S01-A-seg-20261203-002", "07:55")
    answers = [
        {"box_id": 1, "answer": "hot160"},
        {"box_id": 2, "answer": "cant_tell"},
        {"box_id": 3, "answer": "not_ours"},
    ]
    assert _save(api, again, answers)[0] == 200
    assert _stored_verdicts(again) == [
        {"box_id": 1, "verdict": "wrong_sku", "true_sku_id": "hot160", "blind": True},
        {"box_id": 2, "verdict": "out_of_scope", "blind": True},
        {"box_id": 3, "verdict": "not_product"},
    ]


@mock_aws
def test_the_day_lists_the_cameras_frames_of_that_day_by_capture_time(monkeypatch: pytest.MonkeyPatch):
    api, _ = _backend(monkeypatch)
    frame = _studio_frame(STUDIO_FRAME, "07:00", [HOT_BOX])
    _studio_frame("TRN-CAM-S01-A-20261203-06", "06:40", [HOT_BOX], status="done")
    _review_frame()  # 06:55
    _studio_frame("TRN-CAM-S01-A-20261203-08", "08:10", [HOT_BOX], status="skipped")
    _studio_frame("TRN-CAM-S01-A-20261203-09", "09:05", [HOT_BOX], status="done", keep_closed=True)
    _studio_frame("AUD-CAM-S01-B-20261203-07", "07:00", [HOT_BOX], camera_id="CAM-S01-B")
    _studio_frame("AUD-CAM-S01-A-20261202-07", "07:00", [HOT_BOX], capture_timestamp="2026-12-02T07:00:00+07:00")
    assert _call(api, "GET", f"/v1/label/frames/{frame}")[1]["studio"]["day"] == [
        {"audit_id": "TRN-CAM-S01-A-20261203-06", "time": "06:40", "purpose": "training", "status": "done"},
        {"audit_id": REVIEW, "time": "06:55", "purpose": "review", "status": "pending"},
        {"audit_id": frame, "time": "07:00", "purpose": "scoring", "status": "pending"},
        {"audit_id": "TRN-CAM-S01-A-20261203-08", "time": "08:10", "purpose": "training", "status": "skipped"},
        {"audit_id": "TRN-CAM-S01-A-20261203-09", "time": "09:05", "purpose": "training", "status": "kept"},
    ]


def _day(api, audit_id: str, email: str) -> list[dict]:
    status, view = _call(api, "GET", f"/v1/label/frames/{audit_id}", email=email)
    assert status == 200
    return view["studio"]["day"]


@mock_aws
def test_the_day_shows_a_pending_check_in_place_of_its_key_and_only_to_its_labeller(monkeypatch: pytest.MonkeyPatch):
    api, _ = _backend(monkeypatch)
    key_id = _answer_key(api)  # TRN-CAM-S01-A-20261121-08, taken at 08:07, labelled
    answers = [{"box_id": 1, "answer": "hot160"}, {"box_id": 2, "answer": "cheese145"}]
    for hour in range(10, 19):
        assert _save(api, _frame_to_label(hour), answers, email=ANN)[0] == 200
    (sheet,) = _sheets()  # ANN's check of the key: same camera, same capture time
    labelled = [
        {"audit_id": f"TRN-CAM-S01-A-20261121-{h}", "time": f"{h}:07", "purpose": "training", "status": "done"}
        for h in range(10, 19)
    ]
    waiting = {"audit_id": sheet["audit_id"], "time": "08:07", "purpose": "training", "status": "pending"}
    key = {"audit_id": key_id, "time": "08:07", "purpose": "training", "status": "done"}
    # to its labeller the key's place holds the sheet, as a frame still waiting: on the sheet itself ...
    own = _day(api, sheet["audit_id"], ANN)
    assert key_id not in [e["audit_id"] for e in own] and [e for e in own if e["time"] == "08:07"] == [waiting]
    assert own == [waiting, *labelled]
    # ... and on any other frame of that camera and day
    other = "TRN-CAM-S01-A-20261121-10"
    assert _day(api, other, ANN) == own
    # another team member sees the key as it is and no sheet
    assert _day(api, other, BINH) == [key, *labelled]
    # once answered, the sheet stays in the key's place, as a frame its labeller saved (Ruling R35)
    assert _save(api, sheet["audit_id"], answers, email=ANN)[0] == 200
    answered = {**waiting, "status": "done"}
    assert _day(api, other, ANN) == [answered, *labelled]
    assert _day(api, sheet["audit_id"], ANN) == [answered, *labelled]
    assert _day(api, other, BINH) == [key, *labelled]


def _my_sheet(api) -> tuple[str, dict]:
    """An answer key (KEY_ANSWERS, by the admin) and ANN's check sheet of it, after ANN saved nine frames in the studio:
    (the key's audit id, the sheet's row)."""
    key_id = _answer_key(api)
    for hour in range(10, 19):
        assert _save(api, _frame_to_label(hour), MY_SHEET_ANSWERS, email=ANN)[0] == 200
    (sheet,) = _sheets()
    return key_id, sheet


# what ANN answers on her frames and her sheet: box 2 differs from the key's answer (original145)
MY_SHEET_ANSWERS = [{"box_id": 1, "answer": "hot160"}, {"box_id": 2, "answer": "cheese145"}]


OTHER = "TRN-CAM-S01-A-20261121-10"  # a frame of the key's camera and day


def _slot(day: list[dict]) -> dict:
    (entry,) = [e for e in day if e["time"] == "08:07"]  # the key's capture time
    return entry


@mock_aws
def test_the_strip_keeps_showing_my_answered_check_sheet_in_its_keys_slot(monkeypatch: pytest.MonkeyPatch):
    api, _ = _backend(monkeypatch)
    key_id, sheet = _my_sheet(api)
    assert _save(api, sheet["audit_id"], MY_SHEET_ANSWERS, email=ANN)[0] == 200
    slot = {"audit_id": sheet["audit_id"], "time": "08:07", "purpose": "training", "status": "done"}
    assert _slot(_day(api, OTHER, ANN)) == slot and key_id not in [e["audit_id"] for e in _day(api, OTHER, ANN)]
    # opened from that slot, the frame holds ANN's answers, not the key's
    status, view = _call(api, "GET", f"/v1/label/frames/{sheet['audit_id']}", email=ANN)
    assert status == 200 and view["status"] == "done"
    assert view["studio"]["boxes"] == _asked(1, 2) and view["studio"]["prefill"] == MY_SHEET_ANSWERS
    key_prefill = _call(api, "GET", f"/v1/label/frames/{key_id}", email=BINH)[1]["studio"]["prefill"]
    assert {"box_id": 2, "answer": "original145"} in key_prefill  # the key says original145 where ANN said cheese145
    assert not {"check_of", "assigned_to", "answer_key"} & set(view)


@mock_aws
def test_a_skipped_sheet_shows_as_skipped_in_its_slot(monkeypatch: pytest.MonkeyPatch):
    api, _ = _backend(monkeypatch)
    key_id, sheet = _my_sheet(api)
    path = f"/v1/model/audits/{sheet['audit_id']}/skip"
    assert _call(api, "POST", path, body={"reason": "blocked"}, email=ANN)[0] == 200
    slot = {"audit_id": sheet["audit_id"], "time": "08:07", "purpose": "training", "status": "skipped"}
    assert _slot(_day(api, OTHER, ANN)) == slot
    assert _slot(_day(api, OTHER, BINH))["audit_id"] == key_id


@mock_aws
def test_another_persons_strip_shows_the_key_itself(monkeypatch: pytest.MonkeyPatch):
    api, _ = _backend(monkeypatch)
    key_id, sheet = _my_sheet(api)
    key = {"audit_id": key_id, "time": "08:07", "purpose": "training", "status": "done"}
    assert _slot(_day(api, OTHER, BINH)) == key  # ANN's sheet waits
    assert _save(api, sheet["audit_id"], MY_SHEET_ANSWERS, email=ANN)[0] == 200
    assert _slot(_day(api, OTHER, BINH)) == key  # ANN's sheet is answered
    assert _slot(_day(api, OTHER, ADMIN)) == key


@mock_aws
def test_of_two_sheets_of_one_key_the_newest_stands_in_its_slot(monkeypatch: pytest.MonkeyPatch):
    api, _ = _backend(monkeypatch)
    key_id = _answer_key(api)
    _frame_to_label(10)
    key_row = _audits()[key_id]
    older = label_checks.sheet_for(key_row, ANN, "2026-11-22T09:00:00+07:00", "older")
    newer = label_checks.sheet_for(key_row, ANN, "2026-11-23T09:00:00+07:00", "newer")
    for row in (older, {**newer, "status": "skipped"}):
        _table("test-audits").put_item(Item=row)
    assert _slot(_day(api, OTHER, ANN)) == {
        "audit_id": newer["audit_id"],
        "time": "08:07",
        "purpose": "training",
        "status": "skipped",
    }
    # the same time: the greater audit id
    _table("test-audits").put_item(Item={**older, "sampled_at": newer["sampled_at"], "audit_id": "CHK-zz"})
    assert _slot(_day(api, OTHER, ANN))["audit_id"] == "CHK-zz"


@pytest.mark.parametrize("keeping", ["0", "1"])
@mock_aws
def test_a_done_check_sheet_opened_again_can_be_saved_and_stays_the_persons_sheet(
    monkeypatch: pytest.MonkeyPatch, keeping: str
):
    api, _ = _backend(monkeypatch)
    monkeypatch.setenv("LABEL_KEEP", keeping)
    key_id, sheet = _my_sheet(api)
    sheet_id = sheet["audit_id"]
    assert _save(api, sheet_id, MY_SHEET_ANSWERS, email=ANN)[0] == 200
    key_before = _audits()[key_id]
    # the look back sends every box again, one of them changed, and no lost result
    changed = [{"box_id": 1, "answer": "hot160"}, {"box_id": 2, "answer": "original145"}]
    status, out = _save(api, sheet_id, changed, email=ANN)
    assert status == 200 and (out["closed"], out["next"]) == ([], None)
    row = _audits()[sheet_id]
    assert (row["status"], row["labeled_by"], row["assigned_to"], row["check_of"]) == ("done", ANN, ANN, key_id)
    assert _call(api, "GET", f"/v1/label/frames/{sheet_id}", email=ANN)[1]["studio"]["prefill"] == changed
    assert _audits()[key_id] == key_before  # the key is untouched
    assert len(_sheets()) == 1  # saving a sheet again makes no new one
    assert _slot(_day(api, OTHER, ANN))["audit_id"] == sheet_id


@mock_aws
def test_check_sheets_come_and_are_answered_through_the_studio(monkeypatch: pytest.MonkeyPatch):
    api, _ = _backend(monkeypatch)
    key_id = _answer_key(api)
    answers = [{"box_id": 1, "answer": "hot160"}, {"box_id": 2, "answer": "cheese145"}]
    for hour in range(10, 18):
        assert _save(api, _frame_to_label(hour), answers, email=ANN)[0] == 200
    assert _sheets() == []  # eight frames: not yet
    assert _save(api, _frame_to_label(18), answers, email=ANN)[0] == 200
    (sheet,) = _sheets()
    assert (sheet["check_of"], sheet["assigned_to"], sheet["status"]) == (key_id, ANN, "pending")
    path = f"/v1/label/frames/{sheet['audit_id']}"
    assert _call(api, "GET", path, email=BINH)[0] == 404
    assert _save(api, sheet["audit_id"], answers, email=BINH)[0] == 404
    status, view = _call(api, "GET", path, email=ANN)
    assert status == 200 and not {"check_of", "assigned_to", "answer_key", "picked_by"} & set(view)
    assert view["studio"]["boxes"] == _asked(1, 2) and view["studio"]["prefill"] == []
    assert _save(api, sheet["audit_id"], answers, email=ANN)[0] == 200
    assert _audits()[sheet["audit_id"]]["status"] == "done"


@mock_aws
def test_a_viewer_has_no_studio_routes_and_an_unknown_frame_is_not_found(monkeypatch: pytest.MonkeyPatch):
    api, _ = _backend(monkeypatch)
    frame = _studio_frame(STUDIO_FRAME, "07:00", [TH_BOX])
    body = {"answers": [{"box_id": 2, "answer": "TMP-MLK-TH-00"}], **NOTHING_ELSE}
    for method in ("GET", "PUT"):
        assert _call(api, method, f"/v1/label/frames/{frame}", groups="datagent", body=body)[0] == 403
        status, out = _call(api, method, "/v1/label/frames/AUD-NOPE", body=body)
        assert (status, out["error"]) == (404, "NOT_FOUND")
    assert _call(api, "GET", "/v1/label/nothing")[0] == 404
    assert _audits()[frame]["status"] == "pending"


@mock_aws
def test_a_save_with_bad_marks_or_spots_nobody_asked_is_refused(monkeypatch: pytest.MonkeyPatch):
    api, _ = _backend(monkeypatch)
    frame = _studio_frame(STUDIO_FRAME, "07:00", [HOT_BOX])
    answers = [{"box_id": 1, "answer": "hot160"}]
    lone = {"sku_id": None, "look_alikes": ["TMP-MLK-TH-00"], "x": 1, "y": 1}
    cases = [
        ({"answers": None}, "lists"),
        ({"missed": [{"sku_id": "nope123", "x": 1, "y": 1}]}, "'nope123'"),
        ({"missed": [{"sku_id": "hot160", "x": "a", "y": 1}]}, "numbers x and y"),
        ({"missed": [lone]}, "missed point at (1, 1)"),
        ({"lost": [{"lost_id": "L1", "result": "gone"}]}, "lost"),
        ({"answers": [{"box_id": 9, "answer": "hot160"}, *answers]}, "box 9"),
        ({"answers": answers * 2}, "box 1 has more than one answer"),
        ({"answers": [{"box_id": 1, "answer": None}]}, "box 1 has no answer"),
    ]
    for change, said in cases:
        body = {"answers": answers, **NOTHING_ELSE, **change}
        status, err = _call(api, "PUT", f"/v1/label/frames/{frame}", body=body)
        assert (status, err["error"]) == (400, "INVALID_ANSWERS") and said in err["message"], change
    assert _audits()[frame]["status"] == "pending"
    unseen = {"sku_id": None, "look_alikes": list(reversed(SLIDE)), "x": 7, "y": 9}
    assert _save(api, frame, answers, missed=[unseen])[0] == 200
    assert json.loads(_audits()[frame]["missed_json"]) == [{"sku_id": None, "look_alikes": SLIDE, "x": 7, "y": 9}]
