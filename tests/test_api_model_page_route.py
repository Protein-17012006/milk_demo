"""GET /model/page and GET /model/photos on moto tables, with the four days of model_page_sample."""

from __future__ import annotations

import json
from datetime import date, timedelta

import common
import pytest
from backend_support import _at, _backend, _call, _table
from model_page_sample import CAMERA, DAYS, STORE, VERSION, lines, rows
from moto import mock_aws

PAGE, PHOTOS = "/v1/model/page", "/v1/model/photos"


def _put(table: str, *items: dict) -> None:
    with _table(table).batch_writer() as batch:
        for item in items:
            batch.put_item(Item=common.to_dynamodb_safe(item))


def _hours(day: str, units: int) -> tuple[list[dict], list[dict]]:
    """(hour# rows, health rows) of one day of the live version, 06:00 to 20:59, the shelf always in view."""
    keys = [f"{day.replace('-', '')}-{hour:02d}" for hour in range(6, 21)]
    seen = {"store_id": STORE, "checks": 12, "unmeasured_checks": 0, "skus": {}}
    ran = {"camera_id": CAMERA, "model_versions": [VERSION], "units_median": units}
    return [{**seen, "key": f"hour#{key}"} for key in keys], [{**ran, "hour": key} for key in keys]


def _seed(frames: list[dict] | None = None, updated_at: str = "2026-03-08T16:50:00+07:00") -> None:
    _put("test-store-list", {"store_id": STORE, "camera_id": CAMERA, "open_time": "06:00", "close_time": "22:00"})
    display = {"camera_id": CAMERA, "visible": True, "last_visible_at": updated_at, "updated_at": updated_at}
    shelf = [{"key": f"display#{CAMERA}", **display}, {"key": f"tray#{CAMERA}", "lines": lines()}]
    shelf += [{"key": f"day#{d.replace('-', '')}", "skus": {}, "confident_skus": []} for d in DAYS]
    _put("test-shelf", *({"store_id": STORE, **row} for row in shelf))
    _runs(DAYS, 12)
    live = {"camera_id": CAMERA, "version_id": VERSION, "status": "live", "created_at": "2026-02-20T09:00:00+07:00"}
    state = {"camera_id": CAMERA, "version_id": "#state", "live": VERSION}
    _put("test-model-versions", state, {**live, "decided_by": "boss@example.com"})
    _put("test-audits", *(rows() if frames is None else frames))


def _runs(days, units: int) -> None:
    found = [_hours(day, units) for day in days]
    _put("test-shelf", *(row for hours, _ in found for row in hours))
    _put("test-model-health", *(row for _, health in found for row in health))


def _start(monkeypatch: pytest.MonkeyPatch, now: str = "2026-03-09T02:00:00+07:00"):
    api, _ = _backend(monkeypatch)
    _at(api, monkeypatch, now)
    return api


def _page(api, groups: str = "field_team", **query) -> dict:
    code, body = _call(api, "GET", PAGE, groups=groups, query=query or {"camera_id": CAMERA})
    assert code == 200, body
    return body


def _photos(api, groups: str = "field_team", **query) -> tuple[int, dict]:
    return _call(api, "GET", PHOTOS, groups=groups, query={"camera_id": CAMERA, **query})


@mock_aws
def test_the_page_of_the_sample_with_links(monkeypatch: pytest.MonkeyPatch):
    api = _start(monkeypatch)
    _seed()
    page = _page(api)
    assert (page["camera_id"], page["store_id"], page["cameras"]) == (CAMERA, STORE, [CAMERA])
    assert [page["score"][k] for k in ("right", "missed", "wrong_name", "of")] == [597, 128, 14, 739]
    assert [g["key"] for g in page["groups"]] == ["back", "all_day:p6", "lower", "something_else", "front"]
    for group in page["groups"]:
        assert "pictures" not in group
        assert set(group["picture"]) == {"photo", "taken_at", "url", "x", "y", "lost_in", "there_in"}
        assert group["picture"]["url"].startswith("https://")
    assert [d["day"] for d in page["days"]] == sorted(DAYS, reverse=True)
    assert page["versions"]["actions"]["rollback"] == "There is no earlier version to roll back to."
    text = json.dumps(page)
    for word in ("@", "live_sku", "cand_sku", '"src"', '"look"'):
        assert word not in text, word


@mock_aws
def test_the_first_camera_is_the_default_and_an_unknown_one_is_not_found(monkeypatch: pytest.MonkeyPatch):
    api = _start(monkeypatch)
    _seed()
    assert _call(api, "GET", PAGE)[1]["camera_id"] == CAMERA
    code, body = _call(api, "GET", PAGE, query={"camera_id": "CAM-X"})
    assert (code, body["error"]) == (404, "NOT_FOUND")
    assert _call(api, "GET", PHOTOS, query={"camera_id": "CAM-X"})[0] == 404


@mock_aws
def test_no_version_row_yet(monkeypatch: pytest.MonkeyPatch):
    api = _start(monkeypatch)
    for query in ({}, {"camera_id": CAMERA}):
        code, page = _call(api, "GET", PAGE, query=query)
        assert code == 200
        assert page["live_version"] is None and page["score"] is None and page["days"] == []
    code, body = _call(api, "GET", PHOTOS)
    assert code == 200 and body["photos"] == [] and body["held_back"] == 0


@mock_aws
def test_the_team_only(monkeypatch: pytest.MonkeyPatch):
    api = _start(monkeypatch)
    _seed()
    for path in (PAGE, PHOTOS):
        assert _call(api, "GET", path, groups="datagent")[0] == 403


@mock_aws
def test_the_page_stands_still_while_the_camera_is_off(monkeypatch: pytest.MonkeyPatch):
    api = _start(monkeypatch)
    _seed()
    _at(api, monkeypatch, "2026-03-15T12:00:00+07:00")
    week = _page(api)
    _at(api, monkeypatch, "2026-04-07T12:00:00+07:00")
    month = _page(api)
    for key in ("days", "groups", "score", "products", "trust", "questions", "signs"):
        assert _without_urls(week[key]) == _without_urls(month[key]), key
    assert week["versions"]["actions"]["put_live"] == "Off while the counting machine is off."


def _without_urls(value):
    if isinstance(value, dict):
        return {k: _without_urls(v) for k, v in value.items() if k != "url"}
    return [_without_urls(v) for v in value] if isinstance(value, list) else value


@mock_aws
def test_after_a_rollback_the_earlier_version_is_the_live_one_again(monkeypatch: pytest.MonkeyPatch):
    api = _start(monkeypatch)
    _seed([{**r, "model_version": "new-1"} if r["capture_timestamp"][:10] == DAYS[2] else r for r in rows()])
    # 07/03: another version; 08/03: back
    _put("test-model-health", *({**row, "model_versions": ["new-1"]} for row in _hours(DAYS[2], 12)[1]))
    state = {"camera_id": CAMERA, "version_id": "#state", "live": VERSION, "previous": "new-1"}
    _put("test-model-versions", state)
    page = _page(api)
    assert page["live_since"] == "2026-03-08T06:00:00+07:00"
    assert page["version_before"]["version"] == "new-1"
    assert [d["version"] for d in page["days"]] == [VERSION, "new-1", VERSION, VERSION]


@mock_aws
def test_a_frame_that_shows_two_versions_is_scored_on_the_live_one(monkeypatch: pytest.MonkeyPatch):
    api = _start(monkeypatch)
    frames = rows()
    first = frames[0]
    boxes = json.loads(first["ai_boxes_json"])
    for box in boxes:
        box["src"] = "both"
    # a box only the candidate drew, and a person says a can is there: the live version missed it
    alone = {"box_id": 99, "sku_id": None, "conf": 0.9, "box": [10, 10, 50, 50], "needs_flavour": True}
    boxes.append({**alone, "src": "cand", "live_sku": None, "cand_sku": "p1"})
    verdicts = json.loads(first["verdicts_json"]) + [{"box_id": 99, "verdict": "wrong_sku", "true_sku_id": "p1"}]
    first.update(candidate_version="cand-1", ai_boxes_json=json.dumps(boxes), verdicts_json=json.dumps(verdicts))
    _seed(frames)
    cand = {"camera_id": CAMERA, "version_id": "cand-1", "status": "parallel"}
    _put("test-model-versions", {**cand, "parallel_started_at": "2026-03-02T05:00:00+07:00"})
    _put("test-model-versions", {"camera_id": CAMERA, "version_id": "#state", "live": VERSION, "candidate": "cand-1"})
    page = _page(api, groups="team_admin")
    assert [page["score"][k] for k in ("right", "missed", "of")] == [597, 129, 740]
    assert page["candidate"]["now_status"] == "running"
    opened = _photos(api, "team_admin")[1]
    assert first["audit_id"] not in [p["id"] for p in opened["photos"]]  # the parallel run is not over
    assert "live_sku" not in json.dumps([page, opened]) and '"src"' not in json.dumps([page, opened])


@mock_aws
def test_the_photos_of_the_score(monkeypatch: pytest.MonkeyPatch):
    api = _start(monkeypatch)
    _seed()
    code, body = _photos(api)
    assert code == 200
    assert (body["version"], body["from"], body["to"]) == (VERSION, DAYS[0], DAYS[-1])
    assert len(body["photos"]) + body["held_back"] == 59 and body["held_back"] > 0
    assert [p["taken_at"] for p in body["photos"]] == sorted(p["taken_at"] for p in body["photos"])
    keys = {g["key"] for g in _page(api)["groups"]}
    marks = [m for p in body["photos"] for m in p["marks"]]
    assert {m["group"] for m in marks if m["group"]} == keys
    assert all(m["place"] for p in body["photos"] if p["missed_marked"] for m in p["marks"])
    for word in ("@", "live_sku", "cand_sku", '"src"', '"look"'):
        assert word not in json.dumps(body), word
    one = _photos(api, **{"from": DAYS[1], "to": DAYS[1]})[1]
    assert {p["day"] for p in one["photos"]} == {DAYS[1]}


@mock_aws
def test_a_range_of_more_than_31_days_is_refused(monkeypatch: pytest.MonkeyPatch):
    api = _start(monkeypatch)
    _seed()
    code, body = _photos(api, **{"from": "2026-02-01", "to": "2026-03-08"})
    assert (code, body["error"]) == (400, "RANGE_TOO_LONG")
    assert _photos(api, **{"from": "2026-02-06", "to": "2026-03-08"})[0] == 200
    assert _photos(api, **{"from": "yesterday"})[1]["error"] == "INVALID_RANGE"


@mock_aws
def test_an_answer_key_is_shown_to_a_team_admin_only(monkeypatch: pytest.MonkeyPatch):
    api = _start(monkeypatch)
    frames = rows()
    for frame in frames:
        frame.update(answer_key=True, labeled_by="someone@example.com")
    _seed(frames)
    assert _photos(api)[1]["photos"] == []
    assert len(_photos(api, "team_admin")[1]["photos"]) == 59
    assert all(g["picture"] is None for g in _page(api)["groups"])
    assert all(g["picture"] for g in _page(api, "team_admin")["groups"])


@mock_aws
def test_a_group_picture_is_never_a_held_frame(monkeypatch: pytest.MonkeyPatch):
    api = _start(monkeypatch)
    _seed()
    shown = {p["id"] for p in _photos(api)[1]["photos"]}
    assert {g["picture"]["photo"] for g in _page(api)["groups"]} <= shown
    # a training frame of the newest day still waits to be labelled: that day is closed
    waiting = {"store_id": STORE, "audit_id": f"TRN-{CAMERA}-20260308-09", "status": "pending"}
    _put("test-audits", {**waiting, "capture_timestamp": "2026-03-08T09:00:00+07:00"})
    assert DAYS[-1] not in {p["day"] for p in _photos(api)[1]["photos"]}
    assert all(not g["picture"] or DAYS[-1].replace("-", "") not in g["picture"]["photo"] for g in _page(api)["groups"])
    review = {"store_id": STORE, "audit_id": f"REV-{CAMERA}-seg-1", "status": "pending"}
    _put("test-audits", {**review, "capture_timestamp": "2026-03-07T09:00:00+07:00"})
    assert DAYS[-2] not in {p["day"] for p in _photos(api)[1]["photos"]}


@mock_aws
def test_a_question_comes_with_its_two_pictures_and_no_product_name(monkeypatch: pytest.MonkeyPatch):
    api = _start(monkeypatch, "2026-03-09T09:02:00+07:00")
    _seed()
    for n in range(36):
        bucket = f"20260309-{6 + n // 12:02d}{n % 12 * 5:02d}"
        check = {"store_id": STORE, "key": f"check#{bucket}", "bucket": bucket, "open": True, "measurable": True}
        counts = {"Product 1": 13 if n < 11 else 2}
        boxes = [[10 * i, 2, 3, 4] for i in range(12 if n < 11 else 2)]  # this very photo shows 12, the check says 13
        frame = {"counts": counts, "image_key": f"checks/{bucket}.jpg", "frame_boxes": {"Product 1": boxes}}
        _put("test-shelf", {**check, **frame})
    (question,) = _page(api)["questions"]
    assert set(question) == {"rule", "at", "from", "to", "before", "now"}
    assert (question["from"], question["to"]) == (13, 2)
    assert (question["before"]["units"], question["now"]["units"]) == (12, 2)  # as many as there are frames on it
    assert question["now"]["taken_at"] == "2026-03-09T08:55:00+07:00"
    assert question["now"]["boxes"] == [[0, 2, 3, 4], [10, 2, 3, 4]]
    assert question["now"]["url"].startswith("https://")
    assert "Product" not in json.dumps(question)


@mock_aws
def test_the_photos_read_no_hours_no_days_and_no_checks(monkeypatch: pytest.MonkeyPatch):
    api = _start(monkeypatch)
    _seed()

    def refuse(*_args):
        raise AssertionError("the photos need none of these rows")

    monkeypatch.setattr(api, "_shelf_rows", refuse)
    assert len(_photos(api)[1]["photos"]) > 0


@mock_aws
def test_a_score_nobody_renewed_turns_old_and_stays(monkeypatch: pytest.MonkeyPatch):
    api = _start(monkeypatch, "2026-07-01T05:00:00+07:00")
    _seed(updated_at="2026-06-30T21:00:00+07:00")
    _runs([f"2026-06-{d}" for d in range(22, 31)], 9)  # the camera went on and nobody labelled anything
    page = _page(api)
    assert [page["score"][k] for k in ("state", "of", "from", "to")] == ["old", 739, DAYS[0], DAYS[-1]]
    assert [g["lost"] for g in page["groups"]] == [51, 36, 33, 14, 8]
    assert [d["day"] for d in page["days"]][-4:] == sorted(DAYS, reverse=True)
    assert len(_photos(api)[1]["photos"]) > 0


@mock_aws
def test_a_candidates_frames_are_counted_however_long_ago_they_were_labelled(monkeypatch: pytest.MonkeyPatch):
    api = _start(monkeypatch, "2026-07-01T05:00:00+07:00")
    _seed(updated_at="2026-06-30T21:00:00+07:00")
    alone = {"box_id": 1, "sku_id": None, "conf": 0.9, "box": [10, 10, 50, 50], "needs_flavour": True, "src": "cand"}
    frame = {"store_id": STORE, "audit_id": f"CMP-{CAMERA}-20260305-1", "camera_id": CAMERA, "status": "done"}
    answers = [{"box_id": 1, "verdict": "wrong_sku", "true_sku_id": "p1"}]
    boxes = {"ai_boxes_json": json.dumps([{**alone, "live_sku": None, "cand_sku": "p1"}])}
    labels = {"verdicts_json": json.dumps(answers), "missed_json": "[]", "candidate_version": "cand-1"}
    _put("test-audits", {**frame, **boxes, **labels, "capture_timestamp": "2026-03-05T09:00:00+07:00"})
    criteria = {"min_days": 0, "min_frames": 0, "min_diff_boxes": 1, "alpha": 0.05, "max_sku_drop": 0.05}
    cand = {"camera_id": CAMERA, "version_id": "cand-1", "status": "stopped", "criteria": criteria}
    _put("test-model-versions", {**cand, "parallel_started_at": "2026-03-02T05:00:00+07:00"})
    assert _page(api)["candidate"]["verdict"]["missing"] == []


@mock_aws
def test_the_photos_cover_the_days_of_the_score_however_far_apart(monkeypatch: pytest.MonkeyPatch):
    api = _start(monkeypatch, "2026-05-01T05:00:00+07:00")
    later = []
    for row in rows():  # the same four days again, 45 days on
        day = (date.fromisoformat(row["capture_timestamp"][:10]) + timedelta(days=45)).isoformat()
        name = row["audit_id"].replace(row["capture_timestamp"][:10].replace("-", ""), day.replace("-", ""))
        later.append({**row, "audit_id": name, "capture_timestamp": day + row["capture_timestamp"][10:]})
    _seed([*rows(), *later], updated_at="2026-04-22T16:50:00+07:00")
    score = _page(api)["score"]
    assert (score["from"], score["to"], score["of"]) == ("2026-03-02", "2026-04-22", 2 * 739)
    for query in ({}, {"from": score["from"], "to": score["to"]}):
        code, body = _photos(api, **query)
        assert (code, body.get("from"), body.get("to")) == (200, score["from"], score["to"])
        assert len(body["photos"]) + body["held_back"] == 118
    assert _photos(api, **{"from": "2026-03-01", "to": score["to"]})[0] == 400  # wider than the score, and than 31 days


@mock_aws
def test_days_the_page_does_not_read_can_still_be_asked_for(monkeypatch: pytest.MonkeyPatch):
    api = _start(monkeypatch, "2026-07-01T12:00:00+07:00")
    _seed(updated_at="2026-06-30T16:00:00+07:00")
    _put("test-model-versions", {"camera_id": CAMERA, "version_id": "#state", "live": "new-2", "previous": VERSION})
    new = {"camera_id": CAMERA, "version_id": "new-2", "status": "live", "created_at": "2026-06-20T09:00:00+07:00"}
    _put("test-model-versions", new)
    assert _page(api)["days"] == []
    body = _photos(api, **{"version": VERSION, "from": DAYS[0], "to": DAYS[-1]})[1]
    assert len(body["photos"]) + body["held_back"] == 59


@mock_aws
def test_a_corrected_readings_frame_closes_the_day_of_its_picture(monkeypatch: pytest.MonkeyPatch):
    # corrected in the evening of the 8th, served as the training frame of the 9th: its id says the 9th
    api = _start(monkeypatch, "2026-03-09T09:30:00+07:00")
    _seed()
    assert DAYS[-1] in {p["day"] for p in _photos(api)[1]["photos"]}
    waiting = {"store_id": STORE, "audit_id": f"TRN-{CAMERA}-20260309-06", "status": "pending"}
    _put("test-audits", {**waiting, "capture_timestamp": "2026-03-08T19:40:00+07:00"})
    for groups in ("field_team", "team_admin"):
        assert DAYS[-1] not in {p["day"] for p in _photos(api, groups)[1]["photos"]}
        shown = [g["picture"]["photo"] for g in _page(api, groups)["groups"] if g["picture"]]
        assert shown and not [p for p in shown if DAYS[-1].replace("-", "") in p]


@mock_aws
def test_a_day_that_is_not_over_stays_closed(monkeypatch: pytest.MonkeyPatch):
    # 12:30, every frame drawn so far is labelled; the next hours draw more frames of the same shelf
    api = _start(monkeypatch, "2026-03-08T12:30:00+07:00")
    _seed([r for r in rows() if r["capture_timestamp"] < "2026-03-08T12"], updated_at="2026-03-08T12:25:00+07:00")
    days = {p["day"] for p in _photos(api, "team_admin")[1]["photos"]}
    assert days == set(DAYS[:3])


@mock_aws
def test_a_day_with_an_answer_key_is_closed_to_those_the_key_checks(monkeypatch: pytest.MonkeyPatch):
    # the frames beside a key show the same cans in the same places, and what is missing would name the key
    api = _start(monkeypatch)
    frames = rows()
    next(f for f in frames if f["capture_timestamp"][:10] == DAYS[1]).update(answer_key=True)
    _seed(frames)
    assert {p["day"] for p in _photos(api)[1]["photos"]} == {DAYS[0], DAYS[2], DAYS[3]}
    assert {p["day"] for p in _photos(api, "team_admin")[1]["photos"]} == set(DAYS)


@pytest.mark.parametrize("kind", ["TRN", "REV"])
@mock_aws
def test_an_answer_key_that_is_no_scoring_frame_closes_its_day_too(monkeypatch: pytest.MonkeyPatch, kind: str):
    api = _start(monkeypatch)
    _seed()
    name = f"TRN-{CAMERA}-20260306-09" if kind == "TRN" else f"REV-{CAMERA}-seg-20260306-0"
    key = {"store_id": STORE, "audit_id": name, "status": "done", "answer_key": True}
    _put("test-audits", {**key, "capture_timestamp": "2026-03-06T09:20:00+07:00"})
    assert DAYS[1] not in {p["day"] for p in _photos(api)[1]["photos"]}
    assert DAYS[1] in {p["day"] for p in _photos(api, "team_admin")[1]["photos"]}


@mock_aws
def test_rolled_back_to_a_version_whose_labels_are_old_the_page_still_has_its_score(monkeypatch: pytest.MonkeyPatch):
    # live-1 is labelled in March; new-2 runs 22 to 30 June and is rolled back that day at 09:05
    api = _start(monkeypatch, "2026-06-30T11:30:00+07:00")
    _seed(updated_at="2026-06-30T11:25:00+07:00")
    ran = [f"2026-06-{d}" for d in range(22, 30)]
    _runs(ran, 9)
    _put("test-model-health", *({**r, "model_versions": ["new-2"]} for d in ran for r in _hours(d, 9)[1]))
    request = {"id": "r1", "action": "rollback", "at": "2026-06-30T09:04:10+07:00"}
    done = {"request_id": "r1", "ok": True, "message": "", "at": "2026-06-30T09:05:20+07:00"}
    state = {"camera_id": CAMERA, "version_id": "#state", "live": VERSION, "previous": "new-2"}
    _put("test-model-versions", {**state, "request": request, "last_result": done})
    page = _page(api)
    assert page["live_since"] == done["at"]
    assert (page["score"]["of"], page["score"]["to"]) == (739, DAYS[-1])
    assert len(_photos(api)[1]["photos"]) > 0


@mock_aws
def test_a_camera_that_moved_to_another_store_is_read_where_it_is_now(monkeypatch: pytest.MonkeyPatch):
    api = _start(monkeypatch)
    _seed()
    for store_id in ("A-OLD", "Z-OLD"):
        _put("test-store-list", {"store_id": store_id})
        old = {"store_id": store_id, "key": f"display#{CAMERA}", "camera_id": CAMERA}
        _put("test-shelf", {**old, "updated_at": "2026-02-10T09:00:00+07:00"})
    page = _page(api)
    assert (page["store_id"], page["score"]["of"]) == (STORE, 739)
    assert page["versions"]["actions"]["rollback"] == "There is no earlier version to roll back to."
