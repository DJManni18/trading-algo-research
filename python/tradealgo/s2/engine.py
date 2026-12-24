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
- Each open is an event at the market's real session open (H1: ``timing.session_open_utc``,
  never before the previous close); at the same instant closes come first. A pending entry
  counts toward the caps from its decision, an exiting position until its exit fills; the room
  and the fill's P&L are visible only to orders at or after the open.
- Positions still open at the end close at their last close with full exit spread and slippage
  (H1). NaN risk raises (H1). Cap skips carry ``CLUSTER_CAP`` (§3).
- Each bar is processed at its real close (C5); AUD conversion is point-in-time.
- Rolls (G1/H4): optional additive offsets per market make signals, ATR, stops and P&L use the
  adjusted series (the gap between contracts is never P&L); financing notional uses the real
  price.
- Addendum K: financing booked nightly at each B3 rollover on that night's real close and the
  latest AUD rate; exit P&L converts at the rate known at the fill; half the commission at each
  fill; each position marked at its own market's closes; at one instant all closes, then
  decisions (priority order), then opens. Daily P&L is dated by each bar's own trading date
  (K2/K3) and gives the daily series the criteria use.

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
from tradealgo.s2.timing import check_point_in_time, session_open_utc
from tradealgo.strategy.indicators import atr, ema
from tradealgo.studies import StudyConfig, require_unblind_allowed

MT5_WEEKDAY = {1: "Mon", 2: "Tue", 3: "Wed", 4: "Thu", 5: "Fri"}
# same instant (H1, K1/S5): rollovers and closes, then entry decisions, then opens
ROLL_EV, CLOSE_EV, DECIDE_EV, OPEN_EV = 0, 1, 2, 3
NY = "America/New_York"
AFTER = pd.Timedelta(microseconds=1)      # an open is never at or before the previous close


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

    def derive(self, fn: Any) -> Sealed:
        """A new sealed object holding ``fn(payload)``: summaries stay sealed (criterion 7)."""
        return Sealed(fn(self.__payload), self.__synthetic, self.__costs)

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
    offsets: pd.Series | None = None          # G1/H4: additive roll adjustment per bar


@dataclass
class RunResult:
    counts: dict[str, Any]                    # safe while blind
    decisions: pd.DataFrame                   # safe columns only (no AUD amounts)
    sealed: Sealed
    trade_dates: pd.DataFrame = field(repr=False, default_factory=pd.DataFrame)  # G4 only
    # H5: per research-mode entry, the account at which 0.5% risk reaches the minimum lot
    # (minimum lot x stop x contract size x AUD rate / risk). Volatility only, no P&L.
    min_lot_accounts: pd.DataFrame = field(repr=False, default_factory=pd.DataFrame)


class ReplayEntries:
    """Criterion 5 stress (K6.3, independent version's choice): the base run's trade list is
    repriced at stressed costs. Entries only at its signal bars, in its directions; sizing is
    recomputed (stressed account), and caps and the minimum lot are not re-applied (a realistic
    trade below the minimum keeps zero lots). Exits follow the rule on the same prices."""

    replay = True

    def __init__(self, trades: pd.DataFrame) -> None:
        self.want = {(m, int(i)): (1 if d == "long" else -1) for m, i, d in
                     zip(trades["market"], trades["signal_idx"], trades["direction"],
                         strict=True)}

    def pick(self, m: str, i: int) -> int:
        return self.want.get((m, i), 0)

    def blocked(self, m: str, i: int) -> None:
        raise RuntimeError(f"replayed entry {m} bar {i} was not executed")


def stop_hit(close: float, best: float, atr_now: float, k: float, d: int) -> bool:
    """Exit rule: the close is ``k`` x ATR or more against the position from its best close
    ("or more": equality exits)."""
    return close <= best - k * atr_now if d > 0 else close >= best + k * atr_now


def open_times(close_utc: list, session_open: list) -> list:
    """Open event time of each bar (H1): its real session open, but never at or before the
    previous close (bar 0 has no open event)."""
    return [None] + [max(close_utc[i - 1] + AFTER, session_open[i])
                     for i in range(1, len(close_utc))]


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
        entry_policy: Any = None, strategy_name: str = "S2-B", test_end: Any = None,
        test_start: Any = None) -> RunResult:
    """Run the portfolio. ``mode``: "research" (fractional lots) or "realistic" (lot steps and
    min lot). ``sizing_equity``: fixed equity for sizing (None = mark-to-market equity).
    ``entry_policy``: replaces the rule's entry signals (random-entry benchmark, criterion 7):
    ``pick(market, i) -> direction or 0`` is asked on each flat in-test close and
    ``blocked(market, i)`` is told when a picked entry was not executed. Exits, sizing, caps,
    fills and costs are unchanged. ``test_start``: first day of the daily series (K2; default
    the earliest first entry day)."""
    if mode not in ("research", "realistic"):
        raise ValueError(mode)
    prep: dict[str, dict[str, Any]] = {}
    events = []
    rank = {m: i for i, m in enumerate(priority)}
    for m, md in data.items():
        b = md.bars.reset_index(drop=True).copy()
        off = np.zeros(len(b))
        if md.offsets is not None:                       # G1/H4 adjusted series
            off = md.offsets.reset_index(drop=True).to_numpy(float)
            if len(off) != len(b) or not np.isfinite(off).all():
                raise ValueError(f"{m}: roll offsets must be finite, one per bar")
            for col in ("open", "high", "low", "close"):
                b[col] = b[col] + off
        ind = indicators(b, params)
        days = pd.to_datetime(b["day"]).dt.date
        prep[m] = {"b": b, "ind": ind, "days": days.to_numpy(), "cu": list(b["close_utc"]),
                   "o": b["open"].to_numpy(float), "c": b["close"].to_numpy(float),
                   "h": b["high"].to_numpy(float), "lo": b["low"].to_numpy(float),
                   "atr": ind["atr"].to_numpy(float), "long": ind["long"].to_numpy(bool),
                   "short": ind["short"].to_numpy(bool), "spec": md.market,
                   "first": md.first_entry_day, "off": off}
        cu = list(b["close_utc"])
        pm_open = open_times(cu, list(session_open_utc(b["day"], md.market.open_hour_ny)))
        prep[m]["ou"] = pm_open
        for i, t in enumerate(cu):
            if i:
                if not pm_open[i] < t:
                    raise ValueError(f"{m}: bar {i} opens at {pm_open[i]}, not before its close")
                events.append((pm_open[i], OPEN_EV, rank[m], m, i))
            events.append((t, CLOSE_EV, rank[m], m, i))
            events.append((t, DECIDE_EV, rank[m], m, i))
    first_day = min(pd.Timestamp(prep[m]["days"][0]) for m in prep)
    last_day = max(pd.Timestamp(prep[m]["days"][-1]) for m in prep)
    for d in pd.bdate_range(first_day, last_day):       # B3 rollovers: 17:00 NY, Mon-Fri
        events.append((pd.Timestamp(d.date()).replace(hour=17).tz_localize(NY).tz_convert("UTC"),
                       ROLL_EV, -1, "", d.date()))
    events.sort(key=lambda e: (e[0], e[1], e[2]))

    fx.last_used = None                          # no state carried over from another run
    cash = account_aud
    pos: dict[str, dict[str, Any]] = {}
    pend: dict[str, dict[str, Any]] = {}
    trades: list[dict[str, Any]] = []
    decisions: list[DecisionRecord] = []
    eq_t, eq_v = [], []
    mtm: dict[str, float] = {}
    ledger: dict[Any, float] = {}                # K2: AUD amount per trading date

    def book(day: Any, amount: float) -> None:
        ledger[day] = ledger.get(day, 0.0) + amount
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

    def exit_fill(m: str, raw: float, d: int) -> float:
        sp = spread_px(m)
        return raw - costs.slippage_spreads * sp if d > 0 else \
            raw + sp + costs.slippage_spreads * sp

    just_closed: set = set()
    for t, kind, _, m, i in events:
        # 0) rollover ending server day i (B3, K1): nightly financing on each open position
        if kind == ROLL_EV:
            for mm, p0 in pos.items():
                pmm = prep[mm]
                x_day = pmm["days"][pend[mm]["fill_idx"]] if mm in pend else pmm["days"][-1]
                if not (pmm["days"][p0["entry_idx"]] <= i < x_day):
                    continue
                sp_m: Market = pmm["spec"]
                j = int(np.searchsorted(pmm["days"], i, side="right")) - 1
                w = 3 if i.weekday() + 1 == sp_m.triple_weekday else 1
                real, xr = pmm["c"][j] - pmm["off"][j], fx.aud_per(sp_m.quote_ccy, t)
                amt = costs.financing_night(mm, i, p0["dir"], real, p0["lots"],
                                            sp_m.contract_size, sp_m.point, xr, w)   # M2c/M3
                div = costs.dividend_night(mm, i, p0["dir"], real, p0["lots"],
                                           sp_m.contract_size, xr, w)                # M2e
                p0["fin"] += amt
                p0["div"] += div
                p0["nights"] += w
                cash += amt + div
                book(i, amt + div)
            continue
        pm = prep[m]
        spec: Market = pm["spec"]
        # 1) open event at the real session open: fills; a filled exit frees cap room for
        #    every order at or after this time, in every market (G4, H1)
        if kind == OPEN_EV:
            if not (m in pend and pend[m]["fill_idx"] == i):
                continue
            x = pend.pop(m)
            sp = spread_px(m)
            if x["kind"] == "enter":
                d = x["dir"]
                if d > 0:
                    px = pm["o"][i] + sp + costs.slippage_spreads * sp
                else:
                    px = pm["o"][i] - costs.slippage_spreads * sp
                half = costs.commission_fill(m, px - pm["off"][i], x["lots"], spec.contract_size,
                                             fx.aud_per(spec.quote_ccy, t))   # K1/S3, M2b
                pos[m] = {**x, "entry_idx": i, "entry_px": px, "entry_bid": pm["o"][i],
                          "best": None, "fin": 0.0, "div": 0.0, "nights": 0, "comm_in": half}
                cash -= half
                book(pm["days"][i], -half)
            else:
                p0 = pos.pop(m)
                px = exit_fill(m, pm["o"][i], p0["dir"])
                tr_ = _close(p0, m, i, px, x["reason"], pm, fx, costs, t, bid=pm["o"][i])
                trades.append(tr_)
                flow = tr_["gross_aud"] - tr_.pop("_comm_exit")
                cash += flow
                book(pm["days"][i], flow - mtm.pop(m, 0.0))
            continue
        # 2) close: mark, trail and exit trigger (all closes at an instant come first, K1/S5)
        if kind == CLOSE_EV:
            if m not in pos:
                continue
            p0 = pos[m]
            c = pm["c"][i]
            p0["best"] = c if p0["best"] is None else (max(p0["best"], c) if p0["dir"] > 0
                                                      else min(p0["best"], c))
            a = pm["atr"][i]
            new = (c - p0["entry_px"]) * p0["dir"] * p0["lots"] * spec.contract_size * \
                fx.aud_per(spec.quote_ccy, t)
            book(pm["days"][i], new - mtm.get(m, 0.0))
            mtm[m] = new
            hit = stop_hit(c, p0["best"], a, params.stop_atr, p0["dir"])
            if hit and m not in pend and i + 1 < len(pm["c"]):
                pend[m] = {"kind": "exit", "fill_idx": i + 1, "reason": "TRAIL_STOP",
                           "risk_frac": 0.0}
            if i == len(pm["c"]) - 1:                  # market's own last bar (H1; I1 energy
                # 2024-04-05): close at this close with full exit costs, stop hit or not
                tr_ = _close(p0, m, i, exit_fill(m, c, p0["dir"]), "END_OF_TEST", pm, fx,
                             costs, t, at_close=True, bid=c)
                trades.append(tr_)
                flow = tr_["gross_aud"] - tr_.pop("_comm_exit")
                cash += flow
                book(pm["days"][i], flow - mtm.pop(m, 0.0))
                pos.pop(m)
                pend.pop(m, None)
                just_closed.add((m, i))
            continue
        # 3) decision at the close (after every close at this instant): flat markets only
        if m not in pos and m not in pend and (m, i) not in just_closed \
                and pm["days"][i] >= pm["first"] and (test_end is None
                                                      or pm["days"][i] <= test_end):
            d = 0
            if entry_policy is not None:
                d = entry_policy.pick(m, i)
            elif pm["long"][i]:
                d = 1
            elif pm["short"][i]:
                d = -1
            if d:
                rec = _enter(m, i, d, t, pm, spec, params, caps, risk_per_trade, fx, mode,
                             sizing_equity, cash + sum(mtm.values()), committed, pend,
                             risk_ratio, strategy_name,
                             replay=getattr(entry_policy, "replay", False))
                decisions.append(rec)
                if entry_policy is not None and rec.status is not Status.EXECUTED:
                    entry_policy.blocked(m, i)
        eq_t.append(t)
        eq_v.append(cash + sum(mtm.values()))

    # every position closes at its own market's last close inside the loop (H1, I1)
    if pos:
        raise RuntimeError(f"positions left open after their last bar: {sorted(pos)}")

    tr = pd.DataFrame(trades)
    dec = pd.DataFrame([{"market": r.symbol, "signal_time_utc": r.signal_time_utc,
                         "direction": r.direction, "status": r.status.value,
                         "reason_code": r.reason_code.value} for r in decisions])
    equity = pd.Series(eq_v, index=pd.DatetimeIndex(eq_t), name="equity_aud")
    counts = _counts(tr, dec, risk_ratio, data, mode)
    td = tr[["market", "direction", "entry_day", "exit_day"]].copy() if len(tr) else pd.DataFrame(
        columns=["market", "direction", "entry_day", "exit_day"])
    start = pd.Timestamp(test_start if test_start is not None
                         else min(md.first_entry_day for md in data.values()))
    days = sorted({pd.Timestamp(x) for pm in prep.values() for x in pm["days"]
                   if pd.Timestamp(x) >= start}
                  | {pd.Timestamp(x) for x, v in ledger.items() if v != 0.0})
    pnl = pd.Series({pd.Timestamp(k): v for k, v in ledger.items()}, dtype=float)
    if len(pnl) and pnl.index.min() < (days[0] if days else start):
        raise RuntimeError("K2: P&L dated before the first day of the test")
    daily = account_aud + pnl.reindex(days, fill_value=0.0).cumsum() if days else pd.Series(
        dtype=float)
    daily.name = "equity_aud"
    payload = {"trades": tr, "equity": equity, "daily_equity": daily, "costs_label": costs.label}
    mla = pd.DataFrame([(x[0], x[2], x[3]) for x in risk_ratio if mode == "research"],
                       columns=["market", "day", "account_needed_aud"])
    return RunResult(counts=counts, decisions=dec, sealed=Sealed(payload, synthetic, costs),
                     trade_dates=td, min_lot_accounts=mla)


def _enter(m, i, d, t, pm, spec, params, caps, risk_per_trade, fx, mode, sizing_equity, mtm_eq,
           committed, pend, risk_ratio, strategy_name, replay: bool = False) -> DecisionRecord:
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
    if not (math.isfinite(lots) and lots > 0):   # e.g. placeholder costs + MTM equity (H1)
        raise ValueError(f"{m} at {t}: risk is not a positive finite number (equity {eq}); "
                         "caps cannot be applied")
    stepped_lots = math.floor(lots / spec.volume_step + 1e-9) * spec.volume_step
    below_min = stepped_lots < spec.volume_min - 1e-12
    if mode == "realistic":
        stepped = stepped_lots
        if below_min and replay:                 # ReplayEntries: the trade stays, zero lots
            stepped = 0.0
        elif below_min:
            min_risk = spec.volume_min * per_lot
            return rec(Status.SKIPPED, ReasonCode.BELOW_MIN_LOT, lots=lots,
                       min_lot=spec.volume_min, min_lot_risk_aud=min_risk,
                       account_needed_aud=min_risk / risk_per_trade)
        lots = stepped
    risk_frac = lots * per_lot / eq
    for name, cap, cl in (() if replay else ((spec.cluster, caps[spec.cluster], spec.cluster),
                                             ("total", caps["total"], None))):
        cur = committed(cl)
        if cur + risk_frac > cap + 1e-12:
            return rec(Status.SKIPPED, ReasonCode.CLUSTER_CAP, limit=name,
                       current=round(cur, 6), max=cap)
    if mode == "realistic":
        risk_ratio.append((m, risk_frac / risk_per_trade, pm["days"][i], math.nan))
    if mode == "research":                         # G3/H5: would this trade fail the min lot?
        risk_ratio.append((m, -1.0 if below_min else stepped_lots * per_lot / eq / risk_per_trade,
                           pm["days"][i], spec.volume_min * per_lot / risk_per_trade))
    pend[m] = {"kind": "enter", "fill_idx": i + 1, "dir": d, "lots": lots, "risk_frac": risk_frac,
               "risk_aud": risk_frac * eq, "stop_dist": stop, "signal_idx": i}
    return rec(Status.EXECUTED, ReasonCode.OK, lots=lots, risk_aud=risk_frac * eq)


def _close(p0, m, i, px, reason, pm, fx, costs, t_fill, at_close: bool = False,
           bid: float | None = None) -> dict[str, Any]:
    spec: Market = pm["spec"]
    d = p0["dir"]
    aud_exit = fx.aud_per(spec.quote_ccy, t_fill)               # K1/S2: rate known at the fill
    gross = (px - p0["entry_px"]) * d * p0["lots"] * spec.contract_size * aud_exit
    bid = px if bid is None else bid             # at-close exits: no spread applied
    gross_mid = (bid - p0["entry_bid"]) * d * p0["lots"] * spec.contract_size * aud_exit
    entry_day, exit_day = pm["days"][p0["entry_idx"]], pm["days"][i]
    nights = financing_nights(entry_day, exit_day, MT5_WEEKDAY[spec.triple_weekday]) \
        if exit_day > entry_day else 0
    if nights != p0["nights"]:                   # the nightly charges must cover B3 exactly
        raise RuntimeError(f"{m}: {p0['nights']} nights charged, B3 gives {nights}")
    fin = p0["fin"]                              # booked nightly (K1/S1)
    div = p0["div"]                              # booked nightly (M2e)
    comm_exit = costs.commission_fill(m, px - pm["off"][i], p0["lots"], spec.contract_size,
                                      aud_exit)  # M2b: exit half on the exit fill's notional
    comm = p0["comm_in"] + comm_exit
    net = gross + fin + div - comm
    return {"market": m, "direction": "long" if d > 0 else "short", "entry_day": entry_day,
            "exit_day": exit_day, "entry_idx": p0["entry_idx"], "exit_idx": i,
            "signal_idx": p0["signal_idx"], "entry_px": p0["entry_px"], "exit_px": px,
            "lots": p0["lots"], "risk_aud": p0["risk_aud"], "stop_dist": p0["stop_dist"],
            "gross_aud": gross, "gross_mid_aud": gross_mid, "financing_aud": fin,
            "dividend_aud": div, "commission_aud": comm, "net_aud": net, "_comm_exit": comm_exit,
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
        rr = pd.DataFrame(risk_ratio, columns=["market", "ratio", "day", "account_needed"])
        out["research_trades_below_min_lot_share"] = {
            m: round(float((g["ratio"] < 0).mean()), 4) for m, g in rr.groupby("market")}
        out["research_trades_below_min_lot_total"] = round(float((rr["ratio"] < 0).mean()), 4)
    elif risk_ratio:
        rr = pd.DataFrame(risk_ratio, columns=["market", "ratio", "day", "account_needed"])
        out["risk_vs_target"] = {m: {k: round(float(v), 3) for k, v in g["ratio"].describe(
            percentiles=[0.05, 0.5, 0.95]).items() if k in ("count", "min", "5%", "50%", "95%",
                                                             "max")}
                                 for m, g in rr.groupby("market")}
    return out
