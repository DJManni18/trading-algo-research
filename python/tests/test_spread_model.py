"""Spread model: minute aggregation and hour-of-week profile in New York time."""

from __future__ import annotations

import pandas as pd
import pytest

from tradealgo.data.spread_model import hour_of_week_profile, minute_spreads


def _ticks(times: list[str], spreads: list[float]) -> pd.DataFrame:
    idx = pd.DatetimeIndex(pd.to_datetime(times, utc=True), name="ts_utc")
    bid = pd.Series(1.1, index=idx)
    return pd.DataFrame({"bid": bid, "ask": bid + pd.Series(spreads, index=idx)})


def test_minute_spreads_aggregates_per_minute() -> None:
    t = _ticks(["2026-07-01 12:00:05", "2026-07-01 12:00:40", "2026-07-01 12:01:10"],
               [0.00002, 0.00004, 0.00001])
    m = minute_spreads(t)
    assert list(m["n_ticks"]) == [2, 1]
    assert m["mean"].iloc[0] == pytest.approx(0.00003)
    assert m["max"].iloc[0] == pytest.approx(0.00004)
    assert m["last"].iloc[1] == pytest.approx(0.00001)


def test_profile_uses_new_york_hours_across_dst() -> None:
    # 21:00 UTC is 17:00 NY in summer (EDT) and 16:00 NY in winter (EST).
    t = _ticks(["2026-07-01 21:00:00", "2026-01-07 21:00:00"], [0.0001, 0.0002])
    prof = hour_of_week_profile(minute_spreads(t), "America/New_York", 0.9, 1, 1e-5)
    assert prof["median_pts"].loc[(2, 17)] == pytest.approx(10.0)  # Wed 17:00 NY (summer)
    assert prof["median_pts"].loc[(2, 16)] == pytest.approx(20.0)  # Wed 16:00 NY (winter)
    assert not prof["thin"].any()
