"""scripts/live_check.py: the daily check in one read-only command."""

from __future__ import annotations

from dataclasses import replace
from datetime import datetime, timedelta, timezone

import pytest
from botocore.exceptions import ClientError, NoCredentialsError, ProfileNotFound

from scripts import live_check
from scripts.live_check import expected_windows, report

VN = timezone(timedelta(hours=7))
LIVE = "long-store-v1-det+slide-r1"


def at(clock: str) -> datetime:
    return datetime.fromisoformat(f"2026-12-16T{clock}:00").replace(tzinfo=VN)


def captures(now: datetime, skip: int = 0) -> list[dict]:
    """Two readings in each window expected so far but the first `skip`, oldest first."""
    return [
        {"capture_timestamp": f"2026-12-16T{window}:{second}+07:00", "model_version": LIVE}
        for window in expected_windows(now)[skip:]
        for second in ("22", "25")
    ]


def facts(clock: str = "16:27", skip: int = 0) -> live_check.Facts:
    now = at(clock)
    return live_check.Facts(
        now=now,
        captures=captures(now, skip),
        state={"live": LIVE, "runner_seen_at": (now - timedelta(minutes=1)).isoformat()},
        lambda_errors={"ApiLambda": 0, "IngestLambda": 0},
        dead_letters=0,
        backend_commit="b" * 40,
        website_commit="c" * 40,
        stack_status="UPDATE_COMPLETE",
    )


def flagged(found: live_check.Facts) -> list[str]:
    return [line for line in report(found) if line.startswith("!")]


def test_windows_expected_while_the_hub_is_on():
    assert (expected_windows(at("08:07"))[0], expected_windows(at("08:07"))[-1]) == ("05:50", "08:00")
    assert expected_windows(at("23:40"))[-1] == "22:55"
    assert expected_windows(at("05:30")) == expected_windows(at("00:10")) == []


def test_a_healthy_day_has_nothing_flagged():
    assert flagged(facts()) == []


def test_three_missing_windows_are_normal_and_four_are_not():
    assert flagged(facts(skip=3)) == []
    (line,) = flagged(facts(skip=4))
    assert "4 of" in line and "05:50" in line


def test_before_the_hub_starts_no_window_is_called_missing():
    assert flagged(facts("05:30")) == []
    assert any("hub is off" in line for line in report(facts("05:30")))


def test_a_day_without_any_reading_is_flagged_without_listing_every_window():
    (line,) = flagged(replace(facts(), captures=[]))
    assert len(line) < 160


def test_a_runner_silent_for_more_than_five_minutes_is_flagged():
    found = facts()
    silent = {**found.state, "runner_seen_at": (found.now - timedelta(minutes=6)).isoformat()}
    (line,) = flagged(replace(found, state=silent))
    assert "runner" in line and "6 min" in line


def test_a_runner_never_seen_is_flagged():
    (line,) = flagged(replace(facts(), state={"live": LIVE}))
    assert "runner" in line


def test_the_newest_reading_must_come_from_the_live_release():
    found = facts()
    other = [*found.captures[:-1], {**found.captures[-1], "model_version": "older"}]
    (line,) = flagged(replace(found, captures=other))
    assert "older" in line and LIVE in line


def test_a_candidate_is_named_but_is_no_fault():
    found = facts()
    lines = report(replace(found, state={**found.state, "candidate": "next-one"}))
    assert any("next-one" in line for line in lines) and not any(line.startswith("!") for line in lines)


@pytest.mark.parametrize(
    ("change", "says"),
    [
        ({"lambda_errors": {"ApiLambda": 0, "IngestLambda": 2}}, "IngestLambda 2"),
        ({"dead_letters": 1}, "dead-letter"),
        ({"stack_status": "UPDATE_ROLLBACK_COMPLETE"}, "UPDATE_ROLLBACK_COMPLETE"),
        ({"stack_status": "UPDATE_IN_PROGRESS"}, "UPDATE_IN_PROGRESS"),
    ],
)
def test_a_fault_in_the_backend_is_flagged_alone(change, says):
    (line,) = flagged(replace(facts(), **change))
    assert says in line


def test_a_site_that_does_not_name_its_commit_is_said_not_flagged():
    found = replace(facts(), website_commit=None)
    assert flagged(found) == [] and any("website" in line and "unknown" in line for line in report(found))


def test_a_site_that_cannot_be_read_is_flagged():
    (line,) = flagged(replace(facts(), website_commit=live_check.UNREACHABLE))
    assert "website" in line


def with_sam3(answers: list[str | None], clock: str = "16:27") -> live_check.Facts:
    """A healthy day whose newest readings carry these answers of SAM 3: None for a count, else why there was none."""
    found = facts(clock)
    older, newest = found.captures[: -len(answers)], found.captures[-len(answers) :]
    told = [
        c | ({"extra_units": 4} if why is None else {"extra_why": why}) for c, why in zip(newest, answers, strict=True)
    ]
    return replace(found, captures=older + told)


def sam3_line(found: live_check.Facts) -> list[str]:
    return [line for line in report(found) if "SAM 3" in line]


def test_sam3_is_not_mentioned_when_the_release_does_not_ask_it():
    assert sam3_line(facts()) == []


def test_how_often_sam3_answered_is_said_and_flagged_from_more_than_one_in_five_missing():
    assert sam3_line(with_sam3([None] * 10)) == ["  SAM 3: answered 10 of 10 readings in the last hour"]
    missing = ["loading", "no answer"]
    assert sam3_line(with_sam3([None] * 8 + missing))[0].startswith("  SAM 3: answered 8 of 10 readings")
    assert sam3_line(with_sam3([None] * 7 + ["stopped", *missing[:1], "stopped"])) == [
        "! SAM 3: answered 7 of 10 readings in the last hour; most often: stopped"
    ]


def test_a_reading_with_few_cans_is_no_answer_of_sam3():
    # it was never asked: a helper that died in the night must not look well for it
    found = facts()
    few = [c | {"extra_units": 0, "extra_why": "few cans"} for c in found.captures[-8:]]
    told = [c | {"extra_why": "stopped"} for c in found.captures[-10:-8]]
    assert sam3_line(replace(found, captures=[*found.captures[:-10], *told, *few])) == [
        "! SAM 3: answered 0 of 2 readings in the last hour, 8 not asked (few cans); most often: stopped"
    ]
    assert sam3_line(replace(found, captures=[*found.captures[:-8], *few])) == [
        "  SAM 3: answered 0 of 0 readings in the last hour, 8 not asked (few cans)"
    ]


def test_sam3_is_judged_on_the_last_hour_only():
    found = with_sam3(["stopped"] * 40 + [None] * 22)  # two readings a window, eleven windows from 15:30 to 16:20
    assert sam3_line(found) == ["  SAM 3: answered 22 of 22 readings in the last hour"]


def test_the_report_fits_in_25_lines():
    worst = replace(
        facts(),
        captures=[],
        state={},
        lambda_errors={"ApiLambda": 9, "IngestLambda": 9},
        dead_letters=9,
        website_commit=None,
        stack_status="UPDATE_ROLLBACK_FAILED",
    )
    assert len(report(worst)) <= 25


@pytest.mark.parametrize("error", [NoCredentialsError(), ProfileNotFound(profile="default")])
def test_without_an_aws_key_it_says_so_and_exits_2(monkeypatch, capsys, error):
    def no_key(*args):
        raise error

    monkeypatch.setattr(live_check, "collect", no_key)
    assert live_check.main([]) == 2
    out = capsys.readouterr().out
    assert "AWS key" in out and len(out.splitlines()) == 1


def test_a_call_the_key_may_not_make_is_named(monkeypatch, capsys):
    def denied(*args):
        raise ClientError({"Error": {"Code": "AccessDeniedException", "Message": "arn:aws:iam::1"}}, "DescribeStacks")

    monkeypatch.setattr(live_check, "collect", denied)
    assert live_check.main([]) == 2
    out = capsys.readouterr().out
    assert "DescribeStacks" in out and "arn:" not in out


@pytest.mark.parametrize(("found", "code"), [(facts(), 0), (facts(skip=9), 1)])
def test_the_exit_code_says_whether_anything_is_flagged(monkeypatch, capsys, found, code):
    monkeypatch.setattr(live_check, "collect", lambda *args: found)
    assert live_check.main([]) == code


def test_a_hub_that_never_started_is_flagged_from_its_third_window():
    assert "3 of 3 missing" in flagged(facts("06:08", skip=3))[0]
    assert flagged(facts("06:08", skip=2)) == []
    assert flagged(facts("06:02", skip=2)) == []  # the first windows may still be on their way
