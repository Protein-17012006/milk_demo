"""SAM 3 as the auto-labeller's box source B (training/store_view/sam3_boxes.py)."""

import contextlib
import os
import sys
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

from training.store_view import sam3_boxes
from training.store_view.proposers import Proposal, Sources, in_region
from training.store_view.sam3_boxes import Sam3Boxes, proposals_of

REGION = (818, 113, 1520, 720)


def test_boxes_of_the_crop_come_back_in_frame_pixels_without_a_flavour():
    assert proposals_of([[10.0, 20.0, 60.0, 180.0]], [0.9], REGION) == [
        Proposal("B", (828.0, 133.0, 50.0, 160.0), 0.9, None)
    ]
    assert proposals_of([], [], REGION) == []


def test_a_folder_without_the_weights_is_named_before_any_library_loads(tmp_path):
    # SYSTEM runs the loop and sees no user's Hugging Face cache: the weights are a folder on disk, never a download
    with pytest.raises(FileNotFoundError, match="nowhere"):
        Sam3Boxes(str(tmp_path / "nowhere"), REGION)


class Inputs(dict):
    def to(self, device):
        return self


class FakeNet:
    """Stands in for transformers' model and processor: keeps the picture it was given, finds one can in it."""

    def __init__(self):
        self.pictures = []

    def __call__(self, images=None, **asked):
        if images is None:  # the model, called with what the processor made
            return "outputs"
        self.pictures.append(np.asarray(images))
        return Inputs(original_sizes=SimpleNamespace(tolist=lambda: [[1, 1]]))

    def post_process_instance_segmentation(self, outputs, **settings):
        self.settings = settings
        found = {"boxes": [[10.0, 20.0, 60.0, 180.0]], "scores": [0.9]}
        return [{k: SimpleNamespace(tolist=lambda v=v: v) for k, v in found.items()}]


def boxes_with(monkeypatch, net, region=None):
    monkeypatch.setitem(sys.modules, "PIL", SimpleNamespace(Image=SimpleNamespace(fromarray=lambda array: array)))
    model = Sam3Boxes.__new__(Sam3Boxes)
    model._torch = SimpleNamespace(no_grad=contextlib.nullcontext)
    model._device, model._region, model._model, model._processor = "cpu", region, net, net
    return model


def test_find_reads_the_picture_it_is_given_and_answers_in_that_pictures_pixels(monkeypatch):
    net = FakeNet()
    picture = np.zeros((40, 50, 3), np.uint8)
    picture[..., 0] = 200  # blue, as cv2 orders the channels
    assert boxes_with(monkeypatch, net).find(picture) == ([[10.0, 20.0, 60.0, 180.0]], [0.9])
    assert net.pictures[0].shape == (40, 50, 3) and tuple(net.pictures[0][0, 0]) == (0, 0, 200)  # RGB for the model
    assert net.settings["threshold"] == sam3_boxes.SAM3_CONF


def test_frame_reads_the_region_and_answers_in_frame_pixels(monkeypatch):
    net = FakeNet()
    found = boxes_with(monkeypatch, net, REGION).frame(np.zeros((1440, 2560, 3), np.uint8))
    assert net.pictures[0].shape == (607, 702, 3)
    assert found == [Proposal("B", (828.0, 133.0, 50.0, 160.0), 0.9, None)]


class FakeSam3:
    """One can inside the region and one whose centre lies left of it."""

    def __init__(self, folder, region):
        self.asked = (folder, region)

    def frame(self, image):
        return [Proposal("B", (900, 200, 60, 160), 0.8, None), Proposal("B", (700, 200, 60, 160), 0.8, None)]


def test_sources_take_sam3_in_the_place_of_yoloe(monkeypatch):
    monkeypatch.setattr(sam3_boxes, "Sam3Boxes", FakeSam3)
    sources = Sources(None, None, [], [], REGION, sam3="C:/weights")
    assert sources._sam3.asked == ("C:/weights", REGION)
    monkeypatch.setattr(Sources, "_yoloe", lambda self, image: pytest.fail("YOLOE ran beside SAM 3"))
    assert sources.frame(np.zeros((1080, 1920, 3), np.uint8)) == [Proposal("B", (900, 200, 60, 160), 0.8, None)]


def test_sam3_finds_cans_on_a_store_frame():
    pytest.importorskip("transformers")
    root = os.environ.get("MILK_AUTOLABEL_MODELS")
    if not root or not (Path(root) / "_sam3" / "sam3").is_dir():
        pytest.skip("MILK_AUTOLABEL_MODELS (the Datagent folder on the counting machine) with _sam3/sam3 is not there")
    import cv2

    image = Path(root) / "store_frames" / "CAM-S01-A" / "2026-11-24" / "CAP-S01-20261124-112017-2.jpg"
    found = Sam3Boxes(str(Path(root) / "_sam3" / "sam3"), REGION).frame(cv2.imread(str(image)))
    assert sum(in_region(p.box, REGION) for p in found) >= 6
    assert all(p.source == "B" and p.sku is None and p.conf >= sam3_boxes.SAM3_CONF for p in found)
