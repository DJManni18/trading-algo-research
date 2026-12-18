"""Phase 5 pipeline on synthetic markets: no IS leakage, stitched schedule, variant identity."""

from __future__ import annotations

from datetime import date

import numpy as np
import pandas as pd
import pytest
from helpers import EUR, GBP, d1_from_h1, flat_costs, flat_fx, random_market
from test_lookahead import _scramble_after

from tradealgo.backtest.event import InstrumentData
from tradealgo.backtest.runner import RunSpec
from tradealgo.config import load_base, load_news, load_strategy
from tradealgo.data.resample import resample
from tradealgo.news.calendar import NewsCalendar
from tradealgo.validation import pipeline as pl
from tradealgo.validation import walkforward as wf

GRID = {"H1": {"trend_lookback": [20, 40], "breakout_bars": [24], "atr_mult": [2.0, 3.0]},
        "H4": {"trend_lookback": [20, 40], "breakout_bars": [6], "atr_mult": [2.0, 3.0]}}
VC = pl.load_vcfg() | {
    "walk_forward": {"first_oos_year": 2011, "last_oos_year": 2012, "is_years": 1,
                     "holdout_window": {"is_years": [2012, 2012], "oos": ["2013-01-01",
                                                                         "2013-03-31"]}},
}
VC["selection"] = VC["selection"] | {"min_trades_total": 6, "min_trades_per_instrument": 2}
INST = ["EURUSD", "GBPUSD"]


def _ctx(h1s: dict[str, pd.DataFrame]) -> pl.Context:
    data = {}
    for n, h1 in h1s.items():
        d1 = d1_from_h1(h1)
        data[n] = InstrumentData(h1, d1, n[:3], n[3:], "fx",
                                 by_tf={pl.TF["H4"]: resample(h1[["open", "high", "low",
                                                                  "close"]], "H4"),
                                        pl.TF["D1"]: d1})
    risk = load_base().risk.model_copy(update={"friday_cutoff_ny_hour": None})
    # one synthetic USD release every Wednesday 13:30 UTC (blocks both pairs)
    days = pd.date_range("2010-01-06 13:30", "2014-12-31", freq="7D", tz="UTC")
    ev = pd.DataFrame({"event": "x", "name": "x", "currency": "USD", "local_date": days.date,
                       "start_utc": days, "end_utc": days})
    cal = NewsCalendar(ev, load_news().event_map, (30, 30), (5, 15), date(2030, 1, 1))
    return pl.Context(data, {"EURUSD": EUR, "GBPUSD": GBP}, flat_costs(), flat_fx(), cal,
                      risk, pl.warmup_end(data, 40), 12)


@pytest.fixture(scope="module")
def market() -> dict[str, pd.DataFrame]:
    return {"EURUSD": random_market(21, start="2010-01-04", days=1110)[0],
            "GBPUSD": random_market(22, start="2010-01-04", days=1110)[0]}


def _wf(ctx: pl.Context):
    VC["add_ons"] = VC["add_ons"] | {"min_sharpe_gain": -99.0, "min_positive_years": 0}
    return pl.walk_forward(VC, GRID, INST, ctx.warmup_end,
                           lambda cfgs: pl.run_many(cfgs, 1, ctx=ctx))


def test_scrambling_prices_after_the_is_end_changes_no_is_score(market) -> None:
    """Protocol §7 step 2: no IS score may change when OOS-period prices are replaced."""
    ctx = _ctx(market)
    w1 = pl.windows(VC, ctx.warmup_end)[0]
    cut = pd.Timestamp(f"{w1.is_end:%Y-%m-%d} 17:00", tz="America/New_York").tz_convert("UTC")
    scr = _ctx({n: _scramble_after(h, cut, 5 + i) for i, (n, h) in enumerate(market.items())})
    pts = wf.grid_points(GRID, ["H1", "H4"])
    ra = {c: r for c, (r, _) in pl.run_many(pts, 1, ctx=ctx).items()}
    rb = {c: r for c, (r, _) in pl.run_many(pts, 1, ctx=scr).items()}
    a = wf.select(ra, w1, GRID, INST, VC["selection"])
    b = wf.select(rb, w1, GRID, INST, VC["selection"])
    assert a.cfg == b.cfg
    for c in pts:
        assert a.scores[c]["sharpe"] == b.scores[c]["sharpe"], c
        assert a.scores[c]["entries"] == b.scores[c]["entries"], c
    # power: the scramble does change the runs after the cut
    assert any(not ra[c].daily.equals(rb[c].daily) for c in pts)


def test_stitched_account_follows_the_yearly_picks(market) -> None:
    ctx = _ctx(market)
    picks, runs, _ = _wf(ctx)
    assert len(picks) == 3                                  # 2 OOS windows + holdout window
    assert all(p.add_ons["adopted"]["name"] is not None for p in picks)  # forced on (gain -99)
    res = pl.stitched(ctx, picks[:-1])
    t = res.trades
    assert not t.empty and (t.signal_time >= picks[0].window.oos_start).all()
    labels = [lg for lg in dict.fromkeys(p.cfg for p in picks[:-1])]
    for p in picks[:-1]:
        inyr = t[(t.signal_time >= p.window.oos_start) & (t.signal_time < p.window.oos_end)]
        assert (inyr["leg"] == labels.index(p.cfg)).all()
    # every add-on run the picks needed was made
    for p in picks:
        assert all(c in runs for c in (p.cfg.base,))


def test_variant_identity_matches_phase3_and_phase4_runs() -> None:
    s = load_strategy("trend_breakout").model_copy(update={
        "entry_tf": "H4", "params": {"trend_lookback": 100, "breakout_bars": 12,
                                     "atr_mult": 3.0}})
    assert pl.variant(wf.Cfg("H4", 100, 12, 3.0), 12) == RunSpec(s).variant()
    assert pl.variant(wf.Cfg("H4", 100, 12, 3.0, news_filter=True), 12) == RunSpec(
        s, news_filter=True).variant()
    v = pl.variant(wf.Cfg("H1", 50, 24, 2.0, friday_cutoff=True), 12)
    assert v["friday_cutoff_ny_hour"] == 12
    assert pl.cfg_from_variant(v) == wf.Cfg("H1", 50, 24, 2.0, friday_cutoff=True)


def test_warmup_is_common_to_every_configuration(market) -> None:
    ctx = _ctx(market)
    r = {c: pl.run_cfg(ctx, c) for c in (wf.Cfg("H1", 20, 24, 2.0), wf.Cfg("H4", 40, 12, 3.0))}
    for res in r.values():
        assert (res.trades.signal_time >= ctx.warmup_end).all()


def test_fx_date_boundary_is_the_1700_new_york_close() -> None:
    """Gate review: a mark at exactly 17:00 NY ends that FX day (-1 ns rule)."""
    d = pl.fx_date(pd.DatetimeIndex([pd.Timestamp("2013-12-31 22:00", tz="UTC"),
                                     pd.Timestamp("2013-12-31 22:00:00.000000001", tz="UTC"),
                                     pd.Timestamp("2013-12-31 23:00", tz="UTC")]))
    assert list(d) == [pd.Timestamp("2013-12-31"), pd.Timestamp("2014-01-01"),
                       pd.Timestamp("2014-01-01")]


def test_scramble_on_a_weekday_is_end_changes_no_score_or_add_on_decision(market) -> None:
    """Gate review: the first scramble cut sat before a weekend. Window 3's IS ends on a
    Monday (2012-12-31); add-on gains and positive-year counts must not move either."""
    ctx = _ctx(market)
    w3 = pl.windows(VC, ctx.warmup_end)[2]
    assert w3.is_end.day_of_week == 0
    cut = pd.Timestamp(f"{w3.is_end:%Y-%m-%d} 17:00", tz="America/New_York").tz_convert("UTC")
    scr = _ctx({n: _scramble_after(h, cut, 7 + i) for i, (n, h) in enumerate(market.items())})
    pts = wf.grid_points(GRID, ["H1", "H4"])
    ra = {c: r for c, (r, _) in pl.run_many(pts, 1, ctx=ctx).items()}
    a = wf.select(ra, w3, GRID, INST, VC["selection"])
    extra = [wf.Cfg(**{**a.cfg.__dict__, "news_filter": True}),
             wf.Cfg(**{**a.cfg.__dict__, "friday_cutoff": True})]
    ra |= {c: r for c, (r, _) in pl.run_many(extra, 1, ctx=ctx).items()}
    rb = {c: r for c, (r, _) in pl.run_many(pts + extra, 1, ctx=scr).items()}
    b = wf.select(rb, w3, GRID, INST, VC["selection"])
    assert a.cfg == b.cfg
    assert all(a.scores[c]["sharpe"] == b.scores[c]["sharpe"] for c in pts)
    xa = wf.decide_add_ons(a, ra, INST, VC["selection"], VC["add_ons"]).add_ons
    xb = wf.decide_add_ons(b, rb, INST, VC["selection"], VC["add_ons"]).add_ons
    for k in ("news_filter", "friday_cutoff"):
        assert xa[k]["gain"] == xb[k]["gain"] and xa[k]["positive_years"] == xb[k][
            "positive_years"]
    assert any(not ra[c].daily.equals(rb[c].daily) for c in pts)


def test_floor_counts_entries_by_signal_date_not_exit_date() -> None:
    from tradealgo.backtest.event import Result

    eq = pd.Series([5000.0, 5000.0], index=pd.DatetimeIndex(
        [pd.Timestamp("2013-12-30 22:00", tz="UTC"), pd.Timestamp("2014-01-02 22:00", tz="UTC")]))
    t = pd.DataFrame({"instrument": ["EURUSD"],
                      "signal_time": [pd.Timestamp("2013-12-30 15:00", tz="UTC")],
                      "exit_time": [pd.Timestamp("2014-01-02 10:00", tz="UTC")]})
    run = pl.to_run(Result(t, pd.DataFrame(), eq, [], 0))
    assert run.entries["date"].tolist() == [pd.Timestamp("2013-12-30")]


def test_flat_year_makes_no_entries_but_manages_open_positions(market) -> None:
    """User decision 2026-12-18: window 2 has no pick; positions opened in year 1 run on
    under their own configuration; no new entry in year 2; benchmark skips the year."""
    from tradealgo.validation import random_entries as rnd

    ctx = _ctx(market)
    ws = pl.windows(VC, ctx.warmup_end)
    cfg = wf.Cfg("H4", 40, 6, 3.0)        # in this fixture two year-1 trades cross New Year
    picks = [wf.Pick(ws[0], cfg, 0.0, 0.0), wf.Pick(ws[1], None, float("nan"), float("nan"))]
    flat = pl.stitched(ctx, picks)
    only = pl.stitched(ctx, picks[:1])
    t, y2 = flat.trades, ws[1].oos_start
    assert not t.empty and (t.signal_time < y2).all()
    pd.testing.assert_frame_equal(t.drop(columns="decision_id"),          # same as ending
                                  only.trades.drop(columns="decision_id"))  # after year 1
    assert (t.exit_time > y2).any()                         # a year-1 position ran into year 2
    out = rnd.benchmark(ctx, picks, t, runs=5, seed=1, pct=95)
    assert np.isfinite(out["p_target"])
