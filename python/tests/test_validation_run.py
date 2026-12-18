"""End-to-end Phase 5 orchestration on a synthetic market (small grid): every step runs, the
results have the protocol's shape, the blind summary carries no outcome."""

from __future__ import annotations

import copy
from dataclasses import replace

import pytest
from helpers import random_market
from test_pipeline import GRID, INST, VC, _ctx

from tradealgo.validation import pipeline as pl
from tradealgo.validation import run as vr


@pytest.fixture(scope="module")
def out():
    ctx = _ctx({"EURUSD": random_market(41, start="2010-01-04", days=1110)[0],
                "GBPUSD": random_market(42, start="2010-01-04", days=1110)[0]})
    vc = VC | {"buy_and_hold": {"instrument": "EURUSD", "notional_x_equity": 1.0,
                                "investor_fee_annual": 0.004},
               "cost_stress": {"criterion": 1.5, "reported": [2.0]}}
    vc["add_ons"] = VC["add_ons"] | {"min_sharpe_gain": 0.10, "min_positive_years": 1}

    def stress(k: float) -> pl.Context:
        c = copy.copy(ctx.costs)
        c.stress = k
        return replace(ctx, costs=c)

    return vr.run_validation(ctx=ctx, vc=vc, grid=GRID, instruments=INST,
                             runner=lambda cfgs: pl.run_many(cfgs, 1, ctx=ctx),
                             stress_ctx=stress, random_runs=20, mc_runs=200)


def test_every_step_produces_its_output(out) -> None:
    assert out["verdict_oos"] in ("GO", "NO-GO")
    assert [c["n"] for c in out["criteria"]] == list(range(1, 9))
    assert len(out["picks"]) == 3 and out["holdout_pick"]
    assert set(out["stress"]) == {1.5, 2.0}
    s15, s20 = out["stress"][1.5], out["stress"][2.0]
    assert s20["expectancy_r"] < s15["expectancy_r"]            # more cost, less edge
    assert out["random"]["runs"] == 20 and out["monte_carlo"]["runs"] == 200
    assert out["dsr"]["n_trials"] >= len(out["heatmaps"]["H1"]) + len(out["heatmaps"]["H4"])
    bh = out["buy_and_hold"]
    for v in ("cfd", "investor"):
        assert {"total_return", "cagr", "max_drawdown", "version"} <= set(bh[v])
    assert bh["investor"]["swap_aud"] == 0 and bh["investor"]["fee_aud"] > 0
    assert bh["cfd"]["fee_aud"] == 0 and bh["cfd"]["swap_aud"] != 0
    assert "fairer" in bh and "strategy" in bh
    assert "trades" in out["ma_cross"]
    assert out["realistic"]["by_instrument"]


def test_blind_summary_has_no_outcome(out) -> None:
    b = vr.blind_summary(out)
    allowed = {"timing_s", "n_continuous_runs", "n_windows", "ma_cross_trades",
               "random_runs", "random_cells_short", "mc_runs"}
    assert set(b) == allowed
    flat = str(b)
    for word in ("sharpe", "profit", "return", "dd", "cfg", "expectancy", "pick"):
        assert word not in flat.lower()
    assert all(isinstance(v, (int, float, dict, type(None))) for v in b.values())


def test_report_renders(out) -> None:
    from tradealgo.validation import report

    h = report.render(out)
    for part in ("Criteria", "Walk-forward picks", "Deflated Sharpe", "Random entries",
                 "MA 50/200", "gold CFD (swap)", "gold investor", "fairer", "heatmaps",
                 "Realistic mode", "<svg"):
        assert part in h, part


def test_investor_fee_is_about_point_four_percent_a_year() -> None:
    """Flat price: the investor version loses ~0.4%/yr of value (plus entry/exit costs)."""
    import pandas as pd


    h1 = random_market(51, start="2014-01-06", days=740)[0]
    h1[["open", "high", "low", "close"]] = 1.1
    ctx = _ctx({"EURUSD": h1, "GBPUSD": h1})
    a = pd.Timestamp("2014-01-06", tz="UTC")
    b = pd.Timestamp("2016-01-04", tz="UTC")
    inv = vr.buy_and_hold(ctx, "EURUSD", a, b, 1.0, 0.004)
    nofee = vr.buy_and_hold(ctx, "EURUSD", a, b, 1.0, 0.0)
    years = (h1.index[h1.index < b][-1] - a).days / 365.25
    assert nofee["total_return"] - inv["total_return"] == pytest.approx(0.004 * years, rel=0.02)


def test_oos_trades_are_selected_by_signal_time_and_keep_end_of_data() -> None:
    """Gate review: which trades count as OOS (criteria 1-4, MC, random K)."""
    import pandas as pd

    from tradealgo.backtest.event import Result

    s = pd.Timestamp("2014-01-01", tz="UTC")
    t = pd.DataFrame({"signal_time": [s - pd.Timedelta(hours=1), s, s + pd.Timedelta(days=9)],
                      "exit_time": [s + pd.Timedelta(days=30), s + pd.Timedelta(hours=5),
                                    s + pd.Timedelta(days=10)],
                      "exit_reason": ["STOP", "STOP", "END_OF_DATA"]})
    res = Result(t, pd.DataFrame(), pd.Series(dtype=float), [], 0)
    got = vr.oos_trades(res, s)
    assert got["signal_time"].tolist() == [s, s + pd.Timedelta(days=9)]
    assert "END_OF_DATA" in got["exit_reason"].tolist()


def test_criteria_count_exactly_the_oos_trades(out) -> None:
    t = out["_frames"]["trades"]
    assert out["criteria"][0]["value"]["total"] == len(t)
    assert out["monte_carlo"]["runs"] == 200
