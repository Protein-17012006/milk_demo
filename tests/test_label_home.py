"""The label page's worklist and what the answers did (backend/label_home.py). Pure: no table, no AWS."""

from __future__ import annotations

import keep
import label_home

ME = "a@x"
SINCE = "2026-11-26T00:00:00+07:00"
NO_CHECKS = {"same": 0, "asked": 0}


def frame(audit_id: str, hhmm: str = "07:00", day: str = "2026-12-03", boxes: int = 2, **fields) -> dict:
    row = {
        "audit_id": audit_id,
        "camera_id": "CAM-S01-A",
        "capture_timestamp": f"{day}T{hhmm}:00+07:00",
        "status": "pending",
        "sampled_at": f"{day}T{hhmm}:30+07:00",
        "ai_boxes": [{"box_id": i} for i in range(1, boxes + 1)],
        "verdicts": [],
        "missed": [],
    }
    row.update(fields)
    return row


def every_box_is_an_ask(day_frames: list[dict]) -> dict:
    boxes = sum(len(f["ai_boxes"]) for f in day_frames)
    return {"boxes": boxes, "kept": 0, "closed": 0, "asks": boxes, "about": False}


def all_asked(f: dict) -> int:
    return len(f["ai_boxes"])


def jobs(frames: list[dict], training: dict | None = None, asks_of=all_asked, email: str = ME) -> list[dict]:
    return label_home.jobs(frames, training or {}, every_box_is_an_ask, asks_of, email)


def sheet(audit_id: str = "CHK-aa", assigned_to: str = ME, sampled_at: str = "2026-12-02T09:00:00+07:00", **fields):
    row = frame(audit_id, sampled_at=sampled_at, assigned_to=assigned_to, **fields)
    row["capture_timestamp"] = "2026-11-21T08:07:00+07:00"  # the key's picture is old
    return row


def test_jobs_come_in_the_order_run_compare_test_day_shelf_newest_first():
    frames = [
        frame("AUD-1", day="2026-12-01"),
        frame("TRN-2", day="2026-12-03"),
        frame("TRN-3", day="2026-12-02"),
        frame("AUD-4", day="2026-12-02", hhmm="06:00"),
        frame("CMP-5"),
        frame("REV-6"),
        frame("REV-0", hhmm="05:00"),
    ]
    out = jobs(frames, {"holdout_day": "2026-12-02"})
    assert [(j["kind"], j["day"]) for j in out] == [
        ("run", None),
        ("compare", None),
        ("test_day", "2026-12-02"),
        ("shelf", "2026-12-03"),
        ("shelf", "2026-12-01"),
    ]
    assert out[0]["audit_ids"] == ["REV-0", "REV-6"]  # capture time
    assert out[2]["audit_ids"] == ["AUD-4", "TRN-3"]
    assert set(out[0]) == {
        "kind",
        "day",
        "audit_ids",
        "frames",
        "boxes",
        "kept",
        "closed",
        "asks",
        "about",
        "minutes",
        "due",
        "far",
    }


def test_a_job_without_frames_is_left_out():
    frames = [frame("TRN-1", status="done"), frame("AUD-2", status="skipped"), frame("REV-3", status="done")]
    assert jobs(frames, {"holdout_day": "2026-12-03"}) == []
    assert jobs([]) == []


def test_the_run_job_takes_its_deadline_from_the_loop_only_while_it_waits_for_review_frames():
    frames = [frame("REV-1"), frame("TRN-2")]
    until = "2026-12-05T21:00:00+07:00"
    for waiting, due in (
        ("5 review frames", until),
        ("1 review frame", until),
        ("30 more clean labels", None),
        (None, None),
    ):
        out = jobs(frames, {"waiting_for": waiting, "until": until})
        assert [j["due"] for j in out] == [due, None]
    assert jobs(frames)[0]["due"] is None


def test_minutes_round_up():
    def minutes(asks: int) -> int:
        return label_home.minutes(asks)

    assert label_home.SECONDS_PER_ANSWER == 12
    assert [minutes(n) for n in (23, 1, 0)] == [5, 1, 0]
    assert [minutes(n) for n in (5, 6, 25)] == [1, 2, 5]
    assert jobs([frame("REV-1", boxes=23)])[0]["minutes"] == 5


def test_a_run_job_counts_the_boxes_the_studio_asks():
    frames = [frame("REV-1", boxes=3), frame("CMP-2", boxes=4)]
    out = jobs(frames, asks_of=lambda f: 1 if f["audit_id"] == "REV-1" else 4)
    assert [(j["boxes"], j["kept"], j["asks"], j["closed"], j["about"], j["minutes"]) for j in out] == [
        (3, 2, 1, 0, False, 1),
        (4, 0, 4, 0, False, 1),
    ]


def test_only_the_three_newest_job_days_get_the_exact_estimate_and_an_older_one_costs_every_box():  # R37
    asked = []

    def exact(day_frames):
        asked.append(day_frames[0]["audit_id"])
        return {"boxes": 4, "kept": 3, "closed": 1, "asks": 1, "about": False}

    def every_box_about(day_frames):
        boxes = sum(len(f["ai_boxes"]) for f in day_frames)
        return {"boxes": boxes, "kept": 0, "closed": 0, "asks": boxes, "about": True}

    assert label_home.ESTIMATE_DAYS == 3
    days = ["2026-11-29", "2026-11-30", "2026-12-01", "2026-12-02", "2026-12-03"]
    frames = [frame(f"TRN-{i}", day=day, boxes=2) for i, day in enumerate(days)]
    # the held-out day is one of the three newest: it counts as one of them
    out = label_home.jobs(frames, {"holdout_day": "2026-12-02"}, exact, all_asked, ME, older=every_box_about)
    assert [(j["kind"], j["day"], j["asks"], j["about"]) for j in out] == [
        ("test_day", "2026-12-02", 1, False),
        ("shelf", "2026-12-03", 1, False),
        ("shelf", "2026-12-01", 1, False),
        ("shelf", "2026-11-30", 2, True),
        ("shelf", "2026-11-29", 2, True),
    ]
    assert sorted(asked) == ["TRN-2", "TRN-3", "TRN-4"]  # the older days were never estimated
    assert out[3]["minutes"] == 1 and (out[3]["boxes"], out[3]["kept"], out[3]["closed"]) == (2, 0, 0)
    # a held-out day older than the three newest shelf days costs every box too
    old = label_home.jobs(frames, {"holdout_day": "2026-11-29"}, exact, all_asked, ME, older=every_box_about)
    assert [(j["day"], j["about"]) for j in old] == [
        ("2026-11-29", True),
        ("2026-12-03", False),
        ("2026-12-02", False),
        ("2026-12-01", False),
        ("2026-11-30", True),
    ]
    # without `older` (keeping off) every day is estimated as before
    assert all(not j["about"] for j in label_home.jobs(frames, {}, exact, all_asked, ME))


def test_the_estimate_gives_a_day_its_numbers_and_far_is_summed_when_any_frame_has_it():
    seen = []

    def estimate(day_frames):
        seen.append([f["audit_id"] for f in day_frames])
        return {"boxes": 10, "kept": 4, "closed": 1, "asks": 5, "about": True}

    frames = [frame("TRN-1", far_cans=2), frame("AUD-2", hhmm="08:00", far_cans=3), frame("TRN-3", day="2026-12-02")]
    out = label_home.jobs(frames, {}, estimate, all_asked, ME)
    assert seen == [["TRN-1", "AUD-2"], ["TRN-3"]]
    assert (out[0]["boxes"], out[0]["kept"], out[0]["closed"], out[0]["asks"], out[0]["about"]) == (10, 4, 1, 5, True)
    assert (out[0]["frames"], out[0]["minutes"], out[0]["far"], out[1]["far"]) == (2, 1, 5, None)


def test_a_check_sheet_joins_the_newest_shelf_day():
    frames = [
        frame("TRN-1", day="2026-12-02", hhmm="10:00"),
        frame("AUD-2", day="2026-12-02", hhmm="06:00"),
        frame("AUD-3", day="2026-12-01"),
        sheet("CHK-aa", sampled_at="2026-12-01T09:00:00+07:00"),
        sheet("CHK-bb", sampled_at="2026-11-28T09:00:00+07:00"),
        frame("REV-4"),
    ]
    out = jobs(frames)
    assert [(j["kind"], j["day"], j["audit_ids"]) for j in out] == [
        ("run", None, ["REV-4"]),
        ("shelf", "2026-12-02", ["AUD-2", "TRN-1", "CHK-bb", "CHK-aa"]),  # sheets last, oldest in line first
        ("shelf", "2026-12-01", ["AUD-3"]),
    ]
    assert out[1]["frames"] == 4 and out[1]["boxes"] == 8
    assert not any("sheet" in key or "check" in key for job in out for key in job)


def test_a_check_sheet_alone_is_no_job_and_not_counted():
    alone = sheet("CHK-aa", sampled_at="2026-12-02T09:00:00+07:00")
    assert jobs([alone]) == []
    # a run, a comparison or the held-out day is not a shelf job
    others = [frame("REV-1"), frame("CMP-2"), frame("AUD-3", day="2026-12-02")]
    out = jobs([alone, *others], {"holdout_day": "2026-12-02"})
    assert [(j["kind"], j["audit_ids"]) for j in out] == [
        ("run", ["REV-1"]),
        ("compare", ["CMP-2"]),
        ("test_day", ["AUD-3"]),
    ]


def done_frame(audit_id: str, by: str, verdicts: list[dict], **fields) -> dict:
    fields = {"labeled_at": "2026-12-02T10:00:00+07:00", **fields}
    return frame(audit_id, status="done", labeled_by=by, verdicts=verdicts, **fields)


def test_other_peoples_and_finished_check_sheets_are_ignored():
    frames = [
        sheet("CHK-other", assigned_to="b@x"),
        sheet("CHK-done", status="done", labeled_by=ME, labeled_at="2026-12-02T10:00:00+07:00"),
        sheet("CHK-skip", status="skipped"),
    ]
    frames[1]["verdicts"] = [{"box_id": 1, "verdict": "correct"}]
    assert jobs(frames) == []
    done = label_home.did(frames, ME, {}, SINCE)
    assert (done["answers"], done["boxes"], done["frames"], done["checks"]) == (0, 0, 0, NO_CHECKS)


def test_did_counts_only_answers_a_person_gave():
    verdicts = [
        {"box_id": 1, "verdict": "correct"},
        {"box_id": 2, "verdict": "correct", "kept_from": "AUD-OLD"},
        {"box_id": 3, "verdict": "not_product"},
    ]
    mine = done_frame("TRN-1", ME, verdicts, boxes=3, missed=[{"x": 1, "y": 2}])
    theirs = done_frame("TRN-2", "b@x", verdicts)
    old = done_frame("TRN-3", ME, verdicts, labeled_at="2026-11-20T10:00:00+07:00")
    out = label_home.did([mine, theirs, old], ME, {"clean_new": 212, "min_clean_labels": 300}, SINCE)
    assert out == {
        "days": 7,
        "answers": 3,  # two verdicts and a missed mark; the kept one is not a person's
        "boxes": 3,
        "frames": 1,
        "scored": 0,
        "checks": NO_CHECKS,
        "clean_new": 212,
        "min_clean_labels": 300,
    }
    nothing = {"days": 7, "answers": 0, "boxes": 0, "frames": 0, "scored": 0, "checks": NO_CHECKS}
    assert label_home.did([], ME, {}, SINCE) == {**nothing, "clean_new": None, "min_clean_labels": None}


def test_did_counts_the_frames_the_system_closed_from_a_persons_answers():
    mine = done_frame("TRN-1", ME, [{"box_id": 1, "verdict": "correct"}], boxes=2)
    closed = done_frame(
        "TRN-9",
        keep.KEPT_BY,
        [
            {"box_id": 1, "verdict": "correct", "kept_from": "TRN-1"},
            {"box_id": 2, "verdict": "correct", "kept_from": "AUD-ZZ"},
        ],
        boxes=4,
    )
    stranger = done_frame("TRN-8", keep.KEPT_BY, [{"box_id": 1, "verdict": "correct", "kept_from": "TRN-77"}])
    out = label_home.did([mine, closed, stranger], ME, {}, SINCE)
    assert (out["answers"], out["frames"], out["boxes"]) == (1, 2, 6)


def test_answers_on_a_review_frame_count_in_what_my_answers_did():
    answers = [{"box_id": 1, "verdict": "correct"}, {"box_id": 2, "verdict": "not_product"}]
    review = done_frame("REV-CAM-S01-A-seg-20261203-001", ME, answers, boxes=3)
    theirs = done_frame("REV-CAM-S01-A-seg-20261203-002", "b@x", answers)
    out = label_home.did([review, theirs], ME, {}, SINCE)
    assert (out["answers"], out["boxes"], out["frames"]) == (2, 3, 1)


def test_did_reads_the_checks_and_leaves_check_sheets_out():
    asked = [{"same": True}, {"same": False}, {"same": True}]
    one = [{"box_id": 1, "verdict": "correct"}]
    mine = done_frame("TRN-1", ME, one, checks_json=asked)
    other = done_frame("TRN-2", ME, one, checks_json='[{"same": true}]')
    chk = sheet("CHK-aa", status="done", labeled_by=ME, labeled_at="2026-12-02T10:00:00+07:00", verdicts=one)
    out = label_home.did([mine, other, chk], ME, {}, SINCE)
    assert out["checks"] == {"same": 3, "asked": 4} and out["frames"] == 2


SOURCE = "TRN-CAM-S01-A-20261203-06"


def test_a_kept_verdict_names_the_audit_and_box_of_the_answer_it_came_from():
    mine = done_frame(SOURCE, ME, [{"box_id": 1, "verdict": "correct"}], boxes=2)
    kept = done_frame(
        "TRN-CAM-S01-A-20261203-07",
        keep.KEPT_BY,
        [{"box_id": 1, "verdict": "correct", "kept_from": f"{SOURCE}#1"}],
        boxes=4,
    )
    on_unanswered_box = done_frame(
        "TRN-CAM-S01-A-20261203-08",
        keep.KEPT_BY,
        [{"box_id": 1, "verdict": "correct", "kept_from": f"{SOURCE}#2"}],
        boxes=5,
    )
    out = label_home.did([mine, kept, on_unanswered_box], ME, {}, SINCE)
    assert (out["answers"], out["frames"], out["boxes"]) == (1, 2, 6)


def test_a_kept_verdict_from_someone_elses_frame_is_not_counted():
    theirs = done_frame(SOURCE, "b@x", [{"box_id": 1, "verdict": "correct"}])
    kept = done_frame(
        "TRN-CAM-S01-A-20261203-07",
        keep.KEPT_BY,
        [{"box_id": 1, "verdict": "correct", "kept_from": f"{SOURCE}#1"}],
    )
    out = label_home.did([theirs, kept], ME, {}, SINCE)
    assert (out["answers"], out["frames"], out["boxes"]) == (0, 0, 0)
    assert label_home.did([theirs, kept], "b@x", {}, SINCE)["frames"] == 2


def test_a_kept_mark_names_a_frame_by_its_audit_id_alone_or_with_a_box():
    mine = done_frame(SOURCE, ME, [{"box_id": 1, "verdict": "correct"}], boxes=2)
    plain = done_frame(
        "TRN-CAM-S01-A-20261203-07", keep.KEPT_BY, [], boxes=3, missed=[{"x": 1, "y": 2, "kept_from": SOURCE}]
    )
    boxed = done_frame(
        "TRN-CAM-S01-A-20261203-08", keep.KEPT_BY, [], boxes=1, missed=[{"x": 1, "y": 2, "kept_from": f"{SOURCE}#1"}]
    )
    stranger = done_frame(
        "TRN-CAM-S01-A-20261203-09", keep.KEPT_BY, [], boxes=7, missed=[{"x": 1, "y": 2, "kept_from": "TRN-77"}]
    )
    out = label_home.did([mine, plain, boxed, stranger], ME, {}, SINCE)
    assert (out["answers"], out["frames"], out["boxes"]) == (1, 3, 6)


def test_did_says_how_many_frames_are_scored():
    verdicts = [{"box_id": 1, "verdict": "correct"}]
    frames = [done_frame(audit_id, ME, verdicts) for audit_id in ("AUD-1", "AUD-2", "TRN-3", "REV-4")]
    done = label_home.did(frames, ME, {}, SINCE)
    assert (done["frames"], done["scored"]) == (4, 2)
