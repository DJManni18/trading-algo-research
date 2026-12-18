"""News filter in the engine (entries only) and the news/holiday cost inputs."""

from __future__ import annotations

from datetime import date

import pandas as pd
import pytest
from helpers import EUR, d1_from_h1, flat_costs, flat_fx, random_market

from tradealgo.backtest.event import InstrumentData, run_backtest
from tradealgo.broker.sim import Order, SimBroker
from tradealgo.config import load_base, load_broker, load_news
from tradealgo.costs.model import CostModel, FillType
from tradealgo.news.calendar import NewsCalendar
from tradealgo.strategy.trend_breakout import TrendBreakout

CFG = load_news()
STRAT = TrendBreakout(trend_lookback=20, breakout_bars=24, atr_mult=3.0)
U = lambda s: pd.Timestamp(s, tz="UTC")  # noqa: E731


def _cal(events: list[tuple[str, str, pd.Timestamp, pd.Timestamp]],
         cost: tuple[int, int] = (5, 15)) -> NewsCalendar:
    df = pd.DataFrame([(n, n, c, s.date(), s, e) for n, c, s, e in events],
                      columns=["event", "name", "currency", "local_date", "start_utc", "end_utc"])
    return NewsCalendar(df, CFG.event_map, (30, 30), cost, date(2030, 1, 1))


def _run(h1: pd.DataFrame, news: NewsCalendar | None):
    data = {"EURUSD": InstrumentData(h1, d1_from_h1(h1), "EUR", "USD", "fx")}
    return run_backtest(strategy=STRAT, data=data, specs={"EURUSD": EUR},
                        costs=flat_costs(insts=("EURUSD",), specs={"EURUSD": EUR}),
                        fx=flat_fx(), risk=load_base().risk, mode="research", news=news)


def test_signal_inside_blackout_is_skipped_with_news_blackout() -> None:
    h1, _ = random_market(7, days=200)
    base = _run(h1, None)
    ex = base.decisions[base.decisions["status"] == "EXECUTED"]
    t = ex["signal_time_utc"].iloc[0]
    ev = t + pd.Timedelta(minutes=20)
    res = _run(h1, _cal([("NFP", "USD", ev, ev)]))
    d = res.decisions.set_index("signal_time_utc")
    row = d.loc[t]
    assert row["status"] == "SKIPPED" and row["reason_code"] == "NEWS_BLACKOUT"
    assert row["values"] == {"event": "NFP", "impact": "high", "minutes_from_event": -20.0}
    assert "news blackout for NFP (high), -20 min from release" in row["explanation"]
    # other-currency events don't touch EURUSD
    res2 = _run(h1, _cal([("BOJ", "JPY", ev, ev)]))
    pd.testing.assert_frame_equal(res2.decisions.drop(columns="decision_id"),
                                  base.decisions.drop(columns="decision_id"))


def test_open_positions_are_never_tightened_or_flattened() -> None:
    """Events that fall while a trade is open but away from any signal change nothing: same
    decisions, same trades (no forced exit, no stop change)."""
    h1, _ = random_market(7, days=200)
    base = _run(h1, None)
    tr = base.trades.iloc[0]
    sig = set(base.decisions["signal_time_utc"])
    mid = tr["entry_time"] + (tr["exit_time"] - tr["entry_time"]) / 2
    mid = mid.floor("h") + pd.Timedelta(minutes=30)
    assert all(abs(s - mid) > pd.Timedelta(minutes=30) for s in sig), "pick another fixture"
    res = _run(h1, _cal([("NFP", "USD", mid, mid)]))
    pd.testing.assert_frame_equal(res.trades.drop(columns="decision_id"),
                                  base.trades.drop(columns="decision_id"))
    assert (res.decisions["reason_code"] != "NEWS_BLACKOUT").all()


# --- costs -------------------------------------------------------------------------------------
def _cm(cal: NewsCalendar | None = None, holiday: bool = True) -> CostModel:
    rows = [{"instrument": "EURUSD", "dow": d, "hour": h, "spread": 0.0001}
            for d in range(7) for h in range(24)]
    return CostModel(load_broker("fusion"), {"EURUSD": EUR}, pd.DataFrame(rows),
                     in_news=cal.in_news if cal else None, holiday=holiday)


def test_stop_hit_in_the_release_bar_pays_news_cost_bar_open_entry_does_not() -> None:
    ev = U("2024-01-05 13:30")
    cm = _cm(_cal([("NFP", "USD", ev, ev)]))
    bar = U("2024-01-05 13:00")
    assert cm.spread("EURUSD", bar) == pytest.approx(0.0001)                  # entry at open
    assert cm.spread("EURUSD", bar, pd.Timedelta(hours=1)) == pytest.approx(0.0003)
    assert cm.slippage("EURUSD", bar, FillType.STOP, pd.Timedelta(hours=1)) == pytest.approx(
        3 * 2 * 1e-5)
    # through the broker: a long stopped out inside the 13:00 bar gets x3 stop slippage
    b = SimBroker(cm, flat_fx(), {"EURUSD": 100_000}, {"EURUSD": "USD"}, balance_aud=5000)
    o = Order("EURUSD", 1, 0.1, 0.0010, None, False, 0.005, 0.0, "x", "s", U("2024-01-05 12:00"))
    p = b.fill_entry(o, U("2024-01-05 12:00"), 1.1000)
    closed = b.process_bar("EURUSD", bar, 1.1000, 1.1005, 1.0980, set())
    assert len(closed) == 1
    assert closed[0].exit_price == pytest.approx(p.stop - 3 * 2 * 1e-5)


def test_holiday_doubles_spread_on_new_york_dates_24_dec_to_2_jan() -> None:
    cm, off = _cm(), _cm(holiday=False)
    ny = lambda s: pd.Timestamp(s, tz="America/New_York").tz_convert("UTC")  # noqa: E731
    for s, mult in [("2024-12-23 12:00", 1), ("2024-12-24 00:00", 2), ("2024-12-31 12:00", 2),
                    ("2025-01-02 23:59", 2), ("2025-01-03 00:00", 1), ("2024-06-24 12:00", 1)]:
        assert cm.spread("EURUSD", ny(s)) == pytest.approx(0.0001 * mult), s
        assert off.spread("EURUSD", ny(s)) == pytest.approx(0.0001)
    # New York date, not UTC: 03:00 UTC on the 24th is still the 23rd in New York
    assert cm.spread("EURUSD", U("2024-12-24 03:00")) == pytest.approx(0.0001)
    # slippage is not widened by the holiday
    assert cm.slippage("EURUSD", ny("2024-12-27 12:00"), FillType.MARKET) == pytest.approx(1e-5)


def test_holiday_and_news_stack() -> None:
    ev = pd.Timestamp("2024-12-27 08:30", tz="America/New_York").tz_convert("UTC")
    cm = _cm(_cal([("X", "USD", ev, ev)]))
    assert cm.spread("EURUSD", ev) == pytest.approx(0.0001 * 2 * 3)


def test_late_fill_after_a_data_gap_is_rechecked_at_the_actual_entry_time() -> None:
    """Gate review 2026-12-18: the blackout was only checked at the signal's bar close. After a
    gap the fill comes later; an event at the real fill time must cancel the entry."""
    h1, _ = random_market(7, days=200)
    t = _run(h1, None).decisions.query("status == 'EXECUTED'")["signal_time_utc"].iloc[0]
    gapped = h1.drop(index=[t, t + pd.Timedelta(hours=1)])      # next bar opens at t + 2h
    base = _run(gapped, None).decisions.set_index("signal_time_utc")
    assert base.loc[t, "status"] == "EXECUTED"
    ev = t + pd.Timedelta(hours=2, minutes=10)                   # 130 min after the signal
    res = _run(gapped, _cal([("NFP", "USD", ev, ev)])).decisions.set_index("signal_time_utc")
    row = res.loc[t]
    assert (row["status"], row["reason_code"]) == ("CANCELLED", "NEWS_BLACKOUT")
    assert row["values"]["minutes_from_event"] == -10.0
