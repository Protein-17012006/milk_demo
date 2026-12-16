"""Small file and argument helpers of the training tools (standard library only)."""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path


def write_whole(path: Path, text: str) -> None:
    """The file is whole or absent: written beside, then moved over."""
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(text, encoding="utf-8")
    os.replace(tmp, path)


def write_json(path: Path, data) -> None:
    """write_whole for JSON, making the folder first."""
    path.parent.mkdir(parents=True, exist_ok=True)
    write_whole(path, json.dumps(data, indent=1))


def region_arg(text: str) -> tuple[int, int, int, int]:
    """argparse type: "x0,y0,x1,y1" in pixels."""
    try:
        x0, y0, x1, y1 = (int(v) for v in text.split(","))
    except ValueError:
        raise argparse.ArgumentTypeError(f"{text!r} is not x0,y0,x1,y1") from None
    return x0, y0, x1, y1
