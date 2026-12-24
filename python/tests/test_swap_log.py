"""Addendum P1: the daily swap log (fake MT5 only)."""

from __future__ import annotations

from datetime import UTC, datetime
from types import SimpleNamespace as NS  # noqa: N814

import pytest

from tradealgo.data import swap_log as sl

SYMS = ["A.r", "B.r"]
THU = datetime(2027, 1, 7, 12, 5, tzinfo=UTC)


def info(bid=60.0, **kw):
    # server time = New York + 7 h: 14:04 server = 07:04 NY = 12:04 UTC in January
    t = int(datetime(2027, 1, 7, 14, 4, tzinfo=UTC).timestamp())
    return NS(**{"bid": bid, "ask": bid + 0.02, "time": t, "swap_long": 5.83,
                 "swap_short": -18.92, "swap_mode": 1, "swap_rollover3days": 5,
                 "point": 0.001, **kw})


def row(sym, now=THU):
    return sl.read_symbol(NS(symbol_info=lambda s: info()), sym, now, "ny_plus_7")


def test_reads_swaps_and_quote_together_in_utc() -> None:
    r = row("A.r")
    assert list(r) == sl.FIELDS
    assert (r["swap_long"], r["swap_short"], r["swap_mode"], r["swap_rollover3days"]) == \
        (5.83, -18.92, 1, 5)
    assert r["bid"] == 60.0 and r["quote_utc"] == "2027-01-07T12:04:00+00:00"


@pytest.mark.parametrize("bad", [None, info(bid=0.0)])
def test_no_usable_quote_is_not_logged(bad) -> None:
    assert sl.read_symbol(NS(symbol_info=lambda s: bad), "A.r", THU, "ny_plus_7") is None


def test_once_per_weekday_after_noon_utc(tmp_path) -> None:
    p = tmp_path / "x" / "swaps.csv"
    assert sl.due(p, SYMS, THU) == SYMS
    sl.append(p, [row("A.r")])
    assert sl.due(p, SYMS, THU) == ["B.r"]                      # a missing symbol is retried
    sl.append(p, [row("B.r")])
    assert sl.due(p, SYMS, THU.replace(hour=23)) == []
    assert sl.due(p, SYMS, datetime(2027, 1, 8, 11, 59, tzinfo=UTC)) == []
    assert sl.due(p, SYMS, datetime(2027, 1, 8, 12, 0, tzinfo=UTC)) == SYMS
    assert sl.due(p, SYMS, datetime(2027, 1, 9, 13, 0, tzinfo=UTC)) == []       # Saturday


@pytest.mark.parametrize("acct", [None, NS(login=2, server="S", trade_allowed=False),
                                  NS(login=1, server="Live", trade_allowed=False),
                                  NS(login=1, server="S", trade_allowed=True)])
def test_wrong_or_trading_account_is_refused(acct) -> None:
    with pytest.raises(PermissionError):
        sl.check_account(NS(account_info=lambda: acct), 1, "S")


def test_expected_read_only_account_passes() -> None:
    sl.check_account(NS(account_info=lambda: NS(login=1, server="S", trade_allowed=False)), 1,
                     "S")


def test_status_shows_last_entry_and_missed_weekdays(tmp_path) -> None:
    p = tmp_path / "swaps.csv"
    assert "no entry" in sl.last_entry(p, SYMS, THU)
    sl.append(p, [row("A.r"), row("B.r"), row("A.r", datetime(2027, 1, 11, 12, tzinfo=UTC))])
    s = sl.last_entry(p, SYMS, datetime(2027, 1, 11, 13, tzinfo=UTC))
    assert "2027-01-11T12:00:00" in s and "1 of 2" in s and "missing ['B.r']" in s
    assert "missed weekdays: ['2027-01-08']" in s
