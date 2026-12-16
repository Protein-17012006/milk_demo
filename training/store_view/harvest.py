"""Gather every stored frame of one camera for training, with one manifest row per capture.

Sources: the hub's frames (kept RetentionDays days, prefix frames/) and the copies of the labelled frames
(AUD-/TRN-, kept for good in the analytics bucket). A capture found in both is one row; its audit ids are listed.
Runs on the laptop, which has the AWS access. The frames go to a folder outside OneDrive, then to HUYHOANG:

    python -m training.store_view.harvest --camera CAM-S01-A --first 2026-11-22 --last 2026-11-25 ^
        --out C:\\Users\\huyho\\milk_store_frames

Writes <out>/<camera>/<YYYY-MM-DD>/<capture_id>.jpg (store days, ICT) and <out>/<camera>/manifest.jsonl. Frames
already on disk are not fetched again.

The hub's frames are found through the captures table, which keeps a row 7 days (the frames stay 30), so a day older
than that comes back with its labelled frames only. Hence the manifest is merged by capture id (R66): every row it
had stays, a capture found again takes its fetched row, a new one is added, and every row's audit ids are read again
from all the camera's audits; nothing is dropped. With --auto-range the days run from the manifest's last day,
which is listed again so that a day harvested half-way is completed, up to yesterday (ICT); --first/--last merge the
same way. On the counting machine a daily task harvests too, so no day outlives its rows before it is fetched.

One harvest at a time (R67): each takes an exclusive OS lock on <out>/<camera>/.harvest.lock for its whole run, and
a second one waits for it up to --lock-wait-min (60) minutes, then stops with exit 3 (R72: ops/cycle.py pauses the
stage to a later night; a failure would back the run off for a day). The OS lets the lock go when its
process ends, however it ends.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
from collections import Counter
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from training.store_view.holdout_days import capture_time

CAPTURES_TABLE = "milk-backend-development-captures"
AUDITS_TABLE = "milk-backend-development-audits"
ICT = timezone(timedelta(hours=7))
CAPTURE_FIELDS = (
    "capture_id, capture_timestamp, image_key, source_bucket, display_visible, display_score, detections_json"
)
LOCK_FILE = ".harvest.lock"
LOCK_WAIT_MIN = 60  # a second harvest waits this long for the first (R67)
LOCK_POLL_S = 5.0
BUSY_EXIT = 3  # ops/cycle.py PAUSE_EXITS
MANIFEST_TRIES = 10
MANIFEST_WAIT_S = 0.5


class HarvestBusy(RuntimeError):
    """Another harvest holds the camera folder's lock."""


def _lock(fd: int) -> bool:
    """Takes the lock without waiting; False when another process holds it."""
    try:
        if sys.platform == "win32":
            import msvcrt

            os.lseek(fd, 0, os.SEEK_SET)
            msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
        else:
            import fcntl

            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        return False
    return True


def _unlock(fd: int) -> None:
    try:
        if sys.platform == "win32":
            import msvcrt

            os.lseek(fd, 0, os.SEEK_SET)
            msvcrt.locking(fd, msvcrt.LK_UNLCK, 1)
        else:
            import fcntl

            fcntl.flock(fd, fcntl.LOCK_UN)
    except OSError:
        pass  # closing the file lets it go anyway


@contextmanager
def harvest_lock(folder: Path, wait_s: float = LOCK_WAIT_MIN * 60, poll_s: float = LOCK_POLL_S) -> Iterator[Path]:
    """An exclusive OS lock on <folder>/.harvest.lock while the block runs (R67): the daily task and a stage's harvest
    never write one manifest at once. Polls for it up to wait_s, then raises HarvestBusy; it is held by the open file,
    so the OS lets it go with the process, however that ends."""
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / LOCK_FILE
    fd = os.open(path, os.O_RDWR | os.O_CREAT)
    try:
        deadline = time.monotonic() + wait_s
        while not _lock(fd):
            left = deadline - time.monotonic()
            if left <= 0:
                raise HarvestBusy(f"another harvest holds {path}; waited {wait_s / 60:g} min")
            time.sleep(min(poll_s, left))
        try:
            yield path
        finally:
            _unlock(fd)
    finally:
        os.close(fd)


def capture_prefix(camera_id: str) -> str:
    """Capture ids of the camera's store: CAM-S01-A -> CAP-S01-."""
    return f"CAP-{camera_id.split('-')[1]}-"


def frame_relpath(capture_id: str, capture_timestamp: str) -> str:
    """Where one frame is kept: a folder per store day (ICT, whatever offset the timestamp carries)."""
    day = datetime.fromisoformat(capture_timestamp).astimezone(ICT).strftime("%Y-%m-%d")
    return f"{day}/{capture_id}.jpg"


def _json_list(value) -> list:
    if not value:
        return []
    return json.loads(value) if isinstance(value, str) else list(value)


def _row(item: dict, bucket: str | None, boxes, audit_ids: list[str]) -> dict:
    score = item.get("display_score")
    return {
        "capture_id": item["capture_id"],
        "capture_timestamp": item["capture_timestamp"],
        # captures from before the display check carry no display_visible: they saw the display (backend/shelf.py)
        "display_visible": item.get("display_visible", True) is not False,
        "display_score": float(score) if score is not None else None,
        "bucket": bucket,
        "image_key": item["image_key"],
        "boxes": _json_list(boxes),
        "audit_ids": audit_ids,
        "path": frame_relpath(item["capture_id"], item["capture_timestamp"]),
    }


def rows_from_captures(items: list[dict]) -> list[dict]:
    """Manifest rows of the hub's captures that kept a frame; the boxes are the live model's."""
    return [_row(it, it.get("source_bucket"), it.get("detections_json"), []) for it in items if it.get("image_key")]


def rows_from_audits(items: list[dict], bucket: str) -> list[dict]:
    """Manifest rows of the labelled frames' copies in the analytics bucket."""
    return [_row(it, bucket, it.get("ai_boxes_json"), [it["audit_id"]]) for it in items if it.get("image_key")]


def merge_rows(hub: list[dict], audits: list[dict]) -> list[dict]:
    """One row per capture, in time order: the hub's frame where it still exists, else the labelled copy; every
    audit id of the capture is listed."""
    by_id: dict[str, dict] = {r["capture_id"]: {**r, "audit_ids": list(r["audit_ids"])} for r in hub}
    for a in audits:
        row = by_id.get(a["capture_id"])
        if row is None:
            by_id[a["capture_id"]] = {**a, "audit_ids": list(a["audit_ids"])}
        else:
            row["audit_ids"].extend(x for x in a["audit_ids"] if x not in row["audit_ids"])
    return sorted(by_id.values(), key=lambda r: (r["capture_timestamp"], r["capture_id"]))


def audit_ids_by_capture(audits: list[dict]) -> dict[str, list[str]]:
    """Every audit id of each capture, from the audits' own items."""
    out: dict[str, list[str]] = {}
    for a in audits:
        ids = out.setdefault(a["capture_id"], [])
        if a["audit_id"] not in ids:
            ids.append(a["audit_id"])
    return out


def merge_manifest(old: list[dict], fetched: list[dict], audit_ids: dict[str, list[str]]) -> list[dict]:
    """The manifest after a fetch, merged by capture id (R66): every row it had stays (a day listed again after the
    captures table dropped its rows still has its frames on disk), a capture found again takes its fetched row, a new
    one is added; every row's audit ids are the given ones (a frame turns scoring or training every hour), in time
    order."""
    by_id = {r["capture_id"]: r for r in old}
    by_id.update((r["capture_id"], r) for r in fetched)
    rows = [{**r, "audit_ids": list(audit_ids.get(r["capture_id"], []))} for r in by_id.values()]
    return sorted(rows, key=lambda r: (r["capture_timestamp"], r["capture_id"]))


def next_range(rows: list[dict], today: date, first: str = "2026-11-22") -> tuple[str, str] | None:
    """The store days to fetch: from the manifest's last day, listed again so that a day harvested half-way is
    completed (without a manifest, from `first`), to yesterday; None once the manifest reaches today."""
    start = date.fromisoformat(max(r["path"][:10] for r in rows)) if rows else date.fromisoformat(first)
    end = today - timedelta(days=1)
    return None if start > end else (start.isoformat(), end.isoformat())


def usable_audits(audits: list[dict]) -> list[dict]:
    """The audits whose capture_timestamp reads with an offset; one without (the R56 case) is skipped and named, never
    raised on (R71), so one bad audit cannot stop every harvest."""
    good = []
    for a in audits:
        if capture_time(None, a.get("capture_timestamp")) is None:
            print("skipped audit with no usable capture_timestamp:", a.get("audit_id"))
        else:
            good.append(a)
    return good


def _all(call, **kw) -> list[dict]:
    items = []
    while True:
        page = call(**kw)
        items += page["Items"]
        if "LastEvaluatedKey" not in page:
            return items
        kw["ExclusiveStartKey"] = page["LastEvaluatedKey"]


def _write_manifest(path: Path, rows: list[dict]) -> None:
    tmp = path.with_name(path.name + ".tmp")
    with open(tmp, "w", encoding="utf-8") as handle:
        for row in rows:
            handle.write(json.dumps(row, ensure_ascii=False) + "\n")
    for attempt in range(MANIFEST_TRIES):  # a reader holding the file blocks the replace on Windows (R73)
        try:
            os.replace(tmp, path)
            return
        except PermissionError:
            if attempt == MANIFEST_TRIES - 1:
                raise
            time.sleep(MANIFEST_WAIT_S)


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--camera", default="CAM-S01-A")
    ap.add_argument("--first", help="first store day, YYYY-MM-DD")
    ap.add_argument("--last", help="last store day, YYYY-MM-DD")
    ap.add_argument("--auto-range", action="store_true", help="from the manifest's last day (again) to yesterday")
    ap.add_argument("--out", type=Path, required=True, help="a folder outside OneDrive")
    ap.add_argument("--profile", default="default")
    ap.add_argument("--region", default="ap-southeast-1")
    ap.add_argument("--workers", type=int, default=16)
    ap.add_argument(
        "--lock-wait-min", type=float, default=LOCK_WAIT_MIN, help="minutes to wait for a harvest already running"
    )
    args = ap.parse_args(argv)
    if args.auto_range == bool(args.first or args.last) or bool(args.first) != bool(args.last):
        ap.error("give either --auto-range, or both --first and --last")

    out = args.out / args.camera
    try:
        with harvest_lock(out, args.lock_wait_min * 60):  # from before the manifest is read to after it is written
            _harvest(args, out)
    except HarvestBusy as exc:
        print(f"harvest: {exc}", file=sys.stderr)
        raise SystemExit(BUSY_EXIT) from None


def analytics_bucket(session) -> str:
    """The backend's bucket that holds the label frames: MILK_ANALYTICS_BUCKET, or the development stack's bucket, which
    is named after the AWS account."""
    named = os.environ.get("MILK_ANALYTICS_BUCKET")
    return named or f"milk-backend-development-{session.client('sts').get_caller_identity()['Account']}"


def _harvest(args: argparse.Namespace, out: Path) -> None:
    import boto3
    from boto3.dynamodb.conditions import Attr, Key
    from botocore.exceptions import ClientError

    manifest = out / "manifest.jsonl"
    old: list[dict] = []
    if manifest.is_file():  # merged into, whatever the range (R66)
        old = [json.loads(line) for line in manifest.read_text(encoding="utf-8").splitlines() if line.strip()]
    if args.auto_range:
        span = next_range(old, datetime.now(ICT).date())
        if span is not None:
            args.first, args.last = span
    else:
        span = (args.first, args.last)

    session = boto3.Session(profile_name=args.profile, region_name=args.region)
    ddb = session.resource("dynamodb")
    all_audits = usable_audits(_all(ddb.Table(AUDITS_TABLE).scan, FilterExpression=Attr("camera_id").eq(args.camera)))
    if span is None:
        # every day is there; the audit lists still change every hour, so they are refreshed
        _write_manifest(manifest, merge_manifest(old, [], audit_ids_by_capture(all_audits)))
        print("no day was missing; audit ids refreshed on", len(old), "manifest rows")
        return
    prefix = capture_prefix(args.camera)
    first, last = args.first.replace("-", ""), args.last.replace("-", "")
    captures = _all(
        ddb.Table(CAPTURES_TABLE).query,
        KeyConditionExpression=Key("camera_id").eq(args.camera)
        & Key("capture_id").between(f"{prefix}{first}", f"{prefix}{last}-999999"),
        ProjectionExpression=CAPTURE_FIELDS,
    )
    audits = [
        a for a in all_audits if args.first <= frame_relpath(a["capture_id"], a["capture_timestamp"])[:10] <= args.last
    ]
    s3 = session.client("s3")
    rows = merge_rows(rows_from_captures(captures), rows_from_audits(audits, analytics_bucket(session)))

    def fetch(row: dict) -> str:
        dest = out / row["path"]
        if dest.is_file() and dest.stat().st_size > 0:
            return "kept"
        dest.parent.mkdir(parents=True, exist_ok=True)
        part = dest.with_suffix(".part")
        try:
            s3.download_file(row["bucket"], row["image_key"], str(part))
        except ClientError as exc:
            if exc.response.get("Error", {}).get("Code") in ("404", "NoSuchKey"):
                return "missing"
            raise
        part.replace(dest)
        return "new"

    with ThreadPoolExecutor(args.workers) as pool:
        results = list(pool.map(fetch, rows))
    present = [row for row, result in zip(rows, results, strict=True) if result != "missing"]
    merged = merge_manifest(old, present, audit_ids_by_capture(all_audits))
    out.mkdir(parents=True, exist_ok=True)
    _write_manifest(manifest, merged)
    print("frames:", dict(Counter(results)), "| manifest rows:", len(merged), f"({len(old)} before)")
    print("per day:", dict(sorted(Counter(r["path"][:10] for r in merged).items())))


if __name__ == "__main__":
    main()
