"""Criterion 7 benchmark: random-entry runs (pre-registration §4b, Addendum H2).

Frozen text (§4b, criterion 7): "Expectancy (R per trade) above the 95th percentile of 1,000
random-entry runs: same markets, same number of entries per market, same trend filter state,
same trailing-stop exit, sizing and costs. Direction is random 50/50."

Implementation (H2 rulings where the text is silent):
- Eligible days: past the market's first entry day (warm-up, C3), indicators defined, the EMA
  filter allowing a direction (fast != slow), a next bar to fill on. Entries are only asked for
  on days the market is flat (the engine asks only then).
- Each market draws its strategy entry count of eligible days uniformly at random. A draw that
  passes while the market is in a position, or a picked entry that is blocked (cap, min lot),
  is redrawn uniformly from the eligible days still ahead. Draws left with no flat eligible day
  (for example inside the final position) are dropped and counted; the validity rule decides.
- Exits, sizing, caps, fills and costs are the strategy's (the same engine).
- **Direction: CONFLICT, stopped (H2).** The frozen text says random 50/50; the ruling says the
  direction the EMA filter allows. ``direction`` is therefore a required argument with no
  default: "random" or "filter". No benchmark is final until the user rules.
- Validity: a run is valid if every market is within ``tol_market`` (2) trades of the strategy's
  count and the total within ``tol_total`` (5%). Invalid runs are replaced by a new seed and
  counted; if more than ``max_replaced_share`` (10%) of the requested runs are replaced, the
  batch stops and reports it.
Runs in parallel with in-code multiprocessing (CLAUDE.md). Each run's mean net R is sealed.
"""

from __future__ import annotations

import bisect
from concurrent.futures import ProcessPoolExecutor
from typing import Any

import numpy as np
import pandas as pd

from tradealgo.s2.engine import MarketBars, indicators, run

DIRECTIONS = ("random", "filter")


class RandomEntryPolicy:
    """Stateful entry policy for one random-entry run (``engine.run(entry_policy=...)``)."""

    def __init__(self, data: dict[str, MarketBars], params, n_per_market: dict[str, int],
                 seed: int, direction: str) -> None:
        if direction not in DIRECTIONS:
            raise ValueError(f"direction must be one of {DIRECTIONS} (H2: user ruling needed)")
        self.direction = direction
        self.rng = np.random.default_rng(seed)
        self.elig: dict[str, np.ndarray] = {}        # sorted eligible bar indices
        self.fdir: dict[str, np.ndarray] = {}        # filter direction per bar (+1/-1/0)
        self.draws: dict[str, list[int]] = {}        # pending drawn bar indices (sorted)
        self.dropped: dict[str, int] = {}            # redraws with no eligible day left
        for m, md in data.items():
            b = md.bars.reset_index(drop=True)
            ind = indicators(b, params)
            days = pd.to_datetime(b["day"]).dt.date.to_numpy()
            ef, es = ind["ema_f"].to_numpy(float), ind["ema_s"].to_numpy(float)
            fd = np.sign(np.nan_to_num(ef - es)).astype(int)
            ok = ((days >= md.first_entry_day) & ind["atr"].notna().to_numpy()
                  & np.isfinite(ef) & np.isfinite(es) & (fd != 0)
                  & (np.arange(len(b)) < len(b) - 1))
            e = np.flatnonzero(ok)
            self.elig[m], self.fdir[m], self.dropped[m] = e, fd, 0
            n = min(int(n_per_market.get(m, 0)), len(e))
            self.draws[m] = sorted(int(x) for x in self.rng.choice(e, size=n, replace=False))

    def _redraw(self, m: str, after: int) -> None:
        e = self.elig[m]
        k = bisect.bisect_right(e, after)
        if k >= len(e):
            self.dropped[m] += 1
            return
        bisect.insort(self.draws[m], int(e[self.rng.integers(k, len(e))]))

    def pick(self, m: str, i: int) -> int:
        q = self.draws.get(m)
        if not q:
            return 0
        missed = 0
        while q and q[0] < i:                         # passed while in a position: redraw
            q.pop(0)
            missed += 1
        here = 0
        while q and q[0] == i:
            q.pop(0)
            here += 1
        for _ in range(missed + max(here - 1, 0)):    # extra draws on the same day: redraw
            self._redraw(m, i)
        if not here:
            return 0
        if self.direction == "filter":
            return int(self.fdir[m][i])
        return int(self.rng.choice([-1, 1]))

    def blocked(self, m: str, i: int) -> None:
        self._redraw(m, i)

    def finish(self) -> dict[str, int]:
        """After the run: draws never used (no flat eligible day left, e.g. inside the final
        position) are counted as dropped. Returns dropped per market."""
        for m, q in self.draws.items():
            self.dropped[m] += len(q)
            q.clear()
        return dict(self.dropped)


def over_limit(replaced: int, n_runs: int, max_replaced_share: float = 0.10) -> bool:
    """H2: stop once more than ``max_replaced_share`` of the requested runs were replaced."""
    return replaced > max_replaced_share * n_runs


def valid(per_market: dict[str, int], target: dict[str, int], tol_market: int = 2,
          tol_total: float = 0.05) -> bool:
    """H2 validity: every market within ``tol_market`` trades, the total within ``tol_total``."""
    if any(abs(per_market.get(m, 0) - n) > tol_market for m, n in target.items()):
        return False
    tot, want = sum(per_market.values()), sum(target.values())
    return abs(tot - want) <= tol_total * want


def _one(args: tuple) -> dict[str, Any]:
    data, params, target, seed, direction, kw = args
    pol = RandomEntryPolicy(data, params, target, seed, direction)
    r = run(data, params, entry_policy=pol, **kw)
    sealed = r.sealed.derive(lambda p: {"mean_net_r": float(p["trades"]["r"].mean())
                                        if len(p["trades"]) else float("nan")})
    return {"seed": seed, "per_market": r.counts["trades_per_market"], "sealed": sealed,
            "dropped": pol.finish()}


def run_many(data: dict[str, MarketBars], params, target: dict[str, int], n_runs: int, *,
             direction: str, seed0: int = 20261224, processes: int | None = None,
             tol_market: int = 2, tol_total: float = 0.05, max_replaced_share: float = 0.10,
             **kw: Any) -> dict[str, Any]:
    """``n_runs`` valid random-entry runs (H2). ``target``: the strategy's executed entries per
    market. ``kw`` are ``engine.run`` keywords. Returns the valid runs (mean R sealed), the
    number replaced, and ``stopped`` = True if replacements exceeded the allowed share."""
    if direction not in DIRECTIONS:
        raise ValueError(f"direction must be one of {DIRECTIONS} (H2: user ruling needed)")
    runs: list[dict] = []
    replaced, seed = 0, seed0
    with ProcessPoolExecutor(max_workers=processes) if processes != 1 else _Serial() as ex:
        while len(runs) < n_runs:
            need = n_runs - len(runs)
            jobs = [(data, params, target, seed + k, direction, kw) for k in range(need)]
            seed += need
            for res in ex.map(_one, jobs, chunksize=max(1, need // 64)):
                if valid(res["per_market"], target, tol_market, tol_total):
                    runs.append(res)
                else:
                    replaced += 1
            if over_limit(replaced, n_runs, max_replaced_share):
                return {"runs": runs, "replaced": replaced, "stopped": True}
    return {"runs": runs, "replaced": replaced, "stopped": False}


class _Serial:
    def __enter__(self) -> _Serial:
        return self

    def __exit__(self, *a: Any) -> None:
        return None

    @staticmethod
    def map(f, it, chunksize: int = 1):
        return map(f, it)
