"""Reopen old teaching frames whose look-alike Slide answers followed the model's name, so people answer them blind.

Before blind labels the labeller showed the model's suggested flavour and people confirmed it, so a non-blind Right on a
look-alike box only masks (clean_labels.answer_kind). Without --apply this only lists those frames (each with its
capture time, the answers to be taken out with the SKU suggested on their box, and how many answers it keeps) and
counts them. With --apply each frame is reopened (status pending) with its old answers kept in
verdicts_before_blind_json and the re-judged answers taken out of verdicts_json, in one conditional write.

    python -m training.store_view.rejudge --camera CAM-S01-A --config training/store_view/cameras/CAM-S01-A.json \
        --profile default [--apply]
"""

from __future__ import annotations

import argparse
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

import boto3
from botocore.exceptions import ClientError

from ops.audit_facts import scan_audits
from training.store_view.clean_labels import answer_kind, look_alikes_of

REGION = "ap-southeast-1"
DEFAULT_TABLE = "milk-backend-development-audits"


def _rejudged(audit: dict, look_alikes: frozenset[str]) -> set[str]:
    """Box ids of the answers that only mask: a Right on a look-alike box, not blind, not a question box."""
    boxes = {b.get("box_id"): b for b in json.loads(audit.get("ai_boxes_json") or "[]")}
    out = set()
    for v in json.loads(audit.get("verdicts_json") or "[]"):
        box = boxes.get(v.get("box_id"))
        if box is not None and v.get("verdict") == "correct" and answer_kind(v, box, look_alikes)[0] == "mask":
            out.add(v.get("box_id"))
    return out


def needs_rejudge(audit: dict, look_alikes: frozenset[str]) -> bool:
    if not str(audit.get("audit_id", "")).startswith(("TRN-", "CMP-")) or audit.get("status") != "done":
        return False
    return bool(_rejudged(audit, look_alikes))


def plan(audits: list[dict], look_alikes: frozenset[str]) -> list[str]:
    return sorted(a["audit_id"] for a in audits if needs_rejudge(a, look_alikes))


def describe(audit: dict, look_alikes: frozenset[str]) -> str:
    """One frame of the list for the owner's OK (R65): its capture time, the answers taken out (box id and the
    suggested SKU the person followed) and how many answers it keeps."""
    boxes = {b.get("box_id"): b for b in json.loads(audit.get("ai_boxes_json") or "[]")}
    verdicts = json.loads(audit.get("verdicts_json") or "[]")
    drop = _rejudged(audit, look_alikes)
    removed = [f"{v.get('box_id')} {boxes[v.get('box_id')].get('sku_id')}" for v in verdicts if v.get("box_id") in drop]
    kept = sum(1 for v in verdicts if v.get("box_id") not in drop)
    when = audit.get("capture_timestamp") or "?"
    return f"{audit['audit_id']}  {when}  remove {', '.join(removed)}; keep {kept}"


def apply(
    table, store_id: str, audit_ids: list[str], now: str, look_alikes: frozenset[str]
) -> tuple[list[str], list[str]]:
    """Reopen each frame in one conditional write. Returns (reopened, skipped)."""
    reopened: list[str] = []
    skipped: list[str] = []
    for audit_id in audit_ids:
        item = table.get_item(Key={"store_id": store_id, "audit_id": audit_id}, ConsistentRead=True).get("Item")
        if item is None or not needs_rejudge(item, look_alikes):
            skipped.append(audit_id)
            continue
        old = item["verdicts_json"]
        drop = _rejudged(item, look_alikes)
        kept = [v for v in json.loads(old) if v.get("box_id") not in drop]
        try:
            table.update_item(
                Key={"store_id": store_id, "audit_id": audit_id},
                UpdateExpression=(
                    "SET #s = :pending, verdicts_before_blind_json = :old, verdicts_json = :kept, "
                    "rejudge_requested_at = :now"
                ),
                ConditionExpression="#s = :done AND attribute_not_exists(verdicts_before_blind_json) AND verdicts_json = :old",
                ExpressionAttributeNames={"#s": "status"},
                ExpressionAttributeValues={
                    ":pending": "pending",
                    ":done": "done",
                    ":old": old,
                    ":kept": json.dumps(kept),
                    ":now": now,
                },
            )
        except ClientError as e:
            if e.response["Error"]["Code"] != "ConditionalCheckFailedException":
                raise
            skipped.append(audit_id)
            continue
        reopened.append(audit_id)
    return reopened, skipped


def run(table, camera: str, config: dict, group: str, do_apply: bool, now: str) -> int:
    audits = scan_audits(table, camera)
    look = look_alikes_of(config, group)
    ids = plan(audits, look)
    by_id = {a["audit_id"]: a for a in audits}
    for audit_id in ids:
        print(describe(by_id[audit_id], look))
    print(f"{len(ids)} frames of {len(audits)} audits need a blind answer again")
    if not do_apply:
        print("dry run: nothing written (use --apply)")
        return 0
    stores = {a["audit_id"]: a["store_id"] for a in audits if "store_id" in a}
    reopened: list[str] = []
    skipped: list[str] = []
    for store in sorted({stores[i] for i in ids}):
        r, s = apply(table, store, [i for i in ids if stores[i] == store], now, look)
        reopened += r
        skipped += s
    print(f"reopened {len(reopened)}, skipped {len(skipped)}")
    for audit_id in skipped:
        print(f"skipped {audit_id}")
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--camera", required=True)
    ap.add_argument("--config", required=True)
    ap.add_argument("--group", default="slide")
    ap.add_argument("--profile", default="default")
    ap.add_argument("--table", default=DEFAULT_TABLE)
    ap.add_argument("--region", default=REGION)
    ap.add_argument("--apply", action="store_true")
    args = ap.parse_args(argv)
    config = json.loads(Path(args.config).read_text(encoding="utf-8"))
    table = boto3.Session(profile_name=args.profile, region_name=args.region).resource("dynamodb").Table(args.table)
    now = datetime.now(timezone(timedelta(hours=7))).isoformat(timespec="seconds")
    return run(table, args.camera, config, args.group, args.apply, now)


if __name__ == "__main__":
    raise SystemExit(main())
