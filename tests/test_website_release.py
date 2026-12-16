"""scripts/website_release.py: a website release starts from a commit that holds everything already live."""

from __future__ import annotations

import io
import subprocess
import urllib.error
import zipfile

import pytest

from scripts import backend_release, website_release

OK = {
    "live": "a" * 40,
    "contains_live": True,
    "on_github_main": True,
    "job_running": False,
    "stack_status": "UPDATE_COMPLETE",
}


def _git(repo, *args: str) -> str:
    run = subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True, text=True)
    return run.stdout.strip()


@pytest.fixture
def commits(tmp_path, monkeypatch):
    """The history of 3 December: the live code and the new home page both start from `base`, on two branches."""
    repo = tmp_path / "repo"
    repo.mkdir()
    _git(repo, "init", "-q", "-b", "main")
    _git(repo, "config", "user.name", "t")
    _git(repo, "config", "user.email", "t@example.com")

    def commit(name: str) -> str:
        (repo / name).write_text(name, encoding="utf-8")
        _git(repo, "add", name)
        _git(repo, "commit", "-q", "-m", name)
        return _git(repo, "rev-parse", "HEAD")

    made = {"base": commit("base")}
    _git(repo, "switch", "-q", "-c", "live")
    made["live"] = commit("live")
    _git(repo, "switch", "-q", "main")
    made["home"] = commit("home")
    _git(repo, "merge", "-q", "--no-edit", "live")
    made["merged"] = _git(repo, "rev-parse", "HEAD")
    monkeypatch.setattr(website_release, "REPO", repo)
    return made


def test_a_clean_release_is_not_refused():
    assert website_release.refusals(**OK) == []


@pytest.mark.parametrize(
    ("change", "says"),
    [
        ({"contains_live": False}, "does not contain the live commit"),
        ({"contains_live": None}, "git fetch"),
        ({"live": None, "contains_live": None}, "--live-commit"),
        ({"on_github_main": False}, "not on GitHub main"),
        ({"job_running": True}, "Amplify job"),
        ({"stack_status": "UPDATE_IN_PROGRESS"}, "backend stack"),
    ],
)
def test_each_reason_refuses_alone(change, says):
    reasons = website_release.refusals(**{**OK, **change})
    assert len(reasons) == 1 and says in reasons[0]


@pytest.mark.parametrize("change", [{"contains_live": False}, {"contains_live": None}, {"live": None}])
def test_going_back_skips_what_is_about_the_live_commit(change):
    assert website_release.refusals(**{**OK, **change}, rollback=True) == []


@pytest.mark.parametrize(
    "change", [{"on_github_main": False}, {"job_running": True}, {"stack_status": "X_IN_PROGRESS"}]
)
def test_going_back_keeps_the_other_checks(change):
    assert len(website_release.refusals(**{**OK, **change}, rollback=True)) == 1


def test_3_december_a_build_of_an_old_main_does_not_contain_the_live_code(commits):
    assert website_release.contains(commits["home"], commits["live"]) is False
    assert website_release.contains(commits["merged"], commits["live"]) is True


def test_a_live_commit_this_clone_does_not_have_is_unknown_not_an_error(commits):
    assert website_release.contains(commits["merged"], "f" * 40) is None


def test_a_branch_name_gives_the_full_commit_whatever_the_working_tree_holds(commits):
    (website_release.REPO / "base").write_text("not committed", encoding="utf-8")
    assert website_release.full_sha("main") == commits["merged"]
    assert website_release.full_sha(commits["live"][:8]) == commits["live"]


def test_an_unknown_commit_stops_with_its_name(commits):
    with pytest.raises(SystemExit, match="no-such-branch"):
        website_release.full_sha("no-such-branch")


def test_the_site_names_its_commit():
    body = b'{"commit": "%s"}' % (b"a" * 40)
    asked = []
    assert website_release.live_commit("https://x", lambda url: asked.append(url) or body) == "a" * 40
    assert asked == ["https://x/version.json"]


@pytest.mark.parametrize("body", [b"<!DOCTYPE html>", b"{}", b'{"commit": "abc"}', b"[]", b'{"commit": null}', b"\xff"])
def test_a_site_without_a_usable_version_file_has_no_known_commit(body):
    assert website_release.live_commit("https://x", lambda url: body) is None


def _answers(code: int):
    def fetch(url: str) -> bytes:
        raise urllib.error.HTTPError(url, code, "x", None, None)

    return fetch


def test_a_404_means_no_known_commit():
    assert website_release.live_commit("https://x", _answers(404)) is None


def test_a_server_error_is_not_read_as_a_site_without_a_version():
    with pytest.raises(urllib.error.HTTPError):
        website_release.live_commit("https://x", _answers(500))


def test_the_zip_holds_the_contents_of_out_at_its_root(tmp_path):
    (tmp_path / "dashboard").mkdir()
    for name in ("index.html", "version.json", "dashboard/index.html"):
        (tmp_path / name).write_text(name, encoding="utf-8")
    with zipfile.ZipFile(io.BytesIO(website_release.site_zip(tmp_path))) as archive:
        assert archive.namelist() == ["dashboard/index.html", "index.html", "version.json"]


def test_the_stack_is_the_one_the_backend_release_uses():
    assert (website_release.STACK, website_release.REGION) == (backend_release.STACK, backend_release.REGION)
