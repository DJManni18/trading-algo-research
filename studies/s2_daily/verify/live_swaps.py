"""Addendum R3: extra swap cost when live is dearer than demo (outside the hash).

The user reads Fusion's public swap calculator on 28 December, 4 January and 1 February. They
are typed by hand into ``data/swaps/fusion/s2/live_readings.csv``:
``read_utc,symbol,swap_long,swap_short,units,source`` with ``units`` = points or annual_pct, the
same units as the demo swap (MT5 swap mode 1 or 5). Positive = received, as in MT5.

Rule, per market and side:
- each live reading is compared with the demo entry closest in time (daily swap log);
- extra cost = demo - live (positive when live costs more), as an annual fraction. Points are
  converted at the quote stored with that demo entry (P2), on the market's own day basis;
- the median of the three extra costs is added to that side's markup if it is positive;
  otherwise nothing changes.
Until all three readings hold all ten markets, there is no result: items 3 and 12 stay
provisional.

Usage: .venv/Scripts/python studies/s2_daily/verify/live_swaps.py
"""

from __future__ import annotations

import csv
import math
import statistics
import sys
from datetime import date, datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from financing_cases import annual, needs_review

READINGS = (date(2026, 12, 28), date(2027, 1, 4), date(2027, 2, 1))
UNITS = {"1": "points", "5": "annual_pct"}
# Day basis of each market's markup. Energy: 365 if the roll is in the swap; the benchmark
# pattern (360) otherwise (item 11).
BASIS = {"US500": 360, "EUSTX50": 360, "HK50": 360, "JPN225": 360, "XAUUSD": 360, "XAGUSD": 360,
         "XTIUSD": 365, "XNGUSD": 365, "USDJPY": 365, "AUDJPY": 365}
Row = dict[str, str]


def _when(row: Row) -> datetime:
    t = datetime.fromisoformat(row["read_utc"])
    if t.tzinfo is None:
        raise ValueError(f"{row['symbol']}: read_utc {row['read_utc']} needs a UTC offset")
    return t


def closest(live: Row, demo: list[Row]) -> Row:
    same = [r for r in demo if r["symbol"] == live["symbol"]]
    if not same:
        raise ValueError(f"{live['symbol']}: not in the demo swap log")
    return min(same, key=lambda r: abs(_when(r) - _when(live)))


def extra(live: Row, demo: Row, side: str) -> float:
    """demo - live as an annual fraction: positive when live costs more."""
    if live["units"] != UNITS.get(demo["swap_mode"]):
        raise ValueError(f"{live['symbol']}: live is in {live['units']}, demo swap mode is "
                         f"{demo['swap_mode']}")
    diff = float(demo[f"swap_{side}"]) - float(live[f"swap_{side}"])
    if not math.isfinite(diff):
        raise ValueError(f"{live['symbol']} {side}: not a number")
    if live["units"] == "annual_pct":
        return annual(diff, units="annual_pct")
    return annual(diff, units="points", basis=BASIS[live["symbol"].split(".")[0]],
                  price=(float(demo["bid"]) + float(demo["ask"])) / 2.0,
                  point=float(demo["point"]))


def missing(live: list[Row]) -> list[str]:
    have = [(_when(r).date(), r["symbol"].split(".")[0]) for r in live]
    twice = sorted({k for k in have if have.count(k) > 1})
    odd = sorted({d for d, _ in have} - set(READINGS))
    if twice or odd:
        raise ValueError(f"repeated readings {twice}, dates outside R3 {odd}")
    return [f"{d} {m}" for d in READINGS for m in BASIS if (d, m) not in have]


def markup_additions(live: list[Row], demo: list[Row]) -> dict[tuple[str, str], float]:
    """(market, side) -> annual fraction to add to its markup (0 = no change)."""
    gone = missing(live)
    if gone:
        raise LookupError(f"PROVISIONAL: {len(gone)} of {len(READINGS) * len(BASIS)} live "
                          f"readings missing, first {gone[0]}")
    out = {}
    for m in BASIS:
        rows = [r for r in live if r["symbol"].split(".")[0] == m]
        for side in ("long", "short"):
            med = statistics.median(extra(r, closest(r, demo), side) for r in rows)
            out[m, side] = max(med, 0.0)
    return out


def _read(p: Path) -> list[Row]:
    if not p.exists():
        return []
    with p.open(newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def main() -> int:
    folder = Path(__file__).resolve().parents[3] / "data" / "swaps" / "fusion" / "s2"
    live, demo = _read(folder / "live_readings.csv"), _read(folder / "swaps.csv")
    for r in live:
        d = closest(r, demo)
        hours = abs(_when(d) - _when(r)).total_seconds() / 3600
        print(f"{r['read_utc']} {r['symbol']:10s} extra long {extra(r, d, 'long'):+.2%} short "
              f"{extra(r, d, 'short'):+.2%} a year (demo entry {hours:.1f} h away)")
    try:
        for (m, side), v in markup_additions(live, demo).items():
            print(f"{m} {side}: add {v:.4%} a year{'  REVIEW' if needs_review(v) else ''}")
    except LookupError as e:
        print(e)
    return 0


if __name__ == "__main__":
    sys.exit(main())
