"""Random-entry benchmark (criterion 7; docs/VALIDATION_PROTOCOL.md §6).

For each OOS year Y and instrument, K entry times are drawn uniformly without replacement from
the bar closes where window Y's configuration could have entered (its signal timeframe, a next
bar with a quote, outside the news blackout / before the Friday cutoff if that window adopted
them, a finite ATR). K = the strategy's executed entries there. Direction 50/50. Each draw is
simulated as a single trade with window Y's exit rule and the same costs through the same
``SimBroker``; risk limits are not applied (R per trade does not depend on size). The statistic
is each run's mean R; the strategy must beat the 95th percentile of the runs.

Outcomes are cached per (leg, instrument, bar, direction), so 1,000 runs reuse simulations.
``simulate`` reproduces the engine's R for the strategy's own entries exactly (tested).
"""

from __future__ import annotations

import os
from concurrent.futures import ProcessPoolExecutor
from typing import Any

import numpy as np
import pandas as pd

from tradealgo.backtest.event import Leg, prepare_leg
from tradealgo.broker.sim import Order, SimBroker
from tradealgo.validation import pipeline as pl
from tradealgo.validation import walkforward as wf

Key = tuple[int, str, int, int]          # leg index, instrument, signal bar index, direction


class TradeSim:
    """Single-trade simulator over one context (one process)."""

    def __init__(self, ctx: pl.Context, legs: list[Leg]) -> None:
        self.ctx, self.legs = ctx, legs
        self.timeline_last = max(d.entry.index[-1] for d in ctx.data.values())
        rolls = pd.DatetimeIndex(sorted(set().union(*[set(d.filt["close_time"])
                                                      for d in ctx.data.values()])))
        self.roll_ts = rolls
        self.rolls = rolls.as_unit("ns").asi8
        self._prep: dict[tuple[int, str], dict[str, np.ndarray]] = {}

    def prep(self, k: int, n: str) -> dict[str, np.ndarray]:
        if (k, n) not in self._prep:
            pf = prepare_leg(self.legs[k], self.ctx.data[n], pl.TF["H1"])
            self._prep[(k, n)] = {c: pf[c].to_numpy() for c in pf.columns}
        return self._prep[(k, n)]

    def simulate(self, k: int, n: str, i: int, d: int) -> float:
        """R of one trade: signal at the close of bar ``i``, fill at bar i+1's open."""
        ctx, leg = self.ctx, self.legs[k]
        e = ctx.data[n].entry
        t, o, h, lo, c = (e.index, e["open"].to_numpy(), e["high"].to_numpy(),
                          e["low"].to_numpy(), e["close"].to_numpy())
        p = self.prep(k, n)
        spec = ctx.specs[n]
        b = SimBroker(ctx.costs, ctx.fx, {n: spec.contract_size}, {n: spec.quote_ccy},
                      balance_aud=1e9)
        sig = leg.strategy.signal_at({**{col: a[i] for col, a in p.items()}, "signal": d})
        if sig is None:
            return float("nan")
        order = Order(n, d, 1.0, sig.stop_dist, sig.tp_dist, sig.stop_type_entry,
                      ctx.risk.risk_per_trade, 0.0, "random", sig.setup, t[i] + pl.TF["H1"])
        tv = t.as_unit("ns").asi8
        ri = int(np.searchsorted(self.rolls, tv[i + 1], side="right"))
        pos = b.fill_entry(order, t[i + 1], o[i + 1])
        if pos is None:
            return float("nan")
        last = {n: c[i]}
        exit_next = False
        for j in range(i + 1, len(t)):
            while ri < len(self.rolls) and self.rolls[ri] <= tv[j]:
                b.charge_rollover(self.roll_ts[ri], last)
                ri += 1
            if exit_next:
                return b.close_at(pos, t[j], o[j], "SIGNAL_EXIT").r
            closed = b.process_bar(n, t[j], o[j], h[j], lo[j], {pos.pid} if j == i + 1 else set())
            if closed:
                return closed[0].r
            last[n] = c[j]
            if p["act"][j]:
                row = {col: a[j] for col, a in p.items()}
                pos.stop = leg.strategy.trail(d, pos.stop, pos.extreme, row)
                ex = getattr(leg.strategy, "exit_at", None)
                exit_next = ex is not None and bool(ex(d, row))
        end_ns = self.timeline_last.as_unit("ns").value
        while ri < len(self.rolls) and self.rolls[ri] <= end_ns:
            b.charge_rollover(self.roll_ts[ri], last)
            ri += 1
        return b.close_at(pos, self.timeline_last + pl.TF["H1"], c[-1], "END_OF_DATA").r


def eligible_bars(ctx: pl.Context, leg: Leg, n: str, prep: dict[str, np.ndarray],
                  start: pd.Timestamp, end: pd.Timestamp) -> np.ndarray:
    """Signal bar indices (bar closes in [start, end)) where this leg could have entered."""
    e = ctx.data[n].entry
    close = e.index + pl.TF["H1"]
    ok = prep["act"].astype(bool) & np.isfinite(prep["atr"].astype(float)) & (
        prep["atr"].astype(float) > 0)
    ok &= (close >= start) & (close < end)
    ok[-1] = False                                  # needs a next bar to fill
    nxt = np.r_[e.index[1:], e.index[-1:]]
    idx = np.flatnonzero(ok)
    keep = []
    cut = leg.friday_cutoff_ny_hour
    for i in idx:
        t_fill = pd.Timestamp(nxt[i])
        if not np.isfinite(ctx.costs.spread(n, t_fill)):
            continue
        if leg.news_filter and (ctx.news.blackout(n, close[i]) is not None
                                or ctx.news.blackout(n, t_fill) is not None):
            continue
        if cut is not None and cut != "cfg":
            ny = close[i].tz_convert("America/New_York")
            if ny.day_of_week == 4 and ny.hour >= float(cut):
                continue
        keep.append(i)
    return np.array(keep, dtype=int)


def draw(eligible: dict[tuple[int, int, str], np.ndarray], counts: dict[tuple[int, str], int],
         leg_of_year: dict[int, int], runs: int, seed: int) -> list[list[Key]]:
    """Per run, the list of drawn trades. ``eligible`` keyed by (year, leg, instrument)."""
    rng = np.random.default_rng(seed)
    out = []
    cells = sorted(counts)
    for _ in range(runs):
        keys: list[Key] = []
        for y, n in cells:
            k = leg_of_year[y]
            pool = eligible[(y, k, n)]
            m = min(counts[(y, n)], len(pool))
            if m == 0:
                continue
            bars = rng.choice(pool, size=m, replace=False)
            dirs = rng.choice(np.array([-1, 1]), size=m)
            keys += [(k, n, int(i), int(dd)) for i, dd in zip(bars, dirs, strict=True)]
        out.append(keys)
    return out


_SIM: TradeSim | None = None


def _init(cfgs: list[wf.Cfg], broker_name: str) -> None:
    global _SIM
    ctx = pl.load_real_context(broker_name)
    _SIM = TradeSim(ctx, [pl.leg(c, ctx.cutoff_hour) for c in cfgs])


def _sim_batch(keys: list[Key]) -> list[tuple[Key, float]]:
    assert _SIM is not None
    return [(k, _SIM.simulate(*k)) for k in keys]


def outcomes(keys: set[Key], sim: TradeSim, cfgs: list[wf.Cfg], parallel: bool = False,
             workers: int = 0, broker_name: str = "fusion") -> dict[Key, float]:
    """In-process with ``sim``; with ``parallel`` (real data) each worker loads the context."""
    ks = sorted(keys)
    if not parallel:
        return {k: sim.simulate(*k) for k in ks}
    n = workers or max(1, (os.cpu_count() or 2) - 1)
    chunks = [ks[i::n * 8] for i in range(n * 8)]
    out: dict[Key, float] = {}
    with ProcessPoolExecutor(max_workers=n, initializer=_init,
                             initargs=(cfgs, broker_name)) as ex:
        for part in ex.map(_sim_batch, chunks):
            out.update(part)
    return out


def benchmark(ctx: pl.Context, picks: list[wf.Pick], trades: pd.DataFrame, runs: int,
              seed: int, pct: float, parallel: bool = False, workers: int = 0,
              broker_name: str = "fusion") -> dict[str, Any]:
    """Run the benchmark for the stitched OOS account (``picks`` = OOS windows only)."""
    picks = [p for p in picks if p.cfg is not None]      # flat years: no entries to match
    cfgs = list(dict.fromkeys(p.cfg for p in picks))
    legs = [pl.leg(c, ctx.cutoff_hour) for c in cfgs]
    local = TradeSim(ctx, legs)
    leg_of_year = {p.window.oos_start.year: cfgs.index(p.cfg) for p in picks}
    years = {p.window.oos_start.year: p.window for p in picks}
    yr = pd.DatetimeIndex(trades["signal_time"]).year
    counts = {(int(y), str(n)): int(v) for (y, n), v in
              trades.groupby([yr, trades["instrument"]]).size().items()}
    elig = {}
    for (y, n) in counts:
        k = leg_of_year[y]
        w = years[y]
        elig[(y, k, n)] = eligible_bars(ctx, legs[k], n, local.prep(k, n), w.oos_start,
                                        w.oos_end)
    drawn = draw(elig, counts, leg_of_year, runs, seed)
    need = set().union(*[set(d) for d in drawn]) if drawn else set()
    res = outcomes(need, local, cfgs, parallel, workers, broker_name)
    means = np.array([np.nanmean([res[k] for k in d]) if d else np.nan for d in drawn])
    short = {f"{y} {n}": (counts[(y, n)], len(elig[(y, leg_of_year[y], n)]))
             for (y, n) in counts if len(elig[(y, leg_of_year[y], n)]) < counts[(y, n)]}
    return {"runs": runs, "seed": seed, "unique_trades": len(need),
            "p_target": float(np.nanpercentile(means, pct)), "median": float(np.nanmedian(means)),
            "mean": float(np.nanmean(means)), "cells_with_fewer_bars_than_entries": short,
            "run_means": means}
