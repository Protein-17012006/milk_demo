"""The colour gallery of human-labelled Slide crops (training/store_view/slide_gallery.py)."""

import json

import cv2
import numpy as np
import pytest

from training.store_view.clean_labels import LabelRow, gallery_rows, label_rows, save_rows
from training.store_view.slide_gallery import (
    FAR_PERCENTILE,
    MIN_FAR_CROPS,
    MIN_IMAGES,
    NAMED_SHARE,
    Gallery,
    GalleryVote,
    build,
    colour,
    crop_day,
    far_threshold,
    is_far,
    main,
    mean_colour,
    named,
    nearness,
    read,
    short_of,
    trn_rows,
)

RNG = np.random.default_rng(7)
SLIDE = frozenset({"original145", "sourcream150", "cheese145", "hot160"})


def unit(v):
    return v / np.linalg.norm(v)


def axis(i):
    v = np.zeros(144)
    v[i] = 1.0
    return v


def near(v, n, spread=0.05):
    return np.stack([unit(v + RNG.normal(0, spread, 144) * (v == 0)) for _ in range(n)])


def gallery(groups, none_threshold=None):
    feats = np.concatenate([f for f, _ in groups])
    labels = np.concatenate([[lab] * len(f) for f, lab in groups])
    return Gallery(feats, labels, np.array([f"C{i}" for i in range(len(labels))]), "2026-11-25", none_threshold)


def test_colour_is_a_unit_144_vector_and_ignores_overall_brightness():
    crop = RNG.integers(30, 220, size=(160, 70, 3)).astype(np.uint8)
    a, b = colour(crop), colour((crop * 0.6).astype(np.uint8))
    assert a.shape == (144,) and abs(np.linalg.norm(a) - 1) < 1e-6
    assert float(a @ b) > 0.98


def test_read_names_the_flavour_with_most_weight():
    g = gallery([(near(axis(0), 25), "cheese145"), (near(axis(50), 25), "original145")])
    vote = read(g, axis(0))
    assert vote.sku == "cheese145" and vote.votes >= 3 and vote.share >= 0.6 and not vote.none_hit


def test_read_never_votes_for_a_flavour_with_fewer_than_20_images():
    hot = near(axis(0), 12, spread=0.01)
    far = near(unit(axis(0) * 0.5 + axis(9)), 30)
    g = gallery([(hot, "hot160"), (far, "original145")])
    assert MIN_IMAGES == 20
    assert read(g, axis(0)).sku is None


def test_read_is_unsure_below_60_percent_weight():
    q = unit(axis(0) + axis(1))
    a = np.stack([unit(axis(0) + axis(1) + 0.001 * axis(2 + i)) for i in range(5)])
    b = np.stack([unit(axis(0) + axis(1) + 0.001 * axis(20 + i)) for i in range(5)])
    g = gallery(
        [(a, "cheese145"), (b, "original145"), (near(axis(60), 25), "cheese145"), (near(axis(90), 25), "original145")]
    )
    assert read(g, q).sku is None


def test_none_hit_only_when_the_gallery_has_a_none_threshold():
    none = np.stack([unit(axis(0) + 0.33 * axis(1))])  # cosine 0.95 with axis(0)
    rest = near(axis(70), 25)
    assert not read(gallery([(none, "none"), (rest, "cheese145")]), axis(0)).none_hit
    assert read(gallery([(none, "none"), (rest, "cheese145")], none_threshold=0.9), axis(0)).none_hit


def audit(aid, status, boxes, verdicts, cid="C2", ts="2026-11-24T12:00:13+07:00"):
    return {
        "audit_id": aid,
        "status": status,
        "capture_id": cid,
        "capture_timestamp": ts,
        "ai_boxes_json": json.dumps(boxes),
        "verdicts_json": json.dumps(verdicts),
    }


def test_trn_rows_follow_the_verdicts():
    boxes = [{"box_id": i, "sku_id": "original145", "conf": 0.9, "box": [10 * i, 0, 8, 8]} for i in range(1, 5)]
    verdicts = [
        {"box_id": 1, "verdict": "correct"},
        {"box_id": 2, "verdict": "wrong_sku", "true_sku_id": "hot160"},
        {"box_id": 3, "verdict": "not_product"},
        {"box_id": 4, "verdict": "out_of_scope"},
    ]
    rows = trn_rows(
        [
            audit("TRN-CAM-S01-A-20261124-12", "done", boxes, verdicts),
            audit("TRN-CAM-S01-A-20261124-13", "pending", boxes, []),
            audit("AUD-CAM-S01-A-20261124-12", "done", boxes, verdicts),
        ]
    )
    assert rows == [
        ("C2", [10, 0, 8, 8], "original145"),
        ("C2", [20, 0, 8, 8], "hot160"),
        ("C2", [30, 0, 8, 8], "none"),
    ]


def test_trn_rows_read_done_review_audits_as_people_labels():
    boxes = [
        {"box_id": 1, "track_id": "s-t0", "sku_id": "cheese145", "conf": 1.0, "box": [10, 0, 8, 8]},
        {"box_id": 2, "track_id": "s-t1", "sku_id": None, "conf": 0.0, "box": [20, 0, 8, 8], "needs_flavour": True},
    ]
    verdicts = [{"box_id": 1, "verdict": "correct"}, {"box_id": 2, "verdict": "wrong_sku", "true_sku_id": "hot160"}]
    rows = trn_rows([audit("REV-CAM-S01-A-seg-0090", "done", boxes, verdicts)])
    assert rows == [("C2", [10, 0, 8, 8], "cheese145"), ("C2", [20, 0, 8, 8], "hot160")]


def frame(folder, day, cid):
    (folder / day).mkdir(parents=True, exist_ok=True)
    img = RNG.integers(30, 220, size=(120, 200, 3)).astype(np.uint8)
    cv2.imwrite(str(folder / day / f"{cid}.jpg"), img)


def test_build_skips_scoring_frames_and_holdout_trn_when_asked(tmp_path):
    frames = tmp_path / "frames"
    frame(frames, "2026-11-24", "C1")
    frame(frames, "2026-11-24", "C2")
    frame(frames, "2026-11-25", "C3")
    rows = [
        {"capture_id": "C1", "audit_ids": ["AUD-CAM-S01-A-20261124-11", "TRN-CAM-S01-A-20261124-11"]},
        {"capture_id": "C2", "audit_ids": ["TRN-CAM-S01-A-20261124-12"]},
        {"capture_id": "C3", "audit_ids": ["TRN-CAM-S01-A-20261125-08"]},
    ]
    (frames / "manifest.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))
    box = [20, 20, 30, 60]
    clean = [
        ("C1", box, "cheese145", "2026-11-24T11:00:00+07:00"),
        ("C2", box, "cheese145", "2026-11-24T12:00:00+07:00"),
        ("C3", box, "cheese145", "2026-11-25T08:00:00+07:00"),
    ]
    g = build({}, [], frames, clean, exclude_holdout=True)
    assert sorted(set(g.sources.tolist())) == ["C2"]
    assert sorted(set(build({}, [], frames, clean, exclude_holdout=False).sources.tolist())) == ["C2", "C3"]


def test_build_leaves_out_a_held_out_capture_whose_row_lost_its_timestamp(tmp_path):
    """R56 (T5-c): without capture_timestamp the time in the capture id decides; with neither the row stays out."""
    frames = tmp_path / "frames"
    held, kept = "CAP-S01-20261125-101500", "CAP-S01-20261124-101500"
    frame(frames, "2026-11-25", held)
    frame(frames, "2026-11-24", kept)
    frame(frames, "2026-11-24", "C9")
    rows = [{"capture_id": cid, "audit_ids": ["TRN-X"]} for cid in (held, kept, "C9")]
    (frames / "manifest.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))
    clean = [(cid, [20, 20, 30, 60], "cheese145", "") for cid in (held, kept, "C9")]
    assert sorted(set(build({}, [], frames, clean, exclude_holdout=True).sources.tolist())) == [kept]


def test_the_gallery_takes_only_the_rows_it_is_given(tmp_path):
    # the rows are the clean labels (clean_labels.gallery_rows): Not our SKU is a "none" crop, a scoring audit (AUD)
    # gives no row, and a row on a frame that is also a scoring frame (C1) never enters
    frames = tmp_path / "frames"
    frame(frames, "2026-11-24", "C1")
    frame(frames, "2026-11-24", "C2")
    rows = [
        {"capture_id": "C1", "audit_ids": ["AUD-CAM-S01-A-20261124-11", "TRN-CAM-S01-A-20261124-11"]},
        {"capture_id": "C2", "audit_ids": ["TRN-CAM-S01-A-20261124-12"]},
    ]
    (frames / "manifest.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))
    box = [{"box_id": 1, "sku_id": "cheese145", "conf": 0.9, "box": [20, 20, 30, 60]}]
    blind_right = [{"box_id": 1, "verdict": "correct", "blind": True}]
    audits = [
        audit("AUD-CAM-S01-A-20261124-11", "done", box, blind_right, cid="C1"),
        audit("TRN-CAM-S01-A-20261124-11", "done", box, blind_right, cid="C1"),
        audit("TRN-CAM-S01-A-20261124-12", "done", box, [{"box_id": 1, "verdict": "not_product"}], cid="C2"),
    ]
    g = build({}, [], frames, gallery_rows(label_rows(audits, SLIDE)), exclude_holdout=True)
    assert g.labels.tolist() == ["none"] and g.sources.tolist() == ["C2"]


def test_build_command_reads_the_clean_labels_file(tmp_path):
    frames = tmp_path / "frames"
    frame(frames, "2026-11-24", "C2")
    (frames / "manifest.jsonl").write_text(json.dumps({"capture_id": "C2", "audit_ids": ["TRN-X"]}) + "\n")
    ts = "2026-11-24T12:00:00+07:00"
    save_rows(
        tmp_path / "rows.json",
        [
            LabelRow("TRN-CAM-S01-A-20261124-12", "C2", ts, "ann@x", ts, (20, 20, 30, 60), "flavour", "cheese145"),
            LabelRow("TRN-CAM-S01-A-20261124-12", "C2", ts, "ann@x", ts, (60, 20, 30, 60), "mask", None),
        ],
    )
    (tmp_path / "truth.json").write_text("{}")
    (tmp_path / "segments.json").write_text("[]")
    main(
        [
            "build",
            "--truth",
            str(tmp_path / "truth.json"),
            "--segments",
            str(tmp_path / "segments.json"),
            "--frames",
            str(frames),
            "--rows",
            str(tmp_path / "rows.json"),
            "--exclude-holdout",
            "--out",
            str(tmp_path / "g.npz"),
        ]
    )
    assert Gallery.load(tmp_path / "g.npz").labels.tolist() == ["cheese145"]  # a mask row only marks a can


def test_save_and_load_round_trip(tmp_path):
    g = gallery([(near(axis(0), 3), "cheese145")], none_threshold=0.91)
    g.save(tmp_path / "g.npz")
    back = Gallery.load(tmp_path / "g.npz")
    assert np.allclose(back.features, g.features) and back.labels.tolist() == g.labels.tolist()
    assert back.sources.tolist() == g.sources.tolist() and back.built_at == "2026-11-25" and back.none_threshold == 0.91
    assert back.counts() == {"cheese145": 3}


def test_twenty_crops_of_one_can_are_not_twenty_cans():
    # a truth box is cut from up to 30 frames: those crops are one can, and MIN_IMAGES counts cans
    hot = near(axis(0), 25, spread=0.01)
    rest = near(axis(40), 30)
    feats = np.concatenate([hot, rest])
    labels = np.array(["hot160"] * 25 + ["original145"] * 30)
    objects = np.array(["truth:K1#3"] * 25 + [f"trn:C{i}@1,1" for i in range(30)])
    g = Gallery(feats, labels, np.array(["K1"] * 55), "x", None, objects)
    assert g.counts() == {"hot160": 1, "original145": 30}
    assert read(g, axis(0)).sku is None


def test_build_names_each_can_once(tmp_path):
    # one truth box cut from three look-alike frames of its segment is one can
    frames = tmp_path / "frames"
    (frames / "2026-11-24").mkdir(parents=True)
    img = RNG.integers(30, 220, size=(120, 200, 3)).astype(np.uint8)
    for cid in ("K", "M1", "M2"):
        cv2.imwrite(str(frames / "2026-11-24" / f"{cid}.jpg"), img)
    rows = [{"capture_id": c, "audit_ids": []} for c in ("K", "M1", "M2")]
    (frames / "manifest.jsonl").write_text("".join(json.dumps(r) + chr(10) for r in rows))
    truth = {"K": [{"box": [20, 20, 30, 60], "sku": "cheese145", "kind": "face"}]}
    segments = [{"id": "s", "kind": "day", "split": "train", "keyframe": "K", "members": ["K", "M1", "M2"]}]
    g = build(truth, segments, frames, [], exclude_holdout=True)
    assert len(g.labels) == 3 and g.counts() == {"cheese145": 1}


def test_mean_colour_is_a_unit_vector_and_none_for_nothing():
    m = mean_colour([axis(0), axis(0), axis(1)])
    assert abs(float(np.linalg.norm(m)) - 1.0) < 1e-6
    assert float(m @ axis(0)) > float(m @ axis(1)) > 0
    assert mean_colour([]) is None


def test_short_of_lists_only_labels_below_their_minimum():
    counts = {"cheese145": 30, "bbq150": 7}
    assert short_of(counts, {"bbq150": 20, "cheese145": 20, "hot160": 5}) == {"bbq150": (7, 20), "hot160": (0, 5)}
    assert short_of(counts, {}) == {}


def _saved_bbq_gallery(tmp_path, cans):
    feats = near(axis(0), cans)
    objects = np.array([f"truth:K{i}#1" for i in range(cans)])
    path = tmp_path / "g.npz"
    Gallery(feats, np.array(["bbq150"] * cans), np.array(["K"] * cans), "x", None, objects, 0.5).save(path)
    return path


def test_check_exits_5_and_says_how_many_are_missing(tmp_path, capsys):
    path = _saved_bbq_gallery(tmp_path, 7)
    with pytest.raises(SystemExit) as stop:
        main(["check", "--gallery", str(path), "--min", "bbq150=20"])
    assert stop.value.code == 5
    assert "gallery has 7 bbq150 cans, needs 20" in capsys.readouterr().out


def test_check_passes_without_a_minimum(tmp_path):
    path = _saved_bbq_gallery(tmp_path, 7)
    main(["check", "--gallery", str(path)])  # returns, no exit
    main(["check", "--gallery", str(path), "--min", "bbq150=7"])


def cap(day, n):
    return f"CAP-S01-{day}-120000-{n}"


def test_crop_day_reads_the_capture_id():
    assert crop_day("CAP-S01-20261124-120000-2") == "2026-11-24" and crop_day("S") == ""


def test_nearness_is_the_mean_similarity_of_the_ten_nearest_crops_none_included():
    g = gallery([(np.stack([axis(0)] * 5), "none"), (np.stack([axis(50)] * 25), "cheese145")])
    assert nearness(g, axis(0)) == pytest.approx(0.5)  # 5 crops at 1.0, 5 at 0.0
    assert nearness(g, axis(50)) == pytest.approx(1.0)


def test_nearness_takes_all_crops_of_a_small_gallery_and_is_zero_for_an_empty_one():
    small = gallery([(np.stack([axis(0)] * 2), "cheese145")])
    assert nearness(small, axis(0)) == pytest.approx(1.0)
    empty = Gallery(np.zeros((0, 144)), np.array([], dtype=str), np.array([], dtype=str), "x")
    assert nearness(empty, axis(0)) == 0.0


def test_named_needs_a_sure_read_with_at_least_80_percent():
    assert NAMED_SHARE == 0.8
    assert named(GalleryVote("cheese145", 0.8, 8, False)) == "cheese145"
    assert named(GalleryVote("cheese145", 0.79, 8, False)) is None
    assert named(GalleryVote(None, 0.95, 9, False)) is None


def reference_threshold(feats, labels, sources):
    """The spec's words, crop by crop."""
    days, out = [crop_day(s) for s in sources], []
    for i, label in enumerate(labels):
        sims = sorted((float(feats[i] @ feats[j]) for j in range(len(feats)) if days[j] != days[i]), reverse=True)
        if label != "none" and len(sims) >= 10:
            out.append(np.mean(sims[:10]))
    return float(np.percentile(out, 5))


def test_far_threshold_is_the_5th_percentile_against_crops_of_other_days():
    groups = [
        (near(axis(a), 30, spread=0.3), label, day)
        for a, label in ((0, "cheese145"), (50, "original145"), (90, "none"))
        for day in ("20261124", "20261126")
    ]
    feats = np.concatenate([f for f, _, _ in groups])
    labels = np.array([lab for f, lab, _ in groups for _ in f])
    sources = np.array([cap(d, n) for k, (f, _, d) in enumerate(groups) for n in range(k * 100, k * 100 + len(f))])
    assert FAR_PERCENTILE == 5
    assert far_threshold(feats, labels, sources) == pytest.approx(reference_threshold(feats, labels, sources), abs=1e-4)


def test_far_threshold_is_none_for_a_gallery_of_one_day():
    assert MIN_FAR_CROPS == 100
    one_day = np.array([cap("20261124", n) for n in range(150)])
    assert far_threshold(near(axis(0), 150), np.array(["cheese145"] * 150), one_day) is None
    two_days = np.array([cap("20261124", n) for n in range(30)] + [cap("20261126", n) for n in range(30)])
    assert far_threshold(near(axis(0), 60), np.array(["cheese145"] * 60), two_days) is None


def test_is_far_compares_the_nearness_with_the_gallerys_threshold():
    g = gallery([(near(axis(0), 30), "cheese145")])
    assert not is_far(g, axis(70))  # no threshold: nothing is far
    g.far_threshold = 0.5  # near() crops sit at about 0.85 from their axis
    assert is_far(g, axis(70)) and not is_far(g, axis(0)) and not is_far(g, None)


def test_save_and_load_keep_the_far_threshold(tmp_path):
    g = gallery([(near(axis(0), 3), "cheese145")])
    g.far_threshold = 0.71
    g.save(tmp_path / "g.npz")
    assert Gallery.load(tmp_path / "g.npz").far_threshold == pytest.approx(0.71)
    g.far_threshold = None
    g.save(tmp_path / "none.npz")
    assert Gallery.load(tmp_path / "none.npz").far_threshold is None
    # a file saved before the field existed has no such key
    np.savez(
        tmp_path / "old.npz",
        features=g.features,
        labels=g.labels.astype(str),
        sources=g.sources.astype(str),
        built_at=np.array("x"),
        none_threshold=np.array(np.nan),
    )
    assert Gallery.load(tmp_path / "old.npz").far_threshold is None


def test_build_stores_its_far_threshold(tmp_path):
    frames = tmp_path / "frames"
    (frames / "2026-11-24").mkdir(parents=True)
    img = RNG.integers(30, 220, size=(120, 200, 3)).astype(np.uint8)
    for cid in ("K", "M1", "M2"):
        cv2.imwrite(str(frames / "2026-11-24" / f"{cid}.jpg"), img)
    rows = [{"capture_id": c, "audit_ids": []} for c in ("K", "M1", "M2")]
    (frames / "manifest.jsonl").write_text("".join(json.dumps(r) + chr(10) for r in rows))
    truth = {"K": [{"box": [20, 20, 30, 60], "sku": "cheese145", "kind": "face"}]}
    segments = [{"id": "s", "kind": "day", "split": "train", "keyframe": "K", "members": ["K", "M1", "M2"]}]
    g = build(truth, segments, frames, [], exclude_holdout=True)
    assert g.far_threshold == far_threshold(g.features, g.labels, g.sources)
    assert g.far_threshold is None  # three crops, none of them with ten crops of another day


def test_without_day_leaves_out_that_days_crops():
    feats = near(axis(0), 6)
    sources = np.array([cap("20261124", n) for n in range(4)] + [cap("20261126", n) for n in range(2)])
    labels = np.array(["cheese145"] * 6)
    objects = np.array([f"o{n}" for n in range(6)])
    g = Gallery(feats, labels, sources, "x", None, objects, 0.7)
    out = g.without_day("2026-11-24")
    assert out.sources.tolist() == [cap("20261126", n) for n in range(2)]
    assert out.objects.tolist() == ["o4", "o5"] and np.allclose(out.features, feats[4:])
    assert out.far_threshold == 0.7 and out.labels.tolist() == ["cheese145"] * 2
    assert len(g.without_day("2026-12-01").labels) == 6  # a day with no crops leaves it whole


def test_check_exits_5_without_a_far_threshold(tmp_path, capsys):
    path = _saved_bbq_gallery(tmp_path, 7)
    g = Gallery.load(path)
    g.far_threshold = None
    g.save(path)
    with pytest.raises(SystemExit) as stop:
        main(["check", "--gallery", str(path)])
    assert stop.value.code == 5
    assert (
        "gallery has no far threshold: 0 flavour crops with 10 crops of other days (needs 100)"
        in capsys.readouterr().out
    )
