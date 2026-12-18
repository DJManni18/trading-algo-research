"""End-to-end Phase 5 orchestration on a synthetic market (small grid): every step runs, the
results have the protocol's shape, the blind summary carries no outcome."""

from __future__ import annotations

import copy
from dataclasses import replace

import numpy as np
import pytest
from helpers import random_market
from test_pipeline import GRID, INST, VC, _ctx

from tradealgo.validation import pipeline as pl
from tradealgo.validation import run as vr


@pytest.fixture(scope="module")
def out():
    ctx = _ctx({"EURUSD": random_market(41, start="2010-01-04", days=1110)[0],
                "GBPUSD": random_market(42, start="2010-01-04", days=1110)[0]})
    vc = VC | {"buy_and_hold": {"instrument": "EURUSD", "notional_x_equity": 1.0},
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
    assert {"total_return", "cagr", "max_drawdown"} <= set(out["buy_and_hold"])
    assert "trades" in out["ma_cross"]
    assert out["realistic"]["by_instrument"]


def test_blind_summary_has_no_outcome(out) -> None:
    b = vr.blind_summary(out)
    allowed = {"timing_s", "n_continuous_runs", "n_windows", "n_oos_trades", "ma_cross_trades",
               "random_unique_trades", "random_runs", "random_cells_short", "mc_runs"}
    assert set(b) == allowed
    flat = str(b)
    for word in ("sharpe", "profit", "return", "dd", "cfg", "expectancy", "pick"):
        assert word not in flat.lower()
    assert all(isinstance(v, (int, float, dict, type(None))) for v in b.values())
    assert np.isfinite(b["n_oos_trades"])


def test_report_renders(out) -> None:
    from tradealgo.validation import report

    h = report.render(out)
    for part in ("Criteria", "Walk-forward picks", "Deflated Sharpe", "Random entries",
                 "MA 50/200", "Buy and hold", "heatmaps", "Realistic mode", "<svg"):
        assert part in h, part
