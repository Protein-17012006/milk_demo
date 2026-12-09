from pytest import approx

from training.store_view.bench_stats import effective_n, icc, ratio_ci, sign_flip_p, wilson


def test_wilson_matches_the_numbers_of_the_report():
    assert wilson(13, 33) == approx((0.2468, 0.5632), abs=1e-3)
    assert wilson(3, 6) == approx((0.1876, 0.8124), abs=1e-3)
    assert wilson(0, 0) is None
    lo, hi = wilson(2.0, 4.5)  # an effective sample size is not a whole number
    assert 0 <= lo < 2 / 4.5 < hi <= 1


def test_effective_n():
    assert effective_n([33], 0.2) == approx(33 / 7.4)
    assert effective_n([5, 5, 5, 5], 0.0) == approx(20)
    assert effective_n([10, 10], 1.0) == approx(2.0)


def test_icc():
    assert icc([(5, 5), (0, 5), (5, 5), (0, 5)]) == approx(1.0)
    assert icc([(1, 2), (1, 2), (1, 2), (1, 2)]) == 0.0  # no spread between clusters: clipped at 0
    assert icc([(3, 5)]) is None
    assert icc([(5, 5), (5, 5)]) is None  # no variance at all


def test_ratio_ci_is_repeatable_and_brackets_the_ratio():
    clusters = [(1, 2), (0, 2), (2, 2), (1, 2), (0, 2), (2, 2)]
    lo, hi = ratio_ci(clusters)
    assert lo < 0.5 < hi
    assert ratio_ci(clusters) == (lo, hi)
    assert ratio_ci([(1, 1)] * 10) == approx((1.0, 1.0))
    assert ratio_ci([(1, 10)] * 6) == approx((0.1, 0.1))  # a paired difference: the numerator may be a difference
    assert ratio_ci([]) is None and ratio_ci([(0, 0)]) is None


def test_sign_flip_is_exact_for_few_clusters():
    assert sign_flip_p([1] * 6) == approx(2 / 64)
    assert sign_flip_p([1] * 5) == approx(2 / 32)
    assert sign_flip_p([1, -1, 1, -1]) == 1.0
    assert sign_flip_p([0, 0]) == 1.0 and sign_flip_p([]) == 1.0
    assert sign_flip_p([1.0] * 30) < 0.001  # more than 16 clusters: sampled
