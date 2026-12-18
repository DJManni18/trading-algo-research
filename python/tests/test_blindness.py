"""Blindness rule (Phase 3 gate): no performance for any run until Phase 5 is approved."""

from __future__ import annotations

import pytest

from tradealgo import cli
from tradealgo.backtest.runner import BlindnessError, RunSpec, run
from tradealgo.config import load_base, load_broker, load_strategy


def test_config_is_blind_until_phase5() -> None:
    assert load_base().research.blind_until_phase5 is True


@pytest.mark.parametrize("sample", ["ENGINE_CHECK", "IS", "OOS", "WFO", "HOLDOUT"])
def test_runner_refuses_unblinded_runs(sample: str) -> None:
    spec = RunSpec(strategy=load_strategy("trend_breakout"), sample=sample)
    with pytest.raises(BlindnessError):
        run(load_base(), load_broker("fusion"), spec, blind=False, reports=False)


@pytest.mark.parametrize("sample", ["ENGINE_CHECK", "OOS"])
def test_cli_refuses_unblind(sample: str) -> None:
    with pytest.raises(SystemExit, match="refused"):
        cli.main(["backtest", "--strategy", "trend_breakout", "--sample", sample, "--unblind"])


def test_runner_refuses_parameters_outside_the_preregistered_grid() -> None:
    """Regression (2026-12-18): `--tf H4` kept the H1 default breakout_bars=48 and logged an
    off-grid variant. The runner now refuses before anything is logged."""
    from tradealgo.backtest.runner import RunSpec, run
    from tradealgo.config import load_broker, load_strategy

    base = load_base()
    s = load_strategy("trend_breakout")
    assert s.off_grid() == []
    h4 = s.model_copy(update={"entry_tf": "H4"})
    assert h4.off_grid() == ["breakout_bars=48 (grid [6, 12, 24])"]
    with pytest.raises(ValueError, match="outside the pre-registered grid"):
        run(base, load_broker("fusion"), RunSpec(strategy=h4), blind=True, reports=False)
    ok = h4.model_copy(update={"params": {**h4.params, "breakout_bars": 12}})
    assert ok.off_grid() == []
