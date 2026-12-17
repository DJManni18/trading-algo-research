"""Modelled spread per instrument x New York hour-of-week: the spread table backtests will use.

Inputs: the measured demo tick profile (``spread_model.hour_of_week_profile``, mean column) and
the broker's ``spread_model`` config.

- **Measured instruments** (gold): spread = measured mean for the cell.
- **FX** (the demo quotes bid = ask): spread = base x session multiplier, and with
  ``floor_with_measured`` at least the measured mean. Outside the rollover the demo reads ~0, so
  the conservative base applies; around 17:00 NY the measured rollover widening takes over.

Cells with no measured data (e.g. gold's 17:00 NY trading halt) keep the modelled FX value, or
NaN for measured instruments (no fills possible there). News widening is applied on top of this
table at fill time once the event calendar exists (Phase 4). Commission is separate.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from tradealgo.config import BrokerSpreadModel, SessionMult


def pip_size(point: float, digits: int) -> float:
    """FX pip: 10 points on 5-digit and 3-digit (JPY) quotes, else 1 point."""
    return point * 10 if digits in (3, 5) else point


def session_multiplier(hour_ny: np.ndarray, sessions: list[SessionMult]) -> np.ndarray:
    """Multiplier per New York hour; windows may wrap past midnight. Unlisted hours = 1.0."""
    mult = np.ones(len(hour_ny))
    for s in sessions:
        if s.start_hour_ny <= s.end_hour_ny:
            sel = (hour_ny >= s.start_hour_ny) & (hour_ny < s.end_hour_ny)
        else:
            sel = (hour_ny >= s.start_hour_ny) | (hour_ny < s.end_hour_ny)
        mult = np.where(sel, s.mult, mult)
    return mult


def build_cost_profile(
    instrument: str,
    measured: pd.DataFrame,
    cfg: BrokerSpreadModel,
    point: float,
    digits: int,
) -> pd.DataFrame:
    """Full 7x24 hour-of-week table (index dow, hour in NY) with spread in price units.

    ``measured`` is an ``hour_of_week_profile`` frame (index dow, hour; column ``mean``).
    Columns: ``measured`` (demo mean), ``modelled`` (base x session, FX only), ``spread``
    (the value to use), ``source`` (which one won), ``spread_pts``.
    """
    idx = pd.MultiIndex.from_product([range(7), range(24)], names=["dow", "hour"])
    out = pd.DataFrame(index=idx)
    out["measured"] = measured["mean"].reindex(idx)
    hours = idx.get_level_values("hour").to_numpy()
    if instrument in cfg.measured:
        out["modelled"] = np.nan
        out["spread"] = out["measured"]
        out["source"] = "measured"
    else:
        if instrument not in cfg.fx_base_pips:
            raise KeyError(f"{instrument}: no fx_base_pips and not in measured")
        base = cfg.fx_base_pips[instrument] * pip_size(point, digits)
        out["modelled"] = base * session_multiplier(hours, cfg.session_multipliers)
        if cfg.floor_with_measured:
            use_meas = out["measured"].fillna(0) > out["modelled"]
            out["spread"] = np.where(use_meas, out["measured"], out["modelled"])
            out["source"] = np.where(use_meas, "measured", "modelled")
        else:
            out["spread"] = out["modelled"]
            out["source"] = "modelled"
    out["spread_pts"] = (out["spread"] / point).round(2)
    out["instrument"] = instrument
    return out
