"""model_page.build: the Model page's answer from plain table rows (the four days of model_page_sample)."""

from __future__ import annotations

import copy
import statistics
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

import model_page
from model_page_sample import CAMERA, DAYS, PLAN, STORE, VERSION, lines, photos

NOW = datetime.fromisoformat("2026-03-12T10:00:00+07:00")
NAMES = {f"p{i}": f"Product {i}" for i in range(1, 7)}
STORE_ROW = {"store_id": STORE, "camera_id": CAMERA, "open_time": "06:00", "close_time": "22:00"}
DISPLAY = {
    "camera_id": CAMERA,
    "visible": True,
    "since": "2026-03-01T06:00:00+07:00",
    "last_visible_at": "2026-03-08T16:40:00+07:00",
    "updated_at": "2026-03-08T16:50:00+07:00",
}
STATE = {"version_id": "#state", "live": VERSION}
LIVE_ROW = {"version_id": VERSION, "status": "live", "created_at": "2026-02-20T09:00:00+07:00"}


def day_key(day: str) -> str:
    return day.replace("-", "")


def health(versions=None, units=None, days=DAYS) -> list[dict]:
    """One row an hour, 06:00 to 20:00, of each day; `versions` and `units` by (day, hour) where they differ."""
    out = []
    for day in days:
        for hour in range(6, 21):
            out.append(
                {
                    "camera_id": CAMERA,
                    "hour": f"{day_key(day)}-{hour:02d}",
                    "model_versions": (versions or {}).get((day, hour), [VERSION]),
                    "units_median": (units or {}).get((day, hour), 12),
                }
            )
    return out


def hour_rows(days=DAYS) -> dict[str, dict]:
    return {
        f"{day_key(day)}-{hour:02d}": {"checks": 12, "unmeasured_checks": 0, "skus": {}}
        for day in days
        for hour in range(6, 21)
    }


def tables(**changes) -> model_page.Tables:
    values = {
        "now": NOW,
        "camera_id": CAMERA,
        "store": dict(STORE_ROW),
        "display": dict(DISPLAY),
        "versions": {"#state": dict(STATE), VERSION: dict(LIVE_ROW)},
        "frames": photos(),
        "health": health(),
        "hours": hour_rows(),
        "days": {},
        "checks": {},
        "lines": lines(),
        "plan": [NAMES[sku] for sku in PLAN],
        "names": dict(NAMES),
        **changes,
    }
    return model_page.Tables(**values)


def row_of(page: dict, day: str, version: str = VERSION) -> dict:
    return next(r for r in page["days"] if r["day"] == day and r["version"] == version)


def test_the_score_and_the_five_groups_of_the_sample():
    page = model_page.build(tables())
    score = page["score"]
    assert [score[k] for k in ("right", "missed", "wrong_name", "of")] == [597, 128, 14, 739]
    assert score["per_100"] == [80.8, 17.3, 1.9] and score["of_100"] == [81, 17, 2]
    assert score["state"] == "early"
    assert score["newest_labelled_photo"] == "2026-03-08"
    assert [g["key"] for g in page["groups"]] == ["back", "all_day:p6", "lower", "something_else", "front"]
    assert [g["lost"] for g in page["groups"]] == [51, 36, 33, 14, 8]
    assert all(g["pictures"] for g in page["groups"])
    assert {p["sku"] for p in page["products"] if not p["on_the_shelf_plan"]} == {"p5"}
    assert page["trust"]["named_right"] == [597, 611]
    assert page["sku_names"] == NAMES
    assert (page["live_version"], page["version_before"], page["candidate"]) == (VERSION, None, None)
    assert page["questions"] == [] and page["readings"] is None
    assert page["display"]["store_id"] == STORE and page["display"]["open_time"] == "06:00"
    assert page["live_since"] == "2026-02-20T09:00:00+07:00"


def test_one_row_a_day_newest_first_with_its_labels():
    page = model_page.build(tables())
    assert [r["day"] for r in page["days"]] == sorted(DAYS, reverse=True)
    last = row_of(page, "2026-03-08")
    assert [last[k] for k in ("state", "right", "missed", "wrong_name", "of")] == ["scored", 117, 56, 5, 178]
    assert (last["photos"], last["photos_not_marked"]) == (11, 2)
    assert last["units_middle_hour"] == 12 and last["shelf_in_view"] == 180
    assert {"kind": "product_pulls", "sku": "p6", "without": 82.4} in last["stood_out"]
    for day in DAYS[:3]:
        assert not [s for s in row_of(page, day)["stood_out"] if s["kind"] == "product_pulls"]


def test_without_lines_there_are_no_groups_but_there_is_a_score():
    page = model_page.build(tables(lines=[]))
    assert page["groups"] is None and page["score"]["of"] == 739


def test_a_camera_with_nothing_yet():
    empty = model_page.Tables(now=NOW, camera_id=None, store=None, display=None)
    page = model_page.build(empty)
    assert page["live_version"] is None and page["live_since"] is None
    for key in ("display", "score", "groups", "products", "trust", "version_before", "candidate", "readings", "signs"):
        assert page[key] is None, key
    assert page["days"] == [] and page["questions"] == [] and page["versions"]["items"] == []
    assert set(page["versions"]["actions"]) == {"put_live", "discard", "rollback"}


def test_fewer_than_thirty_photos_give_no_groups():
    page = model_page.build(tables(frames=photos()[:20]))
    assert page["score"]["state"] == "none"
    assert page["groups"] is None and page["products"] is None and page["trust"] is None


def test_days_with_units_and_no_label_make_the_score_old():
    later = tuple(f"2026-03-{d:02d}" for d in range(9, 17))
    t = tables(
        now=datetime.fromisoformat("2026-03-17T10:00:00+07:00"),
        health=health(days=DAYS + later),
        hours=hour_rows(DAYS + later),
    )
    assert model_page.build(t)["score"]["state"] == "old"
    t.health, t.hours = health(days=DAYS + later[:7]), hour_rows(DAYS + later[:7])
    assert model_page.build(t)["score"]["state"] == "early"


def test_a_new_version_a_fall_and_a_product_gone_stand_out():
    versions = {(d, h): ["before-1"] for d in DAYS[:2] for h in range(6, 21)}
    units = {("2026-03-07", h): 3 for h in range(12, 21)}

    def day_row(available: int) -> dict:
        return {"skus": {NAMES["p2"]: {"available": available, "checks": 100}}}

    t = tables(
        health=health(versions, units),
        days={"20260306": day_row(90), "20260307": day_row(2)},
        versions={
            "#state": {**STATE, "previous": "before-1"},
            VERSION: dict(LIVE_ROW),
            "before-1": {"version_id": "before-1", "status": "replaced"},
        },
    )
    page = model_page.build(t)
    found = row_of(page, "2026-03-07")["stood_out"]
    assert [s["kind"] for s in found][:3] == ["new_version", "product_gone", "fell"]
    assert found[0]["at"] == "2026-03-07T06:00:00+07:00" == page["live_since"]
    assert found[1] == {"kind": "product_gone", "sku": "p2", "today": [2, 100], "yesterday": [90, 100]}
    assert (found[2]["at"], found[2]["from"], found[2]["to"], found[2]["back"]) == ("12:00", 12, 3, None)
    assert len(found[2]["on_the_shelf"]) == 2
    before = page["version_before"]
    assert before["version"] == "before-1" and before["comparable"] is False and before["state"] == "none"
    assert before["of"] == 0  # its frames of the sample carry the live version's name


def test_the_labels_beside_a_fall_are_of_the_photos_until_it_ended():
    # 07/03: 12 units an hour, 5 from 09:00 to 10:59, then 12 again; from 11:00 on the shelf holds ten more
    fell = {(DAYS[2], hour): 5 for hour in (9, 10)}
    frames = photos()
    for photo in frames:
        if photo["capture_timestamp"][:10] == DAYS[2] and photo["capture_timestamp"][11:13] >= "11":
            photo["missed"] = photo["missed"] + [{"sku_id": "p1", "x": 2000 + 60 * i, "y": 1000} for i in range(10)]
    page = model_page.build(tables(frames=frames, health=health(units=fell)))
    (fall,) = [s for s in row_of(page, DAYS[2])["stood_out"] if s["kind"] == "fell"]
    assert (fall["at"], fall["back"]) == ("09:00", "11:00")
    per_photo = {"early": [], "during": []}
    for photo in photos():
        at = photo["capture_timestamp"]
        if at[:10] == DAYS[2] and "06" <= at[11:13] < "11":
            boxes = sum(v["verdict"] in ("correct", "wrong_sku") for v in photo["verdicts"])
            per_photo["early" if at[11:13] < "09" else "during"].append(boxes + len(photo["missed"]))
    assert fall["on_the_shelf"] == [statistics.median(n) for n in per_photo.values()]


def test_a_labelled_day_keeps_its_row_when_its_hours_are_gone():
    kept = model_page.build(tables(health=health(days=DAYS[1:]), hours=hour_rows(DAYS[1:])))
    assert [r["day"] for r in kept["days"]] == sorted(DAYS, reverse=True)
    first = kept["days"][-1]
    assert [first[k] for k in ("state", "right", "of", "readings", "units_middle_hour")] == [
        "scored",
        115,
        131,
        0,
        None,
    ]
    nothing = model_page.build(tables(health=[], hours={}))
    assert [r["day"] for r in nothing["days"]] == sorted(DAYS, reverse=True) and nothing["signs"] is None
    assert nothing["score"]["right"] == 597


def test_the_version_before_is_scored_the_same_way():
    frames = photos()
    for f in frames:
        if f["capture_timestamp"][:10] in DAYS[:2]:
            f["model_version"] = "before-1"
    t = tables(frames=frames, versions={"#state": {**STATE, "previous": "before-1"}, VERSION: dict(LIVE_ROW)})
    page = model_page.build(t)
    assert page["score"]["of"] == 252 + 178 and page["score"]["state"] == "none"
    before = page["version_before"]
    assert before["of"] == 131 + 178 and before["comparable"] is True


def test_today_asks_about_units_that_fell_and_turns_the_score_old():
    today = day_key("2026-03-09")
    checks = {}
    for n in range(36):
        bucket = f"{today}-{6 + n // 12:02d}{n % 12 * 5:02d}"
        checks[bucket] = {
            "bucket": bucket,
            "open": True,
            "measurable": True,
            "counts": {NAMES["p1"]: 13 if n < 11 else 2},
            "image_key": f"checks/{bucket}.jpg",
        }
    t = tables(now=datetime.fromisoformat("2026-03-09T09:02:00+07:00"), checks=checks)
    page = model_page.build(t)
    (question,) = page["questions"]
    assert (question["rule"], question["at"], question["from"], question["to"]) == ("fell_by_half", "06:55", 13, 2)
    assert question["before_check"]["bucket"].endswith("0650") and question["now_check"]["bucket"].endswith("0855")
    assert page["score"]["state"] == "old"
    assert list(page["readings"]) == ["2026-03-08", "2026-03-09"]
    assert page["readings"]["2026-03-09"][0] == ["06:00", 13] and page["readings"]["2026-03-08"] == []
    today_row = page["days"][0]
    assert today_row["today"] and today_row["state"] == "not_labelled" and today_row["last_units"] == 2
    assert [s for s in today_row["stood_out"] if s["kind"] == "fell"][0]["at"] == "06:55"
    assert page["signs"]["day"] == "2026-03-09"


def test_a_stopped_candidate_stays_until_a_newer_version_is_live():
    stopped = {
        "version_id": "cand-1",
        "status": "stopped",
        "stopped_reason": "night boxes",
        "parallel_started_at": "2026-03-07T12:00:00+07:00",
        "criteria": {"min_days": 3, "min_frames": 30, "min_diff_boxes": 0, "alpha": 0.05, "max_sku_drop": 0.05},
    }
    rows = health()
    rows[0]["candidates"] = {"cand-1": {"shelf": [10, 100, 130], "empty": [0, 0, 0], "unclear": [4, 1, 9]}}
    t = tables(versions={"#state": dict(STATE), VERSION: dict(LIVE_ROW), "cand-1": stopped}, health=rows)
    found = model_page.build(t)["candidate"]
    assert (found["version"], found["now_status"], found["stopped_reason"]) == ("cand-1", "stopped", "night boxes")
    assert found["shelf_in_view"] == {"photos": 10, "live_boxes": 100, "candidate_boxes": 130}
    assert found["empty_table"] is None
    assert found["unclear"] == {"photos": 4, "live_boxes": 1, "candidate_boxes": 9}
    assert (found["labelled_photos"], found["units"], found["verdict"]["state"]) == (0, 0, "waiting")

    newer = copy.deepcopy(t)
    newer.versions[VERSION]["live_from"] = "2026-03-09T09:00:00+07:00"
    newer.health = health(days=("2026-03-09",))
    assert model_page.build(newer)["candidate"] is None


def test_no_email_is_in_the_versions_of_the_answer():
    versions = {
        "#state": {**STATE, "request": {"id": "R1", "action": "rollback", "by": "boss@example.com"}},
        VERSION: {**LIVE_ROW, "decided_by": "boss@example.com"},
    }
    page = model_page.build(tables(versions=versions))
    assert page["versions"]["state"]["request"] == {"id": "R1", "action": "rollback"}
    assert "decided_by" not in page["versions"]["items"][0]


def test_without_a_saved_plan_the_products_surely_seen_lately_are_the_plan():
    days = {
        "20260301": {"key": "day#20260301", "confident_skus": [NAMES["p5"]]},
        "20260308": {"key": "day#20260308", "confident_skus": [NAMES["p1"]]},
    }
    products = model_page.build(tables(plan=[], days=days))["products"]
    assert [p["sku"] for p in products if p["on_the_shelf_plan"]] == ["p1"]


def test_the_days_that_are_read_never_end_after_today():
    # DynamoDB refuses a range whose first day is after its last one; moto does not
    ahead = {**DISPLAY, "updated_at": "2026-06-01T09:00:00+07:00"}
    assert model_page.last_day(NOW, ahead, None) == "2026-03-12"
    assert model_page.last_day(NOW, None, "20260601-09") == "2026-03-12"


def test_the_days_that_are_read_end_at_the_newest_photo():
    assert model_page.last_day(NOW, DISPLAY, None) == "2026-03-08"
    assert model_page.last_day(NOW, None, "20260305-09") == "2026-03-05"
    assert model_page.last_day(NOW, None, None) == "2026-03-12"
    assert model_page.first_day("2026-03-08") == "2026-01-08"
    first, last = "2026-01-08", "2026-03-08"
    assert model_page.earlier_range(first, last, "2026-03-01T09:00:00+07:00") is None
    assert model_page.earlier_range(first, last, None) is None
    assert model_page.earlier_range(first, last, "2026-01-20T09:00:00+07:00") == ("2025-12-21", "2026-01-07")
    # the whole life of the live version, without a gap before the days that are always read
    assert model_page.earlier_range(first, last, "2025-10-31T09:00:00+07:00") == ("2025-10-01", "2026-01-07")
    # but 180 days at most
    assert model_page.earlier_range(first, last, "2025-01-31T09:00:00+07:00") == ("2025-09-10", "2026-01-07")


def test_a_version_labelled_on_a_day_of_another_versions_hours_has_its_row():
    # new-1 went live in the last open hour of 08/03: that hour's row still belongs to live-1
    late = {**photos()[-1], "audit_id": "AUD-CAM-T-20260308-21", "capture_timestamp": "2026-03-08T21:40:00+07:00"}
    page = model_page.build(tables(frames=[*photos(), {**late, "model_version": "new-1"}]))
    new = row_of(page, DAYS[3], "new-1")
    assert (new["state"], new["photos"], new["units_by_hour"]) == ("scored", 1, {})
    assert row_of(page, DAYS[3])["photos"] == 11


def test_a_fall_of_today_belongs_to_the_version_that_ran_then():
    # 12/03: live-1 from 06:00, new-1 from 08:00 on counts half as many, back to live-1 at 10:05; now 10:40
    ran = {6: [VERSION], 7: [VERSION], 8: ["new-1"], 9: ["new-1"]}
    today = [{"camera_id": CAMERA, "hour": f"20260312-{h:02d}", "model_versions": v} for h, v in ran.items()]
    checks = {}
    for i in range(55):
        bucket = f"20260312-{6 + i // 12:02d}{i % 12 * 5:02d}"
        checks[bucket] = {"open": True, "measurable": True, "counts": {"Product 1": 5 if 24 <= i < 49 else 12}}
    state = {
        **STATE,
        "previous": "new-1",
        "request": {"id": "r1", "action": "rollback"},
        "last_result": {"request_id": "r1", "ok": True, "at": "2026-03-12T10:05:20+07:00"},
    }
    page = model_page.build(
        tables(
            now=datetime.fromisoformat("2026-03-12T10:40:00+07:00"),
            versions={"#state": state, VERSION: dict(LIVE_ROW)},
            health=[*health(), *({**r, "units_median": 12} for r in today)],
            checks=checks,
        )
    )
    back, gone = page["days"][:2]
    assert (page["live_since"], back["version"], gone["version"]) == (state["last_result"]["at"], VERSION, "new-1")
    assert (back["last_units"], back["today"], gone["today"]) == (12, True, True) and "last_units" not in gone
    assert back["stood_out"] == []
    signs = [("new_version", "2026-03-12T08:00:00+07:00"), ("fell", "08:00")]
    assert [(s["kind"], s["at"]) for s in gone["stood_out"]] == signs
    assert page["questions"] == [] and all("ran" not in row for row in page["days"])


def test_checks_that_add_up_two_cameras_ask_nothing_of_one():
    checks = {}
    for i in range(24):  # another camera's shelf empties at 07:00
        bucket = f"20260312-{6 + i // 12:02d}{i % 12 * 5:02d}"
        checks[bucket] = {"open": True, "measurable": True, "counts": {"Product 1": 32 if i < 12 else 12}}
    now = datetime.fromisoformat("2026-03-12T08:02:00+07:00")
    asked = [
        model_page.build(tables(now=now, checks={k: {**c, "cameras": cameras} for k, c in checks.items()}))["questions"]
        for cameras in ([CAMERA], [CAMERA, "CAM-U"])
    ]
    assert [len(q) for q in asked] == [1, 0]
