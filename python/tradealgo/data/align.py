"""Cross-check two price sources (e.g. HistData vs broker MT5) for timing and price alignment.

Two separate questions:
1. **Timing:** is one source shifted in time? For each month we find the lag (in minutes) that
   maximises the correlation of M1 returns. The right answer is 0 in every month. A lag of ±60
   in only half the year is the fingerprint of a DST-handling error.
2. **Price:** after aligning timestamps, how far apart are the closes? Sources differ by
   bid/mid/ask convention and by liquidity provider, so we report the median offset and the
   distribution, measured in the instrument's pip/point units.
"""

from __future__ import annotations

import numpy as np
import pandas as pd


def _dedup(s: pd.Series) -> pd.Series:
    """Drop repeated timestamps (keep first); HistData has a handful per instrument."""
    return s[~s.index.duplicated(keep="first")]


def _months(idx: pd.DatetimeIndex) -> pd.PeriodIndex:
    """Calendar month of each UTC timestamp."""
    return (idx.tz_convert(None) if idx.tz is not None else idx).to_period("M")


def best_lag(a: pd.Series, b: pd.Series, max_lag: int = 120, step: int = 1
             ) -> tuple[int, float]:
    """Lag (minutes) to apply to ``b`` that best matches ``a``, by correlation of bar returns.

    A positive lag means ``b``'s timestamps are *late* (b at t+lag matches a at t). ``step`` is
    the lag grid in minutes (60 for H1 bars, where only whole-hour lags can match).
    """
    ra = np.log(_dedup(a)).diff()
    rb = np.log(_dedup(b)).diff()
    best = (0, -np.inf)
    for lag in range(-max_lag, max_lag + 1, step):
        shifted = rb.copy()
        shifted.index = shifted.index - pd.Timedelta(minutes=lag)
        joined = pd.concat([ra, shifted], axis=1, join="inner").dropna()
        if len(joined) < 100:
            continue
        c = joined.iloc[:, 0].corr(joined.iloc[:, 1])
        if c > best[1]:
            best = (lag, float(c))
    return best


def monthly_lags(a: pd.Series, b: pd.Series, max_lag: int = 120, step: int = 1,
                 min_bars: int = 1000) -> pd.DataFrame:
    """``best_lag`` per calendar month over the overlap of the two series."""
    lo, hi = max(a.index[0], b.index[0]), min(a.index[-1], b.index[-1])
    a, b = _dedup(a.loc[lo:hi]), _dedup(b.loc[lo:hi])
    b_months = _months(b.index)
    rows = []
    for month, a_m in a.groupby(_months(a.index)):
        b_m = b[b_months == month]
        if len(a_m) < min_bars or len(b_m) < min_bars:
            continue
        lag, corr = best_lag(a_m, b_m, max_lag, step)
        rows.append({"month": str(month), "lag_min": lag, "corr": round(corr, 3)})
    return pd.DataFrame(rows)


def price_offsets(a: pd.Series, b: pd.Series, pip: float) -> dict[str, float]:
    """Distribution of (b - a) close differences in pips over exactly matching timestamps."""
    j = pd.concat([_dedup(a).rename("a"), _dedup(b).rename("b")], axis=1,
                  join="inner").dropna()
    d = (j["b"] - j["a"]) / pip
    return {
        "matched_bars": len(j),
        "median_pips": round(float(d.median()), 3),
        "mean_pips": round(float(d.mean()), 3),
        "p05_pips": round(float(d.quantile(0.05)), 3),
        "p95_pips": round(float(d.quantile(0.95)), 3),
        "share_abs_gt_5pips": round(float((d.abs() > 5).mean()), 4),
    }
