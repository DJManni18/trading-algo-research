"""Phase 5 engine: legs on one H1 timeline, year schedules, per-leg add-ons, signal exits
(docs/VALIDATION_PROTOCOL.md §1, §4-§6)."""

from __future__ import annotations

import pandas as pd
import pytest
from helpers import EUR, GBP, flat_costs, flat_fx, gapless_market

from tradealgo.backtest.event import InstrumentData, Leg, run_backtest, run_legs
from tradealgo.config import load_base
from tradealgo.data.resample import resample
from tradealgo.strategy.ma_cross import MACross
from tradealgo.strategy.trend_breakout import TrendBreakout

RISK = load_base().risk
H1, H4, D1 = pd.Timedelta(hours=1), pd.Timedelta(hours=4), pd.Timedelta(days=1)
T0 = pd.Timestamp.min.tz_localize("UTC")


def _h4(h1: pd.DataFrame) -> pd.DataFrame:
    return resample(h1[["open", "high", "low", "close"]], "H4")


def _markets(days: int = 400) -> dict[str, tuple[pd.DataFrame, pd.DataFrame]]:
    return {"EURUSD": gapless_market(11, days=days), "GBPUSD": gapless_market(12, days=days)}


def _data(mk, coarse: bool = True) -> dict[str, InstrumentData]:
    return {n: InstrumentData(h1, d1, n[:3], n[3:], "fx",
                              by_tf={H4: _h4(h1), D1: d1} if coarse else {})
            for n, (h1, d1) in mk.items()}


def _kw() -> dict:
    return {"specs": {"EURUSD": EUR, "GBPUSD": GBP}, "costs": flat_costs(), "fx": flat_fx(),
            "risk": RISK, "mode": "research"}


def test_h4_leg_on_h1_timeline_matches_the_h4_engine() -> None:
    """Protocol §1 equivalence test. Gapless market and flat spreads remove the two listed
    differences (gap fills at H1 opens, per-hour spread/news spans), so decisions, entries,
    exit prices, reasons and P&L must be identical; the exit time may only move inside the
    same H4 bar."""
    mk = _markets()
    s = TrendBreakout(trend_lookback=20, breakout_bars=12, atr_mult=3.0, entry_tf="H4")
    h4data = {n: InstrumentData(_h4(h1), d1, n[:3], n[3:], "fx") for n, (h1, d1) in mk.items()}
    ref = run_backtest(strategy=s, data=h4data, tf=H4, **_kw())
    got = run_legs(legs=[Leg(s, H4)], schedule=[(T0, 0)], data=_data(mk), tf=H1, **_kw())
    assert len(ref.trades) > 20, "fixture should trade"
    dc = ["signal_time_utc", "symbol", "direction", "status", "reason_code"]
    pd.testing.assert_frame_equal(ref.decisions[dc], got.decisions[dc])
    tc = ["instrument", "direction", "signal_time", "entry_time", "entry_price",
          "initial_stop", "exit_price", "exit_reason", "lots", "net_aud", "swap_aud"]
    a = ref.trades.sort_values("entry_time").reset_index(drop=True)
    b = got.trades.sort_values("entry_time").reset_index(drop=True)
    pd.testing.assert_frame_equal(a[tc], b[tc], check_exact=False, rtol=1e-9)
    live = a.exit_reason != "END_OF_DATA"
    assert ((b.exit_time >= a.exit_time) & (b.exit_time < a.exit_time + H4))[live].all()
    # end of data: the H4 engine stamps the nominal close of the last (partial) H4 bar
    assert (b.exit_time <= a.exit_time)[~live].all()


def test_schedule_switches_new_entries_and_open_positions_keep_their_leg() -> None:
    mk = _markets()
    a = TrendBreakout(20, 24, 2.0)
    b = TrendBreakout(50, 48, 4.0)
    switch = pd.Timestamp("2021-09-01", tz="UTC")
    only_a = run_legs(legs=[Leg(a)], schedule=[(T0, 0)], data=_data(mk), **_kw())
    sched = run_legs(legs=[Leg(a), Leg(b)], schedule=[(T0, 0), (switch, 1)], data=_data(mk),
                     **_kw())
    t = sched.trades
    assert (t.loc[t.signal_time < switch, "leg"] == 0).all()
    assert (t.loc[t.signal_time >= switch, "leg"] == 1).all()
    assert (t.leg == 1).sum() > 5
    # positions opened before the switch are managed exactly as in the leg-0-only run, even
    # when they close after it (trail by their own leg); at least one must straddle the switch
    pre = ["entry_time", "exit_time", "exit_price", "exit_reason", "net_aud"]
    x = t[t.signal_time < switch][pre].reset_index(drop=True)
    y = only_a.trades[only_a.trades.signal_time < switch][pre].reset_index(drop=True)
    pd.testing.assert_frame_equal(x, y)
    assert (x.exit_time > switch).any() or len(x) == 0


def test_add_ons_apply_only_to_the_leg_that_has_them() -> None:
    mk = _markets()
    s = TrendBreakout(20, 24, 3.0)
    switch = pd.Timestamp("2021-09-01", tz="UTC")
    r = run_legs(legs=[Leg(s, friday_cutoff_ny_hour=0), Leg(s, friday_cutoff_ny_hour=None)],
                 schedule=[(T0, 0), (switch, 1)], data=_data(mk), **_kw())
    d = r.decisions
    cut = d[d.reason_code == "FRIDAY_CUTOFF"]
    assert len(cut) > 0 and (pd.to_datetime(cut.signal_time_utc) < switch).all()
    fri = pd.to_datetime(d.signal_time_utc).dt.tz_convert("America/New_York").dt.day_of_week == 4
    assert ((d.status == "EXECUTED") & fri & (pd.to_datetime(d.signal_time_utc) >= switch)).any()


def test_no_signals_before_the_first_schedule_entry() -> None:
    mk = _markets()
    start = pd.Timestamp("2021-06-01", tz="UTC")
    r = run_legs(legs=[Leg(TrendBreakout(20, 24, 3.0))], schedule=[(start, 0)], data=_data(mk),
                 **_kw())
    assert (pd.to_datetime(r.decisions.signal_time_utc) >= start).all()
    assert (r.equity[r.equity.index <= start] == RISK.account_start_aud).all()


def test_news_leg_without_calendar_is_refused() -> None:
    with pytest.raises(ValueError, match="calendar"):
        run_legs(legs=[Leg(TrendBreakout(20, 24, 3.0), news_filter=True)], schedule=[(T0, 0)],
                 data=_data(_markets(60)), **_kw())


def test_ma_cross_reverses_at_the_next_d1_open() -> None:
    """D1 leg on the H1 timeline: a cross exits the open position and enters the other way,
    both at the open of the first H1 bar after the D1 close."""
    mk = _markets(700)
    m = MACross(fast=10, slow=40)
    r = run_legs(legs=[Leg(m, D1)], schedule=[(T0, 0)], data=_data(mk), **_kw())
    t = r.trades
    rev = t[t.exit_reason == "SIGNAL_EXIT"]
    assert len(rev) >= 3
    d1_closes = set().union(*[set(d1.close_time) for _, d1 in mk.values()])
    for _, x in rev.iterrows():
        nxt = t[(t.instrument == x.instrument) & (t.entry_time == x.exit_time)]
        assert len(nxt) == 1 and nxt.direction.iloc[0] == -x.direction
        # the exit is the first H1 bar at or after the D1 close (Friday -> Sunday open)
        h1 = mk[x.instrument][0].index
        c = max(d for d in d1_closes if d <= x.exit_time)
        assert h1[h1.searchsorted(c)] == x.exit_time
    # entries only on D1 closes, never mid-day
    assert set(t.signal_time) <= d1_closes


def test_a_none_leg_ends_new_entries_but_manages_open_positions() -> None:
    mk = _markets()
    stop = pd.Timestamp("2021-08-01", tz="UTC")
    r = run_legs(legs=[Leg(TrendBreakout(20, 24, 3.0))], schedule=[(T0, 0), (stop, None)],
                 data=_data(mk), **_kw())
    assert (pd.to_datetime(r.decisions.signal_time_utc) < stop).all()
    assert (r.trades.exit_reason != "END_OF_DATA").all() or (r.trades.exit_time > stop).any()
