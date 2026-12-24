"""Addendum O4: past-year financing set up through config alone (outside the hash).

Where Fusion has no dated swap history, the markup is -(long swap + short swap) / 2 in annual
terms, from the same date, unless Fusion states it. ``symmetric_markup`` computes that from a
pair of swaps in either MT5 unit. The config patterns per market group (O4) are:

| Group | financing config | long rate | short rate |
|---|---|---|---|
| Fusion dated history | `annual_pct` / `points` tables + stated markups | table | table |
| XAUUSD, XAGUSD | `benchmark: USD`, m_long = m_short = m | -(b_USD + m) | b_USD - m |
| USDJPY, AUDJPY | `benchmark: <PAIR>_DIFF` (quote - base) | base - quote - m | quote - base - m |
| XTIUSD, XNGUSD, roll in swap | `annual_pct`, long = short = [-m], markups m | -m | -m |
| XTIUSD, XNGUSD, roll not in swap | `benchmark: USD`, m | -(b_USD + m) | b_USD - m |

(b = the benchmark or rate difference; signs: positive = received.)
"""

from __future__ import annotations

from typing import Literal


def symmetric_markup(swap_long: float, swap_short: float, *,
                     units: Literal["annual_pct", "points"], price: float | None = None,
                     point: float | None = None) -> float:
    """O4 markup as an annual fraction. ``annual_pct`` swaps are in per cent a year (MT5 swap
    mode 5); ``points`` swaps are points per lot unit per night (mode 1), converted with the
    price and point of the same date: points x point x 365 / price."""
    if units == "annual_pct":
        return -(swap_long + swap_short) / 2.0 / 100.0
    if not price or not point:
        raise ValueError("points swaps need the price and point of the same date")
    return -(swap_long + swap_short) / 2.0 * point * 365.0 / price
