"""Financing nights for D1-open fills (Addendum B3).

A position is charged at every broker rollover (end of a server day, 17:00 New York) that
falls strictly between its entry fill and its exit fill. Both fills happen at a D1 open, i.e.
just after a rollover, so: entry on server day E and exit on server day X are charged for the
rollovers that END server days E, E+1, ..., X-1. Only rollovers ending Monday..Friday exist; the
one ending the symbol's triple-swap weekday counts 3 (it covers the weekend). Weekday holidays
are charged like normal days (pessimistic until Fusion confirms, cost item 4).
"""

from __future__ import annotations

from datetime import date, timedelta

WEEKDAYS = {"Mon": 0, "Tue": 1, "Wed": 2, "Thu": 3, "Fri": 4}


def financing_nights(entry_day: date, exit_day: date, triple_weekday: str) -> int:
    """Nights of financing between a D1-open entry on ``entry_day`` and a D1-open exit on
    ``exit_day`` (server dates). ``triple_weekday`` is the server weekday whose closing
    rollover is charged three times (MT5 ``swap_rollover3days``)."""
    if exit_day <= entry_day:
        raise ValueError("exit must be on a later server day than entry")
    triple = WEEKDAYS[triple_weekday]
    nights, d = 0, entry_day
    while d < exit_day:
        if d.weekday() < 5:                      # rollover at the end of server day d
            nights += 3 if d.weekday() == triple else 1
        d += timedelta(days=1)
    return nights
