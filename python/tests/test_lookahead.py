"""Lookahead tests (docs/ARCHITECTURE.md):

1. Future perturbation: scramble every bar after time t; nothing decided up to t may change
   (signals, decision records, closed trades).
2. Timestamp shift: make D1 bars visible one bar early; the signals MUST change, proving the
   D1 alignment is live (a filter that ignores the shift would be suspicious).
3. A D1 bar is invisible to H1 bars that close before it does.

Power check (2026-12-17): three planted leaks (breakout level reading the next bar, the forming
D1 bar visible, signal one bar early) were each caught by the truncation test; the engine test
caught two of three. Strategy/indicator leaks are the truncation test's job; the engine test
guards fills, accounting and order timing. A first version that compared only discrete signals
at three random cuts missed all three leaks: probe the bars that matter, compare real values.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
from helpers import EUR, GBP, d1_from_h1, flat_costs, flat_fx, random_market

from tradealgo.backtest.event import InstrumentData, run_backtest
from tradealgo.config import load_base
from tradealgo.fx.convert import AudConverter
from tradealgo.strategy.indicators import htf_asof
from tradealgo.strategy.trend_breakout import TrendBreakout

STRAT = TrendBreakout(trend_lookback=20, breakout_bars=24, atr_mult=3.0)
RISK = load_base().risk


def _scramble_after(h1: pd.DataFrame, cut: pd.Timestamp, seed: int) -> pd.DataFrame:
    """Replace every bar that opens at or after ``cut`` with unrelated random prices."""
    out = h1.copy()
    fut = out.index >= cut
    rng = np.random.default_rng(seed)
    n = int(fut.sum())
    base = out["close"][~fut].iloc[-1] * np.exp(np.cumsum(rng.normal(0, 0.004, n)))
    out.loc[fut, "open"] = base * (1 + rng.normal(0, 0.002, n))
    out.loc[fut, "close"] = base
    out.loc[fut, "high"] = np.maximum(out.loc[fut, "open"], base) * 1.003
    out.loc[fut, "low"] = np.minimum(out.loc[fut, "open"], base) * 0.997
    return out


def _probe_bars(sig: pd.Series, extra: int = 40, seed: int = 0) -> list[int]:
    """Every signal bar, the bar before it, and some random bars: a one-bar leak only shows in
    the LAST row before a cut, so the cut must land on the bars that matter."""
    nz = np.flatnonzero(sig.to_numpy() != 0)
    rng = np.random.default_rng(seed)
    pts = set(nz) | set(nz - 1) | set(rng.integers(500, len(sig), extra))
    return sorted(k for k in pts if k >= 500)


def test_prepared_rows_equal_truncated_recompute() -> None:
    """Row k computed on the full history == row k computed with nothing after bar k."""
    h1, d1 = random_market(1, days=300)
    full = STRAT.prepare(h1, d1)
    probes = _probe_bars(full["signal"])
    assert (full["signal"] != 0).sum() >= 10, "fixture should produce signals"
    for k in probes:
        h1k = h1.iloc[: k + 1]
        row = STRAT.prepare(h1k, d1_from_h1(h1k)).iloc[-1]
        pd.testing.assert_series_equal(full.iloc[k], row, check_names=False,
                                       obj=f"bar {k} ({h1.index[k]})")


def _run(h1e, h1g, mode="research"):
    data = {"EURUSD": InstrumentData(h1e, d1_from_h1(h1e), "EUR", "USD", "fx"),
            "GBPUSD": InstrumentData(h1g, d1_from_h1(h1g), "GBP", "USD", "fx")}
    return run_backtest(strategy=STRAT, data=data, specs={"EURUSD": EUR, "GBPUSD": GBP},
                        costs=flat_costs(), fx=flat_fx(), risk=RISK, mode=mode)


def test_engine_history_does_not_depend_on_future_bars() -> None:
    """Scramble everything from just before a signal bar on; the past must not change."""
    e, _ = random_market(2, days=300)
    g, _ = random_market(3, days=300)
    full = _run(e, g)
    assert len(full.trades) > 10, "fixture should trade"
    sig_times = full.decisions["signal_time_utc"].sort_values().unique()
    cols = ["signal_time_utc", "symbol", "direction", "status", "reason_code", "explanation"]
    tcols = ["instrument", "entry_time", "entry_price", "exit_time", "exit_price", "net_aud"]
    for st in sig_times[[2, len(sig_times) // 2, -3]]:
        # The signal at close time st belongs to the bar opening st-1h; cut at that open so
        # the signal bar itself is future. Anything decided before it must be unchanged.
        t_cut = pd.Timestamp(st) - pd.Timedelta(hours=1)
        pert = _run(_scramble_after(e, t_cut, 9), _scramble_after(g, t_cut, 10))
        da = full.decisions[full.decisions.signal_time_utc <= t_cut][cols]
        db = pert.decisions[pert.decisions.signal_time_utc <= t_cut][cols]
        pd.testing.assert_frame_equal(da.reset_index(drop=True), db.reset_index(drop=True))
        ta = full.trades[full.trades.exit_time < t_cut][tcols]
        tb = pert.trades[pert.trades.exit_time < t_cut][tcols]
        pd.testing.assert_frame_equal(ta.reset_index(drop=True), tb.reset_index(drop=True))
        pd.testing.assert_series_equal(full.equity[full.equity.index <= t_cut],
                                       pert.equity[pert.equity.index <= t_cut])


def test_shifting_d1_close_times_earlier_changes_signals() -> None:
    h1, d1 = random_market(4)
    base = STRAT.prepare(h1, d1)["signal"]
    early = d1.copy()
    early["close_time"] = early["close_time"].shift(1)  # each D1 bar "visible" a day early
    early = early.dropna(subset=["close_time"])
    shifted = STRAT.prepare(h1, early)["signal"]
    assert not base.equals(shifted)


def test_d1_bar_invisible_until_its_close() -> None:
    h1, d1 = random_market(5, days=10)
    d1 = d1.assign(tag=np.arange(len(d1)))
    seen = htf_asof(h1["close_time"], d1, ["tag"])["tag"]
    first_close = d1["close_time"].iloc[0]
    before = h1["close_time"] < first_close
    assert seen[before].isna().all()
    at = h1.index[h1["close_time"] == first_close][0]
    assert seen.loc[at] == 0


# --- Review follow-ups (Phase 3 gate): varying FX and trail causality --------------------------

class _Recording:
    """Wraps a strategy: tags each prepared row with its bar close time and records every trail
    call, so stops set at closes up to a cut can be compared across perturbed futures."""

    def __init__(self, inner: TrendBreakout) -> None:
        self.inner, self.name, self.trails = inner, inner.name, []

    def prepare(self, entry: pd.DataFrame, filt: pd.DataFrame) -> pd.DataFrame:
        return self.inner.prepare(entry, filt).assign(_t=entry["close_time"].to_numpy())

    def signal_at(self, row):
        return self.inner.signal_at(row)

    def trail(self, direction, stop, extreme, row):
        new = self.inner.trail(direction, stop, extreme, row)
        self.trails.append((pd.Timestamp(row["_t"]), direction, stop, extreme, new))
        return new


def _fx_bars(seed: int, level: float, cut: pd.Timestamp | None = None) -> pd.DataFrame:
    h1, _ = random_market(seed, days=300)
    if cut is not None:
        h1 = _scramble_after(h1, cut, seed + 100)
    return h1.assign(close=h1["close"] / 1.1 * level)


def test_engine_with_varying_fx_and_trail_is_causal() -> None:
    """Scramble prices AND the AUDUSD/USDJPY conversion series after a cut. Decisions (lots,
    A$ risk), closed trades, equity and every trailing-stop update up to the cut must not change.
    Power check: future FX in the broker (t+1h) or in sizing (+1 day), and a trail that sees the
    next bar's extreme, all fail this test; flat FX and exit-only comparisons missed them."""
    e, _ = random_market(2, days=300)
    g, _ = random_market(3, days=300)

    def go(cut: pd.Timestamp | None):
        strat = _Recording(TrendBreakout(trend_lookback=20, breakout_bars=24, atr_mult=3.0))
        fx = AudConverter(_fx_bars(41, 0.7, cut), _fx_bars(42, 110.0, cut))
        ee = e if cut is None else _scramble_after(e, cut, 9)
        gg = g if cut is None else _scramble_after(g, cut, 10)
        data = {"EURUSD": InstrumentData(ee, d1_from_h1(ee), "EUR", "USD", "fx"),
                "GBPUSD": InstrumentData(gg, d1_from_h1(gg), "GBP", "USD", "fx")}
        res = run_backtest(strategy=strat, data=data, specs={"EURUSD": EUR, "GBPUSD": GBP},
                           costs=flat_costs(), fx=fx, risk=RISK, mode="research")
        return res, pd.DataFrame(strat.trails, columns=["t", "dir", "stop", "extreme", "new"])

    full, ftr = go(None)
    assert len(full.trades) > 10 and len(ftr) > 100, "fixture should trade and trail"
    cols = ["signal_time_utc", "symbol", "direction", "status", "reason_code", "explanation"]
    tcols = ["instrument", "entry_time", "exit_time", "exit_price", "risk_aud", "net_aud"]
    sig_times = full.decisions["signal_time_utc"].sort_values().unique()
    # Cuts just before signal bars (entries) and inside open trades (trailing in progress: a
    # trail leak only shows while a position is open at the cut).
    long_trades = full.trades[full.trades["bars_held"] > 6]
    cuts = [pd.Timestamp(st) - pd.Timedelta(hours=1) for st in sig_times[[2, -3]]]
    cuts += [pd.Timestamp(t) + pd.Timedelta(hours=4)
             for t in long_trades["entry_time"].iloc[[1, len(long_trades) // 2]]]
    for cut in cuts:
        pert, ptr = go(cut)
        for a, b in ((full.decisions[full.decisions.signal_time_utc <= cut][cols],
                      pert.decisions[pert.decisions.signal_time_utc <= cut][cols]),
                     (full.trades[full.trades.exit_time < cut][tcols],
                      pert.trades[pert.trades.exit_time < cut][tcols]),
                     (ftr[ftr.t <= cut], ptr[ptr.t <= cut])):
            pd.testing.assert_frame_equal(a.reset_index(drop=True), b.reset_index(drop=True))
        pd.testing.assert_series_equal(full.equity[full.equity.index <= cut],
                                       pert.equity[pert.equity.index <= cut])
