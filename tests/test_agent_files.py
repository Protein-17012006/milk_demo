"""The files agents load from this public repo: only the ones meant for everybody, and a person before a live command."""

from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SECRET_SCAN = "git log -p"
LIVE_COMMANDS = (
    "python scripts/website_release.py deploy main",
    "python scripts/website_release.py back a11dad1",
    "python scripts/website_release.py --profile default deploy main",
    'python "C:/Users/someone/milk_demo/scripts/website_release.py" deploy main',
    'cd milk_demo && python "scripts/website_release.py" back a11dad1 | tail -5',
    "python -m scripts.website_release deploy main",
    "python scripts/backend_release.py execute ab414c9",
    'python "scripts/backend_release.py" --profile default execute ab414c9',
    "python -m scripts.backend_release execute ab414c9",
    "aws amplify start-deployment --job-id 30",
    "aws --profile default amplify --region ap-southeast-1 start-deployment --job-id 30",
    "aws cloudformation execute-change-set --change-set-name rel-1",
    "python scripts/model_page_facts.py write facts.json --live",
)
SAFE_COMMANDS = (
    "python scripts/website_release.py verify",
    "python scripts/website_release.py build feat/deploy-page",
    "python scripts/website_release.py compare site-a11dad1.zip",
    "python scripts/backend_release.py create ab414c9",
    "python scripts/backend_release.py show ab414c9",
    "python scripts/live_check.py",
    "python scripts/model_page_facts.py show facts.json",
    "python -m pytest -q tests/test_website_release.py",
)


def _git(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["git", "-C", str(ROOT), *args], capture_output=True, text=True)


def test_only_the_public_agent_files_are_tracked():
    assert _git("ls-files", ".claude").stdout.split() == [
        ".claude/settings.json",
        ".claude/skills/merge-code/SKILL.md",
    ]


@pytest.mark.parametrize(
    "path",
    [".claude/skills/deploy-website/SKILL.md", ".claude/settings.local.json", ".claude/plans/x.md"],
)
def test_git_ignores_everything_else_of_an_agent(path):
    assert _git("check-ignore", "--no-index", path).stdout.strip() == path


def _asks(tool: str, command: str) -> bool:
    """Claude Code's rule for a pattern: `*` is any text, every other character is itself."""
    rules = json.loads((ROOT / ".claude/settings.json").read_text(encoding="utf-8"))["permissions"]["ask"]
    patterns = [rule[len(tool) + 1 : -1] for rule in rules if rule.startswith(f"{tool}(")]
    return any(re.fullmatch(".*".join(map(re.escape, p.split("*"))), command, re.DOTALL) for p in patterns)


@pytest.mark.parametrize("tool", ["Bash", "PowerShell"])
@pytest.mark.parametrize("command", LIVE_COMMANDS)
def test_a_person_is_asked_before_a_live_command(tool, command):
    assert _asks(tool, command)


@pytest.mark.parametrize("tool", ["Bash", "PowerShell"])
@pytest.mark.parametrize("command", SAFE_COMMANDS)
def test_nobody_is_asked_for_a_command_that_changes_nothing_live(tool, command):
    assert not _asks(tool, command)


@pytest.fixture
def scan(tmp_path):
    """Runs merge-code's own secret scan on a branch whose commits add these lines, each taken out by the next one."""

    def run(*lines: str) -> str:
        def git(*args: str, ok: bool = True) -> str:
            made = subprocess.run(["git", "-C", str(tmp_path), *args], capture_output=True, text=True, encoding="utf-8")
            assert not ok or made.returncode == 0, made.stderr
            return made.stdout

        git("init", "-q", "-b", "main")
        git("config", "user.name", "t")
        git("config", "user.email", "t@example.com")
        git("commit", "-q", "--allow-empty", "-m", "base")
        git("switch", "-q", "-c", "work")
        for line in [*lines, "clean"]:
            (tmp_path / "a.txt").write_text(line + "\n", encoding="utf-8")
            git("add", "a.txt")
            git("commit", "-q", "-m", "change")
        skill = (ROOT / ".claude/skills/merge-code/SKILL.md").read_text(encoding="utf-8")
        command = next(text.strip() for text in skill.splitlines() if text.strip().startswith(SECRET_SCAN))
        return git("-c", f"alias.scan=!{command}", "scan", ok=False)  # git's own sh: there is one on every machine

    return run


@pytest.mark.parametrize(
    "line",
    [
        "host = 10.20." + "30.40",
        "https://main.d1abc.ampli" + "fyapp.com",
        "https://x.execute-api.ap-southeast-1.amazon" + "aws.com",
        "Buck" + "et: some-shop-images-2026",
        "BUCKET" + '_NAME = "some-shop-images"',
    ],
)
def test_the_scan_before_a_merge_sees_a_secret_that_a_later_commit_took_out(scan, line):
    assert line in scan(line)


def test_the_scan_before_a_merge_is_quiet_on_plain_code(scan):
    assert scan("bucket = bucket", "put_object(Bucket=bucket, Key=key)", "version 1.2.3") == ""


def test_a_skill_is_short_and_says_when_to_use_it():
    lines = (ROOT / ".claude/skills/merge-code/SKILL.md").read_text(encoding="utf-8").splitlines()
    assert len(lines) <= 60
    assert lines[1] == "name: merge-code" and lines[2].startswith("description: Use when ")
