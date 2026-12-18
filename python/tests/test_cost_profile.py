"""Cost profile: FX base x session with a measured floor; measured instruments pass through."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from tradealgo.config import BrokerSpreadModel
from tradealgo.data.cost_profile import build_cost_profile, pip_size, session_multiplier

CFG = BrokerSpreadModel(
    fx_base_pips={"EURUSD": 0.24},
    session_multipliers=[{"name": "asia", "start_hour_ny": 19, "end_hour_ny": 2, "mult": 1.5}],
    floor_with_measured=True,
    measured=["XAUUSD"],
    news={"mult": 3.0, "before_min": 5, "after_min": 15},
    holiday={"mult": 2.0, "start": "12-24", "end": "01-02"},
    slippage_pts={"EURUSD": 1},
    stop_fill_mult=2.0,
    recalibration={"allowed": 1, "used": 0},
)


def _measured(cells: dict[tuple[int, int], float]) -> pd.DataFrame:
    idx = pd.MultiIndex.from_tuples(list(cells), names=["dow", "hour"])
    return pd.DataFrame({"mean": list(cells.values())}, index=idx)


def test_pip_size() -> None:
    assert pip_size(1e-5, 5) == pytest.approx(1e-4)
    assert pip_size(0.001, 3) == pytest.approx(0.01)
    assert pip_size(0.01, 2) == pytest.approx(0.01)


def test_session_multiplier_wraps_midnight() -> None:
    m = session_multiplier(np.array([18, 19, 23, 0, 1, 2, 10]), CFG.session_multipliers)
    assert list(m) == [1.0, 1.5, 1.5, 1.5, 1.5, 1.0, 1.0]


def test_fx_base_session_and_rollover_floor() -> None:
    meas = _measured({(1, 10): 0.0, (1, 17): 0.0007, (1, 20): 0.0})
    p = build_cost_profile("EURUSD", meas, CFG, 1e-5, 5)
    assert len(p) == 7 * 24
    assert p.loc[(1, 10), "spread_pts"] == pytest.approx(2.4)   # 0.24 pip base
    assert p.loc[(1, 20), "spread_pts"] == pytest.approx(3.6)   # Asia x1.5
    assert p.loc[(1, 17), "spread_pts"] == pytest.approx(70.0)  # measured rollover wins
    assert p.loc[(1, 17), "source"] == "measured"
    assert p.loc[(3, 12), "spread_pts"] == pytest.approx(2.4)   # no data -> modelled


def test_measured_instrument_passes_through() -> None:
    p = build_cost_profile("XAUUSD", _measured({(2, 9): 0.08}), CFG, 0.01, 2)
    assert p.loc[(2, 9), "spread_pts"] == pytest.approx(8.0)
    assert np.isnan(p.loc[(2, 17), "spread"])  # gold halt: no fills, no spread
