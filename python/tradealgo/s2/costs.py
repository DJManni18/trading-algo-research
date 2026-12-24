"""Study 2 cost inputs (pre-registration §2a, A6, B2, G5).

No Fusion cost value is known yet (``COSTS.md``: all items PENDING, no fallback approved).
The only real-data cost object is ``PLACEHOLDER``: every value is NaN, so any P&L computed from it
is NaN and can't be mistaken for a result. ``require_real_costs`` and the study guards refuse
to freeze the cost model or unblind while it is in use.
"""

from __future__ import annotations

import math

from pydantic import BaseModel


class CostPlaceholderError(RuntimeError):
    """Raised when a placeholder cost model would be used for a verdict or frozen."""


class Costs(BaseModel):
    label: str
    placeholder: bool
    spread_points: dict[str, float]          # p90 opening-hour spread, in MT5 points (B2)
    slippage_spreads: float                  # per side, in spreads (B2: one spread)
    commission_aud_rt: dict[str, float]      # AUD per lot, round turn
    fin_long: dict[str, float]               # signed annual rate on notional (negative = pay)
    fin_short: dict[str, float]
    fin_markup: dict[str, float]             # broker markup inside fin_long/short (stressed)

    def stressed(self, k: float) -> Costs:
        """Criterion 5: spread, commission and slippage x k, financing markup x k."""
        extra = {m: (k - 1.0) * v for m, v in self.fin_markup.items()}
        return self.model_copy(update={
            "label": f"{self.label} [stress x{k}]",
            "spread_points": {m: v * k for m, v in self.spread_points.items()},
            "slippage_spreads": self.slippage_spreads,       # in spreads; spreads already x k
            "commission_aud_rt": {m: v * k for m, v in self.commission_aud_rt.items()},
            "fin_long": {m: v - extra[m] for m, v in self.fin_long.items()},
            "fin_short": {m: v - extra[m] for m, v in self.fin_short.items()},
        })


def placeholder(markets: list[str]) -> Costs:
    """Obviously fake: NaN everywhere, labelled. Counts-only runs may use it; nothing else."""
    nan = {m: math.nan for m in markets}
    return Costs(label="PLACEHOLDER - NOT FUSION COSTS - all values NaN (COSTS.md items pending)",
                 placeholder=True, spread_points=nan, slippage_spreads=math.nan,
                 commission_aud_rt=nan, fin_long=nan, fin_short=nan, fin_markup=nan)


def synthetic(markets: list[str], spread_points: float = 2.0, commission: float = 1.0,
              fin_long: float = -0.06, fin_short: float = 0.02, markup: float = 0.02) -> Costs:
    """Made-up costs for SYNTHETIC-price tests only (labelled; placeholder=False)."""
    f = lambda v: {m: v for m in markets}  # noqa: E731
    return Costs(label="SYNTHETIC TEST COSTS - synthetic prices only", placeholder=False,
                 spread_points=f(spread_points), slippage_spreads=1.0,
                 commission_aud_rt=f(commission), fin_long=f(fin_long), fin_short=f(fin_short),
                 fin_markup=f(markup))


def require_real_costs(costs: Costs) -> None:
    if costs.placeholder or any(math.isnan(v) for v in costs.spread_points.values()):
        raise CostPlaceholderError(f"refused: cost model is a placeholder ({costs.label})")
