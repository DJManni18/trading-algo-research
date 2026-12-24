"""Decision records: one per signal, with shared reason codes (backtest and live).

See docs/ARCHITECTURE.md § Decision log and the explainability section of the brief. Every signal
produces exactly one ``DecisionRecord`` whether or not an order is sent. The SimBroker path and the
future MT5 path use the **same** ``ReasonCode`` enum and templates, so skip and rejection rates can
be compared between backtest and live.
"""

from __future__ import annotations

import uuid
from dataclasses import asdict, dataclass, field
from datetime import datetime
from enum import StrEnum
from typing import Any


class Status(StrEnum):
    EXECUTED = "EXECUTED"
    PARTIAL = "PARTIAL"
    SKIPPED = "SKIPPED"
    REJECTED = "REJECTED"
    CANCELLED = "CANCELLED"
    EXPIRED = "EXPIRED"


class ReasonCode(StrEnum):
    OK = "OK"
    NEWS_BLACKOUT = "NEWS_BLACKOUT"
    SPREAD_TOO_WIDE = "SPREAD_TOO_WIDE"
    RISK_LIMIT = "RISK_LIMIT"
    BELOW_MIN_LOT = "BELOW_MIN_LOT"
    INSUFFICIENT_MARGIN = "INSUFFICIENT_MARGIN"
    GUARDIAN_LOCKED = "GUARDIAN_LOCKED"   # live only (Phase 6/7)
    PAUSED = "PAUSED"                     # live only
    FRIDAY_CUTOFF = "FRIDAY_CUTOFF"
    MARKET_CLOSED = "MARKET_CLOSED"
    DUPLICATE_SIGNAL = "DUPLICATE_SIGNAL"
    BROKER_REJECT = "BROKER_REJECT"       # live only, carries the retcode
    END_OF_TEST = "END_OF_TEST"           # backtest only: next open falls after the test period
    CLUSTER_CAP = "CLUSTER_CAP"           # Study 2: a risk-cluster or total cap would be breached


# Plain-English template per code. Placeholders are filled from ``DecisionRecord.values``.
TEMPLATES: dict[ReasonCode, str] = {
    ReasonCode.OK: "Order placed: {direction} {lots} lots at risk A${risk_aud:.2f}.",
    ReasonCode.NEWS_BLACKOUT: "Skipped: news blackout for {event} ({impact}), "
                              "{minutes_from_event:+.0f} min from release.",
    ReasonCode.SPREAD_TOO_WIDE: "Skipped: spread {spread_pts:.1f} pts above threshold "
                                "{threshold_pts:.1f} pts.",
    ReasonCode.RISK_LIMIT: "Skipped: risk limit '{limit}' at {current} (max {max}).",
    ReasonCode.BELOW_MIN_LOT: "Skipped: size {lots:.4f} lots is below the minimum {min_lot} lots; "
                              "min lot would risk A${min_lot_risk_aud:.2f} "
                              "(account needed at this risk %: A${account_needed_aud:,.0f}).",
    ReasonCode.INSUFFICIENT_MARGIN: "Skipped: margin required A${margin_required_aud:.2f} exceeds "
                                    "free margin A${free_margin_aud:.2f}.",
    ReasonCode.GUARDIAN_LOCKED: "Skipped: guardian EA has locked trading ({lock_reason}).",
    ReasonCode.PAUSED: "Skipped: bot paused ({pause_reason}).",
    ReasonCode.FRIDAY_CUTOFF: "Skipped: after the Friday cutoff ({cutoff}).",
    ReasonCode.MARKET_CLOSED: "Skipped: market closed for {symbol}.",
    ReasonCode.DUPLICATE_SIGNAL: "Skipped: duplicate signal; a {direction} position on {symbol} "
                                 "is already open.",
    ReasonCode.BROKER_REJECT: "Rejected by broker: retcode {retcode} ({retcode_text}).",
    ReasonCode.END_OF_TEST: "Not filled: the test period ends before the next open of {symbol}.",
    ReasonCode.CLUSTER_CAP: "Skipped: cap '{limit}' at {current} open initial risk (max {max}).",
}


def explain(code: ReasonCode, values: dict[str, Any]) -> str:
    """Render the template for ``code``. Missing values raise KeyError (caught in tests)."""
    return TEMPLATES[code].format(**values)


@dataclass(frozen=True)
class DecisionRecord:
    """One record per signal. ``run_id`` for backtests, ``session_id`` for live."""

    signal_time_utc: datetime
    symbol: str
    direction: str            # "long" | "short"
    strategy: str
    setup: str                # e.g. "D1 up + H1 48-bar breakout"
    status: Status
    reason_code: ReasonCode
    values: dict[str, Any] = field(default_factory=dict)
    run_id: str | None = None
    session_id: str | None = None
    order_ref: str | None = None
    fill_ref: str | None = None
    decision_id: str = field(default_factory=lambda: uuid.uuid4().hex)

    @property
    def explanation(self) -> str:
        return explain(self.reason_code, {**self.values, "direction": self.direction,
                                          "symbol": self.symbol})

    def to_row(self) -> dict[str, Any]:
        """Flat dict for Parquet/SQLite (values kept as a dict column)."""
        row = asdict(self)
        row["status"] = self.status.value
        row["reason_code"] = self.reason_code.value
        row["explanation"] = self.explanation
        return row
