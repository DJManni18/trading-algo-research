"""Research data loader with the holdout guard (docs/ARCHITECTURE.md, SUCCESS_CRITERIA.md §4).

Every backtest, sweep and validation step reads bars through ``load_bars``. The guard works on
bar **close** times, so no returned bar contains a single minute of a forbidden period:

- default (in-sample / walk-forward): bars that close at or before ``holdout_start``.
- ``holdout=True``: bars up to the end of ``holdout_end`` (inclusive date). Logged loudly. It is
  meant to be used once, at the end, after explicit approval, and is refused while
  ``holdout_open_blockers`` (the pre-holdout checklist in config) is not empty.
- after ``holdout_end``: never returned. That data is reserved for demo-forward testing.
"""

from __future__ import annotations

import logging
from pathlib import Path

import pandas as pd

from tradealgo.config import History

log = logging.getLogger(__name__)


class HoldoutError(RuntimeError):
    """Raised when a caller asks for holdout data without the explicit holdout flag."""


def holdout_bounds(history: History) -> tuple[pd.Timestamp, pd.Timestamp]:
    """(holdout start, exclusive end) as UTC timestamps. Raises if the holdout isn't locked."""
    if history.holdout_start is None or history.holdout_end is None:
        raise HoldoutError("holdout dates are not set in config/base.yaml")
    start = pd.Timestamp(history.holdout_start, tz="UTC")
    end = pd.Timestamp(history.holdout_end, tz="UTC") + pd.Timedelta(days=1)
    return start, end


def guard(bars: pd.DataFrame, history: History, holdout: bool = False,
          until: pd.Timestamp | None = None) -> pd.DataFrame:
    """Apply the holdout rules to a bar frame with a ``close_time`` column."""
    start, end = holdout_bounds(history)
    if until is not None and until > start and not holdout:
        raise HoldoutError(f"requested data until {until}, past holdout start {start}; "
                           "pass holdout=True only for the single approved holdout run")
    if holdout and history.holdout_open_blockers:
        raise HoldoutError("holdout cannot be opened; unresolved blockers in config/base.yaml: "
                           + " | ".join(history.holdout_open_blockers))
    limit = end if holdout else start
    if holdout:
        log.warning("HOLDOUT DATA LOADED (%s .. %s). This should happen once, after approval.",
                    start, end)
    out = bars[bars["close_time"] <= limit]
    if until is not None:
        out = out[out["close_time"] <= until]
    return out


def load_bars(instrument: str, tf: str, data_dir: Path, history: History,
              holdout: bool = False, until: pd.Timestamp | None = None) -> pd.DataFrame:
    """Load research bars (``data/parquet/research/<tf>/<instr>.parquet``) through the guard.

    Rows past the allowed limit are filtered at read time (Parquet row filter), so holdout bars
    never enter the process in a research load; ``guard`` then applies the full rules."""
    start, end = holdout_bounds(history)
    limit = end if holdout else start
    bars = pd.read_parquet(data_dir / "parquet" / "research" / tf / f"{instrument}.parquet",
                           filters=[("close_time", "<=", limit)])
    return guard(bars, history, holdout, until)
