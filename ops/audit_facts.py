"""What the audits table says, for the slow loop: new clean flavour labels, held-out scoring frames still pending,
review frames not done. Standard library plus boto3 (imported when a table is opened); no numpy or cv2.

    python -m ops.audit_facts export --camera CAM-S01-A --out audits.json [--env development] [--region ...]

The AWS profile comes from the environment, as run-ops.ps1 sets it.
"""

from __future__ import annotations

import argparse
import json
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from pathlib import Path

from training.store_view.clean_labels import count_flavour_rows, label_rows
from training.store_view.holdout_days import ICT, is_held_out

REGION = "ap-southeast-1"
SCORING_PREFIX = "AUD-"


@dataclass(frozen=True)
class Facts:
    clean_new: int
    holdout_pending: dict[str, int]
    review_pending: frozenset[str]
    skipped: int = 0  # audits and rows that could not be read, left out rather than raised (R56)


def _plain(value):
    if isinstance(value, Decimal):
        return int(value) if value == value.to_integral_value() else float(value)
    if isinstance(value, dict):
        return {k: _plain(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_plain(v) for v in value]
    return value


def scan_audits(table, camera_id: str) -> list[dict]:
    """Every audit row of a camera, all pages, in plain types."""
    from boto3.dynamodb.conditions import Attr

    kwargs = {"FilterExpression": Attr("camera_id").eq(camera_id)}
    rows: list[dict] = []
    while True:
        page = table.scan(**kwargs)
        rows.extend(_plain(item) for item in page.get("Items", []))
        if not page.get("LastEvaluatedKey"):
            return rows
        kwargs["ExclusiveStartKey"] = page["LastEvaluatedKey"]


def export(table, camera_id: str, out: Path) -> int:
    rows = scan_audits(table, camera_id)
    Path(out).write_text(json.dumps(rows), encoding="utf-8")
    return len(rows)


def facts(
    audits: list[dict],
    look_alikes: frozenset[str],
    after: str | None,
    holdout_days: list[str],
    review_audits: frozenset[str] = frozenset(),
    held: frozenset[str] = frozenset(),
    classes: frozenset[str] = frozenset(),
) -> Facts:
    """The facts of the audits. One that cannot be read (bad JSON, a missing key, an empty or unreadable time) is left
    out and counted in `skipped`, never raised: else one bad row stops the labels trigger and stage 2 for good (R56)."""
    skipped: list[str] = []
    found = label_rows(audits, look_alikes, held, skipped)
    rows = [r for r in found if not classes or r.kind != "flavour" or r.sku in classes]
    clean_new = count_flavour_rows(rows, after, lambda ts: is_held_out(ts, holdout_days), skipped)

    pending = {day: 0 for day in holdout_days}
    for a in audits:
        if not str(a.get("audit_id", "")).startswith(SCORING_PREFIX) or a.get("status") == "done":
            continue
        try:
            day = datetime.fromisoformat(a.get("capture_timestamp") or "").astimezone(ICT).date().isoformat()
        except (TypeError, ValueError) as exc:
            skipped.append(f"{a.get('audit_id')}: {exc}")
            continue
        if day in pending:
            pending[day] += 1

    by_id = {a.get("audit_id"): a for a in audits}
    review_pending = frozenset(i for i in review_audits if i not in by_id or by_id[i].get("status") != "done")
    return Facts(clean_new, pending, review_pending, len(skipped))


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="ops.audit_facts")
    sub = p.add_subparsers(dest="cmd", required=True)
    e = sub.add_parser("export", help="write every audit of a camera to a JSON file")
    e.add_argument("--camera", required=True)
    e.add_argument("--out", required=True)
    e.add_argument("--env", default="development")
    e.add_argument("--region", default=REGION)
    args = p.parse_args(argv)

    import boto3

    table = boto3.resource("dynamodb", region_name=args.region).Table(f"milk-backend-{args.env}-audits")
    print(f"{export(table, args.camera, Path(args.out))} audits written to {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
