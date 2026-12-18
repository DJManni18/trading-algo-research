"""Random-entry benchmark: the single-trade simulator reproduces the engine, eligibility
follows the window's configuration, draws are reproducible."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest
from helpers import random_market
from test_pipeline import _ctx

from tradealgo.validation import pipeline as pl
from tradealgo.validation import random_entries as re_
from tradealgo.validation import walkforward as wf


@pytest.fixture(scope="module")
def ctx() -> pl.Context:
    return _ctx({"EURUSD": random_market(31, start="2010-01-04", days=700)[0],
                 "GBPUSD": random_market(32, start="2010-01-04", days=700)[0]})


@pytest.mark.parametrize("cfg", [wf.Cfg("H1", 20, 24, 3.0),
                                 wf.Cfg("H4", 40, 6, 2.0, news_filter=True)])
def test_simulator_reproduces_the_engine_r_exactly(ctx, cfg) -> None:
    res = pl.run_cfg(ctx, cfg)
    t = res.trades
    assert len(t) > 15
    sim = re_.TradeSim(ctx, [pl.leg(cfg, ctx.cutoff_hour)])
    for _, x in t.iterrows():
        idx = ctx.data[x.instrument].entry.index
        i = idx.get_loc(x.signal_time - pl.TF["H1"])
        assert sim.simulate(0, x.instrument, i, int(x.direction)) == pytest.approx(x.r,
                                                                                     rel=1e-9)


def test_eligible_bars_follow_the_leg(ctx) -> None:
    s, e = pd.Timestamp("2010-06-01", tz="UTC"), pd.Timestamp("2011-06-01", tz="UTC")
    n = "EURUSD"
    out = {}
    for cfg in (wf.Cfg("H1", 20, 24, 3.0), wf.Cfg("H4", 20, 6, 3.0),
                wf.Cfg("H1", 20, 24, 3.0, news_filter=True),
                wf.Cfg("H1", 20, 24, 3.0, friday_cutoff=True)):
        lg = pl.leg(cfg, ctx.cutoff_hour)
        sim = re_.TradeSim(ctx, [lg])
        out[cfg] = re_.eligible_bars(ctx, lg, n, sim.prep(0, n), s, e)
    idx = ctx.data[n].entry.index
    h1, h4, nw, fr = out.values()
    close = idx + pl.TF["H1"]
    assert ((close[h1] >= s) & (close[h1] < e)).all()
    assert len(h4) < len(h1) / 3                                   # H4 closes only
    ny4 = close[h4].tz_convert("America/New_York").hour
    assert set(ny4) <= {1, 5, 9, 13, 17, 21}
    blocked = [i for i in h1 if ctx.news.blackout(n, close[i]) is not None]
    assert blocked and not set(blocked) & set(nw)
    ny = close[fr].tz_convert("America/New_York")
    assert not ((ny.day_of_week == 4) & (ny.hour >= 12)).any() and len(fr) < len(h1)


def test_draws_respect_counts_and_seed() -> None:
    elig = {(2014, 0, "A"): np.arange(100), (2015, 1, "A"): np.arange(5)}
    counts = {(2014, "A"): 7, (2015, "A"): 9}
    a = re_.draw(elig, counts, {2014: 0, 2015: 1}, 50, 1)
    b = re_.draw(elig, counts, {2014: 0, 2015: 1}, 50, 1)
    assert a == b and len(a) == 50
    for run in a:
        y14 = [k for k in run if k[0] == 0]
        assert len(y14) == 7 and len({k[2] for k in y14}) == 7     # without replacement
        assert len([k for k in run if k[0] == 1]) == 5             # capped at the pool size
    dirs = [k[3] for run in a for k in run]
    assert 0.4 < np.mean(np.array(dirs) > 0) < 0.6


def test_benchmark_end_to_end(ctx) -> None:
    cfg = wf.Cfg("H1", 20, 24, 3.0)
    w = wf.Window(1, pd.Timestamp("2010-01-01"), pd.Timestamp("2010-12-31"),
                  pd.Timestamp("2011-01-01", tz="UTC"), pd.Timestamp("2012-01-01", tz="UTC"))
    pick = wf.Pick(w, cfg, 0.0, 0.0)
    res = pl.stitched(ctx, [pick])
    out = re_.benchmark(ctx, [pick], res.trades, runs=30, seed=2, pct=95)
    assert np.isfinite(out["p_target"]) and out["p_target"] >= out["median"]
    assert out["unique_trades"] <= 30 * len(res.trades)
