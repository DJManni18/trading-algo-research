"""Sizing: hand-computed lots in both modes, min-lot skip, margin skip, rounding down."""

from __future__ import annotations

import pytest

from tradealgo.core.decisions import ReasonCode
from tradealgo.costs.model import SymbolSpec
from tradealgo.risk.sizing import margin_per_lot_aud, size_position

EUR = SymbolSpec("EURUSD", 1e-5, 5, 100_000, "USD", 0.01, 0.01, 0, 0, 3)
XAU = SymbolSpec("XAUUSD", 0.01, 2, 100, "USD", 0.01, 0.01, 0, 0, 3)
AUD_PER_USD = 1 / 0.64


def _eur(mode: str, stop_pips: float, free: float = 1e9):
    # 1 point on 1 lot EURUSD = 1 USD = 1/0.64 AUD
    return size_position(mode=mode, equity_aud=5000, risk_frac=0.005, stop_dist=stop_pips * 1e-4,
                         aud_per_point_per_lot=AUD_PER_USD, spec=EUR,
                         margin_per_lot_aud=5576.0, free_margin_aud=free)


def test_research_mode_is_exact_fractional() -> None:
    r = _eur("research", 25)
    # A$25 / (250 pts x 1.5625 AUD) = 0.064 lots
    assert r.lots == pytest.approx(0.064)
    assert r.risk_aud == pytest.approx(25.0)


def test_realistic_rounds_down_to_step() -> None:
    r = _eur("realistic", 25)
    assert r.lots == pytest.approx(0.06)
    assert r.risk_aud == pytest.approx(0.06 * 250 * AUD_PER_USD)
    assert r.risk_aud < 25.0


def test_gold_below_min_lot_is_skipped_with_account_needed() -> None:
    # $40 stop on gold: 4000 pts x (100 x 0.01 USD = 1 USD/pt/lot) -> A$6,250 per lot
    r = size_position(mode="realistic", equity_aud=5000, risk_frac=0.005, stop_dist=40.0,
                      aud_per_point_per_lot=AUD_PER_USD, spec=XAU, margin_per_lot_aud=28_700,
                      free_margin_aud=1e9)
    assert r.reason is ReasonCode.BELOW_MIN_LOT
    assert r.values["min_lot_risk_aud"] == pytest.approx(62.5)
    assert r.values["account_needed_aud"] == pytest.approx(12_500)
    # research mode still takes it (fractional)
    rr = size_position(mode="research", equity_aud=5000, risk_frac=0.005, stop_dist=40.0,
                       aud_per_point_per_lot=AUD_PER_USD, spec=XAU, margin_per_lot_aud=28_700,
                       free_margin_aud=1e9)
    assert rr.ok and rr.lots == pytest.approx(0.004)


def test_insufficient_margin_skips_in_realistic_mode() -> None:
    r = _eur("realistic", 5, free=1000.0)  # 0.32 lots -> margin A$1,784 > A$1,000
    assert r.reason is ReasonCode.INSUFFICIENT_MARGIN
    assert r.values["margin_required_aud"] == pytest.approx(0.32 * 5576.0)


def test_bad_stop_raises() -> None:
    with pytest.raises(ValueError):
        _eur("research", 0)


def test_margin_per_lot_matches_mt5_measurement() -> None:
    # MT5 order_calc_margin 2026-12-17: EURUSD ask 1.06766, AUDUSD ~0.63946 -> A$5,576.56 at 1:30
    m = margin_per_lot_aud(100_000, 1.06766, 1 / 0.63946, 30)
    assert m == pytest.approx(5576.56, rel=2e-3)


def test_missing_fx_rate_raises_instead_of_nan_lots() -> None:
    """Review finding: NaN conversion (before the first AUDUSD close) gave NaN lots."""
    import math

    from tradealgo.risk.sizing import size_position

    with pytest.raises(ValueError, match="AUD conversion"):
        size_position(mode="research", equity_aud=5000, risk_frac=0.005, stop_dist=0.005,
                      aud_per_point_per_lot=math.nan, spec=EUR, margin_per_lot_aud=100,
                      free_margin_aud=5000)
