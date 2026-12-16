# Robustness part 3: the training recipe — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Let the Slide training set show the detector the whole frame of closed-stall night frames (so the cooler, the jar, the table and the floor are learnt as background) and light-changed copies of labelled frames, and give the trainer a seed option; all off unless asked for.

**Architecture:** Two options on the existing `slide_dataset build` command and one new pure-numpy module (`train_light.py`) for the light changes; one option on `slide_train`; two settings keys the loop's dataset step passes on. Labelled day frames keep today's one grey-masked window: real Slide cans stand outside the labeller's region on training days, so the whole frame is used only where the stall is closed.

**Tech Stack:** Python 3.12, pytest, ruff (120 columns), numpy and OpenCV. No new dependency.

**Spec:** `docs/superpowers/specs/2026-12-09-robustness-part3-train-recipe-design.md` (Vietnamese). Sections 5.1 to 5.4 are the code; 5.6 is the operations part the controller runs.

## Global Constraints

- Every existing command keeps its behaviour and its output bytes when none of the new options is given. The settings keys `closed_stall_hours` and `light_share` are absent by default: do not add them to `training/store_view/cameras/CAM-S01-A.json`.
- A real can must never be written as background: whenever a rule cannot tell, the frame is written the old way (one window around the region, grey outside).
- Flavour is read from colour, so no training change may move hue or saturation: a light change multiplies the three channels of a pixel by one factor (and may add one equal offset to the three). No warm or cool tint, no per-channel gamma. The benchmark's held-out families `jpeg` and `shadow` (`bench_corrupt.HELD_OUT`) are never used as a training change.
- Do not edit `training/store_view/slide_gate.py`, `training/store_view/auto_label.py`, `backend/`, `frontend/`, `server/`.
- No LLM or agent call in any command. No new dependency: numpy and OpenCV only.
- `ops/cycle.py` imports neither numpy nor cv2 (a test checks it): it only passes values.
- Python 3.12. `ruff check` and `ruff format --check` pass at 120 columns on every touched file.
- Run tests from the worktree root with `/c/Users/huyho/milk_wt/label-studio/.venv/Scripts/python.exe -m pytest -q -p no:cacheprovider <files>`.
- Commit with `git -c user.name="Nguyen Huy Hoang" -c user.email="193206418+Protein-17012006@users.noreply.github.com" commit`. The message starts with `Recipe:` and ends with the line `Co-Authored-By: Claude Fable 5.2 <noreply@anthropic.com>`. Never push.
- Each task also updates the module text (the docstring at the top of the file) of every command it changes: the new option and one sentence on what it does.

## Review Focus

1. A box of the manifest row that cannot be read (not a mapping, no `box`, not four numbers, width 0 or less), or a `boxes` value that is not a list: the frame is **not** a closed-stall frame and is written the old way; nothing crashes. A row without `boxes`, or with `boxes: null`, has no box. (Task 2)
2. A capture timestamp without a UTC offset, or one that is missing or cannot be parsed: the frame is not in the night and is written the old way. A timestamp with another offset is converted to ICT before the clock is compared. A row whose `display_visible` is missing, `null` or `true`, and a frame with no manifest row: not a closed-stall frame. (Task 2)
3. A frame not larger than the window in one direction (for example 1280 wide): the closed-stall windows may coincide; a window is written once and counted once, never twice under one name. (Task 2)
4. `--night` that is not two `HH:MM` clocks, or whose two clocks are equal, and `--negative-windows whole` without `--night`, and `--light` outside 0..1: the command stops with a usage error **before** it clears anything in `--out`. (Tasks 2 and 3)
5. A rebuild into the same `--out` with the options removed leaves no second window and no `~` copy from the earlier build. (Task 3)

## File Structure

| File | Change |
|---|---|
| `training/store_view/train_light.py` | new: `KINDS`, `WEIGHTS`, `RANGES`, `choose`, `apply` |
| `training/store_view/slide_dataset.py` | `build(..., negative_windows, night, light)`, `in_night`, `has_can_shaped_box`, `closed_stall`, `closed_windows`, `parse_night`, `--negative-windows`, `--night`, `--light` |
| `training/store_view/slide_train.py` | `--seed`, `seed` in `train.json` |
| `ops/cycle.py` | settings `closed_stall_hours`, `light_share` in the dataset step |
| `tests/test_train_light.py` | new |
| `tests/test_slide_dataset.py`, `tests/test_slide_train.py`, `tests/test_ops_cycle.py` | new tests |

---

### Task 1: light changes (`train_light.py`)

**Files:**
- Create: `training/store_view/train_light.py`
- Test: `tests/test_train_light.py`

**Interfaces:**
- Produces: `KINDS = ("dark", "flat")`, `WEIGHTS = {"dark": 0.7, "flat": 0.3}`, `RANGES = {"dark": {"gamma": (1.4, 2.6), "noise": (3.0, 10.0)}, "flat": {"contrast": (0.55, 0.80)}}`.
- Produces: `choose(capture_id: str, share: float) -> dict | None`. Returns `None`, or `{"kind": "dark", "gamma": float, "noise": float, "seed": int}`, or `{"kind": "flat", "contrast": float}` (plain Python floats and ints, so the dict can be compared and written as JSON).
- Produces: `apply(image: np.ndarray, spec: dict) -> np.ndarray` (BGR uint8 in, same shape and dtype out, the input is not changed).
- Task 3 uses all of them.

- [ ] **Step 1: Write the failing tests** in `tests/test_train_light.py`

```python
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
```

- [ ] **Step 2: Run them and see them fail**

Run: `/c/Users/huyho/milk_wt/label-studio/.venv/Scripts/python.exe -m pytest -q -p no:cacheprovider tests/test_train_light.py`
Expected: an import error (the module does not exist).

- [ ] **Step 3: Implement `training/store_view/train_light.py`**

`choose`: the order of the random draws is fixed, so a built set can be rebuilt:

```python
rng = np.random.default_rng(zlib.crc32(f"light:{capture_id}".encode()))
if rng.random() >= share:  # first draw: chosen or not (so a higher share keeps every earlier choice)
    return None
pick = rng.random()  # second draw: the kind, by WEIGHTS in KINDS order (dark when pick < 0.7, else flat)
# then, in this order -- dark: gamma, noise (rng.uniform over RANGES), seed = int(rng.integers(0, 2**31))
#                        flat: contrast (rng.uniform over RANGES)
```

`apply` works on the brightness alone. With `v` the largest of a pixel's three channels (0..255, as float):

- `dark`: `v2 = 255 * (v / 255) ** gamma`; the three channels are multiplied by `v2 / v`. Then one noise value a pixel, `np.random.default_rng(seed).normal(0, noise, v.shape)`, is cut to `[-min channel, 255 - max channel]` of that pixel and added to its three channels.
- `flat`: `v2 = m + contrast * (v - m)` with `m = v.mean()`; the three channels are multiplied by `v2 / v`.
- A pixel with `v == 0` gets `v2` in its three channels (before the noise). The result is rounded (`np.rint`) to uint8.
- A kind that is not in `KINDS` raises `ValueError` naming it.

Module docstring: what the two kinds are and how they differ from the trainer's own brightness gain; that every change multiplies a pixel's three channels by one factor, so hue and saturation stay (flavour is read from colour); that a warm or cool tint and per-channel gamma were left out for that reason; and that `jpeg` and `shadow` are the benchmark's held-out families and must never be added here.

- [ ] **Step 4: Run the tests and see them pass**

Run: the command of Step 2. Expected: all pass. Then `ruff check` and `ruff format --check` on both files.

- [ ] **Step 5: Commit**

```bash
git add training/store_view/train_light.py tests/test_train_light.py
git commit -m "Recipe: light changes for training copies (dark, flat)"
```

---

### Task 2: closed-stall night frames over the whole frame (`build --negative-windows whole`)

**Files:**
- Modify: `training/store_view/slide_dataset.py`
- Test: `tests/test_slide_dataset.py`

**Interfaces:**
- Produces: `in_night(timestamp: str | None, night: tuple[time, time]) -> bool`: the capture time, converted to ICT (`holdout_days.ICT`), lies in the window `[night[0], night[1])`; a window whose start is later than its end wraps over midnight. A timestamp that is `None`, cannot be parsed, or has no UTC offset, gives `False`.
- Produces: `has_can_shaped_box(row: dict) -> bool`: the manifest row has a Slide box (`sku_id` set and not starting with `TMP-MLK`, any confidence) whose height is at least 0.5 of its width. The careful side counts as can-shaped too: a Slide box whose `box` cannot be read as four numbers or has a width of 0 or less, a `boxes` entry that is not a mapping, a `boxes` value that is neither a list nor `None`.
- Produces: `closed_stall(row: dict | None, night: tuple[time, time]) -> bool`: the whole rule for one manifest row. `True` only when the row exists, its `display_visible` **is** `False` (missing, `None` and `True` all fail), `in_night(row.get("capture_timestamp"), night)`, and `not has_can_shaped_box(row)`.
- Produces: `closed_windows(capture_id: str, size: tuple[int, int], side: int = WINDOW) -> list[tuple[int, int, int, int]]`: for a frame `size = (W, H)`, with `x1 = max(W - side, 0)` and `y1 = max(H - side, 0)`: the two top windows starting at `(0, 0)` and `(x1, 0)`, then one bottom window, starting at `(0, y1)` when `zlib.crc32(capture_id.encode())` is even and at `(x1, y1)` when it is odd; each window is `(x0, y0, min(x0 + side, W), min(y0 + side, H))`; the list is in that order and a window equal to an earlier one is left out. (The top of the frame, where the cooler and the jar stand, is in every frame's windows; the bottom strip is seen left or right in turn.)
- Produces: `build(..., bench=frozenset(), negative_windows: str = "region", night: tuple[time, time] | None = None)`. Task 3 adds `light` after `night`.
- Produces: `parse_night(text: str) -> tuple[time, time]` for the command line (`"22:00,06:00"`); a `ValueError` on anything but two different `HH:MM` clocks.

- [ ] **Step 1: Write the failing tests** (append to `tests/test_slide_dataset.py`; `from datetime import time` joins the imports)

```python
NIGHT = (time(22, 0), time(6, 0))


def _negative(frames, cid, ts, boxes=None, value=90, size=(1440, 2560), visible=False):
    """A negative frame on disk and its manifest row (appended); boxes are manifest boxes of the live reading,
    visible is the worker's display_visible (None leaves the key out)."""
    day = ts[:10]
    path = frames / day / f"{cid}.jpg"
    path.parent.mkdir(parents=True, exist_ok=True)
    cv2.imwrite(str(path), np.full((*size, 3), value, np.uint8))
    row = {"capture_id": cid, "capture_timestamp": ts, "path": f"{day}/{cid}.jpg", "audit_ids": []}
    if visible is not None:
        row["display_visible"] = visible
    if boxes is not None:
        row["boxes"] = boxes
    with open(frames / "manifest.jsonl", "a") as handle:
        handle.write(json.dumps(row) + "\n")


def _slide(x, y, w, h, sku="hot160", conf=0.3):
    return {"sku_id": sku, "conf": conf, "box": [x, y, w, h]}


def _whole(tmp_path, negatives, **kw):
    frames, labels, _ = _setup(tmp_path, ["CAP-1"])
    for cid, ts, boxes in negatives:
        _negative(frames, cid, ts, boxes)
    out = tmp_path / "out"
    ids = [cid for cid, *_ in negatives]
    kw.setdefault("negative_windows", "whole")
    kw.setdefault("night", NIGHT)
    summary = sd.build(labels, [_seg("seg-1", ["CAP-1"])], frames, REGION, ids, [], NAMES, out, share=0, **kw)
    return summary, out


@pytest.mark.parametrize(
    ("clock", "inside"),
    [("23:10", True), ("05:59", True), ("22:00", True), ("06:00", False), ("21:59", False), ("15:00", False)],
)
def test_in_night_wraps_over_midnight(clock, inside):
    assert sd.in_night(f"2026-11-23T{clock}:00+07:00", NIGHT) is inside


def test_in_night_reads_the_clock_in_ict_and_refuses_what_it_cannot_read():
    assert sd.in_night("2026-11-22T16:30:00+00:00", NIGHT)  # 23:30 ICT
    assert not sd.in_night("2026-11-22T23:30:00+00:00", NIGHT)  # 06:30 ICT
    assert sd.in_night("2026-11-23T02:00:00+07:00", (time(1, 0), time(4, 0)))
    assert not sd.in_night("2026-11-23T05:00:00+07:00", (time(1, 0), time(4, 0)))
    assert not sd.in_night("2026-11-23T23:30:00", NIGHT) and not sd.in_night("not a time", NIGHT)
    assert not sd.in_night(None, NIGHT)


def test_a_can_shaped_box_is_a_slide_box_at_least_half_as_high_as_wide():
    assert sd.has_can_shaped_box({"boxes": [_slide(10, 10, 60, 30)]})  # 0.5
    assert not sd.has_can_shaped_box({"boxes": [_slide(10, 10, 60, 29)]})  # a flat speck
    assert not sd.has_can_shaped_box({"boxes": [_slide(10, 10, 60, 90, sku="TMP-MLK-3"), _slide(1, 1, 5, 9, sku="")]})
    assert not sd.has_can_shaped_box({}) and not sd.has_can_shaped_box({"boxes": None})
    for bad in ({"sku_id": "hot160"}, {"sku_id": "hot160", "box": [1, 2, 3]}, _slide(1, 1, 0, 9), _slide(1, 1, "x", 9)):
        assert sd.has_can_shaped_box({"boxes": [bad]})  # unreadable: the careful side
    assert sd.has_can_shaped_box({"boxes": ["junk"]}) and sd.has_can_shaped_box({"boxes": "junk"})


def test_closed_stall_needs_the_night_a_display_called_not_visible_and_no_can_shaped_box():
    row = {"capture_timestamp": "2026-11-24T22:30:00+07:00", "display_visible": False, "boxes": [_slide(5, 5, 60, 20)]}
    assert sd.closed_stall(row, NIGHT)
    assert not sd.closed_stall(None, NIGHT)  # no manifest row
    assert not sd.closed_stall({**row, "capture_timestamp": "2026-11-24T15:00:00+07:00"}, NIGHT)
    assert not sd.closed_stall({**row, "boxes": [_slide(5, 5, 50, 80)]}, NIGHT)
    for visible in (True, None, 0, "false"):  # only the worker's own "not visible" counts
        assert not sd.closed_stall({**row, "display_visible": visible}, NIGHT)
    assert not sd.closed_stall({k: v for k, v in row.items() if k != "display_visible"}, NIGHT)
    assert not sd.closed_stall({k: v for k, v in row.items() if k != "capture_timestamp"}, NIGHT)


def test_closed_windows_are_the_two_top_windows_and_one_bottom_corner_chosen_by_the_capture_id():
    top = [(0, 0, 1280, 1280), (1280, 0, 2560, 1280)]
    seen = set()
    for i in range(20):
        wins = sd.closed_windows(f"CAP-{i}", (2560, 1440))
        assert len(wins) == 3 and wins[:2] == top and wins[2] in ((0, 160, 1280, 1440), (1280, 160, 2560, 1440))
        seen.add(wins[2])
    assert len(seen) == 2  # both bottom corners occur
    assert sd.closed_windows("CAP-1", (1280, 720)) == [(0, 0, 1280, 720)]  # the three coincide: once
    assert sd.closed_windows("CAP-1", (2560, 1280)) == top  # no bottom strip is left: the top pair alone


def test_a_closed_stall_night_frame_is_written_as_three_whole_windows_without_grey(tmp_path):
    summary, out = _whole(tmp_path, [("NEG-1", "2026-11-23T23:10:00+07:00", [_slide(300, 400, 50, 20)])])
    negs = sorted((out / "images" / "train").glob("real_NEG-1_*.jpg"))
    assert len(negs) == 3
    assert [p.stem for p in negs] == sorted(
        f"real_NEG-1_{w[0]}_{w[1]}" for w in sd.closed_windows("NEG-1", (2560, 1440))
    )
    for p in negs:
        image = cv2.imread(str(p))
        assert image.shape[:2] == (1280, 1280) and abs(int(image.min()) - 90) <= 2 and abs(int(image.max()) - 90) <= 2
        assert (out / "labels" / "train" / f"{p.stem}.txt").read_text() == ""
    counts = summary["counts"]
    assert (counts["real_train_negative"], counts["negative_whole_frames"], counts["negative_whole_windows"]) == (
        1,
        1,
        3,
    )
    assert summary["frames"].count("NEG-1") == 1
    assert summary["negative_windows"] == "whole" and summary["night"] == ["22:00", "06:00"]
    assert summary["closed_stall_frames"] == ["NEG-1"]


def test_a_negative_by_day_or_with_a_can_shaped_box_is_cut_the_old_way(tmp_path):
    negatives = [
        ("NEG-1", "2026-11-23T15:45:00+07:00", []),  # by day: the rack may stand elsewhere in the frame
        ("NEG-2", "2026-11-23T23:10:00+07:00", [_slide(60, 140, 56, 93)]),  # the reading sees a can
        ("NEG-3", "2026-11-23T23:20:00+07:00", None),  # no reading in the row: nothing seen, the whole frame
    ]
    summary, out = _whole(tmp_path, negatives)
    for cid in ("NEG-1", "NEG-2"):
        (only,) = (out / "images" / "train").glob(f"real_{cid}_*.jpg")
        assert only.stem == f"real_{cid}_818_113" and abs(int(cv2.imread(str(only))[1200, 1200, 0]) - 127) <= 2
    assert len(list((out / "images" / "train").glob("real_NEG-3_*.jpg"))) == 3
    counts = summary["counts"]
    assert (counts["real_train_negative"], counts["negative_whole_frames"], counts["negative_whole_windows"]) == (
        3,
        1,
        3,
    )
    assert summary["closed_stall_frames"] == ["NEG-3"]


def test_a_night_frame_the_worker_called_visible_or_did_not_judge_is_cut_the_old_way(tmp_path):
    frames, labels, _ = _setup(tmp_path, ["CAP-1"])
    _negative(frames, "NEG-1", "2026-11-22T22:30:00+07:00", [], visible=True)  # the rack was still out that night
    _negative(frames, "NEG-2", "2026-11-22T22:35:00+07:00", [], visible=None)
    out = tmp_path / "out"
    args = (labels, [_seg("seg-1", ["CAP-1"])], frames, REGION, ["NEG-1", "NEG-2"], [], NAMES, out)
    summary = sd.build(*args, share=0, negative_windows="whole", night=NIGHT)
    assert sorted(p.stem for p in (out / "images" / "train").glob("real_NEG-*.jpg")) == [
        "real_NEG-1_818_113",
        "real_NEG-2_818_113",
    ]
    assert summary["closed_stall_frames"] == [] and summary["counts"]["negative_whole_frames"] == 0


def test_labelled_frames_and_the_synthetic_share_do_not_change_with_whole_negatives(tmp_path):
    synth = tmp_path / "synth"
    _synth(synth, 6, NAMES)
    frames, labels, _ = _setup(tmp_path, ["CAP-1"])
    _negative(frames, "NEG-1", "2026-11-23T23:10:00+07:00", [])
    args = (labels, [_seg("seg-1", ["CAP-1"])], frames, REGION, ["NEG-1"], [synth], NAMES)
    old = sd.build(*args, tmp_path / "old", share=0)
    new = sd.build(*args, tmp_path / "new", share=0, negative_windows="whole", night=NIGHT)
    assert old["counts"]["synthetic_train"] == new["counts"]["synthetic_train"] == 2  # frames, not windows
    a = (tmp_path / "old" / "images" / "train" / "real_CAP-1_818_113.jpg").read_bytes()
    assert a == (tmp_path / "new" / "images" / "train" / "real_CAP-1_818_113.jpg").read_bytes()
    assert "negative_windows" not in old and "night" not in old
    assert not any(k.startswith("negative_whole") for k in old["counts"])


def test_a_closed_stall_frame_that_is_a_benchmark_or_held_out_frame_stays_out(tmp_path, monkeypatch):
    monkeypatch.setattr(sd, "holdout", lambda ts: ts.startswith("2026-11-24"))
    negatives = [("NEG-1", "2026-11-23T23:10:00+07:00", []), ("NEG-2", "2026-11-24T23:10:00+07:00", [])]
    summary, out = _whole(tmp_path, negatives, bench=frozenset({"NEG-1"}))
    assert not list((out / "images" / "train").glob("real_NEG-*"))
    assert summary["counts"]["negative_whole_frames"] == 0 and summary["counts"]["negative_whole_windows"] == 0
    assert summary["closed_stall_frames"] == []


def test_whole_negatives_need_a_night_and_a_known_mode(tmp_path):
    frames, labels, _ = _setup(tmp_path, ["CAP-1"])
    args = (labels, [_seg("seg-1", ["CAP-1"])], frames, REGION, [], [], NAMES, tmp_path / "out")
    with pytest.raises(ValueError, match="night"):
        sd.build(*args, negative_windows="whole")
    with pytest.raises(ValueError, match="tiles"):
        sd.build(*args, negative_windows="tiles", night=NIGHT)


@pytest.mark.parametrize("text", ["22:00", "22:00,06:00,07:00", "25:00,06:00", "22:00,22:00", "x,y"])
def test_parse_night_refuses_what_is_not_two_different_clocks(text):
    with pytest.raises(ValueError):
        sd.parse_night(text)


def _cli(tmp_path, *extra):
    """The build command's arguments on the set _build_cli made."""
    paths = {"--labels": "labels", "--segments-dir": "segments", "--frames": "frames", "--negatives-dir": "none"}
    args = ["build", "--region", ",".join(map(str, REGION)), "--names", ",".join(NAMES), "--out", str(tmp_path / "out")]
    for flag, name in paths.items():
        args += [flag, str(tmp_path / name)]
    return [*args, *extra]


def test_the_build_command_takes_the_whole_negatives_and_refuses_bad_ones_before_it_clears_anything(tmp_path):
    assert sd.parse_night("22:00,06:00") == NIGHT
    whole = ["--negative-windows", "whole", "--night", "22:00,06:00"]
    readme, check = _build_cli(tmp_path, "--names", ",".join(NAMES), *whole)
    assert check is None and readme["negative_windows"] == "whole" and readme["night"] == ["22:00", "06:00"]
    assert readme["closed_stall_frames"] == []
    for extra in (["--negative-windows", "whole"], ["--negative-windows", "whole", "--night", "22:00"]):
        with pytest.raises(SystemExit) as exc:
            sd.main(_cli(tmp_path, *extra))
        assert exc.value.code == 2
        assert json.loads((tmp_path / "out" / "README.json").read_text()) == readme  # the earlier set is still there
```

`_synth` and `_build_cli` are the file's existing helpers; `_build_cli` makes one frame with a real box of each of the four old flavours, so the command's data check passes with `NAMES`.

- [ ] **Step 2: Run them and see them fail**

Run: `/c/Users/huyho/milk_wt/label-studio/.venv/Scripts/python.exe -m pytest -q -p no:cacheprovider tests/test_slide_dataset.py`
Expected: the new tests fail (`in_night`, `has_can_shaped_box`, `closed_stall`, `closed_windows`, `parse_night` do not exist; `build` takes no `negative_windows`); the tests already in the file pass.

- [ ] **Step 3: Implement in `training/store_view/slide_dataset.py`**

- The five functions of the Interfaces block. `in_night` uses `datetime.fromisoformat` and `.astimezone(ICT)`.
- `build(..., negative_windows="region", night=None)`: `ValueError` naming the value when `negative_windows` is neither `"region"` nor `"whole"`, and one naming `night` when it is `"whole"` and `night` is `None`; both before `_clear_outputs`. With `"whole"` the manifest rows are read once more by capture id for `closed_stall` (how is the builder's choice; `read_frame_times` keeps its signature); with `"region"` nothing more is read.
- In the loop that writes a job: a job that is not labelled, with `negative_windows == "whole"` and `closed_stall(row of cid, night)`, is a closed-stall frame: for each window of `closed_windows(cid, (w, h))` write the crop of the **unmasked** frame as `real_<cid>_<x0>_<y0>.jpg` (JPEG quality 95) and an empty label file. Every other job is written exactly as today.
- Counts: `real_train_negative` goes up by one per negative frame, as today, however many windows. With `"whole"`, `counts["negative_whole_frames"]` and `counts["negative_whole_windows"]` are always present (0 when none); with `"region"` they are absent. The summary (and so `README.json`) gains `negative_windows`, `night` (`["HH:MM", "HH:MM"]`) and `closed_stall_frames` (the capture ids written as whole windows, in the order written; `[]` when none) only with `"whole"`. `frames` lists a frame once.
- Command line: `--negative-windows` with `choices=("region", "whole")`, default `region`; `--night`, read with `parse_night` through an argparse `type` so a bad value is a usage error (exit 2); `whole` without `--night` is `ap.error(...)` (exit 2). Both checks run while parsing, before anything is cleared.
- Module docstring: the two options and one sentence each (closed-stall frame = inside `--night`, called "display not visible" by the worker, and no can-shaped Slide box in the live reading; three whole windows that cover the frame's top and one bottom corner, no grey; every other frame as before).

- [ ] **Step 4: Run the tests and see them pass**

Run: the command of Step 2, then `tests/test_ops_cycle.py` too (the loop builds through this command). Expected: all pass. `ruff check` and `ruff format --check` on both touched files.

- [ ] **Step 5: Commit**

```bash
git add training/store_view/slide_dataset.py tests/test_slide_dataset.py
git commit -m "Recipe: closed-stall night frames enter the training set as whole windows"
```

---

### Task 3: light-changed copies of labelled frames (`build --light`)

**Files:**
- Modify: `training/store_view/slide_dataset.py`
- Test: `tests/test_slide_dataset.py`

**Interfaces:**
- Consumes: `train_light.choose`, `train_light.apply`, `train_light.KINDS`, `train_light.WEIGHTS`, `train_light.RANGES` (Task 1); `build(..., negative_windows, night)` (Task 2).
- Produces: `build(..., negative_windows="region", night=None, light: float = 0.0)` and `--light SHARE`.

- [ ] **Step 1: Write the failing tests** (append to `tests/test_slide_dataset.py`; `from training.store_view import train_light` joins the imports)

```python
def _light_set(tmp_path, light, share=0.0, out="out"):
    cids = [f"CAP-{i}" for i in range(1, 9)]
    frames, labels, _ = _setup(tmp_path, cids)
    _negative(frames, "NEG-1", "2026-11-23T23:10:00+07:00", [])
    segs = [_seg(f"seg-2026112{k}-001", cids[2 * k - 2 : 2 * k]) for k in range(1, 5)]
    summary = sd.build(labels, segs, frames, REGION, ["NEG-1"], [], NAMES, tmp_path / out, share=share, light=light)
    return summary, tmp_path / out


def test_every_chosen_train_frame_gets_one_light_copy_with_the_same_labels(tmp_path):
    summary, out = _light_set(tmp_path, 1.0)
    copies = sorted((out / "images" / "train").glob("real_*~*.jpg"))
    assert len(copies) == 8 == summary["counts"]["real_train_light"]
    for copy_ in copies:
        stem, kind = copy_.stem.split("~")
        assert kind == train_light.choose(stem.split("_")[1], 1.0)["kind"]
        assert (
            (out / "labels" / "train" / f"{copy_.stem}.txt").read_text()
            == (out / "labels" / "train" / f"{stem}.txt").read_text()
            != ""
        )
        assert not np.array_equal(cv2.imread(str(copy_)), cv2.imread(str(out / "images" / "train" / f"{stem}.jpg")))
    by_kind = {k: summary["counts"].get(f"light_{k}", 0) for k in train_light.KINDS}
    assert sum(by_kind.values()) == 8
    assert not list((out / "images" / "train").glob("real_NEG-1_*~*"))  # never a negative
    assert summary["light"] == {"share": 1.0, "weights": train_light.WEIGHTS, "ranges": train_light.RANGES}


def test_light_copies_count_neither_as_frames_nor_as_real_boxes_nor_for_the_synthetic_share(tmp_path):
    synth = tmp_path / "synth"
    _synth(synth, 30, NAMES)
    cids = [f"CAP-{i}" for i in range(1, 5)]
    frames, labels, _ = _setup(tmp_path, cids)
    args = (labels, [_seg("seg-1", cids)], frames, REGION, [], [synth], NAMES)
    plain = sd.build(*args, tmp_path / "plain", share=0)
    light = sd.build(*args, tmp_path / "light", share=0, light=1.0)
    for key in ("boxes_per_class", "frames", "synthetic_boxes_per_class"):
        assert plain[key] == light[key]
    assert plain["counts"]["real_train_labelled"] == light["counts"]["real_train_labelled"] == 4
    assert plain["counts"]["synthetic_train"] == light["counts"]["synthetic_train"] == 4
    assert "light" not in plain and not any("light" in k for k in plain["counts"])


def test_val_frames_get_no_light_copy(tmp_path):
    summary, out = _light_set(tmp_path, 1.0, share=0.5)
    assert list((out / "images" / "val").glob("real_*.jpg")) and not list((out / "images" / "val").glob("*~*"))
    assert summary["counts"]["real_train_light"] == summary["counts"]["real_train_labelled"]


def test_the_copy_is_the_window_after_apply(tmp_path, monkeypatch):
    monkeypatch.setattr(train_light, "apply", lambda image, spec: np.full_like(image, 33))
    _, out = _light_set(tmp_path, 1.0)
    copy_ = next((out / "images" / "train").glob("real_CAP-1_*~*.jpg"))
    image = cv2.imread(str(copy_))
    assert image.shape[:2] == (1280, 1280) and abs(int(image.min()) - 33) <= 2 and abs(int(image.max()) - 33) <= 2


def test_light_is_repeatable_and_a_rebuild_without_it_leaves_no_copy(tmp_path):
    _, first = _light_set(tmp_path, 0.6, out="a")
    _, again = _light_set(tmp_path, 0.6, out="b")
    names = sorted(p.name for p in (first / "images" / "train").glob("*~*"))
    assert names and names == sorted(p.name for p in (again / "images" / "train").glob("*~*"))
    assert all(
        (first / "images" / "train" / n).read_bytes() == (again / "images" / "train" / n).read_bytes() for n in names
    )
    _light_set(tmp_path, 0.0, out="a")
    assert not list((first / "images" / "train").glob("*~*")) and not list((first / "labels" / "train").glob("*~*"))


@pytest.mark.parametrize("share", [-0.1, 1.5])
def test_light_must_be_a_share(tmp_path, share):
    frames, labels, _ = _setup(tmp_path, ["CAP-1"])
    with pytest.raises(ValueError, match="light"):
        sd.build(labels, [_seg("seg-1", ["CAP-1"])], frames, REGION, [], [], NAMES, tmp_path / "out", light=share)


def test_the_build_command_takes_light_and_refuses_a_share_outside_0_to_1(tmp_path):
    readme, check = _build_cli(tmp_path, "--names", ",".join(NAMES), "--light", "1")  # seg-1 is a train segment
    assert check is None and readme["counts"]["real_train_light"] == 1 and readme["light"]["share"] == 1.0
    assert readme["light"]["ranges"]["dark"]["gamma"] == [1.4, 2.6]  # tuples are lists once read back
    with pytest.raises(SystemExit) as exc:
        sd.main(_cli(tmp_path, "--light", "1.5"))
    assert exc.value.code == 2 and (tmp_path / "out" / "README.json").exists()
```

`_cli` is the helper Task 2 added.

- [ ] **Step 2: Run them and see them fail**

Run: `/c/Users/huyho/milk_wt/label-studio/.venv/Scripts/python.exe -m pytest -q -p no:cacheprovider tests/test_slide_dataset.py`
Expected: the new tests fail (`build` takes no `light`); everything else passes.

- [ ] **Step 3: Implement in `training/store_view/slide_dataset.py`**

- `build(..., light=0.0)`: `ValueError` naming `light` unless `0 <= light <= 1`, before `_clear_outputs`.
- For a job that is labelled and of the `train` part: after its window is written, `spec = train_light.choose(cid, light)` (call it as `train_light.choose` / `train_light.apply`, through the module, so a test can replace `apply`); when there is one, write `train_light.apply(crop, spec)` as `real_<cid>_<x0>_<y0>~<kind>.jpg` (quality 95) with the same label lines; `counts["real_train_light"] += 1` and `counts[f"light_{kind}"] += 1`. `crop` is the same masked window the original image was written from.
- `real_boxes`, `frames`, `counts["real_train_labelled"]` and the synthetic `take` are not touched by a copy.
- The summary gains `light = {"share": light, "weights": train_light.WEIGHTS, "ranges": train_light.RANGES}` only when `light > 0`; `counts["real_train_light"]` is then always present (0 when no frame was chosen).
- Command line: `--light` (float, default 0); a value outside 0..1 is `ap.error(...)` (exit 2) while parsing.
- Module docstring: the option and one sentence (one extra copy of a chosen labelled train window, darker with noise or flatter, hue and saturation untouched; the choice depends on the capture id alone).

- [ ] **Step 4: Run the tests and see them pass**

Run: the command of Step 2 plus `tests/test_train_light.py tests/test_ops_cycle.py`. Expected: all pass. `ruff check` and `ruff format --check` on both touched files.

- [ ] **Step 5: Commit**

```bash
git add training/store_view/slide_dataset.py tests/test_slide_dataset.py
git commit -m "Recipe: light-changed copies of labelled training windows"
```

---

### Task 4: the training seed (`slide_train --seed`)

**Files:**
- Modify: `training/store_view/slide_train.py`
- Test: `tests/test_slide_train.py`

**Interfaces:**
- Produces: `slide_train --seed N` (int, default 0); `train.json` holds `"seed": N` in every case it is written (trained, paused, failed).

- [ ] **Step 1: Write the failing tests** (append to `tests/test_slide_train.py`, using the file's own `fake_modules`, `make_data` and `run` helpers the way `test_training_never_jitters_hue_or_saturation` does to read the keyword arguments `YOLO.train` got)

```python
def test_the_seed_defaults_to_0_and_reaches_the_trainer_and_train_json(tmp_path, monkeypatch):
    calls = fake_modules(monkeypatch)
    assert run(tmp_path) == 0
    assert calls["train"][0]["seed"] == 0
    assert json.loads((tmp_path / "out" / "train.json").read_text())["seed"] == 0
    assert run(tmp_path, "--seed", "3") == 0
    assert calls["train"][1]["seed"] == 3
    assert json.loads((tmp_path / "out" / "train.json").read_text())["seed"] == 3


def test_a_paused_run_still_records_its_seed(tmp_path, monkeypatch):
    calls = fake_modules(monkeypatch)
    with pytest.raises(SystemExit) as e:
        run(tmp_path, "--seed", "5", smi="32607, 20607\n")  # 12 GB free, 18 needed
    assert e.value.code == 3 and calls["train"] == []
    assert json.loads((tmp_path / "out" / "train.json").read_text())["seed"] == 5
```

- [ ] **Step 2: Run them and see them fail**

Run: `/c/Users/huyho/milk_wt/label-studio/.venv/Scripts/python.exe -m pytest -q -p no:cacheprovider tests/test_slide_train.py`
Expected: the two new tests fail (`--seed` is not an argument).

- [ ] **Step 3: Implement**

`p.add_argument("--seed", type=int, default=0, ...)` on the training command; `info` gets `"seed": a.seed` where it is first made; `train_run(a.data, a.base, a.out, hours, a.vram_gb, a.batch, a.seed)`. The usage text in the module docstring lists `[--seed 0]`.

- [ ] **Step 4: Run the tests and see them pass**

Run: the command of Step 2 plus `tests/test_ops_cycle.py`. Expected: all pass. `ruff check` and `ruff format --check`.

- [ ] **Step 5: Commit**

```bash
git add training/store_view/slide_train.py tests/test_slide_train.py
git commit -m "Recipe: slide_train takes a seed and records it"
```

---

### Task 5: the loop's settings (`closed_stall_hours`, `light_share`)

**Files:**
- Modify: `ops/cycle.py`
- Test: `tests/test_ops_cycle.py`

**Interfaces:**
- Consumes: `slide_dataset build --negative-windows`, `--night` (Task 2), `--light` (Task 3).
- Produces: in `cycle._dataset`: with the setting `closed_stall_hours` present (a list of two `HH:MM` clocks), the arguments `--negative-windows whole --night <first>,<second>`; a value that is not a list or tuple is passed as its text, so the build command refuses it. With `light_share` present, `--light <value>`. Both go before `--out`, which stays the last flag. The loop's own `night` setting (the hours it may use the GPU) is **not** used for this.

- [ ] **Step 1: Write the failing test** (append to `tests/test_ops_cycle.py`, next to `test_dataset_passes_the_benchmark_file_only_when_the_settings_name_it`, with the same helpers)

```python
def test_dataset_passes_closed_stall_hours_and_light_only_when_the_settings_name_them(tmp_path):
    layout = make_layout(tmp_path)
    writes("names.json", NAMES)(layout.runs / RUN_ID)
    state = replace(read_run(layout, RUN_ID), base_release=LIVE)
    plain = flags(cycle._dataset(layout, state, SETTINGS))
    assert not {"--negative-windows", "--night", "--light"} & set(plain)
    settings = {**SETTINGS, "closed_stall_hours": ["22:30", "05:00"], "light_share": 0.5}
    named = flags(cycle._dataset(layout, state, settings))
    assert named["--negative-windows"] == "whole" and named["--night"] == "22:30,05:00" and named["--light"] == "0.5"
    assert named["--night"] != ",".join(SETTINGS["night"])  # not the hours the loop may use the GPU
    assert list(named)[-1] == "--out"
    only_light = flags(cycle._dataset(layout, state, {**SETTINGS, "light_share": 0.25}))
    assert only_light["--light"] == "0.25" and "--negative-windows" not in only_light and "--night" not in only_light
    text = flags(cycle._dataset(layout, state, {**SETTINGS, "closed_stall_hours": "22:30-05:00"}))
    assert text["--night"] == "22:30-05:00"  # passed as it is: the build command stops on it
```

- [ ] **Step 2: Run it and see it fail**

Run: `/c/Users/huyho/milk_wt/label-studio/.venv/Scripts/python.exe -m pytest -q -p no:cacheprovider tests/test_ops_cycle.py`
Expected: the new test fails (the flags are not passed).

- [ ] **Step 3: Implement in `ops/cycle.py`**

In `_dataset`, beside the `bench_file` lines. The module docstring's paragraph on settings names both keys: `closed_stall_hours: ["22:00", "06:00"]` writes the closed-stall frames of those hours as whole windows (its own key: the `night` setting is the loop's GPU hours and may be widened for scheduling), `light_share` adds light-changed copies; both absent by default.

- [ ] **Step 4: Run the tests and see them pass**

Run: the command of Step 2. Expected: all pass. `ruff check` and `ruff format --check`.

- [ ] **Step 5: Commit**

```bash
git add ops/cycle.py tests/test_ops_cycle.py
git commit -m "Recipe: the loop's dataset step passes closed-stall hours and light copies when the settings name them"
```

---

### Task 6: the whole suite

- [ ] **Step 1:** Run the whole suite from the worktree root: `/c/Users/huyho/milk_wt/label-studio/.venv/Scripts/python.exe -m pytest -q -p no:cacheprovider`. Expected: 2056 passed and 2 skipped on `main` before this branch, plus the new tests, none failing.
- [ ] **Step 2:** `ruff check` and `ruff format --check` on every file the branch touched.
