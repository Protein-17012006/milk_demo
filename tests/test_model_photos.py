"""backend/model_photos.py: which labelled frames the Model page may open, and what it is told about each."""

from __future__ import annotations

import hashlib
import json
import sys
from datetime import datetime
from pathlib import Path

import pytest
from model_page_sample import AGENT, photos, rows

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
import model_photos

from training.store_view.agent_answers import AGENT as LABELLING_AGENT

DAY = "2026-03-08"


def chosen(audit_id: str) -> bool:
    return int(hashlib.sha1(audit_id.encode()).hexdigest()[:8], 16) % 6 == 0


def frame(**changes) -> dict:
    """A labelled scoring frame of a person: nothing holds it back."""
    return {
        "audit_id": "AUD-CAM-T-20260308-10",
        "capture_timestamp": f"{DAY}T10:05:00+07:00",
        "status": "done",
        "labeled_by": "lan@example.com",
        **changes,
    }


def opens(audit, waiting=(), running=(), is_admin=False) -> bool:
    return model_photos.may_open(audit, set(waiting), set(running), is_admin)


def test_the_agent_is_the_one_the_labelling_code_names():
    assert model_photos.AGENT == LABELLING_AGENT == AGENT


def test_one_in_six_of_the_agents_frames_is_kept_for_a_recheck():
    ids = [f"AUD-CAM-T-{n:04d}" for n in range(600)]
    kept = [i for i in ids if model_photos.kept_for_recheck(frame(audit_id=i, labeled_by=AGENT))]
    assert kept == [i for i in ids if chosen(i)]
    assert 60 < len(kept) < 140


def test_more_frames_change_nothing_about_the_old_ones():
    audits = photos()
    before = {a["audit_id"]: model_photos.kept_for_recheck(a) for a in audits}
    assert sum(before.values()) == sum(chosen(a["audit_id"]) for a in audits if a["labeled_by"] == AGENT)
    assert any(before.values())
    later = audits + [frame(audit_id=f"AUD-NEW-{n}", labeled_by=AGENT) for n in range(50)]
    after = {a["audit_id"]: model_photos.kept_for_recheck(a) for a in later}
    assert {k: after[k] for k in before} == before


def test_a_frame_a_person_labelled_again_opens():
    held = next(a for a in photos() if a["labeled_by"] == AGENT and chosen(a["audit_id"]))
    assert not opens(held)
    again = {**held, "labeled_by": "lan@example.com"}
    assert not model_photos.kept_for_recheck(again) and opens(again)


def test_nobody_opens_a_frame_kept_for_a_recheck():
    kept = next(a for a in photos() if a["labeled_by"] == AGENT and chosen(a["audit_id"]))
    assert not opens(kept) and not opens(kept, is_admin=True)


def test_a_labelled_scoring_frame_opens():
    assert opens(frame())


@pytest.mark.parametrize("audit_id", ["TRN-CAM-T-1", "CMP-CAM-T-1", "REV-CAM-T-seg-1", "CHK-abc"])
def test_only_a_scoring_frame_opens(audit_id):
    assert not opens(frame(audit_id=audit_id), is_admin=True)


def test_a_frame_still_to_be_labelled_does_not_open():
    assert not opens(frame(status="pending"), is_admin=True)


def test_a_day_with_a_frame_still_to_be_labelled_does_not_open():
    assert not opens(frame(), waiting=[DAY], is_admin=True)
    assert opens(frame(), waiting=["2026-03-07"])


def test_an_answer_key_opens_for_a_team_admin_alone():
    assert not opens(frame(answer_key=True))
    assert opens(frame(answer_key=True), is_admin=True)


def test_a_frame_of_a_running_candidate_does_not_open():
    audit = frame(candidate_version="cand-2")
    assert not opens(audit, running=["cand-2"], is_admin=True)
    assert opens(audit, running=["cand-3"])


NOW = datetime.fromisoformat("2026-03-20T00:30:00+07:00")  # still the 19th in UTC


def test_a_day_in_ict_with_a_pending_frame_of_any_kind_is_closed_and_so_is_today():
    pending = [
        frame(audit_id="TRN-1", status="pending", capture_timestamp="2026-03-02T08:00:00+07:00"),
        frame(audit_id="AUD-2", status="pending", capture_timestamp="2026-03-06T23:30:00+00:00"),
        frame(audit_id="REV-3", status="pending", capture_timestamp="2026-03-08T09:00:00"),
    ]
    sheet = frame(audit_id="CHK-1", status="pending", capture_timestamp="2026-03-09T09:00:00+07:00")
    done = frame(capture_timestamp="2026-03-10T09:00:00+07:00")
    today = {"2026-03-20"}
    for is_admin in (True, False):
        closed = model_photos.closed_days([*pending, sheet, done], NOW, is_admin)
        assert closed == today | {"2026-03-02", "2026-03-07", "2026-03-08"}
        assert model_photos.closed_days([], NOW, is_admin) == today


def test_a_day_with_an_answer_key_is_closed_but_for_team_admins():
    key = frame(answer_key=True, capture_timestamp="2026-03-02T08:00:00+07:00")
    assert "2026-03-02" in model_photos.closed_days([key], NOW, False)
    assert "2026-03-02" not in model_photos.closed_days([key], NOW, True)


def test_the_sample_rows_close_no_day_but_today():
    assert model_photos.closed_days(rows(), NOW, False) == {"2026-03-20"}


def labelled(**changes) -> dict:
    boxes = [
        {"box_id": 1, "sku_id": "p1", "conf": 0.9, "box": [100, 200, 41, 80], "src": "both", "look": "l1"},
        {"box_id": 2, "sku_id": "p2", "conf": 0.8, "box": [200, 200, 40, 80], "src": "live"},
        {"box_id": 3, "sku_id": "p3", "conf": 0.7, "box": [300, 200, 40, 80]},
        {"box_id": 4, "sku_id": None, "conf": 0.6, "box": [400, 200, 40, 80]},
    ]
    verdicts = [
        {"box_id": 1, "verdict": "correct", "source": "kept"},
        {"box_id": 2, "verdict": "wrong_sku", "true_sku_id": "p4"},
        {"box_id": 3, "verdict": "out_of_scope"},
        {"box_id": 4, "verdict": "not_product"},
    ]
    missed = [{"sku_id": "p5", "x": 500, "y": 300}, {"sku_id": None, "x": 600, "y": 300, "look_alikes": ["p1"]}]
    return frame(ai_boxes=boxes, verdicts=verdicts, missed=missed, labeled_at="2026-03-19T21:41:00+00:00", **changes)


def unit(x, y, sku, said, result, place, group) -> dict:
    """One unit as model_score.locate gives it."""
    return {
        "photo": "AUD-CAM-T-20260308-10",
        "day": DAY,
        "hour": 10,
        "x": x,
        "y": y,
        "sku": sku,
        "said": said,
        "result": result,
        "zone": "front",
        "place": place,
        "group": group,
    }


def test_a_photo_in_the_count_shows_the_units_it_was_given():
    located = [
        unit(120.5, 240.0, "p1", "p1", "right", "20260308-0", None),
        unit(500, 300, "p5", None, "missed", "20260308-1", "front"),
    ]
    view = model_photos.photo_view(labelled(), located, "https://pictures.test/a")
    assert view == {
        "id": "AUD-CAM-T-20260308-10",
        "day": DAY,
        "taken_at": f"{DAY}T10:05:00+07:00",
        "url": "https://pictures.test/a",
        "labelled_by": "person",
        "labelled_on": "2026-03-20",
        "missed_marked": True,
        "marks": [
            {"x": 120, "y": 240, "result": "right", "sku": "p1", "said": "p1", "group": None, "place": "20260308-0"},
            {
                "x": 500,
                "y": 300,
                "result": "missed",
                "sku": "p5",
                "said": None,
                "group": "front",
                "place": "20260308-1",
            },
        ],
        "not_judged": [[320, 240]],
        "other_goods": [[420, 240]],
    }


def test_a_photo_outside_the_count_shows_its_labels_without_group_or_place():
    view = model_photos.photo_view(labelled(labeled_by=AGENT), None, "u")
    assert view["missed_marked"] is False and view["labelled_by"] == "agent"
    assert [(m["x"], m["y"], m["result"], m["sku"], m["said"]) for m in view["marks"]] == [
        (120, 240, "right", "p1", "p1"),
        (220, 240, "wrong_name", "p4", "p2"),
        (500, 300, "missed", "p5", None),
        (600, 300, "hidden", None, None),
    ]
    assert {(m["group"], m["place"]) for m in view["marks"]} == {(None, None)}
    assert view["not_judged"] == [[320, 240]] and view["other_goods"] == [[420, 240]]


def test_a_counted_photo_without_a_unit_still_says_the_missed_were_marked():
    view = model_photos.photo_view(labelled(), [], "u")
    assert view["marks"] == [] and view["missed_marked"] is True


@pytest.mark.parametrize("located", [None, [unit(1, 2, "p1", "p1", "right", "20260308-0", None)]])
def test_a_photo_tells_no_email_no_release_and_no_look(located):
    told = json.dumps(model_photos.photo_view(labelled(answer_key_by="boss@example.com"), located, "u"))
    for word in ("@", '"src"', '"look"', "source", "model_version", "candidate"):
        assert word not in told
