"""The cans SAM 3 sees on the shelf and the live release misses: counted, without a flavour.
Design: docs/superpowers/specs/2026-12-22-sam3-count-design.md.

SAM 3 runs in a process of its own (training/store_view/sam3_serve.py, in .venv-sam3). The worker shows it the display
zone of each capture it saves and waits ANSWER_S at most. Whatever happens to that process, the count goes on: a capture
without an answer says why instead of a number.

Settings:
    MILK_SLIDE_FINDER  "sam3" turns it on. It is a setting of the release, so Roll back turns it off
    MILK_SAM3_ROOT     the folder on this machine that holds .venv-sam3 and _sam3/sam3 (the weights)
    MILK_DISPLAY_ZONE  where the shelf is in the frame. Without it nothing says which cans are ours
"""

from __future__ import annotations

import json
import logging
import os
import queue
import subprocess
import threading
import time
from collections.abc import Callable
from pathlib import Path

import numpy as np

from .cvoutput import Detection
from .pipeline import apart, dedupe

log = logging.getLogger("milk.finder")

MIN_CANS = 3  # products the release must name in the zone: fewer, and the zone may hold other goods, tins among them
MIN_SCORE = 0.6  # SAM3_CONF of training/store_view/sam3_boxes.py; a test keeps the two equal
MARGIN_PX = 60  # round the zone, so that no can centred in it is cut (the furthest measured reached 49 px out)
ANSWER_S = 3.0  # an answer takes about 0.2 s
LOAD_S = 300.0
RESTART_S = 600.0  # from one start to the next

REPO = Path(__file__).resolve().parents[2]
_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)

Area = tuple[int, int, int, int]  # x0, y0, x1, y1 in frame pixels


def wanted(raw: str | None) -> bool:
    """MILK_SLIDE_FINDER; left out or empty is off. Anything but "sam3" is refused, so that a mistyped release stops as
    a candidate instead of going live with the finder silently off."""
    value = (raw or "").strip().lower()
    if value not in ("", "sam3"):
        raise ValueError(f"MILK_SLIDE_FINDER must be sam3 or left out, not {raw!r}")
    return value == "sam3"


def python_of(root: Path) -> Path:
    return Path(root) / ".venv-sam3" / ("Scripts/python.exe" if os.name == "nt" else "bin/python")


def weights_of(root: Path) -> Path:
    return Path(root) / "_sam3" / "sam3"


def zone_area(zone: tuple[float, float, float, float], width: int, height: int) -> Area:
    """The display zone (x, y, w, h as fractions of the frame) in the pixels of a frame of this size."""
    x, y, w, h = zone
    return int(x * width), int(y * height), min(width, int((x + w) * width)), min(height, int((y + h) * height))


def centred_in(box, area: Area) -> bool:
    x, y = box[0] + box[2] / 2, box[1] + box[3] / 2
    return area[0] <= x <= area[2] and area[1] <= y <= area[3]


def missed_cans(found: list[Detection], detections: list[Detection], area: Area) -> list[Detection]:
    """What SAM 3 found that counts as a can the release missed: sure enough, one box per can, on no box of the release,
    and centred in the zone (the next table has round sweet tins: 26 of them on one frame)."""
    sure = dedupe([d for d in found if d.confidence >= MIN_SCORE])
    return [d for d in apart(sure, detections) if centred_in(d.box, area)]


class _Helper(threading.Thread):
    """One SAM 3 process and the thread that talks to it, so that the count waits no longer than it wants to."""

    def __init__(self, command: list[str]) -> None:
        super().__init__(daemon=True, name="sam3")
        self.loaded = threading.Event()
        self._pictures: queue.Queue = queue.Queue()
        self._answers: queue.Queue = queue.Queue()
        pipe = subprocess.PIPE
        # its stderr is a pipe too: a helper that hung would else hold the worker's own output open, and the script
        # that restarts a stopped worker waits for that to close
        self._process = subprocess.Popen(
            command, cwd=REPO, stdin=pipe, stdout=pipe, stderr=pipe, creationflags=_NO_WINDOW
        )
        threading.Thread(target=self._log_stderr, daemon=True, name="sam3-log").start()
        self.start()

    def _log_stderr(self) -> None:
        for line in self._process.stderr:
            if text := line.decode("utf-8", "replace").rstrip():
                log.info("sam3: %s", text)

    def run(self) -> None:
        started = time.monotonic()
        try:
            json.loads(self._process.stdout.readline())  # it is ready
            log.info("SAM 3 is ready after %.0f s", time.monotonic() - started)
            self.loaded.set()
            while (picture := self._pictures.get()) is not None:
                height, width = picture.shape[:2]
                self._process.stdin.write(json.dumps({"w": width, "h": height}).encode("ascii") + b"\n")
                self._process.stdin.write(picture.tobytes())
                self._process.stdin.flush()
                self._answers.put(json.loads(self._process.stdout.readline()))
        except (OSError, ValueError):  # the process is gone (a broken pipe, no line) or says what it should not
            pass
        finally:
            self._answers.put(None)
            self._process.kill()
            self._process.wait()

    @property
    def running(self) -> bool:
        return self.is_alive() and self._process.poll() is None

    def ask(self, picture: np.ndarray, wait_s: float) -> dict | None:
        """The answer for this picture; None when it did not come in time or the process is gone."""
        self._pictures.put(picture)
        try:
            return self._answers.get(timeout=wait_s)
        except queue.Empty:
            return None

    def end(self) -> None:
        """Ends the process. The count waits a second at most: the thread sees to a process that is slow to go."""
        self._process.kill()
        self._pictures.put(None)
        self.join(timeout=1.0)


class Finder:
    """Counts the cans the release missed on one frame after another, with a SAM 3 process it starts, watches and, when
    that process fails, starts again."""

    def __init__(
        self,
        zone: tuple[float, float, float, float],
        command: list[str],
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._zone, self._command, self._clock = zone, command, clock
        self._helper: _Helper | None = None
        self._start()

    def extra(self, image: np.ndarray, detections: list[Detection]) -> dict:
        """The record's `extra_cans` for one frame (before any blur) and what the release read on it. Never raises.

        Asked and answered: units, boxes [x, y, w, h, score] in frame pixels, ms. Fewer than MIN_CANS products in the
        zone: 0 units and why. No answer: units None and why."""
        try:
            return self._extra(image, detections)
        except Exception:  # noqa: BLE001 - it must never cost a capture its count
            log.exception("SAM 3: could not count the missed cans")
            return {"units": None, "why": "error"}

    def _extra(self, image: np.ndarray, detections: list[Detection]) -> dict:
        height, width = image.shape[:2]
        area = zone_area(self._zone, width, height)
        why = self._not_ready()  # first: a process that died is started again while the shelf is empty too
        if sum(d.sku_id is not None and centred_in(d.box, area) for d in detections) < MIN_CANS:
            return {"units": 0, "boxes": [], "why": "few cans"}
        if why:
            return {"units": None, "why": why}
        x0, y0 = max(0, area[0] - MARGIN_PX), max(0, area[1] - MARGIN_PX)
        picture = image[y0 : min(height, area[3] + MARGIN_PX), x0 : min(width, area[2] + MARGIN_PX)]
        answer = self._helper.ask(picture, ANSWER_S)
        if answer is None:
            self._stop(f"no answer in {ANSWER_S:g} s")
            return {"units": None, "why": "no answer"}
        found = [Detection(None, None, score, (x + x0, y + y0, w, h)) for x, y, w, h, score in answer["boxes"]]
        cans = missed_cans(found, detections, area)
        boxes = [[*(round(v) for v in d.box), round(d.confidence, 3)] for d in cans]
        return {"units": len(boxes), "boxes": boxes, "ms": answer["ms"]}

    def _not_ready(self) -> str | None:
        """Why SAM 3 cannot be asked now; None when it can. Starts it again when it is gone and RESTART_S has passed."""
        since_start = self._clock() - self._started_at
        if self._helper and not self._helper.running:
            self._stop("its process ended")
        elif self._helper and not self._helper.loaded.is_set() and since_start > LOAD_S:
            self._stop(f"not loaded after {LOAD_S:g} s")
        if self._helper is None:
            if since_start < RESTART_S:
                return "stopped"
            self._start()
            if self._helper is None:
                return "stopped"
        return None if self._helper.loaded.is_set() else "loading"

    def _start(self) -> None:
        self._started_at = self._clock()
        try:
            self._helper = _Helper(self._command)
        except Exception:  # noqa: BLE001 - no such program, no thread to be had: the count goes on
            log.exception("SAM 3 cannot be started")

    def _stop(self, why: str) -> None:
        log.warning("SAM 3 is stopped (%s); the count goes on without it", why)
        self.close()

    def close(self) -> None:
        helper, self._helper = self._helper, None
        if helper:
            helper.end()


class NotSetUp:
    """Stands in for the finder on a machine that lacks something it needs: every capture says what."""

    def __init__(self, missing: str) -> None:
        self._answer = {"units": None, "why": f"not set up: {missing}"}

    def extra(self, image: np.ndarray, detections: list[Detection]) -> dict:
        return dict(self._answer)

    def close(self) -> None:
        pass


def _missing(zone: tuple | None, root: str | None) -> str | None:
    """What this machine lacks to run SAM 3; None when it has everything."""
    if zone is None:
        return "MILK_DISPLAY_ZONE"
    if not root:
        return "MILK_SAM3_ROOT"
    if not python_of(root).is_file():
        return ".venv-sam3"
    if not (weights_of(root) / "config.json").is_file():
        return "_sam3/sam3"
    return None


def open_finder(
    raw: str | None, zone: tuple[float, float, float, float] | None, root: str | None
) -> Finder | NotSetUp | None:
    """The finder the live release asks for (`raw` is its MILK_SLIDE_FINDER), or None when it asks for none. Raises for
    a mistyped setting only."""
    if not wanted(raw):
        return None
    try:
        missing = _missing(zone, root)
    except OSError:  # a folder this account may not look into
        log.exception("SAM 3 cannot be set up")
        missing = "see the worker's log"
    if missing:
        log.error("the release asks for SAM 3, but this machine is not set up for it: %s is missing", missing)
        return NotSetUp(missing)
    module = "training.store_view.sam3_serve"
    return Finder(zone, [str(python_of(root)), "-m", module, "--weights", str(weights_of(root))])
