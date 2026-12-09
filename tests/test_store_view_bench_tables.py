import json

import pytest
from pytest import approx

from training.store_view.bench_eval import (
    Can,
    compare,
    frames_summary,
    main,
    markdown,
    seed_spread,
    slice_row,
    slices_of,
    table,
)  # fmt: skip


def cans(episodes, per=10, found=10, tier=None, tags=(), hour=10, sku="hot160", named="hot160"):
    """`episodes` episodes on as many days, `per` cans each, the first `found` of each found."""
    return [
        Can(f"CAP-S01-202612{d + 1:02d}-100000", f"2026-12-{d + 1:02d}", hour, f"seg-{d}", "dev", sku, tier, None,
            tuple(tags), k < found, named if k < found else None)
        for d in range(episodes)
        for k in range(per)
    ]  # fmt: skip


def test_slices_of_one_can():
    can = Can("c", "2026-12-04", 19, "e", "sealed", "hot160", "lower", "partial", ("moved", "g"), True, "hot160")
    assert slices_of(can) == ["all", "set:sealed", "tier:lower", "hours:evening", "tag:moved", "tag:g"]
    assert "hours:" not in " ".join(slices_of(Can("c", "d", 2, "e", "dev", None, None, None, (), False, None)))


def test_slice_row_counts_and_flags():
    row = slice_row(cans(6, found=5))
    assert (row["days"], row["episodes"], row["cans"], row["found"]) == (6, 6, 60, 30)
    assert row["recall"] == approx(0.5) and row["descriptive"] is False
    assert row["icc_estimated"] is True and row["icc"] == 0.0  # every episode finds the same share
    assert row["ci"][0] < 0.5 < row["ci"][1]
    assert (row["flavour_known"], row["flavour_right"]) == (30, 30)
    few = slice_row(cans(5, found=5))
    assert few["descriptive"] is True and few["icc_estimated"] is False and few["icc"] == 0.2
    wide, narrow = few["ci"], slice_row(cans(6, found=5))["ci"]
    assert wide[1] - wide[0] > narrow[1] - narrow[0]  # the assumed ICC shrinks the sample
    assert slice_row([])["recall"] is None and slice_row([])["ci"] is None


def test_hidden_cans_are_left_out_of_the_visible_numbers():
    seen = cans(1, per=4, found=2)
    hidden = [Can("c", "2026-12-01", 10, "seg-0", "dev", "hot160", "lower", "hidden", (), False, None)] * 2
    row = slice_row(seen + hidden)
    assert (row["cans"], row["visible_cans"], row["visible_found"]) == (6, 4, 2)


def test_table_puts_all_first_then_the_names_in_order():
    names = list(table(cans(2, tier="lower", tags=["b"]) + cans(2, tier="upper", tags=["a"])))
    assert names == ["all", "hours:midday", "set:dev", "tag:a", "tag:b", "tier:lower", "tier:upper"]


def test_compare_on_six_episodes_gives_a_verdict():
    out = compare(cans(6, found=10), cans(6, found=5))["all"]
    assert out["diff"] == approx(0.5) and out["p"] == approx(2 / 64)
    assert (out["gained"], out["lost"], out["descriptive"], out["verdict"]) == (30, 0, False, "a better")
    assert out["ci"] == approx((0.5, 0.5))
    assert compare(cans(6, found=5), cans(6, found=10))["all"]["verdict"] == "b better"
    assert compare(cans(6, found=5), cans(6, found=5))["all"]["verdict"] == "no difference shown"


def test_compare_on_five_episodes_is_descriptive_only():
    out = compare(cans(5, found=10), cans(5, found=5))["all"]
    assert out["descriptive"] is True and out["verdict"] == "descriptive"


def test_compare_refuses_two_different_benchmarks():
    with pytest.raises(ValueError, match="not on the same benchmark"):
        compare(cans(6), cans(5))


def frame(extra=0, named=0, counts=None, complete=True, empty=False):
    return {"capture_id": "c", "day": "d", "hour": 10, "episode": "e", "set": "dev", "tags": (), "complete": complete,
            "empty": empty, "extra": extra, "named": named, "counts": counts or {}}  # fmt: skip


def test_frames_summary():
    rows = [
        frame(extra=1, named=3, counts={"hot160": [3, 2], "bbq150": [0, 2]}),
        frame(extra=0, named=2, counts={"hot160": [2, 2]}),
        frame(named=2, empty=True),
        frame(named=0, empty=True),
        frame(extra=9, named=9, complete=False),
    ]
    out = frames_summary(rows)
    assert (out["complete_frames"], out["empty_frames"]) == (4, 2)
    assert out["extra_per_frame"] == approx(0.5)  # complete frames that hold cans
    assert out["named_per_100_empty"] == approx(100.0)
    assert out["count_mae"] == {"bbq150": approx(1.0), "hot160": approx(0.5)}
    assert out["within_one"] == approx(3 / 4)  # (frame, flavour) pairs: |3-2|, |0-2|, |2-2|, |0-0|
    assert frames_summary([])["extra_per_frame"] is None and frames_summary([])["within_one"] is None


def test_seed_spread():
    runs = [table(cans(6, found=f)) for f in (4, 5, 6)]
    out = seed_spread(runs)["all"]
    assert (out["runs"], out["recall_min"], out["recall_max"]) == (3, approx(0.4), approx(0.6))
    assert out["recall_mean"] == approx(0.5) and out["recall_sd"] == approx(0.1)
    assert seed_spread(runs[:1])["all"]["recall_sd"] == 0.0


def test_markdown_marks_descriptive_slices():
    text = markdown("v4", table(cans(5, found=5)))
    assert "v4" in text and "descriptive" in text and "| all |" in text


def test_commands_write_json_and_markdown(tmp_path):
    record = {"capture_id": "CAP-S01-20261204-100000", "day": "2026-12-04", "hour": 10, "episode": "e", "set": "dev",
              "source": "t", "complete": True, "tags": [], "file": None, "sha256": None,
              "units": [{"box": [0, 0, 40, 40], "point": None, "sku": "hot160", "can": True, "ignore": False,
                         "tier": None, "visible": None, "tags": []}]}  # fmt: skip
    bench = tmp_path / "bench.json"
    bench.write_text(json.dumps({"version": 1, "camera": "CAM-S01-A", "records": [record]}), encoding="utf-8")
    preds = []
    for name, rows in (("a", [[10, 10, 10, 10, 0.9, "hot160"]]), ("b", [])):
        p = tmp_path / f"{name}.json"
        p.write_text(json.dumps({"name": name, "seed": 1, "boxes": {record["capture_id"]: rows}}), encoding="utf-8")
        preds.append(str(p))
    out = tmp_path / "out"
    assert main(["table", "--bench", str(bench), "--pred", preds[0], "--out", str(out)]) == 0
    assert json.loads((out / "table-a.json").read_text(encoding="utf-8"))["slices"]["all"]["found"] == 1
    assert (out / "table-a.md").is_file()
    assert main(["compare", "--bench", str(bench), "--a", preds[0], "--b", preds[1], "--out", str(out)]) == 0
    assert json.loads((out / "compare-a-b.json").read_text(encoding="utf-8"))["all"]["gained"] == 1
    assert main(["seeds", "--bench", str(bench), "--pred", *preds, "--out", str(out)]) == 0
    assert json.loads((out / "seeds.json").read_text(encoding="utf-8"))["all"]["runs"] == 2
