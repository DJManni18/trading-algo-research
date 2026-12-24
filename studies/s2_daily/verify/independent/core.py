"""Independent build (Addendum J3(b)) of everything after the Study 2 trade list.

Rules: PREREGISTRATION.md (with addenda, incl. M2/M3 costs) and INTERFACE.md only.
Judgement calls are listed in QUESTIONS.md; the Q numbers in comments refer to it.
K1-K2 are Addendum K.
"""
from __future__ import annotations

import datetime as dt
import json
from dataclasses import dataclass, field
from pathlib import Path
from statistics import NormalDist
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd

NORM = NormalDist()
NY = ZoneInfo("America/New_York")
UTC = dt.UTC
STRESS = 1.5
SUB_PERIODS = ((2013, 2015), (2016, 2018), (2019, 2021), (2022, 2024))
EULER = 0.5772156649015329


def parse_utc(text: str) -> dt.datetime:
    return dt.datetime.fromisoformat(text).astimezone(UTC)


def ny_time(day: dt.date, hour: int) -> dt.datetime:
    """Return `hour`:00 New York on `day` as UTC (DST aware)."""
    return dt.datetime(day.year, day.month, day.day, hour, tzinfo=NY).astimezone(UTC)


@dataclass
class Market:
    spec: dict
    day: list
    close_t: list
    open_: np.ndarray
    high: np.ndarray
    low: np.ndarray
    close: np.ndarray
    offset: np.ndarray

    def open_time(self, i: int) -> dt.datetime:
        """H1: B2 hour (later of two) on the day before, never before the previous close."""
        t = ny_time(self.day[i] - dt.timedelta(days=1), max(self.spec["open_hour_ny"]))
        return max(t, self.close_t[i - 1]) if i > 0 else t


class Fx:
    """Point-in-time conversion of one unit of a quote currency into AUD (C5)."""

    def __init__(self, frame: pd.DataFrame) -> None:
        self.series = {}
        for pair, g in frame.groupby("pair"):
            pts = sorted((parse_utc(t).timestamp(), float(r))
                         for t, r in zip(g.close_utc, g.rate, strict=True))
            self.series[pair] = (np.array([p[0] for p in pts]), np.array([p[1] for p in pts]))

    def rate(self, pair: str, t: dt.datetime) -> float:
        stamps, rates = self.series[pair]
        i = int(np.searchsorted(stamps, t.timestamp(), side="right")) - 1
        if i < 0:
            raise ValueError(f"no {pair} rate at or before {t}")
        return float(rates[i])

    def to_aud(self, ccy: str, t: dt.datetime) -> float:
        if ccy == "AUD":
            return 1.0
        if ccy == "EUR":
            return self.rate("EURAUD", t)
        usd = 1.0 / self.rate("AUDUSD", t)
        if ccy == "USD":
            return usd
        return usd / self.rate({"JPY": "USDJPY", "HKD": "USDHKD"}[ccy], t)


@dataclass
class Dataset:
    params: dict
    markets: dict
    fx: Fx
    costs: dict
    trades: pd.DataFrame
    inputs: dict
    path: Path
    benchmarks: dict  # M3: currency -> (day ordinals, annual fractions); empty in the old format


def load(path: Path, series: str = "file") -> Dataset:
    """Load one dataset. series='file' follows INTERFACE.md (file prices are the adjusted
    series); 'file_plus_offset' is a diagnostic reading only (Q1)."""
    def js(name: str):
        return json.loads((path / name).read_text())

    markets = {}
    for spec in js("markets.json"):
        b = pd.read_csv(path / "bars" / f"{spec['name']}.csv")
        if series == "file_plus_offset":
            for col in ("open", "high", "low", "close"):
                b[col] = b[col] + b["offset"]
        markets[spec["name"]] = Market(
            spec, [dt.date.fromisoformat(d) for d in b.day], [parse_utc(t) for t in b.close_utc],
            *(b[c].to_numpy(float) for c in ("open", "high", "low", "close", "offset")))
    costs, benchmarks = js("costs.json"), {}
    if costs.get("format") == "M2":
        for ccy, name in costs["benchmarks"].items():
            f = pd.read_csv(path / name).dropna()
            pts = sorted((dt.date.fromisoformat(d).toordinal(), float(r) / 100.0)
                         for d, r in zip(f.date, f.rate_pct, strict=True))
            benchmarks[ccy] = (np.array([x[0] for x in pts]), np.array([x[1] for x in pts]))
        costs = {n: {**c, "slippage_spreads": costs["slippage_spreads"]}
                 for n, c in costs["markets"].items()}
    return Dataset(js("params.json"), markets, Fx(pd.read_csv(path / "fx.csv")),
                   costs, pd.read_csv(path / "trades.csv"),
                   js("criteria_inputs.json"), path, benchmarks)


def step_value(table, day: dt.date) -> float:
    """M2 dated step table: the last row dated <= day (a plain number is constant)."""
    if not isinstance(table, list):
        return float(table)
    value = None
    for start, v in table:
        if dt.date.fromisoformat(start) > day:
            break
        value = float(v)
    if value is None:
        raise ValueError(f"dated table has no row on or before {day}")
    return value


def fixing(ds: Dataset, ccy: str, day: dt.date) -> float:
    """M3: the latest benchmark fixing dated on or before the rollover day."""
    days, rates = ds.benchmarks[ccy]
    i = int(np.searchsorted(days, day.toordinal(), side="right")) - 1
    if i < 0:
        raise ValueError(f"no {ccy} fixing on or before {day}")
    return float(rates[i])


def fill_commission(cost: dict, lots: float, price: float, size: float, fx: float,
                    stress: float) -> float:
    """Commission of one fill, AUD (positive). `price` is on the real series."""
    if "commission" not in cost:  # old format: AUD per lot, round turn (K1: half per fill)
        return cost["commission_aud_rt"] * stress * lots / 2.0
    spec = cost["commission"]
    value = spec["value"] * stress
    if spec["per"] == "round_turn":
        value /= 2.0
    elif spec["per"] != "side":
        raise ValueError(f"unknown commission basis {spec['per']}")
    if spec["kind"] == "per_lot":
        return lots * value
    if spec["kind"] == "pct_notional":
        return value * price * lots * size * fx
    raise ValueError(f"unknown commission kind {spec['kind']}")


def night_financing(ds: Dataset, cost: dict, sign: int, day: dt.date, weight: int, price: float,
                    point: float, size: float, lots: float, fx: float,
                    stressed: bool) -> float:
    """Signed AUD financing of one rollover (negative = paid)."""
    side = "long" if sign > 0 else "short"
    if "financing" not in cost:  # old format
        rate = cost["fin_" + side]
        if stressed:
            rate -= (STRESS - 1.0) * cost["fin_markup"]
        return rate / 365.0 * weight * price * size * lots * fx  # K1
    spec = cost["financing"]
    k = STRESS if stressed else 1.0
    if spec["kind"] == "benchmark":
        base = fixing(ds, spec["benchmark"], day)
        markup = step_value(spec["m_" + side], day) * k
        rate = -(base + markup) if sign > 0 else base - markup
        if sign < 0 and not spec["short_credit"]:
            rate = min(rate, 0.0)
        return rate / spec["basis"] * weight * price * size * lots * fx
    value = (step_value(spec[side], day)
             - (k - 1.0) * step_value(spec["markup_" + side], day))
    if spec["kind"] == "annual_pct":
        return value / spec["basis"] * weight * price * size * lots * fx
    if spec["kind"] == "points":
        return value * point * weight * lots * size * fx
    raise ValueError(f"unknown financing kind {spec['kind']}")


def last_weekday_before(day: dt.date) -> dt.date:
    day -= dt.timedelta(days=1)
    while day.weekday() >= 5:
        day -= dt.timedelta(days=1)
    return day


def night_dividend(cost: dict, sign: int, day: dt.date, weight: int, price: float,
                   size: float, lots: float, fx: float) -> float:
    """Signed AUD dividend adjustment of one rollover (M2(e); never stressed)."""
    spec = cost.get("dividends", {"kind": "none"})
    if spec["kind"] == "none":
        return 0.0
    share = spec["share_long"] if sign > 0 else -spec["share_short"]
    if spec["kind"] == "ex_date":
        amount = sum(a for ex, a in spec["events"]
                     if last_weekday_before(dt.date.fromisoformat(ex)) == day)
        return float(share * amount * lots * size * fx)
    if spec["kind"] == "annual_yield":
        rate = step_value(spec["yield_table"], day)
        return float(share * (rate / spec["basis"] * weight * price * size * lots * fx))
    raise ValueError(f"unknown dividend kind {spec['kind']}")



def wilder_atr(m: Market, n: int) -> np.ndarray:
    """Wilder smoothing seeded with the first true range (H1)."""
    # SETTLED M1 (H1 "starts from the first true range"): bar 0 has no true range (no previous
    # close); the first true range is bar 1's.
    atr = np.full(len(m.close), np.nan)
    for i in range(1, len(atr)):
        tr = max(m.high[i] - m.low[i], abs(m.high[i] - m.close[i - 1]),
                 abs(m.low[i] - m.close[i - 1]))
        atr[i] = tr if i == 1 else atr[i - 1] + (tr - atr[i - 1]) / n
    return atr


@dataclass
class Trade:
    name: str
    direction: str
    sign: int
    signal_idx: int
    exit_signal: int | None
    entry_idx: int
    exit_idx: int
    reason: str
    entry_t: dt.datetime
    exit_t: dt.datetime
    entry_px: float
    exit_px: float
    entry_real: float  # fill prices on the real (unadjusted) series, for M2 commission
    exit_real: float
    rollovers: list = field(default_factory=list)  # (time, price_real, weight, fx, server day)
    lots: float = 0.0
    risk_aud: float = 0.0
    gross: float = 0.0
    financing: float = 0.0
    dividend: float = 0.0
    commission: float = 0.0
    nights: int = 0

    @property
    def net(self) -> float:
        return self.gross + self.financing + self.dividend - self.commission


def build_trades(ds: Dataset, stress: float) -> list:
    """Fills, timing and rollover schedule for each listed trade (no sizing yet)."""
    out = []
    for row in ds.trades.itertuples():
        m, c = ds.markets[row.market], ds.costs[row.market]
        sign = 1 if row.direction == "long" else -1
        spread = c["spread_points"] * stress * m.spec["point"]
        slip = c["slippage_spreads"] * spread
        last = len(m.close) - 1
        sig = int(row.signal_idx)
        ex = None if pd.isna(row.exit_signal_idx) else int(row.exit_signal_idx)
        entry = sig + 1
        if entry > last:
            raise ValueError(f"{row.market}: signal on the last bar cannot fill")
        if ex is None or ex >= last:  # Q9
            x, reason, exit_t, raw = last, "END_OF_TEST", m.close_t[last], m.close[last]
        else:
            x, reason = ex + 1, "TRAIL_STOP"
            exit_t, raw = m.open_time(x), m.open_[x]
        # Bars are bid: buys pay the spread, every fill pays one slippage (B2).
        entry_px = m.open_[entry] + (spread if sign > 0 else 0.0) + sign * slip
        exit_px = raw + (spread if sign < 0 else 0.0) - sign * slip
        t = Trade(row.market, row.direction, sign, sig, ex, entry, x, reason,
                  m.open_time(entry), exit_t, float(entry_px), float(exit_px),
                  float(entry_px - m.offset[entry]), float(exit_px - m.offset[x]))
        day = m.day[entry]
        while day < m.day[x]:  # B3: server days E .. X-1, Mon-Fri
            if day.weekday() < 5:
                roll_t = ny_time(day, 17)
                j = int(np.searchsorted(np.array([d.toordinal() for d in m.day]),
                                        day.toordinal(), side="right")) - 1
                weight = 3 if day.weekday() + 1 == m.spec["triple_weekday"] else 1
                t.rollovers.append((roll_t, float(m.close[j] - m.offset[j]), weight,
                                    ds.fx.to_aud(m.spec["quote_ccy"], roll_t), day))  # K1
            day += dt.timedelta(days=1)
        out.append(t)
    return out


@dataclass
class Result:
    trades: list
    equity: list  # (close time, equity)
    daily: list  # (day, equity)


def simulate(ds: Dataset, stressed: bool = False) -> Result:
    """Chronological account. At one instant (K1): financing and closes (marks, end-of-test
    exits), then sizing and the equity point, then open-time fills. Every change in equity is
    also filed under its K2 date for the daily series."""
    p = ds.params
    stress = STRESS if stressed else 1.0
    trades = build_trades(ds, stress)
    atr = {n: wilder_atr(m, p["atr"]) for n, m in ds.markets.items()}
    close_times = sorted({t for m in ds.markets.values() for t in m.close_t})

    # (time, phase, sequence, kind, trade or market, payload)
    events = []
    for k, t in enumerate(trades):
        m = ds.markets[t.name]
        events.append((m.close_t[t.signal_idx], 2, k, "size", k, None))
        events.append((t.entry_t, 4, k, "entry", k, None))
        events.append((t.exit_t, 1.5 if t.reason == "END_OF_TEST" else 4, k, "exit", k, None))
        events.extend((r[0], 0, k, "roll", k, r) for r in t.rollovers)
    for j, (name, m) in enumerate(ds.markets.items()):
        events.extend((t, 1, j, "close", name, i) for i, t in enumerate(m.close_t))
    # SETTLED M3 (H1 "at the same instant, closes are processed before opens"): a close's
    # equity point comes before an open fill placed at that same instant.
    events += [(t, 3, 0, "point", -1, None) for t in close_times]
    events.sort(key=lambda e: (e[0], e[1], e[2]))

    cash = float(p["start_equity"])
    live: set = set()
    marks: dict = {}  # trade -> AUD mark at its market's latest close since entry
    amounts: dict = {}  # K2 date -> change in equity
    equity: list = []

    def book(day: dt.date, value: float) -> None:
        amounts[day] = amounts.get(day, 0.0) + value

    def account() -> float:
        return float(cash + sum(marks[k] for k in sorted(marks)))

    for now, _, _, kind, k, payload in events:
        if kind == "point":
            equity.append((now, account()))
            continue
        if kind == "close":
            m = ds.markets[k]
            for n in sorted(live):
                t = trades[n]
                if t.name != k:
                    continue
                value = float((m.close[payload] - t.entry_px) * t.sign * t.lots
                              * m.spec["contract_size"] * ds.fx.to_aud(m.spec["quote_ccy"], now))
                book(m.day[payload], value - marks.get(n, 0.0))
                marks[n] = value
            continue
        t = trades[k]
        m = ds.markets[t.name]
        size = m.spec["contract_size"]
        cost = ds.costs[t.name]
        if kind == "size":
            base = p["sizing_equity"] if p["sizing_equity"] is not None else account()
            dist = p["stop_atr"] * atr[t.name][t.signal_idx]
            per_lot = dist * size * ds.fx.to_aud(m.spec["quote_ccy"], now)  # Q2
            lots = max(base * p["risk_per_trade"], 0.0) / per_lot
            if p["mode"] == "realistic":  # Q10
                step = m.spec["volume_step"]
                lots = round(np.floor(lots / step + 1e-9) * step, 10)
                if lots < m.spec["volume_min"] - 1e-12:
                    lots = 0.0
            t.lots, t.risk_aud = float(lots), float(lots * per_lot)
        elif t.lots == 0:  # skipped: no money, no dates
            if kind == "roll":
                t.nights += payload[2]
        elif kind == "entry":
            half = fill_commission(cost, t.lots, t.entry_real, size,
                                   ds.fx.to_aud(m.spec["quote_ccy"], now), stress)
            cash -= half
            t.commission += half
            live.add(k)
            book(m.day[t.entry_idx], -half)
        elif kind == "roll":
            _, price, weight, fx, day = payload
            amount = night_financing(ds, cost, t.sign, day, weight, price, m.spec["point"],
                                     size, t.lots, fx, stressed)
            cash += amount
            t.financing += amount
            t.nights += weight
            book(day, amount)
            dividend = night_dividend(cost, t.sign, day, weight, price, size, t.lots, fx)
            cash += dividend
            t.dividend += dividend
            book(day, dividend)
        else:  # exit
            half = fill_commission(cost, t.lots, t.exit_real, size,
                                   ds.fx.to_aud(m.spec["quote_ccy"], now), stress)
            t.gross = float((t.exit_px - t.entry_px) * t.sign * t.lots * size
                            * ds.fx.to_aud(m.spec["quote_ccy"], now))  # K1
            cash += t.gross - half
            t.commission += half
            live.discard(k)
            book(m.day[t.exit_idx], t.gross - half - marks.pop(k, 0.0))

    # K2 daily series: every trading date in the test, plus any other date carrying an amount.
    start = dt.date.fromisoformat(
        p.get("test_start") or min(m.spec["first_entry_day"] for m in ds.markets.values()))
    days = {d for m in ds.markets.values() for d in m.day if d >= start} | set(amounts)
    daily, running = [], float(p["start_equity"])
    for day in sorted(days):
        running += amounts.get(day, 0.0)
        daily.append((day, float(running)))
    return Result(trades, equity, daily)


def stats(ds: Dataset, res: Result) -> dict:
    start = float(ds.params["start_equity"])
    eq = np.array([v for _, v in res.daily])
    path = np.concatenate([[start], eq])
    ret = path[1:] / path[:-1] - 1.0  # K2
    k = len(ret) / ds.params["years"]  # K2
    sd = ret.std(ddof=1)
    sr = float(ret.mean() / sd) if sd > 0 else 0.0
    peak = np.maximum.accumulate(path)
    taken = [t for t in res.trades if t.lots > 0]
    r = np.array([t.net / t.risk_aud for t in taken])
    wins = sum(t.net for t in taken if t.net > 0)
    losses = -sum(t.net for t in taken if t.net < 0)
    pf = float(wins / losses) if losses > 0 else (None if wins == 0 else float("inf"))
    return {"eq": eq, "ret": ret, "k": k, "sr_daily": sr, "sharpe": float(sr * np.sqrt(k)),
            "max_dd": float(((peak - path) / peak).max()), "taken": taken, "r": r, "pf": pf}


def mc_dd_p95(r: np.ndarray, risk: float) -> float:
    if len(r) == 0:
        return 0.0
    draws = np.random.default_rng(1).choice(r, size=(10000, len(r)), replace=True)
    paths = np.cumprod(1.0 + draws * risk, axis=1)
    paths = np.concatenate([np.ones((len(paths), 1)), paths], axis=1)
    peak = np.maximum.accumulate(paths, axis=1)
    return float(np.percentile(((peak - paths) / peak).max(axis=1), 95))


def deflated_sharpe(st: dict, trial_sharpes: list) -> float:
    """Bailey & Lopez de Prado, in daily units, with the 0.15^2 variance floor (§4a)."""
    n, ret, sr = len(trial_sharpes), st["ret"], st["sr_daily"]
    var = float(np.var(trial_sharpes, ddof=1)) if n > 1 else 0.0  # Q13
    var = max(var, 0.15 ** 2)
    sr0 = 0.0
    if n > 1:
        sr0 = np.sqrt(var) * ((1 - EULER) * NORM.inv_cdf(1 - 1 / n)
                              + EULER * NORM.inv_cdf(1 - 1 / (n * np.e)))
    sr0 /= np.sqrt(st["k"])
    if ret.std() == 0:
        return 0.0
    series = pd.Series(ret)  # K2: bias-corrected G1 and G2 + 3
    skew, kurt = float(series.skew()), float(series.kurt()) + 3.0
    denom = 1 - skew * sr + (kurt - 1) / 4 * sr ** 2
    return float(NORM.cdf((sr - sr0) * np.sqrt(len(ret) - 1) / np.sqrt(denom)))


def period_change(ds: Dataset, res: Result, lo: int, hi: int):
    """(equity before the period, equity at its last day), or None if it has no day (K2)."""
    before, last = float(ds.params["start_equity"]), None
    for day, value in res.daily:
        if day.year < lo:
            before = value
        elif day.year <= hi:
            last = value
    return None if last is None else (before, last)


def criteria(ds: Dataset, base: Result, stress: Result) -> dict:
    st, ss = stats(ds, base), stats(ds, stress)
    r, taken = st["r"], st["taken"]
    names = list(ds.markets)
    sectors = ds.inputs["sectors"]
    per_market = {n: [x for x, t in zip(r, taken, strict=True) if t.name == n] for n in names}
    per_sector: dict = {}
    for x, t in zip(r, taken, strict=True):
        per_sector.setdefault(sectors[t.name], []).append(x)
    markets_pos = sum(1 for v in per_market.values() if v and np.mean(v) > 0)
    sectors_pos = sum(1 for v in per_sector.values() if np.mean(v) > 0)

    pnl = []
    for year in sorted({d.year for d, _ in base.daily}):
        before, last = period_change(ds, base, year, year)
        pnl.append(last - before)
    total = base.daily[-1][1] - float(ds.params["start_equity"])
    without_best = float(total - max(pnl))  # K2

    subs = []
    for lo, hi in SUB_PERIODS:
        change = period_change(ds, base, lo, hi)  # K2: no day -> NaN, which fails
        subs.append(float("nan") if change is None else float(change[1] / change[0] - 1.0))

    mc = mc_dd_p95(r, ds.params["risk_per_trade"])
    dsr = deflated_sharpe(st, ds.inputs["trial_sharpes"])
    win = float(np.mean([t.net > 0 for t in taken])) if taken else 0.0
    logeq = np.log(st["eq"]) if (st["eq"] > 0).all() else None
    r2 = 0.0
    if logeq is not None and len(logeq) > 2 and logeq.std() > 0:
        r2 = float(np.corrcoef(np.arange(len(logeq)), logeq)[0, 1] ** 2)  # Q17
    exp_r = float(r.mean()) if len(r) else 0.0
    pf_s = ss["pf"]

    crit = {
        "1": len(taken) >= 300 and all(len(v) >= 20 for v in per_market.values()),
        "2": st["sharpe"] >= 0.40,
        "3": st["max_dd"] < 0.25 and mc < 0.35,
        "4": sectors_pos >= 3 and markets_pos >= 5 and without_best > 0,
        "5": pf_s is not None and pf_s > 1.0 and ss["sharpe"] > 0.20,
        "6": dsr >= 0.95,
        "7": beats_random(exp_r, ds.inputs["random_r"], ds.inputs["random_r_in_tol"]),
        "8": sum(1 for v in subs if v > 0) >= 3,
    }
    crit = {key: bool(v) for key, v in crit.items()}
    trip = {"sharpe": bool(st["sharpe"] > 1.5), "win_rate": bool(win > 0.55),
            "log_equity_r2": bool(r2 > 0.95)}

    e1 = None
    w = ds.inputs.get("without_hk50")
    if w is not None:
        e1 = {"2": bool(w["sharpe"] >= 0.40),
              "5": bool(w["pf_stress"] is not None and w["pf_stress"] > 1.0
                        and w["sharpe_stress"] > 0.20),
              "6": bool(w["dsr"] >= 0.95)}
    all8 = all(crit.values())
    go = None
    if not any(trip.values()):  # Q18
        rolls = ds.inputs.get("roll_variants_go")
        go = bool(all8 and (e1 is None or all(e1.values()))
                  and (rolls is None or (rolls["first_day"] and rolls["last_day"])))

    metrics = {"n_trades": len(taken), "sharpe": st["sharpe"], "max_dd": st["max_dd"],
               "mc_dd_p95": mc, "sectors_positive": sectors_pos,
               "markets_positive": markets_pos, "net_without_best_year": without_best,
               "pf_stress": pf_s, "sharpe_stress": ss["sharpe"], "dsr": dsr,
               "expectancy_r": exp_r, "sub_period_returns": subs, "win_rate": win}
    return {"metrics": metrics, "criteria": crit, "all_8": bool(all8), "tripwires": trip,
            "e1": e1, "go": go}


def beats_random(expectancy: float, all_runs: list, in_tol: list) -> bool:
    """J2: strictly above the 95th percentile of all runs and of in-tolerance runs."""
    if not all_runs or not in_tol:  # Q19
        return False
    return bool(expectancy > np.percentile(all_runs, 95)
                and expectancy > np.percentile(in_tol, 95))


def random_rules(ds: Dataset) -> dict:
    p = ds.params
    target = {n: int((ds.trades.market == n).sum()) for n in ds.markets}
    total = sum(target.values())
    eligible, chance = {}, {}
    for name, m in ds.markets.items():
        c = pd.Series(m.close)
        fast = c.ewm(span=p["ema_fast"], adjust=False).mean()
        slow = c.ewm(span=p["ema_slow"], adjust=False).mean()
        first = dt.date.fromisoformat(m.spec["first_entry_day"])
        # Signal-bar indices; the last bar cannot fill (Q20).
        idx = [i for i in range(len(c) - 1) if m.day[i] >= first and fast[i] != slow[i]]
        eligible[name] = idx
        chance[name] = [min(1.0, target[name] / ((len(idx) - i) * 0.5))
                        for i in range(min(20, len(idx)))]

    def optional(name: str):
        f = ds.path / name
        return json.loads(f.read_text()) if f.exists() else None

    out = {"eligible": eligible, "chance": chance}
    counts = optional("count_cases.json")
    if counts is not None:
        out["within"] = [
            bool(all(abs(c.get(n, 0) - target[n]) <= 4 for n in target)
                 and abs(sum(c.values()) - total) * 100 <= 5 * total)
            for c in counts]
    medians = optional("median_cases.json")
    if medians is not None:
        out["median_ok"] = [bool(abs(float(np.median(v)) - total) * 100 <= 5 * total)
                            for v in medians]
    c7 = optional("c7_cases.json")
    if c7 is not None:
        out["criterion7"] = [beats_random(c["expectancy_r"], c["random_r"],
                                          c["random_r_in_tol"]) for c in c7]
    return out


def trade_frame(res: Result) -> pd.DataFrame:
    return pd.DataFrame([{
        "market": t.name, "direction": t.direction, "signal_idx": t.signal_idx,
        "entry_idx": t.entry_idx, "exit_idx": t.exit_idx, "entry_px": t.entry_px,
        "exit_px": t.exit_px, "lots": t.lots, "risk_aud": t.risk_aud, "gross_aud": t.gross,
        "financing_aud": t.financing, "dividend_aud": t.dividend,
        "commission_aud": t.commission, "net_aud": t.net,
        "r": t.net / t.risk_aud if t.lots > 0 else None, "nights": t.nights,
        "exit_reason": t.reason} for t in res.trades])


def process(path: Path, out: Path, series: str = "file") -> dict:
    ds = load(path, series)
    base, stressed = simulate(ds), simulate(ds, stressed=True)
    out.mkdir(parents=True, exist_ok=True)
    trade_frame(base).to_csv(out / "trades_out.csv", index=False)
    trade_frame(stressed).to_csv(out / "stressed_trades_out.csv", index=False)
    pd.DataFrame([(t.isoformat(), v) for t, v in base.equity],
                 columns=["close_utc", "equity_aud"]).to_csv(out / "equity.csv", index=False)
    pd.DataFrame([(d.isoformat(), v) for d, v in base.daily],
                 columns=["day", "equity_aud"]).to_csv(out / "daily_equity.csv", index=False)
    result = criteria(ds, base, stressed)
    (out / "criteria.json").write_text(json.dumps(result, indent=1))
    (out / "random_rules.json").write_text(json.dumps(random_rules(ds)))

    # Sanity: once flat, final equity = start + sum of net P&L, in both cost versions.
    for res in (base, stressed):
        total = sum(t.net for t in res.trades)
        for label, final in (("equity", res.equity[-1][1]), ("daily", res.daily[-1][1])):
            gap = final - ds.params["start_equity"] - total
            if abs(gap) > 1e-6:
                raise AssertionError(f"{path.name}: {label} P&L does not add up ({gap})")
    return {"trades": len(base.trades),
            "skipped_min_lot": sum(t.lots == 0 for t in base.trades),
            "final": base.equity[-1][1], "go": result["go"]}
