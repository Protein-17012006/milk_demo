# Vòng chậm tự chấm, không agent — kế hoạch làm

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Ở trạng thái chạy đều, một chu kỳ train của vòng chậm đi từ đầu tới lúc trang Model cho phép Put live mà không gọi agent và không bắt buộc ai gán nhãn. Khi tiệm đổi khác, vòng tự dừng và ghi số. Hàng chờ gán nhãn không phình mãi.

**Architecture:**
- **Code thuần, có test:**
  - `slide_gallery.py`: các định nghĩa dùng chung của spec 5.3 (độ gần, ngưỡng "xa", "gọi được"). Ngưỡng được tính lúc dựng kho ảnh và lưu cùng nó.
  - `label_free.py` (chỉ thư viện chuẩn): bốn con số và bốn luật của 5.6. Cổng (5.6) và bản chạy song song (5.7) dùng chung.
  - `ops/close_frames.py` (thư viện chuẩn, boto3 khi mở bảng): chọn khung chờ quá hạn (5.8), đóng từng khung bằng một lệnh ghi có điều kiện.
- **Thay đổi trong vòng có sẵn:**
  - `auto_label.decide`: lon xa thành `review` với lý do `far`;
  - `auto_label_review.cap_queue`: đoạn có lon xa đứng trước; `review_cap` 5;
  - `auto_label_labels.frame_labels`: lon `ghost` được che xám, không đè box có nhãn (công tắc `mask_ghosts`);
  - `slide_gate run`: khối `label_free` trên ngày giữ riêng mới nhất; lỗi của khối cộng vào lỗi của cổng;
  - milk-ops (`ops/decide.py`, `ops/runner.py`): so không cần nhãn cho bản song song do vòng tạo; ghi lại tiêu chí khi đạt, dừng bản khi không đạt; mỗi ngày đóng khung chờ quá hạn.
- **Việc vận hành** (đo trước khi bật, chạy thử việc đóng khung, cài lên HUYHOANG) do controller làm ở task 12–14. Lần ghi live nào cũng cần hoang OK.

**Tech Stack:**
- Python 3.12, pytest, moto, boto3, numpy, OpenCV.
- milk-ops chạy trong `.venv-ops` (chỉ có boto3). Phần cần numpy/cv2 của 5.7 chạy thành tiến trình con trong `.venv-label`.

**Spec:** `docs/superpowers/specs/2026-12-02-self-labelling-loop-design.md` (bản 2, hoang duyệt 02/12, commit c3c08f7). Spec P4: `docs/superpowers/specs/2026-11-29-operations-loop-part4-slow-loop-design.md`.

## Đối chiếu code với các quyết định đã chốt

Không quyết định nào bị code làm cho không làm được. Có bốn điểm code buộc phải nói rõ:

1. **5.7 "milk-ops tính trên CPU".** `.venv-ops` không có numpy hay cv2 (`ops/cycle_state.py:3`, `ops/cycle.py:17-18`), nên không đọc được ảnh hay kho ảnh. Cách làm: milk-ops đọc captures, chạy phần tính thành tiến trình con trong `.venv-label`, chờ nó xong rồi đọc file kết quả (Task 10).
2. **Box của bản song song và frame đã gom đều có.**
   - `ingest_candidate` ghi `candidate_version` và `candidate_detections_json` lên dòng capture, cạnh `detections_json` của bản live (`backend/ingest/handler.py:327-334`).
   - harvest lấy frame của mọi capture có `image_key` (`training/store_view/harvest.py:150-152`), task `milk-harvest` chạy hằng ngày.
   - Nhưng manifest không giữ box của bản song song (`harvest.py:46-48`), nên milk-ops đọc chúng từ bảng captures. Bảng này chỉ giữ dòng 7 ngày (`handler.py:56`). Vì vậy phép so chạy ngay khi harvest đã phủ hết khoảng song song (Task 9).
3. **"Tiêu chí toàn số 0".** Chỉ ba ngưỡng đếm về 0: `min_days`, `min_frames`, `min_diff_boxes`. `alpha` và `max_sku_drop` giữ nguyên, vì:
   - `alpha` 0 thì không bao giờ ra `worse` theo kiểm định;
   - `max_sku_drop` 0 thì lệch một lon cũng thành `worse` (`backend/compare.py:245-256`).

   Giữ hai số đó thì "kết luận theo câu trả lời của người vẫn được tính như hiện nay" (spec 5.7). Không khung nào được chấm thì vẫn ra `no_difference`.
4. **"Ngày giữ riêng mới nhất" ở 5.6.** milk-ops rút ngày giữ riêng của chu kỳ sau ngay khi chặng 2 bắt đầu (`ops/decide.py:273-281`, `440-441`). Lúc cổng chạy, ngày mới nhất trong file là một ngày tương lai, chưa có frame. Kiểm không cần nhãn vì vậy dùng ngày mới nhất được rút trước `stage2_started_at` của lượt, giống `_holdout_wait` (`decide.py:284-293`). Ở 5.8, "mới nhất" là ngày mới nhất trong file, đúng như spec 5.5 nói ("giữ cho tới khi ngày giữ riêng kế được rút").

## Quyết khi viết kế hoạch (những chỗ spec mục 7 để người làm quyết)

Chi tiết nằm ở task được nêu.

- **Lý do mới** là `far`; lon xa thành `review` `far`, trừ khi nó là `too_short`, `ghost` hay `gallery_none` (Task 2).
- **Ngưỡng xa** lưu trong file kho ảnh. Kho ảnh không đủ dữ liệu để có ngưỡng thì `slide_gallery check` thoát mã 5, vì không có ngưỡng thì luật 5.3 không chặn được gì (Task 1).
- **5.6** đo 120 frame ban ngày, trải đều. Ngày không đo được ra dòng lỗi của luật 1, mã thoát 4 như mọi lỗi của cổng (Task 6, 7).
- **Ba công tắc** mặc định tắt trong repo: `mask_ghosts`, `label_free.enabled`, `close_stale.enabled`. Chúng được bật trong `settings.json` trên HUYHOANG sau khi đo (Task 12, 13) và có hoang OK (Task 14).
- **Bản do vòng tạo** mang cờ `label_free_check` trong `release.json` (Task 8).
  - Chỉ bản có cờ mới được so không cần nhãn, và bị từ chối Put live khi chưa đạt (Task 9). Bản làm tay và bản 5 vị (do code cũ làm) không có cờ.
  - Người chấm không thể có kết luận trước phép so, vì tiêu chí ban đầu đòi khung đã chấm của 3 ngày. Lệnh từ chối chỉ có tác dụng trong vài giờ giữa hai việc.
- **Đóng khung** ghi `skipped` như khi một người bấm Skip (`skip_reason` `other`), cộng `closed_by` = `milk-ops`, `closed_at`, `close_reason`; không ghi `labeled_by`. Chạy mỗi ngày từ 12:00 ICT. Khung REV không biết lượt nào đẩy thì không bao giờ bị đóng (Task 11).

## Global Constraints

**Giá trị của spec**
- `review_cap` 5. Hàng chờ review: đoạn có lon lạ trước, nhiều lon lạ hơn đứng trên; sau đó theo số lon chưa quyết, như hiện nay.
- **Định nghĩa 5.3:**
  - đặc trưng màu là `slide_gallery.colour`; độ giống là tích vô hướng;
  - 10 lon gần nhất (`K`), kể cả ảnh mang nhãn "none"; độ gần là trung bình độ giống với 10 ảnh đó;
  - ngưỡng xa là phân vị 5% của độ gần, tính cho từng ảnh cắt mang nhãn vị so với các ảnh của ngày khác;
  - lạ = độ gần dưới ngưỡng; gọi được = `read` nêu một vị với `share` ≥ 0,8;
  - trong luật chấp nhận, xét trên `Track.colour` (màu trung bình của lon trên đoạn).
- **Luật 5.6 và 5.7** (ngưỡng khởi đầu, là cài đặt): ít nhất 100 box gọi được ở bản live; "đọc được" của live ≥ 70%; "lạ" của live ≤ 10%; "cùng vị" của bản mới ≥ live − 2 điểm.
- Bản song song chạy ít nhất 3 ngày.
- **5.8:** khung AUD, TRN, CMP được chụp hơn 3 ngày trước (ngày theo ICT); khung REV quá 3 ngày từ giờ chốt; người đóng là `milk-ops`.

**Những điều không bao giờ làm**
- Gọi agent hay API của một mô hình ở bất kỳ bước nào.
- Sửa hay deploy backend, website.
- Cho nhãn máy vào kho ảnh màu. Đổi luật cổng 1, cổng C. Đổi TH.
- Ghi live mà chưa chạy thử, chưa có hoang OK, hoặc không có điều kiện.
- Khởi động lại worker. Lưu shelf plan.
- Cài lên HUYHOANG khi còn lượt chưa kết thúc.

**Code**
- Module mà milk-ops hay tiến trình chặng import (`ops/*.py`, `training/store_view/label_free.py`, `holdout_days.py`) chỉ dùng thư viện chuẩn; boto3 chỉ import khi mở bảng. `test_the_stage_process_imports_neither_numpy_nor_cv2` phải còn qua.
- Test AWS chỉ dùng moto, không bao giờ chạm bảng thật.

**AWS**
- Bảng `milk-backend-development-audits`, `-model-versions`, `-captures`; vùng `ap-southeast-1`.
- Profile `default` trên laptop, `milk` trên HUYHOANG.

**HUYHOANG**
- `ssh -F /dev/null -i ~/.ssh/id_ed25519 huyho@100.127.91.122` (Git Bash; shell bên kia là cmd). Gốc `C:\Users\huyho\Datagent`.
- Không cài gói mới. Việc GPU chỉ chạy 22:00–06:00. Phép so 5.7 chỉ dùng CPU.

**Test và lint**
- Chạy từ gốc worktree bằng `PY = C:\Users\huyho\AppData\Local\Temp\claude\cf23e0181d28b9db\d784bd5c-f3c9-452f-a00b-c9c0fe504e3e\scratchpad\venv\Scripts\python.exe` (có pytest, moto, ruff, cv2). Thư mục đó mất thì tạo venv Python 3.12 mới và cài `requirements-dev.txt`.
- Lệnh: `& $PY -m pytest -q`, `& $PY -m ruff check .`, `& $PY -m ruff format --check .`. `pytest.ini` đã đặt `pythonpath = server .`; ruff dòng 120.

**Git**
- Nhánh `feat/self-labelling`, worktree `C:\Users\huyho\milk_wt\self-label`. Không push.
- Commit bằng `git -c user.name="Nguyen Huy Hoang" -c user.email="193206418+Protein-17012006@users.noreply.github.com" commit`.
- Message là một câu nói cái gì đổi, cuối có dòng `Co-Authored-By: Claude Fable 5.2 <noreply@anthropic.com>`.

**Sổ ghi:** `.superpowers/sdd/2026-12-02-self-labelling/progress.md` trong worktree.

## Review Focus

1. **Kho ảnh quá nhỏ, hoặc chỉ có một ngày,** nên không tính được ngưỡng xa. Kho ảnh khi đó không có ngưỡng, `check` thoát mã 5 kèm số, và không lon nào bị gọi là xa một cách ngầm. → Task 1 `test_far_threshold_is_none_for_a_gallery_of_one_day`, `test_check_exits_5_without_a_far_threshold`.
2. **Ngày giữ riêng có tủ ra khỏi khung cả ngày,** hoặc không có frame trên đĩa. Cổng dừng với "cannot measure <ngày>", không qua vì không có gì để đo. → Task 7 `test_a_held_out_day_without_daytime_frames_cannot_be_measured`.
3. **Khung người đang chấm dở,** hay vừa được lưu sau khi milk-ops đọc. Không bao giờ bị đóng. → Task 11 `test_a_frame_answered_after_it_was_read_is_left_alone`, `test_a_frame_with_any_mark_is_never_closed`.
4. **Bản song song mà harvest chưa có frame của khoảng đó.** Không so, không dừng; yêu cầu Put live được trả lời "chưa". → Task 9 `test_the_comparison_waits_for_the_harvest_to_cover_the_window`, `test_put_live_waits_for_the_label_free_pass`.
5. **Bản mà tiêu chí đã được ghi lại** (milk-ops khởi động lại giữa chừng, hay bước chạy hai lần). Lần sau không đổi gì, tiêu chí ban đầu giữ đúng bản gốc. → Task 10 `test_a_second_pass_keeps_the_criteria_first_kept`.

## Không cần code

- **5.2 bộ đề cố định:** S2 của cổng C vốn cộng dồn mọi ngày giữ riêng đã chấm (`slide_gate.s2_audits`).
- **5.5 làm mới bộ đề:** dùng S2 như trên; khung của ngày giữ riêng mới nhất được giữ nhờ luật 2 của 5.8 (Task 11).
- **5.9:** script của lượt 02/12 ở ngoài repo, không bước nào gọi chúng.
- **5.10:** dòng "Stopped" của lượt (5.6) và `stopped_reason` của bản (5.7) đi theo đường có sẵn.

## Thứ tự làm

- 1 → 2 → 3 → 4: vòng gán nhãn. 2, 3, 4 cùng sửa `auto_label_run.py` và `tests/test_auto_label_run.py`, nên làm lần lượt.
- 5 → 6 → 7 → 8: kiểm không cần nhãn ở cổng; Task 8 nối công tắc vào `ops/cycle.py`.
- 9 → 10: bản chạy song song. Sau đó 11 (đóng khung); 10 và 11 cùng sửa `ops/runner.py`.
- `cameras/CAM-S01-A.json` được sửa ở 3, 8, 11.
- 12 sau 4 và 6; 13 sau 11; 14 sau tất cả, và sau khi lượt 5 vị kết thúc hẳn.

---

### Task 1: Kho ảnh — độ gần, ngưỡng xa, "gọi được"

**Files:**
- Modify: `training/store_view/slide_gallery.py`
- Test: `tests/test_slide_gallery.py`. Sửa `_saved_bbq_gallery` cho kho ảnh lưu có `far_threshold=0.5`, để các test `check` cũ vẫn qua.

**Interfaces:**
- Produces:
  - `NAMED_SHARE = 0.8`, `FAR_PERCENTILE = 5`, `MIN_FAR_CROPS = 100`.
  - `crop_day(source: str) -> str`: ngày ICT `YYYY-MM-DD` của capture id trong `sources` (dùng `holdout_days.capture_time`); `""` khi không đọc được.
  - `nearness(gallery: Gallery, feature: np.ndarray, k: int = K) -> float`: trung bình độ giống với `k` ảnh gần nhất, kể cả "none" (ít hơn `k` ảnh thì lấy hết; kho rỗng thì 0.0).
  - `far_threshold(features: np.ndarray, labels: np.ndarray, sources: np.ndarray, k: int = K) -> float | None`.
  - `is_far(gallery: Gallery, feature: np.ndarray | None) -> bool`: False khi `feature` None hay kho ảnh không có ngưỡng.
  - `named(vote: GalleryVote) -> str | None`: `vote.sku` khi có vị và `vote.share >= NAMED_SHARE`.
  - `Gallery.far_threshold: float | None = None` là trường cuối cùng. `save` ghi nó (NaN khi None); `load` đọc nó, file cũ không có thì None.
  - `Gallery.without_day(day: str) -> Gallery`: bỏ ảnh cắt của ngày đó, giữ nguyên ngưỡng.
  - `build(...)` ghi `far_threshold` của chính kho ảnh nó dựng.
  - CLI `build` in ngưỡng. `check` thoát 5 khi kho ảnh không có ngưỡng, in `gallery has no far threshold: N flavour crops with 10 crops of other days (needs 100)`.

- [ ] **Step 1: Viết test hỏng**

```python
def cap(day, n):
    return f"CAP-S01-{day}-120000-{n}"

def test_crop_day_reads_the_capture_id():
    assert crop_day("CAP-S01-20261124-120000-2") == "2026-11-24" and crop_day("S") == ""

def test_nearness_is_the_mean_similarity_of_the_ten_nearest_crops_none_included():
    g = gallery([(np.stack([axis(0)] * 5), "none"), (np.stack([axis(50)] * 25), "cheese145")])
    assert nearness(g, axis(0)) == pytest.approx(0.5)  # 5 crops at 1.0, 5 at 0.0
    assert nearness(g, axis(50)) == pytest.approx(1.0)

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
    g.far_threshold = 0.9
    assert is_far(g, axis(70)) and not is_far(g, axis(0)) and not is_far(g, None)

def test_save_and_load_keep_the_far_threshold(tmp_path):
    # far_threshold 0.71 comes back; a file saved without the key loads with far_threshold None

def test_build_stores_its_far_threshold(tmp_path):
    # setup of test_build_names_each_can_once; g = build(...)
    assert g.far_threshold == far_threshold(g.features, g.labels, g.sources)

def test_without_day_leaves_out_that_days_crops():
    # crops of 2026-11-24 and 2026-11-26; without_day("2026-11-24") keeps only the 26/11 ones and the threshold

def test_check_exits_5_without_a_far_threshold(tmp_path, capsys):
    # a saved gallery with far_threshold None; main(["check", "--gallery", p]) -> SystemExit 5
    assert "no far threshold" in capsys.readouterr().out
```

- [ ] **Step 2:** `& $PY -m pytest -q tests/test_slide_gallery.py` → FAIL (ImportError).
- [ ] **Step 3: Viết code** theo các interface trên.
  - `far_threshold`: tính theo khối 1.000 hàng, kiểu float32. Gán −∞ cho cặp cùng ngày (và cho chính nó). Chỉ giữ ảnh mang nhãn khác "none" có đủ `k` giá trị hữu hạn. Ít hơn `MIN_FAR_CROPS` ảnh như vậy thì None.
  - `build` gọi `far_threshold` sau khi xếp xong mảng.
- [ ] **Step 4:** cùng lệnh → PASS; `ruff check` và `ruff format --check` sạch.
- [ ] **Step 5:** Commit "Gallery: nearness, the far threshold stored with the gallery, and named reads (spec 5.3)".

### Task 2: Lon xa không được tự nhận

**Files:**
- Modify: `training/store_view/auto_label.py:89-121` (`decide`); `training/store_view/auto_label_run.py:104-135` (`run_segment`) và `249-272` (`redecide`).
- Test: `tests/test_auto_label.py`, `tests/test_auto_label_run.py`.

**Interfaces:**
- Consumes: `is_far(gallery, feature)` (Task 1).
- Produces:
  - `FAR = "far"`;
  - `decide(track: Track, frames: list[str], gallery_counts: dict[str, int], far: bool = False) -> Decision`. Thứ tự: `too_short`, `ghost`, `gallery_none` như cũ; sau đó, nếu `far`, trả `Decision("review", None, FAR)`; còn lại như cũ;
  - `run_segment` và `redecide` truyền `far=is_far(gallery, t.colour)`.

- [ ] **Step 1: Viết test hỏng**

```python
FAR_CASES = [
    ("would accept", (10, 10, 10, ["cheese145"] * 10, ["cheese145"] * 10), ("review", None, "far")),
    ("disagree", (10, 10, 10, ["original145"] * 10, ["cheese145"] * 10), ("review", None, "far")),
    ("ghost", (10, 2, 2, ["cheese145"] * 2, ["cheese145"] * 2), ("drop", None, "ghost")),
    ("gallery says none", (10, 0, 8, (), [None] * 8, 6), ("drop", None, "gallery_none")),
    ("too short", (3, 3, 3, ["cheese145"] * 3, ["cheese145"] * 3), ("too_short", None, "too_short")),
]


@pytest.mark.parametrize("name,args,want", FAR_CASES, ids=[c[0] for c in FAR_CASES])
def test_a_far_can_is_reviewed_unless_it_is_dropped(name, args, want):
    t, frames = track(*args)
    assert decide(t, frames, COUNTS, far=True) == Decision(*want)
```

Trong `tests/test_auto_label_run.py`:

```python
def test_a_can_far_from_every_known_flavour_is_reviewed_not_accepted():
    frames = [f"F{i}" for i in range(6)]
    far_off = dataclasses.replace(gallery(), far_threshold=1.01)  # every nearness is below 1.01
    tracks, decisions, _ = run_segment("s1", frames, lambda cid: scene(), FakeSources(), far_off)
    can1 = next(t for t in tracks if t.box == CAN1)
    assert decisions[can1.id] == Decision("review", None, "far")
    after = redecide([proposal_of(frames, gallery())], lambda cid: scene(), far_off)[0]
    assert after["decisions"][can1.id] == Decision("review", None, "far")
```

- [ ] **Step 2:** `& $PY -m pytest -q tests/test_auto_label.py tests/test_auto_label_run.py` → FAIL.
- [ ] **Step 3:** Viết `decide(..., far=False)` và sửa hai chỗ gọi. Các `CASES` cũ (không truyền `far`) không đổi.
- [ ] **Step 4:** cùng lệnh, rồi `& $PY -m pytest -q tests/test_auto_label_gate.py` → PASS; ruff sạch.
- [ ] **Step 5:** Commit "Auto-label: a can far from every known flavour goes to review, never accepted (spec 5.3)".

### Task 3: Hàng chờ review — lon xa trước, tối đa 5 khung

**Files:**
- Modify: `training/store_view/auto_label_review.py:41` (`REVIEW_CAP`) và `93-99` (`cap_queue`); lệnh `queue` trong `training/store_view/auto_label_run.py:592-613`; `training/store_view/cameras/CAM-S01-A.json` (`review_cap` 20 → 5).
- Test: `tests/test_auto_label_review.py`, `tests/test_auto_label_run.py`.

**Interfaces:**
- Consumes: `FAR` (Task 2).
- Produces:
  - `REVIEW_CAP = 5`.
  - `far_counts(proposals: list[dict], new_frames: dict[str, list[str]]) -> dict[str, int]`: số lon của mỗi đoạn trong `new_frames` mà quyết định gốc của máy (`p["decisions"]`) có lý do `FAR`. Đếm từ quyết định gốc, vì `queue` có thể đổi lý do thành `reuse_conflict`.
  - `cap_queue(new_frames, limit, skip=frozenset(), far: dict[str, int] | None = None)`: xếp theo `(-far.get(seg, 0), -len(new_frames[seg]), seg)`.
  - Lệnh `queue` truyền `far=far_counts(props, r.new_frames)`; dòng JSON nó in có thêm `"far"` (số lon xa trong các đoạn được giữ).

- [ ] **Step 1: Viết test hỏng**

```python
def test_segments_with_far_cans_are_asked_first():
    new = {"seg-a": ["t1", "t2", "t3", "t4"], "seg-b": ["t1"], "seg-c": ["t1", "t2"]}
    assert set(cap_queue(new, 2, far={"seg-b": 1, "seg-c": 2})) == {"seg-c", "seg-b"}
    assert set(cap_queue(new, 2)) == {"seg-a", "seg-c"}  # without far cans: as before


def test_far_counts_come_from_the_machines_own_decisions():
    p = {
        "segment": "seg-1",
        "decisions": {"seg-1-t0": Decision("review", None, "far"), "seg-1-t1": Decision("review", None, "disagree")},
    }
    assert far_counts([p], {"seg-1": ["seg-1-t0", "seg-1-t1"]}) == {"seg-1": 1}


def test_camera_config_asks_for_five_review_frames():
    cfg = json.loads(Path("training/store_view/cameras/CAM-S01-A.json").read_text(encoding="utf-8"))
    assert cfg["training"]["review_cap"] == 5 and REVIEW_CAP == 5
```

Trong `tests/test_auto_label_run.py`:

```python
def test_queue_command_keeps_the_segment_with_a_far_can(tmp_path):
    # two segments of one review can each (write_proposal); seg-2's reason is "far", seg-1's "disagree"
    assert run_queue(tmp_path, props, frames, "--cap", "1") == {"seg-2": ["seg-2-t0"]}
```

- [ ] **Step 2:** `& $PY -m pytest -q tests/test_auto_label_review.py tests/test_auto_label_run.py` → FAIL.
- [ ] **Step 3:** Viết `far_counts`, sửa `cap_queue`, lệnh `queue`, `REVIEW_CAP` và cấu hình.
- [ ] **Step 4:** cùng lệnh → PASS (test cap cũ qua mà không phải sửa); ruff sạch.
- [ ] **Step 5:** Commit "Review queue: segments with far cans first, five review frames a run (spec 5.5)".

### Task 4: Lon ghost được che xám, không đè box có nhãn; số đo trước khi bật

**Files:**
- Modify:
  - `training/store_view/auto_label_labels.py` (`frame_labels:51-82`, `write_segment:145-191`, thêm hàm);
  - `training/store_view/auto_label_run.py` (`_labels:425-478` tách phần chung; cờ `--mask-ghosts`; lệnh mới `mask-report`).
- Test: `tests/test_auto_label_labels.py`, `tests/test_auto_label_run.py`.

**Interfaces:**
- Produces:
  - `cut_out(area: tuple[int, int, int, int], holes: list[tuple[int, int, int, int]]) -> list[tuple[int, int, int, int]]`: các hình chữ nhật (x, y, w, h) rời nhau, phủ đúng phần của `area` nằm ngoài mọi `hole`.
  - `frame_labels(..., judged=(), mask_ghosts: bool = False)`.
    - Khi bật: mỗi lon `drop`/`ghost` được che ở box của nó trên frame này nếu máy thấy nó ở đây, còn không thì ở box trung vị.
    - Phần che được cắt bằng `cut_out` quanh mọi box có dòng YOLO trên frame này.
    - `gallery_none` và `human_not_product` vẫn không che. `covering_boxes` không đổi.
  - `write_segment(..., judged=(), mask_ghosts: bool = False)` truyền cờ xuống.
  - `grey_share(masks: list[tuple[int, int, int, int]], region: tuple[int, int, int, int]) -> float`: phần diện tích `region` (x0, y0, x1, y1, như cấu hình camera) bị hợp các vùng che phủ lên.
  - `mask_report(capture_ids: list[str], tracks, decisions, class_order: list[str], missed: list[list[float]], region: tuple[int, int, int, int], judged=()) -> dict` trả về:
    - `"ghosts"`: số lon ghost;
    - `"before"`, `"after"`: `grey_share` từng frame, khi tắt và khi bật;
    - `"overlaps"`: số cặp (frame, lon ghost) mà vùng của lon ghost chạm một box có nhãn.
  - `auto_label_run`:
    - `_segment_inputs(args)` là phần chung tách từ `_labels`: đọc review, reuse, `people_over_machine`, điểm sót, box người đã chấm. Nó cho ra từng `(segment, proposal, decisions, missed, judged_rows)`, và `_labels` giữ nguyên hành vi.
    - `labels --mask-ghosts`.
    - `mask-report`: cùng đối số với `labels` nhưng thay `--out` bằng `--region x0,y0,x1,y1 --json-out F`. Chỉ đo các đoạn `train` không `too_short`.
    - JSON của `mask-report`: `{"segments": [{"segment", "ghosts", "median_before", "median_after", "overlaps"}], "frames", "median_before", "median_after", "overlaps", "stop"}`, với `stop` = `median_after > 1/3`.
    - Lệnh in một dòng `median frame: X% of the Slide region grey before, Y% after (stop above 33%)` và luôn thoát 0.

- [ ] **Step 1: Viết test hỏng**

```python
def test_cut_out_keeps_the_area_outside_every_hole():
    area = (0, 0, 10, 10)
    assert cut_out(area, []) == [area] and cut_out(area, [(0, 0, 10, 10)]) == []
    grid = np.zeros((10, 10), bool)
    for x, y, w, h in cut_out(area, [(4, 4, 2, 2), (8, 0, 5, 5)]):
        assert not grid[y : y + h, x : x + w].any()  # pieces do not overlap
        grid[y : y + h, x : x + w] = True
    want = np.ones((10, 10), bool)
    want[4:6, 4:6] = want[0:5, 8:10] = False
    assert (grid == want).all()


def test_a_ghost_is_grey_where_it_was_seen_else_at_its_median_box():
    ghost = can("s-t2", ["C1"], box=(1300, 300, 60, 150), median=(1290, 300, 60, 150))
    d = {"s-t2": Decision("drop", None, "ghost")}
    assert frame_labels("C1", [ghost], d, CLASSES, [], mask_ghosts=True) == ([], [(1300, 300, 60, 150)])
    assert frame_labels("C2", [ghost], d, CLASSES, [], mask_ghosts=True) == ([], [(1290, 300, 60, 150)])
    assert frame_labels("C1", [ghost], d, CLASSES, []) == ([], [])  # switched off: as before


def test_a_ghost_never_greys_a_labelled_box_of_the_same_frame():
    kept, ghost = can("s-t0", ["C1"], box=(1000, 300, 70, 160)), can("s-t1", ["C1"], box=(1040, 300, 70, 160))
    d = {"s-t0": Decision("accept", "cheese145", "agree"), "s-t1": Decision("drop", None, "ghost")}
    lines, masks = frame_labels("C1", [kept, ghost], d, CLASSES, [], mask_ghosts=True)
    assert len(lines) == 1 and masks == [(1070, 300, 40, 160)]


@pytest.mark.parametrize("reason", ["gallery_none", "human_not_product"])
def test_other_drops_stay_background(reason):
    t = can("s-t0", ["C1"])
    assert frame_labels("C1", [t], {"s-t0": Decision("drop", None, reason)}, CLASSES, [], mask_ghosts=True) == ([], [])


def test_mask_report_measures_the_grey_share_before_and_after():
    kept = can("s-t0", ["C1"], box=(1000, 300, 70, 160))  # median (990, 300, 70, 160): masked on C2
    ghost = can("s-t1", ["C1"], box=(1100, 300, 100, 160), median=(1100, 300, 100, 160))
    d = {"s-t0": Decision("accept", "cheese145", "agree"), "s-t1": Decision("drop", None, "ghost")}
    r = mask_report(["C1", "C2"], [kept, ghost], d, CLASSES, [], (1000, 300, 1200, 460))
    assert r == {"ghosts": 1, "before": [0.0, 0.3], "after": [0.5, 0.8], "overlaps": 0}
    near_kept = can("s-t1", ["C1"], box=(1040, 300, 70, 160))
    assert mask_report(["C1"], [kept, near_kept], d, CLASSES, [], (1000, 300, 1200, 460))["overlaps"] == 1
```

Trong `tests/test_auto_label_run.py`:

```python
def test_labels_command_masks_ghosts_only_when_asked(tmp_path):
    # write_proposal(props, "seg-1", ["A1"], [(CAN1, None, ["accept", "cheese145", "agree"]),
    #                                        (CAN2, None, ["drop", None, "ghost"])])
    # with "--mask-ghosts": every channel of out/images/A1.jpg at (50, 30) is within 4 of 127; without it, not

def test_mask_report_command_says_stop_above_a_third(tmp_path):
    # one ghost covering 40% of --region on every frame -> json "stop" true and median_after 0.4
```

- [ ] **Step 2:** `& $PY -m pytest -q tests/test_auto_label_labels.py tests/test_auto_label_run.py` → FAIL.
- [ ] **Step 3: Viết code** theo các interface trên. `grey_share` vẽ các vùng lên một mảng bool cỡ `region`. Mọi test `labels` cũ phải qua mà không sửa.
- [ ] **Step 4:** cùng lệnh → PASS; ruff sạch.
- [ ] **Step 5:** Commit "Labels: a ghost can is greyed, never over a labelled box; mask-report measures it before it is turned on (spec 5.4)".

### Task 5: Bốn con số và bốn luật không cần nhãn

**Files:**
- Create: `training/store_view/label_free.py` (chỉ thư viện chuẩn)
- Test: `tests/test_label_free.py`

**Interfaces:**
- Produces:
  - `BoxRead(release: str, frame: str, sku: str, read_sku: str | None, far: bool)`: frozen dataclass.
  - `LabelFreeSettings(enabled: bool = False, frames: int = 120, min_read_boxes: int = 100, min_read_share: float = 0.70, max_far_share: float = 0.10, max_agree_drop: float = 0.02)`: frozen.
  - `settings_of(settings: dict) -> LabelFreeSettings`: khối `label_free` của cài đặt, chồng lên giá trị mặc định; khoá lạ thì ValueError.
  - `numbers(reads: list[BoxRead], frames: int) -> dict`: các khoá `frames`, `boxes`, `per_frame`, `read`, `read_share`, `agree`, `agree_share`, `far`, `far_share`.
    - `read` = số box có `read_sku`; `agree` = số box đọc được có `read_sku == sku`; `far` = số box xa.
    - Tỉ lệ không có mẫu số thì None.
  - `rules(live: dict, new: dict | None, where: str, s: LabelFreeSettings) -> list[str]`.
    - Luật 1 không đạt thì chỉ trả dòng của luật 1.
    - `new` None thì bỏ luật 4.
    - `agree_share` của bản mới là None thì tính là 0.
    - So sánh có `EPS = 1e-9`. Đúng bốn câu sau:
      1. `cannot measure {where}: the gallery names {read} Slide boxes of the live version (needs {min_read_boxes})`
      2. `shop looks different from the gallery: it names {pct} of Slide boxes on {where} (needs {pct})`
      3. `possible new product: {pct} of Slide boxes on {where} match no known flavour (limit {pct})`
      4. `new version agrees with the gallery on {pct} of Slide boxes on {where} vs live {pct} (may fall {n} points)`

      `{pct}` là `f"{100 * x:.0f}%"`.
  - `held_out_day_for(entries: list[dict], stage2_started_at: str | None) -> str | None`: ngày lớn nhất trong các dòng có `drawn_at <= stage2_started_at` (so bằng `datetime.fromisoformat`); None khi không có.
  - `harvested_until(frames_dir: Path) -> str | None`: ngày ICT của `capture_timestamp` ở dòng không rỗng cuối cùng của `manifest.jsonl`. Đọc 64 KB cuối file. Không có file thì None.

- [ ] **Step 1: Viết test hỏng**

```python
S = LabelFreeSettings()
OK = {"frames": 120, "boxes": 900, "per_frame": 7.5, "read": 760, "read_share": 0.84, "agree": 650,
      "agree_share": 0.86, "far": 40, "far_share": 0.05}

def test_numbers_of_the_reads():
    reads = [BoxRead("live", "F1", "cheese145", "cheese145", False), BoxRead("live", "F1", "original145", "cheese145", False),
             BoxRead("live", "F2", "hot160", None, True), BoxRead("live", "F2", "cheese145", None, False)]
    assert numbers(reads, 2) == {"frames": 2, "boxes": 4, "per_frame": 2.0, "read": 2, "read_share": 0.5,
                                 "agree": 1, "agree_share": 0.5, "far": 1, "far_share": 0.25}
    assert numbers([], 0)["read_share"] is None and numbers([], 0)["per_frame"] is None

def test_the_four_rules_and_their_lines():
    day = "2026-12-17"
    assert rules(OK, {**OK, "agree_share": 0.84}, day, S) == []  # exactly 2 points less: passes
    assert rules({**OK, "read": 62, "far_share": 0.5}, OK, day, S) == [
        "cannot measure 2026-12-17: the gallery names 62 Slide boxes of the live version (needs 100)"]
    assert rules({**OK, "read_share": 0.58}, OK, day, S) == [
        "shop looks different from the gallery: it names 58% of Slide boxes on 2026-12-17 (needs 70%)"]
    assert rules({**OK, "far_share": 0.14}, OK, day, S) == [
        "possible new product: 14% of Slide boxes on 2026-12-17 match no known flavour (limit 10%)"]
    assert rules(OK, {**OK, "agree_share": 0.83}, day, S) == [
        "new version agrees with the gallery on 83% of Slide boxes on 2026-12-17 vs live 86% (may fall 2 points)"]
    assert rules(OK, None, day, S) == []  # the live version alone, as measured before turning on

def test_settings_default_to_the_specs_starting_thresholds():
    assert settings_of({}) == LabelFreeSettings(False, 120, 100, 0.70, 0.10, 0.02)
    assert settings_of({"label_free": {"enabled": True, "max_far_share": 0.12}}).max_far_share == 0.12
    with pytest.raises(ValueError):
        settings_of({"label_free": {"max_far": 0.12}})

def test_the_label_free_day_is_the_newest_drawn_before_stage_2_began():
    entries = [{"day": "2026-12-03", "drawn_at": "2026-12-01T22:01:00+07:00"},
               {"day": "2026-12-17", "drawn_at": "2026-12-15T22:01:00+07:00"},
               {"day": "2026-12-31", "drawn_at": "2026-12-29T22:01:00+07:00"}]  # the next cycle's, drawn after
    assert held_out_day_for(entries, "2026-12-29T22:00:00+07:00") == "2026-12-17"
    assert held_out_day_for(entries, "2026-12-01T22:00:00+07:00") is None
    assert held_out_day_for(entries, None) is None

def test_harvested_until_reads_the_last_manifest_row(tmp_path):
    # rows ...T09:00+07:00 and "2026-12-12T23:30:00+00:00" -> "2026-12-13"; no manifest -> None
```

- [ ] **Step 2:** `& $PY -m pytest -q tests/test_label_free.py` → FAIL (ImportError).
- [ ] **Step 3:** Viết `label_free.py` theo các interface trên.
- [ ] **Step 4:** cùng lệnh → PASS; ruff sạch.
- [ ] **Step 5:** Commit "Label-free check: four numbers and four rules shared by the gate and the parallel run (spec 5.6)".

### Task 6: Đọc box bằng kho ảnh; đo theo ngày; so một bản song song

**Files:**
- Create: `training/store_view/label_free_run.py` (numpy, cv2; chạy trong `.venv-label` hay `.venv`)
- Test: `tests/test_label_free_run.py`

**Interfaces:**
- Consumes: `colour`, `crop_of`, `read`, `named`, `is_far`, `Gallery`, `crop_day` (Task 1); `BoxRead`, `LabelFreeSettings`, `numbers`, `rules`, `settings_of` (Task 5); `dataset.spread`.
- Produces:
  - `read_frame(image: np.ndarray, boxes: list[tuple[tuple, str | None]], gallery: Gallery, classes: frozenset[str], release: str, frame: str) -> list[BoxRead]`. Mỗi box có `sku` thuộc `classes` và crop đọc được (`crop_of`) cho một dòng: `read_sku = named(read(gallery, f))`, `far = is_far(gallery, f)`, với `f = colour(crop)`. Box khác thì bỏ.
  - `day_frames(rows: list[dict], day: str, n: int, on_disk: set[str]) -> list[dict]`: các dòng manifest có ngày ICT của `capture_timestamp` là `day`, `display_visible` không phải `False`, có trong `on_disk`. Xếp theo giờ, rồi `spread` còn `n` dòng.
  - `measure_days(rows: list[dict], load: Callable[[str], np.ndarray | None], gallery: Gallery, classes: frozenset[str], days: list[str], s: LabelFreeSettings) -> dict[str, dict]`.
    - Với mỗi ngày: box là `boxes` của manifest (bản live lúc chụp), kho ảnh là `gallery.without_day(day)`.
    - Trả `{day: {"frames", "live": numbers, "failures": rules(live, None, day, s)}}`.
  - `parallel_result(captures: list[dict], load, gallery: Gallery, classes: frozenset[str], candidate: str, started_at: str, days: int, s: LabelFreeSettings) -> dict`.
    - Capture được dùng khi: `candidate_version == candidate`, có `candidate_detections_json`, `display_visible` không phải `False`, `started_at <= capture_timestamp < started_at + days`, frame đọc được.
    - Mỗi ngày ICT lấy `s.frames` capture trải đều.
    - Box của live lấy từ `detections_json`, của bản song song từ `candidate_detections_json`.
    - `where` = `f"{ngày của started_at} to {ngày của started_at + days}"`.
    - Trả `{"version", "where", "frames", "live", "new", "failures", "passed"}`, với `passed` = không có lỗi.
  - CLI:
    - `python -m training.store_view.label_free_run days --frames F --gallery G --config C [--group slide] --first YYYY-MM-DD --last YYYY-MM-DD [--settings JSON] --out O`: ghi JSON, in một bảng mỗi ngày một dòng.
    - `python -m training.store_view.label_free_run parallel --captures C.json --frames F --gallery G --config C [--group slide] --candidate V --started-at T --days N [--settings JSON] --out O`: ghi kết quả qua file tạm rồi đổi tên, thoát 0 khi đã ghi.
    - `classes` là các lớp của nhóm trong cấu hình camera. Frame tìm qua `manifest.jsonl` (`path`).

- [ ] **Step 1: Viết test hỏng.** Ảnh là cảnh hai tông màu như `two_tone_scene` trong `test_auto_label_run.py`. Kho ảnh `G` gồm 30 ảnh cắt của lon CAN1, nhãn `cheese145`, nguồn trên 2 ngày, `far_threshold=0.95`. Màu của CAN2 không có trong `G` (độ giống với CAN1 dưới 0,9), nên chỉ ghim `far` của nó, không ghim vị kho ảnh gọi.

```python
def test_read_frame_reads_each_slide_box_with_the_gallery():
    reads = read_frame(two_tone_scene(), [(CAN1, "cheese145"), (CAN2, "original145"), (CAN1, "TMP-MLK-TH-00"),
                                          ((0, 0, 2, 2), "cheese145")], G, SLIDE, "live", "F1")
    assert len(reads) == 2  # the TH box and the 2-pixel box are left out
    assert reads[0] == BoxRead("live", "F1", "cheese145", "cheese145", False)
    assert (reads[1].sku, reads[1].far) == ("original145", True)

def test_day_frames_take_the_days_daytime_frames_on_disk():
    rows = [row("C1", "2026-12-01T08:00:00+07:00"), row("C2", "2026-12-01T09:00:00+07:00", visible=False),
            row("C3", "2026-12-01T10:00:00+07:00"), row("C4", "2026-12-02T09:00:00+07:00"),
            row("C5", "2026-11-30T23:30:00+00:00")]  # 06:30 on 01/12 in ICT
    assert [r["capture_id"] for r in day_frames(rows, "2026-12-01", 10, {"C1", "C2", "C3", "C4", "C5"})] == ["C5", "C1", "C3"]
    assert [r["capture_id"] for r in day_frames(rows, "2026-12-01", 10, {"C1"})] == ["C1"]

def test_parallel_result_reads_the_window_with_both_releases():
    started = "2026-12-10T22:00:00+07:00"
    # capture(...) defaults: version "v2", visible, one (CAN1, "cheese145") box for each release
    caps = [capture("C1", "2026-12-11T09:00:00+07:00"),
            capture("C2", "2026-12-12T09:00:00+07:00", live=[(CAN1, "original145")]),
            capture("C0", "2026-12-10T21:00:00+07:00"), capture("C9", "2026-12-14T09:00:00+07:00"),
            capture("C3", "2026-12-12T10:00:00+07:00", version="v1x"),
            capture("C4", "2026-12-12T11:00:00+07:00", visible=False)]
    s, load = LabelFreeSettings(min_read_boxes=1), lambda cid: two_tone_scene()
    r = parallel_result(caps, load, G, SLIDE, "v2", started, 3, s)
    assert (r["frames"], r["where"]) == (2, "2026-12-10 to 2026-12-13")
    assert (r["live"]["agree_share"], r["new"]["agree_share"], r["passed"]) == (0.5, 1.0, True)
    r = parallel_result(caps, load, dataclasses.replace(G, far_threshold=1.01), SLIDE, "v2", started, 3, s)
    assert r["failures"] == ["possible new product: 100% of Slide boxes on 2026-12-10 to 2026-12-13 "
                             "match no known flavour (limit 10%)"] and r["passed"] is False

def test_days_command_measures_each_day_with_a_gallery_without_that_day(tmp_path):
    # manifest: two daytime frames of 2026-11-24 (one cheese box each), one frame of 2026-11-25 with display_visible false;
    # the saved gallery holds only crops of 2026-11-24
    data = json.loads(out.read_text())
    assert data["2026-11-24"]["live"]["boxes"] == 2 and data["2026-11-24"]["live"]["read"] == 0  # its own day left out
    assert data["2026-11-25"]["failures"] == [
        "cannot measure 2026-11-25: the gallery names 0 Slide boxes of the live version (needs 100)"]

def test_parallel_command_writes_its_result(tmp_path):
    # captures.json + frames + gallery -> the out file has "passed" and "failures"; no .tmp file is left
```

- [ ] **Step 2:** `& $PY -m pytest -q tests/test_label_free_run.py` → FAIL (ImportError).
- [ ] **Step 3:** Viết `label_free_run.py` theo các interface trên. Đọc `detections_json` bằng `json.loads` khi nó là chuỗi; mỗi box là `(tuple(d["box"]), d.get("sku_id"))`.
- [ ] **Step 4:** cùng lệnh → PASS; ruff sạch.
- [ ] **Step 5:** Commit "Label-free check: read boxes with the gallery, measure days, compare a parallel run (spec 5.6, 5.7)".

### Task 7: Kiểm không cần nhãn trong cổng C

**Files:**
- Modify: `training/store_view/slide_gate.py` (`run:389-503`, `main:511-530`)
- Test: `tests/test_slide_gate.py`. Trong fixture `layout`, các dòng manifest của N1–N3 có thêm `"display_visible": False`; các test cũ không đổi.

**Interfaces:**
- Consumes: `read_frame`, `day_frames` (Task 6); `LabelFreeSettings`, `numbers`, `rules`, `settings_of` (Task 5); `Gallery` (Task 1).
- Produces:
  - `run` nhận thêm hai đối số tuỳ chọn: `--gallery PATH` và `--label-free JSON`. JSON có dạng `{"day": "YYYY-MM-DD" | null, ...các trường của LabelFreeSettings}`. Không có `--label-free` thì `gate.json` giữ đúng hình cũ.
  - `label_free_block(day: str | None, rows: list[dict], detect: Callable[[str], dict | None], load: Callable[[str], np.ndarray | None], gallery: Gallery | None, classes: frozenset[str], s: LabelFreeSettings) -> dict` trả `{"day", "frames", "live", "new", "failures"}`.
    - Lấy frame bằng `day_frames(rows, day, s.frames, frame trên đĩa)`.
    - Mỗi frame: `detect(cid)` (cùng bộ nhớ đệm với S1/S2, cả hai bản), `load(cid)` lấy ảnh, rồi `read_frame` cho từng bản.
    - `day` None thì lỗi là `label-free check: no held-out day to measure`; kho ảnh không có ngưỡng thì `label-free check: the gallery has no far threshold`.
  - `result["label_free"]` = khối đó; `result["failures"] += result["label_free"]["failures"]`. Dòng in thêm số của khối.

- [ ] **Step 1: Viết test hỏng.** `read_frame` được thay (monkeypatch `slide_gate.read_frame`) bằng bản giả trả `BoxRead(release, frame, sku, sku, far)` cho mọi box. `gallery.npz` là một kho ảnh nhỏ có `far_threshold=0.5`.

```python
def lf(day, **kw):
    return ["--gallery", str(GALLERY), "--label-free", json.dumps({"day": day, **kw})]


def test_the_label_free_check_reads_the_held_out_days_daytime_frames(layout, fake_reads):
    assert main(layout.argv + lf("2026-12-01", min_read_boxes=1)) == GATE_FAILED_EXIT  # night rule, as before
    block = json.loads(layout.out.read_text())["label_free"]
    assert (block["day"], block["frames"]) == ("2026-12-01", 3)  # A1, A2, A4; never N1, N2
    assert (block["live"]["boxes"], block["new"]["boxes"], block["failures"]) == (4, 6, [])


def test_label_free_failures_join_the_gate_failures(layout, fake_reads):
    fake_reads.far = True
    main(layout.argv + lf("2026-12-01", min_read_boxes=1))
    result = json.loads(layout.out.read_text())
    line = "possible new product: 100% of Slide boxes on 2026-12-01 match no known flavour (limit 10%)"
    assert line in result["failures"] and result["label_free"]["failures"] == [line]


def test_a_held_out_day_without_daytime_frames_cannot_be_measured(layout, fake_reads):
    main(layout.argv + lf("2026-11-29"))
    result = json.loads(layout.out.read_text())
    assert result["label_free"]["frames"] == 0
    assert (
        "cannot measure 2026-11-29: the gallery names 0 Slide boxes of the live version (needs 100)"
        in result["failures"]
    )


def test_without_a_held_out_day_the_label_free_check_fails(layout, fake_reads):
    main(layout.argv + lf(None))
    assert "label-free check: no held-out day to measure" in json.loads(layout.out.read_text())["failures"]
```

- [ ] **Step 2:** `& $PY -m pytest -q tests/test_slide_gate.py` → FAIL.
- [ ] **Step 3:** Viết `label_free_block` và nối vào `run`, sau phần TH và trước khi tính `failures`. Import `read_frame` ở đầu module, để test thay được.
- [ ] **Step 4:** cùng lệnh → PASS, kể cả `test_gate_json_has_the_agreed_shape`; ruff sạch.
- [ ] **Step 5:** Commit "Gate: the label-free check on the newest held-out day, its failures stop the run (spec 5.6)".

### Task 8: Nối công tắc vào vòng; bản do vòng tạo mang cờ

**Files:**
- Modify:
  - `ops/cycle.py` (`_labels:331-338`, `_gate:388-399`, `_result:402-403`);
  - `ops/cycle_result.py` (`TRAINING_FIELDS:25`, `write_release:80-121`, `make:193-211`, `main`);
  - `training/store_view/cameras/CAM-S01-A.json`.
- Test: `tests/test_ops_cycle.py`, `tests/test_ops_cycle_result.py`.

**Interfaces:**
- Consumes: `settings_of`, `held_out_day_for` (Task 5); `labels --mask-ghosts` (Task 4); `run --gallery --label-free` (Task 7).
- Produces:
  - `_labels` thêm `--mask-ghosts` khi `settings.get("mask_ghosts")`.
  - Khi `settings_of(settings).enabled`:
    - `_gate` thêm `--gallery <run>\gallery.npz --label-free <json>`, với json = `{"day": held_out_day_for(read_entries(layout.holdout_file), state.stage2_started_at), **asdict(s)}`;
    - `_result` thêm `--label-free-check`.
  - `cycle_result`:
    - `TRAINING_FIELDS = ("label_frames", "labellers", "training_run", "quick_numbers", "label_free_check")`;
    - `write_release(..., label_free_check: bool = False)`: khi True, `release.json` có `"label_free_check": true`; khi False, không có khoá đó;
    - `make(root, camera, run_id, label_free_check: bool = False)`; CLI `make ... [--label-free-check]`.
  - Khối `training` của cấu hình camera thêm: `"mask_ghosts": false`, `"label_free": {"enabled": false, "frames": 120, "min_read_boxes": 100, "min_read_share": 0.7, "max_far_share": 0.1, "max_agree_drop": 0.02}`.
  - `settings.json` trên HUYHOANG thay cả khối `label_free` khi nó có khoá này (`load_settings` chồng một tầng); khoá nào thiếu thì lấy mặc định của code.

- [ ] **Step 1: Viết test hỏng**

```python
DRAWN = [{"day": "2026-11-30", "start": "2026-11-29", "drawn_at": "2026-11-28T22:01:00+07:00"},
         {"day": "2026-12-03", "start": "2026-12-02", "drawn_at": "2026-12-01T23:05:00+07:00"}]  # after stage 2 began

def test_the_switches_reach_their_steps_only_when_on(tmp_path):
    # stage 2 run with SETTINGS: no --mask-ghosts, no --gallery/--label-free, no --label-free-check
    # with {**SETTINGS, "mask_ghosts": True, "label_free": {"enabled": True}} and layout.holdout_file = DRAWN:
    lf = json.loads(flags(steps.argv("gate"))["--label-free"])
    assert lf["day"] == "2026-11-30" and lf["min_read_boxes"] == 100
    assert flags(steps.argv("gate"))["--gallery"].endswith("gallery.npz")
    assert "--mask-ghosts" in steps.argv("labels") and "--label-free-check" in steps.argv("result")

def test_every_command_parses_with_the_switches_on(tmp_path, monkeypatch):
    # test_every_command_parses_with_its_own_cli with the settings above

def test_a_release_made_with_the_label_free_check_says_so(tmp_path):
    # write_release(..., label_free_check=True) -> release.json["label_free_check"] is True; default -> no such key
    assert "label_free_check" in TRAINING_FIELDS

def test_camera_config_has_the_new_switches_off():
    training = json.loads(Path("training/store_view/cameras/CAM-S01-A.json").read_text(encoding="utf-8"))["training"]
    assert training["mask_ghosts"] is False and training["label_free"]["enabled"] is False
```

- [ ] **Step 2:** `& $PY -m pytest -q tests/test_ops_cycle.py tests/test_ops_cycle_result.py` → FAIL.
- [ ] **Step 3:** Sửa ba hàm dựng lệnh, `cycle_result` và cấu hình. `ops/cycle.py` chỉ import `label_free` (thư viện chuẩn).
- [ ] **Step 4:** `& $PY -m pytest -q` (cả suite, vì cấu hình camera đổi) → PASS; ruff sạch.
- [ ] **Step 5:** Commit "Loop: the ghost mask and the label-free check are switches; a release made with the check says so".

### Task 9: milk-ops quyết — so không cần nhãn cho bản song song, chặn Put live trước khi đạt

**Files:**
- Modify: `ops/decide.py` (`next_steps:143-201`, docstring của module)
- Test: `tests/test_ops_decide.py`

**Interfaces:**
- Produces:
  - `LABEL_FREE_FIRST = "The label-free check of this version has not passed yet, so it was not put live."`
  - `LABEL_FREE_COUNTS = ("min_days", "min_frames", "min_diff_boxes")`: các tiêu chí về 0 khi đạt (Task 10 dùng).
  - `parallel_due(started_at: str | None, now: datetime | None, harvested_until: str | None, days: int) -> bool`: True khi `now >= started + days` và `harvested_until >= ngày ICT của (started + days)`. Thiếu một giá trị nào thì False.
  - `next_steps(..., *, now=None, worker_started=None, label_free: dict | None = None, harvested_until: str | None = None)`. `label_free` là file kết quả của bản song song hiện tại, hoặc None.
    - Bản cần so: dòng có `label_free_check`, `status` `parallel`, chưa có khoá `label_free`.
    - Ở nhánh `candidate`, sau phép kiểm `_runs_what_is_named`, với bản cần so:
      - kết quả có `passed` → thêm `("label_free_pass", id, label_free)`;
      - kết quả không đạt → trả `[*steps, ("stop", id, "label-free check: " + "; ".join(failures))]`;
      - chưa có kết quả mà `parallel_due(..., days=criteria["min_days"] (mặc định 3))` → thêm `("label_free_compare", id)`.
    - Ở nhánh có yêu cầu: `put_live` cho một bản cần so → `[*steps, ("fail", request_id, LABEL_FREE_FIRST)]`, xét sau `why_stop` và trước `target`.

- [ ] **Step 1: Viết test hỏng**

```python
STARTED = "2026-12-10T22:00:00+07:00"
CRITERIA = {"min_days": 3, "min_frames": 30, "min_diff_boxes": 0, "alpha": 0.05, "max_sku_drop": 0.05}
PASSED = {"passed": True, "failures": [], "where": "2026-12-10 to 2026-12-13", "frames": 360}
PUT = {"id": "r1", "action": "put_live", "version_id": "v2", "at": "2026-12-14T13:00:00+07:00"}


def at(text):
    return datetime.fromisoformat(text + "+07:00")


def door(now, *, harvested_until=None, result=None, request=None, **row_kw):
    v2 = {
        **row("parallel"),
        "label_free_check": True,
        "training_run": "train-20261208-2200",
        "parallel_started_at": STARTED,
        "criteria": CRITERIA,
        **row_kw,
    }
    return next_steps(
        P("v1", candidate="v2"),
        state(candidate="v2", request=request),
        {"v1": row("live"), "v2": v2},
        ["v1", "v2"],
        status("v2"),
        None,
        now=now,
        label_free=result,
        harvested_until=harvested_until,
    )


def test_the_comparison_starts_after_three_days_once_harvested():
    assert door(at("2026-12-13T21:59"), harvested_until="2026-12-13") == []
    assert door(at("2026-12-14T13:00"), harvested_until="2026-12-13") == [("label_free_compare", "v2")]


def test_the_comparison_waits_for_the_harvest_to_cover_the_window():
    assert door(at("2026-12-14T13:00"), harvested_until="2026-12-12") == []
    assert door(at("2026-12-20T13:00"), harvested_until=None) == []


def test_a_passed_comparison_is_written_once():
    assert door(at("2026-12-14T13:00"), result=PASSED) == [("label_free_pass", "v2", PASSED)]
    assert door(at("2026-12-14T13:00"), result=PASSED, label_free={"passed": True}) == []


def test_a_failed_comparison_stops_the_candidate_with_its_numbers():
    line = "possible new product: 14% of Slide boxes on 2026-12-10 to 2026-12-13 match no known flavour (limit 10%)"
    got = door(at("2026-12-14T13:00"), result={"passed": False, "failures": [line]})
    assert got == [("stop", "v2", f"label-free check: {line}")]


def test_put_live_waits_for_the_label_free_pass():
    assert door(at("2026-12-14T13:00"), request=PUT) == [("fail", "r1", LABEL_FREE_FIRST)]
    after = door(at("2026-12-14T13:00"), request=PUT, label_free={"passed": True})
    assert after[-1] == ("confirm", "r1", "v2")


def test_a_candidate_without_the_flag_is_judged_by_people_alone():
    got = door(at("2026-12-20T13:00"), harvested_until="2026-12-19", request=PUT, label_free_check=False)
    assert ("fail", "r1", LABEL_FREE_FIRST) not in got and got[-1] == ("confirm", "r1", "v2")
```

- [ ] **Step 2:** `& $PY -m pytest -q tests/test_ops_decide.py tests/test_ops_decide_cycle.py` → FAIL.
- [ ] **Step 3:** Viết code. Thêm ba bước mới vào docstring của module.
- [ ] **Step 4:** cùng lệnh → PASS (test cũ không đổi); ruff sạch.
- [ ] **Step 5:** Commit "milk-ops: compare a loop-made parallel version without labels; no put-live before it passes (spec 5.7)".

### Task 10: milk-ops làm — đọc captures, chạy phép so, ghi lại tiêu chí

**Files:**
- Modify: `ops/runner.py` (`Runner.__init__:70-110`, `tick:147-187`, bước mới, `main:666-692`)
- Test: `tests/test_ops_runner_label_free.py` (mới; dùng `world` và `tables` import từ `test_ops_runner_cycle`)

**Interfaces:**
- Consumes: `LABEL_FREE_COUNTS`, các bước của Task 9; `settings_of`, `harvested_until` (Task 5); CLI `label_free_run parallel` (Task 6); `TRAINING_FIELDS` (Task 8).
- Produces:
  - `LABEL_FREE_DIR = "label_free"`, `COMPARE_TIMEOUT_S = 20 * 60`, `COMPARE_RETRY_S = 60 * 60`.
  - `captures_reader_for(captures_table, camera_id: str, store_code: str) -> Callable[[str, str | None], list[dict]]`.
    - Đọc giống `night_reader_for`, nhưng lấy mọi capture có `candidate_version` bằng bản đó kể từ ngày bắt đầu.
    - Projection: `capture_id, capture_timestamp, display_visible, detections_json, candidate_version, candidate_detections_json`.
  - `run_child(argv: list[str], cwd: Path, timeout_s: float) -> int`: chạy ở mức Idle; output ghi vào `<out>.log` cạnh file kết quả; quá giờ thì giết và trả −1.
  - `Runner(..., captures_reader=None, compute=None)`; mặc định `compute` là `run_child`.
  - `tick`: khi có layout và bản song song là bản cần so, đọc `<training>\label_free\<version>.json` (None nếu chưa có) và `harvested_until(layout.frames)`, rồi truyền vào `next_steps`.
  - `_do_label_free_compare(version: str) -> None`:
    - không chạy lại khi lần thử trước còn chưa quá `COMPARE_RETRY_S` (theo `self._clock`);
    - ghi `<training>\label_free\<version>.captures.json` từ `captures_reader(version, parallel_started_at)`;
    - chạy `[python label] -m training.store_view.label_free_run parallel --captures … --frames <layout.frames> --gallery <runs\<training_run>\gallery.npz> --config <camera_config> --group <group> --candidate <version> --started-at <parallel_started_at> --days <criteria.min_days> --settings <json của settings_of> --out <training>\label_free\<version>.json`.
  - `_do_label_free_pass(version: str, result: dict) -> None`: đọc dòng.
    - Một `update_item` với điều kiện `attribute_not_exists(label_free)`:
      - `criteria` = tiêu chí cũ với ba khoá `LABEL_FREE_COUNTS` = 0;
      - `criteria_before_label_free` = tiêu chí cũ;
      - `label_free` = `{"passed": True, "at", "where", "frames", "live", "new"}`.
    - Điều kiện không đạt thì bỏ qua, không lỗi.
  - `main` truyền `captures_reader_for(captures, args.camera, args.store_code)`.

- [ ] **Step 1: Viết test hỏng.**
  - Giờ trên dòng bản và trong manifest tính theo `datetime.now(ICT)`, vì cửa đọc đồng hồ thật.
  - `compute` là bản ghi: nó ghi file `--out` mà test đưa cho.
  - `DEFAULT = release.DEFAULT_CRITERIA["detector"]`; `PASSED` như ở Task 9; `flags` import từ `test_ops_cycle`; số đọc từ bảng qua `ops.runner._plain`.

```python
def test_a_due_candidate_is_compared_then_its_criteria_are_rewritten(world, flagged_candidate):
    # flagged_candidate: v2 parallel with label_free_check, training_run RUN, parallel_started_at now-5 days,
    # default criteria; manifest's last row now-1 day; captures_reader returns two rows of v2
    w = world
    w.runner.tick()
    (argv,) = flagged_candidate.calls
    assert argv[argv.index("-m") + 1 : argv.index("-m") + 3] == ["training.store_view.label_free_run", "parallel"]
    assert flags(argv)["--candidate"] == "v2" and Path(flags(argv)["--gallery"]).parts[-2:] == (RUN, "gallery.npz")
    w.runner.tick()  # reads the result: passed
    row = _plain(version_row(w, "v2"))
    assert row["criteria_before_label_free"] == DEFAULT
    assert row["criteria"] == {**DEFAULT, "min_days": 0, "min_frames": 0, "min_diff_boxes": 0}
    assert row["label_free"]["passed"] is True
    w.runner.tick()
    assert len(flagged_candidate.calls) == 1

def test_a_failed_comparison_stops_the_candidate(world, flagged_candidate):
    # result {"passed": False, "failures": [LINE]} -> v2 stopped, stopped_reason == "label-free check: " + LINE,
    # live.json has no candidate, the worker was restarted

def test_a_second_pass_keeps_the_criteria_first_kept(world, flagged_candidate):
    w = world
    w.runner._do_label_free_pass("v2", {**PASSED, "frames": 360})
    w.runner._do_label_free_pass("v2", {**PASSED, "frames": 1})
    row = _plain(version_row(w, "v2"))
    assert row["criteria_before_label_free"] == DEFAULT and row["label_free"]["frames"] == 360

def test_a_compute_that_fails_is_tried_again_after_an_hour(world, flagged_candidate):
    # compute returns 1 and writes nothing: one call; +30 min: still one; +61 min: two

def test_register_copies_the_label_free_flag(world):
    # a release.json with "label_free_check": true -> its row has label_free_check True

def test_captures_reader_reads_the_candidates_captures_since_its_start(tables):
    # moto captures table: rows of v2 before and after the start day, and of another version -> only v2's since that day
```

- [ ] **Step 2:** `& $PY -m pytest -q tests/test_ops_runner_label_free.py` → FAIL.
- [ ] **Step 3:** Viết code theo các interface trên. Bước cửa vẫn chạy trước, rồi mới tới vòng chậm; một bước lỗi thì kết thúc lượt như cũ.
- [ ] **Step 4:** `& $PY -m pytest -q tests/test_ops_runner*.py tests/test_ops_decide*.py` → PASS; ruff sạch.
- [ ] **Step 5:** Commit "milk-ops: run the label-free comparison on CPU and open put-live by rewriting the counts of the criteria (spec 5.7)".

### Task 11: Đóng khung chờ quá hạn

**Files:**
- Create: `ops/close_frames.py`
- Modify: `ops/runner.py` (tham số `audits_table`, lượt đóng khung trong `tick`, `main`); `training/store_view/cameras/CAM-S01-A.json`.
- Test: `tests/test_ops_close_frames.py` (mới; phần runner dùng `world`)

**Interfaces:**
- Consumes: `holdout_days.read_days`, `cycle_state.list_runs`, `audit_facts.scan_audits`.
- Produces:
  - `CloseSettings(enabled: bool = False, after_days: int = 3, at: str = "12:00")`; `close_settings(settings: dict) -> CloseSettings` đọc khối `close_stale`.
  - `MARKS = ("labeled_by", "labeled_at", "agent_answers_json", "verdicts_before_blind_json", "verdicts_before_bbq_json", "bbq_answered_at", "misses_checked", "answer_key", "skip_reason")`.
  - `untouched(audit: dict) -> bool`: `status` pending; `verdicts_json` và `missed_json` rỗng (`None`, `""` hay `"[]"`); không có trường nào trong `MARKS`.
  - `untouched_review(audit: dict) -> bool`: như trên, nhưng `verdicts_json` được phép có các câu máy điền sẵn, mỗi câu đúng bằng `{"box_id": n, "verdict": "correct"}`, không khoá nào khác.
  - `undecided_parallel(versions: dict[str, dict]) -> dict[str, str]`: `{version: parallel_started_at}` của các dòng `status` `parallel` chưa có `label_free`.
  - `review_cutoffs(runs: list[RunState]) -> dict[str, str]`: `{audit_id REV: cutoff}`; một khung có trong nhiều lượt thì lấy giờ chốt muộn nhất.
  - `to_close(audits: list[dict], now: datetime, newest_holdout: str | None, parallel: dict[str, str], cutoffs: dict[str, str], after_days: int = 3) -> list[tuple[dict, str]]`, theo spec 5.8:
    - AUD, TRN → `stale_frame` khi đủ bốn điều:
      1. `(now.date() - ngày ICT của capture).days > after_days`;
      2. ngày đó không phải `newest_holdout`;
      3. không có bản nào trong `parallel` có `started <= capture_timestamp`;
      4. `untouched`.
    - CMP → `stale_frame` khi đủ điều 1, 3, 4, và `candidate_version` không có trong `parallel`.
    - REV → `stale_review` khi có trong `cutoffs`, `now > cutoff + after_days` ngày, và `untouched_review`.
    - Tiền tố khác (CHK, …) không bao giờ bị đóng.
  - `close(table, audit: dict, reason: str, now: datetime) -> bool`.
    - SET `status` = `skipped`, `skip_reason` = `other`, `closed_by` = `milk-ops`, `closed_at`, `close_reason`, và `skip_note`:
      - `stale_frame`: `closed by milk-ops: older than 3 days and nobody had labelled it`;
      - `stale_review`: `closed by milk-ops: 3 days past its run's cut-off and nobody had answered it`.
    - Điều kiện: `status` = `pending`, `verdicts_json` và `missed_json` bằng đúng chữ đã đọc (hay `attribute_not_exists` khi lúc đọc không có), `attribute_not_exists(labeled_by)`.
    - Điều kiện không đạt thì trả False.
  - `close_due(now: datetime, last_day: str | None, s: CloseSettings) -> bool`: bật, đồng hồ ≥ `s.at`, và `last_day` khác ngày của `now`.
  - CLI: `python -m ops.close_frames --root R --camera C [--env development] [--region ap-southeast-1] [--apply]`.
    - Đọc audits, dòng model-versions của camera, các lượt và file ngày giữ riêng; in từng khung (id, ngày, lý do) và số theo loại.
    - Không có `--apply` thì thêm dòng `dry run: nothing written (use --apply)`.
  - `Runner(..., audits_table=None)`. Khi cửa không làm gì: `_close_turn()` đọc cài đặt; nếu `close_due`, đọc audits mới, gọi `to_close` rồi `close` từng khung, ghi `<training>\close_frames.json` = `{"day", "at", "closed": [...], "left": [...]}`.
  - Cấu hình camera: `"close_stale": {"enabled": false, "after_days": 3, "at": "12:00"}`.

- [ ] **Step 1: Viết test hỏng**

```python
NOW = datetime(2026, 12, 10, 12, 0, tzinfo=ICT)

def frame(kind, day, hour="09", **kw):  # a pending frame as the backend writes it
    return {"store_id": "DEMO-S01", "audit_id": f"{kind}-CAM-S01-A-{day.replace('-', '')}-{hour}", "status": "pending",
            "capture_timestamp": f"{day}T{hour}:00:00+07:00", "verdicts_json": "[]", "missed_json": "[]", **kw}

def ids(picked):
    return [(a["audit_id"], why) for a, why in picked]

def test_old_untouched_scoring_and_training_frames_are_closed():
    audits = [frame("AUD", "2026-12-06"), frame("TRN", "2026-12-06"), frame("AUD", "2026-12-07")]
    assert ids(to_close(audits, NOW, "2026-12-03", {}, {})) == [
        ("AUD-CAM-S01-A-20261206-09", "stale_frame"), ("TRN-CAM-S01-A-20261206-09", "stale_frame")]

def test_the_newest_held_out_day_is_kept_and_an_older_one_is_not():
    audits = [frame("AUD", "2026-12-05"), frame("TRN", "2026-11-20")]
    assert ids(to_close(audits, NOW, "2026-12-05", {}, {})) == [("TRN-CAM-S01-A-20261120-09", "stale_frame")]

def test_frames_of_an_undecided_parallel_run_are_kept():
    cmp = frame("CMP", "2026-12-06", candidate_version="v2")
    audits = [frame("AUD", "2026-12-06"), frame("AUD", "2026-12-05"), cmp]
    kept = ids(to_close(audits, NOW, None, {"v2": "2026-12-05T22:00:00+07:00"}, {}))
    assert kept == [("AUD-CAM-S01-A-20261205-09", "stale_frame")]
    assert ("CMP-CAM-S01-A-20261206-09", "stale_frame") in ids(to_close([cmp], NOW, None, {}, {}))

def test_a_review_frame_closes_three_days_after_its_runs_cutoff():
    rev = {"audit_id": "REV-CAM-S01-A-seg-20261205-003", "status": "pending", "missed_json": "[]",
           "verdicts_json": json.dumps([{"box_id": 1, "verdict": "correct"}]), "capture_timestamp": "2026-12-05T10:00:00+07:00"}
    cut = {rev["audit_id"]: "2026-12-07T21:00:00+07:00"}
    assert to_close([rev], NOW, None, {}, cut) == []
    assert ids(to_close([rev], NOW.replace(hour=21, minute=1), None, {}, cut)) == [(rev["audit_id"], "stale_review")]
    assert to_close([rev], NOW + timedelta(days=30), None, {}, {}) == []  # its run is not known
    picked = {**rev, "verdicts_json": json.dumps([{"box_id": 1, "verdict": "correct", "blind": True}])}
    assert to_close([picked], NOW + timedelta(days=30), None, {}, cut) == []

@pytest.mark.parametrize("mark", MARKS)
def test_a_frame_with_any_mark_is_never_closed(mark):
    assert to_close([frame("AUD", "2026-12-01", **{mark: "x"})], NOW, None, {}, {}) == []

def test_answered_skipped_or_half_answered_frames_are_never_closed():
    audits = [frame("AUD", "2026-12-01", status="done"), frame("AUD", "2026-12-01", hour="10", status="skipped"),
              frame("TRN", "2026-12-01", verdicts_json='[{"box_id":1,"verdict":"correct"}]'),
              frame("TRN", "2026-12-01", hour="10", missed_json='[{"sku_id":null,"x":1,"y":2}]')]
    assert to_close(audits, NOW, None, {}, {}) == []

def test_close_writes_who_when_and_why(audits_table):
    # put frame("AUD", "2026-12-01"); close(table, it, "stale_frame", NOW) is True; the row has status "skipped",
    # skip_reason "other", closed_by "milk-ops", closed_at NOW's ISO, close_reason "stale_frame", no labeled_by

def test_a_frame_answered_after_it_was_read_is_left_alone(audits_table):
    # read the row; a person saves (verdicts_json set, status done); close(...) is False; the row is still done

def test_close_due_once_a_day_from_its_hour():
    s = CloseSettings(enabled=True)
    assert not close_due(NOW.replace(hour=11, minute=59), None, s) and close_due(NOW, None, s)
    assert not close_due(NOW, "2026-12-10", s) and not close_due(NOW, None, CloseSettings())

def test_dry_run_lists_and_writes_nothing(tmp_path, capsys):
    # moto tables milk-backend-test-audits and -model-versions, a root with holdout_days.json and runs;
    # main(["--root", root, "--camera", "CAM-S01-A", "--env", "test"]) prints the old frame's id and
    # "dry run: nothing written (use --apply)"; the row is still pending

def test_milk_ops_closes_stale_frames_once_a_day_from_12_00(world):
    # close_stale enabled in the camera config; an old pending AUD of CAM-S01-A in tables.audits;
    # runner._audits_reader scans tables.audits and runner._audits_table is it; settle(w);
    # clock 11:59 -> pending; 12:01 -> skipped and close_frames.json names it; a later tick that day closes nothing

def test_camera_config_has_closing_off():
    # training["close_stale"] == {"enabled": False, "after_days": 3, "at": "12:00"}
```

- [ ] **Step 2:** `& $PY -m pytest -q tests/test_ops_close_frames.py` → FAIL (ImportError).
- [ ] **Step 3:** Viết `close_frames.py` và lượt đóng khung của runner. Đọc audits mới ngay trước khi đóng, không dùng bản giữ 30 phút của facts.
- [ ] **Step 4:** `& $PY -m pytest -q` → PASS; ruff sạch.
- [ ] **Step 5:** Commit "milk-ops: close stale frames nobody touched, once a day, with a dry run (spec 5.8)".

---

**Các task 12–14 là việc vận hành, do controller làm.**
- Mỗi task ghi lệnh đã chạy và kết quả vào sổ.
- Script dùng một lần đặt ở `C:\Users\huyho\milk_store_labels\ops_loop_tools_20261127\selflabel_20261202\`, ngoài repo.
- Task 12 và 13 chỉ đọc dữ liệu live. Task 14 là lần ghi live duy nhất, và cần hoang OK trước.

### Task 12: Đo trước khi bật (spec 5.4, 5.6), trên dữ liệu đã có

- [ ] **Step 1: Đưa code lên HUYHOANG.**
  - Tạo bundle của `feat/self-labelling`, checkout thành `C:\Users\huyho\Datagent\_selflabel_check\milk_demo`.
  - Không đụng bản clone milk-ops đang chạy. Lệnh chạy bằng `.venv-label`, cwd là checkout đó.
- [ ] **Step 2: Che xám lon ghost (5.4).**
  - Chọn lượt mới nhất có thư mục `labels`; dùng proposals, `rows2.json`, `missed2.json`, `review.json`, `names.json` của nó.
  - Chạy `python -m training.store_view.auto_label_run mask-report` với đối số như `cycle._labels`, thêm `--region 818,113,1520,720 --json-out <check>\mask_report.json`.
  - Ghi vào sổ cho các ngày 22/11–01/12:
    - số lon ghost mỗi đoạn;
    - phần vùng Slide bị che ở frame trung vị, trước và sau;
    - số lần vùng ghost chạm box có nhãn.
  - `stop` là true (frame trung vị bị che quá một phần ba) thì dừng và báo hoang.
- [ ] **Step 3: Kiểm không cần nhãn (5.6).**
  - Dựng kho ảnh từ mọi câu trả lời của người: `ops.audit_facts export` (chỉ đọc) → `clean_labels` → `slide_gallery build` không có `--exclude-holdout`, ra `<check>\gallery_all.npz`.
  - Chạy `python -m training.store_view.label_free_run days --frames <root>\store_frames\CAM-S01-A --gallery <check>\gallery_all.npz --config <checkout>\training\store_view\cameras\CAM-S01-A.json --first 2026-11-22 --last 2026-12-03 --out <check>\days.json`. Harvest phải đã có ngày 03/12.
  - Đặt bảng theo ngày cạnh những gì đã biết:
    - 26/11 đổi cách bày;
    - chiều 28/11 tủ ra khỏi vùng;
    - Barbecue có mặt suốt (v3 không biết vị này).
- [ ] **Step 4: Báo hoang** bằng hai bảng trên, và hỏi:
  - bật `mask_ghosts` không;
  - bật `label_free` với ngưỡng khởi đầu, hay với ngưỡng đề xuất. Nếu ngưỡng khởi đầu không tách được ngày xấu khỏi ngày thường, thì đề xuất ngưỡng kèm số.

  Ghi câu trả lời vào sổ. Bật hay tắt nằm ở Task 14.

### Task 13: Chạy thử việc đóng khung (spec 5.8)

- [ ] **Step 1:** Trên HUYHOANG, từ checkout của Task 12, bằng `.venv-ops` và profile `milk`: `python -m ops.close_frames --root C:\Users\huyho\Datagent --camera CAM-S01-A`. Không có `--apply`.
- [ ] **Step 2:** Ghi danh sách vào sổ. Gửi hoang:
  - số khung sẽ đóng, chia theo loại (AUD, TRN, CMP, REV) và theo ngày;
  - các khung của ngày giữ riêng mới nhất và của bản song song đang chờ: phải không có trong danh sách.

  Chờ OK. Lần đóng thật đầu tiên do milk-ops làm sau Task 14.

### Task 14: Cài lên HUYHOANG (hoang OK)

- [ ] **Step 1: Điều kiện trước.**
  - Task 1–11 xong; cả suite và ruff sạch; review toàn nhánh xong.
  - Task 12 có câu trả lời của hoang; Task 13 có OK.
  - Lượt 5 vị của kế hoạch Barbecue đã kết thúc hẳn: mọi `runs\*\state.json` là `done` hay `failed`, không lượt nào `created`, `*_paused`, `*_running` hay `stage1_done`. Một bản đang chạy song song không cản; nó giữ tiêu chí của nó (spec 5.11).
- [ ] **Step 2: Gửi hoang danh sách việc sẽ làm** trên máy đó, gồm các khoá `settings.json` sẽ đặt. Chờ OK.
- [ ] **Step 3: Cài.**
  - Kiểm lại điều kiện lượt ngay trước khi làm.
  - Tạo bundle `<commit đang deploy>..feat/self-labelling`; trong bản clone `C:\Users\huyho\Datagent\milk_demo`, tạo nhánh `deploy/selflabel-<YYYYMMDD>` và checkout nó.
  - Chạy test của `decide`, `cycle*`, `close_frames`, `runner*`, `label_free*`, `slide_*` trên máy đó, như Task 15 của kế hoạch Barbecue.
- [ ] **Step 4: Cài đặt** trong `C:\Users\huyho\Datagent\training\CAM-S01-A\settings.json`:
  - bỏ `review_cap` nếu có (để cấu hình repo cho 5);
  - `mask_ghosts` và `label_free` theo câu trả lời ở Task 12;
  - `close_stale` = `{"enabled": true, "after_days": 3, "at": "12:00"}`.
- [ ] **Step 5:** Khởi động lại riêng `milk-ops` (`Stop-ScheduledTask -TaskName milk-ops; Start-ScheduledTask -TaskName milk-ops`); đọc log lượt đầu.
  - Đạt khi: `started_at` của worker và `live.json` không đổi; không có traceback.
- [ ] **Step 6: Theo dõi.**
  - 12:00 hôm sau: `close_frames.json` khớp bản chạy thử, trừ các khung người đã chấm trong lúc đó; Dashboard còn khoảng 130 khung chờ.
  - Lượt train kế: `gallery_check` qua và `gallery.npz` có ngưỡng xa; `queue.json` không quá 5 đoạn, đoạn có lon `far` đứng đầu; `gate.json` có khối `label_free` khi đã bật.
- [ ] **Step 7: Cách quay lại.**
  - `git checkout -q deploy/bbq-<ngày>` (nhánh deploy trước), trả `settings.json` về bản lưu, khởi động lại `milk-ops`.
  - Khung đã đóng giữ `closed_by`, nên tìm và mở lại được. Mở lại cũng là ghi live: cần hoang OK.
  - Ghi vào sổ, cập nhật memory. Push hay mở PR chỉ khi hoang bảo.

## Để sau (spec mục 8)

- Thử hướng 3b sau lượt 5 vị, ngoài vòng.
- Hiện các chỉ số không cần nhãn lên trang Model; đánh dấu khung đáng chấm trước (cần deploy).
- Bộ đọc vị đọc được Hot. Nhãn máy vào kho ảnh. Giảm số khung sinh mỗi giờ ở backend.
