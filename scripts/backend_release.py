"""Package the two Lambdas of one commit and release them through a CloudFormation change set.

    python scripts/backend_release.py package SHA OUT       api_lambda.zip and ingest_lambda.zip of a commit
    python scripts/backend_release.py create SHA            package, upload, create the change set rel-SHA, show it
    python scripts/backend_release.py show SHA              the change set's changes
    python scripts/backend_release.py execute SHA           run it, wait, then verify
    python scripts/backend_release.py verify                each Lambda's CodeSha256 and the stack's status

The code comes from git, not from the working tree. A zip holds handler.py and, beside it, every backend module it
imports, directly or through another, and goes to the stack's own bucket. The template is the commit's
infra/backend.yaml; every other parameter keeps its live value. To roll back, execute a release of the earlier commit.

Never pass tags to this stack: it has none, and adding them would make the API, the WAF and the queue mapping
conditional replacements. A release needs hoang's OK each time (AGENTS.md).
"""

from __future__ import annotations

import argparse
import ast
import base64
import hashlib
import io
import subprocess
import zipfile
from collections.abc import Callable
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
STACK = "milk-backend-development"
REGION = "ap-southeast-1"
LAMBDAS = {"api_lambda.zip": "api", "ingest_lambda.zip": "ingest"}
CODE_KEYS = {"ApiCodeKey": "api_lambda.zip", "IngestCodeKey": "ingest_lambda.zip"}
FUNCTIONS = ("ApiLambda", "IngestLambda")


def _git(*args: str) -> bytes:
    return subprocess.run(["git", "-C", str(REPO), *args], check=True, capture_output=True).stdout


def commit_files(sha: str) -> dict[str, bytes]:
    """Every Python file of backend/ in a commit, by its path in the repo."""
    names = _git("ls-tree", "-r", "--name-only", sha, "backend/").decode().split()
    return {name: _git("show", f"{sha}:{name}") for name in names if name.endswith(".py")}


def lambda_files(sources: dict[str, bytes], folder: str) -> dict[str, bytes]:
    """The files at the zip's root: the folder's handler and the backend modules it needs."""
    modules = {Path(name).stem: body for name, body in sources.items() if name.count("/") == 1}
    modules |= {Path(name).stem: body for name, body in sources.items() if name.startswith(f"backend/{folder}/")}
    needed, waiting = {}, ["handler"]
    while waiting:
        name = waiting.pop()
        if name in needed or name not in modules:
            continue
        needed[name] = modules[name]
        for node in ast.walk(ast.parse(modules[name])):
            if isinstance(node, ast.Import):
                waiting += [alias.name for alias in node.names]
            elif isinstance(node, ast.ImportFrom) and node.module:
                waiting.append(node.module)
    return {f"{name}.py": needed[name] for name in sorted(needed)}


def zipped(files: dict[str, bytes]) -> bytes:
    """The same bytes for the same files, so a hash tells whether the live code is this code."""
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, body in files.items():
            info = zipfile.ZipInfo(name, date_time=(2026, 1, 1, 0, 0, 0))
            info.external_attr = 0o644 << 16
            info.compress_type = zipfile.ZIP_DEFLATED
            archive.writestr(info, body)
    return out.getvalue()


def package(sources: dict[str, bytes], say: Callable[[str], None] = print) -> dict[str, bytes]:
    zips = {}
    for zip_name, folder in LAMBDAS.items():
        files = lambda_files(sources, folder)
        zips[zip_name] = zipped(files)
        digest = base64.b64encode(hashlib.sha256(zips[zip_name]).digest()).decode()
        say(f"{zip_name}: {len(files)} files ({', '.join(files)}) CodeSha256={digest}")
    return zips


def stack_parameters(live: list[str], wanted: list[str], bucket: str, prefix: str) -> list[dict]:
    """The change set's parameters: where the code is, and the live value of every other one the template still takes.
    A parameter the template has dropped must not be passed, and one it has gained starts at its default."""
    code = {"CodeBucket": bucket, **{key: f"{prefix}/{zip_name}" for key, zip_name in CODE_KEYS.items()}}
    kept = [key for key in live if key in wanted and key not in code]
    return [{"ParameterKey": key, "UsePreviousValue": True} for key in kept] + [
        {"ParameterKey": key, "ParameterValue": value} for key, value in code.items()
    ]


def create(session, sha: str) -> None:
    stack = session.client("cloudformation")
    live = stack.describe_stacks(StackName=STACK)["Stacks"][0]
    bucket = next(o["OutputValue"] for o in live["Outputs"] if o["OutputKey"] == "AnalyticsBucketName")
    prefix = f"releases/backend/{sha}"
    for zip_name, body in package(commit_files(sha)).items():
        session.client("s3").put_object(Bucket=bucket, Key=f"{prefix}/{zip_name}", Body=body)
    template = _git("show", f"{sha}:infra/backend.yaml").decode()
    wanted = [p["ParameterKey"] for p in stack.validate_template(TemplateBody=template)["Parameters"]]
    stack.create_change_set(
        StackName=STACK,
        ChangeSetName=f"rel-{sha}",
        TemplateBody=template,
        Capabilities=["CAPABILITY_IAM", "CAPABILITY_NAMED_IAM"],
        Parameters=stack_parameters([p["ParameterKey"] for p in live["Parameters"]], wanted, bucket, prefix),
    )
    stack.get_waiter("change_set_create_complete").wait(StackName=STACK, ChangeSetName=f"rel-{sha}")
    show(session, sha)


def show(session, sha: str) -> None:
    changes = session.client("cloudformation").describe_change_set(StackName=STACK, ChangeSetName=f"rel-{sha}")
    print(changes["Status"], changes.get("StatusReason", ""))
    for change in (c["ResourceChange"] for c in changes["Changes"]):
        print(change["Action"], change["LogicalResourceId"], change["ResourceType"], change.get("Replacement", "-"))


def execute(session, sha: str) -> None:
    stack = session.client("cloudformation")
    stack.execute_change_set(StackName=STACK, ChangeSetName=f"rel-{sha}")
    stack.get_waiter("stack_update_complete").wait(StackName=STACK, WaiterConfig={"Delay": 5, "MaxAttempts": 240})
    verify(session)


def verify(session) -> None:
    stack = session.client("cloudformation")
    for logical in FUNCTIONS:
        detail = stack.describe_stack_resource(StackName=STACK, LogicalResourceId=logical)["StackResourceDetail"]
        name = detail["PhysicalResourceId"]
        live = session.client("lambda").get_function_configuration(FunctionName=name)
        print(logical, name, live["CodeSha256"], live["LastUpdateStatus"])
    print(stack.describe_stacks(StackName=STACK)["Stacks"][0]["StackStatus"])


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--profile", default="default")
    sub = ap.add_subparsers(dest="command", required=True)
    for name in ("package", "create", "show", "execute"):
        sub.add_parser(name).add_argument("sha")
    sub.choices["package"].add_argument("out", type=Path)
    sub.add_parser("verify")
    args = ap.parse_args(argv)
    if args.command != "verify":  # the stack keeps this name as what is live: a branch name there says nothing
        args.sha = _git("rev-parse", "--verify", f"{args.sha}^{{commit}}").decode().strip()
    if args.command == "package":
        args.out.mkdir(parents=True, exist_ok=True)
        for zip_name, body in package(commit_files(args.sha)).items():
            (args.out / zip_name).write_bytes(body)
        return
    import boto3

    session = boto3.Session(profile_name=args.profile, region_name=REGION)
    if args.command == "verify":
        verify(session)
    else:
        {"create": create, "show": show, "execute": execute}[args.command](session, args.sha)


if __name__ == "__main__":
    main()
