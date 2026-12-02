import json
from dataclasses import replace

from training.store_view.clean_labels import (
    LabelRow,
    MissedPoint,
    answer_kind,
    count_flavour_rows,
    gallery_rows,
    label_rows,
    load_points,
    load_rows,
    look_alikes_of,
    main,
    missed_points,
    save_points,
    save_rows,
)
from training.store_view.holdout_days import is_held_out

SLIDE = frozenset({"original145", "sourcream150", "cheese145", "hot160"})
CHEESE_BOX = {"box_id": 1, "sku_id": "cheese145", "box": [10, 20, 30, 40]}
TS = "2026-11-30T09:00:00+07:00"


def audit(prefix="TRN-", verdict=None, box=CHEESE_BOX, status="done", by="bob@x", missed=None, at=TS):
    return {
        "audit_id": f"{prefix}001",
        "status": status,
        "capture_id": "CAP-1",
        "capture_timestamp": TS,
        "labeled_by": by,
        "labeled_at": at,
        "ai_boxes_json": json.dumps([box]),
        "verdicts_json": json.dumps([dict({"box_id": box["box_id"]}, **verdict)] if verdict else []),
        "missed_json": json.dumps(missed or []),
    }


def test_a_blind_pick_teaches_its_flavour():
    assert answer_kind({"verdict": "correct", "blind": True}, CHEESE_BOX, SLIDE) == ("flavour", "cheese145")
    assert answer_kind({"verdict": "wrong_sku", "true_sku_id": "original145", "blind": True}, CHEESE_BOX, SLIDE) == (
        "flavour",
        "original145",
    )


def test_a_right_given_while_the_name_was_shown_only_marks_a_can():
    assert answer_kind({"verdict": "correct"}, CHEESE_BOX, SLIDE) == ("mask", None)


def test_a_wrong_sku_before_blind_labels_teaches_the_corrected_flavour():
    assert answer_kind({"verdict": "wrong_sku", "true_sku_id": "original145"}, CHEESE_BOX, SLIDE) == (
        "flavour",
        "original145",
    )


def test_a_question_mark_box_teaches_the_pick():
    box = {"box_id": 2, "sku_id": None, "needs_flavour": True, "box": [1, 2, 3, 4]}
    assert answer_kind({"verdict": "wrong_sku", "true_sku_id": "hot160"}, box, SLIDE) == ("flavour", "hot160")


def test_products_without_look_alikes_always_teach():
    th = {"box_id": 3, "sku_id": "TMP-MLK-TH-00", "box": [1, 2, 3, 4]}
    assert answer_kind({"verdict": "correct"}, th, SLIDE) == ("flavour", "TMP-MLK-TH-00")


def test_not_product_is_background_and_out_of_scope_is_a_mask():
    assert answer_kind({"verdict": "not_product"}, CHEESE_BOX, SLIDE) == ("background", None)
    assert answer_kind({"verdict": "out_of_scope"}, CHEESE_BOX, SLIDE) == ("mask", None)


def test_missing_sku_is_skipped():
    nobox = {"box_id": 4, "sku_id": None, "box": [1, 2, 3, 4]}
    assert answer_kind({"verdict": "correct", "blind": True}, nobox, SLIDE) == ("skip", None)
    assert answer_kind({"verdict": "wrong_sku"}, CHEESE_BOX, SLIDE) == ("skip", None)
    assert answer_kind({"verdict": "something"}, CHEESE_BOX, SLIDE) == ("skip", None)


def test_scoring_frames_and_check_sheets_never_give_rows():
    blind = {"verdict": "correct", "blind": True}
    missed = [{"sku_id": None, "x": 5, "y": 6}]
    audits = [audit("AUD-", blind, missed=missed), audit("CHK-", blind, missed=missed)]
    assert label_rows(audits, SLIDE) == []
    assert missed_points(audits) == []


def test_pending_audits_give_no_rows():
    assert label_rows([audit(verdict={"verdict": "correct", "blind": True}, status="pending")], SLIDE) == []


def test_rows_carry_the_audit_fields_for_each_teaching_prefix():
    for prefix in ("TRN-", "REV-", "CMP-"):
        rows = label_rows([audit(prefix, {"verdict": "correct", "blind": True})], SLIDE)
        assert rows == [LabelRow(f"{prefix}001", "CAP-1", TS, "bob@x", TS, (10, 20, 30, 40), "flavour", "cheese145")]


def test_a_held_labeller_flavour_becomes_a_mask():
    blind = {"verdict": "correct", "blind": True}
    row = label_rows([audit(verdict=blind, by="ann@x")], SLIDE, held=frozenset({"ann@x"}))[0]
    assert (row.kind, row.sku) == ("mask", None)
    th = {"box_id": 3, "sku_id": "TMP-MLK-TH-00", "box": [1, 2, 3, 4]}
    row = label_rows([audit(verdict={"verdict": "correct"}, box=th, by="ann@x")], SLIDE, held=frozenset({"ann@x"}))[0]
    assert (row.kind, row.sku) == ("flavour", "TMP-MLK-TH-00")


def test_missed_points_come_from_teaching_frames_only():
    missed = [{"sku_id": None, "look_alikes": ["cheese145", "hot160"], "x": 5, "y": 6}]
    assert missed_points([audit("TRN-", missed=missed)]) == [MissedPoint("TRN-001", "CAP-1", TS, "bob@x", 5, 6)]
    assert missed_points([audit("AUD-", missed=missed)]) == []


def _flavour(day, hour):
    ts = f"{day}T{hour}:00:00+07:00"
    return LabelRow("TRN-1", "CAP-1", ts, "bob@x", ts, (1, 2, 3, 4), "flavour", "cheese145")


def test_count_flavour_rows_counts_only_new_rows_off_held_out_days():
    rows = [_flavour("2026-11-30", "09"), _flavour("2026-11-30", "11"), _flavour("2026-12-01", "11")]

    def is_holdout(ts):
        return ts.startswith("2026-12-01")

    assert count_flavour_rows(rows, "2026-11-30T10:00:00+07:00", is_holdout) == 1
    assert count_flavour_rows(rows, None, is_holdout) == 2
    other_zone = replace(rows[0], labeled_at="2026-11-30T04:00:00+00:00")  # 11:00 ICT, after 10:00 ICT
    assert count_flavour_rows([other_zone], "2026-11-30T10:00:00+07:00", is_holdout) == 1
    assert count_flavour_rows([replace(rows[0], labeled_at="")], "2026-11-30T10:00:00+07:00", is_holdout) == 0
    assert count_flavour_rows([replace(rows[0], labeled_at="")], None, is_holdout) == 1
    assert count_flavour_rows([replace(rows[0], kind="mask", sku=None)], None, is_holdout) == 0


def test_gallery_rows_keep_flavours_and_background_only():
    f = _flavour("2026-11-30", "09")
    bg = replace(f, kind="background", sku=None)
    mask = replace(f, kind="mask", sku=None)
    assert gallery_rows([f, bg, mask]) == [
        ("CAP-1", [1, 2, 3, 4], "cheese145", f.capture_timestamp),
        ("CAP-1", [1, 2, 3, 4], "none", f.capture_timestamp),
    ]


def test_look_alikes_of_needs_two_classes():
    cfg = {"groups": {"slide": {"classes": ["a", "b"]}, "th": {"classes": ["th_true_milk"]}}}
    assert look_alikes_of(cfg, "slide") == frozenset({"a", "b"})
    assert look_alikes_of(cfg, "th") == frozenset()
    assert look_alikes_of(cfg, "nope") == frozenset()


def test_save_and_load_roundtrip(tmp_path):
    rows = [_flavour("2026-11-30", "09")]
    pts = [MissedPoint("TRN-1", "CAP-1", TS, "bob@x", 5.0, 6.5)]
    save_rows(tmp_path / "r.json", rows)
    save_points(tmp_path / "m.json", pts)
    assert load_rows(tmp_path / "r.json") == rows
    assert load_points(tmp_path / "m.json") == pts


def test_cli_writes_rows_and_points(tmp_path):
    missed = [{"sku_id": None, "x": 5, "y": 6}]
    a = audit(verdict={"verdict": "correct", "blind": True}, by="ann@x", missed=missed)
    (tmp_path / "a.json").write_text(json.dumps([a]))
    (tmp_path / "c.json").write_text(json.dumps({"groups": {"slide": {"classes": sorted(SLIDE)}}}))
    args = ["--audits", str(tmp_path / "a.json"), "--config", str(tmp_path / "c.json"), "--group", "slide"]
    args += ["--out-rows", str(tmp_path / "r.json"), "--out-missed", str(tmp_path / "m.json"), "--held", "ann@x,b@y"]
    assert main(args) == 0
    assert [r.kind for r in load_rows(tmp_path / "r.json")] == ["mask"]
    assert len(load_points(tmp_path / "m.json")) == 1


def test_cli_writes_the_groups_flavours_only(tmp_path):
    # a TH pack or a milk box is not a Slide can: the slide rows file leaves out their flavours and keeps the Slide
    # flavour, Not our SKU and the masks; every missed point stays
    th = {"box_id": 3, "sku_id": "TMP-MLK-TH-00", "box": [50, 60, 70, 80]}
    milk = {"box_id": 4, "sku_id": "vinamilk_fresh_no_sugar", "box": [90, 60, 20, 40]}
    audits = [
        audit(verdict={"verdict": "correct"}, box=th, missed=[{"sku_id": "TMP-MLK-TH-00", "x": 55, "y": 66}]),
        audit(verdict={"verdict": "correct"}, box=milk),
        audit(verdict={"verdict": "correct", "blind": True}),
        audit(verdict={"verdict": "not_product"}, box={**CHEESE_BOX, "box": [1, 1, 5, 5]}),
        audit(verdict={"verdict": "correct"}, box={**CHEESE_BOX, "box": [7, 7, 5, 5]}),
    ]
    (tmp_path / "a.json").write_text(json.dumps(audits))
    (tmp_path / "c.json").write_text(json.dumps({"groups": {"slide": {"classes": sorted(SLIDE)}}}))
    args = ["--audits", str(tmp_path / "a.json"), "--config", str(tmp_path / "c.json"), "--group", "slide"]
    assert main([*args, "--out-rows", str(tmp_path / "r.json"), "--out-missed", str(tmp_path / "m.json")]) == 0
    assert [(r.kind, r.sku, r.box) for r in load_rows(tmp_path / "r.json")] == [
        ("flavour", "cheese145", (10, 20, 30, 40)),
        ("background", None, (1, 1, 5, 5)),
        ("mask", None, (7, 7, 5, 5)),
    ]
    assert [(p.x, p.y) for p in load_points(tmp_path / "m.json")] == [(55, 66)]


BLIND = {"verdict": "correct", "blind": True}


def test_a_malformed_audit_gives_no_rows_and_is_named_not_raised():
    """R56 (T1-b): one bad audit must not stop every reader of the labels."""
    good = audit(verdict=BLIND)
    bad_json = {**audit(verdict=BLIND), "audit_id": "TRN-002", "verdicts_json": "{not json"}
    no_capture = {k: v for k, v in audit(verdict=BLIND).items() if k != "capture_id"} | {"audit_id": "TRN-003"}
    no_box_id = {**audit(verdict=BLIND), "audit_id": "TRN-004", "ai_boxes_json": json.dumps([{"box": [1, 2, 3, 4]}])}
    short_box = {**audit(verdict=BLIND, box={**CHEESE_BOX, "box": [1, 2, 3]}), "audit_id": "TRN-005"}
    not_a_list = {**audit(verdict=BLIND), "audit_id": "TRN-006", "verdicts_json": "null"}
    skipped: list[str] = []
    audits = [good, bad_json, no_capture, no_box_id, short_box, not_a_list]
    assert [r.audit_id for r in label_rows(audits, SLIDE, skipped=skipped)] == ["TRN-001"]
    assert [s.split(":")[0] for s in skipped] == ["TRN-002", "TRN-003", "TRN-004", "TRN-005", "TRN-006"]
    assert [r.audit_id for r in label_rows(audits, SLIDE)] == ["TRN-001"]  # nothing to count into: still no error


def test_a_malformed_missed_point_skips_its_audits_points():
    no_y = {**audit(missed=[{"x": 5}]), "audit_id": "TRN-009"}
    bad_json = {**audit(), "audit_id": "TRN-010", "missed_json": "[{"}
    good = audit(missed=[{"x": 5, "y": 6}])
    skipped: list[str] = []
    assert missed_points([no_y, bad_json, good], skipped) == [MissedPoint("TRN-001", "CAP-1", TS, "bob@x", 5, 6)]
    assert [s.split(":")[0] for s in skipped] == ["TRN-009", "TRN-010"]


def test_count_flavour_rows_skips_a_row_whose_times_cannot_be_read():
    """R56 (the review's Minor 1a, T1-a): an empty or unreadable capture time, or a labelled-at time that cannot be
    compared with the cut, is skipped and counted, never raised."""
    good = _flavour("2026-11-30", "11")
    rows = [
        good,
        replace(good, capture_timestamp=""),
        replace(good, capture_timestamp="garbage"),
        replace(good, capture_timestamp="2026-11-30T11:00:00"),  # no offset: the held-out windows cannot be compared
        replace(good, labeled_at="garbage"),
        replace(good, labeled_at="2026-11-30T11:00:00"),  # no offset, against a cut with one
        replace(good, labeled_at=""),
    ]
    skipped: list[str] = []

    def is_holdout(ts):
        return is_held_out(ts, [])

    assert count_flavour_rows(rows, "2026-11-30T10:00:00+07:00", is_holdout, skipped) == 1
    assert len(skipped) == 6
    skipped.clear()
    assert count_flavour_rows(rows, None, is_holdout, skipped) == 4  # without a cut the labelled-at time is not read
    assert len(skipped) == 3
    assert count_flavour_rows(rows, None, is_holdout) == 4


def test_the_cli_names_the_audits_it_skipped(tmp_path, capsys):
    bad = {**audit(verdict=BLIND), "audit_id": "TRN-002", "ai_boxes_json": "{not json"}
    (tmp_path / "a.json").write_text(json.dumps([audit(verdict=BLIND), bad]))
    (tmp_path / "c.json").write_text(json.dumps({"groups": {"slide": {"classes": sorted(SLIDE)}}}))
    args = ["--audits", str(tmp_path / "a.json"), "--config", str(tmp_path / "c.json"), "--group", "slide"]
    assert main([*args, "--out-rows", str(tmp_path / "r.json"), "--out-missed", str(tmp_path / "m.json")]) == 0
    out = capsys.readouterr().out
    assert "1 rows" in out and "1 audits skipped" in out and "TRN-002" in out
    assert len(load_rows(tmp_path / "r.json")) == 1


def test_is_holdout_receives_the_full_capture_timestamp():
    seen = []

    def is_holdout(ts):
        seen.append(ts)
        return False

    count_flavour_rows([_flavour("2026-11-30", "09")], None, is_holdout)
    assert seen == ["2026-11-30T09:00:00+07:00"]


def test_a_training_frame_the_system_closed_gives_the_same_rows_as_one_a_person_saved():
    boxes = [
        {"box_id": 1, "sku_id": "cheese145", "box": [10, 20, 30, 40]},
        {"box_id": 2, "sku_id": "hot160", "box": [50, 20, 30, 40]},
        {"box_id": 3, "sku_id": "original145", "box": [90, 20, 30, 40]},
        {"box_id": 4, "sku_id": "TMP-MLK-TH-00", "box": [130, 20, 30, 40]},
    ]
    source = "TRN-CAM-S01-A-20261130-08#1"
    verdicts = [
        {"box_id": 1, "verdict": "correct", "blind": True, "kept_from": source},  # a kept flavour, blind
        {"box_id": 2, "verdict": "wrong_sku", "true_sku_id": "original145", "kept_from": source},  # kept wrong SKU
        {"box_id": 3, "verdict": "out_of_scope", "kept_from": source},  # kept out of scope
        {"box_id": 4, "verdict": "not_product"},  # given by a person
    ]
    marks = [{"sku_id": None, "look_alikes": ["cheese145", "hot160"], "x": 5, "y": 6, "kept_from": source}]
    by_person = {
        **audit(missed=marks),
        "ai_boxes_json": json.dumps(boxes),
        "verdicts_json": json.dumps(verdicts),
        "misses_checked": True,
    }
    by_system = {
        **by_person,
        "audit_id": "TRN-002",
        "capture_id": "CAP-2",
        "labeled_by": "keep",
        "keep_closed": True,
    }
    del by_system["misses_checked"]

    def plain(rows):
        return [replace(r, audit_id="", capture_id="", labeled_by="") for r in rows]

    person_rows, system_rows = label_rows([by_person], SLIDE), label_rows([by_system], SLIDE)
    assert [r.kind for r in person_rows] == ["flavour", "flavour", "mask", "background"]  # the rows are really there
    assert plain(system_rows) == plain(person_rows)
    assert gallery_rows(plain(system_rows)) == gallery_rows(plain(person_rows))
    assert len(gallery_rows(plain(system_rows))) == 3
    person_points, system_points = missed_points([by_person]), missed_points([by_system])
    assert len(person_points) == 1
    assert [replace(p, audit_id="", capture_id="", labeled_by="") for p in system_points] == [
        replace(p, audit_id="", capture_id="", labeled_by="") for p in person_points
    ]
