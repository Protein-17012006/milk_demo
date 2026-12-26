"""The Model page's answer, built from plain table rows: the score of the live version, where it loses units, one row a
day, the candidate, the questions and what may be asked of the counting machine.

No AWS calls: the API reads the tables into `Tables`, calls `build` and puts the photo links in. A group comes back with
`pictures` (every photo that could show it) and a question with `before_check` and `now_check` (check rows); the API
turns them into `picture`, `before` and `now`."""

from __future__ import annotations

import statistics
from collections import Counter
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta

import compare
import model_days
import model_score
import model_versions
import shelf
from audit_scoring import _day_of, _ict

READ_DAYS = 60  # days read up to the newest one with a photo
PREVIOUS_DAYS = 30  # days before the live version went live that are read for the version before it
MOST_DAYS = 180  # days read at most, however long the live version has run


@dataclass
class Tables:
    """What `build` reads. `frames` are the AUD- audits as stored with their JSON fields read; `hours`, `days` and
    `checks` are keyed by their key without the prefix; `plan` names products as the day rows do; `names` maps a model
    label to the product's name; `compared` are the CMP- audits, which only the candidate's verdict counts."""

    now: datetime
    camera_id: str | None
    store: dict | None
    display: dict | None
    versions: dict = field(default_factory=dict)
    frames: list = field(default_factory=list)
    health: list = field(default_factory=list)
    hours: dict = field(default_factory=dict)
    days: dict = field(default_factory=dict)
    checks: dict = field(default_factory=dict)
    lines: list = field(default_factory=list)
    plan: list = field(default_factory=list)
    names: dict = field(default_factory=dict)
    cameras: list = field(default_factory=list)
    compared: list = field(default_factory=list)


# ---- which days are read ------------------------------------------------------------------------------------------


def last_day(now: datetime, display: dict | None, last_health_hour: str | None) -> str:
    """The newest day with a photo: the display row's, else the last health hour's, else today. Never after today:
    the tables are read from READ_DAYS before it up to today, and DynamoDB refuses a range that ends before it starts."""
    newest = today = now.astimezone(shelf.ICT).date().isoformat()
    if display and display.get("updated_at"):
        newest = _ict(display["updated_at"]).date().isoformat()
    elif last_health_hour:
        newest = f"{last_health_hour[:4]}-{last_health_hour[4:6]}-{last_health_hour[6:8]}"
    return min(newest, today)


def first_day(last: str) -> str:
    return (date.fromisoformat(last) - timedelta(days=READ_DAYS - 1)).isoformat()


def earlier_range(first: str, last: str, since: str | None) -> tuple[str, str] | None:
    """The days right before `first` that are read as well: (from, to), or None. The whole life of the live version, so
    that a score nobody renewed turns old but does not crumble day by day, and what the version before it needs."""
    if not since:
        return None
    start = max(
        _ict(since).date() - timedelta(days=PREVIOUS_DAYS),
        date.fromisoformat(last) - timedelta(days=MOST_DAYS - 1),
    )
    end = date.fromisoformat(first) - timedelta(days=1)
    return (start.isoformat(), end.isoformat()) if start <= end else None


def live_since_of(versions: dict, health: list[dict]) -> str | None:
    """Since when the live version runs: to the second when the last request put it there, else from the hours."""
    state = versions.get(model_versions.STATE_ID) or {}
    live = state.get("live")
    if not live:
        return None
    since, asked = model_days.running_since(live, health, versions.get(live)), model_versions.switched_at(state)
    return asked if asked and (not since or _ict(asked) >= _ict(since)) else since


def read_since_of(versions: dict, health: list[dict]) -> str | None:
    """From when the live version's labels may be: after a roll-back also from the time it was live before."""
    live = (versions.get(model_versions.STATE_ID) or {}).get("live")
    row = versions.get(live) or {}
    times = [t for t in (live_since_of(versions, health), row.get("live_from"), row.get("created_at")) if t]
    return min(times, key=_ict, default=None)


# ---- the labelled photos ------------------------------------------------------------------------------------------


def labelled_views(frames: list[dict]) -> dict[str, list[dict]]:
    """The labelled frames as the live release is scored on them, by the version that drew their boxes."""
    out: dict[str, list[dict]] = {}
    for frame in frames:
        if frame.get("status") == "done":
            view = compare.split_audit(frame)[0]
            out.setdefault(view.get("model_version") or "unknown", []).append(view)
    return out


def _scored(views: list[dict]) -> tuple[list[dict], dict]:
    """(the photos a version is scored on, its score with the newest day of all its labelled photos)."""
    used = model_score.one_round(model_score.looked_for_missed(views)[0])
    newest = max((_day_of(v) for v in views), default=None)
    return used, {**model_score.score(used), "newest_labelled_photo": newest}


def photo_days(views: list[dict]) -> tuple[str, str] | None:
    """The days a version's photos are shown for unless others are asked: its score's, else its newest labelled day."""
    score = _scored(views)[1]
    if score["from"]:
        return score["from"], score["to"]
    newest = score["newest_labelled_photo"]
    return (newest, newest) if newest else None


def located_by_photo(views: list[dict], lines: list[dict]) -> dict[str, list[dict] | None]:
    """Per labelled photo of one version: its units as the page counts them, or None when the photo cannot count
    missed units. A counted photo outside the score has its units without a group: the page's groups are the score's."""
    counted, not_marked = model_score.looked_for_missed(views)
    used = model_score.one_round(counted)
    inside = {v["audit_id"] for v in used}
    out: dict[str, list[dict] | None] = {v["audit_id"]: [] for v in counted}
    for unit in model_score.locate(used, lines):
        out[unit["photo"]].append(unit)
    for unit in model_score.locate([v for v in counted if v["audit_id"] not in inside], lines):
        out[unit["photo"]].append({**unit, "group": None})
    out.update({v["audit_id"]: None for v in not_marked})
    return out


# ---- the days -----------------------------------------------------------------------------------------------------


def _day_before(day: str) -> str:
    return (date.fromisoformat(day) - timedelta(days=1)).isoformat()


def _gone(t: Tables, plan: set[str], label_of: dict, day: str) -> list[dict]:
    """model_days.gone of one day, the products under their labels."""
    found = model_days.gone(plan, t.days.get(_day_before(day).replace("-", "")), t.days.get(day.replace("-", "")))
    return [{**g, "sku": label_of.get(g["sku"], g["sku"])} for g in found]


def _on_the_shelf(photos: list[dict], fall: dict) -> list | None:
    """What the labels say of a fall: [units per photo with goods before it, during it], the middle numbers, too hidden
    units included. None when no labelled photo is on one of the sides."""
    held = [p for p in photos if model_score.has_goods(p)]
    units = Counter(u["photo"] for u in model_score.real_units(held))
    sides: tuple[list[int], list[int]] = ([], [])
    for photo in held:
        at = _ict(photo["capture_timestamp"]).strftime("%H:%M")
        if at < (fall["back"] or "24:00"):
            sides[at >= fall["at"]].append(units[photo["audit_id"]])
    return [statistics.median(side) for side in sides] if all(sides) else None


def _falls(t: Tables, row: dict, today_checks: list[dict]) -> list[dict]:
    """The falls of a row; of today's, those that began while its version ran."""
    if not row["today"]:
        return model_days.falls_by_hour(row["units_by_hour"])
    store = t.store or {}
    found = model_days.falls_today(today_checks, store.get("open_time"), store.get("close_time"))
    return [fall for fall in found if int(fall["at"][:2]) in row["ran"]]


def _with_labelled_days(rows: list[dict], views: dict[str, list[dict]], today: str) -> list[dict]:
    """The rows, and one without hours for every past day and version that has labels but no hourly row: health and
    rollups are kept 90 days, labels for good."""
    known = {(r["day"], r["version"]) for r in rows}
    newest: dict[tuple[str, str], str] = {}
    for version, mine in views.items():
        for view in mine:
            key = (_day_of(view), version)
            newest[key] = max(newest.get(key, ""), view["capture_timestamp"])
    blank = {"today": False, "units_by_hour": {}, "units_middle_hour": None, "readings": 0, "shelf_in_view": 0}
    bare = [
        {"day": key[0], "version": key[1], **blank} for key in sorted(newest) if key not in known and key[0] < today
    ]

    def last_hour(row: dict) -> int:
        hours = [int(h) for h in row["units_by_hour"]]
        return max(hours) if hours else _ict(newest[row["day"], row["version"]]).hour

    # today's rows are in their order already
    past = sorted([r for r in rows if not r["today"]] + bare, key=lambda r: (r["day"], last_hour(r)), reverse=True)
    return [r for r in rows if r["today"]] + past


def _new_versions(t: Tables, spans: list[dict], rows: list[dict]) -> dict[int, list[dict]]:
    """Per row (its index, newest first), the new_version signs: on the oldest row of each span that began."""
    out: dict[int, list[dict]] = {}
    for span in spans:
        if not span["started"]:
            continue
        days = {f"{h[:4]}-{h[4:6]}-{h[6:8]}" for h in span["hours"]}
        mine = [i for i, r in enumerate(rows) if r["version"] == span["version"] and r["day"] in days]
        if mine:
            at = model_days.live_since(span["version"], [span], t.versions.get(span["version"]))
            out.setdefault(mine[-1], []).append({"kind": "new_version", "at": at})
    return out


def _days(t: Tables, views: dict, spans: list[dict], today_checks: list, plan: set, label_of: dict) -> list[dict]:
    store = t.store or {}
    live = (t.versions.get(model_versions.STATE_ID) or {}).get("live")
    hours = store.get("open_time"), store.get("close_time")
    since = live_since_of(t.versions, t.health)
    rows = model_days.rows(t.health, t.hours, t.now, *hours, today_checks, live=live, since=since)
    rows = _with_labelled_days(rows, views, t.now.astimezone(shelf.ICT).date().isoformat())
    new_versions = _new_versions(t, spans, rows)
    out, seen_days = [], set()
    for i, row in enumerate(rows):
        newest_of_day = row["day"] not in seen_days
        seen_days.add(row["day"])
        photos = [v for v in views.get(row["version"], []) if _day_of(v) == row["day"]]
        labelled = model_score.labelled_day(photos)
        counted = model_score.looked_for_missed(photos)[0]
        stood = list(new_versions.get(i, []))
        if newest_of_day:
            stood += [{"kind": "product_gone", **g} for g in _gone(t, plan, label_of, row["day"])]
        stood += [
            {"kind": "fell", **fall, "on_the_shelf": _on_the_shelf(counted, fall)}
            for fall in _falls(t, row, today_checks)
        ]
        if labelled["state"] == "scored":
            pulls = model_score.product_that_pulls(model_score.real_units(counted))
            if pulls:
                stood.append({"kind": "product_pulls", **pulls})
        out.append({**{k: v for k, v in row.items() if k != "ran"}, **labelled, "stood_out": stood})
    return out


# ---- the versions -------------------------------------------------------------------------------------------------


def _public(value):
    """A versions row without who did what: no email leaves the backend."""
    if isinstance(value, dict):
        return {k: _public(v) for k, v in value.items() if k != "by" and not str(k).endswith("_by")}
    return [_public(v) for v in value] if isinstance(value, list) else value


def _when(at: str | None) -> datetime | None:
    if not at:
        return None
    found = datetime.fromisoformat(at)
    return found if found.tzinfo else found.replace(tzinfo=shelf.ICT)


def _candidate_row(t: Tables, state: dict, since: str | None) -> dict | None:
    """The candidate, else the newest one stopped or discarded after the live version went live."""
    row = t.versions.get(state.get("candidate") or "")
    if row:
        return row
    after = _when(since)
    ended = [
        r
        for r in t.versions.values()
        if r.get("status") in ("stopped", "discarded")
        and r.get("parallel_started_at")
        and (after is None or _when(r["parallel_started_at"]) > after)
    ]
    return max(ended, key=lambda r: _when(r["parallel_started_at"]), default=None)


def _candidate(t: Tables, row: dict) -> dict:
    version = row["version_id"]

    def on_it(frames: list[dict]) -> list[dict]:
        return [f for f in frames if f.get("candidate_version") == version and f.get("camera_id") == t.camera_id]

    random = compare.tally(on_it(t.frames), version)
    boxes = compare.total_boxes(t.health, version) or {}
    per_sku = random["per_sku"].values()
    status = row.get("status")
    return {
        "version": version,
        "now_status": {"parallel": "running", "candidate": "waiting"}.get(status, "stopped"),
        "running_since": row.get("parallel_started_at"),
        "stopped_reason": row.get("stopped_reason"),
        "decided_at": row.get("decided_at"),
        "shelf_in_view": boxes.get("shelf_in_view"),
        "empty_table": boxes.get("empty_table"),
        "unclear": boxes.get("unclear"),
        "labelled_photos": random["frames"],
        "units": sum(s["units"] for s in per_sku),
        "live_right": sum(s["live_right"] for s in per_sku),
        "candidate_right": sum(s["cand_right"] for s in per_sku),
        "verdict": compare.verdict(compare.tally(on_it(t.frames + t.compared), version), row.get("criteria")),
        "criteria": row.get("criteria"),
    }


def _versions(t: Tables, state: dict, candidate: dict | None) -> dict:
    items = sorted(
        (r for version_id, r in t.versions.items() if version_id != model_versions.STATE_ID),
        key=lambda r: (str(r.get("created_at", "")), r["version_id"]),
        reverse=True,
    )
    waiting = state.get("candidate")
    row = t.versions.get(waiting or "")
    verdict = candidate["verdict"]["state"] if candidate and candidate["version"] == waiting else None
    last_photo = (t.display or {}).get("updated_at")
    return {
        "state": _public({k: v for k, v in state.items() if k not in ("camera_id", "version_id")}),
        "items": _public(items),
        "actions": {
            action: model_versions.can(action, state, row, verdict, last_photo=last_photo, now=t.now)
            for action in model_versions.ACTIONS
        },
    }


# ---- the page -----------------------------------------------------------------------------------------------------


def _display(t: Tables) -> dict | None:
    if not t.display:
        return None
    store = t.store or {}
    return {
        "camera_id": t.display.get("camera_id") or t.camera_id,
        "store_id": store.get("store_id"),
        "visible": t.display.get("visible", True) is not False,
        "since": t.display.get("since"),
        "last_visible_at": t.display.get("last_visible_at"),
        "updated_at": t.display.get("updated_at"),
        "open_time": store.get("open_time"),
        "close_time": store.get("close_time"),
    }


def _plan_names(t: Tables) -> set[str]:
    """The saved shelf plan, else the products surely seen in the last days there are, so the page stands still."""
    if t.plan:
        return set(t.plan)
    newest = max(t.days, default=None)
    if not newest:
        return set()
    last = datetime.strptime(newest, "%Y%m%d")
    first = (last - timedelta(days=shelf.SUGGEST_DAYS - 1)).strftime("%Y%m%d")
    return {sku for day, row in t.days.items() if day >= first for sku in row.get("confident_skus") or []}


def build(tables: Tables) -> dict:
    """The answer of GET /model/page but for the photo links."""
    t = tables
    state = t.versions.get(model_versions.STATE_ID) or {}
    live, previous = state.get("live"), state.get("previous")
    store = t.store or {}
    spans = model_days.spans(t.health)
    since = live_since_of(t.versions, t.health)
    views = labelled_views(t.frames)
    seen = {b.get("sku_id") for mine in views.values() for v in mine for b in v.get("ai_boxes", [])}
    # two labels of one product name: the one the photos use wins
    label_of = {name: label for label, name in sorted(t.names.items(), key=lambda kv: (kv[0] in seen, kv[0]))}
    plan = _plan_names(t)
    plan_labels = {label_of.get(name, name) for name in plan}

    today = t.now.astimezone(shelf.ICT).date().isoformat()
    yesterday = _day_before(today)
    by_date: dict[str, list[dict]] = {yesterday: [], today: []}
    for bucket, check in sorted(t.checks.items()):
        day = f"{bucket[:4]}-{bucket[4:6]}-{bucket[6:8]}"
        # a check adds up the cameras of a store: one that holds another camera says nothing of this one
        if day in by_date and set(check.get("cameras") or [t.camera_id]) == {t.camera_id}:
            by_date[day].append({"bucket": bucket, **check})

    asked = model_days.questions(
        by_date[today],
        by_date[yesterday],
        plan,
        t.days.get(yesterday.replace("-", "")),
        t.days.get(today.replace("-", "")),
        store.get("open_time"),
        store.get("close_time"),
    )
    for question in asked:
        if question["rule"] == "product_gone":
            question["sku"] = label_of.get(question["sku"], question["sku"])
    days = _days(t, views, spans, by_date[today], plan, label_of)

    score = groups = products = trust = before = None
    if live:
        used, score = _scored(views.get(live, []))
        unlabelled = {
            r["day"]
            for r in days
            if r["version"] == live
            and score["to"]
            and r["day"] > score["to"]
            and r["units_middle_hour"] is not None
            and r["state"] != "scored"
        }
        score["state"] = model_score.state_of(score, len(unlabelled), asked=bool(asked))
        if score["state"] != "none":
            located = model_score.locate(used, t.lines)
            groups = model_score.groups(located)
            for group in groups or []:
                group["pictures"] = model_score.pictures(located, group["key"])
            products = model_score.products(located, plan_labels)
            trust = model_score.trust(used, plan_labels)
        if previous:
            used_before, past = _scored(views.get(previous, []))
            before = {
                "version": previous,
                "live_from": model_days.live_since(previous, spans, t.versions.get(previous)),
                "comparable": model_score.same_labeller(used, used_before),
                **past,
                "state": model_score.state_of(past),
            }

    row = _candidate_row(t, state, since)
    candidate = _candidate(t, row) if row else None
    readings = None
    if asked:
        readings = {day: [list(r) for r in model_days.readings_of(checks)] for day, checks in by_date.items()}
    return {
        "now": t.now.astimezone(shelf.ICT).isoformat(timespec="seconds"),
        "camera_id": t.camera_id,
        "store_id": store.get("store_id"),
        "cameras": list(t.cameras),
        "display": _display(t),
        "live_version": live,
        "live_since": since,
        "score": score,
        "groups": groups,
        "days": days,
        "products": products,
        "trust": trust,
        "version_before": before,
        "candidate": candidate,
        "questions": asked,
        "readings": readings,
        "signs": model_days.signs(days, t.hours),
        "versions": _versions(t, state, candidate),
        "sku_names": dict(t.names),
    }
