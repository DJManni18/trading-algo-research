"""D1 data checks with the thresholds fixed in pre-registration Addendum B6 (2026-12-24),
written and committed before any check ran. Pre-holdout data only (pass ``load_d1`` output)."""

from __future__ import annotations

import pandas as pd

from tradealgo.strategy.indicators import atr

FAIL_OPEN_EQ = 0.50
FLAG_OPEN_EQ_PP = 0.15
FAIL_ZERO_WEEKEND = 0.50
FAIL_WEEKEND_BARS, FLAG_WEEKEND_BARS = 5, 1
FAIL_PARTIAL, FLAG_PARTIAL = 0.02, 0.005
BARS_MIN, BARS_MAX = 235, 266


def yearly_checks(d: pd.DataFrame) -> pd.DataFrame:
    """One row per year: the B6 measures plus FAIL/FLAG text."""
    d = d.sort_values("day").reset_index(drop=True).copy()
    day = pd.to_datetime(d["day"])
    d["year"] = day.dt.year
    d["wd"] = day.dt.dayofweek
    prev_close = d["close"].shift(1)
    d["open_eq"] = d["open"] == prev_close
    d["atr_prev"] = atr(d["high"], d["low"], d["close"], 100).shift(1)
    gap_days = day.diff().dt.days
    wk = (d["wd"] == 0) & (gap_days >= 2) & d["atr_prev"].notna()
    d["wk_gap"] = ((d["open"] - prev_close).abs() / d["atr_prev"]).where(wk)
    med_vol = d.groupby("year")["tick_volume"].transform("median")
    d["partial"] = (d["high"] == d["low"]) | (d["tick_volume"] < 0.1 * med_vol)
    d["bad_ohlc"] = ((d["low"] > d[["open", "close"]].min(axis=1))
                     | (d["high"] < d[["open", "close"]].max(axis=1))
                     | (d[["open", "high", "low", "close"]] <= 0).any(axis=1))
    g = d.groupby("year")
    out = pd.DataFrame({
        "bars": g.size(),
        "open_eq_share": g["open_eq"].mean(),
        "weekend_n": g["wk_gap"].count(),
        "weekend_zero_share": g["wk_gap"].apply(lambda s: (s.dropna() == 0).mean()
                                                if s.notna().any() else float("nan")),
        "weekend_gap_med": g["wk_gap"].median(),
        "weekend_gap_p95": g["wk_gap"].quantile(0.95),
        "weekend_gap_max": g["wk_gap"].max(),
        "sat_sun_bars": g["wd"].apply(lambda s: int((s >= 5).sum())),
        "partial_share": g["partial"].mean(),
        "bad_ohlc": g["bad_ohlc"].sum().astype(int),
    })
    first, last = int(d["year"].min()), int(d["year"].max())
    post = out.loc[(out.index >= 2021) & (out.index <= 2024)]
    post_eq = post["open_eq_share"].mean()
    post_wk_med = d.loc[(d["year"] >= 2021) & (d["year"] <= 2024), "wk_gap"].median()
    pre_wk_med = d.loc[d["year"] < 2020, "wk_gap"].median()
    verdicts = []
    for y, r in out.iterrows():
        f, fl = [], []
        if r.open_eq_share > FAIL_OPEN_EQ:
            f.append("open=prev close >50%")
        if y < 2020 and r.open_eq_share > post_eq + FLAG_OPEN_EQ_PP:
            fl.append("open=prev close >15pp above 2021-24")
        if r.weekend_zero_share > FAIL_ZERO_WEEKEND:
            f.append("weekend gaps >50% zero")
        if r.sat_sun_bars > FAIL_WEEKEND_BARS:
            f.append(f"{r.sat_sun_bars} Sat/Sun bars")
        elif r.sat_sun_bars >= FLAG_WEEKEND_BARS:
            fl.append(f"{r.sat_sun_bars} Sat/Sun bars")
        if r.partial_share > FAIL_PARTIAL:
            f.append("partial bars >2%")
        elif r.partial_share > FLAG_PARTIAL:
            fl.append("partial bars >0.5%")
        if first < y < last and not BARS_MIN <= r.bars <= BARS_MAX:
            f.append(f"{r.bars} bars in a full year")
        if r.bad_ohlc:
            f.append(f"{r.bad_ohlc} OHLC violations")
        verdicts.append(("FAIL: " + "; ".join(f)) if f else ("FLAG: " + "; ".join(fl)) if fl
                        else "pass")
    out["verdict"] = verdicts
    out.attrs["pre2020_weekend_med"] = pre_wk_med
    out.attrs["post2021_weekend_med"] = post_wk_med
    ratio = pre_wk_med / post_wk_med if post_wk_med else float("nan")
    out.attrs["weekend_med_flag"] = bool(ratio < 0.5 or ratio > 2.0)
    return out
