"""H1 hypothesis: D1 EMA trend filter + close breakout, ATR stop, chandelier trail, no TP."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

import numpy as np
import pandas as pd

from tradealgo.strategy.base import Signal
from tradealgo.strategy.indicators import atr, ema, htf_asof, prior_high, prior_low


class TrendBreakout:
    name = "trend_breakout"

    def __init__(self, trend_lookback: int, breakout_bars: int, atr_mult: float,
                 atr_period: int = 14, entry_tf: str = "H1") -> None:
        self.trend_lookback = trend_lookback
        self.breakout_bars = breakout_bars
        self.atr_mult = atr_mult
        self.atr_period = atr_period
        self.entry_tf = entry_tf

    @property
    def setup(self) -> str:
        return (f"D1 EMA{self.trend_lookback} trend + {self.entry_tf} "
                f"{self.breakout_bars}-bar breakout")

    def prepare(self, entry: pd.DataFrame, filt: pd.DataFrame) -> pd.DataFrame:
        d1 = filt.copy()
        d1["ema"] = ema(d1["close"], self.trend_lookback)
        d1["trend"] = np.sign(d1["close"] - d1["ema"])
        htf = htf_asof(entry["close_time"], d1, ["close", "ema", "trend"])
        out = pd.DataFrame(index=entry.index)
        # Real-valued inputs are kept in the frame: they make the lookahead tests sensitive
        # (a sign rarely flips, a price always moves) and feed DecisionRecord values / Pine checks.
        out["d1_close"] = htf["close"].to_numpy()
        out["d1_ema"] = htf["ema"].to_numpy()
        out["trend"] = htf["trend"].fillna(0.0).to_numpy()
        out["atr"] = atr(entry["high"], entry["low"], entry["close"], self.atr_period)
        hi = prior_high(entry["high"], self.breakout_bars)
        lo = prior_low(entry["low"], self.breakout_bars)
        out["brk_high"], out["brk_low"] = hi, lo
        up = (entry["close"] > hi) & (out["trend"] > 0)
        dn = (entry["close"] < lo) & (out["trend"] < 0)
        # Edge-triggered: a signal is the FIRST bar of a breakout run, not every bar of it.
        up_edge = up & ~up.shift(1, fill_value=False)
        dn_edge = dn & ~dn.shift(1, fill_value=False)
        out["signal"] = up_edge.astype(int) - dn_edge.astype(int)
        out.loc[out["atr"].isna(), "signal"] = 0
        return out

    def signal_at(self, row: Mapping[str, Any]) -> Signal | None:
        s = int(row["signal"])
        if s == 0:
            return None
        return Signal(s, self.atr_mult * float(row["atr"]), None, self.setup, True)

    def trail(self, direction: int, stop: float, extreme: float,
              row: Mapping[str, Any]) -> float:
        """Chandelier: extreme since entry -/+ atr_mult x current ATR; ratchets only."""
        a = float(row["atr"])
        if not np.isfinite(a):
            return stop
        cand = extreme - direction * self.atr_mult * a
        return max(stop, cand) if direction > 0 else min(stop, cand)
