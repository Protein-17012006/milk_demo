"""Review frames on the Model page for the cans the auto-labeller left to people, and their decisions back
(training/store_view/auto_label_review.py)."""

import json
from datetime import datetime, timedelta

import boto3
import cv2
import numpy as np
from moto import mock_aws

from training.store_view import auto_label_run
from training.store_view.auto_label import Decision, Track
from training.store_view.auto_label_review import (
    audit_id,
    cap_queue,
    main,
    pick_frame,
    push,
    review_boxes,
    review_file,
    review_item,
)
from training.store_view.auto_label_run import _track_json
from training.store_view.proposers import Proposal

FRAMES = ["F1", "F2", "F3"]
REGION = "ap-southeast-1"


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
                {"box_id": 1, "verdict": "correct"},
                {"box_id": 2, "verdict": "wrong_sku", "true_sku_id": "hot160"},
                {"box_id": 3, "verdict": "out_of_scope"},
            ],
            [{"sku_id": "hot160", "x": 5, "y": 6}],
        )
    ]
    assert review_file(audits) == {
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
    assert review_file(audits) == {}


def test_review_file_keeps_a_segment_no_longer_in_the_queue():
    # it reads only the audits: a segment the queue would now resolve still gives the decision a person made
    got = review_file([done("REV-CAM-S01-A-old", [{"box_id": 2, "verdict": "not_product"}])])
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
    assert {seg: (e["audit_id"], e["labeled_by"]) for seg, e in review_file(audits).items()} == {
        "seg-20261130-002": ("REV-CAM-S01-A-seg-20261130-002", "binh@y"),
        "seg-20261130-005": ("REV-CAM-S01-A-seg-20261130-005", "ann@x"),
    }


def test_cap_keeps_the_segments_with_the_most_cans():
    # segment n has n % 4 + 1 cans: 4 cans for 3, 7, 11, 15, 19, 23; 3 for 2, 6, ...; 2 for 1, 5, ...; 1 for 4, 8, ...
    new = {f"seg-20261130-{n:03d}": [f"seg-20261130-{n:03d}-t{i}" for i in range(n % 4 + 1)] for n in range(1, 26)}
    kept = cap_queue(new, 20, skip={"seg-20261130-003", "seg-20261130-007"})
    # 4 + 6 + 7 segments with 4, 3 and 2 cans, then the first three by id of the six with one can (4, 8, 12)
    expected = [1, 2, 4, 5, 6, 8, 9, 10, 11, 12, 13, 14, 15, 17, 18, 19, 21, 22, 23, 25]
    assert sorted(kept) == [f"seg-20261130-{n:03d}" for n in expected]
    assert all(kept[s] == new[s] for s in kept)
    assert "seg-20261130-003" not in cap_queue(new, 100, skip={"seg-20261130-003"})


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
    main(["export", "--audits-file", str(tmp_path / "audits.json"), "--out", str(tmp_path / "review.json")])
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
        rows.append({"capture_id": cid, "capture_timestamp": stamp, "bucket": "hub-data", "image_key": key})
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
    queued = props / "queue.json"
    rest = ("CAM-S01-A", "analytics", "audits", "auto-label test", s3, ddb)
    return push(props, queued, frames, truth, segments, None, review, *rest)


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

    assert run() == {"created": ["REV-CAM-S01-A-s"], "audits": ["REV-CAM-S01-A-s"]}
    item = table.get_item(Key={"store_id": "DEMO-S01", "audit_id": "REV-CAM-S01-A-s"})["Item"]
    assert item["status"] == "pending" and item["capture_id"] == "F2"
    s3.head_object(Bucket="analytics", Key=item["image_key"])
    assert run() == {"created": [], "audits": ["REV-CAM-S01-A-s"]}
    table.update_item(
        Key={"store_id": "DEMO-S01", "audit_id": "REV-CAM-S01-A-s"},
        UpdateExpression="SET #s = :d",
        ExpressionAttributeNames={"#s": "status"},
        ExpressionAttributeValues={":d": "done"},
    )
    assert run() == {"created": [], "audits": ["REV-CAM-S01-A-s"]}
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
    auto_label_run.main(
        ["queue", *args, "--segments", str(tmp_path / "segments.json"), "--review", str(tmp_path / "review.json")]
    )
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
    main(["push", *args])
    pushed = json.loads((tmp_path / "pushed.json").read_text())
    assert pushed["created"] == ["REV-CAM-S01-A-s"] and pushed["audits"] == ["REV-CAM-S01-A-s"]
    assert datetime.fromisoformat(pushed["at"]).utcoffset() == timedelta(hours=7)
    main(["push", *args])  # a second push of the same queue (a restarted step): nothing new, the same review frames
    again = json.loads((tmp_path / "pushed.json").read_text())
    assert again["created"] == [] and again["audits"] == ["REV-CAM-S01-A-s"]
