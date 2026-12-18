"""Backtest metrics, using the measurement definitions in docs/SUCCESS_CRITERIA.md §3.

``summarize(..., blind=True)`` returns engine diagnostics only (counts, skip reasons, cost lines
as a share of R, runtime): no P&L, profit factor, expectancy or drawdown. Phase 3 real-data
runs are blind, so nobody sees performance on periods that later become walk-forward OOS
segments before the Phase 5 protocol runs (avoids data snooping).
"""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd

DAYS_PER_YEAR = 260  # FX trading days


# Everything a blind summary may contain (allowlist, not denylist: Phase 3 review finding).
BLIND_KEYS = {"blind", "runtime_s", "bars", "n_trades", "decisions_by_reason",
              "decisions_by_status", "below_min_lot", "trades_by_instrument", "exit_reasons",
              "gap_fills", "costs"}


def max_drawdown(equity: pd.Series) -> float:
    """Largest peak-to-trough fall as a fraction of the peak (bar-close MTM equity)."""
    if equity.empty:
        return 0.0
    peak = equity.cummax()
    return float(((peak - equity) / peak).max())


def profit_factor(net: pd.Series) -> float:
    gains, losses = net[net > 0].sum(), -net[net < 0].sum()
    if losses == 0:
        return float("inf") if gains > 0 else float("nan")
    return float(gains / losses)


def daily_equity(equity: pd.Series, tz: str = "America/New_York") -> pd.Series:
    """Equity at the end of each FX day (17:00 New York roll).

    The index holds bar CLOSE times, so a mark at exactly 17:00 NY ends FX day D and belongs
    to D (hence the -1ns); a Sun-Fri week gives five days, not a stray Saturday.
    """
    fx_day = (equity.index.tz_convert(tz) - pd.Timedelta(1, "ns") + pd.Timedelta(hours=7)).date
    return equity.groupby(fx_day).last()


def sharpe(daily_eq: pd.Series) -> float:
    r = daily_eq.pct_change().dropna()
    if len(r) < 2 or r.std() == 0:
        return float("nan")
    return float(r.mean() / r.std() * np.sqrt(DAYS_PER_YEAR))


def _cost_lines(t: pd.DataFrame, blind: bool = True) -> dict[str, float]:
    """Mean cost per trade as a fraction of R (blind-safe: costs, not outcomes). Swap grows with
    nights held, so it is a holding-time proxy (holding time tracks outcome in trend following):
    shown only unblinded (gate review 2026-12-18)."""
    r = t["r_aud"]
    out = {f"{c}_per_trade_R": float((t[f"{c}_aud"] / r).mean())
           for c in ("spread", "slippage", "commission")} | {
        "total_trading_cost_per_trade_R": float(
            ((t["spread_aud"] + t["slippage_aud"] + t["commission_aud"]) / r).mean())}
    if not blind:
        out["swap_per_trade_R"] = float((t["swap_aud"] / r).mean())
    return out


# Decision values that do not depend on equity or outcomes. Everything else (lots, risk_aud,
# free/required margin, daily-loss %, loss streak) is equity- or outcome-derived: in research
# mode risk_aud = 0.5% of current equity, so the equity curve could be rebuilt from it.
BLIND_VALUE_KEYS = {"event", "impact", "minutes_from_event", "limit", "max", "symbol",
                    "stop_dist", "min_lot", "min_lot_risk_aud", "account_needed_aud"}


def blind_decisions(d: pd.DataFrame) -> pd.DataFrame:
    """Copy of the decision records safe to write in a blind run (gate review 2026-12-18):
    values reduced to ``BLIND_VALUE_KEYS``; the explanation text (which quotes lots and risk)
    is replaced by the reason code."""
    out = d.copy()
    if out.empty:
        return out
    out["values"] = out["values"].map(lambda v: {k: x for k, x in v.items()
                                                 if k in BLIND_VALUE_KEYS})
    out["explanation"] = out["reason_code"]
    return out


def summarize(trades: pd.DataFrame, decisions: pd.DataFrame, equity: pd.Series,
              stats: dict[str, Any], blind: bool = True) -> dict[str, Any]:
    out: dict[str, Any] = {"blind": blind, "runtime_s": round(stats.get("seconds", 0.0), 1),
                           "bars": stats.get("bars", 0), "n_trades": len(trades)}
    if not decisions.empty:
        out["decisions_by_reason"] = decisions["reason_code"].value_counts().to_dict()
        out["decisions_by_status"] = decisions["status"].value_counts().to_dict()
        ml = decisions[decisions["reason_code"] == "BELOW_MIN_LOT"]
        if not ml.empty:
            need = ml["values"].map(lambda v: v["account_needed_aud"])
            # Denominator: entry attempts that reached sizing (taken + sizing skips), i.e.
            # SUCCESS_CRITERIA's "% of trades skipped"; risk-limit/duplicate skips excluded.
            sized = decisions[decisions["reason_code"].isin(
                ["OK", "BELOW_MIN_LOT", "INSUFFICIENT_MARGIN"])].groupby("symbol").size()
            out["below_min_lot"] = {
                s: {"skipped": len(g), "pct_of_trades": round(100 * len(g) / sized[s], 1),
                    "account_needed_median_aud": round(float(need[g.index].median())),
                    "account_needed_p90_aud": round(float(need[g.index].quantile(0.9)))}
                for s, g in ml.groupby("symbol")}
    if trades.empty:
        return out
    out["trades_by_instrument"] = trades["instrument"].value_counts().to_dict()
    reasons = trades["exit_reason"]
    if blind:
        # STOP vs TRAIL_STOP separates losers from (mostly) winners, i.e. reveals the win
        # rate; holding time also tracks outcome in trend following. Merge / hide both.
        reasons = reasons.replace({"TRAIL_STOP": "STOP"})
    out["exit_reasons"] = reasons.value_counts().to_dict()
    out["gap_fills"] = int(trades["gap_fill"].sum())
    out["costs"] = _cost_lines(trades, blind)
    if blind:
        assert set(out) <= BLIND_KEYS, set(out) - BLIND_KEYS
        return out
    out["median_holding_hours"] = float(trades["holding_hours"].median())
    net = trades["net_aud"]
    wins, losses = trades[net > 0], trades[net <= 0]
    deq = daily_equity(equity)
    years = max((equity.index[-1] - equity.index[0]).days / 365.25, 1e-9)
    gross = trades["pnl_price_aud"] + trades["spread_aud"] + trades["slippage_aud"]
    out.update({
        "profit_factor": profit_factor(net),
        "expectancy_R": float(trades["r"].mean()),
        "win_rate": float((net > 0).mean()),
        "avg_win_R": float(wins["r"].mean()) if len(wins) else float("nan"),
        "avg_loss_R": float(losses["r"].mean()) if len(losses) else float("nan"),
        "max_drawdown": max_drawdown(equity),
        "cagr": float((equity.iloc[-1] / equity.iloc[0]) ** (1 / years) - 1),
        "sharpe_daily": sharpe(deq),
        "pnl_lines_aud": {"gross_before_costs": float(gross.sum()),
                          "spread": -float(trades["spread_aud"].sum()),
                          "slippage": -float(trades["slippage_aud"].sum()),
                          "commission": -float(trades["commission_aud"].sum()),
                          "swap": float(trades["swap_aud"].sum()),
                          "net": float(net.sum())},
        "by_instrument": {
            s: {"n": len(g), "expectancy_R": float(g["r"].mean()),
                "profit_factor": profit_factor(g["net_aud"]),
                "swap_aud": float(g["swap_aud"].sum())}
            for s, g in trades.groupby("instrument")},
    })
    return out
