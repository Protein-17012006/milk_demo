"""Where every file of the slow loop lives, which settings apply, and what state each training run is in.

Standard library only: the job runner's venv has no numpy or cv2. Everything of the slow loop sits under the
Datagent root on the counting machine; nothing of it goes into the repo.
"""

from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass, field, fields
from datetime import datetime
from pathlib import Path

from training.store_view.holdout_days import ICT

STATUSES = (
    "created",
    "stage1_running",
    "stage1_paused",
    "stage1_done",
    "stage2_running",
    "stage2_paused",
    "done",
    "failed",
)

_VENVS = {"ops": ".venv-ops", "label": ".venv-label", "sam3": ".venv-sam3", "worker": ".venv"}


@dataclass(frozen=True)
class Layout:
    root: Path
    camera: str

    @property
    def training(self) -> Path:
        return self.root / "training" / self.camera

    @property
    def runs(self) -> Path:
        return self.training / "runs"

    @property
    def holdout_file(self) -> Path:
        return self.training / "holdout_days.json"

    @property
    def settings_file(self) -> Path:
        return self.training / "settings.json"

    @property
    def segments_dir(self) -> Path:
        return self.training / "segments" / "slide"

    @property
    def proposals(self) -> Path:
        return self.training / "proposals"

    @property
    def holdout_proposals(self) -> Path:
        return self.training / "holdout_proposals"

    @property
    def negatives_dir(self) -> Path:
        return self.training / "negatives"

    @property
    def frames(self) -> Path:
        return self.root / "store_frames" / self.camera

    @property
    def truth(self) -> Path:
        return self.root / "store_labels" / "slide" / "truth.json"

    @property
    def th_segments(self) -> Path:
        return self.root / "store_labels" / "segments.json"

    @property
    def th_labels(self) -> Path:
        return self.root / "store_labels" / "yolo"

    @property
    def yoloe(self) -> Path:
        return self.root / "_sam3" / "yoloe-11l-seg.pt"

    @property
    def sam3(self) -> Path:
        """The folder of SAM 3's weights: a copy on disk, as SYSTEM sees no user's Hugging Face cache."""
        return self.root / "_sam3" / "sam3"

    @property
    def releases(self) -> Path:
        return self.root / "releases"

    @property
    def synthetic(self) -> list[Path]:
        return [self.root / "slide_synth" / "dataset_v2", self.root / "slide_synth" / "dataset_v3"]

    @property
    def repo(self) -> Path:
        return self.root / "milk_demo"

    @property
    def worker_env(self) -> Path:
        return self.root / "worker.env"

    @property
    def camera_config(self) -> Path:
        return self.repo / "training" / "store_view" / "cameras" / f"{self.camera}.json"

    def python(self, venv: str) -> Path:
        if venv not in _VENVS:
            raise ValueError(f"unknown venv {venv!r}; expected one of {sorted(_VENVS)}")
        return self.root / _VENVS[venv] / "Scripts" / "python.exe"


def load_settings(layout: Layout) -> dict:
    """The camera config's `training` block, then the local settings.json laid over it (shallow)."""
    config = json.loads(layout.camera_config.read_text(encoding="utf-8"))
    settings = dict(config.get("training") or {})
    try:
        local = json.loads(layout.settings_file.read_text(encoding="utf-8"))
    except FileNotFoundError:
        local = {}
    settings.update(local)
    return settings


def in_night(now: datetime, night: tuple[str, str]) -> bool:
    """Whether `now`'s clock time is inside the window [start, end); the window may cross midnight."""
    start, end = night
    t = now.strftime("%H:%M")
    if start <= end:
        return start <= t < end
    return t >= start or t < end


@dataclass
class RunState:
    id: str
    status: str
    stage: int
    created_at: str
    trigger: str
    step: str | None = None
    done: list[str] = field(default_factory=list)
    heartbeat_at: str | None = None
    restarts: int = 0
    pushed_at: str | None = None
    cutoff: str | None = None
    review_audits: list[str] = field(default_factory=list)
    labels_until: str | None = None
    base_release: str | None = None
    label_release: str | None = None  # the proposers' release, fixed as stage 1 starts with no step done; None: live
    stage2_started_at: str | None = None
    outcome: dict | None = None
    error: str | None = None
    recorded_at: str | None = None
    ended_at: str | None = None
    fed_back_at: str | None = None


def new_run_id(now: datetime) -> str:
    return "train-" + now.strftime("%Y%m%d-%H%M")


def _state_path(layout: Layout, run_id: str) -> Path:
    return layout.runs / run_id / "state.json"


def read_run(layout: Layout, run_id: str) -> RunState:
    raw = json.loads(_state_path(layout, run_id).read_text(encoding="utf-8"))
    known = {f.name for f in fields(RunState)}
    return RunState(**{k: v for k, v in raw.items() if k in known})


def write_run(layout: Layout, state: RunState) -> None:
    path = _state_path(layout, state.id)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(asdict(state), indent=2), encoding="utf-8")
    os.replace(tmp, path)


def list_runs(layout: Layout) -> list[RunState]:
    if not layout.runs.is_dir():
        return []
    return [read_run(layout, d.name) for d in sorted(layout.runs.iterdir()) if (d / "state.json").is_file()]


STOPPED_BY_HAND = "stopped by hand"


def stop_run(layout: Layout, run_id: str, reason: str, now: datetime) -> RunState:
    """Ends a waiting run (created, paused, stage 1 done) as failed with `reason`; a running or ended run is refused.
    Its step becomes "stopped by hand", so the Model page's Stopped row never reads "stopped at None" (R19)."""
    run = read_run(layout, run_id)
    if run.status in ("stage1_running", "stage2_running", "done", "failed"):
        raise ValueError(f"run {run_id} is {run.status}; only a waiting run can be stopped")
    run.status, run.error, run.step = "failed", reason, STOPPED_BY_HAND
    run.ended_at = now.astimezone(ICT).isoformat(timespec="seconds")
    write_run(layout, run)
    return run
