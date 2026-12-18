"""Resampling tests, including US DST transitions."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from tradealgo.data.resample import resample


def _m1(start: str, end: str) -> pd.DataFrame:
    idx = pd.date_range(start, end, freq="1min", tz="UTC", inclusive="left")
    px = np.arange(len(idx), dtype=float)
    return pd.DataFrame({"open": px, "high": px + 0.5, "low": px - 0.5, "close": px + 0.1},
                        index=idx)


def test_h1_ohlc_aggregation() -> None:
    m1 = _m1("2023-01-03 10:00", "2023-01-03 12:00")
    h1 = resample(m1, "H1")
    assert len(h1) == 2
    first = h1.iloc[0]
    assert first["open"] == 0 and first["close"] == pytest.approx(59.1)
    assert first["high"] == 59.5 and first["low"] == -0.5 and first["n_m1"] == 60
    assert h1["close_time"].iloc[0] == pd.Timestamp("2023-01-03 11:00", tz="UTC")


def test_d1_boundary_winter_is_22utc() -> None:
    # January: NY = EST (UTC-5), so 17:00 NY = 22:00 UTC.
    m1 = _m1("2023-01-03 21:00", "2023-01-03 23:00")
    d1 = resample(m1, "D1")
    assert list(d1.index) == [pd.Timestamp("2023-01-02 22:00", tz="UTC"),
                              pd.Timestamp("2023-01-03 22:00", tz="UTC")]
    assert d1["n_m1"].tolist() == [60, 60]
    assert d1["close_time"].iloc[0] == pd.Timestamp("2023-01-03 22:00", tz="UTC")


def test_d1_boundary_summer_is_21utc() -> None:
    # July: NY = EDT (UTC-4), so 17:00 NY = 21:00 UTC.
    m1 = _m1("2023-07-05 20:00", "2023-07-05 22:00")
    d1 = resample(m1, "D1")
    assert d1.index[1] == pd.Timestamp("2023-07-05 21:00", tz="UTC")
    assert d1["n_m1"].tolist() == [60, 60]


def test_d1_across_spring_dst_change() -> None:
    # US DST began Sun 2023-03-12 (02:00 NY). Friday 03-10 closes 17:00 EST = 22:00 UTC; the
    # market reopens Sun 17:00 EDT = 21:00 UTC; Monday 03-13 closes 21:00 UTC.
    m1 = pd.concat([_m1("2023-03-10 21:30", "2023-03-10 22:00"),   # Fri, before close
                    _m1("2023-03-12 21:00", "2023-03-12 21:30"),   # Sun reopen
                    _m1("2023-03-13 20:30", "2023-03-13 21:30")])  # Mon close, Tue start
    d1 = resample(m1, "D1")
    assert list(d1.index) == [pd.Timestamp("2023-03-09 22:00", tz="UTC"),   # Fri FX day
                              pd.Timestamp("2023-03-12 21:00", tz="UTC"),   # Mon FX day
                              pd.Timestamp("2023-03-13 21:00", tz="UTC")]   # Tue FX day
    assert d1["n_m1"].tolist() == [30, 60, 30]
    assert [str(d) for d in d1["fx_date"]] == ["2023-03-10", "2023-03-13", "2023-03-14"]
    assert d1["close_time"].iloc[0] == pd.Timestamp("2023-03-10 22:00", tz="UTC")
    assert d1["close_time"].iloc[1] == pd.Timestamp("2023-03-13 21:00", tz="UTC")


def test_d1_one_bar_per_weekday_no_sunday_stub() -> None:
    # Sunday open (22:00 UTC winter) through Friday close: exactly 5 D1 bars.
    m1 = _m1("2023-01-08 22:00", "2023-01-13 22:00")
    d1 = resample(m1, "D1")
    assert len(d1) == 5
    assert [str(d) for d in d1["fx_date"]] == ["2023-01-09", "2023-01-10", "2023-01-11",
                                               "2023-01-12", "2023-01-13"]


def test_h4_aligned_to_ny_close() -> None:
    m1 = _m1("2023-01-03 22:00", "2023-01-04 06:00")  # winter
    h4 = resample(m1, "H4")
    assert list(h4.index) == [pd.Timestamp("2023-01-03 22:00", tz="UTC"),
                              pd.Timestamp("2023-01-04 02:00", tz="UTC")]
    assert h4["n_m1"].tolist() == [240, 240]


def test_close_time_never_before_last_m1() -> None:
    m1 = _m1("2023-03-08 00:00", "2023-03-16 00:00")
    for tf in ("H1", "H4", "D1"):
        bars = resample(m1, tf)
        pos = bars.index.searchsorted(m1.index, side="right") - 1
        last_m1_in_bar = pd.Series(m1.index, index=pos).groupby(level=0).max()
        close = bars["close_time"].reset_index(drop=True)
        assert (close >= last_m1_in_bar + pd.Timedelta(minutes=1)).all(), tf


def test_rejects_naive_index() -> None:
    m1 = _m1("2023-01-03 10:00", "2023-01-03 11:00")
    m1.index = m1.index.tz_localize(None)
    with pytest.raises(ValueError):
        resample(m1, "H1")


def test_h4_aligned_to_ny_close_in_summer_and_across_dst() -> None:
    """Pre-unblinding review: H4 was only tested in winter. July: 17:00 NY = 21:00 UTC."""
    h4 = resample(_m1("2023-07-04 21:00", "2023-07-05 05:00"), "H4")
    assert list(h4.index) == [pd.Timestamp("2023-07-04 21:00", tz="UTC"),
                              pd.Timestamp("2023-07-05 01:00", tz="UTC")]
    # Across the US spring change (Sun 2023-03-12): Friday on EST grid, Monday on EDT grid
    fri = resample(_m1("2023-03-10 18:00", "2023-03-10 22:00"), "H4")
    mon = resample(_m1("2023-03-13 17:00", "2023-03-13 21:00"), "H4")
    assert fri.index[0] == pd.Timestamp("2023-03-10 18:00", tz="UTC")   # 13:00 EST
    assert mon.index[0] == pd.Timestamp("2023-03-13 17:00", tz="UTC")   # 13:00 EDT
    for b in (h4, fri, mon):
        ny = b.index.tz_convert("America/New_York").hour
        assert set(ny) <= {1, 5, 9, 13, 17, 21}


def test_n_filled_counts_filled_source_bars() -> None:
    """Pre-unblinding review: n_filled feeds the D1 regression check; sum, not max."""
    m1 = _m1("2023-01-03 22:00", "2023-01-04 22:00")
    h1 = resample(m1, "H1")
    h1["filled"] = False
    h1.iloc[[3, 4, 10], h1.columns.get_loc("filled")] = True
    d1 = resample(h1, "D1")
    assert d1["n_filled"].tolist() == [3]
