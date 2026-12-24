"""Independent-source cross-checks (pre-registration Addenda B6, C5, D1-D3).

All independent closes are taken at the Fusion bar's real close time (C5). Nothing here uses
Fusion prices to clean an independent file (D3).
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from tradealgo.strategy.indicators import atr

DAY_SHIFT = pd.Timedelta(hours=7)        # server day = New York time + 7 h (starts 17:00 NY)


def server_day(index: pd.DatetimeIndex) -> np.ndarray:
    return (index.tz_convert("America/New_York") + DAY_SHIFT).date


def clean_index_m1(m1: pd.DataFrame, bar_pct: float = 0.10, day_pct: float = 0.15,
                   lookback: int = 20) -> tuple[pd.DataFrame, pd.DataFrame]:
    """D3 cleaning rule, on the file's own prices only.

    Step 1: drop M1 bars whose open, high, low or close is more than ``bar_pct`` from that
    server day's median close. Step 2: drop whole days whose (cleaned) median close is more than
    ``day_pct`` from the median of the previous ``lookback`` clean days' medians (fewer if not
    yet available; the first day is kept). Returns (clean frame, removal log)."""
    day = pd.Series(server_day(m1.index), index=m1.index)
    med = m1["close"].groupby(day).transform("median")
    dev = m1[["open", "high", "low", "close"]].sub(med, axis=0).abs().div(med, axis=0)
    bad_bar = (dev > bar_pct).any(axis=1)
    kept = m1[~bad_bar]
    log = [{"day": d, "what": "bar", "n": int(n)}
           for d, n in day[bad_bar].value_counts().sort_index().items()]
    day_k = day[~bad_bar]
    day_med = kept["close"].groupby(day_k).median()
    clean_meds, bad_days = [], set()
    for d, m in day_med.items():
        if clean_meds:
            ref = float(np.median(clean_meds[-lookback:]))
            if abs(m / ref - 1) > day_pct:
                bad_days.add(d)
                log.append({"day": d, "what": "day", "n": int((day_k == d).sum())})
                continue
        clean_meds.append(m)
    out = kept[~day_k.isin(bad_days)]
    return out, pd.DataFrame(log, columns=["day", "what", "n"]).sort_values("day")


M1_BAR = pd.Timedelta(minutes=1)   # HistData M1 bars are stamped at their opening minute (H1)


def close_at(m1_close: pd.Series, t: pd.Series) -> tuple[np.ndarray, np.ndarray]:
    """Last independent close known at each time in ``t``: an M1 bar stamped ``s`` has closed
    at ``s + 1 min``, so only bars with ``s + 1 min <= t`` are used (H1). Also the position."""
    pos = m1_close.index.searchsorted(pd.DatetimeIndex(t) - M1_BAR, side="right") - 1
    vals = np.where(pos >= 0, m1_close.to_numpy()[np.clip(pos, 0, None)], np.nan)
    return vals, pos


def range_containment(fu: pd.DataFrame, m1: pd.DataFrame, max_atr: float = 0.25) -> pd.DataFrame:
    """D2(a): per Fusion bar (needs day, high, low, close, close_utc), the independent high/low
    over (previous real close, real close] must lie within Fusion's range +- ``max_atr`` x
    ATR(100). Days without independent bars are excluded (inside = NaN)."""
    fu = fu.sort_values("day").reset_index(drop=True).copy()
    fu["atr_prev"] = atr(fu["high"], fu["low"], fu["close"], 100).shift(1)
    edges = pd.DatetimeIndex(fu["close_utc"])
    # an M1 bar stamped s ends at s + 1 min; Fusion bar i covers (edge[i-1], edge[i]] (H1)
    which = edges.searchsorted(m1.index + M1_BAR, side="left")
    g = m1.groupby(which)
    hi, lo, n = g["high"].max(), g["low"].min(), g.size()
    fu["ind_high"] = hi.reindex(fu.index)
    fu["ind_low"] = lo.reindex(fu.index)
    fu["ind_n"] = n.reindex(fu.index).fillna(0).astype(int)
    ok_hi = fu["ind_high"] <= fu["high"] + max_atr * fu["atr_prev"]
    ok_lo = fu["ind_low"] >= fu["low"] - max_atr * fu["atr_prev"]
    usable = (fu["ind_n"] > 0) & fu["atr_prev"].notna()
    fu["inside"] = (ok_hi & ok_lo).where(usable)
    return fu


def block_return_corr(fu_close: pd.Series, ind_close: pd.Series,
                      block: int = 20) -> tuple[float, int]:
    """D2(b): correlation of log returns over non-overlapping ``block``-bar blocks, starting at
    the first bar. Both series are aligned on Fusion's bars."""
    idx = np.arange(0, len(fu_close), block)
    f = np.log(fu_close.to_numpy()[idx])
    i = np.log(ind_close.to_numpy()[idx])
    rf, ri = np.diff(f), np.diff(i)
    m = np.isfinite(rf) & np.isfinite(ri)
    return float(np.corrcoef(rf[m], ri[m])[0, 1]), int(m.sum())
