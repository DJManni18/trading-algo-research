"""Strategy interface: pure logic, no I/O (docs/ARCHITECTURE.md).

A strategy turns closed bars into a per-bar signal frame (``prepare``), then at each bar close the
engine reads only that bar's row. Live trading will call the same ``prepare`` on fetched history
and read the last row, so backtest and live share one code path.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any, Protocol

import pandas as pd


@dataclass(frozen=True)
class Signal:
    direction: int          # +1 long, -1 short
    stop_dist: float        # price units from the entry fill to the initial stop
    tp_dist: float | None   # None = no take-profit
    setup: str
    stop_type_entry: bool   # breakout entry: charged stop-type slippage (user decision)


class Strategy(Protocol):
    name: str

    def prepare(self, entry: pd.DataFrame, filt: pd.DataFrame) -> pd.DataFrame:
        """Per entry-bar frame with at least ``signal`` (+1/-1/0) and ``atr``. Causal."""
        ...

    def signal_at(self, row: Mapping[str, Any]) -> Signal | None:
        """Entry signal from one prepared row (the bar that just closed)."""
        ...

    def trail(self, direction: int, stop: float, extreme: float,
              row: Mapping[str, Any]) -> float:
        """New stop after a bar closes; must never loosen the stop."""
        ...
