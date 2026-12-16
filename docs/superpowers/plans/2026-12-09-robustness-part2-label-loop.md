# Robustness part 2: the label loop — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Measure, against the benchmark of part 1, what the auto-labeller does with every real can, let the labeller use a better detector than the live one, and keep benchmark frames out of training.

**Architecture:** One new read-only command (`label_audit`) that runs the labeller's own code (`_segment_inputs`, `frame_labels`) on benchmark frames and reports each can's fate. Four small options on existing commands, all off unless given: `propose --also-frames/--only-also`, `slide_dataset build --bench`, the loop settings `label_release` and `bench_file`, and `bench_predict --train-frames` with a matching re-tag in `bench_eval`. Added while the plan ran (Task 6): `auto_label_review export --proposals`, which gives each review answer to the can at its place, because a labeller with another source A numbers the cans differently.

**Tech Stack:** Python 3.12, pytest, ruff (120 columns), numpy and OpenCV where the touched module already uses them. No new dependency.

**Spec:** `docs/superpowers/specs/2026-12-09-robustness-part2-label-loop-design.md` (Vietnamese). Sections 5.1 to 5.5 are the code; 5.6 is the operations part the controller runs.

## Global Constraints

- Every existing command keeps its behaviour and its output bytes when none of the new options is given. The settings keys `label_release` and `bench_file` are absent by default: do not add them to `training/store_view/cameras/CAM-S01-A.json`.
- Do not edit `training/store_view/slide_gate.py`, `training/store_view/auto_label.py`, `backend/`, `frontend/`, `server/`.
- No LLM or agent call in any command.
- `ops/cycle.py` imports neither numpy nor cv2 (a test checks it): it only passes paths.
- No new dependency. Python 3.12. `ruff check` and `ruff format --check` pass at 120 columns on every touched file.
- Never read or print a `worker.env` file.
- Run tests from the worktree root with `/c/Users/huyho/milk_wt/label-studio/.venv/Scripts/python.exe -m pytest -q -p no:cacheprovider <files>`.
- Commit with `git -c user.name="Nguyen Huy Hoang" -c user.email="193206418+Protein-17012006@users.noreply.github.com" commit`. The message starts with `Labels:` and ends with the line `Co-Authored-By: Claude Fable 5.2 <noreply@anthropic.com>`. Never push.
- Each task also updates the module text (the docstring at the top of the file) of every command it changes: the new option and one sentence on what it does.

## Review Focus

1. `--also-frames` names an id that is on no disk or in no segment: it is ignored, nothing crashes, and with `--only-also` a segment holding only such ids is not proposed. (Task 1)
2. A benchmark frame the labeller never writes (no segment, a night or transient segment, not in the proposal's sample, a `too_short` segment) is `unused` with its reason, never `background`: counting it as background would inflate "taught as background". (Task 2)
3. A label centred outside the kept region plus 40 px is dropped before matching: it makes no can `labelled` and counts on no side of the label tally. (Task 2)
4. `label_release` names a release that is missing or sets no `MILK_SLIDE_WEIGHTS`: the run fails at the propose step and never falls back to the live weights. (Task 4)
5. A prediction file without `train_days` scored next to one that has it: the union still holds the benchmark header's days; when no file has the key the tables are byte-identical to today's. (Task 5)
6. A review answer whose can the new proposals do not hold is left out, never kept under its old id (it would land on another can); on the proposals that were reviewed the placed file equals the unplaced one. (Task 6)

## File Structure

| File | Change |
|---|---|
| `training/store_view/bench_manifest.py` | new `capture_ids(path)` |
| `training/store_view/auto_label_run.py` | `propose(..., also, only_also)`, `--also-frames`, `--only-also` |
| `training/store_view/label_audit.py` | new command |
| `training/store_view/slide_dataset.py` | `build(..., bench)`, `check(..., bench)`, `--bench` |
| `ops/cycle.py` | `label_release`, `bench_file`; `places_answers` (Task 6) |
| `training/store_view/auto_label_review.py` | `placed(review, audits, proposals)`, `export --proposals` (Task 6) |
| `training/store_view/bench_predict.py` | `--train-frames`, `train_days` in the prediction file |
| `training/store_view/bench_eval.py` | exposure tags recomputed from `train_days` |
| `tests/test_label_audit.py` | new |
| `tests/test_store_view_bench_manifest.py`, `tests/test_auto_label_run.py`, `tests/test_slide_dataset.py`, `tests/test_ops_cycle.py`, `tests/test_store_view_bench_predict.py`, `tests/test_store_view_bench_tables.py`, `tests/test_auto_label_review.py` | new tests |

---

### Task 1: `capture_ids` and `propose --also-frames`

**Files:**
- Modify: `training/store_view/bench_manifest.py`, `training/store_view/auto_label_run.py`
- Test: `tests/test_store_view_bench_manifest.py`, `tests/test_auto_label_run.py`

**Interfaces:**
- Produces: `bench_manifest.capture_ids(path: Path) -> list[str]`. Tasks 3 and 5 use it.
- Produces: `propose(segments, frames_dir, sources, gallery, split, per_segment, out, until=None, keyframes=None, now=datetime.now, also: frozenset[str] = frozenset(), only_also: bool = False) -> Counter`.

- [ ] **Step 1: Write the failing tests**

In `tests/test_store_view_bench_manifest.py`:

```python
def test_capture_ids_reads_a_list_a_benchmark_file_and_a_readme(tmp_path):
    (tmp_path / "l.json").write_text(json.dumps(["B", "A", "B"]))
    (tmp_path / "b.json").write_text(json.dumps({"records": [{"capture_id": "A"}, {"capture_id": "C"}]}))
    (tmp_path / "r.json").write_text(json.dumps({"counts": {}, "frames": ["D", "A"]}))
    (tmp_path / "x.json").write_text(json.dumps({"boxes": {}}))
    assert capture_ids(tmp_path / "l.json") == ["B", "A"]
    assert capture_ids(tmp_path / "b.json") == ["A", "C"]
    assert capture_ids(tmp_path / "r.json") == ["D", "A"]
    with pytest.raises(ValueError, match="x.json"):
        capture_ids(tmp_path / "x.json")
```

In `tests/test_auto_label_run.py` (the helpers `propose_setup`, `FakeSources`, `gallery` are already there; `propose_setup(tmp_path, n)` makes `n` train day segments `seg-k` with the six members `SkF0..SkF5`):

```python
def frames_of(out, seg="seg-1"):
    return json.loads((out / f"{seg}.json").read_text())["frames"]


def test_also_frames_join_the_sample_and_the_sample_keeps_its_size(tmp_path):
    segments, frames, out = propose_setup(tmp_path, 1)
    propose(segments, frames, FakeSources(), gallery(), "train", 3, out, also=frozenset({"S1F1", "S1F4", "nowhere"}))
    assert frames_of(out) == ["S1F0", "S1F1", "S1F4"]


def test_a_scoring_frame_named_by_also_frames_is_sampled(tmp_path):
    segments, frames, out = propose_setup(tmp_path, 1)
    row = {"capture_id": "S1F2", "audit_ids": ["AUD-CAM-S01-A-20261124-08"]}
    (frames / "manifest.jsonl").write_text(json.dumps(row) + "\n")
    propose(segments, frames, FakeSources(), gallery(), "train", 30, out, also=frozenset({"S1F2"}))
    assert frames_of(out) == [f"S1F{i}" for i in range(6)]


def test_more_also_frames_than_the_sample_size_are_all_kept(tmp_path):
    segments, frames, out = propose_setup(tmp_path, 1)
    also = frozenset(f"S1F{i}" for i in range(5))
    propose(segments, frames, FakeSources(), gallery(), "train", 3, out, also=also)
    assert frames_of(out) == sorted(also)


def test_only_also_proposes_just_the_segments_that_hold_such_a_frame(tmp_path):
    segments, frames, out = propose_setup(tmp_path, 3)
    also = frozenset({"S2F0", "gone"})
    propose(segments, frames, FakeSources(), gallery(), "train", 30, out, also=also, only_also=True)
    assert sorted(p.name for p in out.glob("seg-*.json")) == ["seg-2.json"]


def test_without_also_frames_the_sample_is_the_one_of_before(tmp_path):
    segments, frames, out = propose_setup(tmp_path, 1)
    propose(segments, frames, FakeSources(), gallery(), "train", 4, out)
    assert frames_of(out) == spread([f"S1F{i}" for i in range(6)], 4)


def test_only_also_without_also_frames_is_refused_before_any_model_loads(tmp_path):
    args = ["propose", "--config", "c", "--segments", "s", "--frames", "f", "--prompts-from", "p", "--gallery", "g"]
    args += ["--slide-weights", "w", "--yoloe", "y", "--out", str(tmp_path / "o"), "--split", "train", "--only-also"]
    with pytest.raises(SystemExit, match="--only-also needs --also-frames"):
        main(args)
```

(`spread` is `training.store_view.dataset.spread`.)

- [ ] **Step 2: Run them and see them fail**

Run: `pytest tests/test_store_view_bench_manifest.py tests/test_auto_label_run.py -k "capture_ids or also"`
Expected: FAIL (`capture_ids` is not defined; `propose()` got an unexpected keyword argument `also`).

- [ ] **Step 3: Implement `capture_ids(path: Path) -> list[str]` in `bench_manifest.py`**

A JSON list of strings: those ids, each once, in their order. A dict with a `records` list: each record's `capture_id`. A dict with a `frames` list of strings (a dataset `README.json`): those. Anything else: `ValueError(f"{path}: not a list of capture ids, a benchmark file or a dataset README")`. It does not call `validate()`.

- [ ] **Step 4: Implement the sample in `propose`**

Replace the one sampling line. With `on_disk = [c for c in seg["members"] if c in paths]`: `extra` are the members of `on_disk` in `also` (scoring frames included); `rest = spread([c for c in on_disk if c not in also and c not in scoring], max(per_segment - len(extra), 0))`; the sample is the members of `on_disk` that are in `extra` or `rest`, in the segment's order. With `only_also` a segment whose `extra` is empty is skipped, before the already-proposed check. With an empty `also` the sample must equal today's.

- [ ] **Step 5: Add the two options to the `propose` parser and its handler**

`--also-frames FILE` (`type=Path`; read with `capture_ids`, a `ValueError` or `OSError` becomes `SystemExit(f"propose: {exc}")`) and `--only-also` (`store_true`). `--only-also` without `--also-frames` is `SystemExit("propose: --only-also needs --also-frames")`. Both checks run before any model or file is loaded.

- [ ] **Step 6: Run the tests**

Run: `pytest tests/test_store_view_bench_manifest.py tests/test_auto_label_run.py`
Expected: PASS, all of both files.

- [ ] **Step 7: Commit**

```bash
git add training/store_view/bench_manifest.py training/store_view/auto_label_run.py tests/test_store_view_bench_manifest.py tests/test_auto_label_run.py
git commit -m "Labels: propose can take named frames into its sample (--also-frames)"
```

---

### Task 2: the label audit

**Files:**
- Create: `training/store_view/label_audit.py`
- Test: `tests/test_label_audit.py`

**Interfaces:**
- Consumes (all exist): `auto_label_run._segment_inputs(args) -> LabelInputs` and its dataclasses `LabelInputs(class_order, rows, points, review, reused, scoring, paths, segments)` and `SegmentInput(segment, proposal, decisions, changed, own_missed, missed, judged)`; `auto_label_labels.frame_labels(capture_id, tracks, decisions, class_order, missed, judged=..., mask_ghosts=...) -> (lines, masks)` with masks as `(x, y, w, h)` and `FRAME_SIZE`; `labels.from_yolo(lines, w, h) -> [(cls, (x, y, w, h))]`; `bench_manifest.load`; `bench_eval.Can`, `unit_of`, `match_cans`, `slices_of`, `_slices`, `_where`, `_in_region`; `slide_gate._centre`, `_inside`; `auto_label.Track` (`id`, `box`, `box_in(capture_id)`) and `Decision(status, sku, reason)`.
- Produces: `python -m training.store_view.label_audit`, and

```python
STATUSES = ("labelled", "greyed", "background", "outside", "unused")
MARGIN = 40  # the dataset build keeps a label and the pixels this far outside the region


@dataclass(frozen=True)
class Fate:
    can: Can  # found = the can has a label; named = that label's flavour
    status: str  # one of STATUSES
    reason: str | None  # unused: why; greyed and background: "<status>:<reason>" of the covering track, or "no_track"


def frame_fates(
    record: dict,
    lines: list[str],
    masks: list[tuple[int, int, int, int]],
    tracks: list[Track],
    decisions: dict[str, Decision],
    class_order: list[str],
    keep: tuple[int, int, int, int],
    bench_region: list[int] | None,
) -> tuple[list[Fate], Counter]: ...
def audit(
    records: list[dict],
    inputs: LabelInputs,
    segments: list[dict],
    keep: tuple[int, int, int, int],
    bench_region: list[int] | None,
    mask_ghosts: bool,
) -> tuple[list[Fate], Counter]: ...
def table(fates: list[Fate]) -> dict[str, dict]: ...
def blame(fates: list[Fate]) -> dict[str, dict[str, int]]: ...
def main(argv: list[str] | None = None) -> int: ...
```

**The rules (spec 5.1), which the tests pin:**

`frame_fates` is one audited frame. The labels are `from_yolo(lines, *FRAME_SIZE)`; a label whose centre lies outside `keep` grown by `MARGIN` on every side is dropped. The rest go to `match_cans` as `(box, 1.0, class_order[cls])`, in the order of `lines`, against `[unit_of(u) for u in record["units"]]`. Each can unit gets the first status that holds:

1. `outside`: its place (`_where`: the centre of its box, else its point) is outside `keep` grown by `MARGIN`.
2. `labelled`: `match_cans` gave it a label; `named` is that label's flavour. `Can.found` is True for this status only.
3. `greyed`: its place is inside a mask.
4. `background`.

A `greyed` or `background` can gets the reason of the track that covers it: a track covers the can when its area on this frame (`box_in(capture_id)`, else `box`) contains the can's place; of several, the smallest area, then the first in `tracks`. The reason is `f"{d.status}:{d.reason}"` of that track's decision, `"undecided"` when it has none, `"no_track"` when no track covers the can.

The second return value counts the kept labels: `on_can` (matched), `off_can` (an extra of `match_cans` on a `complete` record with its centre in `bench_region`), `unverified` (any other extra), `on_ignore` (the rest: unmatched, on an ignore unit).

`audit` is every record that holds a can, in the records' order. A record is audited when its capture id is in the `frames` of one `SegmentInput.proposal` and none of that item's decisions has the status `too_short`; then it calls `frame_labels(cid, p["tracks"], item.decisions, inputs.class_order, item.missed, judged=[row.box for row in item.judged], mask_ghosts=mask_ghosts)` and `frame_fates` with `item.decisions`. Otherwise every can of the record is `unused` with the first reason that holds: `too_short` (a member of the segment of an item that has a `too_short` decision, sampled or not: `labels` drops the whole segment); `not_sampled` (a member of another `kind == "day"` segment of `segments`, with or without a proposal); `kind:<kind>` (a member of a segment of another kind); `no_segment`. A record without a can gives no fate, but when it is audited its labels are counted. It never looks at the segment's split or at scoring frames.

`table` has one row per slice of `bench_eval._slices(fates, can_of=lambda f: f.can)`: `days`, `episodes`, `cans`, one count per status of `STATUSES`, `flavour_known` (labelled cans whose `can.sku` is not None) and `flavour_right` (of those, `can.named == can.sku`). No fates give `{}`. `blame` is `{"greyed": {reason: n}, "background": {reason: n}}`, each sorted by count, largest first, then by reason.

`main` takes the options of `auto_label_run labels` except `--out` (`--config`, `--group` default `slide`, `--segments`, `--frames`, `--proposals`, `--truth`, `--rows`, `--missed`, `--review`, `--class-order`, `--mask-ghosts`) plus `--bench` (required), `--region x0,y0,x1,y1` (required, the kept region), `--name` (required), `--out DIR` (required), `--sealed`. It sets `args.command = "label_audit"` before calling `_segment_inputs`. It audits the `dev` records, or with `--sealed` the `sealed` ones, and writes `audit-<name>.json` and `audit-<name>.md` (`-sealed` appended to the stem with `--sealed`) into `--out`:

```python
{"name": ..., "bench": {"sha256": ..., "set": "dev", "records": <records audited or unused that hold a can>},
 "proposals": str(args.proposals), "mask_ghosts": bool, "region": [x0, y0, x1, y1],
 "slices": table(fates), "blame": blame(fates), "unused": {reason: n}, "labels": dict(label_counts)}
```

The Markdown holds the same four blocks as tables and ends with the three limits of spec 5.1 as plain sentences (the 60% window clip is not modelled; people's answers only exist for the days they cover; the audit sample differs from the real one by the benchmark frames). It writes no image and no label file. Returns 0.

- [ ] **Step 1: Write the failing tests** in `tests/test_label_audit.py`

Shared values: `CID = "CAP-S01-20261204-100000"`, `KEEP = (0, 0, 400, 400)`, `ORDER = ["original145", "sourcream150", "cheese145", "hot160"]`, a can unit `can(box=(100, 100, 40, 80), sku="cheese145", tier="lower")` in the record layout of `bench_manifest` (`box`, `point`, `sku`, `can`, `ignore`, `tier`, `visible`, `tags`), `rec(units, complete=True, cid=CID)` a record of `cid` on day `2026-12-04`, hour 10, episode `seg-1`, set `dev`, and `track(tid, box, seen=True, cid=CID)` a `Track` whose `seen` holds `{cid: {"B": Proposal("B", box, 0.8, None)}}` when `seen`. A helper `fates(record, tracks, decisions, mask_ghosts=False, keep=KEEP, region=None)` calls the real `frame_labels` then `frame_fates`.

```python
def test_an_accepted_can_with_its_own_box_is_labelled_with_the_labels_flavour():
    got, labels = fates(rec([can()]), [track("t0", (100, 100, 40, 80))], {"t0": Decision("accept", "hot160", "agree")})
    assert [(f.status, f.reason, f.can.found, f.can.named) for f in got] == [("labelled", None, True, "hot160")]
    assert labels == {"on_can": 1}


def test_a_can_in_review_is_greyed_and_blames_its_track():
    got, labels = fates(
        rec([can()]), [track("t0", (100, 100, 40, 80))], {"t0": Decision("review", None, "no_A_flavour")}
    )
    assert [(f.status, f.reason, f.can.found) for f in got] == [("greyed", "review:no_A_flavour", False)]
    assert not labels


def test_a_ghost_is_background_until_ghosts_are_masked():
    tracks, decisions = [track("t0", (100, 100, 40, 80), seen=False)], {"t0": Decision("drop", None, "ghost")}
    assert [(f.status, f.reason) for f in fates(rec([can()]), tracks, decisions)[0]] == [("background", "drop:ghost")]
    masked = fates(rec([can()]), tracks, decisions, mask_ghosts=True)[0]
    assert [(f.status, f.reason) for f in masked] == [("greyed", "drop:ghost")]


def test_a_can_no_track_covers_is_background_with_no_track():
    got, _ = fates(rec([can()]), [track("t0", (300, 300, 40, 80))], {"t0": Decision("review", None, "weak")})
    assert [(f.status, f.reason) for f in got] == [("background", "no_track")]


def test_a_can_outside_the_kept_region_is_outside_and_its_label_is_dropped():
    far = can(box=(500, 500, 40, 80))
    got, labels = fates(rec([far]), [track("t0", (500, 500, 40, 80))], {"t0": Decision("accept", "hot160", "agree")})
    assert [(f.status, f.can.found) for f in got] == [("outside", False)] and not labels


def test_a_can_within_the_margin_is_still_inside():
    near = can(box=(400, 100, 40, 80))  # centre x = 420, inside 400 + 40
    got, _ = fates(rec([near]), [track("t0", (400, 100, 40, 80))], {"t0": Decision("accept", "hot160", "agree")})
    assert got[0].status == "labelled"


def test_the_smallest_covering_track_takes_the_blame():
    tracks = [track("big", (60, 60, 200, 200), seen=False), track("small", (90, 90, 60, 100))]
    decisions = {"big": Decision("drop", None, "ghost"), "small": Decision("review", None, "weak")}
    assert fates(rec([can()]), tracks, decisions)[0][0].reason == "review:weak"


def test_a_label_on_no_can_is_off_can_only_on_a_complete_frame_inside_the_bench_region():
    tracks, decisions = [track("t0", (300, 300, 40, 80))], {"t0": Decision("accept", "hot160", "agree")}
    assert fates(rec([can()]), tracks, decisions, region=[0, 0, 400, 400])[1] == {"off_can": 1}
    assert fates(rec([can()], complete=False), tracks, decisions, region=[0, 0, 400, 400])[1] == {"unverified": 1}
    assert fates(rec([can()]), tracks, decisions, region=[0, 0, 200, 200])[1] == {"unverified": 1}
    other = {**can(box=(300, 300, 40, 80)), "can": False, "ignore": True, "sku": None}
    assert fates(rec([can(), other]), tracks, decisions, region=[0, 0, 400, 400])[1] == {"on_ignore": 1}


def test_frames_the_labeller_never_writes_are_unused_with_the_reason():
    day = {"id": "seg-1", "kind": "day", "split": "holdout", "members": ["IN", "OUT"]}
    short = {"id": "seg-2", "kind": "day", "split": "train", "members": ["SHORT"]}
    night = {"id": "seg-3", "kind": "negative", "split": "train", "members": ["NIGHT"]}
    bare = {"id": "seg-4", "kind": "day", "split": "train", "members": ["BARE"]}
    items = [
        item(
            day,
            frames=["IN"],
            tracks=[track("t0", (100, 100, 40, 80), cid="IN")],
            decisions={"t0": Decision("accept", "hot160", "agree")},
        ),
        item(
            short,
            frames=["SHORT"],
            tracks=[track("t1", (100, 100, 40, 80), cid="SHORT")],
            decisions={"t1": Decision("too_short", None, "frames")},
        ),
    ]
    records = [rec([can()], cid=c) for c in ("IN", "OUT", "SHORT", "NIGHT", "BARE", "LOST")]
    got, _ = audit(records, inputs(items), [day, short, night, bare], KEEP, None, False)
    assert [(f.can.capture_id, f.status, f.reason) for f in got] == [
        ("IN", "labelled", None),  # a held-out segment is audited like any other
        ("OUT", "unused", "not_sampled"),
        ("SHORT", "unused", "too_short"),
        ("NIGHT", "unused", "kind:negative"),
        ("BARE", "unused", "not_sampled"),
        ("LOST", "unused", "no_segment"),
    ]


def test_table_counts_each_status_per_slice_and_the_flavour_of_the_labels():
    rows = [
        ("labelled", "cheese145", "cheese145"),
        ("labelled", "cheese145", "hot160"),
        ("labelled", None, "hot160"),
        ("greyed", "cheese145", None),
        ("background", "cheese145", None),
        ("unused", "cheese145", None),
    ]
    got = table([fate(status, sku, named, tier="lower") for status, sku, named in rows])
    assert list(got)[0] == "all" and got["all"] == got["tier:lower"]
    assert {k: got["all"][k] for k in (*STATUSES, "cans", "days", "episodes", "flavour_known", "flavour_right")} == {
        "labelled": 3, "greyed": 1, "background": 1, "outside": 0, "unused": 1, "cans": 6, "days": 1, "episodes": 1,
        "flavour_known": 2, "flavour_right": 1}  # fmt: skip


def test_blame_groups_the_unlabelled_cans_by_their_tracks_decision():
    got = blame(
        [
            fate("greyed", reason="review:weak"),
            fate("background", reason="drop:ghost"),
            fate("background", reason="drop:ghost"),
            fate("background", reason="no_track"),
            fate("labelled"),
        ]
    )
    assert got == {"greyed": {"review:weak": 1}, "background": {"drop:ghost": 2, "no_track": 1}}
    assert list(got["background"]) == ["drop:ghost", "no_track"]


def test_the_command_writes_the_two_files_and_nothing_else(tmp_path):
    out = run_audit(tmp_path, "--name", "v3")  # one frame, one accepted can on the benchmark's one can
    assert sorted(p.name for p in out.iterdir()) == ["audit-v3.json", "audit-v3.md"]
    data = json.loads((out / "audit-v3.json").read_text(encoding="utf-8"))
    assert data["slices"]["all"]["labelled"] == 1 and data["labels"] == {"on_can": 1}
    assert data["mask_ghosts"] is False and data["bench"]["set"] == "dev" and len(data["bench"]["sha256"]) == 64
    assert "60%" in (out / "audit-v3.md").read_text(encoding="utf-8")
    sealed = run_audit(tmp_path, "--name", "v3", "--sealed")
    assert json.loads((sealed / "audit-v3-sealed.json").read_text(encoding="utf-8"))["slices"] == {}
```

The helpers `item(segment, frames, tracks, decisions)` (a `SegmentInput` with empty `changed`, `own_missed`, `missed`, `judged` and a proposal dict `{"segment", "frames", "tracks", "decisions"}`), `inputs(items)` (a `LabelInputs` with `ORDER` and empty people's files), `fate(status, sku="cheese145", named=None, tier=None, reason=None)` and `run_audit(tmp_path, *extra)` are written in the test file. `run_audit` builds, in `tmp_path`: a frame `frames/2026-12-04/<CID>.jpg` with `frames/manifest.jsonl`, a camera config with the group `slide` (`region [0, 0, 400, 400]`, `classes` = `ORDER`, `prompts {"source": "truth", "keyframes": []}`), `segments.json` with one day segment holding `CID`, `truth.json` = `{}`, a proposal file `props/seg-1.json` written with `auto_label_run._track_json`, and a `bench.json` that `bench_manifest.load` accepts with one complete `dev` record of `CID`; it calls `main([...])`, asserts it returned 0, and returns the `--out` folder (`tmp_path / "audit"`, or `tmp_path / "audit-sealed"` when `--sealed` is among `extra`).

- [ ] **Step 2: Run them and see them fail**

Run: `pytest tests/test_label_audit.py`
Expected: FAIL (`No module named 'training.store_view.label_audit'`).

- [ ] **Step 3: Implement `label_audit.py`** with the interfaces and rules above. The module text names the command line, says it is a what-if on the labeller's output that writes no label, and lists the statuses.

- [ ] **Step 4: Run the tests**

Run: `pytest tests/test_label_audit.py tests/test_auto_label_run.py tests/test_auto_label_labels.py`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add training/store_view/label_audit.py tests/test_label_audit.py
git commit -m "Labels: audit what the labeller does with each benchmark can"
```

---

### Task 3: benchmark frames never enter a training set

**Files:**
- Modify: `training/store_view/slide_dataset.py`
- Test: `tests/test_slide_dataset.py`

**Interfaces:**
- Consumes: `bench_manifest.capture_ids(path: Path) -> list[str]` (Task 1).
- Produces: `build(..., margin: int = 40, bench: frozenset[str] = frozenset()) -> dict`; `check(..., strict_synthetic: bool = False, bench: frozenset[str] = frozenset()) -> list[str]`; `slide_dataset build --bench FILE`. Task 4 passes `--bench`.

- [ ] **Step 1: Write the failing tests** (the helpers `_setup`, `_seg`, `REGION`, `NAMES`, `_build_cli` are in the file)

```python
def test_build_leaves_out_benchmark_frames_labelled_or_negative(tmp_path):
    frames, labels, _ = _setup(tmp_path, ["CAP-1", "CAP-2", "CAP-3", "CAP-4"])
    summary = sd.build(labels, [_seg("seg-1", ["CAP-1", "CAP-2"])], frames, REGION, ["CAP-3", "CAP-4"], [], NAMES,
                       tmp_path / "out", share=0, bench=frozenset({"CAP-2", "CAP-4"}))  # fmt: skip
    assert summary["frames"] == ["CAP-1", "CAP-3"] and summary["counts"]["skipped_bench"] == 2


def test_without_a_benchmark_file_the_counts_have_no_bench_key(tmp_path):
    frames, labels, _ = _setup(tmp_path, ["CAP-1"])
    summary = sd.build(labels, [_seg("seg-1", ["CAP-1"])], frames, REGION, [], [], NAMES, tmp_path / "out", share=0)
    assert "skipped_bench" not in summary["counts"]


def test_check_fails_on_a_benchmark_frame():
    summary = {"frames": ["CAP-1", "CAP-2"], "boxes_per_class": dict.fromkeys(NAMES, 5),
               "synthetic_boxes_per_class": {}}  # fmt: skip
    ts = dict.fromkeys(["CAP-1", "CAP-2"], "2026-11-20T10:00:00+07:00")
    errors = sd.check(summary, None, set(), lambda t: False, ts, NAMES, bench=frozenset({"CAP-2"}))
    assert errors == ["CAP-2 is a benchmark frame"]


def test_the_build_command_takes_a_benchmark_file(tmp_path):
    (tmp_path / "bench.json").write_text(json.dumps({"records": [{"capture_id": "CAP-1"}]}))
    readme, check = _build_cli(tmp_path, "--names", ",".join(NAMES), "--bench", str(tmp_path / "bench.json"))
    assert readme["frames"] == [] and readme["counts"]["skipped_bench"] == 1
    assert check == [f"class {name} has no box" for name in NAMES]


def test_the_build_command_refuses_a_benchmark_file_it_cannot_read_before_it_clears_anything(tmp_path):
    names = ["--names", ",".join(NAMES)]
    readme, _ = _build_cli(tmp_path, *names)
    (tmp_path / "bad.json").write_text("{}")
    args = ["build", "--labels", str(tmp_path / "labels"), "--segments-dir", str(tmp_path / "segments")]
    args += ["--frames", str(tmp_path / "frames"), "--region", ",".join(map(str, REGION))]
    args += ["--negatives-dir", str(tmp_path / "none"), "--out", str(tmp_path / "out"), *names]
    with pytest.raises(SystemExit, match="bad.json"):
        sd.main([*args, "--bench", str(tmp_path / "bad.json")])
    assert json.loads((tmp_path / "out" / "README.json").read_text()) == readme
```

- [ ] **Step 2: Run them and see them fail**

Run: `pytest tests/test_slide_dataset.py -k "bench"`
Expected: FAIL (`build()` got an unexpected keyword argument `bench`).

- [ ] **Step 3: Implement**

In `build`, `allowed(cid)` returns False for a frame in `bench`, right after the scoring test, counting `skipped_bench` (so both labelled frames and negatives are covered; the key appears only when a frame was skipped). In `check`, a frame of `summary["frames"]` that is in `bench` adds `f"{cid} is a benchmark frame"` as the first branch of the per-frame chain. `--bench FILE` on the `build` parser; `_build` reads it with `capture_ids` before it calls `build` (a `ValueError` or `OSError` is `SystemExit(f"build: {exc}")`, so nothing is cleared), and passes the set to both `build` and `check`.

- [ ] **Step 4: Run the tests**

Run: `pytest tests/test_slide_dataset.py`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add training/store_view/slide_dataset.py tests/test_slide_dataset.py
git commit -m "Labels: the dataset build leaves benchmark frames out (--bench)"
```

---

### Task 4: the loop's settings `label_release` and `bench_file`

**Files:**
- Modify: `ops/cycle.py`
- Test: `tests/test_ops_cycle.py`

**Interfaces:**
- Consumes: `slide_dataset build --bench FILE` (Task 3); `cycle.release_weights(layout, release_id) -> str` (raises `ValueError` when the release sets no `MILK_SLIDE_WEIGHTS`; `release.load_release` raises for a missing release); `_attempt` already turns an exception of a step's argument builder into a failed run.
- Produces: `cycle.label_weights(layout: Layout, settings: dict) -> str` and `cycle.proposals_dir(layout: Layout, settings: dict, suffix: str) -> Path`.

- [ ] **Step 1: Write the failing tests** (`make_layout`, `Steps`, `flags`, `at`, `writes`, `write_release`, `SETTINGS`, `LIVE`, `RUN_ID`, `NAMES`, `NIGHT1` are in the file)

```python
LABELLER = "long-store-v1-det+slide-v4real-20261208"
LABELLER_WEIGHTS = "C:/Users/huyho/Datagent/releases/long-store-v1-det+slide-v4real-20261208/slide.pt"


def labeller_layout(tmp_path, env=None):
    layout = make_layout(tmp_path)
    env = {"MILK_PIPELINE": "long+slide", "MILK_SLIDE_WEIGHTS": LABELLER_WEIGHTS} if env is None else env
    write_release(layout.releases, LABELLER, env=env, kind="baseline")
    return layout


def test_the_proposers_use_the_label_release_and_its_own_folders(tmp_path):
    layout = labeller_layout(tmp_path)
    steps = Steps(layout)
    cycle.run_stage(layout, RUN_ID, 1, {**SETTINGS, "label_release": LABELLER}, call=steps, now=at(NIGHT1))
    proposals = layout.training / "proposals"
    train, holdout = flags(steps.argv("propose_train")), flags(steps.argv("propose_holdout"))
    assert train["--slide-weights"] == holdout["--slide-weights"] == LABELLER_WEIGHTS
    assert train["--out"] == str(proposals / f"slide@{LABELLER}")
    assert holdout["--out"] == str(proposals / f"slide_holdout@{LABELLER}")
    assert flags(steps.argv("redecide_train"))["--proposals"] == train["--out"]
    assert flags(steps.argv("redecide_holdout"))["--proposals"] == holdout["--out"]
    assert flags(steps.argv("push"))["--model-version"] == LIVE  # people still review the live release's reading


@pytest.mark.parametrize("env", [{"MILK_PIPELINE": "long+slide"}, "missing"])
def test_a_label_release_without_slide_weights_fails_the_run_and_never_uses_the_live_ones(tmp_path, env):
    layout = make_layout(tmp_path) if env == "missing" else labeller_layout(tmp_path, env)
    steps = Steps(layout)
    state = cycle.run_stage(layout, RUN_ID, 1, {**SETTINGS, "label_release": LABELLER}, call=steps, now=at(NIGHT1))
    assert (state.status, state.step) == ("failed", "propose_train") and "propose_train" not in steps.names
    assert LABELLER in state.error


def test_dataset_passes_the_benchmark_file_only_when_the_settings_name_it(tmp_path):
    layout = make_layout(tmp_path)
    writes("names.json", NAMES)(layout.runs / RUN_ID)
    state = replace(read_run(layout, RUN_ID), base_release=LIVE)
    assert "--bench" not in flags(cycle._dataset(layout, state, SETTINGS))
    relative = flags(cycle._dataset(layout, state, {**SETTINGS, "bench_file": "_robust_bench/bench.json"}))
    assert relative["--bench"] == str(layout.root / "_robust_bench" / "bench.json")
    assert list(relative)[-1] == "--out"


def test_the_run_record_names_the_label_release(tmp_path):
    layout = labeller_layout(tmp_path)
    state = read_run(layout, RUN_ID)
    assert "label_release" not in json.loads(cycle.write_run_record(layout, state, "abc").read_text(encoding="utf-8"))
    layout.settings_file.write_text(json.dumps({"label_release": LABELLER}), encoding="utf-8")
    assert (
        json.loads(cycle.write_run_record(layout, state, "abc").read_text(encoding="utf-8"))["label_release"]
        == LABELLER
    )
```

Extend `test_every_command_parses_with_its_own_cli` so that the stage 2 run uses settings with `"bench_file": "bench.json"` (pass them to `cycle.run_stage` for that stage, as the first new test does), which proves the `dataset` argv parses with the real parser. If the missing-release error text does not name the release, make `label_weights` raise `ValueError(f"label_release {release_id}: {exc}")` so that it does.

- [ ] **Step 2: Run them and see them fail**

Run: `pytest tests/test_ops_cycle.py -k "label_release or benchmark_file or names_the_label"`
Expected: FAIL (the proposers still pass the live weights; `--bench` is not in the dataset argv).

- [ ] **Step 3: Implement**

`label_weights(layout, settings)`: `release_weights(layout, settings["label_release"])` when the setting is set and not empty, else `live_weights(layout)`. `proposals_dir(layout, settings, suffix)`: `layout.proposals / f"{settings['group']}{suffix}"`, with `@<label_release>` appended to the folder name when the setting is set. `_propose` uses both (suffix `""` for train, `"_holdout"` for holdout); `_redecide` reads `proposals_dir(layout, settings, suffix)`. `_dataset` adds `--bench str(layout.root / settings["bench_file"])` before `--out` when the setting is set (an absolute path stays as it is). `write_run_record` adds `label_release` to the record when the loaded settings have it. (Changed by the fix wave after the whole-branch review: the value is fixed in the run's state when stage 1 first starts, and every step and the record read it from there; see the spec, section 5.3.) Nothing else changes: with neither key the argv of every step is the one of today.

- [ ] **Step 4: Run the tests**

Run: `pytest tests/test_ops_cycle.py tests/test_ops_cycle_state.py tests/test_ops_cycle_result.py tests/test_ops_runner_cycle.py`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add ops/cycle.py tests/test_ops_cycle.py
git commit -m "Labels: the loop can label with a chosen release and keep benchmark frames out"
```

---

### Task 5: the benchmark knows which days a model trained on

**Files:**
- Modify: `training/store_view/bench_predict.py`, `training/store_view/bench_eval.py`
- Test: `tests/test_store_view_bench_predict.py`, `tests/test_store_view_bench_tables.py`

**Interfaces:**
- Consumes: `bench_manifest.capture_ids` (Task 1), `bench_manifest.day_hour(capture_id) -> (day, hour)`, `bench_manifest._exposure(capture_id, day, train_days: set[str]) -> "train-day" | "not-train-day"`.
- Produces: `bench_predict.train_days_of(path: Path) -> list[str]`; the key `train_days` in a prediction file made with `--train-frames`; `bench_eval.with_exposure(records: list[dict], train_days: set[str]) -> list[dict]`.

- [ ] **Step 1: Write the failing tests**

In `tests/test_store_view_bench_predict.py`:

```python
def test_train_days_are_the_days_of_the_frames_a_set_was_built_from(tmp_path):
    frames = ["CAP-S01-20261130-101500", "CAP-S01-20261122-235959", "CAP-S01-20261130-102000"]
    write(tmp_path / "README.json", {"counts": {}, "frames": frames})
    assert train_days_of(tmp_path / "README.json") == ["2026-11-22", "2026-11-30"]
    write(tmp_path / "odd.json", ["not-a-capture"])
    with pytest.raises(ValueError, match="not-a-capture"):
        train_days_of(tmp_path / "odd.json")
```

In `tests/test_store_view_bench_tables.py` (the helpers `record`, `unit`, `_bench`, `_stamped`, `main` are there):

```python
def _exposed(tmp_path, pred_days, header_days):
    """The exposure slices of a table over two days' frames, each tagged not-train-day when the file was made."""
    records = [record(f"CAP-S01-202612{d}-100000", [unit(box=[0, 0, 40, 40])], episode=f"e{d}") for d in ("04", "05")]
    for r in records:
        r["tags"] = ["shadow", "not-train-day"]
    bench = _bench(tmp_path, records, train_days=header_days)
    keys = {} if pred_days is None else {"train_days": pred_days}
    assert (
        main(
            ["table", "--bench", str(bench), "--pred", _stamped(tmp_path, records, "m", **keys), "--out", str(tmp_path)]
        )
        == 0
    )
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
```

- [ ] **Step 2: Run them and see them fail**

Run: `pytest tests/test_store_view_bench_predict.py tests/test_store_view_bench_tables.py -k "train_days or unseen or union or both_models"`
Expected: FAIL (`train_days_of` is not defined; no `train_days` in the table).

- [ ] **Step 3: Implement in `bench_predict.py`**

`train_days_of(path)`: the sorted days (`day_hour(cid)[0]`) of `capture_ids(path)`; an id that names no time raises the `ValueError` of `day_hour`, which names the id. `--train-frames FILE` (`type=Path`) on the parser; when given, the result dict gets `"train_days": train_days_of(args.train_frames)`, read before the model is loaded. Without the option the file has no such key.

- [ ] **Step 4: Implement in `bench_eval.py`**

`with_exposure(records, train_days)`: a copy of each record whose tags `train-day` and `not-train-day` are replaced, in place in the tag order, by `_exposure(r["capture_id"], r["day"], train_days)`; a record that carries neither tag gets the new one appended. In `main`, after the frames check: when at least one scored prediction file has the key `train_days`, the records are passed through `with_exposure` with the union of the benchmark header's `train_days` and every scored file's, and the written data gets `"train_days": sorted(union)` as its last key. When no file has the key, nothing is recomputed and no key is added. Do not add `train_days` to the keys of `_pred_of`: the provenance block of every written file keeps its shape.

- [ ] **Step 5: Run the tests**

Run: `pytest tests/test_store_view_bench_predict.py tests/test_store_view_bench_tables.py tests/test_store_view_bench_eval.py tests/test_store_view_bench_manifest.py`
Expected: PASS.

- [ ] **Step 6: Run the whole suite and the linters**

Run: `pytest -q -p no:cacheprovider`, then `ruff check` and `ruff format --check` on the four files of this task.
Expected: all tests pass (2003 passed before this plan, more now; 2 skipped); no lint or format finding.

- [ ] **Step 7: Commit**

```bash
git add training/store_view/bench_predict.py training/store_view/bench_eval.py tests/test_store_view_bench_predict.py tests/test_store_view_bench_tables.py
git commit -m "Labels: benchmark tables know which days each model trained on"
```

---

### Task 6: review answers follow their cans when the proposals are made again

Added on 09/12 while the plan ran (ledger ruling of 09/12 ~20:00). A review answer is stored by segment and track id, and a track id is the order in which `propose` first met the can (`<segment>-t<n>`). Proposals made again (another source A, another sample) number the cans differently, so an answer applied by id lands on another can. Measured on run 1507: 514 answers in 40 segments.

**Files:**
- Modify: `training/store_view/auto_label_review.py`, `ops/cycle.py`
- Test: `tests/test_auto_label_review.py`, `tests/test_ops_cycle.py`

**Interfaces:**
- Consumes: `auto_label_review.review_file(audits, classes, look_alikes) -> dict` (per segment `{"tracks": {track_id: answer}, "missed", "audit_id", "labeled_by"}`); a done review audit's `ai_boxes_json` (items with `track_id` and `box` `[x, y, w, h]`) and `capture_id` (the review frame); `auto_label_run.load_proposals(folder) -> list[dict]` (each `{"segment", "frames", "tracks": [Track], ...}`); `Track.box_in(capture_id)` and `Track.box`; `proposers._iou(a, b)`; the setting `label_release` and `cycle.proposals_dir` of Task 4.
- Produces:

```python
PLACE_IOU = 0.5  # an answer goes to the can whose box on the review frame overlaps the answered box at least this much


def placed(review: dict, audits: list[dict], proposals: list[dict]) -> tuple[dict, Counter]: ...
```

and `auto_label_review export --proposals DIR`, and `cycle.places_answers(layout: Layout, settings: dict) -> bool`.

**The rules, which the tests pin:**

`placed` returns the review file with every answer given to the can of `proposals` that lies where the person answered, and the counts. For each segment entry of `review`: its audit is the one of `audits` whose `audit_id` is the entry's `audit_id`; the answered box of a track id is the `box` of the item of that audit's `ai_boxes_json` with that `track_id`; the frame is the audit's `capture_id`. A track of the segment's proposal lies at an answered box when the IoU (`proposers._iou`) of that box and the track's box on the frame (`box_in(frame)`, else `box`) is at least `PLACE_IOU`. The pairs (answer, track) are taken from the highest IoU down (ties: the answer's order in the entry, then the track's order in the proposal); an answer and a track are each used once. The entry's `tracks` become `{<that track's id>: answer}` in the answers' own order; its other keys stay. Counts: `placed` (the answer found its can), `unplaced` (the segment has a proposal but no can lies there, or the audit has no box or no `capture_id` for the answer), `no_proposal` (every answer of a segment that has no proposal in `proposals`). An answer that is not placed is left out; it is never kept under its old id.

`export --proposals DIR` (`type=Path`): the review file is passed through `placed` with `load_proposals(DIR)` before it is written, and a second line is printed: `answers placed on <DIR>: <placed> placed, <unplaced> unplaced, <no_proposal> without a proposal`. It needs `--audits-file`: with `--table` it is `SystemExit("export: --proposals needs --audits-file")`, raised before boto3 is imported. Without `--proposals` the written file and the printed text are the ones of today.

`cycle.places_answers(layout, settings)`: True when `label_release` is set and not empty, or when a folder `<group>@<anything>` exists in `layout.proposals` (a label release was used on this machine before: the answers given then carry its ids, so going back to the live folder needs the placing too). `_review_export` adds `--proposals <the run's proposals folder>` (the folder the `queue`, `push` and `labels` steps read) at the end of its argv when `places_answers` is True. With neither, the argv is the one of today.

- [ ] **Step 1: Write the failing tests**

In `tests/test_auto_label_review.py` (the helpers `track`, `proposal`, `done`, `slide_config`, `write_proposal`, `FRAMES`, `SLIDE` are there; import `placed`):

```python
def moved_proposal():
    """The cans of proposal() found by another detector: the first two in the other order, the third gone, a new one."""
    tracks = [
        track("s-t0", (40.0, 10.0, 20.0, 40.0), ["F2", "F3"]),  # the can that was s-t1
        track("s-t1", (11.0, 10.0, 20.0, 40.0), FRAMES, "cheese145"),  # the can that was s-t0
        track("s-t2", (200.0, 10.0, 20.0, 40.0), FRAMES),
    ]
    return {"segment": "s", "keyframe": "F1", "split": "train", "frames": FRAMES, "tracks": tracks}


def answered(verdicts, aid="REV-CAM-S01-A-s", missed=()):
    return {**done(aid, verdicts, missed), "capture_id": "F2"}


def test_answers_follow_their_cans_into_proposals_made_again():
    audits = [
        answered(
            [
                {"box_id": 1, "verdict": "not_product"},
                {"box_id": 2, "verdict": "wrong_sku", "true_sku_id": "hot160", "blind": True},
                {"box_id": 3, "verdict": "out_of_scope"},
            ],
            missed=[{"sku_id": "hot160", "x": 5, "y": 6}],
        )
    ]
    review = review_file(audits, SLIDE, SLIDE)
    got, counts = placed(review, audits, [moved_proposal()])
    assert got["s"]["tracks"] == {"s-t1": {"verdict": "not_product"}, "s-t0": {"verdict": "sku", "sku": "hot160"}}
    assert list(got["s"]["tracks"]) == ["s-t1", "s-t0"] and counts == {"placed": 2, "unplaced": 1}
    assert {k: v for k, v in got["s"].items() if k != "tracks"} == {
        k: v for k, v in review["s"].items() if k != "tracks"
    }


def test_answers_stay_where_they_are_on_the_proposals_that_were_reviewed():
    audits = [answered([{"box_id": 1, "verdict": "not_product"}, {"box_id": 2, "verdict": "out_of_scope"}])]
    review = review_file(audits, SLIDE, SLIDE)
    got, counts = placed(review, audits, [proposal()])
    assert got == review and list(got["s"]["tracks"]) == list(review["s"]["tracks"]) and counts == {"placed": 2}


def test_a_can_not_seen_on_the_review_frame_is_found_by_its_usual_box():
    audits = [{**answered([{"box_id": 2, "verdict": "not_product"}]), "capture_id": "F1"}]  # s-t1 is not seen on F1
    got, counts = placed(review_file(audits, SLIDE, SLIDE), audits, [proposal()])
    assert got["s"]["tracks"] == {"s-t1": {"verdict": "not_product"}} and counts == {"placed": 1}


def test_two_answers_on_one_can_the_closer_takes_it():
    boxes = [
        {"box_id": 1, "track_id": "s-t0", "box": [10, 10, 20, 40]},
        {"box_id": 2, "track_id": "s-t1", "box": [14, 10, 20, 40]},
    ]
    verdicts = [{"box_id": 1, "verdict": "not_product"}, {"box_id": 2, "verdict": "out_of_scope"}]
    audit = {**answered(verdicts), "ai_boxes_json": json.dumps(boxes)}
    only = {**proposal(), "tracks": [track("n-t0", (13.0, 10.0, 20.0, 40.0), FRAMES)]}
    got, counts = placed(review_file([audit], SLIDE, SLIDE), [audit], [only])
    assert got["s"]["tracks"] == {"n-t0": {"verdict": "out_of_scope"}} and counts == {"placed": 1, "unplaced": 1}


def test_a_segment_without_a_proposal_gives_no_answer_and_keeps_its_missed_points():
    audits = [
        answered([{"box_id": 2, "verdict": "not_product"}], "REV-CAM-S01-A-old", [{"sku_id": "hot160", "x": 5, "y": 6}])
    ]
    got, counts = placed(review_file(audits, SLIDE, SLIDE), audits, [proposal()])
    assert got["old"]["tracks"] == {} and got["old"]["missed"] == [[5, 6]] and counts == {"no_proposal": 1}


def test_an_answer_without_a_frame_or_a_box_is_unplaced():
    audits = [done("REV-CAM-S01-A-s", [{"box_id": 2, "verdict": "not_product"}])]  # no capture_id
    got, counts = placed(review_file(audits, SLIDE, SLIDE), audits, [proposal()])
    assert got["s"]["tracks"] == {} and counts == {"unplaced": 1}


def test_export_places_the_answers_on_the_proposals_it_is_given(tmp_path, capsys):
    audits = [answered([{"box_id": 1, "verdict": "not_product"}, {"box_id": 3, "verdict": "out_of_scope"}])]
    (tmp_path / "audits.json").write_text(json.dumps(audits))
    write_proposal(tmp_path / "props", moved_proposal(), {})
    args = ["--audits-file", str(tmp_path / "audits.json"), "--config", str(slide_config(tmp_path))]
    main(["export", *args, "--out", str(tmp_path / "review.json"), "--proposals", str(tmp_path / "props")])
    assert json.loads((tmp_path / "review.json").read_text())["s"]["tracks"] == {"s-t1": {"verdict": "not_product"}}
    assert "1 placed, 1 unplaced, 0 without a proposal" in capsys.readouterr().out


def test_export_places_answers_only_from_an_audits_file(tmp_path, monkeypatch):
    def no_aws(*args, **kwargs):
        raise AssertionError("refused before AWS is reached")

    monkeypatch.setattr(boto3, "resource", no_aws)
    args = ["export", "--table", "audits", "--config", str(slide_config(tmp_path)), "--out", str(tmp_path / "r.json")]
    with pytest.raises(SystemExit, match="--proposals needs --audits-file"):
        main([*args, "--proposals", str(tmp_path)])
```

In `tests/test_ops_cycle.py` (with the helpers of Task 4's tests: `labeller_layout`, `LABELLER`, `SETTINGS`, `RUN_ID`, `flags`, `read_run`):

```python
def test_review_answers_are_placed_once_a_label_release_is_or_was_used(tmp_path):
    layout = labeller_layout(tmp_path)
    state = read_run(layout, RUN_ID)
    export = cycle._review_export("audits.json", "review_prev.json")
    read_by_queue = flags(cycle._queue(layout, state, SETTINGS))["--proposals"]
    assert "--proposals" not in flags(export(layout, state, SETTINGS))
    assert not cycle.places_answers(layout, SETTINGS)
    with_release = export(layout, state, {**SETTINGS, "label_release": LABELLER})
    assert flags(with_release)["--proposals"] == read_by_queue and with_release[-2] == "--proposals"
    (layout.proposals / f"{SETTINGS['group']}@{LABELLER}").mkdir(parents=True)
    assert flags(export(layout, state, SETTINGS))["--proposals"] == read_by_queue  # the way back is placed too
```

Extend `test_every_command_parses_with_its_own_cli` the way Task 4 extended it, so that one stage runs with `"label_release": LABELLER` in its settings and the `review_prev` argv with `--proposals` is parsed by the real `auto_label_review` parser. If a helper named above has another signature in the file, keep the assertions and adapt the call.

- [ ] **Step 2: Run them and see them fail**

Run: `pytest tests/test_auto_label_review.py tests/test_ops_cycle.py -k "placed or follow or stay_where or usual_box or closer or without_a_proposal or without_a_frame or places"`
Expected: FAIL (`placed` cannot be imported; `places_answers` is not defined).

- [ ] **Step 3: Implement `placed` and `export --proposals` in `auto_label_review.py`** by the rules above. The module text gets the new option and one sentence on why (track ids do not survive proposals made again).

- [ ] **Step 4: Implement `places_answers` and the `_review_export` change in `ops/cycle.py`.** `ops/cycle.py` still imports neither numpy nor cv2. The module text's sentence on `label_release` says that review answers are then placed by position.

- [ ] **Step 5: Run the tests**

Run: `pytest tests/test_auto_label_review.py tests/test_ops_cycle.py tests/test_ops_cycle_state.py tests/test_ops_cycle_result.py tests/test_ops_runner_cycle.py tests/test_auto_label_run.py`
Expected: PASS.

- [ ] **Step 6: Commit**

```bash
git add training/store_view/auto_label_review.py ops/cycle.py tests/test_auto_label_review.py tests/test_ops_cycle.py
git commit -m "Labels: review answers follow their cans when the proposals are made again"
```

---

## Operations (the controller runs these; no task brief)

On HUYHOANG, in `C:\Users\huyho\Datagent\_robust_bench\labels_p2\`, with the code copy `_robust_bench\milk_demo` refreshed from this branch. The loop's folders are read only; nothing is written to the backend.

- **V1.** Segment files: `_robust_bench\days\all.json` for the audit; a copy of the loop's `training\CAM-S01-A\segments\slide\` for labels v2.
- **V2.** `auto_label_run propose --also-frames bench.json --only-also` twice (`--split train` and `--split holdout` each), `--slide-weights` = v3 then v4real, the gallery of run 1507, out `audit_v3\` and `audit_v4real\`.
- **V3.** `label_audit` four times (v3 or v4real, with and without `--mask-ghosts`), `--region 818,113,1520,720`, people's rows and missed points of run 1507 (`rows2.json`, `missed2.json`) and no `--review`: review answers go by segment and track id, and the benchmark's day segments are cut differently from the loop's (35 of the 40 reviewed segment ids name other frames there). Read the four tables; report the fate table and the blame table.
- **V4.** Labels v2 on the loop's train segments: `propose` with v4real (timed), `redecide`, `auto_label_review export --audits-file <run 1507>/audits2.json --proposals <the redecided folder>` (Task 6: run 1507's `review.json` carries the ids of the old proposals), `mask-report`, `labels --mask-ghosts` with that review file, `slide_dataset build --bench`. Compare accepted tracks and boxes by band (y under 450, 450 to 550, from 550) with run 1507's labels.
- **V5.** Needs hoang's OK: one training night on labels v2, scored on the benchmark against the seed band.
