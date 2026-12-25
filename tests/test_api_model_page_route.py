"""GET /model/page and GET /model/photos on moto tables, with the four days of model_page_sample."""

from __future__ import annotations

import json

import common
import pytest
from backend_support import _at, _backend, _call, _table
from model_page_sample import CAMERA, DAYS, STORE, VERSION, lines, rows
from moto import mock_aws

PAGE, PHOTOS = "/v1/model/page", "/v1/model/photos"


def _put(table: str, item: dict) -> None:
    _table(table).put_item(Item=common.to_dynamodb_safe(item))


def _seed(frames: list[dict] | None = None, updated_at: str = "2026-03-08T16:50:00+07:00") -> None:
    _put("test-store-list", {"store_id": STORE, "camera_id": CAMERA, "open_time": "06:00", "close_time": "22:00"})
    shelf = {"store_id": STORE}
    display = {"camera_id": CAMERA, "visible": True, "last_visible_at": updated_at, "updated_at": updated_at}
    _put("test-shelf", {**shelf, "key": f"display#{CAMERA}", **display})
    _put("test-shelf", {**shelf, "key": f"tray#{CAMERA}", "lines": lines()})
    for day in (d.replace("-", "") for d in DAYS):
        _put("test-shelf", {**shelf, "key": f"day#{day}", "skus": {}, "confident_skus": []})
        for hour in range(6, 21):
            key = f"{day}-{hour:02d}"
            _put("test-shelf", {**shelf, "key": f"hour#{key}", "checks": 12, "unmeasured_checks": 0, "skus": {}})
            health = {"camera_id": CAMERA, "hour": key, "model_versions": [VERSION], "units_median": 12}
            _put("test-model-health", health)
    _put("test-model-versions", {"camera_id": CAMERA, "version_id": "#state", "live": VERSION})
    live = {"camera_id": CAMERA, "version_id": VERSION, "status": "live", "created_at": "2026-02-20T09:00:00+07:00"}
    _put("test-model-versions", {**live, "decided_by": "boss@example.com"})
    for row in rows() if frames is None else frames:
        _put("test-audits", row)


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
    _seed()
    for hour in range(6, 21):  # 07/03: another version; 08/03: back
        row = {"camera_id": CAMERA, "hour": f"20260307-{hour:02d}", "model_versions": ["new-1"], "units_median": 12}
        _put("test-model-health", row)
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
def test_days_the_page_does_not_read_can_still_be_asked_for(monkeypatch: pytest.MonkeyPatch):
    api = _start(monkeypatch, "2026-07-01T12:00:00+07:00")
    _seed(updated_at="2026-06-30T16:00:00+07:00")
    assert _page(api)["score"]["of"] == 0
    body = _photos(api, **{"from": DAYS[0], "to": DAYS[-1]})[1]
    assert len(body["photos"]) + body["held_back"] == 59
