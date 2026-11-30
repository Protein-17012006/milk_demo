"""Rules of the synthetic Slide scenes that need no Blender: the v3/v4 style switch and flavour weights.

Standard library only: this file is imported inside Blender's Python as well.
"""

from __future__ import annotations

import random

# v3 = the look the live detector was trained on; v4 adds look-alike cans of flavours without a model
# and a lid/cap colour range of its own.
STYLES = {
    "v3": {"lookalikes": False, "lid_range": False},
    "v4": {"lookalikes": True, "lid_range": True},
}


def parse_weights(text: str | None, names: list[str]) -> list[float]:
    """'bbq150=3,hot160=2' -> weights in the order of `names`, 1.0 where not given."""
    weights = {name: 1.0 for name in names}
    if text:
        for part in text.split(","):
            name, sep, value = part.strip().partition("=")
            if not sep or name not in weights:
                raise ValueError(f"bad weight {part!r}: expected NAME=NUMBER with NAME one of {names}")
            weight = float(value)
            if weight <= 0:
                raise ValueError(f"weight of {name} must be above 0, got {value}")
            weights[name] = weight
    return [weights[name] for name in names]


def pick(rng: random.Random, names: list[str], weights: list[float]) -> str:
    """One flavour, drawn by weight. Equal weights draw exactly as rng.choice(names) did."""
    if len(set(weights)) <= 1:
        return rng.choice(names)
    return rng.choices(names, weights=weights)[0]
