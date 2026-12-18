"""Trading costs: spread, slippage, commission, swap (docs/COSTS_FUSION.md).

Prices in our bars are **bid** prices (HistData and MT5 both quote bid). So:

- a **buy** (long entry, short exit) fills at ask = bid + spread, plus adverse slippage;
- a **sell** (long exit, short entry) fills at bid, minus adverse slippage.

Spread comes from the hour-of-week table built in Phase 2 (``cost_model.parquet``, New York
weekday x hour). Slippage is per fill type: market fills use ``slippage_pts``; stop-type fills
(breakout entries and stop-loss exits, user decision 2026-12-17) use x ``stop_fill_mult``.

News (Phase 4): spread and slippage x ``news.mult`` inside news cost windows. ``in_news(inst, ts,
span)`` is asked about the interval [ts, ts + span): span 0 for fills at a known instant (bar-open
entries, market closes), the bar length for stop/TP fills inside a bar, because the fill could be
anywhere in it. So a stop hit in the bar containing a release always pays the news cost
(conservative). Holiday (Phase 4 assumption): spread x ``holiday.mult`` on New York dates in
the holiday range. All multipliers stack.

Cost stress (SUCCESS_CRITERIA §3, amended 2026-12-17) multiplies **spread + slippage +
commission**; swap stays at actual rates.

Swap: with a ``SwapModel`` (costs/swap.py) it follows historical overnight rates plus a markup
fitted to today's swaps; without one it falls back to the broker's *current* points for the whole
history. Swap is the least reliable cost input, so it is reported as its own line and has its own
stress (``swap_stress``, e.g. +-0.5), separate from the total-cost ``stress``.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from enum import StrEnum

import numpy as np
import pandas as pd

from tradealgo.config import BrokerCfg
from tradealgo.costs.swap import SwapModel


class Side(StrEnum):
    BUY = "BUY"
    SELL = "SELL"


class FillType(StrEnum):
    MARKET = "MARKET"   # next-bar-open entries without a breakout tag, time exits
    STOP = "STOP"       # stop-loss exits, breakout entries (user decision: x2 slippage)


@dataclass(frozen=True)
class SymbolSpec:
    """The parts of the MT5 symbol spec the cost model and sizing need (offline copy)."""

    instrument: str
    point: float
    digits: int
    contract_size: float
    quote_ccy: str
    volume_min: float
    volume_step: float
    swap_long_pts: float
    swap_short_pts: float
    swap_triple_weekday: int  # MT5 day_of_week: 0 = Sunday ... 3 = Wednesday
    volume_max: float = 100.0

    @classmethod
    def from_mt5(cls, instrument: str, d: dict) -> SymbolSpec:
        return cls(instrument=instrument, point=d["point"], digits=d["digits"],
                   contract_size=d["trade_contract_size"], quote_ccy=d["currency_profit"],
                   volume_min=d["volume_min"], volume_step=d["volume_step"],
                   swap_long_pts=d["swap_long"], swap_short_pts=d["swap_short"],
                   swap_triple_weekday=d["swap_rollover3days"],
                   volume_max=d["volume_max"])


NewsFn = Callable[[str, pd.Timestamp, pd.Timedelta], bool]
INSTANT = pd.Timedelta(0)


def _mmdd(s: str) -> tuple[int, int]:
    m, d = s.split("-")
    return int(m), int(d)


class CostModel:
    """Spread/slippage/commission/swap for one broker, with an optional stress multiplier."""

    def __init__(self, broker: BrokerCfg, specs: dict[str, SymbolSpec],
                 spread_table: pd.DataFrame, stress: float = 1.0,
                 in_news: NewsFn | None = None, tz: str = "America/New_York",
                 swap_model: SwapModel | None = None, swap_stress: float = 0.0,
                 holiday: bool = True) -> None:
        if broker.spread_model is None:
            raise ValueError(f"{broker.name}: no spread_model in config")
        self.cfg = broker.spread_model
        self.commission_rt_aud = broker.commission_per_lot_round_turn_aud
        self.specs = specs
        self.stress = stress
        self.swap_model = swap_model
        self.swap_stress = swap_stress
        self.in_news = in_news or (lambda inst, ts, span: False)
        self.tz = tz
        self.holiday = holiday
        self._hol = (_mmdd(self.cfg.holiday.start), _mmdd(self.cfg.holiday.end))
        # 7 x 24 array per instrument (NY weekday x hour); missing cells = NaN.
        self._spread: dict[str, np.ndarray] = {}
        for inst, g in spread_table.groupby("instrument"):
            a = np.full((7, 24), np.nan)
            a[g["dow"].to_numpy(), g["hour"].to_numpy()] = g["spread"].to_numpy()
            self._spread[inst] = a
        # cache: ns timestamp -> (NY dow, hour, holiday multiplier)
        self._how: dict[int, tuple[int, int, float]] = {}

    def _is_holiday(self, month: int, day: int) -> bool:
        (m0, d0), (m1, d1) = self._hol
        md = (month, day)
        if (m0, d0) <= (m1, d1):
            return (m0, d0) <= md <= (m1, d1)
        return md >= (m0, d0) or md <= (m1, d1)   # range wraps past New Year

    def _hour_of_week(self, ts: pd.Timestamp) -> tuple[int, int, float]:
        k = ts.value
        hw = self._how.get(k)
        if hw is None:
            local = ts.tz_convert(self.tz)
            hol = (self.cfg.holiday.mult
                   if self.holiday and self._is_holiday(local.month, local.day) else 1.0)
            hw = self._how[k] = (local.day_of_week, local.hour, hol)
        return hw

    def _news_mult(self, inst: str, ts: pd.Timestamp, span: pd.Timedelta) -> float:
        return self.cfg.news.mult if self.in_news(inst, ts, span) else 1.0

    def spread(self, inst: str, ts: pd.Timestamp, span: pd.Timedelta = INSTANT) -> float:
        """Spread in price units at ``ts`` (NaN where the market doesn't quote, e.g. gold halt).
        ``span`` > 0: the fill may be anywhere in [ts, ts + span) (news check only)."""
        dow, hour, hol = self._hour_of_week(ts)
        base = float(self._spread[inst][dow, hour])
        return base * hol * self._news_mult(inst, ts, span) * self.stress

    def spread_for_marking(self, inst: str, ts: pd.Timestamp,
                           span: pd.Timedelta = INSTANT) -> float:
        """Spread for positions that already exist (stop checks, forced closes, marks) when the
        cell has no quote, e.g. gold's 17:00 NY halt hour, which HistData still prints thinly in
        2010-2018. Using 0 there favoured shorts; the wider neighbouring hour is used instead
        (pre-unblinding audit 2026-12-18). New entries still see NaN and are cancelled."""
        spr = self.spread(inst, ts, span)
        if np.isfinite(spr):
            return spr
        dow, hour, hol = self._hour_of_week(ts)
        a = self._spread[inst]
        nb = [a[(dow + (hour + k) // 24) % 7, (hour + k) % 24] for k in (-1, 1)]
        nb = [x for x in nb if np.isfinite(x)]
        if not nb:
            return 0.0
        return float(max(nb)) * hol * self._news_mult(inst, ts, span) * self.stress

    def slippage(self, inst: str, ts: pd.Timestamp, fill_type: FillType,
                 span: pd.Timedelta = INSTANT) -> float:
        """Adverse slippage in price units for one fill (no holiday multiplier)."""
        pts = self.cfg.slippage_pts[inst]
        if fill_type is FillType.STOP:
            pts *= self.cfg.stop_fill_mult
        return pts * self.specs[inst].point * self._news_mult(inst, ts, span) * self.stress

    def fill_price(self, inst: str, side: Side, bid: float, ts: pd.Timestamp,
                   fill_type: FillType) -> float:
        """Fill price from a bid-based reference price."""
        slip = self.slippage(inst, ts, fill_type)
        if side is Side.BUY:
            return bid + self.spread(inst, ts) + slip
        return bid - slip

    def commission_aud(self, lots: float) -> float:
        """Commission for one side (half the round turn), stressed."""
        return 0.5 * self.commission_rt_aud * lots * self.stress

    def swap_quote_ccy(self, inst: str, long: bool, lots: float,
                       rollover_ny: pd.Timestamp, price: float | None = None) -> float:
        """Swap for one rollover (17:00 NY) in the quote currency. Negative = cost.

        Triple swap when the rollover falls on the spec's triple day (covers the weekend).
        Not affected by the total-cost ``stress``; ``swap_stress`` applies instead.
        ``price`` (the bid at the rollover) is needed by the historical swap model.
        """
        s = self.specs[inst]
        if self.swap_model is not None:
            if price is None:
                raise ValueError("historical swap model needs the price at the rollover")
            pts = self.swap_model.points_per_night(inst, long, rollover_ny, price,
                                                   stress=self.swap_stress)
        else:
            pts = s.swap_long_pts if long else s.swap_short_pts
            if self.swap_stress:
                f = 1 + self.swap_stress if pts < 0 else 1 - self.swap_stress
                pts *= f
        mt5_dow = (rollover_ny.tz_convert(self.tz).day_of_week + 1) % 7  # pandas Mon=0 -> MT5 Sun=0
        mult = 3 if mt5_dow == s.swap_triple_weekday else 1
        return pts * s.point * s.contract_size * lots * mult
