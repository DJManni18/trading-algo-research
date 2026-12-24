"""Criterion 7 benchmark: random-entry runs (pre-registration §4b).

Same markets, the same number of entries per market as the rule produced, random direction
(50/50), entry days drawn from days on which the market may enter (after its first entry day,
indicators defined, a next bar exists); the same trailing-stop exit, sizing, caps and costs.
When a drawn day falls while the market is in a position, the entry waits for the next flat
day. Runs in parallel with in-code multiprocessing (CLAUDE.md). On real data only counts leave.
"""

from __future__ import annotations

from concurrent.futures import ProcessPoolExecutor
from typing import Any

import numpy as np
import pandas as pd

from tradealgo.s2.engine import MarketBars, indicators, run


def schedule(data: dict[str, MarketBars], n_per_market: dict[str, int], params, seed: int
             ) -> dict[str, dict[int, int]]:
    rng = np.random.default_rng(seed)
    out = {}
    for m, md in data.items():
        n = n_per_market.get(m, 0)
        if not n or md.first_entry_day is None:
            continue
        b = md.bars.reset_index(drop=True)
        ind = indicators(b, params)
        days = pd.to_datetime(b["day"]).dt.date
        ok = np.flatnonzero((days >= md.first_entry_day).to_numpy()
                            & ind["atr"].notna().to_numpy()
                            & (np.arange(len(b)) < len(b) - 1))
        idx = np.sort(rng.choice(ok, size=min(n, len(ok)), replace=False))
        out[m] = {int(i): int(rng.choice([-1, 1])) for i in idx}
    return out


def _one(args: tuple) -> dict[str, Any]:
    data, params, n_per_market, seed, kw = args
    sched = schedule(data, n_per_market, params, seed)
    r = run(data, params, entry_schedule=sched, **kw)
    return {"seed": seed, "counts": r.counts, "sealed": r.sealed}


def run_many(data: dict[str, MarketBars], params, n_per_market: dict[str, int], n_runs: int,
             seed0: int = 20261224, processes: int | None = None, **kw: Any) -> list[dict]:
    """``kw`` are ``engine.run`` keywords (priority, caps, risk_per_trade, fx, costs, ...)."""
    jobs = [(data, params, n_per_market, seed0 + k, kw) for k in range(n_runs)]
    if processes == 1:
        return [_one(j) for j in jobs]
    with ProcessPoolExecutor(max_workers=processes) as ex:
        return list(ex.map(_one, jobs, chunksize=max(1, n_runs // 64)))
