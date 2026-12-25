"""scripts/website_release.py: a website release starts from a commit that holds everything already live."""

from __future__ import annotations

import io
import json
import subprocess
import urllib.error
import zipfile

import pytest

from scripts import backend_release, website_release

OK = {
    "live": "a" * 40,
    "contains_live": True,
    "before_live": False,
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
    _git(repo, "remote", "add", "origin", str(repo))  # GitHub main is this repo's own main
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


@pytest.mark.parametrize("change", [{"before_live": True}, {"before_live": None}, {"live": None, "before_live": None}])
def test_going_back_needs_no_commit_that_contains_the_live_one(change):
    assert website_release.refusals(**{**OK, "contains_live": False, **change}, rollback=True) == []


def test_going_back_is_only_to_an_earlier_commit():
    reasons = website_release.refusals(**{**OK, "contains_live": False}, rollback=True)
    assert len(reasons) == 1 and "not an earlier version" in reasons[0]


@pytest.mark.parametrize(
    "change", [{"on_github_main": False}, {"job_running": True}, {"stack_status": "X_IN_PROGRESS"}]
)
def test_going_back_keeps_the_other_checks(change):
    assert len(website_release.refusals(**{**OK, "before_live": True, **change}, rollback=True)) == 1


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


SITE = "https://main.example.net"


class Aws:
    """A session that answers as Amplify and CloudFormation do and remembers what was called."""

    def __init__(self, job="SUCCEED", running: str | None = "SUCCEED", stack="UPDATE_COMPLETE"):
        self.calls, self.job, self.running, self.stack = [], job, running, stack

    def client(self, name):
        return self

    def __getattr__(self, name):
        answers = {
            "list_apps": {
                "apps": [
                    {"name": "other", "appId": "no", "defaultDomain": "other.net"},
                    {"name": website_release.APP_NAME, "appId": "app", "defaultDomain": "example.net"},
                ]
            },
            "list_jobs": {"jobSummaries": [{"jobId": "29", "status": self.running}] if self.running else []},
            "describe_stacks": {"Stacks": [{"StackStatus": self.stack}]},
            "create_deployment": {"jobId": "30", "zipUploadUrl": "https://upload/secret"},
            "start_deployment": {},
            "stop_job": {},
        }

        def call(**kwargs):
            self.calls.append(name)
            if name == "get_job":  # several states are given one after the other, the last one stays
                states = self.job if isinstance(self.job, list) else [self.job]
                return {"job": {"summary": {"status": states.pop(0) if len(states) > 1 else states[0]}}}
            return answers[name]

        return call


def _site_at(commit: str | None, files: dict[str, bytes] | None = None):
    """A site built from a commit: version.json, and the files of a release."""

    def fetch(url: str) -> bytes:
        path = url.removeprefix(SITE)
        if files and path in files:
            return files[path]
        if path == "/version.json" and commit:
            return json.dumps({"commit": commit}).encode()
        raise urllib.error.HTTPError(url, 404, "x", None, None)

    return fetch


def _zip(releases, sha: str, files: dict[str, bytes]):
    releases.mkdir(exist_ok=True)
    path = website_release.zip_path(sha, releases)
    with zipfile.ZipFile(path, "w") as archive:
        for name, body in {**files, "version.json": json.dumps({"commit": sha}).encode()}.items():
            archive.writestr(name, body)
    return path


@pytest.fixture
def uploads(monkeypatch):
    sent = []
    monkeypatch.setattr(website_release, "upload", lambda url, body: sent.append(body))
    monkeypatch.setattr(website_release.time, "sleep", lambda seconds: None)
    return sent


def _turns(aws, before, after):
    """The site as it is until the job starts, and as it is from then on."""
    return lambda url: (after if "start_deployment" in aws.calls else before)(url)


def _release(aws, sha, releases, fetch, live_override=None, rollback=False):
    website_release.release(aws, sha, releases, live_override=live_override, rollback=rollback, fetch=fetch)


WRITES = {"create_deployment", "start_deployment"}


def test_a_refused_release_calls_nothing_that_writes(commits, uploads, tmp_path):
    _zip(tmp_path / "r", commits["home"], {"index.html": b"home"})
    aws = Aws()
    with pytest.raises(SystemExit, match="does not contain the live commit"):
        _release(aws, commits["home"], tmp_path / "r", _site_at(commits["live"]))
    assert not WRITES & set(aws.calls) and not uploads


def test_live_commit_by_hand_is_taken_only_when_the_site_names_none(commits, uploads, tmp_path):
    _zip(tmp_path / "r", commits["merged"], {"index.html": b"new"})
    aws = Aws()
    with pytest.raises(SystemExit, match="the site says"):
        _release(aws, commits["merged"], tmp_path / "r", _site_at(commits["live"]), live_override=commits["home"])
    assert not WRITES & set(aws.calls)


def test_the_first_release_takes_the_live_commit_by_hand(commits, uploads, tmp_path):
    _zip(tmp_path / "r", commits["merged"], {"index.html": b"new"})
    aws = Aws()
    fetch = _turns(aws, _site_at(None), _site_at(commits["merged"], {"/": b"new"}))
    _release(aws, commits["merged"], tmp_path / "r", fetch, live_override=commits["live"])
    assert [name for name in aws.calls if name in WRITES] == ["create_deployment", "start_deployment"]
    assert len(uploads) == 1


def test_a_release_never_prints_the_upload_address(commits, uploads, tmp_path, capsys):
    _zip(tmp_path / "r", commits["merged"], {"index.html": b"new"})
    _release(Aws(), commits["merged"], tmp_path / "r", _site_at(commits["merged"], {"/": b"new"}))
    assert "upload/secret" not in capsys.readouterr().out


def test_a_failed_job_ends_with_an_error(commits, uploads, tmp_path):
    _zip(tmp_path / "r", commits["merged"], {"index.html": b"new"})
    with pytest.raises(SystemExit, match="FAILED"):
        _release(Aws(job="FAILED"), commits["merged"], tmp_path / "r", _site_at(commits["live"]))


def test_a_site_that_is_not_the_release_afterwards_ends_with_an_error(commits, uploads, tmp_path):
    _zip(tmp_path / "r", commits["merged"], {"index.html": b"new"})
    with pytest.raises(SystemExit, match="not the release"):
        _release(Aws(), commits["merged"], tmp_path / "r", _site_at(commits["live"], {"/": b"old"}))


def test_going_back_takes_an_older_commit(commits, uploads, tmp_path):
    _zip(tmp_path / "r", commits["home"], {"index.html": b"home"})
    aws = Aws()
    fetch = _turns(aws, _site_at(commits["merged"]), _site_at(commits["home"], {"/": b"home"}))
    _release(aws, commits["home"], tmp_path / "r", fetch, rollback=True)
    assert "start_deployment" in aws.calls


def test_a_missing_zip_is_built_and_the_checks_run_again(commits, uploads, tmp_path, monkeypatch):
    aws = Aws()

    def build(sha, releases):
        aws.running = "RUNNING"  # somebody else released during the build
        return _zip(releases, sha, {"index.html": b"new"})

    monkeypatch.setattr(website_release, "build", build)
    with pytest.raises(SystemExit, match="Amplify job"):
        _release(aws, commits["merged"], tmp_path / "r", _site_at(commits["live"]))
    assert not WRITES & set(aws.calls)


def test_compare_counts_files_that_differ_or_are_missing(tmp_path):
    files = {"index.html": b"a", "dashboard/index.html": b"b", "x.js": b"c", "login/__next.!KGF.login.txt": b"d"}
    path = _zip(tmp_path, "e" * 40, files)
    fetch = _site_at("e" * 40, {"/": b"a", "/dashboard/": b"changed", "/login/__next.%21KGF.login.txt": b"d"})
    assert website_release.compare(path, SITE, fetch) == {"identical": 3, "differ": 1, "missing": 1}


def _urlopen(monkeypatch, *answers):
    """urlopen gives these answers in turn; an exception is raised. Returns what is left to give."""
    left = list(answers)

    def urlopen(url, timeout):
        answer = left.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return io.BytesIO(answer)

    monkeypatch.setattr(website_release.urllib.request, "urlopen", urlopen)
    monkeypatch.setattr(website_release.time, "sleep", lambda seconds: None)
    return left


def test_a_dropped_connection_is_tried_again(monkeypatch):
    dropped = urllib.error.URLError(ConnectionResetError(10054, "closed"))
    _urlopen(monkeypatch, dropped, ConnectionResetError(10054, "closed"), b"page")
    assert website_release.fetch_url("https://x/") == b"page"


def test_a_connection_that_stays_down_is_an_error(monkeypatch):
    left = _urlopen(monkeypatch, *[urllib.error.URLError("down")] * 9)
    with pytest.raises(urllib.error.URLError):
        website_release.fetch_url("https://x/")
    assert len(left) == 5


def test_an_answer_of_the_site_is_not_tried_again(monkeypatch):
    left = _urlopen(monkeypatch, urllib.error.HTTPError("https://x/", 404, "x", None, None), b"page")
    with pytest.raises(urllib.error.HTTPError):
        website_release.fetch_url("https://x/")
    assert left == [b"page"]


def test_the_3_december_commit_does_not_get_out_as_a_way_back(commits, uploads, tmp_path):
    _zip(tmp_path / "r", commits["home"], {"index.html": b"home"})
    aws = Aws()
    with pytest.raises(SystemExit, match="not an earlier version"):
        _release(aws, commits["home"], tmp_path / "r", _site_at(commits["live"]), rollback=True)
    assert not WRITES & set(aws.calls) and not uploads


def test_going_back_works_when_the_live_site_is_broken(commits, uploads, tmp_path, capsys):
    _zip(tmp_path / "r", commits["home"], {"index.html": b"home"})
    aws = Aws()
    _release(
        aws,
        commits["home"],
        tmp_path / "r",
        _turns(aws, _answers(500), _site_at(commits["home"], {"/": b"home"})),
        rollback=True,
    )
    assert "start_deployment" in aws.calls
    assert "cannot be read" in capsys.readouterr().out


def test_a_release_forward_stops_when_the_live_site_is_broken(commits, uploads, tmp_path):
    _zip(tmp_path / "r", commits["merged"], {"index.html": b"new"})
    aws = Aws()
    with pytest.raises(urllib.error.HTTPError):
        _release(aws, commits["merged"], tmp_path / "r", _answers(500))
    assert not WRITES & set(aws.calls)


def test_a_job_is_waited_for_in_every_state_that_is_not_an_end(commits, uploads, tmp_path, capsys):
    _zip(tmp_path / "r", commits["merged"], {"index.html": b"new"})
    aws = Aws(job=["CREATED", "PENDING", "RUNNING", "SUCCEED"])
    fetch = _turns(aws, _site_at(commits["live"]), _site_at(commits["merged"], {"/": b"new"}))
    _release(aws, commits["merged"], tmp_path / "r", fetch)
    assert "files identical" in capsys.readouterr().out


@pytest.mark.parametrize("state", ["CREATED", "PENDING", "PROVISIONING", "RUNNING", "CANCELLING"])
def test_a_job_of_somebody_else_that_has_not_ended_refuses(commits, uploads, tmp_path, state):
    _zip(tmp_path / "r", commits["merged"], {"index.html": b"new"})
    aws = Aws(running=state)
    with pytest.raises(SystemExit, match="Amplify job"):
        _release(aws, commits["merged"], tmp_path / "r", _site_at(commits["live"]))
    assert not WRITES & set(aws.calls)


def test_a_failed_upload_stops_its_own_job_so_the_next_release_is_not_blocked(commits, tmp_path, monkeypatch):
    def broken(url, body):
        raise ConnectionResetError(10054, "closed")

    monkeypatch.setattr(website_release, "upload", broken)
    _zip(tmp_path / "r", commits["merged"], {"index.html": b"new"})
    aws = Aws()
    with pytest.raises(ConnectionResetError):
        _release(aws, commits["merged"], tmp_path / "r", _site_at(commits["live"]))
    assert aws.calls[-1] == "stop_job" and "start_deployment" not in aws.calls


def test_an_unknown_live_commit_is_refused_with_the_way_to_find_it():
    (reason,) = website_release.refusals(**{**OK, "live": None, "contains_live": None, "before_live": None})
    assert "compare" in reason and "never guess" in reason


def test_a_branch_without_any_job_is_free():
    aws = Aws(running=None)
    assert website_release.last_job(aws, "app") == {"jobId": "-", "status": "none"}
    assert not website_release.job_running(aws, "app")
