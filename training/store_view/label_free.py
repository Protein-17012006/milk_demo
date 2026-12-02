"""The label-free check: four numbers read from the colour gallery and five rules over them (spec 5.6).

Standard library only: the gate, the stage process and milk-ops (a virtualenv with boto3 and nothing else) all import
it. It does arithmetic and wording; reading the pictures is done elsewhere.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, fields
from datetime import datetime
from pathlib import Path

from training.store_view.holdout_days import ICT

EPS = 1e-9
_TAIL_BYTES = 64 * 1024


@dataclass(frozen=True)
class BoxRead:
    """One Slide box of one release on one frame: the flavour the release gave it, the one the gallery read."""

    release: str
    frame: str
    sku: str
    read_sku: str | None
    far: bool


@dataclass(frozen=True)
class LabelFreeSettings:
    enabled: bool = False
    frames: int = 120
    min_read_boxes: int = 100
    min_read_share: float = 0.70
    max_far_share: float = 0.10
    max_agree_drop: float = 0.02
    max_read_drop: float = 0.20


_LEAST = {"frames": 1, "min_read_boxes": 0}  # the least value of each whole-number setting


def _check(name: str, kind: str, value) -> None:
    """A ValueError naming `label_free.<name>` when `value` is not of the setting's kind: a bool for a switch, a whole
    number (never a bool) of at least its least value for a count, a number (never a bool) from 0 to 1 for a share."""
    if kind == "bool":
        if not isinstance(value, bool):
            raise ValueError(f"label_free.{name} must be true or false, not {value!r}")
    elif kind == "int":
        least = _LEAST.get(name, 0)
        if isinstance(value, bool) or not isinstance(value, int) or value < least:
            raise ValueError(f"label_free.{name} must be a whole number of at least {least}, not {value!r}")
    elif kind == "float":
        if isinstance(value, bool) or not isinstance(value, int | float) or not 0 <= value <= 1:
            raise ValueError(f"label_free.{name} must be a share from 0 to 1, not {value!r}")


def settings_of(settings: dict) -> LabelFreeSettings:
    """The `label_free` block of the settings over the defaults. A block that does not read exactly (not an object, an
    unknown key, a text for the switch, a count that is not a whole number or is below its least value, a share that is
    not a number from 0 to 1) is a ValueError naming the key: never guessed at."""
    block = settings.get("label_free")
    if block is None:
        block = {}
    if not isinstance(block, dict):
        raise ValueError(f"label_free must be an object of settings, not {block!r}")
    known = {f.name: f.type for f in fields(LabelFreeSettings)}
    unknown = sorted(str(key) for key in set(block) - set(known))
    if unknown:
        raise ValueError(f"unknown label_free setting(s): {', '.join(unknown)}")
    for name, value in block.items():
        _check(name, known[name], value)
    return LabelFreeSettings(**block)


def _share(part: int, whole: int) -> float | None:
    return part / whole if whole else None


def numbers(reads: list[BoxRead], frames: int) -> dict:
    boxes = len(reads)
    read = [r for r in reads if r.read_sku is not None]
    agree = sum(1 for r in read if r.read_sku == r.sku)
    far = sum(1 for r in reads if r.far)
    return {
        "frames": frames,
        "boxes": boxes,
        "per_frame": _share(boxes, frames),
        "read": len(read),
        "read_share": _share(len(read), boxes),
        "agree": agree,
        "agree_share": _share(agree, len(read)),
        "far": far,
        "far_share": _share(far, boxes),
    }


def _pct(x: float | None) -> str:
    return f"{100 * (x or 0):.0f}%"


def rules(live: dict, new: dict | None, where: str, s: LabelFreeSettings) -> list[str]:
    """The failure lines of the live release's numbers (rules 1-3) and, when `new` is given, of the new one
    (rules 4 and 5: it may not agree with the gallery much less, nor have far fewer boxes named by it, than the live
    one). Rules 2-5 speak only once rule 1 holds: too few boxes of the live release named means nothing is judged."""
    if live["read"] < s.min_read_boxes:
        return [
            f"cannot measure {where}: the gallery names {live['read']} Slide boxes of the live version "
            f"(needs {s.min_read_boxes})"
        ]
    lines = []
    if (live["read_share"] or 0) < s.min_read_share - EPS:
        lines.append(
            f"shop looks different from the gallery: it names {_pct(live['read_share'])} of Slide boxes on {where} "
            f"(needs {_pct(s.min_read_share)})"
        )
    if (live["far_share"] or 0) > s.max_far_share + EPS:
        lines.append(
            f"possible new product: {_pct(live['far_share'])} of Slide boxes on {where} match no known flavour "
            f"(limit {_pct(s.max_far_share)})"
        )
    if new is not None and (new["agree_share"] or 0) < (live["agree_share"] or 0) - s.max_agree_drop - EPS:
        lines.append(
            f"new version agrees with the gallery on {_pct(new['agree_share'])} of Slide boxes on {where} "
            f"vs live {_pct(live['agree_share'])} (may fall {100 * s.max_agree_drop:.0f} points)"
        )
    if new is not None and new["read"] < live["read"] * (1 - s.max_read_drop) - EPS:
        lines.append(
            f"new version reads fewer Slide boxes: the gallery names {new['read']} on {where} vs live {live['read']} "
            f"(may fall {100 * s.max_read_drop:.0f}%)"
        )
    return lines


def held_out_day_for(entries: list[dict], stage2_started_at: str | None) -> str | None:
    """The newest drawn day among the entries drawn at or before stage 2 began; None when there is none."""
    if not stage2_started_at:
        return None
    began = datetime.fromisoformat(stage2_started_at)
    days = [e["day"] for e in entries if datetime.fromisoformat(e["drawn_at"]) <= began]
    return max(days) if days else None


def harvested_until(frames_dir: Path) -> str | None:
    """The ICT day of the last non-empty row of the camera folder's manifest.jsonl, reading only its last 64 KB."""
    path = Path(frames_dir) / "manifest.jsonl"
    if not path.is_file():
        return None
    with open(path, "rb") as handle:
        size = handle.seek(0, 2)
        start = max(0, size - _TAIL_BYTES)
        handle.seek(start)
        tail = handle.read()
    lines = tail.splitlines()
    if start > 0:
        lines = lines[1:]  # the first line of a cut read may be half a row
    for line in reversed(lines):
        if line.strip():
            stamp = json.loads(line)["capture_timestamp"]
            return datetime.fromisoformat(stamp).astimezone(ICT).date().isoformat()
    return None
