"""Ingest: the e-mail when an open store stops sending captures, and the one when they are back."""

from __future__ import annotations

import boto3
import pytest
from backend_support import _backend, _event_keys, _ingest, _shelf, _shelf_plan, _tick
from botocore.exceptions import ClientError
from moto import mock_aws

REGION = "ap-southeast-1"


def _watched(monkeypatch: pytest.MonkeyPatch):
    """The ingest Lambda with an alert topic, and the e-mails it sends as (subject, text)."""
    topic = boto3.client("sns", region_name=REGION).create_topic(Name="test-alerts")["TopicArn"]
    monkeypatch.setenv("ALERT_TOPIC_ARN", topic)
    _, ingest = _backend(monkeypatch)
    sent: list[tuple[str, str]] = []
    real = ingest._send
    monkeypatch.setattr(ingest, "_send", lambda subject, text: (real(subject, text), sent.append((subject, text))))
    return ingest, sent


def _at(hhmm: str, day: str = "21") -> str:
    return f"2026-11-{day}T{hhmm}:00+07:00"


@mock_aws
def test_a_store_quiet_for_twenty_minutes_sends_one_email(monkeypatch: pytest.MonkeyPatch):
    ingest, sent = _watched(monkeypatch)
    _shelf_plan()
    _ingest(ingest, "CAM-S01-A", "140010", [("cheese145", 5)])
    _tick(ingest, now=_at("14:19"))
    assert sent == []
    assert _tick(ingest, now=_at("14:24"))["watch"] == {"DEMO-S01": "quiet"}
    for hhmm in ("14:29", "16:00", "21:59"):
        _tick(ingest, now=_at(hhmm))
    assert [subject for subject, _ in sent] == ["Milk: no new image from store DEMO-S01 for 23 minutes"]
    assert "14:00 ngày 21/11/2026" in sent[0][1]


@mock_aws
def test_the_next_morning_says_it_again_twenty_minutes_after_opening(monkeypatch: pytest.MonkeyPatch):
    ingest, sent = _watched(monkeypatch)
    _shelf_plan()
    _ingest(ingest, "CAM-S01-A", "140010", [("cheese145", 5)])
    _tick(ingest, now=_at("15:00"))
    _tick(ingest, now=_at("06:15", day="22"))
    assert len(sent) == 1
    _tick(ingest, now=_at("06:20", day="22"))
    assert [subject for subject, _ in sent][1:] == ["Milk: no new image from store DEMO-S01 for 20 minutes"]


@mock_aws
def test_a_night_without_captures_is_not_a_fault(monkeypatch: pytest.MonkeyPatch):
    ingest, sent = _watched(monkeypatch)
    _shelf_plan()
    _ingest(ingest, "CAM-S01-A", "215510", [("cheese145", 5)])
    for now in (_at("22:30"), _at("05:59", day="22"), _at("06:05", day="22")):
        _tick(ingest, now=now)
    assert sent == []


@mock_aws
def test_a_capture_after_the_email_says_the_images_are_back(monkeypatch: pytest.MonkeyPatch):
    ingest, sent = _watched(monkeypatch)
    _shelf_plan()
    _ingest(ingest, "CAM-S01-A", "140010", [("cheese145", 5)])
    _tick(ingest, now=_at("14:30"))
    _ingest(ingest, "CAM-S01-A", "150010", [("cheese145", 5)])
    assert _tick(ingest, now=_at("15:04"))["watch"] == {"DEMO-S01": "back"}
    _tick(ingest, now=_at("15:09"))
    assert [subject for subject, _ in sent][1:] == ["Milk: images are back from store DEMO-S01"]
    assert _shelf("alert#no-captures") is None
    _tick(ingest, now=_at("15:21"))  # quiet again the same day: told again
    assert len(sent) == 3


@mock_aws
def test_a_store_that_never_sent_anything_is_not_watched(monkeypatch: pytest.MonkeyPatch):
    ingest, sent = _watched(monkeypatch)
    _shelf_plan()
    _tick(ingest, now=_at("15:00"))
    assert sent == []


@mock_aws
@pytest.mark.parametrize(
    "failure", [ClientError({"Error": {"Code": "AuthorizationError"}}, "Publish"), KeyError("open_time")]
)
def test_an_email_that_cannot_go_out_does_not_cost_the_tick_and_is_tried_again(
    monkeypatch: pytest.MonkeyPatch, failure: Exception
):
    ingest, sent = _watched(monkeypatch)
    _shelf_plan()
    for hhmmss, units in (("135510", 5), ("140010", 5), ("140510", 0), ("141010", 0)):
        _ingest(ingest, "CAM-S01-A", hhmmss, [("cheese145", units)] if units else [])
    working = ingest._send

    def refused(_subject, _text):
        raise failure

    monkeypatch.setattr(ingest, "_send", refused)
    assert "watch" not in _tick(ingest, now=_at("14:31"))
    assert len(_event_keys()) == 1  # the shelf was worked all the same
    monkeypatch.setattr(ingest, "_send", working)
    _tick(ingest, now=_at("14:34"))
    assert len(sent) == 1


@mock_aws
def test_without_a_topic_nothing_is_watched(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.delenv("ALERT_TOPIC_ARN", raising=False)
    _, ingest = _backend(monkeypatch)
    _shelf_plan()
    _ingest(ingest, "CAM-S01-A", "140010", [("cheese145", 5)])
    assert "watch" not in _tick(ingest, now=_at("15:00"))
    assert _shelf("alert#no-captures") is None


@mock_aws
def test_captures_that_come_in_late_do_not_say_the_images_are_back(monkeypatch: pytest.MonkeyPatch):
    # the line drops at 14:00; what the worker or the queue kept back arrives one by one, half an hour old
    ingest, sent = _watched(monkeypatch)
    _shelf_plan()
    _ingest(ingest, "CAM-S01-A", "140010", [("cheese145", 5)])
    _tick(ingest, now=_at("14:24"))
    for hhmmss, now in (("140510", "14:34"), ("141010", "14:39"), ("141510", "14:44")):
        _ingest(ingest, "CAM-S01-A", hhmmss, [("cheese145", 5)])
        assert "watch" not in _tick(ingest, now=_at(now))
    assert len(sent) == 1
    _ingest(ingest, "CAM-S01-A", "145010", [("cheese145", 5)])
    assert _tick(ingest, now=_at("14:54"))["watch"] == {"DEMO-S01": "back"}


@mock_aws
def test_the_email_has_seconds_not_the_whole_tick(monkeypatch: pytest.MonkeyPatch):
    ingest, _ = _watched(monkeypatch)
    config = ingest.SEND_CONFIG
    assert config.connect_timeout + config.read_timeout < 10
    assert config.retries == {"total_max_attempts": 1}
    used, real = [], boto3.client
    monkeypatch.setattr(boto3, "client", lambda name, **kw: (used.append(kw.get("config")), real(name, **kw))[1])
    ingest._send("subject", "text")
    assert used == [config]
