"""Copies what the counting machine alone holds to S3: releases, training runs, harvested store frames, the gallery
and the models (S3 keeps a store frame 30 days; this machine keeps them all).

Once a day it lists what is in the bucket and sends each file that is missing there, has another size, or changed here
since it was sent. It never deletes in the bucket: a file removed here stays there, and the bucket keeps a replaced
file's old version for a while (infra/backend.yaml). Settings files (*.env*) and keys are never sent. After --hours it
stops, so that it is off the line when the store's stream starts; the next night goes on with what is left.

    python -m ops.backup --root C:\\Users\\huyho\\Datagent [--hours 6] [--dry-run]

Runs as the scheduled task milk-backup (worker/windows/run-backup.ps1) with the machine's AWS profile.
"""

from __future__ import annotations

import argparse
import logging
import os
import sys
import time
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from datetime import UTC, datetime
from fnmatch import fnmatch
from pathlib import Path

log = logging.getLogger("ops.backup")
REGION = "ap-southeast-1"
PREFIX = "backup/gpu"
# In the order they are sent: what cannot be made again first. Left out: the bought and drawn training sets, which are
# also on laptop-hoang or can be built again (store_dataset_v1, slide_synth, cctv_dataset, _robust_bench)
WHAT = (
    "releases",
    "store_labels",
    "training",
    "gallery",
    "slide_gallery",
    "display_refs_*.npz",
    "TRAINING.md",
    "store_frames",
    "carton_recognition",
    "carton_recognition_v2",
    "yolo",
)
SKIP_FILES = ("*.env*", "*.pem", "*.key", "credentials*", "*.part", "*.tmp", "*.pyc")
SKIP_DIRS = ("__pycache__", ".git", ".venv", ".venv-ops", "node_modules")
HOURS = 6.0  # from 23:30 to 05:30: the hub, and with it the store's stream, starts at 05:45
SETTLED_S = 60  # a file changed in the last minute may still be being written: it goes the next day


@dataclass(frozen=True)
class LocalFile:
    path: Path
    key: str
    size: int
    modified: float


def _skipped(path: Path) -> bool:
    return any(fnmatch(path.name.lower(), pattern) for pattern in SKIP_FILES)


def _under(path: Path) -> Iterator[Path]:
    if path.is_file():
        yield path
        return
    for folder, folders, names in os.walk(path):  # does not follow links, so nothing outside the root is sent
        folders[:] = sorted(name for name in folders if name not in SKIP_DIRS)
        yield from (Path(folder) / name for name in sorted(names))


def local_files(root: Path, prefix: str = PREFIX, what: tuple[str, ...] = WHAT) -> Iterator[LocalFile]:
    """The files to keep, in the order of `what`. A name that is not there is passed over."""
    for pattern in what:
        for top in sorted(root.glob(pattern)):
            for path in _under(top):
                if _skipped(path) or path.is_symlink():
                    continue
                try:
                    stat = path.stat()
                except OSError:  # gone since it was listed
                    continue
                key = f"{prefix}/{path.relative_to(root).as_posix()}"
                yield LocalFile(path, key, stat.st_size, stat.st_mtime)


def in_bucket(s3, bucket: str, prefix: str = PREFIX) -> dict[str, tuple[int, float]]:
    """Key -> (size, when it was sent) of everything already there."""
    pages = s3.get_paginator("list_objects_v2").paginate(Bucket=bucket, Prefix=f"{prefix}/")
    return {o["Key"]: (o["Size"], o["LastModified"].timestamp()) for page in pages for o in page.get("Contents", [])}


def to_send(files: Iterator[LocalFile], there: dict[str, tuple[int, float]], now: float) -> list[LocalFile]:
    out = []
    for file in files:
        if now - file.modified < SETTLED_S:
            continue
        size, sent = there.get(file.key, (-1, 0.0))
        if size != file.size or file.modified > sent:
            out.append(file)
    return out


def backup(
    s3,
    bucket: str,
    root: Path,
    now: float,
    prefix: str = PREFIX,
    dry_run: bool = False,
    seconds: float = HOURS * 3600,
    clock: Callable[[], float] = time.monotonic,
) -> dict[str, int]:
    """Send what is missing, starting no file after `seconds`. A file that cannot be read or sent is logged and counted,
    and the rest goes on."""
    started = clock()
    files = to_send(local_files(root, prefix), in_bucket(s3, bucket, prefix), now)
    out = {"files": len(files), "bytes": sum(file.size for file in files), "sent": 0, "failed": 0}
    if dry_run:
        return out
    for file in files:
        if clock() - started >= seconds:
            break
        try:
            s3.upload_file(str(file.path), bucket, file.key)
            out["sent"] += 1
        except Exception as exc:  # noqa: BLE001 - one file never stops the rest
            out["failed"] += 1
            log.warning("could not send %s: %s: %s", file.key, type(exc).__name__, exc)
    return out


def main(argv: list[str] | None = None) -> int:
    import boto3

    from training.store_view.harvest import analytics_bucket

    parser = argparse.ArgumentParser(description="Copy what this machine alone holds to S3.")
    parser.add_argument("--root", type=Path, required=True, help="the folder with releases, training, store_frames")
    parser.add_argument("--bucket", help="default: MILK_ANALYTICS_BUCKET, or the website backend's bucket")
    parser.add_argument("--region", default=REGION)
    parser.add_argument("--hours", type=float, default=HOURS, help="start no file after this long")
    parser.add_argument("--dry-run", action="store_true", help="count what would be sent, send nothing")
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    if not args.root.is_dir():
        log.error("not a folder: %s", args.root)
        return 2
    session = boto3.Session(region_name=args.region)
    started = time.time()
    bucket = args.bucket or analytics_bucket(session)
    done = backup(session.client("s3"), bucket, args.root, started, dry_run=args.dry_run, seconds=args.hours * 3600)
    log.info(
        "%s: %d files to send (%.2f GB), %d sent, %d failed, %.0f s",
        "dry run" if args.dry_run else datetime.fromtimestamp(started, UTC).strftime("%Y-%m-%d"),
        done["files"],
        done["bytes"] / 1e9,
        done["sent"],
        done["failed"],
        time.time() - started,
    )
    return 1 if done["failed"] else 0


if __name__ == "__main__":
    sys.exit(main())
