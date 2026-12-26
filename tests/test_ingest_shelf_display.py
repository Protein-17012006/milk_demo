"""Ingest: checks that cannot see the display, gaps, and products away from the zone."""

from __future__ import annotations

import pytest
from backend_support import (
    AUDIT_14,
    CHEESE,
    HOT,
    NEW_PLACE,
    NOW,
    OLD_PLACE,
    TRN_14,
    _at,
    _audits,
    _backend,
    _correct,
    _corrections,
    _event_keys,
    _ingest,
    _kpi,
    _put_shelf,
    _rollup_item,
    _seen,
    _shelf,
    _shelf_plan,
    _sure_at,
    _table,
    _tick,
    _two_frames_at_14,
    _units,
)
from moto import mock_aws

# --- Reliability: checks without the display are not measured, gaps (spec 2026-11-24-reliability 1.1c) ---


@mock_aws
def test_a_capture_without_the_display_leaves_the_shelf_numbers(monkeypatch: pytest.MonkeyPatch):
    api, ingest = _backend(monkeypatch)
    _ingest(ingest, "CAM-S01-A", "140000", [("cheese145", 5)])
    _ingest(ingest, "CAM-S01-A", "140500", [], display_visible=False)
    assert _units(api)[CHEESE] == 5
    status = _shelf("display#CAM-S01-A")
    assert (status["visible"], status["since"]) == (False, "2026-11-21T14:05:00+07:00")


@mock_aws
def test_a_marginal_zone_score_without_boxes_leaves_the_shelf_numbers(monkeypatch: pytest.MonkeyPatch):
    # 03/12 16:55: the snack table scored 0.61 in the zone with no box at all; it counted every product down to 0
    api, ingest = _backend(monkeypatch)
    _ingest(ingest, "CAM-S01-A", "140000", [("cheese145", 5)], display_visible=True, display_score=0.91)
    _ingest(ingest, "CAM-S01-A", "140500", [], display_visible=True, display_score=0.61)
    assert _units(api)[CHEESE] == 5
    status = _shelf("display#CAM-S01-A")
    assert (status["visible"], status["since"]) == (False, "2026-11-21T14:05:00+07:00")


@mock_aws
def test_checks_with_a_marginal_zone_score_and_no_boxes_are_not_measured(monkeypatch: pytest.MonkeyPatch):
    _, ingest = _backend(monkeypatch)
    _shelf_plan()
    for hhmmss, units, score in [("140010", 5, 0.91), ("140510", 5, 0.91), ("141010", 0, 0.61), ("141510", 0, 0.61)]:
        rows = [("cheese145", units)] if units else []
        _ingest(ingest, "CAM-S01-A", hhmmss, rows, display_visible=True, display_score=score)
    _tick(ingest)
    assert _event_keys() == [] and _shelf("hour#20261121-14")["unmeasured_checks"] == 2
    assert _shelf("check#20261121-1410")["unmeasured_reason"] == "display_not_visible"


@mock_aws
def test_a_hidden_capture_with_rows_changes_no_stock_and_queues_nothing(monkeypatch: pytest.MonkeyPatch):
    # the night phantom boxes: with the display packed away the model still draws boxes on whatever is in the zone
    api, ingest = _backend(monkeypatch)
    _ingest(ingest, "CAM-S01-A", "140000", [("cheese145", 5)])
    boxes = [("cheese145", 9), ("hot160", 1)]
    phantom = [{"sku_id": "cheese145", "conf": 0.5, "box": [10, 20, 50, 80]}]  # low confidence: not "products in frame"
    _ingest(ingest, "CAM-S01-A", "140500", boxes, detections=phantom, flagged=("hot160",), display_visible=False)
    units = _units(api)
    assert (units[CHEESE], units[HOT]) == (5, 0)
    stock = _table("test-latest-stock").get_item(Key={"store_id": "DEMO-S01", "sku_id": CHEESE})["Item"]
    assert (stock["capture_id"], stock["recent_counts"]) == ("CAP-S01-20261121-140000", [5])
    assert "Item" not in _table("test-latest-stock").get_item(Key={"store_id": "DEMO-S01", "sku_id": HOT})
    assert _table("test-review-queue").scan()["Items"] == []
    # the same capture with the display in view does both: the helper's flagged row really reaches the queue
    _ingest(ingest, "CAM-S01-A", "141000", boxes, flagged=("hot160",), display_visible=True)
    assert [q["queue_key"] for q in _table("test-review-queue").scan()["Items"]] == [f"CAM-S01-A#{HOT}#Low Confidence"]


@mock_aws
def test_a_record_without_display_fields_still_updates_the_shelf_numbers(monkeypatch: pytest.MonkeyPatch):
    # workers older than the display check send neither field: their captures see the display, as before
    api, ingest = _backend(monkeypatch)
    _ingest(ingest, "CAM-S01-A", "140000", [("cheese145", 5), ("hot160", 2)])
    _ingest(ingest, "CAM-S01-A", "140500", [("cheese145", 4)])
    units = _units(api)
    assert (units[CHEESE], units[HOT]) == (4, 0)  # updated, and a SKU the capture no longer shows counts down
    status = _shelf("display#CAM-S01-A")
    assert (status["visible"], status["since"], status["last_visible_at"]) == (
        True,
        "2026-11-21T14:00:00+07:00",
        "2026-11-21T14:05:00+07:00",
    )


@mock_aws
def test_a_late_older_capture_does_not_turn_the_display_status_back(monkeypatch: pytest.MonkeyPatch):
    # SQS and hub re-sends do not keep order: the status follows the newest capture applied
    _, ingest = _backend(monkeypatch)
    _ingest(ingest, "CAM-S01-A", "140500", [("cheese145", 5)], display_visible=True)
    _ingest(ingest, "CAM-S01-A", "140000", [], display_visible=False)
    status = _shelf("display#CAM-S01-A")
    assert (status["visible"], status["since"], status["updated_at"]) == (
        True,
        "2026-11-21T14:05:00+07:00",
        "2026-11-21T14:05:00+07:00",
    )
    _ingest(ingest, "CAM-S01-A", "141000", [], display_visible=False)
    _ingest(ingest, "CAM-S01-A", "140700", [("cheese145", 5)], display_visible=True)  # late, but it saw the display
    status = _shelf("display#CAM-S01-A")
    assert (status["visible"], status["since"], status["last_visible_at"], status["updated_at"]) == (
        False,
        "2026-11-21T14:10:00+07:00",
        "2026-11-21T14:07:00+07:00",
        "2026-11-21T14:10:00+07:00",
    )


@mock_aws
def test_a_photo_dated_ahead_of_the_clock_does_not_hold_the_display_status(monkeypatch: pytest.MonkeyPatch):
    # one photo from a machine whose clock was wrong: the status must not wait until that hour has come
    _, ingest = _backend(monkeypatch)
    _at(ingest, monkeypatch, "2026-11-21T14:00:30+07:00")
    _ingest(ingest, "CAM-S01-A", "200000", [("cheese145", 5)], display_visible=True)
    status = _shelf("display#CAM-S01-A")
    assert (status["updated_at"], status["last_visible_at"]) == ("2026-11-21T14:00:30+07:00",) * 2
    _at(ingest, monkeypatch, "2026-11-21T14:05:10+07:00")
    _ingest(ingest, "CAM-S01-A", "140500", [], display_visible=False)
    status = _shelf("display#CAM-S01-A")
    assert (status["visible"], status["since"], status["updated_at"]) == (
        False,
        "2026-11-21T14:05:00+07:00",
        "2026-11-21T14:05:00+07:00",
    )


@mock_aws
def test_a_photo_dated_ahead_of_the_clock_does_not_keep_a_product_in_stock(monkeypatch: pytest.MonkeyPatch):
    # its own hour stood on every product it showed, and one that then sold out was not counted down before that hour
    api, ingest = _backend(monkeypatch)
    _at(ingest, monkeypatch, "2026-11-21T14:00:30+07:00")
    _ingest(ingest, "CAM-S01-A", "200000", [("cheese145", 5), ("hot160", 2)])
    stock = _table("test-latest-stock").get_item(Key={"store_id": "DEMO-S01", "sku_id": CHEESE})["Item"]
    assert (stock["capture_timestamp"], stock["capture_id"]) == (
        "2026-11-21T14:00:30+07:00",
        "CAP-S01-20261121-200000",
    )
    _at(ingest, monkeypatch, "2026-11-21T14:05:40+07:00")
    _ingest(ingest, "CAM-S01-A", "140500", [("hot160", 2)])
    assert (_units(api)[CHEESE], _units(api)[HOT]) == (0, 2)


@mock_aws
def test_a_photo_dated_ahead_of_the_clock_still_counts_down_what_it_does_not_show(monkeypatch: pytest.MonkeyPatch):
    api, ingest = _backend(monkeypatch)
    _at(ingest, monkeypatch, "2026-11-21T14:00:30+07:00")
    _ingest(ingest, "CAM-S01-A", "140000", [("cheese145", 5), ("hot160", 2)])
    _at(ingest, monkeypatch, "2026-11-21T14:05:30+07:00")
    _ingest(ingest, "CAM-S01-A", "200000", [("hot160", 2)])
    assert (_units(api)[CHEESE], _units(api)[HOT]) == (0, 2)


@mock_aws
def test_photos_of_a_fast_clock_handled_in_one_second_still_count_down(monkeypatch: pytest.MonkeyPatch):
    # a clock two minutes ahead and a queue that empties at once: every photo counts as taken in the same second
    api, ingest = _backend(monkeypatch)
    _at(ingest, monkeypatch, "2026-11-21T14:00:40+07:00")
    _ingest(ingest, "CAM-S01-A", "140200", [("cheese145", 5), ("hot160", 2)])
    for hhmmss in ("140210", "140220"):
        _ingest(ingest, "CAM-S01-A", hhmmss, [("hot160", 2)])
    assert (_units(api)[CHEESE], _units(api)[HOT]) == (0, 2)


@mock_aws
def test_checks_without_the_display_make_no_out_of_stock(monkeypatch: pytest.MonkeyPatch):
    _, ingest = _backend(monkeypatch)
    _shelf_plan()
    for hhmmss, units, seen in [("140010", 5, True), ("140510", 5, True), ("141010", 0, False), ("141510", 0, False)]:
        _ingest(ingest, "CAM-S01-A", hhmmss, [("cheese145", units)] if units else [], display_visible=seen)
    _tick(ingest)
    assert _event_keys() == [] and _shelf("hour#20261121-14")["unmeasured_checks"] == 2
    assert _shelf("check#20261121-1410")["unmeasured_reason"] == "display_not_visible"
    assert "unmeasured_reason" not in _shelf("check#20261121-1405")


@mock_aws
def test_events_after_a_gap_are_marked(monkeypatch: pytest.MonkeyPatch):
    _, ingest = _backend(monkeypatch)
    _shelf_plan()
    for hhmmss, units in [("140010", 5), ("140510", 5), ("150010", 0), ("150510", 0)]:
        _ingest(ingest, "CAM-S01-A", hhmmss, [("cheese145", units)] if units else [])
    _tick(ingest, now="2026-11-21T15:12:00+07:00")
    event = _table("test-shelf-events").get_item(
        Key={"store_id": "DEMO-S01", "event_key": f"20261121-1500#{CHEESE}#OOS"}
    )["Item"]
    assert (event["after_gap"], event["gap_from"], event["gap_to"]) == (True, "20261121-1405", "20261121-1500")


@mock_aws
def test_shelf_state_and_gaps_carry_over_between_ticks(monkeypatch: pytest.MonkeyPatch):
    # one check per tick: the level not set yet, the last measured check and the gap all go through the state item
    _, ingest = _backend(monkeypatch)
    _shelf_plan()
    for hhmmss, units in [("140010", 5), ("140510", 5), ("150010", 0), ("150510", 0)]:
        _ingest(ingest, "CAM-S01-A", hhmmss, [("cheese145", units)] if units else [])
    for hhmmss in ("140730", "141230", "150730", "151230"):
        _tick(ingest, now=f"2026-11-21T{hhmmss[:2]}:{hhmmss[2:4]}:{hhmmss[4:]}+07:00")
    assert _event_keys() == [f"20261121-1500#{CHEESE}#OOS"]
    event = _table("test-shelf-events").get_item(
        Key={"store_id": "DEMO-S01", "event_key": f"20261121-1500#{CHEESE}#OOS"}
    )["Item"]
    assert (event["after_gap"], event["gap_from"], event["gap_to"]) == (True, "20261121-1405", "20261121-1500")


@mock_aws
def test_a_recompute_replays_measured_checks_and_gaps_from_stored_checks(monkeypatch: pytest.MonkeyPatch):
    # days whose captures have expired are replayed from their check# items; items stored before this change have
    # no measurable field and count as measured
    _, ingest = _backend(monkeypatch)
    _shelf_plan()
    for minute, units, measurable in [
        ("1400", 5, None),
        ("1405", 5, None),
        ("1410", 0, False),
        ("1415", 0, False),
        ("1500", 0, True),
        ("1505", 0, True),
    ]:
        fields = {"bucket": f"20261121-{minute}", "counts": {CHEESE: units}, "captures": 1, "cameras": ["CAM-S01-A"]}
        if measurable is not None:
            fields["measurable"] = measurable
        if measurable is False:
            fields["unmeasured_reason"] = "display_not_visible"
        _put_shelf(f"check#20261121-{minute}", **fields, confident_skus=[CHEESE] if units else [])
    ingest.lambda_handler({"action": "shelf_recompute", "store_id": "DEMO-S01", "now": "2026-11-21T15:12:00+07:00"})
    assert _event_keys() == [f"20261121-1500#{CHEESE}#OOS"]
    event = _table("test-shelf-events").get_item(
        Key={"store_id": "DEMO-S01", "event_key": f"20261121-1500#{CHEESE}#OOS"}
    )["Item"]
    assert (event["after_gap"], event["gap_from"], event["gap_to"]) == (True, "20261121-1405", "20261121-1500")
    hour = _shelf("hour#20261121-14")
    assert (hour["checks"], hour["unmeasured_checks"]) == (2, 2)
    assert (_shelf("check#20261121-1410")["measurable"], _shelf("state")["last_measured_bucket"]) == (
        False,
        "20261121-1505",
    )


@mock_aws
def test_kpi_says_how_many_hours_were_measured(monkeypatch: pytest.MonkeyPatch):
    api, _ = _backend(monkeypatch)
    _at(api, monkeypatch, NOW)  # 28/11 12:00, open 06:00-22:00: checks up to 11:55 are closed
    _shelf_plan()
    _put_shelf("hour#20261128-09", **_rollup_item(6, 6, 0), unmeasured_checks=2)
    coverage = _kpi(api, days="1")["coverage"]
    # the store's first rollup is 09:00 today: open from 09:00 to 11:55 = 36 checks
    assert coverage == {"measured_hours": 0.5, "open_hours": 3.0, "display_away_hours": 0.2}
    # an old rollup without unmeasured_checks counts none; counted since 26/11, so the window start decides
    _put_shelf("day#20261127", **_rollup_item(12, 12, 0))
    _put_shelf("hour#20261126-10", **_rollup_item(4, 4, 0))
    coverage = _kpi(api, days="2")["coverage"]
    assert coverage["measured_hours"] == 1.0 and coverage["display_away_hours"] == 0.0
    assert coverage["open_hours"] == 22.0  # all of 27/11 (192 checks) plus 72 today
    assert _kpi(api, days="1")["coverage"]["open_hours"] == 6.0  # 06:00 to 11:55 today = 72 checks


# --- Products in frame keep the numbers going; nothing is counted down after a move or while not in view ---


def _hot_row() -> dict:
    return _table("test-latest-stock").get_item(Key={"store_id": "DEMO-S01", "sku_id": HOT})["Item"]


def _cheese_and_hot_at_the_old_place(ingest) -> None:
    both = [("cheese145", 5), ("hot160", 3)]
    _seen(ingest, "140010", OLD_PLACE, both)
    _seen(ingest, "140510", OLD_PLACE, both)


def _moved_and_ticked(ingest) -> None:
    """The tick knows the old place, the display moves, and the next tick finds Hot not in view at the new place."""
    _cheese_and_hot_at_the_old_place(ingest)
    _tick(ingest, now="2026-11-21T14:12:00+07:00")
    _seen(ingest, "141010", NEW_PLACE, [("cheese145", 5)])
    _seen(ingest, "141510", NEW_PLACE, [("cheese145", 5)])
    _tick(ingest, now="2026-11-21T14:22:00+07:00")


@mock_aws
def test_a_capture_with_products_away_from_the_zone_updates_the_shelf_numbers(monkeypatch: pytest.MonkeyPatch):
    api, ingest = _backend(monkeypatch)
    _seen(ingest, "140010", NEW_PLACE, [("cheese145", 5)])  # the zone check fails, five sure boxes elsewhere
    assert _units(api)[CHEESE] == 5
    assert _shelf("display#CAM-S01-A")["visible"] is True


@mock_aws
def test_no_count_down_right_after_a_move(monkeypatch: pytest.MonkeyPatch):
    api, ingest = _backend(monkeypatch)
    _shelf_plan(expected=(CHEESE, HOT))
    _cheese_and_hot_at_the_old_place(ingest)
    _tick(ingest, now="2026-11-21T14:12:00+07:00")  # the state knows the old place
    _seen(ingest, "141010", NEW_PLACE, [("cheese145", 5)])  # moved, and the next tick has not seen it yet
    assert _hot_row()["recent_counts"] == [3, 3]
    cheese = _table("test-latest-stock").get_item(Key={"store_id": "DEMO-S01", "sku_id": CHEESE})["Item"]
    assert cheese["recent_counts"] == [5, 5, 5]  # what is in view is still counted


@mock_aws
def test_a_product_not_in_view_is_not_counted_down(monkeypatch: pytest.MonkeyPatch):
    api, ingest = _backend(monkeypatch)
    _shelf_plan(expected=(CHEESE, HOT))
    _moved_and_ticked(ingest)  # Hot is not in view, the arrangement is at the new place
    assert _shelf("state")["skus"][HOT]["in_view"] is False
    _seen(ingest, "142010", NEW_PLACE, [("cheese145", 5)])
    assert _hot_row()["recent_counts"] == [3, 3]
    assert _hot_row()["capture_id"] == "CAP-S01-20261121-140510"
    cheese = _table("test-latest-stock").get_item(Key={"store_id": "DEMO-S01", "sku_id": CHEESE})["Item"]
    assert cheese["capture_id"] == "CAP-S01-20261121-142010"  # what is in view is counted


@mock_aws
def test_a_late_capture_from_the_old_place_counts_nothing_down(monkeypatch: pytest.MonkeyPatch):
    api, ingest = _backend(monkeypatch)
    _shelf_plan(expected=(CHEESE, HOT))
    _moved_and_ticked(ingest)  # the arrangement is at the new place
    _seen(ingest, "140830", OLD_PLACE, [("cheese145", 5)])  # a late capture of the old place, without Hot
    assert _hot_row()["recent_counts"] == [3, 3]


@mock_aws
def test_training_frames_come_from_captures_that_see_products_away_from_the_zone(monkeypatch: pytest.MonkeyPatch):
    _, ingest = _backend(monkeypatch)
    five = [("cheese145", 5)]
    for t in ("140700", "141200"):
        _ingest(
            ingest,
            "CAM-S01-A",
            t,
            five,
            detections=_sure_at(NEW_PLACE, five),
            with_frame=True,
            display_visible=False,
        )
    ingest.lambda_handler({"action": "sample_audits", "hour": "20261121-14"})
    a = _audits()
    assert set(a) == {AUDIT_14, TRN_14}


@mock_aws
def test_a_frame_request_for_a_capture_that_sees_products_away_from_the_zone_is_served(monkeypatch: pytest.MonkeyPatch):
    api, ingest = _backend(monkeypatch)
    five = [("hot160", 5)]
    _ingest(
        ingest,
        "CAM-S01-A",
        "130500",
        five,
        detections=_sure_at(NEW_PLACE, five),
        with_frame=True,
        display_visible=False,
    )
    _two_frames_at_14(ingest)
    cid = _correct(api, "CAP-S01-20261121-130500")
    ingest.lambda_handler({"action": "sample_audits", "hour": "20261121-14"})
    trn = _audits()[TRN_14]
    assert (trn["capture_id"], trn["picked_by"], trn["correction_id"]) == ("CAP-S01-20261121-130500", "correction", cid)
    assert _corrections()[cid]["label_request"] == "queued"
