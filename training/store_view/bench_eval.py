"""Score a detector's boxes against the benchmark records one can at a time, with the matching rule of the release
gate (slide_gate.match), so that two models can be compared can by can on the same frames. The tables put an interval
on every slice (episodes are the clusters), compare two models by episode and by day, and show the spread over seeds.

A prediction file must have been made on the frames of the --bench file (bench_predict stamps it with their
fingerprint); bench_eval refuses one made on other frames.

A prediction file made with bench_predict --train-frames names the days its model trained on: the tables then tag
each frame train-day or not-train-day by the union of those days and the benchmark file's own, and say so in the
written file's `train_days`.

Each command scores one set: the dev records, or with --sealed the sealed records only (its files end in -sealed).

    python -m training.store_view.bench_eval table --bench bench.json --pred pred.json [--sealed] [--out DIR]
    python -m training.store_view.bench_eval compare --bench bench.json --a a.json --b b.json [--sealed] [--out DIR]
    python -m training.store_view.bench_eval seeds --bench bench.json --pred p1.json p2.json ... [--sealed] [--out DIR]
"""

from __future__ import annotations

import argparse
import hashlib
import json
import statistics
from dataclasses import dataclass
from pathlib import Path

from training.store_view.bench_manifest import _exposure, frames_fingerprint, load
from training.store_view.bench_stats import (
    DEFAULT_ICC,
    MIN_CLUSTERS,
    effective_n,
    icc,
    ratio_ci,
    sign_flip_p,
    wilson,
)  # fmt: skip
from training.store_view.slide_gate import Unit, _centre, _distance2, _inside, _takes


@dataclass(frozen=True)
class Can:
    """One can of one benchmark frame and what the model did with it: found, and the name of the box that took it."""

    capture_id: str
    day: str
    hour: int
    episode: str
    set: str
    sku: str | None
    tier: str | None
    visible: str | None
    tags: tuple[str, ...]
    found: bool
    named: str | None


def unit_of(u: dict) -> Unit:
    """The gate's unit of one unit dict of a benchmark record."""
    box = tuple(u["box"]) if u["box"] is not None else None
    point = tuple(float(c) for c in u["point"]) if u["point"] is not None else None
    return Unit(box, point, u["sku"], u["can"], u["ignore"])


def match_cans(
    boxes: list[tuple[tuple, float, str | None]], units: list[Unit]
) -> tuple[list[tuple[bool, str | None]], list[tuple]]:
    """slide_gate.match, kept per can: (found, name of the box that took it) for each can in the order of the units,
    and the extra boxes."""
    cans = [u for u in units if u.can]
    ignored = [u.box for u in units if u.ignore and u.box is not None]
    result: list[tuple[bool, str | None]] = [(False, None)] * len(cans)
    taken = [False] * len(cans)
    extra = []
    for box, _, sku in sorted(boxes, key=lambda b: -b[1]):
        centre = _centre(box)
        free = [k for k, u in enumerate(cans) if not taken[k] and _takes(box, u)]
        if not free:
            if not any(_inside(centre, b) for b in ignored):
                extra.append(tuple(box))
            continue
        k = min(free, key=lambda k: _distance2(cans[k].point or _centre(cans[k].box), centre))
        taken[k] = True
        result[k] = (True, sku)
    return result, extra


def _in_region(point, region: list[int] | None) -> bool:
    if region is None:
        return True
    x0, y0, x1, y1 = region
    return x0 <= point[0] <= x1 and y0 <= point[1] <= y1


def _where(unit: dict) -> tuple[float, float]:
    """A can's place: the centre of its box, or its point when it is known by a point."""
    return _centre(unit["box"]) if unit["box"] is not None else tuple(unit["point"])


def score(
    records: list[dict], boxes: dict[str, list[list]], region: list[int] | None = None
) -> tuple[list[Can], list[dict]]:
    """Every can and every frame of the records against `boxes` (capture id -> rows [x, y, w, h, conf, sku]). A record
    that is not complete and has no units is skipped; any other frame without a prediction stops the scoring.

    `region` [x0, y0, x1, y1] is where a complete frame's labels are complete: on a frame that holds cans, the extra
    boxes and the counts take only what lies inside it (a box by its centre). An empty frame was reviewed as holding no
    can, so every named box on it counts. The cans themselves never depend on the region."""
    scored = [r for r in records if r["complete"] or r["units"]]
    missing = sum(r["capture_id"] not in boxes for r in scored)
    if missing:
        raise ValueError(f"{missing} of {len(scored)} benchmark frames have no prediction")
    cans: list[Can] = []
    frames: list[dict] = []
    for r in scored:
        model = [((row[0], row[1], row[2], row[3]), row[4], row[5]) for row in boxes[r["capture_id"]]]
        truth = [u for u in r["units"] if u["can"]]
        results, extra = match_cans(model, [unit_of(u) for u in r["units"]])
        for u, (found, named) in zip(truth, results, strict=True):
            cans.append(
                Can(
                    r["capture_id"],
                    r["day"],
                    r["hour"],
                    r["episode"],
                    r["set"],
                    u["sku"],
                    u["tier"],
                    u["visible"],
                    (*r["tags"], *u["tags"]),
                    found,
                    named,
                )  # fmt: skip
            )
        within = region if truth else None  # a frame without cans counts all of it
        counts: dict[str, list[int]] = {}
        for box, _, sku in model:
            if sku is not None and _in_region(_centre(box), within):
                counts.setdefault(sku, [0, 0])[0] += 1
        for u in truth:
            if u["sku"] is not None and _in_region(_where(u), within):
                counts.setdefault(u["sku"], [0, 0])[1] += 1
        frames.append(
            {
                "capture_id": r["capture_id"],
                "day": r["day"],
                "hour": r["hour"],
                "episode": r["episode"],
                "set": r["set"],
                "tags": tuple(r["tags"]),
                "complete": r["complete"],
                "empty": r["complete"] and not truth,
                "unknown_flavour": any(u["can"] and not u["ignore"] and u["sku"] is None for u in r["units"]),
                "extra": sum(_in_region(_centre(box), within) for box in extra),
                "named": sum(sku is not None for _, _, sku in model),
                "counts": dict(sorted(counts.items())),
            }  # fmt: skip
        )
    return cans, frames


HOUR_BANDS = (("morning", 5, 9), ("midday", 10, 14), ("afternoon", 15, 17), ("evening", 18, 23))


def slices_of(can: Can) -> list[str]:
    """The names of the slices a can belongs to."""
    names = ["all"]
    if can.tier is not None:
        names.append(f"tier:{can.tier}")
    names += [f"hours:{band}" for band, lo, hi in HOUR_BANDS if lo <= can.hour <= hi]
    names += [f"tag:{tag}" for tag in dict.fromkeys(can.tags)]
    return names


def _by_episode(cans: list[Can]) -> dict[str, list[Can]]:
    groups: dict[str, list[Can]] = {}
    for can in cans:
        groups.setdefault(can.episode, []).append(can)
    return groups


def _descriptive(episodes: int, days: int) -> bool:
    """Too few clusters for an interval or a test: fewer than MIN_CLUSTERS episodes or fewer than MIN_CLUSTERS days."""
    return episodes < MIN_CLUSTERS or days < MIN_CLUSTERS


def slice_row(cans: list[Can]) -> dict:
    """Recall of a slice with a Wilson interval on the effective sample of its episodes, and the flavour accuracy.
    The ICC is the estimate when there is one and it is at least DEFAULT_ICC, else DEFAULT_ICC: an estimate from a
    handful of episodes clips to 0 too easily and would make the interval too narrow."""
    groups = _by_episode(cans)
    clusters = [(sum(c.found for c in g), len(g)) for g in groups.values()]
    days = len({c.day for c in cans})
    found = sum(x for x, _ in clusters)
    estimate = icc(clusters) if len(clusters) >= MIN_CLUSTERS else None
    rho = DEFAULT_ICC if estimate is None else max(estimate, DEFAULT_ICC)
    recall = found / len(cans) if cans else None
    ci = None
    if recall is not None:
        n_eff = effective_n([n for _, n in clusters], rho)
        ci = wilson(recall * n_eff, n_eff)
    seen = any(c.visible is not None for c in cans)
    visible = [c for c in cans if c.visible != "hidden"]
    known = [c for c in cans if c.found and c.sku is not None]
    return {
        "days": days,
        "episodes": len(groups),
        "cans": len(cans),
        "fallback_cans": sum(c.episode.startswith("day-") for c in cans),
        "found": found,
        "recall": recall,
        "ci": ci,
        "icc": rho,
        "icc_estimated": estimate is not None and estimate >= DEFAULT_ICC,
        "visible_cans": len(visible) if seen else None,
        "visible_found": sum(c.found for c in visible) if seen else None,
        "flavour_known": len(known),
        "flavour_right": sum(c.named == c.sku for c in known),
        "descriptive": _descriptive(len(groups), days),
    }  # fmt: skip


def _slices(items: list, can_of=lambda item: item) -> dict[str, list]:
    """The items grouped by the slices of their can."""
    out: dict[str, list] = {}
    for item in items:
        for name in slices_of(can_of(item)):
            out.setdefault(name, []).append(item)
    return out


def table(cans: list[Can]) -> dict[str, dict]:
    """One row per slice: "all" first, the others in alphabetical order."""
    groups = _slices(cans)
    if not cans:
        return {"all": slice_row([])}
    return {name: slice_row(groups[name]) for name in ["all", *sorted(n for n in groups if n != "all")]}


SIGNIFICANT = 0.05


def _verdict(descriptive: bool, ci: tuple[float, float] | None, p: float, p_days: float) -> str:
    """A side is better only when the interval excludes 0 and both sign-flip tests, by episode and by day, agree."""
    if descriptive:
        return "descriptive"
    tested = p < SIGNIFICANT and p_days < SIGNIFICANT
    if tested and ci is not None and ci[0] > 0:
        return "a better"
    if tested and ci is not None and ci[1] < 0:
        return "b better"
    return "no difference shown"


def compare(a: list[Can], b: list[Can]) -> dict[str, dict]:
    """Model a against model b on the same cans, slice by slice: the difference in recall with an interval over
    episodes (none on a descriptive row) and sign-flip tests over episodes (p) and over days (p_days)."""
    key = [(c.capture_id, c.sku, c.tier, c.tags) for c in a]
    if key != [(c.capture_id, c.sku, c.tier, c.tags) for c in b]:
        raise ValueError("the two runs are not on the same benchmark")
    pairs = _slices(list(zip(a, b, strict=True)), lambda pair: pair[0])
    out: dict[str, dict] = {}
    for name in sorted(pairs, key=lambda n: (n != "all", n)):
        items = pairs[name]
        groups: dict[str, list[tuple[bool, bool]]] = {}
        by_day: dict[str, int] = {}
        for x, y in items:
            groups.setdefault(x.episode, []).append((x.found, y.found))
            by_day[x.day] = by_day.get(x.day, 0) + x.found - y.found
        diffs = [sum(x - y for x, y in g) for g in groups.values()]
        sizes = [len(g) for g in groups.values()]
        descriptive = _descriptive(len(groups), len(by_day))
        ci = None if descriptive else ratio_ci(list(zip(diffs, sizes, strict=True)))
        p, p_days = sign_flip_p(diffs), sign_flip_p(list(by_day.values()))
        out[name] = {
            "days": len(by_day),
            "episodes": len(groups),
            "cans": len(items),
            "diff": sum(diffs) / len(items),
            "ci": ci,
            "p": p,
            "p_days": p_days,
            "gained": sum(x.found and not y.found for x, y in items),
            "lost": sum(y.found and not x.found for x, y in items),
            "descriptive": descriptive,
            "verdict": _verdict(descriptive, ci, p, p_days),
        }  # fmt: skip
    return out


def frames_summary(rows: list[dict]) -> dict:
    """What the cans do not show, with the episodes and days behind each number: extra boxes on complete frames that
    hold cans ("held"), named boxes on empty frames, and how far the model's count of each flavour is from the truth on
    held frames whose cans all have a known flavour, over the (frame, flavour) pairs where either count is not 0."""
    complete = [r for r in rows if r["complete"]]
    empty = [r for r in complete if r["empty"]]
    held = [r for r in complete if not r["empty"]]
    counted = [r for r in held if not r["unknown_flavour"]]
    errors: dict[str, list[int]] = {}
    for r in counted:
        for sku, (model, truth) in r["counts"].items():
            if model or truth:
                errors.setdefault(sku, []).append(abs(model - truth))
    pairs = [e for errs in errors.values() for e in errs]
    return {
        "complete_frames": len(complete),
        "held_frames": len(held),
        "held_episodes": len({r["episode"] for r in held}),
        "held_days": len({r["day"] for r in held}),
        "extra_per_frame": sum(r["extra"] for r in held) / len(held) if held else None,
        "empty_frames": len(empty),
        "empty_episodes": len({r["episode"] for r in empty}),
        "empty_days": len({r["day"] for r in empty}),
        "named_per_100_empty": 100 * sum(r["named"] for r in empty) / len(empty) if empty else None,
        "count_frames": len(counted),
        "count_mae": {sku: sum(errs) / len(errs) for sku, errs in sorted(errors.items())},
        "within_one": sum(e <= 1 for e in pairs) / len(pairs) if pairs else None,
    }  # fmt: skip


def _spread(values: list[float]) -> tuple[float | None, ...]:
    """Mean, min, max and sample standard deviation (0.0 for one value); all None for none."""
    if not values:
        return (None, None, None, None)
    sd = statistics.stdev(values) if len(values) > 1 else 0.0
    return statistics.fmean(values), min(values), max(values), sd


def seed_spread(tables: list[dict[str, dict]]) -> dict[str, dict]:
    """Recall and flavour accuracy of each slice that every table has, over the runs."""
    names = [n for n in tables[0] if all(n in t for t in tables)] if tables else []
    out: dict[str, dict] = {}
    for name in names:
        rows = [t[name] for t in tables]
        recall = _spread([r["recall"] for r in rows if r["recall"] is not None])
        flavour = _spread([r["flavour_right"] / r["flavour_known"] for r in rows if r["flavour_known"]])
        out[name] = {"runs": len(rows)}
        for label, (mean, low, high, sd) in (("recall", recall), ("flavour", flavour)):
            out[name].update({f"{label}_mean": mean, f"{label}_min": low, f"{label}_max": high, f"{label}_sd": sd})
    return out


def _cell(key: str, value) -> str:
    if key == "descriptive":
        return "descriptive" if value else ""
    if value is None:
        return "-"
    if key in ("p", "p_days") and value < 0.001:
        return "< 0.001"
    if isinstance(value, float):
        return f"{value:.3f}"
    if isinstance(value, (list, tuple)):
        return "[" + ", ".join(_cell(key, v) for v in value) + "]"
    return str(value)


def markdown(title: str, table: dict[str, dict]) -> str:
    """A Markdown table of rows of one kind (slice rows, comparison rows or seed spread rows)."""
    keys = list(next(iter(table.values()))) if table else []
    lines = [f"## {title}", "", "| slice | " + " | ".join(keys) + " |", "|" + " --- |" * (len(keys) + 1)]
    for name, row in table.items():
        lines.append(f"| {name} | " + " | ".join(_cell(k, row[k]) for k in keys) + " |")
    return "\n".join(lines) + "\n"


def _frames_cell(key: str, value) -> str:
    if key == "count_mae":  # flavour -> error, as "sku value" pairs
        return ", ".join(f"{sku} {_cell(key, error)}" for sku, error in value.items()) or "-"
    return _cell(key, value)


def frames_markdown(summary: dict, region: list[int] | None) -> str:
    """The frame numbers as a one-row Markdown table headed `### frames`, then the region they were counted in."""
    cells = [_frames_cell(key, value) for key, value in summary.items()]
    where = ",".join(str(v) for v in region) if region is not None else "whole frame"
    lines = ["### frames", "", "| " + " | ".join(summary) + " |", "|" + " --- |" * len(summary)]
    return "\n".join([*lines, "| " + " | ".join(cells) + " |", "", f"region: {where}"]) + "\n"


def _load(path: str) -> dict:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def _pred_of(pred: dict) -> dict:
    """Where a prediction file came from."""
    keys = ("name", "seed", "release", "weights_sha256", "bench_sha256", "frames_sha256")
    return {key: pred.get(key) for key in keys}


def _made_on_other_frames(paths: list[str], bench: dict, bench_sha: str) -> bool:
    """Print each prediction file that was made on other frames than the benchmark file holds; True when any was.
    A file with `frames_sha256` is checked against the fingerprint of all records; an older one against the hash of
    the benchmark file; one with neither is accepted."""
    fingerprint, refused = frames_fingerprint(bench["records"]), False
    for path in paths:
        pred = _load(path)
        stamped = _pred_of(pred)
        if stamped["frames_sha256"] is not None:
            same = stamped["frames_sha256"] == fingerprint
        else:
            same = stamped["bench_sha256"] in (None, bench_sha)
        if not same:
            print(f"{pred.get('name')}: made on other frames than this benchmark file; run bench_predict again")
            refused = True
    return refused


def with_exposure(records: list[dict], train_days: set[str]) -> list[dict]:
    """A copy of each record whose train-day / not-train-day tag is the one `train_days` gives it, in the place the old
    tag held; a record that carries neither gets the tag appended."""
    out = []
    for r in records:
        new, placed, tags = _exposure(r["capture_id"], r["day"], train_days), False, []
        for tag in r["tags"]:
            if tag not in ("train-day", "not-train-day"):
                tags.append(tag)
            elif not placed:
                tags.append(new)
                placed = True
        out.append({**r, "tags": tags if placed else [*tags, new]})
    return out


def _scored(records: list[dict], pred_path: str, region: list[int] | None) -> tuple[dict, list[Can], list[dict]]:
    pred = _load(pred_path)
    cans, frames = score(records, pred["boxes"], region)
    return pred, cans, frames


def _emit(out: str | None, stem: str, text: str, data: dict) -> None:
    if out is None:
        print(text)
        return
    folder = Path(out)
    folder.mkdir(parents=True, exist_ok=True)
    (folder / f"{stem}.json").write_text(json.dumps(data, indent=2), encoding="utf-8")
    (folder / f"{stem}.md").write_text(text, encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    for name in ("table", "compare", "seeds"):
        p = sub.add_parser(name)
        p.add_argument("--bench", required=True)
        p.add_argument("--sealed", action="store_true", help="score the sealed records instead of the dev records")
        p.add_argument("--out")
        if name == "table":
            p.add_argument("--pred", required=True)
        elif name == "compare":
            p.add_argument("--a", required=True)
            p.add_argument("--b", required=True)
        else:
            p.add_argument("--pred", nargs="+", required=True)
    args = parser.parse_args(argv)
    bench = load(Path(args.bench))
    which = "sealed" if args.sealed else "dev"
    suffix = "-sealed" if args.sealed else ""
    records, region = [r for r in bench["records"] if r["set"] == which], bench["region"]
    sha = hashlib.sha256(Path(args.bench).read_bytes()).hexdigest()

    if args.command == "table":
        inputs = [args.pred]
    elif args.command == "compare":
        inputs = [args.a, args.b]
    else:
        inputs = args.pred
    if _made_on_other_frames(inputs, bench, sha):
        return 1

    named = [days for path in inputs if (days := _load(path).get("train_days")) is not None]
    union = sorted(set(bench.get("train_days") or []).union(*named))
    if named:
        records = with_exposure(records, set(union))

    def provenance(frames: list[dict]) -> dict:
        return {"sha256": sha, "records": len(frames), "set": which}

    if args.command == "table":
        pred, cans, frames = _scored(records, args.pred, region)
        slices, summary = table(cans), frames_summary(frames)
        data = {"name": pred["name"], "seed": pred.get("seed"), "bench": provenance(frames), "pred": _pred_of(pred),
                "region": region, "slices": slices, "frames": summary}  # fmt: skip
        if named:
            data["train_days"] = union
        text = markdown(pred["name"], slices) + "\n" + frames_markdown(summary, region)
        _emit(args.out, f"table-{pred['name']}{suffix}", text, data)
    elif args.command == "compare":
        a, cans_a, frames = _scored(records, args.a, region)
        b, cans_b, _ = _scored(records, args.b, region)
        rows = compare(cans_a, cans_b)
        data = {"bench": provenance(frames), "a": _pred_of(a), "b": _pred_of(b), "slices": rows}
        if named:
            data["train_days"] = union
        text = markdown(f"{a['name']} against {b['name']}", rows)
        _emit(args.out, f"compare-{a['name']}-{b['name']}{suffix}", text, data)
    else:
        runs = [_scored(records, path, region) for path in args.pred]
        rows = seed_spread([table(cans) for _, cans, _ in runs])
        data = {"bench": provenance(runs[0][2]), "preds": [_pred_of(pred) for pred, _, _ in runs], "slices": rows}
        if named:
            data["train_days"] = union
        _emit(args.out, f"seeds{suffix}", markdown(f"spread over {len(runs)} runs", rows), data)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
