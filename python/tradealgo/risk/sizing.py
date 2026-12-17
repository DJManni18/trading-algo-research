"""Position sizing on the initial stop distance (docs/SUCCESS_CRITERIA.md, sizing modes).

- **research** mode: fractional lots, exactly ``risk_per_trade`` of equity at risk. This mode
  judges the criteria; it removes lot-rounding noise.
- **realistic** mode: lots rounded **down** to the volume step, capped at volume_max. Below the
  minimum lot the trade is SKIPPED (never rounded up), recording the min-lot risk and the account
  size that would be needed. A margin check skips trades that do not fit in free margin.

Risk is the distance from the expected entry price to the stop, in AUD at the signal time.
Costs are not included in the risk amount (they are charged as they happen).
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any, Literal

from tradealgo.core.decisions import ReasonCode
from tradealgo.costs.model import SymbolSpec

Mode = Literal["research", "realistic"]


@dataclass(frozen=True)
class SizeResult:
    lots: float
    risk_aud: float
    reason: ReasonCode
    values: dict[str, Any] = field(default_factory=dict)

    @property
    def ok(self) -> bool:
        return self.reason is ReasonCode.OK


def size_position(*, mode: Mode, equity_aud: float, risk_frac: float, stop_dist: float,
                  aud_per_point_per_lot: float, spec: SymbolSpec, margin_per_lot_aud: float,
                  free_margin_aud: float) -> SizeResult:
    """Lots for a trade risking ``risk_frac`` of equity over ``stop_dist`` (price units)."""
    if stop_dist <= 0 or not math.isfinite(stop_dist):
        raise ValueError(f"stop distance must be positive, got {stop_dist}")
    if not (math.isfinite(aud_per_point_per_lot) and aud_per_point_per_lot > 0):
        raise ValueError(f"no usable AUD conversion for sizing: {aud_per_point_per_lot}")
    target_aud = equity_aud * risk_frac
    risk_per_lot = stop_dist / spec.point * aud_per_point_per_lot
    raw = target_aud / risk_per_lot
    if mode == "research":
        lots = raw
    else:
        steps = math.floor(raw / spec.volume_step + 1e-9)
        lots = round(steps * spec.volume_step, 8)
        if lots < spec.volume_min:
            min_risk = spec.volume_min * risk_per_lot
            return SizeResult(0.0, 0.0, ReasonCode.BELOW_MIN_LOT, {
                "lots": raw, "min_lot": spec.volume_min, "min_lot_risk_aud": min_risk,
                "account_needed_aud": min_risk / risk_frac})
        lots = min(lots, spec.volume_max)
        margin = lots * margin_per_lot_aud
        if margin > free_margin_aud:
            return SizeResult(0.0, 0.0, ReasonCode.INSUFFICIENT_MARGIN, {
                "lots": lots, "margin_required_aud": margin, "free_margin_aud": free_margin_aud})
    return SizeResult(lots, lots * risk_per_lot, ReasonCode.OK,
                      {"lots": round(lots, 4), "risk_aud": lots * risk_per_lot})


def margin_per_lot_aud(contract_size: float, price: float, quote_to_aud: float,
                       leverage: float) -> float:
    """Margin for one lot in AUD: notional (contract x price, quote ccy) -> AUD / leverage."""
    return contract_size * price * quote_to_aud / leverage
