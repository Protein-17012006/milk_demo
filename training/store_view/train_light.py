"""Light changes for the training copies of a frame: `dark` (a dim scene with sensor noise) and `flat` (a washed-out,
low-contrast scene).

`dark` raises the brightness to a power (gamma above 1 darkens, the shadows more than the highlights) and adds one
noise value a pixel. `flat` pulls every pixel's brightness towards the frame's mean brightness. The trainer's own
brightness gain scales every pixel by one constant and never changes how the tones are spread; these two do, and `dark`
also adds noise, which the gain never does.

The cans' flavours are told apart by colour, so a light change must never move hue or saturation. Every change here
multiplies a pixel's three channels by ONE factor, computed from its largest channel; the noise of `dark` is one value a
pixel, added to its three channels. That is why a warm or cool tint and a per-channel gamma were left out: they shift
the channels against each other and so move the hue.

`jpeg` and `shadow` are the benchmark's held-out families (`bench_corrupt.HELD_OUT`) and must never be added here.
"""

from __future__ import annotations

import zlib

import numpy as np

KINDS = ("dark", "flat")
WEIGHTS = {"dark": 0.7, "flat": 0.3}
RANGES = {"dark": {"gamma": (1.4, 2.6), "noise": (3.0, 10.0)}, "flat": {"contrast": (0.55, 0.80)}}


def choose(capture_id: str, share: float) -> dict | None:
    """The light change for a frame, or None. Depends on the capture id alone; the draws are in a fixed order, and
    the first one decides chosen-or-not, so a higher share keeps every frame a lower share chose, with the same spec."""
    rng = np.random.default_rng(zlib.crc32(f"light:{capture_id}".encode()))
    if rng.random() >= share:
        return None
    pick = rng.random()
    if pick < WEIGHTS[KINDS[0]]:
        lo, hi = RANGES["dark"]["gamma"]
        gamma = float(rng.uniform(lo, hi))
        lo, hi = RANGES["dark"]["noise"]
        noise = float(rng.uniform(lo, hi))
        return {"kind": "dark", "gamma": gamma, "noise": noise, "seed": int(rng.integers(0, 2**31))}
    lo, hi = RANGES["flat"]["contrast"]
    return {"kind": "flat", "contrast": float(rng.uniform(lo, hi))}


def _scale(pixels: np.ndarray, v: np.ndarray, v2: np.ndarray) -> np.ndarray:
    """Multiply each pixel's three channels by v2 / v; a pixel with v == 0 gets v2 in all three channels."""
    safe = np.where(v > 0, v, 1.0)
    return np.where((v > 0)[..., None], pixels * (v2 / safe)[..., None], v2[..., None])


def apply(image: np.ndarray, spec: dict) -> np.ndarray:
    """A light-changed copy of a BGR uint8 image (same shape and dtype); the input is not changed."""
    kind = spec["kind"]
    if kind not in KINDS:
        raise ValueError(f"unknown light change: {kind!r}")
    pixels = image.astype(np.float64)
    v = pixels.max(axis=2)
    if kind == "dark":
        v2 = 255.0 * (v / 255.0) ** spec["gamma"]
    else:
        m = v.mean()
        v2 = np.clip(m + spec["contrast"] * (v - m), 0.0, 255.0)
    out = _scale(pixels, v, v2)
    if kind == "dark":
        noise = np.random.default_rng(spec["seed"]).normal(0.0, spec["noise"], v.shape)
        noise = np.clip(noise, -out.min(axis=2), 255.0 - out.max(axis=2))
        out = out + noise[..., None]
    return np.rint(np.clip(out, 0.0, 255.0)).astype(np.uint8)
