"""Blind Phase 4 figures: calendar coverage, signals blocked, cost-input changes.

Nothing here reads trades or equity. Blocked counts come from decision records (signals, not
outcomes); cost changes are measured on the cost inputs over every bar, independent of trades.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from tradealgo.costs.model import CostModel


def coverage_table(cal: pd.DataFrame) -> pd.DataFrame:
    """Releases per event and year."""
    y = pd.to_datetime(cal["local_date"]).dt.year
    return cal.assign(year=y).pivot_table(index="year", columns="event", values="name",
                                          aggfunc="count", fill_value=0)


def blocked_table(decisions: pd.DataFrame) -> pd.DataFrame:
    """'blocked / signals' per year (rows) and instrument (columns), plus a total row/column."""
    d = decisions.assign(year=pd.to_datetime(decisions["signal_time_utc"], utc=True).dt.year,
                         blocked=decisions["reason_code"] == "NEWS_BLACKOUT")
    g = d.groupby(["year", "symbol"])["blocked"].agg(["sum", "count"])
    out = {}
    for (y, s), r in g.iterrows():
        out.setdefault(y, {})[s] = f"{int(r['sum'])}/{int(r['count'])}"
    tab = pd.DataFrame(out).T.sort_index().fillna("0/0")
    tot = d.groupby("symbol")["blocked"].agg(["sum", "count"])
    tab.loc["total"] = [f"{int(tot.loc[c, 'sum'])}/{int(tot.loc[c, 'count'])} "
                        f"({tot.loc[c, 'sum'] / tot.loc[c, 'count']:.1%})" for c in tab.columns]
    return tab


def cost_input_table(on: CostModel, off: CostModel, bars: dict[str, pd.DataFrame],
                     span: pd.Timedelta) -> pd.DataFrame:
    """Per instrument: share of bars touched by a news cost window or a holiday date, and the
    mean spread with the Phase 4 inputs relative to without, for bar-open fills (entries)
    and for fills anywhere inside the bar (stops)."""
    z = pd.Timedelta(0)
    rows = []
    for inst, b in bars.items():
        ts = list(b.index)
        news = np.array([on.in_news(inst, t, span) for t in ts])
        hol = np.array([on._hour_of_week(t)[2] > 1.0 for t in ts])
        base = np.array([off.spread(inst, t) for t in ts])
        ok = np.isfinite(base)
        entry = np.array([on.spread(inst, t, z) for t in ts])
        inbar = np.array([on.spread(inst, t, span) for t in ts])
        rows.append({"instrument": inst, "bars": len(ts),
                     "bars_touching_news_pct": 100 * news.mean(),
                     "bars_holiday_pct": 100 * hol.mean(),
                     "mean_spread_entry_change_pct": 100 * (entry[ok].sum() / base[ok].sum() - 1),
                     "mean_spread_inbar_change_pct": 100 * (inbar[ok].sum() / base[ok].sum() - 1)})
    return pd.DataFrame(rows).set_index("instrument").round(2)
