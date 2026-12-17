"""Resample UTC M1 bars into H1, H4 and D1 bars.

Conventions (see docs/ARCHITECTURE.md):
- The index is the bar **open** time in UTC. A ``close_time`` column holds the instant the bar is
  complete, which is when a strategy may first see it.
- D1 and H4 bars are aligned to the FX day, which closes at 17:00 New York (DST-aware). One D1
  bar per trading day, with no Sunday stub. H4 bars start at 17:00, 21:00, 01:00 ... New York
  time, matching MT5 brokers on GMT+2/+3 server time.
- H1 bars are UTC clock hours. New York's offset is a whole number of hours, so they also align
  with New York hours.
- ``n_m1`` counts the M1 bars that went into each bar, so validation can flag thin bars.
"""

from __future__ import annotations

from typing import Literal

import pandas as pd

Timeframe = Literal["H1", "H4", "D1"]
_AGG = {"open": "first", "high": "max", "low": "min", "close": "last", "n_m1": "sum"}


def _fx_session_key(idx: pd.DatetimeIndex, tz: str, close_hour: int) -> pd.DatetimeIndex:
    """Map UTC timestamps to 'FX-day local time': NY local time shifted so the day starts at 0h.

    A bar at 17:00 NY maps to 00:00 of the *next* trading day.
    """
    local = idx.tz_convert(tz).tz_localize(None)
    return pd.DatetimeIndex(local + pd.Timedelta(hours=24 - close_hour))


def resample(
    m1: pd.DataFrame,
    tf: Timeframe,
    tz: str = "America/New_York",
    close_hour: int = 17,
) -> pd.DataFrame:
    """Resample an M1 (or finer-than-``tf``) OHLC frame (UTC index = bar open) into ``tf`` bars.

    If the input has ``n_m1`` it is summed; if it has a boolean ``filled`` column, the output
    gets ``n_filled`` (how many filled source bars went into each bar).
    """
    if m1.index.tz is None or str(m1.index.tz) != "UTC":
        raise ValueError("M1 index must be tz-aware UTC")
    df = m1[["open", "high", "low", "close"]].copy()
    # Finer bars that are already aggregated (e.g. patched H1) keep their own M1 counts.
    df["n_m1"] = m1.get("n_m1", 1)
    agg = dict(_AGG)
    if "filled" in m1:  # count of gap-filled source bars in each output bar
        df["n_filled"] = m1["filled"].astype(int)
        agg["n_filled"] = "sum"

    if tf == "H1":
        key = m1.index.floor("h")
        out = df.groupby(key).agg(agg)
        out.index = pd.DatetimeIndex(out.index, name="ts_utc")
        out["close_time"] = out.index + pd.Timedelta(hours=1)
        return out

    period_hours = 24 if tf == "D1" else 4
    shifted = _fx_session_key(m1.index, tz, close_hour)
    bucket = shifted.floor(f"{period_hours}h")
    out = df.groupby(bucket).agg(agg)
    # Convert bucket start (FX-day local) back to UTC. The bucket start in NY wall time is
    # bucket - (24 - close_hour)h. Converting via tz_localize handles DST correctly. FX-day
    # boundaries (17:00 NY) never fall in the 02:00-03:00 DST gap.
    starts_local = pd.DatetimeIndex(out.index) - pd.Timedelta(hours=24 - close_hour)
    starts_utc = starts_local.tz_localize(tz, ambiguous="NaT", nonexistent="NaT").tz_convert(
        "UTC"
    )
    if starts_utc.isna().any():
        # H4 bucket starts at 01:00 NY can be ambiguous on the autumn DST change; resolve by
        # taking the earliest M1 timestamp in the bucket instead.
        first_ts = m1.index.to_series().groupby(bucket.values).min()
        starts_utc = starts_utc.where(~starts_utc.isna(), pd.DatetimeIndex(first_ts.values))
    out.index = pd.DatetimeIndex(starts_utc, name="ts_utc")
    ends_local = pd.DatetimeIndex(starts_local) + pd.Timedelta(hours=period_hours)
    out["close_time"] = (
        ends_local.tz_localize(tz, ambiguous=True, nonexistent="shift_forward").tz_convert("UTC")
    )
    if tf == "D1":
        out["fx_date"] = (pd.DatetimeIndex(out.index.tz_convert(tz).tz_localize(None))
                          + pd.Timedelta(hours=24 - close_hour)).normalize().date
    return out
