"""The daily check in one command: is the system counting, and what runs. It only reads.

    python scripts/live_check.py [--camera CAM-S01-A]

A line that starts with "!" needs a look. Exit code 0: nothing to look at; 1: something is; 2: AWS could not be read.
It sees what reaches AWS: the windows of today, the release that read them, the runner, the backend, the website. The
counting machine itself (GPU, tasks, logs) needs its own look: docs/runbook.md.
"""

from __future__ import annotations

import argparse
from collections import Counter
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

try:
    from scripts import website_release
except ImportError:  # run as a file: its own folder is on the path, the repo is not
    import website_release

VN = timezone(timedelta(hours=7))
STACK, REGION = website_release.STACK, website_release.REGION
LAMBDAS = ("ApiLambda", "IngestLambda")
FIRST_WINDOW, LAST_WINDOW = "05:50", "22:55"  # the hub starts at 05:45 and stops at 23:00
MISSING_IS_NORMAL = 3
RUNNER_LATE = timedelta(minutes=5)
UNREACHABLE = "unreachable"


@dataclass(frozen=True)
class Facts:
    now: datetime
    captures: list[dict]  # today's readings, oldest first
    state: dict  # the #state row of the model versions: live, candidate, runner_seen_at
    lambda_errors: dict[str, int]  # in the last 24 hours
    dead_letters: int
    backend_commit: str
    website_commit: str | None  # None: the site does not name one
    stack_status: str


def expected_windows(now: datetime) -> list[str]:
    """The 5-minute windows that should be in by now, as HH:MM. The one before the current is still being written."""
    start = now.replace(hour=0, minute=0, second=0, microsecond=0)
    done = (now - start) // timedelta(minutes=5)
    windows = [f"{minute // 60:02d}:{minute % 60:02d}" for minute in range(0, done * 5, 5)]
    return [window for window in windows if FIRST_WINDOW <= window <= LAST_WINDOW]


def window_of(timestamp: str) -> str:
    taken = datetime.fromisoformat(timestamp)
    return f"{taken.hour:02d}:{taken.minute // 5 * 5:02d}"


def _windows(facts: Facts) -> str:
    expected = expected_windows(facts.now)
    if not expected:
        return "  windows: none expected yet, the hub is off from 23:00 to 05:45"
    seen = {window_of(capture["capture_timestamp"]) for capture in facts.captures}
    missing = [window for window in expected if window not in seen]
    named = f": {', '.join(missing[:6])}{' ...' if len(missing) > 6 else ''}" if missing else ""
    never_started = len(missing) == len(expected) >= MISSING_IS_NORMAL
    mark = "!" if never_started or len(missing) > MISSING_IS_NORMAL else " "
    return f"{mark} windows today: {len(missing)} of {len(expected)} missing{named}"


def _runner(facts: Facts) -> str:
    seen = facts.state.get("runner_seen_at")
    if not seen:
        return "! runner: never seen"
    last = datetime.fromisoformat(seen)
    silent = facts.now - (last if last.tzinfo else last.replace(tzinfo=VN))
    return f"{'!' if silent > RUNNER_LATE else ' '} runner: seen {silent // timedelta(minutes=1)} min ago"


def _sam3(facts: Facts) -> list[str]:
    """How often SAM 3 answered the worker in the last hour (server/milk/finder.py); no line when it is not asked."""
    hour = [
        c for c in facts.captures if facts.now - datetime.fromisoformat(c["capture_timestamp"]) <= timedelta(hours=1)
    ]
    told = [c for c in hour if "extra_units" in c or "extra_why" in c]
    if not told:
        return []
    few = sum(c.get("extra_why") == "few cans" for c in told)  # not asked: neither an answer nor a missing one
    silent = Counter(c["extra_why"] for c in told if "extra_units" not in c)
    asked = len(told) - few
    answered = asked - silent.total()
    why = (f", {few} not asked (few cans)" if few else "") + (
        f"; most often: {silent.most_common(1)[0][0]}" if silent else ""
    )
    return [
        f"{'!' if 5 * silent.total() > asked else ' '} SAM 3: answered {answered} of {asked} readings in the last hour{why}"
    ]


def report(facts: Facts) -> list[str]:
    live = facts.state.get("live", "unknown")
    lines = [f"  {facts.now:%d/%m/%Y %H:%M} (+07)", _windows(facts)]
    if facts.captures:
        newest = facts.captures[-1]
        model = newest.get("model_version", "unknown")
        same = model == live
        lines.append(
            f"{' ' if same else '!'} newest reading {newest['capture_timestamp'][11:16]} by {model}"
            f"{'' if same else f', but the live release is {live}'}"
        )
    lines += _sam3(facts)
    lines.append(f"  candidate: {facts.state.get('candidate') or 'none'}")
    lines.append(_runner(facts))
    errors = ", ".join(f"{name} {count}" for name, count in facts.lambda_errors.items())
    lines.append(f"{'!' if any(facts.lambda_errors.values()) else ' '} Lambda errors in 24 h: {errors}")
    lines.append(f"{'!' if facts.dead_letters else ' '} dead-letter queue: {facts.dead_letters}")
    steady = facts.stack_status in ("CREATE_COMPLETE", "UPDATE_COMPLETE")
    lines.append(f"{' ' if steady else '!'} backend: commit {facts.backend_commit[:7]}, stack {facts.stack_status}")
    site = facts.website_commit
    if site == UNREACHABLE:
        lines.append("! website: cannot be read from here")
    else:
        lines.append(f"  website: commit {site[:7] if site else 'unknown (released before version.json)'}")
    return lines


def collect(session, camera: str, now: datetime) -> Facts:
    from boto3.dynamodb.conditions import Key

    stack = session.client("cloudformation")
    live = stack.describe_stacks(StackName=STACK)["Stacks"][0]
    parameters = {p["ParameterKey"]: p.get("ParameterValue", "") for p in live["Parameters"]}

    def physical(logical: str) -> str:
        found = stack.describe_stack_resource(StackName=STACK, LogicalResourceId=logical)
        return found["StackResourceDetail"]["PhysicalResourceId"]

    tables = session.resource("dynamodb")
    query = {
        "KeyConditionExpression": Key("camera_id").eq(camera)
        & Key("capture_id").begins_with(f"CAP-{camera.split('-')[1]}-{now:%Y%m%d}"),
        "ProjectionExpression": "capture_timestamp, model_version, extra_units, extra_why",
    }
    captures: list[dict] = []
    while True:
        page = tables.Table(f"{STACK}-captures").query(**query)
        captures += page["Items"]
        if "LastEvaluatedKey" not in page:
            break
        query["ExclusiveStartKey"] = page["LastEvaluatedKey"]
    state = tables.Table(f"{STACK}-model-versions").get_item(Key={"camera_id": camera, "version_id": "#state"})

    def errors(logical: str) -> int:
        points = session.client("cloudwatch").get_metric_statistics(
            Namespace="AWS/Lambda",
            MetricName="Errors",
            Dimensions=[{"Name": "FunctionName", "Value": physical(logical)}],
            StartTime=now - timedelta(hours=24),
            EndTime=now,
            Period=3600,
            Statistics=["Sum"],
        )["Datapoints"]
        return int(sum(point["Sum"] for point in points))

    waiting = session.client("sqs").get_queue_attributes(
        QueueUrl=physical("IngestDLQ"), AttributeNames=["ApproximateNumberOfMessages"]
    )["Attributes"]
    site = website_release.find_site(session.client("amplify"))[1]
    try:
        website = website_release.live_commit(site, website_release.fetch_url)
    except OSError:
        website = UNREACHABLE
    return Facts(
        now=now,
        captures=sorted(captures, key=lambda row: row["capture_timestamp"]),
        state=state.get("Item", {}),
        lambda_errors={logical: errors(logical) for logical in LAMBDAS},
        dead_letters=int(waiting["ApproximateNumberOfMessages"]),
        backend_commit=(parameters.get("ApiCodeKey", "").split("/") + ["", "", "unknown"])[2] or "unknown",
        website_commit=website,
        stack_status=live["StackStatus"],
    )


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--camera", default="CAM-S01-A")
    ap.add_argument("--profile", default="default")
    args = ap.parse_args(argv)
    import boto3
    from botocore.exceptions import BotoCoreError, ClientError

    try:
        session = boto3.Session(profile_name=args.profile, region_name=REGION)
        facts = collect(session, args.camera, datetime.now(VN))
    except ClientError as error:  # its message can hold an account id: name the call and the code only
        code = error.response["Error"]["Code"]
        print(f"AWS refused {error.operation_name} ({code}): this machine's key may not read it.")
        return 2
    except BotoCoreError as error:
        print(
            f"Cannot read AWS from this machine ({type(error).__name__}): it needs an AWS key in the profile and a network."
        )
        return 2
    lines = report(facts)
    print("\n".join(lines))
    return 1 if any(line.startswith("!") for line in lines) else 0


if __name__ == "__main__":
    raise SystemExit(main())
