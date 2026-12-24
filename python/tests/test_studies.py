"""Study 2 guards (Addendum A, 2026-12-23): blindness of excursion diagnostics, cost-model
freeze blocker, unblind and holdout refusals while Fusion cost items are pending."""

from __future__ import annotations

import re

import pandas as pd
import pytest

from tradealgo.backtest.runner import BlindnessError
from tradealgo.config import REPO_ROOT
from tradealgo.studies import (
    StudyBlockedError,
    blind_trade_summary,
    excursion_diagnostics,
    load_study,
    require_cost_model_freezable,
    require_holdout_openable,
    require_unblind_allowed,
)

SECTORS = {"US500": "equity", "XAUUSD": "metals", "XTIUSD": "energy"}


@pytest.fixture
def trades() -> pd.DataFrame:
    return pd.DataFrame({"instrument": ["US500", "US500", "XAUUSD", "XTIUSD"],
                         "exit_reason": ["TRAIL_STOP", "STOP", "TRAIL_STOP", "END_OF_DATA"],
                         "mfe_r": [3.0, 0.2, 5.0, 1.0], "mae_r": [-0.4, -1.0, -0.8, -0.2],
                         "exit_excursion_r": [1.5, -1.0, 2.0, 0.5], "r": [1.4, -1.1, 1.9, 0.4]})


def test_live_s2_config_is_blind_and_blocked() -> None:
    cfg = load_study("s2")
    assert cfg.blind is True
    assert cfg.cost_model_blockers, "Fusion items pending: blockers must be listed"
    with pytest.raises(StudyBlockedError, match="cannot be frozen"):
        require_cost_model_freezable(cfg)
    with pytest.raises(BlindnessError):
        require_unblind_allowed(cfg)
    with pytest.raises(StudyBlockedError):
        require_holdout_openable(cfg)


def test_cost_blockers_alone_refuse_unblinding_even_if_blind_flag_is_off() -> None:
    cfg = load_study("s2").model_copy(update={"blind": False})
    with pytest.raises(BlindnessError, match="cost items are pending"):
        require_unblind_allowed(cfg)


def test_cost_blockers_alone_refuse_the_holdout() -> None:
    cfg = load_study("s2").model_copy(update={"holdout_open_blockers": []})
    with pytest.raises(StudyBlockedError, match="cost items pending"):
        require_holdout_openable(cfg)


def test_holdout_blockers_alone_refuse_the_holdout() -> None:
    cfg = load_study("s2").model_copy(update={"cost_model_blockers": {}})
    assert cfg.holdout_open_blockers
    with pytest.raises(StudyBlockedError):
        require_holdout_openable(cfg)


def test_guards_pass_only_when_everything_is_resolved() -> None:
    cfg = load_study("s2").model_copy(update={"blind": False, "cost_model_blockers": {},
                                              "holdout_open_blockers": []})
    require_cost_model_freezable(cfg)
    require_unblind_allowed(cfg)
    require_holdout_openable(cfg)


def test_excursion_diagnostics_refused_while_blind(trades) -> None:
    cfg = load_study("s2").model_copy(update={"cost_model_blockers": {}})
    assert cfg.blind
    with pytest.raises(BlindnessError, match="blind: true"):
        excursion_diagnostics(cfg, trades, SECTORS)


def test_excursion_diagnostics_refused_while_costs_pending(trades) -> None:
    cfg = load_study("s2").model_copy(update={"blind": False})
    with pytest.raises(BlindnessError):
        excursion_diagnostics(cfg, trades, SECTORS)


def test_excursion_diagnostics_once_unblinded(trades) -> None:
    cfg = load_study("s2").model_copy(update={"blind": False, "cost_model_blockers": {}})
    d = excursion_diagnostics(cfg, trades, SECTORS)
    assert set(d["level"]) == {"instrument", "sector", "exit_reason"}
    us = d[(d["level"] == "instrument") & (d["key"] == "US500")].iloc[0]
    assert us["n"] == 2 and us["capture_median"] == pytest.approx((0.5 - 5.0) / 2)


def test_blind_summary_has_counts_only(trades) -> None:
    out = blind_trade_summary(trades, SECTORS)
    assert out["n_trades"] == 4
    assert out["by_sector"] == {"energy": 1, "equity": 2, "metals": 1}

    assert set(out) == {"n_trades", "by_instrument", "by_sector", "by_exit_reason"}
    assert all(isinstance(v, int) for d in out.values() if isinstance(d, dict)
               for v in d.values())


def test_config_blockers_match_costs_doc() -> None:
    """Every pending item in config is marked PENDING FUSION in COSTS.md, and vice versa."""
    doc = (REPO_ROOT / "studies" / "s2_daily" / "COSTS.md").read_text("utf-8")
    pending_doc = {int(m) for m in re.findall(r"^\| (\d+) \|[^\n]*PENDING FUSION", doc, re.M)}
    assert pending_doc == set(load_study("s2").cost_model_blockers)
