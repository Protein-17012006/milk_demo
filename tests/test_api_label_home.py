"""API: the label studio's opening page."""

from __future__ import annotations

import pytest
from backend_support import (
    ANN,
    BINH,
    HOT_BOX,
    OREO_ROW,
    REVIEW,
    STUDIO_FRAME,
    TH_BOX,
    _answer_key,
    _backend,
    _call,
    _frame_to_label,
    _home,
    _review_frame,
    _save,
    _sheets,
    _studio_frame,
    _table,
)
from moto import mock_aws


def _training(**training) -> None:
    _table("test-model-versions").put_item(
        Item={"camera_id": "CAM-S01-A", "version_id": "#state", "training": training}
    )


@mock_aws
def test_the_home_lists_the_worklist_of_the_first_camera_and_what_the_answers_did(monkeypatch: pytest.MonkeyPatch):
    api, _ = _backend(monkeypatch)
    _studio_frame(STUDIO_FRAME, "07:00", [HOT_BOX, TH_BOX])
    _studio_frame("TRN-CAM-S01-A-20261203-08", "08:00", [HOT_BOX], status="done", labeled_by="a@x")
    _studio_frame("AUD-CAM-S01-A-20261202-07", "07:00", [HOT_BOX], capture_timestamp="2026-12-02T07:00:00+07:00")
    _studio_frame("AUD-CAM-S01-B-20261203-07", "07:00", [HOT_BOX], camera_id="CAM-S01-B")
    _review_frame()
    _training(
        waiting_for="2 review frames",
        until="2026-12-05T21:00:00+07:00",
        clean_new=212,
        min_clean_labels=300,
        holdout_day="2026-12-02",
    )
    body = _home(api)
    assert (body["camera_id"], body["cameras"], body["keeping"]) == ("CAM-S01-A", ["CAM-S01-A", "CAM-S01-B"], False)
    run, test_day, shelf = body["jobs"]
    assert (run["kind"], run["audit_ids"], run["boxes"], run["asks"], run["kept"], run["closed"]) == (
        "run",
        [REVIEW],
        3,
        2,  # box 2 is a "?" and box 1 a look-alike whose stored answer the browser may not see; box 3 is kept
        1,
        0,
    )
    assert (run["due"], run["day"], run["about"], run["far"]) == ("2026-12-05T21:00:00+07:00", None, False, None)
    assert (test_day["kind"], test_day["day"], test_day["audit_ids"], test_day["due"]) == (
        "test_day",
        "2026-12-02",
        ["AUD-CAM-S01-A-20261202-07"],
        None,
    )
    assert (shelf["kind"], shelf["day"], shelf["audit_ids"], shelf["boxes"], shelf["asks"], shelf["kept"]) == (
        "shelf",
        "2026-12-03",
        [STUDIO_FRAME],
        2,
        2,
        0,
    )
    assert (shelf["minutes"], shelf["frames"], shelf["closed"], shelf["about"]) == (1, 1, 0, False)
    assert body["did"] == {
        "days": 7,
        "answers": 0,
        "boxes": 0,
        "frames": 0,
        "scored": 0,
        "checks": {"same": 0, "asked": 0},
        "clean_new": 212,
        "min_clean_labels": 300,
    }
    other = _home(api, camera_id="CAM-S01-B")
    assert (other["camera_id"], [j["audit_ids"] for j in other["jobs"]]) == (
        "CAM-S01-B",
        [["AUD-CAM-S01-B-20261203-07"]],
    )
    assert other["did"]["clean_new"] is None


@mock_aws
def test_the_home_counts_the_asks_of_a_review_frame_nobody_answered_and_a_saved_frame_counts_in_did(
    monkeypatch: pytest.MonkeyPatch,
):
    api, _ = _backend(monkeypatch)
    assert _call(api, "POST", "/v1/imports/sku-master", groups="team_admin", body={"items": [OREO_ROW]})[0] == 200
    frame = _studio_frame(STUDIO_FRAME, "07:00", [HOT_BOX, TH_BOX])
    _studio_frame("REV-CAM-S01-A-seg-20261203-002", "06:00", [HOT_BOX, TH_BOX], purpose="review")  # nothing stored
    first = _home(api)["jobs"]
    assert [(j["kind"], j["audit_ids"], j["asks"], j["kept"]) for j in first] == [
        ("run", ["REV-CAM-S01-A-seg-20261203-002"], 2, 0),
        ("shelf", [STUDIO_FRAME], 2, 0),
    ]
    assert _save(api, frame, [{"box_id": 1, "answer": "hot160"}, {"box_id": 2, "answer": "TMP-MLK-TH-00"}])[0] == 200
    did = _home(api)["did"]
    assert (did["answers"], did["boxes"], did["frames"]) == (2, 2, 1)
    assert _home(api, email="someone@else.vn")["did"]["answers"] == 0
    assert [j["audit_ids"] for j in _home(api)["jobs"]] == [["REV-CAM-S01-A-seg-20261203-002"]]


@mock_aws
def test_the_home_puts_the_users_pending_check_sheet_last_in_the_newest_shelf_job(monkeypatch: pytest.MonkeyPatch):
    api, _ = _backend(monkeypatch)
    key_id = _answer_key(api)
    answers = [{"box_id": 1, "answer": "hot160"}, {"box_id": 2, "answer": "cheese145"}]
    for hour in range(10, 19):
        assert _save(api, _frame_to_label(hour), answers, email=ANN)[0] == 200
    (sheet,) = _sheets()
    queue_day = sheet["sampled_at"][:10]
    _studio_frame("TRN-CAM-S01-A-20261203-07", "07:00", [HOT_BOX], sampled_at=f"{queue_day}T07:30:00+07:00")
    shelf = [j for j in _home(api, email=ANN)["jobs"] if sheet["audit_id"] in j["audit_ids"]]
    assert len(shelf) == 1 and shelf[0]["kind"] == "shelf" and shelf[0]["audit_ids"][-1] == sheet["audit_id"]
    assert not any(sheet["audit_id"] in j["audit_ids"] for j in _home(api, email=BINH)["jobs"])
    assert key_id not in str(_home(api, email=ANN)["jobs"])
    assert "CHK" not in str(_home(api, email=BINH))
    assert _save(api, sheet["audit_id"], answers, email=ANN)[0] == 200
    assert not any(sheet["audit_id"] in j["audit_ids"] for j in _home(api, email=ANN)["jobs"])


@mock_aws
def test_the_home_with_no_audit_and_for_a_viewer(monkeypatch: pytest.MonkeyPatch):
    api, _ = _backend(monkeypatch)
    assert _home(api) == {
        "camera_id": None,
        "cameras": [],
        "keeping": False,
        "jobs": [],
        "did": {
            "days": 7,
            "answers": 0,
            "boxes": 0,
            "frames": 0,
            "scored": 0,
            "checks": {"same": 0, "asked": 0},
            "clean_new": None,
            "min_clean_labels": None,
        },
    }
    assert _call(api, "GET", "/v1/label/home", groups="datagent")[0] == 403
