"""Build the website from one commit and refuse a release that would remove what is live.

    python scripts/website_release.py build REF            test, build and zip a commit, in ~/milk_releases

REF is a commit or a branch. The site comes from git, in a worktree of its own, never from the files being worked on, and
carries version.json with its commit, so the next release knows what is live. On 03/12/2026 a build of an older main
took a week of work off the site: a release whose commit does not contain the live one is refused.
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
import urllib.error
import zipfile
from collections.abc import Callable
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
STACK = "milk-backend-development"
REGION = "ap-southeast-1"
APP_NAME = "milk-demo-frontend"
BRANCH = "main"
RELEASES = Path.home() / "milk_releases"
VERSION_FILE = "version.json"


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
    on_github_main: bool,
    job_running: bool,
    stack_status: str,
    rollback: bool = False,
) -> list[str]:
    """Why this release must not go out now. Going back to an older commit skips only what is about the live commit."""
    reasons = []
    if not rollback:
        if live is None:
            reasons.append("The site does not say which commit is live. Find out, then pass it with --live-commit.")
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


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="command", required=True)
    sub.add_parser("build").add_argument("ref")
    args = ap.parse_args(argv)
    build(full_sha(args.ref), RELEASES)


if __name__ == "__main__":
    main()
