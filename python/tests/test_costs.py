"""Cost model: bid-based fills, slippage by fill type, news and stress, commission, swap."""

from __future__ import annotations

import pandas as pd
import pytest

from tradealgo.config import load_broker
from tradealgo.costs.model import CostModel, FillType, Side, SymbolSpec

EUR = SymbolSpec("EURUSD", 1e-5, 5, 100_000, "USD", 0.01, 0.01, -6.88, 2.7, 3)
XAU = SymbolSpec("XAUUSD", 0.01, 2, 100, "USD", 0.01, 0.01, -57.08, 26.68, 3)


def _table() -> pd.DataFrame:
    rows = []
    for dow in range(7):
        for hour in range(24):
            rows.append({"instrument": "EURUSD", "dow": dow, "hour": hour,
                         "spread": 0.000024 * (1.5 if hour >= 19 or hour < 2 else 1.0)})
            rows.append({"instrument": "XAUUSD", "dow": dow, "hour": hour,
                         "spread": float("nan") if hour == 17 else 0.08})
    return pd.DataFrame(rows)


BROKER = load_broker("fusion")
CM = CostModel(BROKER, {"EURUSD": EUR, "XAUUSD": XAU}, _table())
T = pd.Timestamp("2024-03-06 14:00", tz="UTC")  # Wed 09:00 NY (EST; US DST starts Mar 10)


def test_buy_pays_spread_and_slippage_sell_pays_slippage_only() -> None:
    buy = CM.fill_price("EURUSD", Side.BUY, 1.10000, T, FillType.MARKET)
    sell = CM.fill_price("EURUSD", Side.SELL, 1.10000, T, FillType.MARKET)
    assert buy == pytest.approx(1.10000 + 0.000024 + 0.00001)
    assert sell == pytest.approx(1.10000 - 0.00001)


def test_stop_fills_get_double_slippage() -> None:
    assert CM.slippage("EURUSD", T, FillType.STOP) == pytest.approx(2 * 0.00001)
    assert CM.slippage("XAUUSD", T, FillType.STOP) == pytest.approx(0.10)  # 2 x $0.05


def test_spread_lookup_uses_new_york_hours() -> None:
    asia = pd.Timestamp("2024-03-06 01:00", tz="UTC")  # Tue 20:00 NY -> Asia x1.5
    assert CM.spread("EURUSD", asia) == pytest.approx(0.000036)
    halt = pd.Timestamp("2024-03-06 22:30", tz="UTC")  # 17:30 NY: gold halted
    assert pd.isna(CM.spread("XAUUSD", halt))


def test_news_multiplies_spread_and_slippage() -> None:
    cm = CostModel(BROKER, {"EURUSD": EUR}, _table(), in_news=lambda i, t, s: True)
    assert cm.spread("EURUSD", T) == pytest.approx(3 * 0.000024)
    assert cm.slippage("EURUSD", T, FillType.MARKET) == pytest.approx(3 * 0.00001)


def test_stress_multiplies_spread_slippage_and_commission_not_swap() -> None:
    cm = CostModel(BROKER, {"EURUSD": EUR}, _table(), stress=1.5)
    assert cm.spread("EURUSD", T) == pytest.approx(1.5 * 0.000024)
    assert cm.slippage("EURUSD", T, FillType.MARKET) == pytest.approx(1.5 * 0.00001)
    assert cm.commission_aud(1.0) == pytest.approx(1.5 * 2.25)
    wed = pd.Timestamp("2024-03-06 22:00", tz="UTC")
    assert cm.swap_quote_ccy("EURUSD", True, 1.0, wed) == CM.swap_quote_ccy("EURUSD", True, 1.0,
                                                                               wed)


def test_commission_per_side() -> None:
    assert CM.commission_aud(0.5) == pytest.approx(0.5 * 2.25)


def test_swap_triple_on_wednesday_rollover() -> None:
    tue = pd.Timestamp("2024-03-05 22:00", tz="UTC")  # Tue 17:00 NY (EST)
    wed = pd.Timestamp("2024-03-06 22:00", tz="UTC")  # Wed 17:00 NY
    one = -6.88 * 1e-5 * 100_000  # USD per lot per night, long
    assert CM.swap_quote_ccy("EURUSD", True, 1.0, tue) == pytest.approx(one)
    assert CM.swap_quote_ccy("EURUSD", True, 1.0, wed) == pytest.approx(3 * one)
    assert CM.swap_quote_ccy("EURUSD", False, 2.0, tue) == pytest.approx(2 * 2.7)


def test_swap_stress_on_current_points_fallback() -> None:
    cm = CostModel(BROKER, {"EURUSD": EUR}, _table(), swap_stress=0.5)
    tue = pd.Timestamp("2024-03-05 22:00", tz="UTC")
    one = -6.88 * 1e-5 * 100_000
    assert cm.swap_quote_ccy("EURUSD", True, 1.0, tue) == pytest.approx(1.5 * one)  # debit grows
    # credit shrinks
    assert cm.swap_quote_ccy("EURUSD", False, 1.0, tue) == pytest.approx(0.5 * 2.7)


def test_cost_model_uses_historical_swap_model() -> None:
    from tradealgo.costs.swap import SwapModel

    months = pd.date_range("2023-01-01", "2024-12-01", freq="MS")
    rates = pd.DataFrame({"EUR": 3.0, "USD": 5.0}, index=months)
    sm = SwapModel(rates, {"EURUSD": ("EUR", "USD")}, {"EURUSD": 1e-5})
    sm.markups["EURUSD"] = 0.005
    cm = CostModel(BROKER, {"EURUSD": EUR}, _table(), swap_model=sm)
    tue = pd.Timestamp("2024-03-05 22:00", tz="UTC")
    pts = 1.0 * (-0.02 - 0.005) / 365 / 1e-5
    assert cm.swap_quote_ccy("EURUSD", True, 1.0, tue, price=1.0) == pytest.approx(pts)
    with pytest.raises(ValueError, match="needs the price"):
        cm.swap_quote_ccy("EURUSD", True, 1.0, tue)


def test_halt_hour_uses_the_wider_neighbouring_spread_for_existing_positions() -> None:
    """Pre-unblinding audit 2026-12-18: gold's 17:00 NY cell has no quote, but HistData prints
    thin bars there in 2010-2018. Stop checks, forced closes and marks used spread 0 (favouring
    shorts); they now use the wider neighbouring hour. New entries still see NaN."""
    halt = pd.Timestamp("2024-03-06 22:30", tz="UTC")       # 17:30 NY
    assert pd.isna(CM.spread("XAUUSD", halt))
    assert CM.spread_for_marking("XAUUSD", halt) == pytest.approx(0.08)
    assert CM.spread_for_marking("EURUSD", T) == CM.spread("EURUSD", T)


def test_short_stop_in_a_halt_hour_bar_sees_the_spread() -> None:
    from helpers import flat_fx

    from tradealgo.broker.sim import Order, SimBroker

    b = SimBroker(CM, flat_fx(), {"XAUUSD": 100}, {"XAUUSD": "USD"}, balance_aud=5000)
    o = Order("XAUUSD", -1, 0.1, 5.0, None, False, 0.005, 0.0, "x", "s",
              pd.Timestamp("2024-03-06 20:00", tz="UTC"))
    p = b.fill_entry(o, pd.Timestamp("2024-03-06 21:00", tz="UTC"), 2000.0)   # 16:00 NY
    # bid high reaches stop - 0.05: hit only once the ask (bid + spread) is used
    hi = p.stop - 0.05
    closed = b.process_bar("XAUUSD", pd.Timestamp("2024-03-06 22:00", tz="UTC"),
                           2000.0, hi, 1999.0, set())
    assert len(closed) == 1 and closed[0].exit_reason == "STOP"
