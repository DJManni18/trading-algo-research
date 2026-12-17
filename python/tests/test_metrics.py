"""Metrics: hand-computed drawdown and profit factor; blind mode hides performance."""

from __future__ import annotations

import pandas as pd
import pytest

from tradealgo.backtest.metrics import max_drawdown, profit_factor, summarize


def test_max_drawdown_is_peak_to_trough_of_peak() -> None:
    eq = pd.Series([100, 120, 90, 130, 117.0],
                   index=pd.date_range("2024-01-01", periods=5, freq="h", tz="UTC"))
    assert max_drawdown(eq) == pytest.approx(30 / 120)


def test_profit_factor() -> None:
    assert profit_factor(pd.Series([30.0, -10.0, 20.0, -15.0])) == pytest.approx(50 / 25)


def test_blind_summary_has_no_performance_fields() -> None:
    t = pd.DataFrame({"instrument": ["EURUSD"], "exit_reason": ["STOP"], "gap_fill": [False],
                      "holding_hours": [5.0], "r_aud": [25.0], "spread_aud": [1.0],
                      "slippage_aud": [0.5], "commission_aud": [0.3], "swap_aud": [-0.1],
                      "net_aud": [-26.0], "r": [-1.04], "pnl_price_aud": [-25.6]})
    eq = pd.Series([5000.0, 4974.0], index=pd.date_range("2024-01-01", periods=2, freq="h",
                                                         tz="UTC"))
    s = summarize(t, pd.DataFrame(), eq, {"seconds": 1.0, "bars": 2}, blind=True)
    hidden = {"profit_factor", "expectancy_R", "win_rate", "max_drawdown", "cagr",
              "sharpe_daily", "pnl_lines_aud", "by_instrument"}
    assert not hidden & set(s)
    assert s["costs"]["spread_per_trade_R"] == pytest.approx(1 / 25)
    full = summarize(t, pd.DataFrame(), eq, {"seconds": 1.0}, blind=False)
    assert full["pnl_lines_aud"]["swap"] == pytest.approx(-0.1)
