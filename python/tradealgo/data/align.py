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


def best_lag(a: pd.Series, b: pd.Series, max_lag: int = 120) -> tuple[int, float]:
    """Lag (minutes) to apply to ``b`` that best matches ``a``, by correlation of 1-min returns.

    A positive lag means ``b``'s timestamps are *late* (b at t+lag matches a at t).
    """
    ra = np.log(a).diff()
    rb = np.log(b).diff()
    best = (0, -np.inf)
    for lag in range(-max_lag, max_lag + 1):
        shifted = rb.copy()
        shifted.index = shifted.index - pd.Timedelta(minutes=lag)
        joined = pd.concat([ra, shifted], axis=1, join="inner").dropna()
        if len(joined) < 100:
            continue
        c = joined.iloc[:, 0].corr(joined.iloc[:, 1])
        if c > best[1]:
            best = (lag, float(c))
    return best


def monthly_lags(a: pd.Series, b: pd.Series, max_lag: int = 120) -> pd.DataFrame:
    """``best_lag`` per calendar month over the overlap of the two series."""
    lo, hi = max(a.index[0], b.index[0]), min(a.index[-1], b.index[-1])
    a, b = a.loc[lo:hi], b.loc[lo:hi]
    rows = []
    for month, a_m in a.groupby(a.index.to_period("M")):
        b_m = b[b.index.to_period("M") == month]
        if len(a_m) < 1000 or len(b_m) < 1000:
            continue
        lag, corr = best_lag(a_m, b_m, max_lag)
        rows.append({"month": str(month), "lag_min": lag, "corr": round(corr, 3)})
    return pd.DataFrame(rows)


def price_offsets(a: pd.Series, b: pd.Series, pip: float) -> dict[str, float]:
    """Distribution of (b - a) close differences in pips over exactly matching timestamps."""
    j = pd.concat([a.rename("a"), b.rename("b")], axis=1, join="inner").dropna()
    d = (j["b"] - j["a"]) / pip
    return {
        "matched_bars": len(j),
        "median_pips": round(float(d.median()), 3),
        "mean_pips": round(float(d.mean()), 3),
        "p05_pips": round(float(d.quantile(0.05)), 3),
        "p95_pips": round(float(d.quantile(0.95)), 3),
        "share_abs_gt_5pips": round(float((d.abs() > 5).mean()), 4),
    }
