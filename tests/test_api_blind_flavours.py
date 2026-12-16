"""API: look-alike flavours reach the labeller without their name."""

from __future__ import annotations

import json

import pytest
from backend_support import (
    ADMIN,
    ANN,
    AUDIT_14,
    NO_MISSES,
    PRIVATE,
    SLIDE,
    SLIDE_GROUP,
    _audits,
    _backend,
    _both_read,
    _call,
    _frame_to_label,
    _label,
    _nine_frames,
    _one_pending_audit,
    _parallel_candidate,
    _sheets,
)
from moto import mock_aws


@mock_aws
def test_a_slide_box_reaches_the_browser_without_its_name(monkeypatch: pytest.MonkeyPatch):
    api, ingest = _backend(monkeypatch)
    _one_pending_audit(ingest)  # two hot160 boxes
    status, detail = _call(api, "GET", f"/v1/model/audits/{AUDIT_14}")
    assert status == 200
    # the exact keys: none of them carries the model's name
    assert detail["ai_boxes"] == [
        {
            "box_id": 1,
            "sku_id": None,
            "conf": 0.9,
            "box": [10, 20, 50, 80],
            "needs_flavour": True,
            "look_alikes": SLIDE,
        },
        {
            "box_id": 2,
            "sku_id": None,
            "conf": 0.9,
            "box": [70, 20, 50, 80],
            "needs_flavour": True,
            "look_alikes": SLIDE,
        },
    ]
    assert detail["verdicts"] == []


@mock_aws
def test_a_picked_flavour_is_stored_as_right_or_wrong_and_marked_blind(monkeypatch: pytest.MonkeyPatch):
    api, ingest = _backend(monkeypatch)
    _one_pending_audit(ingest)
    picks = [
        {"box_id": 1, "verdict": "wrong_sku", "true_sku_id": "hot160"},
        {"box_id": 2, "verdict": "wrong_sku", "true_sku_id": "original145"},
    ]
    status, saved = _call(api, "PUT", f"/v1/model/audits/{AUDIT_14}", body={"verdicts": picks, **NO_MISSES})
    assert status == 200
    assert json.loads(_audits()[AUDIT_14]["verdicts_json"]) == [
        {"box_id": 1, "verdict": "correct", "blind": True},
        {"box_id": 2, "verdict": "wrong_sku", "true_sku_id": "original145", "blind": True},
    ]
    # opened again, each box shows the flavour that was picked
    assert saved["verdicts"] == [{**picks[0], "blind": True}, {**picks[1], "blind": True}]


@mock_aws
def test_a_skipped_frame_does_not_carry_the_name_either(monkeypatch: pytest.MonkeyPatch):
    api, ingest = _backend(monkeypatch)
    _one_pending_audit(ingest)
    status, skipped = _call(api, "POST", f"/v1/model/audits/{AUDIT_14}/skip", body={"reason": "blocked"})
    assert status == 200 and [b["sku_id"] for b in skipped["ai_boxes"]] == [None, None]


@mock_aws
def test_a_th_box_keeps_its_name(monkeypatch: pytest.MonkeyPatch):
    api, ingest = _backend(monkeypatch)
    _one_pending_audit(ingest, counts=(("TMP-MLK-TH-00", 2),))  # the two TH 180ml are one product since 26/11
    boxes = _call(api, "GET", f"/v1/model/audits/{AUDIT_14}")[1]["ai_boxes"]
    assert [(b["sku_id"], "needs_flavour" in b, "look_alikes" in b) for b in boxes] == [
        ("TMP-MLK-TH-00", False, False)
    ] * 2


@mock_aws
def test_with_blind_flavours_off_the_browser_sees_names_as_before(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("LABEL_BLIND_FLAVOURS", "0")
    api, ingest = _backend(monkeypatch)
    _one_pending_audit(ingest)
    boxes = _call(api, "GET", f"/v1/model/audits/{AUDIT_14}")[1]["ai_boxes"]
    assert [(b["sku_id"], "look_alikes" in b) for b in boxes] == [("hot160", False)] * 2
    answers = [{"box_id": 1, "verdict": "correct"}, {"box_id": 2, "verdict": "wrong_sku", "true_sku_id": "original145"}]
    assert _call(api, "PUT", f"/v1/model/audits/{AUDIT_14}", body={"verdicts": answers, **NO_MISSES})[0] == 200
    assert json.loads(_audits()[AUDIT_14]["verdicts_json"]) == answers


@mock_aws
def test_a_comparison_frame_answered_blind_tallies_as_before(monkeypatch: pytest.MonkeyPatch):
    import compare

    api, ingest = _backend(monkeypatch)
    _parallel_candidate()
    _both_read(ingest, "140700")  # both drew two Hot cans; the candidate also drew a third
    ingest.lambda_handler({"action": "sample_audits", "hour": "20261121-14"})
    boxes = _call(api, "GET", f"/v1/model/audits/{AUDIT_14}")[1]["ai_boxes"]
    assert [(b["sku_id"], b["needs_flavour"], b["look_alikes"]) for b in boxes] == [(None, True, SLIDE)] * 3
    assert all(not PRIVATE & set(b) for b in boxes)
    picks = [
        {"box_id": 1, "verdict": "wrong_sku", "true_sku_id": "hot160"},
        {"box_id": 2, "verdict": "wrong_sku", "true_sku_id": "original145"},
        {"box_id": 3, "verdict": "wrong_sku", "true_sku_id": "hot160"},
    ]
    assert _call(api, "PUT", f"/v1/model/audits/{AUDIT_14}", body={"verdicts": picks, **NO_MISSES})[0] == 200
    item = _audits()[AUDIT_14]
    audit = {
        **item,
        "ai_boxes": json.loads(item["ai_boxes_json"]),
        "verdicts": json.loads(item["verdicts_json"]),
        "missed": json.loads(item["missed_json"]),
    }
    # box 1 both right, box 2 both wrong, box 3 only the candidate drew it and was right
    assert compare.tally([audit], "v2") == {
        "frames": 1,
        "days": 1,
        "cand_wins": 1,
        "live_wins": 0,
        "per_sku": {
            "hot160": {"units": 2, "live_right": 1, "cand_right": 2},
            "original145": {"units": 1, "live_right": 0, "cand_right": 0},
        },
    }


@mock_aws
def test_a_check_sheet_answered_blind_agrees_with_a_key_answered_blind(monkeypatch: pytest.MonkeyPatch):
    import label_agreement

    api, _ = _backend(monkeypatch)
    key_picks = [
        {"box_id": 1, "verdict": "wrong_sku", "true_sku_id": "hot160"},  # box 1 is a hot160 box: Right
        {"box_id": 2, "verdict": "wrong_sku", "true_sku_id": "original145"},  # box 2 is a cheese145 box: wrong
    ]
    key_id = _frame_to_label(8)
    assert _label(api, key_id, ADMIN, {"verdicts": key_picks, **NO_MISSES}, groups="team_admin")[0] == 200
    path = f"/v1/model/audits/{key_id}/answer-key"
    assert _call(api, "PUT", path, groups="team_admin", body={"on": True}, email=ADMIN)[0] == 200
    _nine_frames(api, ANN)
    (sheet,) = _sheets()
    view = _call(api, "GET", f"/v1/model/audits/{sheet['audit_id']}", email=ANN)[1]
    assert [(b["sku_id"], b["needs_flavour"]) for b in view["ai_boxes"]] == [(None, True), (None, True)]
    ann_picks = [key_picks[0], {"box_id": 2, "verdict": "wrong_sku", "true_sku_id": "cheese145"}]
    assert _label(api, sheet["audit_id"], ANN, {"verdicts": ann_picks, **NO_MISSES})[0] == 200
    key, answered = _audits()[key_id], _audits()[sheet["audit_id"]]
    result = label_agreement.compare(
        json.loads(key["key_verdicts_json"]), [], json.loads(answered["verdicts_json"]), []
    )
    assert (result["boxes"], result["boxes_agree"]) == (2, 1)


@mock_aws
def test_the_summary_names_the_group_of_a_missed_can_whose_flavour_is_not_visible(monkeypatch: pytest.MonkeyPatch):
    api, ingest = _backend(monkeypatch)
    _one_pending_audit(ingest)
    body = {
        "verdicts": [
            {"box_id": 1, "verdict": "wrong_sku", "true_sku_id": "hot160"},
            {"box_id": 2, "verdict": "wrong_sku", "true_sku_id": "hot160"},
        ],
        "missed": [{"sku_id": None, "look_alikes": SLIDE_GROUP, "x": 7, "y": 9}],
        "misses_checked": True,
    }
    assert _call(api, "PUT", f"/v1/model/audits/{AUDIT_14}", body=body)[0] == 200
    summary = _call(api, "GET", "/v1/model/summary", query={"days": "0"})[1]
    assert summary["missed_flavour_not_visible"] == [
        {"look_alikes": SLIDE_GROUP, "units": 1, "name": "Slide — flavour not visible"}
    ]
