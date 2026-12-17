"""Holdout guard: research loads stop at holdout_start; holdout loads stop at holdout_end."""

from __future__ import annotations

from datetime import date

import pandas as pd
import pytest

from tradealgo.config import History
from tradealgo.data.loader import HoldoutError, guard

H = History(start=date(2010, 1, 1), holdout_start=date(2025, 1, 1),
            holdout_end=date(2026, 11, 30))


def _bars(start: str, end: str, freq: str = "h") -> pd.DataFrame:
    idx = pd.date_range(start, end, freq=freq, tz="UTC", name="ts_utc")
    step = pd.Timedelta(hours=24 if freq == "D" else 1)
    return pd.DataFrame({"close": 1.0, "close_time": idx + step}, index=idx)


def test_research_load_stops_before_holdout() -> None:
    out = guard(_bars("2024-12-31 20:00", "2025-01-01 03:00"), H)
    assert out["close_time"].max() == pd.Timestamp("2025-01-01", tz="UTC")
    assert out.index.max() == pd.Timestamp("2024-12-31 23:00", tz="UTC")


def test_bar_straddling_holdout_start_is_excluded() -> None:
    # A D1 bar opening 2024-12-31 22:00 UTC closes inside the holdout: excluded.
    bars = pd.DataFrame({"close": [1.0], "close_time": [pd.Timestamp("2025-01-01 22:00",
                                                                     tz="UTC")]},
                        index=pd.DatetimeIndex([pd.Timestamp("2024-12-31 22:00", tz="UTC")]))
    assert guard(bars, H).empty


def test_requesting_holdout_without_flag_raises() -> None:
    with pytest.raises(HoldoutError):
        guard(_bars("2024-12-30", "2025-01-03"), H, until=pd.Timestamp("2025-06-01", tz="UTC"))


def test_holdout_load_never_returns_demo_forward_data() -> None:
    out = guard(_bars("2026-11-30 20:00", "2026-12-01 05:00"), H, holdout=True)
    assert out["close_time"].max() == pd.Timestamp("2026-12-01", tz="UTC")


def test_unlocked_holdout_raises() -> None:
    with pytest.raises(HoldoutError):
        guard(_bars("2024-01-01", "2024-01-02"), History(start=date(2010, 1, 1)))


def test_holdout_refused_while_blockers_remain() -> None:
    h = History(start=date(2010, 1, 1), holdout_start=date(2025, 1, 1),
                holdout_end=date(2026, 11, 30), holdout_open_blockers=["tail data missing"])
    bars = _bars("2024-12-31", "2025-01-02")
    assert not guard(bars, h).empty  # research loads still work
    with pytest.raises(HoldoutError, match="tail data missing"):
        guard(bars, h, holdout=True)
