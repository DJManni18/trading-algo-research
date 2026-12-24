"""Study 2 validation suite (pre-registration §4b criteria 1-8, A3, A4, B5, E1, holdout rule).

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

K = 252                    # daily returns per year
VAR_FLOOR = 0.15 ** 2      # trial-Sharpe variance floor (§4a, D11)
SUB_PERIODS = [("2013-01-01", "2015-12-31"), ("2016-01-01", "2018-12-31"),
               ("2019-01-01", "2021-12-31"), ("2022-01-01", "2024-12-31")]


# ---- returns and basic metrics ---------------------------------------------------------------
def daily_equity(equity: pd.Series) -> pd.Series:
    """Last equity per New York trading date (17:00 NY day boundary = server day)."""
    idx = (equity.index.tz_convert("America/New_York") + pd.Timedelta(hours=7)).normalize()
    return equity.groupby(idx.tz_localize(None)).last()


def daily_returns(equity: pd.Series) -> pd.Series:
    return daily_equity(equity).pct_change().dropna()


def sharpe(r: pd.Series) -> float:
    sd = r.std(ddof=1)
    return float(r.mean() / sd * math.sqrt(K)) if sd > 0 else float("nan")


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


def deflated(r: pd.Series, trial_sharpes: list[float], years: float) -> dict[str, float]:
    sr = sharpe(r)
    skew, kurt = moments(r)
    var = max(float(np.var(trial_sharpes, ddof=1)) if len(trial_sharpes) > 1 else 0.0,
              VAR_FLOOR)
    return {"sharpe": sr, "n_trials": len(trial_sharpes), "var_used": var,
            "dsr": dsr_from_moments(sr, len(trial_sharpes), var, years, skew, kurt, K)}


def sharpe_interval(r: pd.Series) -> dict[str, float]:
    skew, kurt = moments(r)
    sd = r.std(ddof=1)
    s, lo, hi = sharpe_ci(float(r.mean() / sd), len(r), skew, kurt, K)
    return {"sharpe": s, "lo95": lo, "hi95": hi, "lag1_autocorr": float(r.autocorr(1))}


# ---- breadth, stability ---------------------------------------------------------------------
def breadth(trades: pd.DataFrame, sectors: dict[str, str]) -> dict[str, Any]:
    t = trades.assign(sector=trades["market"].map(sectors),
                      year=pd.to_datetime(trades["exit_day"]).dt.year)
    sec = t.groupby("sector")["net_aud"].mean()
    mkt = t.groupby("market")["net_aud"].sum()
    yr = t.groupby("year")["net_aud"].sum()
    return {"sectors_positive": int((sec > 0).sum()), "n_sectors": len(sec),
            "markets_positive": int((mkt > 0).sum()), "n_markets": len(mkt),
            "net_without_best_year": float(yr.sum() - yr.max()) if len(yr) else float("nan")}


def sub_period_returns(eq_daily: pd.Series) -> list[float]:
    out = []
    for a, b in SUB_PERIODS:
        e = eq_daily[(eq_daily.index >= a) & (eq_daily.index <= b)]
        prev = eq_daily[eq_daily.index < a]
        start = prev.iloc[-1] if len(prev) else (e.iloc[0] if len(e) else float("nan"))
        out.append(float(e.iloc[-1] / start - 1) if len(e) else float("nan"))
    return out


# ---- holdout rule (§4b) -----------------------------------------------------------------------
def block_bootstrap_p5(r: pd.Series, horizon: int, block: int = 63, n_draws: int = 10_000,
                       seed: int = 2) -> float:
    """5th percentile of ``horizon``-day compounded returns from a block bootstrap (3-month
    blocks) of daily returns."""
    rng = np.random.default_rng(seed)
    x = r.to_numpy(float)
    nb = math.ceil(horizon / block)
    starts = rng.integers(0, len(x) - block + 1, size=(n_draws, nb))
    path = x[(starts[:, :, None] + np.arange(block)).reshape(n_draws, -1)[:, :horizon]]
    return float(np.quantile(np.prod(1 + path, axis=1) - 1, 0.05))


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
def criteria(*, trades: pd.DataFrame, equity: pd.Series, sectors: dict[str, str],
             trial_sharpes: list[float], stressed: dict[str, float], random_r: list[float],
             risk: float, years: float = 12.0,
             without_hk50: dict[str, float] | None = None) -> dict[str, Any]:
    """The 8 frozen criteria (§4b) plus E1. ``stressed``: {'pf', 'sharpe'} at costs x1.5.
    ``random_r``: mean net R of each random-entry run. ``without_hk50``: {'sharpe', 'pf_stress',
    'sharpe_stress', 'dsr'} of the run without HK50 (E1)."""
    r = daily_returns(equity)
    eqd = daily_equity(equity)
    sr = sharpe(r)
    mc = mc_trades(trades["r"].to_numpy(), risk, years=years)
    br = breadth(trades, sectors)
    ds = deflated(r, trial_sharpes, years)
    per_mkt = trades.groupby("market").size()
    sub = sub_period_returns(eqd)
    exp_r = float(trades["r"].mean())
    c = {
        1: len(trades) >= 300 and int(per_mkt.min()) >= 20 and len(per_mkt) == len(sectors),
        2: sr >= 0.40,
        3: max_drawdown(eqd) < 0.25 and mc["dd_p95"] < 0.35,
        4: br["sectors_positive"] >= 3 and br["markets_positive"] >= 5
           and br["net_without_best_year"] > 0,
        5: stressed["pf"] > 1.0 and stressed["sharpe"] > 0.20,
        6: ds["dsr"] >= 0.95,
        7: exp_r > float(np.quantile(random_r, 0.95)),
        8: sum(x > 0 for x in sub) >= 3,
    }
    out: dict[str, Any] = {"criteria": c, "all_8": all(c.values()), "sharpe": sr, "mc": mc,
                           "breadth": br, "dsr": ds, "sub_periods": sub, "expectancy_r": exp_r}
    if without_hk50 is not None:
        e1 = {2: without_hk50["sharpe"] >= 0.40,
              5: without_hk50["pf_stress"] > 1.0 and without_hk50["sharpe_stress"] > 0.20,
              6: without_hk50["dsr"] >= 0.95}
        out["e1_without_hk50"] = e1
        out["go"] = out["all_8"] and all(e1.values())
    else:
        out["go"] = None                       # E1 must be evaluated before any GO
    return out
