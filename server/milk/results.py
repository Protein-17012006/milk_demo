"""A capture's files in the data bucket, and the two ways a worker gets them there: straight to S3
(MILK_RESULTS_BUCKET), or through the hub. Both write the same keys and bytes, so the website backend, which S3 tells
of every new results/*.json, cannot tell them apart.
"""

from __future__ import annotations

import base64
import json
import logging

log = logging.getLogger(__name__)

File = tuple[str, bytes, str]  # key, body, content type


def capture_files(record: dict, jpeg: bytes | None) -> tuple[str, list[File]]:
    """The key of the capture's frame ("" without one) and its files in the order they must be written: the result is
    announced to the backend the moment it is there, so the frame comes first."""
    prefix = f"{record['camera_id']}/{record['capture_timestamp'][:10]}"
    image_key = f"frames/{prefix}/{record['image_filename']}" if jpeg else ""
    body = json.dumps({**record, "image_key": image_key}, ensure_ascii=False).encode("utf-8")
    result = (f"results/{prefix}/{record['capture_id']}.json", body, "application/json")
    return image_key, [(image_key, jpeg, "image/jpeg"), result] if jpeg else [result]


def candidate_key(payload: dict) -> str:
    """Beside the capture's result file, under the same results/ prefix that is announced to the backend."""
    day = payload["capture_timestamp"][:10]
    return f"results/{payload['camera_id']}/{day}/{payload['capture_id']}.candidate.json"


def candidate_file(payload: dict) -> File:
    return candidate_key(payload), json.dumps(payload, ensure_ascii=False).encode("utf-8"), "application/json"


class HubResults:
    """Through the hub's /internal endpoints. The hub also shows the live picture."""

    live_page = True

    def __init__(self, hub) -> None:
        self._hub = hub

    def save(self, record: dict, jpeg: bytes | None) -> bool:
        payload = {"record": record, "jpeg_b64": base64.b64encode(jpeg).decode("ascii") if jpeg else None}
        return self._hub.post("/internal/persist", payload)

    def save_candidate(self, payload: dict) -> bool:
        return self._hub.post("/internal/candidate", payload)


class S3Results:
    """Straight to the data bucket, with the machine's own AWS key. What S3 does not take goes through the hub."""

    live_page = False

    def __init__(self, bucket: str, region: str, hub: HubResults) -> None:
        import boto3
        from botocore.config import Config

        # a frame is counted every few seconds of a 30 s window: one slow call must not eat the window
        config = Config(connect_timeout=5, read_timeout=10, retries={"total_max_attempts": 2})
        self._s3 = boto3.client("s3", region_name=region, config=config)
        self._bucket, self._hub = bucket, hub
        self._last_error: str | None = None

    def _write(self, files: list[File]) -> bool:
        try:
            for key, body, content_type in files:
                self._s3.put_object(Bucket=self._bucket, Key=key, Body=body, ContentType=content_type)
        except Exception as exc:  # noqa: BLE001 - no key, no line, a refusal: counting goes on either way
            message = f"{type(exc).__name__}: {exc}"
            if message != self._last_error:
                log.warning("could not write to S3, trying the hub: %s", message)
            self._last_error = message
            return False
        if self._last_error:
            log.info("S3 takes the results again")
        self._last_error = None
        return True

    def save(self, record: dict, jpeg: bytes | None) -> bool:
        return self._write(capture_files(record, jpeg)[1]) or self._hub.save(record, jpeg)

    def save_candidate(self, payload: dict) -> bool:
        return self._write([candidate_file(payload)]) or self._hub.save_candidate(payload)


def open_results(bucket: str | None, region: str, hub) -> HubResults | S3Results:
    """S3 when a bucket is named, else the hub. The hub too when S3 cannot be set up (no boto3, no such AWS profile): a
    wrong set-up must not stop the count."""
    through_hub = HubResults(hub)
    if not bucket:
        return through_hub
    try:
        return S3Results(bucket, region, through_hub)
    except Exception as exc:  # noqa: BLE001
        log.error("MILK_RESULTS_BUCKET is set but S3 cannot be used, results go through the hub: %r", exc)
        return through_hub
