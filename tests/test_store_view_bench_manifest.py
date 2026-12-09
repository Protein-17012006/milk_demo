import copy
import hashlib
import json
import re

import pytest

from training.store_view.bench_manifest import (
    UNIT_KEYS,
    add_labels,
    archive_hashes,
    capture_ids,
    day_hour,
    episode_of,
    frames_fingerprint,
    import_team,
    load,
    main,
    parse_days,
    validate,
)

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
    records = import_team(TEAM, SEGS, sealed_days=set(), train_days={"2026-12-04"})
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
    assert night["complete"] is True and night["units"] == []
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


AUDIT = "AUD-CAM-S01-A-20261205-07"
ARCHIVED = "CAP-S01-20261205-075012"
SEG5 = {
    "id": "seg-20261205-001",
    "members": [ARCHIVED],
    "first_ts": "2026-12-05T00:00:00+00:00",
    "last_ts": "2026-12-05T01:00:00+00:00",
}


def audit_team(capture_id=AUDIT, sha="S"):
    return {
        "records": [
            {"capture_id": capture_id, "group": "protected_05_08", "file": "aud.jpg", "sha256": sha, "units": {}}
        ]
    }


def test_day_hour_reads_an_audit_id():
    assert day_hour(AUDIT) == ("2026-12-05", 7)
    for bad in ("AUD-CAM-S01-A-20261205-24", "AUD-CAM-S01-A-2026120-07", "AUD-CAM-S01-A-20261305-07"):
        with pytest.raises(ValueError, match="carries no time"):
            day_hour(bad)


def test_an_audit_id_falls_to_the_day_and_not_to_a_span():
    seg = {
        "id": "seg-20261205-001",
        "members": [],
        "first_ts": "2026-12-05T07:00:00+07:00",
        "last_ts": "2026-12-05T08:00:00+07:00",
    }
    assert episode_of(AUDIT, [seg]) == "day-20261205-other"
    assert episode_of(AUDIT, [{**seg, "members": [AUDIT]}]) == "seg-20261205-001"


def test_import_team_takes_the_archived_capture_of_an_audit_frame():
    rec = import_team(audit_team(), [SEG5], set(), set(), archived={"S": ARCHIVED})[0]
    assert rec["capture_id"] == ARCHIVED and rec["episode"] == "seg-20261205-001"
    assert (rec["day"], rec["hour"]) == ("2026-12-05", 7) and (rec["file"], rec["sha256"]) == ("aud.jpg", "S")
    bare = import_team(audit_team(), [SEG5], set(), set())[0]
    assert bare["capture_id"] == AUDIT and bare["episode"] == "day-20261205-other" and bare["hour"] == 7


def test_archive_hashes_reads_only_the_named_days(tmp_path):
    for day, name in (("2026-12-05", "CAP-S01-20261205-075012"), ("2026-12-06", "CAP-S01-20261206-075012")):
        (tmp_path / day).mkdir()
        (tmp_path / day / f"{name}.jpg").write_bytes(name.encode())
    found = archive_hashes(tmp_path, ["2026-12-05", "2026-12-07"])
    assert found == {hashlib.sha256(ARCHIVED.encode()).hexdigest(): ARCHIVED}


def _archive(tmp_path):
    (tmp_path / "days").mkdir()
    (tmp_path / "days" / "20261205.json").write_text(json.dumps([SEG5]), encoding="utf-8")
    cam = tmp_path / "cam"
    (cam / "2026-12-05").mkdir(parents=True)
    (cam / "2026-12-05" / f"{ARCHIVED}.jpg").write_bytes(b"bytes")
    return cam, hashlib.sha256(b"bytes").hexdigest()


def _run(tmp_path, cam, team):
    path = tmp_path / "frames.json"
    path.write_text(json.dumps(team), encoding="utf-8")
    out = tmp_path / "bench.json"
    args = ["import-team", "--team", str(path), "--segments", str(tmp_path / "days"), "--frames", str(cam)]
    return main([*args, "--out", str(out)]), out


def test_import_team_command_matches_audit_frames(tmp_path, capsys):
    cam, sha = _archive(tmp_path)
    code, out = _run(tmp_path, cam, audit_team(sha=sha))
    assert code == 0
    assert json.loads(out.read_text(encoding="utf-8"))["records"][0]["capture_id"] == ARCHIVED
    assert "audit ids: 1 of 1 matched to an archived capture" in capsys.readouterr().out


def test_import_team_command_fails_when_a_matched_capture_is_listed_too(tmp_path):
    cam, sha = _archive(tmp_path)
    team = audit_team(sha=sha)
    team["records"].append({**team["records"][0], "capture_id": ARCHIVED})
    code, out = _run(tmp_path, cam, team)
    assert code == 1 and not out.exists()


def _import(tmp_path, team, *extra, segs=SEGS):
    """import-team on `team` with SEGS (or an empty segments folder); (exit code, bench path)."""
    days = tmp_path / "days"
    days.mkdir(parents=True)
    if segs:
        (days / "20261204.json").write_text(json.dumps(segs), encoding="utf-8")
    path = tmp_path / "frames.json"
    path.write_text(json.dumps(team), encoding="utf-8")
    out = tmp_path / "bench.json"
    return main(["import-team", "--team", str(path), "--segments", str(days), *extra, "--out", str(out)]), out


def _holdout(tmp_path, *days):
    path = tmp_path / "holdout_days.json"
    path.write_text(json.dumps([{"day": d, "start": d, "drawn_at": f"{d}T00:00:00+07:00"} for d in days]), "utf-8")
    return path


def test_import_team_leaves_out_frames_of_a_sealed_day(tmp_path, capsys):
    records = import_team(TEAM, SEGS, sealed_days={"2026-12-04"}, train_days=set())
    assert [r["capture_id"] for r in records] == [r["capture_id"] for r in TEAM["records"][1:]]
    assert {r["set"] for r in records} == {"dev"}
    code, out = _import(tmp_path, TEAM, "--holdout-days", str(_holdout(tmp_path, "2026-12-04")))
    assert code == 0 and len(json.loads(out.read_text(encoding="utf-8"))["records"]) == 3
    assert "left out (sealed day, already used for selection): 1 frames, 2 cans" in capsys.readouterr().out


def test_train_day_needs_the_day_and_not_a_held_out_window():
    ids = ["CAP-S01-20261123-100000", "CAP-S01-20261123-190000", "CAP-S01-20261124-100000", "AUD-CAM-S01-A-20261123-19"]
    team = {"records": [{"capture_id": c, "group": "g", "file": None, "sha256": None, "units": {}} for c in ids]}
    tags = [r["tags"] for r in import_team(team, [], set(), {"2026-11-23"})]
    assert tags[0] == ["g", "train-day"]
    assert tags[1] == ["g", "not-train-day"]  # 19:00 lies in the loop's fixed held-out window 18:00-21:00 of 23/11
    assert tags[2] == ["g", "not-train-day"]
    assert tags[3] == ["g", "train-day"]  # an unmatched audit id tells no time: its day alone decides


def test_parse_days():
    assert parse_days(" 2026-11-23, 2026-11-24 ,") == ["2026-11-23", "2026-11-24"]
    assert parse_days("2026-11-24,2026-11-23,2026-11-24") == ["2026-11-23", "2026-11-24"]
    assert parse_days("") == []
    for bad in ("2026-13-01", "20261123"):
        with pytest.raises(ValueError, match=re.escape(f"not a day (YYYY-MM-DD): '{bad}'")):
            parse_days(bad)


def test_import_team_command_fails_on_a_missing_holdout_file(tmp_path, capsys):
    missing = tmp_path / "no-such-file.json"
    code, out = _import(tmp_path, TEAM, "--holdout-days", str(missing))
    assert code == 1 and not out.exists()
    assert f"holdout days file not found: {missing}" in capsys.readouterr().out


def test_import_team_command_fails_on_a_bad_train_day(tmp_path, capsys):
    code, out = _import(tmp_path, TEAM, "--train-days", "2026-12-04,20261205")
    assert code == 1 and not out.exists()
    assert "not a day (YYYY-MM-DD): '20261205'" in capsys.readouterr().out


IGNORED = {"box": [300, 300, 20, 20], "point": None, "sku": None, "can": False, "ignore": True}


def test_import_team_command_writes_the_header_and_the_summary(tmp_path, capsys):
    first = {**TEAM["records"][0], "units": {**TEAM["records"][0]["units"], "ignored": [IGNORED]}}
    team = {**TEAM, "records": [first, *TEAM["records"][1:]]}
    holdout = _holdout(tmp_path, "2026-12-06", "2026-12-06")
    code, out = _import(tmp_path, team, "--holdout-days", str(holdout), "--train-days", "2026-12-04,2026-12-01")
    assert code == 0
    written = json.loads(out.read_text(encoding="utf-8"))
    assert list(written) == ["version", "camera", "region", "sealed_days", "train_days", "records"]
    assert written["region"] == [818, 113, 1520, 720]
    assert (written["sealed_days"], written["train_days"]) == (["2026-12-06"], ["2026-12-01", "2026-12-04"])
    lines = capsys.readouterr().out.splitlines()
    assert "prior_human_reference: 1 frames, 2 cans" in lines  # the ignore unit is no can
    assert "set dev: 4 frames, 3 cans, 3 episodes, 3 days" in lines
    assert not any(line.startswith("set sealed") for line in lines)
    assert "fallback episodes: 3 frames, 1 cans" in lines
    assert not any(line.startswith("no segments in") for line in lines)

    bare = tmp_path / "bare"
    code, out = _import(bare, {"records": TEAM["records"]}, segs=None)
    assert code == 0 and json.loads(out.read_text(encoding="utf-8"))["region"] is None
    assert f"no segments in {bare / 'days'}: every frame falls to its day" in capsys.readouterr().out


def test_validate_reports_one_image_under_two_ids():
    records = import_team(TEAM, SEGS, set(), set())
    records[0]["sha256"] = records[1]["sha256"] = "0123456789abcdef"
    problems = validate({"version": 1, "camera": "CAM-S01-A", "records": records})
    assert problems == ["0123456789ab: one image under CAP-S01-20261204-100500 and CAP-S01-20261208-190004-3"]
    for rec in records:
        rec["sha256"] = None  # no hash is never one image
    assert validate({"version": 1, "camera": "CAM-S01-A", "records": records}) == []


def test_validate_reports_a_missing_key_and_a_non_boolean():
    first, shadow, night, _ = import_team(TEAM, SEGS, set(), set())
    del first["episode"]
    del night["capture_id"]
    point = shadow["units"][0]
    shadow.update(complete="yes", units=[{**point, "can": 1}, {**point, "ignore": None}, dict(point)])
    del shadow["units"][2]["tier"]
    problems = validate({"version": 1, "camera": "CAM-S01-A", "records": [first, shadow, night]})
    assert "CAP-S01-20261204-100500: missing episode" in problems
    assert "record 2: missing capture_id" in problems
    assert "CAP-S01-20261208-190004-3: complete is not a bool" in problems
    assert "CAP-S01-20261208-190004-3 unit 0: can is not a bool" in problems
    assert "CAP-S01-20261208-190004-3 unit 1: ignore is not a bool" in problems
    assert "CAP-S01-20261208-190004-3 unit 2: missing tier" in problems
    assert len(problems) == 6


def test_frames_fingerprint_follows_ids_and_image_hashes_only():
    records = import_team(TEAM, SEGS, set(), set())
    base = frames_fingerprint(records)
    assert frames_fingerprint(list(reversed(records))) == base
    other = copy.deepcopy(records)
    other[0].update(complete=not other[0]["complete"], tags=["x"], units=[], day="2000-01-01", episode="e")
    assert frames_fingerprint(other) == base
    changed = copy.deepcopy(records)
    changed[0]["sha256"] = "zz"
    assert frames_fingerprint(changed) != base
    renamed = copy.deepcopy(records)
    renamed[0]["capture_id"] = "CAP-S01-20261204-100501"
    assert frames_fingerprint(renamed) != base
    for rec in records[:2]:
        rec["sha256"] = None  # a mix of None and text must not fail to sort
    assert len(frames_fingerprint(records)) == 64


def _problems_of(change):
    rec = import_team(TEAM, SEGS, set(), set())[0]
    change(rec)
    return validate({"version": 1, "camera": "CAM-S01-A", "records": [rec]})


def _with_unit(**over):
    return lambda rec: rec["units"][0].update(over)


@pytest.mark.parametrize(
    ("change", "message"),
    [
        (lambda rec: rec.update(tags="moved"), "CAP-S01-20261204-100500: tags is not a list of text"),
        (lambda rec: rec.update(tags=["a", 1]), "CAP-S01-20261204-100500: tags is not a list of text"),
        (lambda rec: rec["units"].__setitem__(1, "box"), "CAP-S01-20261204-100500 unit 1 is not an object"),
        (_with_unit(tags="agent-box"), "CAP-S01-20261204-100500 unit 0: tags is not a list of text"),
        (_with_unit(tier="middle"), "CAP-S01-20261204-100500 unit 0: tier 'middle'"),
        (_with_unit(visible="Hidden"), "CAP-S01-20261204-100500 unit 0: visible 'Hidden'"),
        (_with_unit(box=[1, 2, 3]), "CAP-S01-20261204-100500 unit 0: box is not four numbers"),
        (_with_unit(box=[1, 2, 3, True]), "CAP-S01-20261204-100500 unit 0: box is not four numbers"),
        (_with_unit(box="abcd"), "CAP-S01-20261204-100500 unit 0: box is not four numbers"),
        (_with_unit(point=[1, "2"]), "CAP-S01-20261204-100500 unit 0: point is not two numbers"),
    ],
)
def test_validate_refuses_wrong_shapes(change, message):
    assert message in _problems_of(change)


def test_validate_accepts_the_allowed_shapes_and_checks_the_region():
    ok = _with_unit(tier="lower", visible="partial", box=(1, 2.5, 3, 4), point=None)
    assert _problems_of(ok) == []
    good = {"version": 1, "camera": "CAM-S01-A", "records": []}
    assert validate({**good, "region": [818, 113, 1520, 720]}) == []
    assert validate({**good, "region": None}) == []
    for region in ([1, 2, 3], [5, 0, 5, 9], [0, 9, 5, 9], "abcd", [0, 0, 1, True], {"a": 1}):
        expected = f"region {region!r}: expected [x0, y0, x1, y1] with x0 < x1 and y0 < y1"
        assert validate({**good, "region": region}) == [expected]


def test_load_refuses_a_file_with_problems(tmp_path):
    path = tmp_path / "bench.json"
    good = {"version": 1, "camera": "CAM-S01-A", "records": import_team(TEAM, SEGS, set(), set())}
    path.write_text(json.dumps(good), encoding="utf-8")
    loaded = load(path)
    assert (loaded["region"], loaded["sealed_days"], loaded["train_days"]) == (None, [], [])  # an older file
    assert loaded["records"] == good["records"]
    path.write_text(json.dumps({**good, "version": 2, "records": good["records"] * 2}), encoding="utf-8")
    with pytest.raises(ValueError) as err:
        load(path)
    message = str(err.value)
    assert message.startswith(f"{path}: version 2, expected 1; ")
    assert len(message.split("; ")) == 5  # the first five of nine problems


SEG3 = {
    "id": "seg-20261203-001",
    "members": ["CAP-S01-20261203-090000"],
    "first_ts": "2026-12-03T02:00:00+00:00",
    "last_ts": "2026-12-03T02:30:00+00:00",
}
BOX = {"box": [980, 210, 66, 92], "point": None, "sku": "original145", "can": True, "ignore": False}
PLAIN = {**BOX, "tier": "upper", "visible": "clear", "tags": ["agent-box"]}


def labels_record(capture_id, **over):
    return {
        "capture_id": capture_id,
        "sha256": None,
        "file": None,
        "complete": False,
        "tags": ["moved"],
        "units": [BOX],
    } | over


def bench_with_team():
    team = {"records": [{**TEAM["records"][0], "capture_id": "CAP-S01-20261123-100000"}]}
    records = import_team(team, [], set(), {"2026-11-23"})
    return {
        "version": 1,
        "camera": "CAM-S01-A",
        "region": None,
        "sealed_days": ["2026-12-03"],
        "train_days": ["2026-11-23"],
        "records": records,
    }


def test_add_labels_appends_records_with_set_episode_and_exposure():
    bench = bench_with_team()
    labels = {
        "source": "agent-20261209",
        "records": [
            labels_record("CAP-S01-20261203-090000", units=[BOX, PLAIN]),
            labels_record("CAP-S01-20261204-100500", file="x.jpg", sha256="aa"),
        ],
    }
    out = add_labels(bench, labels, [SEG3, *SEGS])
    assert len(bench["records"]) == 1 and len(out["records"]) == 3
    assert out["records"][0] == bench["records"][0]
    assert list(out)[:5] == ["version", "camera", "region", "sealed_days", "train_days"]
    sealed, dev = out["records"][1:]
    assert (sealed["set"], sealed["episode"], sealed["day"], sealed["hour"]) == (
        "sealed",
        "seg-20261203-001",
        "2026-12-03",
        9,
    )
    assert (dev["set"], dev["episode"]) == ("dev", "seg-20261204-001")
    assert sealed["tags"] == dev["tags"] == ["moved", "not-train-day"]
    assert sealed["source"] == "agent-20261209" and sealed["complete"] is False
    assert (dev["file"], dev["sha256"]) == ("x.jpg", "aa")
    bare, full = sealed["units"]
    assert (bare["tier"], bare["visible"], bare["tags"]) == (None, None, []) and list(bare) == list(UNIT_KEYS)
    assert full == PLAIN
    assert validate(out) == []


def test_add_labels_never_gives_two_exposure_tags():
    labels = {"source": "s", "records": [labels_record("CAP-S01-20261204-100500", tags=["train-day", "moved"])]}
    out = add_labels(bench_with_team(), labels, SEGS)
    assert out["records"][-1]["tags"] == ["moved", "not-train-day"]
    train = {"source": "s", "records": [labels_record("CAP-S01-20261123-110000", tags=["not-train-day"])]}
    assert add_labels(bench_with_team(), train, [])["records"][-1]["tags"] == ["train-day"]


def test_add_labels_refuses_a_frame_already_in_the_benchmark():
    labels = {"source": "agent-20261209", "records": [labels_record("CAP-S01-20261123-100000")]}
    with pytest.raises(ValueError, match="CAP-S01-20261123-100000 is already in the benchmark .source team-20261209."):
        add_labels(bench_with_team(), labels, [])


def test_add_labels_replaces_only_its_own_source():
    first = {
        "source": "agent-1",
        "records": [labels_record("CAP-S01-20261204-100000"), labels_record("CAP-S01-20261204-100500")],
    }
    bench = add_labels(bench_with_team(), first, SEGS)
    again = {"source": "agent-1", "records": [labels_record("CAP-S01-20261204-100000", complete=True, units=[PLAIN])]}
    out = add_labels(bench, again, SEGS, replace=True)
    assert [r["capture_id"] for r in out["records"]] == [r["capture_id"] for r in bench["records"]]
    assert out["records"][1]["complete"] is True and out["records"][1]["units"] == [PLAIN]
    assert out["records"][2] == bench["records"][2] and bench["records"][1]["complete"] is False
    other = {"source": "agent-2", "records": [labels_record("CAP-S01-20261204-100000")]}
    with pytest.raises(ValueError, match="CAP-S01-20261204-100000 belongs to source agent-1, not agent-2"):
        add_labels(bench, other, SEGS, replace=True)
    twice = {"source": "s", "records": [labels_record("CAP-S01-20261204-101000")] * 2}
    with pytest.raises(ValueError, match="CAP-S01-20261204-101000 is listed twice in the labels file"):
        add_labels(bench, twice, SEGS)


def test_add_labels_refuses_a_labels_file_that_is_not_one():
    good = labels_record("CAP-S01-20261204-100500")
    cases = [
        ({"records": [good]}, "the labels file has no source"),
        ({"source": "", "records": [good]}, "the labels file has no source"),
        (
            {"source": "s", "records": [{k: v for k, v in good.items() if k != "complete"}]},
            "labels record 0: missing or wrong complete",
        ),
        ({"source": "s", "records": [good, {**good, "units": {}}]}, "labels record 1: missing or wrong units"),
        ({"source": "s", "records": [{**good, "capture_id": None}]}, "labels record 0: missing or wrong capture_id"),
    ]
    for labels, message in cases:
        with pytest.raises(ValueError, match=re.escape(message)):
            add_labels(bench_with_team(), labels, SEGS)
    with pytest.raises(ValueError, match="the labels file has no records"):
        add_labels(bench_with_team(), {"source": "s", "records": "x"}, SEGS)


def test_add_labels_refuses_text_where_a_list_belongs():
    good = labels_record("CAP-S01-20261204-100500")
    cases = [
        ({"source": "s", "records": {"a": 1}}, "the labels file has no records"),
        ({"source": "s", "records": [{**good, "tags": "moved"}]}, "labels record 0: missing or wrong tags"),
        ({"source": "s", "records": [{**good, "tags": ["a", 2]}]}, "labels record 0: missing or wrong tags"),
        ({"source": "s", "records": [good, {**good, "units": ["box"]}]}, "labels record 1: unit 0 is not an object"),
        (
            {"source": "s", "records": [{**good, "units": [{**BOX, "tags": "agent-box"}]}]},
            "labels record 0: unit 0: wrong tags",
        ),
    ]
    for labels, message in cases:
        bench = bench_with_team()
        before = copy.deepcopy(bench)
        with pytest.raises(ValueError, match=re.escape(message)):
            add_labels(bench, labels, SEGS)
        assert bench == before
    no_tags = {k: v for k, v in good.items() if k != "tags"}
    assert add_labels(bench_with_team(), {"source": "s", "records": [no_tags]}, SEGS)["records"][-1]["tags"] == [
        "not-train-day"
    ]


def test_add_labels_command_writes_the_file_and_prints_the_summary(tmp_path, capsys):
    code, bench = _import(tmp_path, TEAM)
    assert code == 0
    labels = tmp_path / "labels.json"
    ids = ["CAP-S01-20261204-100000", "CAP-S01-20261206-120000"]
    labels.write_text(json.dumps({"source": "agent-1", "records": [labels_record(i) for i in ids]}), encoding="utf-8")
    out = tmp_path / "bench2.json"
    base = ["add-labels", "--bench", str(bench), "--labels", str(labels), "--segments", str(tmp_path / "days")]
    capsys.readouterr()
    assert main([*base, "--out", str(out)]) == 0
    assert len(load(out)["records"]) == 6
    text = capsys.readouterr().out
    assert "added 2 frames, 2 cans (replaced 0)" in text and "set dev: " in text
    before = out.read_bytes()
    assert main(["add-labels", "--bench", str(out), *base[3:], "--out", str(out)]) == 1
    assert "is already in the benchmark" in capsys.readouterr().out and out.read_bytes() == before
    assert main(["add-labels", "--bench", str(out), *base[3:], "--out", str(out), "--replace"]) == 0
    assert "(replaced 2)" in capsys.readouterr().out


def test_add_labels_leaves_no_temporary_file(tmp_path):
    code, bench = _import(tmp_path, TEAM)
    assert code == 0
    labels = tmp_path / "labels.json"
    labels.write_text(
        json.dumps({"source": "agent-1", "records": [labels_record("CAP-S01-20261204-100000")]}), encoding="utf-8"
    )
    out = tmp_path / "sub" / "bench2.json"
    out.parent.mkdir()
    args = ["add-labels", "--bench", str(bench), "--labels", str(labels), "--segments", str(tmp_path / "days")]
    assert main([*args, "--out", str(out)]) == 0
    assert [p.name for p in out.parent.iterdir()] == ["bench2.json"]
    assert main(["add-labels", "--bench", str(out), *args[3:], "--out", str(out), "--replace"]) == 0
    assert [p.name for p in out.parent.iterdir()] == ["bench2.json"]


def test_capture_ids_reads_a_list_a_benchmark_file_and_a_readme(tmp_path):
    (tmp_path / "l.json").write_text(json.dumps(["B", "A", "B"]))
    (tmp_path / "b.json").write_text(json.dumps({"records": [{"capture_id": "A"}, {"capture_id": "C"}]}))
    (tmp_path / "r.json").write_text(json.dumps({"counts": {}, "frames": ["D", "A"]}))
    (tmp_path / "x.json").write_text(json.dumps({"boxes": {}}))
    assert capture_ids(tmp_path / "l.json") == ["B", "A"]
    assert capture_ids(tmp_path / "b.json") == ["A", "C"]
    assert capture_ids(tmp_path / "r.json") == ["D", "A"]
    with pytest.raises(ValueError, match="x.json"):
        capture_ids(tmp_path / "x.json")
