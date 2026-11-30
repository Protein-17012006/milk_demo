import random

import pytest

from training.store_view.synth_rules import STYLES, parse_weights, pick

NAMES = ["original145", "sourcream150", "cheese145", "hot160", "bbq150"]


def test_parse_weights_defaults_to_one_and_keeps_name_order():
    assert parse_weights("bbq150=3,hot160=2,original145=2", NAMES) == [2.0, 1.0, 1.0, 2.0, 3.0]
    assert parse_weights(None, NAMES) == [1.0] * 5


@pytest.mark.parametrize("text", ["bbq=3", "bbq150=0", "bbq150=-1", "bbq150"])
def test_parse_weights_refuses_unknown_names_and_bad_weights(text):
    with pytest.raises(ValueError):
        parse_weights(text, NAMES)


def test_pick_follows_the_weights():
    rng, w = random.Random(7), parse_weights("bbq150=3,hot160=2,original145=2", NAMES)
    share = sum(pick(rng, NAMES, w) == "bbq150" for _ in range(9000)) / 9000
    assert abs(share - 3 / 9) < 0.02


def test_equal_weights_draw_like_rng_choice():
    a, b = random.Random(5), random.Random(5)
    assert [pick(a, NAMES, [1.0] * 5) for _ in range(20)] == [b.choice(NAMES) for _ in range(20)]


def test_v3_style_has_no_lookalikes_and_no_lid_range():
    assert STYLES["v3"] == {"lookalikes": False, "lid_range": False}
    assert STYLES["v4"] == {"lookalikes": True, "lid_range": True}
