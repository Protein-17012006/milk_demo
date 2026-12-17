"""Clusters of a segment and the decision for each can (training/store_view/auto_label.py)."""

from training.store_view.auto_label import cluster, same_can
from training.store_view.proposers import Proposal


def A(box, conf=0.9, sku="cheese145"):
    return Proposal("A", box, conf, sku)


def B(box, conf=0.8):
    return Proposal("B", box, conf, None)


def test_a_body_box_and_a_lid_plus_body_box_of_one_can_are_one_track():
    body, whole = (100, 280, 70, 80), (98, 170, 74, 192)  # IoU 0.39, but the body lies inside the whole can
    assert same_can(body, whole)
    tracks = cluster({"C1": [A(body), B(whole)]}, "seg-1")
    assert len(tracks) == 1 and set(tracks[0].seen["C1"]) == {"A", "B"}


def test_two_cans_side_by_side_stay_two_tracks():
    assert not same_can((100, 200, 70, 160), (160, 200, 70, 160))  # touching, 10 px overlap
    tracks = cluster({"C1": [A((100, 200, 70, 160)), A((172, 200, 70, 160), sku="original145")]}, "seg-1")
    assert len(tracks) == 2


def test_a_can_seen_in_several_frames_is_one_track_with_a_median_box():
    frames = {
        "C1": [A((100, 200, 70, 160))],
        "C2": [A((104, 202, 70, 160))],
        "C3": [B((102, 198, 72, 162))],
    }
    (track,) = cluster(frames, "seg-7")
    assert track.id == "seg-7-t0"
    assert set(track.seen) == {"C1", "C2", "C3"}
    assert track.box == (102, 200, 70, 160)


def test_one_source_keeps_its_surer_box_when_it_gives_two_in_a_frame():
    (track,) = cluster({"C1": [A((100, 200, 70, 160), conf=0.5), A((102, 201, 70, 160), conf=0.9)]}, "seg-1")
    assert track.seen["C1"]["A"].conf == 0.9


import pytest  # noqa: E402

from training.store_view.auto_label import Decision, Track, decide  # noqa: E402
from training.store_view.slide_gallery import GalleryVote  # noqa: E402

COUNTS = {"cheese145": 30, "original145": 30, "sourcream150": 30}  # no hot160 crops yet


def track(n, a_seen, b_seen, a_skus=(), gallery=(), none_hits=0):
    """n frames F0..; the detector sees the first a_seen with a_skus[i], YOLOE the first b_seen; gallery[i] is the
    gallery's flavour in frame i (None = unsure); the first none_hits frames of YOLOE's are read as not a product."""
    t = Track("seg-1-t0", (100, 200, 70, 160))
    for i in range(n):
        cid = f"F{i:02d}"
        slot = {}
        if i < a_seen:
            slot["A"] = Proposal("A", (100, 200, 70, 160), 0.9, a_skus[i] if a_skus else "cheese145")
        if i < b_seen:
            slot["B"] = Proposal("B", (98, 170, 74, 192), 0.8, None)
        if slot:
            t.seen[cid] = slot
            sku = gallery[i] if i < len(gallery) else None
            t.votes[cid] = GalleryVote(sku, 1.0 if sku else 0.4, 10 if sku else 4, i < none_hits)
    return t, [f"F{i:02d}" for i in range(n)]


CASES = [
    ("both agree", (10, 10, 10, ["cheese145"] * 10, ["cheese145"] * 10), ("accept", "cheese145", "agree")),
    ("ghost", (10, 2, 2, ["cheese145"] * 2, ["cheese145"] * 2), ("drop", None, "ghost")),
    ("only YOLOE", (10, 0, 8, (), ["original145"] * 8), ("review", None, "no_A_flavour")),
    ("gallery says none", (10, 0, 8, (), [None] * 8, 6), ("drop", None, "gallery_none")),
    ("only the detector", (10, 10, 0, ["cheese145"] * 10, ["cheese145"] * 10), ("review", None, "only_A")),
    ("thin gallery", (10, 10, 10, ["hot160"] * 10, [None] * 10), ("review", None, "thin_gallery")),
    ("disagree", (10, 10, 10, ["original145"] * 10, ["cheese145"] * 10), ("review", None, "disagree")),
    (
        "unstable",
        (10, 10, 10, ["original145"] * 7 + ["cheese145"] * 3, ["original145"] * 10),
        ("review", None, "unstable"),
    ),
    ("too short", (3, 3, 3, ["cheese145"] * 3, ["cheese145"] * 3), ("too_short", None, "too_short")),
]


@pytest.mark.parametrize("name,args,want", CASES, ids=[c[0] for c in CASES])
def test_decide(name, args, want):
    t, frames = track(*args)
    assert decide(t, frames, COUNTS) == Decision(*want)


FAR_CASES = [
    ("would accept", (10, 10, 10, ["cheese145"] * 10, ["cheese145"] * 10), ("review", None, "far")),
    ("disagree", (10, 10, 10, ["original145"] * 10, ["cheese145"] * 10), ("review", None, "far")),
    ("ghost", (10, 2, 2, ["cheese145"] * 2, ["cheese145"] * 2), ("drop", None, "ghost")),
    ("gallery says none", (10, 0, 8, (), [None] * 8, 6), ("drop", None, "gallery_none")),
    ("too short", (3, 3, 3, ["cheese145"] * 3, ["cheese145"] * 3), ("too_short", None, "too_short")),
]


@pytest.mark.parametrize("name,args,want", FAR_CASES, ids=[c[0] for c in FAR_CASES])
def test_a_far_can_is_reviewed_unless_it_is_dropped(name, args, want):
    t, frames = track(*args)
    assert decide(t, frames, COUNTS, far=True) == Decision(*want)


from training.store_view.auto_label import inside_found_can  # noqa: E402

FRAMES = [f"F{i:02d}" for i in range(10)]
FOUND = (100, 200, 70, 160)  # the detector's box of a can
PIECE = (130, 200, 70, 160)  # 57% of it inside FOUND, IoU 0.4: too little to join that can's track
WIDE = (135, 200, 140, 160)  # half of FOUND, but only a quarter of WIDE lies inside it: a box over two cans


def seen(tid, box, frames, source="B"):
    """A track that one source saw at one box in these frames."""
    return also(Track(tid, box), source, box, frames)


def also(t, source, box, frames):
    """The track, seen by one more source at one box in these frames."""
    for cid in frames:
        t.seen.setdefault(cid, {})[source] = Proposal(source, box, 0.9, "cheese145" if source == "A" else None)
    return t


ACCEPTED = Decision("accept", "cheese145", "agree")
MARKED = Decision("review", None, "inside_can")
WAITS = Decision("review", None, "no_A_flavour")
WEAK = Decision("review", None, "weak")


@pytest.mark.parametrize("found_in,want", [(10, MARKED), (5, MARKED), (4, WAITS)])
def test_a_box_inside_a_can_the_detector_found_still_waits_but_is_marked_when_it_is_so_in_half_its_frames(
    found_in, want
):
    """It waits for a person like any can under review (a person's answer, or the reuse of one, still reaches it and
    gate 1 still sees it); only its reason says it is a piece of a found can or a strip beside one."""
    can, piece = seen("seg-1-t0", FOUND, FRAMES[:found_in], "A"), seen("seg-1-t1", PIECE, FRAMES)
    decisions = {can.id: ACCEPTED, piece.id: WAITS}
    out = inside_found_can([can, piece], decisions, FRAMES)
    assert out == {can.id: ACCEPTED, piece.id: want}
    assert decisions[piece.id] == WAITS  # the input is not changed


STAYS = [
    ("covers half the can but lies mostly beside it", WIDE, "B", WAITS),
    ("the detector sees it too", PIECE, "A", Decision("review", None, "disagree")),
    ("already dropped", PIECE, "B", Decision("drop", None, "gallery_none")),
    ("in a segment too short to decide", PIECE, "B", Decision("too_short", None, "too_short")),
    ("far from every known flavour", PIECE, "B", Decision("review", None, "far")),  # far orders the queue
]


@pytest.mark.parametrize("name,box,source,decision", STAYS, ids=[s[0] for s in STAYS])
def test_only_a_waiting_box_the_detector_does_not_see_and_that_lies_mostly_in_a_found_can_is_marked(
    name, box, source, decision
):
    can, other = seen("seg-1-t0", FOUND, FRAMES, "A"), seen("seg-1-t1", box, FRAMES, source)
    decisions = {can.id: ACCEPTED, other.id: decision}
    assert inside_found_can([can, other], decisions, FRAMES) == decisions


@pytest.mark.parametrize(
    ("a_in", "b_in", "decision", "want"),
    [
        (2, 10, WAITS, MARKED),
        (3, 10, Decision("review", None, "disagree"), Decision("review", None, "disagree")),
        (2, 4, WEAK, MARKED),
    ],
    ids=["detector in 2 of 10 frames", "detector in 3 of 10 frames", "detector in 2 of the 4 frames it is seen in"],
)
def test_a_piece_is_a_box_the_detector_sees_in_under_present_both_of_the_segments_frames(a_in, b_in, decision, want):
    """PRESENT_BOTH (30%) of all the segment's frames, as decide() counts, not of the frames the box is seen in."""
    can = seen("seg-1-t0", FOUND, FRAMES, "A")
    piece = also(seen("seg-1-t1", PIECE, FRAMES[:b_in]), "A", PIECE, FRAMES[:a_in])
    assert inside_found_can([can, piece], {can.id: ACCEPTED, piece.id: decision}, FRAMES)[piece.id] == want


@pytest.mark.parametrize(
    ("box", "want"), [((135, 200, 70, 160), MARKED), ((135.7, 200, 70, 160), WAITS)], ids=["half inside", "49% inside"]
)
def test_a_piece_lies_at_least_half_inside_the_found_can(box, want):
    can, piece = seen("seg-1-t0", FOUND, FRAMES, "A"), seen("seg-1-t1", box, FRAMES)
    assert inside_found_can([can, piece], {can.id: ACCEPTED, piece.id: WAITS}, FRAMES)[piece.id] == want


@pytest.mark.parametrize(
    ("a_in", "b_in", "decision", "want"),
    [
        (3, 0, Decision("review", None, "only_A"), MARKED),
        (2, 0, Decision("drop", None, "ghost"), WEAK),
        (2, 3, WEAK, WEAK),
    ],
    ids=["found in 3 of 10 frames", "a ghost", "itself weak"],
)
def test_only_a_can_the_detector_sees_in_present_both_of_the_frames_holds_pieces(a_in, b_in, decision, want):
    """Two boxes the detector barely sees, one inside the other, are not a can and its piece: both stay as they are."""
    can = also(seen("seg-1-t0", FOUND, FRAMES[:a_in], "A"), "B", FOUND, FRAMES[:b_in])
    piece = seen("seg-1-t1", PIECE, FRAMES[:4])
    assert inside_found_can([can, piece], {can.id: decision, piece.id: WEAK}, FRAMES) == {
        can.id: decision,
        piece.id: want,
    }


def test_only_the_detectors_own_box_of_a_found_can_holds_a_piece():
    """On the frames where the detector missed the can and only YOLOE or SAM 3 drew it, nothing lies inside it, as on
    the naming bench (17/12/2026), where only the detector's boxes held pieces."""
    can = also(seen("seg-1-t0", FOUND, FRAMES[:5], "A"), "B", FOUND, FRAMES)
    piece = seen("seg-1-t1", PIECE, FRAMES[5:])
    assert inside_found_can([can, piece], {can.id: ACCEPTED, piece.id: WEAK}, FRAMES)[piece.id] == WEAK


def test_the_frames_a_box_is_seen_in_count_those_the_detector_drew_it_in():
    """Inside in half the frames it is seen in, by either source: the detector draws it in 3 of 12 frames just beside
    the can (49% inside), SAM 3 alone in 2 more, inside: 2 of 5, not a piece."""
    frames = [f"F{i:02d}" for i in range(12)]
    can = seen("seg-1-t0", FOUND, frames, "A")
    piece = also(seen("seg-1-t1", (135.7, 200, 70, 160), frames[:3], "A"), "B", PIECE, frames[3:5])
    assert inside_found_can([can, piece], {can.id: ACCEPTED, piece.id: WEAK}, frames)[piece.id] == WEAK


def test_a_can_is_never_inside_itself():
    t = seen("seg-1-t0", PIECE, FRAMES[:3])
    for cid in FRAMES[:2]:
        t.seen[cid]["A"] = Proposal("A", PIECE, 0.9, "cheese145")  # the detector in 2 of 10 frames: still weak
    decisions = {t.id: Decision("review", None, "weak")}
    assert inside_found_can([t], decisions, FRAMES) == decisions
