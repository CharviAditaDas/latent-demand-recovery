import numpy as np
import pytest

from ldr.data.splits import complete_origins, derive_split
from ldr.forecasting import features as FF


def _inputs(n=20, d=97, seed=0):
    rng = np.random.default_rng(seed)
    so = rng.integers(0, 17, (n, d)).astype(np.float32)
    return FF.ForecastInputs(
        so_hours=so, observable=so == 0, discount=rng.random((n, d)).astype(np.float32),
        activity=rng.integers(0, 2, (n, d)).astype(np.float32), holiday=rng.integers(0, 2, (n, d)).astype(np.float32),
        dow=(np.arange(d) % 7).astype(np.int8), city=np.arange(n) % 3, category=np.arange(n) % 4,
        store=np.arange(n), product=np.arange(n),
    ), rng.gamma(2, 1, (n, d))


@pytest.mark.parametrize("h", [1, 3, 7])
def test_features_at_origin_ignore_future(h):
    inp, sig = _inputs()
    T = 40
    X = FF.build(sig, inp, [T], h)
    sig2 = sig.copy()
    sig2[:, T + 1 :] *= 5
    inp2 = FF.ForecastInputs(**{**inp.__dict__})
    inp2.so_hours = inp.so_hours.copy()
    inp2.so_hours[:, T + 1 :] = 16
    inp2.discount = inp.discount.copy()
    inp2.discount[:, T + 1 :] = 0.1
    inp2.activity = inp.activity.copy()
    inp2.activity[:, T + 1 :] = 1
    X2 = FF.build(sig2, inp2, [T], h)
    np.testing.assert_array_equal(X, X2)


def test_only_target_calendar_comes_from_the_future():
    inp, sig = _inputs()
    T, h = 40, 2
    X = FF.build(sig, inp, [T], h)
    inp.holiday = inp.holiday.copy()
    inp.holiday[:, T + h] = 1 - inp.holiday[:, T + h]
    X2 = FF.build(sig, inp, [T], h)
    diff = np.flatnonzero((X != X2).any(0))
    assert [FF.FEATURES[i] for i in diff] == ["target_holiday"]


def test_pipelines_share_every_non_signal_feature():
    inp, raw = _inputs()
    rec = raw * 1.3 + 0.1
    Xa = FF.build(raw, inp, [30, 35], 1)
    Xb = FF.build(rec, inp, [30, 35], 1)
    signal_cols = {i for i, f in enumerate(FF.FEATURES) if f.startswith(("lag_", "roll_"))}
    for j in range(len(FF.FEATURES)):
        if j not in signal_cols:
            np.testing.assert_array_equal(Xa[:, j], Xb[:, j])


def test_origin_requires_history():
    inp, sig = _inputs()
    with pytest.raises(ValueError):
        FF.build(sig, inp, [10], 1)


def test_split_boundaries_and_complete_origins():
    from datetime import date, timedelta

    d0 = date(2024, 3, 28)
    s = derive_split([d0 + timedelta(i) for i in range(90)], [d0 + timedelta(i) for i in range(90, 97)])
    assert s.train == (0, 55) and s.validation == (56, 69) and s.internal_test == (70, 89) and s.external == (90, 96)
    assert s.dates()["EXTERNAL"]["first_date"] == "2024-06-26"
    assert complete_origins(56, 69) == list(range(55, 63))
    assert complete_origins(70, 89) == list(range(69, 83))
    assert complete_origins(90, 96) == [89]
    for T in complete_origins(70, 89):
        assert all(70 <= T + h <= 89 for h in range(1, 8))
    with pytest.raises(ValueError):
        derive_split([d0 + timedelta(i) for i in range(89)], [d0 + timedelta(i) for i in range(90, 97)])
