import hashlib
import json
from dataclasses import replace

import pytest
from pytest import approx

from training.store_view.bench_eval import (
    Can,
    compare,
    frames_summary,
    main,
    markdown,
    score,
    seed_spread,
    slice_row,
    slices_of,
    table,
)  # fmt: skip
from training.store_view.bench_manifest import frames_fingerprint
from training.store_view.bench_stats import DEFAULT_ICC


def cans(episodes, per=10, found=10, tier=None, tags=(), hour=10, sku="hot160", named="hot160", per_day=1):
    """`episodes` episodes, `per_day` of them on each day, `per` cans each; the first `found` of each are found
    (`found` may be a list: one number per episode)."""
    founds = found if isinstance(found, list) else [found] * episodes
    return [
        Can(f"CAP-S01-202612{d // per_day + 1:02d}-100000", f"2026-12-{d // per_day + 1:02d}", hour, f"seg-{d}", "dev",
            sku, tier, None, tuple(tags), k < founds[d], named if k < founds[d] else None)
        for d in range(episodes)
        for k in range(per)
    ]  # fmt: skip


def unit(box=None, point=None, sku="hot160", tier=None, can=True, ignore=False):
    return {"box": box, "point": point, "sku": sku, "can": can, "ignore": ignore, "tier": tier, "visible": None,
            "tags": []}  # fmt: skip


def record(cid, units, which="dev", episode="e"):
    """A complete benchmark record of the capture `cid`, on the day its id names."""
    day = f"{cid[8:12]}-{cid[12:14]}-{cid[14:16]}"
    return {"capture_id": cid, "day": day, "hour": 10, "episode": episode, "set": which, "source": "t",
            "complete": True, "tags": [], "file": None, "sha256": None, "units": units}  # fmt: skip


def test_slices_of_one_can():
    can = Can("c", "2026-12-04", 19, "e", "sealed", "hot160", "lower", "partial", ("moved", "g"), True, "hot160")
    assert slices_of(can) == ["all", "tier:lower", "hours:evening", "tag:moved", "tag:g"]
    assert "hours:" not in " ".join(slices_of(Can("c", "d", 2, "e", "dev", None, None, None, (), False, None)))


def test_slice_row_counts_and_flags():
    row = slice_row(cans(6, found=5))
    assert (row["days"], row["episodes"], row["cans"], row["found"]) == (6, 6, 60, 30)
    assert row["recall"] == approx(0.5) and row["descriptive"] is False
    assert row["icc_estimated"] is False and row["icc"] == DEFAULT_ICC  # the estimate (0: every episode alike) is low
    assert row["ci"][0] < 0.5 < row["ci"][1]
    assert (row["flavour_known"], row["flavour_right"]) == (30, 30)
    few = slice_row(cans(5, found=5))
    assert few["descriptive"] is True and few["icc_estimated"] is False and few["icc"] == 0.2
    wide, narrow = few["ci"], slice_row(cans(6, found=5))["ci"]
    assert wide[1] - wide[0] > narrow[1] - narrow[0]  # fewer cans at the same assumed ICC
    assert slice_row([])["recall"] is None and slice_row([])["ci"] is None


def test_hidden_cans_are_left_out_of_the_visible_numbers():
    seen = cans(1, per=4, found=2)
    hidden = [Can("c", "2026-12-01", 10, "seg-0", "dev", "hot160", "lower", "hidden", (), False, None)] * 2
    row = slice_row(seen + hidden)
    assert (row["cans"], row["visible_cans"], row["visible_found"]) == (6, 4, 2)
    unseen = slice_row(seen)  # no can carries a visible value
    assert unseen["visible_cans"] is None and unseen["visible_found"] is None


def test_table_puts_all_first_then_the_names_in_order():
    names = list(table(cans(2, tier="lower", tags=["b"]) + cans(2, tier="upper", tags=["a"])))
    assert names == ["all", "hours:midday", "tag:a", "tag:b", "tier:lower", "tier:upper"]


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


def test_an_interval_alone_does_not_make_a_verdict():
    row = compare(cans(6, found=[10, 10, 10, 10, 10, 4]), cans(6, found=5))["all"]  # differences 5, 5, 5, 5, 5, -1
    assert row["ci"][0] > 0 and row["p"] > 0.05 and row["verdict"] == "no difference shown"


def test_a_verdict_needs_the_days_to_agree():
    b = cans(12, found=5, per_day=2)
    split = compare(cans(12, found=[10] * 10 + [4, 4], per_day=2), b)["all"]  # five days +10 each, the sixth -2
    assert (split["days"], split["episodes"]) == (6, 12)
    assert split["ci"][0] > 0 and split["p"] < 0.05 and split["p_days"] >= 0.05
    assert split["verdict"] == "no difference shown"
    agree = compare(cans(12, found=10, per_day=2), b)["all"]
    assert agree["ci"][0] > 0 and agree["p"] < 0.05 and agree["p_days"] < 0.05 and agree["verdict"] == "a better"
    keys = ["days", "episodes", "cans", "diff", "ci", "p", "p_days", "gained", "lost", "descriptive", "verdict"]
    assert list(agree) == keys


def test_six_episodes_on_fewer_than_six_days_is_descriptive():
    assert slice_row(cans(6, per_day=2))["descriptive"] is True
    row = compare(cans(6, found=10, per_day=2), cans(6, found=5, per_day=2))["all"]
    assert row["descriptive"] is True and row["ci"] is None and row["verdict"] == "descriptive"


def test_the_icc_used_is_never_below_the_default():
    row = slice_row(cans(6, found=5))  # every episode finds the same share: the estimate is 0
    assert row["icc"] == DEFAULT_ICC and row["icc_estimated"] is False
    apart = slice_row(cans(6, found=[10, 0, 10, 0, 10, 0]))  # all or nothing in each episode: the estimate is 1
    assert apart["icc"] == 1.0 and apart["icc_estimated"] is True


def test_compare_on_no_cans_gives_no_rows():
    assert compare([], []) == {}


def test_fallback_cans_are_counted():
    fallback = [replace(c, episode="day-20261208-other") for c in cans(1, per=3)]
    row = slice_row(cans(2) + fallback)
    assert (row["cans"], row["fallback_cans"]) == (23, 3)
    assert list(row)[:4] == ["days", "episodes", "cans", "fallback_cans"]


def test_frame_numbers_count_inside_the_region_only():
    region = [0, 0, 100, 100]
    held = record("CAP-S01-20261204-100000", [unit(box=[10, 10, 20, 20])])
    empty = record("CAP-S01-20261204-100500", [])
    outside = record("CAP-S01-20261204-101000", [unit(point=[150, 150]), unit(box=[20, 20, 20, 20], sku="bbq150")])
    found = [12, 12, 10, 10, 0.9, "hot160"]  # centre (17, 17): takes the can
    inside = [60, 60, 10, 10, 0.8, "hot160"]  # centre (65, 65): extra, inside the region
    beyond = [150, 150, 9, 9, 0.7, "bbq150"]  # centre (154.5, 154.5): extra, outside the region
    boxes = {
        held["capture_id"]: [found, inside, beyond],
        empty["capture_id"]: [[150, 150, 10, 10, 0.9, "hot160"]],
        outside["capture_id"]: [],
    }
    in_cans, (in_held, in_empty, in_outside) = score([held, empty, outside], boxes, region)
    all_cans, (all_held, all_empty, all_outside) = score([held, empty, outside], boxes)
    assert (in_held["extra"], all_held["extra"]) == (1, 2)
    assert in_held["counts"] == {"hot160": [2, 1]}
    assert all_held["counts"] == {"bbq150": [1, 0], "hot160": [2, 1]}
    assert in_empty["empty"] is True and in_empty["named"] == all_empty["named"] == 1  # an empty frame: all of it
    assert in_outside["counts"] == {"bbq150": [0, 1]}  # the can known by a point at (150, 150) lies outside
    assert all_outside["counts"] == {"bbq150": [0, 1], "hot160": [0, 1]}
    assert in_cans == all_cans  # the cans never depend on the region


def test_a_frame_with_an_unknown_flavour_leaves_the_count_error():
    unknown = record("CAP-S01-20261204-100000", [unit(box=[0, 0, 40, 40], sku=None)])
    cans_, frames = score([unknown], {unknown["capture_id"]: [[10, 10, 10, 10, 0.9, "hot160"]]})
    assert cans_[0].found is True and frames[0]["unknown_flavour"] is True
    out = frames_summary(frames)
    assert (out["held_frames"], out["count_frames"], out["count_mae"], out["within_one"]) == (1, 0, {}, None)
    ignore = unit(box=[50, 0, 9, 9], sku=None, can=False, ignore=True)
    known = record("CAP-S01-20261204-100500", [unit(box=[0, 0, 40, 40]), ignore])
    assert score([known], {known["capture_id"]: []})[1][0]["unknown_flavour"] is False  # an ignore unit is no can


def frame(extra=0, named=0, counts=None, complete=True, empty=False, unknown_flavour=False, episode="e", day="d"):
    return {"capture_id": "c", "day": day, "hour": 10, "episode": episode, "set": "dev", "tags": (),
            "complete": complete, "empty": empty, "unknown_flavour": unknown_flavour, "extra": extra, "named": named,
            "counts": counts or {}}  # fmt: skip


def test_frames_summary():
    rows = [
        frame(extra=1, named=3, counts={"hot160": [3, 2], "bbq150": [0, 2]}),
        frame(extra=0, named=2, counts={"hot160": [2, 2]}, episode="e2"),
        frame(named=2, empty=True),
        frame(named=0, empty=True, episode="e3", day="d3"),
        frame(extra=9, named=9, complete=False),
    ]
    out = frames_summary(rows)
    assert list(out) == ["complete_frames", "held_frames", "held_episodes", "held_days", "extra_per_frame",
                         "empty_frames", "empty_episodes", "empty_days", "named_per_100_empty", "count_frames",
                         "count_mae", "within_one"]  # fmt: skip
    assert (out["complete_frames"], out["empty_frames"]) == (4, 2)
    assert (out["held_frames"], out["held_episodes"], out["held_days"]) == (2, 2, 1)
    assert (out["empty_episodes"], out["empty_days"], out["count_frames"]) == (2, 2, 2)
    assert out["extra_per_frame"] == approx(0.5)  # complete frames that hold cans
    assert out["named_per_100_empty"] == approx(100.0)
    assert out["count_mae"] == {"bbq150": approx(2.0), "hot160": approx(0.5)}
    assert out["within_one"] == approx(2 / 3)  # (frame, flavour) pairs with a count: |3-2|, |0-2|, |2-2|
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


def test_markdown_prints_none_as_a_dash_and_a_small_p_as_a_bound():
    assert "| < 0.001 | < 0.001 |" in markdown("a against b", compare(cans(12, found=10), cans(12, found=5)))
    assert "| - |" in markdown("few", compare(cans(5, found=10), cans(5, found=5)))  # no interval: descriptive


def _bench(tmp_path, records, **header):
    path = tmp_path / "bench.json"
    path.write_text(json.dumps({"version": 1, "camera": "CAM-S01-A", **header, "records": records}), encoding="utf-8")
    return path


def _preds(tmp_path, records, found):
    """One prediction file per name in `found` (name -> whether its one box per frame lies on the can)."""
    paths = []
    for name, hit in found.items():
        rows = [[10, 10, 10, 10, 0.9, "hot160"]] if hit else []
        p = tmp_path / f"{name}.json"
        boxes = {r["capture_id"]: rows for r in records}
        p.write_text(json.dumps({"name": name, "seed": 1, "release": "rel", "boxes": boxes}), encoding="utf-8")
        paths.append(str(p))
    return paths


def test_commands_write_json_and_markdown(tmp_path):
    records = [record("CAP-S01-20261204-100000", [unit(box=[0, 0, 40, 40])])]
    bench = _bench(tmp_path, records)
    preds = _preds(tmp_path, records, {"a": True, "b": False})
    out = tmp_path / "out"
    assert main(["table", "--bench", str(bench), "--pred", preds[0], "--out", str(out)]) == 0
    assert json.loads((out / "table-a.json").read_text(encoding="utf-8"))["slices"]["all"]["found"] == 1
    assert (out / "table-a.md").read_text(encoding="utf-8").rstrip().endswith("region: whole frame")
    assert main(["compare", "--bench", str(bench), "--a", preds[0], "--b", preds[1], "--out", str(out)]) == 0
    compared = json.loads((out / "compare-a-b.json").read_text(encoding="utf-8"))
    assert list(compared) == ["bench", "a", "b", "slices"] and compared["slices"]["all"]["gained"] == 1
    assert (compared["a"]["name"], compared["b"]["name"], compared["bench"]["records"]) == ("a", "b", 1)
    assert main(["seeds", "--bench", str(bench), "--pred", *preds, "--out", str(out)]) == 0
    seeds = json.loads((out / "seeds.json").read_text(encoding="utf-8"))
    assert list(seeds) == ["bench", "preds", "slices"] and seeds["slices"]["all"]["runs"] == 2
    assert [p["name"] for p in seeds["preds"]] == ["a", "b"]


def test_tables_score_one_set(tmp_path):
    dev = record("CAP-S01-20261204-100000", [unit(box=[0, 0, 40, 40], tier="lower")], episode="e1")
    sealed = record("CAP-S01-20261203-100000", [unit(box=[0, 0, 40, 40], tier="upper")], "sealed", "e2")
    bench = _bench(tmp_path, [dev, sealed], region=[0, 0, 100, 100], sealed_days=["2026-12-03"], train_days=[])
    preds = _preds(tmp_path, [dev, sealed], {"a": True, "b": False})
    out = tmp_path / "out"
    assert main(["table", "--bench", str(bench), "--pred", preds[0], "--out", str(out)]) == 0
    data = json.loads((out / "table-a.json").read_text(encoding="utf-8"))
    assert list(data) == ["name", "seed", "bench", "pred", "region", "slices", "frames"]
    assert data["slices"]["all"]["cans"] == 1 and "tier:lower" in data["slices"] and "tier:upper" not in data["slices"]
    assert data["bench"] == {"sha256": hashlib.sha256(bench.read_bytes()).hexdigest(), "records": 1, "set": "dev"}
    assert data["pred"] == {
        "name": "a",
        "seed": 1,
        "release": "rel",
        "weights_sha256": None,
        "bench_sha256": None,
        "frames_sha256": None,
    }
    assert data["region"] == [0, 0, 100, 100] and data["frames"]["complete_frames"] == 1
    text = (out / "table-a.md").read_text(encoding="utf-8")
    assert "\n### frames\n" in text and text.rstrip().endswith("region: 0,0,100,100")

    assert main(["table", "--bench", str(bench), "--pred", preds[0], "--out", str(out), "--sealed"]) == 0
    data = json.loads((out / "table-a-sealed.json").read_text(encoding="utf-8"))
    assert data["slices"]["all"]["cans"] == 1 and "tier:upper" in data["slices"] and "tier:lower" not in data["slices"]
    assert data["bench"]["set"] == "sealed" and (out / "table-a-sealed.md").is_file()
    pair = ["--a", preds[0], "--b", preds[1]]
    assert main(["compare", "--bench", str(bench), *pair, "--out", str(out), "--sealed"]) == 0
    assert (out / "compare-a-b-sealed.json").is_file() and (out / "compare-a-b-sealed.md").is_file()
    assert main(["seeds", "--bench", str(bench), "--pred", *preds, "--out", str(out), "--sealed"]) == 0
    assert json.loads((out / "seeds-sealed.json").read_text(encoding="utf-8"))["bench"]["set"] == "sealed"


def _stamped(tmp_path, records, name, **keys):
    """A prediction file of `name` that finds the can of every record, carrying `keys` (frames_sha256, ...)."""
    path = tmp_path / f"{name}.json"
    boxes = {r["capture_id"]: [[10, 10, 10, 10, 0.9, "hot160"]] for r in records}
    path.write_text(json.dumps({"name": name, "seed": 1, "release": "rel", **keys, "boxes": boxes}), encoding="utf-8")
    return str(path)


def _three_commands(bench, good, other, out):
    """The three commands, each with the prediction file `other` among its inputs."""
    return [
        ["table", "--bench", str(bench), "--pred", other, "--out", str(out)],
        ["compare", "--bench", str(bench), "--a", good, "--b", other, "--out", str(out)],
        ["seeds", "--bench", str(bench), "--pred", good, other, "--out", str(out)],
    ]


def test_a_prediction_made_on_other_frames_is_refused(tmp_path, capsys):
    records = [record("CAP-S01-20261204-100000", [unit(box=[0, 0, 40, 40])])]
    bench = _bench(tmp_path, records)
    good = _stamped(tmp_path, records, "good", frames_sha256=frames_fingerprint(records))
    other = _stamped(tmp_path, records, "other", frames_sha256=frames_fingerprint([{**records[0], "sha256": "ab"}]))
    out = tmp_path / "out"
    capsys.readouterr()
    for argv in _three_commands(bench, good, other, out):
        assert main(argv) == 1
        assert (
            "other: made on other frames than this benchmark file; run bench_predict again" in capsys.readouterr().out
        )
        assert not out.exists()
    both = _stamped(tmp_path, records, "both", frames_sha256="0" * 64)
    assert main(["compare", "--bench", str(bench), "--a", both, "--b", other, "--out", str(out)]) == 1
    printed = capsys.readouterr().out
    assert "both: made on other frames" in printed and "other: made on other frames" in printed
    assert not out.exists()


def test_a_label_change_keeps_a_prediction_valid(tmp_path):
    records = [record("CAP-S01-20261204-100000", [unit(box=[0, 0, 40, 40])])]
    bench = _bench(tmp_path, records)
    pred = _stamped(tmp_path, records, "a", frames_sha256=frames_fingerprint(records))
    out = tmp_path / "out"
    assert main(["table", "--bench", str(bench), "--pred", pred, "--out", str(out)]) == 0
    records[0].update(units=[unit(box=[0, 0, 40, 40], tier="lower")], complete=False, tags=["moved"])
    _bench(tmp_path, records)
    assert main(["table", "--bench", str(bench), "--pred", pred, "--out", str(out)]) == 0


def test_an_older_prediction_falls_back_to_the_bench_file_hash(tmp_path, capsys):
    records = [record("CAP-S01-20261204-100000", [unit(box=[0, 0, 40, 40])])]
    bench = _bench(tmp_path, records)
    sha = hashlib.sha256(bench.read_bytes()).hexdigest()
    out = tmp_path / "out"
    matching = _stamped(tmp_path, records, "m", bench_sha256=sha)
    assert main(["table", "--bench", str(bench), "--pred", matching, "--out", str(out)]) == 0
    neither = _stamped(tmp_path, records, "n")
    assert main(["table", "--bench", str(bench), "--pred", neither, "--out", str(out)]) == 0
    other = _stamped(tmp_path, records, "o", bench_sha256="0" * 64)
    capsys.readouterr()
    assert main(["table", "--bench", str(bench), "--pred", other, "--out", str(tmp_path / "out2")]) == 1
    assert "o: made on other frames than this benchmark file" in capsys.readouterr().out
    assert not (tmp_path / "out2").exists()
    both = _stamped(tmp_path, records, "b", bench_sha256="0" * 64, frames_sha256=frames_fingerprint(records))
    assert main(["table", "--bench", str(bench), "--pred", both, "--out", str(out)]) == 0  # frames_sha256 wins


def _exposed(tmp_path, pred_days, header_days):
    """The exposure slices of a table over two days' frames, each tagged not-train-day when the file was made."""
    records = [record(f"CAP-S01-202612{d}-100000", [unit(box=[0, 0, 40, 40])], episode=f"e{d}") for d in ("04", "05")]
    for r in records:
        r["tags"] = ["shadow", "not-train-day"]
    bench = _bench(tmp_path, records, train_days=header_days)
    keys = {} if pred_days is None else {"train_days": pred_days}
    pred = _stamped(tmp_path, records, "m", **keys)
    assert main(["table", "--bench", str(bench), "--pred", pred, "--out", str(tmp_path)]) == 0
    return json.loads((tmp_path / "table-m.json").read_text(encoding="utf-8"))


def test_a_model_s_own_train_days_are_no_longer_unseen_days(tmp_path):
    data = _exposed(tmp_path, ["2026-12-05"], ["2026-12-01"])
    assert data["slices"]["tag:train-day"]["cans"] == 1 and data["slices"]["tag:not-train-day"]["cans"] == 1
    assert data["slices"]["tag:shadow"]["cans"] == 2 and data["train_days"] == ["2026-12-01", "2026-12-05"]


def test_the_header_days_stay_in_the_union(tmp_path):
    data = _exposed(tmp_path, ["2026-12-05"], ["2026-12-04"])
    assert "tag:not-train-day" not in data["slices"] and data["slices"]["tag:train-day"]["cans"] == 2


def test_without_train_days_in_the_prediction_the_tags_and_the_file_stay_as_they_were(tmp_path):
    data = _exposed(tmp_path, None, ["2026-12-04"])
    assert data["slices"]["tag:not-train-day"]["cans"] == 2 and "train_days" not in data


def test_compare_takes_the_days_of_both_models(tmp_path):
    records = [record(f"CAP-S01-202612{d}-100000", [unit(box=[0, 0, 40, 40])], episode=f"e{d}") for d in ("04", "05")]
    bench = _bench(tmp_path, records)
    a = _stamped(tmp_path, records, "a", train_days=["2026-12-04"])
    b = _stamped(tmp_path, records, "b")
    assert main(["compare", "--bench", str(bench), "--a", a, "--b", b, "--out", str(tmp_path)]) == 0
    data = json.loads((tmp_path / "compare-a-b.json").read_text(encoding="utf-8"))
    assert data["train_days"] == ["2026-12-04"] and set(data["slices"]) >= {"tag:train-day", "tag:not-train-day"}
