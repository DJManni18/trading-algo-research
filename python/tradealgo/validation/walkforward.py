"""Walk-forward selection (docs/VALIDATION_PROTOCOL.md §2-§5, FROZEN 2026-12-18).

Pure functions over each configuration's continuous run, reduced to:
- ``daily``: equity at the end of each FX day (17:00 New York), index = FX date (Timestamp,
  tz-naive). A mark on day d uses prices up to day d only, so slicing to IS dates never brings
  in a trade's later (OOS) outcome.
- ``entries``: one row per executed entry with ``instrument`` and ``date`` (FX date of the
  signal). Counts are used only for the eligibility floor; they are not outcomes.

Nothing here reads prices or trades: it cannot leak by construction, as long as the inputs are
the causal daily marks (tested in ``test_walkforward.py`` by scrambling OOS-year prices).
"""

from __future__ import annotations

import itertools
from dataclasses import dataclass, field, replace
from typing import Any

import numpy as np
import pandas as pd

DAYS_PER_YEAR = 260


@dataclass(frozen=True, order=True)
class Cfg:
    """One candidate: grid point plus add-ons (the variant identity)."""

    tf: str
    trend_lookback: int
    breakout_bars: int
    atr_mult: float
    news_filter: bool = False
    friday_cutoff: bool = False

    @property
    def base(self) -> Cfg:
        return replace(self, news_filter=False, friday_cutoff=False)

    @property
    def label(self) -> str:
        s = f"{self.tf} tl{self.trend_lookback} bb{self.breakout_bars} m{self.atr_mult:g}"
        return s + (" +news" if self.news_filter else "") + (" +fri" if self.friday_cutoff
                                                             else "")


@dataclass(frozen=True)
class Window:
    n: int                      # 1..11 OOS windows, 12 = holdout window
    is_start: pd.Timestamp      # FX dates, inclusive
    is_end: pd.Timestamp
    oos_start: pd.Timestamp     # UTC signal-time boundaries for the schedule
    oos_end: pd.Timestamp       # exclusive

    @property
    def is_years(self) -> list[int]:
        return list(range(self.is_start.year, self.is_end.year + 1))


@dataclass
class Run:
    daily: pd.Series            # FX date -> equity (AUD)
    entries: pd.DataFrame       # instrument, date


@dataclass
class Pick:
    window: Window
    cfg: Cfg | None             # final configuration (with the adopted add-on, if any);
                                # None = no grid point met the floor: a flat year (§3)
    base_score: float
    base_sharpe: float
    scores: dict[Cfg, dict[str, Any]] = field(default_factory=dict)
    add_ons: dict[str, dict[str, Any]] = field(default_factory=dict)


def grid_points(grid: dict[str, dict[str, list]], timeframes: list[str]) -> list[Cfg]:
    out = []
    for tf in timeframes:
        g = grid[tf]
        for tl, bb, m in itertools.product(g["trend_lookback"], g["breakout_bars"],
                                           g["atr_mult"]):
            out.append(Cfg(tf, int(tl), int(bb), float(m)))
    return out


def _index(c: Cfg, grid: dict[str, dict[str, list]]) -> tuple[int, int, int]:
    g = grid[c.tf]
    return (list(g["trend_lookback"]).index(c.trend_lookback),
            list(g["breakout_bars"]).index(c.breakout_bars),
            [float(x) for x in g["atr_mult"]].index(float(c.atr_mult)))


def neighbours(c: Cfg, grid: dict[str, dict[str, list]]) -> list[Cfg]:
    """Face neighbours: one grid step along exactly one axis, same timeframe."""
    g = grid[c.tf]
    axes = [list(g["trend_lookback"]), list(g["breakout_bars"]),
            [float(x) for x in g["atr_mult"]]]
    idx = _index(c, grid)
    out = []
    for a in range(3):
        for step in (-1, 1):
            j = idx[a] + step
            if 0 <= j < len(axes[a]):
                v = list(idx)
                v[a] = j
                out.append(Cfg(c.tf, int(axes[0][v[0]]), int(axes[1][v[1]]), axes[2][v[2]]))
    return out


def centre_distance(c: Cfg, grid: dict[str, dict[str, list]]) -> int:
    i = _index(c, grid)
    mid = [(len(grid[c.tf][k]) - 1) // 2 for k in ("trend_lookback", "breakout_bars",
                                                   "atr_mult")]
    return sum(abs(a - b) for a, b in zip(i, mid, strict=True))


def make_windows(first_oos: int, last_oos: int, is_years: int,
                 warmup_end: pd.Timestamp) -> list[Window]:
    """Rolling yearly windows; window 1's IS starts at the common warm-up end."""
    out = []
    for k, y in enumerate(range(first_oos, last_oos + 1), start=1):
        s = max(pd.Timestamp(f"{y - is_years}-01-01"), warmup_end.normalize())
        out.append(Window(k, s, pd.Timestamp(f"{y - 1}-12-31"),
                          pd.Timestamp(f"{y}-01-01", tz="UTC"),
                          pd.Timestamp(f"{y + 1}-01-01", tz="UTC")))
    return out


def returns(daily: pd.Series, start: pd.Timestamp, end: pd.Timestamp) -> pd.Series:
    """Daily returns on FX dates in [start, end]; the first uses the previous day's mark."""
    r = daily.pct_change()
    return r[(r.index >= start) & (r.index <= end)].dropna()


def sharpe(r: pd.Series) -> float:
    """Annualised Sharpe of daily returns (risk-free 0). 0.0 when undefined (no variation)."""
    if len(r) < 2:
        return 0.0
    sd = float(r.std())
    if sd == 0 or not np.isfinite(sd):
        return 0.0
    return float(r.mean() / sd * np.sqrt(DAYS_PER_YEAR))


def ann_return(r: pd.Series) -> float:
    if len(r) == 0:
        return 0.0
    return float(np.prod(1.0 + r.to_numpy()) ** (DAYS_PER_YEAR / len(r)) - 1.0)


def eligible(entries: pd.DataFrame, w: Window, instruments: list[str], min_total: int,
             min_each: int) -> tuple[bool, dict[str, int]]:
    e = entries[(entries["date"] >= w.is_start) & (entries["date"] <= w.is_end)]
    counts = {n: int((e["instrument"] == n).sum()) for n in instruments}
    ok = len(e) >= min_total and all(v >= min_each for v in counts.values())
    return ok, counts


def rank_key(c: Cfg, info: dict[Cfg, dict[str, Any]], grid: dict[str, dict[str, list]],
             tf_rank: dict[str, int]) -> tuple:
    """Pick order (smallest first): higher score, then higher raw S, then nearer the grid
    centre, then the earlier timeframe in the config list (H1 before H4)."""
    return (-info[c]["score"], -info[c]["sharpe"], centre_distance(c, grid), tf_rank[c.tf], c)


def select(runs: dict[Cfg, Run], w: Window, grid: dict[str, dict[str, list]],
           instruments: list[str], sel: dict[str, Any]) -> Pick:
    """§3: neighbourhood-smoothed Sharpe over both timeframes; floor; deterministic ties."""
    pts = grid_points(grid, sel["timeframes"])
    info: dict[Cfg, dict[str, Any]] = {}
    for c in pts:
        ok, counts = eligible(runs[c].entries, w, instruments, sel["min_trades_total"],
                              sel["min_trades_per_instrument"])
        s = sharpe(returns(runs[c].daily, w.is_start, w.is_end))
        info[c] = {"sharpe": s, "eligible": ok, "entries": counts}
    wt, fill = float(sel["own_weight"]), float(sel["ineligible_neighbour_sharpe"])
    for c in pts:
        nb = [info[x]["sharpe"] if info[x]["eligible"] else fill for x in neighbours(c, grid)]
        info[c]["neigh_mean"] = float(np.mean(nb)) if nb else fill   # 1-point grids (smoke)
        info[c]["score"] = wt * info[c]["sharpe"] + (1 - wt) * info[c]["neigh_mean"]
    cands = [c for c in pts if info[c]["eligible"]]
    if not cands:
        # §3 (user decision 2026-12-18): no new entries in this OOS year; recorded as flat.
        return Pick(w, None, float("nan"), float("nan"), info)
    tf_rank = {tf: i for i, tf in enumerate(sel["timeframes"])}
    best = min(cands, key=lambda c: rank_key(c, info, grid, tf_rank))
    return Pick(w, best, info[best]["score"], info[best]["sharpe"], info)


def year_sharpes(daily: pd.Series, w: Window) -> dict[int, float]:
    out = {}
    for y in w.is_years:
        s = max(w.is_start, pd.Timestamp(f"{y}-01-01"))
        out[y] = sharpe(returns(daily, s, pd.Timestamp(f"{y}-12-31")))
    return out


def decide_add_ons(pick: Pick, runs: dict[Cfg, Run], instruments: list[str],
                   sel: dict[str, Any], add: dict[str, Any]) -> Pick:
    """§4: each add-on alone on the picked point; adopt if gain >= min AND positive in >= k of
    the IS years AND floor met; at most one (the larger gain; ties: news filter first)."""
    if pick.cfg is None:
        pick.add_ons["adopted"] = {"name": None}
        return pick
    w, base = pick.window, pick.cfg
    base_years = year_sharpes(runs[base].daily, w)
    qualified = []
    for name, cfg in (("news_filter", replace(base, news_filter=True)),
                      ("friday_cutoff", replace(base, friday_cutoff=True))):
        r = runs[cfg]
        s = sharpe(returns(r.daily, w.is_start, w.is_end))
        yrs = year_sharpes(r.daily, w)
        pos = sum(1 for y in w.is_years if yrs[y] - base_years[y] > 0)
        ok_floor, counts = eligible(r.entries, w, instruments, sel["min_trades_total"],
                                    sel["min_trades_per_instrument"])
        gain = s - pick.base_sharpe
        adopt = (gain >= float(add["min_sharpe_gain"]) - 1e-12
                 and pos >= int(add["min_positive_years"]) and ok_floor)
        pick.add_ons[name] = {"sharpe": s, "gain": gain, "positive_years": pos,
                              "years": len(w.is_years), "floor": ok_floor, "entries": counts,
                              "qualifies": adopt}
        if adopt:
            qualified.append((-gain, name, cfg))
    if qualified:
        qualified.sort(key=lambda x: (x[0], x[1] != "news_filter"))
        pick.cfg = qualified[0][2]
        pick.add_ons["adopted"] = {"name": qualified[0][1]}
    else:
        pick.add_ons["adopted"] = {"name": None}
    return pick


def wfe(oos_daily: pd.Series, oos_start: pd.Timestamp, oos_end: pd.Timestamp,
        picks: list[Pick], runs: dict[Cfg, Run], threshold: float) -> dict[str, float]:
    """§5: annualised stitched-OOS return / mean of the picks' annualised IS returns.
    Fails (wfe = nan, passed False) if that mean is <= 0. Flat years (no pick) have no IS
    return: they are left out of the mean but stay in the OOS return (as flat days)."""
    oos = ann_return(returns(oos_daily, oos_start, oos_end))
    is_r = [ann_return(returns(runs[p.cfg].daily, p.window.is_start, p.window.is_end))
            for p in picks if p.cfg is not None]
    m = float(np.mean(is_r)) if is_r else 0.0
    return {"oos_ann_return": oos, "is_ann_return_mean": m,
            "wfe": oos / m if m > 0 else float("nan"),
            "passed": bool(m > 0 and oos / m >= threshold)}
