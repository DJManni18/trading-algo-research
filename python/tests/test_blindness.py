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
