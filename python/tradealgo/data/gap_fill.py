"""Fill whole missing H1 hours in a HistData window with broker H1 bars, flagged, and check seams.

Used for the Feb-Jul 2023 HistData outage (docs/DATA_FINDINGS.md §3). Only hours that are
completely absent from HistData (and inside market hours) are filled; thin hours stay HistData.

Level adjustment: the broker quotes slightly above HistData (EURUSD ~+1 point, gold ~+25). With
``offset_adjust`` the filled bars are shifted by the median (broker - HistData) close difference
over hours both sources have inside the same window, so a HistData->broker boundary doesn't
carry an artificial level jump.

Seam check: every transition between consecutive bars is classified (hd->hd, hd->fill,
fill->hd, fill->fill) and the gap |open - previous close| compared. Seams into and out of filled
bars should look like ordinary HistData-to-HistData gaps.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from tradealgo.data.validate import is_weekend

OHLC = ["open", "high", "low", "close"]


def fill_missing_hours(
    hd_h1: pd.DataFrame,
    br_h1: pd.DataFrame,
    start: pd.Timestamp,
    end: pd.Timestamp,
    offset_adjust: bool = True,
    nominal_m1: int = 60,
    replace_partial_edges_below: int | None = None,
) -> tuple[pd.DataFrame, float, int]:
    """Fill missing hours (and optionally partial edge hours) from broker bars, flagged.

    Returns (patched H1 with a boolean ``filled`` column, offset applied in price units, number
    of partial edge hours replaced). A *partial edge hour* is a HistData hour with fewer than
    ``replace_partial_edges_below`` M1 bars directly next to a fully missing hour: the stub
    where the feed cut out mid-hour, whose high/low is understated.
    """
    hd = hd_h1[~hd_h1.index.duplicated(keep="first")].copy()
    if "filled" not in hd:
        hd["filled"] = False
    br = br_h1[(br_h1.index >= start) & (br_h1.index < end)]
    missing = br.index.difference(hd.index)
    missing = missing[~is_weekend(missing)]
    edges = pd.DatetimeIndex([])
    if replace_partial_edges_below is not None:
        one = pd.Timedelta(hours=1)
        win = hd[(hd.index >= start) & (hd.index < end)]
        partial = win.index[(win["n_m1"] < replace_partial_edges_below).to_numpy()]
        near_missing = partial.isin(missing + one) | partial.isin(missing - one)
        edges = partial[near_missing].intersection(br.index)
    full = hd.index.intersection(br.index).difference(edges)
    if replace_partial_edges_below is not None:
        full = full[(hd.loc[full, "n_m1"] >= replace_partial_edges_below).to_numpy()]
    offset = 0.0
    if offset_adjust and len(full):
        offset = float((br.loc[full, "close"] - hd.loc[full, "close"]).median())
    take = missing.union(edges)
    fill = br.loc[take, OHLC] - offset
    fill["n_m1"] = nominal_m1
    fill["close_time"] = fill.index + pd.Timedelta(hours=1)
    fill["filled"] = True
    out = pd.concat([hd.drop(index=edges), fill]).sort_index()
    out.index.name = "ts_utc"
    return out, offset, len(edges)


def seam_stats(patched: pd.DataFrame, start: pd.Timestamp, end: pd.Timestamp,
               point: float, partial_below: int | None = None
               ) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Gap stats (points) by transition type inside the window, plus the 5 largest fill seams.

    Only transitions between bars exactly one hour apart count, so weekend and multi-hour gaps
    (where real price moves happen while nothing is quoted) don't pollute the comparison.
    """
    w = patched[(patched.index >= start) & (patched.index < end)]
    prev = w.shift(1)
    consecutive = (w.index.to_series().diff() == pd.Timedelta(hours=1)).to_numpy()
    gap = ((w["open"] - prev["close"]) / point)[consecutive]
    lab = w["filled"].map({True: "fill", False: "hd"})
    if partial_below is not None:  # mark HistData hours that are themselves incomplete
        lab = lab.where(~((~w["filled"]) & (w["n_m1"] < partial_below)), "hd(partial)")
    a = lab.shift(1)[consecutive]
    b = lab[consecutive]
    kind = (a + "->" + b).rename("transition")
    g = gap.abs().groupby(kind)
    stats = pd.DataFrame({
        "n": g.size(),
        "median_abs_pts": g.median().round(2),
        "p95_abs_pts": g.quantile(0.95).round(2),
        "max_abs_pts": g.max().round(2),
        "mean_signed_pts": gap.groupby(kind).mean().round(2),
    })
    seams = gap[kind.str.contains("fill") & kind.str.contains("hd")]
    top = seams.abs().sort_values(ascending=False).head(5)
    top_df = pd.DataFrame({"ts_utc": top.index, "transition": kind[top.index].to_numpy(),
                           "gap_pts": np.round(seams[top.index].to_numpy(), 2)})
    return stats, top_df
