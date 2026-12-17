"""Historical swap model: hand-computed fit, no lookahead, gold as zero-yield, stress."""

from __future__ import annotations

import pandas as pd
import pytest

from tradealgo.costs.swap import SwapModel

MONTHS = pd.date_range("2020-01-01", "2024-12-01", freq="MS")
RATES = pd.DataFrame({"USD": 5.0, "EUR": 3.0, "JPY": 0.0}, index=MONTHS)
RATES.loc["2024-06-01":, "USD"] = 1.0  # a rate cut in June 2024
PAIRS = {"EURUSD": ("EUR", "USD"), "XAUUSD": ("XAU", "USD")}
PTS = {"EURUSD": 1e-5, "XAUUSD": 0.01}
NOW = pd.Timestamp("2024-05-15", tz="UTC")  # uses April: USD 5%, EUR 3%


def _model() -> SwapModel:
    return SwapModel(RATES, PAIRS, PTS)


def test_fit_recovers_markup_and_residual_hand_computed() -> None:
    m = _model()
    price = 1.0
    k = 365 * 1e-5 / price
    # Construct broker swaps from carry -2% and markup 0.5%: long -2.5%, short +1.5%
    fit = m.fit("EURUSD", -0.025 / k, 0.015 / k, price, NOW)
    assert fit.markup == pytest.approx(0.005)
    assert fit.residual_pa == pytest.approx(0.0, abs=1e-12)
    assert fit.long_model_pts == pytest.approx(fit.long_actual_pts)


def test_residual_reports_unexplained_asymmetry() -> None:
    m = _model()
    k = 365 * 1e-5
    fit = m.fit("EURUSD", -0.023 / k, 0.015 / k, 1.0, NOW)  # long 0.2%pa better than carry says
    assert fit.residual_pa == pytest.approx(0.001)
    assert fit.within(0.005) and not fit.within(0.0005)


def test_swap_follows_previous_month_rate_no_lookahead() -> None:
    m = _model()
    m.fit("EURUSD", -0.025 / (365e-5), 0.015 / (365e-5), 1.0, NOW)
    june = pd.Timestamp("2024-06-20", tz="UTC")  # still uses May (USD 5%)
    july = pd.Timestamp("2024-07-02", tz="UTC")  # uses June (USD 1%): carry EUR-USD = +2%
    assert m.points_per_night("EURUSD", True, june, 1.0) == pytest.approx(-0.025 / 365e-5)
    assert m.points_per_night("EURUSD", True, july, 1.0) == pytest.approx(0.015 / 365e-5)


def test_gold_is_zero_yield_asset() -> None:
    m = _model()
    assert m.carry("XAUUSD", NOW) == pytest.approx(-0.05)  # 0 - USD 5%


def test_swap_stress_is_adverse_for_debits_and_credits() -> None:
    m = _model()
    m.fit("EURUSD", -0.025 / (365e-5), 0.015 / (365e-5), 1.0, NOW)
    long0 = m.points_per_night("EURUSD", True, NOW, 1.0)
    short0 = m.points_per_night("EURUSD", False, NOW, 1.0)
    assert m.points_per_night("EURUSD", True, NOW, 1.0, stress=0.5) == pytest.approx(1.5 * long0)
    assert m.points_per_night("EURUSD", False, NOW, 1.0, stress=0.5) == pytest.approx(0.5 * short0)
    assert m.points_per_night("EURUSD", True, NOW, 1.0, stress=-0.5) == pytest.approx(0.5 * long0)


def test_stale_rates_are_refused() -> None:
    m = _model()
    with pytest.raises(KeyError, match="stale"):
        m.rate("USD", pd.Timestamp("2026-01-15", tz="UTC"))
