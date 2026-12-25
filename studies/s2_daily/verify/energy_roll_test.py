"""Addendum Q5: do XTIUSD / XNGUSD swaps include the roll cost? (outside the hash)

Inputs
- swaps: the daily swap log (data/swaps/fusion/s2/swaps.csv), from 2027-01-04;
- contracts: data/contracts/s2/front_two.csv, typed by hand from a free public page:
  ``date,market,c1_month,c1,c2_month,c2,source`` (months as YYYY-MM; settlements of trade date
  ``date``; c1 and c2 are the nearest two contracts not yet expired on that date).

Per day: implied roll a year = (short swap - long swap) / 2, each swap converted at the quote read
with it (P2); contract gap a year = (c2 - c1) / c1 x 365 / days between the two expiries. Both are
positive when longs pay (contango).

Rule (Q5, fixed before any test day), per market: the roll counts as included if the signs match
on at least 80 % of days AND the median of the daily ratios implied / gap is within a factor of 2
(0.5 to 2). A zero gap or a zero implied roll is not a match. A swap-logged weekday without
contract prices makes the test INCOMPLETE; nothing is filled in. Fusion's direct answer overrides
the test.

PAUSED (R7): no prices are collected for now. Known weakness, for the user before any use: "nearest
two not yet expired" is the wrong pair between the end of a roll window and that contract's
expiry, when the study's windows say the price has already moved to the second contract.

Usage: .venv/Scripts/python studies/s2_daily/verify/energy_roll_test.py
"""

from __future__ import annotations

import csv
import statistics
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from financing_cases import annual

START = date(2027, 1, 4)
MARKETS = ("XTIUSD", "XNGUSD")
SIGN_SHARE, FACTOR = 0.80, 2.0


def contracts(market: str) -> list[tuple[str, date]]:
    """(delivery month, expiry), using the study's own expiry rule."""
    from tradealgo.s2.eia_rolls import business_days, expiries

    ex = expiries(market, business_days(2026, 2028), 2026, 2027)
    months = [(2026 + (i + 1) // 12, (i + 1) % 12 + 1) for i in range(len(ex))]
    return [(f"{y}-{m:02d}", e) for (y, m), e in zip(months, ex, strict=True)]


def front_two(market: str, d: date) -> list[tuple[str, date]]:
    return [c for c in contracts(market) if c[1] >= d][:2]


def implied_roll(row: dict[str, str]) -> float:
    px = (float(row["bid"]) + float(row["ask"])) / 2.0
    s, lo = (annual(float(row[k]), units="points", price=px, point=float(row["point"]))
             for k in ("swap_short", "swap_long"))
    return (s - lo) / 2.0


def gap_a_year(market: str, d: date, row: dict[str, str]) -> float:
    """Annualised gap; refuses contract months that aren't that day's front two."""
    (m1, e1), (m2, e2) = front_two(market, d)
    if (row["c1_month"], row["c2_month"]) != (m1, m2):
        raise ValueError(f"{market} {d}: front two are {m1} and {m2}, file has "
                         f"{row['c1_month']} and {row['c2_month']}")
    c1, c2 = float(row["c1"]), float(row["c2"])
    if not (c1 > 0 and c2 > 0):
        raise ValueError(f"{market} {d}: prices must be positive")
    return (c2 - c1) / c1 * 365.0 / (e2 - e1).days


def verdict(pairs: list[tuple[float, float]]) -> tuple[bool, float, float]:
    """(included, share of days with the same sign, median ratio) from (implied, gap) pairs."""
    share = sum(i * g > 0 for i, g in pairs) / len(pairs)
    med = statistics.median(i / g if g else 0.0 for i, g in pairs)
    return share >= SIGN_SHARE and 1 / FACTOR <= med <= FACTOR, share, med


def evaluate(swaps: list[dict[str, str]], prices: list[dict[str, str]], market: str,
             start: date = START) -> str:
    sw = {r["date"]: r for r in swaps
          if r["symbol"].split(".")[0] == market and date.fromisoformat(r["date"]) >= start}
    px = {r["date"]: r for r in prices if r["market"] == market}
    if not sw:
        return f"{market}: no swap days from {start} yet"
    missing = sorted(set(sw) - set(px))
    if missing:
        return f"{market}: INCOMPLETE, no contract prices for {', '.join(missing)}"
    ok, share, med = verdict([(implied_roll(sw[d]),
                               gap_a_year(market, date.fromisoformat(d), px[d]))
                              for d in sorted(sw)])
    return (f"{market}: {'INCLUDED' if ok else 'FAILED: stop and show the user'} "
            f"({len(sw)} days, same sign {share:.0%}, median ratio {med:.2f})")


def _read(p: Path) -> list[dict[str, str]]:
    if not p.exists():
        return []
    with p.open(newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def main() -> int:
    root = Path(__file__).resolve().parents[3]
    swaps = _read(root / "data" / "swaps" / "fusion" / "s2" / "swaps.csv")
    prices = _read(root / "data" / "contracts" / "s2" / "front_two.csv")
    for m in MARKETS:
        print(evaluate(swaps, prices, m))
    return 0


if __name__ == "__main__":
    sys.exit(main())
