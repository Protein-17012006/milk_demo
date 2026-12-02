# Label Studio Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A labelling page where an answer a person gave for a can is kept for the rest of the day, only new or changed spots are asked, and the opening page lists the work most useful first.

**Architecture:** The worker attaches a colour vector (`look`) to every detection. A pure backend module (`backend/keep.py`) decides, per box, whether an earlier answer of the same day is kept (same place and same look) or the box is asked; `backend/keep_store.py` applies that to the audits table (closing frames with nothing to ask, in time order). New `/label/*` routes on the existing API Lambda serve the studio; a new `/label` page replaces the `AuditLabeler` overlay. The stored label shape stays, so every reader keeps working.

**Tech Stack:** Python 3.12 (stdlib only in `backend/`; numpy + OpenCV in `server/milk/` and `training/`), DynamoDB via boto3, pytest + moto; Next.js 16 / React 19 / TypeScript, `node --test` for `frontend/lib/*.test.ts`.

**Spec:** `docs/superpowers/specs/2026-12-02-label-studio-design.md` (Vietnamese). Section numbers below (5.1 … 5.10) are that document's. The clickable prototype it names is the model for the workbench's look.

## Global Constraints

- No new Lambda function (account limit 10): new routes go into `backend/api/handler.py`.
- `backend/` stays standard library only: no numpy, no image library.
- Same place: IoU ≥ 0.5. Same look: dot product of the two decoded, unit-length looks ≥ 0.755. Keeping only within the same camera and the same day, day = `capture_timestamp[:10]` (Vietnam time).
- A look is 144 bytes (each value × 255, rounded), base64, 192 characters. A box without a look is never kept.
- Only hourly frames receive kept answers: scoring (`AUD-`) and training (`TRN-`). Review (`REV-`) and comparison (`CMP-`) frames, check sheets (`label_checks.is_sheet`), and frames labelled under an older rule never receive and never close by themselves; their answers still give.
- A kept answer always carries `kept_from` (`"<audit_id>#<box_id>"` of the answer a person gave). The browser never creates a kept answer.
- The model's guessed flavour is never shown on look-alike products (`backend/blind_labels.py` rules stay). `look` is never sent to the browser.
- Check: one kept answer is asked again on a frame with at least 5 kept product answers. Every 5th frame in a row that could close by itself is held for a person. Both numbers are settings.
- UI text is English. Desktop only. No usage logging.
- The worker change must not alter boxes, names, counts or the measured processing time, and is off unless `MILK_BOX_LOOKS=1`.
- Keeping is off unless the API Lambda has `LABEL_KEEP=1`; "lost box" questions are on with it unless `LABEL_KEEP_LOST=0`.
- Nothing is deployed, pushed or switched on without hoang's OK for that step (Tasks 22–25).
- Commits: `git -c user.name="Nguyen Huy Hoang" -c user.email="193206418+Protein-17012006@users.noreply.github.com" commit …`, message ending with `Co-Authored-By: Claude <model> <noreply@anthropic.com>`.
- Python tests: Python 3.12 venv from `requirements-dev.txt` (`py -3.12 -m venv .venv`, `.venv\Scripts\pip install -r requirements-dev.txt`); run `python -m pytest <file> -q` and `ruff check . && ruff format --check .` from the repository root. Frontend: in `frontend/`, `npm ci` once, then `npm test`, `npx tsc --noEmit`, `npm run build`; `npm run lint` has 3 known old errors and must show no new one.
- Before writing any Next.js page or component code, read the guide named in `frontend/AGENTS.md` (`frontend/node_modules/next/dist/docs/`): this Next.js version differs from older ones.

## Review Focus

1. **Boxes without a look in the middle of a day** (captures from before the worker change, boxes under 4 px): they must be asked, never kept, and must not stop their neighbours from being kept. Test in Task 13.
2. **Two writers on one day** (two people saving, or a save racing the forward walk): no frame is closed twice and no person's answers are overwritten by a close. Test in Task 15.
3. **A kept answer naming a product that left the catalogue or its look-alike group during the day** (Barbecue was added on a running day): the box is asked instead of the save failing validation. Test in Task 13.
4. **A frame with no box, or with the display out of view, or a skipped frame, in the middle of the chain**: the first two go to a person; a skipped frame lets the walk continue past it. Test in Task 15.
5. **A frame link that expires (15 minutes) or a page reload while answers are unsaved**: the answers come back from the draft and the picture reloads once. Test in Task 11.

---

## File map

| File | Responsibility |
|---|---|
| `server/milk/look.py` (new) | Colour vector of a box, as text; adds looks to detections |
| `server/milk/cvoutput.py`, `counter.py`, `candidate.py`, `config.py` | Carry `look` on a detection; switch `MILK_BOX_LOOKS` |
| `training/store_view/slide_gallery.py`, `auto_label_review.py` | `look_text`; review frames carry looks |
| `ops/decide.py` | Loop status row publishes `holdout_day` |
| `backend/model_health.py`, `backend/compare.py` | Pass `look` from a capture to a frame's boxes |
| `backend/keep.py` (new) | The rule, pure: answers, same place / same look, frame plan, day estimate |
| `backend/keep_store.py` (new) | The rule applied to the audits table: day frames, close, walk forward, re-derive |
| `backend/label_home.py` (new) | Worklist and "what your answers did", pure |
| `backend/api/handler.py` | Routes `/label/home`, `/label/frames/{id}`; hooks after save and skip |
| `backend/audit_scoring.py` | Count and display measures skip frames nobody opened; kept share |
| `infra/backend.yaml` | Parameters for the two switches |
| `frontend/lib/label-studio.ts` (new) | One frame's state: spots, answers, marks, undo, save body, keys, draft |
| `frontend/lib/frame-view.ts` (new) | Day-wide default view, zoom at the cursor, pan |
| `frontend/lib/api.ts` | Types and calls for the new routes |
| `frontend/components/label/*` (new) | `LabelHome`, `LabelStudio`, `FrameCanvas`, `SpotPanel`, `ProductPicker`, `DayStrip` |
| `frontend/app/(dashboard)/label/page.tsx` (new) | The page |
| `frontend/components/layout/Sidebar.tsx`, `components/model/ModelQualityView.tsx` | Menu item; the Model page opens the studio; `AuditLabeler.tsx` removed |
| `scripts/keep_measure.py` (new) | The measurement before switching keeping on |

Three phases, each leaves working software: **A** looks (Tasks 1–4), **B** the studio with keeping off (Tasks 5–12), **C** keeping (Tasks 13–21). Tasks 22–25 are operations and each waits for hoang.

---

## Phase A — the look of each box

### Task 1: The colour vector in the worker

**Files:**
- Create: `server/milk/look.py`
- Modify: `training/store_view/slide_gallery.py` (add `look_text`)
- Test: `tests/test_look.py`

**Interfaces:**
- Produces: `milk.look.colour(crop: np.ndarray) -> np.ndarray` (unit 144-vector), `milk.look.look_text(image: np.ndarray, box: Sequence[int]) -> str | None`, `milk.look.with_looks(image: np.ndarray, detections: list[Detection]) -> list[Detection]`; `slide_gallery.look_text(crop: np.ndarray) -> str`.

- [ ] **Step 1: Write the failing tests**

```python
import base64
import numpy as np
from milk import look
from milk.cvoutput import Detection
from training.store_view import slide_gallery


def _image(seed=3):
    return np.random.default_rng(seed).integers(0, 255, (200, 300, 3), dtype=np.uint8)


def test_the_worker_and_the_loop_give_the_same_colour():
    crop = _image()[20:120, 40:140]
    assert np.allclose(look.colour(crop), slide_gallery.colour(crop))


def test_a_look_is_144_bytes_of_text():
    text = look.look_text(_image(), (40, 20, 100, 100))
    assert len(text) == 192 and len(base64.b64decode(text)) == 144
    assert text == slide_gallery.look_text(_image()[20:120, 40:140])


def test_a_box_under_4_px_has_no_look():
    assert look.look_text(_image(), (10, 10, 3, 50)) is None
    assert look.look_text(_image(), (290, 190, 30, 30)) is not None  # clipped at the frame edge, still 10 px


def test_with_looks_changes_nothing_else():
    dets = [Detection("hot160", "Hot", 0.9, (40, 20, 100, 100)), Detection(None, None, 0.4, (10, 10, 2, 2))]
    out = look.with_looks(_image(), dets)
    assert [(d.sku_id, d.confidence, d.box) for d in out] == [(d.sku_id, d.confidence, d.box) for d in dets]
    assert out[0].look and out[1].look is None
```

- [ ] **Step 2: Run** `python -m pytest tests/test_look.py -q` — expected: fails on the missing module (and on `Detection.look`, added in Task 2; do Task 2's dataclass field first if you prefer one red run).

- [ ] **Step 3: Implement.** `colour` is the same computation as `slide_gallery.colour` (middle 70% × 60% of the crop, grey-world, 18 × 8 hue–saturation histogram, square root, unit length); the crop is cut as `slide_gallery.crop_of` does (rounded box, clipped at the top-left by `max(…, 0)`, `None` under 4 px on a side). Text = `base64(round(v * 255) as uint8)`. `look.py` must not import `training` (the worker's path does not have it); the first test is what keeps the two in step.

- [ ] **Step 4: Run** the test file — expected: 4 passed.
- [ ] **Step 5: Commit** (`Worker: the colour of a box as text, the same as the loop's`).

### Task 2: Detections carry a look when the switch is on

**Files:**
- Modify: `server/milk/cvoutput.py` (`Detection`, `persist_record`), `server/milk/counter.py` (after `normalise`, `Settings` use), `server/milk/config.py` (`box_looks`), `server/milk/candidate.py` (the boxes it records)
- Test: `tests/test_cvoutput.py`, `tests/test_config.py`, `tests/test_counter_loop.py`, `tests/test_candidate.py`

**Interfaces:**
- Consumes: Task 1.
- Produces: `Detection.look: str | None = None` (last field); each element of `record["detections"]` has `"look"` only when the detection has one; setting `box_looks: bool` from `MILK_BOX_LOOKS` (default off).

- [ ] **Step 1: Write the failing tests**

```python
# tests/test_cvoutput.py
def test_persist_record_writes_a_look_only_where_there_is_one():
    dets = [
        Detection("hot160", "Hot", 0.91, (1, 2, 30, 40), look="QUJD"),
        Detection("hot160", "Hot", 0.9, (5, 6, 30, 40)),
    ]
    record = persist_record({"capture_id": "C"}, [], {}, 12, dets, "v1")
    assert record["detections"][0]["look"] == "QUJD"
    assert "look" not in record["detections"][1]


# tests/test_config.py
def test_box_looks_is_off_unless_asked(monkeypatch):  # use the file's existing way of loading settings
    assert load(...).box_looks is False
    monkeypatch.setenv("MILK_BOX_LOOKS", "1")
    assert load(...).box_looks is True
```

In `tests/test_counter_loop.py`, with the file's existing fake pipeline and hub: one run with the switch off asserts no persisted detection has `look`; one run with it on asserts every persisted detection of a box of at least 4 px has a 192-character `look`, and that `rows`, `counts` and the capture log line are identical between the two runs. In `tests/test_candidate.py`: the candidate's recorded boxes carry `look` under the same switch.

- [ ] **Step 2: Run** the four files — expected: the new tests fail.
- [ ] **Step 3: Implement.** In `counter.py` call `with_looks(image, detections)` on the full original frame after `processing_ms` has been taken and before `build_capture` (the looks must not count as model time). `normalise` keeps building detections without a look; the look is added after it. The candidate computes its looks on the crop it holds, with box coordinates relative to that crop.
- [ ] **Step 4: Run** `python -m pytest tests/test_cvoutput.py tests/test_config.py tests/test_counter_loop.py tests/test_candidate.py tests/test_counter_helpers.py -q` — expected: all pass.
- [ ] **Step 5: Commit** (`Worker: each detection carries its look when MILK_BOX_LOOKS is on`).

### Task 3: The backend passes a look from the capture to the frame, and never to the browser

**Files:**
- Modify: `backend/model_health.py` (`capture_boxes`), `backend/compare.py` (`_merged`, `public_boxes`), `backend/api/handler.py` (`_audit_view` only if `public_boxes` does not cover it)
- Test: `tests/test_model_health.py`, `tests/test_compare.py`, `tests/test_backend_api.py`, `tests/test_backend_integration_moto.py`

**Interfaces:**
- Produces: a frame's stored box may have `"look": str`; `GET /model/audits/{id}` and every other browser answer never contain the key `look`.

- [ ] **Step 1: Write the failing tests**

```python
# tests/test_model_health.py
def test_a_box_keeps_the_look_of_its_detection():
    item = {
        "detections_json": json.dumps(
            [
                {"sku_id": "hot160", "conf": 0.9, "box": [1, 2, 3, 4], "look": "QUJD"},
                {"sku_id": None, "conf": 0.2, "box": [5, 6, 7, 8]},
            ]
        )
    }
    boxes = capture_boxes(item)
    assert boxes[0]["look"] == "QUJD" and "look" not in boxes[1]


# tests/test_compare.py
def test_a_merged_box_keeps_a_look_and_the_public_boxes_have_none():
    live = [{"box_id": 1, "sku_id": "hot160", "conf": 0.9, "box": [10, 10, 40, 60], "look": "TElWRQ=="}]
    cand = [{"box_id": 1, "sku_id": "cheese145", "conf": 0.8, "box": [11, 10, 40, 60], "look": "Q0FORA=="}]
    merged = merge_boxes(live, cand)
    assert merged[0]["look"] == "TElWRQ=="  # the live release's when both drew the box
    assert merge_boxes([], cand)[0]["look"] == "Q0FORA=="
    assert all("look" not in b for b in public_boxes(merged))
```

In `tests/test_backend_integration_moto.py` (ingest's existing end-to-end test): a posted record whose detections carry `look` ends as a capture whose `detections_json` still carries it, and a frame sampled from it has the look on its box. In `tests/test_backend_api.py`: `GET /model/audits/{id}` of a frame whose stored boxes have looks returns boxes without the key. Also assert the CV Output export of such a capture has the same columns and row count as without looks (reuse the file's export test).

- [ ] **Step 2: Run** — expected: new tests fail.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** the four files — expected: all pass.
- [ ] **Step 5: Commit** (`Backend: a frame's boxes keep the look of their detections; the browser never sees it`).

### Task 4: Loop side — review frames carry looks; the status row names the newest held-out day

**Files:**
- Modify: `training/store_view/auto_label_review.py` (`review_boxes`, its caller that has the frame picture), `ops/decide.py` (`_summary`)
- Test: `tests/test_auto_label_review.py`, `tests/test_ops_decide.py`

**Interfaces:**
- Consumes: `slide_gallery.look_text` (Task 1).
- Produces: `review_boxes(..., looks: Mapping[str, str] | None = None)` — a box whose track id is in `looks` gets that `"look"`; the status summary gets `"holdout_day": "YYYY-MM-DD" | None` (the latest day in the held-out entries).

- [ ] **Step 1: Write the failing tests** — `test_review_boxes_carry_the_looks_they_are_given` (a "?" box and an accepted box each get their track's look; with `looks=None` no box has the key, so stored review frames read as before) and `test_the_summary_names_the_newest_held_out_day` (entries for 2026-11-25 and 2026-12-03 give `"2026-12-03"`; no entries give `None`).
- [ ] **Step 2: Run** `python -m pytest tests/test_auto_label_review.py tests/test_ops_decide.py -q` — expected: the two fail.
- [ ] **Step 3: Implement.** The push step computes each shown track's look from the review frame's picture with `slide_gallery.crop_of` and `look_text`.
- [ ] **Step 4: Run** the two files and `tests/test_ops_runner_cycle.py` — expected: all pass.
- [ ] **Step 5: Commit** (`Loop: review frames carry looks; the status row names the newest held-out day`).

---

## Phase B — the studio, keeping off

### Task 5: Answers ("what is this unit") and their stored form

**Files:**
- Create: `backend/keep.py`
- Test: `tests/test_keep.py`

**Interfaces:**
- Produces:
  - `NOT_OURS = "not_ours"`, `NOT_GOODS = "not_goods"`, `CANT_TELL = "cant_tell"`, `KEPT_BY = "keep"`
  - `answer_of(box: dict, verdict: dict) -> str | None` — what the unit is, from a stored verdict
  - `verdict_for(box: dict, answer: str) -> dict` — `{"box_id", "verdict"[, "true_sku_id"]}`, before `blind_labels.normalise_answers`
  - `is_product(answer: str) -> bool`

| answer | box with a name `S` | box without a name |
|---|---|---|
| product `P` = `S` | `correct` | — |
| product `P` ≠ `S` | `wrong_sku`, `true_sku_id` `P` | `wrong_sku`, `true_sku_id` `P` |
| `not_ours` | `not_product` | `correct` |
| `not_goods` | `not_product` | `not_product` |
| `cant_tell` | `out_of_scope` | `out_of_scope` |

Reading back: `correct` on a named box → `S`; `correct` on an unnamed box → `not_ours`; `wrong_sku` → its `true_sku_id`; `not_product` → `not_ours` on a named box, `not_goods` on an unnamed one; `out_of_scope` → `cant_tell`; anything else → `None`.

- [ ] **Step 1: Write the failing tests**

```python
from backend import keep  # use the import style of tests/test_blind_labels.py

NAMED = {"box_id": 1, "sku_id": "hot160", "box": [0, 0, 10, 10]}
BLANK = {"box_id": 2, "sku_id": None, "box": [0, 0, 10, 10]}


def test_every_answer_survives_a_round_trip_on_the_same_box():
    for box in (NAMED, BLANK):
        for answer in ("hot160", "cheese145", keep.NOT_OURS, keep.CANT_TELL):
            assert keep.answer_of(box, keep.verdict_for(box, answer)) == answer
    assert keep.answer_of(BLANK, keep.verdict_for(BLANK, keep.NOT_GOODS)) == keep.NOT_GOODS


def test_the_stored_form():
    assert keep.verdict_for(NAMED, "hot160") == {"box_id": 1, "verdict": "correct"}
    assert keep.verdict_for(NAMED, "cheese145") == {"box_id": 1, "verdict": "wrong_sku", "true_sku_id": "cheese145"}
    assert keep.verdict_for(BLANK, keep.NOT_OURS) == {"box_id": 2, "verdict": "correct"}
    assert keep.verdict_for(NAMED, keep.NOT_GOODS)["verdict"] == "not_product"


def test_what_counts_as_a_product():
    assert keep.is_product("hot160") and not any(map(keep.is_product, (keep.NOT_OURS, keep.NOT_GOODS, keep.CANT_TELL)))
```

- [ ] **Step 2: Run** `python -m pytest tests/test_keep.py -q` — expected: import error.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** — expected: 3 passed.
- [ ] **Step 5: Commit** (`Backend: an answer says what the unit is; its stored form follows the box's name`).

### Task 6: Studio routes for one frame (keeping off)

**Files:**
- Modify: `backend/api/handler.py` (router: paths starting `/label/` go to a new `_route_label`, same sign-in and groups as `/model/`; handlers `_handle_label_frame_get`, `_handle_label_frame_put`)
- Test: `tests/test_backend_api.py`

**Interfaces:**
- Consumes: `keep.answer_of`, `keep.verdict_for`; existing `_find_my_audit`, `_audit_view`, `_look_alikes`, `_choices_of`, `blind_labels.normalise_answers`, `validate_labels`, `_set_audit`, `LABEL_RULE`, `_presign_frame`.
- Produces:
  - `GET /label/frames/{audit_id}` → everything `GET /model/audits/{audit_id}` returns, plus
    ```json
    "products": [{"label": "hot160", "name": "Slide Hot & Spicy 160g", "image_url": "…" }],
    "studio": {
      "keeping": false,
      "boxes": [{"box_id": 1, "state": "ask", "reason": "ask"},
                {"box_id": 2, "state": "kept", "answer": "hot160", "from_time": null, "by": "machine"}],
      "lost": [], "marks": [], "check": null,
      "day": [{"audit_id": "…", "time": "06:40", "purpose": "scoring", "status": "pending"}]
    }
    ```
    `state` is `"ask"` or `"kept"`; `reason` is one of `ask`, `unsure`, `new`, `diff`, `check`. With keeping off: every box is `ask`/`ask`, except on a review or comparison frame, where a box with a stored answer is `kept` with `"by": "machine"` and a `?` box is `ask`/`unsure`. `day` lists that camera's frames of the same day by capture time; `status` is `done`, `kept` (closed by the system), `pending` or `skipped`.
  - `PUT /label/frames/{audit_id}` with
    ```json
    {"answers": [{"box_id": 1, "answer": "hot160"}],
     "lost": [],
     "missed": [{"sku_id": "hot160", "x": 10, "y": 20}],
     "check": null}
    ```
    stores verdicts for every box (answers through `verdict_for` then `normalise_answers`; a `kept`/`machine` box the body does not answer keeps its stored verdict), `missed_json`, `status` done, `label_rule`, `misses_checked` true, `labeled_by`, `labeled_at`; answers `{"saved": <the GET view>, "closed": [], "next": null}`. Errors: 400 `INVALID_ANSWERS` with a message naming each box that is `ask` and has no answer, each unknown product, each answer the box cannot take (`not_goods` on a named box); 404 as the audit routes.
  - A frame that is a check sheet, and a done frame opened again, are served and saved the same way (every box `ask`, stored answers prefilled as `answers` in `"studio": {"prefill": [{"box_id", "answer"}]}`, blind rules as `serve_verdicts` applies them today).

- [ ] **Step 1: Write the failing tests** (with the file's existing request helper, users and table fixtures):

```python
def test_the_studio_view_asks_every_box_while_keeping_is_off(...):
    body = get("/label/frames/AUD-CAM-S01-A-20261203-07")
    assert body["studio"]["keeping"] is False
    assert {b["state"] for b in body["studio"]["boxes"]} == {"ask"}
    assert all("look" not in b for b in body["ai_boxes"])
    assert {p["label"] for p in body["products"]} >= {"hot160"}

def test_a_review_frame_shows_machine_answers_as_kept_and_question_boxes_as_unsure(...):
    boxes = {b["box_id"]: b for b in get("/label/frames/REV-CAM-S01-A-seg-20261203-001")["studio"]["boxes"]}
    assert boxes[1] == {"box_id": 1, "state": "kept", "answer": "sourcream150", "from_time": None, "by": "machine"}
    assert boxes[2]["state"] == "ask" and boxes[2]["reason"] == "unsure"

def test_saving_answers_stores_the_old_shape(...):
    put("/label/frames/AUD-…-07", {"answers": [{"box_id": 1, "answer": "hot160"}, {"box_id": 2, "answer": "cant_tell"}],
                                   "lost": [], "missed": [], "check": None})
    row = stored("AUD-…-07")
    assert row["status"] == "done" and row["misses_checked"] is True and row["label_rule"] == "B"
    assert json.loads(row["verdicts_json"])[1] == {"box_id": 2, "verdict": "out_of_scope"}

def test_a_missing_answer_is_refused_and_nothing_is_stored(...):
    r = put_raw("/label/frames/AUD-…-07", {"answers": [{"box_id": 1, "answer": "hot160"}], "lost": [], "missed": [], "check": None})
    assert r["statusCode"] == 400 and "box 2" in body_of(r)["message"] and stored("AUD-…-07")["status"] == "pending"

def test_a_flavour_picked_on_a_nameless_box_is_stored_as_today(...):
    # box 1 is a look-alike product the model named hot160: served without a name
    put(..., {"answers": [{"box_id": 1, "answer": "hot160"}], ...})
    assert json.loads(stored(...)["verdicts_json"])[0] == {"box_id": 1, "verdict": "correct", "blind": True}  # as PUT /model/audits stores a blind pick of the model's own name; copy the exact dict from the existing blind test
```

Also: a viewer account (`datagent` group) gets 403 on both routes.

- [ ] **Step 2: Run** `python -m pytest tests/test_backend_api.py -q -k "studio or label_frame"` — expected: the new tests fail with 404.
- [ ] **Step 3: Implement.** `products` comes from the SKU master rows behind `_choices_of` with their `image_url`.
- [ ] **Step 4: Run** the whole file — expected: all pass.
- [ ] **Step 5: Commit** (`API: the studio's frame view and save, every box asked`).

### Task 7: The opening page's data (keeping off)

**Files:**
- Create: `backend/label_home.py`
- Modify: `backend/api/handler.py` (`GET /label/home`)
- Test: `tests/test_label_home.py`, `tests/test_backend_api.py`

**Interfaces:**
- Produces:
  - `label_home.SECONDS_PER_ANSWER = 12`
  - `label_home.jobs(frames: list[dict], training: dict, estimate: Callable[[list[dict]], dict]) -> list[dict]` — `frames` are whole audits of one camera, pending or not; `training` is the `training` block of the model-versions state row (may be `{}`); `estimate(day_frames)` returns `{"boxes", "kept", "closed", "asks", "about"}` for one day's hourly frames (Task 19 supplies the real one; here the caller passes one that counts every box of every pending frame as an ask).
  - `label_home.did(frames: list[dict], email: str, training: dict, since: str) -> dict`
  - `GET /label/home?camera_id=…` →
    ```json
    {"camera_id": "CAM-S01-A", "cameras": ["CAM-S01-A"], "keeping": false,
     "jobs": [{"kind": "run", "day": null, "audit_ids": ["REV-…"], "frames": 5, "boxes": 31, "kept": 8, "closed": 0,
               "asks": 23, "about": false, "minutes": 5, "due": "2026-12-05T21:00:00+07:00", "far": null}],
     "did": {"days": 7, "answers": 212, "boxes": 3940, "frames": 331, "checks": {"same": 0, "asked": 0},
             "clean_new": 212, "min_clean_labels": 300}}
    ```
- Job order and content (spec 5.6): `run` = pending review frames (asks = their `?` boxes; `due` = `training["until"]` when `training["waiting_for"]` ends with `review frame` or `review frames`, else null); `compare` = pending comparison frames; `test_day` = pending hourly frames whose day is `training.get("holdout_day")`; then one `shelf` job per other day with pending hourly frames, newest day first. A job with no frame is left out. `audit_ids` are in the order the studio must take them: capture time. `minutes = ceil(asks * 12 / 60)`. `far` is the sum of `far_cans` on the job's frames when any frame has that field, else null.
- `did`: over frames done in the last 7 days — `answers` = verdicts and missed marks without `kept_from` on frames whose `labeled_by` is `email`; `boxes` and `frames` = boxes on, and number of, hourly frames holding one of those answers or a verdict whose `kept_from` names one of them; `checks` from those frames' `checks_json`; `clean_new` and `min_clean_labels` from `training` (null when absent).

- [ ] **Step 1: Write the failing tests** in `tests/test_label_home.py`: `test_jobs_come_in_the_order_run_compare_test_day_shelf_newest_first`, `test_a_job_without_frames_is_left_out`, `test_the_run_job_takes_its_deadline_from_the_loop_only_while_it_waits_for_review_frames`, `test_minutes_round_up` (asks 23 → 5, asks 1 → 1, asks 0 → 0), `test_did_counts_only_answers_a_person_gave` (a frame saved by `a@x` with 3 verdicts, one carrying `kept_from`, gives `answers` 2). One API test: `GET /label/home` for a team account returns `jobs` and `did`; a viewer gets 403.
- [ ] **Step 2: Run** `python -m pytest tests/test_label_home.py -q` — expected: import error.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** both files — expected: all pass.
- [ ] **Step 5: Commit** (`API: the label page's worklist and what the answers did`).

### Task 8: One frame's state in the browser

**Files:**
- Create: `frontend/lib/label-studio.ts`, `frontend/lib/label-studio.test.ts`
- Modify: `frontend/lib/api.ts` (types `ApiStudioFrame`, `ApiStudioBox`, `ApiStudioLost`, `ApiStudioMark`, `ApiStudioSave`, `ApiLabelHome`, `ApiLabelJob`; calls `getStudioFrame(id)`, `saveStudioFrame(id, body)`, `getLabelHome(cameraId?)`), mirroring Tasks 6–7's JSON exactly

**Interfaces:**
- Consumes: the JSON of Task 6.
- Produces (all pure, state is a plain object):
  ```ts
  export type Answer = string;                       // product label | "not_ours" | "not_goods" | "cant_tell"
  export type Reason = "ask" | "unsure" | "new" | "diff" | "check" | "again";
  export type Spot =
    | { kind: "box"; boxId: number; reason: Reason; answer: Answer | null }
    | { kind: "lost"; lostId: string; box: [number, number, number, number]; result: "still" | "gone" | "other" | null; answer: Answer | null };
  export interface Mark { sku_id: string | null; look_alikes?: string[]; x: number; y: number; kept?: boolean }
  export interface FrameState { phase: "spots" | "missed"; spots: Spot[]; active: number; marks: Mark[];
    pending: { x: number; y: number } | null; check: { boxId: number; first: Answer | null; same: boolean | null } | null; undo: string[] }
  export function openFrame(frame: ApiStudioFrame): FrameState
  export function answerSpot(s: FrameState, answer: Answer): FrameState      // also sets the product of a lost spot answered "other"
  export function resolveLost(s: FrameState, result: "still" | "gone" | "other"): FrameState
  export function reopenBox(s: FrameState, boxId: number): FrameState         // a kept box becomes a spot, reason "again"
  export function moveSpot(s: FrameState, step: 1 | -1): FrameState
  export function nextStep(s: FrameState): FrameState                         // spots → missed when every spot is answered
  export function placeMark(s: FrameState, x: number, y: number): FrameState
  export function nameMark(s: FrameState, sku: string | null, lookAlikes?: string[]): FrameState
  export function removeMark(s: FrameState, index: number): FrameState
  export function keepEarlier(s: FrameState, frame: ApiStudioFrame): FrameState
  export function undo(s: FrameState): FrameState
  export function spotsLeft(s: FrameState): number
  export function canSave(s: FrameState): boolean                             // phase "missed", no spot left, no pending mark
  export function toSaveBody(s: FrameState): ApiStudioSave
  export function answerForKey(key: string, spot: Spot, frame: ApiStudioFrame): Answer | "still" | "gone" | "other" | null
  export function saveDraft(store: Pick<Storage, "setItem">, auditId: string, s: FrameState): void
  export function loadDraft(store: Pick<Storage, "getItem">, auditId: string, frame: ApiStudioFrame): FrameState | null
  ```
- Rules the tests pin: `openFrame` fills each spot's answer from `studio.prefill` when the frame has one (a done frame opened again) and starts its marks from `studio.marks` (else from the frame's stored `missed`); a spot answered moves `active` to the next unanswered spot after it, wrapping, and to phase `missed` when none is left; `answerSpot` on the box named in `frame.studio.check` records `first` and `same` (against `check.earlier.answer`) the first time only; `keepEarlier` sets that box's answer to the earlier one; a lost spot is answered once its `result` is `still` or `gone`, or `other` with a product; every state-changing call pushes a snapshot, `undo` restores the last (at most 80 kept); keys: `1` = the model's own name when the box shows one, `3` = `not_ours`, `4` = `cant_tell`, `q w e r t y u i o p` = the n-th of the box's `look_alikes` (as `FLAVOUR_KEYS` today), on a lost spot `1` = still, `2` = gone, `3` = other; a draft is ignored when its box ids or lost ids differ from the frame's.

- [ ] **Step 1: Write the failing tests** `frontend/lib/label-studio.test.ts` (node:test, as `audit-labeling.test.ts`): `opening a frame makes one spot per asked box and per lost unit, kept boxes make none`; `an answer moves to the next unanswered spot and then to the missed step`; `a check remembers the first answer and whether it matched`; `keepEarlier puts the earlier answer back`; `a lost spot answered "other" needs a product`; `undo walks back one action at a time`; `the save body holds only what the person did` (answers for spots, `lost` results, every mark left on the frame, `check`); `keys` (table of key → result for a named box, a nameless box with five look-alikes, a lost spot); `a draft comes back for the same frame and is dropped when the frame's boxes changed`.
- [ ] **Step 2: Run** `npm test` in `frontend/` — expected: the new file fails to import.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** `npm test` and `npx tsc --noEmit` — expected: all pass, no type error.
- [ ] **Step 5: Commit** (`Website: one frame's labelling state as plain functions`).

### Task 9: The picture's view

**Files:**
- Create: `frontend/lib/frame-view.ts`, `frontend/lib/frame-view.test.ts`

**Interfaces:**
- Produces:
  ```ts
  export interface View { x: number; y: number; w: number; h: number }
  export function dayView(boxes: Box[], frameW: number, frameH: number, aspect: number): View
  export function zoomAt(view: View, px: number, py: number, factor: number, base: View): View
  export function pan(view: View, dx: number, dy: number): View
  export function reveal(view: View, box: Box): View
  ```
- `dayView`: the 3rd to 97th percentile of the boxes' edges, each side × 1.45 about the centre, widened to `aspect`; with no box, the whole frame at `aspect`. `zoomAt` keeps the point under the cursor fixed and holds the width between 140 px and 2.5 × `base.w`. `reveal` re-centres on the box only when it lies outside the view.

- [ ] **Step 1: Write the failing tests**: `a stray box does not widen the day view` (40 boxes inside 800–1500 × 150–800 plus one at 2300,1300 gives a view inside 0…1800); `the view has the asked aspect`; `zooming keeps the cursor's point` (the point's relative position in the view is unchanged to 1e-6); `zoom stops at 140 px and at 2.5 times the day view`; `reveal moves only when the box is outside`; `no boxes gives the whole frame`.
- [ ] **Step 2: Run** `npm test` — expected: fails to import.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** `npm test` — expected: pass.
- [ ] **Step 5: Commit** (`Website: a day-wide default view, zoom at the cursor, pan`).

### Task 10: The workbench

**Files:**
- Create: `frontend/components/label/LabelStudio.tsx`, `FrameCanvas.tsx`, `SpotPanel.tsx`, `ProductPicker.tsx`, `DayStrip.tsx`
- Reference (read first, then follow its layout, wording and colours): `C:\Users\huyho\OneDrive\Desktop\Milk_Demo\.superpowers\brainstorm\237-1796228696\content\label-studio-v1.html`; the current `frontend/components/model/AuditLabeler.tsx` for the signed-link reload, skip reasons, the admin's answer-key box and technical line.

**Interfaces:**
- Consumes: Tasks 8–9; `createApiClient`, `useAuth`; `productThumbnail`.
- Produces: `<LabelStudio auditIds={string[]} onClose={() => void} onChanged={() => void} isAdmin={boolean} />` — a full-window workbench taking the frames in the given order; after a save it goes to `next` from the server when there is one, else to the next id in its list, and closes after the last.

What it must do (spec 5.7; every item is checked in Step 3):
1. Top bar: name, camera and day, `DayStrip` (one mark per frame of `studio.day`; saved, closed by the system, this frame, waiting, skipped), brightness slider (display only), Keys panel, close.
2. Info line: time, kind of frame and what it is for (the four sentences `AuditLabeler` uses today), "N kept from earlier today", "M for you", frames the server just closed (`closed` of the last save), box count.
3. `FrameCanvas`: the frame as SVG; kept boxes thin and faint in their product's colour with a hover title "<name> · kept from <time>" (`by: "machine"` reads "decided by the machine"); spots orange and numbered, the active one thicker with a white outline; marks as dots, kept ones paler; a lost spot's old box dashed. Wheel zooms at the cursor, dragging pans, a click without movement acts (a kept box → `reopenBox`; a spot → make it active; a mark → `removeMark`; empty picture in the missed step → `placeMark`). Default view = `dayView` over the boxes of every frame of the day that the session has loaded so far, the same for each frame.
4. `SpotPanel`: the three steps with counts; for a box spot the title "Spot i of n", the reason as a pill (`New here`, `Looks different`, `Check`, `Answer again`, `Machine unsure`; `ask` shows none), a close-up of the box, "What is this unit?", a green button "The model says <name>. That is right." when the box shows a name, `ProductPicker`, "Not our product", "Can't tell" (and "Not a product at all" only on a box without a name); for a lost spot the pill `No box here now`, the close-up, and three buttons "Still there — the model missed it", "Gone", "Something else is here" (the last opens the picker). After a check answered differently: "At <time> this was <name>, now <name>. Your new answer stands. Press U to keep the earlier one." The missed step: one paragraph of guidance, the picker (with each group's "flavour not visible" choice from `missed_groups`) while a mark is pending.
5. `ProductPicker`: buttons with picture, name and key for the spot's look-alike group; "Other product…" opens the full `products` list with a filter box.
6. Footer: "Next: anything missed?" / "Save frame" (Enter), Skip… with the five reasons of today, the admin's "Use as answer key" box, and "Today: N answers from you cover M boxes on K frames." for the session.
7. Keys: `answerForKey`, ← →, Enter, Z and Ctrl+Z, U, F (default view), H (hide boxes), Esc (cancel a pending mark, close the Keys panel). Keys are ignored while typing in a field.
8. The draft is saved to `localStorage` after every change and removed after a save; an image that fails to load asks the server once for a fresh link.

- [ ] **Step 1:** Read the Next.js guide named in `frontend/AGENTS.md`, the prototype and `AuditLabeler.tsx`.
- [ ] **Step 2: Build** the five components.
- [ ] **Step 3: Check it by hand** with `npm run dev` against a throwaway local stub: this branch's API handler served over HTTP on moto tables, seeded with a few exported audits and their frame pictures, and a fake sign-in in `localStorage`. The stub is a tool for this check, not product code: keep it out of the commits. Go through the eight items above on one scoring frame, one review frame and one frame with no box; note each as seen. Then `npx tsc --noEmit`, `npm run build`, `npm run lint` (no new error).
- [ ] **Step 4: Commit** (`Website: the labelling workbench`).

### Task 11: The page, the menu, the draft and the reload

**Files:**
- Create: `frontend/app/(dashboard)/label/page.tsx`, `frontend/components/label/LabelHome.tsx`
- Modify: `frontend/components/layout/Sidebar.tsx` (item `{ id: "label", label: "Label", href: "/label", groups: ["team_admin", "field_team"] }` after Model), `frontend/lib/label-studio.test.ts`
- Reference: `…\content\label-studio-home-v1.html` (same folder as the prototype)

**Interfaces:**
- Consumes: `getLabelHome`, `<LabelStudio>`.
- Produces: `/label` shows the worklist; "Start" opens `<LabelStudio>` on the first job's `audit_ids` and, when that job is done, on the next job's; each job also has its own Start.

- [ ] **Step 1: Write the failing test** (Review Focus 5) in `label-studio.test.ts`: `a draft survives a reload and a new picture link` — save a draft after two answers, build a second `ApiStudioFrame` object for the same frame with another `frame_url`, `loadDraft` returns a state with both answers and the same active spot.
- [ ] **Step 2: Run** `npm test` — expected: fails if the draft keys on the link or on object identity; fix `saveDraft`/`loadDraft` if so.
- [ ] **Step 3: Build** `LabelHome` after the mock: "Today's work" with the total answers and minutes, one card per job (number, title by `kind`: "Questions from the training run", "Comparison frames", "Test day · <day>", "Today's shelf · <day>" or "Shelf · <day>"; the due chip; the far-cans chip when `far`; frames, boxes, kept, closed; the "What it does" sentence of spec 5.6; answers and minutes; Start), "Nothing waits." when there is no job, the "What your answers did" tiles (hide a tile whose number is null; hide the checks tile while `asked` is 0), and the three "How it works" lines. A viewer account never sees the menu item and the page tells them it is for the team.
- [ ] **Step 4: Check by hand** as in Task 10 Step 3; `npx tsc --noEmit`, `npm run build`, `npm run lint`.
- [ ] **Step 5: Commit** (`Website: the Label page with its worklist`).

### Task 12: One place to label

**Files:**
- Modify: `frontend/components/model/ModelQualityView.tsx` (every place that opens `AuditLabeler`: "Label frames" becomes a link to `/label`; "Relabel them" and a check sheet open `<LabelStudio>` with their id lists), `frontend/lib/audit-labeling.ts` and its test (keep `labelQueueOrder`, `relabelQueue`, `CURRENT_LABEL_RULE`, `withArrivals` only if still used; delete what nothing imports)
- Delete: `frontend/components/model/AuditLabeler.tsx`

- [ ] **Step 1:** List every import of `AuditLabeler` and of each export of `audit-labeling.ts` (`grep -rn`), and move each use to the studio.
- [ ] **Step 2:** Delete the overlay and the exports nothing uses; adjust `audit-labeling.test.ts` to the exports that remain.
- [ ] **Step 3: Run** `npm test`, `npx tsc --noEmit`, `npm run build`, `npm run lint`; by hand: relabel one old-rule frame and answer one check sheet through the studio against the stub.
- [ ] **Step 4: Commit** (`Website: the studio replaces the labelling overlay`).

---

## Phase C — keeping

### Task 13: The rule — kept, new, looks different

**Files:**
- Modify: `backend/keep.py`
- Test: `tests/test_keep.py`

**Interfaces:**
- Produces:
  ```python
  SAME_PLACE = 0.5; SAME_LOOK = 0.755; CHECK_MIN = 5; HOLD_EVERY = 5
  def decode_look(text: str | None) -> tuple[float, ...] | None     # 144 values of unit length; None for None or bad text
  def same_place(a: Sequence[float], b: Sequence[float]) -> bool
  def same_look(a: Sequence[float] | None, b: Sequence[float] | None) -> bool
  @dataclass(frozen=True)
  class Unit: source: str; box: tuple[float, float, float, float]; look: tuple[float, ...] | None; answer: str; time: str
  def units_of(frame: dict) -> list[Unit]
  @dataclass
  class BoxPlan: box_id: int; state: str; reason: str | None = None; answer: str | None = None; source: str | None = None; time: str | None = None
  @dataclass
  class FramePlan: boxes: list[BoxPlan]; lost: list = field(default_factory=list); marks: list = field(default_factory=list); check: int | None = None; held: bool = False
  def plan_boxes(frame: dict, earlier: list[Unit], catalog: set[str]) -> list[BoxPlan]
  ```
- `frame` is a whole audit as `_whole_audit` gives it (`ai_boxes`, `verdicts`, `missed` as lists, `audit_id`, `capture_timestamp`). `units_of` gives one `Unit` per box of a done frame that has an answer: `source` is the verdict's `kept_from` when it has one, else `"<audit_id>#<box_id>"`; `time` is the frame's `capture_timestamp[11:16]`. `earlier` is in capture-time order. For each box: among earlier units at the same place, the newest with the same look gives `kept` (its answer, source, time); a same-place unit but none with the same look gives `ask`/`diff`; none at the same place gives `ask`/`new`. A box without a look, and a kept product answer that is not in `catalog`, are `ask`/`new`.

- [ ] **Step 1: Write the failing tests**

```python
def _look(*hot):  # a unit vector with weight on the given bins, as text
    v = [0.0] * 144
    for i in hot:
        v[i] = 1.0
    n = sum(x * x for x in v) ** 0.5
    return base64.b64encode(bytes(round(x / n * 255) for x in v)).decode()


A, B = _look(1, 2, 3), _look(100, 101)


def _frame(audit_id, time, boxes, verdicts=(), status="done"):
    return {
        "audit_id": audit_id,
        "capture_timestamp": f"2026-12-03T{time}:00+07:00",
        "status": status,
        "ai_boxes": list(boxes),
        "verdicts": list(verdicts),
        "missed": [],
    }


def _box(i, xywh, look=A, sku="hot160"):
    return {"box_id": i, "sku_id": sku, "conf": 0.9, "box": list(xywh), **({"look": look} if look else {})}


EARLY = _frame(
    "TRN-C-20261203-06",
    "06:20",
    [_box(1, (100, 100, 40, 60))],
    [{"box_id": 1, "verdict": "wrong_sku", "true_sku_id": "original145"}],
)
CAT = {"hot160", "original145", "cheese145"}


def test_same_place_and_same_look_keeps_the_answer_and_names_where_a_person_gave_it():
    plan = keep.plan_boxes(
        _frame("AUD-C-20261203-07", "07:10", [_box(1, (104, 102, 40, 60))], status="pending"), keep.units_of(EARLY), CAT
    )
    assert plan[0] == keep.BoxPlan(1, "kept", None, "original145", "TRN-C-20261203-06#1", "06:20")


def test_same_place_another_look_is_asked_as_looking_different():
    plan = keep.plan_boxes(
        _frame("AUD-…", "07:10", [_box(1, (104, 102, 40, 60), look=B)], status="pending"), keep.units_of(EARLY), CAT
    )
    assert (plan[0].state, plan[0].reason) == ("ask", "diff")


def test_nothing_at_that_place_is_new():
    plan = keep.plan_boxes(
        _frame("AUD-…", "07:10", [_box(1, (400, 100, 40, 60))], status="pending"), keep.units_of(EARLY), CAT
    )
    assert (plan[0].state, plan[0].reason) == ("ask", "new")


def test_a_box_without_a_look_is_asked_and_its_neighbour_is_still_kept():  # Review Focus 1
    boxes = [_box(1, (104, 102, 40, 60), look=None), _box(2, (104, 102, 40, 60))]
    plan = keep.plan_boxes(_frame("AUD-…", "07:10", boxes, status="pending"), keep.units_of(EARLY), CAT)
    assert [(p.state, p.reason) for p in plan] == [("ask", "new"), ("kept", None)]


def test_a_kept_product_that_left_the_catalogue_is_asked():  # Review Focus 3
    plan = keep.plan_boxes(
        _frame("AUD-…", "07:10", [_box(1, (104, 102, 40, 60))], status="pending"), keep.units_of(EARLY), {"hot160"}
    )
    assert plan[0].state == "ask"


def test_the_newest_matching_answer_wins_and_a_kept_answer_passes_its_source_on():
    middle = _frame(
        "AUD-C-20261203-06",
        "06:40",
        [_box(1, (100, 100, 40, 60))],
        [{"box_id": 1, "verdict": "wrong_sku", "true_sku_id": "original145", "kept_from": "TRN-C-20261203-06#1"}],
    )
    units = keep.units_of(EARLY) + keep.units_of(middle)
    plan = keep.plan_boxes(_frame("TRN-…", "07:10", [_box(1, (100, 100, 40, 60))], status="pending"), units, CAT)
    assert (plan[0].source, plan[0].time) == ("TRN-C-20261203-06#1", "06:40")


def test_the_limits():
    assert keep.same_place((0, 0, 10, 10), (0, 0, 10, 20)) and not keep.same_place((0, 0, 10, 10), (0, 0, 10, 21))
    assert keep.same_look(keep.decode_look(A), keep.decode_look(A)) and not keep.same_look(
        keep.decode_look(A), keep.decode_look(B)
    )
    assert keep.decode_look(None) is None and keep.decode_look("not base64!") is None
```

- [ ] **Step 2: Run** `python -m pytest tests/test_keep.py -q` — expected: the new tests fail.
- [ ] **Step 3: Implement** (standard library only: `base64`, `math`).
- [ ] **Step 4: Run** — expected: all pass.
- [ ] **Step 5: Commit** (`Backend: an answer is kept for a box at the same place with the same look`).

### Task 14: The rule — lost boxes, kept marks, the check, a whole frame's plan

**Files:**
- Modify: `backend/keep.py`
- Test: `tests/test_keep.py`

**Interfaces:**
- Consumes: Task 13.
- Produces:
  ```python
  @dataclass(frozen=True)
  class LostSpot: lost_id: str; box: tuple[float, float, float, float]; answer: str; source: str; time: str
  def lost_spots(frame: dict, previous: dict | None) -> list[LostSpot]
  def kept_marks(frame: dict, previous: dict | None) -> list[dict]
  def plan_frame(frame: dict, earlier: list[Unit], previous: dict | None, catalog: set[str], *, lost_on: bool = True, run_before: int = 0) -> FramePlan
  def nothing_to_ask(plan: FramePlan) -> bool
  ```
- `previous` is the newest done hourly frame of the day before `frame` (a whole audit), or `None`.
- `lost_spots`: for each box of `previous` whose answer is a product, a spot when no box of `frame` is at the same place and no box of `frame` contains that box's centre; `lost_id` = `"<previous audit_id>#<box_id>"`; `source` = that verdict's `kept_from` or the `lost_id`.
- `kept_marks`: each mark of `previous` that no box of `frame` contains, as the same dict plus `"kept_from"` (the mark's own `kept_from`, else the previous frame's `audit_id`).
- `plan_frame`: `plan_boxes`, then the check — when at least `CHECK_MIN` boxes are kept with a product answer, the one at index `int(sha256(frame["audit_id"]).hexdigest(), 16) % n` (in box order) becomes `ask`/`check`, keeping `answer`, `source`, `time` on its `BoxPlan`, and `check` is its box id; `lost` when `lost_on`; `marks`. `held` is true when the plan would otherwise have nothing to ask and `run_before >= HOLD_EVERY - 1` (`run_before` = frames closed by the system directly before this one); a held plan gets a check on any kept product box even under `CHECK_MIN`.
- `nothing_to_ask`: every box kept, no lost spot, not held; false for a frame with no box or with `display_visible` false (the caller passes the frame's flag by leaving such frames out: see Task 15).

- [ ] **Step 1: Write the failing tests**: `a product that had a box and now has none is a lost spot` (and: not when a box now covers its centre; not for an earlier answer `cant_tell` or `not_ours`); `a mark is kept while no box covers it and dropped when one does`; `a frame with five kept products asks one of them again, the same one each time` (call twice, same `check`; with four kept products `check` is None); `the fifth frame in a row that could close is held` (`run_before=4` → `held` and a check even with one kept product; `run_before=3` → not held); `nothing_to_ask` true for an all-kept plan, false with a lost spot, false when held; `with lost_on False a lost box asks nothing`.
- [ ] **Step 2: Run** — expected: fail.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** `python -m pytest tests/test_keep.py -q` — expected: all pass.
- [ ] **Step 5: Commit** (`Backend: lost boxes, kept marks and the check complete a frame's plan`).

### Task 15: The rule applied to the table — a day in order, closing, walking forward

**Files:**
- Create: `backend/keep_store.py`
- Test: `tests/test_keep_store.py` (moto DynamoDB table shaped like the audits table: key `store_id` + `audit_id`; follow the table fixture of `tests/test_backend_api.py`)

**Interfaces:**
- Consumes: Tasks 5, 13, 14; `label_checks.is_sheet`; `blind_labels.normalise_answers`.
- Produces:
  ```python
  def is_hourly(frame: dict) -> bool                    # audit_id starts AUD- or TRN-, not a check sheet
  def day_frames(table, store_id: str, camera_id: str, day: str) -> list[dict]   # whole audits of that camera and day, every kind, by capture time
  def resolved(frame: dict) -> bool                     # done or skipped
  def plan_for(frames: list[dict], audit_id: str, catalog: set[str], rule: str, *, lost_on: bool) -> keep.FramePlan | None
  def close_frame(table, frame: dict, plan: keep.FramePlan, look_alikes, rule: str, now: str) -> bool
  def advance_day(table, frames: list[dict], catalog: set[str], look_alikes, rule: str, now: str, *, lost_on: bool) -> list[str]
  ```
- `plan_for` returns `None` (the caller then asks every box) when the frame is not hourly, is not pending, was labelled under another rule than `rule`, or an hourly frame captured before it that day is not resolved. Otherwise `plan_frame` with: `earlier` = units of every done frame of the day captured before it (every kind gives); `previous` = the newest done hourly frame before it; `run_before` = the number of frames with `keep_closed` directly before it among the day's hourly frames.
- `close_frame` writes, only if the row is still `pending` with the `verdicts_json` it was read with (conditional update; returns False when the condition fails): `verdicts_json` (each `keep.verdict_for` + `"kept_from"`, then `normalise_answers`), `missed_json` (the plan's marks), `status` done, `labeled_by` `keep.KEPT_BY`, `labeled_at` `now`, `label_rule` `rule`, `keep_closed` true. It never sets `misses_checked`.
- `advance_day` walks the day's pending hourly frames in capture order: a frame with at least one box, `display_visible` not false, and `nothing_to_ask(plan)` is closed and the walk goes on (the closed frame counts as done for the next); the walk stops at the first frame that is not closed. Returns the ids closed. A skipped frame is passed over.

- [ ] **Step 1: Write the failing tests** (a helper `put(frame)` writes a row with `ai_boxes_json`, `verdicts_json`, `missed_json`): `the walk closes frames with nothing new and stops at the first that needs a person` (06:20 done by a person; 06:40 all kept → closed with `labeled_by == "keep"`, `keep_closed`, every verdict has `kept_from`, no `misses_checked`; 07:10 has a new box → stays pending; 07:25 all kept → stays pending because 07:10 blocks); `a skipped frame lets the walk continue`, `a frame with no box and a frame with the display out of view are never closed` (Review Focus 4); `a frame is not planned while an earlier one waits` (`plan_for` → None); `review frames give but never receive` (a done REV frame of the day is a source; a pending REV frame is never closed and `plan_for` it is None); `the fifth frame in a row is left for a person`; `a close that lost the race changes nothing` (Review Focus 2: read the frames, let a "person" save the 06:40 row, then call `close_frame` with the stale copy → returns False and the person's verdicts and `labeled_by` are intact); `day_frames keeps to one camera and one day`.
- [ ] **Step 2: Run** `python -m pytest tests/test_keep_store.py -q` — expected: import error.
- [ ] **Step 3: Implement.** `day_frames` queries the partition by sort-key prefix for the hourly ids (`AUD-<camera>-<yyyymmdd>`, `TRN-<camera>-<yyyymmdd>`) and filters the camera's `REV-` and `CMP-` rows by `capture_timestamp[:10]`.
- [ ] **Step 4: Run** — expected: all pass.
- [ ] **Step 5: Commit** (`Backend: a day's frames are planned in order and frames with nothing new are closed`).

### Task 16: The routes with keeping on

**Files:**
- Modify: `backend/api/handler.py` (`_handle_label_frame_get`, `_handle_label_frame_put`, `_handle_model_audit_skip`, `_handle_model_audits`, `_handle_label_home`), `infra/backend.yaml` (parameters `LabelKeep` default `"0"` and `LabelKeepLost` default `"1"`, passed to the API function as `LABEL_KEEP` and `LABEL_KEEP_LOST`)
- Test: `tests/test_backend_api.py`, `tests/test_backend_template.py`

**Interfaces:**
- Consumes: Tasks 13–15.
- Produces (when `LABEL_KEEP=1`; otherwise everything is as Task 6):
  - `GET /label/frames/{id}`: `studio.keeping` true; `studio.boxes` from the plan — kept: `{"box_id", "state": "kept", "answer", "from_time", "by": "you"}`; asked: `{"box_id", "state": "ask", "reason"}`; the check box: `reason` `check` plus `"earlier": {"answer", "from_time"}`; `studio.lost`: `[{"lost_id", "box", "answer", "from_time"}]`; `studio.marks`: the kept marks with `"kept": true, "from_time"`; `studio.check`: the box id or null. A frame `plan_for` gives no plan for is served as in Task 6.
  - `PUT /label/frames/{id}`: the server recomputes the plan and requires an answer for every `ask` box and a result for every lost spot (`result` `other` needs a product); a kept box the body also answers is taken as the person's ("answer again"). It stores: person's answers without `kept_from`, kept answers with it; `missed_json` = the body's marks (a mark at the same x, y as a kept mark keeps its `kept_from`) plus one mark per lost spot answered `still` (the spot's box centre, its product, `kept_from` = the spot's source) or `other` (the chosen product, no `kept_from`); `checks_json` = `[{"box_id", "earlier", "kept_from", "first", "same", "final"}]` when the plan has a check; `lost_json` = `[{"lost_id", "box", "answer", "result"[, "other"]}]`. Then `advance_day` for that day; the response's `closed` are the ids it closed and `next` the first pending hourly frame of the day after this one (null when none). When the body does not cover the plan (someone saved an earlier frame meanwhile): 409 `PLAN_CHANGED` and nothing stored.
  - `POST /model/audits/{id}/skip`: after storing the skip, `advance_day` for that day.
  - `GET /model/audits` and `GET /label/home`: before answering, `advance_day` for every camera-day that has a pending hourly frame.

- [ ] **Step 1: Write the failing tests** (set the env with `monkeypatch`): `with keeping on a later frame shows kept boxes and asks only the new one`; `the check box does not carry its answer as kept and names the earlier one`; `saving stores the person's answers bare and the kept ones with kept_from`; `saving closes the frames after it that have nothing new and names the next one` (three frames: the save answers the middle one, the third closes; `closed == [third]`, `next is None`); `a lost spot answered still becomes a mark with the old product`; `a save that misses a lost spot's result is refused`; `a save against an old plan answers 409 and stores nothing`; `skipping a frame lets the next one close`; `listing pending frames first closes what can be closed`; `with LABEL_KEEP_LOST=0 no lost spot is served`; `with keeping off the same frames ask every box`. In `tests/test_backend_template.py`: the API function's environment has `LABEL_KEEP` and `LABEL_KEEP_LOST` from the two parameters.
- [ ] **Step 2: Run** — expected: fail.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** `python -m pytest tests/test_backend_api.py tests/test_backend_template.py tests/test_keep_store.py -q` — expected: all pass.
- [ ] **Step 5: Commit** (`API: the studio keeps answers when LABEL_KEEP is on`).

### Task 17: Correcting a source answer moves what was kept from it

**Files:**
- Modify: `backend/keep_store.py`, `backend/api/handler.py` (`_handle_label_frame_put` on a frame that was already done)
- Test: `tests/test_keep_store.py`, `tests/test_backend_api.py`

**Interfaces:**
- Produces: `keep_store.rederive(table, frames: list[dict], source: str, answer: str, look_alikes) -> list[str]` — on every other frame of `frames` (one day), each verdict whose `kept_from` is `source` is rewritten for `answer` (`verdict_for` on that frame's own box, `normalise_answers`, `kept_from` unchanged); returns the audit ids changed. Saving a done frame again calls it for each box whose answer changed.
- A done frame opened in the studio (from the day strip) is served with every box `ask` and its stored answers in `studio.prefill`, kept ones included. On its save: an answer equal to the stored kept answer keeps that verdict's `kept_from`; a changed one loses it; a frame the system had closed becomes the person's (`labeled_by` their e-mail, `keep_closed` removed, `misses_checked` true).

- [ ] **Step 1: Write the failing tests**: `a frame the system closed, saved by a person, is theirs and keeps kept_from on the answers they left alone`; `a corrected answer reaches the frames that kept it and no other verdict` (06:20 box 1 Hot → kept on 06:40 and 07:10; re-save 06:20 box 1 as Original; both later verdicts now read Original through `keep.answer_of`, their other verdicts are byte-identical); `a kept answer whose box the model named differently becomes right or wrong for that box` (the later frame's box is named `original145`: after the correction its verdict is `correct`).
- [ ] **Step 2: Run** — expected: fail.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** both files — expected: all pass.
- [ ] **Step 5: Commit** (`Backend: kept answers follow their source when it is corrected`).

### Task 18: Measures that need a person's look skip frames nobody opened

**Files:**
- Modify: `backend/audit_scoring.py` (`frame_tallies`, `_per_sku`'s missed units, `display_agreement`, `summarize`), `backend/api/handler.py` (`_handle_model_labellers`, `_handle_model_my_labels`), `backend/label_checks.py`, `backend/label_agreement.py` (wherever a set of labellers is built), `frontend/components/model/ModelQualityView.tsx` (one sentence)
- Test: `tests/test_audit_scoring.py`, `tests/test_backend_api.py`, `tests/test_label_checks.py`

**Interfaces:**
- Produces: on a frame with `keep_closed`, the tallies `unit_count_mae`, `unit_count_accuracy_avg`, `exact_match_rate`, `minor_error_rate`, `exact_or_minor`, `missed_sku_rate` and the presence tallies are `(0, 0)`; the identification, false-detection, confidence and unrecognised tallies count as on any frame. `display_agreement` does not take a `keep_closed` frame as "the labeller saw the display". `summarize(...)["kept"] = {"answers": int, "kept": int}` over the frames it was given (verdicts and marks; kept = those with `kept_from`). `keep.KEPT_BY` is never listed or counted as a labeller, and a labeller's own tallies count the answers they gave (verdicts and marks without `kept_from`).
- The training loop must read kept answers exactly as a person's (hoang's decision, spec 5.5) with no change to its code. Tests only, in `tests/test_clean_labels.py` and `tests/test_ops_audit_facts.py`: `a training frame the system closed gives the same rows as the same frame saved by a person` (`label_rows`, `gallery_rows`, `missed_points`, and the flavour count behind `clean_new`). If one of them fails, stop and report: the spec says the loop needs no change.

- [ ] **Step 1: Write the failing tests**: `a frame nobody opened counts for names and not for counts` (one person-saved and one keep-closed scoring frame with the same boxes: `overall_identification_accuracy` n doubles, `missed_sku_rate` n is that of the first frame alone); `the display check is not judged on a frame nobody opened`; `summarize reports how many answers were kept`; `the system is not a labeller` (labellers list, my-labels of any user, `label_checks`' labeller set).
- [ ] **Step 2: Run** — expected: fail.
- [ ] **Step 3: Implement.** The Model page shows, beside the number of labelled frames: "N of M answers were kept from an earlier answer the same day." (hidden when N is 0).
- [ ] **Step 4: Run** `python -m pytest tests/test_audit_scoring.py tests/test_backend_api.py tests/test_label_checks.py tests/test_label_agreement.py tests/test_clean_labels.py tests/test_ops_audit_facts.py -q`, then `npm test && npx tsc --noEmit` — expected: all pass.
- [ ] **Step 5: Commit** (`Scoring: count and display measures skip frames nobody opened; the Model page says how much was kept`).

### Task 19: The opening page's numbers with keeping

**Files:**
- Modify: `backend/keep.py` (`estimate_day`), `backend/api/handler.py` (`_handle_label_home` passes it), `backend/label_home.py` if `did` needs the kept frames
- Test: `tests/test_keep.py`, `tests/test_label_home.py`, `tests/test_backend_api.py`

**Interfaces:**
- Produces: `keep.estimate_day(frames: list[dict], catalog: set[str], *, lost_on: bool) -> dict` → `{"boxes", "kept", "closed", "asks", "about"}` for one day's frames (every kind, by capture time): it walks the pending hourly frames in order as `advance_day` would, taking every asked box as answered with a product (so later frames keep from it); `asks` = asked boxes + lost spots + checks; `closed` = frames that would close; `about` is true when any lost spot was counted (they depend on answers not yet given). Frames already done count in none of the numbers.

- [ ] **Step 1: Write the failing tests**: `the estimate matches what the walk then does when every asked box turns out to be a product` (build a five-frame day, compare `estimate_day` with the count of asks actually served by `plan_for` after answering each frame in turn); `a day with keeping off costs every box` (the handler's fallback estimate from Task 7 still used when `LABEL_KEEP` is not 1); `about is set only when a lost spot was counted`.
- [ ] **Step 2: Run** — expected: fail.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** the three files — expected: all pass.
- [ ] **Step 5: Commit** (`API: the worklist says how many answers each job really needs`).

### Task 20: The workbench shows what was kept

**Files:**
- Modify: `frontend/components/label/*`, `frontend/lib/label-studio.ts` and its test only where a rule is missing
- Reference: the prototype again (kept boxes, reasons, the check, the day strip, "closed by themselves")

- [ ] **Step 1:** Go through Task 10's list items 2–4 for the keeping case and add what Phase B left unreachable: kept boxes from `by: "you"`, the pills `New here`, `Looks different` (no earlier product named), `Check`, the lost spot with its three buttons, pale kept marks, the info line's "closed by themselves" from the save's `closed`, the day strip's `kept` status, a 409 `PLAN_CHANGED` handled by fetching the frame again and keeping the answers that still apply (through `loadDraft`).
- [ ] **Step 2: Add lib tests** for anything new in `label-studio.ts` (for example: `after a plan change the draft keeps the answers whose boxes are still asked`).
- [ ] **Step 3: Check by hand** against the stub with `LABEL_KEEP=1` on a day of at least four frames: a first frame asked in full, a later frame with kept boxes and one new spot, a check answered differently and `U`, a lost spot answered each of the three ways, a frame that closes by itself appearing in the strip. Then `npm test`, `npx tsc --noEmit`, `npm run build`, `npm run lint`.
- [ ] **Step 4: Commit** (`Website: kept answers, checks and lost boxes in the workbench`).

### Task 21: The measurement before switching on

**Files:**
- Create: `scripts/keep_measure.py`
- Test: `tests/test_keep_measure.py`

**Interfaces:**
- Consumes: `keep.units_of`, `keep.plan_boxes`, `keep.answer_of`.
- Produces: `measure(frames: list[dict]) -> dict` over done hourly frames of one camera (any days) → `{"days", "frames", "boxes", "with_look", "kept", "kept_share", "kept_same", "kept_same_share", "flavour_swapped", "flavour_swapped_share", "same_person_pairs", "same_person_flavour_swapped_share"}`; CLI `python scripts/keep_measure.py --audits FILE.json [--from YYYY-MM-DD]` prints the table per day and in total, and a last line `PASS` or `BELOW` against kept share ≥ 0.75 and same-person flavour swap ≤ 0.02 (spec 5.9; the decision is hoang's).

- [ ] **Step 1: Write the failing test**: a three-frame day built with Task 13's helpers where one kept box's stored answer is another flavour: `kept` 4, `kept_same` 3, `flavour_swapped` 1, shares to three decimals; a frame whose boxes have no look adds to `boxes` and not to `with_look` or `kept`.
- [ ] **Step 2: Run** — expected: fail.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** `python -m pytest tests/test_keep_measure.py -q` and the whole suite `python -m pytest -q`, `ruff check . && ruff format --check .` — expected: all pass.
- [ ] **Step 5: Commit** (`Script: measure what keeping would have done on labelled days`).

---

## Operations (each step waits for hoang's OK; none is part of the code tasks)

### Task 22: Put Phase A live — looks

- [ ] Show hoang what will change: the worker on HUYHOANG moves to this branch's commit with `MILK_BOX_LOOKS=1` in `worker.env` (restart by the `milk-worker` task); the backend gets the Task 3 code by a change set. Name the rollback (previous branch and `worker.env` backup; previous backend release). Wait for his OK.
- [ ] Before the worker change: on HUYHOANG, run the suite in the deployed clone's environment and time `with_looks` on 20 stored frames; if it adds more than 50 ms a frame, stop and tell hoang.
- [ ] After: read 10 new captures from the captures table and one newly sampled frame: every box of 4 px or more has a 192-character `look`; the Dashboard's counts for the hour match the hour before within their usual spread; the CV Output export opens with the same columns.

### Task 23: Put Phase B live — the studio, keeping off

- [ ] Show hoang the Label page on a local build; wait for his OK; deploy backend (change set, template included for the two parameters, both at their defaults) and website (Amplify manual deploy) as earlier releases were; add the new backend modules (`keep.py`, `keep_store.py`, `label_home.py`) to the API Lambda's package list.
- [ ] After: with the team check account, open `/label`, label one pending frame, skip one with a reason, relabel nothing; confirm the saved row has the old shape and the Model page reads it.

### Task 24: Measure, then switch keeping on

- [ ] When at least 2 days have looks from the worker and frames labelled by a person: export the audits, run `scripts/keep_measure.py`, give hoang the table and the `PASS`/`BELOW` line together with: the loop will receive more finished training frames than today, so `min_clean_labels` (300) is reached sooner; ask whether to switch on now and whether to change that number first. Do not switch on while a training run is collecting labels unless he says so.
- [ ] On his OK: set `LabelKeep` to `"1"` by a change set. Watch the first day: frames closed by the system, checks asked and how many matched, lost spots asked; report them to him the next morning.
- [ ] To switch off: `LabelKeep` back to `"0"`; stored labels need no change.

### Task 25: The loop's part (rides with the next loop install)

- [ ] Task 4's code reaches HUYHOANG with the self-labelling install (that plan's Task 14, after the 5-flavour run has ended and with hoang's OK). After it: the `training` status row shows `holdout_day`, and the next pushed review frames carry looks.

---

## Not in this plan

- Gallery counts per flavour and "cans added to the fixed test" on the opening page (spec 5.6 shows them only when the loop publishes them; publishing them is left for later).
- Drawing a box for a missed can; a pinned "not sure" note; keeping across days (spec 8).
