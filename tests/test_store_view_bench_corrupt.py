import hashlib
import json

import cv2
import numpy as np
import pytest

from training.store_view import bench_corrupt
from training.store_view.bench_corrupt import FAMILIES, HELD_OUT, LEVELS, corrupt, corrupted_records
from training.store_view.bench_manifest import validate
from training.store_view.bench_predict import locate

RNG = np.random.default_rng(5)
IMAGE = RNG.integers(40, 200, size=(60, 80, 3), dtype=np.uint8)
UNIT = dict(box=[1, 2, 3, 4], point=None, sku="x", can=True, ignore=False, tier=None, visible=None, tags=[])


def test_every_family_and_level_keeps_shape_and_type():
    assert set(LEVELS) == set(FAMILIES) and set(HELD_OUT) <= set(FAMILIES)
    for family in FAMILIES:
        for level in (1, 2, 3):
            out = corrupt(IMAGE, family, level)
            assert out.shape == IMAGE.shape and out.dtype == np.uint8
            assert not np.array_equal(out, IMAGE)


def test_gamma_darkens_more_with_each_level():
    means = [corrupt(IMAGE, "gamma_dark", level).mean() for level in (1, 2, 3)]
    assert IMAGE.mean() > means[0] > means[1] > means[2]
    assert corrupt(np.full((2, 2, 3), 255, np.uint8), "gamma_dark", 3).min() == 255  # white stays white


def test_low_contrast_keeps_the_mean_and_shrinks_the_spread():
    out = corrupt(IMAGE, "low_contrast", 2)
    assert abs(out.mean() - IMAGE.mean()) < 1.0 and out.std() < 0.6 * IMAGE.std()


def test_warm_and_cool_move_red_and_blue_apart():
    warm, cool = corrupt(IMAGE, "warm", 2), corrupt(IMAGE, "cool", 2)
    assert warm[..., 2].mean() > IMAGE[..., 2].mean() and warm[..., 0].mean() < IMAGE[..., 0].mean()  # BGR
    assert cool[..., 2].mean() < IMAGE[..., 2].mean() and cool[..., 0].mean() > IMAGE[..., 0].mean()
    assert np.array_equal(warm[..., 1], IMAGE[..., 1])  # green is not touched


def test_noise_follows_the_seed():
    assert np.array_equal(corrupt(IMAGE, "noise", 2, seed=1), corrupt(IMAGE, "noise", 2, seed=1))
    assert not np.array_equal(corrupt(IMAGE, "noise", 2, seed=1), corrupt(IMAGE, "noise", 2, seed=2))


def test_shadow_darkens_below_the_line_only():
    flat = np.full((100, 100, 3), 200, np.uint8)
    out = corrupt(flat, "shadow", 1)
    assert out[99, 0, 0] == 100 and out[0, 99, 0] == 200  # below the line x 0.5; above it untouched


def test_shadow_edge_follows_the_region():
    flat = np.full((200, 200, 3), 200, np.uint8)
    out = corrupt(flat, "shadow", 1, region=(100, 100, 200, 200))
    assert out[110, 110, 0] == 200 and out[150, 110, 0] == 100  # edge at y 138 for x 110
    assert out[90, 0, 0] == 200 and out[120, 0, 0] == 100  # the same line goes on left of the region: y 105 at x 0


def test_region_changes_only_the_shadow():
    for family in FAMILIES:
        if family != "shadow":
            assert np.array_equal(corrupt(IMAGE, family, 2, 7, region=(1, 1, 5, 5)), corrupt(IMAGE, family, 2, 7))


def test_unknown_family_or_level_is_an_error():
    with pytest.raises(ValueError):
        corrupt(IMAGE, "fog", 1)
    for level in (0, 4):
        with pytest.raises(ValueError):
            corrupt(IMAGE, "blur", level)


def _rec(cid, complete=True, which="dev", file=None):
    return {
        "capture_id": cid,
        "day": "2026-12-04",
        "hour": 10,
        "episode": "e",
        "set": which,
        "source": "t",
        "complete": complete,
        "tags": ["g"],
        "file": file or f"{cid}.jpg",
        "sha256": "ab",
        "units": [{"sku": "x"}],
    }


def test_corrupted_records_copy_complete_dev_frames_only():
    out = corrupted_records([_rec("CAP-1"), _rec("CAP-2", complete=False), _rec("CAP-3", which="sealed")])
    assert len(out) == len(FAMILIES) * 3
    first = out[0]
    assert first["capture_id"] == "CAP-1~gamma_dark-1" and first["file"] == "gamma_dark-1/CAP-1.jpg"
    assert first["sha256"] is None and first["tags"] == ["g", "corrupt:gamma_dark-1"]
    assert (first["episode"], first["day"], first["units"]) == ("e", "2026-12-04", [{"sku": "x"}])


def _source(tmp_path, sha256=None, image=IMAGE, **header):
    """A bench file of one frame CAP-1 on disk; its record's sha256 is the file's unless one is given."""
    frames = tmp_path / "frames"
    (frames / "2026-12-04").mkdir(parents=True)
    cv2.imwrite(str(frames / "2026-12-04" / "CAP-1.jpg"), image)
    sha256 = sha256 or hashlib.sha256((frames / "2026-12-04" / "CAP-1.jpg").read_bytes()).hexdigest()
    record = {**_rec("CAP-1"), "file": None, "sha256": sha256, "units": [UNIT]}
    bench = tmp_path / "bench.json"
    bench.write_text(json.dumps({"version": 1, "camera": "C", **header, "records": [record]}), encoding="utf-8")
    return bench, frames


def test_main_writes_locatable_hashed_copies_in_a_valid_bench(tmp_path):
    header = {"region": [10, 10, 70, 50], "sealed_days": ["2026-12-03"], "train_days": ["2026-12-01"]}
    bench, frames = _source(tmp_path, **header)
    out = tmp_path / "out"
    assert bench_corrupt.main(["--bench", str(bench), "--frames-root", str(frames), "--out", str(out)]) == 0
    derived = json.loads((out / "bench-corrupt.json").read_text(encoding="utf-8"))
    assert validate(derived) == [] and len(derived["records"]) == len(FAMILIES) * 3
    assert list(derived) == ["version", "camera", "region", "sealed_days", "train_days", "records"]
    assert {key: derived[key] for key in header} == header

    for rec in derived["records"]:
        path = locate(rec, [out])
        assert path is not None and hashlib.sha256(path.read_bytes()).hexdigest() == rec["sha256"]
        assert cv2.imread(str(path)).shape == IMAGE.shape


def test_main_fails_when_a_frame_is_missing(tmp_path):
    bench = tmp_path / "bench.json"
    record = {**_rec("CAP-9"), "units": [UNIT]}
    bench.write_text(json.dumps({"version": 1, "camera": "C", "records": [record]}), encoding="utf-8")
    with pytest.raises(ValueError, match="1 of 1 benchmark frames not found"):
        bench_corrupt.main(["--bench", str(bench), "--frames-root", str(tmp_path), "--out", str(tmp_path / "o")])


def test_a_source_frame_that_is_not_the_records_stops_the_copies(tmp_path):
    bench, frames = _source(tmp_path, sha256="0" * 64)
    out = tmp_path / "out"
    with pytest.raises(ValueError, match="CAP-1: the file is not the benchmark's frame"):
        bench_corrupt.main(["--bench", str(bench), "--frames-root", str(frames), "--out", str(out)])
    assert not out.exists()


def test_main_places_the_shadow_by_the_bench_region(tmp_path):
    flat = np.full((120, 160, 3), 200, np.uint8)
    bench, frames = _source(tmp_path, image=flat, region=[80, 0, 160, 120], sealed_days=[], train_days=[])
    out = tmp_path / "out"
    assert bench_corrupt.main(["--bench", str(bench), "--frames-root", str(frames), "--out", str(out)]) == 0
    shadow = cv2.imread(str(out / "shadow-1" / "CAP-1.jpg"))
    # at x 90 the region's edge is at y 46.5, the whole-frame edge at y 62
    assert abs(int(shadow[10, 90, 0]) - 200) <= 3
    assert abs(int(shadow[56, 90, 0]) - 100) <= 3
