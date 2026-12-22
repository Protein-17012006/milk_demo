"""The cans SAM 3 sees and the live release misses (server/milk/finder.py), against a small stand-in process that
speaks the helper's protocol: it can load slowly, hang, die, or outlive a worker that was killed."""

from __future__ import annotations

import json
import subprocess
import sys
import time
from pathlib import Path

import numpy as np
import pytest

from milk import finder
from milk.cvoutput import Detection
from milk.finder import Finder, open_finder, wanted

ZONE = (0.336, 0.083, 0.242, 0.361)  # on a 2560 x 1440 frame: x 860-1479, y 119-639
FRAME = np.zeros((1440, 2560, 3), np.uint8)
CROP = (800, 59)  # where the picture SAM 3 gets begins: the zone, 60 px wider on each side

STAND_IN = """
import json, pathlib, sys, time
plan = json.loads(sys.argv[1])
time.sleep(plan.get("load_s", 0))
def say(message):
    sys.stdout.buffer.write(json.dumps(message).encode() + b"\\n")
    sys.stdout.buffer.flush()
say({"ready": True})
asked = 0
while line := sys.stdin.buffer.readline():
    size = json.loads(line)
    pixels = sys.stdin.buffer.read(size["w"] * size["h"] * 3)
    asked += 1
    if asked == plan.get("dies_on"):
        sys.exit("out of memory")
    if asked == plan.get("hangs_on"):
        time.sleep(60)
    if "marked" in plan:  # a box where the picture's first white pixel is
        spot = pixels.find(b"\\xff") // 3
        plan["boxes"] = [[spot % size["w"], spot // size["w"], 70, 160, 0.9]]
    say({"boxes": plan.get("boxes", []), "ms": 7})
time.sleep(plan.get("lingers_s", 0))
if "ended" in plan:
    pathlib.Path(plan["ended"]).write_text("ended")
"""


def det(sku, x, y, w=70, h=160, conf=0.9):
    return Detection(sku, sku, conf, (x, y, w, h))


THREE = [det("hot160", 900, 200), det("cheese145", 1000, 200), det("original145", 1100, 200)]


class Clock:
    now = 1000.0

    def __call__(self):
        return self.now


@pytest.fixture
def start():
    """start(plan) -> a Finder on the stand-in with that plan, closed after the test."""
    opened = []

    def make(clock=time.monotonic, zone=ZONE, **plan):
        opened.append(Finder(zone, [sys.executable, "-c", STAND_IN, json.dumps(plan)], clock=clock))
        return opened[-1]

    yield make
    for one in opened:
        one.close()


def when_ready(one: Finder, image=FRAME, detections=THREE) -> dict:
    """The first answer that is not "loading"."""
    end = time.monotonic() + 30
    while time.monotonic() < end:
        got = one.extra(image, detections)
        if got.get("why") != "loading":
            return got
        time.sleep(0.02)
    pytest.fail("the stand-in was never ready")


def in_crop(x, y, w=70, h=160, score=0.9):
    """A box in frame pixels as SAM 3 answers it: in the pixels of the picture it was given."""
    return [x - CROP[0], y - CROP[1], w, h, score]


def test_the_setting_is_off_when_left_out_and_a_mistyped_one_is_refused():
    assert not wanted(None) and not wanted("") and not wanted(" ")
    assert wanted("sam3") and wanted(" SAM3 ")
    for bad in ("1", "sam", "yes", "sam3:0.5"):
        with pytest.raises(ValueError, match="MILK_SLIDE_FINDER"):
            wanted(bad)


def test_a_can_the_release_missed_is_counted_in_frame_pixels(start):
    got = when_ready(start(boxes=[in_crop(1300, 400, score=0.876)]))
    assert got == {"units": 1, "boxes": [[1300, 400, 70, 160, 0.876]], "ms": 7}
    assert json.loads(json.dumps(got)) == got


@pytest.mark.parametrize(
    ("box", "why"),
    [
        (in_crop(1300, 400, score=0.59), "SAM 3 is not sure"),
        (in_crop(1500, 400), "centred right of the zone: another table"),
        (in_crop(1300, 600), "centred below the zone"),
        (in_crop(905, 205), "the release has this can"),
        (in_crop(900, 200, 70, 50), "a lid on a can the release has: most of the smaller box is covered"),
    ],
)
def test_a_box_that_is_no_missed_can_of_the_shelf_is_left_out(start, box, why):
    assert when_ready(start(boxes=[box]))["units"] == 0, why


def test_sam3_is_shown_the_zone_with_its_margin_and_its_boxes_land_where_it_saw_them(start):
    one = start(marked=True)
    for x, y in ((1300, 400), (861, 119), (1410, 559)):  # inside, and at two corners of the zone
        frame = FRAME.copy()
        frame[y, x] = 255
        frame[CROP[1] - 1, CROP[0] - 1] = 255  # just outside the picture it must be given
        assert when_ready(one, frame, [det("hot160", 1000 + 100 * i, 230, 20, 20) for i in range(3)])["boxes"] == [
            [x, y, 70, 160, 0.9]
        ]


def test_two_boxes_on_one_can_count_once(start):
    got = when_ready(start(boxes=[in_crop(1300, 400, score=0.7), in_crop(1303, 402, score=0.95)]))
    assert got["boxes"] == [[1303, 402, 70, 160, 0.95]]


def test_an_unrecognised_carton_of_the_release_is_not_counted_again(start):
    got = when_ready(start(boxes=[in_crop(1300, 400)]), detections=[*THREE, det(None, 1300, 400)])
    assert got["units"] == 0


def test_with_fewer_than_three_products_in_the_zone_it_does_not_ask(start):
    one = start(boxes=[in_crop(1300, 400)])
    when_ready(one)
    away = [det("hot160", 200, 50), det("hot160", 280, 50), det("hot160", 360, 50)]  # the rack was moved off
    unnamed = [det(None, 1300, 400), det(None, 1380, 400)]
    for few in ([], THREE[:2], [*THREE[:2], *away], [*THREE[:2], *unnamed]):
        assert one.extra(FRAME, few) == {"units": 0, "boxes": [], "why": "few cans"}


def test_a_zone_at_the_edge_of_the_frame_is_cut_there(start):
    one = start(zone=(0.0, 0.0, 0.5, 0.5), boxes=[[10, 20, 30, 60, 0.9]])
    small = np.zeros((400, 600, 3), np.uint8)
    near = [det("hot160", x, 10, 20, 40) for x in (100, 140, 180)]
    assert when_ready(one, small, near)["boxes"] == [[10, 20, 30, 60, 0.9]]


def test_while_it_loads_the_capture_says_so_and_nothing_waits(start):
    clock = Clock()
    one = start(clock=clock, load_s=60)
    before = time.monotonic()
    assert one.extra(FRAME, THREE) == {"units": None, "why": "loading"}
    assert time.monotonic() - before < 1
    clock.now += finder.LOAD_S + 1  # it will never be ready: given up, and started again later
    assert one.extra(FRAME, THREE) == {"units": None, "why": "stopped"}


def test_an_answer_that_does_not_come_costs_one_wait_then_it_is_started_again_after_ten_minutes(start, monkeypatch):
    monkeypatch.setattr(finder, "ANSWER_S", 0.3)
    clock = Clock()
    one = start(clock=clock, hangs_on=2, boxes=[in_crop(1300, 400)])
    assert when_ready(one)["units"] == 1
    before = time.monotonic()
    assert one.extra(FRAME, THREE) == {"units": None, "why": "no answer"}
    assert time.monotonic() - before < 5
    assert one.extra(FRAME, THREE) == {"units": None, "why": "stopped"}
    clock.now += finder.RESTART_S - 1
    assert one.extra(FRAME, THREE)["why"] == "stopped"
    clock.now += 1
    assert one.extra(FRAME, THREE)["why"] == "loading"
    assert when_ready(one)["units"] == 1


def test_a_process_that_dies_is_noticed_at_once(start):
    one = start(dies_on=1)
    before = time.monotonic()
    assert when_ready(one) == {"units": None, "why": "no answer"}
    assert time.monotonic() - before < 20
    assert one.extra(FRAME, THREE)["why"] == "stopped"


def test_a_process_that_died_between_two_windows_is_started_again(start):
    clock = Clock()
    one = start(clock=clock, boxes=[in_crop(1300, 400)])
    when_ready(one)
    one._helper._process.kill()
    one._helper._process.wait(10)
    clock.now += finder.RESTART_S  # it had run for longer than that
    assert one.extra(FRAME, THREE)["why"] == "loading"
    assert when_ready(one)["units"] == 1


@pytest.mark.parametrize("first_line", ["Traceback (most recent call last):", ""])
def test_a_process_that_does_not_speak_the_protocol_is_given_up(first_line):
    one = Finder(ZONE, [sys.executable, "-c", f"import time; print({first_line!r}, flush=True); time.sleep(60)"])
    assert when_ready(one) == {"units": None, "why": "stopped"}
    one.close()


def test_a_process_that_died_is_started_again_while_the_shelf_is_empty_too(start):
    clock = Clock()
    one = start(clock=clock, boxes=[in_crop(1300, 400)])
    when_ready(one)
    dead = one._helper
    dead._process.kill()
    dead._process.wait(10)
    clock.now += finder.RESTART_S
    assert one.extra(FRAME, []) == {"units": 0, "boxes": [], "why": "few cans"}
    assert one._helper not in (None, dead)
    assert when_ready(one)["units"] == 1


def test_a_process_that_cannot_be_started_costs_nothing():
    one = Finder(ZONE, [str(Path("no") / "such" / "python")])
    assert one.extra(FRAME, THREE) == {"units": None, "why": "stopped"}
    one.close()


def test_it_never_raises(start):
    assert start().extra(None, THREE) == {"units": None, "why": "error"}


def test_close_ends_the_process(start):
    one = start()
    when_ready(one)
    helper = one._helper
    one.close()
    helper.join(10)
    assert helper._process.poll() is not None and not helper.running


WORKER = """
import json, sys, time
import numpy as np
sys.path.insert(0, "server")
from milk.finder import Finder
one = Finder((0.1, 0.1, 0.8, 0.8), [sys.executable, "-c", sys.argv[1], sys.argv[2]])
one._helper.loaded.wait(30)
print("counting", flush=True)
time.sleep(60)
"""


def test_the_helper_does_not_outlive_a_worker_that_is_killed(tmp_path):
    ended = tmp_path / "ended"
    plan = json.dumps({"ended": str(ended), "lingers_s": 3})
    root = Path(__file__).resolve().parents[1]
    worker = subprocess.Popen(
        [sys.executable, "-c", WORKER, STAND_IN, plan], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, cwd=root
    )
    try:
        assert worker.stdout.readline().strip() == b"counting"
    finally:
        worker.kill()
        killed = time.monotonic()
        worker.communicate()  # the script that restarts the worker waits for the end of its output in the same way
    assert time.monotonic() - killed < 2 and not ended.exists()  # a helper slow to go does not hold it open
    end = time.monotonic() + 20
    while not ended.exists() and time.monotonic() < end:
        time.sleep(0.05)
    assert ended.exists()


def machine_without_looking(tmp_path: Path) -> Path:
    for file in (".venv-sam3/Scripts/python.exe", ".venv-sam3/bin/python", "_sam3/sam3/config.json"):
        (tmp_path / file).parent.mkdir(parents=True)
        (tmp_path / file).write_text("")
    return tmp_path


def machine(tmp_path: Path) -> Path:
    """The folder of the counting machine with SAM 3 in it."""
    for file in (finder.python_of(tmp_path), finder.weights_of(tmp_path) / "config.json"):
        file.parent.mkdir(parents=True)
        file.write_text("")
    return tmp_path


def test_open_finder_starts_the_helper_module_with_the_machines_own_files(tmp_path, monkeypatch):
    made = []
    monkeypatch.setattr(finder, "Finder", lambda zone, command: made.append((zone, command)))
    root = machine(tmp_path)
    open_finder("sam3", ZONE, str(root))
    python, *rest = made[0][1]
    assert made[0][0] == ZONE and Path(python) == finder.python_of(root)
    assert rest == ["-m", "training.store_view.sam3_serve", "--weights", str(finder.weights_of(root))]
    assert (finder.REPO / "training" / "store_view" / "sam3_serve.py").is_file()


def test_open_finder_is_none_when_the_release_does_not_ask(tmp_path):
    assert open_finder(None, ZONE, str(machine(tmp_path))) is None


def test_a_machine_that_is_not_set_up_counts_on_and_says_what_is_missing(tmp_path):
    root = machine(tmp_path)
    assert open_finder("sam3", None, str(root)).extra(FRAME, THREE) == {
        "units": None,
        "why": "not set up: MILK_DISPLAY_ZONE",
    }
    assert open_finder("sam3", ZONE, None).extra(FRAME, THREE)["why"] == "not set up: MILK_SAM3_ROOT"
    finder.python_of(root).unlink()
    off = open_finder("sam3", ZONE, str(root))
    assert off.extra(FRAME, THREE)["why"] == "not set up: .venv-sam3"
    off.close()


@pytest.mark.parametrize("trouble", [PermissionError("no right to look"), RuntimeError("can't start new thread")])
def test_no_trouble_with_sam3_keeps_the_worker_from_starting(tmp_path, monkeypatch, trouble):
    def broken(*args):
        raise trouble

    monkeypatch.setattr(finder, "_Helper" if isinstance(trouble, RuntimeError) else "python_of", broken)
    got = open_finder("sam3", ZONE, str(machine_without_looking(tmp_path))).extra(FRAME, THREE)
    assert got["units"] is None and got["why"] in ("stopped", "not set up: see the worker's log")


def test_the_score_is_the_one_the_training_loop_uses():
    # 0.6 was measured; the worker does not import training code, so the number stands in both places
    from training.store_view.sam3_boxes import SAM3_CONF

    assert finder.MIN_SCORE == SAM3_CONF
