"""SimBroker: hand-computed fills, gaps, worst-case intrabar, short stops on ask, swap, MFE."""

from __future__ import annotations

import pandas as pd
import pytest
from helpers import flat_costs, flat_fx

from tradealgo.broker.sim import Order, SimBroker

T0 = pd.Timestamp("2024-03-05 14:00", tz="UTC")  # Tue
T1 = T0 + pd.Timedelta(hours=1)
SPR, SLIP_STOP = 0.0002, 0.00002


def _broker() -> SimBroker:
    return SimBroker(flat_costs(), flat_fx(), {"EURUSD": 100_000}, {"EURUSD": "USD"},
                     balance_aud=10_000)


def _order(direction: int = 1, tp: float | None = None) -> Order:
    return Order("EURUSD", direction, 1.0, 0.0050, tp, True, 0.005, 5000, "d1", "test", T0)


def test_long_entry_and_intrabar_stop_hand_computed() -> None:
    b = _broker()
    p = b.fill_entry(_order(), T0, 1.1000)
    assert p.entry_price == pytest.approx(1.1000 + SPR + SLIP_STOP)       # 1.10022
    assert p.stop == pytest.approx(1.09522)
    assert p.risk_aud == pytest.approx(0.0050 * 100_000 * 2)              # 500 USD = A$1,000
    b.process_bar("EURUSD", T0, 1.1000, 1.1010, 1.0990, {p.pid})          # no hit
    (tr,) = b.process_bar("EURUSD", T1, 1.0990, 1.0995, 1.0950, set())
    assert tr.exit_reason == "STOP" and not tr.gap_fill
    assert tr.exit_price == pytest.approx(1.09522 - SLIP_STOP)            # 1.09520
    assert tr.pnl_price_aud == pytest.approx((1.0952 - 1.10022) * 100_000 * 2)  # -1,004
    assert tr.commission_aud == pytest.approx(4.50)
    assert tr.net_aud == pytest.approx(-1004 - 4.5)
    assert tr.r_aud == pytest.approx(1000 + 2.25)                         # R incl. entry comm.
    assert tr.r == pytest.approx(-1008.5 / 1002.25)
    assert b.balance_aud == pytest.approx(10_000 - 1008.5)
    # cost lines: spread paid at entry (long), stop-type slippage on entry and exit
    assert tr.spread_aud == pytest.approx(0.0002 * 100_000 * 2)           # A$40
    assert tr.slippage_aud == pytest.approx(2 * 0.00002 * 100_000 * 2)    # A$8
    # adding back spread and slippage gives the bid-to-bid move: (1.09522 - 1.10000) x 2e5
    assert tr.pnl_price_aud + tr.spread_aud + tr.slippage_aud == pytest.approx(-956.0)


def test_gap_through_stop_fills_at_open() -> None:
    b = _broker()
    p = b.fill_entry(_order(), T0, 1.1000)
    b.process_bar("EURUSD", T0, 1.1000, 1.1005, 1.0995, {p.pid})
    (tr,) = b.process_bar("EURUSD", T1, 1.0900, 1.0920, 1.0880, set())
    assert tr.gap_fill and tr.exit_price == pytest.approx(1.0900 - SLIP_STOP)


def test_stop_and_tp_in_same_bar_assumes_stop_first() -> None:
    b = _broker()
    p = b.fill_entry(_order(tp=0.0050), T0, 1.1000)
    (tr,) = b.process_bar("EURUSD", T0, 1.1000, 1.1060, 1.0940, {p.pid})
    assert tr.exit_reason == "STOP"


def test_tp_fills_at_limit_without_slippage() -> None:
    b = _broker()
    p = b.fill_entry(_order(tp=0.0050), T0, 1.1000)
    (tr,) = b.process_bar("EURUSD", T0, 1.1000, 1.1060, 1.0999, {p.pid})
    assert tr.exit_reason == "TP" and tr.exit_price == pytest.approx(1.10522)


def test_short_stop_is_triggered_by_ask() -> None:
    b = _broker()
    p = b.fill_entry(_order(-1), T0, 1.1000)
    assert p.entry_price == pytest.approx(1.1000 - SLIP_STOP)              # sells at bid - slip
    assert p.stop == pytest.approx(1.10498)
    # bid high 1.1048 is below the stop, but ask high 1.1050 is above it
    (tr,) = b.process_bar("EURUSD", T0, 1.1000, 1.1048, 1.0990, {p.pid})
    assert tr.exit_price == pytest.approx(1.10498 + SLIP_STOP)
    assert tr.pnl_price_aud == pytest.approx(-(1.105 - 1.09998) * 100_000 * 2)


def test_mfe_mae_and_reached_1r() -> None:
    b = _broker()
    p = b.fill_entry(_order(), T0, 1.1000)
    b.process_bar("EURUSD", T0, 1.1000, 1.1100, 1.0980, {p.pid})
    tr = b.close_at(p, T1, 1.1050, "END_OF_DATA")
    assert tr.mfe_r == pytest.approx((1.11 - 1.10022) / 0.005)
    assert tr.mae_r == pytest.approx((1.098 - 1.10022) / 0.005)
    assert tr.reached_1r


def test_swap_triple_on_wednesday_rollover_in_aud() -> None:
    b = _broker()
    p = b.fill_entry(_order(), T0, 1.1000)
    tue_roll = pd.Timestamp("2024-03-05 22:00", tz="UTC")
    wed_roll = pd.Timestamp("2024-03-06 22:00", tz="UTC")
    b.charge_rollover(tue_roll, {"EURUSD": 1.1})
    b.charge_rollover(wed_roll, {"EURUSD": 1.1})
    one = -6.88 * 1e-5 * 100_000 * 2  # USD per night -> AUD (x2)
    assert p.swap_aud == pytest.approx(one + 3 * one)
    assert p.n_rollovers == 2


def test_position_opened_after_rollover_pays_no_swap() -> None:
    b = _broker()
    p = b.fill_entry(_order(), T0, 1.1000)
    b.charge_rollover(T0 - pd.Timedelta(hours=1), {"EURUSD": 1.1})
    assert p.swap_aud == 0.0


def test_excursions_start_on_the_closing_side_not_the_fill() -> None:
    """Review finding: extreme/worst started at the ask fill (long) but were updated on bid."""
    b = _broker()
    p = b.fill_entry(_order(), T0, 1.1000)               # fill at ask+slip 1.10022
    assert p.extreme == pytest.approx(1.1000) and p.worst == pytest.approx(1.1000)
    b.process_bar("EURUSD", T0, 1.1000, 1.1001, 1.0999, {p.pid})
    assert p.extreme == pytest.approx(1.1001)            # bid high, below the ask fill
    s = b.fill_entry(_order(-1), T0, 1.1000)             # short marked on ask = bid + spread
    assert s.extreme == pytest.approx(1.1000 + SPR) and s.worst == pytest.approx(1.1000 + SPR)
