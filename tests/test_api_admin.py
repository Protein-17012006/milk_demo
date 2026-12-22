"""API: the imports of the Store List and the SKU Master, and the first seed."""

from __future__ import annotations

import pytest
from backend_support import CHEESE, _backend, _call, _shelf_plan, _table
from moto import mock_aws


def _store(store_id: str = "DEMO-S01") -> dict:
    return _table("test-store-list").get_item(Key={"store_id": store_id})["Item"]


def _sku(sku_id: str) -> dict:
    return _table("test-sku-master").get_item(Key={"sku_id": sku_id})["Item"]


def _import(api, kind: str, *rows: dict) -> None:
    status, body = _call(api, "POST", f"/v1/imports/{kind}", groups="team_admin", body={"items": list(rows)})
    assert (status, body["imported"]) == (200, len(rows))


@mock_aws
def test_importing_a_store_list_keeps_hours_plan_and_camera(monkeypatch: pytest.MonkeyPatch):
    api, _ = _backend(monkeypatch)
    _shelf_plan(expected=(CHEESE,))
    before = _store()
    _import(api, "store-list", {"store_id": "DEMO-S01", "store_name": "New name", "district": ""})
    after = _store()
    assert after["store_name"] == "New name" and after["updated_at"] >= before["updated_at"]
    assert {k: v for k, v in after.items() if k not in ("store_name", "updated_at")} == {
        k: v for k, v in before.items() if k not in ("store_name", "updated_at")
    }


@mock_aws
def test_importing_products_keeps_merged_into_and_reads_false(monkeypatch: pytest.MonkeyPatch):
    api, _ = _backend(monkeypatch)
    old = next(i for i in _table("test-sku-master").scan()["Items"] if i.get("merged_into"))
    _import(api, "sku-master", {"sku_id": old["sku_id"], "is_active": "False", "brand": ""})
    new = _sku(old["sku_id"])
    assert (new["merged_into"], new["brand"], new["model_alias"]) == (
        old["merged_into"],
        old["brand"],
        old["model_alias"],
    )
    assert new["is_active"] is False and new["sku_name_vi"] == old["sku_name_vi"]
    for text, active in [("yes", True), ("0", False), ("TRUE", True), ("No", False), (True, True)]:
        _import(api, "sku-master", {"sku_id": old["sku_id"], "is_active": text})
        assert _sku(old["sku_id"])["is_active"] is active, text


@mock_aws
def test_a_new_row_gets_the_defaults(monkeypatch: pytest.MonkeyPatch):
    api, _ = _backend(monkeypatch)
    _import(api, "store-list", {"store_id": "DEMO-S09", "wifi_available": ""})
    store = _store("DEMO-S09")
    assert (store["store_name"], store["district"], store["camera_id"]) == ("DEMO-S09", "", "")
    assert (store["categories_in_view"], store["status"], store["wifi_available"]) == (["Milk"], "active", True)
    assert store["updated_at"]
    _import(api, "sku-master", {"sku_id": "New Carton 180ml", "brand": None})
    sku = _sku("New Carton 180ml")
    assert (sku["sku_name_vi"], sku["model_alias"], sku["is_active"]) == ("New Carton 180ml", "", True)
    assert "brand" not in sku


@mock_aws
def test_seeding_again_keeps_the_saved_plan(monkeypatch: pytest.MonkeyPatch):
    api, _ = _backend(monkeypatch)
    _shelf_plan(expected=(CHEESE,))
    assert _call(api, "POST", "/v1/admin/seed", groups="team_admin")[0] == 200
    store = _store()
    assert (store["expected_skus"], store["open_time"], store["close_time"]) == ([CHEESE], "06:00", "22:00")
