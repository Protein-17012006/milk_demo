"""The facts of the Model page that people write by hand: the tray lines of a camera and the notes on a version.

    python scripts/model_page_facts.py show FILE
    python scripts/model_page_facts.py write FILE            prints what would change, writes nothing
    python scripts/model_page_facts.py write FILE --live     writes it

FILE is JSON: {"camera_id", "store_id", "lines": [{"from", "to", "edge": [[x, y], ...], "back": [[x, y], ...]}],
"versions": {id: {"what_changed", "live_from"}}}. A part the file does not have is left as it is; "lines" replaces all
the lines of the camera. `show` prints what is stored for the file's camera.

Exit code 0: done; 1: the file has a problem, nothing is written; 2: AWS could not be read or written.
"""

from __future__ import annotations

import argparse
import json
import re
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path

try:
    from scripts import website_release
except ImportError:  # run as a file: its own folder is on the path, the repo is not
    import website_release

VN = timezone(timedelta(hours=7))
STACK, REGION = website_release.STACK, website_release.REGION
FRAME_WIDTH, FRAME_HEIGHT = 2560, 1440
MAX_WHAT_CHANGED = 200  # characters
VERSION_FIELDS = ("what_changed", "live_from")


def _date(value) -> date | None:
    if not isinstance(value, str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
        return None
    try:
        return date.fromisoformat(value)
    except ValueError:
        return None


def _has_zone(value) -> bool:
    try:
        return datetime.fromisoformat(value).tzinfo is not None
    except (TypeError, ValueError):
        return False


def _inside(point) -> bool:
    if not isinstance(point, list) or len(point) != 2:
        return False
    if not all(isinstance(v, (int, float, Decimal)) and not isinstance(v, bool) for v in point):
        return False
    return 0 <= point[0] <= FRAME_WIDTH and 0 <= point[1] <= FRAME_HEIGHT


def _line_problems(where: str, line) -> list[str]:
    if not isinstance(line, dict) or set(line) - {"from", "to", "edge", "back"}:
        return [f"{where}: expected from, to, edge and back"]
    found = []
    start, end = _date(line.get("from")), _date(line.get("to"))
    if start is None:
        found.append(f"{where}: from is not a date (YYYY-MM-DD)")
    if line.get("to") is not None and end is None:
        found.append(f"{where}: to is not a date (YYYY-MM-DD)")
    if start and end and start > end:
        found.append(f"{where}: from is after to")
    for name in ("edge", "back"):
        points = line.get(name)
        if not isinstance(points, list) or len(points) < 2:
            found.append(f"{where}: {name} needs two points or more")
        elif not all(map(_inside, points)):
            found.append(f"{where}: {name} has a point that is not x, y inside {FRAME_WIDTH} x {FRAME_HEIGHT}")
        elif any(right[0] <= left[0] for left, right in zip(points, points[1:], strict=False)):
            found.append(f"{where}: x of {name} must grow from point to point")
    return found


def _version_problems(version_id: str, note, known_versions) -> list[str]:
    where = f"version {version_id}"
    if version_id not in known_versions:
        return [f"{where}: the table has no such version of this camera"]
    if not isinstance(note, dict) or not note or set(note) - set(VERSION_FIELDS):
        return [f"{where}: expected what_changed, live_from or both"]
    found = []
    if "what_changed" in note:
        words = note["what_changed"]
        if not isinstance(words, str) or not words.strip() or len(words) > MAX_WHAT_CHANGED:
            found.append(f"{where}: what_changed must be 1 to {MAX_WHAT_CHANGED} characters")
    if "live_from" in note and not _has_zone(note["live_from"]):
        found.append(f"{where}: live_from must be a time with its zone, such as 2026-01-31T06:00:00+07:00")
    return found


def problems(facts, known_versions) -> list[str]:
    """What is wrong with the facts of a file, one line each; empty when they can be written."""
    if not isinstance(facts, dict):
        return ["the file must hold one JSON object"]
    found = [f"unknown part {name!r}" for name in sorted(set(facts) - {"camera_id", "store_id", "lines", "versions"})]
    found += [f"{n} is missing" for n in ("camera_id", "store_id") if not isinstance(facts.get(n), str) or not facts[n]]
    if "lines" in facts:
        if facts["lines"] == []:
            found.append("lines is empty: that would take every line away; leave the part out to keep them")
        elif isinstance(facts["lines"], list):
            for number, line in enumerate(facts["lines"], start=1):
                found += _line_problems(f"line {number}", line)
        else:
            found.append("lines must be a list")
    if "versions" in facts:
        if isinstance(facts["versions"], dict):
            for version_id, note in facts["versions"].items():
                found += _version_problems(version_id, note, known_versions)
        else:
            found.append("versions must be an object, one entry per version")
    return found


def tables_of(profile: str):
    """The shelf table and the model-versions table of the backend stack."""
    import boto3

    session = boto3.Session(profile_name=profile, region_name=REGION)
    stack = session.client("cloudformation")
    ddb = session.resource("dynamodb")

    def table(logical: str):
        found = stack.describe_stack_resource(StackName=STACK, LogicalResourceId=logical)
        return ddb.Table(found["StackResourceDetail"]["PhysicalResourceId"])

    return table("ShelfTable"), table("ModelVersionsTable")


def _versions_of(table, camera_id: str) -> dict[str, dict]:
    from boto3.dynamodb.conditions import Key

    query = {"KeyConditionExpression": Key("camera_id").eq(camera_id)}
    rows: list[dict] = []
    while True:
        page = table.query(**query)
        rows += page["Items"]
        if "LastEvaluatedKey" not in page:
            return {row["version_id"]: row for row in rows if row["version_id"] != "#state"}
        query["ExclusiveStartKey"] = page["LastEvaluatedKey"]


def _plain(value) -> str:
    """One line of JSON; the table's numbers come back as Decimal."""

    def number(d: Decimal):
        return int(d) if d == int(d) else float(d)

    return json.dumps(value, default=number, sort_keys=True, ensure_ascii=False)


def _same(stored, wanted) -> bool:
    """Equal as JSON, whether a number is an int, a float or a Decimal."""
    return json.loads(_plain(stored), parse_float=Decimal) == json.loads(_plain(wanted), parse_float=Decimal)


def _show(facts: dict, tray: dict, versions: dict) -> None:
    notes = {vid: {name: row.get(name) for name in VERSION_FIELDS} for vid, row in sorted(versions.items())}
    shown = {
        "camera_id": facts["camera_id"],
        "store_id": facts["store_id"],
        "lines": tray.get("lines"),
        "updated_at": tray.get("updated_at"),
        "versions": notes,
    }
    print(_plain(shown))


def _write(facts: dict, tray: dict, versions: dict, shelf, table, live: bool) -> None:
    camera = facts["camera_id"]
    # a line in use has no "to": DynamoDB need not keep a null
    lines = [{k: v for k, v in line.items() if v is not None} for line in facts["lines"]] if "lines" in facts else None
    new_lines = lines is not None and not _same(tray.get("lines"), lines)
    if new_lines:
        print(f"tray#{camera} lines:\n  stored: {_plain(tray.get('lines'))}\n  new:    {_plain(lines)}")
    changes = {}
    for version_id, note in facts.get("versions", {}).items():
        changed = {name: value for name, value in note.items() if versions[version_id].get(name) != value}
        for name, value in changed.items():
            print(
                f"{version_id} {name}:\n  stored: {_plain(versions[version_id].get(name))}\n  new:    {_plain(value)}"
            )
        if changed:
            changes[version_id] = changed
    if not new_lines and not changes:
        print("Nothing differs from what is stored.")
        return
    if not live:
        print("Nothing was written. Add --live to write it.")
        return
    if new_lines:
        item = {"store_id": facts["store_id"], "key": f"tray#{camera}", "lines": lines}
        shelf.put_item(Item={**item, "updated_at": datetime.now(VN).isoformat(timespec="seconds")})
    for version_id, changed in changes.items():
        table.update_item(
            Key={"camera_id": camera, "version_id": version_id},
            UpdateExpression="SET " + ", ".join(f"#{name} = :{name}" for name in changed),
            ExpressionAttributeNames={f"#{name}": name for name in changed},
            ExpressionAttributeValues={f":{name}": value for name, value in changed.items()},
            ConditionExpression="attribute_exists(version_id)",
        )
    print("Written.")


def main(argv: list[str] | None = None) -> int:
    # allow_abbrev off: the rule that asks a person first looks for "--live" as it is written
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter, allow_abbrev=False
    )
    ap.add_argument("action", choices=("show", "write"))
    ap.add_argument("file")
    ap.add_argument("--live", action="store_true")
    ap.add_argument("--profile", default="default")
    args = ap.parse_args(argv)
    from botocore.exceptions import BotoCoreError, ClientError

    try:
        facts = json.loads(Path(args.file).read_text(encoding="utf-8-sig"), parse_float=Decimal)
    except (OSError, ValueError) as error:
        print(f"! cannot read the file: {error}")
        return 1
    ids = [facts.get(name) if isinstance(facts, dict) else None for name in ("camera_id", "store_id")]
    if not all(isinstance(value, str) and value for value in ids):
        print("\n".join(f"! {problem}" for problem in problems(facts, set())))
        return 1
    try:
        shelf, table = tables_of(args.profile)
        versions = _versions_of(table, facts["camera_id"])
        tray = shelf.get_item(Key={"store_id": facts["store_id"], "key": f"tray#{facts['camera_id']}"}).get("Item", {})
        if args.action == "show":
            _show(facts, tray, versions)
            return 0
        found = problems(facts, set(versions))
        if not versions:
            found.append(f"no version of camera {facts['camera_id']} in the table: is its name right?")
        display = {"store_id": facts["store_id"], "key": f"display#{facts['camera_id']}"}
        if "Item" not in shelf.get_item(Key=display):
            found.append(f"store {facts['store_id']} never had a photo of {facts['camera_id']}: are the names right?")
        if found:
            print("\n".join(f"! {problem}" for problem in found))
            return 1
        _write(facts, tray, versions, shelf, table, args.live)
    except ClientError as error:  # its message can hold an account id: name the call and the code only
        code = error.response["Error"]["Code"]
        print(f"! AWS refused {error.operation_name} ({code}).")
        return 2
    except BotoCoreError as error:
        print(f"! Cannot reach AWS from this machine ({type(error).__name__}).")
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
