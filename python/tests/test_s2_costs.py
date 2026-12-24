"""G5: placeholder costs are obviously fake and every guard refuses while Fusion items pend."""

import math

import pytest

from tradealgo.s2.costs import CostPlaceholderError, placeholder, require_real_costs, synthetic
from tradealgo.studies import (
    BlindnessError,
    StudyBlockedError,
    load_study,
    require_cost_model_freezable,
    require_holdout_openable,
    require_unblind_allowed,
)

M = ["US500", "XAUUSD"]


def test_placeholder_is_nan_and_labelled() -> None:
    c = placeholder(M)
    assert c.placeholder and "PLACEHOLDER" in c.label and "NOT FUSION" in c.label
    assert all(math.isnan(v) for v in [*c.spread_points.values(), *c.fin_long.values(),
                                        *c.commission_aud_rt.values(), c.slippage_spreads])
    with pytest.raises(CostPlaceholderError):
        require_real_costs(c)


def test_synthetic_costs_are_labelled_and_pass_the_cost_check() -> None:
    c = synthetic(M)
    assert "SYNTHETIC" in c.label
    require_real_costs(c)            # structurally complete; the study guards still apply


def test_stress_scales_spread_commission_and_markup_only() -> None:
    c = synthetic(M, spread_points=2.0, commission=1.0, fin_long=-0.06, fin_short=0.02,
                  markup=0.02).stressed(1.5)
    assert c.spread_points["US500"] == 3.0 and c.commission_aud_rt["US500"] == 1.5
    assert c.fin_long["US500"] == pytest.approx(-0.07)
    assert c.fin_short["US500"] == pytest.approx(0.01)


def test_study_guards_refuse_while_fusion_items_pending() -> None:
    cfg = load_study("s2")
    assert cfg.cost_model_blockers, "Fusion cost items must still be pending"
    with pytest.raises(StudyBlockedError):
        require_cost_model_freezable(cfg)
    with pytest.raises(BlindnessError):
        require_unblind_allowed(cfg.model_copy(update={"blind": False}))
    with pytest.raises(StudyBlockedError):
        require_holdout_openable(cfg)


def test_one_missing_spread_is_refused_as_placeholder() -> None:
    import math

    from tradealgo.s2.costs import CostPlaceholderError, require_real_costs, synthetic
    c = synthetic(["A", "B"])
    c = c.model_copy(update={"spread_points": {"A": 1.0, "B": math.nan}, "placeholder": False})
    with pytest.raises(CostPlaceholderError):
        require_real_costs(c)


def test_stress_keeps_slippage_in_spreads_and_scales_spread_once() -> None:
    from tradealgo.s2.costs import synthetic
    c = synthetic(["A"], spread_points=2.0, commission=4.0, fin_long=-0.05, fin_short=0.01,
                  markup=0.02)
    s = c.stressed(1.5)
    assert s.slippage_spreads == c.slippage_spreads == 1.0       # x k via the spread only
    assert s.spread_points["A"] == pytest.approx(3.0)
    assert s.commission_aud_rt["A"] == pytest.approx(6.0)
    assert s.fin_long["A"] == pytest.approx(-0.05 - 0.01)        # markup x 1.5: 0.5 x 0.02 more
