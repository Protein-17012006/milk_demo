"""The worker's two ways into the data bucket write the same files (server/milk/results.py)."""

from __future__ import annotations

import builtins
import json

import boto3
import pytest
from conftest import BUCKET, REGION, TABLE
from test_store import ICT, JPEG, capture, datetime

from milk.results import HubResults, S3Results, open_results
from milk.store import Persistence

CANDIDATE = {
    "camera_id": "CAM-T-A",
    "capture_id": "CAP-S01-20261216-100000",
    "capture_timestamp": "2026-12-16T10:00:00+07:00",
    "candidate_version": "v2",
    "detections": [],
}


class Hub:
    def __init__(self, answer=True):
        self.answer, self.posts = answer, []

    def post(self, path, payload):
        self.posts.append((path, payload))
        return self.answer


def record() -> dict:
    return capture(datetime(2026, 12, 16, 10, 0, 0, tzinfo=ICT))


def bucket_files(s3) -> dict[str, tuple[bytes, str]]:
    out = {}
    for item in s3.list_objects_v2(Bucket=BUCKET).get("Contents", []):
        got = s3.get_object(Bucket=BUCKET, Key=item["Key"])
        out[item["Key"]] = (got["Body"].read(), got["ContentType"])
        s3.delete_object(Bucket=BUCKET, Key=item["Key"])
    return out


@pytest.mark.parametrize("jpeg", [JPEG, None])
def test_s3_gets_the_same_files_as_through_the_hub(aws, jpeg):
    s3, _ = aws
    hub, capture_record = Hub(), record()
    through_hub = Persistence(REGION, BUCKET, TABLE)
    through_hub._save(json.loads(json.dumps(capture_record)), jpeg)
    through_hub._save_candidate(CANDIDATE)
    expected = bucket_files(s3)
    assert len(expected) == (3 if jpeg else 2)

    results = open_results(BUCKET, REGION, hub)
    assert results.save(capture_record, jpeg) and results.save_candidate(CANDIDATE)
    assert bucket_files(s3) == expected
    assert hub.posts == [] and not results.live_page


def test_what_s3_refuses_goes_through_the_hub(aws):
    hub = Hub()
    results = S3Results("no-such-bucket", REGION, HubResults(hub))
    assert results.save(record(), JPEG) and results.save_candidate(CANDIDATE)
    assert [path for path, _ in hub.posts] == ["/internal/persist", "/internal/candidate"]


def test_a_capture_neither_takes_is_not_called_saved(aws):
    assert not S3Results("no-such-bucket", REGION, HubResults(Hub(answer=False))).save(record(), JPEG)


def test_a_wrong_profile_name_does_not_stop_the_worker(monkeypatch):
    monkeypatch.setattr(boto3, "DEFAULT_SESSION", None)
    monkeypatch.setenv("AWS_PROFILE", "no-such-profile")
    hub = Hub()
    assert open_results(BUCKET, REGION, hub).save(record(), JPEG)
    assert [path for path, _ in hub.posts] == ["/internal/persist"]


def test_without_a_bucket_or_boto3_the_hub_gets_everything(monkeypatch):
    assert open_results(None, REGION, Hub()).live_page
    real = builtins.__import__

    def no_boto3(name, *args, **kwargs):
        if name == "boto3":
            raise ImportError("No module named 'boto3'")
        return real(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", no_boto3)
    assert open_results(BUCKET, REGION, Hub()).live_page
