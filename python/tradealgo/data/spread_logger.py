"""Read-only live spread logger.

Polls bid/ask for each configured symbol every ``interval_s`` seconds and appends rows to a
daily CSV (``data/spreads/<broker>/<YYYY-MM-DD>.csv``, UTC date). Over weeks this captures real
spread behaviour by session and around news, which feeds the spread model.

It never places orders. If the terminal disconnects it keeps retrying with a pause.
"""

from __future__ import annotations

import csv
import logging
import time
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path

from tradealgo.data.mt5_source import MT5Reader

log = logging.getLogger(__name__)
FIELDS = ["ts_utc", "symbol", "bid", "ask", "spread", "tick_time_server"]


def poll_once(reader: MT5Reader, symbols: list[str], now: datetime) -> list[dict]:
    """Read one quote per symbol. Skips symbols with no quote."""
    rows = []
    for sym in symbols:
        q = reader.quote(sym)
        if q is None:
            continue
        rows.append({"ts_utc": now.isoformat(timespec="seconds"), "symbol": sym,
                     "bid": q["bid"], "ask": q["ask"], "spread": round(q["ask"] - q["bid"], 10),
                     "tick_time_server": q["tick_time_server"]})
    return rows


def append_rows(out_dir: Path, rows: list[dict], now: datetime) -> Path:
    """Append rows to the CSV for ``now``'s UTC date (header written once)."""
    path = out_dir / f"{now:%Y-%m-%d}.csv"
    path.parent.mkdir(parents=True, exist_ok=True)
    new = not path.exists()
    with path.open("a", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=FIELDS)
        if new:
            w.writeheader()
        w.writerows(rows)
    return path


def run(
    reader: MT5Reader,
    symbols: list[str],
    out_dir: Path,
    interval_s: float,
    max_iterations: int | None = None,
    clock: Callable[[], datetime] = lambda: datetime.now(UTC),
    sleep: Callable[[float], None] = time.sleep,
) -> None:
    """Main loop. ``max_iterations`` is for tests; None = run until interrupted."""
    i = 0
    while max_iterations is None or i < max_iterations:
        now = clock()
        try:
            rows = poll_once(reader, symbols, now)
            if rows:
                append_rows(out_dir, rows, now)
            else:
                log.warning("no quotes received (terminal disconnected or market closed?)")
        except Exception:  # keep logging through transient terminal errors
            log.exception("poll failed; retrying")
        i += 1
        sleep(interval_s)
