"""Tests for data validation checks."""

from __future__ import annotations

import numpy as np
import pandas as pd

from tradealgo.data.validate import (
    gaps,
    integrity,
    is_weekend,
    outliers,
    release_spike_check,
    summarise_tz_check,
)


def _flat(start: str, end: str, px: float = 1.0) -> pd.DataFrame:
    idx = pd.date_range(start, end, freq="1min", tz="UTC", inclusive="left")
    return pd.DataFrame({"open": px, "high": px, "low": px, "close": px}, index=idx)


def test_is_weekend_winter_and_summer() -> None:
    ts = pd.DatetimeIndex([
        "2023-01-06 21:59", "2023-01-06 22:00",   # Fri 16:59 / 17:00 EST
        "2023-01-08 21:59", "2023-01-08 22:00",   # Sun 16:59 / 17:00 EST
        "2023-07-07 20:59", "2023-07-07 21:00",   # Fri 16:59 / 17:00 EDT
        "2023-07-09 21:00",                        # Sun 17:00 EDT
    ], tz="UTC")
    assert is_weekend(ts).tolist() == [False, True, True, False, False, True, False]


def test_integrity_flags_bad_rows() -> None:
    df = _flat("2023-01-03 10:00", "2023-01-03 10:05")
    df.iloc[1, df.columns.get_loc("high")] = 0.5          # high below open/close and low
    df.iloc[2, df.columns.get_loc("close")] = -1          # non-positive
    res = integrity(df)
    assert res["high_below_open_or_close"] == 1
    assert res["high_below_low"] == 1
    assert res["non_positive"] == 1
    assert res["weekend_bars"] == 0


def test_gaps_ignores_weekend_and_finds_missing_run() -> None:
    # Mon-Fri week in winter, remove 90 minutes on Wednesday.
    df = _flat("2023-01-08 22:00", "2023-01-13 22:00")
    hole = (df.index >= "2023-01-11 12:00") & (df.index < "2023-01-11 13:30")
    rep = gaps(df[~hole])
    assert rep.largest_gaps.iloc[0]["minutes"] == 90
    assert rep.largest_gaps.iloc[0]["start_utc"] == pd.Timestamp("2023-01-11 12:00", tz="UTC")
    assert rep.gap_count_by_len["30-119 min"] == 1


def test_gaps_respects_daily_break() -> None:
    df = _flat("2023-01-09 00:00", "2023-01-10 00:00")
    brk = (df.index >= "2023-01-09 22:00") & (df.index < "2023-01-09 23:00")  # 17-18 EST
    rep = gaps(df[~brk], daily_break=(17, 18))
    assert rep.gap_count_by_len["30-119 min"] == 0


def test_outliers_detects_reverting_spike_not_genuine_move() -> None:
    rng = np.random.default_rng(0)
    n = 3000
    idx = pd.date_range("2023-01-03", periods=n, freq="1min", tz="UTC")
    c = 1.1 * np.exp(np.cumsum(rng.normal(0, 1e-4, n)))
    c[2000] *= 1.02                      # bad print: jumps and comes straight back
    c[2500:] *= 1.02                     # genuine level shift (news)
    df = pd.DataFrame({"open": c, "high": c, "low": c, "close": c}, index=idx)
    res = outliers(df, k=25)
    assert idx[2000] in res["spikes"].index
    assert idx[2500] in res["large_moves"].index
    assert idx[2500] not in res["spikes"].index


def test_release_spike_check_detects_dst_error() -> None:
    # Build data where a big move happens at 8:30 NY on two release days (one EST, one EDT).
    days = [pd.Timestamp("2023-01-06"), pd.Timestamp("2023-07-07")]
    frames = []
    for d in days:
        idx = pd.date_range(d + pd.Timedelta(hours=10), d + pd.Timedelta(hours=17),
                            freq="1min", tz="UTC", inclusive="left")
        frames.append(pd.DataFrame({"close": 1.0}, index=idx))
    df = pd.concat(frames)
    df.loc["2023-01-06 13:30", "close"] = 1.01   # 08:30 EST = 13:30 UTC  (correct)
    df.loc["2023-07-07 13:30", "close"] = 1.01   # should be 12:30 UTC in EDT -> 60 min late
    chk = release_spike_check(df, days, 8, 30)
    assert chk.set_index("ny_dst")["offset_min"].to_dict() == {False: 0, True: 60}
    s = summarise_tz_check(chk)
    assert s.loc[True, "plus_60"] == 1.0 and s.loc[False, "on_time"] == 1.0
