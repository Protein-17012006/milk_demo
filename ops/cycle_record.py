"""The record a run leaves when a stage ends, runs/<id>/run.json (spec 5.11): data, labels, outcomes and the code's commit."""

from __future__ import annotations

import json
import re
import subprocess
from collections import Counter, defaultdict
from collections.abc import Iterable
from pathlib import Path

from ops.cycle_process import STEPS_FILE, _write_json
from ops.cycle_result import label_counts
from ops.cycle_state import Layout, RunState, load_settings

RECORD_FILE = "run.json"


_SEGMENT_DAY = re.compile(r"^seg-(\d{8})-")


def head_commit(repo: Path) -> str:
    """The commit the code runs from (git rev-parse HEAD), or "" when it cannot be told. The stage runs as SYSTEM, which
    git would not trust with a repo another user owns, hence safe.directory for this one command; and SYSTEM's PATH
    may have no git, so then .git/HEAD is read (R65)."""
    if not (Path(repo) / ".git").exists():
        return ""
    try:
        done = subprocess.run(
            ["git", "-c", "safe.directory=*", "-C", str(repo), "rev-parse", "HEAD"],
            capture_output=True,
            text=True,
            timeout=60,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):  # no git on PATH (or it hung): the files tell
        return _read_head(Path(repo) / ".git")
    return done.stdout.strip() if done.returncode == 0 else ""


_SHA = re.compile(r"[0-9a-f]{40}")


def _read_head(git: Path) -> str:
    """HEAD's commit from the files of a .git folder: HEAD itself when detached, else the ref file it names, else that
    ref in packed-refs; "" when none of them tells."""
    try:
        head = (git / "HEAD").read_text(encoding="utf-8").strip()
        if not head.startswith("ref:"):
            return head if _SHA.fullmatch(head) else ""
        ref = head.removeprefix("ref:").strip()
        if (git / ref).is_file():
            found = (git / ref).read_text(encoding="utf-8").strip()
            return found if _SHA.fullmatch(found) else ""
        if (git / "packed-refs").is_file():
            for line in (git / "packed-refs").read_text(encoding="utf-8").splitlines():
                sha, _, name = line.partition(" ")
                if name.strip() == ref and _SHA.fullmatch(sha):
                    return sha
    except OSError:
        pass
    return ""


def _count(values: Iterable) -> dict:
    return dict(sorted(Counter(values).items()))


def _audit_type(audit_id: str) -> str:
    return str(audit_id).split("-", 1)[0]  # TRN, REV or CMP


def _segment_day(segment: dict) -> str:
    match = _SEGMENT_DAY.match(str(segment.get("id", "")))
    return match.group(1) if match else "?"


def _segment_summary(days: dict, segments: list[dict]) -> dict:
    per_day = Counter(_segment_day(s) for s in segments)
    return {
        "segments": len(segments),
        "by_kind": _count(f"{s.get('kind')}/{s.get('split')}" for s in segments),
        "days": {d: {**days.get(d, {}), "segments": per_day.get(d, 0)} for d in sorted(set(days) | set(per_day))},
        "dropped_days": sorted(d for d, v in days.items() if not v.get("usable", True)),
    }


def _row_summary(name: str, rows: list[dict], missed: list | None) -> dict:
    return {
        "file": name,
        "rows": len(rows),
        "by_kind": _count(r.get("kind") for r in rows),
        "by_class": _count(r["sku"] for r in rows if r.get("kind") == "flavour" and r.get("sku")),
        "by_source": _count(_audit_type(r.get("audit_id", "")) for r in rows),
        "missed_points": None if missed is None else len(missed),
    }


def _used_summary(used: dict[str, str]) -> dict:
    ids: dict[str, list[str]] = defaultdict(list)
    for audit_id in sorted(used):
        ids[_audit_type(audit_id)].append(audit_id)
    frames, labellers = label_counts(used)
    return {
        "count": {kind: len(v) for kind, v in sorted(ids.items())},
        "ids": dict(sorted(ids.items())),
        "label_frames": frames,
        "labellers": labellers,
    }


def write_run_record(layout: Layout, state: RunState, commit: str) -> Path:
    """runs/<id>/run.json (spec 5.11), gathered from the run's files. A file not written yet is left out, so the
    record grows as the run goes on; one that cannot be read is named under "unreadable"."""
    run_dir = layout.runs / state.id
    unreadable: list[str] = []

    def load(path: Path):
        if not path.is_file():
            return None
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            unreadable.append(str(path))
            return None

    try:
        group = load_settings(layout)["group"]
        config = json.loads(layout.camera_config.read_text(encoding="utf-8"))["groups"][group]
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        group, config = None, {}
    record: dict = {
        "id": state.id,
        "group": group,
        "trigger": state.trigger,
        "status": state.status,
        "stage": state.stage,
        "step": state.step,
        "created_at": state.created_at,
        "stage2_started_at": state.stage2_started_at,
        "ended_at": state.ended_at,
        "commit": commit,
        "base_release": state.base_release,
        "labels_until": state.labels_until,
        "region": config.get("region"),
        "truth_region": config.get("truth_region"),
        "steps": load(run_dir / STEPS_FILE) or {},
    }
    if group:
        segments_dir = layout.training / "segments" / group
        days, segments = load(segments_dir / "days.json"), load(segments_dir / "all.json")
        if days is not None or segments is not None:
            record["segments"] = _segment_summary(days or {}, segments or [])
    names = load(run_dir / "names.json")
    if names is not None:
        record["names"] = names
    base = load(run_dir / "base.json")
    if isinstance(base, dict) and base.get("weights"):
        record["base_weights"] = base["weights"]
        if base.get("reason"):
            record["base_reason"] = base["reason"]
    rows_name = "rows2.json" if (run_dir / "rows2.json").is_file() else "rows.json"
    rows = load(run_dir / rows_name)
    if rows is not None:
        record["labels"] = _row_summary(rows_name, rows, load(run_dir / rows_name.replace("rows", "missed")))
    used = load(run_dir / "labels" / "used_audits.json")
    if used is not None:
        record["used_audits"] = _used_summary(used)
    pushed = load(run_dir / "pushed.json")
    if pushed is not None:
        audits = load(run_dir / "audits2.json")
        done = None if audits is None else {a.get("audit_id") for a in audits if a.get("status") == "done"}
        answered = None if done is None else sorted(a for a in pushed.get("audits", []) if a in done)
        record["review"] = {
            "pushed": pushed,
            "pushed_at": state.pushed_at,
            "cutoff": state.cutoff,
            "answered": answered,
        }
    for key, name in (
        ("labels_written", "labels/summary.json"),  # with the cans a person's answer took from the machine (R62)
        ("dataset", "dataset/README.json"),
        ("data_check", "dataset/check.json"),
        ("train", "train/train.json"),
        ("gate1", "gate1.json"),
        ("gate", "gate.json"),
        ("result", "result.json"),
    ):
        value = load(run_dir / name)
        if value is not None:
            record[key] = value
    if state.label_release:  # the run's own value, not what the settings say now
        record["label_release"] = state.label_release
    record.update(outcome=state.outcome, error=state.error)
    if unreadable:
        record["unreadable"] = unreadable
    path = run_dir / RECORD_FILE
    _write_json(path, record)
    return path
