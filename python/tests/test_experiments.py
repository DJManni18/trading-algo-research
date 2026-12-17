"""Experiment log: rows before start, failures kept, variants exclude cost/sizing/sample."""

from __future__ import annotations

from pathlib import Path

from tradealgo.experiments.log import ExperimentLog

V = {"strategy": "trend_breakout", "tf": "H1", "params": {"a": 1}}


def _start(lg: ExperimentLog, variant=V, sample="IS", cost="fusion", mode="research") -> str:
    return lg.start(hypothesis="H1", timeframe="H1", variant=variant, config={"x": cost},
                    data_start="2010", data_end="2024", sample=sample, cost_model=cost,
                    sizing_mode=mode)


def test_run_row_exists_before_finish_and_failures_count(tmp_path: Path) -> None:
    lg = ExperimentLog(tmp_path / "e.sqlite")
    rid = _start(lg)
    assert lg.count(status="running") == 1
    lg.fail(rid, "boom")
    assert lg.count(status="failed") == 1
    assert lg.variants_used() == 1


def test_cost_mode_and_sample_changes_are_not_new_variants(tmp_path: Path) -> None:
    lg = ExperimentLog(tmp_path / "e.sqlite")
    _start(lg)
    _start(lg, sample="OOS", cost="pepperstone", mode="realistic")
    assert lg.variants_used() == 1
    _start(lg, variant={**V, "params": {"a": 2}})
    assert lg.variants_used() == 2
