"""AUD conversion: hand-computed values and the no-lookahead as-of rule."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from tradealgo.fx.convert import AudConverter


def _bars(opens: list[str], closes: list[float]) -> pd.DataFrame:
    idx = pd.DatetimeIndex(pd.to_datetime(opens, utc=True), name="ts_utc")
    return pd.DataFrame({"close": closes, "close_time": idx + pd.Timedelta(hours=1)}, index=idx)


AUD = _bars(["2024-01-02 10:00", "2024-01-02 11:00"], [0.6400, 0.6500])
JPY = _bars(["2024-01-02 10:00", "2024-01-02 11:00"], [150.0, 160.0])
FX = AudConverter(AUD, JPY)


def test_usd_and_jpy_to_aud_hand_computed() -> None:
    t = pd.Timestamp("2024-01-02 11:30", tz="UTC")  # only the 10:00 bar has closed (11:00)
    assert FX.to_aud(64.0, "USD", t)[0] == pytest.approx(100.0)
    assert FX.to_aud(15_000.0, "JPY", t)[0] == pytest.approx(15_000 / 150 / 0.64)
    assert FX.to_aud(5.0, "AUD", t) == pytest.approx(5.0)


def test_rate_uses_only_closed_bars() -> None:
    # At exactly 12:00 the 11:00 bar has closed; one second earlier it had not.
    assert FX.rate("AUDUSD", pd.Timestamp("2024-01-02 11:59:59", tz="UTC"))[0] == 0.64
    assert FX.rate("AUDUSD", pd.Timestamp("2024-01-02 12:00", tz="UTC"))[0] == 0.65
    assert np.isnan(FX.rate("AUDUSD", pd.Timestamp("2024-01-02 10:30", tz="UTC"))[0])


def test_aud_per_point_matches_mt5_tick_value_formula() -> None:
    t = pd.Timestamp("2024-01-02 11:30", tz="UTC")
    # EURUSD: 100,000 x 0.00001 = 1 USD per point -> 1 / 0.64 AUD
    assert FX.aud_per_point_per_lot(100_000, 1e-5, "USD", t)[0] == pytest.approx(1 / 0.64)
    # USDJPY: 100,000 x 0.001 = 100 JPY per point -> 100 / 150 / 0.64 AUD
    assert FX.aud_per_point_per_lot(100_000, 1e-3, "JPY", t)[0] == pytest.approx(100 / 150 / 0.64)


def test_vectorised_lookup() -> None:
    ts = pd.DatetimeIndex(["2024-01-02 11:30", "2024-01-02 12:30"], tz="UTC")
    assert list(FX.rate("USDJPY", ts)) == [150.0, 160.0]


def test_microsecond_stored_times_do_not_leak() -> None:
    """Regression: close_time stored as datetime64[us] must compare correctly with ns."""
    aud = AUD.copy()
    aud["close_time"] = aud["close_time"].dt.as_unit("us")
    fx = AudConverter(aud, JPY)
    assert fx.rate("AUDUSD", pd.Timestamp("2024-01-02 11:59:59", tz="UTC"))[0] == 0.64
    ts = pd.DatetimeIndex(["2024-01-02 11:59:59"], tz="UTC").as_unit("us")
    assert fx.rate("AUDUSD", ts)[0] == 0.64
