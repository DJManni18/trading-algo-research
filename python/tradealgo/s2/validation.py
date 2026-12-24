"""Study 2 validation suite (§4b criteria 1-8, tripwires, holdout rule; A3, A4, B5, E1, H1, H4).

Every function here computes performance figures. They take *opened* payloads; real-data
payloads open only through ``Sealed.open(cfg)`` (study guards + real costs). Tests run them on
synthetic prices only (G2).
"""

from __future__ import annotations

import math
from typing import Any

import numpy as np
import pandas as pd

from tradealgo.s2.stats import dsr_from_moments, sharpe_ci

VAR_FLOOR = 0.15 ** 2      # trial-Sharpe variance floor (§4a, D11)
SUB_PERIODS = [("2013-01-01", "2015-12-31"), ("2016-01-01", "2018-12-31"),
               ("2019-01-01", "2021-12-31"), ("2022-01-01", "2024-12-31")]


# ---- returns and basic metrics ---------------------------------------------------------------
def daily_returns(daily: pd.Series, start_equity: float) -> pd.Series:
    """K2: one return per day of the daily series (the engine's ``daily_equity``, dated by each
    bar's own trading date). The first day's return is against the start equity; no placeholder
    return before it."""
    prev = daily.shift(1)
    if len(prev):
        prev.iloc[0] = start_equity
    return daily / prev - 1.0


def obs_k(r: pd.Series, years: float) -> float:
    """K2/A3: observed mean number of daily returns per year (returns / test years)."""
    return len(r) / years


def sharpe(r: pd.Series, k: float) -> float:
    """Annualised Sharpe: mean / sd (ddof 1) x sqrt(k) (K2)."""
    sd = r.std(ddof=1)
    return float(r.mean() / sd * math.sqrt(k)) if sd > 0 else float("nan")


def sharpe_of(daily: pd.Series, start_equity: float, years: float) -> float:
    r = daily_returns(daily, start_equity)
    return sharpe(r, obs_k(r, years))


def max_drawdown(eq: pd.Series) -> float:
    """Largest peak-to-trough fall as a fraction (positive number)."""
    e = eq.to_numpy(float)
    peak = np.maximum.accumulate(e)
    return float(np.max(1 - e / peak)) if len(e) else float("nan")


def profit_factor(net: pd.Series) -> float:
    loss = -net[net < 0].sum()
    return float(net[net > 0].sum() / loss) if loss > 0 else float("inf")


# ---- Monte Carlo (criterion 3, A4) ----------------------------------------------------------
def mc_trades(r_per_trade: np.ndarray, risk: float, n_draws: int = 10_000, seed: int = 1,
              years: float = 12.0) -> dict[str, float]:
    """Trade-resampling Monte Carlo: draw the same number of trades with replacement and
    compound equity by (1 + R x risk). Returns p95 and median max drawdown, P(12-year loss),
    and median CAGR."""
    rng = np.random.default_rng(seed)
    r = np.asarray(r_per_trade, float)
    n = len(r)
    draws = rng.choice(r, size=(n_draws, n), replace=True)
    eq = np.cumprod(1 + draws * risk, axis=1)
    eq = np.concatenate([np.ones((n_draws, 1)), eq], axis=1)
    dd = np.max(1 - eq / np.maximum.accumulate(eq, axis=1), axis=1)
    final = eq[:, -1]
    return {"dd_p95": float(np.quantile(dd, 0.95)), "dd_median": float(np.median(dd)),
            "p_loss": float(np.mean(final < 1.0)),
            "cagr_median": float(np.median(np.maximum(final, 1e-12) ** (1 / years) - 1))}


def mc_edge_halved(r_per_trade: np.ndarray, risk: float, **kw: Any) -> dict[str, float]:
    """A4: shift each trade's net R by -0.5 x mean net R, then the same Monte Carlo."""
    r = np.asarray(r_per_trade, float)
    return mc_trades(r - 0.5 * r.mean(), risk, **kw)


def gross_edge_multiple(trades: pd.DataFrame, sectors: dict[str, str]) -> dict[str, Any]:
    """A4: mean gross R (price move at mid) / mean total cost R, overall, by market and sector.
    Total cost = gross at mid - net (spread, slippage, commission, financing)."""
    t = trades.assign(g=trades["gross_mid_aud"] / trades["risk_aud"],
                      c=(trades["gross_mid_aud"] - trades["net_aud"]) / trades["risk_aud"],
                      sector=trades["market"].map(sectors))

    def ratio(x: pd.DataFrame) -> float:
        return float(x["g"].mean() / x["c"].mean()) if x["c"].mean() else float("nan")

    return {"overall": ratio(t), "by_market": {m: ratio(g) for m, g in t.groupby("market")},
            "by_sector": {s: ratio(g) for s, g in t.groupby("sector")}}


# ---- deflated Sharpe and interval (criterion 6, A3) -------------------------------------------
def moments(r: pd.Series) -> tuple[float, float]:
    """Skew and raw (non-excess) kurtosis of daily returns."""
    return float(r.skew()), float(r.kurt() + 3.0)


def deflated(r: pd.Series, trial_sharpes: list[float], k: float) -> dict[str, float]:
    """K2: T = number of daily returns, observed k, sample moments (non-excess kurtosis)."""
    sr = sharpe(r, k)
    skew, kurt = moments(r)
    var = max(float(np.var(trial_sharpes, ddof=1)) if len(trial_sharpes) > 1 else 0.0,
              VAR_FLOOR)
    return {"sharpe": sr, "n_trials": len(trial_sharpes), "var_used": var,
            "dsr": dsr_from_moments(sr, len(trial_sharpes), var, len(r) / k, skew, kurt, k,
                                    t_obs=len(r))}


def sharpe_interval(r: pd.Series, k: float) -> dict[str, float]:
    skew, kurt = moments(r)
    sd = r.std(ddof=1)
    s, lo, hi = sharpe_ci(float(r.mean() / sd), len(r), skew, kurt, k)
    return {"sharpe": s, "lo95": lo, "hi95": hi, "lag1_autocorr": float(r.autocorr(1))}


# ---- breadth, stability ---------------------------------------------------------------------
def yearly_pnl(eq_daily: pd.Series, start_equity: float) -> pd.Series:
    """Mark-to-market P&L per calendar year from daily equity (H1: not by trade exit date)."""
    d = eq_daily.diff()
    d.iloc[0] = eq_daily.iloc[0] - start_equity
    return d.groupby(pd.DatetimeIndex(eq_daily.index).year).sum()


def breadth(trades: pd.DataFrame, sectors: dict[str, str], eq_daily: pd.Series,
            start_equity: float) -> dict[str, Any]:
    """Criterion 4. Net expectancy = mean net R per trade (H1), by sector and by market; net
    profit after removing the single best calendar year (daily mark-to-market P&L)."""
    t = trades.assign(sector=trades["market"].map(sectors))
    sec = t.groupby("sector")["r"].mean()
    mkt = t.groupby("market")["r"].mean()
    yr = yearly_pnl(eq_daily, start_equity)
    return {"sectors_positive": int((sec > 0).sum()), "n_sectors": len(sec),
            "markets_positive": int((mkt > 0).sum()), "n_markets": len(mkt),
            "net_without_best_year": float(yr.sum() - yr.max()) if len(yr) else float("nan")}


def sub_period_returns(eq_daily: pd.Series, start_equity: float) -> list[float]:
    """K2: equity at the period's last day / equity the day before its first day (start equity
    if none) - 1; a period with no day is NaN (fails criterion 8)."""
    out = []
    for a, b in SUB_PERIODS:
        e = eq_daily[(eq_daily.index >= a) & (eq_daily.index <= b)]
        prev = eq_daily[eq_daily.index < a]
        start = prev.iloc[-1] if len(prev) else start_equity
        out.append(float(e.iloc[-1] / start - 1) if len(e) else float("nan"))
    return out


# ---- holdout rule (§4b) -----------------------------------------------------------------------
HOLDOUT_MIN_TRADES = 40
HOLDOUT_BLOCK = 63         # 3-month blocks
HOLDOUT_DRAWS = 10_000


def block_bootstrap_p5(r: pd.Series, horizon: int, block: int = HOLDOUT_BLOCK,
                       n_draws: int = HOLDOUT_DRAWS, seed: int = 2) -> float:
    """5th percentile of ``horizon``-day compounded returns from a block bootstrap (3-month
    blocks) of daily returns."""
    rng = np.random.default_rng(seed)
    x = r.to_numpy(float)
    nb = math.ceil(horizon / block)
    starts = rng.integers(0, len(x) - block + 1, size=(n_draws, nb))
    path = x[(starts[:, :, None] + np.arange(block)).reshape(n_draws, -1)[:, :horizon]]
    return float(np.quantile(np.prod(1 + path, axis=1) - 1, 0.05))


def holdout_verdict(*, n_trades: int, holdout_max_dd: float, holdout_return: float,
                    oos_mc_dd_p95: float, oos_boot_p5: float) -> str:
    """§4b holdout rule: INCONCLUSIVE below 40 trades; PASS needs holdout max drawdown <= the
    OOS MC p95 drawdown AND holdout net return >= the bootstrap 5th percentile."""
    if n_trades < HOLDOUT_MIN_TRADES:
        return "INCONCLUSIVE"
    return "PASS" if holdout_max_dd <= oos_mc_dd_p95 and holdout_return >= oos_boot_p5 \
        else "FAIL"


# ---- tripwires (§4b: bug hunt before any verdict) ---------------------------------------------
TRIP_SHARPE, TRIP_WIN, TRIP_R2 = 1.5, 0.55, 0.95


def log_equity_r2(eq_daily: pd.Series) -> float:
    y = np.log(eq_daily.to_numpy(float))
    x = np.arange(len(y), dtype=float)
    if len(y) < 3 or np.std(y) == 0:
        return float("nan")
    return float(np.corrcoef(x, y)[0, 1] ** 2)


def tripwires(sharpe_value: float, win_rate: float, r2: float) -> dict[str, bool]:
    """True = tripped. Any trip means a bug hunt before a verdict."""
    return {"sharpe": sharpe_value > TRIP_SHARPE, "win_rate": win_rate > TRIP_WIN,
            "log_equity_r2": r2 > TRIP_R2}


# ---- benchmarks (reported) --------------------------------------------------------------------
def buy_and_hold(close: pd.Series, fin_long_annual: float) -> pd.Series:
    """Daily returns of holding the CFD, financing charged daily on notional (calendar days)."""
    r = close.pct_change()
    gap = pd.Series(pd.to_datetime(close.index), index=close.index).diff().dt.days
    return (r + fin_long_annual / 365.0 * gap).dropna()


def equal_risk_basket(returns: pd.DataFrame, vol_days: int = 60) -> pd.Series:
    """Each market weighted by 1 / its trailing volatility (known the day before)."""
    w = 1.0 / returns.rolling(vol_days, min_periods=vol_days).std().shift(1)
    w = w.div(w.sum(axis=1), axis=0)
    return (w * returns).sum(axis=1, min_count=1).dropna()


# ---- criteria -----------------------------------------------------------------------------------
def judge(m: dict[str, Any]) -> dict[int, bool]:
    """The 8 frozen thresholds (§4b) applied to computed metrics ``m``:
    n_trades, trades_per_market {market: n}, n_universe, sharpe, max_dd, mc_dd_p95,
    sectors_positive, markets_positive, net_without_best_year, pf_stress, sharpe_stress, dsr,
    expectancy_r, random_r (mean R of each of the 1,000 random-entry runs, none replaced),
    random_r_in_tol (the same, only runs within 4 trades per market and 5% in total),
    sub_period_returns (4).

    Criterion 7 (J2 CHANGE THRESHOLD): expectancy strictly above the 95th percentile of BOTH
    random_r and random_r_in_tol."""
    if len(m["random_r_in_tol"]) == 0:
        raise ValueError("criterion 7: no random run within tolerance (J2); stop and report")
    tpm = m["trades_per_market"]
    return {
        1: m["n_trades"] >= 300 and len(tpm) == m["n_universe"] and min(tpm.values()) >= 20,
        2: m["sharpe"] >= 0.40,
        3: m["max_dd"] < 0.25 and m["mc_dd_p95"] < 0.35,
        4: m["sectors_positive"] >= 3 and m["markets_positive"] >= 5
           and m["net_without_best_year"] > 0,
        5: m["pf_stress"] > 1.0 and m["sharpe_stress"] > 0.20,
        6: m["dsr"] >= 0.95,
        7: criterion7(m["expectancy_r"], m["random_r"], m["random_r_in_tol"]),
        8: sum(x > 0 for x in m["sub_period_returns"]) >= 3 and len(m["sub_period_returns"]) == 4,
    }


def criterion7(expectancy_r: float, random_r: list[float], random_r_in_tol: list[float]) -> bool:
    """J2: strictly above the 95th percentile of all runs AND of the within-tolerance runs."""
    return bool(expectancy_r > float(np.quantile(random_r, 0.95))
                and expectancy_r > float(np.quantile(random_r_in_tol, 0.95)))


def e1_checks(w: dict[str, float]) -> dict[int, bool]:
    """E1: criteria 2, 5 and 6 must also pass without HK50."""
    return {2: w["sharpe"] >= 0.40, 5: w["pf_stress"] > 1.0 and w["sharpe_stress"] > 0.20,
            6: w["dsr"] >= 0.95}


def go_decision(all_8: bool, e1: dict[int, bool] | None,
                roll_variants_go: dict[str, bool] | None,
                tripped: dict[str, bool] | None = None) -> bool | None:
    """GO needs all 8 criteria, E1 (without HK50), and the same GO under each H4 roll treatment
    (whole gap on the first day / the last day of each roll window). None until all exist, and
    None while any tripwire has tripped (§4b: bug hunt before any verdict)."""
    if e1 is None or roll_variants_go is None or (tripped and any(tripped.values())):
        return None
    if set(roll_variants_go) != {"first_day", "last_day"}:
        raise ValueError("H4: roll variants 'first_day' and 'last_day' are both required")
    return bool(all_8 and all(e1.values()) and all(roll_variants_go.values()))


def criteria(*, trades: pd.DataFrame, daily: pd.Series, sectors: dict[str, str],
             trial_sharpes: list[float], stressed: dict[str, float], random_r: list[float],
             random_r_in_tol: list[float],
             risk: float, start_equity: float, years: float = 12.0,
             without_hk50: dict[str, float] | None = None,
             roll_variants_go: dict[str, bool] | None = None) -> dict[str, Any]:
    """The 8 frozen criteria (§4b), tripwires, E1 and the H4 roll condition.
    ``stressed``: {'pf', 'sharpe'} at costs x1.5. ``random_r``: mean net R of each
    random-entry run. ``without_hk50``: {'sharpe', 'pf_stress', 'sharpe_stress', 'dsr'} of the
    run without HK50 (E1). ``roll_variants_go``: {'first_day': go, 'last_day': go} (H4).
    ``daily``: the K2 daily equity series; ``years``: test length for the observed k."""
    eqd = daily                                  # K2 daily series (engine ``daily_equity``)
    r = daily_returns(eqd, start_equity)
    k = obs_k(r, years)
    sr = sharpe(r, k)
    mc = mc_trades(trades["r"].to_numpy(), risk, years=years)
    br = breadth(trades, sectors, eqd, start_equity)
    ds = deflated(r, trial_sharpes, k)
    m = {"n_trades": len(trades),
         "trades_per_market": trades.groupby("market").size().to_dict(),
         "n_universe": len(sectors), "sharpe": sr,
         "max_dd": max_drawdown(pd.concat([pd.Series([start_equity]), eqd], ignore_index=True)),
         "mc_dd_p95": mc["dd_p95"], "sectors_positive": br["sectors_positive"],
         "markets_positive": br["markets_positive"],
         "net_without_best_year": br["net_without_best_year"], "pf_stress": stressed["pf"],
         "sharpe_stress": stressed["sharpe"], "dsr": ds["dsr"],
         "expectancy_r": float(trades["r"].mean()), "random_r": random_r,
         "random_r_in_tol": random_r_in_tol,
         "sub_period_returns": sub_period_returns(eqd, start_equity), "k": k}
    c = judge(m)
    win = float((trades["net_aud"] > 0).mean())
    out: dict[str, Any] = {"criteria": c, "all_8": all(c.values()), "metrics": m, "mc": mc,
                           "breadth": br, "dsr": ds, "win_rate": win,
                           "tripwires": tripwires(sr, win, log_equity_r2(eqd))}
    e1 = e1_checks(without_hk50) if without_hk50 is not None else None
    if e1 is not None:
        out["e1_without_hk50"] = e1
    out["go"] = go_decision(out["all_8"], e1, roll_variants_go, out["tripwires"])
    return out
