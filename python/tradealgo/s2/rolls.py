"""Contract-roll adjustment for XTIUSD and XNGUSD (pre-registration G1, Addendum H4).

**Addendum I1/I2:** the daily-weight estimator (``estimate``, ``offsets``) is NOT used: no
Databento data, and fitting daily weights on EIA would remove the 14:30 vs 17:00 timing noise
as if it were roll gap. Rolls come from ``eia_rolls`` windows; ``offsets_from_removed`` and
``load_params`` here are shared.

Principle: a position earns the return of the contract held; the gap between contracts is
never P&L. Fusion's price is read as a blend of two futures contracts A (nearer) and B (next),
both priced at Fusion's own close time:

    F_t ~ (1 - w_t) A_t + w_t B_t,   w_t = clip((F_t - A_t) / (B_t - A_t), 0, 1)

Then F's daily change = (1 - w_{t-1}) dA + w_{t-1} dB + dw_t (B_t - A_t). The last term is the
roll, so the amount removed each day is ``dw_t x gap_t``. The adjusted series is
F_t - (cumulative removed), back-adjusted so the last bar equals Fusion's own price. Signals,
ATR and stops use it; P&L is its change, so it excludes the gap (engine ``MarketBars.offsets``).

- w is held at its previous value when |gap| is below ``min_gap_atr`` x ATR (not measurable)
  or a contract price is missing that day.
- A cycle (pair A, B) completes when w >= ``done_w`` on ``done_days`` consecutive measurable
  days (w is then snapped to 1), or when A has expired (the rest of the gap is removed at the
  last gap seen). The pair then moves on to (B, C).
- A cycle's roll window runs from its first day with w > ``open_w`` (0: the first day w leaves
  0, H4) to its completion day. Parameters: config/studies/s2/rolls.yaml.
  H4 stress variants place each cycle's whole removed amount on the window's first day or on
  its last day (GO must hold under both).
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd
import yaml

ROLLS_YAML = Path(__file__).resolve().parents[3] / "config" / "studies" / "s2" / "rolls.yaml"


def load_params(path: Path = ROLLS_YAML) -> dict[str, float]:
    """Roll-estimator parameters (config/studies/s2/rolls.yaml; no numbers in code)."""
    return yaml.safe_load(path.read_text("utf-8"))


@dataclass
class RollEstimate:
    daily: pd.DataFrame        # day, a, b, w, gap, removed, cycle
    cycles: pd.DataFrame       # cycle, a, b, window_first, window_last, total_removed, how


def estimate(fusion_close: pd.Series, atr: pd.Series, contracts: pd.DataFrame,
             params: dict[str, float] | None = None) -> RollEstimate:
    """``fusion_close``/``atr``: indexed by Fusion day (ATR known at that close).
    ``contracts``: long table day, contract, expiry, price (price at Fusion's close time,
    nearest contracts by expiry). ``params``: rolls.yaml values (default: the file).
    Returns daily weights, removed amounts and cycles."""
    prm = params or load_params()
    min_gap_atr, done_w = float(prm["min_gap_atr"]), float(prm["done_w"])
    done_days, open_w = int(prm["done_days"]), float(prm["open_w"])
    by_day = {d: g.sort_values("expiry") for d, g in contracts.groupby("day")}
    expiry = contracts.drop_duplicates("contract").set_index("contract")["expiry"]
    days = list(fusion_close.index)
    rows, cycles = [], []
    a = b = None
    w_prev, last_gap, streak, cyc = 0.0, np.nan, 0, 0
    win_first = None

    def next_after(c, g) -> object | None:
        later = g[g["expiry"] > expiry[c]]["contract"]
        return later.iloc[0] if len(later) else None

    def close_cycle(day, how) -> None:
        nonlocal a, b, w_prev, streak, cyc, win_first
        cycles.append({"cycle": cyc, "a": a, "b": b, "window_first": win_first or day,
                       "window_last": day, "how": how})
        g = by_day.get(day)
        a, b = b, (next_after(b, g) if g is not None else None)
        w_prev, streak, win_first = 0.0, 0, None
        cyc += 1

    for d in days:
        g = by_day.get(d)
        removed, w = 0.0, w_prev
        if a is None:
            if g is not None and len(g) >= 2:
                a, b = g["contract"].iloc[0], g["contract"].iloc[1]
            rows.append((d, a, b, np.nan, np.nan, 0.0, cyc))
            continue
        if b is None and g is not None:
            b = next_after(a, g)
        px = dict(zip(g["contract"], g["price"], strict=True)) if g is not None else {}
        if pd.Timestamp(expiry[a]) < pd.Timestamp(d) and a not in px:
            # A has expired: Fusion must now be on B; remove the rest of the gap
            removed = (1.0 - w_prev) * (last_gap if np.isfinite(last_gap) else 0.0)
            if win_first is None:
                win_first = d
            rows.append((d, a, b, 1.0, last_gap, removed, cyc))
            close_cycle(d, "expiry")
            last_gap = np.nan
            continue
        gap = px[b] - px[a] if (a in px and b in px) else np.nan
        if np.isfinite(gap) and abs(gap) >= min_gap_atr * atr.get(d, np.inf):
            w = float(np.clip((fusion_close[d] - px[a]) / gap, 0.0, 1.0))
            streak = streak + 1 if w >= done_w else 0
        if np.isfinite(gap):
            removed = (w - w_prev) * gap
            last_gap = gap
        if win_first is None and w > open_w:
            win_first = d
        if streak >= done_days:
            removed += (1.0 - w) * gap                      # snap to the new contract
            rows.append((d, a, b, 1.0, gap, removed, cyc))
            close_cycle(d, "blend" if cycles_len_days(rows, cyc) > 1 else "jump")
            last_gap = np.nan
            continue
        rows.append((d, a, b, w, gap, removed, cyc))
        w_prev = w

    daily = pd.DataFrame(rows, columns=["day", "a", "b", "w", "gap", "removed", "cycle"])
    cyc_df = pd.DataFrame(cycles, columns=["cycle", "a", "b", "window_first", "window_last",
                                           "how"])
    tot = daily.groupby("cycle")["removed"].sum()
    cyc_df["total_removed"] = cyc_df["cycle"].map(tot).fillna(0.0)
    return RollEstimate(daily=daily, cycles=cyc_df)


def cycles_len_days(rows: list[tuple], cyc: int) -> int:
    """Days with w strictly between 0 and 1 in cycle ``cyc`` (blend vs jump label only)."""
    return sum(1 for r in rows if r[6] == cyc and r[3] is not None and np.isfinite(r[3])
               and 0.0 < r[3] < 1.0)


def offsets(est: RollEstimate, days: pd.Series, variant: str = "estimated") -> pd.Series:
    """Additive back-adjustment per bar for ``engine.MarketBars.offsets`` (0 on the last bar).
    ``variant``: "estimated" (daily removed amounts), "first_day" or "last_day" (H4: each
    completed cycle's whole removed amount on its window's first or last day; an unfinished
    last cycle keeps its daily amounts)."""
    rem = est.daily.set_index("day")["removed"].copy()
    if variant in ("first_day", "last_day"):
        done = est.cycles.set_index("cycle")
        cyc = est.daily.set_index("day")["cycle"]
        for c, row in done.iterrows():
            in_c = cyc[cyc == c].index
            rem.loc[in_c] = 0.0
            rem.loc[row["window_first" if variant == "first_day" else "window_last"]] += \
                row["total_removed"]
    elif variant != "estimated":
        raise ValueError(variant)
    cum = rem.reindex(list(days)).fillna(0.0).cumsum()
    return pd.Series((cum.iloc[-1] - cum).to_numpy(), index=range(len(cum)), name="offset")


def offsets_from_removed(removed: pd.Series, days: pd.Series) -> pd.Series:
    """Additive back-adjustment per bar from removed amounts per day (0 on the last bar):
    adjusted_t = price_t - (cumulative removed to t) + (total removed)."""
    cum = removed.reindex(list(days)).fillna(0.0).cumsum()
    return pd.Series((cum.iloc[-1] - cum).to_numpy(), index=range(len(cum)), name="offset")
