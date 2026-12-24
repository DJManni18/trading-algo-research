"""Daily MT5 swap log (Study 2 Addendum P1; read-only, outside the code hash).

Once each weekday (UTC date) it records, per symbol: swap long, swap short, swap mode, the
triple-swap day, point, bid, ask and time. All of them come from one ``symbol_info`` call, so a
points swap can always be converted at the quote read with it (P2).

``log_once`` is a one-shot, idempotent step. The scheduled task ``tradealgo s2 swap logger``
(``scripts/register_s2_swap_task.ps1``) calls it every 15 minutes; it writes the first time it
succeeds at or after 12:00 UTC and does nothing for the rest of that day. A fixed time keeps
the days comparable and away from the 17:00 New York rollover.

It is separate from the spread logger and cannot disturb it: it never starts, stops or logs in
to the terminal. It attaches to the running one and refuses if the account is not the expected
read-only one. It never places orders.
"""

from __future__ import annotations

import csv
import logging
import os
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pandas as pd

log = logging.getLogger(__name__)
FIRST_HOUR_UTC = 12
FIELDS = ["date", "read_utc", "symbol", "swap_long", "swap_short", "swap_mode",
          "swap_rollover3days", "point", "bid", "ask", "quote_utc"]


def read_rows(path: Path) -> list[dict[str, str]]:
    if not path.exists():
        return []
    with path.open(newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def due(path: Path, symbols: list[str], now: datetime) -> list[str]:
    """Symbols still to be read for ``now``'s UTC date (none at weekends or before 12:00)."""
    if now.weekday() >= 5 or now.hour < FIRST_HOUR_UTC:
        return []
    done = {r["symbol"] for r in read_rows(path) if r["date"] == str(now.date())}
    return [s for s in symbols if s not in done]


def read_symbol(mt5: Any, symbol: str, now: datetime, server_rule: str | int
                ) -> dict[str, Any] | None:
    """One symbol's swap terms and quote, or None if MT5 has no usable quote."""
    from tradealgo.data.mt5_source import server_to_utc

    i = mt5.symbol_info(symbol)
    if i is None or not i.bid > 0 or not i.ask > 0:
        return None
    quote = server_to_utc(pd.Series([int(i.time)]), server_rule)[0]
    return {"date": str(now.date()), "read_utc": now.isoformat(timespec="seconds"),
            "symbol": symbol, "swap_long": float(i.swap_long), "swap_short": float(i.swap_short),
            "swap_mode": int(i.swap_mode), "swap_rollover3days": int(i.swap_rollover3days),
            "point": float(i.point), "bid": float(i.bid), "ask": float(i.ask),
            "quote_utc": quote.isoformat()}


def append(path: Path, rows: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    new = not path.exists()
    with path.open("a", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=FIELDS)
        if new:
            w.writeheader()
        w.writerows(rows)


def check_account(mt5: Any, login: int, server: str) -> None:
    """Refuse unless the terminal holds the expected account and that account cannot trade."""
    a = mt5.account_info()
    if a is None or int(a.login) != login or a.server != server:
        raise PermissionError("the running terminal is not on the expected account")
    if a.trade_allowed:
        raise PermissionError("the account has trading enabled; the investor login is required")


def log_path(broker: str, study: str) -> Path:
    from tradealgo.config import load_base
    return load_base().paths.resolve().data_dir / "swaps" / broker / study / "swaps.csv"


def log_once(broker: str, study: str, now: datetime | None = None) -> int:
    """Read whatever is still due today. 0 = nothing due or all read; 1 = try again later."""
    from tradealgo.config import REPO_ROOT, load_broker
    from tradealgo.data.logger_supervisor import processes, terminal_running
    from tradealgo.data.mt5_source import credentials_from_env, load_env_file
    from tradealgo.data.spread_logger import acquire_lock
    from tradealgo.studies import load_study

    now = now or datetime.now(UTC)
    path = log_path(broker, study)
    symbols = list(load_study(study).symbols.values())
    if not due(path, symbols, now):
        return 0
    lock = acquire_lock(REPO_ROOT / "logs" / f"log_swaps_{broker}_{study}.lock")
    if lock is None:
        return 0
    try:
        want = due(path, symbols, now)                   # again, now that the lock is held
        load_env_file(REPO_ROOT / ".env")
        cfg = load_broker(broker)
        creds = credentials_from_env(cfg.env_prefix)
        if not terminal_running(processes(), creds.path):
            log.warning("MT5 terminal not running (the spread supervisor starts it); later")
            return 1
        import MetaTrader5 as mt5  # noqa: N813
        if not mt5.initialize(path=creds.path):          # attach only: no login is sent
            log.warning("MT5 attach failed: %s", mt5.last_error())
            return 1
        try:
            check_account(mt5, creds.login, creds.server)
            got = [read_symbol(mt5, s, now, cfg.server_time) for s in want]
        finally:
            mt5.shutdown()                               # closes this process's link only
        rows = [r for r in got if r is not None]
        append(path, rows)
        missing = [s for s, r in zip(want, got, strict=True) if r is None]
        log.info("swap log %s: %d symbols written, missing %s", now.date(), len(rows),
                 missing or "none")
        return 1 if missing else 0
    finally:
        lock.close()


def last_entry(path: Path, symbols: list[str], now: datetime) -> str:
    """Status lines: the last logged day, its coverage and values, and missed weekdays."""
    rows = read_rows(path)
    if not rows:
        return "swap log: no entry yet"
    last = max(r["date"] for r in rows)
    day = [r for r in rows if r["date"] == last]
    dates = {r["date"] for r in rows}
    end = pd.Timestamp(now.date()) - pd.Timedelta(days=1)
    missed = [str(d.date()) for d in pd.bdate_range(min(dates), end)
              if str(d.date()) not in dates]
    absent = [s for s in symbols if s not in {r["symbol"] for r in day}]
    lines = [f"swap log: last entry {max(r['read_utc'] for r in day)}, {len(day)} of "
             f"{len(symbols)} symbols{f' (missing {absent})' if absent else ''}; "
             f"{len(dates)} day(s) logged; missed weekdays: {missed or 'none'}"]
    lines += [f"  {r['symbol']:10s} L {float(r['swap_long']):9.2f}  S "
              f"{float(r['swap_short']):9.2f}  mode {r['swap_mode']}  triple day "
              f"{r['swap_rollover3days']}  bid {r['bid']}  ask {r['ask']}" for r in day]
    return "\n".join(lines)


def report(broker: str, study: str) -> str:
    from tradealgo.studies import load_study
    return last_entry(log_path(broker, study), list(load_study(study).symbols.values()),
                      datetime.now(UTC))


def main(broker: str, study: str) -> int:
    from logging.handlers import RotatingFileHandler

    from tradealgo.config import REPO_ROOT

    fh = RotatingFileHandler(REPO_ROOT / "logs" / f"log_swaps_{broker}_{study}.log",
                             maxBytes=1_000_000, backupCount=2, encoding="utf-8")
    fh.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
    logging.getLogger().addHandler(fh)
    logging.getLogger().setLevel(logging.INFO)
    try:
        return log_once(broker, study)
    except Exception:
        log.exception("swap log failed (pid %d)", os.getpid())
        return 1
