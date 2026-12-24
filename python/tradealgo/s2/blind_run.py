"""Counts-only Study 2 runs on real data (Addendum G2/G3), logged to the experiment log.

The engine runs with placeholder costs (NaN) and a fixed sizing equity (the frozen A$5,000), so
nothing that leaves this module depends on prices moving in the strategy's favour or on costs.
Output: counts (signals, trades, skips, reason codes, risk-vs-target ratios). Trade dates for
the independent rules check (G4) go to ``data/s2_blind/`` (gitignored) and are never printed.
"""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd

from tradealgo.backtest.runner import EXPERIMENT_DB
from tradealgo.config import REPO_ROOT, load_base
from tradealgo.experiments.log import ExperimentLog
from tradealgo.s2.costs import placeholder
from tradealgo.s2.engine import run
from tradealgo.s2.load import fx_rates, market_bars
from tradealgo.s2.specs import load_markets, load_strategy
from tradealgo.studies import load_study


def blind_counts(variant: int = 1, mode: str = "research", save_dates: bool = False,
                 account_aud: float | None = None) -> dict[str, Any]:
    """``account_aud``: sizing equity (default: the frozen A$5,000; D5 also reports A$50,000)."""
    cfg = load_study("s2")
    if not cfg.blind:
        raise RuntimeError("blind_counts is for the blind phase only")
    strat = load_strategy()
    markets, prio, pairs = load_markets(cfg.symbols)
    p = strat.variants[variant]
    acct = account_aud or strat.account_aud
    data = market_bars(cfg, strat, markets)
    elog = ExperimentLog(EXPERIMENT_DB, REPO_ROOT)
    rid = elog.start(hypothesis="S2", timeframe="D1",
                     variant={"study": "s2", "strategy": "B", "variant": variant,
                              **p.model_dump()},
                     config={"strategy": strat.model_dump(), "mode": mode, "account_aud": acct},
                     data_start=strat.test_start, data_end=strat.test_end, sample="OOS_BLIND",
                     cost_model="PLACEHOLDER_NAN", sizing_mode=f"{mode}_fixed_equity",
                     notes="counts only (Addendum G2/G3)")
    try:
        r = run(data, p, priority=prio, caps=strat.caps, risk_per_trade=strat.risk_per_trade,
                fx=fx_rates(cfg, pairs), costs=placeholder(list(markets)), mode=mode,
                sizing_equity=acct, account_aud=acct,
                synthetic=False, test_end=pd.Timestamp(strat.test_end).date())
    except Exception as e:
        elog.fail(rid, repr(e))
        raise
    elog.finish(rid, r.counts)
    if save_dates:
        out = load_base().paths.resolve().data_dir / "s2_blind"
        out.mkdir(parents=True, exist_ok=True)
        r.trade_dates.to_parquet(out / f"trade_dates_v{variant}_{mode}.parquet")
    first = {m: str(md.first_entry_day) for m, md in data.items()}
    return {"run_id": rid, "first_entry_day": first, **r.counts}


ACCOUNTS = (5_000, 10_000, 20_000, 30_000, 50_000, 75_000, 100_000)
PERIODS = {"2013-16": (2013, 2016), "2017-20": (2017, 2020), "2021-24": (2021, 2024)}
MAX_SKIP = 0.25


def account_size_counts(variant: int = 1) -> dict[str, Any]:
    """H5 (counts only): for each tested account, the share of each market's research-mode
    trades whose 0.5% risk is below the minimum lot, per period; and whether a trade at the
    end-2024 ATR and price would be skipped. Minimum account = the smallest tested size at
    which no market exceeds 25% in any period or at the end-2024 snapshot."""
    cfg = load_study("s2")
    if not cfg.blind:
        raise RuntimeError("account_size_counts is for the blind phase only")
    strat = load_strategy()
    markets, prio, pairs = load_markets(cfg.symbols)
    p = strat.variants[variant]
    data = market_bars(cfg, strat, markets)
    fx = fx_rates(cfg, pairs)
    elog = ExperimentLog(EXPERIMENT_DB, REPO_ROOT)
    rid = elog.start(hypothesis="S2", timeframe="D1",
                     variant={"study": "s2", "strategy": "B", "variant": variant,
                              **p.model_dump()},
                     config={"strategy": strat.model_dump(), "accounts": list(ACCOUNTS)},
                     data_start=strat.test_start, data_end=strat.test_end, sample="OOS_BLIND",
                     cost_model="PLACEHOLDER_NAN", sizing_mode="research_fixed_equity",
                     notes="account-size counts only (Addendum H5)")
    try:
        r = run(data, p, priority=prio, caps=strat.caps, risk_per_trade=strat.risk_per_trade,
                fx=fx, costs=placeholder(list(markets)), mode="research",
                sizing_equity=strat.account_aud, account_aud=strat.account_aud,
                synthetic=False, test_end=pd.Timestamp(strat.test_end).date())
    except Exception as e:
        elog.fail(rid, repr(e))
        raise
    t = r.min_lot_accounts.assign(year=pd.to_datetime(r.min_lot_accounts["day"]).dt.year)
    share: dict[str, dict[int, dict[str, float]]] = {}
    for name, (y0, y1) in PERIODS.items():
        g = t[(t.year >= y0) & (t.year <= y1)]
        share[name] = {a: {m: round(float((x["account_needed_aud"] > a).mean()), 3)
                           for m, x in g.groupby("market")} for a in ACCOUNTS}
    # end-2024 snapshot: ATR and price (AUD rate) at each market's last bar in the test
    from tradealgo.s2.engine import indicators
    snap_need = {}
    for m, md in data.items():
        b = md.bars.reset_index(drop=True)
        a = float(indicators(b, p)["atr"].iloc[-1])
        fx.last_used = None
        aud = fx.aud_per(md.market.quote_ccy, b["close_utc"].iloc[-1])
        snap_need[m] = md.market.volume_min * p.stop_atr * a * md.market.contract_size * aud \
            / strat.risk_per_trade
    snapshot = {a: {m: bool(need > a) for m, need in snap_need.items()} for a in ACCOUNTS}
    ok = {a: all(v <= MAX_SKIP for per in share.values() for v in per[a].values())
          and not any(snapshot[a].values()) for a in ACCOUNTS}
    minimum = next((a for a in ACCOUNTS if ok[a]), None)
    elog.finish(rid, {"minimum_account_aud": minimum, "passes": ok, "n_trades": len(t)})
    return {"run_id": rid, "share_below_min_lot": share, "end2024_skipped": snapshot, "passes": ok,
            "minimum_account_aud": minimum, "n_trades": len(t),
            "max_share_by_account": {a: float(np.max([v for per in share.values()
                                                      for v in per[a].values()]))
                                     for a in ACCOUNTS}}


def random_entry_validity(direction: str = "random", n_runs: int = 1000, variant: int = 1,
                          processes: int | None = None) -> dict[str, Any]:
    """I3/I4 counts only. Calibrates each market's flat share (counts), then asks for
    ``n_runs`` valid random-entry runs (each market within 2 trades of the strategy, total
    within 5%); above 10% replaced, retries once with 4 trades per market (I4 fallback); if that
    also fails, ``stopped``. Placeholder costs: every sealed mean R is NaN; only counts leave.
    ``direction`` "random" is official (I3); "filter" is information only."""
    from tradealgo.s2.random_entries import (
        OFFICIAL_DIRECTION,
        PERIODS,
        RandomEntryPolicy,
        calibrate,
        period_counts,
        run_many,
    )

    cfg = load_study("s2")
    if not cfg.blind:
        raise RuntimeError("random_entry_validity is for the blind phase only")
    strat = load_strategy()
    markets, prio, pairs = load_markets(cfg.symbols)
    p = strat.variants[variant]
    data = market_bars(cfg, strat, markets)
    kw = {"priority": prio, "caps": strat.caps, "risk_per_trade": strat.risk_per_trade,
          "fx": fx_rates(cfg, pairs), "costs": placeholder(list(markets)), "mode": "research",
          "sizing_equity": strat.account_aud, "account_aud": strat.account_aud,
          "synthetic": False, "test_end": pd.Timestamp(strat.test_end).date()}
    strat_run = run(data, p, **kw)
    target = strat_run.counts["trades_per_market"]
    share = calibrate(data, p, target, **kw)
    elog = ExperimentLog(EXPERIMENT_DB, REPO_ROOT)
    label = "official" if direction == OFFICIAL_DIRECTION else "information only"
    rid = elog.start(hypothesis="S2", timeframe="D1",
                     variant={"study": "s2", "strategy": "B-random", "variant": variant,
                              "direction": direction, **p.model_dump()},
                     config={"n_runs": n_runs, "target": target, "flat_share": share},
                     data_start=strat.test_start, data_end=strat.test_end, sample="OOS_BLIND",
                     cost_model="PLACEHOLDER_NAN", sizing_mode="research_fixed_equity",
                     notes=f"criterion 7 validity counts only (Addendum I4), {label}")
    try:
        res = run_many(data, p, target, n_runs, direction=direction, processes=processes,
                       flat_share=share, **kw)
        tol = 2
        stage2 = None
        if res["stopped"]:                                    # I4 fallback: 4 per market
            tol = 4
            stage2 = {"attempted": len(res["tried"]), "replaced": res["replaced"],
                      "valid": len(res["runs"])}
            res = run_many(data, p, target, n_runs, direction=direction, processes=processes,
                           flat_share=share, tol_market=4, seed0=30261224, **kw)
    except Exception as e:
        elog.fail(rid, repr(e))
        raise
    tried = pd.DataFrame([x["per_market"] for x in res["tried"]])
    per_t = pd.DataFrame([x["periods"] for x in res["tried"]])
    # evenness reference: the share of eligible days per period (summed over markets)
    pol = RandomEntryPolicy(data, p, target, 0, direction)
    elig_days = []
    for m, e in pol.elig.items():
        d = pd.to_datetime(data[m].bars["day"].iloc[e])
        elig_days.append(d.dt.year)
    ey = pd.concat(elig_days)
    elig_share = {f"{a}-{b}": round(float(((ey >= a) & (ey <= b)).mean()), 3) for a, b in PERIODS}
    tot = per_t.sum(axis=1)
    out = {"run_id": rid, "direction": direction, "label": label, "tol_market_used": tol,
           "tol2_stage": stage2 or "passed",
           "valid_runs": len(res["runs"]), "attempted": len(res["tried"]),
           "replaced": res["replaced"], "stopped": res["stopped"], "target": target,
           "target_total": int(sum(target.values())),
           "flat_share": {m: round(v, 3) for m, v in share.items()},
           "mean_trades_per_market": tried.mean().round(2).to_dict(),
           "invalid_share_by_market_tol": {
               m: round(float(((tried[m] - target[m]).abs() > tol).mean()), 3) for m in target},
           "max_abs_miss_per_market": (tried - pd.Series(target)).abs().max().astype(int)
           .to_dict(),
           "mean_total": round(float(tried.sum(axis=1).mean()), 1),
           "period_share_random": (per_t.div(tot, axis=0).mean().round(3).to_dict()),
           "period_share_eligible_days": elig_share,
           "strategy_period_counts": period_counts(strat_run.trade_dates["entry_day"])}
    elog.finish(rid, {k: v for k, v in out.items() if k != "run_id"})
    return out
