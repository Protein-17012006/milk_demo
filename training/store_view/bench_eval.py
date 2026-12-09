"""Score a detector's boxes against the benchmark records one can at a time, with the matching rule of the release
gate (slide_gate.match), so that two models can be compared can by can on the same frames. The tables put an interval
on every slice (episodes are the clusters), compare two models by episode, and show the spread over seeds.

    python -m training.store_view.bench_eval table --bench bench.json --pred pred.json [--out DIR]
    python -m training.store_view.bench_eval compare --bench bench.json --a a.json --b b.json [--out DIR]
    python -m training.store_view.bench_eval seeds --bench bench.json --pred p1.json p2.json ... [--out DIR]
"""

from __future__ import annotations

import argparse
import json
import statistics
from dataclasses import dataclass
from pathlib import Path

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


def score(records: list[dict], boxes: dict[str, list[list]]) -> tuple[list[Can], list[dict]]:
    """Every can and every frame of the records against `boxes` (capture id -> rows [x, y, w, h, conf, sku]). A record
    that is not complete and has no units is skipped; any other frame without a prediction stops the scoring."""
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
        counts: dict[str, list[int]] = {}
        for _, _, sku in model:
            if sku is not None:
                counts.setdefault(sku, [0, 0])[0] += 1
        for u in truth:
            if u["sku"] is not None:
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
                "extra": len(extra),
                "named": sum(sku is not None for _, _, sku in model),
                "counts": dict(sorted(counts.items())),
            }  # fmt: skip
        )
    return cans, frames


HOUR_BANDS = (("morning", 5, 9), ("midday", 10, 14), ("afternoon", 15, 17), ("evening", 18, 23))


def slices_of(can: Can) -> list[str]:
    """The names of the slices a can belongs to."""
    names = ["all", f"set:{can.set}"]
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


def slice_row(cans: list[Can]) -> dict:
    """Recall of a slice with a Wilson interval on the effective sample of its episodes, and the flavour accuracy."""
    groups = _by_episode(cans)
    clusters = [(sum(c.found for c in g), len(g)) for g in groups.values()]
    days = len({c.day for c in cans})
    found = sum(x for x, _ in clusters)
    estimated = len(clusters) >= MIN_CLUSTERS and icc(clusters) is not None
    rho = icc(clusters) if estimated else DEFAULT_ICC
    recall = found / len(cans) if cans else None
    ci = None
    if recall is not None:
        n_eff = effective_n([n for _, n in clusters], rho)
        ci = wilson(recall * n_eff, n_eff)
    visible = [c for c in cans if c.visible != "hidden"]
    known = [c for c in cans if c.found and c.sku is not None]
    return {
        "days": days,
        "episodes": len(groups),
        "cans": len(cans),
        "found": found,
        "recall": recall,
        "ci": ci,
        "icc": rho,
        "icc_estimated": estimated,
        "visible_cans": len(visible),
        "visible_found": sum(c.found for c in visible),
        "flavour_known": len(known),
        "flavour_right": sum(c.named == c.sku for c in known),
        "descriptive": len(groups) < MIN_CLUSTERS or days < MIN_CLUSTERS,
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


def compare(a: list[Can], b: list[Can]) -> dict[str, dict]:
    """Model a against model b on the same cans, slice by slice: the difference in recall with an interval and a
    sign-flip test over episodes."""
    key = [(c.capture_id, c.sku, c.tier, c.tags) for c in a]
    if key != [(c.capture_id, c.sku, c.tier, c.tags) for c in b]:
        raise ValueError("the two runs are not on the same benchmark")
    pairs = _slices(list(zip(a, b, strict=True)), lambda pair: pair[0])
    out: dict[str, dict] = {}
    for name in ["all", *sorted(n for n in pairs if n != "all")]:
        items = pairs[name]
        groups: dict[str, list[tuple[bool, bool]]] = {}
        for x, y in items:
            groups.setdefault(x.episode, []).append((x.found, y.found))
        diffs = [sum(x - y for x, y in g) for g in groups.values()]
        sizes = [len(g) for g in groups.values()]
        days = len({x.day for x, _ in items})
        descriptive = len(groups) < MIN_CLUSTERS or days < MIN_CLUSTERS
        ci = ratio_ci(list(zip(diffs, sizes, strict=True)))
        if descriptive:
            verdict = "descriptive"
        elif ci is not None and ci[0] > 0:
            verdict = "a better"
        elif ci is not None and ci[1] < 0:
            verdict = "b better"
        else:
            verdict = "no difference shown"
        out[name] = {
            "days": days,
            "episodes": len(groups),
            "cans": len(items),
            "diff": sum(diffs) / len(items),
            "ci": ci,
            "p": sign_flip_p(diffs),
            "gained": sum(x.found and not y.found for x, y in items),
            "lost": sum(y.found and not x.found for x, y in items),
            "descriptive": descriptive,
            "verdict": verdict,
        }  # fmt: skip
    return out


def frames_summary(rows: list[dict]) -> dict:
    """What the cans do not show: extra boxes on frames with cans, named boxes on empty frames, and how far the
    model's count of each flavour is from the truth on complete frames with cans."""
    complete = [r for r in rows if r["complete"]]
    empty = [r for r in complete if r["empty"]]
    held = [r for r in complete if not r["empty"]]
    errors: dict[str, list[int]] = {}
    skus = sorted({sku for r in held for sku in r["counts"]})
    for r in held:
        for sku in skus:
            model, truth = r["counts"].get(sku, [0, 0])
            errors.setdefault(sku, []).append(abs(model - truth))
    pairs = [e for errs in errors.values() for e in errs]
    return {
        "complete_frames": len(complete),
        "extra_per_frame": sum(r["extra"] for r in held) / len(held) if held else None,
        "empty_frames": len(empty),
        "named_per_100_empty": 100 * sum(r["named"] for r in empty) / len(empty) if empty else None,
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


def _load(path: str) -> dict:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def _scored(bench: dict, pred_path: str) -> tuple[dict, list[Can], list[dict]]:
    pred = _load(pred_path)
    cans, frames = score(bench["records"], pred["boxes"])
    return pred, cans, frames


def _emit(out: str | None, stem: str, title: str, data: dict, rows: dict[str, dict]) -> None:
    text = markdown(title, rows)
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
        p.add_argument("--out")
        if name == "table":
            p.add_argument("--pred", required=True)
        elif name == "compare":
            p.add_argument("--a", required=True)
            p.add_argument("--b", required=True)
        else:
            p.add_argument("--pred", nargs="+", required=True)
    args = parser.parse_args(argv)
    bench = _load(args.bench)
    if args.command == "table":
        pred, cans, frames = _scored(bench, args.pred)
        slices = table(cans)
        data = {"name": pred["name"], "seed": pred["seed"], "slices": slices, "frames": frames_summary(frames)}
        _emit(args.out, f"table-{pred['name']}", pred["name"], data, slices)
    elif args.command == "compare":
        a, cans_a, _ = _scored(bench, args.a)
        b, cans_b, _ = _scored(bench, args.b)
        rows = compare(cans_a, cans_b)
        _emit(args.out, f"compare-{a['name']}-{b['name']}", f"{a['name']} against {b['name']}", rows, rows)
    else:
        tables = [table(_scored(bench, path)[1]) for path in args.pred]
        rows = seed_spread(tables)
        _emit(args.out, "seeds", f"spread over {len(tables)} runs", rows, rows)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
