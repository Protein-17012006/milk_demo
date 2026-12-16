"""The files agents load from this public repo: only the ones meant for everybody, and a person before a live command."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
LIVE_COMMANDS = (
    "website_release.py deploy",
    "website_release.py back",
    "backend_release.py execute",
    "amplify start-deployment",
    "execute-change-set",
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


def test_a_person_is_asked_before_a_live_command():
    asks = json.loads((ROOT / ".claude/settings.json").read_text(encoding="utf-8"))["permissions"]["ask"]
    assert sorted(asks) == sorted(
        f"{tool}(*{command}*)" for command in LIVE_COMMANDS for tool in ("Bash", "PowerShell")
    )


def test_a_skill_is_short_and_says_when_to_use_it():
    lines = (ROOT / ".claude/skills/merge-code/SKILL.md").read_text(encoding="utf-8").splitlines()
    assert len(lines) <= 60
    assert lines[1] == "name: merge-code" and lines[2].startswith("description: Use when ")
