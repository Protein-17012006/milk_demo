"""Ingest: the five-minute shelf tick, moves of the display, and the recompute."""

from __future__ import annotations

import pytest
from backend_support import (
    CHEESE,
    HOT,
    NEW_PLACE,
    OLD_PLACE,
    _backend,
    _cheese_then_empty,
    _event_keys,
    _ingest,
    _seen,
    _shelf,
    _shelf_plan,
    _table,
    _tick,
    _view,
)
from moto import mock_aws


@mock_aws
def test_shelf_tick_finds_an_out_of_stock(monkeypatch: pytest.MonkeyPatch):
    _, ingest = _backend(monkeypatch)
    _shelf_plan()
    _cheese_then_empty(ingest)
    _tick(ingest)
    assert _event_keys() == [f"20261121-1410#{CHEESE}#OOS"]


@mock_aws
def test_shelf_tick_twice_counts_once(monkeypatch: pytest.MonkeyPatch):
    _, ingest = _backend(monkeypatch)
    _shelf_plan()
    _cheese_then_empty(ingest)
    _tick(ingest)
    _tick(ingest)
    assert _shelf("hour#20261121-14")["skus"][CHEESE]["checks"] == 4
    assert _event_keys() == [f"20261121-1410#{CHEESE}#OOS"]


@mock_aws
def test_a_bucket_closed_under_two_minutes_waits(monkeypatch: pytest.MonkeyPatch):
    _, ingest = _backend(monkeypatch)
    _shelf_plan()
    _cheese_then_empty(ingest)
    _tick(ingest, now="2026-11-21T14:21:30+07:00")
    assert _shelf("state")["last_bucket"] == "20261121-1410"


@mock_aws
def test_closed_hours_do_not_count(monkeypatch: pytest.MonkeyPatch):
    _, ingest = _backend(monkeypatch)
    _shelf_plan(close_time="14:10")
    _cheese_then_empty(ingest)
    _tick(ingest)
    assert _event_keys() == []
    assert _shelf("hour#20261121-14")["checks"] == 2


@mock_aws
def test_a_saved_plan_is_recomputed_on_the_next_tick(monkeypatch: pytest.MonkeyPatch):
    _, ingest = _backend(monkeypatch)
    _shelf_plan()
    _cheese_then_empty(ingest)
    _tick(ingest)
    _shelf_plan(
        expected=(CHEESE, HOT),
        shelf_plan_updated_at="2026-11-21T14:10:00+07:00",
        shelf_recompute_requested_at="2026-11-21T14:22:30+07:00",
    )
    _tick(ingest)
    store = _table("test-store-list").get_item(Key={"store_id": "DEMO-S01"})["Item"]
    assert "shelf_recompute_requested_at" not in store
    hot = _shelf("hour#20261121-14")["skus"][HOT]  # never counted: expected from the save of 14:10 on
    assert (hot["checks"], hot["available"]) == (2, 0)
    assert _shelf("hour#20261121-14")["skus"][CHEESE]["checks"] == 4  # counted at 14:00, before the save
    assert _event_keys() == [f"20261121-1410#{CHEESE}#OOS"]


@mock_aws
def test_a_sku_new_to_the_plan_is_not_out_of_stock_before_its_first_count(monkeypatch: pytest.MonkeyPatch):
    """26/11: TH joined the plan the day the model learnt to count it; the days before must not read as empty."""
    _, ingest = _backend(monkeypatch)
    for hhmmss, counts in [
        ("140010", [("cheese145", 5)]),
        ("140510", [("cheese145", 5)]),
        ("141010", [("cheese145", 5), ("hot160", 3)]),
        ("141510", [("cheese145", 5), ("hot160", 3)]),
    ]:
        _ingest(ingest, "CAM-S01-A", hhmmss, counts)
    _shelf_plan(
        expected=(CHEESE, HOT),
        shelf_plan_updated_at="2026-11-21T14:20:00+07:00",
        shelf_recompute_requested_at="2026-11-21T14:22:30+07:00",
    )
    _tick(ingest)
    hot = _shelf("hour#20261121-14")["skus"][HOT]
    assert (hot["checks"], hot["available"]) == (2, 2)
    assert _event_keys() == []  # no "restocked after out of stock" for the first sight of it
    assert _shelf("state")["since"] == {CHEESE: "20261121-1400", HOT: "20261121-1410"}


@mock_aws
def test_a_sku_keeps_its_join_time_when_the_plan_says_one(monkeypatch: pytest.MonkeyPatch):
    _, ingest = _backend(monkeypatch)
    _shelf_plan(expected=(CHEESE, HOT), expected_since={HOT: "2026-11-21T14:05:00+07:00"})
    _cheese_then_empty(ingest)
    _tick(ingest)
    hot = _shelf("hour#20261121-14")["skus"][HOT]
    assert (hot["checks"], hot["available"]) == (3, 0)


@mock_aws
def test_the_tick_after_a_tick_remembers_what_started(monkeypatch: pytest.MonkeyPatch):
    _, ingest = _backend(monkeypatch)
    _shelf_plan()
    _cheese_then_empty(ingest)
    _tick(ingest, now="2026-11-21T14:12:00+07:00")  # 14:00 and 14:05 counted cheese
    _tick(ingest)  # 14:10 and 14:15 are empty: still expected, so out of stock
    assert _shelf("hour#20261121-14")["skus"][CHEESE]["checks"] == 4
    assert _event_keys() == [f"20261121-1410#{CHEESE}#OOS"]


def _display_moves(ingest) -> None:
    """Cheese 5 and hot 3 at the old place at 14:00 and 14:05; cheese only at the new place at 14:10 and 14:15."""
    both = [("cheese145", 5), ("hot160", 3)]
    _seen(ingest, "140010", OLD_PLACE, both)
    _seen(ingest, "140510", OLD_PLACE, both)
    _seen(ingest, "141010", NEW_PLACE, [("cheese145", 5)])
    _seen(ingest, "141510", NEW_PLACE, [("cheese145", 5)])


@mock_aws
def test_a_moved_display_keeps_counting_what_is_in_view(monkeypatch: pytest.MonkeyPatch):
    _, ingest = _backend(monkeypatch)
    _shelf_plan(expected=(CHEESE, HOT))
    _display_moves(ingest)
    _tick(ingest)
    state = _shelf("state")
    assert {k: state["skus"][HOT][k] for k in ("in_view", "not_in_view_since", "last_seen_units", "last_seen_at")} == {
        "in_view": False,
        "not_in_view_since": "20261121-1410",
        "last_seen_units": 3,
        "last_seen_at": "20261121-1405",
    }
    assert state["skus"][CHEESE]["in_view"] is True and state["skus"][CHEESE]["L"] == 5
    assert _event_keys() == []
    check = _shelf("check#20261121-1410")
    assert check["arrangement_changed"] is True and check["not_in_view"] == [HOT]
    assert _shelf("hour#20261121-14")["skus"][HOT]["unseen_checks"] == 2
    assert state["arrangements"]["CAM-S01-A"]["since"] == "20261121-1410"


@mock_aws
def test_after_a_gap_the_same_place_keeps_an_out_of_stock(monkeypatch: pytest.MonkeyPatch):
    _, ingest = _backend(monkeypatch)
    _shelf_plan(expected=(CHEESE,))
    both = [("cheese145", 5), ("hot160", 3)]
    hot = [("hot160", 3)]
    _seen(ingest, "140010", OLD_PLACE, both)
    _seen(ingest, "140510", OLD_PLACE, both)
    _seen(ingest, "141010", OLD_PLACE, hot)
    _seen(ingest, "141510", OLD_PLACE, hot)
    _seen(ingest, "153010", OLD_PLACE + 10, hot)
    _seen(ingest, "153510", OLD_PLACE + 10, hot)
    _tick(ingest, now="2026-11-21T15:42:00+07:00")
    assert _event_keys() == [f"20261121-1410#{CHEESE}#OOS"]
    assert _shelf("state")["skus"][CHEESE]["status"] == "OOS"


@mock_aws
def test_moving_away_and_back_makes_no_depleted_or_restock(monkeypatch: pytest.MonkeyPatch):
    _, ingest = _backend(monkeypatch)
    _shelf_plan(expected=(CHEESE,))
    _seen(ingest, "140010", OLD_PLACE, [("cheese145", 6)])
    _seen(ingest, "140510", OLD_PLACE, [("cheese145", 6)])
    _seen(ingest, "141010", NEW_PLACE, [("cheese145", 2), ("hot160", 3)])
    _seen(ingest, "141510", NEW_PLACE, [("cheese145", 2), ("hot160", 3)])
    _seen(ingest, "142010", OLD_PLACE, [("cheese145", 6)])
    _seen(ingest, "142510", OLD_PLACE, [("cheese145", 6)])
    _tick(ingest, now="2026-11-21T14:32:00+07:00")
    assert _event_keys() == []


@mock_aws
def test_a_product_seen_again_after_a_move_comes_back_without_an_event(monkeypatch: pytest.MonkeyPatch):
    _, ingest = _backend(monkeypatch)
    _shelf_plan(expected=(CHEESE, HOT))
    _display_moves(ingest)
    both = [("cheese145", 5), ("hot160", 4)]
    _seen(ingest, "142010", NEW_PLACE, both)
    _seen(ingest, "142510", NEW_PLACE, both)
    _tick(ingest, now="2026-11-21T14:32:00+07:00")
    hot = _shelf("state")["skus"][HOT]
    assert hot["in_view"] is True and hot["L"] == 4 and not hot.get("not_in_view_since")
    assert _event_keys() == []


@mock_aws
def test_a_product_out_of_stock_when_the_display_moves_keeps_zero_as_last_seen(monkeypatch: pytest.MonkeyPatch):
    _, ingest = _backend(monkeypatch)
    _shelf_plan(expected=(CHEESE, HOT))
    both = [("cheese145", 5), ("hot160", 3)]
    cheese = [("cheese145", 5)]
    _seen(ingest, "140010", OLD_PLACE, both)
    _seen(ingest, "140510", OLD_PLACE, both)
    _seen(ingest, "141010", OLD_PLACE, cheese)
    _seen(ingest, "141510", OLD_PLACE, cheese)
    _seen(ingest, "142010", NEW_PLACE, cheese)
    _seen(ingest, "142510", NEW_PLACE, cheese)
    _tick(ingest, now="2026-11-21T14:32:00+07:00")
    hot = _shelf("state")["skus"][HOT]
    assert (hot["in_view"], hot["last_seen_units"], hot.get("status")) == (False, 0, None)
    assert _event_keys() == [f"20261121-1410#{HOT}#OOS"]


@mock_aws
def test_checks_outside_opening_hours_do_not_set_the_arrangement(monkeypatch: pytest.MonkeyPatch):
    _, ingest = _backend(monkeypatch)
    _shelf_plan(open_time="14:10", close_time="22:00", expected=(CHEESE,))
    cheese = [("cheese145", 5)]
    _seen(ingest, "140010", NEW_PLACE, cheese)
    _seen(ingest, "140510", NEW_PLACE, cheese)
    _seen(ingest, "141010", OLD_PLACE, cheese)
    _seen(ingest, "141510", OLD_PLACE, cheese)
    _tick(ingest)
    assert all(
        not (_shelf(f"check#20261121-{b}") or {}).get("arrangement_changed") for b in ("1400", "1405", "1410", "1415")
    )
    assert _shelf("state")["arrangements"]["CAM-S01-A"]["since"] == "20261121-1410"


@mock_aws
def test_a_move_across_a_break_is_found_at_the_first_measured_check_after_it(monkeypatch: pytest.MonkeyPatch):
    # The shelf goes unmeasured for more than GAP_MINUTES (the hub off, then a sheet over it) and the display is
    # moved meanwhile: the first measured check after the break is compared with the last one before it
    _, ingest = _backend(monkeypatch)
    _shelf_plan(expected=(CHEESE, HOT))
    both = [("cheese145", 5), ("hot160", 3)]
    _seen(ingest, "140010", OLD_PLACE, both)
    _seen(ingest, "140510", OLD_PLACE, both)
    _ingest(ingest, "CAM-S01-A", "143010", [], display_visible=False)  # nothing in view: not measured
    _ingest(ingest, "CAM-S01-A", "143510", [], display_visible=False)
    _seen(ingest, "150010", NEW_PLACE, [("cheese145", 5)])
    _seen(ingest, "150510", NEW_PLACE, [("cheese145", 5)])
    _tick(ingest, now="2026-11-21T15:12:00+07:00")
    for bucket in ("1405", "1430", "1435"):
        assert not _shelf(f"check#20261121-{bucket}").get("arrangement_changed")
    assert _shelf("check#20261121-1430")["measurable"] is False
    check = _shelf("check#20261121-1500")
    assert check["arrangement_changed"] is True and check["not_in_view"] == [HOT]
    assert _view(HOT) == {
        "in_view": False,
        "not_in_view_since": "20261121-1500",
        "last_seen_units": 3,
        "last_seen_at": "20261121-1405",
    }
    state = _shelf("state")
    assert state["skus"][CHEESE]["in_view"] is True and state["skus"][CHEESE]["L"] == 5
    assert state["arrangements"]["CAM-S01-A"]["since"] == "20261121-1500"
    assert _event_keys() == []


@mock_aws
def test_a_recompute_finds_the_same_moves_as_the_tick(monkeypatch: pytest.MonkeyPatch):
    _, ingest = _backend(monkeypatch)
    _shelf_plan(expected=(CHEESE, HOT))
    _display_moves(ingest)
    _tick(ingest)
    view_keys = ("in_view", "not_in_view_since", "last_seen_units", "last_seen_at")
    before = {k: _shelf("state")["skus"][HOT][k] for k in view_keys}
    events = _event_keys()
    _shelf_plan(expected=(CHEESE, HOT), shelf_recompute_requested_at="2026-11-21T14:22:30+07:00")
    _tick(ingest)
    store = _table("test-store-list").get_item(Key={"store_id": "DEMO-S01"})["Item"]
    assert "shelf_recompute_requested_at" not in store
    assert {k: _shelf("state")["skus"][HOT][k] for k in view_keys} == before
    assert _event_keys() == events == []
    assert _shelf("check#20261121-1410")["arrangement_changed"] is True
    assert _shelf("state")["arrangements"]["CAM-S01-A"]["since"] == "20261121-1410"


@mock_aws
def test_a_recompute_finds_a_move_in_checks_older_than_the_captures_kept(monkeypatch: pytest.MonkeyPatch):
    # spec 7.9: checks whose captures are gone are replayed from their stored check# items, which keep where the
    # cans stood (positions) and which products each camera saw surely (confident_by_camera)
    _, ingest = _backend(monkeypatch)
    _shelf_plan(expected=(CHEESE, HOT))
    _display_moves(ingest)
    _tick(ingest)
    fields = ("positions", "confident_by_camera", "captures_zone")
    stored = {k: _shelf("check#20261121-1410")[k] for k in fields}
    captures = _table("test-captures")
    for item in captures.scan()["Items"]:  # nine days on, the captures of 21/11 have expired
        captures.delete_item(Key={"camera_id": item["camera_id"], "capture_id": item["capture_id"]})
    _shelf_plan(expected=(CHEESE, HOT), shelf_recompute_requested_at="2026-11-30T14:20:00+07:00")
    _tick(ingest, now="2026-11-30T14:22:00+07:00")
    store = _table("test-store-list").get_item(Key={"store_id": "DEMO-S01"})["Item"]
    assert "shelf_recompute_requested_at" not in store
    replayed = _shelf("check#20261121-1410")
    assert replayed["arrangement_changed"] is True and replayed["not_in_view"] == [HOT]
    assert {k: replayed[k] for k in fields} == stored
    assert _view(HOT) == {
        "in_view": False,
        "not_in_view_since": "20261121-1410",
        "last_seen_units": 3,
        "last_seen_at": "20261121-1405",
    }
    cheese = _shelf("state")["skus"][CHEESE]
    assert cheese["in_view"] is True and cheese["L"] == 5  # seen surely at the new place: counted on
    assert _event_keys() == []
