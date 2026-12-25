"""The Model page's days that need no labels: which version ran which hours, units per photo, the readings, and three
rules that raise a question.

No AWS calls: the API reads the tables and hands over plain rows. An hour is "YYYYMMDD-HH" and a time of day "HH:MM",
both in ICT. A past day is made of rows that are kept for long (model-health, hour#, day#), so the page stands still
while the camera is off; only today reads the five-minute checks."""

from __future__ import annotations

import statistics
from datetime import datetime, timedelta

from shelf import ICT

OPEN, CLOSE = "06:00", "22:00"  # a store without opening hours
SEEN_TO_COUNT = 3  # checks that must see the shelf before an hour says anything
SEEN_SHARE = 0.75  # from this share of an hour's readings on, the health row's middle number is used
FALL_FROM = 4  # a fall starts from this many units at least
QUIET_BEFORE_CLOSE = 30  # minutes before closing in which a fall is not asked about
GONE_BEFORE, GONE_NOW, GONE_CHECKS = 0.5, 0.15, 24
MOST_QUESTIONS = 2
USUAL_DAYS = 8
USUAL_SHARE = 0.75  # of the readings of the day shown: a day read less than that is no usual day


# ---- which version ran which hours --------------------------------------------------------------------------------


def spans(health: list[dict]) -> list[dict]:
    """The versions in time order: [{version, started, hours}] from the model-health rows.

    An hour with two versions belongs to the one already running; a new version's `started` is that shared hour, or
    else its own first hour. A version seen only in shared hours (tried and rolled back) makes no span and cuts none.
    The first span's `started` is None: nothing says when it began."""
    out: list[dict] = []
    shared: list[tuple[str, list[str]]] = []  # the shared hours since the last hour with one version
    for row in sorted((r for r in health if r.get("model_versions")), key=lambda r: r["hour"]):
        hour, versions = row["hour"], list(row["model_versions"])
        if len(versions) > 1:
            if out:
                out[-1]["hours"].append(hour)
            shared.append((hour, versions))
            continue
        version = versions[0]
        if not out:
            out.append({"version": version, "started": None, "hours": [h for h, _ in shared] + [hour]})
        elif out[-1]["version"] == version:
            out[-1]["hours"].append(hour)
        else:
            started = next((h for h, seen in shared if version in seen), hour)
            out.append({"version": version, "started": started, "hours": [hour]})
        shared = []
    if not out and shared:
        out.append({"version": shared[0][1][0], "started": None, "hours": [h for h, _ in shared]})
    return out


def _hour_start(hour: str) -> datetime:
    return datetime.strptime(hour, "%Y%m%d-%H").replace(tzinfo=ICT)


def _hour_of_time(at: str) -> str:
    return datetime.fromisoformat(at).astimezone(ICT).strftime("%Y%m%d-%H")


def live_since(version: str, spans: list[dict], row: dict | None) -> str | None:
    """When the version's last span began. `row` is its model-versions row: its `live_from` is exact, so it wins when
    it lies in the `started` hour or when that hour is unknown."""
    row = row or {}
    started = next((s["started"] for s in reversed(spans) if s["version"] == version), None)
    live_from = row.get("live_from")
    if live_from and (started is None or _hour_of_time(live_from) == started):
        return live_from
    if started:
        return _hour_start(started).isoformat()
    return row.get("decided_at") or row.get("created_at")


def running_since(version: str, health: list[dict], row: dict | None) -> str | None:
    """live_since of the version that is live now. Right after a roll-back no whole hour of it is in yet and its last
    span is the one before the roll-back: it then runs since the newest hour, when it was seen in it, or the next."""
    found = spans(health)
    last = found[-1] if found else None
    if not last or last["version"] == version or all(s["version"] != version for s in found):
        return live_since(version, found, row)
    newest = max(health, key=lambda r: r["hour"])
    began = _hour_start(newest["hour"])
    return (began if version in newest["model_versions"] else began + timedelta(hours=1)).isoformat()


# ---- units and readings -------------------------------------------------------------------------------------------


def units_of_hour(health_row: dict | None, hour_row: dict | None, totals: list | None = None) -> float | None:
    """Units per photo in one hour, None when fewer than three checks saw the shelf.

    The health row's middle number counts every photo, so it is used only when the shelf was in most of them. Else
    the middle of `totals` (the checks' totals), else the hour row's units per check."""
    seen = int((hour_row or {}).get("checks", 0))
    if seen < SEEN_TO_COUNT:
        return None
    read = seen + int(hour_row.get("unmeasured_checks", 0))
    if seen >= SEEN_SHARE * read and health_row and health_row.get("units_median") is not None:
        return float(health_row["units_median"])
    if totals:
        return float(statistics.median(totals))
    return round(sum(float(s.get("units_sum", 0)) for s in (hour_row.get("skus") or {}).values()) / seen, 1)


def _time(check: dict) -> str:
    return f"{check['bucket'][9:11]}:{check['bucket'][11:13]}"


def _sees(check: dict) -> bool:
    return bool(check.get("open", True) and check.get("measurable", True))


def _total(check: dict) -> int:
    return sum(int(n) for n in (check.get("counts") or {}).values())


def readings_of(checks: list[dict]) -> list[tuple[str, int | None]]:
    """The five-minute readings in time order; None where the shelf is not in the photo or the store is closed."""
    ordered = sorted(checks, key=lambda c: c["bucket"])
    return [(_time(c), _total(c) if _sees(c) else None) for c in ordered]


# ---- the fall rule ------------------------------------------------------------------------------------------------


def _falls(points: list[tuple], before: int, after: int, least_before: int, back_run: int) -> list[dict]:
    """The falls of a series [(time, value)] without gaps. A fall: the middle of `after` values from here on is half
    or less of that of the `before` ones, and the first of them is down to three quarters. It ends at the first of
    `back_run` values in a row above half of the old level. A fall that starts where the one before ended is the same
    fall."""
    out: list[dict] = []
    i = least_before
    while i <= len(points) - after:
        was = statistics.median(v for _, v in points[max(0, i - before) : i])
        now = statistics.median(v for _, v in points[i : i + after])
        if not (was >= FALL_FROM and now <= was / 2 and points[i][1] <= was * 0.75):
            i += 1
            continue
        end = next(
            (
                k
                for k in range(i + 1, len(points) - back_run + 1)
                if min(v for _, v in points[k : k + back_run]) > was / 2
            ),
            None,
        )
        fall = {"at": points[i][0], "from": was, "to": now, "back": None if end is None else points[end][0]}
        if out and out[-1]["back"] == fall["at"]:
            out[-1].update(to=fall["to"], back=fall["back"])
        else:
            out.append(fall)
        i = max(end or len(points), i + 1)
    return out


def falls(readings: list[tuple], first: str, last: str) -> list[dict]:
    """Falls by half in one day's readings, those from `first` up to before `last`: [{at, from, to, back}]."""
    return _falls([(t, v) for t, v in readings if v is not None and first <= t < last], 6, 6, 3, 2)


def falls_today(today_checks: list[dict], open_time: str | None, close_time: str | None) -> list[dict]:
    """The falls in today's checks. The last half hour before closing is left out: the shelf is put away then."""
    minutes = _minutes(close_time or CLOSE) - QUIET_BEFORE_CLOSE
    return falls(readings_of(today_checks), open_time or OPEN, f"{minutes // 60:02d}:{minutes % 60:02d}")


def falls_by_hour(units_by_hour: dict) -> list[dict]:
    """The same rule on a past day's units by hour: up to three hours before against this hour and the next."""
    points = sorted((int(h), v) for h, v in units_by_hour.items() if v is not None)
    return _falls([(f"{h:02d}:00", v) for h, v in points], 3, 2, 1, 1)


# ---- a product that went ------------------------------------------------------------------------------------------


def _there(day_row: dict | None, sku: str) -> list[int] | None:
    """[checks that counted the product, checks that looked for it], when there are enough of them."""
    row = ((day_row or {}).get("skus") or {}).get(sku) or {}
    checks = int(row.get("checks", 0))
    return [int(row.get("available", 0)), checks] if checks >= GONE_CHECKS else None


def gone(plan, yesterday: dict | None, today: dict | None) -> list[dict]:
    """Products of the plan that were mostly there yesterday and are hardly there today, the least seen first.

    `yesterday` and `today` are day# rows, and `plan` names products as those rows do."""
    out = []
    for sku in sorted(plan):
        was, now = _there(yesterday, sku), _there(today, sku)
        if was and now and was[0] >= GONE_BEFORE * was[1] and now[0] <= GONE_NOW * now[1]:
            out.append({"sku": sku, "today": now, "yesterday": was})
    return sorted(out, key=lambda g: g["today"][0] / g["today"][1])


# ---- one row a day ------------------------------------------------------------------------------------------------


def _day(key: str) -> str:
    return f"{key[:4]}-{key[4:6]}-{key[6:8]}"


def _hour_key(day: str, hour: int) -> str:
    return f"{day.replace('-', '')}-{hour:02d}"


def _minutes(at: str) -> int:
    return int(at[:2]) * 60 + int(at[3:5])


def _version_at(hour: str, found: list[dict], live: str | None, switched: str | None) -> str:
    """The version of an hour. One without a health row (it comes about an hour late) is the live version's when it is
    after the hour the version went live in, and else goes with the span before it."""
    for span in found:
        if hour in span["hours"]:
            return span["version"]
    if live and switched and hour > max(switched, found[-1]["hours"][-1]):
        return live
    return next((s["version"] for s in reversed(found) if s["hours"][0] <= hour), found[0]["version"])


def _from_checks(checks: list[dict]) -> tuple[dict, list[int]]:
    """An hour row and the totals made from the checks of an hour that has no hour row yet."""
    totals = [_total(c) for c in checks if _sees(c)]
    unmeasured = sum(1 for c in checks if c.get("open", True) and not c.get("measurable", True))
    skus = {"all": {"units_sum": sum(totals)}}
    return {"checks": len(totals), "unmeasured_checks": unmeasured, "skus": skus}, totals


def rows(
    health: list[dict],
    hours: dict[str, dict],
    now: datetime,
    open_time: str | None,
    close_time: str | None,
    today_checks: list[dict],
    live: str | None = None,
    since: str | None = None,
) -> list[dict]:
    """One row a day and version, newest first. Hours are those the store is open; today has only the hours that are
    over, and the units of the last check that saw the shelf. A day without a health row is no row.

    `live` is the version that is live now and `since` the time it went live. The last check is its reading, so on the
    day of a switch its row comes first, also before a whole hour of it is in. `ran` of a row of today: the hours that
    version ran, the one that is not over included."""
    found = spans(health)
    if not found:
        return []
    local = now.astimezone(ICT)
    today = local.strftime("%Y-%m-%d")
    first = _minutes(open_time or OPEN) // 60
    last = (_minutes(close_time or CLOSE) - 1) // 60
    by_health = {r["hour"]: r for r in health if r.get("model_versions")}
    switched = _hour_of_time(since) if since else None
    checks_by_hour: dict[str, list[dict]] = {}
    for check in sorted(today_checks, key=lambda c: c["bucket"]):
        if _day(check["bucket"]) == today and check.get("open", True):
            checks_by_hour.setdefault(_hour_key(today, int(check["bucket"][9:11])), []).append(check)

    days = {_day(h) for h in by_health}
    if checks_by_hour:
        days.add(today)
    keys = set(by_health) | {
        k for k, r in hours.items() if int(r.get("checks", 0)) + int(r.get("unmeasured_checks", 0)) > 0
    }
    keys = {k for k in keys if _day(k) != today} | set(checks_by_hour) | {k for k in by_health if _day(k) == today}

    grouped: dict[tuple[str, str], list[str]] = {}
    for key in sorted(keys):
        day, hour = _day(key), int(key[9:11])
        if day not in days or day > today or not first <= hour <= last or (day == today and hour >= local.hour):
            continue
        grouped.setdefault((day, _version_at(key, found, live, switched)), []).append(key)

    ran_today = [version for day, version in grouped if day == today]
    current = live or (found[-1]["version"] if ran_today else None)
    if ran_today and current not in ran_today:
        grouped[today, current] = []

    out = []
    # newest first; on a day with two versions the one that ran last, and today the one that runs now
    order = sorted(grouped.items(), key=lambda g: (g[0][0], g[0] == (today, current), g[1][-1:]), reverse=True)
    for (day, version), mine in order:
        units, readings, seen = {}, 0, 0
        for key in mine:
            row, totals = hours.get(key), None
            if day == today:
                built, totals = _from_checks(checks_by_hour.get(key, []))
                row = row or built
            units[str(int(key[9:11]))] = units_of_hour(by_health.get(key), row, totals)
            if row:
                seen += int(row.get("checks", 0))
                readings += int(row.get("checks", 0)) + int(row.get("unmeasured_checks", 0))
        known = [v for v in units.values() if v is not None]
        out.append(
            {
                "day": day,
                "today": day == today,
                "version": version,
                "units_by_hour": units,
                "units_middle_hour": statistics.median(known) if known else None,
                "readings": readings,
                "shelf_in_view": seen,
            }
        )
    if out and out[0]["today"]:
        seeing = [c for checks in checks_by_hour.values() for c in checks if _sees(c)]
        latest = max(seeing, key=lambda c: c["bucket"], default=None)
        out[0]["last_units"] = _total(latest) if latest else None
        out[0]["last_units_at"] = _time(latest) if latest else None
        others = {int(h) for row in out[1:] if row["today"] for h in row["units_by_hour"]}
        for row in out:
            if row["today"]:
                row["ran"] = {int(h) for h in row["units_by_hour"]}
        out[0]["ran"] |= {h for h in range(local.hour + 1) if h not in others}
    return out


# ---- the questions ------------------------------------------------------------------------------------------------


def _newest(checks: list[dict]) -> dict | None:
    """The last of these checks that kept its photo."""
    return next((c for c in reversed(checks) if c.get("image_key")), None)


def questions(
    today_checks: list[dict],
    yesterday_checks: list[dict],
    plan,
    yesterday: dict | None,
    today: dict | None,
    open_time: str | None,
    close_time: str | None,
) -> list[dict]:
    """What the page asks a person to look at, two at most: units that fell by half and have not come back, or else a
    last reading with nothing on the shelf, then products that went. `yesterday`, `today` and `plan` are as in `gone`.

    Every question has two check rows that saw the shelf, from which the API makes its pictures. `now_check` is the
    newest; `before_check` is one from before the fall, the last one with units, or, for a product that went, the one
    of yesterday nearest to this time of day that counted it."""
    checks = sorted(today_checks, key=lambda c: c["bucket"])
    if not checks:
        return []
    seeing = [c for c in checks if _sees(c)]
    past = [c for c in sorted(yesterday_checks, key=lambda c: c["bucket"]) if _sees(c)]
    latest, now = seeing[-1] if seeing else None, _newest(seeing)
    out: list[dict] = []
    open_fall = next((f for f in falls_today(checks, open_time, close_time) if f["back"] is None), None)
    if open_fall:
        earlier = [c for c in seeing if _time(c) < open_fall["at"]]
        full = [c for c in earlier if _total(c) > open_fall["from"] / 2]
        out.append(
            {
                "rule": "fell_by_half",
                "at": open_fall["at"],
                "from": open_fall["from"],
                "to": open_fall["to"],
                "before_check": _newest(full) or _newest(earlier),
                "now_check": now,
            }
        )
    elif latest and _total(latest) == 0:
        since = latest
        for check in reversed(seeing):
            if _total(check):
                break
            since = check
        held = _newest([c for c in past + seeing if _total(c)])
        out.append({"rule": "nothing_on_the_shelf", "at": _time(since), "before_check": held, "now_check": now})
    for product in gone(plan, yesterday, today):
        counted = [c for c in past if c.get("image_key") and (c.get("counts") or {}).get(product["sku"], 0) > 0]
        there = min(counted, key=lambda c: abs(_minutes(_time(c)) - _minutes(_time(now or c))), default=None)
        out.append({"rule": "product_gone", **product, "before_check": there, "now_check": now})
    return out[:MOST_QUESTIONS]


# ---- signs that need no labels ------------------------------------------------------------------------------------


def _usual(values: list) -> list | None:
    return [min(values), max(values)] if values else None


def signs(rows: list[dict], hours: dict[str, dict]) -> dict | None:
    """The newest day beside up to eight days of the same version before it, over the same hours: from opening to the
    end of the newest day's last hour with a reading. `rows` are those of `rows()`. How often the shelf was in view is
    a sign of the day, whichever version ran; units per photo are those of the version."""
    if not rows:
        return None
    latest = rows[0]

    def seen_and_read(day: str, of: range) -> list[int]:
        """[checks that saw the shelf, checks] in these hours of a day."""
        found = [hours.get(_hour_key(day, h)) or {} for h in of]
        seen = sum(int(r.get("checks", 0)) for r in found)
        return [seen, seen + sum(int(r.get("unmeasured_checks", 0)) for r in found)]

    with_reading = [
        int(h)
        for h, v in latest["units_by_hour"].items()
        if v is not None or seen_and_read(latest["day"], range(int(h), int(h) + 1))[1]
    ]
    if not with_reading:
        return None
    opening = min(int(h) for row in rows for h in row["units_by_hour"])
    end = max(with_reading)
    same_hours = range(opening, end + 1)

    def units(row: dict) -> float | None:
        known = [v for h in same_hours if (v := row["units_by_hour"].get(str(h))) is not None]
        return statistics.median(known) if known else None

    before = [r for r in rows[1:] if r["version"] == latest["version"] and r["day"] < latest["day"]][:USUAL_DAYS]
    value = seen_and_read(latest["day"], same_hours)
    usual = [seen_and_read(r["day"], same_hours) for r in before]
    seen = [found[0] for found in usual if found[1] and found[1] >= USUAL_SHARE * value[1]]
    return {
        "day": latest["day"],
        "today": latest["today"],
        "until": f"{end + 1:02d}:00",
        "shelf_in_view": {"value": value, "usual": _usual(seen)},
        "units_per_photo": {
            "value": units(latest),
            "usual": _usual([u for r in before if (u := units(r)) is not None]),
        },
        "usual_from": before[-1]["day"] if before else None,
        "usual_to": before[0]["day"] if before else None,
    }
