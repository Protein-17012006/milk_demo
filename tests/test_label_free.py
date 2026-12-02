import dataclasses
import json

import pytest

from training.store_view.label_free import (
    BoxRead,
    LabelFreeSettings,
    harvested_until,
    held_out_day_for,
    numbers,
    rules,
    settings_of,
)

S = LabelFreeSettings()
OK = {
    "frames": 120,
    "boxes": 900,
    "per_frame": 7.5,
    "read": 760,
    "read_share": 0.84,
    "agree": 650,
    "agree_share": 0.86,
    "far": 40,
    "far_share": 0.05,
}


def test_numbers_of_the_reads():
    reads = [
        BoxRead("live", "F1", "cheese145", "cheese145", False),
        BoxRead("live", "F1", "original145", "cheese145", False),
        BoxRead("live", "F2", "hot160", None, True),
        BoxRead("live", "F2", "cheese145", None, False),
    ]
    assert numbers(reads, 2) == {
        "frames": 2,
        "boxes": 4,
        "per_frame": 2.0,
        "read": 2,
        "read_share": 0.5,
        "agree": 1,
        "agree_share": 0.5,
        "far": 1,
        "far_share": 0.25,
    }
    assert numbers([], 0)["read_share"] is None and numbers([], 0)["per_frame"] is None


def test_agree_share_is_none_when_no_box_is_read():
    got = numbers([BoxRead("live", "F1", "hot160", None, False)], 1)
    assert got["read"] == 0 and got["agree_share"] is None and got["read_share"] == 0.0


def test_the_four_rules_and_their_lines():
    day = "2026-12-17"
    assert rules(OK, {**OK, "agree_share": 0.84}, day, S) == []  # exactly 2 points less: passes
    assert rules({**OK, "read": 62, "far_share": 0.5}, OK, day, S) == [
        "cannot measure 2026-12-17: the gallery names 62 Slide boxes of the live version (needs 100)"
    ]
    assert rules({**OK, "read_share": 0.58}, OK, day, S) == [
        "shop looks different from the gallery: it names 58% of Slide boxes on 2026-12-17 (needs 70%)"
    ]
    assert rules({**OK, "far_share": 0.14}, OK, day, S) == [
        "possible new product: 14% of Slide boxes on 2026-12-17 match no known flavour (limit 10%)"
    ]
    assert rules(OK, {**OK, "agree_share": 0.83}, day, S) == [
        "new version agrees with the gallery on 83% of Slide boxes on 2026-12-17 vs live 86% (may fall 2 points)"
    ]
    assert rules(OK, None, day, S) == []  # the live version alone, as measured before turning on


def test_a_new_version_with_no_agreement_share_counts_as_zero():
    got = rules(OK, {**OK, "agree_share": None}, "2026-12-17", S)
    assert got == [
        "new version agrees with the gallery on 0% of Slide boxes on 2026-12-17 vs live 86% (may fall 2 points)"
    ]


def test_rule_5_a_new_version_that_reads_far_fewer_boxes_fails():
    day = "2026-12-17"
    live = {**OK, "read": 900}
    assert rules(live, {**live, "read": 3}, day, S) == [
        "new version reads fewer Slide boxes: the gallery names 3 on 2026-12-17 vs live 900 (may fall 20%)"
    ]
    assert rules(live, {**live, "read": 720}, day, S) == []  # exactly at the limit: passes
    assert len(rules(live, {**live, "read": 719}, day, S)) == 1
    assert rules(live, {**live, "read": 1200}, day, S) == []  # reading more is never this rule's matter
    assert rules(live, None, day, S) == []  # the live version alone, as measured before turning on: never the line
    assert all("reads fewer" not in line for line in rules({**live, "read_share": 0.1, "far_share": 0.9}, None, day, S))
    half = LabelFreeSettings(max_read_drop=0.5)
    assert rules(live, {**live, "read": 450}, day, half) == []
    assert rules(live, {**live, "read": 449}, day, half) == [
        "new version reads fewer Slide boxes: the gallery names 449 on 2026-12-17 vs live 900 (may fall 50%)"
    ]


def test_rules_4_and_5_both_speak_rule_4_first():
    day = "2026-12-17"
    live = {**OK, "read": 900}
    assert rules(live, {**live, "read": 3, "agree_share": 0.5}, day, S) == [
        "new version agrees with the gallery on 50% of Slide boxes on 2026-12-17 vs live 86% (may fall 2 points)",
        "new version reads fewer Slide boxes: the gallery names 3 on 2026-12-17 vs live 900 (may fall 20%)",
    ]


def test_rule_5_is_not_reached_when_the_live_version_cannot_be_measured():
    assert rules({**OK, "read": 62}, {**OK, "read": 0}, "2026-12-17", S) == [
        "cannot measure 2026-12-17: the gallery names 62 Slide boxes of the live version (needs 100)"
    ]


def test_the_module_names_five_rules():
    import training.store_view.label_free as module

    assert "five rules" in module.__doc__ and "four rules" not in module.__doc__
    assert "rules 4 and 5" in rules.__doc__


def test_settings_default_to_the_specs_starting_thresholds():
    assert settings_of({}) == LabelFreeSettings(False, 120, 100, 0.70, 0.10, 0.02, 0.20)
    assert settings_of({}).max_read_drop == 0.20
    assert settings_of({"label_free": {"enabled": True, "max_far_share": 0.12}}).max_far_share == 0.12
    with pytest.raises(ValueError):
        settings_of({"label_free": {"max_far": 0.12}})


@pytest.mark.parametrize(
    ("block", "key"),
    [
        ({"enabled": "false"}, "label_free.enabled"),  # a text is never read as a switch
        ({"enabled": "true"}, "label_free.enabled"),
        ({"enabled": 1}, "label_free.enabled"),
        ({"enabled": None}, "label_free.enabled"),
        ({"frames": 0}, "label_free.frames"),
        ({"frames": "120"}, "label_free.frames"),
        ({"frames": 120.0}, "label_free.frames"),
        ({"frames": True}, "label_free.frames"),
        ({"min_read_boxes": -1}, "label_free.min_read_boxes"),
        ({"min_read_boxes": False}, "label_free.min_read_boxes"),
        ({"min_read_boxes": 2.5}, "label_free.min_read_boxes"),
        ({"min_read_share": 1.5}, "label_free.min_read_share"),
        ({"min_read_share": "0.7"}, "label_free.min_read_share"),
        ({"max_far_share": -0.1}, "label_free.max_far_share"),
        ({"max_far_share": None}, "label_free.max_far_share"),
        ({"max_agree_drop": True}, "label_free.max_agree_drop"),
        ({"max_read_drop": float("nan")}, "label_free.max_read_drop"),
        ({"max_read_drop": 20}, "label_free.max_read_drop"),
        ({"max_far": 0.12}, "max_far"),
    ],
)
def test_a_label_free_setting_that_does_not_read_exactly_is_refused_by_its_name(block, key):
    with pytest.raises(ValueError, match=key.replace(".", r"\.")):
        settings_of({"label_free": block})


@pytest.mark.parametrize("block", [[1], "on", 5, True, False, []])
def test_a_label_free_block_that_is_not_an_object_is_refused(block):
    with pytest.raises(ValueError, match="label_free"):
        settings_of({"label_free": block})


def test_the_edges_of_each_label_free_setting_are_accepted():
    edges = {"frames": 1, "min_read_boxes": 0, "min_read_share": 1, "max_far_share": 0, "max_read_drop": 1.0}
    got = settings_of({"label_free": {"enabled": True, "max_agree_drop": 0.0, **edges}})
    assert got == LabelFreeSettings(True, 1, 0, 1, 0, 0.0, 1.0)
    assert settings_of({"label_free": None}) == LabelFreeSettings()  # a block written as null: the defaults
    kinds = {f.name: f.type for f in dataclasses.fields(LabelFreeSettings)}
    assert set(kinds.values()) <= {"bool", "int", "float"}  # every field is of a kind settings_of checks
    for name, kind in kinds.items():  # and the defaults pass their own check
        assert settings_of({"label_free": {name: getattr(LabelFreeSettings(), name)}}) == LabelFreeSettings(), kind


def test_the_label_free_day_is_the_newest_drawn_before_stage_2_began():
    entries = [
        {"day": "2026-12-03", "drawn_at": "2026-12-01T22:01:00+07:00"},
        {"day": "2026-12-17", "drawn_at": "2026-12-15T22:01:00+07:00"},
        {"day": "2026-12-31", "drawn_at": "2026-12-29T22:01:00+07:00"},  # the next cycle's, drawn after
    ]
    assert held_out_day_for(entries, "2026-12-29T22:00:00+07:00") == "2026-12-17"
    assert held_out_day_for(entries, "2026-12-01T22:00:00+07:00") is None
    assert held_out_day_for(entries, None) is None


def _write_manifest(folder, rows, tail=""):
    lines = [json.dumps(r) if isinstance(r, dict) else r for r in rows]
    (folder / "manifest.jsonl").write_text("\n".join(lines) + "\n" + tail, encoding="utf-8")


def test_harvested_until_reads_the_last_manifest_row(tmp_path):
    assert harvested_until(tmp_path) is None  # no manifest
    _write_manifest(
        tmp_path,
        [
            {"capture_timestamp": "2026-12-12T09:00:00+07:00"},
            {"capture_timestamp": "2026-12-12T23:30:00+00:00"},  # 06:30 on the 13th in ICT
        ],
        tail="\n\n",
    )
    assert harvested_until(tmp_path) == "2026-12-13"  # the day is the ICT date, blank trailing lines skipped
    (tmp_path / "manifest.jsonl").write_text("", encoding="utf-8")
    assert harvested_until(tmp_path) is None  # an empty manifest


def test_harvested_until_with_a_manifest_over_64_kb_whose_first_seen_line_is_cut(tmp_path):
    filler = {"capture_timestamp": "2026-11-01T10:00:00+07:00", "pad": "x" * 500}
    rows = [dict(filler) for _ in range(300)]  # about 160 KB
    rows.append({"capture_timestamp": "2026-12-02T01:00:00+07:00"})
    _write_manifest(tmp_path, rows)
    assert (tmp_path / "manifest.jsonl").stat().st_size > 2 * 65536
    assert harvested_until(tmp_path) == "2026-12-02"
    # the last row alone is shorter than the window; the cut line in front of it must not break the read
    rows = [{"capture_timestamp": "2026-12-05T10:00:00+07:00", "pad": "y" * 70000}, rows[-1]]
    _write_manifest(tmp_path, rows)
    assert harvested_until(tmp_path) == "2026-12-02"
