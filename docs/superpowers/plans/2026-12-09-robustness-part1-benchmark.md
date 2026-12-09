# Độ bền, phần 1: thước đo — kế hoạch làm

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Một bộ đo cho detector Slide chấm theo từng lon, gộp theo "đoạn" (cùng cách bày) và theo ngày, in khoảng tin cậy và cờ "chỉ mô tả", so ghép cặp hai model, đo nhiễu seed, chọn khung để gán nhãn và sinh bản sao làm hỏng có kiểm soát.

**Architecture:** Sáu module nhỏ trong `training/store_view/`, mỗi module một việc: thống kê thuần (`bench_stats`), tệp bộ đo (`bench_manifest`), chấm và bảng (`bench_eval`), chạy model qua đường đếm của worker (`bench_predict`), chọn khung (`bench_pick`), làm hỏng ảnh (`bench_corrupt`). Luật ghép box–lon là của cổng (`slide_gate`), dùng lại, không viết luật mới. Không module nào được vòng vận hành gọi.

**Tech Stack:** Python 3.12, pytest, ruff, numpy, OpenCV (đã có). Không thêm gói.

**Spec:** `docs/superpowers/specs/2026-12-09-robustness-data-first-design.md` (mục 4).

## Global Constraints

- Không thêm phụ thuộc; không sửa `slide_gate.py`, `ops/`, `server/`, `backend/`, `frontend/`.
- Code, chú thích, thông báo lỗi và tên test bằng tiếng Anh, theo văn phong các tệp cạnh nó; dòng dài tối đa 120.
- `bench_stats.py` chỉ dùng thư viện chuẩn. Module nào cần `cv2` thì import trong hàm dùng nó (như `segments.signature`), để phần thuần test được không cần ảnh.
- Mọi phép ngẫu nhiên nhận `seed` và cho cùng kết quả khi gọi lại.
- Chia cho 0 trả `None`, không ném lỗi và không trả 0.
- Chạy test: `C:/Users/huyho/milk_wt/label-studio/.venv/Scripts/python.exe -m pytest <tệp> -q` từ gốc worktree `C:/Users/huyho/milk_wt/robust-bench`. Lint: cùng python, `-m ruff check training tests` và `-m ruff format --check training tests`.
- Commit: `git -c user.name="Nguyen Huy Hoang" -c user.email="193206418+Protein-17012006@users.noreply.github.com" commit`, thông điệp tiếng Anh bắt đầu bằng `Bench:`, kết thúc bằng dòng `Co-Authored-By: Claude Fable 5.2 <noreply@anthropic.com>`. Không push.
- Không đọc hay in `worker.env`; không ghi gì ngoài worktree.

## Review Focus

1. Tệp dự đoán thiếu một khung của bộ đo: việc chấm phải dừng với lỗi nêu số khung thiếu, không in bảng nhỏ hơn (Task 3).
2. Lát cắt dưới 6 đoạn hoặc dưới 6 ngày: hàng mang cờ `descriptive` và phép so không in kết luận hơn/kém (Task 4).
3. Hai lon chỉ có điểm nằm trong cùng một box của model: chỉ một lon được tính là tìm thấy; kết quả từng lon phải cộng lại đúng bằng số của `slide_gate.match` (Task 3).
4. Tệp ảnh trên đĩa khác `sha256` trong bộ đo (cùng mã khung, khác ảnh): dừng trước khi nạp model (Task 5).
5. Một ngày hoặc một đoạn có khung ở cả `dev` lẫn `sealed`, hoặc một khung có mặt hai lần: `validate` báo; lệnh nhập in lỗi và thoát mã 1 (Task 2).

---

### Task 1: Thống kê thuần (`bench_stats.py`)

**Files:**
- Create: `training/store_view/bench_stats.py`
- Test: `tests/test_store_view_bench_stats.py`

**Interfaces:**
- Produces:
  - `MIN_CLUSTERS = 6`, `DEFAULT_ICC = 0.2`
  - `wilson(k: float, n: float, z: float = 1.96) -> tuple[float, float] | None` — khoảng Wilson; `n` có thể là cỡ mẫu hiệu dụng (số thực); `None` khi `n <= 0`.
  - `icc(clusters: list[tuple[int, int]]) -> float | None` — mỗi cụm `(số thành công, cỡ)`; ước lượng ANOVA một chiều, cắt về `[0, 1]`.
  - `effective_n(sizes: list[int], icc: float) -> float` — `N / (1 + (m − 1) × icc)`, `m = Σn²/N`.
  - `ratio_ci(clusters: list[tuple[float, float]], reps: int = 2000, seed: int = 0) -> tuple[float, float] | None` — bootstrap theo cụm, khoảng phân vị 2,5–97,5 của `Σtử/Σmẫu`.
  - `sign_flip_p(diffs: list[float], reps: int = 20000, seed: int = 0) -> float` — phép thử đổi dấu hai phía trên `|Σd|`.

- [ ] **Step 1: Viết test**

```python
from pytest import approx

from training.store_view.bench_stats import effective_n, icc, ratio_ci, sign_flip_p, wilson


def test_wilson_matches_the_numbers_of_the_report():
    assert wilson(13, 33) == approx((0.2468, 0.5632), abs=1e-3)
    assert wilson(3, 6) == approx((0.1876, 0.8124), abs=1e-3)
    assert wilson(0, 0) is None
    lo, hi = wilson(2.0, 4.5)  # an effective sample size is not a whole number
    assert 0 <= lo < 2 / 4.5 < hi <= 1


def test_effective_n():
    assert effective_n([33], 0.2) == approx(33 / 7.4)
    assert effective_n([5, 5, 5, 5], 0.0) == approx(20)
    assert effective_n([10, 10], 1.0) == approx(2.0)


def test_icc():
    assert icc([(5, 5), (0, 5), (5, 5), (0, 5)]) == approx(1.0)
    assert icc([(1, 2), (1, 2), (1, 2), (1, 2)]) == 0.0  # no spread between clusters: clipped at 0
    assert icc([(3, 5)]) is None
    assert icc([(5, 5), (5, 5)]) is None  # no variance at all


def test_ratio_ci_is_repeatable_and_brackets_the_ratio():
    clusters = [(1, 2), (0, 2), (2, 2), (1, 2), (0, 2), (2, 2)]
    lo, hi = ratio_ci(clusters)
    assert lo < 0.5 < hi
    assert ratio_ci(clusters) == (lo, hi)
    assert ratio_ci([(1, 1)] * 10) == approx((1.0, 1.0))
    assert ratio_ci([(1, 10)] * 6) == approx((0.1, 0.1))  # a paired difference: the numerator may be a difference
    assert ratio_ci([]) is None and ratio_ci([(0, 0)]) is None


def test_sign_flip_is_exact_for_few_clusters():
    assert sign_flip_p([1] * 6) == approx(2 / 64)
    assert sign_flip_p([1] * 5) == approx(2 / 32)
    assert sign_flip_p([1, -1, 1, -1]) == 1.0
    assert sign_flip_p([0, 0]) == 1.0 and sign_flip_p([]) == 1.0
    assert sign_flip_p([1.0] * 30) < 0.001  # more than 16 clusters: sampled
```

- [ ] **Step 2: Chạy, thấy lỗi import** — `pytest tests/test_store_view_bench_stats.py -q`: FAIL, `ModuleNotFoundError`.

- [ ] **Step 3: Viết `bench_stats.py`** với các chữ ký trên. Các điểm chữ ký và test chưa định:
  - `icc`: `N = Σn`, `k` cụm, `p = Σx/N`, `p_i = x_i/n_i`; `MSB = Σ n_i (p_i − p)² / (k − 1)`; `MSW = Σ n_i p_i (1 − p_i) / (N − k)`; `n0 = (N − Σn_i²/N) / (k − 1)`; `icc = (MSB − MSW) / (MSB + (n0 − 1) × MSW)`. `None` khi `k < 2`, `N − k <= 0` hoặc mẫu số bằng 0.
  - `ratio_ci`: mỗi lần lấy lại `len(clusters)` cụm có hoàn lại bằng `random.Random(seed)`; lần nào `Σmẫu = 0` thì bỏ; `None` khi không còn lần nào.
  - `sign_flip_p`: bỏ các hiệu bằng 0; không còn hiệu nào thì trả `1.0`; tối đa 16 hiệu thì duyệt hết `2^n` cách gán dấu; nhiều hơn thì lấy mẫu `reps` cách và trả `(số lần đạt + 1) / (reps + 1)`. "Đạt" là `|Σ| >= |Σ quan sát| − 1e-12`.

- [ ] **Step 4: Chạy test, PASS; chạy ruff.**

- [ ] **Step 5: Commit** — `Bench: cluster statistics (Wilson on an effective sample, ICC, cluster bootstrap, sign-flip test)`.

---

### Task 2: Tệp bộ đo (`bench_manifest.py`)

**Files:**
- Create: `training/store_view/bench_manifest.py`
- Test: `tests/test_store_view_bench_manifest.py`

**Interfaces:**
- Consumes: `holdout_days.capture_time(capture_id, None)` (thời điểm của mã khung, giờ ICT); `holdout_days.read_days(path)`; `day_segments.load_all(folder, usable_only=False)` (đoạn: `id` `seg-YYYYMMDD-nnn`, `members` là mã khung, `first_ts`, `last_ts` ISO).
- Produces:
  - `VERSION = 1`, `TEAM_SOURCE = "team-20261209"`, `TEAM_COMPLETE = ("prior_human_reference",)` (cộng mọi nhóm có tên bắt đầu bằng `night`).
  - `day_hour(capture_id: str) -> tuple[str, int]` — `("2026-12-04", 18)`; `ValueError` khi mã không mang giờ.
  - `episode_of(capture_id: str, segments: list[dict]) -> str`
  - `record(capture_id: str, units: list[dict], segments: list[dict], sealed_days: set[str], source: str, complete: bool, tags: list[str], file: str | None = None, sha256: str | None = None) -> dict`
  - `import_team(frames: dict, segments: list[dict], sealed_days: set[str], train_days: set[str]) -> list[dict]`
  - `validate(manifest: dict) -> list[str]`
  - `main(argv: list[str] | None = None) -> int` — lệnh `import-team --team FRAMES.json --segments DAYS_DIR [--holdout-days FILE] [--train-days D1,D2] --out bench.json`.
  - Dạng record và đơn vị: spec mục 4.2. Đơn vị là `{"box", "point", "sku", "can", "ignore", "tier", "visible", "tags"}`; `box` và `point` là list hoặc `None`.

- [ ] **Step 1: Viết test**

```python
import json

import pytest

from training.store_view.bench_manifest import day_hour, episode_of, import_team, main, validate

SEGS = [
    {
        "id": "seg-20261204-001",
        "members": ["CAP-S01-20261204-100000", "CAP-S01-20261204-100500"],
        "first_ts": "2026-12-04T03:00:00+00:00",
        "last_ts": "2026-12-04T03:30:00+00:00",
    }
]


def unit(box=None, point=None, sku="hot160"):
    return {"box": box, "point": point, "sku": sku, "can": True, "ignore": False}


U1, U2, P1 = unit(box=[10, 10, 20, 40]), unit(box=[40, 80, 20, 40], sku="bbq150"), unit(point=[976, 283], sku=None)
TEAM = {
    "roi": [818, 113, 1520, 720],
    "records": [
        {
            "capture_id": "CAP-S01-20261204-100500",
            "group": "prior_human_reference",
            "file": "a.jpg",
            "sha256": "ab",
            "units": {"AUD/2026-12-04": [U1, U2], "AUD/2026-12-04/lower": [U2]},
        },
        {
            "capture_id": "CAP-S01-20261208-190004-3",
            "group": "actual_shadow",
            "file": "b.jpg",
            "sha256": "cd",
            "units": {"confirmed": [P1], "confirmed_lower": [P1]},
        },
        {
            "capture_id": "CAP-S01-20261205-230000",
            "group": "night_2026-12-05",
            "file": "c.jpg",
            "sha256": "ef",
            "units": {"reviewed_empty": []},
        },
        {
            "capture_id": "CAP-S01-20261208-120000",
            "group": "moved_or_transition",
            "file": "d.jpg",
            "sha256": "01",
            "units": {},
        },
    ],
}


def test_day_hour_reads_the_capture_id():
    assert day_hour("CAP-S01-20261204-180501") == ("2026-12-04", 18)
    assert day_hour("CAP-S01-20261208-190004-3") == ("2026-12-08", 19)
    with pytest.raises(ValueError):
        day_hour("AUD-123")


def test_episode_is_the_segment_then_the_span_then_the_day():
    assert episode_of("CAP-S01-20261204-100500", SEGS) == "seg-20261204-001"
    assert episode_of("CAP-S01-20261204-101500", SEGS) == "seg-20261204-001"  # 10:15 ICT lies inside the span
    assert episode_of("CAP-S01-20261204-180000", SEGS) == "day-20261204-other"
    assert episode_of("CAP-S01-20261205-100500", SEGS) == "day-20261205-other"


def test_import_team_joins_the_named_lists():
    records = import_team(TEAM, SEGS, sealed_days={"2026-12-05"}, train_days={"2026-12-04"})
    assert [r["capture_id"] for r in records] == [r["capture_id"] for r in TEAM["records"]]
    first, shadow, night, moved = records
    assert first["source"] == "team-20261209" and first["complete"] is True and first["set"] == "dev"
    assert first["episode"] == "seg-20261204-001" and (first["day"], first["hour"]) == ("2026-12-04", 10)
    assert first["tags"] == ["prior_human_reference", "train-day"]
    assert (first["file"], first["sha256"]) == ("a.jpg", "ab")
    assert len(first["units"]) == 2  # U2 stands in two lists: one unit
    upper, lower = first["units"]
    assert (upper["tier"], upper["tags"]) == ("upper", ["AUD/2026-12-04"])
    assert (lower["tier"], lower["tags"]) == ("lower", ["AUD/2026-12-04", "AUD/2026-12-04/lower"])
    assert lower["visible"] is None and lower["box"] == [40, 80, 20, 40] and lower["point"] is None
    assert shadow["complete"] is False and shadow["units"][0]["tier"] == "lower"
    assert shadow["units"][0]["point"] == [976, 283] and shadow["units"][0]["sku"] is None
    assert night["complete"] is True and night["units"] == [] and night["set"] == "sealed"
    assert moved["complete"] is False and moved["units"] == []


def test_a_record_without_a_lower_list_has_no_tier():
    team = {"records": [{**TEAM["records"][0], "units": {"S1": [U1]}}]}
    assert import_team(team, SEGS, set(), set())[0]["units"][0]["tier"] is None


def test_validate_names_what_is_wrong():
    good = {"version": 1, "camera": "CAM-S01-A", "records": import_team(TEAM, SEGS, set(), set())}
    assert validate(good) == []
    twice = {**good, "records": good["records"] + good["records"][:1]}
    assert any("twice" in p for p in validate(twice))
    a, b = dict(good["records"][0]), dict(good["records"][0])
    b["capture_id"], b["set"] = "CAP-S01-20261204-100000", "sealed"
    problems = validate({**good, "records": [a, b]})
    assert any("day 2026-12-04" in p for p in problems) and any("seg-20261204-001" in p for p in problems)
    bare = dict(good["records"][0], units=[{**good["records"][0]["units"][0], "box": None}])
    assert any("neither a box nor a point" in p for p in validate({**good, "records": [bare]}))
    assert any("version" in p for p in validate({**good, "version": 2}))


def test_import_team_command_writes_the_file(tmp_path, capsys):
    (tmp_path / "days").mkdir()
    (tmp_path / "days" / "20261204.json").write_text(json.dumps(SEGS), encoding="utf-8")
    team = tmp_path / "frames.json"
    team.write_text(json.dumps(TEAM), encoding="utf-8")
    out = tmp_path / "bench.json"
    args = ["import-team", "--team", str(team), "--segments", str(tmp_path / "days"), "--out", str(out)]
    assert main(args) == 0
    written = json.loads(out.read_text(encoding="utf-8"))
    assert written["version"] == 1 and written["camera"] == "CAM-S01-A" and len(written["records"]) == 4
    assert "prior_human_reference" in capsys.readouterr().out  # one line per group with its frame and can counts


def test_import_team_command_fails_on_a_frame_listed_twice(tmp_path):
    (tmp_path / "days").mkdir()
    team = tmp_path / "frames.json"
    team.write_text(json.dumps({"records": TEAM["records"] + TEAM["records"][:1]}), encoding="utf-8")
    out = tmp_path / "bench.json"
    assert main(["import-team", "--team", str(team), "--segments", str(tmp_path / "days"), "--out", str(out)]) == 1
```

- [ ] **Step 2: Chạy, FAIL (`ModuleNotFoundError`).**

- [ ] **Step 3: Viết `bench_manifest.py`.** Các điểm chưa định bởi chữ ký và test:
  - `episode_of`: (1) đoạn có mã khung trong `members`; (2) đoạn đầu tiên cùng ngày (phần `YYYYMMDD` của `id`) mà `first_ts <= thời điểm khung <= last_ts`, so bằng datetime có múi giờ; (3) `day-YYYYMMDD-other`.
  - `import_team`: bỏ trùng đơn vị theo `(box, point, sku, can, ignore)`, giữ thứ tự xuất hiện đầu tiên; `tags` của đơn vị là tên các danh sách chứa nó, theo thứ tự của tệp; trong một record có danh sách tên kết thúc bằng `lower` thì đơn vị nằm trong danh sách đó là `lower`, lon còn lại là `upper`; record không có danh sách như vậy thì `tier` là `None`. `tags` của record: tên nhóm, rồi `train-day` khi ngày thuộc `train_days`. `complete`: nhóm thuộc `TEAM_COMPLETE` hoặc tên bắt đầu bằng `night`.
  - `validate`: mã khung lặp (`"... twice"`); ngày có record ở cả hai tập (`"day <ngày> ..."`); đoạn có record ở cả hai tập (nêu mã đoạn); đơn vị không có `box` lẫn `point` (`"neither a box nor a point"`); `version` khác 1.
  - `main`: `--holdout-days` đọc bằng `read_days`; `--train-days` là danh sách cách nhau bằng dấu phẩy; ghi `{"version": 1, "camera": "CAM-S01-A", "records": [...]}` (UTF-8, `indent=1`); in mỗi nhóm một dòng (số khung, số lon); có lỗi `validate` thì in từng lỗi và trả 1.

- [ ] **Step 4: Chạy test, PASS; chạy ruff.**

- [ ] **Step 5: Commit** — `Bench: the benchmark file (episodes from day segments, import of the team's 09/12 frames, validation)`.

---

> Bổ sung ngày 09/12 sau lần nhập thật đầu tiên (bước V1): kế hoạch gốc giả định mọi khung mang mã chụp `CAP-…`; 32 khung của nhóm mang mã kiểm định `AUD-…`. Task 2b sửa chỗ này; đã làm ở commit 566d0e4.

### Task 2b: frames listed under a scoring-audit id (`bench_manifest.py`)

**Why (real data, found on the first real import):** 32 of the team's 238 frames (group `protected_05_08`) carry a
scoring-audit id, not a capture id: `AUD-<camera>-<YYYYMMDD>-<HH>`, for example `AUD-CAM-S01-A-20261205-07` (the form is
defined in `backend/api/handler.py`, docstring near line 1102: "Ids are AUD-<camera>-<YYYYMMDD>-<HH>"). `_time` raises
`capture id ... carries no time` and `import-team` stops with a traceback. The frame behind an audit id is one archived
capture with the very same bytes: 24 of the 32 were found by sha256 in the frame archive
(`AUD-CAM-S01-A-20261205-07` is `CAP-S01-20261205-075012`); the other 8 are from a day the archive does not hold yet.

**Files:**
- Modify: `training/store_view/bench_manifest.py`
- Test: `tests/test_store_view_bench_manifest.py` (add tests; every existing test stays as it is and stays green)

**Rules:**
1. `day_hour(capture_id)` also reads an audit id: `day_hour("AUD-CAM-S01-A-20261205-07") == ("2026-12-05", 7)`.
   A camera name holds hyphens (`CAM-S01-A`), so read from the right: the id starts with `AUD-`, its last field is
   the hour (two digits, 00..23) and the field before it is `YYYYMMDD`. Anything else raises the `ValueError` of today,
   with the same message (`capture id '<id>' carries no time`).
2. `episode_of(capture_id, segments)` for an audit id: the segment that lists the id as a member, else
   `day-YYYYMMDD-other`. Never a guess by span: the id tells an hour, not a time.
3. New function `archive_hashes(camera_dir: Path, days: Iterable[str]) -> dict[str, str]`: sha256 (hex) -> capture id
   (the file's stem) for every `<camera_dir>/<YYYY-MM-DD>/*.jpg` of the given days (`days` are `YYYY-MM-DD`). A day
   without a folder gives nothing and no error.
4. `import_team(frames, segments, sealed_days, train_days, archived=None)`: `archived` is the mapping of rule 3. A team
   record with an audit id whose `sha256` is a key of `archived` is imported under the archived capture's id: the
   record's `capture_id` is that capture id, and its day, hour, episode and set come from it. Its `file` and `sha256`
   stay the team's (the audit id stays readable in the file name). A team record with an audit id and no match keeps
   its audit id (day and hour by rule 1, episode by rule 2). Records with a capture id are untouched by `archived`.
5. Command: `import-team` takes an optional `--frames CAMERA_DIR` (the archive's camera folder). With it, only the day
   folders of the audit-id records are hashed, and one line is printed after the group lines:
   `audit ids: <n> of <m> matched to an archived capture`. Without it nothing is hashed and the line is not printed.
   Show the new option in the module docstring's command.
6. `validate` accepts a record whose `capture_id` is an audit id. A matched capture id that is also listed as a frame of
   its own is two records with one `capture_id`: the existing "listed twice" check reports it, the command returns 1 and
   writes no file (no new code; add a test that pins it).

**Tests to add** (use the helpers the test file already has for segments and team frames; names exact):
- `test_day_hour_reads_an_audit_id`: `("2026-12-05", 7)` for `AUD-CAM-S01-A-20261205-07`; `ValueError` for
  `AUD-CAM-S01-A-20261205-24`, for `AUD-CAM-S01-A-2026120-07` and for `AUD-CAM-S01-A-20261305-07`.
- `test_an_audit_id_falls_to_the_day_and_not_to_a_span`: with a segment of 2026-12-05 whose span holds 07:00..08:00 and
  that does not list the id, `episode_of("AUD-CAM-S01-A-20261205-07", segments) == "day-20261205-other"`.
- `test_import_team_takes_the_archived_capture_of_an_audit_frame`: one audit record with a sha256 `S`, a segment
  `seg-20261205-001` that lists `CAP-S01-20261205-075012`; with `archived={S: "CAP-S01-20261205-075012"}` the record has
  `capture_id == "CAP-S01-20261205-075012"`, `episode == "seg-20261205-001"`, `hour == 7`, `day == "2026-12-05"`, and
  `file` and `sha256` as the team gave them; without `archived` it has `capture_id == "AUD-CAM-S01-A-20261205-07"`,
  `episode == "day-20261205-other"`, `hour == 7`.
- `test_archive_hashes_reads_only_the_named_days`: two day folders with one `.jpg` each (any bytes) under `tmp_path`;
  asking for one day and for a day with no folder gives exactly the one file, keyed by the sha256 of its bytes.
- `test_import_team_command_matches_audit_frames`: `main(["import-team", ..., "--frames", camera_dir, ...])` returns 0,
  the written record carries the capture id, and the output has `audit ids: 1 of 1 matched to an archived capture`.
- `test_import_team_command_fails_when_a_matched_capture_is_listed_too`: the team file lists the capture id as a frame
  of its own and an audit frame whose bytes are that capture's; `main` returns 1 and writes no file.

**Steps:** write the tests, run them and see them fail for the expected reasons; implement; run the whole test file
and ruff; commit — `Bench: import frames listed under a scoring-audit id (matched to the archive by sha256)`.

---

### Task 3: Chấm từng lon (`bench_eval.py`, phần lõi)

**Files:**
- Create: `training/store_view/bench_eval.py`
- Test: `tests/test_store_view_bench_eval.py`

**Interfaces:**
- Consumes: `slide_gate.Unit`, `slide_gate.match`, và các hàm ghép `_takes`, `_centre`, `_distance2`, `_inside` của nó (import, không chép); record của Task 2.
- Produces:
  - `@dataclass(frozen=True) class Can` với các trường theo thứ tự: `capture_id: str, day: str, hour: int, episode: str, set: str, sku: str | None, tier: str | None, visible: str | None, tags: tuple[str, ...], found: bool, named: str | None`.
  - `unit_of(u: dict) -> Unit`
  - `match_cans(boxes: list[tuple[tuple, float, str | None]], units: list[Unit]) -> tuple[list[tuple[bool, str | None]], list[tuple]]` — một phần tử cho mỗi lon, theo thứ tự `[u for u in units if u.can]`; phần hai là các box thừa.
  - `score(records: list[dict], boxes: dict[str, list[list]]) -> tuple[list[Can], list[dict]]` — `boxes[capture_id]` là các hàng `[x, y, w, h, conf, sku]`.
  - Hàng theo khung: `{"capture_id", "day", "hour", "episode", "set", "tags" (tuple), "complete", "empty", "extra" (int), "named" (int), "counts": {sku: [model, truth]}}`.

- [ ] **Step 1: Viết test**

```python
import random

import pytest

from training.store_view.bench_eval import Can, match_cans, score, unit_of
from training.store_view.slide_gate import Unit, match


def rec(cid, units, complete=True, tags=(), episode="seg-20261204-001"):
    return {
        "capture_id": cid, "day": "2026-12-04", "hour": 10, "episode": episode, "set": "dev", "source": "t",
        "complete": complete, "tags": list(tags), "file": None, "sha256": None, "units": units,
    }  # fmt: skip


def u(box=None, point=None, sku="hot160", can=True, ignore=False, tier=None, visible=None, tags=()):
    return {"box": box, "point": point, "sku": sku, "can": can, "ignore": ignore, "tier": tier, "visible": visible,
            "tags": list(tags)}  # fmt: skip


def test_two_points_in_one_model_box_are_one_find():
    units = [Unit(None, (12.0, 20.0), "hot160", True), Unit(None, (22.0, 20.0), "hot160", True)]
    cans, extra = match_cans([((10, 10, 20, 20), 0.9, "hot160")], units)
    assert cans == [(False, None), (True, "hot160")] and extra == []  # the point nearer the box centre (20, 20)


def test_the_surer_box_takes_the_can_and_the_other_is_extra():
    units = [Unit((0, 0, 40, 40), None, "hot160", True)]
    cans, extra = match_cans([((10, 10, 10, 10), 0.4, "hot160"), ((12, 12, 10, 10), 0.8, "bbq150")], units)
    assert cans == [(True, "bbq150")] and extra == [(10, 10, 10, 10)]


def test_a_box_on_an_ignore_unit_is_not_extra():
    units = [Unit((0, 0, 40, 40), None, None, False, ignore=True)]
    assert match_cans([((10, 10, 10, 10), 0.9, "hot160")], units) == ([], [])


def test_per_can_results_add_up_to_the_gate_numbers():
    rng = random.Random(3)
    for _ in range(200):
        units = []
        for _ in range(rng.randint(0, 6)):
            x, y = rng.randint(0, 200), rng.randint(0, 200)
            kind = rng.choice(["box", "point", "ignore", "background"])
            sku = rng.choice(["hot160", "bbq150", None])
            if kind == "box":
                units.append(Unit((x, y, 30, 60), None, sku, True))
            elif kind == "point":
                units.append(Unit(None, (float(x), float(y)), sku, True))
            elif kind == "ignore":
                units.append(Unit((x, y, 30, 60), None, None, False, ignore=True))
            else:
                units.append(Unit((x, y, 30, 60), None, None, False))
        boxes = [
            ((rng.randint(0, 200), rng.randint(0, 200), 30, 60), rng.random(), rng.choice(["hot160", "bbq150"]))
            for _ in range(rng.randint(0, 6))
        ]
        cans, extra = match_cans(boxes, units)
        gate = match(boxes, units)
        truth = [x for x in units if x.can]
        assert sum(found for found, _ in cans) == gate["found"] and len(cans) == gate["cans"]
        assert sorted(extra) == sorted(gate["extra"])
        right = sum(f and c.sku is not None and n == c.sku for (f, n), c in zip(cans, truth, strict=True))
        assert right == gate["flavour_right"]


def test_score_gives_one_row_per_can_and_per_frame():
    records = [
        rec("CAP-S01-20261204-100000", [u(box=[0, 0, 40, 40], tier="lower", visible="partial", tags=["x"]),
                                        u(box=[100, 0, 40, 40], sku="bbq150")], tags=["g"]),
        rec("CAP-S01-20261204-230000", [], tags=["night"]),
        rec("CAP-S01-20261208-120000", [], complete=False),  # not labelled yet: in no number
    ]  # fmt: skip
    boxes = {
        "CAP-S01-20261204-100000": [[10, 10, 10, 10, 0.9, "bbq150"], [300, 300, 10, 10, 0.5, "hot160"]],
        "CAP-S01-20261204-230000": [[5, 5, 10, 10, 0.3, "hot160"]],
    }
    cans, frames = score(records, boxes)
    assert cans == [
        Can("CAP-S01-20261204-100000", "2026-12-04", 10, "seg-20261204-001", "dev", "hot160", "lower", "partial",
            ("g", "x"), True, "bbq150"),
        Can("CAP-S01-20261204-100000", "2026-12-04", 10, "seg-20261204-001", "dev", "bbq150", None, None,
            ("g",), False, None),
    ]  # fmt: skip
    day, night = frames
    assert (day["complete"], day["empty"], day["extra"], day["named"]) == (True, False, 1, 2)
    assert day["counts"] == {"bbq150": [1, 1], "hot160": [1, 1]}
    assert (night["empty"], night["extra"], night["named"], night["tags"]) == (True, 1, 1, ("night",))


def test_a_missing_prediction_stops_the_scoring():
    records = [rec("CAP-S01-20261204-100000", [u(box=[0, 0, 40, 40])]), rec("CAP-S01-20261204-100500", [])]
    with pytest.raises(ValueError, match="1 of 2 benchmark frames have no prediction"):
        score(records, {"CAP-S01-20261204-100000": []})


def test_unit_of_makes_the_gate_unit():
    assert unit_of(u(box=[1, 2, 3, 4])) == Unit((1, 2, 3, 4), None, "hot160", True, False)
    assert unit_of(u(point=[5, 6], sku=None)) == Unit(None, (5.0, 6.0), None, True, False)
```

- [ ] **Step 2: Chạy, FAIL (`ModuleNotFoundError`).**

- [ ] **Step 3: Viết phần lõi của `bench_eval.py`.**
  - `match_cans` đi đúng vòng lặp của `slide_gate.match` (box theo độ tin cậy giảm dần; lon tự do mà `_takes` nhận; chọn lon gần tâm box nhất; box không nhận lon nào và không nằm trên đơn vị `ignore` là box thừa), chỉ khác ở chỗ ghi lại theo từng lon.
  - `score`: record `complete` sai và không có đơn vị thì bỏ qua (không cần dự đoán, không vào số nào). Các record còn lại mà thiếu trong `boxes`: `ValueError(f"{thiếu} of {tổng} benchmark frames have no prediction")`, kiểm trước khi chấm. `Can.tags` là tag của record rồi tag của đơn vị. `named` của hàng khung là số box có tên; `counts[sku] = [số box mang tên đó, số lon có vị đó]`, mọi vị xuất hiện ở một trong hai phía.

- [ ] **Step 4: Chạy test, PASS; chạy ruff.**

- [ ] **Step 5: Commit** — `Bench: per-can scoring with the gate's matching rule`.

---

### Task 4: Bảng lát cắt, so ghép cặp, nhiễu seed (`bench_eval.py`, phần bảng)

**Files:**
- Modify: `training/store_view/bench_eval.py`
- Test: `tests/test_store_view_bench_tables.py`

**Interfaces:**
- Consumes: `Can`, `score` (Task 3); `wilson`, `icc`, `effective_n`, `ratio_ci`, `sign_flip_p`, `MIN_CLUSTERS`, `DEFAULT_ICC` (Task 1).
- Produces:
  - `HOUR_BANDS = (("morning", 5, 9), ("midday", 10, 14), ("afternoon", 15, 17), ("evening", 18, 23))`
  - `slices_of(can: Can) -> list[str]` — `"all"`, `"set:<set>"`, `"tier:<tier>"` khi có, `"hours:<band>"` khi giờ thuộc một khung, `"tag:<tag>"` cho mỗi tag.
  - `slice_row(cans: list[Can]) -> dict` — khoá: `days, episodes, cans, found, recall, ci, icc, icc_estimated, visible_cans, visible_found, flavour_known, flavour_right, descriptive`.
  - `table(cans: list[Can]) -> dict[str, dict]` — `"all"` đứng đầu, các lát còn lại theo thứ tự chữ cái.
  - `compare(a: list[Can], b: list[Can]) -> dict[str, dict]` — mỗi lát: `days, episodes, cans, diff, ci, p, gained, lost, descriptive, verdict`.
  - `frames_summary(rows: list[dict]) -> dict` — `complete_frames, extra_per_frame, empty_frames, named_per_100_empty, count_mae, within_one`.
  - `seed_spread(tables: list[dict[str, dict]]) -> dict[str, dict]` — mỗi lát: `runs, recall_mean, recall_min, recall_max, recall_sd, flavour_mean, flavour_min, flavour_max, flavour_sd`.
  - `markdown(title: str, table: dict[str, dict]) -> str`
  - `main(argv: list[str] | None = None) -> int` — `table --bench B --pred P [--out DIR]`, `compare --bench B --a P1 --b P2 [--out DIR]`, `seeds --bench B --pred P1 P2 ... [--out DIR]`. Tệp dự đoán: `{"name", "seed", "boxes"}`.

- [ ] **Step 1: Viết test**

```python
import json

import pytest
from pytest import approx

from training.store_view.bench_eval import (
    Can, compare, frames_summary, main, markdown, seed_spread, slice_row, slices_of, table,
)  # fmt: skip


def cans(episodes, per=10, found=10, tier=None, tags=(), hour=10, sku="hot160", named="hot160"):
    """`episodes` episodes on as many days, `per` cans each, the first `found` of each found."""
    return [
        Can(f"CAP-S01-202612{d + 1:02d}-100000", f"2026-12-{d + 1:02d}", hour, f"seg-{d}", "dev", sku, tier, None,
            tuple(tags), k < found, named if k < found else None)
        for d in range(episodes)
        for k in range(per)
    ]  # fmt: skip


def test_slices_of_one_can():
    can = Can("c", "2026-12-04", 19, "e", "sealed", "hot160", "lower", "partial", ("moved", "g"), True, "hot160")
    assert slices_of(can) == ["all", "set:sealed", "tier:lower", "hours:evening", "tag:moved", "tag:g"]
    assert "hours:" not in " ".join(slices_of(Can("c", "d", 2, "e", "dev", None, None, None, (), False, None)))


def test_slice_row_counts_and_flags():
    row = slice_row(cans(6, found=5))
    assert (row["days"], row["episodes"], row["cans"], row["found"]) == (6, 6, 60, 30)
    assert row["recall"] == approx(0.5) and row["descriptive"] is False
    assert row["icc_estimated"] is True and row["icc"] == 0.0  # every episode finds the same share
    assert row["ci"][0] < 0.5 < row["ci"][1]
    assert (row["flavour_known"], row["flavour_right"]) == (30, 30)
    few = slice_row(cans(5, found=5))
    assert few["descriptive"] is True and few["icc_estimated"] is False and few["icc"] == 0.2
    wide, narrow = few["ci"], slice_row(cans(6, found=5))["ci"]
    assert wide[1] - wide[0] > narrow[1] - narrow[0]  # the assumed ICC shrinks the sample
    assert slice_row([])["recall"] is None and slice_row([])["ci"] is None


def test_hidden_cans_are_left_out_of_the_visible_numbers():
    seen = cans(1, per=4, found=2)
    hidden = [Can("c", "2026-12-01", 10, "seg-0", "dev", "hot160", "lower", "hidden", (), False, None)] * 2
    row = slice_row(seen + hidden)
    assert (row["cans"], row["visible_cans"], row["visible_found"]) == (6, 4, 2)


def test_table_puts_all_first_then_the_names_in_order():
    names = list(table(cans(2, tier="lower", tags=["b"]) + cans(2, tier="upper", tags=["a"])))
    assert names == ["all", "hours:midday", "set:dev", "tag:a", "tag:b", "tier:lower", "tier:upper"]


def test_compare_on_six_episodes_gives_a_verdict():
    out = compare(cans(6, found=10), cans(6, found=5))["all"]
    assert out["diff"] == approx(0.5) and out["p"] == approx(2 / 64)
    assert (out["gained"], out["lost"], out["descriptive"], out["verdict"]) == (30, 0, False, "a better")
    assert out["ci"] == approx((0.5, 0.5))
    assert compare(cans(6, found=5), cans(6, found=10))["all"]["verdict"] == "b better"
    assert compare(cans(6, found=5), cans(6, found=5))["all"]["verdict"] == "no difference shown"


def test_compare_on_five_episodes_is_descriptive_only():
    out = compare(cans(5, found=10), cans(5, found=5))["all"]
    assert out["descriptive"] is True and out["verdict"] == "descriptive"


def test_compare_refuses_two_different_benchmarks():
    with pytest.raises(ValueError, match="not on the same benchmark"):
        compare(cans(6), cans(5))


def frame(extra=0, named=0, counts=None, complete=True, empty=False):
    return {"capture_id": "c", "day": "d", "hour": 10, "episode": "e", "set": "dev", "tags": (), "complete": complete,
            "empty": empty, "extra": extra, "named": named, "counts": counts or {}}  # fmt: skip


def test_frames_summary():
    rows = [
        frame(extra=1, named=3, counts={"hot160": [3, 2], "bbq150": [0, 2]}),
        frame(extra=0, named=2, counts={"hot160": [2, 2]}),
        frame(named=2, empty=True),
        frame(named=0, empty=True),
        frame(extra=9, named=9, complete=False),
    ]
    out = frames_summary(rows)
    assert (out["complete_frames"], out["empty_frames"]) == (4, 2)
    assert out["extra_per_frame"] == approx(0.5)  # complete frames that hold cans
    assert out["named_per_100_empty"] == approx(100.0)
    assert out["count_mae"] == {"bbq150": approx(1.0), "hot160": approx(0.5)}
    assert out["within_one"] == approx(3 / 4)  # (frame, flavour) pairs: |3-2|, |0-2|, |2-2|, |0-0|
    assert frames_summary([])["extra_per_frame"] is None and frames_summary([])["within_one"] is None


def test_seed_spread():
    runs = [table(cans(6, found=f)) for f in (4, 5, 6)]
    out = seed_spread(runs)["all"]
    assert (out["runs"], out["recall_min"], out["recall_max"]) == (3, approx(0.4), approx(0.6))
    assert out["recall_mean"] == approx(0.5) and out["recall_sd"] == approx(0.1)
    assert seed_spread(runs[:1])["all"]["recall_sd"] == 0.0


def test_markdown_marks_descriptive_slices():
    text = markdown("v4", table(cans(5, found=5)))
    assert "v4" in text and "descriptive" in text and "| all |" in text


def test_commands_write_json_and_markdown(tmp_path):
    record = {"capture_id": "CAP-S01-20261204-100000", "day": "2026-12-04", "hour": 10, "episode": "e", "set": "dev",
              "source": "t", "complete": True, "tags": [], "file": None, "sha256": None,
              "units": [{"box": [0, 0, 40, 40], "point": None, "sku": "hot160", "can": True, "ignore": False,
                         "tier": None, "visible": None, "tags": []}]}  # fmt: skip
    bench = tmp_path / "bench.json"
    bench.write_text(json.dumps({"version": 1, "camera": "CAM-S01-A", "records": [record]}), encoding="utf-8")
    preds = []
    for name, rows in (("a", [[10, 10, 10, 10, 0.9, "hot160"]]), ("b", [])):
        p = tmp_path / f"{name}.json"
        p.write_text(json.dumps({"name": name, "seed": 1, "boxes": {record["capture_id"]: rows}}), encoding="utf-8")
        preds.append(str(p))
    out = tmp_path / "out"
    assert main(["table", "--bench", str(bench), "--pred", preds[0], "--out", str(out)]) == 0
    assert json.loads((out / "table-a.json").read_text(encoding="utf-8"))["slices"]["all"]["found"] == 1
    assert (out / "table-a.md").is_file()
    assert main(["compare", "--bench", str(bench), "--a", preds[0], "--b", preds[1], "--out", str(out)]) == 0
    assert json.loads((out / "compare-a-b.json").read_text(encoding="utf-8"))["all"]["gained"] == 1
    assert main(["seeds", "--bench", str(bench), "--pred", *preds, "--out", str(out)]) == 0
    assert json.loads((out / "seeds.json").read_text(encoding="utf-8"))["all"]["runs"] == 2
```

- [ ] **Step 2: Chạy, FAIL (`ImportError`).**

- [ ] **Step 3: Viết phần bảng.**
  - `slice_row`: cụm là đoạn. `icc` ước lượng bằng `bench_stats.icc` trên `(số tìm thấy, số lon)` của từng đoạn khi có từ `MIN_CLUSTERS` đoạn và kết quả khác `None`; ngược lại `DEFAULT_ICC` với `icc_estimated` sai. `ci = wilson(recall × n_eff, n_eff)`. `descriptive` khi số đoạn hoặc số ngày dưới `MIN_CLUSTERS`. Vị: trong các lon tìm thấy có `sku` đã biết, đúng khi `named == sku`. "Thấy được": `visible != "hidden"`.
  - `compare`: hai danh sách phải cùng độ dài và cùng `(capture_id, sku, tier, tags)` theo từng vị trí, không thì `ValueError("the two runs are not on the same benchmark")`. Mỗi lát: theo đoạn `d_i = tìm thấy của a − của b`, `n_i`; `diff = Σd/Σn`; `ci = ratio_ci([(d_i, n_i)])`; `p = sign_flip_p([d_i])`; `verdict`: `"descriptive"` khi `descriptive`, `"a better"` khi cận dưới của `ci` lớn hơn 0, `"b better"` khi cận trên nhỏ hơn 0, còn lại `"no difference shown"`.
  - `frames_summary`: `extra_per_frame` trên khung `complete` có lon; `named_per_100_empty` trên khung trống; `count_mae[sku]` là trung bình `|model − truth|` trên khung `complete` có lon (vị vắng ở một khung tính `[0, 0]`), `within_one` là tỷ lệ cặp khung–vị lệch không quá 1, trên mọi vị xuất hiện ở ít nhất một khung như vậy.
  - `seed_spread`: chỉ các lát có ở mọi bảng; độ lệch chuẩn mẫu (chia `n − 1`), `0.0` khi một lần chạy; `flavour` là `flavour_right / flavour_known`, bỏ qua lần chạy không có lon nào đã biết vị.
  - `main`: ghi `table-<name>.json` (`{"name", "seed", "slices", "frames"}`) và `.md`; `compare-<a>-<b>.json` và `.md`; `seeds.json` và `.md`. Không có `--out` thì in Markdown ra màn hình. Trả 0.

- [ ] **Step 4: Chạy cả hai tệp test của `bench_eval`, PASS; chạy ruff.**

- [ ] **Step 5: Commit** — `Bench: slice tables with intervals, paired comparison by episode, seed spread`.

---

### Task 5: Chạy model trên bộ đo (`bench_predict.py`)

**Files:**
- Create: `training/store_view/bench_predict.py`
- Test: `tests/test_store_view_bench_predict.py`

**Interfaces:**
- Consumes: `slide_gate.release_env`, `slide_gate._pipeline`, `slide_gate._slide_boxes`; `milk.release.load_release`, `milk.config.read_env_file` (như `slide_gate.run` dùng, dòng 455–476).
- Produces:
  - `locate(record: dict, roots: list[Path]) -> Path | None` — `<root>/<file>` khi record có `file`, ngược lại `<root>/<day>/<capture_id>.jpg`; gốc đầu tiên có tệp.
  - `to_rows(boxes: list[tuple[tuple, float, str]]) -> list[list]` — `[x, y, w, h, conf làm tròn 4 chữ số, sku]`.
  - `predict(records: list[dict], roots: list[Path], detect: Callable[[np.ndarray], list[tuple[tuple, float, str]]]) -> dict[str, list[list]]`
  - `main(argv: list[str] | None = None) -> int` — `--bench B --frames-root R [--frames-root R2] --live-release REL.json --env-file worker.env [--weights W] --name NAME [--seed N] --out pred.json`.

- [ ] **Step 1: Viết test**

```python
import hashlib

import cv2
import numpy as np
import pytest

from training.store_view.bench_predict import locate, predict, to_rows


def rec(cid, file=None, sha=None, day="2026-12-04"):
    return {"capture_id": cid, "day": day, "file": file, "sha256": sha, "complete": True, "units": []}


def write(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    cv2.imwrite(str(path), np.full((8, 8, 3), value, np.uint8))
    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_locate_tries_the_named_file_then_the_day_folder(tmp_path):
    a, b = tmp_path / "a", tmp_path / "b"
    write(b / "x.jpg", 1)
    write(a / "2026-12-04" / "CAP-1.jpg", 2)
    assert locate(rec("CAP-9", file="x.jpg"), [a, b]) == b / "x.jpg"
    assert locate(rec("CAP-1"), [a, b]) == a / "2026-12-04" / "CAP-1.jpg"
    assert locate(rec("CAP-2"), [a, b]) is None


def test_predict_reads_every_record_once(tmp_path):
    sha = write(tmp_path / "x.jpg", 7)
    write(tmp_path / "2026-12-04" / "CAP-2.jpg", 9)
    seen = []

    def detect(image):
        seen.append(int(image[0, 0, 0]))
        return [((1, 2, 3, 4), 0.123456, "hot160")]

    out = predict([rec("CAP-1", file="x.jpg", sha=sha), rec("CAP-2")], [tmp_path], detect)
    assert out == {"CAP-1": [[1, 2, 3, 4, 0.1235, "hot160"]], "CAP-2": [[1, 2, 3, 4, 0.1235, "hot160"]]}
    assert len(seen) == 2


def test_a_missing_or_different_frame_stops_before_the_model_runs(tmp_path):
    write(tmp_path / "x.jpg", 7)
    calls = []
    with pytest.raises(ValueError, match="1 of 2 benchmark frames not found"):
        predict([rec("CAP-1", file="x.jpg"), rec("CAP-2")], [tmp_path], calls.append)
    with pytest.raises(ValueError, match="CAP-1: the file is not the benchmark's frame"):
        predict([rec("CAP-1", file="x.jpg", sha="00")], [tmp_path], calls.append)
    assert calls == []


def test_to_rows():
    assert to_rows([((1, 2, 3, 4), 0.98765, "bbq150")]) == [[1, 2, 3, 4, 0.9877, "bbq150"]]
```

- [ ] **Step 2: Chạy, FAIL (`ModuleNotFoundError`).**

- [ ] **Step 3: Viết `bench_predict.py`.**
  - `predict`: lượt một tìm và kiểm mã băm mọi record (kể cả record chưa có nhãn: dự đoán của chúng dùng khi gán nhãn sau); thiếu tệp thì `ValueError(f"{n} of {m} benchmark frames not found")`; mã băm khác thì `ValueError(f"{capture_id}: the file is not the benchmark's frame")`. Lượt hai mới đọc ảnh bằng `cv2.imread` và gọi `detect`; ảnh không đọc được cũng là `ValueError` nêu mã khung.
  - `main` dựng `detect` đúng như cổng: thêm thư mục `server` vào `sys.path`; `live = load_release(args.live_release.parent.parent, args.live_release.parent.name)`; có `--weights` thì `replace(live, env={**live.env, "MILK_SLIDE_WEIGHTS": str(args.weights.resolve())})`; `pipe = _pipeline(release_env(read_env_file(str(args.env_file)), release))`; `detect = lambda image: _slide_boxes(pipe.detect(image))`. Ghi `{"name", "seed", "release": live.id, "weights": đường dẫn hoặc None, "weights_sha256": mã băm của tệp trọng số hoặc None, "boxes"}`. In số khung và tổng số box; không in biến môi trường nào. `main` không có test (cần GPU và bản phát hành); nó được chạy thật ở việc vận hành V1.

- [ ] **Step 4: Chạy test, PASS; chạy ruff.**

- [ ] **Step 5: Commit** — `Bench: run a release over the benchmark through the worker's counting path`.

---

### Task 6: Chọn khung để gán nhãn (`bench_pick.py`)

**Files:**
- Create: `training/store_view/bench_pick.py`
- Test: `tests/test_store_view_bench_pick.py`

**Interfaces:**
- Consumes: `bench_manifest.day_hour`; `day_segments.load_all(folder, usable_only=False)`; `days.json` của thư mục đoạn (`{"YYYYMMDD": {"usable": bool}}`); `manifest.jsonl` của thư mục camera (`capture_id`, `path` dạng `YYYY-MM-DD/<id>.jpg`).
- Produces:
  - `DARK_RATIO = 0.6`
  - `luma(grey: np.ndarray, region: tuple[int, int, int, int]) -> float` — mức xám trung bình của vùng `(x0, y0, x1, y1)`.
  - `pick(segments: list[dict], lumas: dict[str, float], taken: set[str], moved_days: set[str]) -> list[dict]` — hàng `{"capture_id", "episode", "day", "hour", "luma", "why", "tags"}`.
  - `main(argv: list[str] | None = None) -> int` — `--frames CAMERA_DIR --segments DAYS_DIR --region x0,y0,x1,y1 --days D1,D2 [--bench bench.json] --out picks.json`.

- [ ] **Step 1: Viết test**

```python
import numpy as np

from training.store_view.bench_pick import luma, pick


def seg(n, members, kind="day", day="20261204"):
    return {"id": f"seg-{day}-{n:03d}", "kind": kind, "members": members}


IDS = [f"CAP-S01-20261204-1{k}0000" for k in range(5)]


def test_luma_is_the_mean_of_the_region():
    grey = np.zeros((10, 10), np.uint8)
    grey[2:4, 2:6] = 200
    assert luma(grey, (2, 2, 6, 4)) == 200.0 and luma(grey, (0, 0, 10, 10)) == 16.0


def test_one_frame_of_median_brightness_per_episode():
    rows = pick([seg(1, IDS[:3])], dict(zip(IDS, [100.0, 90.0, 80.0, 0, 0], strict=True)), set(), set())
    assert [(r["capture_id"], r["why"]) for r in rows] == [(IDS[1], "median")]
    assert rows[0] == {"capture_id": IDS[1], "episode": "seg-20261204-001", "day": "2026-12-04", "hour": 11,
                       "luma": 90.0, "why": "median", "tags": []}  # fmt: skip


def test_the_darkest_frame_is_added_when_far_darker():
    lumas = dict(zip(IDS, [100.0, 90.0, 50.0, 95.0, 85.0], strict=True))
    rows = pick([seg(1, IDS)], lumas, set(), set())
    assert [(r["capture_id"], r["why"]) for r in rows] == [(IDS[1], "median"), (IDS[2], "dark")]  # 50 < 0.6 x 90
    assert len(pick([seg(1, IDS)], {**lumas, IDS[2]: 60.0}, set(), set())) == 1  # 60 is not below 0.6 x 90


def test_taken_frames_other_kinds_and_unread_frames_are_skipped():
    lumas = dict(zip(IDS, [100.0, 90.0, 80.0, 70.0, 60.0], strict=True))
    assert pick([seg(1, IDS[:3], kind="transient"), seg(2, IDS[:3], kind="negative")], lumas, set(), set()) == []
    rows = pick([seg(1, IDS[:3])], lumas, {IDS[1]}, set())
    assert [r["capture_id"] for r in rows] == [IDS[2]]  # of 80 and 100 the lower median is 80
    assert pick([seg(1, ["CAP-S01-20261204-190000"])], lumas, set(), set()) == []  # no brightness read for it


def test_an_episode_of_a_day_the_display_moved_is_tagged():
    lumas = dict(zip(IDS, [100.0] * 5, strict=True))
    assert pick([seg(1, IDS[:1])], lumas, set(), {"2026-12-04"})[0]["tags"] == ["moved"]
```

- [ ] **Step 2: Chạy, FAIL (`ModuleNotFoundError`).**

- [ ] **Step 3: Viết `bench_pick.py`.**
  - `pick`: chỉ đoạn `kind == "day"`, theo thứ tự danh sách. Ứng viên là thành viên có trong `lumas` và không thuộc `taken`; không còn ai thì bỏ đoạn. Xếp theo `(luma, capture_id)`; khung "median" ở vị trí `(n − 1) // 2`; khung "dark" là khung đầu danh sách khi nó khác khung median và `luma < DARK_RATIO × luma của khung median`. `luma` làm tròn một chữ số. `tags` là `["moved"]` khi ngày của đoạn thuộc `moved_days`.
  - `main`: đọc `manifest.jsonl`, giữ các hàng của `--days`; đoạn của các ngày đó; đọc từng khung thành viên bằng `cv2.imread(path, cv2.IMREAD_REDUCED_GRAYSCALE_2)` và tính `luma` trên vùng chia đôi; `moved_days` là các ngày `days.json` ghi `usable` sai; `taken` là mã khung của `--bench`. Ghi `{"region", "days", "picks": [...]}`; in số khung theo ngày và theo `why`. Trả 0.

- [ ] **Step 4: Chạy test, PASS; chạy ruff.**

- [ ] **Step 5: Commit** — `Bench: pick one frame per episode and light condition for labelling`.

---

### Task 7: Bản sao làm hỏng có kiểm soát (`bench_corrupt.py`)

**Files:**
- Create: `training/store_view/bench_corrupt.py`
- Test: `tests/test_store_view_bench_corrupt.py`

**Interfaces:**
- Consumes: `bench_predict.locate`; record của Task 2.
- Produces:
  - `FAMILIES = ("gamma_dark", "low_contrast", "warm", "cool", "blur", "noise", "jpeg", "shadow")`
  - `HELD_OUT = ("jpeg", "shadow")` — không bao giờ dùng làm augmentation lúc train.
  - `LEVELS = {"gamma_dark": (1.5, 2.2, 3.0), "low_contrast": (0.7, 0.5, 0.35), "warm": (0.10, 0.20, 0.30), "cool": (0.10, 0.20, 0.30), "blur": (1.0, 2.0, 3.0), "noise": (8, 16, 24), "jpeg": (40, 25, 15), "shadow": (0.5, 0.35, 0.25)}`
  - `corrupt(image: np.ndarray, family: str, level: int, seed: int = 0) -> np.ndarray` — ảnh BGR `uint8` vào, cùng kích thước và kiểu ra; `level` 1–3.
  - `corrupted_records(records: list[dict]) -> list[dict]`
  - `main(argv: list[str] | None = None) -> int` — `--bench B --frames-root R [--frames-root R2] --out DIR`.

- [ ] **Step 1: Viết test**

```python
import numpy as np
import pytest

from training.store_view.bench_corrupt import FAMILIES, HELD_OUT, LEVELS, corrupt, corrupted_records

RNG = np.random.default_rng(5)
IMAGE = RNG.integers(40, 200, size=(60, 80, 3), dtype=np.uint8)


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


def test_unknown_family_or_level_is_an_error():
    with pytest.raises(ValueError):
        corrupt(IMAGE, "fog", 1)
    for level in (0, 4):
        with pytest.raises(ValueError):
            corrupt(IMAGE, "blur", level)


def test_corrupted_records_copy_complete_dev_frames_only():
    def rec(cid, complete=True, which="dev"):
        return {"capture_id": cid, "day": "2026-12-04", "hour": 10, "episode": "e", "set": which, "source": "t",
                "complete": complete, "tags": ["g"], "file": f"{cid}.jpg", "sha256": "ab", "units": [{"sku": "x"}]}  # fmt: skip

    out = corrupted_records([rec("CAP-1"), rec("CAP-2", complete=False), rec("CAP-3", which="sealed")])
    assert len(out) == len(FAMILIES) * 3
    first = out[0]
    assert first["capture_id"] == "CAP-1~gamma_dark-1" and first["file"] == "gamma_dark-1/CAP-1.jpg"
    assert first["sha256"] is None and first["tags"] == ["g", "corrupt:gamma_dark-1"]
    assert (first["episode"], first["day"], first["units"]) == ("e", "2026-12-04", [{"sku": "x"}])
```

- [ ] **Step 2: Chạy, FAIL (`ModuleNotFoundError`).**

- [ ] **Step 3: Viết `bench_corrupt.py`.** Định nghĩa từng họ (mọi kết quả cắt về 0–255, làm tròn, `uint8`):
  - `gamma_dark`: `255 × (x / 255) ^ g`.
  - `low_contrast`: `mean + k × (x − mean)`, `mean` là trung bình của cả ảnh.
  - `warm`: kênh đỏ (chỉ số 2) `× (1 + a)`, kênh xanh dương (chỉ số 0) `× (1 − a)`; `cool` ngược lại; kênh xanh lá giữ nguyên.
  - `blur`: `cv2.GaussianBlur(image, (0, 0), sigma)`.
  - `noise`: cộng nhiễu chuẩn độ lệch `sigma` từ `np.random.default_rng(seed)`.
  - `jpeg`: `cv2.imencode(".jpg", image, [cv2.IMWRITE_JPEG_QUALITY, q])` rồi `cv2.imdecode`.
  - `shadow`: nhân hệ số `f` cho các pixel nằm dưới đường thẳng từ `(0, 0.35 × H)` tới `(W, 0.65 × H)` (pixel `(x, y)` ở dưới khi `y > 0.35 × H + 0.30 × H × x / W`).
  - `corrupted_records`: chỉ record `complete` của tập `dev`; với mỗi record, theo thứ tự `FAMILIES` rồi mức 1–3, một bản sao có `capture_id` `"<id>~<họ>-<mức>"`, `file` `"<họ>-<mức>/<id>.jpg"`, `sha256` `None`, thêm tag `"corrupt:<họ>-<mức>"`; các trường khác giữ nguyên.
  - `main`: tìm khung gốc bằng `locate`, ghi ảnh hỏng vào `<out>/<file>` (JPEG chất lượng 95; `seed` của `noise` lấy từ 8 chữ số hex đầu của SHA-256 của mã khung), ghi `<out>/bench-corrupt.json` cùng dạng tệp bộ đo. Trả 0.

- [ ] **Step 4: Chạy test, PASS; chạy cả bộ test của repo và ruff.**

- [ ] **Step 5: Commit** — `Bench: controlled corruption copies of the labelled frames`.

---

> Bổ sung ngày 09/12 sau lần review toàn nhánh: một đợt sửa (commit ef45d53, ceba606, 750192e, 8c0b851) đổi các luật sau so với phần Task 2–7 ở trên; chỗ nào khác nhau thì luật dưới đây thắng, và spec mục 4 đã được viết lại theo chúng.
>
> - `compare`: thêm `p_days` (đổi dấu trên tổng hiệu từng ngày); kết luận hơn/kém cần khoảng không chứa 0 và `p < 0.05` và `p_days < 0.05`; hàng "chỉ mô tả" có `ci` là `None`; `compare([], [])` trả `{}`.
> - `slice_row`: ICC dùng là `max(ước lượng, DEFAULT_ICC)`; thêm `fallback_cans`; `visible_*` là `None` khi không lon nào có `visible`.
> - `table`, `compare`, `seeds` chỉ chấm tập `dev`; `--sealed` chấm tập `sealed` và thêm `-sealed` vào tên tệp; không còn lát cắt `set:`.
> - `score(records, boxes, region=None)`: box thừa và sai số đếm tính trong `region` trên khung có lon; khung trống tính cả khung; khung có lon chưa rõ vị không vào sai số đếm; `frames_summary` trả kèm số khung, đoạn, ngày.
> - Tệp bộ đo có thêm `region`, `sealed_days`, `train_days`; mọi lệnh đọc qua `bench_manifest.load`; `validate` báo thêm một ảnh dưới hai mã, khoá thiếu, giá trị không phải bool.
> - `import-team` bỏ khung của ngày giữ riêng; mỗi record mang `train-day` hoặc `not-train-day`; `parse_days` kiểm ngày.
> - `bench_predict`: `check_frames` chạy trước khi nạp model; tệp dự đoán ghi `release`, `weights`, `bench_sha256`, `frames`.
> - Mọi tệp JSON kết quả ghi nguồn gốc (`bench`, `pred`).

> Bổ sung ngày 09/12 sau quyết định của hoang ("1 agent chạy"): các khung của `picks.json` được một lượt agent gán nhãn ngoài pipeline; Task 8 đưa tệp nhãn đó vào bộ đo.

### Task 8: labels of freshly labelled frames into the benchmark file (`bench_manifest.py`)

**Why:** the benchmark file can only be made by `import-team`. `record()` was kept for later imports, but no command
uses it, so the labels of the picked frames (125 frames of 02–08/12, labelled by a one-off agent pass) have no way
in. The same command must take the corrected labels again after a person has checked a frame.

**Files:**
- Modify: `training/store_view/bench_manifest.py`
- Test: `tests/test_store_view_bench_manifest.py` (add tests; every existing test stays as it is and stays green)

**The labels file** (JSON, written outside the repository):

```json
{
  "source": "agent-20261209",
  "records": [
    {
      "capture_id": "CAP-S01-20261204-120011",
      "sha256": "<hex or null>",
      "file": null,
      "complete": false,
      "tags": ["moved"],
      "units": [
        {"box": [980, 210, 66, 92], "point": null, "sku": "original145", "can": true, "ignore": false,
         "tier": "upper", "visible": "clear", "tags": ["agent-box"]},
        {"box": null, "point": [1085, 566], "sku": null, "can": true, "ignore": false}
      ]
    }
  ]
}
```

**Rules:**
1. New function `add_labels(manifest: dict, labels: dict, segments: list[dict], replace: bool = False) -> dict`.
   It returns a new manifest (the argument is not changed): the header keys as they are, the old records in their
   order, then the new records in the labels file's order.
2. A new record is built with `record()`: `sealed_days` is the manifest's own list, `source` is the labels file's
   `source`, `complete`, `file` and `sha256` come from the labels record (`file` and `sha256` default to `None`).
   Its `tags` are the labels record's `tags` (default `[]`), then exactly one exposure tag from
   `_exposure(capture_id, day, set(manifest["train_days"]))`; a labels record that already carries `train-day` or
   `not-train-day` has that tag dropped first, so a record never carries two.
3. Each unit is written with every key of `UNIT_KEYS`: `tier` and `visible` default to `None`, `tags` to `[]`; the
   other five keys are copied as they are (a missing one is left missing, so `validate` reports it).
4. A capture id that the manifest already holds: with `replace` false it is a
   `ValueError("<id> is already in the benchmark (source <source of the old record>)")`. With `replace` true the old
   record is replaced at its own position when its `source` equals the labels file's `source`; when the sources
   differ it is a `ValueError("<id> belongs to source <old source>, not <new source>")`. A capture id listed twice in
   the labels file is a `ValueError("<id> is listed twice in the labels file")`.
5. The labels file must have a non-empty string `source` (`ValueError("the labels file has no source")`) and a list
   `records`; each record must have `capture_id`, a bool `complete` and a list `units`
   (`ValueError("labels record <index>: missing or wrong <key>")`, the first key in that order that fails).
6. New command:
   `python -m training.store_view.bench_manifest add-labels --bench B.json --labels L.json --segments DAYS_DIR --out B2.json [--replace]`.
   It reads the benchmark through `load`, the segments with `load_all(args.segments, usable_only=False)`, calls
   `add_labels`, runs `validate` on the result and, when it is sound, writes `--out` (UTF-8, `indent=1`,
   `ensure_ascii=False`) and prints `added <n> frames, <m> cans (replaced <k>)` followed by the lines of
   `_summary`. `--out` may be the same path as `--bench`. A `ValueError` from `load` or `add_labels`, or any
   problem from `validate`, is printed, the command returns 1 and writes nothing.
7. The module docstring names the new command beside `import-team`.

**Tests to add (names exact):**
- `test_add_labels_appends_records_with_set_episode_and_exposure`: a manifest with `sealed_days`
  `["2026-12-03"]`, `train_days` `["2026-11-23"]` and one team record; labels for a frame of 2026-12-03 and one of
  2026-12-04: the first is `sealed`, the second `dev`; each has the episode of the segment that lists it; each ends
  its tags with `not-train-day` after the labels' own tags; `source` is the file's; a unit given without `tier`,
  `visible` and `tags` has `None`, `None`, `[]`; the argument manifest still has one record.
- `test_add_labels_never_gives_two_exposure_tags`: a labels record whose tags hold `train-day` on a day that is not
  a training day ends with the single tag `not-train-day`.
- `test_add_labels_refuses_a_frame_already_in_the_benchmark`: the message holds the id and the old source.
- `test_add_labels_replaces_only_its_own_source`: with `replace` true a record of the same source is replaced at its
  position (the record after it stays after it); a record of another source raises; an id listed twice raises.
- `test_add_labels_refuses_a_labels_file_that_is_not_one`: no `source`; a record without `complete`; a record whose
  `units` is not a list.
- `test_add_labels_command_writes_the_file_and_prints_the_summary`: through `main`: returns 0, the written file
  passes `load`, the output holds `added 2 frames` and a `set dev:` line; running the same labels again into the
  written file returns 1 and leaves the file's bytes as they were; with `--replace` it returns 0 and prints
  `(replaced 2)`.

- [ ] Tests first (RED shown), then the implementation, ruff clean, commit
  `Bench: add freshly labelled frames to the benchmark file`.

---

### Task 9: the cast shadow falls across the benchmark region (`bench_corrupt.py`)

**Why:** in the first run of the corruption suite (09/12) the `shadow` family changed nothing: v3 found 275 of 374
cans on the clean frames and 275 / 275 / 276 under the three shadow strengths; v4real 325 and 325 / 326 / 327. The
shadow's edge is placed by the size of the frame (`y > 0.35 H + 0.30 H x / W`): on the 1920 x 1080 frame it runs at
y 540-600 where the Slide display stands, under the upper tier (y 150-450). The family measures nothing on this camera.

**Files:**
- Modify: `training/store_view/bench_corrupt.py`
- Test: `tests/test_store_view_bench_corrupt.py` (add tests; every existing test stays as it is and stays green)

**Rules**

1. `corrupt(image, family, level, seed=0, region=None)`. `region` is `(x0, y0, x1, y1)` in image pixels, or `None`.
   Only the `shadow` family uses it; the other families ignore it.
2. The shadow: take `(x0, y0, x1, y1)` = `region`, or `(0, 0, width, height)` when `region` is `None`, and
   `w = x1 - x0`, `h = y1 - y0`. Every pixel with `y > y0 + 0.35 * h + 0.30 * h * (x - x0) / w` is multiplied by the
   level's value: over the whole image, left and right of the region too (the edge is one straight line). With
   `region=None` the result is exactly today's (the existing shadow test is not changed and stays green).
3. `main` passes the bench file's `region` (a list of four numbers, or `None`) to `corrupt` for every copy.
4. The module docstring says that the shadow's edge crosses the benchmark's region (or the frame when the file has
   no region).

**Tests to add (exact names)**

- `test_shadow_edge_follows_the_region`: `flat = np.full((200, 200, 3), 200, np.uint8)`;
  `out = corrupt(flat, "shadow", 1, region=(100, 100, 200, 200))`. Then `out[110, 110, 0] == 200` (above the edge,
  which is at y 138 for x 110), `out[150, 110, 0] == 100` (below it), `out[90, 0, 0] == 200` and
  `out[120, 0, 0] == 100` (the same line goes on left of the region: y 105 at x 0).
- `test_region_changes_only_the_shadow`: for every family except `shadow` and level 2,
  `corrupt(IMAGE, family, 2, 7, region=(1, 1, 5, 5))` equals `corrupt(IMAGE, family, 2, 7)` (`np.array_equal`);
  if `IMAGE` in the test file is smaller than 6 x 6, use a region that fits inside it.
- `test_main_places_the_shadow_by_the_bench_region`: with the helpers of
  `test_main_writes_locatable_hashed_copies_in_a_valid_bench`, a bench whose `region` is the right half of the frame
  and a flat grey frame: after `main`, the written `shadow-1` copy is dark at a point that is below the region's edge
  but above the whole-frame edge, and unchanged above the region's edge (tolerance 3 grey levels, the copy is a JPEG).

- [ ] Tests first (RED shown), then the implementation, ruff clean, commit
  `Bench: the cast shadow crosses the benchmark region`.

> Bổ sung ngày 09/12 sau lần review Task 8–9 (khoảng 8c0b851..6ec9f2b): một lượt sửa, commit 20fa098. Chỗ nào khác phần Task ở trên thì luật dưới đây thắng; spec mục 4.2–4.4 và 4.6 đã viết theo chúng.
>
> - `bench_manifest.frames_fingerprint(records)`: sha256 của các cặp (mã khung, sha256 của ảnh) xếp theo mã khung; không phụ thuộc nhãn, tag, `complete` hay thứ tự record.
> - `bench_predict` ghi thêm `frames_sha256` (dấu vân tay của mọi record trong tệp bộ đo).
> - `bench_eval` (`table`, `compare`, `seeds`): trước khi chấm và trước khi ghi, từ chối mọi tệp dự đoán có `frames_sha256` khác dấu vân tay của tệp bộ đo; tệp cũ không có khoá này thì `bench_sha256` phải bằng mã băm của tệp; không có cả hai thì nhận. In `<tên>: made on other frames than this benchmark file; run bench_predict again` cho từng tệp lệch, trả 1.
> - `validate` báo thêm: `tags` của record hoặc của đơn vị không phải danh sách chữ; đơn vị không phải đối tượng; `tier` ngoài `upper`/`lower`/`None`; `visible` ngoài `clear`/`partial`/`hidden`/`None`; `box` không phải bốn số; `point` không phải hai số; `region` không phải `[x0, y0, x1, y1]` với `x0 < x1`, `y0 < y1`.
> - `add-labels`: tệp nhãn có `records` không phải danh sách thì báo "the labels file has no records"; cùng các luật hình dạng cho `tags` và đơn vị; ghi `--out` qua `<tên>.tmp` rồi `os.replace`.
> - `bench_corrupt.corrupt(..., region: Sequence[float] | None)`.

---

## Việc vận hành (controller làm, không giao cho agent xây)

Không việc nào dưới đây chạm vào bản clone đang chạy, thư mục của vòng, backend hay worker. Mọi thứ nằm trong `C:\Users\huyho\Datagent\_robust_bench\` trên HUYHOANG.

- [x] **V1. Bảng nền.** (09/12: chạy hai lần, lần hai bằng code đã sửa; khớp số của nhóm trên S1.) Lấy nhánh về `_robust_bench\milk_demo`. Chép bộ 238 khung của nhóm từ máy Long (chỉ đọc) vào `_robust_bench\team_20261209\`. Chạy `day_segments` cho mọi ngày của kho vào `_robust_bench\days` với vùng `860,100,1560,900` (một tệp `truth.json` rỗng `{}`). `import-team` với ngày giữ riêng của vòng và 8 ngày train của lần chạy 1507. `bench_predict` cho bản live (v3) và cho trọng số v4real; `table` cho từng bản, `compare` giữa hai bản. Đối chiếu với số của nhóm: v3 104/141 và v4real 134/141 trên S1 khi chạy toàn khung. Lệch thì tìm nguyên nhân trước khi dùng bộ đo.
- [x] **V2. Khung để gán nhãn.** (09/12: 125 khung; hoang chọn agent gán nhãn, nhãn vào bộ đo qua Task 8.) `bench_pick` trên các ngày 02–08/12 và các ngày giữ riêng. Báo hoang số khung theo ngày, theo điều kiện, và câu hỏi ai gán nhãn (spec mục 6).
- [x] **V3. Bản sao làm hỏng.** (09/12: chạy lần một xong, 3.840 bản của 160 khung; họ `shadow` không đổi gì vì mép bóng nằm dưới vùng lon -> Task 9, rồi chạy lại lúc 15:42–16:06. Lần hai: bóng phủ 144 trên 374 lon, và không model nào mất lon vì nó, trong khi bóng thật của tiệm (tag `actual_shadow`, 27 lon) là lát cắt tệ nhất: v3 0/27, v4real 9/27. Họ `shadow` được giữ làm cổng chặn thoái lui, không thay cho bóng thật.) `bench_corrupt` trên các khung `complete` của `dev`, rồi `bench_predict` và `table` cho hai bản trên bộ hỏng.
- [ ] **V4. Nhiễu seed (hoang cho phép ngày 09/12; tác vụ `milk-robust-seed`, 22:00 các đêm 09, 10, 11/12).** Ba lần train công thức của lần chạy 1507 với seed 1, 2, 3; `seeds` trên bộ đo.
