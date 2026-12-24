"""Study 2 validation suite and random-entry benchmark on SYNTHETIC prices only (G2). Every
criterion is tested just above and just below its threshold (H3)."""

from __future__ import annotations

from datetime import date

import numpy as np
import pandas as pd
import pytest

from tests.test_s2_engine import CAPS, P, bars, fx_const, mk
from tradealgo.s2 import validation as v
from tradealgo.s2.costs import synthetic
from tradealgo.s2.engine import MarketBars, indicators, run
from tradealgo.s2.random_entries import RandomEntryPolicy, run_all, valid
from tradealgo.s2.stats import dsr_from_moments


def _eq(values, start="2015-01-05") -> pd.Series:
    """A K2 daily equity series (one row per trading date)."""
    return pd.Series(values, index=pd.bdate_range(start, periods=len(values)), dtype=float)


# ---- basic metrics -------------------------------------------------------------------------------
def test_max_drawdown_and_profit_factor_known_values() -> None:
    assert v.max_drawdown(pd.Series([1.0, 2.0, 1.0, 3.0])) == pytest.approx(0.5)
    assert v.profit_factor(pd.Series([3.0, -1.0, -2.0])) == pytest.approx(1.0)


def test_daily_returns_one_per_day_first_against_start_equity() -> None:
    r = v.daily_returns(_eq([100, 101, 102]), 100.0)
    assert len(r) == 3 and r.iloc[0] == 0.0 and r.iloc[1] == pytest.approx(0.01)
    r2 = v.daily_returns(_eq([105, 105]), 100.0)                 # day 1 P&L is never dropped
    assert r2.iloc[0] == pytest.approx(0.05)


def test_sharpe_of_known_series_with_observed_k() -> None:
    r = pd.Series([0.01, -0.005] * 130)
    assert v.obs_k(r, 1.0) == 260
    assert v.sharpe(r, 260) == pytest.approx(r.mean() / r.std(ddof=1) * np.sqrt(260))
    d = _eq(list(100 * np.cumprod(1 + r.to_numpy())))
    rr = v.daily_returns(d, 100.0)
    assert v.sharpe_of(d, 100.0, 2.0) == pytest.approx(rr.mean() / rr.std(ddof=1) * np.sqrt(130))


def test_monte_carlo_extremes_and_edge_halving() -> None:
    win = v.mc_trades(np.ones(50), 0.005, n_draws=200)
    assert win["dd_p95"] == 0 and win["p_loss"] == 0
    assert v.mc_trades(-np.ones(50), 0.005, n_draws=200)["p_loss"] == 1.0
    r = np.r_[np.full(40, 2.0), np.full(60, -1.0)]               # mean 0.2
    assert v.mc_edge_halved(r, 0.005, n_draws=500)["cagr_median"] < \
        v.mc_trades(r, 0.005, n_draws=500)["cagr_median"]


def test_monte_carlo_p95_matches_an_independent_computation() -> None:
    r = np.r_[np.full(40, 2.0), np.full(60, -1.0)]
    out = v.mc_trades(r, 0.01, n_draws=2000, seed=5)
    rng = np.random.default_rng(5)
    d = rng.choice(r, size=(2000, len(r)), replace=True)
    eq = np.concatenate([np.ones((2000, 1)), np.cumprod(1 + d * 0.01, axis=1)], axis=1)
    dd = np.max(1 - eq / np.maximum.accumulate(eq, axis=1), axis=1)
    assert out["dd_p95"] == pytest.approx(np.quantile(dd, 0.95))
    assert out["dd_p95"] > out["dd_median"]


def test_block_bootstrap_constant_returns() -> None:
    r = pd.Series(np.full(600, 0.001))
    assert v.block_bootstrap_p5(r, 480, n_draws=100) == pytest.approx(1.001 ** 480 - 1)


def test_block_bootstrap_uses_3_month_blocks_and_10000_draws() -> None:
    rng = np.random.default_rng(9)
    r = pd.Series(rng.normal(0.0003, 0.01, 1500))
    got = v.block_bootstrap_p5(r, 483, seed=4)
    g = np.random.default_rng(4)
    x = r.to_numpy()
    nb = int(np.ceil(483 / 63))
    st = g.integers(0, len(x) - 63 + 1, size=(10_000, nb))
    path = x[(st[:, :, None] + np.arange(63)).reshape(10_000, -1)[:, :483]]
    assert got == pytest.approx(np.quantile(np.prod(1 + path, axis=1) - 1, 0.05))


def test_deflated_sharpe_uses_variance_floor() -> None:
    rng = np.random.default_rng(3)
    r = pd.Series(rng.normal(0.0005, 0.006, 3000))
    out = v.deflated(r, [0.50, 0.51, 0.52], k=250.0)
    assert out["var_used"] == pytest.approx(v.VAR_FLOOR)
    sk, ku = v.moments(r)
    want = dsr_from_moments(v.sharpe(r, 250.0), 3, v.VAR_FLOOR, 12, sk, ku, 250.0, t_obs=3000)
    assert out["dsr"] == pytest.approx(want, abs=1e-12)


def test_deflated_sharpe_t_is_the_number_of_returns_and_k_is_observed() -> None:
    """K2: T = number of daily returns (not years x 252); sr0 converts with the same k."""
    rng = np.random.default_rng(8)
    r = pd.Series(rng.normal(0.0004, 0.006, 1500))
    sk, ku = v.moments(r)
    got = v.deflated(r, [0.2, 0.9], k=260.0)["dsr"]
    sr = r.mean() / r.std(ddof=1)
    var = np.var([0.2, 0.9], ddof=1)
    from tradealgo.s2.stats import N01, expected_max_sr
    sr0 = expected_max_sr(2, var / 260.0)
    want = N01.cdf((sr - sr0) * np.sqrt(1500 - 1) / np.sqrt(1 - sk * sr + (ku - 1) / 4 * sr ** 2))
    assert got == pytest.approx(want, abs=1e-12)
    assert got != pytest.approx(v.deflated(r, [0.2, 0.9], k=252.0)["dsr"], abs=1e-9)


# ---- breadth, stability ------------------------------------------------------------------------
def test_breadth_uses_mean_r_not_aud_and_best_year_from_daily_pnl() -> None:
    # market A: AUD mean positive (+10, -2) but R mean negative (+0.5, -2.0)
    t = pd.DataFrame({"market": ["A", "A", "B", "C"], "net_aud": [10.0, -2.0, -5.0, 1.0],
                      "r": [0.5, -2.0, -1.0, 0.2]})
    eq = pd.Series([1010.0, 1004.0, 1009.0],
                   index=pd.to_datetime(["2015-06-01", "2016-06-01", "2017-06-01"]))
    b = v.breadth(t, {"A": "indices", "B": "metals", "C": "energy"}, eq, 1000.0)
    assert b["markets_positive"] == 1 and b["sectors_positive"] == 1
    # yearly P&L: 2015 +10, 2016 -6, 2017 +5 -> without the best year (2015): -1
    assert b["net_without_best_year"] == pytest.approx(-1.0)


def test_sub_periods_from_previous_period_end() -> None:
    idx = pd.to_datetime(["2015-12-31", "2018-12-31", "2021-12-31", "2024-12-31"])
    sub = v.sub_period_returns(pd.Series([110.0, 99.0, 120.0, 132.0], index=idx), 100.0)
    assert sub[0] == pytest.approx(0.1)                    # first period from start equity
    assert sub[1] == pytest.approx(99 / 110 - 1) and sub[3] == pytest.approx(0.1)


# ---- criteria thresholds: just above and just below (H3) ----------------------------------------
def base_metrics() -> dict:
    return {"n_trades": 400, "trades_per_market": {f"M{i}": 40 for i in range(10)},
            "n_universe": 10, "sharpe": 0.8, "max_dd": 0.10, "mc_dd_p95": 0.20,
            "sectors_positive": 4, "markets_positive": 8, "net_without_best_year": 100.0,
            "pf_stress": 1.3, "sharpe_stress": 0.5, "dsr": 0.99, "expectancy_r": 0.30,
            "random_r": list(np.linspace(-0.2, 0.1, 1000)),
            "random_r_in_tol": list(np.linspace(-0.2, 0.1, 900)),
            "sub_period_returns": [0.1, 0.1, 0.1, 0.1]}


def test_base_metrics_pass_all_eight() -> None:
    assert all(v.judge(base_metrics()).values())


def _tpm(low):
    d = {f"M{i}": 40 for i in range(10)}
    d["M3"] = low
    return d


CASES = [  # (criterion, field, passing value, failing value)
    (1, "n_trades", 300, 299),
    (1, "trades_per_market", _tpm(20), _tpm(19)),
    (1, "trades_per_market", {f"M{i}": 40 for i in range(10)}, {f"M{i}": 40 for i in range(9)}),
    (2, "sharpe", 0.40, 0.3999),
    (3, "max_dd", 0.2499, 0.25),
    (3, "mc_dd_p95", 0.3499, 0.35),
    (4, "sectors_positive", 3, 2),
    (4, "markets_positive", 5, 4),
    (4, "net_without_best_year", 0.01, 0.0),
    (5, "pf_stress", 1.0001, 1.0),
    (5, "sharpe_stress", 0.2001, 0.20),
    (6, "dsr", 0.95, 0.9499),
    (8, "sub_period_returns", [0.1, 0.1, 0.1, -0.1], [0.1, 0.1, -0.1, -0.1]),
    (8, "sub_period_returns", [0.1, 0.1, 0.1, 0.0], [0.1, 0.1, 0.0, 0.0]),
]


@pytest.mark.parametrize(("crit", "field", "ok", "bad"), CASES)
def test_criterion_threshold_both_sides(crit, field, ok, bad) -> None:
    m = base_metrics()
    assert v.judge({**m, field: ok})[crit] is True
    assert v.judge({**m, field: bad})[crit] is False
    others = {k: x for k, x in v.judge({**m, field: bad}).items() if k != crit}
    assert all(others.values())


def test_criterion_7_is_the_95th_percentile_not_the_median() -> None:
    m = base_metrics()
    rr = list(np.linspace(0.0, 1.0, 1001))                    # p95 = 0.95, median = 0.5
    assert v.judge({**m, "random_r": rr, "random_r_in_tol": rr,
                    "expectancy_r": 0.9501})[7] is True
    assert v.judge({**m, "random_r": rr, "random_r_in_tol": rr,
                    "expectancy_r": 0.95})[7] is False
    assert v.judge({**m, "random_r": rr, "random_r_in_tol": rr,
                    "expectancy_r": 0.7})[7] is False   # above the median


def test_go_needs_e1_and_both_roll_variants() -> None:
    e1_ok = {2: True, 5: True, 6: True}
    rv_ok = {"first_day": True, "last_day": True}
    assert v.go_decision(True, e1_ok, rv_ok) is True
    assert v.go_decision(False, e1_ok, rv_ok) is False
    assert v.go_decision(True, {**e1_ok, 5: False}, rv_ok) is False
    assert v.go_decision(True, e1_ok, {**rv_ok, "last_day": False}) is False
    assert v.go_decision(True, e1_ok, {**rv_ok, "first_day": False}) is False
    assert v.go_decision(True, None, rv_ok) is None
    assert v.go_decision(True, e1_ok, None) is None
    with pytest.raises(ValueError):
        v.go_decision(True, e1_ok, {"first_day": True})


def test_e1_thresholds_both_sides() -> None:
    ok = {"sharpe": 0.40, "pf_stress": 1.0001, "sharpe_stress": 0.2001, "dsr": 0.95}
    assert all(v.e1_checks(ok).values())
    assert v.e1_checks({**ok, "sharpe": 0.3999})[2] is False
    assert v.e1_checks({**ok, "pf_stress": 1.0})[5] is False
    assert v.e1_checks({**ok, "sharpe_stress": 0.20})[5] is False
    assert v.e1_checks({**ok, "dsr": 0.9499})[6] is False


def test_tripwires_both_sides() -> None:
    assert not any(v.tripwires(1.5, 0.55, 0.95).values())
    t = v.tripwires(1.5001, 0.5501, 0.9501)
    assert t == {"sharpe": True, "win_rate": True, "log_equity_r2": True}
    assert v.log_equity_r2(pd.Series(np.exp(np.arange(100) * 0.01))) == pytest.approx(1.0)


def test_holdout_verdict_both_sides() -> None:
    kw = {"holdout_max_dd": 0.20, "holdout_return": -0.05, "oos_mc_dd_p95": 0.20,
          "oos_boot_p5": -0.05}
    assert v.holdout_verdict(n_trades=40, **kw) == "PASS"
    assert v.holdout_verdict(n_trades=39, **kw) == "INCONCLUSIVE"
    assert v.holdout_verdict(n_trades=40, **{**kw, "holdout_max_dd": 0.2001}) == "FAIL"
    assert v.holdout_verdict(n_trades=40, **{**kw, "holdout_return": -0.0501}) == "FAIL"


def test_benchmarks() -> None:
    c = pd.Series([100.0, 101.0, 102.0], index=pd.to_datetime(["2015-01-05", "2015-01-06",
                                                              "2015-01-09"]))
    r = v.buy_and_hold(c, -0.0365)
    assert r.iloc[1] == pytest.approx(102 / 101 - 1 - 0.0001 * 3)
    rng = np.random.default_rng(0)
    df = pd.DataFrame(rng.normal(0, [0.01, 0.02], (200, 2)), columns=["A", "B"])
    assert len(v.equal_risk_basket(df)) == 200 - 60


# ---- random-entry benchmark (criterion 7, H2) ---------------------------------------------------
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


def _kw(data, caps=CAPS):
    m = list(data)
    return {"priority": m, "caps": caps, "risk_per_trade": 0.005,
            "fx": fx_const("2011-12-01", 1000), "costs": synthetic(m), "synthetic": True}


def _policy_run(data, target, seed, direction, caps=CAPS):
    pol = RandomEntryPolicy(data, P, target, seed, direction)
    r = run(data, P, entry_policy=pol, **_kw(data, caps))
    return r, r.sealed.open_synthetic()["trades"]


def test_direction_rule_is_required() -> None:
    data = _synthetic_universe()
    with pytest.raises(ValueError, match="direction"):
        RandomEntryPolicy(data, P, {"A": 5}, 1, "long")
    with pytest.raises(TypeError):
        RandomEntryPolicy(data, P, {"A": 5}, 1)                       # no default
    with pytest.raises(ValueError, match="direction"):
        run_all(data, P, {"A": 5}, 1, direction="", processes=1, **_kw(data))


def test_random_direction_is_50_50() -> None:
    data = _synthetic_universe()
    dirs = []
    for seed in range(6):
        _, t = _policy_run(data, {"A": 20, "B": 20, "C": 20, "D": 20}, seed, "random")
        dirs += list(t.direction)
    share_long = np.mean([d == "long" for d in dirs])
    assert len(dirs) > 150 and 0.4 < share_long < 0.6


def test_filter_direction_follows_the_ema_filter() -> None:
    data = _synthetic_universe()
    _, t = _policy_run(data, {"A": 20, "B": 20}, 3, "filter")
    for _, x in t.iterrows():
        ind = indicators(data[x.market].bars.reset_index(drop=True), P)
        want = "long" if ind.ema_f[x.signal_idx] > ind.ema_s[x.signal_idx] else "short"
        assert x.direction == want


def test_entries_only_on_eligible_days_and_counts_matched() -> None:
    data = _synthetic_universe()
    target = {"A": 15, "B": 12, "C": 10, "D": 8}
    pol = RandomEntryPolicy(data, P, target, 11, "random")
    r = run(data, P, entry_policy=pol, **_kw(data))
    t = r.sealed.open_synthetic()["trades"]
    dropped = pol.finish()
    got = r.counts["trades_per_market"]
    assert all(got[m] + dropped[m] == target[m] for m in target)     # every draw accounted for
    assert (r.decisions.reason_code == "OK").all()                   # no caps bind here
    for _, x in t.iterrows():
        b = data[x.market].bars.reset_index(drop=True)
        ind = indicators(b, P)
        assert b.day[x.signal_idx] >= data[x.market].first_entry_day
        assert ind.ema_f[x.signal_idx] != ind.ema_s[x.signal_idx]
    # flat when entering: no overlap with the previous trade of the same market
    for _, g in t.groupby("market"):
        assert (g.signal_idx.to_numpy()[1:] >= g.exit_idx.to_numpy()[:-1]).all()


def test_blocked_entries_are_redrawn() -> None:
    data = _synthetic_universe()
    data = {"A": data["A"], "B": MarketBars(mk("B"), data["B"].bars, data["B"].first_entry_day)}
    caps = {**CAPS, "equity": 0.005}                                  # one equity position
    target = {"A": 6, "B": 6}
    pol = RandomEntryPolicy(data, P, target, 2, "random")
    r = run(data, P, entry_policy=pol, **_kw(data, caps))
    n_cap = int((r.decisions.reason_code == "CLUSTER_CAP").sum())
    dropped = pol.finish()
    got = r.counts["trades_per_market"]
    assert n_cap > 0
    assert all(got[m] + dropped[m] == target[m] for m in target)     # blocked still needed
    assert len(r.decisions) == sum(got.values()) + n_cap


def test_validity_rule_both_sides() -> None:
    target = {"A": 50, "B": 50}
    assert valid({"A": 48, "B": 50}, target) and not valid({"A": 47, "B": 50}, target)
    assert valid({"A": 52, "B": 50}, target) and not valid({"A": 53, "B": 50}, target)
    big = {f"M{i}": 20 for i in range(10)}                            # total 200, 5% = 10
    assert valid({**big, "M0": 18, "M1": 18, "M2": 18, "M3": 18, "M4": 18}, big)
    assert not valid({**big, "M0": 18, "M1": 18, "M2": 18, "M3": 18, "M4": 18, "M5": 19}, big)


def test_run_all_keeps_every_run_and_flags_the_within_tolerance_ones() -> None:
    """J2: exactly n runs, consecutive seeds, none replaced; within = 4 per market, 5% total;
    median_ok = median total within 5% of the strategy's."""
    data = _synthetic_universe()
    res = run_all(data, P, {"A": 4, "B": 7}, 6, direction="random", processes=1, **_kw(data))
    assert [x["seed"] for x in res["runs"]] == list(range(20261224, 20261230))
    for x in res["runs"]:
        assert x["within"] == valid(x["per_market"], {"A": 4, "B": 7}, 4, 0.05)
    assert res["n_within"] == sum(x["within"] for x in res["runs"])
    assert res["totals"] == [sum(x["per_market"].values()) for x in res["runs"]]
    assert res["median_total"] == float(np.median(res["totals"]))
    bad = run_all(data, P, {"A": 5000}, 3, direction="random", processes=1, **_kw(data))
    assert len(bad["runs"]) == 3 and bad["n_within"] == 0 and not bad["median_ok"]


def test_median_total_rule_is_5_percent_both_sides(monkeypatch) -> None:
    from tradealgo.s2 import random_entries as re_
    data = _synthetic_universe()
    target = {"A": 50, "B": 50}
    for got, ok in ((95, True), (94, False), (105, True), (106, False)):
        monkeypatch.setattr(re_, "_one", lambda a, g=got: {
            "seed": a[3], "per_market": {"A": g // 2, "B": g - g // 2}, "sealed": None,
            "dropped": {}, "periods": {}})
        assert re_.run_all(data, P, target, 3, direction="random", processes=1,
                           **_kw(data))["median_ok"] is ok, got


def test_random_run_mean_r_stays_sealed_on_real_data() -> None:
    data = _synthetic_universe()
    kw = {**_kw(data), "synthetic": False}
    res = run_all(data, P, {"A": 5}, 1, direction="random", processes=1, **kw)
    from tradealgo.s2.engine import SealedError
    with pytest.raises(SealedError):
        res["runs"][0]["sealed"].open_synthetic()


def test_end_to_end_criteria_on_synthetic_prices() -> None:
    data = _synthetic_universe()
    r = run(data, P, **_kw(data))
    pay = r.sealed.open_synthetic()
    st = run(data, P, **{**_kw(data), "costs": synthetic(list(data)).stressed(1.5)}).sealed \
        .open_synthetic()
    rand = run_all(data, P, r.counts["trades_per_market"], 3, direction="random", processes=1,
                   **_kw(data))
    rand_r = [x["sealed"].open_synthetic()["mean_net_r"] for x in rand["runs"]]
    out = v.criteria(trades=pay["trades"], daily=pay["daily_equity"],
                     sectors={"A": "indices", "B": "metals", "C": "energy", "D": "fx"},
                     trial_sharpes=[0.3, 0.4, 0.5], risk=0.005, start_equity=5000.0,
                     stressed={"pf": v.profit_factor(st["trades"]["net_aud"]),
                               "sharpe": v.sharpe_of(st["daily_equity"], 5000.0, 3.5)},
                     random_r=rand_r, random_r_in_tol=rand_r, years=3.5)
    assert set(out["criteria"]) == set(range(1, 9)) and out["go"] is None
    assert out["criteria"][1] is False                         # < 300 trades on 4 markets
    assert set(out["tripwires"]) == {"sharpe", "win_rate", "log_equity_r2"}


# ---- second gate review: tests for missed plants (H3) --------------------------------------------
def test_breadth_sector_expectancy_is_the_mean_not_the_median() -> None:
    t = pd.DataFrame({"market": ["A", "A", "A"], "net_aud": [3.0, -1.0, -1.0],
                      "r": [3.0, -1.0, -1.0]})                   # mean +0.33, median -1
    eq = pd.Series([1001.0], index=pd.to_datetime(["2015-06-01"]))
    b = v.breadth(t, {"A": "indices"}, eq, 1000.0)
    assert b["sectors_positive"] == 1 and b["markets_positive"] == 1


def test_random_entries_never_on_a_neutral_filter_day() -> None:
    flat = MarketBars(mk("F"), bars([100.0] * 120, start="2012-01-02", gap=0.0),
                      date(2012, 1, 1))                           # EMAs equal every day
    pol = RandomEntryPolicy({"F": flat}, P, {"F": 5}, 1, "random")
    assert len(pol.elig["F"]) == 0 and pol.need["F"] == 0
    assert all(pol.pick("F", i) == 0 for i in range(120))


def test_tripwire_blocks_a_go() -> None:
    e1 = {2: True, 5: True, 6: True}
    rv = {"first_day": True, "last_day": True}
    assert v.go_decision(True, e1, rv, {"sharpe": False, "win_rate": False,
                                        "log_equity_r2": False}) is True
    assert v.go_decision(True, e1, rv, {"sharpe": True, "win_rate": False,
                                        "log_equity_r2": False}) is None


# ---- I3/I4: official direction, sequential sampling, calibration, evenness -----------------------
def test_official_direction_is_random_50_50() -> None:
    from tradealgo.s2.random_entries import OFFICIAL_DIRECTION
    assert OFFICIAL_DIRECTION == "random"


def test_entry_chance_is_needed_over_estimated_flat_days_left() -> None:
    data = _synthetic_universe()
    pol = RandomEntryPolicy(data, P, {"A": 10}, 1, "random", {"A": 0.5})
    e = pol.elig["A"]
    i = int(e[len(e) - 40])                              # 40 eligible days left incl. today
    assert pol.chance("A", i) == pytest.approx(10 / (40 * 0.5))
    pol.need["A"] = 3
    assert pol.chance("A", i) == pytest.approx(3 / 20)
    assert pol.chance("A", int(e[-1])) == 1.0            # last eligible day: capped at 1


def test_blocked_entry_still_counts_as_needed() -> None:
    data = _synthetic_universe()
    pol = RandomEntryPolicy(data, P, {"A": 5}, 1, "random", {"A": 1e-9})   # chance 1
    i = int(pol.elig["A"][0])
    assert pol.pick("A", i) != 0 and pol.need["A"] == 4
    pol.blocked("A", i)
    assert pol.need["A"] == 5


def test_calibrated_runs_hit_the_target_counts() -> None:
    from tradealgo.s2.random_entries import calibrate
    data = _synthetic_universe()
    target = {"A": 4, "B": 7, "C": 8, "D": 6}            # well inside capacity (A holds ~70 d)
    kw = _kw(data)
    share = calibrate(data, P, target, seeds=(1, 2), rounds=2, **kw)
    assert all(0.0 < v <= 1.0 for v in share.values())
    ok = 0
    for seed in range(10):
        pol = RandomEntryPolicy(data, P, target, 100 + seed, "random", share)
        got = run(data, P, entry_policy=pol, **kw).counts["trades_per_market"]
        ok += valid(got, target)
        assert sum(got.values()) + sum(pol.finish().values()) == sum(target.values())
    assert ok >= 8, ok


def test_calibration_reads_counts_only() -> None:
    """calibrate never opens a sealed result: it must work on real-mode (sealed) runs."""
    from tradealgo.s2.random_entries import calibrate
    data = _synthetic_universe()
    kw = {**_kw(data), "synthetic": False}
    share = calibrate(data, P, {"A": 5, "B": 5}, seeds=(1,), rounds=1, **kw)
    assert set(share) == set(data)


def test_entries_spread_evenly_over_time() -> None:
    """Entries per flat eligible day are about the same in each quarter of the eligible days
    (option b does not bunch entries at the end, unlike the H2 redraw policy)."""
    from tradealgo.s2.random_entries import calibrate
    rng = np.random.default_rng(5)
    c = list(100 * np.exp(np.cumsum(rng.normal(0, 0.01, 1600))))
    data = {"A": MarketBars(mk("A"), bars(c, start="2012-01-02", gap=0.0), date(2012, 6, 1))}
    target = {"A": 30}
    share = calibrate(data, P, target, seeds=(1, 2, 3, 4), rounds=4, **_kw(data))
    ent, flat = np.zeros(4), np.zeros(4)
    for seed in range(20):
        pol = RandomEntryPolicy(data, P, target, seed, "random", share)
        r = run(data, P, entry_policy=pol, **_kw(data))
        e = pol.elig["A"]
        q = lambda idx, e=e: np.histogram(np.searchsorted(e, idx) / len(e), 4, (0, 1))[0]  # noqa: E731
        ent += q(r.sealed.open_synthetic()["trades"]["signal_idx"].to_numpy())
        flat += q(np.asarray(pol.asked_idx["A"]))
    rate = ent / flat
    assert rate.max() / rate.min() < 1.6, rate      # H2 redraw policy: entries piled at the end
    assert ent[3] / ent.sum() < 0.35, ent


def test_period_counts_uses_the_four_3_year_periods() -> None:
    from tradealgo.s2.random_entries import period_counts
    d = pd.Series(pd.to_datetime(["2013-01-02", "2015-12-31", "2016-01-04", "2021-06-01",
                                  "2024-12-31", "2012-12-31"]))
    assert period_counts(d) == {"2013-2015": 2, "2016-2018": 1, "2019-2021": 1, "2022-2024": 1}


# ---- third (fresh) blind round: tests for its misses (I5) ----------------------------------------
def test_market_with_zero_expectancy_is_not_positive() -> None:
    t = pd.DataFrame({"market": ["A", "A", "B"], "r": [1.0, -1.0, 0.5], "net_aud": [1, -1, 1]})
    b = v.breadth(t, {"A": "indices", "B": "fx"}, pd.Series([1.0], index=[pd.Timestamp(
        "2015-06-01")]), 1.0)
    assert b["markets_positive"] == 1 and b["sectors_positive"] == 1


def test_edge_halving_shifts_by_half_the_mean_not_scales() -> None:
    r = np.r_[np.full(40, 2.0), np.full(60, -1.0)]               # mean 0.2
    got = v.mc_edge_halved(r, 0.005, n_draws=300)
    assert got == v.mc_trades(r - 0.1, 0.005, n_draws=300)
    assert got != v.mc_trades(r * 0.5, 0.005, n_draws=300)


def test_criteria_drawdown_uses_every_daily_close() -> None:
    eq = _eq([100, 101, 90, 102, 103, 104, 105, 106, 107, 108, 109, 110])   # dip on day 3
    t = pd.DataFrame({"market": ["A"] * 4, "r": [1.0, -1.0, 2.0, 0.5],
                      "net_aud": [5.0, -5.0, 10.0, 2.5], "risk_aud": [5.0] * 4})
    out = v.criteria(trades=t, daily=eq, sectors={"A": "indices"}, trial_sharpes=[0.1, 0.2],
                     stressed={"pf": 1.5, "sharpe": 0.5}, random_r=[0.0] * 20,
                     random_r_in_tol=[0.0] * 20, risk=0.005,
                     start_equity=100.0, years=1.0)
    assert out["metrics"]["max_dd"] == pytest.approx(1 - 90 / 101)


def test_first_entry_day_itself_is_eligible() -> None:
    data = _synthetic_universe()
    m = data["A"]
    b = m.bars.reset_index(drop=True)
    i0 = int(np.flatnonzero(pd.to_datetime(b["day"]).dt.date.to_numpy() >= m.first_entry_day)[0])
    pol = RandomEntryPolicy(data, P, {"A": 1}, 1, "random")
    ind = indicators(b, P)
    assert pd.notna(ind.atr[i0]) and ind.ema_f[i0] != ind.ema_s[i0]
    assert pol.elig["A"][0] == i0


def test_calibration_share_ignores_days_after_the_last_needed_entry() -> None:
    data = _synthetic_universe()
    pol = RandomEntryPolicy(data, P, {"A": 1}, 1, "random", {"A": 1e-9})   # enters at once
    e = pol.elig["A"]
    assert pol.pick("A", int(e[0])) != 0 and pol.need["A"] == 0
    for i in e[50:100]:                                               # flat, nothing needed
        pol.pick("A", int(i))
    assert pol.asked["A"] == 1 and pol.observed_share()["A"] == 1.0


# ---- own mutation sweep before the final blind round (I5) ----------------------------------------
def _crit(trades, eq=None, random_r=None, **kw):
    eq = eq if eq is not None else _eq([100, 101, 90, 102, 103, 104, 105, 106, 107, 108])
    return v.criteria(trades=trades, daily=eq, sectors={"A": "indices"},
                      trial_sharpes=[0.1, 0.2],
                      stressed=kw.pop("stressed", {"pf": 1.5, "sharpe": 0.5}),
                      random_r=random_r if random_r is not None else [0.0] * 20,
                      random_r_in_tol=kw.pop("random_r_in_tol", None) or (
                          random_r if random_r is not None else [0.0] * 20), risk=0.005,
                      start_equity=100.0, years=1.0, **kw)


def _skewed_trades():
    r = [3.0, -1.0, -1.0, -1.0, 2.0]                         # mean 0.4, median -1
    return pd.DataFrame({"market": ["A"] * 5, "r": r, "net_aud": [x * 5 for x in r],
                         "risk_aud": [5.0] * 5})


def test_expectancy_and_win_rate_are_means_over_trades() -> None:
    out = _crit(_skewed_trades())
    assert out["metrics"]["expectancy_r"] == pytest.approx(0.4)
    assert out["win_rate"] == pytest.approx(0.4)
    t = pd.concat([_skewed_trades()] * 2 + [pd.DataFrame(
        {"market": ["A"] * 3, "r": [0.0] * 3, "net_aud": [0.0] * 3, "risk_aud": [5.0] * 3})])
    t = pd.concat([t, t.iloc[:1]])                        # 5 wins, 3 zero, 6 losses of 14
    assert _crit(t)["win_rate"] == pytest.approx(5 / 14)  # zero net is not a win


def test_criterion_7_needs_strictly_above_the_95th_percentile() -> None:
    t = _skewed_trades()
    assert _crit(t, random_r=[0.4] * 20)["criteria"][7] is False          # equal: fails
    assert _crit(t, random_r=[0.39] * 20)["criteria"][7] is True


def test_all_8_needs_every_criterion() -> None:
    out = _crit(_skewed_trades())
    assert out["all_8"] == all(out["criteria"].values()) and out["all_8"] is False


def test_random_run_mean_r_is_the_mean() -> None:
    data = _synthetic_universe()
    res = run_all(data, P, {"A": 8, "B": 6}, 1, direction="random", processes=1, **_kw(data))
    x = res["runs"][0]
    pol = RandomEntryPolicy(data, P, {"A": 8, "B": 6}, x["seed"], "random")
    t = run(data, P, entry_policy=pol, **_kw(data)).sealed.open_synthetic()["trades"]
    assert t["r"].mean() != t["r"].median()
    assert x["sealed"].open_synthetic()["mean_net_r"] == pytest.approx(t["r"].mean())


def test_sharpe_uses_the_mean_and_interval_too() -> None:
    r = pd.Series([0.03, -0.01, -0.01, -0.01, 0.02] * 40)
    want = r.mean() / r.std(ddof=1) * np.sqrt(255)
    assert v.sharpe(r, 255) == pytest.approx(want)
    assert v.sharpe_interval(r, 255)["sharpe"] == pytest.approx(want)


def test_profit_factor_with_no_losses_is_infinite() -> None:
    assert v.profit_factor(pd.Series([1.0, 2.0])) == float("inf")


def test_monte_carlo_cagr_median_known_value() -> None:
    out = v.mc_trades(np.ones(100), 0.01, n_draws=50, years=2.0)
    assert out["cagr_median"] == pytest.approx(1.01 ** 50 - 1)


def test_gross_edge_multiple_is_mean_over_mean() -> None:
    t = pd.DataFrame({"market": ["A"] * 3, "risk_aud": [1.0] * 3,
                      "gross_mid_aud": [3.0, 0.0, 0.0], "net_aud": [2.0, -1.0, -3.0]})
    g = v.gross_edge_multiple(t, {"A": "indices"})                  # g mean 1, c mean 5/3
    assert g["overall"] == pytest.approx(1.0 / (5 / 3))


def test_deflated_sharpe_single_trial_uses_the_floor() -> None:
    r = pd.Series(np.random.default_rng(1).normal(0.001, 0.01, 500))
    assert v.deflated(r, [0.5], 2.0)["var_used"] == v.VAR_FLOOR


def test_yearly_pnl_first_day_from_start_equity() -> None:
    eq = pd.Series([105.0, 110.0, 120.0], index=pd.to_datetime(["2015-06-01", "2015-12-31",
                                                                "2016-01-04"]))
    y = v.yearly_pnl(eq, 100.0)
    assert y[2015] == pytest.approx(10.0) and y[2016] == pytest.approx(10.0)


def test_sub_period_boundaries_and_first_period_start() -> None:
    eq = pd.Series([100.0, 110.0, 121.0, 133.1, 146.41, 150.0],
                   index=pd.to_datetime(["2013-01-01", "2015-12-31", "2016-01-01",
                                         "2018-12-31", "2019-01-01", "2024-12-31"]))
    out = v.sub_period_returns(eq, 90.0)
    assert out[0] == pytest.approx(110 / 90 - 1)         # K2: from the start equity
    assert out[1] == pytest.approx(133.1 / 110 - 1)      # from the previous period's end
    assert out[2] == pytest.approx(146.41 / 133.1 - 1)
    assert out[3] == pytest.approx(150.0 / 146.41 - 1)


def test_log_equity_r2_needs_three_points() -> None:
    assert np.isnan(v.log_equity_r2(pd.Series([1.0, 2.0])))
    assert v.log_equity_r2(pd.Series([1.0, 2.0, 4.0])) == pytest.approx(1.0)


def test_calibration_share_counts_the_last_active_day() -> None:
    data = _synthetic_universe()
    pol = RandomEntryPolicy(data, P, {"A": 3}, 1, "random", {"A": 1e9})    # chance ~0
    e = pol.elig["A"]
    for i in e[:4]:
        assert pol.pick("A", int(i)) == 0
    assert pol.observed_share()["A"] == pytest.approx(4 / 4)
    pol2 = RandomEntryPolicy(data, P, {"A": 3}, 1, "random", {"A": 1e9})
    for i in e[[0, 2, 3]]:                                       # day e[1] spent in a position
        pol2.pick("A", int(i))
    assert pol2.observed_share()["A"] == pytest.approx(3 / 4)


# ---- K2: daily series statistics ------------------------------------------------------------
def test_empty_sub_period_is_nan_and_fails_criterion_8() -> None:
    eq = pd.Series([100.0, 110.0, 121.0], index=pd.to_datetime(["2013-06-03", "2017-06-01",
                                                                "2020-06-01"]))
    out = v.sub_period_returns(eq, 100.0)
    assert np.isnan(out[3]) and out[0] == pytest.approx(0.0)
    m = {**base_metrics(), "sub_period_returns": [0.1, 0.1, -0.1, float("nan")]}
    assert v.judge(m)[8] is False
    m["sub_period_returns"] = [0.1, 0.1, 0.1, float("nan")]
    assert v.judge(m)[8] is True


def test_last_test_day_stays_in_2024_for_sub_periods_and_years() -> None:
    eqd = pd.Series([1.0, 2.0], index=pd.to_datetime(["2022-01-03", "2024-12-31"]))
    assert v.sub_period_returns(eqd, 1.0)[3] == pytest.approx(1.0)
    y = v.yearly_pnl(eqd, 1.0)
    assert list(y.index) == [2022, 2024] and y[2024] == pytest.approx(1.0)


def test_criteria_use_observed_k_and_report_it() -> None:
    out = _crit(_skewed_trades(), eq=_eq([100, 101, 90, 102, 103, 104, 105, 106]))
    assert out["metrics"]["k"] == 8
    r = v.daily_returns(_eq([100, 101, 90, 102, 103, 104, 105, 106]), 100.0)
    assert out["metrics"]["sharpe"] == pytest.approx(r.mean() / r.std(ddof=1) * np.sqrt(8))


# ---- J2: criterion 7 against all runs AND the within-tolerance runs -----------------------------
def test_criterion_7_must_beat_both_all_runs_and_within_tolerance_runs() -> None:
    m = base_metrics()
    lo, hi = list(np.linspace(0, 0.5, 1000)), list(np.linspace(0, 0.9, 900))
    j = lambda a, b, e: v.judge({**m, "random_r": a, "random_r_in_tol": b,  # noqa: E731
                                 "expectancy_r": e})[7]
    assert j(lo, lo, 0.6) is True
    assert j(lo, hi, 0.6) is False                     # beats all runs only
    assert j(hi, lo, 0.6) is False                     # beats within-tolerance only
    with pytest.raises(ValueError, match="J2"):
        j(lo, [], 0.6)


# ---- J3(a): direct tests for the areas missed in round four --------------------------------------
def test_moments_return_raw_kurtosis() -> None:
    r = pd.Series(np.random.default_rng(4).standard_t(5, 2000) / 100)
    skew, kurt = v.moments(r)
    assert kurt == pytest.approx(r.kurt() + 3.0) and kurt > 3.0
    assert skew == pytest.approx(r.skew())


def test_deflated_uses_the_variance_of_trial_sharpes() -> None:
    r = pd.Series(np.random.default_rng(1).normal(0.001, 0.01, 500))
    tr = [0.1, 0.9, 1.7]
    want = max(float(np.var(tr, ddof=1)), v.VAR_FLOOR)
    assert want > v.VAR_FLOOR
    assert v.deflated(r, tr, 2.0)["var_used"] == pytest.approx(want)


def test_equal_risk_basket_weights_sum_to_one_across_markets() -> None:
    rng = np.random.default_rng(3)
    idx = pd.bdate_range("2015-01-01", periods=200)
    ret = pd.DataFrame({"A": rng.normal(0, 0.01, 200), "B": rng.normal(0, 0.03, 200)}, idx)
    out = v.equal_risk_basket(ret, vol_days=20)
    w = 1.0 / ret.rolling(20, min_periods=20).std().shift(1)
    w = w.div(w.sum(axis=1), axis=0)
    want = (w * ret).sum(axis=1, min_count=1).dropna()
    pd.testing.assert_series_equal(out, want)
    day = out.index[50]
    assert (w.loc[day].sum()) == pytest.approx(1.0)


def test_criterion_5_takes_stressed_pf_and_sharpe_from_the_right_keys() -> None:
    out = _crit(_skewed_trades(), stressed={"pf": 1.7, "sharpe": 0.3})
    assert out["metrics"]["pf_stress"] == 1.7 and out["metrics"]["sharpe_stress"] == 0.3


def test_criterion7_uses_the_linear_95th_percentile() -> None:
    """L2 (plant #30): the 95th percentile is numpy's default linear interpolation (both versions).
    On 0.000..0.999 the linear p95 is 0.94905; "lower"/"nearest" give 0.949, "higher" 0.950."""
    from tradealgo.s2.validation import criterion7
    runs = list(np.arange(1000) / 1000.0)
    assert np.quantile(runs, 0.95) == pytest.approx(0.94905)
    assert not criterion7(0.94902, runs, runs)        # above "lower" (0.949), below linear
    assert criterion7(0.94906, runs, runs)            # above linear, below "higher" (0.950)
    hi = [x + 0.01 for x in runs]                     # in-tolerance p95 = 0.95905
    assert not criterion7(0.94906, runs, hi)          # must also beat p95 of the in-tolerance runs
    lo = [x - 0.01 for x in runs]                     # p95 = 0.93905: the other list decides
    assert not criterion7(0.94902, runs, lo)          # all-runs p95 decides alone
    assert not criterion7(0.94902, lo, runs)          # in-tolerance p95 decides alone
    assert not criterion7(0.94905, runs, runs)        # strictly above
