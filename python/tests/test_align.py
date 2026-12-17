"""Tests for source alignment checks."""

from __future__ import annotations

import numpy as np
import pandas as pd

from tradealgo.data.align import best_lag, monthly_lags, price_offsets


def _walk(n: int, seed: int = 1, start: str = "2023-01-02") -> pd.Series:
    rng = np.random.default_rng(seed)
    idx = pd.date_range(start, periods=n, freq="1min", tz="UTC")
    return pd.Series(1.1 * np.exp(np.cumsum(rng.normal(0, 1e-4, n))), index=idx)


def test_best_lag_zero_for_identical() -> None:
    a = _walk(3000)
    assert best_lag(a, a, max_lag=10)[0] == 0


def test_best_lag_detects_late_source() -> None:
    a = _walk(3000)
    b = a.copy()
    b.index = b.index + pd.Timedelta(minutes=60)   # b is stamped one hour late
    assert best_lag(a, b, max_lag=90)[0] == 60


def test_monthly_lags_reports_per_month() -> None:
    a = _walk(60 * 24 * 40, start="2023-01-01")
    out = monthly_lags(a, a, max_lag=5)
    assert set(out["lag_min"]) == {0}
    assert list(out["month"]) == ["2023-01", "2023-02"]


def test_price_offsets_in_pips() -> None:
    a = _walk(500)
    b = a + 0.00002   # +0.2 pip
    res = price_offsets(a, b, pip=0.0001)
    assert res["median_pips"] == 0.2 and res["matched_bars"] == 500


def test_duplicate_timestamps_are_tolerated():
    import numpy as np
    import pandas as pd

    from tradealgo.data.align import best_lag, price_offsets

    idx = pd.date_range("2024-01-02", periods=500, freq="min", tz="UTC")
    rng = np.random.default_rng(0)
    a = pd.Series(1.1 + rng.normal(0, 1e-4, 500).cumsum(), index=idx)
    dup = pd.concat([a, a.iloc[[10]]]).sort_index()  # one repeated timestamp
    assert best_lag(dup, a, max_lag=5)[0] == 0
    assert price_offsets(dup, a, 1e-5)["matched_bars"] == 500
