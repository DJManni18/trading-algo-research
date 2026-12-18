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
    # swap grows with nights held: a holding-time proxy, hidden when blind (gate review)
    assert "swap_per_trade_R" not in s["costs"]
    full = summarize(t, pd.DataFrame(), eq, {"seconds": 1.0}, blind=False)
    assert full["pnl_lines_aud"]["swap"] == pytest.approx(-0.1)
    assert full["costs"]["swap_per_trade_R"] == pytest.approx(-0.1 / 25)


def _trades(reasons: list[str], nets: list[float]) -> pd.DataFrame:
    n = len(reasons)
    return pd.DataFrame({"instrument": ["EURUSD"] * n, "exit_reason": reasons,
                         "gap_fill": [False] * n,
                         "holding_hours": [5.0 + 40 * (x > 0) for x in nets],
                         "r_aud": [25.0] * n, "spread_aud": [1.0] * n, "slippage_aud": [0.5] * n,
                         "commission_aud": [0.3] * n, "swap_aud": [-0.1] * n, "net_aud": nets,
                         "r": [x / 25 for x in nets], "pnl_price_aud": nets})


def test_blind_summary_is_an_allowlist_and_hides_win_rate_proxies() -> None:
    """Review finding: STOP vs TRAIL_STOP counts gave the win rate; holding time tracks it."""
    from tradealgo.backtest.metrics import BLIND_KEYS

    t = _trades(["STOP", "TRAIL_STOP", "TRAIL_STOP", "END_OF_DATA"], [-26.0, 40.0, 10.0, 5.0])
    eq = pd.Series([5000.0, 5029.0], index=pd.date_range("2024-01-01", periods=2, freq="h",
                                                         tz="UTC"))
    s = summarize(t, pd.DataFrame(), eq, {"seconds": 1.0, "bars": 2}, blind=True)
    assert set(s) <= BLIND_KEYS
    assert s["exit_reasons"] == {"STOP": 3, "END_OF_DATA": 1}
    assert "median_holding_hours" not in s
    full = summarize(t, pd.DataFrame(), eq, {"seconds": 1.0}, blind=False)
    assert full["exit_reasons"]["TRAIL_STOP"] == 2 and "median_holding_hours" in full


def test_daily_equity_has_five_fx_days_per_week() -> None:
    """Review finding: the 17:00 NY close mark belongs to the day it ends (no 'Saturday')."""
    from tradealgo.backtest.metrics import daily_equity

    ny = "America/New_York"
    opens = pd.date_range(pd.Timestamp("2024-03-17 17:00", tz=ny),  # Sun 17:00 NY (DST)
                          pd.Timestamp("2024-03-22 16:00", tz=ny), freq="h").tz_convert("UTC")
    closes = opens + pd.Timedelta(hours=1)
    eq = pd.Series(range(len(closes)), index=closes, dtype=float)
    d = daily_equity(eq)
    assert [x.isoformat() for x in d.index] == ["2024-03-18", "2024-03-19", "2024-03-20",
                                                 "2024-03-21", "2024-03-22"]
    # Tuesday's value is the mark at Tue 17:00 NY exactly
    tue_close = pd.Timestamp("2024-03-19 17:00", tz=ny).tz_convert("UTC")
    assert d.iloc[1] == eq[tue_close]
