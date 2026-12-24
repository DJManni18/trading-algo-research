"""Contract rolls for XTIUSD and XNGUSD from EIA contract 1 and 2 settlements (Addendum I2).

No daily weights are fitted (I1): the 14:30 settlement vs 17:00 close timing noise would be
removed as if it were roll gap. Instead:

1. Measure each classifiable roll (G1: |C2 - C1| >= 0.5 ATR, a switch exists): its window starts
   on the first day w = (Fusion - C1) / (C2 - C1) > ``w_start`` and ends on the first day
   w >= ``w_end``, both in business days before the roll's expiry.
2. Per market and year, use the median start and end of that year's classifiable rolls; with
   fewer than ``min_rolls_per_year``, the market's all-years median. XNGUSD up to
   ``gas_expiry_jump_until`` keeps its expiry-day jump (window = the expiry day).
3. Every roll (every monthly expiry) is spread evenly across its window: each Fusion day in the
   window removes 1/n x that day's C2 - C1. Stress versions put the roll's whole removed amount
   on the window's first or last day (H4 CHANGE THRESHOLD).
The removed amounts become additive back-adjustment offsets (``rolls.offsets_from_removed``).
XTIUSD stress versions (J4, ``stress_removals``): the whole roll on the business day
``early_bd`` (17) before expiry, or ``late_bd`` (1) before it, removing that day's C2 - C1;
``late_override`` fixes the late day for named expiries (May 2020: 2020-04-08, Addendum L1).
Parameters: ``eia`` in config/studies/s2/rolls.yaml.
"""

from __future__ import annotations

from datetime import date
from itertools import pairwise
from pathlib import Path

import holidays
import numpy as np
import pandas as pd

from tradealgo.strategy.indicators import atr

VARIANTS = ("even", "first_day", "last_day")


def business_days(first_year: int = 2009, last_year: int = 2025) -> pd.DatetimeIndex:
    """NYSE business days (as G1)."""
    nyse = holidays.financial_holidays("NYSE", years=range(first_year, last_year + 1))
    bd = pd.bdate_range(f"{first_year}-01-01", f"{last_year}-12-31")
    return bd[~bd.isin(pd.to_datetime(list(nyse.keys())))]


def expiries(market: str, bd: pd.DatetimeIndex, first_year: int = 2010,
             last_year: int = 2024) -> list[date]:
    """WTI: 3 business days before the 25th (or the business day before it). Henry Hub: the
    third-last business day of the month before delivery (G1/E3)."""
    out = []
    for m in pd.date_range(f"{first_year}-01-01", f"{last_year}-12-01", freq="MS"):
        if market == "XTIUSD":
            t25 = m + pd.Timedelta(days=24)
            ref = t25 if t25 in bd else bd[bd < t25][-1]
            e = bd[bd < ref][-3]
        else:
            e = bd[bd < m + pd.offsets.MonthBegin(1)][-3]
        out.append(e.date())
    return out


def read_eia(path: Path) -> pd.Series:
    x = pd.read_excel(path, "Data 1", skiprows=2)
    x.columns = ["date", "settle"]
    x = x.dropna()
    return x.set_index(x["date"].dt.date)["settle"].astype(float)


def frame(fusion: pd.DataFrame, cl1: pd.Series, cl2: pd.Series, end: date) -> pd.DataFrame:
    """Fusion days (<= ``end``) with close, ATR at the previous close, and C1/C2 settlements
    (forward-filled over days EIA has no settlement)."""
    f = fusion.sort_values("day").reset_index(drop=True)
    f = f.assign(atr_prev=atr(f["high"], f["low"], f["close"], 100).shift(1)).set_index("day")
    f = f[f.index <= end]
    e = pd.concat({"cl1": cl1, "cl2": cl2}, axis=1).sort_index()
    e = e[e.index <= end]
    d = f.join(e, how="left")
    d[["cl1", "cl2"]] = d[["cl1", "cl2"]].ffill()
    return d


def _bdays_before(x: date, expiry: date, bd: pd.DatetimeIndex) -> int:
    return int(((bd.date > x) & (bd.date <= expiry)).sum())


def measure(d: pd.DataFrame, exp: list[date], bd: pd.DatetimeIndex, prm: dict) -> pd.DataFrame:
    """One row per roll cycle (a, b] with b = expiry: classification (G1) and, for classifiable
    rolls, window start/end in business days before expiry."""
    rows = []
    days = d.index
    for a, b in pairwise(exp):
        c = d[(days > a) & (days <= b)].dropna(subset=["cl1", "cl2", "atr_prev"])
        if len(c) < 5:
            continue
        g = (c["cl2"] - c["cl1"]) / c["atr_prev"]
        w = ((c["close"] - c["cl1"]) / (c["cl2"] - c["cl1"])).where(
            g.abs() >= prm["classify_gap_atr"])
        sw = next((c.index[i] for i in range(1, len(c)) if pd.notna(w.iloc[i])
                   and w.iloc[i] >= 0.5 and pd.notna(w.iloc[i - 1]) and w.iloc[i - 1] < 0.5),
                  None)
        mid = (w > 0.25) & (w < 0.75)
        kind = "unclassifiable"
        if sw is not None and w.notna().any():
            run = (mid & mid.shift(1, fill_value=False)).any()
            kind = "blend" if run else ("jump" if mid.sum() <= 1 else "unclear")
        start = next((x for x, v in w.items() if pd.notna(v) and v > prm["w_start"]), None)
        end = next((x for x, v in w.items() if start is not None and x >= start
                    and pd.notna(v) and v >= prm["w_end"]), None)
        ok = kind != "unclassifiable" and start is not None and end is not None
        rows.append({"expiry": b, "year": b.year, "kind": kind, "classifiable": ok,
                     "start_bd": _bdays_before(start, b, bd) if ok else np.nan,
                     "end_bd": _bdays_before(end, b, bd) if ok else np.nan})
    return pd.DataFrame(rows)


def window_table(cyc: pd.DataFrame, market: str, years: list[int], prm: dict) -> pd.DataFrame:
    """Per year: window start/end (business days before expiry) and its source."""
    cl = cyc[cyc["classifiable"]]
    all_s, all_e = float(cl["start_bd"].median()), float(cl["end_bd"].median())
    out = []
    for y in years:
        if market == "XNGUSD" and y <= prm["gas_expiry_jump_until"]:
            out.append((y, 0, 0, "gas expiry-day jump", int((cl["year"] == y).sum())))
            continue
        k = cl[cl["year"] == y]
        if len(k) >= prm["min_rolls_per_year"]:
            s, e, src = float(k["start_bd"].median()), float(k["end_bd"].median()), "year median"
        else:
            s, e, src = all_s, all_e, "all-years median"
        s_i, e_i = int(np.ceil(s)), int(np.floor(e))          # whole business days, start >= end
        out.append((y, max(s_i, e_i), min(s_i, e_i), src, len(k)))
    return pd.DataFrame(out, columns=["year", "start_bd", "end_bd", "source", "n_classifiable"])


def removals(d: pd.DataFrame, exp: list[date], table: pd.DataFrame, bd: pd.DatetimeIndex,
             variant: str = "even") -> tuple[pd.Series, pd.DataFrame]:
    """Removed amount per Fusion day (price units) and a per-roll report (removed and raw gap
    in ATR). ``variant``: even (official), first_day or last_day (stress)."""
    if variant not in VARIANTS:
        raise ValueError(variant)
    rem = pd.Series(0.0, index=d.index)
    tab = table.set_index("year")
    bdl = list(bd.date)
    gap = d["cl2"] - d["cl1"]
    rep = []
    for b in exp:
        if b.year not in tab.index or b not in set(bdl):
            continue
        k = bdl.index(b)
        w0 = bdl[k - int(tab.loc[b.year, "start_bd"])]
        w1 = bdl[k - int(tab.loc[b.year, "end_bd"])]
        days = [x for x in d.index if w0 <= x <= w1]
        if not days:
            later = [x for x in d.index if x >= w1]
            if not later:
                continue
            days = later[:1]
        n = len(days)
        if w1 > d.index[-1]:          # window runs past the data: only its share so far
            n = int(((bd.date >= w0) & (bd.date <= w1)).sum())
        share = gap.loc[days] / n
        total = float(share.sum())
        if variant == "even":
            rem.loc[days] += share.to_numpy()
        else:
            rem.loc[days[0] if variant == "first_day" else days[-1]] += total
        a_last = d.loc[days[-1], "atr_prev"]
        removed_atr = float((share / d.loc[days, "atr_prev"]).sum())
        rep.append({"expiry": b, "year": b.year, "first": days[0], "last": days[-1],
                    "n_days": n, "complete": w1 <= d.index[-1], "removed_atr": removed_atr,
                    "raw_gap_atr": float(gap.loc[days[-1]] / a_last)})
    return rem, pd.DataFrame(rep)


def year_report(rep: pd.DataFrame, tol: float = 0.10) -> pd.DataFrame:
    """Total removed vs raw gap per year (ATR); ``flag`` where they differ by more than 10%."""
    y = rep.groupby("year")[["removed_atr", "raw_gap_atr"]].sum()
    y["diff_pct"] = (y["removed_atr"] - y["raw_gap_atr"]) / y["raw_gap_atr"].abs()
    y["flag"] = y["diff_pct"].abs() > tol
    return y


def stress_removals(d: pd.DataFrame, exp: list[date], bd: pd.DatetimeIndex, variant: str,
                    prm: dict) -> tuple[pd.Series, pd.DataFrame]:
    """J4 XTIUSD stress: each roll's whole gap (that day's C2 - C1) on one day: ``first_day`` =
    the business day ``early_bd`` before expiry, ``last_day`` = ``late_bd`` before expiry (or
    ``late_override[expiry]``). A day that is not a Fusion day moves to the next Fusion day;
    rolls whose day is past the data are skipped."""
    if variant not in ("first_day", "last_day"):
        raise ValueError(variant)
    rem = pd.Series(0.0, index=d.index)
    bdl = list(bd.date)
    gap = d["cl2"] - d["cl1"]
    over = {pd.Timestamp(k).date(): pd.Timestamp(v).date()
            for k, v in (prm.get("late_override") or {}).items()}
    rep = []
    for b in exp:
        if b not in set(bdl):
            continue
        k = bdl.index(b)
        if variant == "first_day":
            x = bdl[k - int(prm["early_bd"])]
        else:
            x = over.get(b, bdl[k - int(prm["late_bd"])])
        later = [y for y in d.index if y >= x]
        if not later or later[0] > b:
            continue
        x = later[0]
        rem.loc[x] += float(gap.loc[x])
        rep.append({"expiry": b, "year": b.year, "day": x,
                    "removed_atr": float(gap.loc[x] / d.loc[x, "atr_prev"])})
    return rem, pd.DataFrame(rep)
