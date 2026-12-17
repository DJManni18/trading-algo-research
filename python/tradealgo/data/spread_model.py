"""Broker spread profile from bid/ask ticks (Phase 2 data step; the cost lookup is Phase 3).

Why ticks: MT5's per-bar ``spread`` column on Fusion Zero behaves like the bar's *minimum*
spread (EURUSD M1 median = 0 points, H1 column = 0 before 2022-2024), so it would understate
costs. Ticks carry the real bid and ask.

Pipeline:
1. ``minute_spreads``: ticks -> one row per minute with the mean, max and last spread and the
   tick count. Storing minutes instead of raw ticks keeps months of data small.
2. ``hour_of_week_profile``: minute rows -> one row per (weekday, hour) in ``profile_tz`` (New
   York, so the 17:00 rollover stays in a fixed slot across DST) with the median, mean and a
   high quantile of the per-minute mean spread.

Caveats (stated in the report): within a minute the mean is tick-weighted, not time-weighted;
minutes with no ticks are absent; the profile covers only the broker's tick window, so applying
it to 2010-2025 assumes today's spreads held then (older spreads were probably wider; the
+50%/+100% cost stress in Phase 5 covers part of this). News widening needs the event calendar
(Phase 4) and is not in this profile.
"""

from __future__ import annotations

import pandas as pd

DOW = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]


def minute_spreads(ticks: pd.DataFrame) -> pd.DataFrame:
    """Aggregate ticks (``bid``, ``ask``, UTC index) to per-minute spread stats (price units)."""
    if ticks.empty:
        return pd.DataFrame(columns=["mean", "max", "last", "n_ticks"])
    sp = (ticks["ask"] - ticks["bid"]).rename("spread")
    g = sp.groupby(sp.index.floor("min"))
    out = pd.DataFrame({"mean": g.mean(), "max": g.max(), "last": g.last(),
                        "n_ticks": g.size()})
    out.index.name = "ts_utc"
    return out


def hour_of_week_profile(minutes: pd.DataFrame, tz: str, high_q: float, min_minutes: int,
                         point: float) -> pd.DataFrame:
    """Spread by (weekday, hour) in ``tz`` from per-minute means, in price units and points."""
    local = minutes.index.tz_convert(tz)
    g = minutes["mean"].groupby([local.dayofweek.rename("dow"), local.hour.rename("hour")])
    prof = pd.DataFrame({
        "median": g.median(),
        "mean": g.mean(),
        f"q{round(high_q * 100)}": g.quantile(high_q),
        "n_minutes": g.size(),
    })
    for c in prof.columns.drop("n_minutes"):
        prof[f"{c}_pts"] = (prof[c] / point).round(2)
    prof["thin"] = prof["n_minutes"] < min_minutes
    return prof


def session_summary(minutes: pd.DataFrame, tz: str, point: float) -> pd.DataFrame:
    """Median and mean spread (points) for a few named windows, in ``tz`` local hours.

    The mean is the expected cost per fill; the median shows the typical quote (on raw accounts
    often 0) and hides the tail.
    """
    local = minutes.index.tz_convert(tz)
    h = local.hour
    windows = {
        "all": slice(None),
        "Asia (19-02 NY)": (h >= 19) | (h < 2),
        "London (03-08 NY)": (h >= 3) & (h < 8),
        "London/NY overlap (08-12 NY)": (h >= 8) & (h < 12),
        "NY afternoon (12-16 NY)": (h >= 12) & (h < 16),
        "Rollover (16:55-17:10 NY)": ((h == 16) & (local.minute >= 55))
        | ((h == 17) & (local.minute < 10)),
    }
    rows = {}
    for name, sel in windows.items():
        m = minutes["mean"] if isinstance(sel, slice) else minutes["mean"][sel]
        rows[name] = {"median_pts": round(float(m.median() / point), 2),
                      "mean_pts": round(float(m.mean() / point), 2)} if len(m) else {}
    return pd.DataFrame.from_dict(rows, orient="index")
