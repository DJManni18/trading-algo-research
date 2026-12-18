"""Benchmark (docs/VALIDATION_PROTOCOL.md §6, fixed before any result): D1 SMA 50/200 crossover.

Long while SMA fast > SMA slow, short while below. Only the new direction is entered, at the next
D1 open after a cross. Initial stop atr_mult x ATR(14, D1), no trail. Exit on the opposite cross
(``exit_at``; the reverse entry fills at the same open) or at the stop; after a stop the system
stays flat until the next cross.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

import numpy as np
import pandas as pd

from tradealgo.strategy.base import Signal
from tradealgo.strategy.indicators import atr


class MACross:
    name = "ma_cross"

    def __init__(self, fast: int = 50, slow: int = 200, atr_mult: float = 3.0,
                 atr_period: int = 14) -> None:
        self.fast, self.slow, self.atr_mult, self.atr_period = fast, slow, atr_mult, atr_period

    @property
    def setup(self) -> str:
        return f"D1 SMA{self.fast}/{self.slow} cross"

    def prepare(self, entry: pd.DataFrame, filt: pd.DataFrame) -> pd.DataFrame:
        """``entry`` are the D1 bars (the leg runs on D1). Causal: rolling means of closes."""
        c = entry["close"]
        f, s = c.rolling(self.fast).mean(), c.rolling(self.slow).mean()
        state = np.sign(f - s)
        prev = state.shift(1)
        cross = state.notna() & prev.notna() & (state != prev) & (state != 0)
        out = pd.DataFrame(index=entry.index)
        out["sma_fast"], out["sma_slow"] = f, s
        out["state"] = state.fillna(0.0)
        out["atr"] = atr(entry["high"], entry["low"], c, self.atr_period)
        out["signal"] = np.where(cross, state, 0.0)
        out.loc[out["atr"].isna(), "signal"] = 0
        return out

    def signal_at(self, row: Mapping[str, Any]) -> Signal | None:
        s = int(row["signal"])
        if s == 0:
            return None
        return Signal(s, self.atr_mult * float(row["atr"]), None, self.setup, False)

    def trail(self, direction: int, stop: float, extreme: float,
              row: Mapping[str, Any]) -> float:
        return stop

    def exit_at(self, direction: int, row: Mapping[str, Any]) -> bool:
        return int(row["state"]) == -direction
