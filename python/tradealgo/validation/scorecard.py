"""OOS metrics and the 8 criteria (docs/SUCCESS_CRITERIA.md §2-§3, FROZEN; measurement per
docs/VALIDATION_PROTOCOL.md §5). Pure functions on trades, equity and D1 bars.

No scipy: the normal distribution comes from ``statistics.NormalDist`` (stdlib).
"""

from __future__ import annotations

import math
from statistics import NormalDist
from typing import Any

import numpy as np
import pandas as pd

from tradealgo.backtest.metrics import daily_equity, max_drawdown, profit_factor
from tradealgo.strategy.indicators import atr

DAYS_PER_YEAR = 260
EULER_GAMMA = 0.5772156649015329
N01 = NormalDist()


# --- Monte Carlo --------------------------------------------------------------------------------
def mc_drawdowns(r: np.ndarray, runs: int, skip: float, risk: float, seed: int) -> np.ndarray:
    """§3: permute the OOS R-multiples, skip each with probability ``skip``, recompound at
    ``risk`` per trade; returns each run's max drawdown (fraction of peak)."""
    rng = np.random.default_rng(seed)
    n = len(r)
    if n == 0:
        return np.zeros(runs)
    out = np.empty(runs)
    for k in range(runs):
        x = r[rng.permutation(n)]
        x = x[rng.random(n) >= skip]
        eq = np.cumprod(np.r_[1.0, 1.0 + risk * x])
        peak = np.maximum.accumulate(eq)
        out[k] = float(np.max(1.0 - eq / peak))
    return out


# --- regimes ------------------------------------------------------------------------------------
def efficiency_ratio(close: pd.Series, n: int) -> pd.Series:
    change = (close - close.shift(n)).abs()
    path = close.diff().abs().rolling(n).sum()
    return change / path


def regime_labels(trades: pd.DataFrame, d1: dict[str, pd.DataFrame], regimes: dict[str, Any],
                  ) -> pd.DataFrame:
    """One boolean column per regime (§3). Indicators are taken from the last D1 bar closed
    before the entry; percentiles from the instrument's own full research sample (labels only,
    never used by the strategy)."""
    n_er, n_atr = int(regimes["er_days"]), int(regimes["atr_days"])
    out = pd.DataFrame(index=trades.index)
    for c in ("trending", "ranging", "high_vol"):
        out[c] = False
    for inst, g in trades.groupby("instrument"):
        b = d1[inst]
        er = efficiency_ratio(b["close"], n_er)
        vol = atr(b["high"], b["low"], b["close"], n_atr) / b["close"]
        lo_er, hi_er = er.quantile(1 / 3), er.quantile(2 / 3)
        hi_vol = vol.quantile(1 - float(regimes["high_vol_top"]))
        ct = b["close_time"].to_numpy()
        j = np.searchsorted(ct, g["entry_time"].to_numpy(), side="right") - 1
        valid = j >= 0
        e = np.where(valid, er.to_numpy()[np.clip(j, 0, None)], np.nan)
        v = np.where(valid, vol.to_numpy()[np.clip(j, 0, None)], np.nan)
        out.loc[g.index, "trending"] = e >= hi_er
        out.loc[g.index, "ranging"] = e <= lo_er
        out.loc[g.index, "high_vol"] = v >= hi_vol
    for name, (a, b) in regimes["dated"].items():
        t = trades["entry_time"]
        out[name] = (t >= pd.Timestamp(a, tz="UTC")) & (t <= pd.Timestamp(b, tz="UTC"))
    return out


# --- deflated Sharpe ----------------------------------------------------------------------------
def deflated_sharpe(daily_r: np.ndarray, n_trials: int, var_trial_sr: float) -> dict[str, float]:
    """Bailey & Lopez de Prado (2014). Sharpe ratios per day (not annualised); ``var_trial_sr``
    is the variance of the trials' daily Sharpe ratios. Kurtosis is the raw (non-excess) one."""
    r = np.asarray(daily_r, dtype=float)
    t = len(r)
    sd = r.std(ddof=1)
    sr = float(r.mean() / sd) if sd > 0 else 0.0
    z = (r - r.mean()) / sd if sd > 0 else np.zeros_like(r)
    skew = float(np.mean(z ** 3))
    kurt = float(np.mean(z ** 4))
    n = max(int(n_trials), 2)
    sr0 = math.sqrt(max(var_trial_sr, 0.0)) * (
        (1 - EULER_GAMMA) * N01.inv_cdf(1 - 1 / n)
        + EULER_GAMMA * N01.inv_cdf(1 - 1 / (n * math.e)))
    denom = 1 - skew * sr + (kurt - 1) / 4 * sr ** 2
    stat = (sr - sr0) * math.sqrt(t - 1) / math.sqrt(denom) if denom > 0 else float("nan")
    return {"dsr": N01.cdf(stat) if np.isfinite(stat) else float("nan"), "sr_daily": sr,
            "sr0_daily": sr0, "skew": skew, "kurtosis": kurt, "n_days": t, "n_trials": n,
            "var_trial_sr": var_trial_sr}


# --- report metrics (PROJECT_BRIEF Phase 5) ------------------------------------------------------
def longest_streak(x: np.ndarray) -> int:
    best = cur = 0
    for v in x:
        cur = cur + 1 if v else 0
        best = max(best, cur)
    return best


def drawdown_duration_days(daily: pd.Series) -> int:
    peak = daily.cummax()
    under = (daily < peak).to_numpy()
    return longest_streak(under)


def exposure(trades: pd.DataFrame, start: pd.Timestamp, end: pd.Timestamp) -> float:
    """Share of time with at least one position open."""
    if trades.empty:
        return 0.0
    iv = sorted(zip(trades["entry_time"], trades["exit_time"], strict=True))
    tot, cs, ce = pd.Timedelta(0), None, None
    for a, b in iv:
        if cs is None:
            cs, ce = a, b
        elif a <= ce:
            ce = max(ce, b)
        else:
            tot += ce - cs
            cs, ce = a, b
    tot += ce - cs
    return float(tot / (end - start))


def report_metrics(trades: pd.DataFrame, equity: pd.Series, start: pd.Timestamp,
                   end: pd.Timestamp, tz: str = "America/New_York") -> dict[str, Any]:
    eq = equity[(equity.index >= start) & (equity.index <= end)]
    daily = daily_equity(eq, tz)
    r = daily.pct_change().dropna()
    n = len(r)
    sd = float(r.std()) if n > 1 else 0.0
    down = r[r < 0]
    dsd = float(np.sqrt((down ** 2).sum() / n)) if n else 0.0
    cagr = float((daily.iloc[-1] / daily.iloc[0]) ** (DAYS_PER_YEAR / max(n, 1)) - 1) if n else 0.0
    mdd = max_drawdown(eq)
    t = trades
    wins, losses = t[t["net_aud"] > 0], t[t["net_aud"] <= 0]
    monthly = daily.copy()
    monthly.index = pd.DatetimeIndex(pd.to_datetime(monthly.index))
    mret = monthly.resample("ME").last().pct_change().dropna()
    return {
        "trades": len(t),
        "cagr": cagr,
        "sharpe": float(r.mean() / sd * np.sqrt(DAYS_PER_YEAR)) if sd > 0 else 0.0,
        "sortino": float(r.mean() / dsd * np.sqrt(DAYS_PER_YEAR)) if dsd > 0 else 0.0,
        "calmar": cagr / mdd if mdd > 0 else float("nan"),
        "max_drawdown": mdd,
        "max_dd_duration_days": drawdown_duration_days(daily),
        "profit_factor": profit_factor(t["net_aud"]) if len(t) else float("nan"),
        "win_rate": len(wins) / len(t) if len(t) else float("nan"),
        "avg_win_r": float(wins["r"].mean()) if len(wins) else float("nan"),
        "avg_loss_r": float(losses["r"].mean()) if len(losses) else float("nan"),
        "expectancy_r": float(t["r"].mean()) if len(t) else float("nan"),
        "exposure": exposure(t, start, end),
        "longest_losing_streak": longest_streak((t.sort_values("exit_time")["net_aud"]
                                                 <= 0).to_numpy()),
        "monthly_returns": {f"{k:%Y-%m}": float(v) for k, v in mret.items()},
        "final_equity_aud": float(daily.iloc[-1]) if n else float("nan"),
    }


def smoothness_r2(daily: pd.Series) -> float:
    """R^2 of log equity on time: a tripwire input (a near-perfect line is suspicious)."""
    y = np.log(daily.to_numpy(dtype=float))
    if len(y) < 3:
        return float("nan")
    x = np.arange(len(y))
    c = np.corrcoef(x, y)[0, 1]
    return float(c * c)


# --- criteria -----------------------------------------------------------------------------------
def criteria(*, trades: pd.DataFrame, equity: pd.Series, start: pd.Timestamp,
             end: pd.Timestamp, instruments: list[str], regimes: pd.DataFrame,
             mc_dd: np.ndarray, stress_pf: float, dsr: dict[str, float],
             random_p: float, wfe: dict[str, Any], crit: dict[str, Any]) -> list[dict[str, Any]]:
    """The 8 criteria of SUCCESS_CRITERIA §2, each with its value and pass flag."""
    t = trades
    by_inst = {n: int((t["instrument"] == n).sum()) for n in instruments}
    eq = equity[(equity.index >= start) & (equity.index <= end)]
    exp_inst = {n: float(t.loc[t["instrument"] == n, "r"].mean()) if by_inst[n] else
                float("nan") for n in instruments}
    pos_inst = sum(1 for v in exp_inst.values() if np.isfinite(v) and v > 0)
    need_inst = math.ceil(float(crit["breadth_instrument_frac"]) * len(instruments) - 1e-9)
    reg = {}
    for c in regimes.columns:
        sel = t.loc[regimes[c].to_numpy(), "r"]
        reg[c] = {"trades": len(sel), "expectancy_r": float(sel.mean()) if len(sel) else
                  float("nan"),
                  "passes": bool(len(sel) >= int(crit["regime_min_trades"]) and len(sel)
                                 and sel.mean() > 0)}
    pos_reg = sum(1 for v in reg.values() if v["passes"])
    exp = float(t["r"].mean()) if len(t) else float("nan")
    pf = profit_factor(t["net_aud"]) if len(t) else float("nan")
    mdd = max_drawdown(eq)
    p95 = float(np.percentile(mc_dd, 95))
    return [
        {"n": 1, "name": "Trade count", "value": {"total": len(t), "by_instrument": by_inst},
         "passed": len(t) >= int(crit["min_trades_total"])
         and all(v >= int(crit["min_trades_per_instrument"]) for v in by_inst.values())},
        {"n": 2, "name": "Profit factor", "value": pf,
         "passed": bool(pf > float(crit["profit_factor"]))},
        {"n": 3, "name": "Drawdown", "value": {"max_dd": mdd, "mc_p95_dd": p95},
         "passed": bool(mdd < float(crit["max_drawdown"])
                        and p95 < float(crit["mc_p95_drawdown"]))},
        {"n": 4, "name": "Breadth", "value": {"instruments_positive": pos_inst,
                                              "needed": need_inst, "expectancy_by_instrument":
                                              exp_inst, "regimes": reg,
                                              "regimes_positive": pos_reg},
         "passed": bool(pos_inst >= need_inst and pos_reg >= int(crit["breadth_regimes"]))},
        {"n": 5, "name": "Cost robustness (x1.5)", "value": stress_pf,
         "passed": bool(stress_pf > float(crit["stress_profit_factor"]))},
        {"n": 6, "name": "Deflated Sharpe", "value": dsr,
         "passed": bool(np.isfinite(dsr["dsr"]) and dsr["dsr"] >= float(crit["dsr"]))},
        {"n": 7, "name": "Beats random", "value": {"expectancy_r": exp,
                                                   "random_p95_r": random_p},
         "passed": bool(np.isfinite(exp) and exp > random_p)},
        {"n": 8, "name": "Walk-forward efficiency", "value": wfe, "passed": bool(wfe["passed"])},
    ]
