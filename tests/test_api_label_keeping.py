"""API: the label studio with keeping on: kept answers, closed frames, lost spots."""

from __future__ import annotations

import json

import pytest
from backend_support import (
    ANN,
    BINH,
    KEEP_B,
    NOTHING_ELSE,
    SLIDE,
    SPOTS,
    STUDIO_DAY,
    STUDIO_KEYS,
    TH,
    _answer_key,
    _asked,
    _audits,
    _backend,
    _box,
    _but,
    _call,
    _frame_to_label,
    _home,
    _hourly,
    _just_now,
    _kept,
    _labelled,
    _put,
    _review_frame,
    _rights,
    _save,
    _sheets,
    _studio,
    _studio_frame,
    _table,
    _th,
)
from moto import mock_aws


def _untouched(audit_id: str) -> None:
    row = _audits()[audit_id]
    assert row["status"] == "pending" and row["verdicts_json"] == "[]" and row["missed_json"] == "[]"
    assert not {"labeled_by", "misses_checked", "checks_json", "lost_json"} & set(row)


@mock_aws
def test_with_keeping_on_a_later_frame_shows_kept_boxes_and_asks_only_the_new_one(monkeypatch: pytest.MonkeyPatch):
    api, _ = _backend(monkeypatch)
    monkeypatch.setenv("LABEL_KEEP", "1")
    person = [
        {"box_id": 1, "verdict": "wrong_sku", "true_sku_id": "original145", "blind": True},
        {"box_id": 2, "verdict": "correct"},
        {"box_id": 3, "verdict": "correct", "blind": True},
    ]
    _labelled(_hourly("TRN", "06:20"), "06:20", [_box(1, SPOTS[0]), _th(2, 1, KEEP_B), _box(3, SPOTS[2])], person)
    boxes = [_box(1, SPOTS[0]), _th(2, 1, KEEP_B), _box(3, SPOTS[2], KEEP_B), _box(4, SPOTS[3])]
    later = _studio_frame(_hourly("AUD", "07:00"), "07:00", boxes)
    status, view = _call(api, "GET", f"/v1/label/frames/{later}")
    assert status == 200
    studio = view["studio"]
    assert set(studio) == STUDIO_KEYS and studio["keeping"] is True
    assert studio["boxes"] == [
        _kept(1, "original145"),  # what the person picked on the earlier can, not the model's name
        _kept(2),
        {"box_id": 3, "state": "ask", "reason": "diff"},  # the same place, another look: no word of what stood there
        {"box_id": 4, "state": "ask", "reason": "new"},
    ]
    assert (studio["lost"], studio["marks"], studio["check"], studio["prefill"]) == ([], [], None, [])
    # the rest of the answer is the frame as keeping off serves it
    monkeypatch.setenv("LABEL_KEEP", "0")
    off = _call(api, "GET", f"/v1/label/frames/{later}")[1]
    assert _but(view, "studio", "frame_url") == _but(off, "studio", "frame_url")
    assert studio["day"] == off["studio"]["day"] and off["studio"]["keeping"] is False


@mock_aws
def test_the_check_box_does_not_carry_its_answer_as_kept_and_names_the_earlier_one(monkeypatch: pytest.MonkeyPatch):
    api, _ = _backend(monkeypatch)
    monkeypatch.setenv("LABEL_KEEP", "1")
    said = [TH, "TMP-MLK-TH-01", "TMP-MLK-TH-02", "TMP-MLK-VNM-01", "TMP-MLK-VNM-02"]  # five packs, five answers
    five = [_th(i + 1, i) for i in range(5)]
    verdicts = [{"box_id": 1, "verdict": "correct"}]
    verdicts += [{"box_id": i + 1, "verdict": "wrong_sku", "true_sku_id": said[i]} for i in range(1, 5)]
    first = _labelled(_hourly("TRN", "06:20"), "06:20", five, verdicts)
    frame = _studio_frame(_hourly("AUD", "07:00"), "07:00", [*five, _th(6, 5)])  # a new pack: a person opens it
    studio = _studio(api, frame)
    check = studio["check"]
    assert check in (1, 2, 3, 4, 5) and _studio(api, frame)["check"] == check  # opened again: the same box
    earlier = said[check - 1]
    assert studio["boxes"] == [
        {"box_id": check, "state": "ask", "reason": "check", "earlier": {"answer": earlier, "from_time": "06:20"}}
        if i + 1 == check
        else _kept(i + 1, said[i])
        for i in range(5)
    ] + [{"box_id": 6, "state": "ask", "reason": "new"}]
    # the person first says something else, then keeps the earlier answer: both are on record
    answers = [{"box_id": 6, "answer": TH}, {"box_id": check, "answer": earlier}]
    status, _ = _put(api, frame, answers=answers, check={"box_id": check, "first": "not_ours"})
    assert status == 200
    row = _audits()[frame]
    assert json.loads(row["checks_json"]) == [
        {
            "box_id": check,
            "earlier": earlier,
            "kept_from": f"{first}#{check}",
            "first": "not_ours",
            "same": False,
            "final": earlier,
        }
    ]
    stored = {v["box_id"]: v for v in json.loads(row["verdicts_json"])}
    assert "kept_from" not in stored[check] and "kept_from" not in stored[6]  # the person's answers
    assert all(stored[i]["kept_from"] == f"{first}#{i}" for i in range(1, 6) if i != check)


@mock_aws
def test_saving_stores_the_persons_answers_bare_and_the_kept_ones_with_kept_from(monkeypatch: pytest.MonkeyPatch):
    api, _ = _backend(monkeypatch)
    monkeypatch.setenv("LABEL_KEEP", "1")
    person = [
        {"box_id": 1, "verdict": "wrong_sku", "true_sku_id": "original145", "blind": True},
        {"box_id": 2, "verdict": "correct"},
        {"box_id": 3, "verdict": "correct"},
    ]
    shelf = [_box(1, SPOTS[0]), _th(2, 1, KEEP_B), _th(3, 2)]
    first = _labelled(_hourly("TRN", "06:20"), "06:20", shelf, person)
    frame = _studio_frame(_hourly("AUD", "07:00"), "07:00", [*shelf, _box(4, SPOTS[3])])
    assert [b["state"] for b in _studio(api, frame)["boxes"]] == ["kept", "kept", "kept", "ask"]
    # box 4 is new; box 3 the person opens and answers again
    answers = [{"box_id": 4, "answer": "cheese145"}, {"box_id": 3, "answer": "not_ours"}]
    status, out = _put(api, frame, answers=answers)
    assert status == 200 and set(out) == {"saved", "closed", "next"} and (out["closed"], out["next"]) == ([], None)
    row = _audits()[frame]
    assert json.loads(row["verdicts_json"]) == [
        # kept: stored as if the person had picked the earlier answer on this box, with where they gave it
        {"box_id": 1, "verdict": "wrong_sku", "true_sku_id": "original145", "blind": True, "kept_from": f"{first}#1"},
        {"box_id": 2, "verdict": "correct", "kept_from": f"{first}#2"},
        # the person's own answers, without a source
        {"box_id": 3, "verdict": "not_product"},
        {"box_id": 4, "verdict": "wrong_sku", "true_sku_id": "cheese145", "blind": True},
    ]
    assert (row["status"], row["misses_checked"], row["label_rule"], row["labeled_by"]) == (
        "done",
        True,
        "B",
        "tester@datagent.io",
    )
    assert row["labeled_at"] and json.loads(row["missed_json"]) == []
    assert not {"keep_closed", "checks_json", "lost_json"} & set(row)
    # the answer is the frame as the studio now serves it: done, every box asked with its answer filled in
    saved = out["saved"]["studio"]
    assert saved["keeping"] is True and saved["boxes"] == _asked(1, 2, 3, 4)
    assert saved["prefill"] == [
        {"box_id": 1, "answer": "original145"},
        {"box_id": 2, "answer": TH},
        {"box_id": 3, "answer": "not_ours"},
        {"box_id": 4, "answer": "cheese145"},
    ]


@mock_aws
def test_saving_closes_the_frames_after_it_that_have_nothing_new_and_names_the_next_one(
    monkeypatch: pytest.MonkeyPatch,
):
    api, _ = _backend(monkeypatch)
    monkeypatch.setenv("LABEL_KEEP", "1")
    shelf = [_th(1, 0), _th(2, 1, KEEP_B)]
    first = _labelled(_hourly("TRN", "06:20"), "06:20", shelf, _rights(1, 2))
    middle = _studio_frame(_hourly("AUD", "07:00"), "07:00", [*shelf, _th(3, 2)])
    third = _studio_frame(_hourly("TRN", "07:20"), "07:20", [*shelf, _th(3, 2)])
    assert _studio(api, third)["boxes"] == _asked(1, 2, 3)  # behind a frame still waiting: no plan, every box asked
    status, out = _put(api, middle, answers=[{"box_id": 3, "answer": "TMP-MLK-TH-01"}])
    assert status == 200 and out["closed"] == [third] and out["next"] is None
    row = _audits()[third]
    assert (row["status"], row["labeled_by"], row["keep_closed"]) == ("done", "keep", True)
    assert "misses_checked" not in row
    assert json.loads(row["verdicts_json"]) == [
        {"box_id": 1, "verdict": "correct", "kept_from": f"{first}#1"},
        {"box_id": 2, "verdict": "correct", "kept_from": f"{first}#2"},
        {"box_id": 3, "verdict": "wrong_sku", "true_sku_id": "TMP-MLK-TH-01", "kept_from": f"{middle}#3"},
    ]
    assert out["saved"]["studio"]["day"][-1] == {
        "audit_id": third,
        "time": "07:20",
        "purpose": "training",
        "status": "kept",
    }
    # on another camera a frame with something new stops the walk, and the save names it as the next one
    cam = "CAM-S01-B"
    _labelled(_hourly("TRN", "06:20", cam), "06:20", shelf, _rights(1, 2), camera_id=cam)
    saved = _studio_frame(_hourly("AUD", "07:00", cam), "07:00", [*shelf, _th(3, 2)], camera_id=cam)
    closes = _studio_frame(_hourly("TRN", "07:20", cam), "07:20", [*shelf, _th(3, 2)], camera_id=cam)
    waits = _studio_frame(_hourly("AUD", "08:00", cam), "08:00", [*shelf, _th(3, 2), _th(4, 3)], camera_id=cam)
    behind = _studio_frame(_hourly("TRN", "08:20", cam), "08:20", [*shelf, _th(3, 2), _th(4, 3)], camera_id=cam)
    status, out = _put(api, saved, answers=[{"box_id": 3, "answer": TH}])
    assert (status, out["closed"], out["next"]) == (200, [closes], waits)
    assert _audits()[behind]["status"] == "pending" and _audits()[waits]["status"] == "pending"


@mock_aws
def test_a_lost_spot_answered_still_becomes_a_mark_with_the_old_product(monkeypatch: pytest.MonkeyPatch):
    api, _ = _backend(monkeypatch)
    monkeypatch.setenv("LABEL_KEEP", "1")
    first = _labelled(_hourly("TRN", "06:20"), "06:20", [_th(1, 0), _th(2, 1, KEEP_B, "TMP-MLK-TH-01")], _rights(1, 2))
    frame = _studio_frame(_hourly("AUD", "07:00"), "07:00", [_th(1, 0)])  # the second pack has no box here now
    later = _studio_frame(_hourly("TRN", "07:20"), "07:20", [_th(1, 0)])
    spot = f"{first}#2"
    studio = _studio(api, frame)
    assert studio["lost"] == [
        {"lost_id": spot, "box": [200, 100, 40, 60], "answer": "TMP-MLK-TH-01", "from_time": "06:20"}
    ]
    assert studio["boxes"] == [_kept(1)]
    status, out = _put(api, frame, lost=[{"lost_id": spot, "result": "still"}])
    assert status == 200
    row = _audits()[frame]
    mark = {"sku_id": "TMP-MLK-TH-01", "x": 220, "y": 130, "kept_from": spot}  # the centre of the old box
    assert json.loads(row["missed_json"]) == [mark]
    assert json.loads(row["lost_json"]) == [  # the earlier answer and where a person gave it, on record
        {"lost_id": spot, "box": [200, 100, 40, 60], "answer": "TMP-MLK-TH-01", "kept_from": spot, "result": "still"}
    ]
    assert "checks_json" not in row
    # from there it is a kept mark: the next frame has nothing new and closes with it
    assert out["closed"] == [later] and json.loads(_audits()[later]["missed_json"]) == [mark]


@mock_aws
def test_a_save_that_misses_a_lost_spots_result_is_refused(monkeypatch: pytest.MonkeyPatch):
    api, _ = _backend(monkeypatch)
    monkeypatch.setenv("LABEL_KEEP", "1")
    first = _labelled(_hourly("TRN", "06:20"), "06:20", [_th(1, 0), _th(2, 1, KEEP_B)], _rights(1, 2))
    frame = _studio_frame(_hourly("AUD", "07:00"), "07:00", [_th(1, 0)])
    status, err = _put(api, frame)
    assert (status, err["error"]) == (409, "PLAN_CHANGED") and f"{first}#2" in err["message"]
    _untouched(frame)


@mock_aws
def test_a_save_against_an_old_plan_answers_409_and_stores_nothing(monkeypatch: pytest.MonkeyPatch):
    api, _ = _backend(monkeypatch)
    monkeypatch.setenv("LABEL_KEEP", "1")
    _labelled(_hourly("TRN", "06:20"), "06:20", [_th(1, 0), _th(2, 1, KEEP_B)], _rights(1, 2))
    earlier = _studio_frame(_hourly("AUD", "07:00"), "07:00", [_th(1, 0), _th(2, 1, KEEP_B), _th(3, 2)])
    frame = _studio_frame(_hourly("TRN", "07:20"), "07:20", [_th(1, 0), _th(2, 2)])  # the pack at SPOTS[1] is gone
    # opened while the frame before it waits: no plan, every box asked and no lost spot
    opened = _studio(api, frame)
    assert opened["boxes"] == _asked(1, 2) and opened["lost"] == []
    # meanwhile someone saves the frame before it: this frame now has a plan with a spot that has no box here
    status, out = _call(
        api,
        "PUT",
        f"/v1/label/frames/{earlier}",
        body={"answers": [{"box_id": 3, "answer": TH}], **NOTHING_ELSE},
        email=BINH,
    )
    assert (status, out["closed"], out["next"]) == (200, [], frame)
    before = _audits()[frame]
    # the answers made for what was opened do not cover that plan: refused, nothing stored
    status, err = _put(api, frame, answers=[{"box_id": 1, "answer": TH}, {"box_id": 2, "answer": TH}])
    assert (status, err["error"]) == (409, "PLAN_CHANGED")
    assert _audits()[frame] == before
    _untouched(frame)


@mock_aws
def test_skipping_a_frame_lets_the_next_one_close_and_says_which_closed_and_what_waits(monkeypatch: pytest.MonkeyPatch):
    api, _ = _backend(monkeypatch)
    monkeypatch.setenv("LABEL_KEEP", "1")
    shelf = [_th(1, 0), _th(2, 1, KEEP_B)]
    first = _labelled(_hourly("TRN", "06:20"), "06:20", shelf, _rights(1, 2))
    blurry = _studio_frame(_hourly("AUD", "07:00"), "07:00", [*shelf, _th(3, 2)])
    after = _studio_frame(_hourly("TRN", "07:20"), "07:20", shelf)
    waits = _studio_frame(_hourly("AUD", "08:00"), "08:00", [*shelf, _th(3, 3)])  # something new: a person's
    status, body = _call(api, "POST", f"/v1/model/audits/{blurry}/skip", body={"reason": "blurry"})
    assert status == 200 and (body["audit_id"], body["status"], body["skip_reason"]) == (blurry, "skipped", "blurry")
    # as a save answers them: the frames the skip let close, and the first one after it that really waits
    assert (body["closed"], body["next"]) == ([after], waits) and "saved" not in body
    row = _audits()[after]
    assert (row["status"], row["labeled_by"], row["keep_closed"]) == ("done", "keep", True)
    assert [v["kept_from"] for v in json.loads(row["verdicts_json"])] == [f"{first}#1", f"{first}#2"]
    # nothing waits after the last frame
    status, body = _call(api, "POST", f"/v1/model/audits/{waits}/skip", body={"reason": "blocked"})
    assert (status, body["closed"], body["next"]) == (200, [], None)


@mock_aws
def test_the_skips_answer_keeps_its_shape_with_keeping_off_and_for_a_frame_that_is_not_hourly(
    monkeypatch: pytest.MonkeyPatch,
):
    api, _ = _backend(monkeypatch)
    shelf = [_th(1, 0), _th(2, 1, KEEP_B)]
    _labelled(_hourly("TRN", "06:20"), "06:20", shelf, _rights(1, 2))
    blurry = _studio_frame(_hourly("AUD", "07:00"), "07:00", [*shelf, _th(3, 2)])
    after = _studio_frame(_hourly("TRN", "07:20"), "07:20", shelf)
    status, body = _call(api, "POST", f"/v1/model/audits/{blurry}/skip", body={"reason": "blurry"})
    assert status == 200 and body["audit_id"] == blurry and not {"saved", "closed", "next"} & set(body)
    assert _audits()[after]["status"] == "pending"  # keeping off: nothing closed
    monkeypatch.setenv("LABEL_KEEP", "1")
    status, body = _call(api, "POST", f"/v1/model/audits/{_review_frame()}/skip", body={"reason": "blurry"})
    assert status == 200 and not {"closed", "next"} & set(body)


@mock_aws
def test_listing_pending_frames_first_closes_what_can_be_closed(monkeypatch: pytest.MonkeyPatch):
    api, _ = _backend(monkeypatch)
    monkeypatch.setenv("LABEL_KEEP", "1")
    shelf = [_th(1, 0), _th(2, 1, KEEP_B)]
    _labelled(_hourly("TRN", "06:20"), "06:20", shelf, _rights(1, 2))
    closable = _studio_frame(_hourly("AUD", "07:00"), "07:00", shelf)  # sampled after the save: nothing new
    waits = _studio_frame(_hourly("TRN", "07:20"), "07:20", [*shelf, _th(3, 2)])
    status, listed = _call(api, "GET", "/v1/model/audits", query={"status": "pending", "days": "0"})
    assert status == 200 and [i["audit_id"] for i in listed["items"]] == [waits]
    assert listed["counts"] == {"pending": 1, "done": 2, "skipped": 0}
    assert _audits()[closable]["keep_closed"] is True
    # the opening page walks every camera's days the same way first, and says keeping is on
    cam = "CAM-S01-B"
    _labelled(_hourly("TRN", "06:20", cam), "06:20", shelf, _rights(1, 2), camera_id=cam)
    other = _studio_frame(_hourly("AUD", "07:00", cam), "07:00", shelf, camera_id=cam)
    home = _home(api)
    assert home["keeping"] is True and home["camera_id"] == "CAM-S01-A"
    assert _audits()[other]["keep_closed"] is True
    assert [j["audit_ids"] for j in home["jobs"]] == [[waits]]
    assert _home(api, camera_id=cam)["jobs"] == []


@mock_aws
def test_with_keeping_on_the_worklist_counts_only_what_will_be_asked(monkeypatch: pytest.MonkeyPatch):
    api, _ = _backend(monkeypatch)
    key_id = _answer_key(api)
    answers = [{"box_id": 1, "answer": "hot160"}, {"box_id": 2, "answer": "cheese145"}]
    for hour in range(10, 19):
        assert _save(api, _frame_to_label(hour), answers, email=ANN)[0] == 200
    (sheet,) = _sheets()
    sheet_boxes = len(json.loads(sheet["ai_boxes_json"]))
    # the sheet joins the shelf job of the day it entered the queue: the day of the frames, not of the wall clock
    _table("test-audits").update_item(
        Key={"store_id": "DEMO-S01", "audit_id": sheet["audit_id"]},
        UpdateExpression="SET sampled_at = :s",
        ExpressionAttributeValues={":s": f"{STUDIO_DAY}T09:00:00+07:00"},
    )
    shelf = [_th(1, 0), _th(2, 1, KEEP_B)]
    _labelled(_hourly("TRN", "06:20"), "06:20", shelf, _rights(1, 2))
    same = _studio_frame(_hourly("AUD", "07:00"), "07:00", shelf)
    new = _studio_frame(_hourly("TRN", "08:00"), "08:00", [*shelf, _th(3, 2)])
    # keeping off: every box of both frames, and the sheet's
    off = [j for j in _home(api, email=ANN)["jobs"] if sheet["audit_id"] in j["audit_ids"]]
    assert [(j["boxes"], j["asks"], j["kept"], j["closed"]) for j in off] == [(2 + 3 + sheet_boxes,) * 2 + (0, 0)]
    monkeypatch.setenv("LABEL_KEEP", "1")
    (job,) = [j for j in _home(api, email=ANN)["jobs"] if sheet["audit_id"] in j["audit_ids"]]
    # the first frame closed by itself on the opening: only the third frame (one new box) waits, and the sheet
    assert _audits()[same]["keep_closed"] is True and job["audit_ids"] == [new, sheet["audit_id"]]
    assert (job["boxes"], job["kept"], job["asks"], job["closed"], job["about"]) == (
        3 + sheet_boxes,
        2,
        1 + sheet_boxes,
        0,
        False,
    )
    assert job["asks"] < job["boxes"] and job["kept"] > 0 and job["minutes"] == 1
    assert "look" not in json.dumps(job) and "kept_from" not in json.dumps(job) and key_id not in json.dumps(job)


@mock_aws
def test_with_label_keep_lost_0_no_lost_spot_is_served(monkeypatch: pytest.MonkeyPatch):
    api, _ = _backend(monkeypatch)
    monkeypatch.setenv("LABEL_KEEP", "1")
    first = _labelled(_hourly("TRN", "06:20"), "06:20", [_th(1, 0), _th(2, 1, KEEP_B)], _rights(1, 2))
    frame = _studio_frame(_hourly("AUD", "07:00"), "07:00", [_th(1, 0)])
    assert [s["lost_id"] for s in _studio(api, frame)["lost"]] == [f"{first}#2"]
    monkeypatch.setenv("LABEL_KEEP_LOST", "0")
    studio = _studio(api, frame)
    assert studio["keeping"] is True and studio["lost"] == [] and studio["boxes"] == [_kept(1)]
    status, err = _put(api, frame, lost=[{"lost_id": f"{first}#2", "result": "gone"}])  # a spot it does not ask
    assert (status, err["error"]) == (409, "PLAN_CHANGED")
    assert _put(api, frame)[0] == 200
    row = _audits()[frame]
    assert "lost_json" not in row and json.loads(row["missed_json"]) == []
    assert [v["kept_from"] for v in json.loads(row["verdicts_json"])] == [f"{first}#1"]


@mock_aws
def test_with_keeping_off_the_same_frames_ask_every_box(monkeypatch: pytest.MonkeyPatch):
    api, _ = _backend(monkeypatch)
    shelf = [_th(1, 0), _th(2, 1, KEEP_B)]
    _labelled(_hourly("TRN", "06:20"), "06:20", shelf, _rights(1, 2))
    frame = _studio_frame(_hourly("AUD", "07:00"), "07:00", [*shelf, _th(3, 2)])
    cam = "CAM-S01-B"
    _labelled(_hourly("TRN", "06:20", cam), "06:20", shelf, _rights(1, 2), camera_id=cam)
    closable = _studio_frame(_hourly("AUD", "07:00", cam), "07:00", shelf, camera_id=cam)
    for value in (None, "0", "true"):  # only "1" turns keeping on
        if value is None:
            monkeypatch.delenv("LABEL_KEEP", raising=False)
        else:
            monkeypatch.setenv("LABEL_KEEP", value)
        studio = _studio(api, frame)
        assert studio["keeping"] is False and studio["boxes"] == _asked(1, 2, 3)
        assert (studio["lost"], studio["marks"], studio["check"], studio["prefill"]) == ([], [], None, [])
        assert _call(api, "GET", "/v1/model/audits", query={"days": "0"})[0] == 200
        assert _home(api)["keeping"] is False
        assert _audits()[closable]["status"] == "pending"
    status, err = _put(api, frame, answers=[{"box_id": 3, "answer": TH}])
    assert (status, err["error"]) == (400, "INVALID_ANSWERS") and "box 1" in err["message"]
    status, out = _put(api, frame, answers=[{"box_id": i, "answer": TH} for i in (1, 2, 3)])
    assert (status, out["closed"], out["next"]) == (200, [], None)
    assert all("kept_from" not in v for v in json.loads(_audits()[frame]["verdicts_json"]))


@mock_aws
def test_a_coverage_mismatch_is_409_and_a_content_error_is_400(monkeypatch: pytest.MonkeyPatch):
    api, _ = _backend(monkeypatch)
    monkeypatch.setenv("LABEL_KEEP", "1")
    first = _labelled(_hourly("TRN", "06:20"), "06:20", [_th(1, 0), _th(2, 1, KEEP_B)], _rights(1, 2))
    frame = _studio_frame(_hourly("AUD", "07:00"), "07:00", [_th(1, 0), _box(2, SPOTS[2])])  # a new can; one lost
    spot = f"{first}#2"
    answers, lost = [{"box_id": 2, "answer": "hot160"}], [{"lost_id": spot, "result": "gone"}]
    mismatches = [
        {"answers": []},  # the asked box
        {"lost": []},  # the lost spot
        {"lost": [*lost, {"lost_id": f"{first}#9", "result": "gone"}]},  # a spot this plan does not have
    ]
    for change in mismatches:
        status, err = _put(api, frame, **{"answers": answers, "lost": lost, **change})
        assert (status, err["error"]) == (409, "PLAN_CHANGED"), change
    content = [
        ({"answers": [{"box_id": 2, "answer": "nope123"}]}, "'nope123'"),
        ({"answers": [{"box_id": 2, "answer": "not_goods"}]}, "box 2 cannot be not goods"),
        ({"answers": [*answers, {"box_id": [2], "answer": "hot160"}]}, "box [2] is not in this frame"),
        ({"lost": [{"lost_id": spot, "result": "maybe"}]}, "still, gone or other"),
        ({"lost": [{"lost_id": spot, "result": "other"}]}, "a product"),
        ({"lost": [{"lost_id": spot, "result": "other", "answer": "nope123"}]}, "a product"),
        ({"lost": [*lost, *lost]}, "more than one result"),
        ({"lost": ["gone"]}, "lost"),
        ({"missed": [{"sku_id": "hot160", "x": "a", "y": 1}]}, "numbers x and y"),
        ({"check": {"box_id": 1, "first": 5}}, "check"),
    ]
    for change, said in content:
        status, err = _put(api, frame, **{"answers": answers, "lost": lost, **change})
        assert (status, err["error"]) == (400, "INVALID_ANSWERS") and said in err["message"], change
    _untouched(frame)
    # with keeping off the same missing answer is the 400 it always was
    monkeypatch.setenv("LABEL_KEEP", "0")
    status, err = _put(api, frame, answers=[])
    assert (status, err["error"]) == (400, "INVALID_ANSWERS")
    monkeypatch.setenv("LABEL_KEEP", "1")
    assert _put(api, frame, answers=answers, lost=lost)[0] == 200
    row = _audits()[frame]
    assert json.loads(row["missed_json"]) == []  # gone: nothing stored for that can
    assert json.loads(row["lost_json"]) == [
        {"lost_id": spot, "box": [200, 100, 40, 60], "answer": TH, "kept_from": spot, "result": "gone"}
    ]


@mock_aws
def test_a_kept_mark_the_person_leaves_keeps_its_source_and_one_they_remove_is_gone(monkeypatch: pytest.MonkeyPatch):
    api, _ = _backend(monkeypatch)
    monkeypatch.setenv("LABEL_KEEP", "1")
    dawn = _labelled(_hourly("TRN", "05:50"), "05:50", [_th(1, 0)], _rights(1))
    left = {"sku_id": "TMP-MLK-TH-01", "x": 600, "y": 130}
    group = {"sku_id": None, "look_alikes": SLIDE, "x": 700, "y": 130}
    removed = {"sku_id": "TMP-MLK-TH-02", "x": 800, "y": 130}
    missed = [left, {**group, "kept_from": f"{dawn}#4"}, {**removed, "kept_from": "AUD-CAM-S01-A-20261202-23"}]
    first = _labelled(_hourly("AUD", "06:20"), "06:20", [_th(1, 0)], _rights(1), missed=missed)
    frame = _studio_frame(_hourly("TRN", "07:00"), "07:00", [_th(1, 0), _th(2, 2)])  # a pack at a new place
    assert _studio(api, frame)["marks"] == [
        {**left, "kept": True, "from_time": "06:20"},
        {**group, "kept": True, "from_time": "05:50"},
        {**removed, "kept": True, "from_time": None},  # kept from a frame of another day: no time to show
    ]
    # the person leaves two of them, removes the third, and marks two cans of their own: one where the removed one
    # was, but another product
    mine = [{"sku_id": TH, "x": 900, "y": 130}, {"sku_id": TH, "x": 800, "y": 130}]
    assert _put(api, frame, answers=[{"box_id": 2, "answer": TH}], missed=[left, group, *mine])[0] == 200
    assert json.loads(_audits()[frame]["missed_json"]) == [
        {**left, "kept_from": first},
        {**group, "kept_from": f"{dawn}#4"},
        *mine,
    ]


@mock_aws
def test_a_lost_spot_answered_other_stores_the_chosen_product_without_a_source(monkeypatch: pytest.MonkeyPatch):
    api, _ = _backend(monkeypatch)
    monkeypatch.setenv("LABEL_KEEP", "1")
    first = _labelled(_hourly("TRN", "06:20"), "06:20", [_th(1, 0), _th(2, 1, KEEP_B)], _rights(1, 2))
    frame = _studio_frame(_hourly("AUD", "07:00"), "07:00", [_th(1, 0)])
    spot = f"{first}#2"
    for wrong in ({}, {"answer": "nope123"}, {"answer": "not_ours"}):  # "other" takes a product of the catalogue
        status, err = _put(api, frame, lost=[{"lost_id": spot, "result": "other", **wrong}])
        assert (status, err["error"]) == (400, "INVALID_ANSWERS"), wrong
    _untouched(frame)
    status, _ = _put(api, frame, lost=[{"lost_id": spot, "result": "other", "answer": "TMP-MLK-TH-02"}])
    assert status == 200
    row = _audits()[frame]
    assert json.loads(row["missed_json"]) == [{"sku_id": "TMP-MLK-TH-02", "x": 220, "y": 130}]
    record = {"lost_id": spot, "box": [200, 100, 40, 60], "answer": TH, "kept_from": spot}
    assert json.loads(row["lost_json"]) == [{**record, "result": "other", "other": "TMP-MLK-TH-02"}]


@mock_aws
def test_a_right_given_with_the_name_shown_on_a_look_alike_box_is_asked_again(monkeypatch: pytest.MonkeyPatch):
    api, _ = _backend(monkeypatch)
    monkeypatch.setenv("LABEL_KEEP", "1")
    # box 1: "Slide Hot & Spicy" called Right while its name was shown (the old audit route, or a machine): a mask,
    # nothing about the flavour (Ruling R24); box 2: the same can picked blind; box 3: a TH pack, whose name is shown
    shown = [{"box_id": 1, "verdict": "correct"}, {"box_id": 2, "verdict": "correct", "blind": True}, *_rights(3)]
    shelf = [_box(1, SPOTS[0]), _box(2, SPOTS[1], KEEP_B), _th(3, 2)]
    _labelled(_hourly("TRN", "06:20"), "06:20", shelf, shown)
    frame = _studio_frame(_hourly("AUD", "07:00"), "07:00", shelf)
    view = _call(api, "GET", f"/v1/label/frames/{frame}")[1]
    boxes = view["studio"]["boxes"]
    assert boxes == [{"box_id": 1, "state": "ask", "reason": "new"}, _kept(2, "hot160"), _kept(3)]
    served = next(b for b in view["ai_boxes"] if b["box_id"] == 1)
    entries = [{k: v for k, v in served.items() if k != "look_alikes"}, boxes[0]]
    entries += [v for v in view["verdicts"] if v["box_id"] == 1] + view["studio"]["marks"] + view["studio"]["lost"]
    assert "hot160" not in json.dumps(entries)
    # nor is the frame closed by the walk: it waits for a person to name that can
    assert _call(api, "GET", "/v1/model/audits", query={"days": "0"})[0] == 200
    assert _audits()[frame]["status"] == "pending"


@mock_aws
def test_a_malformed_row_in_the_day_does_not_break_the_frame(monkeypatch: pytest.MonkeyPatch, capsys):  # R25
    api, _ = _backend(monkeypatch)
    monkeypatch.setenv("LABEL_KEEP", "1")
    shelf = [_th(1, 0), _th(2, 1, KEEP_B)]
    no_place = json.dumps([{"box_id": 1, "sku_id": TH}])
    # camera -> what the 06:40 row holds that cannot be a frame, that row's status, and what any route that reads the
    # row itself answers for it, with keeping on or off (the plain audit route gives the same)
    bad_rows = {
        "CAM-S01-A": ({"verdicts_json": "[1]"}, "done", 500),  # a verdict that is no object
        "CAM-S01-B": ({"ai_boxes_json": '{"a": 1}'}, "done", 500),  # boxes that are no list
        "CAM-S01-C": ({"missed_json": json.dumps([{"sku_id": TH, "y": 130}])}, "done", 200),  # a mark without x
        "CAM-S01-D": ({"ai_boxes_json": no_place}, "done", 200),  # a box without a place
        "CAM-S01-E": ({"ai_boxes_json": no_place}, "pending", 200),  # unreadable and still waiting
        # JSON that does not parse, labelled just now: the opening page reads it (M9: it reads the frames labelled in
        # its last days, whatever today's date)
        "CAM-S01-F": ({"verdicts_json": "[{broken", "labeled_at": _just_now()}, "done", 400),
    }
    days = {}
    for cam, (bad, status, _) in bad_rows.items():
        _labelled(_hourly("TRN", "06:20", cam), "06:20", shelf, _rights(1, 2), camera_id=cam)
        bad_id = _hourly("AUD", "06:40", cam)
        if status == "done":
            _labelled(bad_id, "06:40", shelf, _rights(1, 2), camera_id=cam, **bad)
        else:
            _studio_frame(bad_id, "06:40", shelf, camera_id=cam, **bad)
        frame = _studio_frame(_hourly("TRN", "07:00", cam), "07:00", [*shelf, _th(3, 2)], camera_id=cam)
        closable = _studio_frame(_hourly("AUD", "07:20", cam), "07:20", [*shelf, _th(3, 2)], camera_id=cam)
        days[cam] = (bad_id, frame, closable)
    capsys.readouterr()
    # the queue and the opening page walk every one of these days first
    assert _call(api, "GET", "/v1/model/audits", query={"days": "0"})[0] == 200
    assert _call(api, "GET", "/v1/label/home")[0] == 200
    for cam, (_, frame, closable) in days.items():
        # the rest of the day keeps keeping: the good frame's answers are kept and only the new pack is asked
        studio = _studio(api, frame)
        new = {"box_id": 3, "state": "ask", "reason": "new"}
        assert studio["keeping"] is True and studio["boxes"] == [_kept(1), _kept(2), new], cam
        status, out = _put(api, frame, answers=[{"box_id": 3, "answer": TH}])
        assert (status, out["closed"], out["next"]) == (200, [closable], None), cam
    for cam, (bad_id, _, _) in days.items():
        # the row itself, and its camera's opening page, answer as they do with keeping off: nothing of it is keeping's
        path = f"/v1/label/frames/{bad_id}"
        on, home_on = _call(api, "GET", path), _call(api, "GET", "/v1/label/home", query={"camera_id": cam})
        monkeypatch.setenv("LABEL_KEEP", "0")
        off, home_off = _call(api, "GET", path), _call(api, "GET", "/v1/label/home", query={"camera_id": cam})
        plain = _call(api, "GET", f"/v1/model/audits/{bad_id}")[0]
        monkeypatch.setenv("LABEL_KEEP", "1")
        assert on[0] == off[0] == plain == bad_rows[cam][2], cam
        if on[0] == 200:
            assert on[1]["studio"] == {**off[1]["studio"], "keeping": True}
            assert _but(on[1], "studio", "frame_url") == _but(off[1], "studio", "frame_url")
        else:
            assert on[1] == off[1]
        # the home parses every waiting row and every row labelled in its last days
        assert home_on[0] == home_off[0] == (400 if cam == "CAM-S01-F" else 200), cam
    logged = [json.loads(line) for line in capsys.readouterr().out.splitlines() if line.startswith("{")]
    named = [entry["keep_row_unreadable"] for entry in logged if "keep_row_unreadable" in entry]
    assert set(named) == {bad_id for bad_id, _, _ in days.values()}


@mock_aws
def test_a_kept_answer_shows_the_time_a_person_gave_it_also_through_a_closed_frame(monkeypatch: pytest.MonkeyPatch):
    api, _ = _backend(monkeypatch)
    monkeypatch.setenv("LABEL_KEEP", "1")
    five = [_th(i + 1, i) for i in range(5)]
    _labelled(_hourly("TRN", "06:20"), "06:20", five, _rights(1, 2, 3, 4, 5))  # a person answers at 06:20
    closes = _studio_frame(_hourly("AUD", "06:40"), "06:40", five)
    assert _call(api, "GET", "/v1/model/audits", query={"days": "0"})[0] == 200
    assert _audits()[closes]["keep_closed"] is True  # kept and closed at 06:40
    frame = _studio_frame(_hourly("TRN", "07:10"), "07:10", [*five, _th(6, 5)])
    studio = _studio(api, frame)
    check = studio["check"]
    assert check in (1, 2, 3, 4, 5)
    for entry in studio["boxes"][:5]:  # the newest answer at each place is the 06:40 one, given at 06:20
        shown = entry["earlier"] if entry["box_id"] == check else entry
        assert shown["from_time"] == "06:20", entry
