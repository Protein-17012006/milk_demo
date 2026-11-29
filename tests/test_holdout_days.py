import json
from datetime import date

import pytest

from training.store_view import holdout_days
from training.store_view.holdout_days import (
    HOLDOUT_DAYS_ENV,
    draw_day,
    holdout,
    is_held_out,
    read_days,
    read_entries,
    reload_holdout_days,
)


@pytest.fixture
def reloading(monkeypatch):
    reload_holdout_days()
    yield monkeypatch
    monkeypatch.undo()
    reload_holdout_days()


def test_draw_is_fixed_by_camera_and_start(tmp_path):
    f = tmp_path / "holdout_days.json"
    d1 = draw_day(f, "CAM-S01-A", date(2026, 11, 30))
    d2 = draw_day(f, "CAM-S01-A", date(2026, 11, 30))
    assert d1 == d2 and d1 in ("2026-11-30", "2026-12-01", "2026-12-02") and len(read_entries(f)) == 1
    entry = read_entries(f)[0]
    assert entry["day"] == d1 and entry["start"] == "2026-11-30" and entry["drawn_at"].endswith("+07:00")
    assert read_days(f) == [d1]


def test_draws_only_append(tmp_path):
    f = tmp_path / "holdout_days.json"
    draw_day(f, "CAM-S01-A", date(2026, 11, 30))
    first = read_entries(f)[0]
    draw_day(f, "CAM-S01-A", date(2026, 12, 20))
    entries = read_entries(f)
    assert len(entries) == 2 and entries[0] == first and entries[1]["start"] == "2026-12-20"
    assert not (tmp_path / "holdout_days.json.tmp").exists()


def test_missing_file_reads_empty(tmp_path):
    assert read_days(tmp_path / "none.json") == [] and read_entries(tmp_path / "none.json") == []


def test_is_held_out_cases():
    days = ["2026-12-01"]
    assert is_held_out("2026-11-25T08:00:00+07:00", [])  # fixed window
    assert is_held_out("2026-12-01T09:00:00+07:00", days)  # listed day
    assert is_held_out("2026-11-30T23:30:00+00:00", days)  # 01/12 06:30 ICT
    assert not is_held_out("2026-12-02T09:00:00+07:00", days)  # unlisted day
    assert not is_held_out("2026-12-01T09:00:00+07:00", [])


def test_holdout_reads_the_days_file(tmp_path, reloading):
    f = tmp_path / "holdout_days.json"
    f.write_text(json.dumps([{"day": "2026-12-01", "start": "2026-11-30", "drawn_at": "2026-11-30T10:00:00+07:00"}]))
    reloading.setenv(HOLDOUT_DAYS_ENV, str(f))
    reload_holdout_days()
    assert holdout("2026-12-01T09:00:00+07:00") and not holdout("2026-12-02T09:00:00+07:00")
    assert holdout("2026-11-25T08:00:00+07:00")  # the old windows still hold


def test_holdout_uses_the_store_day(tmp_path, reloading):
    f = tmp_path / "holdout_days.json"
    f.write_text(json.dumps([{"day": "2026-12-01", "start": "2026-11-30", "drawn_at": "2026-11-30T10:00:00+07:00"}]))
    reloading.setenv(HOLDOUT_DAYS_ENV, str(f))
    reload_holdout_days()
    assert holdout("2026-11-30T23:30:00+00:00")


def test_holdout_without_env_or_file(tmp_path, reloading):
    reloading.delenv(HOLDOUT_DAYS_ENV, raising=False)
    reload_holdout_days()
    assert not holdout("2026-12-01T09:00:00+07:00") and holdout("2026-11-25T08:00:00+07:00")
    reloading.setenv(HOLDOUT_DAYS_ENV, str(tmp_path / "missing.json"))
    reload_holdout_days()
    assert not holdout("2026-12-01T09:00:00+07:00")


def test_segments_reexports():
    from training.store_view import segments

    assert segments.holdout is holdout_days.holdout and segments.HOLDOUT is holdout_days.HOLDOUT
