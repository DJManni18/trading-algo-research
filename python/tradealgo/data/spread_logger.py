"""Read-only live spread logger.

Polls bid/ask for each configured symbol every ``interval_s`` seconds and appends rows to a
daily CSV (``data/spreads/<broker>/<YYYY-MM-DD>.csv``, UTC date). Over weeks this captures real
spread behaviour by session and around news, which feeds the spread model.

It never places orders. Robustness (2026-12-17): it reconnects after repeated failed polls, logs
a heartbeat, and a watchdog exits the process if an MT5 call hangs, so a supervisor loop
(``scripts/log_spreads.cmd``) can restart it. Logs go to ``logs/log_spreads.log``.
"""

from __future__ import annotations

import csv
import json
import logging
import os
import threading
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


def write_heartbeat(path: Path, now: datetime, rows_total: int, last_row_ts: str | None) -> None:
    """Atomically replace the heartbeat file (M1): time of the latest poll, process id, rows
    written by this process, and the timestamp of the latest row written."""
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps({"ts_utc": now.isoformat(timespec="seconds"), "pid": os.getpid(),
                               "rows_total": rows_total, "last_row_ts": last_row_ts}), "utf-8")
    os.replace(tmp, path)


def acquire_lock(path: Path):
    """Single-instance lock (M1): an exclusive byte lock on ``path``, held while the process
    lives. Returns None if another process holds it."""
    import msvcrt
    path.parent.mkdir(parents=True, exist_ok=True)
    fh = path.open("a+")
    try:
        msvcrt.locking(fh.fileno(), msvcrt.LK_NBLCK, 1)
    except OSError:
        fh.close()
        return None
    return fh


class Watchdog:
    """Kills the process if the main loop stops making progress (e.g. an MT5 call hangs).

    A hung C call can't be interrupted from Python, so the only reliable recovery is to exit and
    let the supervisor (the restart loop in ``scripts/log_spreads.cmd``) start a fresh process.
    """

    def __init__(self, timeout_s: float, on_stall: Callable[[], None] | None = None) -> None:
        self.timeout_s = timeout_s
        self.on_stall = on_stall or (lambda: os._exit(3))
        self._last = time.monotonic()
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._watch, daemon=True)

    def start(self) -> Watchdog:
        self._thread.start()
        return self

    def kick(self) -> None:
        self._last = time.monotonic()

    def stop(self) -> None:
        self._stop.set()

    def _watch(self) -> None:
        while not self._stop.wait(min(5.0, self.timeout_s / 4)):
            if time.monotonic() - self._last > self.timeout_s:
                log.error("no progress for %.0f s (MT5 call hung?); exiting for restart",
                          self.timeout_s)
                self.on_stall()
                return


def run(
    reader: MT5Reader,
    symbols: list[str],
    out_dir: Path,
    interval_s: float,
    max_iterations: int | None = None,
    clock: Callable[[], datetime] = lambda: datetime.now(UTC),
    sleep: Callable[[float], None] = time.sleep,
    reconnect: Callable[[], None] | None = None,
    reconnect_after: int = 6,
    heartbeat_s: float = 600.0,
    watchdog: Watchdog | None = None,
    heartbeat_file: Path | None = None,
) -> None:
    """Main loop. ``max_iterations`` is for tests; None = run until interrupted.

    After ``reconnect_after`` consecutive polls that fail or return no quotes, ``reconnect`` is
    called (shutdown + connect). If reconnecting itself fails, the exception propagates and the
    process exits non-zero so the supervisor restarts it. A heartbeat line is logged every
    ``heartbeat_s`` seconds with the rows written since the last one.
    """
    i, failures, rows_since, last_beat = 0, 0, 0, clock()
    rows_total, last_row_ts = 0, None
    while max_iterations is None or i < max_iterations:
        now = clock()
        try:
            rows = poll_once(reader, symbols, now)
            if rows:
                append_rows(out_dir, rows, now)
                rows_since += len(rows)
                rows_total += len(rows)
                last_row_ts = rows[-1]["ts_utc"]
                failures = 0
            else:
                failures += 1
                log.warning("no quotes received (%d in a row)", failures)
        except Exception:  # keep logging through transient terminal errors
            failures += 1
            log.exception("poll failed (%d in a row)", failures)
        if failures >= reconnect_after and reconnect is not None:
            log.warning("reconnecting to the terminal after %d failed polls", failures)
            reconnect()
            failures = 0
        if (now - last_beat).total_seconds() >= heartbeat_s:
            log.info("heartbeat: %d rows written in the last %.0f s", rows_since,
                     (now - last_beat).total_seconds())
            rows_since, last_beat = 0, now
        if heartbeat_file is not None:
            try:
                write_heartbeat(heartbeat_file, now, rows_total, last_row_ts)
            except OSError:
                log.exception("heartbeat file not written")
        if watchdog is not None:
            watchdog.kick()
        i += 1
        sleep(interval_s)
