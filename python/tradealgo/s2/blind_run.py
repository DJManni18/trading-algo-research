"""Counts-only Study 2 runs on real data (Addendum G2/G3), logged to the experiment log.

The engine runs with placeholder costs (NaN) and a fixed sizing equity (the frozen A$5,000), so
nothing that leaves this module depends on prices moving in the strategy's favour or on costs.
Output: counts (signals, trades, skips, reason codes, risk-vs-target ratios). Trade dates for
the independent rules check (G4) go to ``data/s2_blind/`` (gitignored) and are never printed.
"""

from __future__ import annotations

from typing import Any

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
                synthetic=False, test_end=__import__("pandas").Timestamp(strat.test_end).date())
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
