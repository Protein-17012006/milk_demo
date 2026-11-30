# Vị Slide thứ 5 (Barbecue) — kế hoạch làm

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Lần train đầu tiên của vòng chậm ra một model Slide 5 vị (thêm `bbq150`). Model đó đi từ một model nền 5 vị học bằng ảnh synthetic, rồi học thêm trên nhãn tiệm đã sửa cho Barbecue. Barbecue có trong danh mục và trong lúc chấm.

**Architecture:**
- **Code thuần, có test:**
  - `new_flavour.py`: nới nhóm hàng giống nhau trên các audit đã lưu; thêm một dòng SKU Master.
  - `agent_answers.py`: gộp câu trả lời của agent theo luật Barbecue; hoàn tất một frame từ câu của agent.
  - `synth_rules.py`: trọng số vị và kiểu v3/v4 cho ảnh synthetic.
- **Bộ công cụ ảnh synthetic** khôi phục ngày 21/11 được đưa vào `training/slide_synth/` (ngoài lint), sửa nhỏ: `--style`, `--weights`, `--lid-bgr`, `--unknown-as`.
- **Vòng chậm:**
  - `slide_train` nhận lớp nối thêm và chọn weights nền cho lớp mới;
  - `cycle.py` đọc tập synthetic và weights nền từ cấu hình;
  - có thêm bước kiểm kho ảnh màu;
  - cổng ghi bảng nhầm vị.
- **Việc vận hành** (ghi live, render, ghép, train nền, deploy, agent chấm) do controller làm theo các task 10–17. Lần ghi live nào cũng cần hoang OK.

**Tech Stack:**
- Python 3.12, pytest, moto, boto3, numpy, OpenCV.
- Trên HUYHOANG, chỉ dùng, không cài thêm: ultralytics và torch trong `.venv` / `.venv-label`; Blender 5.3.
- Bước ghép ảnh chạy trên máy Long (`python3`).

**Spec:** `docs/superpowers/specs/2026-11-30-slide-barbecue-fifth-flavour-design.md` (hoang duyệt 30/11, commit 5ec1968). Spec P4: `docs/superpowers/specs/2026-11-29-operations-loop-part4-slow-loop-design.md`.

## Quyết khi viết kế hoạch (bổ sung spec)

- Model nền nằm ở `slide_synth/base_bbq150/slide.pt`. Đó là tên file `slide_train` ghi ra; spec viết `best.pt`.
- **Kho ảnh màu cần ít nhất 20 lon `bbq150`.** Đây là `MIN_IMAGES` của kho ảnh: dưới số đó, kho ảnh không bao giờ gọi tên vị ấy.
- **Trọng số vị khi render:** `bbq150=3,hot160=2,original145=2`; hai vị còn lại 1. Như vậy Barbecue chiếm khoảng 1/3 số lon, và thường đứng cạnh Hot và Original.
- **Model nền:** train 2 giờ, batch 8, ban đêm trên HUYHOANG.
- **"Sụp"** (spec 5.5) là một trong hai trường hợp:
  - trên S1, một vị cũ có ít nhất 20 lon mà tỉ lệ đúng vị thấp hơn v3 quá 20 điểm;
  - `eval_real` nhóm "label" dưới 80% (v3 đạt 91%).
- **Render thử vài cảnh** (dưới một phút GPU) được chạy ban ngày. Render cả bộ và train chỉ chạy ban đêm.

## Global Constraints

**Nhãn và nhóm**
- Nhãn model `bbq150`. Thứ tự lớp: `0 original145, 1 sourcream150, 2 cheese145, 3 hot160, 4 bbq150`.
- Nhóm Slide cũ (so như tập hợp): `{cheese145, hot160, original145, sourcream150}`.
- Nhóm Slide mới, theo thứ tự tên sản phẩm: `["bbq150", "cheese145", "hot160", "original145", "sourcream150"]`.

**Dòng SKU Master**
- `sku_id`, `sku_name_vi` và `sku_name_en` đều là "Slide Barbecue 150g".
- `model_alias` "bbq150", `brand` "Slide", `manufacturer` "Kinh Do", `category` "Snacks", `subcategory` "Potato Crisps", `pack_type` "Can", `pack_size` "150 g", `barcode` "8934680011204", `is_active` true.
- Không có `image_url`.

**AWS**
- Bảng audits `milk-backend-development-audits`; bảng SKU Master `milk-backend-development-sku-master`; vùng `ap-southeast-1`.
- Profile `default` trên laptop, `milk` trên HUYHOANG.
- Câu trả lời của agent mang `labeled_by` = `claude-agent@milk-ops`.

**Những điều không bao giờ làm**
- Dạy Barbecue là nền ("Not our SKU").
- Train 4 vị thay cho lượt 5 vị. Thiếu lớp thì thoát mã 5.
- Ghi live mà chưa chạy thử, chưa có hoang OK, hoặc không có điều kiện.
- Lưu shelf plan; deploy backend hay website; khởi động lại worker.
- Đưa model nền lên live.

**HUYHOANG**
- Việc GPU (train, render cả bộ) chỉ chạy 22:00–06:00, giới hạn VRAM 16 GB. GPU trống dưới 18 GB thì chờ.
- Không cài gói mới.

**Test và lint**
- Chạy từ gốc worktree bằng `PY = C:\Users\huyho\AppData\Local\Temp\claude\cf23e0181d28b9db\d784bd5c-f3c9-452f-a00b-c9c0fe504e3e\scratchpad\venv\Scripts\python.exe` (có pytest, moto, ruff, cv2). Nếu thư mục đó mất thì tạo venv Python 3.12 mới và cài `requirements-dev.txt`.
- Lệnh: `& $PY -m pytest -q`, `& $PY -m ruff check .`, `& $PY -m ruff format --check .`.
- `training/slide_synth/` nằm ngoài lint.

**Git**
- Commit bằng `git -c user.name="Nguyen Huy Hoang" -c user.email="193206418+Protein-17012006@users.noreply.github.com" commit`, kèm dòng `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`.
- Nhánh `feat/slide-barbecue`, worktree `C:\Users\huyho\milk_wt\slide-bbq`. Không push.

**Máy**
- HUYHOANG: `ssh -F /dev/null -i ~/.ssh/id_ed25519 huyho@100.127.91.122` (Git Bash; shell bên kia là cmd).
  - Gốc `C:\Users\huyho\Datagent`.
  - Blender: `C:\Program Files\Blender Foundation\Blender 5.3\blender.exe`.
  - Tài sản ảnh: `C:\Users\huyho\sku3d\slide`.
- Máy Long: `ssh long@100.71.161.102`, thư mục `~/Desktop/Datagent/slide_pilot`.

**Sổ ghi:** `.superpowers/sdd/2026-11-30-slide-barbecue/progress.md` trong worktree.

## Review Focus

1. Dấu lon sót hay box "?" của nhóm khác (nhóm Vinamilk 10 vị, hay chỉ một phần nhóm Slide) không bị nới. Chỉ đúng tập 4 vị cũ được nới. → Task 1 `test_widen_takes_only_the_exact_old_group`.
2. Agent trả lời một nhãn ngoài nhóm, gõ sai tên, crop không có trong map, hay box không còn trên audit: không ghi gì cho audit đó, và báo ra. → Task 2 `test_a_pick_outside_the_group_is_refused`, `test_picks_by_audit_refuses_a_crop_missing_from_the_map`, `test_an_audit_whose_box_is_gone_is_skipped`.
3. Một frame của ngày 03/12 còn box chưa có câu trả lời thì không được đánh dấu xong. → Task 2 `test_complete_frame_needs_an_answer_for_every_box`.
4. Weights nền khai trong cấu hình mà không có file: bước `names` thoát mã 5 với lý do rõ, không in traceback. → Task 5 `test_names_exits_5_when_the_configured_base_file_is_missing`.
5. Thứ tự lớp trong cấu hình (theo chữ cái) khác thứ tự của weights: so sánh lớp theo tập hợp, còn thứ tự lớp luôn lấy từ weights. → Task 5 `test_choose_base_compares_classes_as_a_set`.

## Thứ tự làm

- 1 → 2 → 3: code cho danh mục, agent và ảnh synthetic.
- 13: ghi danh mục lên live, càng sớm càng tốt.
- 10: nhãn và lon 3D.
- 4 → 11 → 12: ảnh synthetic và model nền, chạy ban đêm.
- 14: agent chấm.
- 5 → 6 → 7 → 8 → 9: vòng chậm.
- 15: deploy và lượt mới, mục tiêu 02/12.
- 16: sáng 04/12.
- 17: đêm 04/12.

Có thể làm các task code 5–9 xen kẽ, miễn xong trước task 15.

---

### Task 1: `new_flavour` — nới nhóm trên audits đã lưu; thêm dòng SKU Master

**Files:**
- Create: `training/store_view/new_flavour.py`
- Test: `tests/test_new_flavour.py`. Fixture `table` có khoá `store_id` + `audit_id`, chép từ `tests/test_rejudge.py`. Fixture `sku_table` có khoá `sku_id`.

**Interfaces:**
- Consumes: `ops.audit_facts.scan_audits(table, camera)`, dùng giống `rejudge.py`.
- Produces:
  - `widen(labels: list[str] | None, old: frozenset[str], new: list[str]) -> list[str] | None`: trả `new` khi `set(labels) == old`, còn lại trả None.
  - `widen_audit(audit: dict, old: frozenset[str], new: list[str]) -> dict[str, str]`: tên thuộc tính → JSON mới, chỉ gồm thuộc tính có đổi.
    - `missed_json`: ở mọi trạng thái, đổi các dấu có `sku_id` None mà nhóm khớp.
    - `ai_boxes_json`: chỉ khi `status == "pending"`, đổi các box có `needs_flavour` mà nhóm khớp.
  - `apply_widen(table, audits: list[dict], old, new) -> tuple[list[str], list[str]]` → (đã ghi, bỏ qua). Mỗi audit một `update_item`, với điều kiện mỗi thuộc tính được đổi vẫn bằng đúng chữ đã đọc.
  - `put_sku(table, row: dict) -> bool`: `put_item` với điều kiện `attribute_not_exists(sku_id)`; trả False khi dòng đã có.
  - CLI:
    - `python -m training.store_view.new_flavour widen --camera CAM-S01-A --old cheese145,hot160,original145,sourcream150 --new bbq150,cheese145,hot160,original145,sourcream150 [--profile default] [--table …audits] [--apply]`
    - `python -m training.store_view.new_flavour put-sku --row ROW.json [--profile default] [--table …sku-master] [--apply]`
    - Không có `--apply` thì chỉ in ra những gì sẽ đổi, kèm dòng `dry run: nothing written (use --apply)`.

- [ ] **Step 1: Viết test hỏng**

```python
OLD = frozenset({"cheese145", "hot160", "original145", "sourcream150"})
NEW = ["bbq150", "cheese145", "hot160", "original145", "sourcream150"]


def test_widen_takes_only_the_exact_old_group():
    assert widen(["sourcream150", "cheese145", "hot160", "original145"], OLD, NEW) == NEW
    assert widen(["cheese145", "hot160"], OLD, NEW) is None
    assert widen([f"TMP-MLK-VNM-{i:02d}" for i in range(1, 11)], OLD, NEW) is None
    assert widen(None, OLD, NEW) is None


def test_widen_audit_widens_missed_marks_on_any_frame_and_question_boxes_only_on_pending_frames():
    missed = [{"sku_id": None, "look_alikes": sorted(OLD), "x": 1, "y": 2}, {"sku_id": "hot160", "x": 3, "y": 4}]
    boxes = [{"box_id": 1, "needs_flavour": True, "look_alikes": sorted(OLD)}, {"box_id": 2, "sku_id": "cheese145"}]
    pending = {"status": "pending", "missed_json": json.dumps(missed), "ai_boxes_json": json.dumps(boxes)}
    out = widen_audit(pending, OLD, NEW)
    assert json.loads(out["missed_json"]) == [{**missed[0], "look_alikes": NEW}, missed[1]]
    assert json.loads(out["ai_boxes_json"])[0]["look_alikes"] == NEW
    assert set(widen_audit({**pending, "status": "done"}, OLD, NEW)) == {"missed_json"}


def test_widen_audit_without_marks_or_boxes_changes_nothing():
    assert widen_audit({"status": "pending"}, OLD, NEW) == {}


def test_apply_widen_skips_an_audit_changed_after_it_was_read(table):
    ...
    # đọc audit; đổi missed_json trong bảng; apply → (updated == [], skipped == [audit_id]); dòng vẫn như sau lần đổi


def test_put_sku_never_overwrites(sku_table):
    assert put_sku(sku_table, ROW) is True
    assert put_sku(sku_table, {**ROW, "brand": "X"}) is False
    assert sku_table.get_item(Key={"sku_id": ROW["sku_id"]})["Item"]["brand"] == "Slide"


def test_widen_dry_run_writes_nothing(table, capsys):
    ...
    # main([... "widen" không có --apply]) → dòng không đổi; "dry run" có trong output
```

- [ ] **Step 2:** `& $PY -m pytest -q tests/test_new_flavour.py` → FAIL (ImportError).
- [ ] **Step 3:** Viết `new_flavour.py` theo các interface ở trên. Cách scan và ghi giống `rejudge.run` / `rejudge.apply`. `ConditionalCheckFailedException` thì đưa audit vào danh sách bỏ qua.
- [ ] **Step 4:** `& $PY -m pytest -q tests/test_new_flavour.py` → PASS; `ruff check` và `ruff format --check` sạch.
- [ ] **Step 5:** Commit "Catalog: widen a look-alike group on stored audits; add a SKU Master row once".

### Task 2: `agent_answers` — câu Barbecue của agent; hoàn tất frame từ câu của agent

**Files:**
- Create: `training/store_view/agent_answers.py`
- Test: `tests/test_agent_answers.py`

**Interfaces:**
- `AGENT = "claude-agent@milk-ops"`.
- `picks_by_audit(answers: dict[str, str], rmap: list[dict]) -> dict[str, dict[int, str | None]]`
  - `answers` có dạng crop → nhãn, `"unsure"`, `"not_product"` hoặc `"out_of_scope"`. `rmap` có các dòng `{crop, audit_id, store_id, box_id}`, như `rmap.json` ngày 30/11.
  - `"unsure"` thành None.
  - Một crop của `answers` không có trong `rmap` → ValueError.
- `merge_new_flavour(boxes: list[dict], verdicts: list[dict], picks: dict[int, str | None], label: str, group: frozenset[str]) -> tuple[list[dict], list[int]]` → (câu trả lời sau khi gộp, các box đổi thành Out of scope). Luật (spec 5.7):

| pick của agent | câu đã lưu | kết quả |
|---|---|---|
| None | gì cũng vậy | giữ nguyên |
| `label` | không có, `not_product`, `out_of_scope` | `{"box_id", "verdict": "wrong_sku", "true_sku_id": label, "blind": True}` |
| `label` | đã gọi đúng `label` | giữ nguyên |
| `label` | gọi một vị khác trong `group` (Right trên box có `sku_id` thuộc group, hay Wrong SKU có `true_sku_id` thuộc group) | `{"box_id", "verdict": "out_of_scope"}`, box vào danh sách xung đột |
| `label` | gọi một sản phẩm ngoài `group` | giữ nguyên |
| một vị khác của `group` | không có | câu mù: `correct` khi pick == `sku_id` của box, còn lại `wrong_sku`; cả hai mang `blind: True` |
| một vị khác của `group` | đã có | giữ nguyên |
| ngoài `group` ∪ {`not_product`, `out_of_scope`} | — | ValueError (từ chối cả frame) |

- `complete_frame(boxes: list[dict], picks: dict[int, str | None], hidden: frozenset[str]) -> list[dict] | None`
  - Mọi box phải có một pick không phải None; thiếu một box là trả None.
  - `not_product` / `out_of_scope` giữ nguyên.
  - pick == `sku_id` của box → `correct`; còn lại `wrong_sku` với `true_sku_id`.
  - `blind: True` khi `sku_id` của box thuộc `hidden` hoặc box có `needs_flavour`.
- `write_merge(table, audit: dict, verdicts: list[dict], picks: dict, now: str) -> bool`
  - SET `verdicts_json`, `agent_answers_json`, `bbq_answered_at`, và `verdicts_before_bbq_json = if_not_exists(verdicts_before_bbq_json, :old)`.
  - Điều kiện: `verdicts_json` vẫn bằng chữ đã đọc (hoặc `attribute_not_exists` nếu audit chưa có) VÀ `status` vẫn như đã đọc.
- `write_complete(table, audit: dict, verdicts: list[dict], picks: dict, now: str) -> bool`
  - SET `status` = done, `verdicts_json`, `labeled_by` = AGENT, `labeled_at` = now, `agent_answers_json`.
  - Điều kiện: `status = pending` VÀ (`attribute_not_exists(verdicts_json)` hoặc `verdicts_json` bằng chữ đã đọc).
- CLI:
  - `python -m training.store_view.agent_answers merge --answers A.json --map M.json --label bbq150 --group bbq150,cheese145,hot160,original145,sourcream150 [--profile default] [--apply]`
  - `python -m training.store_view.agent_answers complete --answers A.json --map M.json --hidden bbq150,cheese145,hot160,original145,sourcream150 [--profile default] [--apply]`
  - Một audit có pick cho box không còn trong `ai_boxes_json` thì bị bỏ qua cả audit, và được in ra.
  - Bản chạy thử in, cho từng audit: số câu đổi, các box xung đột, những gì bị bỏ qua.

- [ ] **Step 1: Viết test hỏng**

```python
G = frozenset({"bbq150", "cheese145", "hot160", "original145", "sourcream150"})
HIDDEN_BOX = {"box_id": 1, "sku_id": "hot160"}
QUESTION_BOX = {"box_id": 2, "needs_flavour": True, "look_alikes": sorted(G)}


def test_sure_barbecue_replaces_not_our_sku_and_out_of_scope_and_fills_a_missing_answer():
    out, conflicts = merge_new_flavour(
        [HIDDEN_BOX, QUESTION_BOX, {"box_id": 3, "sku_id": "cheese145"}],
        [{"box_id": 1, "verdict": "not_product"}, {"box_id": 2, "verdict": "out_of_scope"}],
        {1: "bbq150", 2: "bbq150", 3: "bbq150"},
        "bbq150",
        G,
    )
    assert sorted(v["box_id"] for v in out) == [1, 2, 3]
    assert all(
        v == {"box_id": v["box_id"], "verdict": "wrong_sku", "true_sku_id": "bbq150", "blind": True} for v in out
    )
    assert conflicts == []


def test_sure_barbecue_on_a_box_a_person_called_another_flavour_is_masked_and_listed():
    out, conflicts = merge_new_flavour(
        [HIDDEN_BOX], [{"box_id": 1, "verdict": "correct", "blind": True}], {1: "bbq150"}, "bbq150", G
    )
    assert out == [{"box_id": 1, "verdict": "out_of_scope"}] and conflicts == [1]


def test_unsure_and_other_flavour_picks_keep_a_saved_answer():
    saved = [{"box_id": 1, "verdict": "wrong_sku", "true_sku_id": "original145", "blind": True}]
    assert merge_new_flavour([HIDDEN_BOX], saved, {1: None}, "bbq150", G) == (saved, [])
    assert merge_new_flavour([HIDDEN_BOX], saved, {1: "hot160"}, "bbq150", G) == (saved, [])


def test_a_pick_outside_the_group_is_refused():
    with pytest.raises(ValueError):
        merge_new_flavour([HIDDEN_BOX], [], {1: "bbq_150"}, "bbq150", G)


def test_complete_frame_needs_an_answer_for_every_box():
    assert complete_frame([HIDDEN_BOX, QUESTION_BOX], {1: "hot160"}, G) is None
    assert complete_frame([HIDDEN_BOX, QUESTION_BOX], {1: "hot160", 2: None}, G) is None


def test_complete_frame_marks_hidden_boxes_blind_and_keeps_a_th_right_plain():
    th = {"box_id": 9, "sku_id": "TMP-MLK-TH-00"}
    assert complete_frame([HIDDEN_BOX, th], {1: "hot160", 9: "TMP-MLK-TH-00"}, G) == [
        {"box_id": 1, "verdict": "correct", "blind": True},
        {"box_id": 9, "verdict": "correct"},
    ]


def test_picks_by_audit_refuses_a_crop_missing_from_the_map():
    with pytest.raises(ValueError):
        picks_by_audit({"v0001.jpg": "bbq150"}, [])


def test_an_audit_whose_box_is_gone_is_skipped(table, capsys):
    ...
    # map nói box 7, audit không có box 7 → chạy merge với --apply: dòng không đổi; "skipped" có trong output


def test_write_merge_keeps_the_first_saved_answers(table):
    ...
    # hai lần merge liên tiếp: verdicts_before_bbq_json vẫn là câu của lần đọc đầu


def test_write_complete_skips_a_frame_saved_meanwhile(table):
    ...
    # frame đã chuyển sang done giữa lúc đọc và lúc ghi → False, dòng không đổi
```

- [ ] **Step 2:** `& $PY -m pytest -q tests/test_agent_answers.py` → FAIL.
- [ ] **Step 3:** Viết `agent_answers.py`. Cách lưu và cách ghi theo `rejudge.apply`. Hình dạng của câu mù như R75 trong sổ phần 4.
- [ ] **Step 4:** PASS; ruff sạch.
- [ ] **Step 5:** Commit "Agent answers: Barbecue picks with the conflict rule; complete a frame from the agent's answers".

### Task 3: Công cụ synthetic vào repo; kiểu v3, trọng số vị, màu nắp, `unknown` thành một vị

**Files:**
- Create: `training/slide_synth/` gồm 11 file chép nguyên từ `C:\Users\huyho\milk_store_labels\slide_synth_recovered_20261130\`, cộng `training/slide_synth/README.md`. README ghi nguồn (scratchpad của session 7ebdad91, ngày 21/11) và ba lệnh đã làm ra v3:
  - render: `can_scenes.py -- …labels …tex_all …scenes_v3 original145 sourcream150 cheese145 hot160 --count 1500 --seed 11|12 --hard`
  - ghép: `compose_dataset.py scenes_v3 dataset_v3 --backgrounds ../cctv_dataset/backgrounds@0.6 backgrounds_store@0.4 --cctv-dataset ../cctv_dataset --props ../cctv_dataset/props --occlude 0.35 --variants 2 --workers 32 --preview 40 --seed 3`
  - train: `train_detector.py dataset_v3mix runs_v3 --model runs_v2/best.pt --hours 1.0 --imgsz 1280 --batch 12`
- Modify: `ruff.toml` (`extend-exclude` thêm `"training/slide_synth"`).
- Create: `training/store_view/synth_rules.py` (chỉ dùng thư viện chuẩn, vì chạy cả trong Python của Blender).
- Modify: `training/slide_synth/can_scenes.py`, `unwrap_label.py`, `eval_real.py`.
- Test: `tests/test_synth_rules.py`, `tests/test_unwrap_label.py`.

**Interfaces:**
- `synth_rules.STYLES = {"v3": {"lookalikes": False, "lid_range": False}, "v4": {"lookalikes": True, "lid_range": True}}`
- `synth_rules.parse_weights(text: str | None, names: list[str]) -> list[float]`: theo thứ tự `names`, mặc định 1.0; tên lạ hay trọng số ≤ 0 → ValueError.
- `synth_rules.pick(rng: random.Random, names: list[str], weights: list[float]) -> str`.
- `can_scenes.py`:
  - thêm `--style {v3,v4}` (mặc định v4, tức giữ hành vi cũ) và `--weights TEXT`;
  - lon "vị không có model" chỉ được dựng khi `args.hard and STYLES[style]["lookalikes"]`;
  - dải màu riêng cho nắp và nắp trong chỉ áp khi `hard and STYLES[style]["lid_range"]`;
  - mọi chỗ chọn vị (`pick_flavours`, `layout_cabinet`, `layout_loose`) đi qua `pick(rng, kit.names, kit.weights)`;
  - thêm gốc repo `Path(__file__).resolve().parents[2]` vào `sys.path` để import `training.store_view.synth_rules`.
- `unwrap_label.py`:
  - thêm `parse_bgr(text: str) -> tuple[int, int, int]` và tuỳ chọn `--lid-bgr B,G,R`;
  - khi có tuỳ chọn này, `lid_texture` nhận màu đó thay cho màu chính của nhãn;
  - `NAME_label.json` ghi thêm `"lid_bgr"`.
- `eval_real.py`:
  - thêm `--unknown-as LABEL`: lon `unknown` trong đáp án được chấm như lon của LABEL khi tên lớp của model có LABEL;
  - tên lớp lấy từ `model.names`.

- [ ] **Step 1:** Chép 11 file nguyên trạng, viết README, sửa `ruff.toml`. `ruff check .` vẫn sạch. Commit "Synthetic Slide tools recovered from the 21/11 session, as they were".
- [ ] **Step 2: Viết test hỏng**

```python
NAMES = ["original145", "sourcream150", "cheese145", "hot160", "bbq150"]


def test_parse_weights_defaults_to_one_and_keeps_name_order():
    assert parse_weights("bbq150=3,hot160=2,original145=2", NAMES) == [2.0, 1.0, 1.0, 2.0, 3.0]
    assert parse_weights(None, NAMES) == [1.0] * 5


@pytest.mark.parametrize("text", ["bbq=3", "bbq150=0", "bbq150=-1", "bbq150"])
def test_parse_weights_refuses_unknown_names_and_bad_weights(text):
    with pytest.raises(ValueError):
        parse_weights(text, NAMES)


def test_pick_follows_the_weights():
    rng, w = random.Random(7), parse_weights("bbq150=3,hot160=2,original145=2", NAMES)
    share = sum(pick(rng, NAMES, w) == "bbq150" for _ in range(9000)) / 9000
    assert abs(share - 3 / 9) < 0.02


def test_v3_style_has_no_lookalikes_and_no_lid_range():
    assert STYLES["v3"] == {"lookalikes": False, "lid_range": False}
    assert STYLES["v4"] == {"lookalikes": True, "lid_range": True}


def test_parse_bgr():
    assert parse_bgr("120,40,30") == (120, 40, 30)
    with pytest.raises(ValueError):
        parse_bgr("120,40")


def test_lid_bgr_paints_the_lid(tmp_path):
    ...
    # ảnh 800x800 nền trắng, một hình chữ nhật đỏ đứng giữa làm "lon"; chạy unwrap_label.main với --lid-bgr 120,40,30
    # → màu xuất hiện nhiều nhất của NAME_lid.png = (c*0.85 + c.mean()*0.15)*0.92 với c = (120,40,30), lệch tối đa 3
```

- [ ] **Step 3:** `& $PY -m pytest -q tests/test_synth_rules.py tests/test_unwrap_label.py` → FAIL.
- [ ] **Step 4:** Viết `synth_rules.py` và sửa ba script như phần Interfaces. Sửa `eval_real.py` không có test riêng; nó được kiểm ở Task 12 bước 3, bằng cách chạy v3 và phải ra lại đúng 91% / 68%.
- [ ] **Step 5:** PASS; `ruff check` sạch.
- [ ] **Step 6:** Commit "Synthetic tools: v3 style, flavour weights, a lid colour of its own, unknown as a flavour".

### Task 4: Tập synthetic trộn và lớp nối thêm cho model nền

**Files:**
- Modify: `training/store_view/slide_dataset.py` (luật dùng tập synthetic ở dòng 98–105; `synth_mix`), `training/store_view/slide_train.py`.
- Test: `tests/test_slide_dataset.py`, `tests/test_slide_train.py`.

**Interfaces:**
- `slide_dataset.names_prefix_ok(set_names: list[str] | None, names: list[str]) -> bool`: True khi `set_names` không rỗng và là đoạn đầu của `names` (bằng nhau cũng được).
- `slide_dataset.build` dùng một tập synthetic khi `names_prefix_ok(...)`. Tập không đạt thì vẫn bị bỏ với đúng câu báo cũ.
- `slide_dataset.synth_mix(train_sets: list[Path], val_sets: list[Path], names: list[str], out: Path) -> Path`
  - Ghi `out/data.yaml`: `train:` là danh sách đường dẫn tuyệt đối `<set>/images/train`; `val:` là `<set>/images/val`; `names:` là các dòng `i: name`.
  - Một tập có names không phải đoạn đầu → ValueError, có nêu đường dẫn tập đó.
  - CLI: `slide_dataset synth-mix --train A,B,C --val B,C --names n0,…,n4 --out DIR`.
- `slide_train.names_match(data_names: list[str], base_names: list[str], appended: bool) -> bool`: True khi bằng nhau, hoặc khi `appended` và `base_names` là đoạn đầu thật sự (ngắn hơn) của `data_names`.
- `slide_train` main: thêm `--allow-appended-classes`; kiểm tên lớp bằng `names_match`.
- `slide_train val --weights W --data D --out val.json`:
  - Ghi `{name: mAP50}` từ `YOLO(W).val(data=D, imgsz=1280, plots=False)` (`results.box.ap50` theo chỉ số lớp).
  - Hàm `per_class_map(weights, data, out) -> dict[str, float]`. Test chỉ kiểm phần nối đối số (monkeypatch).

- [ ] **Step 1: Viết test hỏng**

```python
N4 = ["original145", "sourcream150", "cheese145", "hot160"]
N5 = N4 + ["bbq150"]


def test_names_prefix_ok():
    assert names_prefix_ok(N4, N5) and names_prefix_ok(N5, N5)
    assert not names_prefix_ok(list(reversed(N4)), N5)
    assert not names_prefix_ok(None, N5) and not names_prefix_ok([], N5)


def test_build_keeps_a_four_flavour_synthetic_set_for_five_flavours(tmp_path):
    ...
    # dùng helper sẵn có của test_slide_dataset; một tập synthetic data.yaml N4, --names N5
    # → README synthetic_boxes_per_class có số cho cả 4 vị cũ


def test_a_class_new_to_this_set_is_not_compared_with_the_previous_set():
    assert (
        check(
            {"boxes_per_class": dict.fromkeys(N5, 50), "synthetic_boxes_per_class": {}},
            {"boxes_per_class": dict.fromkeys(N4, 60)},
            set(),
            lambda ts: False,
            {},
            N5,
        )
        == []
    )


def test_synth_mix_lists_every_set_and_the_five_names(tmp_path):
    ...
    # 3 tập train, 2 tập val → 3 dòng train, 2 dòng val, names 0..4 = N5


def test_synth_mix_refuses_a_set_in_another_order(tmp_path):
    ...
    # ValueError, và lời báo có đường dẫn của tập đó


def test_names_match():
    assert names_match(N5, N4, True) and names_match(N4, N4, False)
    assert not names_match(N5, N4, False) and not names_match(["x"] + N4, N4, True)


def test_train_exits_2_on_appended_names_without_the_flag_and_trains_with_it(tmp_path, monkeypatch):
    ...
    # monkeypatch base_names → N4, train_run, smi; data.yaml N5: không cờ → SystemExit(2); có cờ → train_run được gọi
```

- [ ] **Step 2:** FAIL. **Step 3:** Viết code. **Step 4:** PASS và ruff sạch, cả với `tests/test_slide_dataset.py` và `tests/test_slide_train.py` đầy đủ.
- [ ] **Step 5:** Commit "Slide data: synthetic sets that are a prefix of the class order; a synthetic-only mix; training may append classes".

### Task 5: Vòng chậm train từ weights nền của lớp mới

**Files:**
- Modify: `training/store_view/slide_train.py` (lệnh con `names`), `ops/cycle.py` (`_base_names`, `_train`), `ops/cycle_result.py` (bản ghi).
- Test: `tests/test_slide_train.py`, `tests/test_ops_cycle.py`, và test có sẵn của `cycle_result`.

**Interfaces:**
- `slide_train.DATA_EXIT = 5`; `class MissingClasses(Exception)`.
- `slide_train.choose_base(base: Path, base_names: list[str], classes: list[str], new_base: Path | None, new_names: list[str] | None) -> tuple[Path, list[str], str | None]`:
  - `set(classes) <= set(base_names)` → `(base, base_names, None)`;
  - nếu không, có `new_base` và `set(classes) <= set(new_names)` → `(new_base, new_names, "classes not in the live weights: <thiếu, cách nhau dấu phẩy>")`;
  - còn lại → `MissingClasses`.
- `slide_train names --base B --out names.json [--classes c1,…] [--new-class-base N] [--out-base base.json]`:
  - ghi `names.json` (tên lớp đã chọn, theo chỉ số) và `base.json` = `{"weights": str, "reason": str | None}`;
  - khi `MissingClasses`, hoặc khi `N` được khai mà không có file: in lý do ra stderr và thoát `DATA_EXIT`, không traceback.
- `cycle._base_names`:
  - thêm `--classes` (các lớp của nhóm trong camera config, nối bằng dấu phẩy) và `--out-base runs/<id>/base.json`;
  - thêm `--new-class-base str(layout.root / settings["new_class_base"])` khi cấu hình có khoá này.
- `cycle.train_base(layout: Layout, state: RunState) -> str`: `weights` trong `base.json` khi file có, còn không thì `base_weights(state, layout)`. `_train` dùng hàm này.
- `cycle_result make`: thêm `record["base_weights"]` từ `base.json` khi file có.

- [ ] **Step 1: Viết test hỏng**

```python
CONFIG_ORDER = ["bbq150", "cheese145", "hot160", "original145", "sourcream150"]


def test_choose_base_keeps_the_live_weights_when_they_have_every_class():
    assert choose_base(Path("live.pt"), N5, CONFIG_ORDER, None, None) == (Path("live.pt"), N5, None)


def test_choose_base_takes_the_new_class_base_when_a_class_is_missing():
    assert choose_base(Path("live.pt"), N4, CONFIG_ORDER, Path("base.pt"), N5) == (
        Path("base.pt"),
        N5,
        "classes not in the live weights: bbq150",
    )


def test_choose_base_compares_classes_as_a_set():
    assert choose_base(Path("live.pt"), list(reversed(N5)), CONFIG_ORDER, None, None)[0] == Path("live.pt")


def test_choose_base_refuses_when_no_base_has_the_class():
    with pytest.raises(MissingClasses):
        choose_base(Path("live.pt"), N4, CONFIG_ORDER, Path("base.pt"), N4)


def test_names_exits_5_when_the_configured_base_file_is_missing(tmp_path, monkeypatch, capsys):
    ...
    # base_names(live) → N4; --new-class-base trỏ tới file không có → SystemExit(5);
    # stderr có "bbq150" và đường dẫn, không có "Traceback"


def test_names_writes_the_chosen_names_and_base(tmp_path, monkeypatch):
    ...
    # names.json == N5; base.json == {"weights": str(base), "reason": "classes not in the live weights: bbq150"}


def test_cycle_names_step_passes_the_classes_and_the_new_class_base():
    ...
    # argv có --classes bbq150,cheese145,…, --new-class-base <root>\slide_synth\base_bbq150\slide.pt, --out-base …\base.json


def test_cycle_train_uses_base_json_and_falls_back_to_the_base_release(): ...


def test_result_records_the_base_weights(): ...
```

- [ ] **Step 2:** FAIL. **Step 3:** Viết code. **Step 4:** PASS và ruff sạch; chạy lại đầy đủ `tests/test_ops_cycle*.py`.
- [ ] **Step 5:** Commit "Loop: a class the live weights lack trains from the configured base; the run records its base".

### Task 6: Tập synthetic theo cấu hình

**Files:** Modify `ops/cycle.py` (`_dataset`). Test `tests/test_ops_cycle.py`.

**Interfaces:** `cycle.synthetic_sets(layout: Layout, settings: dict) -> list[Path]` trả `[layout.root / p for p in settings["synthetic"]]` khi có khoá, còn không thì `layout.synthetic`. `_dataset` dùng hàm này.

- [ ] **Step 1:** Test hỏng:
  - `test_dataset_takes_the_synthetic_sets_from_the_config`: giá trị sau `--synthetic` là ba đường dẫn nối bằng dấu phẩy.
  - `test_dataset_keeps_the_two_default_sets_without_config`.
- [ ] **Step 2:** FAIL. **Step 3:** Viết code. **Step 4:** PASS và ruff sạch.
- [ ] **Step 5:** Commit "Loop: synthetic sets from the camera config".

### Task 7: Kho ảnh màu phải đủ lon của lớp mới

**Files:**
- Modify: `training/store_view/slide_gallery.py` (thêm lệnh con `check`), `ops/cycle.py` (một bước mới trong `STAGE1`).
- Test: `tests/test_slide_gallery.py`, `tests/test_ops_cycle.py`.

**Interfaces:**
- `slide_gallery.short_of(counts: dict[str, int], minimum: dict[str, int]) -> dict[str, tuple[int, int]]` → nhãn → (đang có, cần), chỉ cho nhãn còn thiếu.
- `slide_gallery check --gallery G [--min LABEL=N …]`:
  - thiếu thì in `gallery has 7 bbq150 cans, needs 20` và thoát 5;
  - đủ, hoặc không có `--min`, thì thoát 0;
  - số lon đếm bằng `Gallery.counts()`.
- `cycle`: thêm `Step("gallery_check", False, "label", _gallery_check)` ngay sau `"gallery"`. Đối số `--min` lấy từ `settings.get("min_gallery_cans", {})`.

- [ ] **Step 1:** Test hỏng:
  - `test_short_of_lists_only_labels_below_their_minimum`
  - `test_check_exits_5_and_says_how_many_are_missing`: một `Gallery` đã lưu, có 7 crop `bbq150` thuộc 7 lon khác nhau.
  - `test_check_passes_without_a_minimum`
  - `test_gallery_check_runs_right_after_the_gallery`: thứ tự tên bước của `STAGE1`, và argv có `--min bbq150=20`.
- [ ] **Step 2:** FAIL. **Step 3:** Viết code. **Step 4:** PASS và ruff sạch.
- [ ] **Step 5:** Commit "Loop: stage 1 stops when the colour gallery has too few cans of a new class".

### Task 8: Cổng ghi bảng nhầm vị

**Files:** Modify `training/store_view/slide_gate.py` (`match`, `metrics`, và chỗ ghi gate.json). Test `tests/test_slide_gate.py`.

**Interfaces:**
- Kết quả của `match(...)` có thêm `"confusion": {true_sku: {named_sku: n}}`, đếm mọi lon biết vị đã được khớp. Box không có tên ghi là `"none"`.
- `metrics(frames)` cộng dồn `confusion` của các frame.
- `gate.json` mang `confusion` trong phần gộp của cả bản mới lẫn bản live.
- Không chặn gì.

- [ ] **Step 1:** Test hỏng:
  - `test_match_counts_a_barbecue_can_named_hot`: một lon `bbq150`, một box gọi `hot160` → `{"bbq150": {"hot160": 1}}`.
  - `test_metrics_sums_confusions_over_frames`
  - `test_gate_json_carries_both_confusions`
- [ ] **Step 2:** FAIL. **Step 3:** Viết code. **Step 4:** PASS và ruff sạch.
- [ ] **Step 5:** Commit "Gate: record which flavour each known can was called".

### Task 9: Camera config, tên sản phẩm, dừng một lượt bằng tay

**Files:**
- Modify: `training/store_view/cameras/CAM-S01-A.json`, `server/milk/skus.json`, `ops/cycle_state.py`.
- Test: `tests/test_ops_cycle_state.py`. Những test đang ghim cấu hình 4 vị chỉ sửa giá trị kỳ vọng, không đổi hành vi.

**Interfaces:**
- **Config:**
  - `groups.slide.classes` = `["bbq150", "cheese145", "hot160", "original145", "sourcream150"]`;
  - `training.new_class_base` = `"slide_synth/base_bbq150/slide.pt"`;
  - `training.synthetic` = `["slide_synth/dataset_v2", "slide_synth/dataset_v3", "slide_synth/dataset_bbq"]`;
  - `training.min_gallery_cans` = `{"bbq150": 20}`.
- **`skus.json`:** sau dòng hot160, thêm `{"id": "bbq150", "short": "Slide Thịt nướng", "name": "Slide Thịt nướng 150g", "note": "tên tạm 2026-11-30, chờ kiểm với chữ in trên bao bì", "color": "#7f2704"}`.
- **`cycle_state.stop_run(layout: Layout, run_id: str, reason: str, now: datetime) -> RunState`:**
  - ValueError khi lượt đang chạy (`stage1_running`, `stage2_running`) hoặc đã kết thúc (`done`, `failed`);
  - nếu không: `status` = "failed", `error` = reason, `ended_at` = giờ ICT dạng ISO tới giây; ghi bằng `write_run`.

- [ ] **Step 1:** Test hỏng:
  - `test_stop_run_ends_a_waiting_run_as_failed_with_the_reason`
  - `test_stop_run_refuses_a_running_or_ended_run`
  - `test_camera_config_has_barbecue_and_its_training_settings`
- [ ] **Step 2:** FAIL. **Step 3:** Viết code và sửa cấu hình.
- [ ] **Step 4:** Toàn bộ suite PASS (`& $PY -m pytest -q`); ruff sạch.
- [ ] **Step 5:** Commit "Barbecue in the camera config and the product names; stop a waiting run by hand".

---

**Các task 10–17 là việc vận hành do controller làm.** Mỗi task ghi lệnh đã chạy và kết quả vào sổ. Script dùng một lần đặt ở `C:\Users\huyho\milk_store_labels\ops_loop_tools_20261127\bbq_20261130\`, ngoài repo, giống `part4_20261130\`.

### Task 10: Nhãn Barbecue, màu nắp, lon 3D, render thử (HUYHOANG; hoang xác nhận crop)

- [ ] **Step 1: Chép công cụ và ảnh sang HUYHOANG.**
  - Công cụ vào `C:\Users\huyho\Datagent\slide_synth\code\`, giữ nguyên đường dẫn trong repo: `training\__init__.py`, `training\slide_synth\*.py`, `training\store_view\__init__.py`, `training\store_view\synth_rules.py`.
  - Ba ảnh `webtaphoa_160g_front.jpg`, `dmartvn_150g_side_thit_nuong_barcode.jpg`, `dmartvn_150g_back.jpg` vào `C:\Users\huyho\sku3d\slide\photos_bbq\`.
- [ ] **Step 2: Làm một trang crop ứng viên**, khoảng 30 crop đánh số, trong đó ít nhất 12 crop nắp nhìn từ trên xuống.
  - Nguồn: v0175, v0200, v0251 của ngày 30/11; các box agent ghi "đỏ, nắp tối, không chắc" trong `_part4_check\agent_rev`; và 4 lon `unknown` trong `gt_store_view.json` (frame 12:03 và 14:00 ngày 20/11, ở `slide_pilot/test_frames` trên máy Long).
  - Gửi đường dẫn trang crop cho hoang, hỏi: "những số nào là Barbecue?".
- [ ] **Step 3:** Ghi các crop hoang xác nhận vào `C:\Users\huyho\sku3d\slide\bbq_confirmed.json` (crop → capture_id, box).
- [ ] **Step 4: Màu nắp.** Lấy trung vị BGR của dải 0,7–0,95 của elip nắp, như `ring_hsv` trong `lid_colours.py` nhưng ở hệ BGR, trên các crop nắp đã xác nhận. Ghi `B,G,R` vào sổ.
- [ ] **Step 5: Trải nhãn.** `C:\Users\huyho\Datagent\.venv-label\Scripts\python.exe slide_synth\code\training\slide_synth\unwrap_label.py C:\Users\huyho\sku3d\slide\labels bbq150 <mặt trước> <mặt bên> <mặt sau> --lid-bgr B,G,R`
  - Đọc ảnh `bbq150_label.png`: chữ BARBECUE ở giữa, THỊT NƯỚNG ở bên, không có khoảng trắng.
  - Đọc ảnh `bbq150_lid.png`: màu xanh đậm, có logo trắng ở giữa.
- [ ] **Step 6: Lon 3D.**
  - `"C:\Program Files\Blender Foundation\Blender 5.3\blender.exe" -b --factory-startup -P …\can_blender.py -- build C:\Users\huyho\sku3d\slide\labels C:\Users\huyho\sku3d\slide\models bbq150`
  - Rồi chạy `views` với cùng đối số. Đọc một ảnh nhìn ngang và một ảnh nhìn nắp.
- [ ] **Step 7: Render thử.** `… can_scenes.py -- C:\Users\huyho\sku3d\slide\labels C:\Users\huyho\sku3d\slide\tex_all C:\Users\huyho\sku3d\slide\scenes_bbq_test original145 sourcream150 cheese145 hot160 bbq150 --count 6 --seed 31 --hard --style v3 --weights bbq150=3,hot160=2,original145=2`
  - Kiểm: có lon Barbecue; không có lon Slide bị đổi màu nào; JSON của cảnh có `classes` đúng 5 tên theo thứ tự trên.

### Task 11: Render 3.000 cảnh, ghép `dataset_bbq`, chép về HUYHOANG (ban đêm)

- [ ] **Step 1: Render.** Sau 22:00, kiểm GPU trống ≥ 18 GB, rồi chạy hai tiến trình Blender, mỗi cái một lệnh ssh chạy nền từ laptop: `--count 1500 --seed 41` và `--seed 42`, ra `C:\Users\huyho\sku3d\slide\scenes_bbq`, cùng đối số như bước 7 của Task 10. Log ở `scenes_bbq_s41.log` / `_s42.log`.
  - Đạt khi: 3.000 ảnh `.png`, 3.000 ảnh `_ids.png`, 3.000 file `.json`.
- [ ] **Step 2: Chép cảnh sang máy Long.** `ssh <HUYHOANG> "tar -cf - -C C:/Users/huyho/sku3d/slide scenes_bbq" | ssh long@100.71.161.102 "tar -xf - -C ~/Desktop/Datagent/slide_pilot"`
- [ ] **Step 3: Ghép.** Chép `compose_dataset.py` của repo sang máy Long thành `code/synth/compose_dataset_bbq.py`, không ghi đè file của Long. Chạy: `cd ~/Desktop/Datagent/slide_pilot && python3 code/synth/compose_dataset_bbq.py scenes_bbq dataset_bbq --backgrounds ../cctv_dataset/backgrounds@0.6 backgrounds_store@0.4 --cctv-dataset ../cctv_dataset --props ../cctv_dataset/props --occlude 0.35 --variants 2 --workers 32 --preview 40 --seed 5 > compose_bbq.log 2>&1`
- [ ] **Step 4: Kiểm.**
  - `tail -3 compose_bbq.log`: train khoảng 5.600 ảnh, val khoảng 320.
  - `dataset_bbq/data.yaml`: names 0–4 = original145, sourcream150, cheese145, hot160, bbq150.
  - Đếm box theo lớp trong `labels/train`: `bbq150` khoảng 1/3 số box.
  - Đọc 3 ảnh preview.
- [ ] **Step 5:** Chép `dataset_bbq` sang HUYHOANG `C:\Users\huyho\Datagent\slide_synth\dataset_bbq` bằng luồng tar qua laptop. Số ảnh và số nhãn phải khớp bên máy Long.

### Task 12: Model nền — train, đo, hoang OK (ban đêm)

- [ ] **Step 1: Đưa code của nhánh lên HUYHOANG.** Tạo bundle `4e13ff4..feat/slide-barbecue`, checkout thành `C:\Users\huyho\Datagent\_bbq_build\milk_demo`. Không đụng bản clone đang deploy.
- [ ] **Step 2: Tạo tập trộn.** Dùng `.venv`: `python -m training.store_view.slide_dataset synth-mix --train <root>\slide_synth\dataset_v2,<root>\slide_synth\dataset_v3,<root>\slide_synth\dataset_bbq --val <root>\slide_synth\dataset_v3,<root>\slide_synth\dataset_bbq --names original145,sourcream150,cheese145,hot160,bbq150 --out <root>\slide_synth\mix_bbq`
- [ ] **Step 3: Đo lại v3 bằng `eval_real.py` của repo**, trên 30 frame P09 (chép `slide_pilot/test_frames` và hai file `gt_store_view*.json` từ máy Long sang `<root>\slide_synth\p09_test\`).
  - Đạt khi: nhóm "label" 91% và "lid" 68%, đúng như ghi nhận cũ.
  - Lệch thì dừng và sửa Task 3.
- [ ] **Step 4: Train ban đêm** bằng một task SYSTEM chạy một lần, như `part4_20261130\huyhoang\h8_start.ps1`. Lệnh: `.venv python -m training.store_view.slide_train --data <root>\slide_synth\mix_bbq\data.yaml --base <weights Slide của bản live, lấy từ MILK_SLIDE_WEIGHTS trong release.json của long-store-v1-det+slide-v3> --out <root>\slide_synth\base_bbq150 --hours 2 --min-hours 2 --deadline 05:30 --vram-gb 16 --min-free-gb 18 --batch 8 --allow-appended-classes`
  - Đạt khi: có `base_bbq150\slide.pt`; `train.json` có `epochs` > 0.
- [ ] **Step 5: Đo model nền.**
  - (a) `slide_train val … --out base_bbq150\val.json`.
  - (b) `eval_real.py … --unknown-as bbq150`.
  - (c) `slide_gate run`, đối số như `cycle._gate` nhưng `--new-weights` là model nền và `--out <root>\_bbq_build\gate_base.json`. Mã thoát 4 là bình thường; chỉ đọc số S1.
- [ ] **Step 6: Báo hoang** bằng một bảng: val từng lớp; eval_real theo nhóm (v3 so với model nền); S1 đúng vị từng vị (v3 so với model nền).
  - Có "sụp" thì dừng và nói rõ.
  - Không có thì xin OK để vòng chậm dùng model nền.

### Task 13: Ghi danh mục lên live (hoang OK; báo team về phím)

- [ ] **Step 1:** Ghi `sku_row.json` (các giá trị ở Global Constraints) vào thư mục công cụ. Chạy thử:
  - `& $PY -m training.store_view.new_flavour put-sku --row …\sku_row.json`
  - `& $PY -m training.store_view.new_flavour widen --camera CAM-S01-A --old cheese145,hot160,original145,sourcream150 --new bbq150,cheese145,hot160,original145,sourcream150`
- [ ] **Step 2: Gửi hoang** hai bản chạy thử (dòng SKU Master, số audit được nới, chia theo dấu lon sót và box "?"). Kèm lời nhắn cho team: "Từ giờ khi chấm Slide: q = Barbecue (thịt nướng), w = Cheese, e = Hot, r = Original, t = Sour cream. Không bấm Not our SKU cho lon Barbecue." Chờ OK.
- [ ] **Step 3:** Chạy hai lệnh với `--apply`.
  - Đạt khi: đọc lại thấy có dòng; số audit đã ghi bằng số trong bản chạy thử; mọi audit bị bỏ qua đều có tên trong output.
- [ ] **Step 4:** hoang mở một frame review đang chờ: thấy 5 lựa chọn và q là Barbecue. Ghi vào sổ.

### Task 14: Agent chấm Barbecue — đo thử rồi gộp (hoang OK)

- [ ] **Step 1: Ảnh mẫu.**
  - Barbecue: 3 crop thân và 3 crop nắp lấy từ các crop đã xác nhận (Task 10), cộng ảnh shop.
  - Bốn vị cũ: ảnh mẫu của spike 30/11 trong `_part4_check\agent_spike`.
- [ ] **Step 2: Tập đo:** các crop Barbecue đã xác nhận mà không dùng làm mẫu (ít nhất 20), cộng 189 crop đáp án của spike 30/11 (`key.json`).
  - Hai agent opus nhìn ảnh, chấm mù 5 vị hoặc "unsure".
  - Đạt khi: mỗi vị đúng ít nhất 95% trên những crop agent trả lời. Ghi riêng số crop Barbecue agent nói chắc mà sai.
  - Không đạt thì dừng và báo hoang (Task 16 sẽ quay về cho người chấm).
- [ ] **Step 3: Crop mọi box Slide** trên các audit TRN, CMP và REV của CAM-S01-A, cả `done` lẫn `pending`.
  - Làm như `part4_20261130\huyhoang\agent_label_crops.py` và `agent_rev_crops.py`; ra `rmap_bbq.json`.
  - Ba agent opus chấm → `answers_bbq.json`.
- [ ] **Step 4: Chạy thử gộp.** `& $PY -m training.store_view.agent_answers merge --answers …\answers_bbq.json --map …\rmap_bbq.json --label bbq150 --group bbq150,cheese145,hot160,original145,sourcream150`
  - Gửi hoang: số câu đổi thành Barbecue, số câu mới, các xung đột (kèm trang crop của chúng). Chờ OK.
- [ ] **Step 5:** Chạy lại với `--apply`. Ghi vào sổ số đã ghi và số bị bỏ qua.

### Task 15: Deploy lên HUYHOANG, dừng lượt 0227, chạy lượt 5 vị (hoang OK)

- [ ] **Step 1: Điều kiện trước.**
  - Task 12 đã được OK, có `slide_synth\base_bbq150\slide.pt` và `slide_synth\dataset_bbq`.
  - Task 13 và 14 đã ghi xong.
  - Toàn bộ suite và ruff sạch trên nhánh; review cả nhánh đã xong.
- [ ] **Step 2: Gửi hoang danh sách việc sẽ làm trên máy đó**, gồm dừng 0227, bản deploy và lượt mới. Chờ OK.
- [ ] **Step 3: Dừng 0227.** Từ `_bbq_build\milk_demo`, chạy `stop_run(Layout(root, "CAM-S01-A"), "train-20261130-0227", "replaced by the 5-flavour run (hoang 30/11)", now)`.
  - Đạt khi: milk-ops ghi lượt này (`recorded_at` có giá trị) và trang Model có dòng Stopped.
- [ ] **Step 4: Deploy.**
  - Tạo bundle `4e13ff4..feat/slide-barbecue`; trong bản clone, tạo nhánh `deploy/bbq-<YYYYMMDD>` và checkout nó.
  - Chạy test của `decide`, `cycle*` và `slide_*` trên máy đó.
  - Khởi động lại milk-ops; đọc log lượt đầu tiên của nó.
  - Đạt khi: `started_at` của worker và `live.json` không đổi.
- [ ] **Step 4b: Kiểm trước khi tạo lượt.**
  - `slide_synth\dataset_bbq\data.yaml` có và liệt kê 5 tên theo đúng thứ tự lớp.
  - Đếm kho ảnh ngoại tuyến (export → `clean_labels` → `slide_gallery build` → `check --min bbq150=20`) phải đạt (R17b). Không đạt thì người chấm cho xong các frame REV có lon Barbecue trước đã.
- [ ] **Step 5: Tạo lượt mới bằng tay**, như `h13_start_run.py`.
  - Đạt khi: milk-ops khởi động chặng 1; `gallery_check` qua (bbq150 ≥ 20); gate 1 qua; push không quá 20 frame review, mỗi box "?" có 5 lựa chọn.
- [ ] **Step 6: Cách quay lại.** `git checkout -q deploy/part4-20261130` rồi khởi động lại milk-ops. Nếu cần thì dừng lượt mới bằng `stop_run`. Ghi vào sổ.

### Task 16: Sáng 04/12 — agent chấm ngày giữ riêng 03/12 (hoang OK)

- [ ] **Step 1: Liệt kê** các audit AUD và TRN đang `pending` có ngày capture (giờ ICT) là 03/12.
  - Crop mọi box, cả Slide lẫn không phải Slide.
  - Ảnh mẫu TH lấy từ box TH đã chấm. Box nào agent không chắc thì trả lời `out_of_scope`.
- [ ] **Step 2:** Các agent chấm → `answers_0312.json`. Box nào cũng phải có câu trả lời.
- [ ] **Step 3: Chạy thử.** `& $PY -m training.store_view.agent_answers complete --answers … --map … --hidden bbq150,cheese145,hot160,original145,sourcream150 --day 2026-12-03 --camera CAM-S01-A`
  - Phải có `--day` (R15). Thiếu nó thì các frame AUD rỗng của ngày 03/12 vẫn ở trạng thái chờ, và chặng 2 phải chờ thêm 48 giờ.
  - Xem thêm `holdout_pending` của ngày 03/12 trong một bản export mới. Một frame người bấm "skipped" cũng giữ chặng 2 lại.
  - Gửi hoang số frame sẽ được đánh dấu xong và số lon biết vị. Chờ OK, rồi chạy với `--apply`.
- [ ] **Step 4:** `slide_gate s2-check --audits <bản export mới> --holdout-days … --min 100` → đạt.
  - Nếu Task 14 bước 2 không đạt: người chấm ngày 03/12 như thường, và bỏ qua task này.

### Task 17: Theo dõi chặng 2 và báo kết quả

- [ ] **Step 1:** Trong đêm chặng 2 chạy, kiểm:
  - `base.json` trỏ tới `slide_synth\base_bbq150\slide.pt`;
  - `README.json` của dataset có box thật của bbq150 lớn hơn 0, dùng đủ ba tập synthetic, và `synthetic_boxes_per_class.bbq150` lớn hơn 0;
  - `train.json` có số epoch;
  - `gate.json` có tìm thấy và đúng vị gộp so với live, số từng vị, và `confusion`.
- [ ] **Step 2:** Báo hoang bằng tiếng Việt:
  - qua cổng thì có thư mục release ứng viên và bản đó vào chạy song song;
  - không qua thì có dòng Stopped kèm các con số.
- [ ] **Step 3:** Cập nhật memory và sổ. Push hay mở PR chỉ khi hoang bảo.

## Không làm trong kế hoạch này

- Ảnh sản phẩm cho website: đi theo lần deploy website sau, cần OK riêng.
- Đưa Barbecue vào shelf plan; đổi đáp án S1.
- Cho agent chấm ngày giữ riêng ở các chu kỳ sau.
