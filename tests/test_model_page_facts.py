"""scripts/model_page_facts.py: the tray lines and the version notes of the Model page, written only when told to."""

from __future__ import annotations

import json
from decimal import Decimal

import boto3
import pytest
from botocore.exceptions import NoCredentialsError
from moto import mock_aws

from scripts import model_page_facts
from scripts.model_page_facts import problems

CAMERA, STORE = "CAM-T", "STORE-T"
KNOWN = {"live-1", "live-2"}


def facts(**changes) -> dict:
    return {
        "camera_id": CAMERA,
        "store_id": STORE,
        "lines": [
            {"from": "2026-03-01", "to": None, "edge": [[0, 900], [2560, 950]], "back": [[10, 500.5], [2000, 520]]}
        ],
        "versions": {"live-1": {"what_changed": "Reads the top edge.", "live_from": "2026-03-01T06:00:00+07:00"}},
        **changes,
    }


def line(**changes) -> dict:
    return facts(lines=[{**facts()["lines"][0], **changes}])


def version(**changes) -> dict:
    return facts(versions={"live-1": {**facts()["versions"]["live-1"], **changes}})


def test_good_facts_have_no_problem():
    assert problems(facts(), KNOWN) == []
    assert problems({"camera_id": CAMERA, "store_id": STORE}, KNOWN) == []


@pytest.mark.parametrize(
    "bad",
    [
        line(**{"from": "2026-02-30"}),
        line(**{"from": "20260301"}),
        line(**{"from": None}),
        line(to="soon"),
        line(to="2026-02-28"),
        line(edge=[[0, 900]]),
        line(back=[]),
        line(edge=[[100, 900], [100, 950]]),
        line(edge=[[200, 900], [100, 950]]),
        line(edge=[[-1, 900], [100, 950]]),
        line(edge=[[0, 900], [2561, 950]]),
        line(back=[[0, 1441], [100, 950]]),
        line(back=[[0, "a"], [100, 950]]),
        line(back=[[0], [100, 950]]),
        line(middle=[[0, 1], [2, 3]]),
        facts(lines={}),
        facts(versions={"unknown": {"what_changed": "x"}}),
        version(live_from="2026-03-01T06:00:00"),
        version(live_from="yesterday"),
        version(what_changed=""),
        version(what_changed="   "),
        version(what_changed="x" * 201),
        version(what_changd="x"),
        facts(versions=[]),
        facts(camera_id=""),
        facts(store_id=None),
        facts(line=[]),
        facts(lines=[]),
        [],
    ],
)
def test_bad_facts_are_named(bad):
    assert problems(bad, KNOWN)


def test_the_limits_themselves_are_allowed():
    assert problems(line(edge=[[0, 0], [2560, 1440]], to="2026-03-01"), KNOWN) == []
    assert problems(version(what_changed="x" * 200), KNOWN) == []


@pytest.fixture
def tables(monkeypatch):
    with mock_aws():
        ddb = boto3.resource("dynamodb", region_name="ap-southeast-1")

        def table(name, hash_key, range_key):
            return ddb.create_table(
                TableName=name,
                KeySchema=[
                    {"AttributeName": hash_key, "KeyType": "HASH"},
                    {"AttributeName": range_key, "KeyType": "RANGE"},
                ],
                AttributeDefinitions=[
                    {"AttributeName": hash_key, "AttributeType": "S"},
                    {"AttributeName": range_key, "AttributeType": "S"},
                ],
                BillingMode="PAY_PER_REQUEST",
            )

        shelf = table("shelf", "store_id", "key")
        versions = table("model-versions", "camera_id", "version_id")
        for version_id in ("live-1", "live-2", "#state"):
            versions.put_item(Item={"camera_id": CAMERA, "version_id": version_id, "status": "live"})
        shelf.put_item(Item={"store_id": STORE, "key": f"display#{CAMERA}"})
        monkeypatch.setattr(model_page_facts, "tables_of", lambda profile: (shelf, versions))
        yield shelf, versions


def stored(shelf, versions):
    return shelf.scan()["Items"], sorted(versions.scan()["Items"], key=lambda row: row["version_id"])


def saved(tmp_path, content) -> str:
    path = tmp_path / "facts.json"
    path.write_text(content if isinstance(content, str) else json.dumps(content), encoding="utf-8")
    return str(path)


def test_write_without_live_prints_the_differences_and_writes_nothing(tables, tmp_path, capsys):
    before = stored(*tables)
    assert model_page_facts.main(["write", saved(tmp_path, facts())]) == 0
    printed = capsys.readouterr().out
    assert "Reads the top edge." in printed and f"tray#{CAMERA}" in printed and "--live" in printed
    assert stored(*tables) == before


def test_write_live_writes_the_lines_and_the_version(tables, tmp_path):
    shelf, versions = tables
    assert model_page_facts.main(["write", saved(tmp_path, facts()), "--live"]) == 0
    tray = shelf.get_item(Key={"store_id": STORE, "key": f"tray#{CAMERA}"})["Item"]
    assert tray["updated_at"].endswith("+07:00")
    assert tray["lines"][0]["back"][0] == [10, Decimal("500.5")]
    row = versions.get_item(Key={"camera_id": CAMERA, "version_id": "live-1"})["Item"]
    assert row["what_changed"] == "Reads the top edge." and row["live_from"] == "2026-03-01T06:00:00+07:00"
    assert row["status"] == "live"
    assert "what_changed" not in versions.get_item(Key={"camera_id": CAMERA, "version_id": "live-2"})["Item"]


def test_writing_the_same_facts_again_finds_nothing_to_do(tables, tmp_path, capsys):
    path = saved(tmp_path, facts())
    model_page_facts.main(["write", path, "--live"])
    before = stored(*tables)
    capsys.readouterr()
    assert model_page_facts.main(["write", path, "--live"]) == 0
    assert "Nothing differs" in capsys.readouterr().out
    assert stored(*tables) == before


def test_a_part_the_file_does_not_have_is_left_alone(tables, tmp_path):
    shelf, versions = tables
    model_page_facts.main(["write", saved(tmp_path, facts()), "--live"])
    lines = shelf.scan()["Items"]
    note = {"camera_id": CAMERA, "store_id": STORE, "versions": {"live-1": {"what_changed": "New words."}}}
    assert model_page_facts.main(["write", saved(tmp_path, note), "--live"]) == 0
    assert shelf.scan()["Items"] == lines
    row = versions.get_item(Key={"camera_id": CAMERA, "version_id": "live-1"})["Item"]
    assert row["what_changed"] == "New words." and row["live_from"] == "2026-03-01T06:00:00+07:00"


@pytest.mark.parametrize(
    "content",
    [
        facts(versions={"ghost": {"what_changed": "x"}}),
        line(edge=[[0, 1]]),
        "not json",
        "[1]",
        {"camera_id": "CAM-TT", "store_id": STORE, "lines": facts()["lines"]},  # no such camera
        facts(store_id="STORE-TT"),  # the camera is not in that store
        facts(lines=[]),  # would take every line away
    ],
)
def test_a_problem_is_printed_and_nothing_is_written(tables, tmp_path, capsys, content):
    before = stored(*tables)
    assert model_page_facts.main(["write", saved(tmp_path, content), "--live"]) == 1
    assert capsys.readouterr().out.startswith("!")
    assert stored(*tables) == before


def test_show_prints_what_is_stored(tables, tmp_path, capsys):
    path = saved(tmp_path, facts())
    model_page_facts.main(["write", path, "--live"])
    capsys.readouterr()
    before = stored(*tables)
    assert model_page_facts.main(["show", path]) == 0
    shown = json.loads(capsys.readouterr().out)
    assert shown["lines"][0]["back"][0] == [10, 500.5]
    assert shown["versions"]["live-1"]["what_changed"] == "Reads the top edge."
    assert set(shown["versions"]) == KNOWN
    assert stored(*tables) == before


def test_live_cannot_be_shortened(tables, tmp_path):
    """A person is asked before a command with --live in it; a shorter spelling would slip past that."""
    with pytest.raises(SystemExit):
        model_page_facts.main(["write", saved(tmp_path, facts()), "--liv"])


def test_without_aws_it_says_so(monkeypatch, tmp_path, capsys):
    def no_key(profile):
        raise NoCredentialsError()

    monkeypatch.setattr(model_page_facts, "tables_of", no_key)
    assert model_page_facts.main(["show", saved(tmp_path, facts())]) == 2
    assert "NoCredentialsError" in capsys.readouterr().out


def test_the_table_names_come_from_the_stack(monkeypatch):
    class Stack:
        def describe_stack_resource(self, StackName, LogicalResourceId):
            assert StackName == model_page_facts.STACK
            return {"StackResourceDetail": {"PhysicalResourceId": f"name-of-{LogicalResourceId}"}}

    class Tables:
        def Table(self, name):
            return name

    class Session:
        def __init__(self, profile_name, region_name):
            assert (profile_name, region_name) == ("someone", model_page_facts.REGION)

        def client(self, name):
            assert name == "cloudformation"
            return Stack()

        def resource(self, name):
            assert name == "dynamodb"
            return Tables()

    monkeypatch.setattr(boto3, "Session", Session)
    assert model_page_facts.tables_of("someone") == ("name-of-ShelfTable", "name-of-ModelVersionsTable")
