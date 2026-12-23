"""API: the Dashboard numbers (KPIs, trends, series, shelf events)."""

from __future__ import annotations

import pytest
from backend_support import (
    AUDIT_14,
    CHEESE,
    HOT,
    NEW_PLACE,
    NOW,
    OLD_PLACE,
    TH_SWEET,
    _at,
    _backend,
    _call,
    _event_keys,
    _ingest,
    _kpi,
    _one_pending_audit,
    _put_shelf,
    _rollup_item,
    _seen,
    _shelf,
    _shelf_plan,
    _table,
    _tick,
    _view,
)
from botocore.exceptions import ClientError
from moto import mock_aws


@mock_aws
def test_kpi_osa_and_restock_rate_against_the_previous_period(monkeypatch: pytest.MonkeyPatch):
    api, _ = _backend(monkeypatch)
    _at(api, monkeypatch, NOW)
    _shelf_plan()
    _put_shelf("day#20261127", **_rollup_item(100, 64, 201))  # inside the last 14 days (15/11-28/11)
    _put_shelf("day#20261110", **_rollup_item(100, 60, 150))  # inside the 14 days before (01/11-14/11)
    kpi = _kpi(api, days="14")
    assert (kpi["osa"]["value"], kpi["osa"]["previous"], kpi["osa"]["blocked_reason"]) == (0.64, 0.6, None)
    r = kpi["restock_rate"]
    # each period has one day with checks, so its units are that day's rate
    assert (r["units_per_day"], r["previous_units_per_day"], r["change_pct"], r["blocked_reason"]) == (
        201.0,
        150.0,
        34.0,
        None,
    )


@mock_aws
def test_restock_rate_is_per_day_that_has_checks(monkeypatch: pytest.MonkeyPatch):
    """26/11: 47 units over the 5 days the camera ran read 3.4 a day on 14 days and 0.5 a day on 90."""
    api, _ = _backend(monkeypatch)
    _at(api, monkeypatch, NOW)
    _shelf_plan()
    _put_shelf("day#20261127", **_rollup_item(100, 64, 20))
    _put_shelf("day#20261126", **_rollup_item(100, 64, 10))
    _put_shelf("day#20261125", **_rollup_item(0, 0, 0))  # a day without a counted check is not a day of data
    for days in ("14", "90"):
        r = _kpi(api, days=days)["restock_rate"]
        assert (r["units_per_day"], r["measured_days"]) == (15.0, 2)


@mock_aws
def test_kpi_on_shelf_units_follow_the_category_and_store_filters(monkeypatch: pytest.MonkeyPatch):
    api, ingest = _backend(monkeypatch)
    _at(api, monkeypatch, "2026-11-21T14:22:00+07:00")
    _ingest(ingest, "CAM-S01-A", "140010", [("cheese145", 3), ("TMP-MLK-TH-00", 2)])
    assert _kpi(api)["total_on_shelf_units"] == 5
    assert _kpi(api, category="Milk")["total_on_shelf_units"] == 2
    assert _kpi(api, category="Snacks")["total_on_shelf_units"] == 3
    assert _kpi(api, store_id="DEMO-S01", category="Snacks")["total_on_shelf_units"] == 3


def _hot_not_in_view(api, ingest, monkeypatch: pytest.MonkeyPatch) -> None:
    """Plan Cheese + Hot; the display moves at 14:10 and Hot's place leaves the frame (its row still holds 3)."""
    _at(api, monkeypatch, "2026-11-21T14:22:00+07:00")
    _shelf_plan(expected=(CHEESE, HOT))
    _seen(ingest, "140010", OLD_PLACE, [("cheese145", 5), ("hot160", 3)])
    _seen(ingest, "140510", OLD_PLACE, [("cheese145", 5), ("hot160", 3)])
    _tick(ingest, now="2026-11-21T14:12:00+07:00")
    _seen(ingest, "141010", NEW_PLACE, [("cheese145", 5)])
    _seen(ingest, "141510", NEW_PLACE, [("cheese145", 5)])
    _tick(ingest)


def _products(api) -> dict[str, dict]:
    return {p["sku_id"]: p for p in _call(api, "GET", "/v1/products", groups="datagent")[1]["items"]}


@mock_aws
def test_products_say_not_in_view_with_since_and_last_seen(monkeypatch: pytest.MonkeyPatch):
    api, ingest = _backend(monkeypatch)
    _hot_not_in_view(api, ingest, monkeypatch)
    items = _products(api)
    assert items[HOT]["stock_status"] == "NOT_IN_VIEW"
    assert items[HOT]["not_in_view"] == {
        "since": "2026-11-21T14:10:00+07:00",
        "last_units": 3,
        "last_at": "2026-11-21T14:05:00+07:00",
    }
    assert items[CHEESE]["stock_status"] == "IN_STOCK" and "not_in_view" not in items[CHEESE]


@mock_aws
def test_products_not_in_view_read_failure_leaves_the_list_answering(monkeypatch: pytest.MonkeyPatch):
    api, ingest = _backend(monkeypatch)
    _hot_not_in_view(api, ingest, monkeypatch)

    class Broken:
        def Table(self, _name):  # noqa: N802 - boto3's name
            return self

        def get_item(self, **_kw):
            raise ClientError({"Error": {"Code": "ProvisionedThroughputExceededException", "Message": "x"}}, "GetItem")

    assert api._shelf_states(Broken(), [{"store_id": "DEMO-S01"}]) == {}
    assert api._not_in_view_by_store(Broken(), [{"store_id": "DEMO-S01"}]) == {}


@mock_aws
def test_a_product_in_view_at_one_store_is_not_marked_not_in_view(monkeypatch: pytest.MonkeyPatch):
    api, _ = _backend(monkeypatch)

    def gone(since, units):
        return {"in_view": False, "not_in_view_since": since, "last_seen_units": units, "last_seen_at": "20261121-1355"}

    states = {
        "A": {"skus": {"X": gone("20261121-1400", 1), "Y": gone("20261121-1400", 2), "Z": gone("20261121-1410", 4)}},
        "B": {"skus": {"X": {"in_view": True}, "Y": gone("20261121-1420", 7)}},
    }
    by_store = {
        s: {k: api.shelf.view_of(v) for k, v in st["skus"].items() if api.shelf.view_of(v)} for s, st in states.items()
    }
    merged = api._merge_not_in_view(by_store, states)
    assert set(merged) == {"Y", "Z"}  # X is in view at B
    assert merged["Y"]["last_units"] == 7  # the store with the newest "since"


@mock_aws
def test_kpi_on_shelf_units_leave_out_products_not_in_view(monkeypatch: pytest.MonkeyPatch):
    api, ingest = _backend(monkeypatch)
    _hot_not_in_view(api, ingest, monkeypatch)
    assert _products(api)[HOT]["unit_count"] == 3  # the row still holds the last count
    assert _kpi(api)["total_on_shelf_units"] == 5
    assert _kpi(api, store_id="DEMO-S01")["total_on_shelf_units"] == 5
    assert _kpi(api, category="Snacks")["total_on_shelf_units"] == 5


@mock_aws
def test_oos_now_does_not_count_a_product_not_in_view(monkeypatch: pytest.MonkeyPatch):
    api, ingest = _backend(monkeypatch)
    _at(api, monkeypatch, "2026-11-21T14:32:00+07:00")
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
    assert _kpi(api)["oos_now"]["count"] == 0
    assert _products(api)[HOT]["stock_status"] == "NOT_IN_VIEW"


def _stored_check(bucket: str, counts: dict[str, int], x: int) -> None:
    """A measured check# item as the tick stores it: CAM-S01-A's cans stood at x, each product counted seen surely."""
    sure = sorted(counts)
    _put_shelf(
        f"check#{bucket}",
        bucket=bucket,
        counts=counts,
        captures=1,
        captures_visible=1,
        cameras=["CAM-S01-A"],
        confident_skus=sure,
        confident_by_camera={"CAM-S01-A": sure},
        positions={"CAM-S01-A": [x, 60]},
        captures_zone=int(x == OLD_PLACE),
        measurable=True,
    )


@mock_aws
def test_a_recompute_long_after_a_move_keeps_a_product_not_in_view(monkeypatch: pytest.MonkeyPatch):
    # A plan saved more than RECOMPUTE_DAYS after a move, Hot's tray still out of frame: the move is older than every
    # check replayed, so Hot stays not in view as stored (as `since` is kept). Started again in view, its empty place
    # would read Out of stock (spec 3).
    api, ingest = _backend(monkeypatch)
    _hot_not_in_view(api, ingest, monkeypatch)  # the display moves on 21/11 at 14:10
    for minute in ("1400", "1405", "1410"):
        _stored_check(f"20261207-{minute}", {CHEESE: 5}, NEW_PLACE)  # 16 days on, Cheese is still all there is
    _shelf_plan(expected=(CHEESE, HOT), shelf_recompute_requested_at="2026-12-07T14:20:00+07:00")
    _tick(ingest, now="2026-12-07T14:22:00+07:00")  # replays 22/11 to 07/12
    assert _view(HOT) == {
        "in_view": False,
        "not_in_view_since": "20261121-1410",
        "last_seen_units": 3,
        "last_seen_at": "20261121-1405",
    }
    assert "status" not in _shelf("state")["skus"][HOT]
    assert _shelf("check#20261207-1410")["not_in_view"] == [HOT]
    assert _event_keys() == []
    _at(api, monkeypatch, "2026-12-07T14:22:00+07:00")
    assert _products(api)[HOT]["stock_status"] == "NOT_IN_VIEW"
    assert _kpi(api)["oos_now"]["count"] == 0
    _shelf_plan(expected=(CHEESE,), shelf_recompute_requested_at="2026-12-07T14:21:00+07:00")
    _tick(ingest, now="2026-12-07T14:23:00+07:00")
    assert HOT not in _shelf("state")["skus"]  # taken off the plan: nothing of it is carried


@mock_aws
def test_a_product_kept_not_in_view_by_a_recompute_comes_back_when_seen_surely(monkeypatch: pytest.MonkeyPatch):
    # what a recompute carries is the usual not-in-view state: a sure sighting in a measured check brings Hot back,
    # fresh and with no event
    api, ingest = _backend(monkeypatch)
    _hot_not_in_view(api, ingest, monkeypatch)
    _stored_check("20261207-1400", {CHEESE: 5}, NEW_PLACE)
    _stored_check("20261207-1405", {CHEESE: 5, HOT: 4}, NEW_PLACE)
    _stored_check("20261207-1410", {CHEESE: 5, HOT: 4}, NEW_PLACE)
    _shelf_plan(expected=(CHEESE, HOT), shelf_recompute_requested_at="2026-12-07T14:20:00+07:00")
    _tick(ingest, now="2026-12-07T14:22:00+07:00")
    assert _shelf("check#20261207-1400")["not_in_view"] == [HOT]
    assert _shelf("check#20261207-1405")["not_in_view"] == []
    hot = _shelf("state")["skus"][HOT]
    assert hot["in_view"] is True and hot["L"] == 4 and "not_in_view_since" not in hot
    assert _event_keys() == []


@mock_aws
def test_kpi_says_whether_the_cameras_see_the_display(monkeypatch: pytest.MonkeyPatch):
    api, ingest = _backend(monkeypatch)
    _at(api, monkeypatch, "2026-11-21T14:22:00+07:00")
    _ingest(ingest, "CAM-S01-A", "140010", [("cheese145", 3)], display_visible=True)
    _ingest(ingest, "CAM-S01-A", "140510", [], display_visible=False)
    (display,) = _kpi(api)["displays"]
    assert (display["camera_id"], display["visible"]) == ("CAM-S01-A", False)
    assert display["last_visible_at"] == "2026-11-21T14:00:10+07:00"


@mock_aws
def test_a_correction_with_the_items_key_checks_it_off_and_keeps_the_mismatch_type(monkeypatch: pytest.MonkeyPatch):
    """The website's Correct button (26/11): one save answers the flagged reading and its queue item."""
    api, ingest = _backend(monkeypatch)
    _ingest(ingest, "CAM-S01-A", "140010", [("hot160", 1)], flagged=("hot160",))
    (item,) = _table("test-review-queue").scan()["Items"]
    assert item["status"] == "Chờ duyệt"
    body = {
        "store_id": "DEMO-S01",
        "queue_key": item["queue_key"],
        "reading_id": item["reading_id"],
        "capture_id": item["capture_id"],
        "sku_id": HOT,
        "corrected_sku_id": CHEESE,
        "discrepancy_category": "Not on the shelf (false reading)",
        "action": "correct",
    }
    status, out = _call(api, "POST", "/v1/corrections", groups="team_admin", body=body)
    assert (status, out["status"]) == (201, "Đã sửa")
    (item,) = _table("test-review-queue").scan()["Items"]
    assert (item["status"], item["reviewed_by"], item["correction_id"]) == (
        "Đã sửa",
        "tester@datagent.io",
        out["correction_id"],
    )
    (saved,) = _table("test-corrections").scan()["Items"]
    assert (saved["reading_id"], saved["corrected_sku_id"]) == (body["reading_id"], CHEESE)
    assert saved["discrepancy_category"] == "Not on the shelf (false reading)"


def _no_scan_of_captures(monkeypatch: pytest.MonkeyPatch, api) -> None:
    """The captures table holds a week of boxes (30 MB on 16/12/2026): a page must never scan it."""
    real = api.scan_all

    def scan_all(table, **kwargs):
        assert table.name != "test-captures"
        return real(table, **kwargs)

    monkeypatch.setattr(api, "scan_all", scan_all)


@mock_aws
def test_kpi_capture_numbers_are_of_the_last_day(monkeypatch: pytest.MonkeyPatch):
    api, ingest = _backend(monkeypatch)
    _no_scan_of_captures(monkeypatch, api)
    for hhmmss in ("110010", "130010", "130510", "131010"):
        _ingest(ingest, "CAM-S01-A", hhmmss, [("cheese145", 2)])
    for capture, ms in (("110010", 900), ("130010", 20), ("130510", 40), ("131010", 0)):  # 0 = unknown time
        _table("test-captures").update_item(
            Key={"camera_id": "CAM-S01-A", "capture_id": f"CAP-S01-20261121-{capture}"},
            UpdateExpression="SET processing_time_ms = :ms",
            ExpressionAttributeValues={":ms": ms},
        )
    _at(api, monkeypatch, "2026-11-22T12:00:00+07:00")  # the capture of 11:00 is over a day old
    kpi = _kpi(api, groups="field_team")
    assert (kpi["captures_count"], kpi["active_stores_monitored"], kpi["avg_processing_time_ms"]) == (3, 1, 30)
    _at(api, monkeypatch, "2026-11-29T12:00:00+07:00")  # nothing for over a week
    kpi = _kpi(api, groups="field_team")
    assert (kpi["captures_count"], kpi["active_stores_monitored"], kpi["avg_processing_time_ms"]) == (0, 0, 0)


@mock_aws
def test_stores_tell_their_newest_capture(monkeypatch: pytest.MonkeyPatch):
    api, ingest = _backend(monkeypatch)
    _no_scan_of_captures(monkeypatch, api)
    _table("test-store-list").put_item(Item={"store_id": "DEMO-S02", "store_name": "Demo Store S02"})
    _ingest(ingest, "CAM-S01-A", "140010", [("cheese145", 2)])
    _ingest(ingest, "CAM-S01-B", "140510", [], display_visible=False)  # a camera that sees no shelf still sends
    _ingest(ingest, "CAM-S01-A", "135510", [("cheese145", 2)])  # an older one, delivered late

    def stores(now: str) -> dict[str, tuple]:
        _at(api, monkeypatch, now)
        status, body = _call(api, "GET", "/v1/stores", groups="datagent")
        assert status == 200
        assert body["active_monitored"] == sum(s["has_recent_capture"] for s in body["items"])
        return {s["store_id"]: (s["last_capture_timestamp"], s["has_recent_capture"]) for s in body["items"]}

    found = stores("2026-11-21T14:10:00+07:00")
    assert (found["DEMO-S01"], found["DEMO-S02"]) == (("2026-11-21T14:05:10+07:00", True), (None, False))
    after_a_week = stores("2026-11-29T14:10:00+07:00")["DEMO-S01"]  # the date is kept, the store is not active
    assert after_a_week == ("2026-11-21T14:05:10+07:00", False)


@mock_aws
def test_oos_now_counts_expected_skus_out_of_stock(monkeypatch: pytest.MonkeyPatch):
    api, _ = _backend(monkeypatch)
    _at(api, monkeypatch, NOW)
    _shelf_plan(expected=(CHEESE, HOT))
    skus = {CHEESE: {"status": "OOS"}, HOT: {"status": "IN_STOCK"}, TH_SWEET: {"status": "OOS"}}  # TH not expected
    _put_shelf("state", last_bucket="20261128-1150", skus=skus)
    oos = _kpi(api)["oos_now"]
    assert (oos["count"], oos["as_of"], oos["blocked_reason"]) == (1, "20261128-1150", None)


@mock_aws
def test_top_50_accuracy_needs_labelled_frames(monkeypatch: pytest.MonkeyPatch):
    api, ingest = _backend(monkeypatch)
    _at(api, monkeypatch, NOW)
    top = _kpi(api)["top_50_sku_accuracy"]
    assert (top["value"], top["n_frames"], top["blocked_reason"]) == (None, 0, "no_labels")
    _one_pending_audit(ingest)
    verdicts = [{"box_id": 1, "verdict": "correct"}, {"box_id": 2, "verdict": "correct"}]
    body = {"verdicts": verdicts, "missed": [], "misses_checked": True}
    assert _call(api, "PUT", f"/v1/model/audits/{AUDIT_14}", body=body)[0] == 200
    top = _kpi(api)["top_50_sku_accuracy"]
    assert (top["value"], top["n_frames"], top["blocked_reason"]) == (1.0, 1, None)
    assert top["scope_note"] == "All SKUs: Datagent has not sent a top-50 list yet"


@mock_aws
def test_trends_per_day_and_per_hour(monkeypatch: pytest.MonkeyPatch):
    api, _ = _backend(monkeypatch)
    _at(api, monkeypatch, NOW)
    _shelf_plan()
    _put_shelf("day#20261127", **_rollup_item(10, 8, 6, units_sum=40))
    _put_shelf("hour#20261128-09", **_rollup_item(4, 4, 2, units_sum=12))
    status, body = _call(
        api, "GET", "/v1/reports/trends", groups="datagent", query={"metric": "restock_volume", "days": "7"}
    )
    assert status == 200 and [p["t"] for p in body["points"]] == [f"2026-11-{d}" for d in range(22, 29)]
    assert {p["t"]: p["value"] for p in body["points"]} == {
        **{f"2026-11-{d}": None for d in range(22, 29)},
        "2026-11-27": 6,
    }
    body = _call(api, "GET", "/v1/reports/trends", groups="datagent", query={"metric": "total_stock", "days": "1"})[1]
    assert [p["t"] for p in body["points"]] == [f"20261128-{h:02d}" for h in range(13)]
    assert {p["t"]: p["value"] for p in body["points"]}["20261128-09"] == 3.0


@mock_aws
def test_a_category_that_was_never_counted_has_no_number(monkeypatch: pytest.MonkeyPatch):
    """Milk out of view while Snacks was counted: its trend is a gap and its restock rate unknown, never 0."""
    api, _ = _backend(monkeypatch)
    _at(api, monkeypatch, NOW)
    _shelf_plan()
    _put_shelf("day#20261127", **_rollup_item(10, 8, 6, units_sum=40))

    def values(metric: str, category: str) -> list:
        query = {"metric": metric, "days": "7", "category": category}
        body = _call(api, "GET", "/v1/reports/trends", groups="datagent", query=query)[1]
        return [p["value"] for p in body["points"] if p["value"] is not None]

    for metric in ("total_stock", "osa", "oos", "restock_volume"):
        assert values(metric, "Milk") == [], metric
        assert len(values(metric, "Snacks")) == 1, metric
    rate = _kpi(api, days="7", category="Milk")["restock_rate"]
    assert (rate["units_per_day"], rate["measured_days"], rate["blocked_reason"]) == (None, 1, "no_checks")
    assert _kpi(api, days="7", category="Snacks")["restock_rate"]["units_per_day"] == 6.0


@mock_aws
def test_shelf_events_filter_by_kind_and_category(monkeypatch: pytest.MonkeyPatch):
    api, _ = _backend(monkeypatch)
    _at(api, monkeypatch, NOW)
    for at, sku, kind, delta in [
        ("20261128-1000", CHEESE, "OOS", -5),
        ("20261128-1100", CHEESE, "RESTOCKED", 6),
        ("20261128-1105", TH_SWEET, "LOW_STOCK", -3),
    ]:
        item = {"type": kind, "sku_id": sku, "at": at, "delta": delta, "level_before": 5, "level_after": 5 + delta}
        _table("test-shelf-events").put_item(Item={"store_id": "DEMO-S01", "event_key": f"{at}#{sku}#{kind}", **item})

    def kinds(**query):
        return [
            (i["sku_id"], i["type"]) for i in _call(api, "GET", "/v1/shelf-events", "datagent", query=query)[1]["items"]
        ]

    assert kinds() == [(TH_SWEET, "LOW_STOCK"), (CHEESE, "RESTOCKED"), (CHEESE, "OOS")]
    assert kinds(kind="alerts") == [(TH_SWEET, "LOW_STOCK"), (CHEESE, "OOS")]
    assert kinds(kind="restocked") == [(CHEESE, "RESTOCKED")]
    assert kinds(category="Milk") == [(TH_SWEET, "LOW_STOCK")]
    first = _call(api, "GET", "/v1/shelf-events", "datagent", query={"limit": "2"})[1]
    assert len(first["items"]) == 2 and first["next_cursor"]
    assert (first["items"][0]["store_name"], first["items"][0]["sku_name"]) == ("Demo Store S01", TH_SWEET)
    rest = _call(api, "GET", "/v1/shelf-events", "datagent", query={"limit": "2", "cursor": first["next_cursor"]})[1]
    assert [i["type"] for i in rest["items"]] == ["OOS"] and rest["next_cursor"] is None


@mock_aws
def test_series_reads_day_rollups(monkeypatch: pytest.MonkeyPatch):
    api, _ = _backend(monkeypatch)
    _at(api, monkeypatch, NOW)
    _put_shelf("day#20261127", **_rollup_item(2, 2, 0, units_sum=8, max_total=7))
    status, body = _call(api, "GET", "/v1/reports/series", groups="datagent")
    assert status == 200
    assert body["series"] == [
        {"date": "2026-11-27", "avg_units": 4.0, "max_units": 7, "checks": 2, "unmeasured_hours": 0.0}
    ]


@mock_aws
def test_kpi_open_hours_start_when_the_store_was_first_counted(monkeypatch: pytest.MonkeyPatch):
    # 24/11: the 14-day window reached back to days before the camera existed (first capture 22/11 20:25), so the
    # Dashboard read "Measured 19.1 h of 221.1 h open"
    api, _ = _backend(monkeypatch)
    _at(api, monkeypatch, NOW)  # 28/11 12:00, open 06:00-22:00
    _shelf_plan()
    assert _kpi(api, days="14")["coverage"]["open_hours"] == 0.0  # never counted: no open hours to measure
    _put_shelf("hour#20261127-15", **_rollup_item(6, 6, 0))  # the store's first rollup
    _put_shelf("hour#20261128-09", **_rollup_item(6, 6, 0))
    # from 27/11 15:00: 15:00-21:55 (84 checks) and today 06:00-11:55 (72), not 13 days and a half before that
    assert _kpi(api, days="14")["coverage"]["open_hours"] == 13.0


@mock_aws
def test_kpi_coverage_is_null_when_the_store_has_no_hours(monkeypatch: pytest.MonkeyPatch):
    api, _ = _backend(monkeypatch)
    _at(api, monkeypatch, NOW)
    assert _kpi(api)["coverage"] is None


@mock_aws
def test_trends_and_series_say_how_many_hours_were_not_measured(monkeypatch: pytest.MonkeyPatch):
    api, _ = _backend(monkeypatch)
    _at(api, monkeypatch, NOW)
    _shelf_plan()
    _put_shelf("day#20261127", **_rollup_item(10, 8, 6, units_sum=40), unmeasured_checks=4)
    _put_shelf("hour#20261128-09", **_rollup_item(4, 4, 2, units_sum=12), unmeasured_checks=6)
    query = {"metric": "osa", "days": "7"}
    points = _call(api, "GET", "/v1/reports/trends", groups="datagent", query=query)[1]["points"]
    assert {p["t"]: p["unmeasured_hours"] for p in points}["2026-11-27"] == 0.3  # 4 x 5 min = 0.33 h
    query = {"metric": "osa", "days": "1"}
    points = _call(api, "GET", "/v1/reports/trends", groups="datagent", query=query)[1]["points"]
    assert {p["t"]: p["unmeasured_hours"] for p in points}["20261128-09"] == 0.5
    series = _call(api, "GET", "/v1/reports/series", groups="datagent")[1]["series"]
    assert series[0]["unmeasured_hours"] == 0.3


@mock_aws
def test_products_list_cameras_that_cannot_see_the_display(monkeypatch: pytest.MonkeyPatch):
    api, ingest = _backend(monkeypatch)
    _ingest(ingest, "CAM-S01-A", "140000", [("cheese145", 5)])
    _ingest(ingest, "CAM-S01-A", "140500", [], display_visible=False)
    status, body = _call(api, "GET", "/v1/products", groups="datagent")
    assert status == 200
    assert body["displays"] == [
        {
            "camera_id": "CAM-S01-A",
            "store_id": "DEMO-S01",
            "visible": False,
            "since": "2026-11-21T14:05:00+07:00",
            "last_visible_at": "2026-11-21T14:00:00+07:00",
            "updated_at": "2026-11-21T14:05:00+07:00",
            "open_time": None,
            "close_time": None,
        }
    ]


@mock_aws
def test_the_last_photos_date_outlives_the_seven_days(monkeypatch: pytest.MonkeyPatch):
    api, ingest = _backend(monkeypatch)
    _ingest(ingest, "CAM-S01-A", "140010", [("cheese145", 2)])
    _at(api, monkeypatch, "2026-11-29T14:00:10+07:00")  # 8 days after it
    body = _call(api, "GET", "/v1/stores", groups="datagent")[1]
    (store,) = body["items"]
    assert store["last_capture_timestamp"] == "2026-11-21T14:00:10+07:00"
    assert store["has_recent_capture"] is False and body["active_monitored"] == 0
    (in_settings,) = _call(api, "GET", "/v1/settings", groups="datagent")[1]["stores"]
    assert in_settings == store
    assert _kpi(api)["active_stores_monitored"] == 0


@mock_aws
def test_the_period_says_how_often_a_product_ran_out_and_the_average_units(monkeypatch: pytest.MonkeyPatch):
    api, _ = _backend(monkeypatch)
    _at(api, monkeypatch, NOW)
    _shelf_plan()
    assert _kpi(api)["period"] == {"oos_started": None, "avg_units": None}  # no check yet
    rollup = _rollup_item(3, 2, 0, units_sum=10)
    rollup["skus"][CHEESE]["oos_started"] = 2
    _put_shelf("day#20261127", **rollup)
    assert _kpi(api)["period"] == {"oos_started": 2, "avg_units": 3.3}
    _table("test-store-list").update_item(Key={"store_id": "DEMO-S01"}, UpdateExpression="REMOVE open_time")
    assert _kpi(api)["period"] == {"oos_started": None, "avg_units": None}  # no opening hours
