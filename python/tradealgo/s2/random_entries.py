"""Criterion 7 benchmark: random-entry runs (pre-registration §4b, Addenda H2 and I3/I4).

Frozen text (§4b, criterion 7): "Expectancy (R per trade) above the 95th percentile of 1,000
random-entry runs: same markets, same number of entries per market, same trend filter state,
same trailing-stop exit, sizing and costs. Direction is random 50/50."

Implementation (H2 rulings where the text is silent; I3/I4):
- Eligible days: past the market's first entry day (warm-up, C3), indicators defined, the EMA
  filter allowing a direction (fast != slow), a next bar to fill on. Entries are only asked for
  on days the market is flat (the engine asks only then).
- **Direction (I3): the frozen text wins: random 50/50 is OFFICIAL.** ``direction="filter"``
  (the EMA filter's direction) is built as **information only** and never feeds the verdict.
- **Entry counts (I4, option b): sequential sampling.** On each flat eligible day the market
  enters with chance = entries still needed / estimated flat eligible days left, where the
  estimate = eligible days from today on x the market's flat share. A cap- or min-lot-blocked
  entry still counts as needed. The flat share is calibrated on COUNTS only (``calibrate``:
  pilot runs record how many eligible days the market was flat; no P&L is read).
- Exits, sizing, caps, fills and costs are the strategy's (the same engine).
- Validity: a run is valid if every market is within ``tol_market`` (2) trades of the strategy's
  count and the total within ``tol_total`` (5%). Invalid runs are replaced by a new seed and
  counted; if more than ``max_replaced_share`` (10%) of the requested runs are replaced, the
  batch stops. I4 fallback (``blind_run``): per-market tolerance 4, total still 5%; if that also
  fails, stop.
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
OFFICIAL_DIRECTION = "random"            # I3: frozen text; "filter" is information only
PERIODS = ((2013, 2015), (2016, 2018), (2019, 2021), (2022, 2024))   # I4 evenness check


class RandomEntryPolicy:
    """Stateful entry policy for one random-entry run (``engine.run(entry_policy=...)``)."""

    def __init__(self, data: dict[str, MarketBars], params, n_per_market: dict[str, int],
                 seed: int, direction: str, flat_share: dict[str, float] | None = None) -> None:
        if direction not in DIRECTIONS:
            raise ValueError(f"direction must be one of {DIRECTIONS}")
        self.direction = direction
        self.rng = np.random.default_rng(seed)
        self.elig: dict[str, np.ndarray] = {}        # sorted eligible bar indices
        self.is_elig: dict[str, np.ndarray] = {}
        self.fdir: dict[str, np.ndarray] = {}        # filter direction per bar (+1/-1/0)
        self.need: dict[str, int] = {}               # entries still needed
        self.asked: dict[str, int] = {}              # flat eligible days seen (calibration)
        self.asked_idx: dict[str, list[int]] = {}    # which ones (evenness check)
        self.last_active: dict[str, int] = {}        # last flat day with entries still needed
        self.share = {m: 1.0 for m in data} | (flat_share or {})
        for m, md in data.items():
            b = md.bars.reset_index(drop=True)
            ind = indicators(b, params)
            days = pd.to_datetime(b["day"]).dt.date.to_numpy()
            ef, es = ind["ema_f"].to_numpy(float), ind["ema_s"].to_numpy(float)
            fd = np.sign(np.nan_to_num(ef - es)).astype(int)
            ok = ((days >= md.first_entry_day) & ind["atr"].notna().to_numpy()
                  & np.isfinite(ef) & np.isfinite(es) & (fd != 0)
                  & (np.arange(len(b)) < len(b) - 1))
            self.elig[m], self.is_elig[m], self.fdir[m] = np.flatnonzero(ok), ok, fd
            self.need[m] = min(int(n_per_market.get(m, 0)), int(ok.sum()))
            self.asked[m] = 0
            self.asked_idx[m] = []
            self.last_active[m] = -1

    def chance(self, m: str, i: int) -> float:
        """Entry chance on flat eligible day ``i``: needed / (eligible days left x flat share)."""
        left = len(self.elig[m]) - bisect.bisect_left(self.elig[m], i)
        est = max(left * self.share[m], 1.0)
        return float(min(1.0, self.need[m] / est))

    def pick(self, m: str, i: int) -> int:
        if m not in self.is_elig or not self.is_elig[m][i]:
            return 0
        self.asked_idx[m].append(i)
        if self.need[m] > 0:                      # calibration: only while entries are needed
            self.asked[m] += 1
            self.last_active[m] = i
        if self.need[m] <= 0 or self.rng.random() >= self.chance(m, i):
            return 0
        self.need[m] -= 1
        if self.direction == "filter":
            return int(self.fdir[m][i])
        return int(self.rng.choice([-1, 1]))

    def blocked(self, m: str, i: int) -> None:
        """A picked entry was blocked (cap, min lot): it still counts as needed (I4)."""
        self.need[m] += 1

    def finish(self) -> dict[str, int]:
        """Entries still needed at the end (counted as dropped)."""
        return {m: int(n) for m, n in self.need.items()}

    def observed_share(self) -> dict[str, float]:
        """Counts-only calibration statistic: flat eligible days seen while entries were still
        needed / eligible days up to the last such day. (Days after the last needed entry are
        all flat and would bias the share up, pushing entries late.)"""
        out = {}
        for m, e in self.elig.items():
            upto = int(np.searchsorted(e, self.last_active[m], side="right"))
            out[m] = self.asked[m] / upto if upto else 1.0
        return out


def calibrate(data: dict[str, MarketBars], params, target: dict[str, int], *,
              seeds: tuple[int, ...] = (1, 2, 3, 4, 5), rounds: int = 4,
              **kw: Any) -> dict[str, float]:
    """Flat share per market from pilot runs (I4: COUNTS only; no P&L is read). Starts at 1.0
    and replaces it with the mean observed share, ``rounds`` times."""
    share = {m: 1.0 for m in data}
    for _ in range(rounds):
        obs: dict[str, list[float]] = {m: [] for m in data}
        for sd in seeds:
            pol = RandomEntryPolicy(data, params, target, 10_000_000 + sd, OFFICIAL_DIRECTION,
                                    share)
            run(data, params, entry_policy=pol, **kw)
            for m, v in pol.observed_share().items():
                obs[m].append(v)
        share = {m: float(np.mean(v)) if v else 1.0 for m, v in obs.items()}
    return share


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


def period_counts(entry_days: pd.Series) -> dict[str, int]:
    """Entries per 3-year period (I4 evenness)."""
    y = pd.to_datetime(entry_days).dt.year
    return {f"{a}-{b}": int(((y >= a) & (y <= b)).sum()) for a, b in PERIODS}


def _one(args: tuple) -> dict[str, Any]:
    data, params, target, seed, direction, share, kw = args
    pol = RandomEntryPolicy(data, params, target, seed, direction, share)
    r = run(data, params, entry_policy=pol, **kw)
    sealed = r.sealed.derive(lambda p: {"mean_net_r": float(p["trades"]["r"].mean())
                                        if len(p["trades"]) else float("nan")})
    return {"seed": seed, "per_market": r.counts["trades_per_market"], "sealed": sealed,
            "dropped": pol.finish(), "periods": period_counts(r.trade_dates["entry_day"])}


def run_many(data: dict[str, MarketBars], params, target: dict[str, int], n_runs: int, *,
             direction: str, seed0: int = 20261224, processes: int | None = None,
             tol_market: int = 2, tol_total: float = 0.05, max_replaced_share: float = 0.10,
             flat_share: dict[str, float] | None = None, **kw: Any) -> dict[str, Any]:
    """``n_runs`` valid random-entry runs (H2). ``target``: the strategy's executed entries per
    market. ``flat_share``: from ``calibrate`` (I4). ``kw`` are ``engine.run`` keywords.
    Returns the valid runs (mean R sealed), the number replaced, ``stopped`` = True if
    replacements exceeded the allowed share, and ``tried`` (counts of every attempt)."""
    if direction not in DIRECTIONS:
        raise ValueError(f"direction must be one of {DIRECTIONS}")
    runs: list[dict] = []
    tried: list[dict] = []                       # every attempted run (counts, diagnostics)
    replaced, seed = 0, seed0
    with ProcessPoolExecutor(max_workers=processes) if processes != 1 else _Serial() as ex:
        while len(runs) < n_runs:
            need = n_runs - len(runs)
            jobs = [(data, params, target, seed + k, direction, flat_share, kw)
                    for k in range(need)]
            seed += need
            for res in ex.map(_one, jobs, chunksize=max(1, need // 64)):
                tried.append({"per_market": res["per_market"], "periods": res["periods"]})
                if valid(res["per_market"], target, tol_market, tol_total):
                    runs.append(res)
                else:
                    replaced += 1
            if over_limit(replaced, n_runs, max_replaced_share):
                return {"runs": runs, "replaced": replaced, "stopped": True, "tried": tried}
    return {"runs": runs, "replaced": replaced, "stopped": False, "tried": tried}


class _Serial:
    def __enter__(self) -> _Serial:
        return self

    def __exit__(self, *a: Any) -> None:
        return None

    @staticmethod
    def map(f, it, chunksize: int = 1):
        return map(f, it)
