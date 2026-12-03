import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
sys.path.insert(0, str(ROOT / "scripts"))

import blind_labels  # noqa: E402
import keep_measure  # noqa: E402
from test_keep import A, B, _box, _frame, _look  # noqa: E402

C = _look(50, 51, 52)
GROUP = ("cheese145", "hot160", "original145")
ALIKE = blind_labels.LookAlikes(groups={label: GROUP for label in GROUP})
DAY = "2026-12-03"


def _wrong(box_id, sku):
    return {"box_id": box_id, "verdict": "wrong_sku", "true_sku_id": sku}


def _day(audit_id, time, boxes, verdicts, by="ann", **extra):
    frame = _frame(audit_id, time, boxes, verdicts)
    frame.update(camera_id="C", labeled_by=by, **extra)
    return frame


def _two_boxes(look_a=A, look_b=B):
    return [_box(1, (100, 100, 40, 60), look_a), _box(2, (300, 100, 40, 60), look_b)]


def _source(by="bob"):
    return _day("REV-C-0001", "06:20", _two_boxes(), [_wrong(1, "original145"), _wrong(2, "cheese145")], by=by)


def test_a_day_with_one_kept_answer_that_is_another_flavour():
    frames = [
        _source(),
        _day("TRN-C-20261203-07", "07:10", _two_boxes(), [_wrong(1, "original145"), _wrong(2, "cheese145")]),
        _day("TRN-C-20261203-08", "08:10", _two_boxes(), [_wrong(1, "original145"), _wrong(2, "original145")]),
    ]
    out = keep_measure.measure(frames, ALIKE)
    assert out == {
        "days": 1,
        "frames": 2,
        "boxes": 4,
        "with_look": 4,
        "kept": 4,
        "kept_share": 1.0,
        "kept_same": 3,
        "kept_same_share": 0.75,
        "flavour_swapped": 1,
        "flavour_swapped_share": 0.25,
        "same_person_pairs": 2,
        "same_person_flavour_swapped_share": 0.5,
    }


def test_a_frame_whose_boxes_have_no_look_adds_to_boxes_and_not_to_with_look_or_kept():
    frames = [
        _source(),
        _day("TRN-C-20261203-07", "07:10", _two_boxes(None, None), [_wrong(1, "original145"), _wrong(2, "cheese145")]),
    ]
    out = keep_measure.measure(frames)
    assert (out["frames"], out["boxes"], out["with_look"], out["kept"]) == (1, 2, 0, 0)
    assert out["kept_share"] is None and out["kept_same_share"] is None


def test_a_right_given_seeing_a_hidden_name_is_neither_a_source_nor_compared():
    boxes = [_box(1, (100, 100, 40, 60), A, "hot160")]
    target = _day("TRN-C-20261203-07", "07:10", boxes, [{"box_id": 1, "verdict": "correct"}])
    plain = _day("REV-C-0001", "06:20", boxes, [{"box_id": 1, "verdict": "correct"}])
    blind = _day("REV-C-0001", "06:20", boxes, [{"box_id": 1, "verdict": "correct", "blind": True}])
    assert keep_measure.measure([plain, target], ALIKE)["kept"] == 0
    # the target's own plain Right is no answer to compare with either
    assert keep_measure.measure([blind, target], ALIKE)["kept"] == 0
    target_blind = _day("TRN-C-20261203-07", "07:10", boxes, [{"box_id": 1, "verdict": "correct", "blind": True}])
    out = keep_measure.measure([blind, target_blind], ALIKE)
    assert (out["kept"], out["kept_same"]) == (1, 1)
    # with nothing hidden a plain Right is an answer
    assert keep_measure.measure([plain, target])["kept"] == 1


def test_an_answer_that_was_itself_kept_is_not_compared():
    kept = {**_wrong(1, "original145"), "kept_from": "REV-C-0001#1"}
    target = _day("TRN-C-20261203-07", "07:10", [_box(1, (100, 100, 40, 60))], [kept])
    out = keep_measure.measure([_source(), target], ALIKE)
    assert (out["frames"], out["boxes"], out["with_look"], out["kept"]) == (1, 1, 1, 0)
    assert out["kept_same_share"] is None


def test_a_frame_the_system_closed_is_not_a_target():
    one = [_box(1, (100, 100, 40, 60))]
    closed = _day("TRN-C-20261203-07", "07:10", one, [_wrong(1, "original145")], by="keep", keep_closed=True)
    by_keep = _day("TRN-C-20261203-08", "08:10", one, [_wrong(1, "original145")], by="keep")
    out = keep_measure.measure([_source(), closed, by_keep], ALIKE)
    assert (out["days"], out["frames"], out["boxes"]) == (0, 0, 0)


def test_a_check_sheet_is_neither_source_nor_target():
    one = [_box(1, (100, 100, 40, 60))]
    sheet = _day("CHK-C-0001", "06:00", one, [_wrong(1, "original145")])
    target = _day("TRN-C-20261203-07", "07:10", one, [_wrong(1, "original145")])
    assert keep_measure.measure([sheet, target])["kept"] == 0
    assert keep_measure.measure([sheet])["frames"] == 0


def test_review_and_comparison_frames_give_but_never_receive():
    one = [_box(1, (100, 100, 40, 60))]
    rev = _day("REV-C-0002", "07:00", one, [_wrong(1, "original145")])
    cmp_ = _day("CMP-C-20261203-1", "07:30", one, [_wrong(1, "original145")])
    out = keep_measure.measure([_source(), rev, cmp_])
    assert (out["frames"], out["boxes"]) == (0, 0)


def test_only_earlier_frames_of_the_same_day_and_camera_give():
    one = [_box(1, (100, 100, 40, 60))]
    target = _day("TRN-C-20261203-07", "07:10", one, [_wrong(1, "original145")])
    yesterday = _day("REV-C-0001", "06:20", one, [_wrong(1, "original145")])
    yesterday["capture_timestamp"] = "2026-12-02T06:20:00+07:00"
    other_camera = {**_source(), "audit_id": "REV-D-0001", "camera_id": "D"}
    later = _day("REV-C-0003", "09:00", one, [_wrong(1, "original145")])
    out = keep_measure.measure([yesterday, other_camera, later, target])
    assert (out["frames"], out["boxes"], out["with_look"], out["kept"]) == (1, 1, 1, 0)


def test_same_person_pairs_are_counted_by_who_saved_the_two_frames():
    one = [_box(1, (100, 100, 40, 60))]
    first = _day("TRN-C-20261203-06", "06:20", one, [_wrong(1, "original145")], by="ann")
    second = _day("TRN-C-20261203-07", "07:10", one, [_wrong(1, "cheese145")], by="bob")
    third = _day("TRN-C-20261203-08", "08:10", one, [_wrong(1, "cheese145")], by="bob")
    out = keep_measure.measure([first, second, third], ALIKE)
    # second kept from first (ann vs bob, a swap), third kept from second (bob vs bob, same)
    assert (out["kept"], out["kept_same"], out["flavour_swapped"]) == (2, 1, 1)
    assert out["same_person_pairs"] == 1
    assert out["same_person_flavour_swapped_share"] == 0.0


def test_a_kept_answer_that_differs_otherwise_is_neither_same_nor_swapped():
    one = [_box(1, (100, 100, 40, 60))]
    first = _day("TRN-C-20261203-06", "06:20", one, [_wrong(1, "original145")])
    second = _day("TRN-C-20261203-07", "07:10", one, [{"box_id": 1, "verdict": "out_of_scope"}])
    out = keep_measure.measure([first, second], ALIKE)
    assert (out["kept"], out["kept_same"], out["flavour_swapped"]) == (1, 0, 0)


def test_shares_are_none_when_nothing_was_measured():
    out = keep_measure.measure([])
    assert out["days"] == 0 and out["frames"] == 0 and out["boxes"] == 0
    for name in ("kept_share", "kept_same_share", "flavour_swapped_share", "same_person_flavour_swapped_share"):
        assert out[name] is None


# --- the command line ---------------------------------------------------------------------------------------------


def _row(frame, text=True):
    row = {k: v for k, v in frame.items() if k not in ("ai_boxes", "verdicts", "missed")}
    for name, key in (("ai_boxes_json", "ai_boxes"), ("verdicts_json", "verdicts"), ("missed_json", "missed")):
        row[name] = json.dumps(frame[key]) if text else frame[key]
    return row


def _write(tmp_path, rows, name="audits.json"):
    path = tmp_path / name
    path.write_text(json.dumps(rows), encoding="utf-8")
    return str(path)


def _good_day():
    return [
        _source(by="ann"),
        _day("TRN-C-20261203-07", "07:10", _two_boxes(), [_wrong(1, "original145"), _wrong(2, "cheese145")]),
    ]


def test_the_last_line_is_pass_when_the_numbers_meet_the_spec(tmp_path, capsys):
    path = _write(tmp_path, [_row(f) for f in _good_day()])
    assert keep_measure.main(["--audits", path]) == 0
    out = capsys.readouterr().out
    assert out.strip().splitlines()[-1] == "PASS"
    assert DAY in out and "total" in out.lower()
    assert "built-in alias table only" in out


def test_the_last_line_is_below_when_a_kept_answer_is_swapped_and_parsed_lists_are_read(tmp_path, capsys):
    frames = [
        _source(by="ann"),
        _day("TRN-C-20261203-07", "07:10", _two_boxes(), [_wrong(1, "original145"), _wrong(2, "cheese145")], by="ann"),
        _day("TRN-C-20261203-08", "08:10", _two_boxes(), [_wrong(1, "original145"), _wrong(2, "hot160")], by="ann"),
    ]
    masters = [{"model_alias": label, "sku_id": label, "brand": "X", "category": "c"} for label in GROUP]
    audits = _write(tmp_path, [_row(f, text=False) for f in frames])
    out_code = keep_measure.main(["--audits", audits, "--masters", _write(tmp_path, masters, "m.json")])
    out = capsys.readouterr().out
    assert out_code == 0
    assert out.strip().splitlines()[-1] == "BELOW"
    assert "built-in alias table only" not in out


def test_a_threshold_with_nothing_measured_is_below_and_says_which(tmp_path, capsys):
    path = _write(tmp_path, [_row(_source())])
    assert keep_measure.main(["--audits", path]) == 0
    lines = capsys.readouterr().out.strip().splitlines()
    assert lines[-1] == "BELOW"
    assert any("could not be measured" in line for line in lines)


def test_rows_that_cannot_be_read_are_counted(tmp_path, capsys):
    bad = {**_row(_source()), "ai_boxes_json": "{not json"}
    path = _write(tmp_path, [_row(f) for f in _good_day()] + [bad])
    keep_measure.main(["--audits", path])
    assert "1 rows could not be read" in capsys.readouterr().out


def test_from_leaves_out_earlier_days(tmp_path, capsys):
    path = _write(tmp_path, [_row(f) for f in _good_day()])
    keep_measure.main(["--audits", path, "--from", "2026-12-04"])
    out = capsys.readouterr().out
    assert DAY not in out
    assert out.strip().splitlines()[-1] == "BELOW"


def test_rows_of_two_cameras_need_a_camera(tmp_path, capsys):
    other = {**_source(), "audit_id": "REV-D-0001", "camera_id": "D"}
    path = _write(tmp_path, [_row(f) for f in _good_day()] + [_row(other)])
    assert keep_measure.main(["--audits", path]) == 2
    assert "--camera" in capsys.readouterr().out
    assert keep_measure.main(["--audits", path, "--camera", "C"]) == 0
    assert capsys.readouterr().out.strip().splitlines()[-1] == "PASS"
