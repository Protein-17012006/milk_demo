"""Build the website from one commit, release it on Amplify, and refuse a release that would remove what is live.

    python scripts/website_release.py verify               what is live: the commit, the last job, the backend stack
    python scripts/website_release.py build REF            test, build and zip a commit, in ~/milk_releases
    python scripts/website_release.py compare ZIP          each file of a release against the live site
    python scripts/website_release.py deploy REF           live: check, upload, start, wait, compare
    python scripts/website_release.py back REF             live: the same, to an older commit

REF is a commit or a branch. The site comes from git, in a worktree of its own, never from the files being worked on, and
carries version.json with its commit, so the next release knows what is live. On 03/12/2026 a build of an older main
took a week of work off the site: a release whose commit does not contain the live one is refused, and `back` goes only to
an earlier version of what is live. A site that has no version.json yet needs `deploy REF --live-commit REF`. A release
needs hoang's OK each time (AGENTS.md).
"""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import re
import shutil
import subprocess
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
import zipfile
from collections import Counter
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
STACK = "milk-backend-development"
REGION = "ap-southeast-1"
APP_NAME = "milk-demo-frontend"
BRANCH = "main"
RELEASES = Path.home() / "milk_releases"
VERSION_FILE = "version.json"
ENDED = {"SUCCEED", "FAILED", "CANCELLED"}  # a job in any other state still holds the branch


def _git(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["git", "-C", str(REPO), *args], capture_output=True, text=True)


def full_sha(ref: str) -> str:
    found = _git("rev-parse", "--verify", "--quiet", "--end-of-options", f"{ref}^{{commit}}")
    if found.returncode:
        raise SystemExit(f"This clone has no commit called {ref}. Run git fetch, or check the name.")
    return found.stdout.strip()


def contains(target: str, live: str) -> bool | None:
    """Whether the target commit holds the live one; None when this clone does not have the live commit."""
    if _git("cat-file", "-e", f"{live}^{{commit}}").returncode:
        return None
    return _git("merge-base", "--is-ancestor", live, target).returncode == 0


def live_commit(site: str, fetch: Callable[[str], bytes]) -> str | None:
    """The commit the site says it was built from; None when it has no version file. Other errors are raised: a site
    that cannot be read is not a site without a version."""
    try:
        body = fetch(f"{site}/{VERSION_FILE}")
    except urllib.error.HTTPError as error:
        if error.code == 404:
            return None
        raise
    try:
        commit = json.loads(body)["commit"]
    except (ValueError, KeyError, TypeError):
        return None
    return commit if isinstance(commit, str) and re.fullmatch(r"[0-9a-f]{40}", commit) else None


def refusals(
    *,
    live: str | None,
    contains_live: bool | None,
    before_live: bool | None,
    on_github_main: bool,
    job_running: bool,
    stack_status: str,
    rollback: bool = False,
) -> list[str]:
    """Why this release must not go out now. Going back needs an earlier version of the live commit, not one that contains
    it; when what is live cannot be told, going back is still allowed: it is the way out of a broken site."""
    reasons = []
    if rollback:
        if before_live is False:
            reasons.append(
                f"This commit is not an earlier version of the live commit {live}: going back to it would remove work. Use deploy."
            )
    else:
        if live is None:
            reasons.append(
                "The site does not say which commit is live. `compare` the zip of the last release: when every file is identical,"
                " pass its commit with --live-commit. Without that zip ask who released it, never guess."
            )
        elif contains_live is None:
            reasons.append(
                f"This clone does not have the live commit {live}. Run git fetch; if it is still missing, ask who released it."
            )
        elif not contains_live:
            reasons.append(
                f"This commit does not contain the live commit {live}: the release would remove work from the site. Merge it first."
            )
    if not on_github_main:
        reasons.append("This commit is not on GitHub main, so the next person would build without it. Push it first.")
    if job_running:
        reasons.append("An Amplify job is still running. Wait for it, then look at what it released.")
    if stack_status.endswith("_IN_PROGRESS"):
        reasons.append(f"The backend stack is changing ({stack_status}). Wait until it is done.")
    return reasons


def site_zip(out_dir: Path) -> bytes:
    """The contents of out/ at the zip's root, as Amplify wants them."""
    files = {path.relative_to(out_dir).as_posix(): path for path in out_dir.rglob("*") if path.is_file()}
    body = io.BytesIO()
    with zipfile.ZipFile(body, "w", zipfile.ZIP_DEFLATED) as archive:
        for name in sorted(files):
            archive.write(files[name], name)
    return body.getvalue()


def zip_path(sha: str, releases: Path) -> Path:
    return releases / f"site-{sha[:7]}.zip"


def build(sha: str, releases: Path) -> Path:
    npm = shutil.which("npm")
    if not npm:
        raise SystemExit("npm is not installed on this machine.")
    with tempfile.TemporaryDirectory(prefix="milk-site-", ignore_cleanup_errors=True) as temp:
        tree = Path(temp) / "tree"
        added = _git("worktree", "add", "--detach", str(tree), sha)
        if added.returncode:
            raise SystemExit(added.stderr.strip())
        try:
            for step in (["ci"], ["test"], ["run", "build"]):
                print("npm", *step, flush=True)
                subprocess.run([npm, *step], cwd=tree / "frontend", check=True)
            out = tree / "frontend" / "out"
            (out / VERSION_FILE).write_text(json.dumps({"commit": sha}), encoding="utf-8")
            body = site_zip(out)
        finally:
            _git("worktree", "remove", "--force", str(tree))
            _git("worktree", "prune")
    releases.mkdir(parents=True, exist_ok=True)
    path = zip_path(sha, releases)
    path.write_bytes(body)
    print(f"{path}: {len(body)} bytes, sha256 {hashlib.sha256(body).hexdigest()}")
    return path


def zip_commit(path: Path) -> str | None:
    try:
        with zipfile.ZipFile(path) as archive:
            return json.loads(archive.read(VERSION_FILE))["commit"]
    except (OSError, KeyError, ValueError, zipfile.BadZipFile):
        return None


def fetch_url(url: str) -> bytes:
    """A page of the site; a dropped connection is tried again, an answer such as 404 is not."""
    for wait in (1, 3, 5, None):
        try:
            with urllib.request.urlopen(url, timeout=30) as answer:
                return answer.read()
        except urllib.error.HTTPError:
            raise
        except OSError:  # URLError, a reset connection, a timeout
            if wait is None:
                raise
            time.sleep(wait)
    raise AssertionError("unreachable")


def upload(url: str, body: bytes) -> None:
    request = urllib.request.Request(url, data=body, method="PUT", headers={"Content-Type": "application/zip"})
    urllib.request.urlopen(request, timeout=300).close()


def compare(path: Path, site: str, fetch: Callable[[str], bytes]) -> Counter:
    """How many files of a release the site serves with the same bytes, with others, or not at all."""

    def one(item: tuple[str, bytes]) -> str:
        name, body = item
        page = re.sub(r"(^|/)index\.html$", r"\1", name)
        try:
            return "identical" if fetch(f"{site}/{urllib.parse.quote(page)}") == body else "differ"
        except urllib.error.HTTPError as error:
            if error.code == 404:
                return "missing"
            raise

    with zipfile.ZipFile(path) as archive:
        # Next.js writes files named __next.!<hash>.txt that Amplify answers with 404 in every release
        files = {n: archive.read(n) for n in archive.namelist() if not n.rsplit("/", 1)[-1].startswith("__next.!")}
    with ThreadPoolExecutor(8) as pool:
        return Counter(pool.map(one, files.items()))


def find_site(amplify) -> tuple[str, str]:
    for app in amplify.list_apps(maxResults=100)["apps"]:
        if app["name"] == APP_NAME:
            return app["appId"], f"https://{BRANCH}.{app['defaultDomain']}"
    raise SystemExit(f"This AWS account has no Amplify app called {APP_NAME}.")


def last_job(amplify, app: str) -> dict:
    jobs = amplify.list_jobs(appId=app, branchName=BRANCH, maxResults=1)["jobSummaries"]
    return jobs[0] if jobs else {"jobId": "-", "status": "none"}


def job_running(amplify, app: str) -> bool:
    return last_job(amplify, app)["status"] not in {*ENDED, "none"}


def stack_status(session) -> str:
    return session.client("cloudformation").describe_stacks(StackName=STACK)["Stacks"][0]["StackStatus"]


def on_github_main(sha: str) -> bool:
    fetched = _git("fetch", "--quiet", "origin", "main")
    if fetched.returncode:
        raise SystemExit(f"Cannot read GitHub main: {fetched.stderr.strip()}")
    return _git("merge-base", "--is-ancestor", sha, "origin/main").returncode == 0


def release(
    session, sha: str, releases: Path, *, live_override: str | None, rollback: bool, fetch: Callable[[str], bytes]
) -> None:
    amplify = session.client("amplify")
    app, site = find_site(amplify)

    def check() -> None:
        try:
            live = live_commit(site, fetch)
        except OSError as error:
            if not rollback:
                raise
            print(f"{site} cannot be read ({error}): going back without knowing which commit is live")
            live = None
        if live and live_override and live != live_override:
            raise SystemExit(f"--live-commit says {live_override}, but the site says {live}.")
        github = on_github_main(sha)  # first: the fetch may bring the live commit
        live = live or live_override
        contains_live = contains(sha, live) if live else None
        reasons = refusals(
            live=live,
            contains_live=contains_live,
            before_live=None if contains_live is None else contains(live, sha),
            on_github_main=github,
            job_running=job_running(amplify, app),
            stack_status=stack_status(session),
            rollback=rollback,
        )
        if reasons:
            raise SystemExit("Refused, nothing was changed:\n" + "\n".join(f"- {reason}" for reason in reasons))

    check()
    path = zip_path(sha, releases)
    if zip_commit(path) != sha:
        path = build(sha, releases)
        check()  # a build takes minutes: somebody may have released meanwhile

    made = amplify.create_deployment(appId=app, branchName=BRANCH)
    try:
        upload(made["zipUploadUrl"], path.read_bytes())
    except BaseException:
        # nothing is live yet, but a job that never starts would hold the branch for hours
        amplify.stop_job(appId=app, branchName=BRANCH, jobId=made["jobId"])
        raise
    amplify.start_deployment(appId=app, branchName=BRANCH, jobId=made["jobId"])
    while (
        status := amplify.get_job(appId=app, branchName=BRANCH, jobId=made["jobId"])["job"]["summary"]["status"]
    ) not in ENDED:
        time.sleep(5)
    print(f"job {made['jobId']} {status}")
    if status != "SUCCEED":
        raise SystemExit(f"Job {made['jobId']} ended {status}: look at it in Amplify before another release.")
    for _ in range(3):  # the CDN may serve the old files for a moment
        found = compare(path, site, fetch)
        if not found["differ"] and not found["missing"]:
            print(f"{site} serves commit {sha}: {found['identical']} files identical")
            return
        time.sleep(10)
    raise SystemExit(f"The site is not the release: {dict(found)}. Look at it now, and go back if a page is broken.")


def verify(session) -> None:
    amplify = session.client("amplify")
    app, site = find_site(amplify)
    job = last_job(amplify, app)
    print("live commit", live_commit(site, fetch_url) or "unknown (no version.json on the site)")
    print("last job", job["jobId"], job["status"], job.get("endTime", ""))
    print("backend stack", stack_status(session))


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--profile", default="default")
    sub = ap.add_subparsers(dest="command", required=True)
    sub.add_parser("verify")
    sub.add_parser("compare").add_argument("zip", type=Path)
    for name in ("build", "deploy", "back"):
        sub.add_parser(name).add_argument("ref")
    sub.choices["deploy"].add_argument("--live-commit", help="what is live, when the site does not say it")
    args = ap.parse_args(argv)
    if args.command == "build":
        build(full_sha(args.ref), RELEASES)
        return
    import boto3

    session = boto3.Session(profile_name=args.profile, region_name=REGION)
    if args.command == "verify":
        verify(session)
    elif args.command == "compare":
        print(dict(compare(args.zip, find_site(session.client("amplify"))[1], fetch_url)))
    else:
        live = getattr(args, "live_commit", None)
        release(
            session,
            full_sha(args.ref),
            RELEASES,
            live_override=full_sha(live) if live else None,
            rollback=args.command == "back",
            fetch=fetch_url,
        )


if __name__ == "__main__":
    main()
