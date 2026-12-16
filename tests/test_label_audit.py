"""The label audit (training/store_view/label_audit.py): what the labeller does with each benchmark can."""

import json
from collections import Counter

import cv2
import numpy as np

from training.store_view.auto_label import Decision, Track
from training.store_view.auto_label_files import _segment_json
from training.store_view.auto_label_labels import frame_labels
from training.store_view.auto_label_write import LabelInputs, SegmentInput
from training.store_view.bench_eval import Can
from training.store_view.label_audit import STATUSES, Fate, audit, blame, frame_fates, main, table
from training.store_view.proposers import Proposal

CID = "CAP-S01-20261204-100000"
KEEP = (0, 0, 400, 400)
ORDER = ["original145", "sourcream150", "cheese145", "hot160"]


def can(box=(100, 100, 40, 80), sku="cheese145", tier="lower"):
    return {"box": list(box), "point": None, "sku": sku, "can": True, "ignore": False, "tier": tier,
            "visible": None, "tags": []}  # fmt: skip


def rec(units, complete=True, cid=CID):
    return {"capture_id": cid, "day": "2026-12-04", "hour": 10, "episode": "seg-1", "set": "dev", "source": "test",
            "complete": complete, "tags": [], "file": None, "sha256": None, "units": units}  # fmt: skip


def track(tid, box, seen=True, cid=CID):
    t = Track(tid, tuple(float(v) for v in box))
    if seen:
        t.seen = {cid: {"B": Proposal("B", tuple(box), 0.8, None)}}
    return t


def fates(record, tracks, decisions, mask_ghosts=False, keep=KEEP, region=None):
    lines, masks = frame_labels(record["capture_id"], tracks, decisions, ORDER, [], mask_ghosts=mask_ghosts)
    return frame_fates(record, lines, masks, tracks, decisions, ORDER, keep, region)


def item(segment, frames, tracks, decisions):
    proposal = {"segment": segment["id"], "frames": frames, "tracks": tracks, "decisions": decisions}
    return SegmentInput(segment, proposal, decisions, {}, [], [], [])


def inputs(items):
    return LabelInputs(ORDER, [], [], {}, None, set(), {}, items)


def fate(status, sku="cheese145", named=None, tier=None, reason=None):
    return Fate(Can(CID, "2026-12-04", 10, "seg-1", "dev", sku, tier, None, (), status == "labelled", named),
                status, reason)  # fmt: skip


def run_audit(tmp_path, *extra):
    day = tmp_path / "frames" / "2026-12-04"
    day.mkdir(parents=True, exist_ok=True)
    cv2.imwrite(str(day / f"{CID}.jpg"), np.full((8, 8, 3), 128, np.uint8))
    (tmp_path / "frames" / "manifest.jsonl").write_text(json.dumps({"capture_id": CID, "audit_ids": ["TRN-X"]}) + "\n")
    config = {"camera": "CAM-X", "groups": {"slide": {"region": [0, 0, 400, 400], "classes": ORDER,
                                                       "prompts": {"source": "truth", "keyframes": []}}}}  # fmt: skip
    (tmp_path / "c.json").write_text(json.dumps(config))
    segment = {"id": "seg-1", "kind": "day", "split": "train", "keyframe": CID, "members": [CID]}
    (tmp_path / "segments.json").write_text(json.dumps([segment]))
    (tmp_path / "truth.json").write_text("{}")
    props = tmp_path / "props"
    props.mkdir(exist_ok=True)
    body = _segment_json("seg-1", CID, "train", [CID], [track("t0", (100, 100, 40, 80))],
                         {"t0": Decision("accept", "hot160", "agree")})  # fmt: skip
    (props / "seg-1.json").write_text(json.dumps(body))
    (tmp_path / "bench.json").write_text(json.dumps({"version": 1, "region": [0, 0, 400, 400],
                                                     "records": [rec([can()])]}))  # fmt: skip
    out = tmp_path / ("audit-sealed" if "--sealed" in extra else "audit")
    code = main(["--config", str(tmp_path / "c.json"), "--segments", str(tmp_path / "segments.json"),
                 "--frames", str(tmp_path / "frames"), "--proposals", str(props), "--truth", str(tmp_path / "truth.json"),
                 "--class-order", ",".join(ORDER), "--bench", str(tmp_path / "bench.json"), "--region", "0,0,400,400",
                 "--out", str(out), *extra])  # fmt: skip
    assert code == 0
    return out


def test_an_accepted_can_with_its_own_box_is_labelled_with_the_labels_flavour():
    got, labels = fates(rec([can()]), [track("t0", (100, 100, 40, 80))], {"t0": Decision("accept", "hot160", "agree")})
    assert [(f.status, f.reason, f.can.found, f.can.named) for f in got] == [("labelled", None, True, "hot160")]
    assert labels == {"on_can": 1}


def test_a_can_in_review_is_greyed_and_blames_its_track():
    got, labels = fates(
        rec([can()]), [track("t0", (100, 100, 40, 80))], {"t0": Decision("review", None, "no_A_flavour")}
    )
    assert [(f.status, f.reason, f.can.found) for f in got] == [("greyed", "review:no_A_flavour", False)]
    assert not labels


def test_a_ghost_is_background_until_ghosts_are_masked():
    tracks, decisions = [track("t0", (100, 100, 40, 80), seen=False)], {"t0": Decision("drop", None, "ghost")}
    assert [(f.status, f.reason) for f in fates(rec([can()]), tracks, decisions)[0]] == [("background", "drop:ghost")]
    masked = fates(rec([can()]), tracks, decisions, mask_ghosts=True)[0]
    assert [(f.status, f.reason) for f in masked] == [("greyed", "drop:ghost")]


def test_a_can_no_track_covers_is_background_with_no_track():
    got, _ = fates(rec([can()]), [track("t0", (300, 300, 40, 80))], {"t0": Decision("review", None, "weak")})
    assert [(f.status, f.reason) for f in got] == [("background", "no_track")]


def test_a_can_outside_the_kept_region_is_outside_and_its_label_is_dropped():
    far = can(box=(500, 500, 40, 80))
    got, labels = fates(rec([far]), [track("t0", (500, 500, 40, 80))], {"t0": Decision("accept", "hot160", "agree")})
    assert [(f.status, f.can.found) for f in got] == [("outside", False)] and not labels


def test_a_can_within_the_margin_is_still_inside():
    near = can(box=(400, 100, 40, 80))  # centre x = 420, inside 400 + 40
    got, _ = fates(rec([near]), [track("t0", (400, 100, 40, 80))], {"t0": Decision("accept", "hot160", "agree")})
    assert got[0].status == "labelled"


def test_the_smallest_covering_track_takes_the_blame():
    tracks = [track("big", (60, 60, 200, 200), seen=False), track("small", (90, 90, 60, 100))]
    decisions = {"big": Decision("drop", None, "ghost"), "small": Decision("review", None, "weak")}
    assert fates(rec([can()]), tracks, decisions)[0][0].reason == "review:weak"


def test_a_label_on_no_can_is_off_can_only_on_a_complete_frame_inside_the_bench_region():
    tracks, decisions = [track("t0", (300, 300, 40, 80))], {"t0": Decision("accept", "hot160", "agree")}
    assert fates(rec([can()]), tracks, decisions, region=[0, 0, 400, 400])[1] == {"off_can": 1}
    assert fates(rec([can()], complete=False), tracks, decisions, region=[0, 0, 400, 400])[1] == {"unverified": 1}
    assert fates(rec([can()]), tracks, decisions, region=[0, 0, 200, 200])[1] == {"unverified": 1}
    other = {**can(box=(300, 300, 40, 80)), "can": False, "ignore": True, "sku": None}
    assert fates(rec([can(), other]), tracks, decisions, region=[0, 0, 400, 400])[1] == {"on_ignore": 1}


def test_frames_the_labeller_never_writes_are_unused_with_the_reason():
    day = {"id": "seg-1", "kind": "day", "split": "holdout", "members": ["IN", "OUT"]}
    short = {"id": "seg-2", "kind": "day", "split": "train", "members": ["SHORT"]}
    night = {"id": "seg-3", "kind": "negative", "split": "train", "members": ["NIGHT"]}
    bare = {"id": "seg-4", "kind": "day", "split": "train", "members": ["BARE"]}
    items = [
        item(day, frames=["IN"], tracks=[track("t0", (100, 100, 40, 80), cid="IN")],
             decisions={"t0": Decision("accept", "hot160", "agree")}),
        item(short, frames=["SHORT"], tracks=[track("t1", (100, 100, 40, 80), cid="SHORT")],
             decisions={"t1": Decision("too_short", None, "frames")}),
    ]  # fmt: skip
    records = [rec([can()], cid=c) for c in ("IN", "OUT", "SHORT", "NIGHT", "BARE", "LOST")]
    got, _ = audit(records, inputs(items), [day, short, night, bare], KEEP, None, False)
    assert [(f.can.capture_id, f.status, f.reason) for f in got] == [
        ("IN", "labelled", None),  # a held-out segment is audited like any other
        ("OUT", "unused", "not_sampled"),
        ("SHORT", "unused", "too_short"),
        ("NIGHT", "unused", "kind:negative"),
        ("BARE", "unused", "not_sampled"),
        ("LOST", "unused", "no_segment"),
    ]


def test_an_audited_frame_without_a_can_counts_its_labels_and_gives_no_fate():
    day = {"id": "seg-1", "kind": "day", "split": "train", "members": ["IN"]}
    items = [item(day, ["IN"], [track("t0", (100, 100, 40, 80), cid="IN")], {"t0": Decision("accept", "hot160", "x")})]
    got, labels = audit([rec([], cid="IN")], inputs(items), [day], KEEP, [0, 0, 400, 400], False)
    assert got == [] and labels == Counter(off_can=1)


def test_table_counts_each_status_per_slice_and_the_flavour_of_the_labels():
    rows = [("labelled", "cheese145", "cheese145"), ("labelled", "cheese145", "hot160"), ("labelled", None, "hot160"),
            ("greyed", "cheese145", None), ("background", "cheese145", None), ("unused", "cheese145", None)]  # fmt: skip
    got = table([fate(status, sku, named, tier="lower") for status, sku, named in rows])
    assert list(got)[0] == "all" and got["all"] == got["tier:lower"]
    assert {k: got["all"][k] for k in (*STATUSES, "cans", "days", "episodes", "flavour_known", "flavour_right")} == {
        "labelled": 3, "greyed": 1, "background": 1, "outside": 0, "unused": 1, "cans": 6, "days": 1, "episodes": 1,
        "flavour_known": 2, "flavour_right": 1}  # fmt: skip
    assert table([]) == {}


def test_blame_groups_the_unlabelled_cans_by_their_tracks_decision():
    got = blame([fate("greyed", reason="review:weak"), fate("background", reason="drop:ghost"),
                 fate("background", reason="drop:ghost"), fate("background", reason="no_track"), fate("labelled")])  # fmt: skip
    assert got == {"greyed": {"review:weak": 1}, "background": {"drop:ghost": 2, "no_track": 1}}
    assert list(got["background"]) == ["drop:ghost", "no_track"]


def test_the_command_writes_the_two_files_and_nothing_else(tmp_path):
    out = run_audit(tmp_path, "--name", "v3")  # one frame, one accepted can on the benchmark's one can
    assert sorted(p.name for p in out.iterdir()) == ["audit-v3.json", "audit-v3.md"]
    data = json.loads((out / "audit-v3.json").read_text(encoding="utf-8"))
    assert data["slices"]["all"]["labelled"] == 1 and data["labels"] == {"on_can": 1}
    assert data["mask_ghosts"] is False and data["bench"]["set"] == "dev" and len(data["bench"]["sha256"]) == 64
    assert "60%" in (out / "audit-v3.md").read_text(encoding="utf-8")
    sealed = run_audit(tmp_path, "--name", "v3", "--sealed")
    assert json.loads((sealed / "audit-v3-sealed.json").read_text(encoding="utf-8"))["slices"] == {}


def test_the_blame_names_the_kind_of_the_reason_without_the_can_it_waits_on():
    tracks = [track("t0", (100, 100, 40, 80))]
    waits = fates(rec([can()]), tracks, {"t0": Decision("review", None, "waits:seg-1-t9")})[0]
    reused = fates(rec([can()]), tracks, {"t0": Decision("masked", None, "reused:TRN-CAM-S01-A-20261124-10")})[0]
    assert [f.reason for f in waits] == ["review:waits"] and [f.reason for f in reused] == ["masked:reused"]
