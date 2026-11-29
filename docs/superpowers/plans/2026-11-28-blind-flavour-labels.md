# Blind flavour labels Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** On every frame opened in the labeller, a box named as a product that has same-brand look-alikes in the
catalogue reaches the browser without its name; the person picks the flavour, and the backend stores the answer in
today's shape (plus `"blind": true`), so every reader of the answers works unchanged.

**Architecture:** A new pure backend module `blind_labels.py` builds look-alike groups from the SKU master and turns
stored boxes and answers into what the browser may see (serve) and browser answers into stored answers (normalise).
The API's three audit responses (GET detail, PUT save, POST skip) use it, behind the env switch
`LABEL_BLIND_FLAVOURS`. The labeller already handles "?" boxes (`needs_flavour`); it gains flavour keys, quick-pick
buttons and a Per SKU table without the Model column on such frames.

**Tech Stack:** Python 3.12 Lambdas (boto3, moto + pytest), Next.js labeller (TypeScript, `node --test`).

**Spec:** `docs/superpowers/specs/2026-11-28-blind-flavour-labels-design.md`

## Global Constraints

- Env switch: `LABEL_BLIND_FLAVOURS` on the API Lambda; absent = on, `"0"` = off. Read at call time.
- Flavour keys, in order: `q w e r t y u i o p` (case-insensitive).
- Hint line, exact copy: `Products that come in several flavours show no name: pick the flavour you see (keys Q, W, E…).`
- Look-alike group = active (`is_active` not false), not merged (`merged_into` empty) labels with the same
  (`brand`, `category`); a label is hidden when its group has 2 or more labels; group order = product name (`sku_id`).
- No change to the worker, the ingest Lambda, `LABEL_RULE` ("B") or any stored audit field other than the optional
  `"blind": true` on a verdict.
- Backend modules are imported as top-level modules (Lambda zip root): at deploy time `blind_labels.py` joins the API
  list of `C:\Users\huyho\milk_store_labels\ops_loop_tools_20261127\deploy\package_lambdas.py`.
- Commits: `git -c user.name=Protein-17012006 -c user.email=193206418+Protein-17012006@users.noreply.github.com commit`,
  message ends with `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`.
- Python: `PY=/c/Users/huyho/AppData/Local/Temp/claude/cf23e0181d28b9db/d784bd5c-f3c9-452f-a00b-c9c0fe504e3e/scratchpad/venv/Scripts/python.exe`
  (pytest, moto, ruff). Baseline at d58e157: the full suite passes.

## Review Focus

1. A done frame labelled before this change (answers given while the name showed) is reopened (Relabel them): its
   blind boxes must come back unjudged, never pre-filled with the old answer (which would show the model's name).
   Test: Task 2 `test_summary_counts_frames_labelled_before_rule_a` (updated) and Task 1
   `test_reopening_shows_only_answers_given_without_the_name`.
2. A merged frame of a parallel run: the same-name boxes are hidden too, the private keys still never leave, and the
   candidate's tally is what the old flow gave. Test: Task 2
   `test_a_comparison_frame_answered_blind_tallies_as_before`.
3. A check sheet (part 3) answered blind against a key labelled blind: agreement counts a matching pick as agreeing.
   Test: Task 2 `test_a_check_sheet_answered_blind_agrees_with_a_key_answered_blind`.
4. A browser that loaded a frame while names showed (before the deploy, or with the switch off) saves "Right" on a
   box that is now hidden: the save must still succeed, stored as a plain "correct". Test: Task 1
   `test_a_right_from_a_browser_that_saw_the_name_is_kept_without_the_mark`.
5. TH boxes keep their name, and "Mark the rest right" still marks them. Test: Task 2
   `test_a_th_box_keeps_its_name`.

---

### Task 1: The `blind_labels` module

**Files:**
- Create: `backend/blind_labels.py`
- Test: `tests/test_blind_labels.py`

**Interfaces:**
- Produces:
  - `class LookAlikes` (frozen dataclass): `groups: dict[str, tuple[str, ...]]` (label → its group, every active
    unmerged label, singletons included), `rank: dict[str, int]` (label → place in product-name order);
    `hidden(label: str | None) -> bool` (group of 2+); `choices(*labels: str | None) -> list[str]` (union of the
    groups of the known labels, in `rank` order; unknown/None labels add nothing).
  - `NONE: LookAlikes` (empty: nothing hidden, no choices).
  - `look_alike_groups(masters: list[dict], defaults: Mapping[str, dict]) -> LookAlikes`.
  - `serve_boxes(boxes: list[dict], look: LookAlikes) -> list[dict]` (new dicts; input untouched).
  - `serve_verdicts(boxes: list[dict], verdicts: list[dict], look: LookAlikes) -> list[dict]`.
  - `normalise_answers(boxes: list[dict], verdicts: list[dict], look: LookAlikes) -> list[dict]`.

- [x] **Step 1: Write the failing tests** in `tests/test_blind_labels.py` (import as `tests/test_label_signals.py`
  does: `sys.path.insert(0, <repo>/backend)`). Fixture rows: the 4 Slide labels (`brand` "Slide", `category`
  "Snacks", names "Slide Original 145g", "Slide Cheese 145g", "Slide Hot & Spicy 160g", "Slide Sour Cream & Onion
  150g"), `TMP-MLK-TH-00` (brand "TH true MILK", "Milk") and `TMP-MLK-TH-01`/`-02` with `merged_into` set;
  `SLIDE = ["cheese145", "hot160", "original145", "sourcream150"]`, `LOOK = look_alike_groups(MASTERS, {})`.

```python
def test_flavours_of_one_brand_hide_their_name_and_a_merged_brand_does_not():
    assert all(LOOK.hidden(s) for s in SLIDE) and LOOK.choices("hot160") == SLIDE
    assert not LOOK.hidden("TMP-MLK-TH-00") and not LOOK.hidden("TMP-MLK-TH-01") and not LOOK.hidden(None)


def test_a_product_no_longer_sold_or_without_a_brand_stands_alone():
    look = look_alike_groups(
        [
            row("cheese145", "Slide Cheese 145g", is_active=False),
            row("hot160", "Slide Hot & Spicy 160g"),
            row("x1", "X", brand=None),
        ],
        {},
    )
    assert not look.hidden("hot160") and not look.hidden("x1") and not look.hidden("cheese145")


def test_labels_the_master_lacks_come_from_the_default_table():
    defaults = {"original145": {"sku_id": "Slide Original 145g", "brand": "Slide", "category": "Snacks"}}
    assert look_alike_groups([row("hot160", "Slide Hot & Spicy 160g")], defaults).choices("hot160") == [
        "hot160",
        "original145",
    ]


def test_a_named_slide_box_is_served_without_its_name():
    boxes = [
        {"box_id": 1, "sku_id": "hot160", "conf": 0.9, "box": [1, 2, 3, 4]},
        {"box_id": 2, "sku_id": "TMP-MLK-TH-00", "conf": 0.8, "box": [5, 6, 7, 8]},
    ]
    served = serve_boxes(boxes, LOOK)
    assert served[0] == {
        "box_id": 1,
        "sku_id": None,
        "conf": 0.9,
        "box": [1, 2, 3, 4],
        "needs_flavour": True,
        "look_alikes": SLIDE,
    }
    assert served[1] == boxes[1] and boxes[0]["sku_id"] == "hot160"


def test_a_disputed_box_gets_the_flavours_of_both_names():
    box = {
        "box_id": 3,
        "sku_id": None,
        "needs_flavour": True,
        "src": "both",
        "live_sku": "TMP-MLK-TH-00",
        "cand_sku": "hot160",
        "conf": 0.7,
        "box": [0, 0, 1, 1],
    }
    assert serve_boxes([box], LOOK)[0]["look_alikes"] == [*SLIDE, "TMP-MLK-TH-00"]


def test_with_blind_off_nothing_changes():
    boxes = [{"box_id": 1, "sku_id": "hot160", "conf": 0.9, "box": [1, 2, 3, 4]}]
    assert serve_boxes(boxes, NONE) == boxes
    assert serve_verdicts(boxes, [{"box_id": 1, "verdict": "correct"}], NONE) == [{"box_id": 1, "verdict": "correct"}]


def test_a_picked_flavour_is_stored_as_the_model_right_or_wrong_and_marked_blind():
    boxes = [{"box_id": i, "sku_id": "hot160"} for i in (1, 2, 3)] + [{"box_id": 4, "sku_id": "TMP-MLK-TH-00"}]
    got = normalise_answers(
        boxes,
        [
            {"box_id": 1, "verdict": "wrong_sku", "true_sku_id": "hot160"},
            {"box_id": 2, "verdict": "wrong_sku", "true_sku_id": "original145"},
            {"box_id": 3, "verdict": "out_of_scope"},
            {"box_id": 4, "verdict": "correct"},
        ],
        LOOK,
    )
    assert got == [
        {"box_id": 1, "verdict": "correct", "blind": True},
        {"box_id": 2, "verdict": "wrong_sku", "true_sku_id": "original145", "blind": True},
        {"box_id": 3, "verdict": "out_of_scope", "blind": True},
        {"box_id": 4, "verdict": "correct"},
    ]


def test_a_right_from_a_browser_that_saw_the_name_is_kept_without_the_mark():
    assert normalise_answers([{"box_id": 1, "sku_id": "hot160"}], [{"box_id": 1, "verdict": "correct"}], LOOK) == [
        {"box_id": 1, "verdict": "correct"}
    ]


def test_naming_the_model_own_name_as_the_right_sku_means_right_even_with_blind_off():
    assert normalise_answers(
        [{"box_id": 1, "sku_id": "hot160"}], [{"box_id": 1, "verdict": "wrong_sku", "true_sku_id": "hot160"}], NONE
    ) == [{"box_id": 1, "verdict": "correct"}]


def test_an_answer_on_a_disputed_box_is_marked_blind_and_never_turned_into_right():
    got = normalise_answers(
        [{"box_id": 1, "sku_id": None, "needs_flavour": True}],
        [{"box_id": 1, "verdict": "wrong_sku", "true_sku_id": "hot160"}],
        LOOK,
    )
    assert got == [{"box_id": 1, "verdict": "wrong_sku", "true_sku_id": "hot160", "blind": True}]


def test_reopening_shows_only_answers_given_without_the_name():
    boxes = [{"box_id": i, "sku_id": "hot160"} for i in (1, 2, 3)] + [{"box_id": 4, "sku_id": "TMP-MLK-TH-00"}]
    stored = [
        {"box_id": 1, "verdict": "correct", "blind": True},
        {"box_id": 2, "verdict": "wrong_sku", "true_sku_id": "original145", "blind": True},
        {"box_id": 3, "verdict": "correct"},  # given while the name showed
        {"box_id": 4, "verdict": "correct"},
    ]
    assert serve_verdicts(boxes, stored, LOOK) == [
        {"box_id": 1, "verdict": "wrong_sku", "true_sku_id": "hot160", "blind": True},
        {"box_id": 2, "verdict": "wrong_sku", "true_sku_id": "original145", "blind": True},
        {"box_id": 4, "verdict": "correct"},
    ]
```

- [x] **Step 2: Run them to see them fail**

Run: `cd milk_demo && $PY -m pytest tests/test_blind_labels.py -q -p no:cacheprovider`
Expected: collection error, `ModuleNotFoundError: No module named 'blind_labels'`.

- [x] **Step 3: Implement `backend/blind_labels.py`** with the Interfaces above; module docstring points at the spec.
  - `look_alike_groups`: rows = masters with `model_alias`, then `defaults` entries for labels not in masters;
    skip `is_active is False` and truthy `merged_into`; a row without `brand` is its own group; `rank` sorts all kept
    labels by (`sku_id`, label).
  - `serve_boxes`: a `needs_flavour` box gets `look_alikes = look.choices(live_sku, cand_sku)` when that is not empty;
    a box whose `sku_id` is hidden becomes `{**box, "sku_id": None, "needs_flavour": True, "look_alikes":
    look.choices(sku_id)}`; anything else is copied as is. Private keys stay; `compare.public_boxes` drops them later.
  - `serve_verdicts`: for a box whose stored `sku_id` is hidden and that is not `needs_flavour`: drop verdicts without
    `blind`; a blind `correct` becomes `{"box_id", "verdict": "wrong_sku", "true_sku_id": <stored sku_id>, "blind":
    True}`; all other verdicts pass through.
  - `normalise_answers`: per verdict, in order: (1) `wrong_sku` whose `true_sku_id` equals the box's non-None `sku_id`
    → `{"box_id", "verdict": "correct"}`; (2) if the box was served without a name (`needs_flavour` or hidden
    `sku_id`) and the *incoming* verdict is not `correct` → add `"blind": True`.

- [x] **Step 4: Run the tests and see them pass**

Run: `$PY -m pytest tests/test_blind_labels.py -q -p no:cacheprovider` → 11 passed.
Run: `$PY -m ruff check backend/blind_labels.py tests/test_blind_labels.py && $PY -m ruff format --check backend/blind_labels.py tests/test_blind_labels.py` → clean.

- [x] **Step 5: Commit** — `git add backend/blind_labels.py tests/test_blind_labels.py`, message
  `Blind flavours: look-alike groups, serving and storing answers without the model's name`.

### Task 2: The API serves and saves frames through `blind_labels`

**Files:**
- Modify: `backend/api/handler.py` (`import blind_labels`; `_audit_view`; `_handle_model_audit_get`;
  `_handle_model_audit_put`; `_handle_model_audit_skip`; one new helper)
- Test: `tests/test_backend_integration_moto.py` (new section at the end + old tests per the rule in Step 5)

**Interfaces:**
- Consumes: Task 1's `LookAlikes`, `NONE`, `look_alike_groups`, `serve_boxes`, `serve_verdicts`, `normalise_answers`.
- Produces: `_look_alikes(masters: list[dict]) -> blind_labels.LookAlikes` (NONE when `LABEL_BLIND_FLAVOURS` is
  "0", else `look_alike_groups(masters, DEFAULT_ALIAS_MAP)`); `_audit_view(item, look=blind_labels.NONE)`.

- [x] **Step 1: Write the failing tests** in a new section `# --- Blind flavours (spec
  2026-11-28-blind-flavour-labels-design) ---`. `SLIDE = ["cheese145", "hot160", "original145", "sourcream150"]`.
  - `test_a_slide_box_reaches_the_browser_without_its_name`: `_one_pending_audit(ingest)`; GET detail; every box ==
    `{"box_id": i, "sku_id": None, "conf": 0.9, "box": [...], "needs_flavour": True, "look_alikes": SLIDE}` (exact
    key set, so no key carries the name); `detail["verdicts"] == []`.
  - `test_a_picked_flavour_is_stored_as_right_or_wrong_and_marked_blind`: PUT
    `[{1, wrong_sku, hot160}, {2, wrong_sku, original145}]` → 200; stored `verdicts_json` ==
    `[{1, correct, blind: True}, {2, wrong_sku, original145, blind: True}]`; the response's verdicts ==
    `[{1, wrong_sku, hot160, blind: True}, {2, wrong_sku, original145, blind: True}]`.
  - `test_a_skipped_frame_does_not_carry_the_name_either`: POST skip `blocked` → every response box has
    `sku_id` None.
  - `test_a_th_box_keeps_its_name`: `_one_pending_audit(ingest, counts=(("TMP-MLK-TH-00", 2),))` → boxes keep
    `sku_id` "TMP-MLK-TH-00" and have no `needs_flavour` / `look_alikes`.
  - `test_with_blind_flavours_off_the_browser_sees_names_as_before`: `monkeypatch.setenv("LABEL_BLIND_FLAVOURS",
    "0")`; GET → `sku_id` "hot160", no `look_alikes`; PUT `[{1, correct}, {2, wrong_sku, original145}]` → stored
    exactly that (no `blind`).
  - `test_a_comparison_frame_answered_blind_tallies_as_before`: `_parallel_candidate(); _both_read(ingest,
    "140700")`; sample hour 20261121-14; GET → 3 boxes, all `sku_id` None, `needs_flavour` True, `look_alikes` SLIDE,
    none with a key of `PRIVATE`; PUT picks `[{1, wrong_sku, hot160}, {2, wrong_sku, original145}, {3, wrong_sku,
    hot160}]`; then `compare.tally([<stored audit read as in _whole_audit>], "v2")` ==
    `{"frames": 1, "days": 1, "cand_wins": 1, "live_wins": 0, "per_sku": {"hot160": {"units": 2, "live_right": 1,
    "cand_right": 2}, "original145": {"units": 1, "live_right": 0, "cand_right": 0}}}`.
  - `test_a_check_sheet_answered_blind_agrees_with_a_key_answered_blind`: key frame (`_frame_to_label(8)`) labelled by
    ADMIN (team_admin) with picks `[{1, wrong_sku, hot160}, {2, wrong_sku, original145}]` and marked as key (PUT
    `/answer-key`); `_nine_frames(api, ANN)`; the sheet's GET shows both boxes without a name; ANN answers it with
    picks `[{1, wrong_sku, hot160}, {2, wrong_sku, cheese145}]`; `label_agreement.compare(<key's key_verdicts_json>,
    [], <sheet's verdicts_json>, [])` gives `boxes` 2, `boxes_agree` 1.

- [x] **Step 2: Run them to see them fail**

Run: `$PY -m pytest tests/test_backend_integration_moto.py -q -p no:cacheprovider -k "blind or th_box_keeps or tallies_as_before or skipped_frame_does_not"`
Expected: failures on the served names (boxes still carry `hot160`), not errors in the tests.

- [x] **Step 3: Implement in `backend/api/handler.py`**
  - `_look_alikes(masters)` as in Interfaces (`os.environ.get("LABEL_BLIND_FLAVOURS", "1") == "0"` → NONE).
  - `_audit_view(item, look=blind_labels.NONE)`: from `_whole_audit`, `verdicts = serve_verdicts(stored boxes,
    verdicts, look)` and `ai_boxes = compare.public_boxes(serve_boxes(stored boxes, look))`; drop `_NOT_TOLD` as now.
  - GET detail: one SKU-master scan gives both `sku_choices` (via `_choices_of`) and `look`.
  - PUT: one scan gives the catalogue for `validate_labels` and `look`; `clean_verdicts` (as built today) goes
    through `normalise_answers(stored boxes, clean_verdicts, look)` before it is stored; respond `_audit_view(saved, look)`.
  - Skip: respond `_audit_view(saved, _look_alikes(<scan>))`.

- [x] **Step 4: Run the new tests and see them pass** (same command as Step 2) → all pass.

- [x] **Step 5: Run the whole suite and settle every old test that now fails**

Run: `$PY -m pytest -q -p no:cacheprovider`
Rule for each failing old test: if what it checks is what the browser sees or what is stored for a Slide box,
rewrite its expectations to the new behaviour with a comment `# blind flavours (spec 2026-11-28)`; otherwise it
trips only on the new shape, so start it with `monkeypatch.setenv("LABEL_BLIND_FLAVOURS", "0")` and a comment
`# names shown: this test is about <its subject>`. `test_summary_counts_frames_labelled_before_rule_a` takes the
first branch: the old answers are not filled in (`detail["verdicts"] == []`) and the relabel saves flavour picks.
Expected after the fixes: the whole suite passes; `ruff check .` and `ruff format --check .` are clean.

- [x] **Step 6: Commit** — handler + tests, message `Blind flavours: the API hides look-alike names from the
  labeller and stores the picks in today's shape`.

### Task 3: The labeller picks flavours with keys

**Files:**
- Modify: `frontend/lib/api.ts` (`ApiAuditBox.look_alikes?: string[]`, with a doc comment)
- Modify: `frontend/lib/audit-labeling.ts` (`LabelBox.look_alikes?: string[]`; new exports below)
- Modify: `frontend/components/model/AuditLabeler.tsx`
- Test: `frontend/lib/audit-labeling.test.ts`

**Interfaces:**
- Consumes: the GET detail box shape of Task 2 (`needs_flavour`, `look_alikes`).
- Produces: `FLAVOUR_KEYS: readonly string[]` (`["q","w","e","r","t","y","u","i","o","p"]`);
  `flavourForKey(key: string, box: LabelBox): string | null`; `showsModelTotals(boxes: LabelBox[]): boolean`.

- [x] **Step 1: Write the failing tests** in `frontend/lib/audit-labeling.test.ts`:

```ts
const blind = { box_id: 1, sku_id: null, needs_flavour: true, look_alikes: ["cheese145", "hot160", "original145", "sourcream150"] };
test("a flavour key picks that flavour for a box without a suggestion", () => {
  assert.equal(flavourForKey("q", blind), "cheese145");
  assert.equal(flavourForKey("R", blind), "sourcream150");
  assert.equal(flavourForKey("t", blind), null);
  assert.equal(flavourForKey("1", blind), null);
});
test("flavour keys do nothing on a box that has a suggestion", () => {
  assert.equal(flavourForKey("q", { box_id: 2, sku_id: "hot160" }), null);
});
test("the Model column shows only when every box has a suggestion", () => {
  assert.equal(showsModelTotals(twoHot), true);
  assert.equal(showsModelTotals([...twoHot, blind]), false);
});
```

- [x] **Step 2: Run them to see them fail**

Run: `cd milk_demo/frontend && npm test` → fails: `flavourForKey` / `showsModelTotals` are not exported.

- [x] **Step 3: Implement** the three exports in `audit-labeling.ts`, then in `AuditLabeler.tsx`:
  - keydown: before `verdictForKey`, `flavourForKey(e.key, box)`; a hit sets `{verdict: "wrong_sku", trueSku}` and
    moves to `nextUnjudged` (as keys 1, 3, 4 do).
  - box row of a `needs_flavour` box with `look_alikes`: one button per flavour (`data-flavour={label}`), text
    `"<KEY> · <name>"`, filled when it is the picked flavour; a click sets the same label and moves on.
  - Per SKU table: when `!showsModelTotals(boxes)`, only the Truth column, no red rows, and the note
    `Boxes without a suggestion count in Truth only.` under the table.
  - the hint paragraph: when any box needs a flavour, the Global Constraints hint line replaces today's `A ? box has
    no suggestion…` sentence.

- [x] **Step 4: Run the checks**

Run: `npm test` → all pass. `npx tsc --noEmit` → clean. `npm run build` → succeeds. `npm run lint` → only the 3
errors that predate the branch (set-state-in-effect).

- [x] **Step 5: Commit** — the four files, message `Labeller: flavour keys and quick picks for boxes without a
  suggestion; Per SKU shows Truth only on such frames`.

### Task 4: Whole-branch checks and notes

**Files:**
- Modify: `docs/superpowers/plans/2026-11-28-blind-flavour-labels.md` (tick the boxes, add the results line)

- [x] **Step 1: Run every check from a clean tree**

Run: `$PY -m pytest -q -p no:cacheprovider`, `$PY -m ruff check .`, `$PY -m ruff format --check .`, and in
`frontend/`: `npm test`, `npx tsc --noEmit`, `npm run build`, `npm run lint`.
Expected: all pass as in Tasks 1–3; record the counts in this plan.

- [x] **Step 2: Read the branch diff once against the spec's "Thất bại nếu" list** (name never served for a hidden
  box, no number changes meaning) and against Review Focus 1–5; fix anything found test-first.

- [x] **Step 3: Commit** the plan update, message `Docs: blind flavour labels plan, results`. Not pushed, not
  deployed: deploy notes are in the spec, section 6, plus `blind_labels.py` in the packaging list.

## Results (28/11/2026)

Built on `feat/blind-flavour-labels` (commits 0f73101, 35afe1f, b18f937 after the plan 16f1861). Checks at b18f937:
pytest 865 passed / 2 skipped (847 before: +11 unit, +7 API), `ruff check .` and `ruff format --check .` clean;
frontend `npm test` 155 (152 before), `npx tsc --noEmit` clean, `npm run build` ok, `npm run lint` = the 3 errors that
predate the branch. Four old API tests were rewritten to the new behaviour (they checked what the browser sees or what
is stored for a Slide box); none was switched off. Final review: self-review. Not pushed, not deployed.

### Task 5: A close-up of the highlighted box (spec 4.8, added 28/11 after the local trial)

**Files:**
- Modify: `frontend/lib/frame-geometry.ts` (new export below)
- Modify: `frontend/components/model/AuditLabeler.tsx`
- Test: `frontend/lib/frame-geometry.test.ts`

**Interfaces:**
- Produces: `closeUpRegion(box: Box, frameW: number, frameH: number): Region` — the box grown on every side by 1/5
  of its longer side, each side at least 80 frame px around its centre, kept inside the frame (moved in from an edge;
  a side longer than the frame is cut to it).

- [x] **Step 1: Write the failing tests** in `frontend/lib/frame-geometry.test.ts`:
  `closeUpRegion([1000, 500, 70, 140], 2560, 1440)` → `{ x: 972, y: 472, w: 126, h: 196 }` (a can);
  `closeUpRegion([800, 130, 32, 27], 2560, 1440)` → `{ x: 776, y: 103.5, w: 80, h: 80 }` (a small TH pack);
  `closeUpRegion([2540, 1430, 20, 10], 2560, 1440)` → `{ x: 2480, y: 1360, w: 80, h: 80 }` (a corner);
  `closeUpRegion([0, 0, 100, 1400], 2560, 1440)` → `{ x: 0, y: 0, w: 660, h: 1440 }` (taller than the frame).
- [x] **Step 2:** `npm test` fails: `closeUpRegion` is not exported.
- [x] **Step 3:** implement it; in `AuditLabeler.tsx` a section `data-close-up` at the top of the side panel,
  `sticky top-0`, an `<svg>` whose viewBox is `closeUpRegion` of the highlighted box, drawing the frame image and the
  box outline in its verdict colour (`styleOf`), height `min(300px, 35vh)`, with the line `Box #<id> · close-up`.
- [x] **Step 4:** `npm test`, `npx tsc --noEmit`, `npm run lint` (3 old errors only), `npm run build`; then the local
  trial (`trial\labeller.cjs peek`) shows the close-up of the highlighted box.
- [x] **Step 5: Commit** — message `Labeller: a close-up of the highlighted box, so a can's flavour can be read`.

Task 5 results (28/11): `npm test` 159 (+4 close-up tests, watched failing first), `npx tsc --noEmit` clean, `npm run lint` =
the 3 old errors, `npm run build` ok. Local trial on `AUD-CAM-S01-A-20261127-17`: the close-up of box #19 reads "Slide
NGUYÊN BẢN"; the close-up of a TH box shows the privacy mosaic it lies under. Nothing written to live.
