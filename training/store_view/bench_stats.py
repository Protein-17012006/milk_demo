"""Statistics for samples that come in clusters: frames of one episode look alike, so they are not independent.

Standard library only. The robustness benchmark calls these to put an interval on a recall measured over episodes.
A division by zero gives None, never an exception and never 0.
"""

from __future__ import annotations

import itertools
import math
import random

MIN_CLUSTERS = 6
DEFAULT_ICC = 0.2
_EXACT_MAX = 16
_EPS = 1e-12


def wilson(k: float, n: float, z: float = 1.96) -> tuple[float, float] | None:
    """The Wilson score interval of k successes in n trials; n may be an effective (fractional) sample size."""
    if n <= 0:
        return None
    p = k / n
    z2 = z * z
    denom = 1 + z2 / n
    centre = (p + z2 / (2 * n)) / denom
    half = z * math.sqrt(p * (1 - p) / n + z2 / (4 * n * n)) / denom
    return max(0.0, centre - half), min(1.0, centre + half)


def icc(clusters: list[tuple[int, int]]) -> float | None:
    """One-way ANOVA estimate of the intra-cluster correlation of (successes, size) clusters, clipped to [0, 1]."""
    k = len(clusters)
    total = sum(n for _, n in clusters)
    if k < 2 or total - k <= 0:
        return None
    p = sum(x for x, _ in clusters) / total
    msb = sum(n * (x / n - p) ** 2 for x, n in clusters if n > 0) / (k - 1)
    msw = sum(x * (1 - x / n) for x, n in clusters if n > 0) / (total - k)
    n0 = (total - sum(n * n for _, n in clusters) / total) / (k - 1)
    denom = msb + (n0 - 1) * msw
    if abs(denom) < _EPS:
        return None
    return min(1.0, max(0.0, (msb - msw) / denom))


def effective_n(sizes: list[int], icc: float) -> float:
    """N / (1 + (m - 1) * icc) with m = sum(n^2) / N: the sample size of independent frames worth the clusters."""
    total = sum(sizes)
    if total <= 0:
        return 0.0
    m = sum(n * n for n in sizes) / total
    return total / (1 + (m - 1) * icc)


def ratio_ci(clusters: list[tuple[float, float]], reps: int = 2000, seed: int = 0) -> tuple[float, float] | None:
    """Cluster bootstrap 2.5-97.5 percentile interval of sum(numerator) / sum(denominator)."""
    if not clusters:
        return None
    rng = random.Random(seed)
    ratios = []
    for _ in range(reps):
        draw = rng.choices(clusters, k=len(clusters))
        den = sum(d for _, d in draw)
        if den != 0:
            ratios.append(sum(u for u, _ in draw) / den)
    if not ratios:
        return None
    ratios.sort()
    return ratios[int(0.025 * len(ratios))], ratios[min(len(ratios) - 1, int(0.975 * len(ratios)))]


def sign_flip_p(diffs: list[float], reps: int = 20000, seed: int = 0) -> float:
    """Two-sided sign-flip test on |sum(d)|: exact up to 16 non-zero differences, sampled beyond."""
    ds = [d for d in diffs if d != 0]
    if not ds:
        return 1.0
    bar = abs(sum(ds)) - _EPS
    if len(ds) <= _EXACT_MAX:
        hits = sum(
            abs(sum(s * d for s, d in zip(signs, ds, strict=True))) >= bar
            for signs in itertools.product((1, -1), repeat=len(ds))
        )
        return hits / 2 ** len(ds)
    rng = random.Random(seed)
    hits = sum(abs(sum(d if rng.random() < 0.5 else -d for d in ds)) >= bar for _ in range(reps))
    return (hits + 1) / (reps + 1)
