"""Read-only MetaTrader 5 data access (Windows only).

This module only *reads*: symbol specs, M1 bars (with the spread column), ticks, and live quotes
for the spread logger. It never calls ``order_send``/``order_check``. In Phases 2-5 the terminal
is logged in with the investor (read-only) password, so trading is impossible anyway.

Credentials come from environment variables ``<PREFIX>_MT5_LOGIN/_PASSWORD/_SERVER/_PATH``
(loaded from ``.env``) and are never logged.

Server time: MT5 returns bar/tick times as epoch seconds *in server wall-clock time*. Most
brokers use "NY+7" (GMT+2 in winter, GMT+3 in US summer), which makes the server day start at
17:00 New York. ``server_to_utc`` converts using the broker's configured rule. The rule is
verified empirically against HistData in Phase 2.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

import pandas as pd

from tradealgo.config import BrokerCfg

# Fields of mt5.symbol_info() saved to the offline specs file.
SPEC_FIELDS = (
    "name", "description", "path", "currency_base", "currency_profit", "currency_margin",
    "digits", "point", "trade_contract_size", "trade_tick_size", "trade_tick_value",
    "trade_tick_value_profit", "trade_tick_value_loss", "volume_min", "volume_step",
    "volume_max", "trade_stops_level", "trade_freeze_level", "trade_calc_mode", "trade_mode",
    "filling_mode", "swap_mode", "swap_long", "swap_short", "swap_rollover3days",
    "margin_initial", "margin_maintenance", "margin_hedged", "spread", "spread_float",
)


@dataclass(frozen=True)
class Credentials:
    login: int
    password: str
    server: str
    path: str

    def __repr__(self) -> str:  # never leak the password through logs or tracebacks
        return f"Credentials(login={self.login}, server={self.server!r}, password=***)"


def load_env_file(path: Path) -> None:
    """Minimal ``.env`` loader (KEY=VALUE lines); existing env vars take precedence."""
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, val = line.partition("=")
        val = val.split(" #", 1)[0].strip().strip('"').strip("'")
        os.environ.setdefault(key.strip(), val)


def credentials_from_env(prefix: str) -> Credentials:
    """Read ``<prefix>_MT5_*`` variables. Raises KeyError naming the missing variable."""
    def get(k: str) -> str:
        name = f"{prefix}_MT5_{k}"
        if not os.environ.get(name):
            raise KeyError(f"missing environment variable {name} (see docs/MT5_SETUP.md)")
        return os.environ[name]

    return Credentials(int(get("LOGIN")), get("PASSWORD"), get("SERVER"), get("PATH"))


def server_to_utc(epoch_server: pd.Series | pd.Index, rule: str | int) -> pd.DatetimeIndex:
    """Convert MT5 server-time epoch seconds to a UTC DatetimeIndex."""
    naive = pd.to_datetime(epoch_server, unit="s")
    naive = pd.DatetimeIndex(naive)
    if rule == "ny_plus_7":
        ny = (naive - pd.Timedelta(hours=7)).tz_localize(
            "America/New_York", ambiguous="NaT", nonexistent="NaT")
        if ny.isna().any():
            # Only the 1-hour windows around NY DST changes (02:00 NY = 09:00 server, a
            # liquid hour) are affected. Resolve with the post-change offset, flagged by caller.
            ny2 = (naive - pd.Timedelta(hours=7)).tz_localize(
                "America/New_York", ambiguous=False, nonexistent="shift_forward")
            ny = ny.where(~ny.isna(), ny2)
        return ny.tz_convert("UTC")
    if isinstance(rule, int):
        return (naive - pd.Timedelta(hours=rule)).tz_localize("UTC")
    raise ValueError(f"unknown server_time rule {rule!r}")


class MT5Reader:
    """Thin read-only wrapper around the ``MetaTrader5`` module (injected for testability)."""

    def __init__(self, broker: BrokerCfg, mt5: Any | None = None) -> None:
        if mt5 is None:
            import MetaTrader5 as mt5  # noqa: N813  (Windows-only, lazy import)
        self.mt5 = mt5
        self.broker = broker

    # -- connection -----------------------------------------------------------------------------
    def connect(self, creds: Credentials) -> None:
        ok = self.mt5.initialize(path=creds.path, login=creds.login,
                                 password=creds.password, server=creds.server)
        if not ok:
            code, msg = self.mt5.last_error()
            raise ConnectionError(f"MT5 initialize failed for {self.broker.name}: {code} {msg}")
        info = self.mt5.account_info()
        # Safety check: refuse to continue if the account can trade (should be investor login).
        if info is not None and getattr(info, "trade_allowed", False):
            self.mt5.shutdown()
            raise PermissionError(
                f"{self.broker.name}: account has trading enabled. Log in with the INVESTOR "
                "(read-only) password for Phases 2-5."
            )

    def shutdown(self) -> None:
        self.mt5.shutdown()

    # -- data -----------------------------------------------------------------------------------
    def list_symbols(self) -> list[str]:
        return [s.name for s in (self.mt5.symbols_get() or [])]

    def symbol_specs(self, symbols: list[str]) -> dict[str, dict]:
        out: dict[str, dict] = {}
        for sym in symbols:
            self.mt5.symbol_select(sym, True)
            info = self.mt5.symbol_info(sym)
            if info is None:
                raise KeyError(f"{self.broker.name}: symbol {sym!r} not found")
            d = info._asdict()
            out[sym] = {k: d.get(k) for k in SPEC_FIELDS}
        return out

    def m1_bars(self, symbol: str, start: datetime, end: datetime) -> pd.DataFrame:
        """M1 bars incl. ``spread`` and UTC index. See ``bars``."""
        return self.bars(symbol, start, end, "M1")

    def bars(self, symbol: str, start: datetime, end: datetime, timeframe: str = "M1"
             ) -> pd.DataFrame:
        """Bars (``M1``/``H1``/...) incl. ``spread`` and a UTC open-time index.

        ``spread`` is the per-bar value MT5 stores, in points. On Fusion Zero it behaves like the
        bar's *minimum* spread (EURUSD M1 median = 0), so it is NOT a cost estimate; use ticks.
        """
        self.mt5.symbol_select(symbol, True)
        tf = getattr(self.mt5, f"TIMEFRAME_{timeframe}")
        rates = self.mt5.copy_rates_range(symbol, tf, start, end)
        if rates is None or len(rates) == 0:
            return pd.DataFrame(columns=["open", "high", "low", "close", "tick_volume",
                                         "spread"])
        df = pd.DataFrame(rates)
        df.index = pd.DatetimeIndex(server_to_utc(df["time"], self.broker.server_time),
                                    name="ts_utc")
        return df[["open", "high", "low", "close", "tick_volume", "spread"]]

    def ticks(self, symbol: str, start: datetime, end: datetime) -> pd.DataFrame:
        """Bid/ask ticks (``COPY_TICKS_INFO``) with a UTC index from millisecond server time."""
        self.mt5.symbol_select(symbol, True)
        raw = self.mt5.copy_ticks_range(symbol, start, end, self.mt5.COPY_TICKS_INFO)
        if raw is None or len(raw) == 0:
            return pd.DataFrame(columns=["bid", "ask"])
        df = pd.DataFrame(raw)
        df.index = pd.DatetimeIndex(server_to_utc(df["time_msc"] / 1000.0,
                                                  self.broker.server_time), name="ts_utc")
        return df[["bid", "ask"]]

    def quote(self, symbol: str) -> dict | None:
        """Latest bid/ask tick for the spread logger."""
        t = self.mt5.symbol_info_tick(symbol)
        if t is None:
            return None
        return {"tick_time_server": int(t.time), "bid": float(t.bid), "ask": float(t.ask)}
