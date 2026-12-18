"""SimBroker: fills and position accounting for the backtest (docs/ARCHITECTURE.md).

Prices are bid (the data are bid bars). Conventions:
- Entry orders fill at the **open of the next bar** of that instrument: buys at ask
  (bid + spread) + slippage, sells at bid - slippage. Breakout entries are stop-type fills.
- A long's stop/TP is triggered by the **bid**; a short's by the **ask** (bid + spread at the bar
  open). The stop/TP is placed at a fixed distance from the actual entry fill.
- **Gaps:** if a bar opens beyond the stop, the fill is at the open (gap price), not the stop.
- **Intrabar ambiguity:** if stop and TP both lie inside one bar, the stop is assumed first.
- Stop fills are stop-type (x ``stop_fill_mult`` slippage); TP fills are limit fills (no slippage).
- Swap at every 17:00 NY rollover a position is held through (triple per the spec), at the price
  of the last closed bar, converted to AUD at that time.
- MFE/MAE are measured on bid highs/lows (long) or ask (short), from the entry fill.
- **R** (SUCCESS_CRITERIA §1) = initial risk including entry costs: the stop distance from the
  entry fill (spread and slippage paid are inside the fill) plus the entry commission, in AUD.
- Spread and slippage paid are tracked per trade so reports can show every cost as its own line:
  spread at the entry for longs (buy at ask) and at the exit for shorts (buy back at ask).
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from tradealgo.costs.model import CostModel, FillType, Side
from tradealgo.fx.convert import AudConverter

ONE_HOUR = pd.Timedelta(hours=1)


@dataclass
class Order:
    instrument: str
    direction: int
    lots: float
    stop_dist: float
    tp_dist: float | None
    stop_type_entry: bool
    risk_frac: float
    margin_per_lot_aud: float
    decision_id: str
    setup: str
    signal_time: pd.Timestamp


@dataclass
class Position:
    pid: int
    order: Order
    entry_time: pd.Timestamp
    entry_price: float
    stop: float
    tp: float | None
    risk_aud: float
    commission_aud: float
    extreme: float              # best price since entry (bid high for long, ask low for short)
    worst: float                # worst price since entry
    swap_aud: float = 0.0
    n_rollovers: int = 0
    bars: int = 0
    spread_q: float = 0.0       # spread paid, quote ccy
    slip_q: float = 0.0         # slippage paid, quote ccy

    @property
    def instrument(self) -> str:
        return self.order.instrument

    @property
    def direction(self) -> int:
        return self.order.direction

    @property
    def lots(self) -> float:
        return self.order.lots


@dataclass
class Trade:
    pid: int
    instrument: str
    direction: int
    lots: float
    setup: str
    decision_id: str
    signal_time: pd.Timestamp
    entry_time: pd.Timestamp
    entry_price: float
    initial_stop: float
    exit_time: pd.Timestamp
    exit_price: float
    exit_reason: str            # STOP | TRAIL_STOP | TP | END_OF_DATA
    gap_fill: bool
    risk_aud: float             # stop distance x size, AUD (what sizing targets)
    r_aud: float                # R = risk_aud + entry commission
    pnl_price_aud: float        # price P&L incl. spread and slippage paid
    spread_aud: float
    slippage_aud: float
    commission_aud: float
    swap_aud: float
    net_aud: float
    r: float                    # net_aud / r_aud
    bars_held: int
    holding_hours: float
    mfe_r: float
    mae_r: float
    reached_1r: bool
    n_rollovers: int


@dataclass
class SimBroker:
    costs: CostModel
    fx: AudConverter
    contract: dict[str, float]
    quote_ccy: dict[str, str]
    positions: list[Position] = field(default_factory=list)
    trades: list[Trade] = field(default_factory=list)
    balance_aud: float = 0.0
    bar: pd.Timedelta = ONE_HOUR   # entry-bar length: news span for in-bar fills
    _next_pid: int = 0

    # --- conversions ---------------------------------------------------------------------------
    def quote_to_aud(self, inst: str, amount: float, ts: pd.Timestamp) -> float:
        return float(self.fx.to_aud(amount, self.quote_ccy[inst], ts)[0])

    # --- entries -------------------------------------------------------------------------------
    def fill_entry(self, o: Order, t: pd.Timestamp, open_bid: float) -> Position | None:
        """Fill a pending order at this bar's open. None if the market has no quote (spread)."""
        spr = self.costs.spread(o.instrument, t)
        if not np.isfinite(spr):
            return None
        ft = FillType.STOP if o.stop_type_entry else FillType.MARKET
        side = Side.BUY if o.direction > 0 else Side.SELL
        px = self.costs.fill_price(o.instrument, side, open_bid, t, ft)
        stop = px - o.direction * o.stop_dist
        tp = None if o.tp_dist is None else px + o.direction * o.tp_dist
        risk = self.quote_to_aud(o.instrument, o.stop_dist * self.contract[o.instrument] * o.lots,
                                 t)
        comm = self.costs.commission_aud(o.lots)
        self.balance_aud -= comm
        self._next_pid += 1
        # Excursions are tracked on the closing side (bid for longs, ask for shorts), so they
        # start from that side's open, not from the fill price (review finding: mixed sides).
        mark = open_bid if o.direction > 0 else open_bid + spr
        p = Position(self._next_pid, o, t, px, stop, tp, risk, comm, mark, mark)
        units = self.contract[o.instrument] * o.lots
        p.slip_q = self.costs.slippage(o.instrument, t, ft) * units
        if o.direction > 0:
            p.spread_q = spr * units
        self.positions.append(p)
        return p

    # --- bar processing ------------------------------------------------------------------------
    def process_bar(self, inst: str, t: pd.Timestamp, o: float, h: float, lo: float,
                    just_filled: set[int]) -> list[Trade]:
        """Check stops/TPs of ``inst`` positions inside bar [t, t+bar). Returns closed trades.
        Spread and slippage use the whole bar for the news check (the fill time is unknown)."""
        spr = self.costs.spread(inst, t, self.bar)
        spr = 0.0 if not np.isfinite(spr) else spr
        closed = []
        for p in [q for q in self.positions if q.instrument == inst]:
            d = p.direction
            # Prices on the side that closes the position: bid for longs, ask for shorts.
            po, ph, pl = (o, h, lo) if d > 0 else (o + spr, h + spr, lo + spr)
            fav, adv = (ph, pl) if d > 0 else (pl, ph)
            new = p.pid in just_filled
            hit_stop_gap = not new and (po <= p.stop if d > 0 else po >= p.stop)
            hit_stop = pl <= p.stop if d > 0 else ph >= p.stop
            hit_tp = p.tp is not None and (ph >= p.tp if d > 0 else pl <= p.tp)
            hit_tp_gap = (not new and p.tp is not None
                          and (po >= p.tp if d > 0 else po <= p.tp))
            exit_px, reason, gap = None, "", False
            if hit_stop_gap:
                exit_px, reason, gap = po, self._stop_reason(p), True
            elif hit_tp_gap:
                exit_px, reason, gap = po, "TP", True
            elif hit_stop:  # worst case: stop before TP when both are inside the bar
                exit_px, reason = p.stop, self._stop_reason(p)
            elif hit_tp:
                exit_px, reason = p.tp, "TP"
            if exit_px is None:
                p.extreme = max(p.extreme, fav) if d > 0 else min(p.extreme, fav)
                p.worst = min(p.worst, adv) if d > 0 else max(p.worst, adv)
                p.bars += 1
                continue
            # Excursions inside the exit bar: adverse up to the exit price only.
            p.worst = (min(p.worst, exit_px) if d > 0 else max(p.worst, exit_px))
            units = self.contract[inst] * p.lots
            if reason != "TP":
                slip = self.costs.slippage(inst, t, FillType.STOP, self.bar)
                exit_px = exit_px - d * slip
                p.slip_q += slip * units
            else:
                p.extreme = max(p.extreme, exit_px) if d > 0 else min(p.extreme, exit_px)
            if d < 0:
                p.spread_q += spr * units
            p.bars += 1
            closed.append(self._close(p, t, exit_px, reason, gap))
        return closed

    @staticmethod
    def _stop_reason(p: Position) -> str:
        """STOP = stop still on the loss side of entry; TRAIL_STOP = trailed to/past entry."""
        return "TRAIL_STOP" if p.direction * (p.stop - p.entry_price) >= 0 else "STOP"

    def _close(self, p: Position, t: pd.Timestamp, px: float, reason: str, gap: bool) -> Trade:
        inst, d = p.instrument, p.direction
        pnl_q = d * (px - p.entry_price) * self.contract[inst] * p.lots
        pnl_aud = self.quote_to_aud(inst, pnl_q, t)
        comm_exit = self.costs.commission_aud(p.lots)
        self.balance_aud += pnl_aud - comm_exit
        comm = p.commission_aud + comm_exit
        net = pnl_aud - comm + p.swap_aud
        r_aud = p.risk_aud + p.commission_aud
        dist = p.order.stop_dist
        mfe = d * (p.extreme - p.entry_price) / dist
        mae = d * (p.worst - p.entry_price) / dist
        self.positions.remove(p)
        tr = Trade(p.pid, inst, d, p.lots, p.order.setup, p.order.decision_id,
                   p.order.signal_time, p.entry_time, p.entry_price,
                   p.entry_price - d * dist, t, px, reason, gap, p.risk_aud, r_aud, pnl_aud,
                   self.quote_to_aud(inst, p.spread_q, t), self.quote_to_aud(inst, p.slip_q, t),
                   comm, p.swap_aud, net, net / r_aud if r_aud else float("nan"), p.bars,
                   (t - p.entry_time).total_seconds() / 3600.0, mfe, mae, mfe >= 1.0,
                   p.n_rollovers)
        self.trades.append(tr)
        return tr

    def close_at(self, p: Position, t: pd.Timestamp, bid: float, reason: str) -> Trade:
        """Market close (end of data): sells at bid, buys at ask; market slippage."""
        side = Side.SELL if p.direction > 0 else Side.BUY
        px = self.costs.fill_price(p.instrument, side, bid, t, FillType.MARKET)
        if not np.isfinite(px):
            px = bid
        units = self.contract[p.instrument] * p.lots
        p.slip_q += self.costs.slippage(p.instrument, t, FillType.MARKET) * units
        if p.direction < 0:
            spr = self.costs.spread(p.instrument, t)
            p.spread_q += (spr if np.isfinite(spr) else 0.0) * units
        return self._close(p, t, px, reason, False)

    # --- swap and marking ----------------------------------------------------------------------
    def charge_rollover(self, boundary: pd.Timestamp, last_close: dict[str, float]) -> None:
        for p in self.positions:
            if p.entry_time >= boundary:
                continue
            q = self.costs.swap_quote_ccy(p.instrument, p.direction > 0, p.lots, boundary,
                                          price=last_close[p.instrument])
            a = self.quote_to_aud(p.instrument, q, boundary)
            p.swap_aud += a
            p.n_rollovers += 1
            self.balance_aud += a

    def unrealised_aud(self, t: pd.Timestamp, last_close: dict[str, float]) -> float:
        tot = 0.0
        for p in self.positions:
            bid = last_close[p.instrument]
            if p.direction > 0:
                px = bid
            else:
                spr = self.costs.spread(p.instrument, t)
                px = bid + (spr if np.isfinite(spr) else 0.0)
            q = p.direction * (px - p.entry_price) * self.contract[p.instrument] * p.lots
            tot += self.quote_to_aud(p.instrument, q, t)
        return tot

    def used_margin_aud(self) -> float:
        return sum(p.lots * p.order.margin_per_lot_aud for p in self.positions)
