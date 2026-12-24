"""Study 2 D1 price store and guarded loader (Addendum B5).

Files: ``data/parquet/s2/d1/<NAME>.parquet``, one per market and conversion pair, one source per
market (Fusion MT5 D1; JPN225 from HistData). Columns: ``day`` (server/NY-17:00 trading date),
open, high, low, close, tick_volume, source. Bid prices.

Rules:
- Nothing after the holdout end (2026-11-30) is ever stored.
- ``load_d1`` returns data up to 2024-12-31 only. Holdout rows come back only with
  ``holdout=True`` and only once ``require_holdout_openable`` passes (all blockers cleared).
- ``holdout_counts`` reports bar counts, gaps and duplicates for the holdout period and
  nothing else (no prices, no returns).
"""

from __future__ import annotations

from datetime import date
from pathlib import Path

import pandas as pd

from tradealgo.config import load_base
from tradealgo.studies import StudyConfig, require_holdout_openable

COLUMNS = ["day", "open", "high", "low", "close", "tick_volume", "source"]


def _bounds() -> tuple[date, date]:
    h = load_base().history
    return h.holdout_start, h.holdout_end


def store_dir() -> Path:
    return load_base().paths.resolve().data_dir / "parquet" / "s2" / "d1"


def save_d1(name: str, df: pd.DataFrame, out_dir: Path | None = None) -> Path:
    """Store a D1 frame, cut at the holdout end (data after it is never stored)."""
    _, end = _bounds()
    d = df[COLUMNS].copy()
    d = d[d["day"] <= end].sort_values("day").reset_index(drop=True)
    p = (out_dir or store_dir()) / f"{name}.parquet"
    p.parent.mkdir(parents=True, exist_ok=True)
    d.to_parquet(p, index=False)
    return p


def _read(name: str, src_dir: Path | None) -> pd.DataFrame:
    d = pd.read_parquet((src_dir or store_dir()) / f"{name}.parquet")
    d["day"] = pd.to_datetime(d["day"]).dt.date
    return d


def load_d1(name: str, cfg: StudyConfig, holdout: bool = False,
            src_dir: Path | None = None) -> pd.DataFrame:
    """Guarded load. Pre-holdout only, unless ``holdout`` and every blocker is cleared."""
    start, end = _bounds()
    if holdout:
        require_holdout_openable(cfg)
    d = _read(name, src_dir)
    limit = end if holdout else start
    return d[d["day"] < limit] if not holdout else d[d["day"] <= limit]


def holdout_counts(name: str, src_dir: Path | None = None, gap_days: int = 4) -> dict[str, int]:
    """Holdout-period data quality, counts only: bars, duplicate days, gaps > ``gap_days``."""
    start, end = _bounds()
    d = _read(name, src_dir)
    days = pd.Series(sorted(x for x in d["day"] if start <= x <= end))
    gaps = pd.to_datetime(days).diff().dt.days
    return {"n_bars": len(days), "duplicate_days": int(days.duplicated().sum()),
            f"gaps_over_{gap_days}d": int((gaps > gap_days).sum())}
