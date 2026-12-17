"""Oracle test: on a deliberately simple case our engine must reproduce backtesting.py's trades.

Simple case (docs/BACKTESTER_CHOICE.md): one instrument, zero spread/slippage/commission/swap,
fixed stop at stop_dist from the fill, take-profit at 2x stop_dist, no trailing. backtesting.py
is AGPL and used only here, as an independent check of fills, gaps and SL/TP ordering.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest
from helpers import flat_fx, gapless_market, random_market

from tradealgo.backtest.event import InstrumentData, run_backtest
from tradealgo.config import load_base, load_broker
from tradealgo.costs.model import CostModel, SymbolSpec
from tradealgo.strategy.base import Signal
from tradealgo.strategy.trend_breakout import TrendBreakout

bt = pytest.importorskip("backtesting")

ZERO = SymbolSpec("EURUSD", 1e-5, 5, 100_000, "USD", 0.01, 0.01, 0.0, 0.0, 3)


class FixedBracket(TrendBreakout):
    """Same entries; fixed stop + 2R target; no trailing."""

    def signal_at(self, row):  # type: ignore[override]
        s = super().signal_at(row)
        return None if s is None else Signal(s.direction, s.stop_dist, 2 * s.stop_dist,
                                             s.setup, False)

    def trail(self, direction, stop, extreme, row):  # type: ignore[override]
        return stop


def _zero_costs() -> CostModel:
    b = load_broker("fusion")
    sm = b.spread_model.model_copy(update={"slippage_pts": {"EURUSD": 0.0}})
    b = b.model_copy(update={"spread_model": sm, "commission_per_lot_round_turn_aud": 0.0})
    rows = [{"instrument": "EURUSD", "dow": d, "hour": h, "spread": 0.0}
            for d in range(7) for h in range(24)]
    return CostModel(b, {"EURUSD": ZERO}, pd.DataFrame(rows))


@pytest.mark.parametrize(("market", "atr_mult", "min_both"), [
    (lambda: random_market(11, days=400), 2.0, 0),    # with gaps: gap fills at the open
    (lambda: gapless_market(7, days=400), 0.25, 50),  # tight stops: stop AND target in one bar
])
def test_engine_matches_backtesting_py(market, atr_mult: float, min_both: int) -> None:
    from backtesting import Backtest, Strategy

    h1, d1 = market()
    strat = FixedBracket(trend_lookback=20, breakout_bars=24, atr_mult=atr_mult)
    prep = strat.prepare(h1, d1)
    risk = load_base().risk.model_copy(update={"daily_loss_limit": 1.0})
    ours = run_backtest(strategy=strat, data={"EURUSD": InstrumentData(h1, d1, "EUR", "USD",
                                                                       "fx")},
                        specs={"EURUSD": ZERO}, costs=_zero_costs(), fx=flat_fx(), risk=risk,
                        mode="research")

    sig = prep["signal"].to_numpy()
    dist = atr_mult * prep["atr"].to_numpy()
    next_open = np.r_[h1["open"].to_numpy()[1:], np.nan]

    class Oracle(Strategy):
        def init(self):
            self.sig = self.I(lambda: sig, plot=False)
            self.dist = self.I(lambda: dist, plot=False)
            self.nxt = self.I(lambda: next_open, plot=False)  # harness may peek: fill price

        def next(self):
            s, d, nx = self.sig[-1], self.dist[-1], self.nxt[-1]
            if s == 0 or self.position or self.orders or not np.isfinite(nx):
                return
            if s > 0:
                self.buy(size=1, sl=nx - d, tp=nx + 2 * d)
            else:
                self.sell(size=1, sl=nx + d, tp=nx - 2 * d)

    data = h1.rename(columns=str.capitalize)[["Open", "High", "Low", "Close"]]
    data.index = data.index.tz_localize(None)
    res = Backtest(data, Oracle, cash=1e9, commission=0.0, exclusive_orders=False,
                   finalize_trades=False).run()
    theirs = res._trades.sort_values("EntryTime").reset_index(drop=True)
    mine = ours.trades[ours.trades.exit_reason != "END_OF_DATA"].sort_values("entry_time")
    mine = mine.reset_index(drop=True)

    assert len(theirs) >= 20, "oracle fixture should trade"
    assert len(mine) == len(theirs)
    np.testing.assert_array_equal(mine["entry_time"].dt.tz_localize(None).to_numpy(),
                                  theirs["EntryTime"].to_numpy())
    np.testing.assert_array_equal(mine["exit_time"].dt.tz_localize(None).to_numpy(),
                                  theirs["ExitTime"].to_numpy())
    np.testing.assert_allclose(mine["entry_price"], theirs["EntryPrice"], rtol=0, atol=1e-9)
    np.testing.assert_allclose(mine["exit_price"], theirs["ExitPrice"], rtol=0, atol=1e-9)
    np.testing.assert_array_equal(mine["direction"], np.sign(theirs["Size"]))
    # P&L per unit agrees; ours is in AUD at the flat 0.5 AUDUSD (x2)
    per_unit = theirs["PnL"] / theirs["Size"].abs()
    np.testing.assert_allclose(mine["pnl_price_aud"] / (mine["lots"] * 100_000 * 2), per_unit,
                               rtol=0, atol=1e-9)
    # Coverage: bars where stop and target were both inside the bar (worst case = stop).
    both = 0
    for _, x in mine.iterrows():
        bar = h1.loc[x.exit_time]
        tp = x.entry_price + 2 * (x.entry_price - x.initial_stop)
        if bar.low <= min(x.initial_stop, tp) and bar.high >= max(x.initial_stop, tp):
            both += 1
            assert x.exit_reason == "STOP"
    assert both >= min_both
