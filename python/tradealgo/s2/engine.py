"""Study 2 daily portfolio engine (strategy B, Clenow core model as amended by Addenda A-G).

Rules implemented (pre-registration §4 strategy B; A-changes; B1-B4; C3; C5; G1):
- Trend filter: EMA(fast) above EMA(slow) = long only; below = short only.
- Entry signal at a bar's real close: the close is the highest (lowest) close of the last
  ``breakout`` closes, the current one included.
- Exit: at a close that is ``stop_atr`` x ATR or more against the position from its best close
  since entry (ATR at that same close, Wilder). The stop is recomputed every close and may
  loosen. A triggered exit stands.
- Entries and exits fill at the market's next D1 open (bid; buys pay the spread; one spread of
  slippage per side). Sizing: ``risk_per_trade`` of equity at the initial stop distance.
- Cluster caps and the total cap are on initial risk; a pending entry counts from its decision,
  an exiting position until its exit fills at the open (processed as its own event, so the room
  is free for every later close in every market).
- Each bar is processed at its real close (C5); AUD conversion is point-in-time.
- Roll hook (G1): optional additive offsets per market make signals, ATR, stops and P&L use a
  back-adjusted series. Not active until the roll method is ruled on.

Outputs on real data are sealed: only counts leave the engine while the study is blind (G2).
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any

import numpy as np
import pandas as pd

from tradealgo.core.decisions import DecisionRecord, ReasonCode, Status
from tradealgo.s2.costs import Costs, require_real_costs
from tradealgo.s2.financing import financing_nights
from tradealgo.s2.fx import PointInTimeFX
from tradealgo.s2.specs import Market, Params
from tradealgo.s2.timing import check_point_in_time
from tradealgo.strategy.indicators import atr, ema
from tradealgo.studies import StudyConfig, require_unblind_allowed

MT5_WEEKDAY = {1: "Mon", 2: "Tue", 3: "Wed", 4: "Thu", 5: "Fri"}
# A bar's open is placed just after the previous close of the same market: after every close at
# that instant, before any later close (D1 bars have no stored open time).
OPEN_AFTER_CLOSE = pd.Timedelta(microseconds=1)


class SealedError(RuntimeError):
    """Raised when sealed (performance) output is requested without permission."""


class Sealed:
    """Holds performance output (trades with prices/P&L, equity). Real-data output opens only
    through the study guards and real costs; synthetic-price output opens for tests."""

    def __init__(self, payload: dict[str, Any], synthetic: bool, costs: Costs) -> None:
        self.__payload = payload
        self.__synthetic = synthetic
        self.__costs = costs

    def __repr__(self) -> str:
        return "<sealed performance output>"

    def open_synthetic(self) -> dict[str, Any]:
        if not self.__synthetic:
            raise SealedError("real-data output: use open(cfg) after unblinding is allowed")
        return self.__payload

    def open(self, cfg: StudyConfig) -> dict[str, Any]:
        require_unblind_allowed(cfg)
        require_real_costs(self.__costs)
        return self.__payload


@dataclass
class MarketBars:
    """D1 bars for one market: columns day, open, high, low, close, close_utc (tz-aware)."""

    market: Market
    bars: pd.DataFrame
    first_entry_day: Any                      # date: no entries before (test start / C3)
    offsets: pd.Series | None = None          # G1 roll hook: additive back-adjustment per bar


@dataclass
class RunResult:
    counts: dict[str, Any]                    # safe while blind
    decisions: pd.DataFrame                   # safe columns only (no AUD amounts)
    sealed: Sealed
    trade_dates: pd.DataFrame = field(repr=False, default_factory=pd.DataFrame)  # G4 only


def indicators(b: pd.DataFrame, p: Params) -> pd.DataFrame:
    """Causal indicators and entry signals for one market (values at bar i use bars <= i)."""
    c = b["close"]
    out = pd.DataFrame(index=b.index)
    out["ema_f"] = ema(c, p.ema_fast)
    out["ema_s"] = ema(c, p.ema_slow)
    out["atr"] = atr(b["high"], b["low"], c, p.atr)
    hh = c.rolling(p.breakout, min_periods=p.breakout).max()
    ll = c.rolling(p.breakout, min_periods=p.breakout).min()
    ok = out[["ema_f", "ema_s", "atr"]].notna().all(axis=1) & hh.notna()
    out["long"] = ok & (out["ema_f"] > out["ema_s"]) & (c >= hh)
    out["short"] = ok & (out["ema_f"] < out["ema_s"]) & (c <= ll)
    return out


def run(data: dict[str, MarketBars], params: Params, *, priority: list[str], caps: dict[str, float],
        risk_per_trade: float, fx: PointInTimeFX, costs: Costs, mode: str = "research",
        sizing_equity: float | None = None, account_aud: float = 5000.0, synthetic: bool = False,
        entry_schedule: dict[str, dict[int, int]] | None = None, strategy_name: str = "S2-B",
        test_end: Any = None) -> RunResult:
    """Run the portfolio. ``mode``: "research" (fractional lots) or "realistic" (lot steps and
    min lot). ``sizing_equity``: fixed equity for sizing (None = mark-to-market equity).
    ``entry_schedule``: market -> {bar index: direction} replaces the rule's entry signals
    (random-entry benchmark); exits, sizing, caps and costs are unchanged."""
    if mode not in ("research", "realistic"):
        raise ValueError(mode)
    prep: dict[str, dict[str, Any]] = {}
    events = []
    rank = {m: i for i, m in enumerate(priority)}
    for m, md in data.items():
        b = md.bars.reset_index(drop=True).copy()
        if md.offsets is not None:                       # G1 back-adjusted series
            off = md.offsets.reset_index(drop=True)
            for col in ("open", "high", "low", "close"):
                b[col] = b[col] + off
        ind = indicators(b, params)
        days = pd.to_datetime(b["day"]).dt.date
        prep[m] = {"b": b, "ind": ind, "days": days.to_numpy(), "cu": list(b["close_utc"]),
                   "o": b["open"].to_numpy(float), "c": b["close"].to_numpy(float),
                   "h": b["high"].to_numpy(float), "lo": b["low"].to_numpy(float),
                   "atr": ind["atr"].to_numpy(float), "long": ind["long"].to_numpy(bool),
                   "short": ind["short"].to_numpy(bool), "spec": md.market,
                   "first": md.first_entry_day}
        cu = list(b["close_utc"])
        for i, t in enumerate(cu):
            events.append((t, 1, rank[m], m, i))                    # the bar's close
            if i:                                                    # its open: just after
                events.append((cu[i - 1] + OPEN_AFTER_CLOSE, 0, rank[m], m, i))   # prev close
    events.sort()

    fx.last_used = None                          # no state carried over from another run
    cash = account_aud
    pos: dict[str, dict[str, Any]] = {}
    pend: dict[str, dict[str, Any]] = {}
    trades: list[dict[str, Any]] = []
    decisions: list[DecisionRecord] = []
    eq_t, eq_v = [], []
    mtm: dict[str, float] = {}
    queue = {m: sorted(v.items()) for m, v in (entry_schedule or {}).items()}
    risk_ratio: list[tuple[str, float]] = []

    def spread_px(m: str) -> float:
        return costs.spread_points[m] * prep[m]["spec"].point

    def committed(cluster: str | None) -> float:
        tot = 0.0
        for d in (pos, pend):
            for mm, x in d.items():
                if x.get("kind", "enter") == "enter" and (cluster is None
                                                          or prep[mm]["spec"].cluster == cluster):
                    tot += x["risk_frac"]
        return tot

    for t, kind, _, m, i in events:
        pm = prep[m]
        spec: Market = pm["spec"]
        # 1) open event: fills at this bar's open; a filled exit frees cap room at once, for
        #    every later close in every market (G4 regression)
        if kind == 0:
            if not (m in pend and pend[m]["fill_idx"] == i):
                continue
            x = pend.pop(m)
            t_fill = pm["cu"][i - 1]                       # rates known by the previous close
            sp = spread_px(m)
            if x["kind"] == "enter":
                d = x["dir"]
                if d > 0:
                    px = pm["o"][i] + sp + costs.slippage_spreads * sp
                else:
                    px = pm["o"][i] - costs.slippage_spreads * sp
                pos[m] = {**x, "entry_idx": i, "entry_px": px, "entry_bid": pm["o"][i],
                          "best": None,
                          "aud_entry": fx.aud_per(spec.quote_ccy, t_fill)}
            else:
                p0 = pos.pop(m)
                d = p0["dir"]
                if d > 0:
                    px = pm["o"][i] - costs.slippage_spreads * sp
                else:
                    px = pm["o"][i] + sp + costs.slippage_spreads * sp
                trades.append(_close(p0, m, i, px, x["reason"], pm, fx, costs, t_fill,
                                     bid=pm["o"][i]))
                cash += trades[-1]["net_aud"]
                mtm.pop(m, None)
            continue
        # 2) open position: trail and exit trigger at this close
        if m in pos:
            p0 = pos[m]
            c = pm["c"][i]
            p0["best"] = c if p0["best"] is None else (max(p0["best"], c) if p0["dir"] > 0
                                                      else min(p0["best"], c))
            a = pm["atr"][i]
            mtm[m] = (c - p0["entry_px"]) * p0["dir"] * p0["lots"] * spec.contract_size * \
                fx.aud_per(spec.quote_ccy, t)
            hit = (c <= p0["best"] - params.stop_atr * a) if p0["dir"] > 0 else \
                (c >= p0["best"] + params.stop_atr * a)
            if hit and m not in pend:
                if i + 1 < len(pm["c"]):
                    pend[m] = {"kind": "exit", "fill_idx": i + 1, "reason": "TRAIL_STOP",
                               "risk_frac": 0.0}
                else:
                    trades.append(_close(p0, m, i, c, "END_OF_TEST", pm, fx, costs, t,
                                         at_close=True))
                    cash += trades[-1]["net_aud"]
                    pos.pop(m)
                    mtm.pop(m, None)
        # 3) flat: entry signal
        elif m not in pend and pm["days"][i] >= pm["first"] and (test_end is None
                                                                 or pm["days"][i] <= test_end):
            d = 0
            if entry_schedule is not None:
                q = queue.get(m, [])
                if q and q[0][0] <= i and not math.isnan(pm["atr"][i]):
                    d = q.pop(0)[1]
            elif pm["long"][i]:
                d = 1
            elif pm["short"][i]:
                d = -1
            if d:
                decisions.append(_enter(m, i, d, t, pm, spec, params, caps, risk_per_trade, fx,
                                        mode, sizing_equity, cash + sum(mtm.values()),
                                        committed, pend, risk_ratio, strategy_name))
        eq_t.append(t)
        eq_v.append(cash + sum(mtm.values()))

    # end of data: close what is still open at its last close
    for m in list(pos):
        pm = prep[m]
        i = len(pm["c"]) - 1
        trades.append(_close(pos.pop(m), m, i, pm["c"][i], "END_OF_TEST", pm, fx, costs,
                             pm["cu"][i], at_close=True))
        cash += trades[-1]["net_aud"]
    if eq_t:
        eq_v[-1] = cash

    tr = pd.DataFrame(trades)
    dec = pd.DataFrame([{"market": r.symbol, "signal_time_utc": r.signal_time_utc,
                         "direction": r.direction, "status": r.status.value,
                         "reason_code": r.reason_code.value} for r in decisions])
    equity = pd.Series(eq_v, index=pd.DatetimeIndex(eq_t), name="equity_aud")
    counts = _counts(tr, dec, risk_ratio, data, mode)
    td = tr[["market", "direction", "entry_day", "exit_day"]].copy() if len(tr) else pd.DataFrame(
        columns=["market", "direction", "entry_day", "exit_day"])
    payload = {"trades": tr, "equity": equity, "costs_label": costs.label}
    return RunResult(counts=counts, decisions=dec, sealed=Sealed(payload, synthetic, costs),
                     trade_dates=td)


def _enter(m, i, d, t, pm, spec, params, caps, risk_per_trade, fx, mode, sizing_equity, mtm_eq,
           committed, pend, risk_ratio, strategy_name) -> DecisionRecord:
    direction = "long" if d > 0 else "short"
    setup = f"EMA{params.ema_fast}/{params.ema_slow} + {params.breakout}-close breakout"

    def rec(status: Status, code: ReasonCode, **values: Any) -> DecisionRecord:
        return DecisionRecord(signal_time_utc=t.to_pydatetime(), symbol=m, direction=direction,
                              strategy=strategy_name, setup=setup, status=status,
                              reason_code=code, values=values)

    if i + 1 >= len(pm["c"]):
        return rec(Status.EXPIRED, ReasonCode.END_OF_TEST)
    eq = sizing_equity if sizing_equity is not None else mtm_eq
    stop = params.stop_atr * pm["atr"][i]
    fx.last_used = None                          # audit this decision's own lookups (C5)
    per_lot = stop * spec.contract_size * fx.aud_per(spec.quote_ccy, t)
    check_point_in_time({"fx": fx.last_used}, t)
    lots = risk_per_trade * eq / per_lot
    finite = math.isfinite(lots)                 # NaN with placeholder costs + MTM equity
    stepped_lots = math.floor(lots / spec.volume_step + 1e-9) * spec.volume_step if finite \
        else math.nan
    below_min = finite and stepped_lots < spec.volume_min - 1e-12
    if mode == "realistic":
        stepped = stepped_lots
        if below_min:
            min_risk = spec.volume_min * per_lot
            return rec(Status.SKIPPED, ReasonCode.BELOW_MIN_LOT, lots=lots,
                       min_lot=spec.volume_min, min_lot_risk_aud=min_risk,
                       account_needed_aud=min_risk / risk_per_trade)
        lots = stepped
    risk_frac = lots * per_lot / eq
    for name, cap, cl in ((spec.cluster, caps[spec.cluster], spec.cluster),
                          ("total", caps["total"], None)):
        cur = committed(cl)
        if cur + risk_frac > cap + 1e-12:
            return rec(Status.SKIPPED, ReasonCode.RISK_LIMIT, limit=name, current=round(cur, 6),
                       max=cap)
    if mode == "realistic":
        risk_ratio.append((m, risk_frac / risk_per_trade))
    if mode == "research":                         # G3: would this trade fail the min lot?
        risk_ratio.append((m, -1.0 if below_min else stepped_lots * per_lot / eq / risk_per_trade))
    pend[m] = {"kind": "enter", "fill_idx": i + 1, "dir": d, "lots": lots, "risk_frac": risk_frac,
               "risk_aud": risk_frac * eq, "stop_dist": stop, "signal_idx": i}
    return rec(Status.EXECUTED, ReasonCode.OK, lots=lots, risk_aud=risk_frac * eq)


def _close(p0, m, i, px, reason, pm, fx, costs, t_fill, at_close: bool = False,
           bid: float | None = None) -> dict[str, Any]:
    spec: Market = pm["spec"]
    d = p0["dir"]
    aud_exit = fx.aud_per(spec.quote_ccy, t_fill)
    gross = (px - p0["entry_px"]) * d * p0["lots"] * spec.contract_size * aud_exit
    bid = px if bid is None else bid             # at-close exits: no spread applied
    gross_mid = (bid - p0["entry_bid"]) * d * p0["lots"] * spec.contract_size * aud_exit
    entry_day, exit_day = pm["days"][p0["entry_idx"]], pm["days"][i]
    nights = financing_nights(entry_day, exit_day, MT5_WEEKDAY[spec.triple_weekday]) \
        if exit_day > entry_day else 0
    rate = costs.fin_long[m] if d > 0 else costs.fin_short[m]
    notional = p0["entry_px"] * p0["lots"] * spec.contract_size * p0["aud_entry"]
    fin = rate / 365.0 * nights * notional
    comm = costs.commission_aud_rt[m] * p0["lots"]
    net = gross + fin - comm
    return {"market": m, "direction": "long" if d > 0 else "short", "entry_day": entry_day,
            "exit_day": exit_day, "entry_idx": p0["entry_idx"], "exit_idx": i,
            "signal_idx": p0["signal_idx"], "entry_px": p0["entry_px"], "exit_px": px,
            "lots": p0["lots"], "risk_aud": p0["risk_aud"], "stop_dist": p0["stop_dist"],
            "gross_aud": gross, "gross_mid_aud": gross_mid, "financing_aud": fin,
            "commission_aud": comm, "net_aud": net,
            "r": net / p0["risk_aud"] if p0["risk_aud"] else np.nan, "nights": nights,
            "exit_reason": reason, "exit_at_close": at_close}


def _counts(tr: pd.DataFrame, dec: pd.DataFrame, risk_ratio, data, mode) -> dict[str, Any]:
    """Counts only (G2): no prices, P&L, returns, R or dates."""
    markets = list(data)
    out: dict[str, Any] = {"mode": mode, "n_trades": len(tr),
                           "trades_per_market": {m: int((tr["market"] == m).sum()) if len(tr)
                                                 else 0 for m in markets}}
    if len(tr):
        out["trades_by_direction"] = tr["direction"].value_counts().to_dict()
        out["exits_by_reason"] = tr["exit_reason"].value_counts().to_dict()
    if len(dec):
        out["signals_per_market"] = dec["market"].value_counts().reindex(markets, fill_value=0) \
            .astype(int).to_dict()
        out["decisions_by_reason"] = dec.groupby(["status", "reason_code"]).size() \
            .rename("n").reset_index().to_dict("records")
        sk = dec[dec["reason_code"] == ReasonCode.BELOW_MIN_LOT.value].groupby("market").size()
        sig = dec.groupby("market").size()
        out["min_lot_skip_share"] = {m: round(float(sk.get(m, 0) / sig[m]), 4) if m in sig
                                     else None for m in markets}
    if risk_ratio and mode == "research":
        rr = pd.DataFrame(risk_ratio, columns=["market", "ratio"])
        out["research_trades_below_min_lot_share"] = {
            m: round(float((g["ratio"] < 0).mean()), 4) for m, g in rr.groupby("market")}
        out["research_trades_below_min_lot_total"] = round(float((rr["ratio"] < 0).mean()), 4)
    elif risk_ratio:
        rr = pd.DataFrame(risk_ratio, columns=["market", "ratio"])
        out["risk_vs_target"] = {m: {k: round(float(v), 3) for k, v in g["ratio"].describe(
            percentiles=[0.05, 0.5, 0.95]).items() if k in ("count", "min", "5%", "50%", "95%",
                                                             "max")}
                                 for m, g in rr.groupby("market")}
    return out
