"""Point-in-time AUD conversion for Study 2 (Addendum C5).

Rates are Fusion D1 closes indexed by their real close time (``real_close_utc``). A lookup at
time ``t`` uses the last close at or before ``t``; it never sees a later rate. Every lookup is
recorded so ``check_point_in_time`` can audit a decision.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from tradealgo.s2.timing import LookaheadError


class PointInTimeFX:
    """AUD per one unit of a quote currency, as known at a given UTC time."""

    def __init__(self, closes: dict[str, pd.Series]) -> None:
        """``closes``: pair -> close series indexed by tz-aware real close time (UTC)."""
        self._s = {}
        for pair, s in closes.items():
            s = s.dropna().sort_index()
            if s.index.tz is None:
                raise ValueError(f"{pair}: rate index must be tz-aware UTC close times")
            self._s[pair] = (s.index.as_unit("ns").asi8, s.to_numpy(dtype=float), s.index)
        self.last_used: pd.Timestamp | None = None

    def rate(self, pair: str, t: pd.Timestamp) -> float:
        ix, vals, idx = self._s[pair]
        p = int(np.searchsorted(ix, pd.Timestamp(t).as_unit("ns").value, side="right")) - 1
        if p < 0:
            raise LookaheadError(f"{pair}: no rate known at {t}")
        used = idx[p]
        if used > t:                      # defensive; searchsorted guarantees used <= t
            raise LookaheadError(f"{pair}: rate from {used} used at {t}")
        self.last_used = used if self.last_used is None else max(self.last_used, used)
        return float(vals[p])

    def aud_per(self, ccy: str, t: pd.Timestamp) -> float:
        """AUD value of one unit of ``ccy`` at time ``t``."""
        if ccy == "AUD":
            return 1.0
        if ccy == "USD":
            return 1.0 / self.rate("AUDUSD", t)
        if ccy == "JPY":
            return 1.0 / (self.rate("AUDUSD", t) * self.rate("USDJPY", t))
        if ccy == "EUR":
            return self.rate("EURAUD", t)
        if ccy == "HKD":
            return 1.0 / (self.rate("AUDUSD", t) * self.rate("USDHKD", t))
        raise KeyError(f"no AUD conversion for {ccy}")
