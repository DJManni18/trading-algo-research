"""Competing signals: deterministic priority (user decision at the Phase 3 gate).

Rule: an earlier bar close wins; at the same bar close the instrument earlier in
``risk.instrument_priority`` wins. The same inputs must always produce the same skips, however
the input mapping is ordered.
"""

from __future__ import annotations

from dataclasses import replace

import pandas as pd
from helpers import EUR, GBP, d1_from_h1, flat_costs, flat_fx, random_market

from tradealgo.backtest.event import InstrumentData, run_backtest, signal_order
from tradealgo.config import load_base
from tradealgo.strategy.trend_breakout import TrendBreakout

STRAT = TrendBreakout(trend_lookback=20, breakout_bars=24, atr_mult=3.0)
AUD = replace(EUR, instrument="AUDUSD")
SPECS = {"EURUSD": EUR, "GBPUSD": GBP, "AUDUSD": AUD}
BASE = {"EURUSD": "EUR", "GBPUSD": "GBP", "AUDUSD": "AUD"}
COLS = ["signal_time_utc", "symbol", "direction", "status", "reason_code"]


def _run(markets: dict[str, pd.DataFrame], priority: list[str]) -> pd.DataFrame:
    risk = load_base().risk.model_copy(update={"instrument_priority": priority})
    data = {n: InstrumentData(h1, d1_from_h1(h1), BASE[n], "USD", "fx")
            for n, h1 in markets.items()}
    res = run_backtest(strategy=STRAT, data=data, specs={n: SPECS[n] for n in markets},
                       costs=flat_costs(insts=tuple(markets), specs=SPECS), fx=flat_fx(),
                       risk=risk, mode="research")
    d = res.decisions
    d = d.assign(values=d["values"].map(lambda v: sorted(v.items())))
    return d.sort_values(["signal_time_utc", "symbol"]).reset_index(drop=True)


def test_signal_order_is_priority_then_alphabetical() -> None:
    pri = ["EURUSD", "USDJPY", "GBPUSD", "AUDUSD", "XAUUSD"]
    assert signal_order(["XAUUSD", "AUDUSD", "EURUSD"], pri) == ["EURUSD", "AUDUSD", "XAUUSD"]
    assert signal_order(["ZZZ", "AUDUSD", "AAA"], pri) == ["AUDUSD", "AAA", "ZZZ"]
    assert signal_order(["B", "A"], []) == ["A", "B"]


def test_configured_priority_covers_every_traded_instrument() -> None:
    from tradealgo.config import load_instruments

    pri = load_base().risk.instrument_priority
    assert sorted(pri) == sorted(load_instruments().traded)


def test_same_inputs_same_skips_whatever_the_input_order() -> None:
    mk = {n: random_market(s, days=300)[0] for n, s in
          (("EURUSD", 21), ("GBPUSD", 22), ("AUDUSD", 23))}
    pri = ["EURUSD", "GBPUSD", "AUDUSD"]
    a = _run(mk, pri)
    b = _run(dict(reversed(mk.items())), pri)
    c = _run(mk, pri)
    assert (a["reason_code"] == "RISK_LIMIT").sum() > 0, "fixture should produce exposure skips"
    pd.testing.assert_frame_equal(a[[*COLS, "values"]], b[[*COLS, "values"]])
    pd.testing.assert_frame_equal(a[[*COLS, "values"]], c[[*COLS, "values"]])


def test_tie_goes_to_the_higher_priority_instrument() -> None:
    """Three identical USD-quoted markets signal at the same bar close in the same direction.
    0.5% each against a 1.0% USD cap: the first two in priority order trade, the last is
    skipped for currency exposure. Reversing the priority reverses who is skipped."""
    h1, _ = random_market(5, days=200)
    mk = {"EURUSD": h1, "GBPUSD": h1.copy(), "AUDUSD": h1.copy()}

    def first_contest(d: pd.DataFrame) -> pd.DataFrame:
        t = d["signal_time_utc"].iloc[0]
        return d[d["signal_time_utc"] == t].set_index("symbol")["reason_code"]

    fwd = first_contest(_run(mk, ["EURUSD", "GBPUSD", "AUDUSD"]))
    rev = first_contest(_run(mk, ["AUDUSD", "GBPUSD", "EURUSD"]))
    assert fwd.to_dict() == {"EURUSD": "OK", "GBPUSD": "OK", "AUDUSD": "RISK_LIMIT"}
    assert rev.to_dict() == {"EURUSD": "RISK_LIMIT", "GBPUSD": "OK", "AUDUSD": "OK"}


def test_free_margin_counts_orders_queued_at_the_same_close() -> None:
    """Review finding: realistic-mode free margin ignored pending orders. Margin per order is set
    to ~60% of equity: the first of two simultaneous signals fits, the second must not."""
    h1, _ = random_market(5, days=200)
    mk = {"EURUSD": h1, "GBPUSD": h1.copy()}
    base = load_base().risk.model_copy(update={"instrument_priority": ["EURUSD", "GBPUSD"]})

    def run(lev: float) -> pd.DataFrame:
        risk = base.model_copy(update={"margin_leverage": {"fx": lev, "metal": lev}})
        data = {n: InstrumentData(x, d1_from_h1(x), BASE[n], "USD", "fx") for n, x in mk.items()}
        res = run_backtest(strategy=STRAT, data=data, specs={n: SPECS[n] for n in mk},
                           costs=flat_costs(insts=tuple(mk), specs=SPECS), fx=flat_fx(),
                           risk=risk, mode="realistic")
        d = res.decisions
        return d[d["signal_time_utc"] == d["signal_time_utc"].iloc[0]].set_index("symbol")

    first = run(1000.0)
    lots = first.loc["EURUSD", "values"]["lots"]
    notional_aud = lots * 100_000 * float(h1["close"].iloc[0]) * 2  # flat_fx: 1 USD = 2 AUD
    lev = notional_aud / (0.6 * 5000)  # rough: price drift is small over the fixture start
    d = run(lev)
    assert d.loc["EURUSD", "reason_code"] == "OK"
    assert d.loc["GBPUSD", "reason_code"] == "INSUFFICIENT_MARGIN"
