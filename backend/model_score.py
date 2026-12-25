"""The labelled photos as the Model page's numbers: the score of a version, the groups of lost units, the products
and what a count is worth.

A unit is one real thing on the shelf that a labeller saw: a box judged right or called something else, or a mark
where nothing was drawn. A unit whose flavour nobody could tell is "hidden" and is not in the score. Every function
takes audits as api_reads._scored_view gives them, all of one release. Nothing here touches AWS.
"""

from __future__ import annotations

import math
from collections import Counter, defaultdict

from audit_scoring import (
    _day_of,
    _ict,
    _truth_counts,
    _verdicts_by_box,
    comparison_rows,
    nobody_opened,
    ratio_ci,
    scoped,
)

AGENT = "claude-agent@milk-ops"  # the labeled_by of the labelling agent (training.store_view.agent_answers)
MIN_PHOTOS = 30  # photos with goods before there is a score
EARLY_DAYS, FULL_DAYS = 3, 7  # days before there is a score, and before it stops being early
MAX_DAYS_WITHOUT_LABEL = 7  # days the version ran on with no label before its score is old
ROUND_DAYS = 14  # labelled days one labelling round spans at most
ONE_LABELLER = 85  # percent of the photos one labeller did for them to be that labeller's
UNMARKED_PHOTOS = 3  # photos with goods and not one missed mark: nobody looked for missed units
SAME_PLACE_PX = 45  # two units this near in two photos of a day are one unit
ZERO_UNITS, ZERO_PHOTOS = 10, 3  # a product with this much on a day and not one unit counted is at 0 all day
WEAKEST_BOXES = 30  # named boxes before a product can be called the weakest
PULL_POINTS, PULL_UNITS = 10, 30  # what a product must cost a day, and the units that must be left without it
BEFORE_HOUR = 17


# --- who labelled, and which photos count ------------------------------------------------------------------------


def labeller_kind(audit: dict) -> str:
    return "agent" if audit.get("labeled_by") == AGENT else "person"


def has_goods(audit: dict) -> bool:
    """Whether the photo holds a unit whose flavour could be read."""
    return bool(_truth_counts(scoped(audit)))


def _in_time(audits: list[dict]) -> list[dict]:
    return sorted(audits, key=lambda a: (_ict(a["capture_timestamp"]), a.get("audit_id", "")))


def _marked(audit: dict) -> bool:
    """Whether the labeller marked a missed unit by hand (compare.split_audit keeps that apart from the units that only
    a candidate drew)."""
    return bool(audit.get("marked_missed", audit.get("missed")))


def looked_for_missed(audits: list[dict]) -> tuple[list[dict], list[dict]]:
    """(the photos that can say how many units were missed, those that cannot), of one release, both in time order.

    The photos one labeller did of one day stand or fall together: they cannot count when one was saved without the
    missed-units check or was closed unopened, or when not one of them marks a missed unit although there are goods
    and either several photos hold them or another labeller did mark missed units that day."""
    groups: dict[tuple, list[dict]] = defaultdict(list)
    marked: dict[str, set] = defaultdict(set)
    for audit in audits:
        day, who = _day_of(audit), audit.get("labeled_by")
        groups[day, who].append(audit)
        if _marked(audit):
            marked[day].add(who)
    counted, not_marked = [], []
    for (day, who), group in groups.items():
        goods = sum(map(has_goods, group))
        unmarked = goods > 0 and not any(map(_marked, group))
        blind = any(nobody_opened(a) or not a.get("misses_checked") for a in group) or (
            unmarked and (goods >= UNMARKED_PHOTOS or bool(marked[day] - {who}))
        )
        (not_marked if blind else counted).extend(group)
    return _in_time(counted), _in_time(not_marked)


def _labellers(audits: list[dict]) -> Counter:
    """How many of the photos with goods each labeller did."""
    return Counter(a.get("labeled_by") for a in audits if has_goods(a))


def _main(done: Counter) -> set:
    """The labellers who did at least ONE_LABELLER percent: one at most."""
    return {who for who, n in done.items() if 100 * n >= ONE_LABELLER * done.total()}


def _longest_run(done: dict[str, Counter], days: list[str]) -> list[str]:
    """The longest run from the first of these days on of which one labeller did most."""
    together, best = Counter(), 0
    for n, day in enumerate(days, start=1):
        together += done[day]
        if _main(together):
            best = n
    return days[:best]


def _round_days(done: dict[str, Counter]) -> list[str]:
    """Of the days with goods (day -> who did how many photos), those of the round, newest first."""
    days = sorted(done, reverse=True)

    def enough(some: list[str]) -> bool:
        return len(some) >= EARLY_DAYS and sum(done[day].total() for day in some) >= MIN_PHOTOS

    small: list[str] = []
    for start in range(len(days) + 1):
        if enough(days[:start]):  # the days passed over would make a score by themselves: they are no exception
            return days[:ROUND_DAYS]
        run = _longest_run(done, days[start : start + ROUND_DAYS])
        if enough(run):
            return run
        small = small or run
    return small or days[:ROUND_DAYS]


def one_round(audits: list[dict]) -> list[dict]:
    """The photos a release is scored on: those of the longest run of its latest labelled days, ROUND_DAYS at most,
    of which one labeller did most. Two labellers who mark missed units differently make two different scores.

    A score must neither vanish for a day nor stand still for ever. So the last round that is enough for a score stays
    while newer days are not: a day two people shared, the first days of a new labeller. Once those newer days would be
    enough by themselves and still are no round, people share the work, and the latest days count together (`people`
    says how many)."""
    done: dict[str, Counter] = defaultdict(Counter)
    for audit in audits:
        if has_goods(audit):
            done[_day_of(audit)][audit.get("labeled_by")] += 1
    days = _round_days(done)
    return [a for a in audits if days and days[-1] <= _day_of(a) <= days[0]]


def same_labeller(a: list[dict], b: list[dict]) -> bool:
    """Whether one labeller did most of both lists, so that their two scores can be put side by side."""
    return bool(_main(_labellers(a)) & _main(_labellers(b)))


# --- the score --------------------------------------------------------------------------------------------------


def _outcomes(audit: dict) -> tuple[int, int, int]:
    """(units named right, units of a known flavour, of those the ones marked as missed) of one photo."""
    audit = scoped(audit)
    labels = _verdicts_by_box(audit)
    right = sum(
        b["sku_id"] is not None and labels.get(b["box_id"], {}).get("verdict") == "correct" for b in audit["ai_boxes"]
    )
    missed = sum(m["sku_id"] is not None for m in audit.get("missed", []))
    return right, sum(_truth_counts(audit).values()), missed


def _per_100(right: int, missed: int, wrong_name: int, of: int) -> list[float] | None:
    return [round(100 * n / of, 1) for n in (right, missed, wrong_name)] if of else None


def of_100(right: int, missed: int, wrong_name: int) -> list[int] | None:
    """The three as whole numbers that add up to 100. `right` is rounded as it is anywhere else; the two losses share
    what is left of 100, the larger remainder first."""
    of = right + missed + wrong_name
    if not of:
        return None
    whole = [math.floor(100 * right / of + 0.5), 100 * missed // of, 100 * wrong_name // of]
    for i in sorted((1, 2), key=lambda i: -(100 * (missed, wrong_name)[i - 1] % of))[: 100 - sum(whole)]:
        whole[i] += 1
    return whole


def score(audits: list[dict]) -> dict:
    """The score over photos that can count missed units. likely_by_day resamples whole days, because the photos of
    one day look alike."""
    right = missed = of = 0
    by_day: dict[str, list[int]] = defaultdict(lambda: [0, 0])
    for audit in _in_time(audits):
        r, n, m = _outcomes(audit)
        right, of, missed = right + r, of + n, missed + m
        day = by_day[_day_of(audit)]
        day[0] += r
        day[1] += n
    held = [a for a in audits if has_goods(a)]
    days = sorted({_day_of(a) for a in held})
    wrong_name = of - right - missed
    return {
        "right": right,
        "missed": missed,
        "wrong_name": wrong_name,
        "of": of,
        "per_100": _per_100(right, missed, wrong_name, of),
        "of_100": of_100(right, missed, wrong_name),
        "likely_by_day": ratio_ci([(r, n) for r, n in by_day.values()]),
        "too_hidden_to_name": sum(m["sku_id"] is None for a in audits for m in a.get("missed", [])),
        "photos_with_goods": len(held),
        "photos": len(audits),
        "days": len(days),
        "from": days[0] if days else None,
        "to": days[-1] if days else None,
        "labelled_by": dict(Counter(labeller_kind(a) for a in held)),
        "people": len({a.get("labeled_by") for a in held if labeller_kind(a) == "person"}),
    }


def state_of(score: dict, days_without_label: int = 0, asked: bool = False) -> str:
    """How far a score can be relied on: "none", "old" (the page asks a question, or the release ran on unlabelled),
    "early" or "full"."""
    if score["photos_with_goods"] < MIN_PHOTOS or score["days"] < EARLY_DAYS:
        return "none"
    if asked or days_without_label > MAX_DAYS_WITHOUT_LABEL:
        return "old"
    return "early" if score["days"] < FULL_DAYS else "full"


def labelled_day(audits: list[dict]) -> dict:
    """The labelled photos of one day and release as a row of the page's days. Without a score its numbers are None,
    but for the units too hidden to name: they tell a day nobody could read from a day without goods."""
    counted, not_marked = looked_for_missed(audits)
    total = score(counted)
    if total["of"]:
        state = "scored"
    elif any(map(has_goods, not_marked)):
        state = "not_marked"
    else:
        state = "no_goods" if audits else "not_labelled"
    scored = state == "scored"
    keys = ("right", "missed", "wrong_name", "of", "per_100", "of_100", "photos_with_goods")
    by_product: dict[str, dict] = {}
    if scored:
        for unit in real_units(counted):
            if unit["sku"] is not None:
                row = by_product.setdefault(unit["sku"], {"of": 0, "right": 0, "missed": 0, "wrong_name": 0})
                row["of"] += 1
                row[unit["result"]] += 1
    return {
        "state": state,
        **{key: total[key] if scored else None for key in keys},
        "too_hidden_to_name": total["too_hidden_to_name"] if counted else None,
        "labelled_by": total["labelled_by"] if scored else {},
        "by_product": by_product,
        "photos": len(audits),
        "photos_not_marked": len(not_marked),
    }


# --- places on the picture --------------------------------------------------------------------------------------


def line_for(lines: list[dict], day: str) -> dict | None:
    """The hand-drawn lines that hold on `day`; of several, the one that began last."""
    covering = [x for x in lines if x["from"] <= day and (x.get("to") is None or day <= x["to"])]
    return max(covering, key=lambda x: x["from"], default=None)


def _height(points: list, x: float) -> float:
    """The y of a polyline at x; its first and last segments run on beyond its ends."""
    i = 0
    while i < len(points) - 2 and x >= points[i + 1][0]:
        i += 1
    (x1, y1), (x2, y2) = points[i], points[i + 1]
    return y1 + (x - x1) * (y2 - y1) / (x2 - x1)


def zone_of(x: float, y: float, line: dict) -> str:
    """ "lower" (below the tray's edge), "back" (above the back line) or "front"."""
    if y > _height(line["edge"], x):
        return "lower"
    return "back" if y < _height(line["back"], x) else "front"


def real_units(audits: list[dict]) -> list[dict]:
    """Every unit of the photos, in time order: a drawn one at its box's centre, a missed one at its mark."""
    units = []
    for audit in _in_time(audits):
        labels = _verdicts_by_box(audit)
        base = {"photo": audit["audit_id"], "day": _day_of(audit), "hour": _ict(audit["capture_timestamp"]).hour}
        for box in audit.get("ai_boxes", []):
            answer = labels.get(box["box_id"], {})
            said = box["sku_id"]
            if answer.get("verdict") == "correct" and said is not None:
                sku, result = said, "right"
            elif answer.get("verdict") == "wrong_sku":
                sku, result = answer["true_sku_id"], "wrong_name"
            else:
                continue
            x, y, w, h = box["box"]
            units.append({**base, "x": x + w / 2, "y": y + h / 2, "sku": sku, "said": said, "result": result})
        for mark in audit.get("missed", []):
            result = "hidden" if mark["sku_id"] is None else "missed"
            units.append(
                {**base, "x": mark["x"], "y": mark["y"], "sku": mark["sku_id"], "said": None, "result": result}
            )
    return units


def _follow(units: list[dict]) -> list[int]:
    """Which unit of its day each unit is: the units of one day's photos, in time order, joined by place, nearest
    first and one to one within a photo. A joined unit moves with its latest position."""
    by_photo: dict[str, list[int]] = defaultdict(list)
    for i, unit in enumerate(units):
        by_photo[unit["photo"]].append(i)
    spots: list[tuple[float, float]] = []
    number = [0] * len(units)
    for here in by_photo.values():
        near = sorted(
            (math.dist((units[i]["x"], units[i]["y"]), spot), k, j)
            for k, i in enumerate(here)
            for j, spot in enumerate(spots)
        )
        joined: dict[int, int] = {}
        taken: set[int] = set()
        for distance, k, j in near:
            if distance > SAME_PLACE_PX:
                break
            if k not in joined and j not in taken:
                joined[k] = j
                taken.add(j)
        for k, i in enumerate(here):
            if k not in joined:
                joined[k] = len(spots)
                spots.append((0, 0))
            spots[joined[k]] = (units[i]["x"], units[i]["y"])
            number[i] = joined[k]
    return number


def _zero_days(units: list[dict]) -> set[tuple[str, str]]:
    """(day, product) where the product stood there all day and not one of its units was counted."""
    by_day: dict[tuple[str, str], list[dict]] = defaultdict(list)
    for unit in units:
        if unit["sku"] is not None:
            by_day[unit["day"], unit["sku"]].append(unit)
    return {
        key
        for key, mine in by_day.items()
        if len(mine) >= ZERO_UNITS
        and len({u["photo"] for u in mine}) >= ZERO_PHOTOS
        and all(u["result"] == "missed" for u in mine)
    }


def locate(audits: list[dict], lines: list[dict]) -> list[dict]:
    """Every unit with its zone, its place (one unit standing in one spot for a day) and the group it is lost in.

    A unit called something else is in "something_else". A missed unit of a product that had a day at 0 is in
    "all_day:<sku>" on every day; any other missed unit is in the group of its zone. Units that are right or hidden,
    and missed units of a day without lines, have no group."""
    units = real_units(audits)
    days: dict[str, list[dict]] = defaultdict(list)
    for unit in units:
        days[unit["day"]].append(unit)
    for day, mine in days.items():
        line = line_for(lines, day)
        for unit, number in zip(mine, _follow(mine), strict=True):
            unit["zone"] = zone_of(unit["x"], unit["y"], line) if line else None
            unit["place"] = f"{day.replace('-', '')}-{number}"
    gone = {sku for _, sku in _zero_days(units)}
    for unit in units:
        if unit["result"] == "wrong_name":
            unit["group"] = "something_else"
        elif unit["result"] == "missed":
            unit["group"] = f"all_day:{unit['sku']}" if unit["sku"] in gone else unit["zone"]
        else:
            unit["group"] = None
    return units


# --- groups of lost units ---------------------------------------------------------------------------------------


def groups(located: list[dict]) -> list[dict] | None:
    """The lost units, each in one group, the group that lost most first. `of` is what the group could have lost:
    the units counted (something_else), the product's units (all_day), or the units standing in the zone but for the
    products with a group of their own. None when some unit's zone is unknown."""
    if any(u["zone"] is None for u in located):
        return None
    known = [u for u in located if u["sku"] is not None]
    zero_days = _zero_days(located)
    gone = {sku for _, sku in zero_days}
    days = sorted({u["day"] for u in known})
    lost: dict[str, list[dict]] = defaultdict(list)
    for unit in known:
        if unit["group"]:
            lost[unit["group"]].append(unit)
    out = []
    for key, mine in sorted(lost.items(), key=lambda item: (-len(item[1]), item[0])):
        sku = key.removeprefix("all_day:") if key.startswith("all_day:") else None
        if key == "something_else":
            base = [u for u in known if u["result"] != "missed"]
        elif sku:
            base = [u for u in known if u["sku"] == sku]
        else:
            base = [u for u in known if u["zone"] == key and u["sku"] not in gone]
        group = {
            "key": key,
            "sku": sku,
            "lost": len(mine),
            "per_100": round(100 * len(mine) / len(known), 1),
            "of": len(base),
            "places": len({u["place"] for u in mine}),
            "photos": len({u["photo"] for u in mine}),
            "by_day": {d: [sum(u["day"] == d for u in mine), sum(u["day"] == d for u in base)] for d in days},
            "too_hidden_here": sum(u["result"] == "hidden" and u["zone"] == key for u in located),
        }
        if sku:
            group["zero_days"] = sorted(day for day, name in zero_days if name == sku)
        if key == "something_else":
            early = [u for u in base if u["hour"] < BEFORE_HOUR]
            late = [u for u in base if u["hour"] >= BEFORE_HOUR]
            group["by_time"] = {
                name: [sum(u["result"] == "wrong_name" for u in part), len(part)]
                for name, part in (("before_17", early), ("from_17", late))
            }
        out.append(group)
    return out


def _middle_out(items: list) -> list:
    """The middle item first, then one to each side in turn."""
    middle = (len(items) - 1) / 2
    return [items[i] for i in sorted(range(len(items)), key=lambda i: (abs(i - middle), -i))]


def pictures(located: list[dict], key: str) -> list[dict]:
    """The photos that can show a group, best first: the places lost in the most photos first (the newer day at a
    tie), and within a place the photo in the middle of those that lost it, then outwards."""
    places: dict[str, list[dict]] = defaultdict(list)
    for unit in located:
        places[unit["place"]].append(unit)
    lost = []
    for units in places.values():
        mine = [u for u in units if u["group"] == key]
        if mine:
            lost.append((mine, len({u["photo"] for u in units})))
    lost.sort(key=lambda item: item[0][0]["day"], reverse=True)
    lost.sort(key=lambda item: len(item[0]), reverse=True)
    return [
        {"photo": u["photo"], "x": round(u["x"]), "y": round(u["y"]), "lost_in": len(mine), "there_in": there}
        for mine, there in lost
        for u in _middle_out(mine)
    ]


# --- products, trust, the product that pulls a day ---------------------------------------------------------------


def products(located: list[dict], plan: set[str]) -> list[dict]:
    """How each product's units came out, the product that lost most first."""
    by_sku: dict[str, list[dict]] = defaultdict(list)
    for unit in located:
        if unit["sku"] is not None:
            by_sku[unit["sku"]].append(unit)
    out = []
    for sku, mine in by_sku.items():
        days = sorted({u["day"] for u in mine})
        out.append(
            {
                "sku": sku,
                "on_the_shelf_plan": sku in plan,
                "of": len(mine),
                "right": sum(u["result"] == "right" for u in mine),
                "missed": sum(u["result"] == "missed" for u in mine),
                "called": dict(
                    Counter(u["said"] for u in mine if u["result"] == "wrong_name" and u["said"]).most_common()
                ),
                "days": len(days),
                "by_day": {
                    d: [sum(u["day"] == d and u["result"] == "right" for u in mine), sum(u["day"] == d for u in mine)]
                    for d in days
                },
            }
        )
    return sorted(out, key=lambda p: (p["right"] - p["of"], p["sku"]))


def trust(audits: list[dict], plan: set[str]) -> dict:
    """What a number is worth: the names of the boxes that were judged, the counts of one product in one photo, and
    how often a product the model did not name at all in a photo with goods was there."""
    named: dict[str, list[int]] = defaultdict(lambda: [0, 0])
    counts: Counter = Counter()
    said_in: list[tuple[set, Counter]] = []  # per photo with goods: the products named, the true units
    seen = set(plan)
    not_judged = 0
    for audit in audits:
        judged = scoped(audit)
        labels = _verdicts_by_box(judged)
        not_judged += len(audit.get("ai_boxes", [])) - len(judged.get("ai_boxes", []))
        for box in judged.get("ai_boxes", []):
            if box["sku_id"] is not None and box["box_id"] in labels:
                named[box["sku_id"]][0] += labels[box["box_id"]]["verdict"] == "correct"
                named[box["sku_id"]][1] += 1
        for row in comparison_rows(audit):
            diff = row["count_difference"]
            counts["exact" if diff == 0 else "low" if diff < 0 else "high"] += 1
        # a box that could not be judged is still a box that named the product
        said = {b["sku_id"] for b in audit.get("ai_boxes", []) if b["sku_id"] is not None}
        truth = _truth_counts(judged)
        seen |= said | set(truth)
        if truth:
            said_in.append((said, truth))
    weak = [(right / of, sku, right, of) for sku, (right, of) in named.items() if of >= WEAKEST_BOXES]
    zero = {}
    for sku in sorted(seen):
        there = [truth[sku] > 0 for said, truth in said_in if sku not in said]
        if there:
            zero[sku] = [sum(there), len(there)]
    return {
        "named_right": [sum(r for r, _ in named.values()), sum(n for _, n in named.values())],
        "weakest": dict(zip(("sku", "right", "of"), min(weak)[1:], strict=True)) if weak else None,
        "boxes_not_judged": not_judged,
        "counts_of_one_product_in_one_photo": {
            **{key: counts[key] for key in ("exact", "low", "high")},
            "all": counts.total(),
        },
        "said_0_but_it_was_there": dict(sorted(zero.items(), key=lambda item: -item[1][0] / item[1][1])),
    }


def product_that_pulls(located: list[dict]) -> dict | None:
    """Of one day's units: the product without which the day's share of units right is highest, when that is at
    least PULL_POINTS higher and at least PULL_UNITS units are left. `without` is that share, per 100."""
    known = [u for u in located if u["sku"] is not None]
    if not known:
        return None
    right = sum(u["result"] == "right" for u in known)
    best = None
    for sku in sorted({u["sku"] for u in known}):
        rest = [u for u in known if u["sku"] != sku]
        if len(rest) < PULL_UNITS:
            continue
        without = 100 * sum(u["result"] == "right" for u in rest) / len(rest)
        if without - 100 * right / len(known) >= PULL_POINTS and (best is None or without > best[0]):
            best = (without, sku)
    return {"sku": best[1], "without": round(best[0], 1)} if best else None
