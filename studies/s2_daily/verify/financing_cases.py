"""Addenda O4 and P: past-year financing set up through config alone (outside the hash).

Where Fusion has no dated swap history and does not state the markup:
- every market on a benchmark (indices, metals, FX, and energy when the roll is NOT in the swap)
  uses ``split_markups``: long and short separately against the benchmark on the same date
  (M3, P3), a negative markup set to 0;
- ``symmetric_markup``, -(long + short) / 2, is ONLY for XTIUSD and XNGUSD when the swap includes
  the roll cost (P3).
Points are converted with the quote read together with the swap, never another price (P2). Any
markup above 10 % a year goes to the user before use (``needs_review``). The frozen loader's
``markup_from_current`` does not set negative markups to 0, so the computed markups are entered
as ``m_long`` / ``m_short`` tables. The config patterns per market group are:

| Group | financing config | long rate | short rate |
|---|---|---|---|
| Fusion dated history | `annual_pct` / `points` tables + stated markups | table | table |
| Indices (M3) | `benchmark: <CCY>`, basis 360 for all four (FSG, Q4) | -(b + m_L) | b - m_S |
| XAUUSD, XAGUSD | `benchmark: USD`, basis 360, m_L, m_S | -(b_USD + m_L) | b_USD - m_S |
| USDJPY, AUDJPY | `benchmark: <PAIR>_DIFF`, basis 365 | base - quote - m_L | quote - base - m_S |
| XTIUSD, XNGUSD, roll in swap | `annual_pct`, long = short = [-m], markups m | -m | -m |
| XTIUSD, XNGUSD, roll not in swap | `benchmark: USD`, m_L, m_S | -(b_USD + m_L) | b_USD - m_S |

(b = the benchmark or rate difference; signs: positive = received.)
"""

from __future__ import annotations

from typing import Literal

REVIEW_ABOVE = 0.10                         # P2: a larger markup goes to the user before use


def annual(swap: float, *, units: Literal["annual_pct", "points"], basis: int = 365,
           price: float | None = None, point: float | None = None) -> float:
    """One MT5 swap as a signed annual fraction. ``annual_pct``: per cent a year (swap mode 5).
    ``points``: points per night (mode 1) x point x basis / the price read with the swap."""
    if units == "annual_pct":
        return swap / 100.0
    if not price or not point:
        raise ValueError("points swaps need the point and the price read with the swap")
    return swap * point * basis / price


def split_markups(long_rate: float, short_rate: float, benchmark: float) -> tuple[float, float]:
    """M3/P3: (m_L, m_S) = (-s_L - b, b - s_S) from annual fractions of the same date, each at
    least 0. ``benchmark`` for FX is the rate difference quote - base on a 365-day basis."""
    return max(-long_rate - benchmark, 0.0), max(benchmark - short_rate, 0.0)


def symmetric_markup(long_rate: float, short_rate: float) -> float:
    """O4/P3: -(s_L + s_S) / 2, only for energy whose swap includes the roll cost."""
    return max(-(long_rate + short_rate) / 2.0, 0.0)


def needs_review(markup: float) -> bool:
    return markup > REVIEW_ABOVE
