"""MFE / MAE for D1-open fills (Addendum B4, replacing the exit-bar convention of A2).

Entry fills at the open of server day E, exit at the open of server day X (X > E). The window
is the full range of days E .. X-1 plus the exit fill price; day X's high and low are excluded
(price after the exit). Prices are bid ("price only, before costs"); R = initial stop distance.
"""

from __future__ import annotations

import pandas as pd


def excursions(bars: pd.DataFrame, entry_idx: int, exit_idx: int, direction: int,
               stop_dist: float) -> dict[str, float]:
    """``bars`` is a D1 frame (open/high/low) indexed 0..n-1; ``entry_idx``/``exit_idx`` are the
    bars whose OPEN is the entry/exit fill. ``direction`` +1 long, -1 short. Returns MFE and MAE
    in R (MAE <= 0) and the exit excursion in R."""
    if exit_idx <= entry_idx or stop_dist <= 0:
        raise ValueError("need exit_idx > entry_idx and stop_dist > 0")
    entry = float(bars["open"].iloc[entry_idx])
    exit_px = float(bars["open"].iloc[exit_idx])
    hi = max(float(bars["high"].iloc[entry_idx:exit_idx].max()), exit_px)
    lo = min(float(bars["low"].iloc[entry_idx:exit_idx].min()), exit_px)
    if direction > 0:
        mfe, mae = hi - entry, lo - entry
    else:
        mfe, mae = entry - lo, entry - hi
    return {"mfe_r": mfe / stop_dist, "mae_r": mae / stop_dist,
            "exit_excursion_r": direction * (exit_px - entry) / stop_dist}
