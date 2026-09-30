import numpy as np
import pytest

from ldr.forecasting.divergence import divergence, material_change
from ldr.forecasting.models import CR_QUANTILES, DISPLAY_QUANTILES, isotonic_rows, model_grid, pinball, seed_for


def test_isotonic_leaves_sorted_rows_unchanged():
    Q = np.array([[1.0, 2.0, 3.0], [0.0, 0.0, 5.0]])
    np.testing.assert_allclose(isotonic_rows(Q), Q)


def test_isotonic_minimum_change_projection():
    Q = np.array([[1.0, 3.0, 2.0, 4.0]])
    np.testing.assert_allclose(isotonic_rows(Q), [[1.0, 2.5, 2.5, 4.0]])
    Q2 = np.array([[5.0, 1.0, 1.0]])
    out = isotonic_rows(Q2)
    np.testing.assert_allclose(out, [[7 / 3, 7 / 3, 7 / 3]])
    assert (np.diff(out, axis=1) >= -1e-12).all()


def test_divergence_rule():
    absd, reld, mat = divergence([10, 10, 0.5, 100], [10.5, 11.5, 0.6, 100.9])
    np.testing.assert_allclose(absd, [0.5, 1.5, 0.1, 0.9])
    assert mat.tolist() == [False, True, True, False]  # 5%/0.5 no; 15% yes; 20% yes; 0.9%/0.9 no
    assert material_change([0], [1e-7]).tolist() == [True]  # relative to max(|raw|, 1e-6)


def test_model_grid_and_seeds_identical_for_both_pipelines():
    grid = model_grid(dev=False)
    assert len(grid) == len(DISPLAY_QUANTILES) * 7 + len(CR_QUANTILES) * 2
    assert len({seed_for(q, h) for q, h in grid}) == len(grid)
    assert all(seed_for(q, h) >= 4000 for q, h in grid)


def test_pinball_zero_for_perfect():
    assert pinball([1, 2], [1, 2], 0.3) == pytest.approx(0.0)
