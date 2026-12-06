"""Data validation for M1 OHLC frames.

Checks: OHLC consistency, non-positive prices, conflicting duplicates, weekend bars, coverage
and gaps, outliers/bad prints, and an empirical timezone check against scheduled releases.

Every check returns plain data (dicts/DataFrames). Rendering to a report lives in
``validation_report.py``.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd

NY = "America/New_York"


# -- helpers -----------------------------------------------------------------------------------
def ny_local(idx: pd.DatetimeIndex) -> pd.DatetimeIndex:
    """UTC index → naive New York wall-clock times."""
    return idx.tz_convert(NY).tz_localize(None)


def is_weekend(idx: pd.DatetimeIndex, close_hour: int = 17) -> np.ndarray:
    """True for timestamps when the FX market is closed: Fri ≥17:00 NY to Sun <17:00 NY."""
    loc = ny_local(idx)
    dow, hour = loc.day_of_week, loc.hour
    return np.asarray(
        (dow == 5) | ((dow == 4) & (hour >= close_hour)) | ((dow == 6) & (hour < close_hour))
    )


# -- basic integrity ---------------------------------------------------------------------------
def integrity(df: pd.DataFrame) -> dict[str, int]:
    """Count rows that break basic OHLC rules."""
    o, h, low, c = (df[k] for k in ("open", "high", "low", "close"))
    return {
        "rows": len(df),
        "nan_rows": int(df[["open", "high", "low", "close"]].isna().any(axis=1).sum()),
        "non_positive": int((df[["open", "high", "low", "close"]] <= 0).any(axis=1).sum()),
        "high_below_open_or_close": int(((h < o) | (h < c)).sum()),
        "low_above_open_or_close": int(((low > o) | (low > c)).sum()),
        "high_below_low": int((h < low).sum()),
        "dup_timestamps": int(df.index.duplicated().sum()),
        "unsorted": int(not df.index.is_monotonic_increasing),
        "weekend_bars": int(is_weekend(df.index).sum()),
    }


# -- coverage and gaps -------------------------------------------------------------------------
@dataclass
class GapReport:
    coverage_by_year: pd.DataFrame
    largest_gaps: pd.DataFrame
    gap_count_by_len: dict[str, int] = field(default_factory=dict)


def gaps(
    df: pd.DataFrame,
    daily_break: tuple[int, int] | None = None,
    top_n: int = 15,
) -> GapReport:
    """Coverage and gaps during market hours.

    ``daily_break`` = (start_hour, end_hour) NY for instruments with a daily halt (CME metals/
    energy: (17, 18)); minutes inside it are not "expected".
    """
    start = df.index[0].floor("D")
    end = df.index[-1].ceil("D")
    full = pd.date_range(start, end, freq="1min", tz="UTC", inclusive="left")
    expected = ~is_weekend(full)
    if daily_break is not None:
        h = ny_local(full).hour
        expected &= ~((h >= daily_break[0]) & (h < daily_break[1]))
    exp_idx = full[expected]
    present = exp_idx.isin(df.index)

    by_year = pd.DataFrame({"year": exp_idx.year, "present": present})
    cov = by_year.groupby("year")["present"].agg(expected_min="size", present_min="sum")
    cov["coverage_pct"] = (100 * cov["present_min"] / cov["expected_min"]).round(2)

    # Runs of missing expected minutes.
    missing = exp_idx[~present]
    if len(missing) == 0:
        runs = pd.DataFrame(columns=["start_utc", "end_utc", "minutes"])
    else:
        # A new run starts where the gap to the previous missing *expected* minute is > 1 slot.
        pos = np.flatnonzero(~present)
        brk = np.flatnonzero(np.diff(pos) > 1) + 1
        starts = np.r_[0, brk]
        ends = np.r_[brk - 1, len(pos) - 1]
        runs = pd.DataFrame({
            "start_utc": missing[starts],
            "end_utc": missing[ends] + pd.Timedelta(minutes=1),
            "minutes": ends - starts + 1,
        })
    buckets = {
        "5-29 min": int(((runs.minutes >= 5) & (runs.minutes < 30)).sum()),
        "30-119 min": int(((runs.minutes >= 30) & (runs.minutes < 120)).sum()),
        "2-24 h": int(((runs.minutes >= 120) & (runs.minutes < 1440)).sum()),
        ">24 h": int((runs.minutes >= 1440).sum()),
    }
    largest = runs.sort_values("minutes", ascending=False).head(top_n).reset_index(drop=True)
    return GapReport(cov, largest, buckets)


# -- outliers / bad prints ---------------------------------------------------------------------
def outliers(df: pd.DataFrame, k: float = 25.0, window: int = 1440) -> dict[str, pd.DataFrame]:
    """Flag suspicious prices.

    - ``spikes``: a close-to-close move > k × robust scale that reverses by > k × scale in the
      very next bar (classic bad print).
    - ``large_moves``: one-bar moves > k × scale that do not reverse (may well be genuine news).
    - ``wick_spikes``: high or low further than k × scale from both the bar's open and close
      (a single bad tick inside a bar).
    The robust scale is the rolling median of |log return| over ``window`` bars.
    """
    c = df["close"]
    r = np.log(c).diff()
    scale = r.abs().rolling(window, min_periods=window // 4).median().shift(1)
    scale = scale.where(scale > 0)
    z = r / scale
    z_next = z.shift(-1)
    spike = (z.abs() > k) & (z_next.abs() > k) & (np.sign(z) != np.sign(z_next))
    large = (z.abs() > k) & ~spike & ~spike.shift(1, fill_value=False)

    body_hi = df[["open", "close"]].max(axis=1)
    body_lo = df[["open", "close"]].min(axis=1)
    lvl = scale * c
    wick = ((df["high"] - body_hi) > k * lvl) | ((body_lo - df["low"]) > k * lvl)

    def _tab(mask: pd.Series) -> pd.DataFrame:
        out = df.loc[mask.fillna(False), ["open", "high", "low", "close"]].copy()
        out["z"] = z[mask.fillna(False)].round(1)
        return out

    return {"spikes": _tab(spike), "large_moves": _tab(large), "wick_spikes": _tab(wick)}


# -- empirical timezone check ------------------------------------------------------------------
def first_fridays(start: pd.Timestamp, end: pd.Timestamp) -> list[pd.Timestamp]:
    """First Friday of each month (proxy for US NFP release days; a few exceptions exist)."""
    months = pd.date_range(start.normalize().tz_localize(None).replace(day=1),
                           end.tz_localize(None), freq="MS")
    out = []
    for m in months:
        d = m + pd.Timedelta(days=(4 - m.day_of_week) % 7)
        out.append(d)
    return out


def release_spike_check(
    df: pd.DataFrame,
    dates: list[pd.Timestamp],
    ny_hour: int,
    ny_minute: int,
    window_utc_hours: tuple[int, int] = (10, 17),
) -> pd.DataFrame:
    """For each release date, find the UTC minute with the largest |M1 return| inside a window,
    and compare it with the expected release time (NY wall clock → UTC, DST-aware).

    Returns one row per date: expected_utc, peak_utc, offset_min (peak - expected), ny_dst.
    If the data's timezone handling is right, offset_min clusters at 0 (or +1: the first bar
    *after* the release often carries the move) in BOTH DST and non-DST periods. A wrong fixed
    offset shows up as a constant ±60 min shift in one of the two groups.
    """
    r = np.log(df["close"]).diff().abs()
    rows = []
    for d in dates:
        day = pd.Timestamp(d).tz_localize(None).normalize()
        expected = (day + pd.Timedelta(hours=ny_hour, minutes=ny_minute)).tz_localize(NY)
        expected_utc = expected.tz_convert("UTC")
        lo = day.tz_localize("UTC") + pd.Timedelta(hours=window_utc_hours[0])
        hi = day.tz_localize("UTC") + pd.Timedelta(hours=window_utc_hours[1])
        seg = r.loc[lo:hi]
        if seg.dropna().empty:
            continue
        peak = seg.idxmax()
        rows.append({
            "date": day.date(),
            "ny_dst": bool(expected.dst() != pd.Timedelta(0)),
            "expected_utc": expected_utc,
            "peak_utc": peak,
            "offset_min": int((peak - expected_utc) / pd.Timedelta(minutes=1)),
        })
    return pd.DataFrame(rows)


def summarise_tz_check(chk: pd.DataFrame, tolerance_min: int = 2) -> pd.DataFrame:
    """Share of releases whose peak falls within ±tolerance of the expected minute, and the
    share at ±60 min (the signature of a DST error), split by NY DST state."""
    if chk.empty:
        return pd.DataFrame()
    g = chk.assign(
        on_time=chk.offset_min.abs() <= tolerance_min,
        plus_60=(chk.offset_min - 60).abs() <= tolerance_min,
        minus_60=(chk.offset_min + 60).abs() <= tolerance_min,
    ).groupby("ny_dst")
    out = g.agg(n=("offset_min", "size"), on_time=("on_time", "mean"),
                plus_60=("plus_60", "mean"), minus_60=("minus_60", "mean"),
                median_offset=("offset_min", "median"))
    return out.round(3)
