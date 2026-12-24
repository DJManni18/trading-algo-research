"""Real close times and point-in-time access across markets (pre-registration Addendum C5).

Each D1 bar is processed at its real close: 17:00 New York, except bars of markets listed in
``old_close_utc_until`` dated up to that date, which close at 00:00 UTC the next day. A decision
taken at time ``t`` for any market may use another market's bar, or a conversion rate, only if
that bar's real close is at or before ``t``.
"""

from __future__ import annotations

import pandas as pd

from tradealgo.studies import StudyConfig


class LookaheadError(RuntimeError):
    """A decision used a bar that closed after the decision time."""


def real_close_utc(name: str, days: pd.Series, cfg: StudyConfig) -> pd.Series:
    """UTC timestamp at which each bar (by trading date) really closed."""
    d = pd.to_datetime(pd.Series(days)).dt.tz_localize(None)
    ny = (d + pd.Timedelta(hours=17)).dt.tz_localize("America/New_York").dt.tz_convert("UTC")
    until = cfg.old_close_utc_until.get(name)
    if until is None:
        return ny
    old = (d + pd.Timedelta(days=1)).dt.tz_localize("UTC")
    return old.where(d <= pd.Timestamp(until), ny)


def known_at(frames: dict[str, pd.DataFrame], t: pd.Timestamp) -> dict[str, pd.Series]:
    """Latest bar of each frame whose ``close_utc`` is at or before ``t`` (frames sorted)."""
    out = {}
    for name, f in frames.items():
        seen = f[f["close_utc"] <= t]
        if not seen.empty:
            out[name] = seen.iloc[-1]
    return out


def check_point_in_time(used: dict[str, pd.Timestamp], t: pd.Timestamp) -> None:
    """Raise if any bar used for a decision at ``t`` closed after ``t``."""
    late = {k: v for k, v in used.items() if v > t}
    if late:
        raise LookaheadError(f"decision at {t} used bars closing later: {late}")


def session_open_utc(days: pd.Series, open_hours_ny: list[int]) -> pd.Series:
    """Real session open of each bar (Addendum H1): the market's B2 opening hour, New York time,
    on the calendar day before the bar's trading date; the later hour when two are listed
    (hour-bucket start). The engine never places an open before the previous close."""
    h = max(open_hours_ny)
    if not 17 <= h <= 23:
        raise ValueError(f"open hour {h} must lie after the 17:00 NY day boundary")
    d = pd.to_datetime(pd.Series(days)).dt.tz_localize(None) - pd.Timedelta(days=1)
    return (d + pd.Timedelta(hours=h)).dt.tz_localize("America/New_York").dt.tz_convert("UTC")
