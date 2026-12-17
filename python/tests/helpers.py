"""Shared synthetic fixtures: constant-cost models and a random-walk market with NY-close D1."""

from __future__ import annotations

import numpy as np
import pandas as pd

from tradealgo.config import load_broker
from tradealgo.costs.model import CostModel, SymbolSpec
from tradealgo.fx.convert import AudConverter

EUR = SymbolSpec("EURUSD", 1e-5, 5, 100_000, "USD", 0.01, 0.01, -6.88, 2.7, 3)
GBP = SymbolSpec("GBPUSD", 1e-5, 5, 100_000, "USD", 0.01, 0.01, -2.28, -1.91, 3)


def flat_costs(spread: float = 0.0002, insts: tuple[str, ...] = ("EURUSD", "GBPUSD"),
               specs: dict[str, SymbolSpec] | None = None) -> CostModel:
    rows = [{"instrument": i, "dow": d, "hour": h, "spread": spread}
            for i in insts for d in range(7) for h in range(24)]
    sp = specs or {"EURUSD": EUR, "GBPUSD": GBP}
    return CostModel(load_broker("fusion"), sp, pd.DataFrame(rows))


def flat_fx(audusd: float = 0.5, usdjpy: float = 100.0) -> AudConverter:
    idx = pd.DatetimeIndex([pd.Timestamp("2000-01-01", tz="UTC")])
    mk = lambda v: pd.DataFrame({"close": [v], "close_time": idx}, index=idx)  # noqa: E731
    return AudConverter(mk(audusd), mk(usdjpy))


def random_market(seed: int, start: str = "2021-01-04", days: int = 500,
                  vol: float = 0.0012, drift: float = 0.0) -> tuple[pd.DataFrame, pd.DataFrame]:
    """H1 bid bars (FX week: Sun 17:00 to Fri 17:00 NY) and D1 bars closing at 17:00 NY."""
    rng = np.random.default_rng(seed)
    idx = pd.date_range(start, periods=days * 24, freq="h", tz="UTC")
    ny = idx.tz_convert("America/New_York")
    wk = ny.day_of_week
    closed = (wk == 5) | ((wk == 4) & (ny.hour >= 17)) | ((wk == 6) & (ny.hour < 17))
    idx = idx[~closed]
    n = len(idx)
    # trending regimes so breakouts happen
    r = rng.normal(drift, vol, n) + 0.0004 * np.sin(np.arange(n) / 400.0)
    close = 1.1 * np.exp(np.cumsum(r))
    open_ = np.r_[close[0], close[:-1]] * (1 + rng.normal(0, vol / 4, n))
    hi = np.maximum(open_, close) * (1 + np.abs(rng.normal(0, vol / 2, n)))
    lo = np.minimum(open_, close) * (1 - np.abs(rng.normal(0, vol / 2, n)))
    h1 = pd.DataFrame({"open": open_, "high": hi, "low": lo, "close": close}, index=idx)
    h1.index.name = "ts_utc"
    h1["close_time"] = h1.index + pd.Timedelta(hours=1)
    return h1, d1_from_h1(h1)


def d1_from_h1(h1: pd.DataFrame) -> pd.DataFrame:
    """D1 bars on the 17:00 NY roll. ``close_time`` is the NOMINAL 17:00 NY close (as in the
    real data), so a partial day at the end of a truncated series is not yet visible."""
    fx_date = (h1.index.tz_convert("America/New_York") + pd.Timedelta(hours=7)).date
    g = h1.groupby(fx_date)
    closes = [pd.Timestamp(f"{d} 17:00", tz="America/New_York").tz_convert("UTC")
              for d in g.groups]
    d1 = pd.DataFrame({"open": g["open"].first(), "high": g["high"].max(),
                       "low": g["low"].min(), "close": g["close"].last(),
                       "close_time": closes})
    d1.index = pd.DatetimeIndex(g.apply(lambda x: x.index[0]), name="ts_utc")
    return d1


def gapless_market(seed: int, days: int = 400, wick: float = 0.0006) -> tuple[pd.DataFrame,
                                                                               pd.DataFrame]:
    """Like ``random_market`` but each open equals the previous close (no gaps)."""
    rng = np.random.default_rng(seed)
    h1, _ = random_market(seed, days=days)
    n = len(h1)
    c = 1.1 * np.exp(np.cumsum(rng.normal(0, 0.0012, n) + 0.0004 * np.sin(np.arange(n) / 400)))
    o = np.r_[c[0], c[:-1]]
    h = np.maximum(o, c) * (1 + np.abs(rng.normal(0, wick, n)))
    lo = np.minimum(o, c) * (1 - np.abs(rng.normal(0, wick, n)))
    h1 = h1.assign(open=o, high=h, low=lo, close=c)
    return h1, d1_from_h1(h1)
