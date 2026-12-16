"""API: keeping after the fact: frames saved again, look-backs, stale saves, the worklist estimate."""

from __future__ import annotations

import json
import re

import boto3
import pytest
from backend_support import (
    BINH,
    HOT_BOX,
    KEEP_B,
    NOTHING_ELSE,
    REVIEW,
    SLIDE,
    SPOTS,
    STUDIO_DAY,
    STUDIO_FRAME,
    TH,
    _asked,
    _audits,
    _backend,
    _box,
    _but,
    _call,
    _home,
    _hourly,
    _just_now,
    _kept,
    _labelled,
    _put,
    _review_frame,
    _rights,
    _stored_verdicts,
    _studio,
    _studio_frame,
    _table,
    _th,
)
from moto import mock_aws


@mock_aws
def test_a_frame_without_a_plan_is_served_as_with_keeping_off(monkeypatch: pytest.MonkeyPatch):
    api, _ = _backend(monkeypatch)
    _labelled(_hourly("TRN", "06:20"), "06:20", [_th(1, 0), _th(2, 1)], _rights(1, 2))
    review = _review_frame()  # 06:55, a "?" can and two the machine accepted
    touched = _studio_frame(_hourly("AUD", "07:00"), "07:00", [_th(1, 0), _th(2, 1)], _rights(1))  # holds an answer
    off = {audit_id: _call(api, "GET", f"/v1/label/frames/{audit_id}")[1] for audit_id in (review, touched)}
    monkeypatch.setenv("LABEL_KEEP", "1")
    for audit_id in (review, touched):
        on = _call(api, "GET", f"/v1/label/frames/{audit_id}")[1]
        assert on["studio"] == {**off[audit_id]["studio"], "keeping": True}
        assert _but(on, "studio", "frame_url") == _but(off[audit_id], "studio", "frame_url")
    assert off[touched]["studio"]["boxes"] == _asked(1, 2)
    assert off[touched]["studio"]["prefill"] == [{"box_id": 1, "answer": TH}]
    # and its save asks every box, as with keeping off
    status, err = _put(api, touched, answers=[{"box_id": 2, "answer": TH}])
    assert (status, err["error"]) == (400, "INVALID_ANSWERS") and "box 1" in err["message"]


@mock_aws
def test_the_look_and_the_source_never_reach_the_browser(monkeypatch: pytest.MonkeyPatch):
    api, _ = _backend(monkeypatch)
    monkeypatch.setenv("LABEL_KEEP", "1")
    person = [{"box_id": 1, "verdict": "wrong_sku", "true_sku_id": "original145", "blind": True}, *_rights(2, 3)]
    mark = {"sku_id": TH, "x": 900, "y": 130}
    shelf = [_box(1, SPOTS[0]), _th(2, 1, KEEP_B)]
    first = _labelled(_hourly("TRN", "06:20"), "06:20", [*shelf, _th(3, 4)], person, missed=[mark])
    frame = _studio_frame(_hourly("AUD", "07:00"), "07:00", [*shelf, _th(3, 2)])  # SPOTS[4] lost, SPOTS[2] new
    after = _studio_frame(_hourly("TRN", "07:20"), "07:20", [*shelf, _th(3, 2)])
    opened = _call(api, "GET", f"/v1/label/frames/{frame}")[1]
    assert opened["studio"]["marks"] and opened["studio"]["lost"]
    lost = [{"lost_id": f"{first}#3", "result": "still"}]
    status, saved = _put(api, frame, answers=[{"box_id": 3, "answer": TH}], lost=lost, missed=[mark])
    assert status == 200 and saved["closed"] == [after]
    answers = [
        opened,
        saved,
        _call(api, "GET", f"/v1/label/frames/{after}")[1],
        _call(api, "GET", f"/v1/model/audits/{after}")[1],
        _call(api, "GET", f"/v1/model/audits/{frame}")[1],
        _call(api, "GET", "/v1/model/audits", query={"days": "0"})[1],
        _home(api),
    ]
    for answer in answers:
        text = json.dumps(answer)
        assert '"look"' not in text and "kept_from" not in text
    # while the table holds both
    row = _audits()[after]
    assert (
        "kept_from" in row["verdicts_json"] and "kept_from" in row["missed_json"] and '"look"' in row["ai_boxes_json"]
    )


# --- A corrected source answer, and the save of a frame already done (plan 2026-12-03-label-studio, Task 17) --------


def _list_walk(api) -> None:
    """GET /model/audits, which with keeping on first closes every frame the system can close."""
    assert _call(api, "GET", "/v1/model/audits", query={"days": "0"})[0] == 200


@mock_aws
def test_saving_a_done_frame_again_moves_what_was_kept_from_it(monkeypatch: pytest.MonkeyPatch, capsys):
    api, _ = _backend(monkeypatch)
    monkeypatch.setenv("LABEL_KEEP", "1")
    shelf = [_box(1, SPOTS[0]), _th(2, 1, KEEP_B)]  # box 1 a Slide can the model named hot160, shown as "?"
    first = _studio_frame(_hourly("TRN", "06:20"), "06:20", shelf)
    kept = [_studio_frame(_hourly(kind, hhmm), hhmm, shelf) for kind, hhmm in (("AUD", "06:40"), ("TRN", "07:10"))]
    answers = [{"box_id": 1, "answer": "hot160"}, {"box_id": 2, "answer": TH}]
    status, out = _put(api, first, answers=answers)
    assert (status, out["closed"]) == (200, kept)
    before = {audit_id: _audits()[audit_id] for audit_id in kept}
    # 06:20 opened again from the day strip: done, every box asked, its answers filled in; box 1 is corrected
    studio = _studio(api, first)
    assert studio["boxes"] == _asked(1, 2) and studio["prefill"] == answers
    capsys.readouterr()
    status, out = _put(api, first, answers=[{"box_id": 1, "answer": "original145"}, answers[1]])
    assert (status, out["closed"], out["next"]) == (200, [], None)
    # one line says which sources were corrected, so a save that dies before they are followed can be finished by hand
    logged = [json.loads(line) for line in capsys.readouterr().out.splitlines() if line.startswith("{")]
    assert [entry for entry in logged if "keep_corrected" in entry] == [
        {"keep_corrected": first, "sources": [f"{first}#1"]}
    ]
    for audit_id in kept:
        row, old = _audits()[audit_id], before[audit_id]
        (one, two), (old_one, old_two) = json.loads(row["verdicts_json"]), json.loads(old["verdicts_json"])
        assert api.keep.answer_of(shelf[0], old_one) == "hot160"
        assert api.keep.answer_of(shelf[0], one) == "original145"  # it follows its source ...
        assert one["kept_from"] == old_one["kept_from"] == f"{first}#1"  # ... which it still names
        assert json.dumps(two) == json.dumps(old_two) and two["kept_from"] == f"{first}#2"  # the rest as it was
        # still the system's frame: who closed it, when, under which rule and with which marks did not move
        assert _but(row, "verdicts_json") == _but(old, "verdicts_json") and row["labeled_by"] == "keep"
    assert _stored_verdicts(first) == [  # the frame corrected holds the person's answers, without a source
        {"box_id": 1, "verdict": "wrong_sku", "true_sku_id": "original145", "blind": True},
        {"box_id": 2, "verdict": "correct"},
    ]


@mock_aws
def test_a_frame_the_system_closed_saved_by_a_person_is_theirs(monkeypatch: pytest.MonkeyPatch):
    api, _ = _backend(monkeypatch)
    monkeypatch.setenv("LABEL_KEEP", "1")
    shelf = [_th(1, 0), _th(2, 1, KEEP_B), _box(3, SPOTS[2])]
    person = [*_rights(1, 2), {"box_id": 3, "verdict": "wrong_sku", "true_sku_id": "cheese145", "blind": True}]
    mark = {"sku_id": "TMP-MLK-TH-02", "x": 900, "y": 130}
    first = _labelled(_hourly("TRN", "06:20"), "06:20", shelf, person, missed=[mark])
    closed = _studio_frame(_hourly("AUD", "06:40"), "06:40", shelf)
    after = _studio_frame(_hourly("TRN", "07:10"), "07:10", shelf)
    _list_walk(api)
    system, stored = _audits()[closed], _stored_verdicts(closed)
    assert (system["labeled_by"], system["keep_closed"]) == ("keep", True) and "misses_checked" not in system
    assert [v["kept_from"] for v in stored] == [f"{first}#1", f"{first}#2", f"{first}#3"]
    following = _audits()[after]
    assert following["keep_closed"] is True
    # a person opens it from the day strip: every box asked, the kept answers filled in, the kept mark shown
    view = _call(api, "GET", f"/v1/label/frames/{closed}")[1]
    prefill = [{"box_id": 1, "answer": TH}, {"box_id": 2, "answer": TH}, {"box_id": 3, "answer": "cheese145"}]
    assert view["studio"]["boxes"] == _asked(1, 2, 3) and view["studio"]["prefill"] == prefill
    assert view["missed"] == [mark]
    # they leave boxes 1 and 3 and the mark as they are, change box 2, and mark a can of their own
    mine = {"sku_id": TH, "x": 1000, "y": 130}
    answers = [prefill[0], {"box_id": 2, "answer": "TMP-MLK-TH-01"}, prefill[2]]
    status, out = _put(api, closed, answers=answers, missed=[*view["missed"], mine])
    assert (status, out["closed"], out["next"]) == (200, [], None)
    row = _audits()[closed]
    assert (row["status"], row["labeled_by"], row["misses_checked"], row["label_rule"]) == (
        "done",
        "tester@datagent.io",
        True,
        "B",
    )
    assert "keep_closed" not in row
    assert json.loads(row["verdicts_json"]) == [
        stored[0],  # left alone: still the kept answer, naming where a person gave it
        {"box_id": 2, "verdict": "wrong_sku", "true_sku_id": "TMP-MLK-TH-01"},  # changed: the person's, no source
        stored[2],
    ]
    assert json.loads(row["missed_json"]) == [{**mark, "kept_from": first}, mine]
    # box 2 was itself kept: the frame after it, kept from the same 06:20 answer, is not touched
    assert _audits()[after] == following
    # and the day strip no longer shows the frame as kept
    assert [d["status"] for d in out["saved"]["studio"]["day"] if d["audit_id"] == closed] == ["done"]


@mock_aws
def test_a_stale_save_on_a_frame_the_system_just_closed_is_409(monkeypatch: pytest.MonkeyPatch):
    api, _ = _backend(monkeypatch)
    monkeypatch.setenv("LABEL_KEEP", "1")
    first = _labelled(_hourly("TRN", "06:20"), "06:20", [_th(1, 0), _th(2, 1, KEEP_B, "TMP-MLK-TH-01")], _rights(1, 2))
    frame = _studio_frame(_hourly("AUD", "06:40"), "06:40", [_th(1, 0)])  # the second pack has no box here now
    spot = f"{first}#2"
    opened = _studio(api, frame)
    assert opened["boxes"] == [_kept(1)] and [s["lost_id"] for s in opened["lost"]] == [spot]
    # meanwhile 06:20 is corrected: that pack was not ours, so 06:40 has nothing left to ask and the system closes it
    status, out = _put(api, first, answers=[{"box_id": 1, "answer": TH}, {"box_id": 2, "answer": "not_ours"}])
    assert (status, out["closed"]) == (200, [frame])
    before = _audits()[frame]
    assert before["keep_closed"] is True
    # the browser still showing the 06:40 it opened saves what it showed: refused, nothing stored
    status, err = _put(api, frame, lost=[{"lost_id": spot, "result": "still"}])
    assert (status, err["error"]) == (409, "PLAN_CHANGED") and "box 1" in err["message"]
    assert _audits()[frame] == before


@mock_aws
def test_the_kept_answers_follow_before_the_walk_so_a_frame_the_correction_frees_closes(
    monkeypatch: pytest.MonkeyPatch,
):
    api, _ = _backend(monkeypatch)
    monkeypatch.setenv("LABEL_KEEP", "1")
    shelf = [_th(1, 0), _th(2, 1, KEEP_B, "TMP-MLK-TH-01")]
    first = _labelled(_hourly("TRN", "06:20"), "06:20", shelf, _rights(1, 2))
    kept = _studio_frame(_hourly("AUD", "06:40"), "06:40", shelf)
    _list_walk(api)
    assert _audits()[kept]["keep_closed"] is True
    frame = _studio_frame(_hourly("TRN", "07:10"), "07:10", [_th(1, 0)])  # the second pack has no box here now
    assert [s["lost_id"] for s in _studio(api, frame)["lost"]] == [f"{kept}#2"]  # asked from what 06:40 kept
    # 06:20 corrected: that pack was not ours. 06:40 follows first, so the walk sees nothing left to ask at 07:10
    status, out = _put(api, first, answers=[{"box_id": 1, "answer": TH}, {"box_id": 2, "answer": "not_ours"}])
    assert (status, out["closed"], out["next"]) == (200, [frame], None)
    assert _stored_verdicts(kept)[1] == {"box_id": 2, "verdict": "not_product", "kept_from": f"{first}#2"}
    assert [v["kept_from"] for v in _stored_verdicts(frame)] == [f"{first}#1"]
    assert json.loads(_audits()[frame]["missed_json"]) == [] and "lost_json" not in _audits()[frame]


@mock_aws
def test_a_persons_save_always_clears_keep_closed(monkeypatch: pytest.MonkeyPatch):
    api, _ = _backend(monkeypatch)
    monkeypatch.setenv("LABEL_KEEP", "1")
    shelf = [_th(1, 0), _th(2, 1, KEEP_B)]
    _labelled(_hourly("TRN", "06:20"), "06:20", shelf, _rights(1, 2))
    # the planned path: a person has 06:40 open (nothing new in it: every box kept) and saves it, and the list's walk
    # closes it between the server's read of the plan and its write
    racing = _studio_frame(_hourly("AUD", "06:40"), "06:40", shelf)
    assert _studio(api, racing)["boxes"] == [_kept(1), _kept(2)]
    planned_save = api._planned_save

    def closed_meanwhile(audit, *args):
        _list_walk(api)
        assert _audits()[audit["audit_id"]]["keep_closed"] is True
        return planned_save(audit, *args)

    monkeypatch.setattr(api, "_planned_save", closed_meanwhile)
    assert _put(api, racing)[0] == 200
    monkeypatch.setattr(api, "_planned_save", planned_save)
    # rows that carry keep_closed and wait again (reopened after the system closed them): the studio's save and the
    # old audit route
    reopened = {"labeled_by": "keep", "keep_closed": True}
    studio = _studio_frame(_hourly("TRN", "07:10"), "07:10", shelf, **reopened)
    old_route = _studio_frame(_hourly("AUD", "07:40"), "07:40", shelf, **reopened)
    assert _put(api, studio, answers=[{"box_id": 1, "answer": TH}, {"box_id": 2, "answer": TH}])[0] == 200
    body = {"verdicts": _rights(1, 2), "missed": [], "misses_checked": True}
    assert _call(api, "PUT", f"/v1/model/audits/{old_route}", body=body)[0] == 200
    for audit_id in (racing, studio, old_route):
        row = _audits()[audit_id]
        assert "keep_closed" not in row, audit_id
        assert (row["status"], row["labeled_by"], row["misses_checked"]) == ("done", "tester@datagent.io", True)


@mock_aws
def test_a_skip_clears_keep_closed(monkeypatch: pytest.MonkeyPatch):
    api, _ = _backend(monkeypatch)
    monkeypatch.setenv("LABEL_KEEP", "1")
    shelf = [_th(1, 0), _th(2, 1, KEEP_B)]
    _labelled(_hourly("TRN", "06:20"), "06:20", shelf, _rights(1, 2))
    closed = [_studio_frame(_hourly(kind, hhmm), hhmm, shelf) for kind, hhmm in (("AUD", "06:40"), ("TRN", "07:10"))]
    _list_walk(api)
    assert all(_audits()[audit_id]["keep_closed"] is True for audit_id in closed)
    for audit_id, keeping in zip(closed, ("1", "0"), strict=True):  # with keeping on and off
        monkeypatch.setenv("LABEL_KEEP", keeping)
        status, body = _call(api, "POST", f"/v1/model/audits/{audit_id}/skip", body={"reason": "blurry"})
        assert (status, body["status"]) == (200, "skipped")
        row = _audits()[audit_id]
        assert "keep_closed" not in row, keeping
        assert (row["status"], row["labeled_by"], row["skip_reason"]) == ("skipped", "tester@datagent.io", "blurry")


@mock_aws
def test_with_keeping_off_a_done_frame_saves_as_before(monkeypatch: pytest.MonkeyPatch):
    api, _ = _backend(monkeypatch)
    monkeypatch.setenv("LABEL_KEEP", "1")
    shelf = [_box(1, SPOTS[0]), _th(2, 1, KEEP_B)]
    first = _studio_frame(_hourly("TRN", "06:20"), "06:20", shelf)
    kept = _studio_frame(_hourly("AUD", "06:40"), "06:40", shelf)
    answers = [{"box_id": 1, "answer": "hot160"}, {"box_id": 2, "answer": TH}]
    assert _put(api, first, answers=answers)[1]["closed"] == [kept]
    could_close = _studio_frame(_hourly("TRN", "07:10"), "07:10", shelf)  # sampled since, nothing new in it
    monkeypatch.setenv("LABEL_KEEP", "0")
    before = _audits()[kept]
    # an answer missing is the 400 it always was
    status, err = _put(api, first, answers=answers[1:])
    assert (status, err["error"]) == (400, "INVALID_ANSWERS") and "box 1" in err["message"]
    # the correction is stored and what was kept from it follows it (I6); nothing is closed and nothing is walked
    status, out = _put(api, first, answers=[{"box_id": 1, "answer": "original145"}, answers[1]])
    assert (status, out["closed"], out["next"]) == (200, [], None)
    assert _stored_verdicts(first)[0] == {
        "box_id": 1,
        "verdict": "wrong_sku",
        "true_sku_id": "original145",
        "blind": True,
    }
    one, two = _stored_verdicts(kept)
    assert api.keep.answer_of(shelf[0], one) == "original145" and one["kept_from"] == f"{first}#1"
    assert two == json.loads(before["verdicts_json"])[1]
    assert _but(_audits()[kept], "verdicts_json") == _but(before, "verdicts_json")  # still the system's frame
    assert _audits()[could_close]["status"] == "pending"
    # the frame the system closed, saved by a person: theirs, and what they left alone is still the kept answer
    followed = _audits()[kept]
    status, out = _put(api, kept, answers=[{"box_id": 1, "answer": "original145"}, answers[1]])
    assert (status, out["closed"], out["next"]) == (200, [], None)
    row = _audits()[kept]
    assert "keep_closed" not in row and (row["labeled_by"], row["misses_checked"]) == ("tester@datagent.io", True)
    assert row["verdicts_json"] == followed["verdicts_json"]
    assert _audits()[could_close]["status"] == "pending"


@mock_aws
def test_correcting_a_review_frames_answer_moves_what_was_kept_from_it_without_a_walk(monkeypatch: pytest.MonkeyPatch):
    api, _ = _backend(monkeypatch)
    monkeypatch.setenv("LABEL_KEEP", "1")
    shelf = [_th(1, 0), _th(2, 1, KEEP_B)]
    review = _labelled(REVIEW, "06:20", shelf, _rights(1, 2), purpose="review")  # a done review frame gives too
    kept = _studio_frame(_hourly("AUD", "06:40"), "06:40", shelf)
    _list_walk(api)
    assert [v["kept_from"] for v in _stored_verdicts(kept)] == [f"{review}#1", f"{review}#2"]
    could_close = _studio_frame(_hourly("TRN", "07:10"), "07:10", shelf)  # sampled since, nothing new in it
    status, out = _put(api, review, answers=[{"box_id": 1, "answer": TH}, {"box_id": 2, "answer": "TMP-MLK-TH-01"}])
    assert (status, out["closed"], out["next"]) == (200, [], None)  # a review frame's save walks nothing, as before
    two = {"box_id": 2, "verdict": "wrong_sku", "true_sku_id": "TMP-MLK-TH-01", "kept_from": f"{review}#2"}
    assert _stored_verdicts(kept) == [{"box_id": 1, "verdict": "correct", "kept_from": f"{review}#1"}, two]
    assert _audits()[could_close]["status"] == "pending"


# --- The whole-branch review's fix wave (final-findings.md) ------------------------------------------------------------

TH1 = "TMP-MLK-TH-01"


class _Watched:
    """The DynamoDB resource, where the audits table keeps every get_item's arguments and the ids every query brings
    back, and counts its scans."""

    def __init__(self, ddb):
        self.ddb, self.gets, self.queried, self.scans = ddb, [], [], 0

    def Table(self, name):  # noqa: N802 - the boto3 name
        table = self.ddb.Table(name)
        if name != "test-audits":
            return table
        watch = self

        class Audits:
            def __getattr__(self, attr):
                return getattr(table, attr)

            def get_item(self, **kwargs):
                watch.gets.append(kwargs)
                return table.get_item(**kwargs)

            def query(self, **kwargs):
                resp = table.query(**kwargs)
                watch.queried += [item["audit_id"] for item in resp.get("Items", [])]
                return resp

            def scan(self, **kwargs):
                watch.scans += 1
                return table.scan(**kwargs)

        return Audits()


def _watch(api, monkeypatch: pytest.MonkeyPatch) -> _Watched:
    real = api._clients
    watched: dict[str, _Watched] = {}

    def clients():
        s3, ddb = real()
        watched.setdefault("w", _Watched(ddb))
        watched["w"].ddb = ddb
        return s3, watched["w"]

    monkeypatch.setattr(api, "_clients", clients)
    clients()
    return watched["w"]


@mock_aws
def test_a_look_back_saved_after_its_frame_changed_is_refused_and_stores_nothing(monkeypatch: pytest.MonkeyPatch):
    api, _ = _backend(monkeypatch)
    monkeypatch.setenv("LABEL_KEEP", "1")
    shelf = [_th(1, 0), _th(2, 1, KEEP_B)]
    first = _labelled(_hourly("TRN", "06:20"), "06:20", shelf, _rights(1, 2))
    second = _studio_frame(_hourly("AUD", "07:00"), "07:00", shelf)
    third = _studio_frame(_hourly("TRN", "07:20"), "07:20", [*shelf, _th(3, 2)])  # waits: something new
    _home(api)  # the walk closes `second`
    assert _audits()[second]["keep_closed"] is True
    # Binh opens `second` from the day strip: a finished frame carries the version of its stored answers
    opened = _studio(api, second)
    version = opened["version"]
    assert re.fullmatch(r"[0-9a-f]{16}", version) and _studio(api, second)["version"] == version
    assert "verdicts_json" not in json.dumps(opened) and "kept_from" not in json.dumps(opened)
    # meanwhile Ann corrects box 1 of `first`, and the kept answer follows into `second`
    assert _put(api, first, answers=[{"box_id": 1, "answer": TH1}, {"box_id": 2, "answer": TH}])[0] == 200
    before = _audits()[second]
    # Binh saves the look back unchanged, with the answers read before the correction: refused, nothing stored
    body = {"answers": opened["prefill"], **NOTHING_ELSE, "version": version}
    status, err = _call(api, "PUT", f"/v1/label/frames/{second}", body=body, email=BINH)
    assert (status, err["error"]) == (409, "FRAME_CHANGED")
    assert _audits()[second] == before
    assert _studio(api, third)["boxes"][0] == _kept(1, TH1)  # what waits keeps the corrected answer
    # read again: the answers as they are now, under another version; saved with it, the frame is Binh's
    again = _studio(api, second)
    assert again["version"] != version and again["prefill"][0] == {"box_id": 1, "answer": TH1}
    body = {"answers": again["prefill"], **NOTHING_ELSE, "version": again["version"]}
    assert _call(api, "PUT", f"/v1/label/frames/{second}", body=body, email=BINH)[0] == 200
    row = _audits()[second]
    assert row["labeled_by"] == BINH and "keep_closed" not in row
    one = {"box_id": 1, "verdict": "wrong_sku", "true_sku_id": TH1, "kept_from": f"{first}#1"}
    assert _stored_verdicts(second)[0] == one  # left alone: still the answer kept from Ann's correction


@mock_aws
def test_only_a_finished_frame_has_a_version_and_a_body_without_one_saves_as_before(monkeypatch: pytest.MonkeyPatch):
    api, _ = _backend(monkeypatch)  # keeping off: the version is checked all the same
    frame = _studio_frame(_hourly("AUD", "07:00"), "07:00", [_th(1, 0)])
    assert "version" not in _studio(api, frame)
    # a waiting frame has no version: one sent with its save is not looked at
    assert _put(api, frame, answers=[{"box_id": 1, "answer": TH}], version="0123456789abcdef")[0] == 200
    version = _studio(api, frame)["version"]
    assert _put(api, frame, answers=[{"box_id": 1, "answer": TH1}], version=version)[0] == 200  # the current one
    before = _audits()[frame]
    status, err = _put(api, frame, answers=[{"box_id": 1, "answer": TH}], version=version)  # now an old one
    assert (status, err["error"]) == (409, "FRAME_CHANGED") and _audits()[frame] == before
    # a body without a version (the old website never calls this route) is saved as today
    assert _put(api, frame, answers=[{"box_id": 1, "answer": TH}])[0] == 200
    assert _stored_verdicts(frame) == [{"box_id": 1, "verdict": "correct"}]
    # a skipped frame is finished too
    skipped = _studio_frame(_hourly("TRN", "07:20"), "07:20", [_th(1, 0)], status="skipped", skip_reason="blurry")
    assert re.fullmatch(r"[0-9a-f]{16}", _studio(api, skipped)["version"])


@mock_aws
def test_the_studios_save_decides_on_the_row_read_strongly_consistent(monkeypatch: pytest.MonkeyPatch):  # M3
    api, _ = _backend(monkeypatch)
    monkeypatch.setenv("LABEL_KEEP", "1")
    shelf = [_th(1, 0), _th(2, 1, KEEP_B)]
    _labelled(_hourly("TRN", "06:20"), "06:20", shelf, _rights(1, 2))
    frame = _studio_frame(_hourly("AUD", "07:00"), "07:00", [*shelf, _th(3, 2)])  # box 3 is new: asked
    ddb = boto3.resource("dynamodb", region_name="ap-southeast-1")
    stale = api._find_audit(ddb, frame)  # pending: what a scan made just before Ann's save can still return
    assert _put(api, frame, answers=[{"box_id": 3, "answer": TH}])[0] == 200  # Ann's save
    before = _audits()[frame]
    find = api._find_audit
    monkeypatch.setattr(api, "_find_audit", lambda d, audit_id: stale if audit_id == frame else find(d, audit_id))
    watch = _watch(api, monkeypatch)
    body = {"answers": [{"box_id": 3, "answer": TH1}], **NOTHING_ELSE}  # made for the frame while it waited
    status, err = _call(api, "PUT", f"/v1/label/frames/{frame}", body=body, email=BINH)
    # the row read by its key says the frame is done: a done frame is asked in full, so the body is for another state
    assert (status, err["error"]) == (409, "PLAN_CHANGED") and _audits()[frame] == before
    assert watch.gets[0] == {"Key": {"store_id": "DEMO-S01", "audit_id": frame}, "ConsistentRead": True}


@mock_aws
def test_a_correction_made_while_keeping_is_off_reaches_the_answers_kept_from_it(monkeypatch: pytest.MonkeyPatch):
    api, _ = _backend(monkeypatch)
    monkeypatch.setenv("LABEL_KEEP", "1")
    shelf = [_th(1, 0), _th(2, 1, KEEP_B)]
    first = _labelled(_hourly("TRN", "06:20"), "06:20", shelf, _rights(1, 2))
    second = _studio_frame(_hourly("AUD", "07:00"), "07:00", shelf)
    could_close = _studio_frame(_hourly("TRN", "07:20"), "07:20", [*shelf, _th(3, 2)])
    _home(api)
    assert _audits()[second]["keep_closed"] is True
    monkeypatch.setenv("LABEL_KEEP", "0")
    status, out = _put(api, first, answers=[{"box_id": 1, "answer": TH1}, {"box_id": 2, "answer": TH}])
    assert (status, out["closed"], out["next"]) == (200, [], None)
    assert _stored_verdicts(second) == [
        {"box_id": 1, "verdict": "wrong_sku", "true_sku_id": TH1, "kept_from": f"{first}#1"},
        {"box_id": 2, "verdict": "correct", "kept_from": f"{first}#2"},
    ]
    row = _audits()[second]
    assert (row["labeled_by"], row["keep_closed"]) == ("keep", True)  # still the system's
    assert _audits()[could_close]["status"] == "pending"  # nothing planned or closed


@mock_aws
def test_with_keeping_off_a_save_reads_the_day_only_to_follow_its_own_changed_answers(monkeypatch: pytest.MonkeyPatch):
    api, _ = _backend(monkeypatch)
    reads = []
    day_frames = api.keep_store.day_frames
    monkeypatch.setattr(api.keep_store, "day_frames", lambda table, *day: reads.append(day) or day_frames(table, *day))
    frame = _studio_frame(_hourly("TRN", "06:20"), "06:20", [_th(1, 0)])
    mark = {"sku_id": TH, "x": 900, "y": 500}
    assert _put(api, frame, answers=[{"box_id": 1, "answer": TH}], missed=[mark])[0] == 200  # a first save
    assert _put(api, frame, answers=[{"box_id": 1, "answer": TH}], missed=[mark])[0] == 200  # again, unchanged
    assert reads == []
    assert _put(api, frame, answers=[{"box_id": 1, "answer": TH1}], missed=[mark])[0] == 200  # an answer changed
    assert _put(api, frame, answers=[{"box_id": 1, "answer": TH1}], missed=[])[0] == 200  # a mark removed
    assert reads == [("DEMO-S01", "CAM-S01-A", STUDIO_DAY)] * 2


@mock_aws
def test_a_mark_removed_or_changed_on_its_source_follows_on_the_frames_that_kept_it(monkeypatch: pytest.MonkeyPatch):
    api, _ = _backend(monkeypatch)
    monkeypatch.setenv("LABEL_KEEP", "1")
    shelf = [_th(1, 0), _th(2, 1, KEEP_B)]
    mark, other = {"sku_id": TH, "x": 900, "y": 500}, {"sku_id": TH, "x": 950, "y": 500}
    first = _labelled(_hourly("TRN", "06:20"), "06:20", shelf, _rights(1, 2), missed=[mark, other])
    second = _studio_frame(_hourly("AUD", "07:00"), "07:00", shelf)
    _home(api)
    assert json.loads(_audits()[second]["missed_json"]) == [{**mark, "kept_from": first}, {**other, "kept_from": first}]
    # on its source the first mark is removed and the second named another product
    both = [{"box_id": 1, "answer": TH}, {"box_id": 2, "answer": TH}]
    assert _put(api, first, answers=both, missed=[{**other, "sku_id": TH1}])[0] == 200
    assert json.loads(_audits()[second]["missed_json"]) == [{**other, "sku_id": TH1, "kept_from": first}]
    row = _audits()[second]
    assert (row["labeled_by"], row["keep_closed"]) == ("keep", True)  # only its kept marks followed
    # with keeping off a removed mark follows too
    monkeypatch.setenv("LABEL_KEEP", "0")
    assert _put(api, first, answers=both, missed=[])[0] == 200
    assert json.loads(_audits()[second]["missed_json"]) == []


@mock_aws
def test_a_kept_group_mark_takes_the_current_group_and_the_frame_saves(monkeypatch: pytest.MonkeyPatch):  # I4
    api, _ = _backend(monkeypatch)
    monkeypatch.setenv("LABEL_KEEP", "1")
    older = {"sku_id": None, "look_alikes": SLIDE[:3], "x": 900, "y": 500}  # marked before the group grew
    first = _labelled(_hourly("TRN", "06:20"), "06:20", [_th(1, 0)], _rights(1), missed=[older])
    frame = _studio_frame(_hourly("AUD", "07:00"), "07:00", [_th(1, 0), _th(2, 2)])  # a new pack: a person opens it
    marks = _studio(api, frame)["marks"]
    assert marks == [{"sku_id": None, "look_alikes": SLIDE, "x": 900, "y": 500, "kept": True, "from_time": "06:20"}]
    sent = [{k: m[k] for k in ("sku_id", "look_alikes", "x", "y")} for m in marks]  # the browser leaves it
    assert _put(api, frame, answers=[{"box_id": 2, "answer": TH}], missed=sent)[0] == 200
    assert json.loads(_audits()[frame]["missed_json"]) == [{**sent[0], "kept_from": first}]


@mock_aws
def test_the_day_strip_reads_only_its_camera_and_day(monkeypatch: pytest.MonkeyPatch):  # M9
    api, _ = _backend(monkeypatch)
    shelf = [_th(1, 0)]
    frame = _studio_frame(_hourly("AUD", "07:00"), "07:00", shelf)
    review = _review_frame()
    elsewhere = [
        _studio_frame("AUD-CAM-S01-A-20261202-07", "07:00", shelf, capture_timestamp="2026-12-02T07:00:00+07:00"),
        _studio_frame(_hourly("TRN", "08:00", "CAM-S01-B"), "08:00", shelf, camera_id="CAM-S01-B"),
    ]
    watch = _watch(api, monkeypatch)
    for keeping in ("0", "1"):
        monkeypatch.setenv("LABEL_KEEP", keeping)
        watch.queried.clear()
        day = _studio(api, frame)["day"]
        assert [d["audit_id"] for d in day] == [review, frame]
        assert set(watch.queried) == {review, frame}, keeping  # no row of another day or camera was read for it
        watch.queried.clear()
        status, out = _put(api, frame, answers=[{"box_id": 1, "answer": TH}])
        assert status == 200 and [d["status"] for d in out["saved"]["studio"]["day"]] == ["pending", "done"]
        assert not set(watch.queried) & set(elsewhere), keeping
        _table("test-audits").update_item(
            Key={"store_id": "DEMO-S01", "audit_id": frame},
            UpdateExpression="SET #s = :p, verdicts_json = :v REMOVE labeled_by, labeled_at, misses_checked, label_rule",
            ExpressionAttributeNames={"#s": "status"},
            ExpressionAttributeValues={":p": "pending", ":v": "[]"},
        )


@mock_aws
def test_the_home_parses_only_waiting_frames_and_frames_labelled_in_its_days(monkeypatch: pytest.MonkeyPatch):  # M9
    api, _ = _backend(monkeypatch)
    _studio_frame(STUDIO_FRAME, "07:00", [HOT_BOX])
    broken = {"verdicts_json": "[{broken"}
    _labelled(_hourly("TRN", "06:20"), "06:20", [HOT_BOX], _rights(1), labeled_at="2026-01-05T08:00:00+07:00", **broken)
    assert _call(api, "GET", "/v1/label/home")[0] == 200  # labelled long before the page's days: not read
    _labelled(_hourly("TRN", "05:20"), "05:20", [HOT_BOX], _rights(1), labeled_at=_just_now(), **broken)
    assert _call(api, "GET", "/v1/label/home")[0] == 400  # one labelled in them is read, as before


@mock_aws
def test_with_keeping_on_a_day_older_than_the_three_newest_costs_every_box(monkeypatch: pytest.MonkeyPatch):  # R37
    api, _ = _backend(monkeypatch)
    monkeypatch.setenv("LABEL_KEEP", "1")
    shelf = [_th(1, 0), _th(2, 1, KEEP_B)]
    for ymd in ("20261130", "20261201", "20261202", "20261203"):
        day = f"{ymd[:4]}-{ymd[4:6]}-{ymd[6:]}"
        _studio_frame(f"TRN-CAM-S01-A-{ymd}-06", "06:20", shelf, capture_timestamp=f"{day}T06:20:00+07:00")
        boxes = [*shelf, _th(3, 2)]
        _studio_frame(f"AUD-CAM-S01-A-{ymd}-07", "07:00", boxes, capture_timestamp=f"{day}T07:00:00+07:00")
    jobs = _home(api)["jobs"]
    assert [(j["day"], j["boxes"], j["asks"], j["kept"], j["about"], j["minutes"]) for j in jobs] == [
        ("2026-12-03", 5, 3, 2, False, 1),
        ("2026-12-02", 5, 3, 2, False, 1),
        ("2026-12-01", 5, 3, 2, False, 1),
        ("2026-11-30", 5, 5, 0, True, 1),
    ]
    monkeypatch.setenv("LABEL_KEEP", "0")
    assert [(j["asks"], j["about"]) for j in _home(api)["jobs"]] == [(5, False)] * 4


@mock_aws
def test_with_hidden_names_the_worklist_estimate_is_what_the_real_saves_then_do(monkeypatch: pytest.MonkeyPatch):
    api, _ = _backend(monkeypatch)
    monkeypatch.setenv("LABEL_KEEP", "1")
    # every can a Slide hot160: a look-alike, so the studio shows each box without its name (the real catalogue)
    slide = [_box(i + 1, SPOTS[i]) for i in range(5)]
    _studio_frame(_hourly("TRN", "06:20"), "06:20", slide)  # asked in full
    _studio_frame(_hourly("AUD", "07:00"), "07:00", slide)  # nothing new: closes
    _studio_frame(_hourly("TRN", "08:00"), "08:00", [*slide, _box(6, SPOTS[5])])  # one new can, and a check
    _studio_frame(_hourly("AUD", "09:00"), "09:00", slide[:4])  # one can has no box: a lost spot
    _studio_frame(_hourly("TRN", "10:00"), "10:00", slide[:4])  # nothing new: closes
    (job,) = _home(api)["jobs"]
    real = {"boxes": 0, "kept": 0, "closed": 0, "asks": 0}
    closed: list[str] = []
    for audit_id in job["audit_ids"]:
        boxes = json.loads(_audits()[audit_id]["ai_boxes_json"])
        real["boxes"] += len(boxes)
        if audit_id in closed:
            real["kept"] += len(boxes)
            continue
        view = _call(api, "GET", f"/v1/label/frames/{audit_id}")[1]
        studio = view["studio"]
        assert all(b["sku_id"] is None for b in view["ai_boxes"])  # no name shown
        named = {b["box_id"]: b["sku_id"] for b in boxes}
        answers = [
            {"box_id": b["box_id"], "answer": b["earlier"]["answer"] if b["reason"] == "check" else named[b["box_id"]]}
            for b in studio["boxes"]
            if b["state"] == "ask"
        ]
        lost = [{"lost_id": s["lost_id"], "result": "gone"} for s in studio["lost"]]
        missed = [{k: m[k] for k in m if k in ("sku_id", "look_alikes", "x", "y")} for m in studio["marks"]]
        check = None
        if studio["check"] is not None:
            check = next(
                {"box_id": a["box_id"], "first": a["answer"]} for a in answers if a["box_id"] == studio["check"]
            )
        status, out = _put(api, audit_id, answers=answers, lost=lost, missed=missed, check=check)
        assert status == 200, out
        real["asks"] += len(answers) + len(lost)
        real["kept"] += sum(1 for b in studio["boxes"] if b["state"] == "kept")
        real["closed"] += len(out["closed"])
        closed += out["closed"]
    assert {k: job[k] for k in real} == real and job["about"] is True
    assert real == {"boxes": 24, "kept": 17, "closed": 2, "asks": 9}  # the day as it was built
