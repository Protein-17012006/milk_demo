"""API: the shelf plan of a store."""

from __future__ import annotations

import pytest
from backend_support import CHEESE, HOT, OREO, OREO_ROW, _at, _backend, _call, _ingest, _shelf_plan, _table, _tick
from moto import mock_aws

PLAN_PATH = "/v1/stores/DEMO-S01/shelf-plan"


@mock_aws
def test_shelf_plan_starts_as_the_suggestion(monkeypatch: pytest.MonkeyPatch):
    api, _ = _backend(monkeypatch)
    _at(api, monkeypatch, "2026-11-21T15:00:00+07:00")
    _table("test-shelf").put_item(Item={"store_id": "DEMO-S01", "key": "day#20261121", "confident_skus": [CHEESE]})
    status, body = _call(api, "GET", PLAN_PATH)
    assert status == 200 and body["source"] == "suggested"
    assert body["expected_skus"] == [CHEESE] == [s["sku_id"] for s in body["suggested"]]
    assert body["suggested"][0]["last_seen"] == "2026-11-21"


@mock_aws
def test_a_product_imported_into_the_sku_master_is_counted_under_its_row(monkeypatch: pytest.MonkeyPatch):
    """A model label only the SKU Master names, not the built-in alias table: its units land on that row, so the
    website lists one product with its count, not a second row named after the label."""
    api, ingest = _backend(monkeypatch)
    assert _call(api, "POST", "/v1/imports/sku-master", groups="team_admin", body={"items": [OREO_ROW]})[0] == 200
    _ingest(ingest, "CAM-S01-A", "140700", [("oreo137", 3)])
    stock = {i["sku_id"]: int(i["unit_count"]) for i in _table("test-latest-stock").scan()["Items"]}
    assert stock == {OREO: 3}
    _, body = _call(api, "GET", "/v1/products")
    assert {p["sku_id"]: p["unit_count"] for p in body["items"] if p["unit_count"]} == {OREO: 3}


@mock_aws
def test_a_product_imported_into_the_sku_master_is_suggested_once_seen_clearly(monkeypatch: pytest.MonkeyPatch):
    """The shelf tick names boxes by the same table as ingest: clear boxes of a label only the SKU Master names make
    its product a suggestion for the shelf plan."""
    api, ingest = _backend(monkeypatch)
    _at(api, monkeypatch, "2026-11-21T15:00:00+07:00")
    assert _call(api, "POST", "/v1/imports/sku-master", groups="team_admin", body={"items": [OREO_ROW]})[0] == 200
    _shelf_plan(expected=())
    for hhmmss in ("140010", "140510"):
        _ingest(ingest, "CAM-S01-A", hhmmss, [("oreo137", 1)], display_visible=True)
    _tick(ingest)
    _, plan = _call(api, "GET", PLAN_PATH)
    assert [s["sku_id"] for s in plan["suggested"]] == [OREO]


@mock_aws
def test_only_team_admin_saves_a_shelf_plan(monkeypatch: pytest.MonkeyPatch):
    api, _ = _backend(monkeypatch)
    plan = {"open_time": "06:00", "close_time": "22:00", "expected_skus": [CHEESE]}
    assert _call(api, "PUT", PLAN_PATH, groups="datagent", body=plan)[0] == 403
    status, body = _call(api, "PUT", PLAN_PATH, groups="team_admin", body=plan)
    assert status == 200 and body["source"] == "saved" and body["expected_skus"] == [CHEESE]
    assert (body["open_time"], body["close_time"]) == ("06:00", "22:00")


@mock_aws
def test_shelf_plan_rejects_bad_hours_and_unknown_skus(monkeypatch: pytest.MonkeyPatch):
    api, _ = _backend(monkeypatch)
    for open_time, close_time in [("22:00", "06:00"), ("6:00", "22:00")]:
        body = {"open_time": open_time, "close_time": close_time, "expected_skus": [CHEESE]}
        status, out = _call(api, "PUT", PLAN_PATH, groups="team_admin", body=body)
        assert (status, out["error"]) == (400, "INVALID_HOURS")
    body = {"open_time": "06:00", "close_time": "22:00", "expected_skus": [CHEESE, "No Such Milk"]}
    status, out = _call(api, "PUT", PLAN_PATH, groups="team_admin", body=body)
    assert (status, out["error"], out["skus"]) == (400, "UNKNOWN_SKU", ["No Such Milk"])
    store = _table("test-store-list").get_item(Key={"store_id": "DEMO-S01"})["Item"]
    assert "open_time" not in store and "expected_skus" not in store


@mock_aws
def test_saving_a_plan_asks_for_a_recompute(monkeypatch: pytest.MonkeyPatch):
    api, _ = _backend(monkeypatch)
    _at(api, monkeypatch, "2026-11-21T15:00:00+07:00")
    body = {"open_time": "06:00", "close_time": "22:00", "expected_skus": [CHEESE]}
    assert _call(api, "PUT", PLAN_PATH, groups="team_admin", body=body)[0] == 200
    store = _table("test-store-list").get_item(Key={"store_id": "DEMO-S01"})["Item"]
    assert store["shelf_recompute_requested_at"] == "2026-11-21T15:00:00+07:00"
    assert store["shelf_plan_updated_by"] == "tester@datagent.io"


@mock_aws
def test_saving_a_plan_keeps_when_each_sku_joined(monkeypatch: pytest.MonkeyPatch):
    api, _ = _backend(monkeypatch)
    hours = {"open_time": "06:00", "close_time": "22:00"}

    def save(iso: str, skus: list[str]) -> dict:
        _at(api, monkeypatch, iso)
        assert _call(api, "PUT", PLAN_PATH, groups="team_admin", body={**hours, "expected_skus": skus})[0] == 200
        return _table("test-store-list").get_item(Key={"store_id": "DEMO-S01"})["Item"]

    assert save("2026-11-21T15:00:00+07:00", [CHEESE])["expected_since"] == {CHEESE: "2026-11-21T15:00:00+07:00"}
    both = save("2026-11-22T09:00:00+07:00", [CHEESE, HOT])["expected_since"]
    assert both == {CHEESE: "2026-11-21T15:00:00+07:00", HOT: "2026-11-22T09:00:00+07:00"}
    assert save("2026-11-23T09:00:00+07:00", [HOT])["expected_since"] == {HOT: "2026-11-22T09:00:00+07:00"}
    _table("test-shelf").put_item(Item={"store_id": "DEMO-S01", "key": "day#20261123", "confident_skus": [HOT]})
    assert "expected_since" not in save("2026-11-24T09:00:00+07:00", [])


@mock_aws
def test_a_plan_saved_before_join_times_gives_its_skus_the_last_save(monkeypatch: pytest.MonkeyPatch):
    api, _ = _backend(monkeypatch)
    _shelf_plan(expected=(CHEESE,), shelf_plan_updated_at="2026-11-20T08:00:00+07:00")
    _at(api, monkeypatch, "2026-11-22T09:00:00+07:00")
    body = {"open_time": "06:00", "close_time": "22:00", "expected_skus": [CHEESE, HOT]}
    assert _call(api, "PUT", PLAN_PATH, groups="team_admin", body=body)[0] == 200
    store = _table("test-store-list").get_item(Key={"store_id": "DEMO-S01"})["Item"]
    assert store["expected_since"] == {CHEESE: "2026-11-20T08:00:00+07:00", HOT: "2026-11-22T09:00:00+07:00"}


@mock_aws
def test_shelf_plan_of_an_unknown_store_is_not_found(monkeypatch: pytest.MonkeyPatch):
    api, _ = _backend(monkeypatch)
    status, body = _call(api, "GET", "/v1/stores/NOPE/shelf-plan")
    assert (status, body["error"]) == (404, "STORE_NOT_FOUND")


@mock_aws
def test_the_shelf_plan_says_who_saved_it_to_the_team_only(monkeypatch: pytest.MonkeyPatch):
    api, _ = _backend(monkeypatch)
    plan = {"open_time": "06:00", "close_time": "22:00", "expected_skus": [CHEESE]}
    assert _call(api, "PUT", PLAN_PATH, groups="team_admin", body=plan)[0] == 200
    viewer = _call(api, "GET", PLAN_PATH, groups="datagent")[1]
    team = _call(api, "GET", PLAN_PATH, groups="field_team")[1]
    assert "updated_by" not in viewer and team["updated_by"] == "tester@datagent.io"
    assert viewer["updated_at"] and team["updated_at"]


@mock_aws
def test_an_empty_list_cannot_wipe_a_saved_plan_while_nothing_was_seen(monkeypatch: pytest.MonkeyPatch):
    api, _ = _backend(monkeypatch)
    _at(api, monkeypatch, "2026-11-21T15:00:00+07:00")
    hours = {"open_time": "07:00", "close_time": "21:00", "expected_skus": []}
    # without a saved plan there is nothing to wipe: the hours are saved
    assert _call(api, "PUT", PLAN_PATH, groups="team_admin", body=hours)[0] == 200
    _shelf_plan(expected=(CHEESE,))
    status, body = _call(api, "PUT", PLAN_PATH, groups="team_admin", body=hours)
    assert (status, body["error"]) == (400, "NOTHING_SEEN") and body["message"]
    store = _table("test-store-list").get_item(Key={"store_id": "DEMO-S01"})["Item"]
    assert (store["expected_skus"], store["open_time"]) == ([CHEESE], "06:00")
    _table("test-shelf").put_item(Item={"store_id": "DEMO-S01", "key": "day#20261121", "confident_skus": [HOT]})
    status, body = _call(api, "PUT", PLAN_PATH, groups="team_admin", body=hours)
    assert (status, body["source"], body["expected_skus"]) == (200, "suggested", [HOT])


@mock_aws
def test_hours_alone_leave_the_plan_as_it_is(monkeypatch: pytest.MonkeyPatch):
    api, _ = _backend(monkeypatch)
    _at(api, monkeypatch, "2026-11-21T15:00:00+07:00")
    hours = {"open_time": "07:00", "close_time": "21:00"}

    def store() -> dict:
        return _table("test-store-list").get_item(Key={"store_id": "DEMO-S01"})["Item"]

    status, body = _call(api, "PUT", PLAN_PATH, groups="team_admin", body=hours)  # a store without a plan
    assert (status, body["open_time"]) == (200, "07:00") and "expected_skus" not in store()

    since = {CHEESE: "2026-11-20T08:00:00+07:00"}
    _shelf_plan(expected=(CHEESE,), expected_since=since)
    for seen in (False, True):
        if seen:
            _table("test-shelf").put_item(Item={"store_id": "DEMO-S01", "key": "day#20261121", "confident_skus": [HOT]})
        status, body = _call(api, "PUT", PLAN_PATH, groups="team_admin", body=hours)
        assert (status, body["source"], body["expected_skus"]) == (200, "saved", [CHEESE])
        assert (store()["expected_skus"], store()["expected_since"], store()["open_time"]) == ([CHEESE], since, "07:00")
