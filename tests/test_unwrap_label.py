import json
import sys
from pathlib import Path

import cv2
import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "training" / "slide_synth"))
import unwrap_label  # noqa: E402


def test_parse_bgr():
    assert unwrap_label.parse_bgr("120,40,30") == (120, 40, 30)
    with pytest.raises(ValueError):
        unwrap_label.parse_bgr("120,40")


def test_lid_bgr_paints_the_lid(tmp_path):
    photo = np.full((800, 800, 3), 255, np.uint8)
    cv2.rectangle(photo, (300, 100), (500, 700), (0, 0, 255), -1)
    cv2.imwrite(str(tmp_path / "photo.png"), photo)
    unwrap_label.main([str(tmp_path / "out"), "can", str(tmp_path / "photo.png"), "--lid-bgr", "120,40,30"])
    lid = cv2.imread(str(tmp_path / "out" / "can_lid.png")).reshape(-1, 3)
    colours, counts = np.unique(lid, axis=0, return_counts=True)
    common = colours[np.argmax(counts)].astype(float)
    c = np.array([120, 40, 30], float)
    expected = (c * 0.85 + c.mean() * 0.15) * 0.92
    assert np.abs(common - expected).max() <= 3
    info = json.loads((tmp_path / "out" / "can_label.json").read_text(encoding="utf-8"))
    assert info["lid_bgr"] == [120, 40, 30]
