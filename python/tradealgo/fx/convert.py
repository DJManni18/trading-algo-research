"""Convert money to AUD at the rate valid at a timestamp (no lookahead).

P&L on our instruments is in the quote currency: USD (EURUSD, GBPUSD, XAUUSD, AUDUSD) or JPY
(USDJPY). Chains: USD -> AUD = x / AUDUSD; JPY -> AUD = x / USDJPY / AUDUSD.

The rate "valid at t" is the close of the last bar that had **closed** by t (as-of lookup on
``close_time``), never a bar still forming at t. Verified against MT5 ``trade_tick_value`` in
Phase 2 (docs/DATA_FINDINGS.md §7).
"""

from __future__ import annotations

import numpy as np
import pandas as pd


class AudConverter:
    """As-of AUD conversion from AUDUSD and USDJPY bar frames (``close``, ``close_time``)."""

    def __init__(self, audusd: pd.DataFrame, usdjpy: pd.DataFrame) -> None:
        self._series = {"AUDUSD": self._prep(audusd), "USDJPY": self._prep(usdjpy)}

    @staticmethod
    def _prep(bars: pd.DataFrame) -> tuple[np.ndarray, np.ndarray]:
        b = bars.sort_values("close_time")
        ct = pd.DatetimeIndex(b["close_time"])
        ct = ct.tz_convert("UTC") if ct.tz is not None else ct.tz_localize("UTC")
        # int64 NANOseconds since epoch (UTC). as_unit("ns") matters: pandas may store
        # microseconds, and comparing us with Timestamp.value (always ns) silently leaks
        # future rates (caught by test_rate_uses_only_closed_bars).
        return ct.as_unit("ns").asi8, b["close"].to_numpy(dtype=float)

    def rate(self, pair: str, ts: pd.Timestamp | pd.DatetimeIndex) -> np.ndarray:
        """Close of the last ``pair`` bar with close_time <= ts. NaN if none yet."""
        times, closes = self._series[pair]
        if isinstance(ts, pd.Timestamp):  # fast path (engine hot loop): ts.value is UTC ns
            i = int(np.searchsorted(times, ts.value, side="right")) - 1
            return np.array([closes[i] if i >= 0 else np.nan])
        t = pd.DatetimeIndex(ts).tz_convert("UTC").as_unit("ns").asi8
        i = np.searchsorted(times, t, side="right") - 1
        return np.where(i >= 0, closes[np.clip(i, 0, None)], np.nan)

    def to_aud(self, amount: float | np.ndarray, ccy: str,
               ts: pd.Timestamp | pd.DatetimeIndex) -> np.ndarray:
        """Convert ``amount`` in ``ccy`` (AUD, USD or JPY) to AUD at ``ts``."""
        amount = np.asarray(amount, dtype=float)
        if ccy == "AUD":
            return amount
        usd = amount if ccy == "USD" else None
        if ccy == "JPY":
            usd = amount / self.rate("USDJPY", ts)
        if usd is None:
            raise ValueError(f"no AUD conversion chain for {ccy}")
        return usd / self.rate("AUDUSD", ts)

    def aud_per_point_per_lot(self, contract_size: float, point: float, quote_ccy: str,
                              ts: pd.Timestamp | pd.DatetimeIndex) -> np.ndarray:
        """AUD value of a one-point move on one lot (what MT5 calls ``trade_tick_value``)."""
        return self.to_aud(contract_size * point, quote_ccy, ts)
