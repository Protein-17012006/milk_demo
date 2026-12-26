"""Ingest: the cans SAM 3 saw and the live release missed (`extra_cans` of a capture, server/milk/finder.py). They are
units that matched no SKU, and nothing else: no review item, no box on a label frame, no row of CV Output."""

from __future__ import annotations

import json

import pytest
from backend_support import CHEESE, HOT, _at, _audits, _auth_event, _backend, _export, _ingest, _table, _units
from moto import mock_aws

CAMERA = "CAM-S01-A"


def seen(units: int) -> dict:
    return {"units": units, "boxes": [[1300 + 70 * i, 400, 70, 160, 0.9] for i in range(units)], "ms": 190}


def no_answer(why: str = "loading") -> dict:
    return {"units": None, "why": why}


def matched_no_sku(api) -> int:
    """The number in "N units on the shelf matched no SKU", above the products of the Category page."""
    return json.loads(api.lambda_handler(_auth_event("GET", "/v1/products", groups="field_team"))["body"])[
        "unrecognized_units"
    ]


def capture(hhmmss: str) -> dict:
    return _table("test-captures").get_item(Key={"camera_id": CAMERA, "capture_id": f"CAP-S01-20261121-{hhmmss}"})[
        "Item"
    ]


def review_items() -> list[dict]:
    return _table("test-review-queue").scan()["Items"]


@mock_aws
def test_missed_cans_are_units_that_matched_no_sku_smoothed_like_any_other_row(monkeypatch: pytest.MonkeyPatch):
    api, ingest = _backend(monkeypatch)
    for hhmmss, units, expected in (("140700", 4, 4), ("140710", 9, 4), ("140720", 5, 5), ("140730", 6, 6)):
        _ingest(ingest, CAMERA, hhmmss, [("hot160", 2), ("cheese145", 1)], extra_cans=seen(units))
        assert matched_no_sku(api) == expected  # the lower median of the last three
    units = _units(api)
    assert (units[HOT], units[CHEESE]) == (2, 1)
    assert "UNRECOGNIZED" not in units
    assert capture("140710")["extra_units"] == 9


@mock_aws
def test_missed_cans_ask_nothing_of_anyone(monkeypatch: pytest.MonkeyPatch):
    # as plain boxes without a name they would reopen a review item at every capture and be asked about on every frame
    _, ingest = _backend(monkeypatch)
    dets = [{"sku_id": "hot160", "conf": 0.9, "box": [10, 20, 50, 80]}]
    for hhmmss in ("140700", "141200"):
        _ingest(ingest, CAMERA, hhmmss, [("hot160", 1)], detections=dets, with_frame=True, extra_cans=seen(4))
    assert review_items() == []
    ingest.lambda_handler({"action": "sample_audits", "hour": "20261121-14"})
    frames = _audits()
    assert len(frames) == 2
    assert all([b["sku_id"] for b in json.loads(f["ai_boxes_json"])] == ["hot160"] for f in frames.values())


@mock_aws
def test_missed_cans_are_in_no_row_log_line_or_export(monkeypatch: pytest.MonkeyPatch):
    api, ingest = _backend(monkeypatch)
    _ingest(ingest, CAMERA, "140700", [("hot160", 2)])
    plain, exported = capture("140700"), _export(api)["body"]
    _table("test-captures").delete_item(Key={"camera_id": CAMERA, "capture_id": "CAP-S01-20261121-140700"})
    _ingest(ingest, CAMERA, "140700", [("hot160", 2)], extra_cans=seen(4))
    counted = capture("140700")
    assert _export(api)["body"] == exported
    assert set(counted) - set(plain) == {"extra_units"}
    assert {k: v for k, v in counted.items() if k not in ("extra_units", "expires_at")} == {
        k: v for k, v in plain.items() if k != "expires_at"
    }


@mock_aws
def test_a_box_the_release_could_not_name_is_added_and_keeps_its_own_review_item(monkeypatch: pytest.MonkeyPatch):
    api, ingest = _backend(monkeypatch)
    _ingest(ingest, CAMERA, "140700", [("hot160", 2), (None, 1)], extra_cans=seen(4))
    assert matched_no_sku(api) == 5
    (item,) = review_items()
    assert (item["sku_id"], item["flag_reason"], item["unit_count"]) == ("UNRECOGNIZED", "Unrecognized", 1)


@mock_aws
def test_without_an_answer_the_last_number_of_missed_cans_stays(monkeypatch: pytest.MonkeyPatch):
    api, ingest = _backend(monkeypatch)
    _ingest(ingest, CAMERA, "140700", [("hot160", 2)], extra_cans=seen(4))
    for hhmmss in ("141200", "141210", "141220"):
        _ingest(ingest, CAMERA, hhmmss, [("hot160", 2)], extra_cans=no_answer())
    assert matched_no_sku(api) == 4
    row = capture("141200")
    assert row["extra_why"] == "loading" and "extra_units" not in row


@mock_aws
def test_without_an_answer_the_releases_own_unrecognised_units_are_counted_as_ever(monkeypatch: pytest.MonkeyPatch):
    api, ingest = _backend(monkeypatch)
    _ingest(ingest, CAMERA, "140700", [("hot160", 2), (None, 1)], extra_cans=seen(4))
    assert matched_no_sku(api) == 5
    for hhmmss in ("141200", "141210"):
        _ingest(ingest, CAMERA, hhmmss, [("hot160", 2), (None, 6)], extra_cans=no_answer("stopped"))
    assert matched_no_sku(api) == 6 + 4
    for hhmmss in ("141700", "141710"):
        _ingest(ingest, CAMERA, hhmmss, [("hot160", 2)], extra_cans=no_answer("stopped"))
    assert matched_no_sku(api) == 4


@mock_aws
def test_an_answer_is_kept_for_half_an_hour_and_no_longer(monkeypatch: pytest.MonkeyPatch):
    # SAM 3 is started again within ten minutes; when it stays away, its last number must not stand for ever
    api, ingest = _backend(monkeypatch)
    _ingest(ingest, CAMERA, "140700", [("hot160", 2)], extra_cans=seen(4))
    for hhmmss in ("142200", "143200", "143700"):
        _ingest(ingest, CAMERA, hhmmss, [("hot160", 2)], extra_cans=no_answer())
    assert matched_no_sku(api) == 4
    for hhmmss in ("143710", "143720"):
        _ingest(ingest, CAMERA, hhmmss, [("hot160", 2)], extra_cans=no_answer())
    assert matched_no_sku(api) == 0


@mock_aws
def test_an_answer_dated_ahead_of_the_clock_is_kept_no_longer_than_others(monkeypatch: pytest.MonkeyPatch):
    api, ingest = _backend(monkeypatch)
    _at(ingest, monkeypatch, "2026-11-21T14:00:30+07:00")
    _ingest(ingest, CAMERA, "200000", [("hot160", 2)], extra_cans=seen(4))
    assert matched_no_sku(api) == 4
    _at(ingest, monkeypatch, "2026-11-21T14:35:30+07:00")
    for hhmmss in ("143500", "143510"):
        _ingest(ingest, CAMERA, hhmmss, [("hot160", 2)], extra_cans=no_answer())
    assert matched_no_sku(api) == 0


@mock_aws
def test_a_machine_without_sam3_shows_the_releases_own_units_and_lets_them_go(monkeypatch: pytest.MonkeyPatch):
    api, ingest = _backend(monkeypatch)
    off = no_answer("not set up: .venv-sam3")
    _ingest(ingest, CAMERA, "140700", [("hot160", 2), (None, 3)], extra_cans=off)
    assert matched_no_sku(api) == 3
    for hhmmss in ("140710", "140720"):
        _ingest(ingest, CAMERA, hhmmss, [("hot160", 2)], extra_cans=off)
    assert matched_no_sku(api) == 0


@mock_aws
def test_a_number_that_went_to_zero_is_not_brought_back_by_a_missing_answer(monkeypatch: pytest.MonkeyPatch):
    api, ingest = _backend(monkeypatch)
    few = {"units": 0, "boxes": [], "why": "few cans"}
    for hhmmss, extra in (("140700", seen(4)), ("140710", seen(4)), ("141200", few), ("141210", few)):
        _ingest(ingest, CAMERA, hhmmss, [("hot160", 2)], extra_cans=extra)
    assert matched_no_sku(api) == 0
    assert (capture("141200")["extra_units"], capture("141200")["extra_why"]) == (0, "few cans")
    for hhmmss in ("141700", "141710", "141720"):
        _ingest(ingest, CAMERA, hhmmss, [("hot160", 2)], extra_cans=no_answer())
    assert matched_no_sku(api) == 0


@mock_aws
def test_the_row_just_written_is_never_counted_down_by_the_same_capture(monkeypatch: pytest.MonkeyPatch):
    # the count-down reads the table right after the write, and may be given the row as it was before
    _, ingest = _backend(monkeypatch)
    assert _ingest(ingest, CAMERA, "140700", [("hot160", 2)], extra_cans=seen(4))["skus_updated"] == 2
    assert _ingest(ingest, CAMERA, "140710", [("hot160", 2)])["skus_updated"] == 1


@mock_aws
@pytest.mark.parametrize("then", [{"units": 0, "boxes": [], "why": "few cans"}, None], ids=["an empty shelf", "off"])
def test_the_number_goes_when_the_cans_go_or_the_setting_is_taken_back(monkeypatch: pytest.MonkeyPatch, then):
    api, ingest = _backend(monkeypatch)
    for hhmmss in ("140700", "140710", "140720"):
        _ingest(ingest, CAMERA, hhmmss, [("hot160", 2)], extra_cans=seen(4))
    _ingest(ingest, CAMERA, "141200", [("hot160", 2)], extra_cans=then)
    assert matched_no_sku(api) == 4
    _ingest(ingest, CAMERA, "141210", [("hot160", 2)], extra_cans=then)
    assert matched_no_sku(api) == 0


@mock_aws
def test_a_capture_that_does_not_see_the_shelf_leaves_the_number_alone(monkeypatch: pytest.MonkeyPatch):
    api, ingest = _backend(monkeypatch)
    _ingest(ingest, CAMERA, "140700", [("hot160", 2)], extra_cans=seen(4))
    for extra in (seen(9), {"units": 0, "boxes": [], "why": "few cans"}):
        for second in ("00", "10", "20"):  # three, so that the smoothing cannot hide a change
            hhmmss = f"20{45 + extra['units']}{second}"
            _ingest(ingest, CAMERA, hhmmss, [], display_visible=False, extra_cans=extra)
        assert matched_no_sku(api) == 4


@mock_aws
@pytest.mark.parametrize("broken", ["four", ["x"], {}, {"units": "4"}, {"units": -1}, {"units": 2.5}, {"units": True}])
def test_a_field_that_is_no_count_is_left_out_and_the_capture_is_counted(monkeypatch: pytest.MonkeyPatch, broken):
    api, ingest = _backend(monkeypatch)
    _ingest(ingest, CAMERA, "140700", [("hot160", 2)], extra_cans=broken)
    assert _units(api)[HOT] == 2 and matched_no_sku(api) == 0
    assert "extra_units" not in capture("140700")
