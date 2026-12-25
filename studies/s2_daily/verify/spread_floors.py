"""Addendum Q3: a market's spread is the largest of (outside the hash)
- the logger's p90 of the opening hour (M2),
- Fusion's published average spread (read 2026-12-25, averages of 12-16 October 2026),
- for USDJPY and AUDJPY, Study 1's conservative FX model (AUDJPY: 35.0 points, R5).

Config alone can apply it: ``logger_p90: true`` when the p90 is the largest, otherwise
``points: <floor>`` with its source. ``cost_sanity.py`` refuses a config below the rule.

Units. The page states pips, except for indices (index units). It does not state the pip size of
metals and energy. The sizes below are INFERRED: each is the only power of ten that puts the
published figures near the demo's own spreads (gold 0.78 pip = $0.078, Study 1 demo mean about
$0.078; silver $0.0257 vs demo median $0.023; WTI $0.0286 vs $0.020; gas $0.00714 vs $0.007).
"""

from __future__ import annotations

URL = "https://fusionmarkets.com/Trading/Trading-conditions"
READ = "2026-12-25"
# market: (published average, size of one published unit in price units, MT5 point)
PUBLISHED: dict[str, tuple[float, float, float]] = {
    "US500": (0.32, 1.0, 0.01), "EUSTX50": (1.43, 1.0, 0.01), "HK50": (4.23, 1.0, 0.01),
    "JPN225": (6.00, 1.0, 0.01),                             # "JP225" on the page
    "XAUUSD": (0.78, 0.1, 0.01), "XAGUSD": (2.57, 0.01, 0.001),
    "XTIUSD": (2.86, 0.01, 0.001), "XNGUSD": (7.14, 0.001, 0.0001),
    "USDJPY": (0.06, 0.01, 0.001), "AUDJPY": (0.47, 0.01, 0.001),
}
# Study 1 model (data/spreads/fusion/cost_model.parquet) in the 17:00 New York hour, the hour
# Study 2 fills FX in: the largest weekday cell (Sunday evening).
# AUDJPY (approved in R5): Study 1 never modelled it, so its USDJPY and AUDUSD cells are combined,
# AUDUSD x USDJPY spread + USDJPY x AUDUSD spread, at the 2026-12-24 demo quotes. Sunday is again
# the largest: 0.6523 x 36.32 + 161.88 x 0.0700 = 35.02, approved as 35.0. Other days: 27 to 29.
STUDY1_FX_POINTS = {"USDJPY": 36.32, "AUDJPY": 35.0}


def published_points(market: str) -> float:
    avg, unit, point = PUBLISHED[market]
    return avg * unit / point


def floor_points(market: str) -> float:
    """The part of the rule that doesn't depend on the log."""
    return max(published_points(market), STUDY1_FX_POINTS.get(market, 0.0))


def config_spread(market: str, p90: float) -> dict:
    """The ``spread`` entry for costs.yaml."""
    f = floor_points(market)
    if p90 >= f:
        return {"logger_p90": True, "source": "logger window p90 (Q3: the largest)"}
    src = "Study 1 FX model, 17:00 NY" if f > published_points(market) else f"{URL}, {READ}"
    return {"points": round(f, 4), "source": f"{src} (Q3: larger than the p90)"}


def problems(spread_points: dict[str, float], p90: dict[str, float] | None) -> list[str]:
    """Config spreads below the Q3 rule."""
    out = []
    for m, v in spread_points.items():
        need = max(floor_points(m), (p90 or {}).get(m, 0.0))
        if v < need - 1e-3:
            out.append(f"{m} spread {v:.6g} points is below the Q3 rule ({need:.6g})")
    return out
