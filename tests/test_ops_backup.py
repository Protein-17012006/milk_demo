"""The counting machine's nightly copy to S3 (ops/backup.py), and the rights of that machine's AWS user."""

from __future__ import annotations

import os
import time
from pathlib import Path

import boto3
import pytest
from moto import mock_aws
from test_backend_template import load_template

from ops.backup import PREFIX, backup, in_bucket, local_files

BUCKET = "test-backup-bucket"


def _write(root: Path, name: str, body: bytes = b"x", age_s: float = 3600) -> Path:
    path = root / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(body)
    _age(path, age_s)
    return path


def _age(path: Path, age_s: float) -> None:
    os.utime(path, (time.time() - age_s,) * 2)


def _now() -> float:
    return time.time()


@pytest.fixture
def s3():
    with mock_aws():
        client = boto3.client("s3", region_name="us-east-1")
        client.create_bucket(Bucket=BUCKET)
        yield client


def test_it_keeps_releases_training_and_frames_and_never_a_setting_or_a_key(tmp_path: Path):
    for name in (
        "releases/live.json",
        "releases/2026-12-08/weights.pt",
        "training/CAM-S01-A/runs/1/best.pt",
        "store_frames/CAM-S01-A/2026-12-08/a.jpg",
        "display_refs_CAM-S01-A.npz",
        "TRAINING.md",
    ):
        _write(tmp_path, name)
    for name in (
        "worker.env",
        "releases/worker.env",
        "releases/worker.env.bak",
        "releases/hub.pem",
        "training/credentials",
        "training/.venv/lib/x.py",
        "store_frames/CAM-S01-A/2026-12-08/b.jpg.part",
        "store_dataset_v1/big.jpg",
        "milk_demo/ops/runner.py",
    ):
        _write(tmp_path, name)
    assert sorted(f.key for f in local_files(tmp_path)) == [
        f"{PREFIX}/TRAINING.md",
        f"{PREFIX}/display_refs_CAM-S01-A.npz",
        f"{PREFIX}/releases/2026-12-08/weights.pt",
        f"{PREFIX}/releases/live.json",
        f"{PREFIX}/store_frames/CAM-S01-A/2026-12-08/a.jpg",
        f"{PREFIX}/training/CAM-S01-A/runs/1/best.pt",
    ]


def test_the_second_night_sends_only_what_is_new_or_changed(s3, tmp_path: Path):
    live, weights = _write(tmp_path, "releases/live.json", b"{1}"), _write(tmp_path, "releases/a/w.pt", b"weights")
    assert backup(s3, BUCKET, tmp_path, _now()) == {"files": 2, "bytes": 10, "sent": 2, "failed": 0}
    assert backup(s3, BUCKET, tmp_path, _now())["files"] == 0

    live.write_bytes(b"{2}")  # same size, written after it was sent
    _age(live, -5)
    _write(tmp_path, "store_frames/CAM-S01-A/2026-12-08/a.jpg", b"frame")
    assert backup(s3, BUCKET, tmp_path, _now() + 120)["sent"] == 2
    assert s3.get_object(Bucket=BUCKET, Key=f"{PREFIX}/releases/live.json")["Body"].read() == b"{2}"

    weights.unlink()  # removed here: it stays in the bucket
    backup(s3, BUCKET, tmp_path, _now())
    assert f"{PREFIX}/releases/a/w.pt" in in_bucket(s3, BUCKET)


def test_a_file_still_being_written_waits_for_the_next_night(s3, tmp_path: Path):
    _write(tmp_path, "training/run/log.txt", age_s=5)
    assert backup(s3, BUCKET, tmp_path, _now())["files"] == 0


def test_a_dry_run_sends_nothing(s3, tmp_path: Path):
    _write(tmp_path, "releases/live.json", b"abc")
    assert backup(s3, BUCKET, tmp_path, _now(), dry_run=True) == {"files": 1, "bytes": 3, "sent": 0, "failed": 0}
    assert in_bucket(s3, BUCKET) == {}


def test_it_stops_when_its_hours_are_over_and_goes_on_the_next_night(s3, tmp_path: Path):
    for name in ("releases/a.json", "releases/b.json", "releases/c.json"):
        _write(tmp_path, name)
    minutes = iter(range(0, 600, 60))
    done = backup(s3, BUCKET, tmp_path, _now(), seconds=150, clock=lambda: next(minutes))
    assert (done["files"], done["sent"], done["failed"]) == (3, 2, 0)
    assert backup(s3, BUCKET, tmp_path, _now())["sent"] == 1


def test_one_file_that_cannot_be_sent_does_not_stop_the_rest(s3, tmp_path: Path):
    _write(tmp_path, "releases/a.json")
    _write(tmp_path, "releases/b.json")
    real = s3.upload_file

    class Failing:
        get_paginator = staticmethod(s3.get_paginator)

        @staticmethod
        def upload_file(path, bucket, key):
            if key.endswith("a.json"):
                raise ConnectionError("the line dropped")
            real(path, bucket, key)

    done = backup(Failing(), BUCKET, tmp_path, _now())
    assert (done["sent"], done["failed"]) == (1, 1)
    assert list(in_bucket(s3, BUCKET)) == [f"{PREFIX}/releases/b.json"]


def _statements() -> list[dict]:
    user = load_template("gpu-access.yaml")["Resources"]["GpuMachine"]["Properties"]
    assert "ManagedPolicyArns" not in user and "Groups" not in user
    (policy,) = user["Policies"]
    return policy["PolicyDocument"]["Statement"]


def _list(value) -> list[str]:
    return value if isinstance(value, list) else [value]


def test_the_gpu_machine_cannot_delete_or_use_a_whole_service():
    for statement in _statements():
        assert statement["Effect"] == "Allow"
        for action in _list(statement["Action"]):
            assert "*" not in action and "Delete" not in action, action
        assert "*" not in _list(statement["Resource"])


def test_the_gpu_machine_writes_only_captures_review_frames_and_its_backup():
    # releases/ holds the Lambda packages: whoever can write there can run code in the account
    written = {
        resource.split(":::", 1)[1]
        for statement in _statements()
        if "s3:PutObject" in _list(statement["Action"])
        for resource in _list(statement["Resource"])
    }
    assert written == {
        "${HubBucket}/frames/*",
        "${HubBucket}/results/*",
        "${AnalyticsBucket}/audits/frames/*",
        "${AnalyticsBucket}/backup/*",
    }
