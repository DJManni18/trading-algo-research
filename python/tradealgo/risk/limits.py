"""Portfolio risk limits, checked before every entry (approved 2026-12-17, config ``risk``).

Order of checks (the first failure is the reason code recorded):
1. Friday cutoff (if configured)            -> FRIDAY_CUTOFF
2. consecutive-loss pause (realistic/live, only once a threshold is set) -> RISK_LIMIT
3. daily loss vs start-of-day equity        -> RISK_LIMIT 'daily_loss'
4. one position per instrument              -> DUPLICATE_SIGNAL
5. max open positions                       -> RISK_LIMIT 'max_open_positions'
6. net currency exposure                    -> RISK_LIMIT 'currency_exposure:<CCY>'

Currency exposure uses each open position's **initial** risk fraction (conservative: a trade
whose stop has trailed past entry still counts). A position long base/quote adds +r to base and
-r to quote; XAUUSD counts as XAU and USD, so long gold is short USD.

Consecutive-loss pause: in research mode it is never applied; when the streak reaches
``shadow_threshold`` a shadow pause window is opened and the caller records which entries it
would have skipped. In realistic mode it is enforced only if ``realistic_threshold`` is set
(after Phase 5).
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field
from typing import Any

import pandas as pd

from tradealgo.config import RiskCfg
from tradealgo.core.decisions import ReasonCode


@dataclass(frozen=True)
class OpenRisk:
    instrument: str
    direction: int          # +1 long, -1 short
    risk_frac: float        # initial risk as a fraction of equity at entry


@dataclass
class ShadowPause:
    start_day: int
    end_day: int            # exclusive
    streak: int
    would_skip: list[dict[str, Any]] = field(default_factory=list)


@dataclass
class Check:
    reason: ReasonCode
    values: dict[str, Any] = field(default_factory=dict)

    @property
    def ok(self) -> bool:
        return self.reason is ReasonCode.OK


class RiskLimits:
    def __init__(self, cfg: RiskCfg, mode: str, pairs: dict[str, tuple[str, str]],
                 tz: str = "America/New_York") -> None:
        self.cfg, self.mode, self.pairs, self.tz = cfg, mode, pairs, tz
        self.day = 0
        self.day_start_equity = cfg.account_start_aud
        self.streak = 0
        self.max_streak = 0
        self.pause_until_day = -1
        self.shadow: list[ShadowPause] = []

    # --- state updates -------------------------------------------------------------------------
    def on_day_roll(self, day: int, equity_aud: float) -> None:
        """Call at each 17:00 NY roll with the trading-day counter and marked equity."""
        self.day = day
        self.day_start_equity = equity_aud

    def on_trade_closed(self, pnl_aud: float) -> None:
        self.streak = self.streak + 1 if pnl_aud < 0 else 0
        self.max_streak = max(self.max_streak, self.streak)
        pause = self.cfg.consecutive_loss_pause
        if self.streak == pause.shadow_threshold:
            self.shadow.append(ShadowPause(self.day, self.day + pause.pause_days, self.streak))
        thr = pause.realistic_threshold
        if self.mode != "research" and thr is not None and self.streak >= thr:
            self.pause_until_day = self.day + pause.pause_days

    # --- entry check ---------------------------------------------------------------------------
    def exposure(self, positions: list[OpenRisk]) -> dict[str, float]:
        net: dict[str, float] = defaultdict(float)
        for p in positions:
            base, quote = self.pairs[p.instrument]
            net[base] += p.direction * p.risk_frac
            net[quote] -= p.direction * p.risk_frac
        return dict(net)

    def check_entry(self, new: OpenRisk, positions: list[OpenRisk], equity_aud: float,
                    now: pd.Timestamp, friday_cutoff_ny_hour: int | str | None = "cfg") -> Check:
        """``friday_cutoff_ny_hour``: "cfg" uses the config; otherwise the signal's own leg
        setting (Phase 5: the add-on is chosen per walk-forward window)."""
        cut = (self.cfg.friday_cutoff_ny_hour if friday_cutoff_ny_hour == "cfg"
               else friday_cutoff_ny_hour)
        local = now.tz_convert(self.tz)
        if cut is not None and local.day_of_week == 4 and local.hour >= cut:
            return Check(ReasonCode.FRIDAY_CUTOFF, {"cutoff": f"Fri {cut:02d}:00 New York"})
        if self.day < self.pause_until_day:
            return Check(ReasonCode.RISK_LIMIT, {"limit": "consecutive_loss_pause",
                                                 "current": self.streak,
                                                 "max": self.cfg.consecutive_loss_pause
                                                 .realistic_threshold})
        dd = equity_aud / self.day_start_equity - 1.0
        if dd <= -self.cfg.daily_loss_limit:
            return Check(ReasonCode.RISK_LIMIT, {"limit": "daily_loss",
                                                 "current": f"{100 * dd:.2f}%",
                                                 "max": f"-{100 * self.cfg.daily_loss_limit:.2f}%"})
        if any(p.instrument == new.instrument for p in positions):
            return Check(ReasonCode.DUPLICATE_SIGNAL)
        if len(positions) >= self.cfg.max_open_positions:
            return Check(ReasonCode.RISK_LIMIT, {"limit": "max_open_positions",
                                                 "current": len(positions),
                                                 "max": self.cfg.max_open_positions})
        after = self.exposure([*positions, new])
        cap = self.cfg.max_net_currency_exposure + 1e-12
        for ccy, x in sorted(after.items()):
            if abs(x) > cap:
                return Check(ReasonCode.RISK_LIMIT, {
                    "limit": f"currency_exposure:{ccy}", "current": f"{100 * x:+.2f}%",
                    "max": f"{100 * self.cfg.max_net_currency_exposure:.2f}%"})
        return Check(ReasonCode.OK)

    def shadow_active(self) -> ShadowPause | None:
        """The shadow pause window covering the current day, if any (research logging)."""
        for s in self.shadow:
            if s.start_day <= self.day < s.end_day:
                return s
        return None
