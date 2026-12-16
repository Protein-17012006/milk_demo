"""The files of an auto-label run: a group's camera config, the proposals folders, frame paths and regions."""

from __future__ import annotations

import argparse
import json
from collections.abc import Callable
from datetime import time
from pathlib import Path

import numpy as np

from training.store_view.auto_label import Decision, Track
from training.store_view.proposers import Proposal
from training.store_view.slide_gallery import GalleryVote

FRAME_SIZE = (2560, 1440)


def load_group(path: Path, name: str) -> dict:
    """One product group of a camera's config: region (x0, y0, x1, y1), classes, prompts {source, keyframes}."""
    cfg = json.loads(Path(path).read_text(encoding="utf-8"))
    g = cfg["groups"][name]
    return {
        "camera": cfg["camera"],
        "region": tuple(g["region"]),
        "classes": list(g["classes"]),
        "prompts": g["prompts"],
    }


def _track_json(t: Track) -> dict:
    return {
        "id": t.id,
        "box": list(t.box),
        "seen": {c: {s: [list(p.box), p.conf, p.sku] for s, p in slot.items()} for c, slot in t.seen.items()},
        "votes": {c: [v.sku, v.share, v.votes, v.none_hit] for c, v in t.votes.items()},
        "colour": None if t.colour is None else [round(float(v), 5) for v in t.colour],
    }


def _segment_json(seg_id: str, keyframe, split: str, frames: list[str], tracks: list[Track], decisions) -> dict:
    return {
        "segment": seg_id,
        "keyframe": keyframe,
        "split": split,
        "frames": frames,
        "tracks": [_track_json(t) for t in tracks],
        "decisions": {k: [d.status, d.sku, d.reason] for k, d in decisions.items()},
    }


def _track_from(d: dict) -> Track:
    t = Track(d["id"], tuple(d["box"]))
    t.seen = {
        c: {s: Proposal(s, tuple(b), conf, sku) for s, (b, conf, sku) in slot.items()} for c, slot in d["seen"].items()
    }
    t.votes = {c: GalleryVote(*v) for c, v in d["votes"].items()}
    t.colour = None if d.get("colour") is None else np.array(d["colour"], dtype=float)
    return t


def load_proposals(folder: Path) -> list[dict]:
    """Each segment file: {segment, keyframe, split, frames, tracks: [Track], decisions: {id: Decision}}."""
    out = []
    for p in sorted(folder.glob("seg-*.json")):
        d = json.loads(p.read_text(encoding="utf-8"))
        d["tracks"] = [_track_from(t) for t in d["tracks"]]
        d["decisions"] = {k: Decision(*v) for k, v in d["decisions"].items()}
        out.append(d)
    return out


def _paths(frames_dir: Path) -> dict[str, Path]:
    return {p.stem: p for p in frames_dir.glob("*/*.jpg")}


def _proposed(path: Path) -> bool:
    """Whether the segment has a proposal file that reads; a truncated one counts as missing."""
    try:
        json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return False
    return True


def _loader(frames_dir: Path) -> Callable[[str], np.ndarray | None]:
    import cv2

    paths = _paths(frames_dir)
    return lambda cid: cv2.imread(str(paths[cid])) if cid in paths else None


def window_around(region: tuple[int, int, int, int], size: tuple[int, int] = FRAME_SIZE, side: int = 1280):
    """A side x side window of the frame, at native size, starting at the region's corner and pushed back inside."""
    x0 = max(0, min(region[0], size[0] - side))
    y0 = max(0, min(region[1], size[1] - side))
    return (x0, y0, x0 + side, y0 + side)


def _clock(text: str) -> time:
    try:
        return time.fromisoformat(text)
    except ValueError:
        raise argparse.ArgumentTypeError(f"{text!r} is not HH:MM") from None
