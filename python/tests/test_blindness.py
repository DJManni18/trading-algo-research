"""Blindness rule (Phase 3 gate): no performance for any run until Phase 5 is approved."""

from __future__ import annotations

import pytest

from tradealgo import cli
from tradealgo.backtest.runner import BlindnessError, RunSpec, run
from tradealgo.config import load_base, load_broker, load_strategy


@pytest.fixture
def blind_base(monkeypatch):
    """The real base config with the blind flag set, independent of config/base.yaml.

    The user unblinded for the single Phase 5 run (commit eca2678), so these guard tests no
    longer read the live flag: they set it here and check that the guards still refuse."""
    real = load_base()
    base = real.model_copy(update={"research": real.research.model_copy(
        update={"blind_until_phase5": True})})
    import tradealgo.config as config_module

    def fake(*a, **k):
        return base

    monkeypatch.setattr(cli, "load_base", fake)
    monkeypatch.setattr(config_module, "load_base", fake)   # for imports inside functions
    return base


def test_config_declares_the_blind_flag() -> None:
    assert isinstance(load_base().research.blind_until_phase5, bool)


@pytest.mark.parametrize("sample", ["ENGINE_CHECK", "IS", "OOS", "WFO", "HOLDOUT"])
def test_runner_refuses_unblinded_runs(sample: str, blind_base) -> None:
    spec = RunSpec(strategy=load_strategy("trend_breakout"), sample=sample)
    with pytest.raises(BlindnessError):
        run(blind_base, load_broker("fusion"), spec, blind=False, reports=False)


@pytest.mark.parametrize("sample", ["ENGINE_CHECK", "OOS"])
def test_cli_refuses_unblind(sample: str, blind_base) -> None:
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


def test_preregistered_grid_in_config_matches_hypotheses_doc() -> None:
    """Gate review 2026-12-18: the config copy of the frozen grid is checked against the doc."""
    import re

    from tradealgo.config import REPO_ROOT

    doc = (REPO_ROOT / "docs" / "HYPOTHESES.md").read_text("utf-8")
    sets = lambda s: [float(x) for x in s.split(",")]  # noqa: E731
    tl = sets(re.search(r"`trend_lookback` ∈ \{([^}]*)\}", doc).group(1))
    am = sets(re.search(r"`atr_mult` ∈ \{([^}]*)\}", doc).group(1))
    h1 = sets(re.search(r"H1 \{([^}]*)\} bars", doc).group(1))
    h4 = sets(re.search(r"H4 \{([^}]*)\} bars", doc).group(1))
    g = load_strategy("trend_breakout").grid
    for tf, bo in (("H1", h1), ("H4", h4)):
        assert [float(x) for x in g[tf]["trend_lookback"]] == tl
        assert [float(x) for x in g[tf]["atr_mult"]] == am
        assert [float(x) for x in g[tf]["breakout_bars"]] == bo


def test_blind_decision_files_hold_no_equity_derived_values() -> None:
    """Gate review 2026-12-18: risk_aud = 0.5% of equity in research mode, so blind decision
    files could rebuild the equity curve. Only BLIND_VALUE_KEYS survive; no explanation text."""
    import pandas as pd

    from tradealgo.backtest.metrics import BLIND_VALUE_KEYS, blind_decisions

    d = pd.DataFrame({"reason_code": ["OK", "RISK_LIMIT", "INSUFFICIENT_MARGIN", "NEWS_BLACKOUT"],
                      "values": [{"lots": 0.31, "risk_aud": 25.4, "stop_dist": 0.004},
                                 {"limit": "daily_loss", "current": "1.90%", "max": "2%"},
                                 {"lots": 1.0, "margin_required_aud": 9.0,
                                  "free_margin_aud": 4000.0},
                                 {"event": "NFP", "impact": "high", "minutes_from_event": -5.0}],
                      "explanation": ["Order placed: long 0.31 lots at risk A$25.40."] * 4})
    out = blind_decisions(d)
    assert all(set(v) <= BLIND_VALUE_KEYS for v in out["values"])
    assert out["values"].iloc[0] == {"stop_dist": 0.004}
    assert out["values"].iloc[1] == {"limit": "daily_loss", "max": "2%"}
    assert out["values"].iloc[3] == d["values"].iloc[3]
    assert list(out["explanation"]) == list(d["reason_code"])
    assert d["values"].iloc[0]["risk_aud"] == 25.4        # input untouched


def test_full_validation_is_refused_while_blind(monkeypatch, blind_base) -> None:
    """Phase 5: `tradealgo validate` computes outcomes; refused before any data is loaded."""
    from tradealgo.validation import pipeline

    assert cli.load_base().research.blind_until_phase5

    def boom(*a, **k):
        raise AssertionError("data must not be loaded while blind")

    monkeypatch.setattr(pipeline, "load_real_context", boom)
    assert cli.main(["validate"]) == 2
