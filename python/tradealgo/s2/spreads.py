"""Study 2 spreads from the demo logger (B2, B9, Addendum M2/M4).

Spread of a market = the p90 of the logged spread (ask - bid, in MT5 points) in the first hour
after its session open (B2 hour, NY time, on the evening before each trading day), over the B9
window: the trading days Monday 2027-01-04 to Friday 2027-01-29 (the 4 weeks from 2027-01-04).
"""

from __future__ import annotations

from datetime import UTC, date, datetime
from pathlib import Path

import numpy as np
import pandas as pd

from tradealgo.s2.timing import session_open_utc

WINDOW_START, WINDOW_END = date(2027, 1, 4), date(2027, 1, 31)


def window_days(start: date = WINDOW_START, end: date = WINDOW_END) -> list[date]:
    """Monday-Friday trading days of the window (2027-01-04 .. 2027-01-29)."""
    return [d.date() for d in pd.bdate_range(start, end)]


def window_complete(log_dir: Path, now: datetime | None = None, start: date = WINDOW_START,
                    end: date = WINDOW_END) -> tuple[bool, list[str]]:
    """M4: complete when the current UTC time is after the window's last day and every weekday
    of the window has a log file. Returns (complete, reasons it is not)."""
    now = now or datetime.now(UTC)
    why = []
    if now.astimezone(UTC).date() <= end:
        why.append(f"the window runs to {end}; now is {now.astimezone(UTC):%Y-%m-%d %H:%M} UTC")
    missing = [str(d) for d in window_days(start, end) if not (log_dir / f"{d}.csv").exists()]
    if missing:
        why.append(f"no log file for {len(missing)} weekday(s): {', '.join(missing[:10])}")
    return not why, why


def opening_hour_p90(rows: pd.DataFrame, symbol: str, point: float, open_hours_ny: list[int],
                     days: list[date]) -> float:
    """p90 (linear) of (ask - bid) / point over rows of ``symbol`` whose time lies in
    [session open, session open + 1 h) of one of ``days``."""
    r = rows[rows["symbol"] == symbol]
    t = pd.to_datetime(r["ts_utc"], utc=True)
    opens = session_open_utc(pd.Series(days), open_hours_ny)
    keep = np.zeros(len(r), dtype=bool)
    for o in opens:
        keep |= ((t >= o) & (t < o + pd.Timedelta(hours=1))).to_numpy()
    sp = ((r["ask"] - r["bid"]) / point).to_numpy(float)[keep]
    if len(sp) == 0:
        raise ValueError(f"{symbol}: no logged rows in any opening hour of the window")
    return float(np.quantile(sp, 0.9))


def logger_p90(log_dir: Path, symbols: dict[str, str], points: dict[str, float],
               open_hours: dict[str, list[int]], days: list[date] | None = None
               ) -> dict[str, float]:
    """Spread points per market (name -> p90) from the daily log files in ``log_dir``."""
    days = days or window_days()
    lo = pd.Timestamp(days[0]) - pd.Timedelta(days=2)
    hi = pd.Timestamp(days[-1]) + pd.Timedelta(days=1)
    files = [f for f in sorted(log_dir.glob("*.csv"))
             if lo <= pd.Timestamp(f.stem) <= hi]
    rows = pd.concat([pd.read_csv(f, usecols=["ts_utc", "symbol", "bid", "ask"])
                      for f in files], ignore_index=True)
    return {m: opening_hour_p90(rows, sym, points[m], open_hours[m], days)
            for m, sym in symbols.items()}
