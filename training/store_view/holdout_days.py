"""Which captures are held out from training: two fixed windows plus one drawn day per training cycle.

Standard library only (the job runner has no numpy). Every predicate takes the full capture timestamp (ISO with
offset), never a bare day string; the store day is the date in ICT (UTC+7).
"""

from __future__ import annotations

import json
import os
import random
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

ICT = timezone(timedelta(hours=7))
HOLDOUT_DAYS_ENV = "MILK_HOLDOUT_DAYS"

# Held out from training, database and threshold tuning (spec 5.2e): 23/11 from 18:00 until the cabinet was packed
# away (standing packs at dusk), and the whole of 25/11. The 25/11 window had no end until the first gate (25/11
# night) failed on arrangements seen only that day; hoang chose to close it, so days from 26/11 can teach them while
# 25/11 stays the gate. End None = no end.
# 26/11 was held out for one afternoon (design 2026-11-26, 5.6) as the fresh check of the TH reading; it went live
# that day, so 26/11 teaches again.
HOLDOUT = (
    ("2026-11-23T18:00:00+07:00", "2026-11-23T21:00:00+07:00"),
    ("2026-11-25T00:00:00+07:00", "2026-11-26T00:00:00+07:00"),
)


def read_entries(path: Path) -> list[dict]:
    """Entries {"day", "start", "drawn_at"} of the days file; [] when the file does not exist."""
    path = Path(path)
    if not path.is_file():
        return []
    return json.loads(path.read_text(encoding="utf-8"))


def read_days(path: Path) -> list[str]:
    return [e["day"] for e in read_entries(path)]


def draw_day(path: Path, camera: str, start: date, span: int = 3) -> str:
    """The held-out day of the cycle starting `start`: one of the `span` days from `start`, fixed by camera and start.
    A start already in the file returns its day and writes nothing; the file only ever grows."""
    path = Path(path)
    entries = read_entries(path)
    for e in entries:
        if e["start"] == start.isoformat():
            return e["day"]
    day = (start + timedelta(days=random.Random(f"{camera}:{start.isoformat()}").randrange(span))).isoformat()
    entries.append(
        {"day": day, "start": start.isoformat(), "drawn_at": datetime.now(ICT).isoformat(timespec="seconds")}
    )
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(entries, indent=2), encoding="utf-8")
    os.replace(tmp, path)
    return day


def is_held_out(capture_timestamp: str, days: list[str]) -> bool:
    t = datetime.fromisoformat(capture_timestamp)
    if any(
        datetime.fromisoformat(start) <= t and (end is None or t < datetime.fromisoformat(end))
        for start, end in HOLDOUT
    ):
        return True
    return t.astimezone(ICT).date().isoformat() in days


_days_cache: list[str] | None = None


def reload_holdout_days() -> None:
    global _days_cache
    _days_cache = None


def _days() -> list[str]:
    global _days_cache
    if _days_cache is None:
        env = os.environ.get(HOLDOUT_DAYS_ENV)
        _days_cache = read_days(Path(env)) if env else []
    return _days_cache


def holdout(capture_timestamp: str) -> bool:
    return is_held_out(capture_timestamp, _days())
