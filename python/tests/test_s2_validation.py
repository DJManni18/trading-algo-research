"""Study 2 validation suite and random-entry benchmark on SYNTHETIC prices only (G2)."""

from __future__ import annotations

from datetime import date

import numpy as np
import pandas as pd
import pytest

from tests.test_s2_engine import CAPS, P, bars, fx_const, mk
from tradealgo.s2 import validation as v
from tradealgo.s2.costs import synthetic
from tradealgo.s2.engine import MarketBars, run
from tradealgo.s2.random_entries import run_many, schedule
from tradealgo.s2.stats import dsr_from_moments


def _eq(values, start="2015-01-05") -> pd.Series:
    t = (pd.bdate_range(start, periods=len(values)) + pd.Timedelta(hours=21)).tz_localize("UTC")
    return pd.Series(values, index=t, dtype=float)


def test_max_drawdown_and_profit_factor_known_values() -> None:
    assert v.max_drawdown(pd.Series([1.0, 2.0, 1.0, 3.0])) == pytest.approx(0.5)
    assert v.profit_factor(pd.Series([3.0, -1.0, -2.0])) == pytest.approx(1.0)


def test_daily_returns_use_new_york_server_day() -> None:
    e = _eq([100, 101, 102])
    r = v.daily_returns(e)
    assert len(r) == 2 and r.iloc[0] == pytest.approx(0.01)


def test_sharpe_of_known_series() -> None:
    r = pd.Series([0.01, -0.005] * 100)
    assert v.sharpe(r) == pytest.approx(r.mean() / r.std(ddof=1) * np.sqrt(252))


def test_monte_carlo_extremes_and_edge_halving() -> None:
    win = v.mc_trades(np.ones(50), 0.005, n_draws=200)
    assert win["dd_p95"] == 0 and win["p_loss"] == 0
    lose = v.mc_trades(-np.ones(50), 0.005, n_draws=200)
    assert lose["p_loss"] == 1.0
    r = np.r_[np.full(40, 2.0), np.full(60, -1.0)]               # mean 0.2
    half = v.mc_edge_halved(r, 0.005, n_draws=500)
    full = v.mc_trades(r, 0.005, n_draws=500)
    assert half["cagr_median"] < full["cagr_median"]


def test_block_bootstrap_constant_returns() -> None:
    r = pd.Series(np.full(600, 0.001))
    assert v.block_bootstrap_p5(r, 480, n_draws=100) == pytest.approx(1.001 ** 480 - 1)


def test_deflated_sharpe_uses_variance_floor() -> None:
    rng = np.random.default_rng(3)
    r = pd.Series(rng.normal(0.0005, 0.006, 3000))
    out = v.deflated(r, [0.50, 0.51, 0.52], years=12)
    assert out["var_used"] == pytest.approx(v.VAR_FLOOR)
    sk, ku = v.moments(r)
    assert out["dsr"] == pytest.approx(dsr_from_moments(v.sharpe(r), 3, v.VAR_FLOOR, 12, sk, ku))


def test_breadth_and_best_year_removal() -> None:
    t = pd.DataFrame({"market": ["A", "A", "B", "C"], "net_aud": [10.0, -2.0, -5.0, 1.0],
                      "exit_day": [date(2015, 1, 1), date(2016, 1, 1), date(2016, 6, 1),
                                   date(2017, 1, 1)]})
    b = v.breadth(t, {"A": "indices", "B": "metals", "C": "energy"})
    assert b["markets_positive"] == 2 and b["sectors_positive"] == 2
    assert b["net_without_best_year"] == pytest.approx(4.0 - 10.0)


def test_sub_periods_from_previous_period_end() -> None:
    idx = pd.to_datetime(["2015-12-31", "2018-12-31", "2021-12-31", "2024-12-31"])
    e = pd.Series([110.0, 99.0, 120.0, 132.0], index=idx)
    sub = v.sub_period_returns(e)
    assert sub[1] == pytest.approx(99 / 110 - 1) and sub[3] == pytest.approx(0.1)


def test_buy_and_hold_and_basket() -> None:
    c = pd.Series([100.0, 101.0, 102.0], index=pd.to_datetime(["2015-01-05", "2015-01-06",
                                                              "2015-01-09"]))
    r = v.buy_and_hold(c, -0.0365)
    assert r.iloc[1] == pytest.approx(102 / 101 - 1 - 0.0001 * 3)
    rng = np.random.default_rng(0)
    df = pd.DataFrame(rng.normal(0, [0.01, 0.02], (200, 2)), columns=["A", "B"])
    assert len(v.equal_risk_basket(df)) == 200 - 60


def _synthetic_universe(seed: int = 7, n: int = 900) -> dict[str, MarketBars]:
    rng = np.random.default_rng(seed)
    out = {}
    for k, (name, cl) in enumerate([("A", "equity"), ("B", "metals"), ("C", "energy"),
                                    ("D", "usdjpy")]):
        drift = np.sin(np.arange(n) / (60 + 10 * k)) * 0.004
        c = 100 * np.exp(np.cumsum(drift + rng.normal(0, 0.01, n)))
        out[name] = MarketBars(mk(name, cluster=cl), bars(c, start="2012-01-02", rng=0.4),
                               date(2012, 6, 1))
    return out


def _kw(data):
    m = list(data)
    return {"priority": m, "caps": CAPS, "risk_per_trade": 0.005,
            "fx": fx_const("2011-12-01", 1000),
            "costs": synthetic(m), "synthetic": True}


def test_random_schedule_counts_and_parallel_runs() -> None:
    data = _synthetic_universe()
    s = schedule(data, {"A": 5, "B": 3}, P, seed=1)
    assert len(s["A"]) == 5 and len(s["B"]) == 3 and set(s["A"].values()) <= {-1, 1}
    res = run_many(data, P, {"A": 5, "B": 3}, n_runs=2, processes=2, **_kw(data))
    assert len(res) == 2 and all(x["counts"]["trades_per_market"]["A"] <= 5 for x in res)
    assert res[0]["seed"] != res[1]["seed"]


def test_end_to_end_criteria_on_synthetic_prices() -> None:
    data = _synthetic_universe()
    r = run(data, P, **_kw(data))
    pay = r.sealed.open_synthetic()
    st = run(data, P, **{**_kw(data), "costs": synthetic(list(data)).stressed(1.5)}).sealed \
        .open_synthetic()
    st_r = v.daily_returns(st["equity"])
    rand = run_many(data, P, r.counts["trades_per_market"], n_runs=4, processes=1, **_kw(data))
    rand_r = [x["sealed"].open_synthetic()["trades"]["r"].mean() for x in rand]
    out = v.criteria(trades=pay["trades"], equity=pay["equity"],
                     sectors={"A": "indices", "B": "metals", "C": "energy", "D": "fx"},
                     trial_sharpes=[0.3, 0.4, 0.5], risk=0.005,
                     stressed={"pf": v.profit_factor(st["trades"]["net_aud"]),
                               "sharpe": v.sharpe(st_r)}, random_r=rand_r, years=3.5)
    assert set(out["criteria"]) == set(range(1, 9)) and out["go"] is None
    assert out["criteria"][1] is False                         # < 300 trades on 4 markets
