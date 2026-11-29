# Vòng vận hành, phần 4, lát 1: vòng chậm chạy trên HUYHOANG — kế hoạch làm

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Một lần train Slide do điều kiện tự khởi động (14 ngày hoặc 300 nhãn vị sạch) chạy hết chuỗi trên HUYHOANG mà không ai gõ lệnh. Kết quả là một bản ứng viên đi qua cửa của phần 1, hoặc một dòng "Stopped" có số trên trang Model.

**Architecture:**
- milk-ops (`ops/runner.py`) làm phần giữ cửa như cũ. Sau đó, nếu không có yêu cầu nào của website đang chờ, nó hỏi một hàm thuần mới (`ops.decide.cycle_steps`) xem vòng chậm cần làm gì, rồi làm đúng một bước mỗi lượt.
- Việc nặng do tiến trình chu kỳ `ops/cycle.py` làm, chạy tách khỏi milk-ops, ở mức ưu tiên Idle. Mỗi chặng là một danh sách bước; mỗi bước là một lệnh `python -m …` trong đúng môi trường của nó, có dấu "xong" và chạy tiếp được sau khi máy khởi động lại.
- Code thuần (luật nhãn sạch, ngày giữ riêng, trạng thái lần chạy, quyết định của milk-ops) chỉ dùng thư viện chuẩn, để `.venv-ops` (chỉ có boto3) import được.

**Tech Stack:** Python 3.12, pytest, moto, boto3, numpy, OpenCV; ultralytics 8.4.47 và torch 2.11 trong `.venv` của worker (chỉ dùng, không cài thêm); YOLOE trong `.venv-label`.

**Spec:** `docs/superpowers/specs/2026-11-29-operations-loop-part4-slow-loop-design.md` (hoang duyệt ngày 29/11). Spec chung: `docs/superpowers/specs/2026-11-27-operations-loop-design.md`; thiết kế auto-label: `docs/superpowers/specs/2026-11-25-auto-label-design.md`.

## Thay đổi trong lúc xây (29/11, ghi từ sổ)

Các quyết định dưới đây được đưa ra trong lúc xây. Chúng thay hoặc bổ sung phần tương ứng của kế hoạch, và code làm theo chúng.

- **Bước của hai chặng:** thêm `review_prev` trước `queue`; tách `queue` và `push`; thêm `names` (tên lớp đọc từ weights gốc); thêm `harvest2` đầu chặng 2 và `negatives2` ngay trước cổng.
- **Khi nào bắt đầu:** "lần train trước" gồm cả lần dừng ở cổng 1 hay vì không có ngày dùng được (nếu không, lịch quá hạn sẽ chạy lại mỗi 30 phút). Chặng 1 chạy ngay khi được bật, chỉ bước GPU chờ đêm (spec 5.3). Chặng đang tạm dừng chỉ chạy lại vào một đêm sau. Train chỉ bắt đầu khi còn đủ giờ (`min_train_hours`, mặc định 4).
- **Giờ của bước GPU:** mỗi bước có giờ cuối được bắt đầu và giờ bị dừng riêng. Đề xuất và ảnh đêm bắt đầu trước 05:45, bị dừng lúc 06:45. Train xong trước 05:30, bị dừng lúc 06:30. Cổng chỉ bắt đầu trước 05:15 (`gate_latest_start`), bị dừng lúc 07:00. Bước khác bị dừng sau `step_timeout_hours` (6 giờ). Train và cổng tạm dừng khi GPU trống dưới 18 GB.
- **Chặng 2 dùng bản gốc lúc chặng bắt đầu** (`base_release`) cho tên lớp, train và cổng, kể cả khi live đổi giữa chừng.
- **Release:** thư mục được dựng ngoài `releases\` rồi đổi tên vào, nên luôn đủ hoặc không có. Chạy lại `result` trả lại đúng bản đã làm.
- **Nhãn:** thiếu thời điểm thì lấy giờ trong capture id, không có nữa thì coi là ngày giữ riêng. Audit hỏng bị bỏ qua và được đếm, không làm dừng vòng. Câu trả lời của người trên frame dạy thắng quyết định máy đã nhận; câu che xám thì che cả track đó trong đoạn.
- **Frame review:** khi hub đã xoá frame (404 hay 403) thì đẩy bản đã tải về; không có ở đâu thì bỏ đoạn đó.
- **Tải frame:** manifest gộp theo capture id và không bao giờ mất dòng; ngày cuối được tải lại. Mỗi lúc chỉ một harvest (khoá). Task `milk-harvest` chạy mỗi ngày, vì bảng captures chỉ giữ dòng 7 ngày.
- **milk-ops:** facts được tính lại mỗi lượt từ các dòng audits đọc mỗi 30 phút. Lỗi tạm thời của AWS được thử lại; lỗi lâu dài (không có quyền, không có bảng) ghi một lần. Lần khởi động chặng bị lỗi được tính vào số lần khởi động lại. Tiến trình chặng tách khỏi job của task khi Windows cho phép.
- **Chấm lại mù:** mở lại frame và bỏ các câu Right cũ trên box trông giống nhau khỏi `verdicts_json` (bản cũ giữ ở `verdicts_before_blind_json`), vì trang gán nhãn điền sẵn câu đã lưu.
- **Cổng 1 (hoang 30/11):** tỉ lệ đoạn cần hỏi người (`review_share`) chỉ để báo, không chặn; cổng 1 chặn theo bốn ngưỡng còn lại (lon thật, đúng vị, phủ, dùng lại đúng). Lý do: trên ngày giữ riêng, luật cấm dùng lại câu trả lời ở ảnh giữ riêng làm tỉ lệ này luôn cao (diễn tập 30/11: 0,70 trong khi bốn ngưỡng kia đạt tối đa), và số frame review mỗi lần đã có giới hạn 20.
- Danh sách đầy đủ (R1–R74) có trong sổ của lần xây và trong tin nhắn đóng lát 1.

## Global Constraints

- Frame `AUD-`, cửa sổ giữ riêng (23/11 18:00–21:00 và cả ngày 25/11, giờ ICT) và mọi ngày trong `holdout_days.json` không bao giờ vào tập train, kho ảnh, nguồn quyết định đem dùng lại, hay việc chỉnh ngưỡng.
- Chỉ những câu trả lời dạy vị theo bảng 5.4 của spec mới dạy vị. Right không có `blind` trên box thuộc nhóm trông giống nhau thì chỉ được che xám.
- Thứ tự lớp của tập train lấy từ `model.names` của weights đem ra train tiếp; với v3 là `0 original145, 1 sourcream150, 2 cheese145, 3 hot160`. Không lấy thứ tự của file cấu hình camera.
- **Train:**
  - ảnh 1280, `hsv_h = 0`, `hsv_s = 0`, seed cố định;
  - tối đa 4 giờ, xong trước 05:30;
  - VRAM khoảng 16 GB; GPU còn trống dưới 18 GB thì chờ đêm sau;
  - ưu tiên CPU Idle;
  - chạy trong `.venv` của worker, không cài gì vào `.venv`.
- Bước dùng GPU chỉ chạy trong khung 22:00–06:00 (giờ máy, ICT).
- Không train khi `#state.candidate` có giá trị, hay khi có bản ở trạng thái `candidate`.
- **Điều kiện bật:** 14 ngày, hoặc 300 nhãn vị sạch mới; xét mỗi 30 phút.
- **Frame review:** tối đa 20 mỗi lần chạy; giờ chốt 21:00 của ngày sau đêm đẩy frame.
- **Ngày giữ riêng:** rút một ngày trong 3 ngày tới khi một chu kỳ bắt đầu; file chỉ thêm, không bao giờ xoá.
- **Cổng C:**
  - lần đầu (bản live không có `training_run`): tìm thấy ≥ live; đúng vị ≥ live + 10 điểm;
  - các lần sau: tìm thấy ≥ live − 2 điểm; đúng vị ≥ live − 2 điểm;
  - cả hai: từng vị (vị có ≥ 20 lon biết vị) không thấp hơn live quá 5 điểm; box thừa S1 ≤ 0,3 mỗi frame; box ban đêm S3 ≤ live + 1 trên 100 frame; vẫn qua cổng TH;
  - S2 có ít nhất 100 lon biết vị.
- **Id bản mới:** lấy từ id bản live, thay phần `+slide-…`. Lần đầu là `…+slide-v4real-<YYYYMMDD>`; trùng thì thêm `-2`, `-3`.
- Một thư mục release không bao giờ bị ghi đè. Việc train không bao giờ sửa `live.json` hay khởi động lại worker.
- Ảnh tiệm, nhãn, kho ảnh và model không vào repo hay OneDrive. Mọi thứ của vòng chậm nằm dưới `C:\Users\huyho\Datagent\`.
- **Test và lint:**
  - chạy từ gốc repo bằng `PY = C:\Users\huyho\AppData\Local\Temp\claude\cf23e0181d28b9db\d784bd5c-f3c9-452f-a00b-c9c0fe504e3e\scratchpad\venv\Scripts\python.exe` (có pytest, moto, ruff, cv2). Nếu thư mục đó mất thì tạo venv Python 3.12 mới và cài `requirements-dev.txt`;
  - `pytest.ini` đã đặt `pythonpath = server .`;
  - ruff: dòng 120, `py312`; CI chạy `ruff check` và `ruff format --check`.
- **Commit** bằng danh tính noreply: `git -c user.name="Nguyen Huy Hoang" -c user.email="193206418+Protein-17012006@users.noreply.github.com" commit …`. Cuối mỗi message có dòng `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`.
- Không push, không mở PR, không đụng live khi hoang chưa nói.

## Review Focus

1. **Một frame dạy (TRN) rơi vào ngày giữ riêng.** Nó không bao giờ vào tập train, kho ảnh hay nguồn dùng lại; câu trả lời của nó chỉ là đáp án cho S2. Test: Task 5 `test_precedents_never_come_from_a_held_out_capture`, Task 8 `test_check_fails_on_a_scoring_or_held_out_frame`.
2. **HUYHOANG khởi động lại giữa một chặng.** Lần chạy sau đi tiếp từ bước chưa xong. Chặng bị treo được khởi động lại tối đa hai lần; sau đó lần chạy bị ghi lỗi và có dòng "Stopped", không thử lại mỗi phút. Test: Task 13 `test_steps_already_done_are_skipped`, Task 14 `test_a_stalled_stage_is_restarted_twice_then_failed`.
3. **Một ngày tủ ra khỏi vùng** (như chiều 28/11). Ngày đó bị bỏ, có ghi lý do, và không thành ảnh nền trống. Test: Task 4 `test_a_day_whose_display_left_the_region_is_not_usable`, `test_load_all_leaves_out_unusable_days`.
4. **Frame review được chấm sau giờ chốt.** Lần chạy sau dùng câu trả lời đó, vì mã lon không đổi. Test: Task 6 `test_a_late_review_answer_applies_in_the_next_run`.
5. **GPU bận lúc tới giờ train** (người dùng máy chơi game). Chặng 2 tạm dừng sang đêm sau, có ghi lại, không tính là lỗi. Test: Task 9 `test_a_busy_gpu_pauses_with_exit_3`, Task 13 `test_exit_3_pauses_the_stage`.

---

## Những điều Claude tự quyết trong kế hoạch này

hoang đổi được mọi điều dưới đây.

1. **Hai cửa sổ giữ riêng cố định và hàm `holdout()` chuyển sang `training/store_view/holdout_days.py`,** chỉ dùng thư viện chuẩn, để milk-ops import được. `segments.py` import lại từ đó nên không đổi gì với chỗ đang gọi.
2. **Mỗi frame có nhãn cho đúng một ảnh train:** một cửa sổ 1280×1280 quanh vùng Slide (`window_around`), phần ngoài vùng cộng lề 40 px tô xám. Spec cho phép giữ nguyên những chỗ đã kiểm là trống; kế hoạch tô xám hết để đơn giản, vẫn đúng luật "không lon nào làm nền".
3. **Ảnh tổng hợp** được lấy mẫu tối đa bằng số cửa sổ thật (`synthetic_ratio` 1,0).
4. **S2 đủ 100 lon được kiểm trước khi train** (bước `s2_check`), để không phí 4 giờ GPU.
5. **Ảnh nền ban đêm:** mỗi đêm tối đa 20 frame, lấy khi tủ đã cất, bản live vẽ dưới 3 box chắc chắn, và YOLOE không thấy gì trong vùng. Mỗi đêm làm một lần rồi giữ.
6. **Mốc 14 ngày đầu tiên** là một giá trị cấu hình, `first_trained_at` = `2026-11-21T21:03:14+07:00` (giờ file v3), không đọc giờ của file weights.
7. **Vòng chậm tắt trong cấu hình của repo** (`enabled: false`). File `settings.json` trên HUYHOANG bật nó; đó là "một cờ trong cấu hình" của spec 5.15.
8. **Giới hạn 20 frame review:** chọn các đoạn có nhiều lon cần xem nhất, hoà thì theo mã đoạn. Đoạn đã có frame `REV-` thì không chiếm chỗ.
9. **Cổng 1 chỉ chấm lon có tâm trong `truth_region`** (vùng cũ `880,120,1520,720`), để lon thật ở phần vùng mới nới không bị tính sai.
10. **Mã lần chạy** là `train-YYYYMMDD-HHMM`.
11. **Mã thoát của các bước:**
    - 3: tạm dừng (GPU bận hoặc hết đêm);
    - 4: trượt cổng (cổng 1 hoặc cổng C);
    - 5: dữ liệu không đạt;
    - mã khác: lỗi.
12. **`labels_until`** là giờ xuất audits ở chặng 2; nhãn sạch "mới" của lần sau tính từ lúc đó.
13. **"Lần chạy đã tới chặng 2"** là lần chạy có `stage2_started_at`. Ngày giữ riêng mới chỉ được rút sau một lần như vậy, hoặc khi vòng mới bật lần đầu.
14. **`fed_back_to_model`** chỉ ghi cho các lần sửa có `label_audit_id` nằm trong `used_audits.json` của lần chạy đã ra bản live.
15. **Đề xuất đã giữ không bao giờ đổi mã lon.** `redecide` chỉ tính lại phiếu kho ảnh và quyết định.

**Không nằm trong kế hoạch này:**
- Lát 2: nút "Train now" và dòng tiến độ trên trang Model (cần deploy). Lát 1 chỉ ghi bản tóm tắt vào `#state.training` để lát 2 đọc.
- Đường đưa frame của người có độ khớp thấp cho người thứ hai chấm. `min_agreement` để `null`.
- Mọi phần trong mục 8 của spec.

---

### Task 1: Luật nhãn sạch

**Files:**
- Create: `training/store_view/clean_labels.py`
- Test: `tests/test_clean_labels.py`

**Interfaces:**
- Produces:
  - `TEACHING_PREFIXES = ("TRN-", "REV-", "CMP-")`
  - `LabelRow(audit_id: str, capture_id: str, capture_timestamp: str, labeled_by: str, labeled_at: str, box: tuple[int, int, int, int], kind: str, sku: str | None)`: frozen dataclass; `kind` là `"flavour" | "mask" | "background"`.
  - `MissedPoint(audit_id: str, capture_id: str, capture_timestamp: str, labeled_by: str, x: float, y: float)`: frozen dataclass.
  - `look_alikes_of(config: dict, group: str) -> frozenset[str]`: các lớp của nhóm khi nhóm có từ 2 lớp, ngược lại tập rỗng.
  - `answer_kind(verdict: dict, box: dict, look_alikes: frozenset[str]) -> tuple[str, str | None]`: trả `("flavour"|"mask"|"background"|"skip", sku)`.
  - `label_rows(audits: list[dict], look_alikes: frozenset[str], held: frozenset[str] = frozenset()) -> list[LabelRow]`
  - `missed_points(audits: list[dict]) -> list[MissedPoint]`
  - `gallery_rows(rows: list[LabelRow]) -> list[tuple[str, list[int], str, str]]`: trả `(capture_id, box, sku hoặc "none", capture_timestamp)`, bỏ các dòng mask.
  - `count_flavour_rows(rows: list[LabelRow], after: str | None, is_holdout: Callable[[str], bool]) -> int`
  - `save_rows(path, rows)`, `load_rows(path) -> list[LabelRow]`, `save_points(path, points)`, `load_points(path) -> list[MissedPoint]`
  - CLI `python -m training.store_view.clean_labels --audits A.json --config C.json --group slide --out-rows R.json --out-missed M.json [--held a@x,b@y]`

- [ ] **Step 1: Viết test**

```python
SLIDE = frozenset({"original145", "sourcream150", "cheese145", "hot160"})
CHEESE_BOX = {"box_id": 1, "sku_id": "cheese145", "box": [10, 20, 30, 40]}

def test_a_blind_pick_teaches_its_flavour():
    assert answer_kind({"verdict": "correct", "blind": True}, CHEESE_BOX, SLIDE) == ("flavour", "cheese145")
    assert answer_kind({"verdict": "wrong_sku", "true_sku_id": "original145", "blind": True}, CHEESE_BOX, SLIDE) == ("flavour", "original145")

def test_a_right_given_while_the_name_was_shown_only_marks_a_can():
    assert answer_kind({"verdict": "correct"}, CHEESE_BOX, SLIDE) == ("mask", None)

def test_a_wrong_sku_before_blind_labels_teaches_the_corrected_flavour():
    assert answer_kind({"verdict": "wrong_sku", "true_sku_id": "original145"}, CHEESE_BOX, SLIDE) == ("flavour", "original145")

def test_a_question_mark_box_teaches_the_pick():
    box = {"box_id": 2, "sku_id": None, "needs_flavour": True, "box": [1, 2, 3, 4]}
    assert answer_kind({"verdict": "wrong_sku", "true_sku_id": "hot160"}, box, SLIDE) == ("flavour", "hot160")

def test_products_without_look_alikes_always_teach():
    th = {"box_id": 3, "sku_id": "TMP-MLK-TH-00", "box": [1, 2, 3, 4]}
    assert answer_kind({"verdict": "correct"}, th, SLIDE) == ("flavour", "TMP-MLK-TH-00")

def test_not_product_is_background_and_out_of_scope_is_a_mask():
    assert answer_kind({"verdict": "not_product"}, CHEESE_BOX, SLIDE) == ("background", None)
    assert answer_kind({"verdict": "out_of_scope"}, CHEESE_BOX, SLIDE) == ("mask", None)

def test_scoring_frames_and_check_sheets_never_give_rows():
    # done AUD-… and CHK-… audits with a blind Right → label_rows(...) == [] and missed_points(...) == []

def test_a_held_labeller_flavour_becomes_a_mask():
    # a blind Right by "ann@x" on cheese145 → kind "mask" with held={"ann@x"}; their TH Right stays "flavour"

def test_missed_points_come_from_teaching_frames_only():
    # TRN missed [{"sku_id": None, "look_alikes": [...], "x": 5, "y": 6}] → [MissedPoint(..., x=5, y=6)]; the same on AUD → []

def test_count_flavour_rows_counts_only_new_rows_off_held_out_days():
    # 3 flavour rows labelled 30/11 09:00, 30/11 11:00, 01/12 11:00; is_holdout = day 2026-12-01
    assert count_flavour_rows(rows, "2026-11-30T10:00:00+07:00", is_holdout) == 1

def test_gallery_rows_keep_flavours_and_background_only():
    # flavour → (cid, box, sku, ts); background → (cid, box, "none", ts); mask → absent
```

- [ ] **Step 2: Chạy test, thấy trượt**

  Lệnh: `& $PY -m pytest tests/test_clean_labels.py -q`. Kết quả mong đợi: ImportError ở `training.store_view.clean_labels`.

- [ ] **Step 3: Viết `clean_labels.py`, chỉ dùng thư viện chuẩn**
  - `label_rows` chỉ lấy audit có `status == "done"` và id bắt đầu bằng `TEACHING_PREFIXES`. Với mỗi verdict, nó lấy box theo `box_id`.
  - Luật của `answer_kind`, theo thứ tự:
    1. `not_product` → background; `out_of_scope` → mask.
    2. `correct` hay `wrong_sku`: sku là `box["sku_id"]` khi `correct`, `true_sku_id` khi `wrong_sku`. Không có sku thì `skip`.
    3. Dạy vị ("flavour") khi một trong các điều sau đúng: sku không thuộc `look_alikes`; `blind` đúng; `box.needs_flavour` đúng; verdict là `wrong_sku`.
    4. Còn lại → mask.
  - Người trong `held`: dòng "flavour" có sku thuộc `look_alikes` thành "mask".
  - `count_flavour_rows` so sánh bằng `datetime.fromisoformat`, không so chuỗi.

- [ ] **Step 4: Chạy test, thấy qua** (cùng lệnh, tất cả PASS), rồi `& $PY -m ruff check training/store_view/clean_labels.py tests/test_clean_labels.py`.

- [ ] **Step 5: Commit**: "Clean labels: which answers teach a flavour (part 4 spec 5.4)".

---

### Task 2: Ngày giữ riêng

**Files:**
- Create: `training/store_view/holdout_days.py`
- Modify: `training/store_view/segments.py` (dòng 25–42: `HOLDOUT` và `holdout` chuyển đi, giữ import lại)
- Test: `tests/test_holdout_days.py`

**Interfaces:**
- Produces:
  - `HOLDOUT` (hai cửa sổ cũ, giữ nguyên giá trị), `HOLDOUT_DAYS_ENV = "MILK_HOLDOUT_DAYS"`, `ICT`
  - `read_days(path: Path) -> list[str]`: các ngày `YYYY-MM-DD`; file không có thì trả `[]`.
  - `read_entries(path: Path) -> list[dict]`: mỗi mục `{"day", "start", "drawn_at"}`.
  - `draw_day(path: Path, camera: str, start: date, span: int = 3) -> str`
  - `holdout(capture_timestamp: str) -> bool`, `reload_holdout_days() -> None`
  - `segments.py` giữ `from training.store_view.holdout_days import HOLDOUT, holdout`.

- [ ] **Step 1: Viết test**

```python
def test_draw_is_fixed_by_camera_and_start(tmp_path):
    f = tmp_path / "holdout_days.json"
    d1 = draw_day(f, "CAM-S01-A", date(2026, 11, 30)); d2 = draw_day(f, "CAM-S01-A", date(2026, 11, 30))
    assert d1 == d2 and d1 in ("2026-11-30", "2026-12-01", "2026-12-02") and len(read_entries(f)) == 1

def test_draws_only_append(tmp_path):  # two starts → two entries, the first unchanged

def test_holdout_reads_the_days_file(tmp_path, monkeypatch):
    # file lists 2026-12-01; monkeypatch.setenv(HOLDOUT_DAYS_ENV, str(f)); reload_holdout_days()
    assert holdout("2026-12-01T09:00:00+07:00") and not holdout("2026-12-02T09:00:00+07:00")
    assert holdout("2026-11-25T08:00:00+07:00")  # the old windows still hold

def test_holdout_uses_the_store_day(tmp_path, monkeypatch):
    assert holdout("2026-11-30T23:30:00+00:00")  # 01/12 06:30 ICT, with 2026-12-01 listed
```

- [ ] **Step 2: Chạy test, thấy trượt**

  Lệnh: `& $PY -m pytest tests/test_holdout_days.py tests/test_store_view_segments.py -q`. Test mới trượt; test cũ của segments vẫn qua.

- [ ] **Step 3: Viết `holdout_days.py`**
  - `draw_day` chọn ngày bằng `random.Random(f"{camera}:{start.isoformat()}").randrange(span)`, tính từ `start`.
  - Nếu đã có mục cùng `start` thì trả ngày của mục đó và không ghi gì.
  - File ghi kiểu nguyên tử: viết ra `.tmp` rồi `os.replace`.
  - `holdout` đọc file từ biến `MILK_HOLDOUT_DAYS` một lần cho mỗi tiến trình (có cache, `reload_holdout_days` xoá cache), rồi so ngày ICT của `capture_timestamp`.
  - Không import numpy.

- [ ] **Step 4: Chạy test, thấy qua** (cùng lệnh), và chạy ruff.

- [ ] **Step 5: Commit**: "Held-out days: one drawn day per cycle, read by holdout() (part 4 spec 5.9)".

---

### Task 3: Gom frame theo ngày, gộp manifest

**Files:**
- Modify: `training/store_view/harvest.py`
- Test: `tests/test_store_view_harvest.py`

**Interfaces:**
- Produces:
  - `merge_manifest(old: list[dict], fetched: list[dict], audit_ids: dict[str, list[str]], days: set[str]) -> list[dict]`: giữ dòng của `old` ngoài `days`; thay dòng của `days` bằng `fetched`; `audit_ids` của mọi dòng lấy lại từ tham số; xếp theo thời gian.
  - `next_range(rows: list[dict], today: date, first: str = "2026-11-22") -> tuple[str, str] | None`: từ ngày sau ngày cuối có trong `rows` (hoặc `first`) tới hôm qua; không thiếu ngày nào thì trả `None`.
  - CLI thêm `--auto-range`: tính khoảng ngày bằng `next_range` từ manifest hiện có và hôm nay theo giờ ICT. Dùng `--auto-range` thì luôn gộp, không ghi đè. `audit_ids` lấy từ toàn bộ audits của camera, không chỉ các ngày gom.

- [ ] **Step 1: Viết test**
  - `test_merge_keeps_other_days_and_refreshes_every_audit_list`: dòng 25/11 cũ còn đó và có `audit_ids` mới; dòng 30/11 được thay.
  - `test_next_range_starts_after_the_last_day_and_ends_yesterday`: manifest có tới 26/11, hôm nay 30/11 → `("2026-11-27", "2026-11-29")`.
  - `test_next_range_is_none_when_yesterday_is_there`.

- [ ] **Step 2: Chạy test, thấy trượt**: `& $PY -m pytest tests/test_store_view_harvest.py -q`.
- [ ] **Step 3: Viết hai hàm, rồi nối chúng vào `main`.**
- [ ] **Step 4: Chạy test, thấy qua**, rồi ruff.
- [ ] **Step 5: Commit**: "Harvest: new days only, one manifest for every day".

---

### Task 4: Chia đoạn theo ngày, mã đoạn ổn định

**Files:**
- Create: `training/store_view/day_segments.py`
- Test: `tests/test_day_segments.py`

**Interfaces:**
- Consumes: `segments.split`, `segments.signature`.
- Produces:
  - `segment_day(rows: list[dict], sigs: list, day: str, truth_keys: set[str]) -> list[dict]`
    - gọi `segments.split` trên các dòng của ngày đó;
    - mã đoạn là `seg-YYYYMMDD-nnn` (`nnn` đếm từ `001`);
    - đoạn nào chứa một khoá của truth thì lấy khoá đó làm keyframe.
  - `inside_share(rows: list[dict], region: tuple[int, int, int, int], conf: float = 0.8, hub_bucket: str = "milk-demo-base-databucket-xh85udq9bhrr") -> float | None`
    - tỉ lệ box Slide chắc chắn (sku không bắt đầu bằng `TMP-MLK`, `conf ≥ 0.8`) có tâm nằm trong `region`;
    - chỉ tính trên dòng có `bucket == hub_bucket`, vì box của các dòng đó là của bản live;
    - không có box nào như vậy thì trả `None`.
  - `load_all(folder: Path, usable_only: bool = True) -> list[dict]`: ghép các file `<YYYYMMDD>.json` theo thứ tự thời gian, bỏ ngày có `usable` false trong `days.json`.
  - CLI `python -m training.store_view.day_segments --frames F --region x0,y0,x1,y1 --truth T --out DIR [--today YYYY-MM-DD]`
    - chỉ chia những ngày đã trọn (trước hôm nay theo giờ ICT) và chưa có file;
    - cập nhật `DIR/days.json` thành `{day: {"inside_share": x, "usable": share is None or share >= 0.9}}`;
    - ghi lại `DIR/all.json` bằng `load_all(DIR)`;
    - nếu `all.json` không còn đoạn ban ngày nào phía train thì thoát 5, kèm lý do `"no usable day"` (spec 5.3 bước 3).

- [ ] **Step 1: Viết test**
  - `test_ids_carry_the_day_and_count_from_one`: id là `seg-20261130-001`, `seg-20261130-002`.
  - `test_a_truth_keyframe_becomes_the_segment_keyframe`.
  - `test_a_day_already_written_is_never_split_again`: dùng CLI trên `tmp_path`, ảnh 64×48 ghi bằng `cv2.imwrite`. Thêm một frame cho ngày đó rồi chạy lại; file của ngày không đổi.
  - `test_inside_share_counts_only_sure_slide_boxes_of_the_live_release`.
  - `test_a_day_whose_display_left_the_region_is_not_usable`: box chắc chắn ở `x` 130–530 (tủ dời ngày 28/11) → `usable` false.
  - `test_load_all_leaves_out_unusable_days`.
  - `test_no_usable_day_stops_with_exit_5`.

- [ ] **Step 2: Chạy test, thấy trượt**: `& $PY -m pytest tests/test_day_segments.py -q`.
- [ ] **Step 3: Viết module.** CLI đọc ảnh như `segments.main`: `cv2.IMREAD_REDUCED_GRAYSCALE_2`, vùng chia đôi toạ độ.
- [ ] **Step 4: Chạy test, thấy qua**, rồi ruff.
- [ ] **Step 5: Commit**: "Day segments: split each finished day once, ids carry the day (part 4 spec 5.3)".

---

### Task 5: Máy tự gán nhãn đọc nhãn sạch, và viết nhãn theo thứ tự lớp của bản gốc

**Files:**
- Modify:
  - `training/store_view/slide_gallery.py` (`build`, CLI `build`)
  - `training/store_view/auto_label_run.py` (`human_precedents`, `_precedents`, các lệnh `queue`, `labels`, `gate1`)
  - `training/store_view/auto_label_labels.py` (`frame_labels`, `write_segment`)
  - `training/store_view/auto_label_review.py` (`review_file`, `push`, `export`)
- Test:
  - `tests/test_slide_gallery.py`
  - `tests/test_auto_label_run.py`
  - `tests/test_auto_label_labels.py`
  - `tests/test_auto_label_review.py`

**Interfaces:**
- Consumes: Task 1 (`LabelRow`, `MissedPoint`, `load_rows`, `load_points`, `gallery_rows`); Task 2 (`holdout`).
- Produces:
  - `slide_gallery.build(truth, segments, frames_dir, rows: list[tuple[str, list[int], str, str]], exclude_holdout: bool, per_keyframe=30, min_sim=0.85) -> Gallery`
    - `rows` (từ `gallery_rows`) thay cho tham số `trn` (audits);
    - CLI: `--rows R.json` (file `LabelRow`) thay `--trn`.
  - `auto_label_run.human_precedents(truth_path: Path, segments: list[dict], frames_dir: Path, rows: list[tuple[str, list[int], str, str]] | None) -> list[Precedent]`
    - bỏ frame chấm điểm và frame có `holdout(ts)`;
    - các lệnh `queue`, `labels`, `gate1` nhận `--rows R.json` thay `--trn`.
  - `write_segment(segment, frames, paths, tracks, decisions, class_order: list[str], missed, out, never=frozenset(), mask_radius=40) -> Counter`
    - số lớp YOLO là `class_order.index(sku)`;
    - CLI `labels`: `--class-order a,b,c,d` (mặc định là thứ tự của cấu hình) và `--missed M.json`;
    - điểm sót của frame dạy hay frame so sánh mà thuộc một đoạn thì che xám trên mọi frame được viết của đoạn đó;
    - ghi `<out>/used_audits.json` dạng `{audit_id: labeled_by}`.
  - `auto_label_review.review_file(audits) -> dict`: mỗi đoạn có thêm `"audit_id"` và `"labeled_by"`.
  - `auto_label_review.cap_queue(new_frames: dict[str, list[str]], limit: int, skip: set[str] = frozenset()) -> dict[str, list[str]]`: bỏ các đoạn trong `skip`, rồi giữ `limit` đoạn có nhiều lon nhất, hoà thì theo mã đoạn.
    - CLI `queue` thêm `--cap 20` và `--existing-review A.json` (audits; đoạn đã có `REV-` sẽ vào `skip`);
    - CLI `export` thêm `--audits-file A.json` (đọc từ file, không đọc DynamoDB);
    - `push` nhận `--rows`.
- **Cách tính `used_audits.json`:**
  - audit của capture được trỏ tới bởi `links` có nguồn `trn:<cid>@…`;
  - audit `REV-` của mỗi đoạn mà mục review đã được áp;
  - audit của mỗi frame TRN hoặc CMP được viết làm ảnh train;
  - audit của mỗi điểm sót đã được che.

- [ ] **Step 1: Viết test**
  - `test_the_gallery_takes_only_the_rows_it_is_given`: một dòng `"none"` vào kho với nhãn `none`; không có dòng nào từ AUD.
  - `test_precedents_never_come_from_a_held_out_capture`: `MILK_HOLDOUT_DAYS` liệt kê ngày của một dòng → dòng đó không thành precedent.
  - `test_labels_use_the_base_weights_class_order`: `class_order = ["original145", "sourcream150", "cheese145", "hot160"]`, lon cheese được chấp nhận → dòng YOLO bắt đầu bằng `"2 "`.
  - `test_a_missed_point_on_a_training_frame_masks_its_segment`: điểm sót trên capture TRN của đoạn → vùng xám trên mọi frame được viết của đoạn.
  - `test_used_audits_name_every_frame_that_shaped_the_labels`: kết quả là `{"TRN-…-13": "ann@x", "REV-CAM-S01-A-seg-20261130-002": "binh@y"}`.
  - `test_cap_keeps_the_segments_with_the_most_cans`: 25 đoạn → 20 đoạn, đoạn trong `skip` không bao giờ được giữ.
  - `test_review_file_carries_who_labelled_each_review_frame`.
  - Sửa các test cũ đang truyền `--trn` sang `--rows`.

- [ ] **Step 2: Chạy test, thấy trượt**: `& $PY -m pytest tests/test_slide_gallery.py tests/test_auto_label_run.py tests/test_auto_label_labels.py tests/test_auto_label_review.py -q`.
- [ ] **Step 3: Sửa bốn module theo đúng các chữ ký trên.** `human_precedents` dùng lại `trn_precedents`, đổi tuple 4 phần tử về 3 phần tử sau khi lọc.
- [ ] **Step 4: Chạy test, thấy qua** (cùng lệnh, cộng toàn bộ `tests/test_auto_label*.py`), rồi ruff.
- [ ] **Step 5: Commit**: "Auto-labeller: clean labels only, labels in the base weights' class order, frames that shaped them".

---

### Task 6: Đề xuất mỗi đoạn làm một lần, quyết định tính lại, cổng 1 chạy lại

**Files:**
- Modify: `training/store_view/auto_label_run.py` (`propose`, lệnh mới `redecide`, `gate1`), `training/store_view/auto_label_gate.py` (`score`, `simulate`)
- Test: `tests/test_auto_label_run.py`, `tests/test_auto_label_gate.py`

**Interfaces:**
- Produces:
  - `propose(segments, frames_dir, sources, gallery, split, per_segment, out, until: time | None = None, keyframes: set[str] | None = None) -> Counter`
    - đoạn đã có `<out>/<seg>.json` thì bỏ qua;
    - đến `until` thì dừng trước khi làm đoạn kế, và CLI thoát với mã 3;
    - `keyframes` (CLI `--keyframes-in T.json`) chỉ giữ những đoạn có keyframe trong truth.
  - `redecide(proposals: list[dict], load: Callable[[str], np.ndarray | None], gallery: Gallery) -> list[dict]`: giữ nguyên track (id, box, `seen`); đọc lại `votes` và `colour` từ ảnh cắt; quyết định tính lại bằng `decide(t, frames, gallery.counts())`.
    - CLI `redecide --proposals IN --frames F --gallery G --out OUT`.
  - `score(..., score_region: tuple[int, int, int, int] | None = None)` và `simulate(..., score_region=None)`: track có tâm (tại keyframe) nằm ngoài `score_region` thì không được chấm và không được tính phủ.
  - CLI `gate1 --score-region x0,y0,x1,y1 --json-out F`: thoát `GATE1_FAILED_EXIT = 4` khi trượt, 0 khi qua.

- [ ] **Step 1: Viết test**
  - `test_a_segment_already_proposed_is_left_alone`: nguồn giả đếm số lần gọi; file sẵn có không đổi.
  - `test_propose_stops_before_the_next_segment_at_until`.
  - `test_redecide_keeps_track_ids_and_reads_the_new_gallery`: một track trước là "review", với kho đã có trên 20 ảnh của vị đó thì thành "accept"; id không đổi.
  - `test_a_late_review_answer_applies_in_the_next_run`: câu trả lời đặt theo id track của lần chạy 1 được `apply_review` áp sau `redecide` của lần chạy 2.
  - `test_gate1_ignores_tracks_outside_the_truth_region`.
  - `test_gate1_exits_4_when_it_fails`.

- [ ] **Step 2: Chạy test, thấy trượt**: `& $PY -m pytest tests/test_auto_label_run.py tests/test_auto_label_gate.py -q`.
- [ ] **Step 3: Sửa code.** `redecide` dùng lại `colour`, `crop_of`, `read`, `mean_colour`, `decide`.
- [ ] **Step 4: Chạy test, thấy qua**, rồi ruff.
- [ ] **Step 5: Commit**: "Auto-labeller: each segment proposed once, decisions recomputed, gate 1 in the truth region".

---

### Task 7: Đo vùng Slide và cấu hình camera

**Files:**
- Create: `training/store_view/region_measure.py`
- Modify: `training/store_view/cameras/CAM-S01-A.json`
- Test: `tests/test_region_measure.py`

**Interfaces:**
- Produces:
  - `region_from(points: list[tuple[float, float]], boxes: list[tuple[float, float, float, float]], margin: int, frame: tuple[int, int] = (2560, 1440), low: float = 1.0, high: float = 99.0) -> tuple[int, int, int, int]`: phân vị `low` và `high` của mép box và của điểm, nới thêm `margin`, cắt trong khung hình.
  - CLI `python -m training.store_view.region_measure --camera CAM-S01-A --first 2026-11-26 --last 2026-11-29 --profile default --margin 40`: in vùng đề xuất và số box, số điểm đã đọc. Box là box Slide chắc chắn (`conf ≥ 0.8`) trong bảng captures; điểm là điểm sót trên audits đã xong. Chỉ đọc.
  - Cấu hình, nhóm `slide`: `"region"` (giá trị vừa đo) và `"truth_region": [880, 120, 1520, 720]`.
  - Khối `"training"` mới:

```json
"training": {"enabled": false, "group": "slide", "schedule_days": 14, "first_trained_at": "2026-11-21T21:03:14+07:00",
  "min_clean_labels": 300, "check_every_minutes": 30, "night": ["22:00", "06:00"], "review_cap": 20,
  "review_cutoff": "21:00", "holdout_span_days": 3, "holdout_wait_hours": 48, "min_s2_units": 100, "per_segment": 30,
  "train_hours": 4, "train_deadline": "05:30", "vram_gb": 16, "min_free_gb": 18, "synthetic_ratio": 1.0,
  "stall_minutes": 10, "max_restarts": 2, "error_backoff_hours": 24, "min_agreement": null}
```

- [ ] **Step 1: Viết test** `test_region_covers_boxes_and_points_with_a_margin`, `test_region_stays_inside_the_frame`, `test_the_camera_config_has_a_training_block_that_is_off` (đọc file cấu hình: `enabled` là false, `truth_region` là `[880, 120, 1520, 720]`).
- [ ] **Step 2: Chạy test, thấy trượt**: `& $PY -m pytest tests/test_region_measure.py -q`.
- [ ] **Step 3: Viết `region_from` và CLI.**
- [ ] **Step 4: Chạy đo trên dữ liệu thật** (laptop, profile `default`, chỉ đọc): `& $PY -m training.store_view.region_measure --camera CAM-S01-A --first 2026-11-26 --last 2026-11-29 --margin 40`. Ghi vùng in ra vào `groups.slide.region`. Mỗi cạnh của vùng mới phải chứa cạnh tương ứng của vùng cũ; nếu không, lấy hợp của hai vùng, ghi lý do vào commit.
- [ ] **Step 5: Thêm khối `training`, chạy test, thấy qua**, rồi ruff.
- [ ] **Step 6: Commit**: "Camera config: Slide region measured on 26-29/11 (<region>), truth region, slow-loop settings (off)". Message ghi số box và số điểm đã đọc.

---

### Task 8: Tập train Slide và ảnh nền ban đêm

**Files:**
- Create: `training/store_view/slide_dataset.py`
- Test: `tests/test_slide_dataset.py`

**Interfaces:**
- Consumes:
  - nhãn của Task 5: `<labels>/images/<cid>.jpg`, `<labels>/labels/<cid>.txt`, số lớp theo thứ tự bản gốc;
  - `day_segments.load_all`;
  - `auto_label_run.window_around`;
  - `dataset.val_segments`, `dataset.read_scoring_frames`;
  - `holdout`;
  - `proposers.Sources` (YOLOE, khi không có weights Slide).
- Produces:
  - `DATA_CHECK_FAILED_EXIT = 5`, `PAUSE_EXIT = 3`
  - `mask_outside(image, keep: tuple[int, int, int, int], margin: int) -> np.ndarray`: tô xám (127) phần ngoài `keep` nới `margin`.
  - `build(labels_dir: Path, segments: list[dict], frames_dir: Path, region, negatives: list[str], synthetic: list[Path], names: list[str], out: Path, share: float = 0.1, seed: int = 0, synthetic_ratio: float = 1.0, margin: int = 40) -> dict`
    - mỗi frame có nhãn cho một cửa sổ `window_around(region)`, phần ngoài vùng tô xám;
    - ảnh nền (capture id trong `negatives`) cắt cùng cách, nhãn rỗng;
    - ảnh tổng hợp train lấy mẫu tối đa `synthetic_ratio` lần số cửa sổ thật, có seed;
    - val là frame thật của các đoạn val (`val_segments`, `share`);
    - `data.yaml` ghi `names` đúng thứ tự được truyền vào; `README.json` có `{"counts", "boxes_per_class", "frames"}`.
  - `check(summary: dict, previous: dict | None, scoring: set[str], is_holdout: Callable[[str], bool], frame_ts: dict[str, str], names: list[str]) -> list[str]`. Trả danh sách lỗi khi:
    - có frame chấm điểm hoặc frame giữ riêng trong tập;
    - một lớp có 0 box;
    - một lớp ít hơn một nửa so với `previous`.
  - CLI `build`: `--labels --segments-dir --frames --region --negatives-dir --synthetic DIR[,DIR] --names a,b,c,d --previous PREV/README.json --out`. Khi `check` có lỗi: ghi `check.json` và thoát 5.
  - CLI `negatives`: `--frames --config --group slide --prompts-from T --yoloe Y --out-dir D --per-night 20 --until HH:MM`.
    - Mỗi đêm đã trọn và chưa có `D/<YYYYMMDD>.json`: chọn frame có `display_visible` false, là dòng của hub, có dưới 3 box Slide chắc chắn của bản live, rải đều tối đa 20 frame.
    - Chỉ giữ frame YOLOE không thấy gì trong vùng; ghi danh sách vào file của đêm đó.
    - Đến `until` thì thoát 3.

- [ ] **Step 1: Viết test**, dùng ảnh nhỏ ghi bằng `cv2.imwrite` (nhãn có toạ độ khung 2560×1440, ảnh có thể là 2560×1440 đen).
  - `test_one_window_per_frame_and_the_outside_is_grey`
  - `test_val_is_chosen_by_segment`
  - `test_class_ids_follow_the_names_given`: `data.yaml` có `0: original145` … `3: hot160`.
  - `test_synthetic_images_are_capped_by_the_ratio`
  - `test_check_fails_on_a_scoring_or_held_out_frame`: một frame TRN của ngày giữ riêng có trong tập → lỗi.
  - `test_check_fails_when_a_class_has_no_box_or_halves`
  - `test_negatives_keep_only_frames_yoloe_finds_empty`: hàm đếm YOLOE giả.
- [ ] **Step 2: Chạy test, thấy trượt**: `& $PY -m pytest tests/test_slide_dataset.py -q`.
- [ ] **Step 3: Viết module.** Ảnh tổng hợp được hard-link, không được thì chép (`dataset._link_or_copy`). Nhãn tổng hợp giữ nguyên số lớp, vì `dataset_v2` và `dataset_v3` đã theo thứ tự của v3.
- [ ] **Step 4: Chạy test, thấy qua**, rồi ruff.
- [ ] **Step 5: Commit**: "Slide training set: one masked window per labelled frame, night negatives, data checks".

---

### Task 9: Train Slide

**Files:**
- Create: `training/store_view/slide_train.py`
- Test: `tests/test_slide_train.py`

**Interfaces:**
- Produces:
  - `GPU_BUSY_EXIT = 3`, `NAMES_DIFFER_EXIT = 2`
  - `free_gb(smi_csv: str) -> float`: đọc đầu ra của `nvidia-smi --query-gpu=memory.total,memory.used --format=csv,noheader,nounits`; trả số GiB còn trống của GPU 0.
  - `hours_left(now: datetime, deadline: time, cap: float, margin_min: int = 45) -> float`: số giờ tới `deadline` trừ `margin_min`, không quá `cap`; đã quá giờ thì trả 0.
  - `train(data_yaml: Path, base: Path, out: Path, hours: float, vram_gb: float, batch: int = 8, seed: int = 0) -> Path`
    - gọi `torch.cuda.set_per_process_memory_fraction(min(1.0, vram_gb / total_gb))`;
    - rồi `YOLO(base).train(data=str(data_yaml), imgsz=1280, time=hours, batch=batch, hsv_h=0.0, hsv_s=0.0, seed=seed, deterministic=True, workers=8, project=str(out), name="train", exist_ok=True, plots=False)`;
    - chép `best.pt` (không có thì `last.pt`) thành `out/slide.pt`.
  - CLI `--data --base --out --hours 4 --deadline 05:30 --vram-gb 16 --min-free-gb 18 --batch 8`
    - `names` trong `data.yaml` khác `YOLO(base).names` → thoát 2;
    - GPU còn trống dưới `--min-free-gb`, hoặc `hours_left == 0` → thoát 3;
    - ghi `out/train.json` gồm `{"hours", "epochs", "batch", "names", "base", "free_gb"}`.

- [ ] **Step 1: Viết test.** `ultralytics` giả và `torch.cuda` giả qua `monkeypatch.setitem(sys.modules, …)`, ghi lại tham số được gọi.
  - `test_free_gb_reads_nvidia_smi`: `"32607, 13972"` → 18,2 (làm tròn 0,1).
  - `test_no_time_left_after_the_deadline`
  - `test_a_busy_gpu_pauses_with_exit_3`: còn 12 GB trống, cần 18 → `SystemExit(3)`; không gọi train.
  - `test_training_never_jitters_hue_or_saturation`: các tham số ghi lại có `hsv_h == 0.0`, `hsv_s == 0.0`, `imgsz == 1280`.
  - `test_names_must_match_the_base_weights`: thoát 2.
- [ ] **Step 2: Chạy test, thấy trượt**: `& $PY -m pytest tests/test_slide_train.py -q`.
- [ ] **Step 3: Viết module.** Import `ultralytics` và `torch` bên trong hàm; dòng đầu `import torch` theo quy tắc của Windows (`milk/__init__`).
- [ ] **Step 4: Chạy test, thấy qua**, rồi ruff.
- [ ] **Step 5: Commit**: "Slide training: fine-tune from the live weights, no hue or saturation jitter, VRAM cap, night deadline".

---

### Task 10: Đo và cổng của Slide

**Files:**
- Create: `training/store_view/slide_gate.py`
- Test: `tests/test_slide_gate.py`

**Interfaces:**
- Consumes:
  - Task 1 `answer_kind`;
  - `evaluate.frame_result`, `evaluate.summarize`, `evaluate.gate`, `evaluate._env_file`;
  - `milk.release.load_release`, `milk.release.model_env`;
  - `milk.pipeline.load_pipeline`.
- Produces:
  - `GATE_FAILED_EXIT = 4`, `S2_SHORT_EXIT = 5`
  - `Unit(box: tuple | None, point: tuple | None, sku: str | None, can: bool, ignore: bool = False)`: frozen dataclass.
  - `units_from_truth(rows: list[dict]) -> list[Unit]`: dòng `ignore` → `ignore=True`; `unknown` → `sku=None`.
  - `units_from_audit(audit: dict, look_alikes: frozenset[str]) -> list[Unit]`:
    - flavour → lon có vị; mask → lon không rõ vị; background → không phải lon; out of scope → `ignore`;
    - điểm sót → `Unit(point=…)`, có vị khi có `sku_id`.
  - `match(boxes: list[tuple[tuple, float, str | None]], units: list[Unit]) -> dict`
    - box chắc hơn khớp trước, một đổi một;
    - khớp khi tâm box nằm trong box của lon, hoặc điểm sót nằm trong box của model; hoà thì lấy lon có tâm gần nhất;
    - trả `{"found", "cans", "flavour_right", "flavour_known", "per_sku": {sku: [right, known]}, "extra": [box…]}`.
  - `metrics(frames: list[dict], extra_region: tuple | None = None) -> dict`: gồm tỉ lệ tìm thấy, đúng vị, `per_sku`, `extra_per_frame` (chỉ box có tâm trong `extra_region`), `frames`.
  - `s2_known(audits: list[dict], days: list[str], look_alikes: frozenset[str]) -> int`: số lon biết vị trên frame AUD và TRN đã xong của các ngày giữ riêng.
  - `gate(new: dict, live: dict, first: bool, th_failures: list[str], min_per_sku: int = 20) -> list[str]`: luật của cổng C trong phần Global Constraints, dùng số gộp S1 + S2, box thừa của S1 và box ban đêm của S3.
  - CLI `s2-check --audits A.json --holdout-days F --config C --group slide --min 100`: thoát 5 khi chưa đủ.
  - CLI `run --live-release REL.json --new-weights W --env-file worker.env --truth T --audits A.json --holdout-days F --frames F --negatives-dir D --th-segments S --th-labels L --truth-region x0,y0,x1,y1 --out gate.json`
    - cờ `first` = bản live không có `training_run`;
    - env của mỗi bản là `model_env(worker.env, release)`, như worker. Bản mới là bản live với `MILK_SLIDE_WEIGHTS` thay bằng weights mới;
    - S1 là các keyframe của truth nằm trong hai cửa sổ cũ; S2 là các audit AUD và TRN của ngày giữ riêng; S3 là ảnh nền ban đêm của ngày giữ riêng;
    - TH tính bằng `evaluate` trên các đoạn giữ riêng của TH;
    - ghi `gate.json` gồm `{"first", "live", "new", "s2_known", "failures"}`; thoát 4 khi có lỗi.

- [ ] **Step 1: Viết test**
  - `test_a_box_matches_the_can_its_centre_lies_in`
  - `test_a_missed_point_is_found_by_a_box_around_it`
  - `test_flavour_counts_only_known_flavours`
  - `test_extras_count_only_inside_the_truth_region`
  - `test_first_gate_needs_ten_points_more_flavour`: live 0,71, mới 0,80 → lỗi có chữ `"needs"`; mới 0,81 → qua.
  - `test_later_gate_allows_two_points_less`: 0,70 so với 0,71 → qua; 0,68 → trượt.
  - `test_a_flavour_with_fewer_than_20_cans_is_not_judged_alone`
  - `test_night_boxes_may_exceed_live_by_one_per_100`
  - `test_s2_check_needs_100_known_cans`
  - `test_th_failures_fail_the_gate`
  - `test_run_scores_both_releases_on_the_same_frames`: `load_pipeline` giả trả box định sẵn cho mỗi bản.
- [ ] **Step 2: Chạy test, thấy trượt**: `& $PY -m pytest tests/test_slide_gate.py -q`.
- [ ] **Step 3: Viết module.** Phần chấm điểm là hàm thuần; CLI `run` làm theo cách `evaluate.run` (dòng đầu `import torch`, đưa `server/` vào `sys.path`).
- [ ] **Step 4: Chạy test, thấy qua**, rồi ruff.
- [ ] **Step 5: Commit**: "Slide gate: S1 truth, S2 held-out answers, S3 nights, gate C".

---

### Task 11: Trạng thái lần chạy, cấu hình, và đọc audits (ops)

**Files:**
- Create: `ops/cycle_state.py`, `ops/audit_facts.py`
- Test: `tests/test_ops_cycle_state.py`, `tests/test_ops_audit_facts.py`

**Interfaces:**
- Consumes: Task 1, Task 2 (chỉ thư viện chuẩn).
- Produces:
  - `Layout(root: Path, camera: str)`: frozen dataclass, có các property:
    - `training = root/"training"/camera`, `runs`, `holdout_file`, `settings_file`;
    - `segments_dir = training/"segments"/"slide"`, `proposals`, `holdout_proposals`, `negatives_dir`;
    - `frames = root/"store_frames"/camera`, `truth = root/"store_labels"/"slide"/"truth.json"`;
    - `th_segments = root/"store_labels"/"segments.json"`, `th_labels = root/"store_labels"/"yolo"`;
    - `yoloe = root/"_sam3"/"yoloe-11l-seg.pt"`, `releases = root/"releases"`;
    - `synthetic = [root/"slide_synth"/"dataset_v2", root/"slide_synth"/"dataset_v3"]`;
    - `python(venv: str) -> Path` cho `"ops" | "label" | "worker"` (`.venv-ops`, `.venv-label`, `.venv`);
    - `repo = root/"milk_demo"`, `worker_env = root/"worker.env"`, `camera_config = repo/"training"/"store_view"/"cameras"/f"{camera}.json"`.
  - `load_settings(layout: Layout) -> dict`: khối `training` của cấu hình camera, rồi đè bằng `settings.json` (nếu có).
  - `RunState`: dataclass với các trường
    - `id`, `status`, `stage`, `created_at`, `trigger`;
    - `step`, `done: list[str]`, `heartbeat_at`, `restarts`;
    - `pushed_at`, `cutoff`, `review_audits: list[str]`;
    - `labels_until`, `base_release`, `stage2_started_at`;
    - `outcome: dict | None`, `error`, `recorded_at`, `ended_at`, `fed_back_at`.
  - `STATUSES = ("created", "stage1_running", "stage1_paused", "stage1_done", "stage2_running", "stage2_paused", "done", "failed")`
  - `new_run_id(now: datetime) -> str` → `train-YYYYMMDD-HHMM`; `read_run(layout, run_id)`; `write_run(layout, state)` (ghi nguyên tử vào `runs/<id>/state.json`); `list_runs(layout) -> list[RunState]` theo id.
  - `scan_audits(table, camera_id: str) -> list[dict]`: mọi audit của camera, đọc hết các trang, kiểu dữ liệu thường (Decimal → int/float).
  - CLI `python -m ops.audit_facts export --camera C --out F`: dùng profile của biến môi trường.
  - `Facts(clean_new: int, holdout_pending: dict[str, int], review_pending: frozenset[str])`: frozen dataclass.
  - `facts(audits, look_alikes, after: str | None, holdout_days: list[str], review_audits: frozenset[str] = frozenset(), held: frozenset[str] = frozenset()) -> Facts`

- [ ] **Step 1: Viết test**
  - `test_settings_from_the_repo_then_the_local_file`
  - `test_run_state_round_trips_and_writes_atomically`
  - `test_list_runs_in_id_order`
  - `test_facts_count_clean_flavour_rows_after_the_last_cut`
  - `test_facts_report_pending_scoring_frames_on_held_out_days`
  - `test_facts_report_review_frames_not_done`
  - `test_scan_audits_reads_every_page`: dùng moto, bảng audits có khoá `store_id` + `audit_id`, 1.200 dòng.
- [ ] **Step 2: Chạy test, thấy trượt**: `& $PY -m pytest tests/test_ops_cycle_state.py tests/test_ops_audit_facts.py -q`.
- [ ] **Step 3: Viết hai module, không import numpy hay cv2.**
- [ ] **Step 4: Chạy test, thấy qua**, rồi ruff.
- [ ] **Step 5: Commit**: "Ops: run state, settings, audit facts for the slow loop".

---

### Task 12: Kết quả lần chạy đi qua cửa phần 1

**Files:**
- Create: `ops/cycle_result.py`
- Modify: `ops/runner.py` (`_do_register`, dòng 219–236)
- Test: `tests/test_ops_cycle_result.py`, `tests/test_ops_runner.py`

**Interfaces:**
- Consumes: `milk.release` (`load_release`, `DEFAULT_CRITERIA`, `RELEASE_FILE`, `read_pointer`); Task 11 (`Layout`, `RunState`).
- Produces:
  - `TRAINING_FIELDS = ("label_frames", "labellers", "training_run", "quick_numbers")`
  - `next_release_id(live_id: str, day: str, existing: set[str]) -> str`
  - `label_counts(used_audits: dict[str, str]) -> tuple[int, int]`
  - `quick_numbers(gate: dict) -> dict`
  - `write_release(releases: Path, live, release_id: str, weights: Path, run_id: str, used_audits: dict, gate: dict) -> Path`
    - tạo thư mục mới; `slide.pt` được chép vào;
    - `release.json` có `kind: "detector"`, `parent` là bản live, `env` của bản live với `MILK_SLIDE_WEIGHTS` trỏ vào `slide.pt` mới (dấu `/`), `criteria` là `DEFAULT_CRITERIA["detector"]`, `created_at`, cộng `TRAINING_FIELDS`;
    - thư mục đã có thì báo lỗi; ghi xong thì kiểm bằng `load_release`.
  - `stopped_row(run: RunState, live_id: str, now: str) -> dict`: gồm `status: "stopped"`, `kind`, `parent`, `created_at`, `training_run`, `quick_numbers`, `stopped_reason` một dòng.
  - CLI `python -m ops.cycle_result make --root R --camera C --run ID`: bước cuối của chặng 2; ghi `runs/<id>/result.json` dạng `{"release": id}`.
  - `Runner._do_register` chép các trường trong `TRAINING_FIELDS` có trong `release.json` gốc vào dòng của bản.

- [ ] **Step 1: Viết test**
  - `test_ids_follow_the_live_release`
    - `"long-store-v1-det+slide-v3"` → `"long-store-v1-det+slide-v4real-20261203"`;
    - `"…+slide-v4real-20261203"` → `"…+slide-v5real-20261217"`.
  - `test_a_taken_id_gets_a_suffix`: hậu tố `-2`.
  - `test_the_release_carries_its_weights_and_training_fields`
  - `test_a_release_folder_is_never_overwritten`
  - `test_stopped_row_says_why_with_numbers`
    - trượt cổng: lý do chứa `"flavour 74% vs live 71%, needs 81%"`;
    - dữ liệu không đạt: lý do chứa các lỗi kiểm dữ liệu;
    - lỗi: lý do bắt đầu bằng `"Training train-20261203-2200 stopped at train: "`.
  - Trong `tests/test_ops_runner.py`: `test_register_copies_the_training_fields`. Dùng bảng moto; dòng của bản có `label_frames == 60` và `labellers == 3`, như backend `_live_version_with_labels` đọc.
- [ ] **Step 2: Chạy test, thấy trượt**: `& $PY -m pytest tests/test_ops_cycle_result.py tests/test_ops_runner.py -q`.
- [ ] **Step 3: Viết module và sửa `_do_register`.** Đọc JSON gốc, vì `load_release` bỏ các khoá lạ.
- [ ] **Step 4: Chạy test, thấy qua**, rồi ruff.
- [ ] **Step 5: Commit**: "Slow loop results: a release through the part 1 door, or a stopped row with numbers".

---

### Task 13: Tiến trình chu kỳ

**Files:**
- Create: `ops/cycle.py`
- Test: `tests/test_ops_cycle.py`

**Interfaces:**
- Consumes: Task 11 (`Layout`, `RunState`, `read_run`, `write_run`, `load_settings`), và các CLI của Task 3–10, 12.
- Produces:
  - `PAUSE_EXITS = {3}`, `OUTCOME_EXITS = {4: "gate_failed", 5: "data_failed"}`
  - `Step(name: str, gpu: bool, venv: str, args: Callable[[Layout, RunState, dict], list[str]])`: frozen dataclass.
  - `STAGE1: list[Step]`, `STAGE2: list[Step]` (bảng dưới).
  - `in_night(now: datetime, night: tuple[str, str]) -> bool`
  - `run_idle(argv: list[str], cwd: Path, env: dict) -> tuple[int, str]`: tiến trình con ở `IDLE_PRIORITY_CLASS` trên Windows; trả mã thoát và 20 dòng cuối của output.
  - `run_stage(layout: Layout, run_id: str, stage: int, settings: dict, call=run_idle, now=lambda: datetime.now(ICT), beat_every_s: float = 60) -> RunState`
  - `write_run_record(layout: Layout, state: RunState, commit: str) -> Path`: ghi `runs/<id>/run.json` theo spec 5.11, gom từ các file của lần chạy. Gồm:
    - id, nhóm, điều kiện bật, giờ từng bước, commit của code (`git rev-parse HEAD` của `layout.repo`);
    - các ngày và số đoạn (`segments/slide/all.json`, `days.json`), ngày bị bỏ;
    - số dòng nhãn theo loại và theo lớp (`rows2.json`);
    - `used_audits.json` theo loại audit;
    - `pushed.json` và `cutoff`;
    - `dataset/README.json`, `train/train.json`, `gate1.json`, `gate.json`;
    - kết quả.

    File nào chưa có thì bỏ qua. Hàm được gọi ở cuối mỗi lần `run_stage`, kể cả khi tạm dừng hay lỗi.
  - CLI `python -m ops.cycle --root R --camera C --run ID --stage 1|2`

**Các bước.** `$T` là `layout.training`, `$R` là thư mục lần chạy. Bước nào có cột GPU là "có" thì chỉ chạy trong đêm.

| Chặng | Bước | Môi trường | GPU | Lệnh (`python -m …`) |
|---|---|---|---|---|
| 1 | `harvest` | ops | không | `training.store_view.harvest --camera C --auto-range --out <root>/store_frames --profile milk` |
| 1 | `segments` | label | không | `training.store_view.day_segments --frames F --region <slide region> --truth T --out $T/segments/slide` |
| 1 | `audits` | ops | không | `ops.audit_facts export --camera C --out $R/audits.json` |
| 1 | `rows` | ops | không | `training.store_view.clean_labels --audits $R/audits.json --config C --group slide --out-rows $R/rows.json --out-missed $R/missed.json` |
| 1 | `gallery` | label | không | `training.store_view.slide_gallery build --truth T --segments $T/segments/slide/all.json --frames F --rows $R/rows.json --exclude-holdout --out $R/gallery.npz` |
| 1 | `propose_train` | label | có | `training.store_view.auto_label_run propose … --split train --gallery $R/gallery.npz --slide-weights <live Slide weights> --out $T/proposals/slide --until 05:45` |
| 1 | `propose_holdout` | label | có | như trên với `--split holdout --keyframes-in T --out $T/proposals/slide_holdout` |
| 1 | `negatives` | label | có | `training.store_view.slide_dataset negatives … --out-dir $T/negatives --per-night 20 --until 05:45` |
| 1 | `redecide_train` | label | không | `training.store_view.auto_label_run redecide --proposals $T/proposals/slide --gallery $R/gallery.npz --frames F --out $R/proposals` |
| 1 | `redecide_holdout` | label | không | như trên với `slide_holdout` → `$R/proposals_holdout` |
| 1 | `gate1` | label | không | `training.store_view.auto_label_run gate1 --proposals $R/proposals_holdout --truth T --segments $T/segments/slide/all.json --frames F --rows $R/rows.json --score-region <truth_region> --json-out $R/gate1.json` |
| 1 | `queue_push` | label | không | `auto_label_run queue … --cap 20 --existing-review $R/audits.json`, rồi `auto_label_review push … --rows $R/rows.json --model-version <live id>` (hai lệnh, một bước); ghi `$R/pushed.json` |
| 2 | `audits2` | ops | không | `ops.audit_facts export … --out $R/audits2.json` (ghi `labels_until`) |
| 2 | `rows2` | ops | không | `training.store_view.clean_labels --audits $R/audits2.json … --out-rows $R/rows2.json --out-missed $R/missed2.json` |
| 2 | `review_export` | label | không | `training.store_view.auto_label_review export --audits-file $R/audits2.json --out $R/review.json` |
| 2 | `labels` | label | không | `auto_label_run labels --proposals $R/proposals --rows $R/rows2.json --missed $R/missed2.json --review $R/review.json --class-order <base names> --out $R/labels …` |
| 2 | `s2_check` | label | không | `training.store_view.slide_gate s2-check --audits $R/audits2.json --holdout-days <file> --config C --group slide --min 100` |
| 2 | `dataset` | label | không | `training.store_view.slide_dataset build … --previous <previous run>/dataset/README.json --out $R/dataset` |
| 2 | `train` | worker | có | `training.store_view.slide_train --data $R/dataset/data.yaml --base <live Slide weights> --out $R/train --hours 4 --deadline 05:30 --vram-gb 16 --min-free-gb 18` |
| 2 | `gate` | worker | có | `training.store_view.slide_gate run … --new-weights $R/train/slide.pt --out $R/gate.json` |
| 2 | `result` | ops | không | `ops.cycle_result make --root R --camera C --run ID` |

**Luật của `run_stage`:**
- Bỏ qua bước đã có trong `state.done`.
- Trước một bước GPU nằm ngoài đêm, chặng chuyển sang `stageN_paused`.
- Mã thoát 3 → `stageN_paused`.
- Mã thoát 4 hay 5 → `done` với `outcome = {"result": ..., "detail": <json của bước>}`.
- Mã khác 0 → `failed`, `error = "<bước>: <output>"`.
- Hết chặng 1 → `stage1_done`, ghi `pushed_at`, `cutoff` (21:00 ngày sau, giờ ICT) và `review_audits` (từ `pushed.json`).
- Hết chặng 2 → `done` với `outcome = {"result": "passed", "release": <id>}`.
- Lúc bắt đầu chặng 2 ghi `stage2_started_at` và `base_release` (bản live lúc đó).
- Ghi nhịp sống mỗi `beat_every_s` giây trong lúc bước đang chạy.
- Biến `MILK_HOLDOUT_DAYS` được đặt cho mọi bước.

- [ ] **Step 1: Viết test**, dùng `call` giả ghi lại `argv` và trả mã thoát định sẵn, `now` giả, và `Layout` trên `tmp_path`.
  - `test_steps_already_done_are_skipped`
  - `test_a_gpu_step_waits_for_the_night`: 14:00 → chặng 1 dừng ở `propose_train`, ba bước đầu đã xong.
  - `test_exit_3_pauses_the_stage`
  - `test_exit_4_ends_the_run_with_its_numbers`
  - `test_a_crash_fails_the_run_with_the_step_and_its_output`
  - `test_stage1_sets_the_cutoff_to_21_00_the_next_day`
  - `test_heartbeat_is_written_while_a_step_runs`
  - `test_steps_get_the_held_out_days_file_in_their_environment`
  - `test_the_run_record_gathers_inputs_and_numbers`: với `gate.json`, `dataset/README.json` và `used_audits.json` giả, `run.json` có số của cổng, số box theo lớp, số audit theo loại và commit.
- [ ] **Step 2: Chạy test, thấy trượt**: `& $PY -m pytest tests/test_ops_cycle.py -q`.
- [ ] **Step 3: Viết module.** Các tham số đường dẫn lấy từ `Layout` và `settings`. Weights Slide đang live đọc từ `live.json` và `release.json` lúc chạy bước.
- [ ] **Step 4: Chạy test, thấy qua**, rồi ruff.
- [ ] **Step 5: Commit**: "Cycle process: two resumable stages, GPU only at night, pause and outcome exits".

---

### Task 14: Quyết định của milk-ops cho vòng chậm

**Files:**
- Modify: `ops/decide.py` (thêm `cycle_steps`; `next_steps` giữ nguyên)
- Test: `tests/test_ops_decide_cycle.py`

**Interfaces:**
- Consumes: Task 11 (`RunState`, `Facts`), `model_versions.request_running`.
- Produces:
  - `cycle_steps(now: datetime, state: dict, versions: dict[str, dict], runs: list[RunState], facts: Facts | None, holdout_entries: list[dict], settings: dict) -> list[tuple]`, trả nhiều nhất một bước, lấy từ:

```
("holdout_draw", start: date)      ("cycle_start", run_id, trigger)   ("cycle_launch", run_id, stage)
("cycle_restart", run_id, stage)   ("cycle_fail", run_id, reason)     ("cycle_record", run_id)
("mark_fed_back", release_id)      ("sync_training", summary: dict)
```

**Luật:**
- `settings["enabled"]` false → chỉ có `sync_training` của `{"enabled": False}`. Yêu cầu của website đang chờ → `[]`.
- **`holdout_draw`** với `start` = ngày mai, khi chưa có ngày giữ riêng nào được rút sau:
  - lần chạy gần nhất đã có `stage2_started_at`; hoặc
  - lúc vòng mới bật (file chưa có mục nào).
- **`cycle_start`** khi không có lần chạy nào chưa xong, `state.candidate` rỗng, không có bản `candidate`, và:
  - `now ≥ last_trained + 14 ngày` → `"schedule"`. `last_trained` là `created_at` của lần chạy mới nhất có `stage2_started_at`, nếu không có thì `first_trained_at`;
  - hoặc `facts.clean_new ≥ 300` → `"labels"`.
- **Luật chờ sau lỗi:** lần chạy lỗi gần nhất kết thúc chưa quá 24 giờ thì không bắt đầu. Hai lần lỗi liền thì chỉ `"schedule"` được bắt đầu.
- **`cycle_launch`** chỉ trong đêm, với:
  - chặng 1: khi `created` hoặc `stage1_paused`;
  - chặng 2: khi `stage1_done` hoặc `stage2_paused`, và đủ cả ba điều kiện:
    - (a) `facts.review_pending` rỗng, hoặc `now ≥ cutoff`;
    - (b) ngày giữ riêng mới nhất đã qua, và `holdout_pending[day] == 0` hoặc đã quá 48 giờ kể từ hết ngày đó;
    - (c) `state.candidate` rỗng và không có bản `candidate`.
- **`cycle_restart`** khi lần chạy `*_running` có nhịp sống cũ quá 10 phút và `restarts < 2`. Đã khởi động lại 2 lần thì `cycle_fail` với lý do `"stalled at <bước>"`.
- **`cycle_record`** khi lần chạy là `done` mà không `passed`, hoặc `failed`, và chưa có `recorded_at`.
- **`mark_fed_back`** khi `versions[state["live"]]` có `training_run` trùng id một lần chạy mà `fed_back_at` của lần chạy đó còn rỗng.
- **`sync_training`** khi bản tóm tắt khác `state.get("training")`. Tóm tắt gồm: `enabled`, `run`, `status`, `step`, `waiting_for`, `until`, `next_schedule`, `clean_new`, `min_clean_labels`, `last_result`.

- [ ] **Step 1: Viết test**
  - `test_nothing_happens_when_the_loop_is_off`
  - `test_the_schedule_starts_a_run_14_days_after_the_last_training`: `first_trained_at` 21/11 21:03; 05/12 21:04 → `("cycle_start", …, "schedule")`; 05/12 21:02 → không.
  - `test_300_clean_labels_start_a_run`
  - `test_no_run_starts_while_a_candidate_runs_or_waits`
  - `test_a_failed_run_waits_24_hours_and_two_failures_wait_for_the_schedule`
  - `test_stage1_is_launched_only_at_night`
  - `test_stage2_waits_for_the_review_cutoff_or_every_review_frame`
  - `test_stage2_waits_for_the_held_out_day_to_be_labelled_or_48_hours`
  - `test_a_stalled_stage_is_restarted_twice_then_failed`
  - `test_a_finished_run_that_did_not_pass_is_recorded_once`
  - `test_a_held_out_day_is_drawn_when_a_cycle_starts`
  - `test_fed_back_is_marked_once_the_trained_release_is_live`
  - `test_a_website_request_in_hand_stops_every_cycle_step`
- [ ] **Step 2: Chạy test, thấy trượt**: `& $PY -m pytest tests/test_ops_decide_cycle.py tests/test_ops_decide.py -q`. Test mới trượt, test cũ qua.
- [ ] **Step 3: Viết `cycle_steps`.** Hàm thuần, không đọc đĩa, không đọc AWS.
- [ ] **Step 4: Chạy test, thấy qua**, rồi ruff.
- [ ] **Step 5: Commit**: "Ops decide: when the slow loop starts, waits, resumes and reports (pure)".

---

### Task 15: milk-ops thực hiện các bước của vòng chậm

**Files:**
- Modify: `ops/runner.py` (`Runner.__init__`, `tick`, các `_do_*` mới, `main`)
- Test: `tests/test_ops_runner_cycle.py`

**Interfaces:**
- Consumes: Task 11–14, `training.store_view.holdout_days.draw_day`.
- Produces:
  - `Runner(root, camera_id, table, restart, night_reader=None, ..., layout: Layout | None = None, audits_reader: Callable[[], list[dict]] | None = None, corrections_table=None, launch: Callable[[list[str], Path], None] = launch_detached)`
  - `tick()`:
    - phần giữ cửa như cũ;
    - sau đó, nếu không có yêu cầu nào đang chạy, gọi `cycle_steps` và làm bước nó trả;
    - `facts` chỉ đọc lại sau `check_every_minutes`.
  - `_do_holdout_draw(start)`: `draw_day(layout.holdout_file, camera, start, span=3)`.
  - `_do_cycle_start(run_id, trigger)`: ghi một `RunState` mới với trạng thái `created`.
  - `_do_cycle_launch(run_id, stage)` và `_do_cycle_restart(run_id, stage)`:
    - đặt `stageN_running` và nhịp sống, tăng `restarts` khi khởi động lại;
    - `launch([python("ops"), "-m", "ops.cycle", "--root", root, "--camera", camera, "--run", run_id, "--stage", str(stage)], repo)`.
  - `_do_cycle_fail(run_id, reason)`.
  - `_do_cycle_record(run_id)`: `_put_new(version_id, stopped_row(...))`, rồi ghi `recorded_at`.
  - `_do_mark_fed_back(release_id)`:
    - với mỗi lần sửa trong bảng corrections có `label_audit_id` thuộc `used_audits.json` của lần chạy: `fed_back_to_model = true`, `fed_back_version = release_id` (ghi có điều kiện `attribute_exists(correction_id)`);
    - gặp `AccessDeniedException` thì ghi `runs/<id>/fed_back.json` dạng `{"error": "not permitted"}`;
    - xong thì ghi `{"marked": n}`;
    - trong cả hai trường hợp đều đặt `fed_back_at` của lần chạy, nên bước này chỉ chạy một lần.
  - `_do_sync_training(summary)`: `_set(STATE_ID, {"training": summary})`.
  - `launch_detached(argv, cwd)`: `subprocess.Popen(..., creationflags=DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP | IDLE_PRIORITY_CLASS)`; output ghi vào `runs/<id>/stage<N>.log`.
  - `main`:
    - `--audits-table`, mặc định `milk-backend-{env}-audits`;
    - `--corrections-table`, mặc định `milk-backend-{env}-corrections`;
    - `Layout(args.root, args.camera)`, vì `root` đã là `C:\Users\huyho\Datagent`.

- [ ] **Step 1: Viết test**, dùng moto với các bảng model-versions, audits (khoá `store_id`, `audit_id`) và corrections (khoá `store_id`, `correction_id`), cùng `launch` giả.
  - `test_door_requests_are_carried_out_before_any_training_step`
  - `test_a_trigger_writes_a_run_and_launches_it_at_night`
  - `test_a_run_that_failed_its_gate_leaves_a_stopped_row_with_numbers`
  - `test_fed_back_marks_the_corrections_of_used_frames`
  - `test_fed_back_without_permission_is_recorded_once`
  - `test_the_training_summary_is_copied_to_the_state_row`
  - `test_facts_are_read_at_most_every_30_minutes`
- [ ] **Step 2: Chạy test, thấy trượt**: `& $PY -m pytest tests/test_ops_runner_cycle.py tests/test_ops_runner.py -q`.
- [ ] **Step 3: Sửa `runner.py`.** Không đổi thứ tự hay hành vi của các bước giữ cửa.
- [ ] **Step 4: Chạy test, thấy qua**, rồi chạy cả `tests/test_ops_*.py` và ruff.
- [ ] **Step 5: Commit**: "milk-ops: carry out the slow loop's steps after the door's".

---

### Task 16: Chấm lại mù các frame dạy cũ

**Files:**
- Create: `training/store_view/rejudge.py`
- Test: `tests/test_rejudge.py`

**Interfaces:**
- Consumes: Task 1 `look_alikes_of`.
- Produces:
  - `needs_rejudge(audit: dict, look_alikes: frozenset[str]) -> bool`: audit TRN hoặc CMP đã xong, có ít nhất một câu `correct` không có `blind` trên box thuộc nhóm trông giống nhau.
  - `plan(audits: list[dict], look_alikes: frozenset[str]) -> list[str]`
  - `apply(table, store_id: str, audit_ids: list[str], now: str) -> tuple[list[str], list[str]]`: trả `(reopened, skipped)`.
    - `SET status = "pending", verdicts_before_blind_json = verdicts_json, rejudge_requested_at = now`;
    - chỉ ghi khi `status = "done"` và `attribute_not_exists(verdicts_before_blind_json)`.
  - CLI `python -m training.store_view.rejudge --camera CAM-S01-A --config C --profile P [--apply]`. Không có `--apply` thì chỉ in danh sách và số đếm.

- [ ] **Step 1: Viết test** (moto audits):
  - `test_only_non_blind_rights_on_look_alike_boxes_need_rejudging`
  - `test_dry_run_changes_nothing`
  - `test_apply_keeps_the_old_answers_and_reopens_the_frame`
  - `test_apply_skips_a_frame_changed_meanwhile`
- [ ] **Step 2: Chạy test, thấy trượt**: `& $PY -m pytest tests/test_rejudge.py -q`.
- [ ] **Step 3: Viết module.**
- [ ] **Step 4: Chạy test, thấy qua**, rồi ruff.
- [ ] **Step 5: Commit**: "Re-judge: reopen old teaching frames whose Slide answers followed the model's name".

---

### Task 17: Kiểm cả nhánh, tài liệu, rồi cài lên HUYHOANG khi hoang duyệt

**Files:**
- Modify: `worker/README.md`: thêm mục "Vòng chậm (phần 4)", gồm cách bật và tắt, file trạng thái, cách chạy tay một chặng.
- Ngoài repo: `C:\Users\huyho\Datagent\TRAINING.md` trên HUYHOANG (sao lưu thành `TRAINING.md.bak-<ngày>` trước khi sửa).

- [ ] **Step 1: Kiểm cả nhánh.** Chạy `& $PY -m pytest -q`, `& $PY -m ruff check .` và `& $PY -m ruff format --check .`. Kết quả mong đợi: mọi test qua (chỉ còn các test bỏ qua như trước), ruff sạch.
- [ ] **Step 2: Một người soát độc lập cả nhánh** theo cách thực hiện hoang chọn. Sửa mọi lỗi quan trọng, mỗi lỗi có test trượt trước.
- [ ] **Step 3: Viết `worker/README.md`.** Commit: "Docs: the slow loop on the counting machine".
- [ ] **Step 4: Hỏi hoang OK để cài lên HUYHOANG,** kèm danh sách thay đổi trên máy đó. Chỉ làm tiếp khi hoang nói OK.
- [ ] **Step 5: Đưa code lên bản clone.**
  - Trên HUYHOANG, xem `git -C C:\Users\huyho\Datagent\milk_demo rev-parse HEAD`.
  - Trên laptop, tạo bundle từ commit đó tới `feat/ops-loop-part4`, rồi `scp` vào `Datagent\_incoming\`.
  - Fast-forward bản clone, và giữ nhánh `backup/pre-part4-<ngày>` trỏ vào commit cũ.
  - Lát 1 không đổi `server/` hay `backend/`, nên worker không phải khởi động lại. Kiểm bằng `git diff --stat <cũ>..<mới> -- server backend`; phải không có gì.
- [ ] **Step 6: Chuẩn bị môi trường.**
  - Chạy `C:\Users\huyho\Datagent\.venv-label\Scripts\python.exe -m pip install boto3`, rồi kiểm `-c "import boto3, cv2, ultralytics"`.
  - Chép `dataset_v2` và `dataset_v3` từ máy Long (`/storage/datagent_archive/slide_pilot/`) qua laptop vào `C:\Users\huyho\Datagent\slide_synth\`. Kiểm mỗi bộ có 5.605 ảnh train và 323 ảnh val. Bản tạm trên laptop nằm ngoài OneDrive và được xoá sau khi chép.
  - Ghi `C:\Users\huyho\Datagent\training\CAM-S01-A\settings.json` dạng `{"enabled": true}`.
  - Sao lưu `C:\Users\huyho\Datagent\TRAINING.md` thành `TRAINING.md.bak-<ngày>`, rồi thêm mục vòng chậm, gồm:
    - vòng chậm làm gì và các file trạng thái của nó;
    - cách tắt: `settings.json` có `{"enabled": false}`, rồi khởi động lại `milk-ops`;
    - cách chạy tay một chặng: `python -m ops.cycle --root … --camera CAM-S01-A --run <id> --stage 1|2`.
- [ ] **Step 7: Chấm lại mù.**
  - Chạy thử `python -m training.store_view.rejudge --camera CAM-S01-A --config … --profile milk`, rồi gửi hoang danh sách và số frame.
  - Khi hoang OK thì chạy với `--apply`, và báo lại số frame đã mở lại và số frame bị bỏ qua.
- [ ] **Step 8: Khởi động lại `milk-ops`** vào lúc 40–100 giây trong chu kỳ 300 giây.
  - Kiểm trong `logs\ops-<ngày>.log`: có bước `holdout_draw` và bước `sync_training`.
  - `training\CAM-S01-A\holdout_days.json` có một ngày trong 3 ngày tới.
  - `#state.training` có bản tóm tắt.
  - `live.json` và `started_at` của `worker-status.json` không đổi.
- [ ] **Step 9: Theo dõi lần chạy đầu.** Ghi từng mục vào sổ (`.superpowers/sdd/2026-11-29-operations-loop-part4-slice1/progress.md`):
  - điều kiện bật lúc nào;
  - đêm chặng 1: số frame review trên trang Model (≤ 20), số của cổng 1;
  - đêm chặng 2: kết quả (thư mục release và dòng của nó, hoặc dòng "Stopped" có số).
- [ ] **Step 10: Đóng lát 1.**
  - Báo hoang mọi dòng `Ruling:` và `minor (deferred)` của sổ.
  - Cập nhật memory.
  - Chạy superpowers:finishing-a-development-branch.
