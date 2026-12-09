"""Score a detector's boxes against the benchmark records one can at a time, with the matching rule of the release
gate (slide_gate.match), so that two models can be compared can by can on the same frames.
"""

from __future__ import annotations

from dataclasses import dataclass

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
