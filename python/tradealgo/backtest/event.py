"""Event-driven backtest: bar-by-bar over a shared timeline of all instruments.

Timeline per entry-bar open time T (bar covers [T, T+tf)):
1. Rollovers (17:00 NY, = D1 close times) passed since the last step: charge swap, roll the
   risk day (daily-loss reference equity).
2. For each instrument with a bar at T: fill its pending entry at the open, then check stops /
   TPs inside the bar (gap and worst-case rules in ``broker/sim.py``).
3. At the bar close C: mark equity; for each instrument with a bar at T, in priority order
   (``signal_order``): trail stops, then read the strategy's prepared row for this bar (data
   closed by C only), run the news filter (if on), risk limits and sizing, and queue the order
   for the NEXT bar's open.

News filter (Phase 4, optional variant): a signal whose entry time C (= the next bar's open) is
inside a scheduled release's blackout for that instrument is SKIPPED with NEWS_BLACKOUT before
the risk checks, so it uses no exposure. If a data gap pushes the actual fill later, the fill
time is checked again (CANCELLED, NEWS_BLACKOUT). Open positions are untouched (no tightening,
no flattening).

Competing signals: an earlier bar close always wins (its order is already pending or filled
and counts toward exposure); at the same bar close the instrument earlier in
``risk.instrument_priority`` wins. The order never depends on how ``data`` was built.

Every signal gets exactly one DecisionRecord (EXECUTED / SKIPPED / CANCELLED).

Legs and schedule (Phase 5, docs/VALIDATION_PROTOCOL.md §1, §5): a *leg* is one configuration
(strategy, signal timeframe, news filter, Friday cutoff). ``run_legs`` runs one account on the
entry-bar timeline (H1). The *schedule* says which leg makes new entries from a given signal
time on; an open position is trailed (and exited) by its own leg until it closes. A leg on a
coarser timeframe (H4, D1) is prepared on its own bars, and each coarse bar's row is placed on
the last timeline bar inside it, so it signals and trails only once that coarse bar has closed.
Its stops are still checked on every timeline bar. ``run_backtest`` is the one-leg case.
A strategy may define ``exit_at(direction, row) -> bool`` (signal exits, e.g. the MA crossover
benchmark): the position is closed at the next bar open, before entries fill there.
"""

from __future__ import annotations

import bisect
import time
from dataclasses import dataclass, field
from typing import Any

import pandas as pd

from tradealgo.broker.sim import Order, SimBroker, Trade
from tradealgo.config import RiskCfg
from tradealgo.core.decisions import DecisionRecord, ReasonCode, Status
from tradealgo.costs.model import CostModel, SymbolSpec
from tradealgo.fx.convert import AudConverter
from tradealgo.news.calendar import NewsCalendar
from tradealgo.risk.limits import OpenRisk, RiskLimits
from tradealgo.risk.sizing import Mode, margin_per_lot_aud, size_position
from tradealgo.strategy.base import Strategy

H1 = pd.Timedelta(hours=1)
UNSET = "cfg"


@dataclass(frozen=True)
class Leg:
    """One configuration: what generates and manages a position."""

    strategy: Strategy
    tf: pd.Timedelta = H1                 # bars the strategy signals and trails on
    news_filter: bool = False
    friday_cutoff_ny_hour: int | str | None = UNSET   # "cfg": use RiskCfg
    label: str = ""


@dataclass
class InstrumentData:
    entry: pd.DataFrame       # entry-TF bars: open, high, low, close, close_time
    filt: pd.DataFrame        # filter-TF bars (D1), with close_time
    base: str
    quote: str
    kind: str                 # "fx" | "metal": selects margin leverage
    by_tf: dict[pd.Timedelta, pd.DataFrame] = field(default_factory=dict)  # coarser leg bars


@dataclass
class Result:
    trades: pd.DataFrame
    decisions: pd.DataFrame
    equity: pd.Series
    shadow_pauses: list[dict[str, Any]]
    max_loss_streak: int
    stats: dict[str, Any] = field(default_factory=dict)


def signal_order(instruments: list[str], priority: list[str]) -> list[str]:
    """Deterministic processing order: instruments listed in ``priority`` first (in that
    order), then any others alphabetically."""
    rank = {n: i for i, n in enumerate(priority)}
    return sorted(instruments, key=lambda n: (rank.get(n, len(rank)), n))


def run_backtest(*, strategy: Strategy, data: dict[str, InstrumentData],
                 specs: dict[str, SymbolSpec], costs: CostModel, fx: AudConverter,
                 risk: RiskCfg, mode: Mode, run_id: str = "adhoc",
                 tf: pd.Timedelta = H1, news: NewsCalendar | None = None) -> Result:
    """One configuration on its own entry timeframe (Phases 3-4 engine)."""
    leg = Leg(strategy, tf, news is not None)
    return run_legs(legs=[leg], schedule=[(pd.Timestamp.min.tz_localize("UTC"), 0)], data=data,
                    specs=specs, costs=costs, fx=fx, risk=risk, mode=mode, run_id=run_id,
                    tf=tf, news=news)


def map_rows(prepared: pd.DataFrame, coarse: pd.DataFrame,
             timeline: pd.DatetimeIndex, tf: pd.Timedelta) -> pd.DataFrame:
    """Place each coarse bar's prepared row on the last timeline bar inside it (timeline bars
    of length ``tf``). Other timeline bars get signal 0 and ``act`` False. Causal: the row is
    used at that timeline bar's close, when every timeline bar inside the coarse bar is done."""
    opens = coarse.index
    ends = coarse["close_time"].to_numpy()
    j = timeline.searchsorted(ends, side="left") - 1   # last timeline bar opening before end
    ok = (j >= 0)
    ok[ok] = timeline[j[ok]] >= opens[ok]
    ok[ok] = (timeline[j[ok]] + tf) <= ends[ok]
    out = pd.DataFrame(index=timeline, columns=prepared.columns, dtype=float)
    out.loc[timeline[j[ok]], :] = prepared.to_numpy(dtype=float)[ok]
    out["signal"] = out["signal"].fillna(0.0)
    out["act"] = False
    out.loc[timeline[j[ok]], "act"] = True
    return out


def prepare_leg(leg: Leg, d: InstrumentData, tf: pd.Timedelta) -> pd.DataFrame:
    """The leg's prepared rows on the ``tf`` timeline (``act`` marks the leg's bar closes)."""
    if leg.tf == tf:
        return leg.strategy.prepare(d.entry, d.filt).assign(act=True)
    bars = d.by_tf[leg.tf]
    return map_rows(leg.strategy.prepare(bars, d.filt), bars, d.entry.index, tf)


def run_legs(*, legs: list[Leg], schedule: list[tuple[pd.Timestamp, int | None]],
             data: dict[str, InstrumentData], specs: dict[str, SymbolSpec], costs: CostModel,
             fx: AudConverter, risk: RiskCfg, mode: Mode, run_id: str = "adhoc",
             tf: pd.Timedelta = H1, news: NewsCalendar | None = None) -> Result:
    """One account on the ``tf`` timeline; ``schedule`` = sorted (signal time from, leg index).
    Signals before the first schedule entry are not generated (warm-up); a ``None`` leg ends
    new entries from then on (open positions are still managed)."""
    t0 = time.perf_counter()
    if any(lg.news_filter for lg in legs) and news is None:
        raise ValueError("a leg uses the news filter but no calendar was given")
    sched_t = [s for s, _ in schedule]
    sched_k = [k for _, k in schedule]
    insts = signal_order(list(data), risk.instrument_priority)
    pairs = {n: (d.base, d.quote) for n, d in data.items()}
    limits = RiskLimits(risk, mode, pairs)
    broker = SimBroker(costs, fx, {n: specs[n].contract_size for n in insts},
                       {n: specs[n].quote_ccy for n in insts}, balance_aud=risk.account_start_aud,
                       bar=tf)

    prep: dict[str, list[dict[str, Any]]] = {}
    for n, d in data.items():
        prep[n] = []
        for lg in legs:
            pf = prepare_leg(lg, d, tf)
            prep[n].append({c: pf[c].to_numpy() for c in pf.columns})
    arr = {n: (d.entry.index, d.entry["open"].to_numpy(), d.entry["high"].to_numpy(),
               d.entry["low"].to_numpy(), d.entry["close"].to_numpy()) for n, d in data.items()}
    timeline = sorted(set().union(*[set(d.entry.index) for d in data.values()]))
    rolls = sorted(set().union(*[set(d.filt["close_time"]) for d in data.values()]))
    ptr = dict.fromkeys(insts, 0)
    last_close: dict[str, float] = {}
    pending: dict[str, tuple[Order, DecisionRecord]] = {}
    leg_of: dict[str, int] = {}          # decision_id -> leg index
    exit_next: set[int] = set()          # pids to close at their next bar open (signal exits)
    decisions: list[DecisionRecord] = []
    eq_t, eq_v = [], []
    ri, day = 0, 0

    def equity(t: pd.Timestamp) -> float:
        return broker.balance_aud + broker.unrealised_aud(t, last_close)

    def open_risks() -> list[OpenRisk]:
        out = [OpenRisk(p.instrument, p.direction, p.order.risk_frac) for p in broker.positions
               if p.pid not in exit_next]
        out += [OpenRisk(o.instrument, o.direction, o.risk_frac) for o, _ in pending.values()]
        return out

    def record(t: pd.Timestamp, inst: str, sig, status: Status, code: ReasonCode,
               values: dict[str, Any], name: str) -> DecisionRecord:
        rec = DecisionRecord(t, inst, "long" if sig.direction > 0 else "short", name,
                             sig.setup, status, code, values, run_id=run_id)
        decisions.append(rec)
        return rec

    def active_leg(t: pd.Timestamp) -> int | None:
        i = bisect.bisect_right(sched_t, t) - 1
        return sched_k[i] if i >= 0 else None

    for t in timeline:
        # 1. rollovers passed since the previous step
        while ri < len(rolls) and rolls[ri] <= t:
            b = rolls[ri]
            if last_close:
                broker.charge_rollover(b, last_close)
                day += 1
                limits.on_day_roll(day, equity(b))
            ri += 1
        # 2. signal exits, fills and stops
        here = []
        for n in insts:
            idx = arr[n][0]
            i = ptr[n]
            if i < len(idx) and idx[i] == t:
                here.append((n, i))
                ptr[n] = i + 1
        just: set[int] = set()
        for n, i in here:
            _, o, h, lo, _ = arr[n]
            for p in [q for q in broker.positions if q.instrument == n and q.pid in exit_next]:
                exit_next.discard(p.pid)
                tr = broker.close_at(p, t, o[i], "SIGNAL_EXIT")
                limits.on_trade_closed(tr.net_aud)
            if n in pending:
                order, rec = pending.pop(n)
                k = leg_of[order.decision_id]
                # After a data gap the fill comes later than the signal's bar close: re-check
                # the blackout at the actual entry time (gate review 2026-12-18).
                late = news.blackout(n, t) if (news is not None and legs[k].news_filter) \
                    else None
                p = None if late is not None else broker.fill_entry(order, t, o[i])
                name = legs[k].strategy.name
                if late is not None:
                    decisions.remove(rec)
                    record(order.signal_time, n, _SigView(order), Status.CANCELLED,
                           ReasonCode.NEWS_BLACKOUT, late, name)
                elif p is None:
                    decisions.remove(rec)
                    record(order.signal_time, n, _SigView(order), Status.CANCELLED,
                           ReasonCode.MARKET_CLOSED, {"symbol": n}, name)
                else:
                    just.add(p.pid)
            for tr in broker.process_bar(n, t, o[i], h[i], lo[i], just):
                limits.on_trade_closed(tr.net_aud)
        for n, i in here:
            last_close[n] = arr[n][4][i]
        # 3. at bar close
        close_t = t + tf
        eq = equity(close_t)
        eq_t.append(close_t)
        eq_v.append(eq)
        k_new = active_leg(close_t)
        for n, i in here:
            for p in broker.positions:
                if p.instrument != n:
                    continue
                k = leg_of[p.order.decision_id]
                if not prep[n][k]["act"][i]:
                    continue
                row = {c: a[i] for c, a in prep[n][k].items()}
                strat = legs[k].strategy
                p.stop = strat.trail(p.direction, p.stop, p.extreme, row)
                ex = getattr(strat, "exit_at", None)
                if ex is not None and ex(p.direction, row):
                    exit_next.add(p.pid)
            if k_new is None or not prep[n][k_new]["act"][i]:
                continue
            leg = legs[k_new]
            row = {c: a[i] for c, a in prep[n][k_new].items()}
            sig = leg.strategy.signal_at(row)
            if sig is None:
                continue
            name = leg.strategy.name
            if leg.news_filter:
                hit = news.blackout(n, close_t)
                if hit is not None:
                    record(close_t, n, sig, Status.SKIPPED, ReasonCode.NEWS_BLACKOUT, hit, name)
                    continue
            spec = specs[n]
            new = OpenRisk(n, sig.direction, risk.risk_per_trade)
            chk = limits.check_entry(new, open_risks(), eq, close_t,
                                     friday_cutoff_ny_hour=leg.friday_cutoff_ny_hour)
            shadow = limits.shadow_active() if mode == "research" else None
            if not chk.ok:
                record(close_t, n, sig, Status.SKIPPED, chk.reason, chk.values, name)
                continue
            px = arr[n][4][i]
            per_pt = float(fx.aud_per_point_per_lot(spec.contract_size, spec.point,
                                                     spec.quote_ccy, close_t)[0])
            q2a = float(fx.to_aud(1.0, spec.quote_ccy, close_t)[0])
            mpl = margin_per_lot_aud(spec.contract_size, px, q2a,
                                     risk.margin_leverage[data[n].kind])
            sz = size_position(mode=mode, equity_aud=eq, risk_frac=risk.risk_per_trade,
                               stop_dist=sig.stop_dist, aud_per_point_per_lot=per_pt, spec=spec,
                               margin_per_lot_aud=mpl,
                               free_margin_aud=eq - broker.used_margin_aud() - sum(
                                   o.lots * o.margin_per_lot_aud for o, _ in pending.values()))
            if not sz.ok:
                record(close_t, n, sig, Status.SKIPPED, sz.reason, sz.values, name)
                continue
            vals = {"lots": round(sz.lots, 4), "risk_aud": sz.risk_aud,
                    "stop_dist": sig.stop_dist}
            rec = record(close_t, n, sig, Status.EXECUTED, ReasonCode.OK, vals, name)
            leg_of[rec.decision_id] = k_new
            if shadow is not None:
                shadow.would_skip.append({"signal_time": close_t, "instrument": n,
                                          "decision_id": rec.decision_id})
            pending[n] = (Order(n, sig.direction, sz.lots, sig.stop_dist, sig.tp_dist,
                                sig.stop_type_entry, risk.risk_per_trade, mpl, rec.decision_id,
                                sig.setup, close_t), rec)

    # end of data: close everything at the last close; cancel unfilled orders
    end_t = timeline[-1] + tf if timeline else pd.Timestamp(0, tz="UTC")
    for p in list(broker.positions):
        broker.close_at(p, end_t, last_close[p.instrument], "END_OF_DATA")
    for n, (order, rec) in pending.items():
        decisions.remove(rec)
        record(order.signal_time, n, _SigView(order), Status.EXPIRED, ReasonCode.MARKET_CLOSED,
               {"symbol": n}, legs[leg_of[order.decision_id]].strategy.name)
    if eq_t:
        eq_v[-1] = broker.balance_aud
    trades = _frame(broker.trades)
    if not trades.empty:
        trades["leg"] = trades["decision_id"].map(leg_of)
    return Result(
        trades=trades,
        decisions=pd.DataFrame([d.to_row() for d in decisions]),
        equity=pd.Series(eq_v, index=pd.DatetimeIndex(eq_t), name="equity_aud"),
        shadow_pauses=[{"start_day": s.start_day, "end_day": s.end_day, "streak": s.streak,
                        "would_skip": s.would_skip} for s in limits.shadow],
        max_loss_streak=limits.max_streak,
        stats={"seconds": time.perf_counter() - t0, "bars": len(timeline),
               "final_balance_aud": broker.balance_aud},
    )


@dataclass(frozen=True)
class _SigView:
    """Minimal signal view rebuilt from an order (for CANCELLED/EXPIRED records)."""

    order: Order

    @property
    def direction(self) -> int:
        return self.order.direction

    @property
    def setup(self) -> str:
        return self.order.setup


def _frame(trades: list[Trade]) -> pd.DataFrame:
    if not trades:
        return pd.DataFrame()
    df = pd.DataFrame([t.__dict__ for t in trades])
    return df.sort_values("exit_time").reset_index(drop=True)

