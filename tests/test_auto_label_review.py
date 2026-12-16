"""Review frames on the Model page for the cans the auto-labeller left to people, and their decisions back
(training/store_view/auto_label_review.py)."""

import json
from datetime import datetime, timedelta
from pathlib import Path

import boto3
import cv2
import numpy as np
import pytest
from botocore.exceptions import ClientError
from moto import mock_aws

from training.store_view import auto_label_run
from training.store_view.auto_label import Decision, Track
from training.store_view.auto_label_files import _track_json
from training.store_view.auto_label_review import (
    REVIEW_CAP,
    audit_id,
    cap_queue,
    far_counts,
    group_inputs,
    main,
    pick_frame,
    placed,
    push,
    review_boxes,
    review_file,
    review_item,
)
from training.store_view.clean_labels import LabelRow, save_rows
from training.store_view.proposers import Proposal

FRAMES = ["F1", "F2", "F3"]
REGION = "ap-southeast-1"
SLIDE = frozenset({"original145", "sourcream150", "cheese145", "hot160"})  # the Slide group: classes and look-alikes


def slide_config(tmp_path):
    (tmp_path / "c.json").write_text(
        json.dumps({"camera": "CAM-S01-A", "groups": {"slide": {"classes": sorted(SLIDE)}}})
    )
    return tmp_path / "c.json"


def track(tid, box, frames, sku=None):
    t = Track(tid, box)
    for f in frames:
        t.seen[f] = {"A": Proposal("A", box, 0.9, sku)} if sku else {"B": Proposal("B", box, 0.8, None)}
    return t


def proposal():
    tracks = [
        track("s-t0", (10.0, 10.0, 20.0, 40.0), FRAMES, "cheese145"),
        track("s-t1", (40.0, 10.0, 20.0, 40.0), ["F2", "F3"]),
        track("s-t2", (70.0, 10.0, 20.0, 40.0), FRAMES),
    ]
    return {"segment": "s", "keyframe": "F1", "split": "train", "frames": FRAMES, "tracks": tracks}


DECISIONS = {
    "s-t0": Decision("accept", "cheese145", "agree"),
    "s-t1": Decision("review", None, "no_A_flavour"),
    "s-t2": Decision("review", None, "waits:r-t9"),
}


def test_audit_id_names_the_camera_and_segment():
    assert audit_id("CAM-S01-A", "seg-0090") == "REV-CAM-S01-A-seg-0090"


def test_pick_frame_prefers_the_frame_showing_the_most_cans_to_review():
    assert pick_frame(proposal(), ["s-t1"]) == "F2"


def test_pick_frame_takes_the_frame_nearest_the_middle_on_a_tie():
    assert pick_frame(proposal(), ["s-t0"]) == "F2"


def test_review_boxes_show_accepted_cans_with_their_flavour_and_review_cans_without():
    boxes, verdicts = review_boxes(proposal(), DECISIONS, ["s-t1"], "F2")
    assert boxes == [
        {"box_id": 1, "track_id": "s-t0", "sku_id": "cheese145", "conf": 1.0, "box": [10, 10, 20, 40]},
        {"box_id": 2, "track_id": "s-t1", "sku_id": None, "conf": 0.0, "box": [40, 10, 20, 40], "needs_flavour": True},
    ]
    assert verdicts == [{"box_id": 1, "verdict": "correct"}]


def test_a_question_box_offers_the_groups_flavours():
    """R65 (the review's Minor 7): the backend gives a "?" box the look-alikes of the names it was drawn with, and a
    review box has none, so without its own list the labeller would show no quick picks."""
    picks = ["cheese145", "hot160", "original145", "sourcream150"]
    boxes, _ = review_boxes(proposal(), DECISIONS, ["s-t1"], "F2", picks)
    asked = next(b for b in boxes if b.get("needs_flavour"))
    assert asked["look_alikes"] == picks
    assert "look_alikes" not in next(b for b in boxes if not b.get("needs_flavour"))  # the backend names those


def test_review_boxes_carry_the_looks_they_are_given():
    looks = {"s-t0": "A" * 192, "s-t1": "B" * 192}  # s-t2 is not a box here; a track without a look gets no key
    boxes, _ = review_boxes(proposal(), DECISIONS, ["s-t1"], "F2", looks=looks)
    assert [b["look"] for b in boxes] == ["A" * 192, "B" * 192]  # the accepted box and the "?" box
    plain, _ = review_boxes(proposal(), DECISIONS, ["s-t1"], "F2")
    assert all("look" not in b for b in plain)
    partial, _ = review_boxes(proposal(), DECISIONS, ["s-t1"], "F2", looks={"s-t1": "B" * 192})
    assert "look" not in partial[0] and partial[1]["look"] == "B" * 192


@mock_aws
def test_push_puts_the_looks_of_the_review_frames_boxes_on_them(tmp_path):
    s3 = boto3.client("s3", region_name=REGION)
    ddb = boto3.resource("dynamodb", region_name=REGION)
    table = audits_table(ddb)
    frames = hub_frames(tmp_path, s3, FRAMES)
    picture = np.zeros((60, 100, 3), np.uint8)
    picture[10:50, 10:30] = (0, 0, 255)  # the accepted can is red
    cv2.imwrite(str(frames / "2026-11-24" / "F2.jpg"), picture)
    props = tmp_path / "props"
    write_proposal(props, proposal(), DECISIONS)
    (props / "queue.json").write_text(json.dumps({"s": ["s-t1"]}))
    run_push(tmp_path, frames, props, s3, ddb)
    item = table.get_item(Key={"store_id": "DEMO-S01", "audit_id": "REV-CAM-S01-A-s"})["Item"]
    boxes = json.loads(item["ai_boxes_json"])
    assert [b["track_id"] for b in boxes] == ["s-t0", "s-t1"]
    assert all(len(b["look"]) == 192 for b in boxes) and boxes[0]["look"] != boxes[1]["look"]


def test_a_can_not_seen_in_the_chosen_frame_gets_no_box():
    boxes, _ = review_boxes(proposal(), DECISIONS, ["s-t1"], "F1")
    assert [b["track_id"] for b in boxes] == ["s-t0"]


def test_review_item_is_a_pending_review_audit_of_that_segment():
    row = {"capture_id": "F2", "capture_timestamp": "2026-11-24T10:00:00+07:00"}
    item = review_item(proposal(), DECISIONS, ["s-t1"], "CAM-S01-A", row, "audits/frames/x.jpg", "auto-label v")
    assert item["audit_id"] == "REV-CAM-S01-A-s" and item["store_id"] == "DEMO-S01"
    assert item["purpose"] == "review" and item["status"] == "pending" and item["segment_id"] == "s"
    assert item["capture_id"] == "F2" and item["image_key"] == "audits/frames/x.jpg"
    assert [b["track_id"] for b in json.loads(item["ai_boxes_json"])] == ["s-t0", "s-t1"]
    assert json.loads(item["verdicts_json"]) == [{"box_id": 1, "verdict": "correct"}]
    assert item["missed_json"] == "[]"


def done(aid, verdicts, missed=(), status="done", by="ann@x"):
    boxes = [
        {"box_id": 1, "track_id": "s-t0", "sku_id": "cheese145", "conf": 1.0, "box": [10, 10, 20, 40]},
        {"box_id": 2, "track_id": "s-t1", "sku_id": None, "conf": 0.0, "box": [40, 10, 20, 40], "needs_flavour": True},
        {"box_id": 3, "track_id": "s-t3", "sku_id": None, "conf": 0.0, "box": [70, 10, 20, 40], "needs_flavour": True},
    ]
    return {
        "audit_id": aid,
        "segment_id": aid.removeprefix("REV-CAM-S01-A-"),
        "status": status,
        "labeled_by": by,
        "ai_boxes_json": json.dumps(boxes),
        "verdicts_json": json.dumps(verdicts),
        "missed_json": json.dumps(list(missed)),
    }


def test_review_file_turns_verdicts_into_track_decisions():
    audits = [
        done(
            "REV-CAM-S01-A-s",
            [
                {"box_id": 1, "verdict": "correct", "blind": True},
                {"box_id": 2, "verdict": "wrong_sku", "true_sku_id": "hot160", "blind": True},
                {"box_id": 3, "verdict": "out_of_scope"},
            ],
            [{"sku_id": "hot160", "x": 5, "y": 6}],
        )
    ]
    assert review_file(audits, SLIDE, SLIDE) == {
        "s": {
            "tracks": {
                "s-t0": {"verdict": "sku", "sku": "cheese145"},
                "s-t1": {"verdict": "sku", "sku": "hot160"},
                "s-t3": {"verdict": "out_of_scope"},
            },
            "missed": [[5, 6]],
            "audit_id": "REV-CAM-S01-A-s",
            "labeled_by": "ann@x",
        }
    }


def test_review_file_skips_pending_and_non_review_audits():
    audits = [
        done("REV-CAM-S01-A-s", [{"box_id": 2, "verdict": "not_product"}], status="pending"),
        {**done("TRN-CAM-S01-A-20261124-10", [{"box_id": 1, "verdict": "correct"}]), "segment_id": "x"},
    ]
    assert review_file(audits, SLIDE, SLIDE) == {}


def test_review_file_keeps_a_segment_no_longer_in_the_queue():
    # it reads only the audits: a segment the queue would now resolve still gives the decision a person made
    got = review_file([done("REV-CAM-S01-A-old", [{"box_id": 2, "verdict": "not_product"}])], SLIDE, SLIDE)
    assert got == {
        "old": {
            "tracks": {"s-t1": {"verdict": "not_product"}},
            "missed": [],
            "audit_id": "REV-CAM-S01-A-old",
            "labeled_by": "ann@x",
        }
    }


def test_review_file_carries_who_labelled_each_review_frame():
    audits = [
        done("REV-CAM-S01-A-seg-20261130-002", [{"box_id": 2, "verdict": "not_product"}], by="binh@y"),
        done("REV-CAM-S01-A-seg-20261130-005", [{"box_id": 2, "verdict": "out_of_scope"}], by="ann@x"),
    ]
    assert {seg: (e["audit_id"], e["labeled_by"]) for seg, e in review_file(audits, SLIDE, SLIDE).items()} == {
        "seg-20261130-002": ("REV-CAM-S01-A-seg-20261130-002", "binh@y"),
        "seg-20261130-005": ("REV-CAM-S01-A-seg-20261130-005", "ann@x"),
    }


def test_a_review_answer_naming_another_groups_product_is_out_of_scope():
    # a "?" box offers every product: a TH pack named on a Slide can is masked, never a flavour nor a precedent
    th = {"box_id": 2, "verdict": "wrong_sku", "true_sku_id": "TMP-MLK-TH-00", "blind": True}
    slide = {"box_id": 3, "verdict": "wrong_sku", "true_sku_id": "hot160", "blind": True}
    tracks = review_file([done("REV-CAM-S01-A-s", [th, slide])], SLIDE, SLIDE)["s"]["tracks"]
    assert tracks == {"s-t1": {"verdict": "out_of_scope"}, "s-t3": {"verdict": "sku", "sku": "hot160"}}


def test_a_prefilled_right_with_the_name_shown_is_no_answer():
    # push pre-fills Right on the cans already accepted: given while the name was shown, it only marks a can (table
    # 5.4), so the machine's decision stays and nothing is reused from it; a blind Right names the flavour
    prefilled = review_file([done("REV-CAM-S01-A-s", [{"box_id": 1, "verdict": "correct"}])], SLIDE, SLIDE)
    assert prefilled["s"]["tracks"] == {}
    blind = review_file([done("REV-CAM-S01-A-s", [{"box_id": 1, "verdict": "correct", "blind": True}])], SLIDE, SLIDE)
    assert blind["s"]["tracks"] == {"s-t0": {"verdict": "sku", "sku": "cheese145"}}


def test_group_inputs_read_the_rows_and_the_review_file_for_the_group(tmp_path):
    # the one place queue, labels, gate1 and push read people's files: another product's flavour is left out of the
    # rows and is out of scope in a review file, whoever wrote it
    ts = "2026-11-30T10:00:00+07:00"
    save_rows(
        tmp_path / "rows.json",
        [
            LabelRow("TRN-1", "C1", ts, "ann@x", ts, (1, 2, 3, 4), "flavour", "TMP-MLK-TH-00"),
            LabelRow("TRN-1", "C1", ts, "ann@x", ts, (5, 6, 7, 8), "flavour", "hot160"),
            LabelRow("TRN-1", "C1", ts, "ann@x", ts, (9, 9, 9, 9), "background", None),
        ],
    )
    answers = {"s-t0": {"verdict": "sku", "sku": "TMP-MLK-TH-00"}, "s-t1": {"verdict": "sku", "sku": "cheese145"}}
    (tmp_path / "review.json").write_text(json.dumps({"s": {"tracks": answers, "missed": [[1, 2]]}}))
    classes, rows, review = group_inputs(
        slide_config(tmp_path), "slide", tmp_path / "rows.json", tmp_path / "review.json"
    )
    assert classes == SLIDE
    assert [(r.kind, r.sku) for r in rows] == [("flavour", "hot160"), ("background", None)]
    assert review == {
        "s": {
            "tracks": {"s-t0": {"verdict": "out_of_scope"}, "s-t1": {"verdict": "sku", "sku": "cheese145"}},
            "missed": [[1, 2]],
        }
    }
    assert group_inputs(slide_config(tmp_path), "slide", None, None)[1:] == ([], {})
    with pytest.raises(ValueError, match="no classes"):
        group_inputs(slide_config(tmp_path), "th", None, None)


def test_cap_keeps_the_segments_with_the_most_cans():
    # segment n has n % 4 + 1 cans: 4 cans for 3, 7, 11, 15, 19, 23; 3 for 2, 6, ...; 2 for 1, 5, ...; 1 for 4, 8, ...
    new = {f"seg-20261130-{n:03d}": [f"seg-20261130-{n:03d}-t{i}" for i in range(n % 4 + 1)] for n in range(1, 26)}
    kept = cap_queue(new, 20, skip={"seg-20261130-003", "seg-20261130-007"})
    # 4 + 6 + 7 segments with 4, 3 and 2 cans, then the first three by id of the six with one can (4, 8, 12)
    expected = [1, 2, 4, 5, 6, 8, 9, 10, 11, 12, 13, 14, 15, 17, 18, 19, 21, 22, 23, 25]
    assert sorted(kept) == [f"seg-20261130-{n:03d}" for n in expected]
    assert all(kept[s] == new[s] for s in kept)
    assert "seg-20261130-003" not in cap_queue(new, 100, skip={"seg-20261130-003"})


def test_segments_with_far_cans_are_asked_first():
    new = {"seg-a": ["t1", "t2", "t3", "t4"], "seg-b": ["t1"], "seg-c": ["t1", "t2"]}
    assert set(cap_queue(new, 2, far={"seg-b": 1, "seg-c": 2})) == {"seg-c", "seg-b"}
    assert set(cap_queue(new, 2)) == {"seg-a", "seg-c"}  # without far cans: as before


def test_more_far_cans_come_before_fewer_and_ties_fall_back_to_the_undecided_count():
    new = {"seg-a": ["t1"], "seg-b": ["t1", "t2", "t3"], "seg-c": ["t1", "t2"]}
    assert set(cap_queue(new, 1, far={"seg-a": 2, "seg-b": 1})) == {"seg-a"}
    assert set(cap_queue(new, 2, far={"seg-a": 1, "seg-c": 1})) == {"seg-c", "seg-a"}  # tie on far: more cans first


def test_far_counts_come_from_the_machines_own_decisions():
    p = {
        "segment": "seg-1",
        "decisions": {"seg-1-t0": Decision("review", None, "far"), "seg-1-t1": Decision("review", None, "disagree")},
    }
    assert far_counts([p], {"seg-1": ["seg-1-t0", "seg-1-t1"]}) == {"seg-1": 1}


def test_far_counts_leave_out_segments_not_in_the_queue_and_segments_without_far_cans():
    far = {"segment": "seg-1", "decisions": {"seg-1-t0": Decision("review", None, "far")}}
    near = {"segment": "seg-2", "decisions": {"seg-2-t0": Decision("review", None, "disagree")}}
    gone = {"segment": "seg-3", "decisions": {"seg-3-t0": Decision("review", None, "far")}}
    new = {"seg-1": ["seg-1-t0"], "seg-2": ["seg-2-t0"]}
    assert far_counts([far, near, gone], new) == {"seg-1": 1}


def test_camera_config_asks_for_five_review_frames():
    root = Path(__file__).resolve().parents[1]
    cfg = json.loads((root / "training/store_view/cameras/CAM-S01-A.json").read_text(encoding="utf-8"))
    assert cfg["training"]["review_cap"] == 5 and REVIEW_CAP == 5


def test_export_reads_an_audits_file_and_never_dynamodb(tmp_path, monkeypatch):
    def no_aws(*args, **kwargs):
        raise AssertionError("export --audits-file must not reach AWS")

    monkeypatch.setattr(boto3, "resource", no_aws)
    monkeypatch.setattr(boto3, "client", no_aws)
    audits = [
        done("REV-CAM-S01-A-s", [{"box_id": 2, "verdict": "not_product"}], by="binh@y"),
        {**done("TRN-CAM-S01-A-20261124-10", [{"box_id": 1, "verdict": "correct"}]), "segment_id": "x"},
    ]
    (tmp_path / "audits.json").write_text(json.dumps(audits))
    args = ["--audits-file", str(tmp_path / "audits.json"), "--config", str(slide_config(tmp_path))]
    main(["export", *args, "--out", str(tmp_path / "review.json")])
    assert json.loads((tmp_path / "review.json").read_text()) == {
        "s": {
            "tracks": {"s-t1": {"verdict": "not_product"}},
            "missed": [],
            "audit_id": "REV-CAM-S01-A-s",
            "labeled_by": "binh@y",
        }
    }


def audits_table(ddb):
    return ddb.create_table(
        TableName="audits",
        KeySchema=[{"AttributeName": "store_id", "KeyType": "HASH"}, {"AttributeName": "audit_id", "KeyType": "RANGE"}],
        AttributeDefinitions=[
            {"AttributeName": "store_id", "AttributeType": "S"},
            {"AttributeName": "audit_id", "AttributeType": "S"},
        ],
        BillingMode="PAY_PER_REQUEST",
    )


def hub_frames(tmp_path, s3, frame_ids):
    """The hub and analytics buckets, and the camera folder: each frame on disk, in hub-data and in the manifest."""
    for bucket in ("hub-data", "analytics"):
        s3.create_bucket(Bucket=bucket, CreateBucketConfiguration={"LocationConstraint": REGION})
    frames = tmp_path / "frames"
    (frames / "2026-11-24").mkdir(parents=True)
    rows = []
    for cid in frame_ids:
        cv2.imwrite(str(frames / "2026-11-24" / f"{cid}.jpg"), np.zeros((8, 8, 3), np.uint8))
        key = f"frames/CAM-S01-A/2026-11-24/{cid}.jpg"
        s3.put_object(Bucket="hub-data", Key=key, Body=b"jpg")
        stamp = "2026-11-24T10:00:00+07:00"
        path = f"2026-11-24/{cid}.jpg"  # where harvest kept it
        rows.append(
            {"capture_id": cid, "capture_timestamp": stamp, "bucket": "hub-data", "image_key": key, "path": path}
        )
    (frames / "manifest.jsonl").write_text("".join(json.dumps({**r, "audit_ids": []}) + "\n" for r in rows))
    (tmp_path / "truth.json").write_text("{}")
    (tmp_path / "segments.json").write_text("[]")
    return frames


def write_proposal(folder, p, decisions):
    folder.mkdir(exist_ok=True)
    body = {
        **{k: p[k] for k in ("segment", "keyframe", "split", "frames")},
        "tracks": [_track_json(t) for t in p["tracks"]],
        "decisions": {k: [d.status, d.sku, d.reason] for k, d in decisions.items()},
    }
    (folder / f"seg-{p['segment']}.json").write_text(json.dumps(body))  # load_proposals reads seg-*.json


def run_push(tmp_path, frames, props, s3, ddb, review=None):
    truth, segments = tmp_path / "truth.json", tmp_path / "segments.json"
    queued, group = props / "queue.json", (slide_config(tmp_path), "slide")
    rest = ("CAM-S01-A", "analytics", "audits", "auto-label test", s3, ddb)
    return push(props, queued, frames, truth, segments, None, review, *group, *rest)


@mock_aws
def test_push_writes_one_pending_review_audit_per_queued_segment_and_never_twice(tmp_path):
    s3 = boto3.client("s3", region_name=REGION)
    ddb = boto3.resource("dynamodb", region_name=REGION)
    table = audits_table(ddb)
    frames = hub_frames(tmp_path, s3, FRAMES)
    props = tmp_path / "props"
    write_proposal(props, proposal(), DECISIONS)
    (props / "queue.json").write_text(json.dumps({"s": ["s-t1"]}))

    def run():
        return run_push(tmp_path, frames, props, s3, ddb)

    assert run() == {"created": ["REV-CAM-S01-A-s"], "audits": ["REV-CAM-S01-A-s"], "skipped": []}
    item = table.get_item(Key={"store_id": "DEMO-S01", "audit_id": "REV-CAM-S01-A-s"})["Item"]
    assert item["status"] == "pending" and item["capture_id"] == "F2"
    asked = [b for b in json.loads(item["ai_boxes_json"]) if b.get("needs_flavour")]
    assert [b["look_alikes"] for b in asked] == [sorted(SLIDE)]  # the config's classes, in its order
    s3.head_object(Bucket="analytics", Key=item["image_key"])
    assert run() == {"created": [], "audits": ["REV-CAM-S01-A-s"], "skipped": []}
    table.update_item(
        Key={"store_id": "DEMO-S01", "audit_id": "REV-CAM-S01-A-s"},
        UpdateExpression="SET #s = :d",
        ExpressionAttributeNames={"#s": "status"},
        ExpressionAttributeValues={":d": "done"},
    )
    assert run() == {"created": [], "audits": ["REV-CAM-S01-A-s"], "skipped": []}
    assert table.get_item(Key={"store_id": "DEMO-S01", "audit_id": "REV-CAM-S01-A-s"})["Item"]["status"] == "done"


@mock_aws
def test_push_reuses_the_review_file_like_the_queue_command(tmp_path):
    # a's can was answered on its review frame (cheese145); b, later that day, shows the same can again and a new one.
    # The queue reuses the answer, so only the new can is asked; the review frame still shows the reused can, named.
    s3 = boto3.client("s3", region_name=REGION)
    ddb = boto3.resource("dynamodb", region_name=REGION)
    table = audits_table(ddb)
    fa, fb = "CAP-S01-20261124-100000-1", [f"CAP-S01-20261124-11{m}000-1" for m in range(3)]
    frames = hub_frames(tmp_path, s3, [fa, *fb])
    same, other = np.eye(144)[0], np.eye(144)[1]
    a_can = track("a-t0", (10.0, 10.0, 20.0, 40.0), [fa])
    b_same, b_new = track("b-t0", (10.0, 10.0, 20.0, 40.0), fb), track("b-t1", (40.0, 10.0, 20.0, 40.0), fb)
    a_can.colour = b_same.colour = same
    b_new.colour = other
    review = Decision("review", None, "no_A_flavour")
    props = tmp_path / "props"
    a = {"segment": "a", "keyframe": fa, "split": "train", "frames": [fa], "tracks": [a_can]}
    write_proposal(props, a, {"a-t0": review})
    b = {"segment": "b", "keyframe": fb[0], "split": "train", "frames": fb, "tracks": [b_same, b_new]}
    write_proposal(props, b, {"b-t0": review, "b-t1": review})
    answered = {"tracks": {"a-t0": {"verdict": "sku", "sku": "cheese145"}}, "missed": []}
    (tmp_path / "review.json").write_text(json.dumps({"a": {**answered, "audit_id": "REV-CAM-S01-A-a"}}))
    args = ["--proposals", str(props), "--truth", str(tmp_path / "truth.json"), "--frames", str(frames)]
    args += ["--segments", str(tmp_path / "segments.json"), "--config", str(slide_config(tmp_path))]
    auto_label_run.main(["queue", *args, "--review", str(tmp_path / "review.json")])
    assert json.loads((props / "queue.json").read_text()) == {"b": ["b-t1"]}
    assert run_push(tmp_path, frames, props, s3, ddb, tmp_path / "review.json")["created"] == ["REV-CAM-S01-A-b"]
    item = table.get_item(Key={"store_id": "DEMO-S01", "audit_id": "REV-CAM-S01-A-b"})["Item"]
    shown = [(b["track_id"], b["sku_id"]) for b in json.loads(item["ai_boxes_json"])]
    assert shown == [("b-t0", "cheese145"), ("b-t1", None)]


@mock_aws
def test_push_command_writes_the_audits_it_created(tmp_path, monkeypatch):
    monkeypatch.delenv("AWS_PROFILE", raising=False)
    s3 = boto3.client("s3", region_name=REGION)
    audits_table(boto3.resource("dynamodb", region_name=REGION))
    frames = hub_frames(tmp_path, s3, FRAMES)
    props = tmp_path / "props"
    write_proposal(props, proposal(), DECISIONS)
    (props / "queue.json").write_text(json.dumps({"s": ["s-t1"]}))
    args = ["--proposals", str(props), "--frames", str(frames), "--truth", str(tmp_path / "truth.json")]
    args += ["--segments", str(tmp_path / "segments.json"), "--camera", "CAM-S01-A", "--analytics-bucket", "analytics"]
    args += ["--table", "audits", "--model-version", "auto-label test", "--out-json", str(tmp_path / "pushed.json")]
    args += ["--config", str(slide_config(tmp_path))]
    main(["push", *args])
    pushed = json.loads((tmp_path / "pushed.json").read_text())
    assert pushed["created"] == ["REV-CAM-S01-A-s"] and pushed["audits"] == ["REV-CAM-S01-A-s"]
    assert datetime.fromisoformat(pushed["at"]).utcoffset() == timedelta(hours=7)
    main(["push", *args])  # a second push of the same queue (a restarted step): nothing new, the same review frames
    again = json.loads((tmp_path / "pushed.json").read_text())
    assert again["created"] == [] and again["audits"] == ["REV-CAM-S01-A-s"]
    assert again["skipped"] == []


def expire_hub_frames(s3, frame_ids):
    """30 days on: the hub's lifecycle rule removed the frames (harvest still has its copies)."""
    for cid in frame_ids:
        s3.delete_object(Bucket="hub-data", Key=f"frames/CAM-S01-A/2026-11-24/{cid}.jpg")


@mock_aws
def test_push_uploads_the_harvested_copy_once_the_hub_frame_expired(tmp_path):
    """R55: the queue covers every train segment since 22/11 and the hub keeps frames 30 days; the review frame then
    comes from the harvested copy, the same bytes."""
    s3 = boto3.client("s3", region_name=REGION)
    ddb = boto3.resource("dynamodb", region_name=REGION)
    table = audits_table(ddb)
    frames = hub_frames(tmp_path, s3, FRAMES)
    props = tmp_path / "props"
    write_proposal(props, proposal(), DECISIONS)
    (props / "queue.json").write_text(json.dumps({"s": ["s-t1"]}))
    expire_hub_frames(s3, FRAMES)
    assert run_push(tmp_path, frames, props, s3, ddb) == {
        "created": ["REV-CAM-S01-A-s"],
        "audits": ["REV-CAM-S01-A-s"],
        "skipped": [],
    }
    item = table.get_item(Key={"store_id": "DEMO-S01", "audit_id": "REV-CAM-S01-A-s"})["Item"]
    stored = s3.get_object(Bucket="analytics", Key=item["image_key"])
    assert stored["Body"].read() == (frames / "2026-11-24" / "F2.jpg").read_bytes()
    assert stored["ContentType"] == "image/jpeg"


@mock_aws
def test_push_skips_a_segment_whose_frame_is_nowhere(tmp_path):
    """Neither the hub nor the harvest has the frame: the segment gets no review frame (its cans stay undecided, so
    the labels mask them) and pushed.json names it; the run goes on."""
    s3 = boto3.client("s3", region_name=REGION)
    ddb = boto3.resource("dynamodb", region_name=REGION)
    table = audits_table(ddb)
    frames = hub_frames(tmp_path, s3, FRAMES)
    props = tmp_path / "props"
    write_proposal(props, proposal(), DECISIONS)
    (props / "queue.json").write_text(json.dumps({"s": ["s-t1"]}))
    expire_hub_frames(s3, FRAMES)
    for cid in FRAMES:
        (frames / "2026-11-24" / f"{cid}.jpg").unlink()
    assert run_push(tmp_path, frames, props, s3, ddb) == {"created": [], "audits": [], "skipped": ["s"]}
    assert "Item" not in table.get_item(Key={"store_id": "DEMO-S01", "audit_id": "REV-CAM-S01-A-s"})


def s3_answering(s3, copy=None, put=None):
    """The moto client, but copy_object or put_object answers with the given error code instead."""

    class Answering:
        def copy_object(self, **kwargs):
            if copy:
                raise ClientError({"Error": {"Code": copy, "Message": "no"}}, "CopyObject")
            return s3.copy_object(**kwargs)

        def put_object(self, **kwargs):
            if put:
                raise ClientError({"Error": {"Code": put, "Message": "no"}}, "PutObject")
            return s3.put_object(**kwargs)

        def __getattr__(self, name):
            return getattr(s3, name)

    return Answering()


@mock_aws
def test_push_raises_any_other_copy_error(tmp_path):
    s3 = boto3.client("s3", region_name=REGION)
    ddb = boto3.resource("dynamodb", region_name=REGION)
    audits_table(ddb)
    frames = hub_frames(tmp_path, s3, FRAMES)
    props = tmp_path / "props"
    write_proposal(props, proposal(), DECISIONS)
    (props / "queue.json").write_text(json.dumps({"s": ["s-t1"]}))
    with pytest.raises(ClientError):
        run_push(tmp_path, frames, props, s3_answering(s3, copy="InternalError"), ddb)


@pytest.mark.parametrize("refused", ["AccessDenied", "403"])
@mock_aws
def test_push_uploads_the_harvested_copy_when_the_hub_copy_is_refused(tmp_path, refused):
    """R68: without s3:ListBucket on the hub bucket, S3 answers a copy of a missing key with 403, not 404."""
    s3 = boto3.client("s3", region_name=REGION)
    ddb = boto3.resource("dynamodb", region_name=REGION)
    table = audits_table(ddb)
    frames = hub_frames(tmp_path, s3, FRAMES)
    props = tmp_path / "props"
    write_proposal(props, proposal(), DECISIONS)
    (props / "queue.json").write_text(json.dumps({"s": ["s-t1"]}))
    pushed = run_push(tmp_path, frames, props, s3_answering(s3, copy=refused), ddb)
    assert pushed == {"created": ["REV-CAM-S01-A-s"], "audits": ["REV-CAM-S01-A-s"], "skipped": []}
    item = table.get_item(Key={"store_id": "DEMO-S01", "audit_id": "REV-CAM-S01-A-s"})["Item"]
    stored = s3.get_object(Bucket="analytics", Key=item["image_key"])
    assert stored["Body"].read() == (frames / "2026-11-24" / "F2.jpg").read_bytes()
    assert stored["ContentType"] == "image/jpeg"


@mock_aws
def test_push_raises_when_the_upload_of_the_harvested_copy_is_refused_too(tmp_path):
    s3 = boto3.client("s3", region_name=REGION)
    ddb = boto3.resource("dynamodb", region_name=REGION)
    table = audits_table(ddb)
    frames = hub_frames(tmp_path, s3, FRAMES)
    props = tmp_path / "props"
    write_proposal(props, proposal(), DECISIONS)
    (props / "queue.json").write_text(json.dumps({"s": ["s-t1"]}))
    with pytest.raises(ClientError) as refused:
        run_push(tmp_path, frames, props, s3_answering(s3, copy="AccessDenied", put="AccessDenied"), ddb)
    assert refused.value.operation_name == "PutObject"
    assert "Item" not in table.get_item(Key={"store_id": "DEMO-S01", "audit_id": "REV-CAM-S01-A-s"})


def moved_proposal():
    """The cans of proposal() found by another detector: the first two in the other order, the third gone, a new one."""
    tracks = [
        track("s-t0", (40.0, 10.0, 20.0, 40.0), ["F2", "F3"]),  # the can that was s-t1
        track("s-t1", (11.0, 10.0, 20.0, 40.0), FRAMES, "cheese145"),  # the can that was s-t0
        track("s-t2", (200.0, 10.0, 20.0, 40.0), FRAMES),
    ]
    return {"segment": "s", "keyframe": "F1", "split": "train", "frames": FRAMES, "tracks": tracks}


def answered(verdicts, aid="REV-CAM-S01-A-s", missed=()):
    return {**done(aid, verdicts, missed), "capture_id": "F2"}


def test_answers_follow_their_cans_into_proposals_made_again():
    audits = [
        answered(
            [
                {"box_id": 1, "verdict": "not_product"},
                {"box_id": 2, "verdict": "wrong_sku", "true_sku_id": "hot160", "blind": True},
                {"box_id": 3, "verdict": "out_of_scope"},
            ],
            missed=[{"sku_id": "hot160", "x": 5, "y": 6}],
        )
    ]
    review = review_file(audits, SLIDE, SLIDE)
    got, counts = placed(review, audits, [moved_proposal()])
    assert got["s"]["tracks"] == {"s-t1": {"verdict": "not_product"}, "s-t0": {"verdict": "sku", "sku": "hot160"}}
    assert list(got["s"]["tracks"]) == ["s-t1", "s-t0"] and counts == {"placed": 2, "unplaced": 1}
    assert {k: v for k, v in got["s"].items() if k != "tracks"} == {
        k: v for k, v in review["s"].items() if k != "tracks"
    }


def test_answers_stay_where_they_are_on_the_proposals_that_were_reviewed():
    audits = [answered([{"box_id": 1, "verdict": "not_product"}, {"box_id": 2, "verdict": "out_of_scope"}])]
    review = review_file(audits, SLIDE, SLIDE)
    got, counts = placed(review, audits, [proposal()])
    assert got == review and list(got["s"]["tracks"]) == list(review["s"]["tracks"]) and counts == {"placed": 2}


def test_a_can_not_seen_on_the_review_frame_is_found_by_its_usual_box():
    audits = [{**answered([{"box_id": 2, "verdict": "not_product"}]), "capture_id": "F1"}]  # s-t1 is not seen on F1
    got, counts = placed(review_file(audits, SLIDE, SLIDE), audits, [proposal()])
    assert got["s"]["tracks"] == {"s-t1": {"verdict": "not_product"}} and counts == {"placed": 1}


def test_two_answers_on_one_can_the_closer_takes_it():
    boxes = [
        {"box_id": 1, "track_id": "s-t0", "box": [10, 10, 20, 40]},
        {"box_id": 2, "track_id": "s-t1", "box": [14, 10, 20, 40]},
    ]
    verdicts = [{"box_id": 1, "verdict": "not_product"}, {"box_id": 2, "verdict": "out_of_scope"}]
    audit = {**answered(verdicts), "ai_boxes_json": json.dumps(boxes)}
    only = {**proposal(), "tracks": [track("n-t0", (13.0, 10.0, 20.0, 40.0), FRAMES)]}
    got, counts = placed(review_file([audit], SLIDE, SLIDE), [audit], [only])
    assert got["s"]["tracks"] == {"n-t0": {"verdict": "out_of_scope"}} and counts == {"placed": 1, "unplaced": 1}


def test_a_segment_without_a_proposal_gives_no_answer_and_keeps_its_missed_points():
    audits = [
        answered([{"box_id": 2, "verdict": "not_product"}], "REV-CAM-S01-A-old", [{"sku_id": "hot160", "x": 5, "y": 6}])
    ]
    got, counts = placed(review_file(audits, SLIDE, SLIDE), audits, [proposal()])
    assert got["old"]["tracks"] == {} and got["old"]["missed"] == [[5, 6]] and counts == {"no_proposal": 1}


def test_an_answer_without_a_frame_or_a_box_is_unplaced():
    audits = [done("REV-CAM-S01-A-s", [{"box_id": 2, "verdict": "not_product"}])]  # no capture_id
    got, counts = placed(review_file(audits, SLIDE, SLIDE), audits, [proposal()])
    assert got["s"]["tracks"] == {} and counts == {"unplaced": 1}


def test_export_places_the_answers_on_the_proposals_it_is_given(tmp_path, capsys):
    audits = [answered([{"box_id": 1, "verdict": "not_product"}, {"box_id": 3, "verdict": "out_of_scope"}])]
    (tmp_path / "audits.json").write_text(json.dumps(audits))
    write_proposal(tmp_path / "props", moved_proposal(), {})
    args = ["--audits-file", str(tmp_path / "audits.json"), "--config", str(slide_config(tmp_path))]
    main(["export", *args, "--out", str(tmp_path / "review.json"), "--proposals", str(tmp_path / "props")])
    assert json.loads((tmp_path / "review.json").read_text())["s"]["tracks"] == {"s-t1": {"verdict": "not_product"}}
    assert "1 placed, 1 unplaced, 0 without a proposal" in capsys.readouterr().out


def test_export_refuses_a_proposals_folder_that_holds_no_proposals(tmp_path):
    """A wrong --proposals would make every answer one "without a proposal": no review file is written."""
    (tmp_path / "audits.json").write_text(json.dumps([answered([{"box_id": 1, "verdict": "not_product"}])]))
    (tmp_path / "empty").mkdir()
    out = tmp_path / "review.json"
    args = ["export", "--audits-file", str(tmp_path / "audits.json"), "--config", str(slide_config(tmp_path))]
    for folder in (tmp_path / "empty", tmp_path / "missing"):
        with pytest.raises(SystemExit) as stopped:
            main([*args, "--out", str(out), "--proposals", str(folder)])
        assert stopped.value.code == f"export: no proposals in {folder}"
        assert not out.exists()


def test_export_places_answers_only_from_an_audits_file(tmp_path, monkeypatch):
    def no_aws(*args, **kwargs):
        raise AssertionError("refused before AWS is reached")

    monkeypatch.setattr(boto3, "resource", no_aws)
    args = ["export", "--table", "audits", "--config", str(slide_config(tmp_path)), "--out", str(tmp_path / "r.json")]
    with pytest.raises(SystemExit, match="--proposals needs --audits-file"):
        main([*args, "--proposals", str(tmp_path)])
