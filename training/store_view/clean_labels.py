"""Clean labels: which human answers may teach a flavour (operations loop part 4, spec 5.4). Standard library only.

Only the teaching audits (TRN-, REV-, CMP-) that are done give rows. A Right given while the product's name was shown, on
a box of a look-alike group (the Slide flavours), only marks a can (a "mask"): it is not evidence of the flavour. A
blind answer, a corrected flavour, a question-mark box and any product without look-alikes teach the flavour. Scoring
frames (AUD-) and check sheets (CHK-) never give rows. The rows file the CLI writes is the group's: another product's
flavour (a TH pack or a milk box, for the Slide labeller) is left out, since it is neither a Slide precedent nor a Slide
gallery crop; background and mask rows are kept, and so is every missed point.

    python -m training.store_view.clean_labels --audits A.json --config C.json --group slide ^
        --out-rows R.json --out-missed M.json [--held a@x,b@y]
"""

from __future__ import annotations

import argparse
import json
from collections.abc import Callable
from dataclasses import asdict, dataclass
from datetime import datetime
from pathlib import Path

TEACHING_PREFIXES = ("TRN-", "REV-", "CMP-")


@dataclass(frozen=True)
class LabelRow:
    audit_id: str
    capture_id: str
    capture_timestamp: str
    labeled_by: str
    labeled_at: str
    box: tuple[int, int, int, int]
    kind: str  # "flavour" | "mask" | "background"
    sku: str | None


@dataclass(frozen=True)
class MissedPoint:
    audit_id: str
    capture_id: str
    capture_timestamp: str
    labeled_by: str
    x: float
    y: float


def look_alikes_of(config: dict, group: str) -> frozenset[str]:
    """The classes of a camera config group when it has two or more, else nothing (nothing to confuse)."""
    classes = ((config.get("groups") or {}).get(group) or {}).get("classes") or []
    return frozenset(classes) if len(classes) >= 2 else frozenset()


def group_classes(config: dict, group: str) -> frozenset[str]:
    """Every class of a camera config group."""
    return frozenset(((config.get("groups") or {}).get(group) or {}).get("classes") or [])


def group_rows(rows: list[LabelRow], classes: frozenset[str]) -> list[LabelRow]:
    """The rows a group's labeller reads: the flavours of its own classes, every background row and every mask row."""
    return [r for r in rows if r.kind != "flavour" or r.sku in classes]


def answer_kind(verdict: dict, box: dict, look_alikes: frozenset[str]) -> tuple[str, str | None]:
    """("flavour" | "mask" | "background" | "skip", sku) of one answer on one box."""
    v = verdict.get("verdict")
    if v == "not_product":
        return "background", None
    if v == "out_of_scope":
        return "mask", None
    if v not in ("correct", "wrong_sku"):
        return "skip", None
    sku = box.get("sku_id") if v == "correct" else verdict.get("true_sku_id")
    if not sku:
        return "skip", None
    if sku not in look_alikes or verdict.get("blind") or box.get("needs_flavour") or v == "wrong_sku":
        return "flavour", sku
    return "mask", None


def _teaching(audits: list[dict]):
    for a in audits:
        if str(a.get("audit_id", "")).startswith(TEACHING_PREFIXES) and a.get("status") == "done":
            yield a


MALFORMED = (ValueError, TypeError, KeyError, AttributeError)  # bad JSON, a missing key, a value of the wrong shape


def _skip(skipped: list[str] | None, what: str, exc: Exception) -> None:
    """Notes a row that cannot be read (R56): one bad audit must not stop every reader of the labels."""
    if skipped is not None:
        skipped.append(f"{what}: {type(exc).__name__}: {exc}"[:300])


def _audit_rows(a: dict, look_alikes: frozenset[str], held: frozenset[str]) -> list[LabelRow]:
    boxes = {b["box_id"]: b for b in json.loads(a.get("ai_boxes_json") or "[]")}
    out = []
    for v in json.loads(a.get("verdicts_json") or "[]"):
        b = boxes.get(v.get("box_id"))
        if b is None:
            continue
        kind, sku = answer_kind(v, b, look_alikes)
        if kind == "skip":
            continue
        if kind == "flavour" and sku in look_alikes and a.get("labeled_by") in held:
            kind, sku = "mask", None
        box = tuple(int(x) for x in b["box"])
        if len(box) != 4:
            raise ValueError(f"box {b['box']!r} is not x, y, w, h")
        out.append(
            LabelRow(
                a["audit_id"],
                a["capture_id"],
                a.get("capture_timestamp", ""),
                a.get("labeled_by", ""),
                a.get("labeled_at", ""),
                box,
                kind,
                sku,
            )
        )
    return out


def label_rows(
    audits: list[dict],
    look_alikes: frozenset[str],
    held: frozenset[str] = frozenset(),
    skipped: list[str] | None = None,
) -> list[LabelRow]:
    """The rows of the done teaching audits. An audit that cannot be read (bad JSON, a missing key, a box that is not
    four numbers) gives no row; it is named in `skipped`, when given, instead of raising."""
    out = []
    for a in _teaching(audits):
        try:
            out += _audit_rows(a, look_alikes, held)
        except MALFORMED as exc:
            _skip(skipped, str(a.get("audit_id")), exc)
    return out


def missed_points(audits: list[dict], skipped: list[str] | None = None) -> list[MissedPoint]:
    """The missed points of the done teaching audits; an audit whose points cannot be read gives none and is named in
    `skipped`, when given."""
    out = []
    for a in _teaching(audits):
        try:
            out += [
                MissedPoint(
                    a["audit_id"],
                    a["capture_id"],
                    a.get("capture_timestamp", ""),
                    a.get("labeled_by", ""),
                    float(m["x"]),
                    float(m["y"]),
                )
                for m in json.loads(a.get("missed_json") or "[]")
            ]
        except MALFORMED as exc:
            _skip(skipped, str(a.get("audit_id")), exc)
    return out


def gallery_rows(rows: list[LabelRow]) -> list[tuple[str, list[int], str, str]]:
    """(capture_id, box, sku or "none", capture_timestamp) for the flavour and background rows; masks are left out."""
    return [
        (r.capture_id, list(r.box), r.sku if r.kind == "flavour" else "none", r.capture_timestamp)
        for r in rows
        if r.kind in ("flavour", "background")
    ]


def count_flavour_rows(
    rows: list[LabelRow], after: str | None, is_holdout: Callable[[str], bool], skipped: list[str] | None = None
) -> int:
    """Flavour rows labelled after `after` (None = all) whose capture timestamp is not held out (is_holdout takes the
    full ISO timestamp). A row whose capture time is empty or unreadable, or, with `after`, whose labelled-at time is
    (or cannot be compared with it), is not counted; it is named in `skipped`, when given, instead of raising."""
    cut = datetime.fromisoformat(after) if after else None
    n = 0
    for r in rows:
        if r.kind != "flavour":
            continue
        try:
            if not r.capture_timestamp:
                raise ValueError("no capture time")
            datetime.fromisoformat(r.capture_timestamp)
            if is_holdout(r.capture_timestamp):
                continue
            if cut is not None:
                if not r.labeled_at:
                    raise ValueError("no labelled-at time")
                if datetime.fromisoformat(r.labeled_at) <= cut:
                    continue
        except (TypeError, ValueError) as exc:
            _skip(skipped, f"{r.audit_id} {r.capture_id}@{r.box[0]},{r.box[1]}", exc)
            continue
        n += 1
    return n


def save_rows(path, rows: list[LabelRow]) -> None:
    Path(path).write_text(json.dumps([asdict(r) for r in rows]), encoding="utf-8")


def load_rows(path) -> list[LabelRow]:
    return [LabelRow(**{**d, "box": tuple(d["box"])}) for d in json.loads(Path(path).read_text(encoding="utf-8"))]


def save_points(path, points: list[MissedPoint]) -> None:
    Path(path).write_text(json.dumps([asdict(p) for p in points]), encoding="utf-8")


def load_points(path) -> list[MissedPoint]:
    return [MissedPoint(**d) for d in json.loads(Path(path).read_text(encoding="utf-8"))]


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--audits", required=True)
    ap.add_argument("--config", required=True)
    ap.add_argument("--group", required=True)
    ap.add_argument("--out-rows", required=True)
    ap.add_argument("--out-missed", required=True)
    ap.add_argument("--held", default="")
    args = ap.parse_args(argv)
    audits = json.loads(Path(args.audits).read_text(encoding="utf-8"))
    config = json.loads(Path(args.config).read_text(encoding="utf-8"))
    held = frozenset(h for h in args.held.split(",") if h)
    skipped: list[str] = []
    look = look_alikes_of(config, args.group)
    rows = group_rows(label_rows(audits, look, held, skipped), group_classes(config, args.group))
    points = missed_points(audits, skipped)
    save_rows(args.out_rows, rows)
    save_points(args.out_missed, points)
    bad = sorted({s.split(":", 1)[0] for s in skipped})
    print(
        f"{len(rows)} rows, {len(points)} missed points" + (f", {len(bad)} audits skipped (malformed)" if bad else "")
    )
    for line in skipped:
        print(f"skipped {line}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
