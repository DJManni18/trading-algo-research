"""Databento NYMEX CL/NG hourly bars for the roll adjustment (Addendum H4).

**DISABLED (Addendum I1):** Databento needs a card, and nothing in this project may cost real
money without the user's explicit approval. ``fetch`` and ``client`` refuse while
``databento_enabled`` is false in config/studies/s2/rolls.yaml. Rolls use EIA (``eia_rolls``).

Rules (H4, user 2026-12-24):
- Dataset GLBX.MDP3, schema ohlcv-1h, the nearest three contracts by expiry (continuous
  calendar symbols ``CL.c.0 .. CL.c.2``, ``NG.c.0 .. NG.c.2``), 2010-06 to 2024-12-31 only.
  Nothing from 2025 on is ever requested (``END`` is exclusive at 2025-01-01 00:00 UTC).
- The key comes from ``.env`` as ``DATABENTO_API_KEY``; it is never printed or logged.
- The total cost is quoted first; above ``MAX_COST_USD`` (US$40) nothing is downloaded.
- Historical pay-as-you-go requests only; no subscription or plan endpoint is ever called.
- The data are stored under ``data/raw/databento/`` (gitignored).
Expiry of each contract (instrument_id) is read from the data: the last server day it is the
front contract (``c.0`` rolls at expiration); contracts never front by the end are open.
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

import pandas as pd

DATASET, SCHEMA = "GLBX.MDP3", "ohlcv-1h"
START = "2010-06-06T00:00:00Z"
END = "2025-01-01T00:00:00Z"                  # exclusive: nothing from 2025 on
MAX_COST_USD = 40.0
PRODUCTS = {"XTIUSD": "CL", "XNGUSD": "NG"}
OPEN_EXPIRY = pd.Timestamp("2100-01-01").date()
MAX_STALE = pd.Timedelta(hours=3)            # oldest hourly bar accepted at a Fusion close


class DatabentoDisabledError(RuntimeError):
    """Addendum I1: Databento is switched off in config/studies/s2/rolls.yaml."""


def enabled() -> bool:
    from tradealgo.s2.rolls import load_params

    return bool(load_params().get("databento_enabled", False))


class CostTooHighError(RuntimeError):
    """The quoted cost exceeds the approved ceiling; nothing was downloaded."""


def symbols(product: str) -> list[str]:
    return [f"{product}.c.{k}" for k in range(3)]


def _key() -> str:
    from tradealgo.data.mt5_source import load_env_file  # never prints values

    load_env_file(Path(__file__).resolve().parents[3] / ".env")
    k = os.environ.get("DATABENTO_API_KEY")
    if not k:
        raise RuntimeError("DATABENTO_API_KEY is not set in .env (H4: synthetic tests only)")
    return k


def _check_range(start: str, end: str) -> None:
    if pd.Timestamp(end) > pd.Timestamp(END) or pd.Timestamp(start) < pd.Timestamp(START):
        raise ValueError(f"H4: requests must lie within {START} .. {END} (exclusive)")


def client() -> Any:
    if not enabled():
        raise DatabentoDisabledError("Databento is disabled (Addendum I1)")
    import databento as db

    return db.Historical(_key())


def quote(cl: Any, products: list[str], start: str = START, end: str = END) -> float:
    """Total quoted cost in USD of all requested products (no data is downloaded)."""
    _check_range(start, end)
    return float(sum(cl.metadata.get_cost(dataset=DATASET, symbols=symbols(p), schema=SCHEMA,
                                          stype_in="continuous", start=start, end=end)
                     for p in products))


def fetch(out_dir: Path, products: list[str] | None = None, cl: Any = None,
          start: str = START, end: str = END) -> dict[str, Any]:
    """Quote first; download only if the total is within ``max_cost``. Returns the quote and
    the files written. Raises ``CostTooHighError`` (nothing downloaded) above US$40."""
    if not enabled():
        raise DatabentoDisabledError("Databento is disabled (Addendum I1: it needs a card; no "
                                     "real-money cost without the user's explicit approval)")
    products = products or list(PRODUCTS.values())
    _check_range(start, end)
    cl = cl or client()
    cost = quote(cl, products, start, end)
    if cost > MAX_COST_USD:                       # fixed ceiling (H4); not a caller argument
        raise CostTooHighError(f"quoted US${cost:.2f} > approved US${MAX_COST_USD:.2f}; "
                               "nothing downloaded")
    out_dir.mkdir(parents=True, exist_ok=True)
    files = {}
    for p in products:
        data = cl.timeseries.get_range(dataset=DATASET, symbols=symbols(p), schema=SCHEMA,
                                       stype_in="continuous", start=start, end=end)
        df = data.to_df(map_symbols=True).reset_index()
        f = out_dir / f"{p}_ohlcv1h_c012.parquet"
        df.to_parquet(f)
        files[p] = f
    return {"quoted_usd": cost, "files": files}


def contracts_at_close(hourly: pd.DataFrame, close_utc: pd.Series, days: pd.Series,
                       max_stale: pd.Timedelta = MAX_STALE) -> pd.DataFrame:
    """Each contract's price at each Fusion close: the close of its last 1-hour bar ending at
    or before the Fusion close (bar end = ts_event + 1 h), at most ``max_stale`` old.
    ``hourly``: ts_event (UTC), instrument_id, symbol (continuous), close.
    Returns day, contract, expiry, price."""
    h = hourly.assign(end=pd.to_datetime(hourly["ts_event"], utc=True) + pd.Timedelta(hours=1))
    h = h.sort_values("end")
    fus = pd.DataFrame({"day": list(days), "t": pd.to_datetime(close_utc, utc=True)}) \
        .sort_values("t")
    out = []
    for iid, g in h.groupby("instrument_id"):
        m = pd.merge_asof(fus, g[["end", "close"]], left_on="t", right_on="end",
                          direction="backward", tolerance=max_stale).dropna(subset=["close"])
        out.append(m.assign(contract=iid)[["day", "contract", "close"]])
    px = pd.concat(out).rename(columns={"close": "price"})
    front = h[h["symbol"].str.endswith(".c.0")]
    # server day of a bar: its end minus an instant, New York + 7 h (17:00 NY boundary)
    fday = front.assign(day=((front["end"] - pd.Timedelta(microseconds=1))
                             .dt.tz_convert("America/New_York") + pd.Timedelta(hours=7)).dt.date)
    last_front = fday.groupby("instrument_id")["day"].max()
    end_day = max(days)
    exp = {c: (d if d < end_day else OPEN_EXPIRY) for c, d in last_front.items()}
    px["expiry"] = px["contract"].map(exp).fillna(OPEN_EXPIRY)
    return px[["day", "contract", "expiry", "price"]]
