import json

import pytest

from training.store_view.bench_manifest import day_hour, episode_of, import_team, main, validate

SEGS = [
    {
        "id": "seg-20261204-001",
        "members": ["CAP-S01-20261204-100000", "CAP-S01-20261204-100500"],
        "first_ts": "2026-12-04T03:00:00+00:00",
        "last_ts": "2026-12-04T03:30:00+00:00",
    }
]


def unit(box=None, point=None, sku="hot160"):
    return {"box": box, "point": point, "sku": sku, "can": True, "ignore": False}


U1, U2, P1 = unit(box=[10, 10, 20, 40]), unit(box=[40, 80, 20, 40], sku="bbq150"), unit(point=[976, 283], sku=None)
TEAM = {
    "roi": [818, 113, 1520, 720],
    "records": [
        {
            "capture_id": "CAP-S01-20261204-100500",
            "group": "prior_human_reference",
            "file": "a.jpg",
            "sha256": "ab",
            "units": {"AUD/2026-12-04": [U1, U2], "AUD/2026-12-04/lower": [U2]},
        },
        {
            "capture_id": "CAP-S01-20261208-190004-3",
            "group": "actual_shadow",
            "file": "b.jpg",
            "sha256": "cd",
            "units": {"confirmed": [P1], "confirmed_lower": [P1]},
        },
        {
            "capture_id": "CAP-S01-20261205-230000",
            "group": "night_2026-12-05",
            "file": "c.jpg",
            "sha256": "ef",
            "units": {"reviewed_empty": []},
        },
        {
            "capture_id": "CAP-S01-20261208-120000",
            "group": "moved_or_transition",
            "file": "d.jpg",
            "sha256": "01",
            "units": {},
        },
    ],
}


def test_day_hour_reads_the_capture_id():
    assert day_hour("CAP-S01-20261204-180501") == ("2026-12-04", 18)
    assert day_hour("CAP-S01-20261208-190004-3") == ("2026-12-08", 19)
    with pytest.raises(ValueError):
        day_hour("AUD-123")


def test_episode_is_the_segment_then_the_span_then_the_day():
    assert episode_of("CAP-S01-20261204-100500", SEGS) == "seg-20261204-001"
    assert episode_of("CAP-S01-20261204-101500", SEGS) == "seg-20261204-001"  # 10:15 ICT lies inside the span
    assert episode_of("CAP-S01-20261204-180000", SEGS) == "day-20261204-other"
    assert episode_of("CAP-S01-20261205-100500", SEGS) == "day-20261205-other"


def test_import_team_joins_the_named_lists():
    records = import_team(TEAM, SEGS, sealed_days={"2026-12-05"}, train_days={"2026-12-04"})
    assert [r["capture_id"] for r in records] == [r["capture_id"] for r in TEAM["records"]]
    first, shadow, night, moved = records
    assert first["source"] == "team-20261209" and first["complete"] is True and first["set"] == "dev"
    assert first["episode"] == "seg-20261204-001" and (first["day"], first["hour"]) == ("2026-12-04", 10)
    assert first["tags"] == ["prior_human_reference", "train-day"]
    assert (first["file"], first["sha256"]) == ("a.jpg", "ab")
    assert len(first["units"]) == 2  # U2 stands in two lists: one unit
    upper, lower = first["units"]
    assert (upper["tier"], upper["tags"]) == ("upper", ["AUD/2026-12-04"])
    assert (lower["tier"], lower["tags"]) == ("lower", ["AUD/2026-12-04", "AUD/2026-12-04/lower"])
    assert lower["visible"] is None and lower["box"] == [40, 80, 20, 40] and lower["point"] is None
    assert shadow["complete"] is False and shadow["units"][0]["tier"] == "lower"
    assert shadow["units"][0]["point"] == [976, 283] and shadow["units"][0]["sku"] is None
    assert night["complete"] is True and night["units"] == [] and night["set"] == "sealed"
    assert moved["complete"] is False and moved["units"] == []


def test_a_record_without_a_lower_list_has_no_tier():
    team = {"records": [{**TEAM["records"][0], "units": {"S1": [U1]}}]}
    assert import_team(team, SEGS, set(), set())[0]["units"][0]["tier"] is None


def test_validate_names_what_is_wrong():
    good = {"version": 1, "camera": "CAM-S01-A", "records": import_team(TEAM, SEGS, set(), set())}
    assert validate(good) == []
    twice = {**good, "records": good["records"] + good["records"][:1]}
    assert any("twice" in p for p in validate(twice))
    a, b = dict(good["records"][0]), dict(good["records"][0])
    b["capture_id"], b["set"] = "CAP-S01-20261204-100000", "sealed"
    problems = validate({**good, "records": [a, b]})
    assert any("day 2026-12-04" in p for p in problems) and any("seg-20261204-001" in p for p in problems)
    bare = dict(good["records"][0], units=[{**good["records"][0]["units"][0], "box": None}])
    assert any("neither a box nor a point" in p for p in validate({**good, "records": [bare]}))
    assert any("version" in p for p in validate({**good, "version": 2}))


def test_import_team_command_writes_the_file(tmp_path, capsys):
    (tmp_path / "days").mkdir()
    (tmp_path / "days" / "20261204.json").write_text(json.dumps(SEGS), encoding="utf-8")
    team = tmp_path / "frames.json"
    team.write_text(json.dumps(TEAM), encoding="utf-8")
    out = tmp_path / "bench.json"
    args = ["import-team", "--team", str(team), "--segments", str(tmp_path / "days"), "--out", str(out)]
    assert main(args) == 0
    written = json.loads(out.read_text(encoding="utf-8"))
    assert written["version"] == 1 and written["camera"] == "CAM-S01-A" and len(written["records"]) == 4
    assert "prior_human_reference" in capsys.readouterr().out  # one line per group with its frame and can counts


def test_import_team_command_fails_on_a_frame_listed_twice(tmp_path):
    (tmp_path / "days").mkdir()
    team = tmp_path / "frames.json"
    team.write_text(json.dumps({"records": TEAM["records"] + TEAM["records"][:1]}), encoding="utf-8")
    out = tmp_path / "bench.json"
    assert main(["import-team", "--team", str(team), "--segments", str(tmp_path / "days"), "--out", str(out)]) == 1
