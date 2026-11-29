# Lon sót "không thấy vị" (B1) và lon bị che (B2) — kế hoạch làm

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Người chấm đánh dấu được một lon sót là "<brand> — flavour not visible". Lon đó được đếm riêng, không vào số của vị nào.

**Architecture:** Điểm sót "không thấy vị" lưu `sku_id: null` kèm `look_alikes`, tức nhóm sản phẩm giống nhau mà `blind_labels.look_alike_groups` đã tính. Mọi chỗ đọc điểm sót theo vị bỏ qua điểm không có vị. Tóm tắt trang Model đếm chúng riêng theo nhóm. Màn chấm có thêm một lựa chọn cho mỗi nhóm.

**Tech Stack:** Python 3.12 (Lambda API và ingest, pytest + moto), Next.js/TypeScript (node:test), DynamoDB.

**Spec:** `docs/superpowers/specs/2026-11-29-missed-flavour-not-visible-design.md`

## Global Constraints

- Nhánh `feat/deploy-bundle-20261129` trong `C:\Users\huyho\OneDrive\Desktop\Milk_Demo\milk_demo`. Không push, không deploy, không đụng AWS thật.
- Commit bằng `git -c user.name="Nguyen Huy Hoang" -c user.email="193206418+Protein-17012006@users.noreply.github.com" commit …`. Thông điệp kết thúc bằng dòng `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`.
- Python: `C:\Users\huyho\AppData\Local\Temp\claude\cf23e0181d28b9db\d784bd5c-f3c9-452f-a00b-c9c0fe504e3e\scratchpad\venv\Scripts\python.exe` (gọi tắt là `PY`). Cùng thư mục có `ruff.exe`. Lệnh `ruff check .` và `ruff format --check .` phải sạch, dòng tối đa 120 ký tự.
- Frontend: chạy `npm test`, `npx tsc --noEmit`, `npm run build` trong `frontend/`. `npm run lint` chỉ được còn 3 lỗi cũ (CategoryProductsView, SettingsView, lib/auth).
- Dạng lưu, đúng như spec: `{"sku_id": null, "look_alikes": [<nhãn của nhóm, theo thứ tự tên sản phẩm>], "x": <số>, "y": <số>}`. Điểm có vị giữ nguyên `{"sku_id", "x", "y"}`, không có khóa `look_alikes`.
- Chữ trên giao diện bằng tiếng Anh. Tên nhóm: `"<brand> — flavour not visible"` (dấu gạch dài U+2014).
- Câu hướng dẫn B2, chép nguyên văn: `A can that is covered (under a bag, behind a tub or a net) is still on the shelf: mark it too. Only its lid shows? Pick '<brand> — flavour not visible'.` Trong màn chấm, `<brand>` là brand của nhóm đầu tiên.
- Bash heredoc ở máy này làm mất dấu `\`, nên viết file bằng công cụ Write/Edit.

## Review Focus

1. Một frame lưu trước B1 (mọi điểm đều có vị) mở lại và lưu lại không đổi gì: điểm có vị không mang thêm `look_alikes`. Test có sẵn `test_saving_labels_marks_the_audit_done` giữ điều này. Task 1 không được làm nó đỏ.
2. Điểm "không thấy vị" mà nhóm không còn khớp danh mục (nhóm mất một vị, "nhóm" chỉ có một sản phẩm như TH, hay thiếu `look_alikes`) bị từ chối bằng 400 `INVALID_LABELS`, câu báo nêu tọa độ của điểm, không phải lỗi 500. Thuộc Task 1.
3. `look_alikes` gửi lên theo thứ tự khác với thứ tự được trả về vẫn được nhận, và được lưu theo thứ tự của nhóm. Thuộc Task 1.
4. Tờ kiểm có đáp án là lon "không thấy vị", gặp lon có vị của người chấm ở cùng chỗ và vị đó thuộc nhóm: khớp. Hai nhóm khác nhau: không khớp. Thuộc Task 2.
5. Một khung chạy song song mà bằng chứng duy nhất là một lon "không thấy vị": vẫn được tính là khung đã chấm, và `per_sku` không có khóa `None` (JSON phải đọc được). Thuộc Task 2.

---

### Task 1: Nhóm, kiểm tra, lưu và trả về cho màn chấm

**Files:**
- Modify: `backend/blind_labels.py` (`LookAlikes`, `look_alike_groups`; thêm `missed_groups`, `group_name`, `find_group`)
- Modify: `backend/audit_scoring.py:76-106` (`validate_labels`)
- Modify: `backend/api/handler.py`: `_handle_model_audit_get` (khoảng dòng 1818) và hàm lưu nhãn (khoảng dòng 1845-1895)
- Test: `tests/test_blind_labels.py`, `tests/test_audit_scoring.py`, `tests/test_backend_integration_moto.py`

**Interfaces:**
- Consumes: `blind_labels.LookAlikes`, `look_alike_groups(masters, defaults)`, `_look_alikes(masters)` của API, `_choices_of(masters)`.
- Produces:
  - `LookAlikes.brands: dict[str, str]`: nhãn → brand, chỉ cho nhãn có brand. Mặc định là dict rỗng.
  - `blind_labels.missed_groups(look: LookAlikes) -> list[dict]`: mỗi nhóm từ 2 sản phẩm trở lên đúng một lần, dạng `{"look_alikes": [nhãn theo thứ tự tên], "name": "<brand> — flavour not visible"}`. Các nhóm xếp theo hạng (`rank`) của nhãn đầu.
  - `blind_labels.group_name(look: LookAlikes, labels: Sequence[str]) -> str`: `"<brand> — flavour not visible"`, brand lấy từ nhãn đầu tiên có brand. Không có brand nào thì trả `"Flavour not visible"`.
  - `blind_labels.find_group(look: LookAlikes, labels: Sequence[str]) -> list[str] | None`: nhóm hiện có (từ 2 sản phẩm) có tập nhãn bằng `set(labels)`, theo thứ tự của nhóm. Không có thì `None`.
  - `audit_scoring.validate_labels(ai_boxes, verdicts, missed, catalog, groups: Collection[Sequence[str]] = ())`: chữ ký cũ cộng thêm tham số `groups`.
  - `GET /model/audits/{id}` trả thêm `missed_groups` (kết quả của `missed_groups`).
  - `PUT /model/audits/{id}` nhận và lưu điểm "không thấy vị" theo dạng lưu ở Global Constraints.

- [ ] **Step 1: Viết test đỏ cho nhóm** (`tests/test_blind_labels.py`, dùng `MASTERS`, `SLIDE`, `LOOK` có sẵn):

```python
def test_a_missed_can_can_be_marked_with_each_group_of_two_or_more():
    assert missed_groups(LOOK) == [{"look_alikes": SLIDE, "name": "Slide — flavour not visible"}]  # TH stands alone


def test_a_group_is_found_whatever_the_order_of_its_labels():
    assert find_group(LOOK, list(reversed(SLIDE))) == SLIDE
    assert find_group(LOOK, ["cheese145", "hot160"]) is None  # not a whole group
    assert find_group(LOOK, ["TMP-MLK-TH-00"]) is None  # one product is no group
    assert group_name(LOOK, SLIDE) == "Slide — flavour not visible"
    assert group_name(LOOK, ["no-such-label"]) == "Flavour not visible"
```

- [ ] **Step 2:** `PY -m pytest -q tests/test_blind_labels.py`. Kỳ vọng: FAIL vì `ImportError` (`missed_groups`, `find_group`, `group_name` chưa có).
- [ ] **Step 3:** Thêm `brands` vào `LookAlikes`, điền nó trong `look_alike_groups`, rồi viết `missed_groups`, `group_name`, `find_group` đúng chữ ký ở khối Interfaces.
- [ ] **Step 4:** Chạy lại lệnh ở Step 2. Kỳ vọng: PASS.
- [ ] **Step 5: Viết test đỏ cho phần kiểm tra** (`tests/test_audit_scoring.py`, bên cạnh các test `validate_labels` có sẵn):

```python
SLIDE_GROUP = ["cheese145", "hot160", "original145", "sourcream150"]


def test_a_missed_point_may_name_a_flavour_group_instead_of_a_flavour():
    catalog = set(SLIDE_GROUP) | {"TMP-MLK-TH-00"}
    unseen = {"sku_id": None, "look_alikes": list(reversed(SLIDE_GROUP)), "x": 10, "y": 20}
    assert validate_labels([], [], [unseen], catalog, groups=[SLIDE_GROUP]) == []
    bad = [
        {"sku_id": None, "look_alikes": ["cheese145", "hot160"], "x": 1, "y": 2},  # not a whole group
        {"sku_id": None, "look_alikes": ["TMP-MLK-TH-00"], "x": 3, "y": 4},  # one product
        {"sku_id": None, "x": 5, "y": 6},  # no group at all
    ]
    errors = validate_labels([], [], bad, catalog, groups=[SLIDE_GROUP])
    assert errors == [f"missed point at ({m['x']}, {m['y']}) needs a product or a flavour group" for m in bad]
```

- [ ] **Step 6:** `PY -m pytest -q tests/test_audit_scoring.py -k flavour_group`. Kỳ vọng: FAIL (`TypeError` vì chưa có tham số `groups`, hoặc ra lỗi "unknown sku None").
- [ ] **Step 7:** Trong `validate_labels`:
  - Điểm có `sku_id` khác `None`: kiểm như cũ.
  - Điểm có `sku_id is None`: hợp lệ khi `look_alikes` là list và `set` của nó bằng tập của một phần tử trong `groups` có từ 2 nhãn trở lên. Ngược lại thêm đúng câu báo trong test.
- [ ] **Step 8:** Chạy lại lệnh ở Step 6, rồi `PY -m pytest -q tests/test_audit_scoring.py`. Kỳ vọng: PASS hết.
- [ ] **Step 9: Viết test đỏ cho API** (`tests/test_backend_integration_moto.py`, cạnh `test_saving_labels_marks_the_audit_done`, cùng `_one_pending_audit`, `_call`, `AUDIT_14`):

```python
SLIDE_GROUP = ["cheese145", "hot160", "original145", "sourcream150"]  # product-name order of the seeded masters


@mock_aws
def test_a_missed_can_whose_flavour_is_not_visible_is_offered_saved_and_refused_when_not_a_group(monkeypatch):
    api, ingest = _backend(monkeypatch)
    _one_pending_audit(ingest)
    status, detail = _call(api, "GET", f"/v1/model/audits/{AUDIT_14}")
    assert status == 200
    assert detail["missed_groups"] == [{"look_alikes": SLIDE_GROUP, "name": "Slide — flavour not visible"}]
    verdicts = [
        {"box_id": 1, "verdict": "wrong_sku", "true_sku_id": "hot160"},
        {"box_id": 2, "verdict": "wrong_sku", "true_sku_id": "hot160"},
    ]
    unseen = {"sku_id": None, "look_alikes": list(reversed(SLIDE_GROUP)), "x": 7, "y": 9}
    body = {"verdicts": verdicts, "missed": [unseen], "misses_checked": True}
    status, saved = _call(api, "PUT", f"/v1/model/audits/{AUDIT_14}", body=body)
    assert status == 200
    assert saved["missed"] == [{"sku_id": None, "look_alikes": SLIDE_GROUP, "x": 7, "y": 9}]
    lone = {"sku_id": None, "look_alikes": ["TMP-MLK-TH-00"], "x": 1, "y": 1}
    status, err = _call(api, "PUT", f"/v1/model/audits/{AUDIT_14}", body={**body, "missed": [lone]})
    assert status == 400 and err["error"] == "INVALID_LABELS" and "missed point at (1, 1)" in err["message"]
```

- [ ] **Step 10:** `PY -m pytest -q tests/test_backend_integration_moto.py -k flavour_is_not_visible`. Kỳ vọng: FAIL (`KeyError: 'missed_groups'`).
- [ ] **Step 11:** Sửa API:
  - Trong hàm GET, tính `look = _look_alikes(masters)` một lần, rồi gán `view["missed_groups"] = blind_labels.missed_groups(look)`.
  - Trong hàm lưu, truyền `groups=[g["look_alikes"] for g in blind_labels.missed_groups(look)]` vào `validate_labels`.
  - `clean_missed` lưu điểm "không thấy vị" thành `{"sku_id": None, "look_alikes": blind_labels.find_group(look, m["look_alikes"]), "x": m["x"], "y": m["y"]}`. Điểm có vị giữ như cũ.
- [ ] **Step 12:** Chạy lại lệnh ở Step 10, rồi `PY -m pytest -q tests/test_backend_integration_moto.py tests/test_blind_labels.py tests/test_audit_scoring.py`, `ruff check .`, `ruff format --check .`. Kỳ vọng: PASS và sạch.
- [ ] **Step 13: Commit** các file trên với thông điệp `Labels: a missed can may be marked with its flavour group when the flavour is not visible`.

### Task 2: Đếm riêng ở mọi số theo vị

**Files:**
- Modify: `backend/audit_scoring.py`: `_truth_counts`, `_per_sku`, `_confusion`, `summarize`; thêm `missed_flavour_not_visible`
- Modify: `backend/compare.py` (`tally`, vòng lặp `missed`)
- Modify: `backend/label_agreement.py` (`compare`, phép so điểm sót)
- Modify: `backend/api/handler.py`, route tóm tắt (`summarize(chosen, processing, plans)`, khoảng dòng 2169)
- Test: `tests/test_audit_scoring.py`, `tests/test_compare.py`, `tests/test_label_agreement.py`, `tests/test_backend_integration_moto.py`

**Interfaces:**
- Consumes (Task 1): dạng lưu; `blind_labels.group_name(look, labels) -> str`; `_look_alikes(masters)`.
- Produces:
  - `audit_scoring.missed_flavour_not_visible(audits: list[dict]) -> list[dict]`: mỗi phần tử dạng `{"look_alikes": [...], "units": int}`, một phần tử cho mỗi bộ `look_alikes` khác nhau. Xếp theo `units` giảm dần, rồi theo nhãn.
  - `summarize(...)` có thêm khóa `"missed_flavour_not_visible"`.
  - API tóm tắt thêm `"name"` vào từng phần tử, bằng `group_name`.

- [ ] **Step 1: Viết test đỏ cho phần chấm điểm** (`tests/test_audit_scoring.py`). Dùng `AUDIT_2311` có sẵn và `SLIDE_GROUP` của Task 1:

```python
def test_a_missed_can_whose_flavour_is_not_visible_counts_for_no_flavour():
    unseen = {"sku_id": None, "look_alikes": SLIDE_GROUP, "x": 50, "y": 50}
    with_unseen = {**AUDIT_2311, "missed": [*AUDIT_2311["missed"], unseen]}
    s, before = summarize([with_unseen], []), summarize([AUDIT_2311], [])
    for key in ("per_sku", "confusion", "kpis", "presence"):
        assert s[key] == before[key], key
    assert comparison_rows(with_unseen) == comparison_rows(AUDIT_2311)
    assert s["missed_flavour_not_visible"] == [{"look_alikes": SLIDE_GROUP, "units": 1}]
    assert before["missed_flavour_not_visible"] == []
```

- [ ] **Step 2:** `PY -m pytest -q tests/test_audit_scoring.py -k flavour_is_not_visible`. Kỳ vọng: FAIL (`KeyError` hoặc dòng `None` trong `per_sku`).
- [ ] **Step 3:** Ở `_truth_counts`, `_per_sku` và `_confusion`, bỏ qua điểm có `sku_id` là `None`. Viết `missed_flavour_not_visible`, rồi thêm khóa đó vào `summarize`. Dùng `grep -n "missed" backend/*.py backend/api/handler.py`: mọi chỗ khác đọc `sku_id` của điểm sót theo vị cũng phải bỏ qua `None`.
- [ ] **Step 4:** Chạy lại lệnh ở Step 2, rồi `PY -m pytest -q tests/test_audit_scoring.py`. Kỳ vọng: PASS.
- [ ] **Step 5: Viết test đỏ cho kết luận chạy song song** (`tests/test_compare.py`, theo Review Focus 5):

```python
def test_a_flavour_not_visible_is_evidence_for_the_frame_and_no_product_row():
    audit = {
        **judged("AUD-CAM-S01-A-20261127-10", "v2"),
        "ai_boxes": [],
        "verdicts": [],
        "missed": [
            {"sku_id": None, "look_alikes": ["cheese145", "hot160", "original145", "sourcream150"], "x": 1, "y": 2}
        ],
    }
    t = compare.tally([audit], "v2")
    assert (t["frames"], t["days"], t["per_sku"]) == (1, 1, {})
    json.dumps(t)  # no None key
```

- [ ] **Step 6:** `PY -m pytest -q tests/test_compare.py -k flavour_not_visible`. Kỳ vọng: FAIL (`per_sku == {None: …}`).
- [ ] **Step 7:** Trong `compare.tally`, chỉ gọi `unit(...)` cho điểm sót có `sku_id`. Biến `evidence` giữ nguyên.
- [ ] **Step 8:** Chạy lại lệnh ở Step 6, rồi `PY -m pytest -q tests/test_compare.py`. Kỳ vọng: PASS.
- [ ] **Step 9: Viết test đỏ cho độ khớp** (`tests/test_label_agreement.py`, theo Review Focus 4):

```python
SLIDE_GROUP = ["cheese145", "hot160", "original145", "sourcream150"]
UNSEEN = {"sku_id": None, "look_alikes": SLIDE_GROUP}


def test_a_flavour_not_visible_matches_a_can_of_its_group_at_the_same_place():
    assert (
        compare([], [{**UNSEEN, "x": 100, "y": 100}], [], [{"sku_id": "hot160", "x": 110, "y": 100}])["marks_matched"]
        == 1
    )
    assert (
        compare([], [{"sku_id": "hot160", "x": 100, "y": 100}], [], [{**UNSEEN, "x": 100, "y": 130}])["marks_matched"]
        == 1
    )
    assert compare([], [{**UNSEEN, "x": 100, "y": 100}], [], [{**UNSEEN, "x": 100, "y": 100}])["marks_matched"] == 1
    th = {"sku_id": "TMP-MLK-TH-00", "x": 100, "y": 100}
    assert compare([], [{**UNSEEN, "x": 100, "y": 100}], [], [th])["marks_matched"] == 0
```

- [ ] **Step 10:** `PY -m pytest -q tests/test_label_agreement.py -k flavour_not_visible`. Kỳ vọng: FAIL (ba dòng đầu đếm 0).
- [ ] **Step 11:** Trong `label_agreement`, thêm `_same_unit(key_mark: dict, mark: dict) -> bool` và dùng nó thay cho phép so `sku_id`. Luật:
  - hai điểm có vị: cùng `sku_id`;
  - một bên không có vị: vị của bên kia nằm trong `look_alikes`;
  - cả hai không có vị: `set(look_alikes)` bằng nhau.
  
  Ngưỡng 40 px giữ nguyên.
- [ ] **Step 12:** Chạy lại lệnh ở Step 10, rồi `PY -m pytest -q tests/test_label_agreement.py tests/test_label_checks.py`. Kỳ vọng: PASS.
- [ ] **Step 13: Viết test đỏ cho tên nhóm trong route tóm tắt** (`tests/test_backend_integration_moto.py`). Test tên `test_the_summary_names_the_group_of_a_missed_can_whose_flavour_is_not_visible`:
  - lưu `AUDIT_14` với một điểm "không thấy vị", như ở test API của Task 1;
  - kiểm `_call(api, "GET", "/v1/model/summary", query={"days": "0"})[1]["missed_flavour_not_visible"] == [{"look_alikes": SLIDE_GROUP, "units": 1, "name": "Slide — flavour not visible"}]`.
- [ ] **Step 14:** Chạy test đó. Kỳ vọng: FAIL (thiếu `name`). Trong route tóm tắt, thêm `name` cho từng phần tử bằng `blind_labels.group_name(_look_alikes(masters), entry["look_alikes"])`. `masters` là các dòng SKU Master mà route đọc một lần.
- [ ] **Step 15:** Chạy cả bộ `PY -m pytest -q`, `ruff check .`, `ruff format --check .`. Kỳ vọng: PASS và sạch.
- [ ] **Step 16: Commit** với thông điệp `Scoring: a missed can whose flavour is not visible counts apart, for no flavour`.

### Task 3: Màn chấm và trang Model

**Files:**
- Modify: `frontend/lib/api.ts`: kiểu điểm sót của chi tiết audit (khoảng dòng 488) và của payload lưu (khoảng dòng 820); thêm `missed_groups`; thêm `ApiModelSummary.missed_flavour_not_visible`
- Modify: `frontend/lib/audit-labeling.ts`: `MissedPoint`, `totalsBySku`, `toPayload`; thêm `missedPointFor`
- Modify: `frontend/components/model/AuditLabeler.tsx`: ô chọn điểm sót (khoảng dòng 477-500), chấm cam (khoảng dòng 413-427), câu hướng dẫn (khoảng dòng 463-474)
- Modify: `frontend/lib/model-ui.ts` (thêm `missedNoFlavourLines`), `frontend/components/model/ModelQualityView.tsx` (dưới `PerSkuTable`, khoảng dòng 342)
- Test: `frontend/lib/audit-labeling.test.ts`, `frontend/lib/model-ui.test.ts`

**Interfaces:**
- Consumes (Task 1, 2):
  - `GET /model/audits/{id}`: `missed_groups?: { look_alikes: string[]; name: string }[]`. Backend cũ không gửi trường này.
  - `missed[]` có thể chứa `{ sku_id: null; look_alikes: string[]; x; y }`.
  - Tóm tắt: `missed_flavour_not_visible?: { look_alikes: string[]; units: number; name: string }[]`.
- Produces:
  - `export interface MissedPoint { sku_id: string | null; look_alikes?: string[]; x: number; y: number }`.
  - `export interface MissedGroup { look_alikes: string[]; name: string }`.
  - `missedPointFor(value: string, groups: MissedGroup[], at: { x: number; y: number }): MissedPoint | null`: giá trị `"group:<i>"` cho ra điểm "không thấy vị"; một nhãn cho ra điểm có vị; `""` cho ra `null`.
  - `missedNoFlavourLines(entries: { name: string; units: number }[] | undefined): string[]`.

- [ ] **Step 1: Viết test đỏ** (`frontend/lib/audit-labeling.test.ts`, theo kiểu `node:test` của file):

```ts
const GROUPS = [{ look_alikes: ["cheese145", "hot160", "original145", "sourcream150"], name: "Slide — flavour not visible" }];

test("a missed point picks a flavour group or a product, and only named points count for a product", () => {
  const unseen = missedPointFor("group:0", GROUPS, { x: 10.4, y: 20.6 });
  assert.deepEqual(unseen, { sku_id: null, look_alikes: GROUPS[0].look_alikes, x: 10.4, y: 20.6 });
  assert.deepEqual(missedPointFor("hot160", GROUPS, { x: 1, y: 2 }), { sku_id: "hot160", x: 1, y: 2 });
  assert.equal(missedPointFor("", GROUPS, { x: 1, y: 2 }), null);
  assert.deepEqual(totalsBySku([], {}, [unseen!, { sku_id: "hot160", x: 1, y: 2 }]), { hot160: { model: 0, truth: 1 } });
  assert.deepEqual(toPayload({}, [unseen!]).missed, [
    { sku_id: null, look_alikes: GROUPS[0].look_alikes, x: 10, y: 21 },
  ]);
  assert.deepEqual(toPayload({}, [{ sku_id: "hot160", x: 1.2, y: 2.7 }]).missed, [{ sku_id: "hot160", x: 1, y: 3 }]);
});
```

  Trong `frontend/lib/model-ui.test.ts`:

```ts
test("missed cans whose flavour was not visible get their own line", () => {
  assert.deepEqual(missedNoFlavourLines([{ name: "Slide — flavour not visible", units: 3 }]), [
    "Slide — flavour not visible: 3 missed units, left out of the per-SKU numbers.",
  ]);
  assert.deepEqual(missedNoFlavourLines([{ name: "Slide — flavour not visible", units: 1 }]), [
    "Slide — flavour not visible: 1 missed unit, left out of the per-SKU numbers.",
  ]);
  assert.deepEqual(missedNoFlavourLines(undefined), []);
});
```

- [ ] **Step 2:** `cd frontend && npm test`. Kỳ vọng: FAIL (`missedPointFor` và `missedNoFlavourLines` chưa có).
- [ ] **Step 3:** Viết `MissedPoint`, `MissedGroup`, `missedPointFor`, `missedNoFlavourLines`. Cho `totalsBySku` bỏ qua điểm có `sku_id` là `null`, và cho `toPayload` giữ `look_alikes` của điểm "không thấy vị". Sửa kiểu trong `api.ts` theo khối Interfaces.
- [ ] **Step 4:** Sửa `AuditLabeler.tsx`:
  - Trong ô chọn, các option của `detail.missed_groups ?? []` (value `group:<i>`, chữ là `name`) đứng trước các sản phẩm. Lúc chọn thì gọi `missedPointFor`.
  - Chấm cam của điểm không có vị có chữ "?" ở giữa, cùng `<title>` là tên nhóm.
  - Câu hướng dẫn có thêm câu B2 của Global Constraints, chỉ khi `missed_groups` có ít nhất một nhóm.
- [ ] **Step 5:** Trong `ModelQualityView.tsx`, ngay dưới `PerSkuTable`, in mỗi dòng của `missedNoFlavourLines(summary.missed_flavour_not_visible)` thành một `<p>` cỡ chữ 12 px, màu `#6B7280`.
- [ ] **Step 6:** `npm test`, `npx tsc --noEmit`, `npm run build`, `npm run lint`. Kỳ vọng: test và tsc qua, build sạch, lint chỉ còn 3 lỗi cũ.
- [ ] **Step 7: Commit** với thông điệp `Labeller: pick '<brand> — flavour not visible' for a missed can; the Model page counts those apart`.
