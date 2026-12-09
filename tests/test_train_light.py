import cv2
import numpy as np
import pytest

from training.store_view import train_light as tl
from training.store_view.bench_corrupt import HELD_OUT

IDS = [f"CAP-S01-20261122-{i:06d}" for i in range(2000)]
COLOURS = [(40, 120, 230), (60, 200, 90), (200, 80, 60), (50, 220, 230), (180, 60, 200), (90, 90, 90)]  # BGR
DARK = {"kind": "dark", "gamma": 2.0, "noise": 5.0, "seed": 7}


def _image():
    rng = np.random.default_rng(1)
    return rng.integers(40, 220, (64, 96, 3), dtype=np.uint8)


def _patches():
    return np.concatenate([np.full((16, 16, 3), c, np.uint8) for c in COLOURS], axis=1)


def _hsv(image):
    return cv2.cvtColor(image.astype(np.float32) / 255, cv2.COLOR_BGR2HSV)  # hue in degrees, the rest in 0..1


def _turn(before, after):
    """The largest hue change, in degrees, over the pixels that had a colour."""
    d = np.abs(after[..., 0] - before[..., 0])[before[..., 1] > 0.2]
    return float(np.minimum(d, 360 - d).max())


def test_the_kinds_are_none_of_the_benchmarks_held_out_families_and_no_tint():
    assert tl.KINDS == ("dark", "flat") and set(tl.KINDS).isdisjoint(HELD_OUT)
    assert set(tl.WEIGHTS) == set(tl.KINDS) == set(tl.RANGES) and abs(sum(tl.WEIGHTS.values()) - 1) < 1e-9


def test_choose_depends_on_the_capture_id_alone():
    assert [tl.choose(c, 0.5) for c in IDS[:50]] == [tl.choose(c, 0.5) for c in IDS[:50]]
    assert all(tl.choose(c, 0) is None for c in IDS[:200])
    assert all(tl.choose(c, 1) is not None for c in IDS[:200])
    assert tl.choose("CAP-1", 1.0)["kind"] == "dark" and tl.choose("CAP-2", 1.0)["kind"] == "flat"  # the fixed draws


def test_a_frame_chosen_at_a_low_share_is_chosen_the_same_way_at_a_higher_one():
    low = {c: tl.choose(c, 0.3) for c in IDS}
    high = {c: tl.choose(c, 0.6) for c in IDS}
    assert all(high[c] == spec for c, spec in low.items() if spec is not None)


def test_choose_follows_the_share_the_weights_and_the_ranges():
    specs = [s for c in IDS if (s := tl.choose(c, 0.5)) is not None]
    assert 0.45 < len(specs) / len(IDS) < 0.55
    share = {k: sum(s["kind"] == k for s in specs) / len(specs) for k in tl.KINDS}
    assert all(abs(share[k] - tl.WEIGHTS[k]) < 0.06 for k in tl.KINDS)
    for s in specs:
        if s["kind"] == "dark":
            assert set(s) == {"kind", "gamma", "noise", "seed"}
            assert 1.4 <= s["gamma"] <= 2.6 and 3.0 <= s["noise"] <= 10.0 and type(s["seed"]) is int
        else:
            assert set(s) == {"kind", "contrast"} and 0.55 <= s["contrast"] <= 0.80 and type(s["contrast"]) is float


def test_dark_darkens_and_adds_noise_and_is_repeatable():
    image = _image()
    out = tl.apply(image, DARK)
    assert out.shape == image.shape and out.dtype == np.uint8 and out.mean() < image.mean() - 20
    assert np.array_equal(out, tl.apply(image, DARK))
    grey = tl.apply(np.full((40, 40, 3), 128, np.uint8), DARK)
    assert grey.std() > 2  # noise on a flat patch
    assert np.array_equal(grey[..., 0], grey[..., 1]) and np.array_equal(
        grey[..., 1], grey[..., 2]
    )  # one value a pixel
    assert not np.array_equal(out, tl.apply(image, {**DARK, "seed": 8}))


def test_flat_pulls_the_brightness_towards_its_mean():
    image = _image()
    out = tl.apply(image, {"kind": "flat", "contrast": 0.6})
    before, after = image.max(axis=2).astype(float), out.max(axis=2).astype(float)
    assert after.std() < 0.7 * before.std() and abs(after.mean() - before.mean()) < 1.5


@pytest.mark.parametrize(
    "spec", [{"kind": "dark", "gamma": 2.6, "noise": 0.0, "seed": 1}, {"kind": "flat", "contrast": 0.55}]
)
def test_no_kind_moves_hue_or_saturation(spec):
    before, after = _hsv(_patches()), _hsv(tl.apply(_patches(), spec))
    assert _turn(before, after) < 2.0
    assert float(np.abs(after[..., 1] - before[..., 1]).max()) < 0.03
    assert not np.array_equal(after[..., 2], before[..., 2])  # the brightness did change


def test_the_noise_of_dark_leaves_hue_alone():
    spec = {"kind": "dark", "gamma": 1.4, "noise": 10.0, "seed": 3}
    assert _turn(_hsv(_patches()), _hsv(tl.apply(_patches(), spec))) < 4.0


def test_black_and_white_pixels_stay_in_range():
    image = np.zeros((8, 8, 3), np.uint8)
    image[:, 4:] = 255
    for spec in (DARK, {"kind": "flat", "contrast": 0.55}):
        out = tl.apply(image, spec)
        assert out.dtype == np.uint8 and out.shape == image.shape
    flat = tl.apply(image, {"kind": "flat", "contrast": 0.5})
    assert (
        abs(int(flat[0, 0, 0]) - 64) <= 1 and abs(int(flat[0, 7, 0]) - 191) <= 1
    )  # black becomes the grey of its value


def test_apply_keeps_the_input_and_refuses_an_unknown_kind():
    image = _image()
    before = image.copy()
    for spec in (DARK, {"kind": "flat", "contrast": 0.6}):
        tl.apply(image, spec)
    assert np.array_equal(image, before)
    for kind in ("jpeg", "tint"):
        with pytest.raises(ValueError, match=kind):
            tl.apply(image, {"kind": kind})
