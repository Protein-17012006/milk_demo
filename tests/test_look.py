import base64

import numpy as np

from milk import look
from milk.cvoutput import Detection
from training.store_view import slide_gallery


def _image(seed=3):
    return np.random.default_rng(seed).integers(0, 255, (200, 300, 3), dtype=np.uint8)


def test_the_worker_and_the_loop_give_the_same_colour():
    crop = _image()[20:120, 40:140]
    assert np.allclose(look.colour(crop), slide_gallery.colour(crop))


def test_a_look_is_144_bytes_of_text():
    text = look.look_text(_image(), (40, 20, 100, 100))
    assert len(text) == 192 and len(base64.b64decode(text)) == 144
    assert text == slide_gallery.look_text(_image()[20:120, 40:140])


def test_a_box_under_4_px_has_no_look():
    assert look.look_text(_image(), (10, 10, 3, 50)) is None
    assert look.look_text(_image(), (290, 190, 30, 30)) is not None  # clipped at the frame edge, still 10 px


def test_with_looks_changes_nothing_else():
    dets = [Detection("hot160", "Hot", 0.9, (40, 20, 100, 100)), Detection(None, None, 0.4, (10, 10, 2, 2))]
    out = look.with_looks(_image(), dets)
    assert [(d.sku_id, d.confidence, d.box) for d in out] == [(d.sku_id, d.confidence, d.box) for d in dets]
    assert out[0].look and out[1].look is None
