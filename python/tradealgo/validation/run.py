"""Phase 5 orchestration: every step of docs/VALIDATION_PROTOCOL.md §2-§7, in order, into one
results dict. Inputs are injected (context, runners, experiment log) so the whole chain runs on
synthetic markets in tests; ``tradealgo validate`` wires in the real data.

Blindness: this module computes outcomes. The CLI refuses a full run while
``research.blind_until_phase5`` is true; ``blind_summary`` reduces results to diagnostics that
carry no performance information (for the pre-unblinding smoke run).
"""

from __future__ import annotations

import time
from collections.abc import Callable
from dataclasses import asdict
from typing import Any

import numpy as np
import pandas as pd

from tradealgo.backtest.event import Result
from tradealgo.backtest.metrics import daily_equity, max_drawdown, profit_factor
from tradealgo.experiments.log import ExperimentLog
from tradealgo.validation import pipeline as pl
from tradealgo.validation import random_entries as rnd
from tradealgo.validation import scorecard as sc
from tradealgo.validation import walkforward as wf

PROCEDURE = {"strategy": "trend_breakout", "procedure": "walk_forward",
             "protocol": "docs/VALIDATION_PROTOCOL.md FROZEN 2026-12-18"}
BH_FAIRER = ("CFD version is the like-for-like test of the strategy: same instrument, "
             "account type and cost structure (spread, commission, swap). The investor version "
             "is the opportunity cost: what simply owning gold through a low-fee ETF would "
             "have earned. A strategy that beats only the CFD version adds nothing for an "
             "investor who could hold the ETF.")
Runner = Callable[[list[wf.Cfg]], dict[wf.Cfg, tuple[wf.Run, dict[str, Any]]]]


def _log(elog: ExperimentLog | None, *, hypothesis: str, timeframe: str, variant: dict,
         config: dict, sample: str, cost: str, mode: str, metrics: dict, notes: str = "") -> None:
    if elog is None:
        return
    rid = elog.start(hypothesis=hypothesis, timeframe=timeframe, variant=variant,
                     config=config, data_start=None, data_end=None, sample=sample,
                     cost_model=cost, sizing_mode=mode, notes=notes)
    elog.finish(rid, metrics)


FLAT = "none: floor not met (flat year)"


def _label(p: wf.Pick) -> str:
    return FLAT if p.cfg is None else p.cfg.label


def oos_trades(res: Result, start: pd.Timestamp) -> pd.DataFrame:
    t = res.trades
    return t[t["signal_time"] >= start].reset_index(drop=True) if not t.empty else t


def buy_and_hold(ctx: pl.Context, inst: str, start: pd.Timestamp, end: pd.Timestamp,
                 notional_x: float, investor_fee: float | None = None) -> dict[str, Any]:
    """Long ``inst`` at a fixed size bought with notional_x x the starting equity (AUD), entry
    at the first bar's ask, marked on bid, AUD at the time.

    CFD version (``investor_fee`` None): swap at every rollover, as the strategy pays.
    Investor version: no swap; instead an ETF-like holding fee of ``investor_fee`` a year,
    accrued daily on the position's marked value (same size, dates, spread and commission)."""
    e = ctx.data[inst].entry
    e = e[(e.index >= start) & (e.index < end)]
    spec, costs, fx = ctx.specs[inst], ctx.costs, ctx.fx
    eq0 = ctx.risk.account_start_aud
    t0 = e.index[0]
    ask = e["open"].iloc[0] + costs.spread_for_marking(inst, t0)
    units = notional_x * eq0 / float(fx.to_aud(ask, spec.quote_ccy, t0)[0])
    lots = units / spec.contract_size
    comm = costs.commission_aud(lots)
    rolls = pd.DatetimeIndex(sorted(set(ctx.data[inst].filt["close_time"])))
    rolls = rolls[(rolls > t0) & (rolls <= e.index[-1])]
    closes = e["close"]
    j = closes.index.searchsorted(rolls, side="left") - 1      # last bar opening before b
    per = np.array([float(fx.to_aud(costs.swap_quote_ccy(inst, True, lots, b,
                                                           price=float(closes.iloc[k])),
                                     spec.quote_ccy, b)[0]) for b, k in zip(rolls, j,
                                                                            strict=True)])
    swap_aud = float(per.sum())
    cum = np.r_[0.0, np.cumsum(per)]
    swaps = pd.Series(cum[rolls.searchsorted(e.index, side="right")], index=e.index)
    pnl_q = units * (closes - ask)
    pnl = pd.Series(fx.to_aud(pnl_q.to_numpy(), spec.quote_ccy, e["close_time"]), index=e.index)
    if investor_fee is None:
        eq = eq0 - comm + pnl + swaps
        fee_aud = 0.0
    else:
        # value of the holding in AUD, fee accrued per calendar day elapsed between marks
        value = eq0 - comm + pnl
        days = (e.index - t0).total_seconds().to_numpy() / 86400.0
        dt = np.diff(np.r_[0.0, days])
        fees = np.cumsum(value.to_numpy() * investor_fee * dt / 365.25)
        eq = value - fees
        fee_aud, swap_aud = float(fees[-1]), 0.0
    eq.iloc[-1] -= costs.commission_aud(lots)
    eq.index = e["close_time"]
    daily = daily_equity(eq)
    r = daily.pct_change().dropna()
    n = len(r)
    sd = float(r.std())
    return {"instrument": inst, "total_return": float(eq.iloc[-1] / eq0 - 1),
            "cagr": float((daily.iloc[-1] / eq0) ** (sc.DAYS_PER_YEAR / n) - 1),
            "volatility": sd * np.sqrt(sc.DAYS_PER_YEAR),
            "sharpe": float(r.mean() / sd * np.sqrt(sc.DAYS_PER_YEAR)) if sd > 0 else 0.0,
            "max_drawdown": max_drawdown(eq), "swap_aud": swap_aud, "fee_aud": fee_aud,
            "version": "cfd (swap)" if investor_fee is None else
            f"investor (no swap, {100 * investor_fee:g}%/yr fee)",
            "equity_daily": daily}


def realistic_report(res: Result, start: pd.Timestamp) -> dict[str, Any]:
    d = res.decisions
    d = d[pd.to_datetime(d["signal_time_utc"]) >= start]
    out = {}
    for n, g in d.groupby("symbol"):
        sk = g[g["reason_code"].isin(["BELOW_MIN_LOT", "INSUFFICIENT_MARGIN"])]
        need = [v.get("account_needed_aud") for v in g["values"]
                if isinstance(v, dict) and v.get("account_needed_aud") is not None]
        out[n] = {"signals": len(g), "executed": int((g["status"] == "EXECUTED").sum()),
                  "skipped_min_lot_or_margin": len(sk),
                  "skipped_pct": len(sk) / len(g) if len(g) else 0.0,
                  "account_needed_aud_median": float(np.median(need)) if need else None,
                  "account_needed_aud_p90": float(np.percentile(need, 90)) if need else None}
    return out


def heatmaps(runs: dict[wf.Cfg, wf.Run], grid: dict[str, dict[str, list]], timeframes: list[str],
             start: pd.Timestamp, end: pd.Timestamp) -> dict[str, list[dict[str, Any]]]:
    out = {}
    for tf in timeframes:
        rows = []
        for c in wf.grid_points(grid, [tf]):
            rows.append({**asdict(c), "sharpe": wf.sharpe(wf.returns(runs[c].daily, start,
                                                                       end))})
        out[tf] = rows
    return out


def run_validation(*, ctx: pl.Context, vc: dict[str, Any], grid: dict[str, dict[str, list]],
                   instruments: list[str], runner: Runner,
                   stress_ctx: Callable[[float], pl.Context], elog: ExperimentLog | None = None,
                   parallel: bool = False, workers: int = 0,
                   random_runs: int | None = None, mc_runs: int | None = None,
                   ) -> dict[str, Any]:
    t_start = time.perf_counter()
    timing: dict[str, float] = {}

    def lap(name: str, t0: float) -> float:
        timing[name] = round(time.perf_counter() - t0, 1)
        return time.perf_counter()

    t0 = time.perf_counter()
    first = pd.Timestamp(f"{vc['walk_forward']['first_oos_year']}-01-01", tz="UTC")
    last = pd.Timestamp(f"{vc['walk_forward']['last_oos_year'] + 1}-01-01", tz="UTC")
    fx_first, fx_last = pl.fx_date([first])[0], pl.fx_date([last - pd.Timedelta(hours=1)])[0]

    # 1. walk-forward (continuous runs + selection + add-ons), §2-§4
    picks, runs, diag = pl.walk_forward(vc, grid, instruments, ctx.warmup_end, runner)
    for c in sorted(runs):
        sh = wf.sharpe(wf.returns(runs[c].daily, fx_first, fx_last))
        _log(elog, hypothesis="H1", timeframe=c.tf, variant=pl.variant(c, ctx.cutoff_hour),
             config={"cfg": asdict(c), "phase5": "continuous", "calendar_sha":
                     ctx.calendar_sha}, sample="WF_CONTINUOUS", cost="fusion x1.0 +news +holiday",
             mode="research", metrics={**diag.get(c, {}), "sharpe_oos_span": sh})
    oos_picks, holdout_pick = picks[:-1], picks[-1]
    t0 = lap("walk_forward", t0)

    # 2. stitched OOS account, §5
    res = pl.stitched(ctx, oos_picks)
    trades = oos_trades(res, first)
    eq = res.equity[res.equity.index >= first]
    _log(elog, hypothesis="H1", timeframe="WF", variant=PROCEDURE,
         config={"picks": [_label(p) for p in oos_picks]}, sample="OOS_STITCHED",
         cost="fusion x1.0 +news +holiday", mode="research", metrics={"n_trades": len(trades)})
    t0 = lap("stitched", t0)

    # 3. cost stress (same picks), realistic mode
    stress = {}
    for k in [float(vc["cost_stress"]["criterion"]), *map(float, vc["cost_stress"]["reported"])]:
        rs = pl.stitched(stress_ctx(k), oos_picks)
        ts = oos_trades(rs, first)
        stress[k] = {"profit_factor": profit_factor(ts["net_aud"]) if len(ts) else float("nan"),
                     "trades": len(ts), "expectancy_r": float(ts["r"].mean()) if len(ts) else
                     float("nan")}
        _log(elog, hypothesis="H1", timeframe="WF", variant=PROCEDURE, config={"stress": k},
             sample="OOS_STRESS", cost=f"fusion x{k} +news +holiday", mode="research",
             metrics={"n_trades": len(ts)})
    real = pl.stitched(ctx, oos_picks, mode="realistic")
    real_t = oos_trades(real, first)
    realistic = {"by_instrument": realistic_report(real, first),
                 "metrics": sc.report_metrics(real_t, real.equity, first, last)
                 if len(real_t) else {}}
    _log(elog, hypothesis="H1", timeframe="WF", variant=PROCEDURE, config={"mode": "realistic"},
         sample="OOS_REALISTIC", cost="fusion x1.0 +news +holiday", mode="realistic",
         metrics={"n_trades": len(real_t)})
    t0 = lap("stress_realistic", t0)

    # 4. benchmarks, §6
    rcfg = vc["random_entries"]
    bench = rnd.benchmark(ctx, oos_picks, trades, runs=random_runs or int(rcfg["runs"]),
                          seed=int(rcfg["seed"]), pct=float(rcfg["percentile"]),
                          parallel=parallel, workers=workers)
    t0 = lap("random_entries", t0)
    ma = pl.ma_cross_run(ctx, vc, first)
    ma_t = oos_trades(ma, first)
    ma_metrics = sc.report_metrics(ma_t, ma.equity, first, last) if len(ma_t) else {"trades": 0}
    _log(elog, hypothesis="BENCHMARK", timeframe="D1",
         variant={"strategy": "ma_cross", **vc["ma_cross"]}, config=vc["ma_cross"],
         sample="BENCHMARK", cost="fusion x1.0 +news +holiday", mode="research",
         metrics={"n_trades": len(ma_t)})
    bcfg = vc["buy_and_hold"]
    bh = buy_and_hold(ctx, bcfg["instrument"], first, last, float(bcfg["notional_x_equity"]))
    bh_inv = buy_and_hold(ctx, bcfg["instrument"], first, last,
                          float(bcfg["notional_x_equity"]), float(bcfg["investor_fee_annual"]))
    t0 = lap("benchmarks", t0)

    # 5. deflated Sharpe: N = every logged variant; variance across their continuous runs
    trial_cfgs = list(runs)
    if elog is not None:
        logged = [pl.cfg_from_variant(v) for h, v in elog.variants()
                  if h == "H1" and v.get("strategy") == "trend_breakout" and "params" in v]
        extra = sorted(set(logged) - set(runs))
        if extra:
            got = runner(extra)
            runs |= {c: r for c, (r, _) in got.items()}
        trial_cfgs = sorted(set(logged) | set(runs))
        n_trials = elog.variants_used()
    else:
        n_trials = len(trial_cfgs) + 2
    srs = [float(wf.returns(runs[c].daily, fx_first, fx_last).pipe(
        lambda r: r.mean() / r.std() if r.std() > 0 else 0.0)) for c in trial_cfgs]
    daily_oos = wf.returns(pl.daily(res.equity), fx_first, fx_last)
    dsr = sc.deflated_sharpe(daily_oos.to_numpy(), n_trials, float(np.var(srs, ddof=1)))
    t0 = lap("dsr", t0)

    # 6. Monte Carlo, regimes, WFE, criteria
    mcfg = vc["monte_carlo"]
    mc = sc.mc_drawdowns(trades["r"].to_numpy(), mc_runs or int(mcfg["runs"]),
                         float(mcfg["skip_frac"]), ctx.risk.risk_per_trade, int(mcfg["seed"]))
    d1 = {n: d.filt for n, d in ctx.data.items()}
    reg = sc.regime_labels(trades, d1, vc["regimes"])
    w = wf.wfe(pl.daily(res.equity), fx_first, fx_last, oos_picks, runs,
               float(vc["criteria"]["wfe"]))
    crit = sc.criteria(trades=trades, equity=eq, start=first, end=last,
                       instruments=instruments, regimes=reg, mc_dd=mc,
                       stress_pf=stress[float(vc["cost_stress"]["criterion"])]["profit_factor"],
                       dsr=dsr, random_p=bench["p_target"], wfe=w, crit=vc["criteria"])
    metrics = sc.report_metrics(trades, res.equity, first, last)
    tw = vc["tripwires"]
    r2 = sc.smoothness_r2(daily_equity(eq))
    trip = {"sharpe": metrics["sharpe"] > float(tw["sharpe"]),
            "win_rate": bool(metrics["win_rate"] > float(tw["win_rate"])),
            "smooth_equity": bool(r2 > float(tw["equity_log_r2"])), "equity_log_r2": r2}
    lap("scorecard", t0)
    timing["total"] = round(time.perf_counter() - t_start, 1)

    return {
        "verdict_oos": "GO" if all(c["passed"] for c in crit) else "NO-GO",
        "tripwires": trip, "criteria": crit, "metrics": metrics,
        "picks": [{"window": p.window.n, "is": [str(p.window.is_start.date()),
                                                 str(p.window.is_end.date())],
                   "oos_year": p.window.oos_start.year, "cfg": _label(p),
                   "base_score": p.base_score, "base_sharpe": p.base_sharpe,
                   "add_ons": p.add_ons} for p in picks],
        "holdout_pick": _label(holdout_pick),
        "scores": {p.window.n: {c.label: v for c, v in p.scores.items()} for p in picks},
        "wfe": w, "stress": stress, "realistic": realistic, "dsr": dsr,
        "monte_carlo": {"p95_dd": float(np.percentile(mc, 95)), "median_dd":
                        float(np.median(mc)), "runs": len(mc)},
        "regimes": crit[3]["value"]["regimes"],
        "random": {k: v for k, v in bench.items() if k != "run_means"},
        "ma_cross": ma_metrics,
        "buy_and_hold": {"cfd": {k: v for k, v in bh.items() if k != "equity_daily"},
                         "investor": {k: v for k, v in bh_inv.items() if k != "equity_daily"},
                         "strategy": {"total_return": metrics["final_equity_aud"]
                                      / ctx.risk.account_start_aud - 1,
                                      "cagr": metrics["cagr"], "sharpe": metrics["sharpe"],
                                      "max_drawdown": metrics["max_drawdown"]},
                         "fairer": BH_FAIRER},
        "heatmaps": heatmaps(runs, grid, vc["selection"]["timeframes"], fx_first, fx_last),
        "timing_s": timing, "n_continuous_runs": len(runs),
        "_frames": {"trades": trades, "equity": eq, "bh_daily": bh["equity_daily"],
                    "bh_daily_investor": bh_inv["equity_daily"],
                    "random_means": bench["run_means"], "mc": mc},
    }


def blind_summary(out: dict[str, Any]) -> dict[str, Any]:
    """Diagnostics only (no outcome, no pick identity): for the smoke run while blind. Strategy
    trade counts are left out: on a one-point-per-timeframe smoke grid they reveal how many
    windows picked H1 vs H4, an outcome-derived ranking (gate review 2026-12-18)."""
    return {"timing_s": out["timing_s"], "n_continuous_runs": out["n_continuous_runs"],
            "n_windows": len(out["picks"]),
            "ma_cross_trades": out["ma_cross"].get("trades"),
            "random_runs": out["random"]["runs"],
            "random_cells_short": len(out["random"]["cells_with_fewer_bars_than_entries"]),
            "mc_runs": out["monte_carlo"]["runs"]}
