"""Add a flavour to the Slide look-alike group on stored audits, and put its SKU Master row in once.

Slide cans gain a fifth flavour, so a "flavour not visible" missed mark (any status) and a pending frame's "?" box must
list five look-alikes, not four. Only a group that is exactly the old one is widened, and --old must be a strict subset
of --new (else exit 2, nothing read or written); the run prints both groups first. Without --apply each command only
prints what it would change.

    python -m training.store_view.new_flavour widen --camera CAM-S01-A \
        --old cheese145,hot160,original145,sourcream150 --new bbq150,cheese145,hot160,original145,sourcream150 \
        [--profile default] [--table ...audits] [--apply]
    python -m training.store_view.new_flavour put-sku --row ROW.json [--profile default] [--table ...sku-master] [--apply]
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import boto3
from botocore.exceptions import ClientError

from ops.audit_facts import scan_audits

REGION = "ap-southeast-1"
AUDITS_TABLE = "milk-backend-development-audits"
SKU_TABLE = "milk-backend-development-sku-master"
BAD_INPUT_EXIT = 2


def widen(labels: list[str] | None, old: frozenset[str], new: list[str]) -> list[str] | None:
    """The new group when the labels are exactly the old group, else None."""
    return list(new) if labels is not None and set(labels) == old else None


def _widened(items_json: str | None, old: frozenset[str], new: list[str], wanted) -> str | None:
    """The JSON list with each wanted entry's look_alikes widened, or None when nothing changed."""
    items = json.loads(items_json or "[]")
    changed = False
    for item in items:
        group = widen(item.get("look_alikes"), old, new) if wanted(item) else None
        if group is not None:
            item["look_alikes"] = group
            changed = True
    return json.dumps(items) if changed else None


def widen_audit(audit: dict, old: frozenset[str], new: list[str]) -> dict[str, str]:
    """Attribute name -> new JSON, only for the attributes that change."""
    out: dict[str, str] = {}
    missed = _widened(audit.get("missed_json"), old, new, lambda m: m.get("sku_id") is None)
    if missed is not None:
        out["missed_json"] = missed
    if audit.get("status") == "pending":
        boxes = _widened(audit.get("ai_boxes_json"), old, new, lambda b: bool(b.get("needs_flavour")))
        if boxes is not None:
            out["ai_boxes_json"] = boxes
    return out


def apply_widen(table, audits: list[dict], old: frozenset[str], new: list[str]) -> tuple[list[str], list[str]]:
    """One conditional write per audit: each changed attribute must still hold the text that was read.
    Returns (written, skipped)."""
    written: list[str] = []
    skipped: list[str] = []
    for audit in audits:
        changes = widen_audit(audit, old, new)
        if not changes:
            continue
        names = {f"#a{i}": attr for i, attr in enumerate(changes)}
        values = {}
        sets = []
        conditions = []
        for i, (attr, text) in enumerate(changes.items()):
            values[f":n{i}"] = text
            values[f":o{i}"] = audit[attr]
            sets.append(f"#a{i} = :n{i}")
            conditions.append(f"#a{i} = :o{i}")
        try:
            table.update_item(
                Key={"store_id": audit["store_id"], "audit_id": audit["audit_id"]},
                UpdateExpression="SET " + ", ".join(sets),
                ConditionExpression=" AND ".join(conditions),
                ExpressionAttributeNames=names,
                ExpressionAttributeValues=values,
            )
        except ClientError as e:
            if e.response["Error"]["Code"] != "ConditionalCheckFailedException":
                raise
            skipped.append(audit["audit_id"])
            continue
        written.append(audit["audit_id"])
    return written, skipped


def put_sku(table, row: dict) -> bool:
    """Put the row only when its sku_id is not there yet. False when it already exists."""
    try:
        table.put_item(Item=row, ConditionExpression="attribute_not_exists(sku_id)")
    except ClientError as e:
        if e.response["Error"]["Code"] != "ConditionalCheckFailedException":
            raise
        return False
    return True


def group_error(old: frozenset[str], new: list[str]) -> str | None:
    """Why --old and --new do not widen a group, or None: the old group must be a strict subset of the new one."""
    if old < set(new):
        return None
    return f"--old {','.join(sorted(old))} is not a strict subset of --new {','.join(new)}; nothing read or written"


def _refused(old: frozenset[str], new: list[str]) -> bool:
    error = group_error(old, new)
    if error is not None:
        print(f"error: {error}", file=sys.stderr)
    return error is not None


def run_widen(table, camera: str, old: frozenset[str], new: list[str], do_apply: bool) -> int:
    if _refused(old, new):
        return BAD_INPUT_EXIT
    print(f"old group: {', '.join(sorted(old))}")
    print(f"new group: {', '.join(new)}")
    audits = scan_audits(table, camera)
    todo = [(a, widen_audit(a, old, new)) for a in audits]
    todo = [(a, c) for a, c in todo if c]
    for a, changes in sorted(todo, key=lambda t: t[0]["audit_id"]):
        print(f"{a['audit_id']}  {a.get('status')}  widen {', '.join(sorted(changes))}")
    print(f"{len(todo)} audits of {len(audits)} have a look-alike group to widen")
    if not do_apply:
        print("dry run: nothing written (use --apply)")
        return 0
    written, skipped = apply_widen(table, [a for a, _ in todo], old, new)
    print(f"widened {len(written)}, skipped {len(skipped)}")
    for audit_id in skipped:
        print(f"skipped {audit_id}")
    return 0


def run_put_sku(table, row: dict, do_apply: bool) -> int:
    print(f"SKU Master row {row['sku_id']}: {json.dumps(row, ensure_ascii=False, sort_keys=True)}")
    if not do_apply:
        print("dry run: nothing written (use --apply)")
        return 0
    if put_sku(table, row):
        print(f"put {row['sku_id']}")
    else:
        print(f"{row['sku_id']} already exists, nothing written")
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="command", required=True)
    for name in ("widen", "put-sku"):
        p = sub.add_parser(name)
        p.add_argument("--profile", default="default")
        p.add_argument("--region", default=REGION)
        p.add_argument("--apply", action="store_true")
        if name == "widen":
            p.add_argument("--camera", required=True)
            p.add_argument("--old", required=True)
            p.add_argument("--new", required=True)
            p.add_argument("--table", default=AUDITS_TABLE)
        else:
            p.add_argument("--row", required=True)
            p.add_argument("--table", default=SKU_TABLE)
    args = ap.parse_args(argv)
    if args.command == "widen":
        old, new = frozenset(args.old.split(",")), args.new.split(",")
        if _refused(old, new):  # before AWS is opened
            return BAD_INPUT_EXIT
        return run_widen(_table(args), args.camera, old, new, args.apply)
    row = json.loads(Path(args.row).read_text(encoding="utf-8"))
    return run_put_sku(_table(args), row, args.apply)


def _table(args):
    return boto3.Session(profile_name=args.profile, region_name=args.region).resource("dynamodb").Table(args.table)


if __name__ == "__main__":
    raise SystemExit(main())
