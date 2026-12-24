"""Addendum J3(c): varied SYNTHETIC datasets for the independent comparison, and the engine's
outputs on them. Inputs go to data/s2_verify/datasets/dNN (the independent build reads only
these); engine outputs to data/s2_verify/engine_out/dNN (never shown to the independent build).

Each dataset varies: markets and clusters (USD/EUR/HKD/JPY quotes), price gaps, holidays,
daylight-saving changes, old 00:00 UTC closes, open hours, FX moves, financing and triple days,
roll offsets, tight caps, research/realistic mode, fixed or compounding sizing, positions open at
the end. Usage (from python/):
    ../.venv/Scripts/python ../studies/s2_daily/verify/make_datasets.py [n]
"""

from __future__ import annotations

import json
import shutil
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd

from tradealgo.config import load_base
from tradealgo.s2 import validation as v
from tradealgo.s2.costs import Commission, Costs, Dividends, Financing
from tradealgo.s2.engine import MarketBars, ReplayEntries, run
from tradealgo.s2.fx import PointInTimeFX
from tradealgo.s2.random_entries import RandomEntryPolicy, median_ok, valid
from tradealgo.s2.specs import Market, Params

ROOT = load_base().paths.resolve().data_dir / "s2_verify"
GO_DRIFT = {30: 0.0012, 31: 0.0012, 32: 0.0013}   # L3: trend-regime drift sd (synthetic only)
TEMPLATES = [  # name, cluster, sector, quote, open hours, contract size, triple, rolls
    ("US500", "equity", "indices", "USD", [18], 1.0, 5, False),
    ("EUSTX50", "equity", "indices", "EUR", [19, 20], 1.0, 5, False),
    ("HK50", "equity", "indices", "HKD", [20, 21], 1.0, 5, False),
    ("JPN225", "equity", "indices", "JPY", [18], 1.0, 5, False),
    ("AUDJPY", "equity", "fx", "JPY", [17], 100000.0, 3, False),
    ("XAUUSD", "metals", "metals", "USD", [18], 100.0, 3, False),
    ("XAGUSD", "metals", "metals", "USD", [18], 5000.0, 3, False),
    ("XTIUSD", "energy", "energy", "USD", [18], 100.0, 5, True),
    ("XNGUSD", "energy", "energy", "USD", [18], 10000.0, 5, True),
    ("USDJPY", "usdjpy", "fx", "JPY", [17], 100000.0, 3, False),
]
BASE_PX = {"US500": 2000, "EUSTX50": 3000, "HK50": 22000, "JPN225": 18000, "AUDJPY": 85,
           "XAUUSD": 1300, "XAGUSD": 17, "XTIUSD": 60, "XNGUSD": 3, "USDJPY": 110}


def ny_close(days: pd.Series) -> pd.Series:
    d = pd.to_datetime(days)
    return (d + pd.Timedelta(hours=17)).dt.tz_localize("America/New_York").dt.tz_convert("UTC")


def make_bars(rng, name, days, old_until, drift_sd=0.004):
    n = len(days)
    drift = np.repeat(rng.normal(0, drift_sd, n // 60 + 1), 60)[:n]       # trend regimes
    ret = drift + rng.normal(0, 0.012, n)
    c = BASE_PX[name] * np.exp(np.cumsum(ret))
    gap = rng.normal(0, 0.004, n) * c
    gap[rng.random(n) < 0.03] *= 6                                         # some big gaps
    o = np.r_[c[0], c[:-1]] + gap
    hi = np.maximum(o, c) * (1 + rng.random(n) * 0.006)
    lo = np.minimum(o, c) * (1 - rng.random(n) * 0.006)
    cu = ny_close(pd.Series(days))
    if old_until is not None:
        old = (pd.to_datetime(pd.Series(days)) + pd.Timedelta(days=1)).dt.tz_localize("UTC")
        cu = old.where(pd.to_datetime(pd.Series(days)) <= pd.Timestamp(old_until), cu)
    return pd.DataFrame({"day": days, "open": o, "high": hi, "low": lo, "close": c,
                         "close_utc": cu.to_numpy()})


def roll_offsets(rng, b):
    """Back-adjusted offsets: a gap every ~21 bars; 0 on the last bar; real = adj - offset > 0."""
    n = len(b)
    rem = np.zeros(n)
    k = int(rng.integers(5, 21))
    while k < n:
        rem[k] = rng.normal(0.01, 0.02) * b["close"].iloc[k]
        k += int(rng.integers(18, 24))
    cum = np.cumsum(rem)
    off = cum[-1] - cum
    off = np.minimum(off, 0.5 * b["low"].min())                            # keep real price > 0
    return pd.Series(off)


def fx_frame(rng, start, end, stale=False):
    days = pd.bdate_range(start, end)
    if stale:                       # FX holidays: rates missing on some days (stale rates used)
        keep = rng.random(len(days)) > 0.05
        b0 = int(rng.integers(100, len(days) - 100))
        keep[b0:b0 + 3] = False                                            # a 3-day block
        keep[:5] = True
        days = days[keep]
    t = ny_close(pd.Series(days.date))
    out = {}
    for pair, lvl, vol in (("AUDUSD", 0.72, 0.006), ("USDJPY", 110.0, 0.005),
                           ("EURAUD", 1.55, 0.005), ("USDHKD", 7.8, 0.0003)):
        out[pair] = pd.Series(lvl * np.exp(np.cumsum(rng.normal(0, vol, len(days)))),
                              index=pd.DatetimeIndex(t))
    return out


COMM_KINDS = [("per_lot", "side"), ("per_lot", "round_turn"), ("pct_notional", "side"),
              ("pct_notional", "round_turn")]
FIN_KINDS = ["annual_365", "annual_360", "points", "bench_credit", "bench_nocredit"]
DIV_KINDS = ["none", "ex_date", "annual_yield"]


def _dated(rng, days, lo, hi, n_changes):
    """A step table starting 2000-01-01 with ``n_changes`` changes inside the data span."""
    rows = [(date(2000, 1, 1), float(rng.uniform(lo, hi)))]
    idx = sorted(rng.choice(np.arange(20, len(days) - 20), size=n_changes, replace=False))
    for i in idx:
        rows.append((days[int(i)], float(rng.uniform(lo, hi))))
    return rows


def m2_costs(rng, k, names, data):
    """M5: datasets d33-d40 use the Addendum M2 cost formats (each market a different mix).
    Returns (costs.json dict, Costs keyword updates, benchmark frames per currency)."""
    days = {m: list(data[m].bars["day"]) for m in names}
    alld = sorted({d for m in names for d in days[m]})
    bench = {}
    for ccy in ("USD", "EUR", "HKD", "JPY"):
        bd = pd.bdate_range(alld[0] - pd.Timedelta(days=60), alld[-1]).date
        keep = rng.random(len(bd)) > 0.04                      # holidays: missing fixings
        bd = bd[keep]
        lvl = np.clip(rng.normal(1.5, 1.0) + np.cumsum(rng.normal(0, 0.03, len(bd))), -0.8, 6)
        bench[ccy] = pd.DataFrame({"date": [str(d) for d in bd], "rate_pct": np.round(lvl, 4)})
    cj, comm, fin, div = {}, {}, {}, {}
    for j, m in enumerate(names):
        price = float(data[m].bars["close"].median())
        ck, per = COMM_KINDS[(k + j) % 4]
        cv = float(rng.choice([2.5, 3.5])) if ck == "per_lot" else float(rng.choice([2e-5, 6e-5]))
        comm[m] = Commission(kind=ck, value=cv, per=per)
        fk = FIN_KINDS[(k + 2 * j) % 5]
        nch = int(rng.integers(1, 4))
        if fk.startswith("annual"):
            basis = 365 if fk == "annual_365" else 360
            lo_t, sh_t = _dated(rng, days[m], -0.09, -0.01, nch), _dated(rng, days[m], -0.03,
                                                                          0.03, nch)
            mk = float(rng.uniform(0.0, 0.03))
            fin[m] = Financing(kind="annual_pct", basis=basis, long=lo_t, short=sh_t,
                               markup_long=mk, markup_short=mk)
            fj = {"kind": "annual_pct", "basis": basis, "long": lo_t, "short": sh_t,
                  "markup_long": mk, "markup_short": mk}
        elif fk == "points":
            scale = price * 0.05 / 365 / 0.01 if data[m].market.point == 0.01 else \
                price * 0.05 / 365 / data[m].market.point
            lo_t = _dated(rng, days[m], -scale, -0.1 * scale, nch)
            sh_t = _dated(rng, days[m], -0.5 * scale, 0.5 * scale, nch)
            mk = float(0.2 * scale)
            fin[m] = Financing(kind="points", long=lo_t, short=sh_t, markup_long=mk,
                               markup_short=mk)
            fj = {"kind": "points", "long": lo_t, "short": sh_t, "markup_long": mk,
                  "markup_short": mk}
        else:
            ccy = data[m].market.quote_ccy
            credit = fk == "bench_credit"
            ml, ms = _dated(rng, days[m], 0.01, 0.04, nch), _dated(rng, days[m], 0.01, 0.04, 1)
            basis = 360 if ccy in ("USD", "EUR") else 365
            fin[m] = Financing(kind="benchmark", basis=basis, benchmark=ccy, m_long=ml,
                               m_short=ms, short_credit=credit)
            fj = {"kind": "benchmark", "benchmark": ccy, "basis": basis, "m_long": ml,
                  "m_short": ms, "short_credit": credit}
        dk = DIV_KINDS[(k + j) % 3]
        shl, shs = float(rng.choice([0.0, 0.8, 1.0])), float(rng.choice([1.0, 1.25]))
        if dk == "none":
            div[m] = Dividends(kind="none")
            dj = {"kind": "none"}
        elif dk == "ex_date":
            wk = [d for d in days[m][10:-5] if d.weekday() < 5]
            ev = sorted({wk[int(i)] for i in rng.choice(len(wk), size=max(3, len(wk) // 60),
                                                         replace=False)})
            ev = [(d, float(price * rng.uniform(0.002, 0.01))) for d in ev]
            div[m] = Dividends(kind="ex_date", events=ev, share_long=shl, share_short=shs)
            dj = {"kind": "ex_date", "events": ev, "share_long": shl, "share_short": shs}
        else:
            yt = _dated(rng, days[m], 0.005, 0.04, nch)
            basis = int(rng.choice([360, 365]))
            div[m] = Dividends(kind="annual_yield", yield_table=yt, basis=basis,
                               share_long=shl, share_short=shs)
            dj = {"kind": "annual_yield", "yield_table": yt, "basis": basis, "share_long": shl,
                  "share_short": shs}
        cj[m] = {"commission": {"kind": ck, "value": cv, "per": per}, "financing": fj,
                 "dividends": dj}
    bt = {c: [(date.fromisoformat(d), float(r) / 100.0) for d, r in
              zip(f["date"], f["rate_pct"], strict=True)] for c, f in bench.items()}
    return cj, {"commission": comm, "financing": fin, "dividends": div, "benchmarks": bt}, bench


def one(k: int, attempt: int = 0, engine_only: Path | None = None) -> None:
    """Build dataset k. ``engine_only``: write the engine outputs to engine_only/dNN and the
    inputs to a scratch folder under it (J3(d): datasets/ and engine_out/ stay untouched)."""
    rng = np.random.default_rng(1000 + k + 100 * attempt)
    start = date(2013 + k % 7, 1 + (k * 5) % 12, 1)
    n = int(rng.integers(420, 800))
    alldays = pd.bdate_range(start, periods=n + 40).date
    gocase = 30 <= k <= 32          # L3: full 2013-2024 span built to reach GO = True;
    costcase = 33 <= k <= 40        # M5: the Addendum M2 cost formats
    fail_one = k == 32              # d32 fails criterion 7 only (random runs shifted up)
    special = 24 <= k < 30          # K6: 00:00 UTC closes, stale FX, many markets at once
    if gocase:
        alldays = pd.bdate_range(date(2012, 7, 2), date(2024, 12, 31)).date
        n = len(alldays) - 90
    if gocase:
        sets = {30: [0, 1, 4, 5, 6, 7, 9], 31: [1, 2, 3, 5, 6, 8, 9], 32: [0, 2, 4, 5, 6, 7, 8]}
        pick = sets[k]
    elif special:
        force = [0, 2, 7, 8]                                               # US500 HK50 XTI XNG
        rest = [i for i in range(len(TEMPLATES)) if i not in force]
        pick = force + list(rng.choice(rest, size=int(rng.integers(3, 6)), replace=False))
    else:
        pick = rng.choice(len(TEMPLATES), size=int(rng.integers(3, 9)), replace=False)
    names = [TEMPLATES[i][0] for i in sorted(pick)]
    prm = Params(ema_fast=int(rng.integers(4, 9)), ema_slow=int(rng.integers(10, 20)),
                 breakout=int(rng.integers(5, 15)), atr=int(rng.integers(5, 25)),
                 stop_atr=float(rng.choice([2.0, 3.0, 4.0])))
    if gocase:
        prm = Params(ema_fast=8, ema_slow=20, breakout=10, atr=14, stop_atr=3.0)
    if prm.atr == prm.breakout:
        prm = prm.model_copy(update={"atr": prm.atr + 3})
    caps = {"equity": float(rng.choice([0.005, 0.01, 0.015])), "metals": 0.01, "energy": 0.01,
            "usdjpy": 0.005, "total": float(rng.choice([0.01, 0.02, 0.04]))}
    mode = "realistic" if k % 4 == 3 else "research"
    sizing = None if k % 5 == 4 or (special and k % 2) else 5000.0
    if gocase:
        caps = {"equity": 0.015, "metals": 0.01, "energy": 0.01, "usdjpy": 0.005, "total": 0.04}
        mode, sizing = "research", (None if k == 31 else 5000.0)
    data, mk_json, costs_d = {}, [], {}
    for name in names:
        t = next(x for x in TEMPLATES if x[0] == name)
        hol = rng.random(len(alldays)) < 0.02                              # market holidays
        days = [d for d, h in zip(alldays, hol, strict=True) if not h][:n]
        old = None
        if (name in ("US500", "HK50", "XTIUSD") and k % 3 == 0) or (special and name in (
                "US500", "HK50", "XTIUSD", "XNGUSD")):
            old = str(pd.Timestamp(days[len(days) // 2 if not special else
                                        int(len(days) * 0.6)]).date())
        if special and name == "XTIUSD":                     # ends early (like I1 energy)
            days = days[: int(len(days) * 0.8)]
        b = make_bars(rng, name, days, old, GO_DRIFT[k] if gocase else 0.0015 if special else 0.004)
        off = roll_offsets(rng, b) if t[7] else pd.Series(np.zeros(len(b)))
        step = 0.01 if mode == "research" or t[5] > 1 else float(rng.choice([0.01, 0.1]))
        m = Market(name=name, symbol=name, kind="index", sector=t[2], cluster=t[1],
                   open_hour_ny=t[4], quote_ccy=t[3], contract_size=t[5], volume_min=step,
                   volume_step=step, point=0.01 if BASE_PX[name] > 50 else 0.0001,
                   triple_weekday=t[6])
        first = days[int(rng.integers(max(prm.ema_slow, prm.atr, prm.breakout) + 2, 60))]
        data[name] = MarketBars(m, b, first, offsets=off if t[7] else None)
        b["offset"] = off.to_numpy()
        mk_json.append({"name": name, "cluster": t[1], "sector": t[2], "quote_ccy": t[3],
                        "contract_size": t[5], "volume_min": step, "volume_step": step,
                        "point": m.point, "triple_weekday": t[6], "open_hour_ny": t[4],
                        "first_entry_day": str(first)})
        costs_d[name] = {"spread_points": float(rng.uniform(1, 10 if gocase else 40)),
                         "slippage_spreads": 1.0,
                         "commission_aud_rt": float(rng.choice([0.0, 4.5, 7.0])),
                         "fin_long": float(rng.uniform(-0.09, -0.01)),
                         "fin_short": float(rng.uniform(-0.03, 0.03)),
                         "fin_markup": float(rng.uniform(0.0, 0.03))}
    fxs = fx_frame(rng, alldays[0] - pd.Timedelta(days=10), alldays[-1] + pd.Timedelta(days=5),
                   stale=special)
    costs = Costs(label=f"synthetic d{k:02d}", placeholder=False,
                  spread_points={m: c["spread_points"] for m, c in costs_d.items()},
                  slippage_spreads=1.0,
                  commission_aud_rt={m: c["commission_aud_rt"] for m, c in costs_d.items()},
                  fin_long={m: c["fin_long"] for m, c in costs_d.items()},
                  fin_short={m: c["fin_short"] for m, c in costs_d.items()},
                  fin_markup={m: c["fin_markup"] for m, c in costs_d.items()})
    m2 = None
    if costcase:
        m2 = m2_costs(rng, k, names, data)
        costs = costs.model_copy(update=m2[1])
    prio = list(rng.permutation(names))
    kw = {"priority": prio, "caps": caps, "risk_per_trade": 0.005, "fx": PointInTimeFX(fxs),
          "mode": mode, "sizing_equity": sizing, "account_aud": 5000.0, "synthetic": True}
    test_start = min(md.first_entry_day for md in data.values())
    kw["test_start"] = test_start
    r = run(data, prm, costs=costs, **kw)
    pay = r.sealed.open_synthetic()
    st = run(data, prm, costs=costs.stressed(1.5), entry_policy=ReplayEntries(pay["trades"]),
             **kw)
    spay = st.sealed.open_synthetic()
    tr = pay["trades"]
    if len(tr) < 8:                      # too few trades to compare: redraw this dataset
        if attempt >= 5:
            raise RuntimeError(f"d{k:02d}: only {len(tr)} trades")
        return one(k, attempt + 1, engine_only)
    din = (engine_only / "_inputs" if engine_only else ROOT / "datasets") / f"d{k:02d}"
    dout = (engine_only or ROOT / "engine_out") / f"d{k:02d}"
    for d in (din, dout):
        shutil.rmtree(d, ignore_errors=True)
        (d / "bars").mkdir(parents=True) if d == din else d.mkdir(parents=True)
    years = round(len(alldays) / 252, 4)
    (din / "params.json").write_text(json.dumps({
        **prm.model_dump(), "risk_per_trade": 0.005, "caps": caps, "mode": mode,
        "sizing_equity": sizing, "start_equity": 5000.0, "years": years, "priority": prio,
        "test_start": str(test_start)},
        indent=1))
    (din / "markets.json").write_text(json.dumps(mk_json, indent=1))
    for name, md in data.items():
        b = md.bars.copy()
        b["offset"] = (md.offsets if md.offsets is not None else pd.Series(0.0, index=b.index)
                       ).to_numpy()
        for col in ("open", "high", "low", "close"):          # files hold the ADJUSTED series
            b[col] = b[col] + b["offset"]                      # (engine: real + offset)
        b["close_utc"] = pd.to_datetime(b["close_utc"]).map(lambda x: x.isoformat())
        b.to_csv(din / "bars" / f"{name}.csv", index=False)
    pd.concat([pd.DataFrame({"pair": p, "close_utc": [x.isoformat() for x in s.index],
                             "rate": s.to_numpy()}) for p, s in fxs.items()]).to_csv(
        din / "fx.csv", index=False)
    if m2 is None:
        (din / "costs.json").write_text(json.dumps(costs_d, indent=1))
    else:                           # M2 format: spread and slippage as before, plus the specs
        cj = {"format": "M2", "slippage_spreads": 1.0,
              "benchmarks": {c: f"benchmarks/{c}.csv" for c in m2[2]},
              "markets": {m: {"spread_points": costs_d[m]["spread_points"], **m2[0][m]}
                          for m in names}}
        (din / "costs.json").write_text(json.dumps(cj, indent=1, default=str))
        (din / "benchmarks").mkdir()
        for c, f in m2[2].items():
            f.to_csv(din / "benchmarks" / f"{c}.csv", index=False)
    tl = pd.DataFrame({"market": tr["market"], "direction": tr["direction"],
                       "signal_idx": tr["signal_idx"],
                       "exit_signal_idx": np.where(tr["exit_reason"] == "TRAIL_STOP",
                                                   tr["exit_idx"] - 1, np.nan)})
    tl["exit_signal_idx"] = tl["exit_signal_idx"].astype("Int64")
    tl.to_csv(din / "trades.csv", index=False)
    sectors = {m["name"]: m["sector"] for m in mk_json}
    rr = list(rng.normal(0.0, 0.1, 1000))
    if gocase:                      # L3: random runs below the strategy (d32: centred on it)
        rr = list(rng.normal(float(tr["r"].mean()) - (0.0 if fail_one else 0.25), 0.05, 1000))
    rin = [x for x in rr if rng.random() < 0.87]
    w = None if k % 2 and not special and not gocase else {
        "sharpe": float(rng.uniform(0, 1)), "pf_stress": float(rng.uniform(0.8, 1.6)),
        "sharpe_stress": float(rng.uniform(0, 0.6)),
        "dsr": float(rng.uniform(0.8, 1.0))}
    rv = None if k % 3 and not special and not gocase else {
        "first_day": bool(rng.random() < 0.7), "last_day": bool(rng.random() < 0.7)}
    trial = list(rng.uniform(0.1, 1.2, int(rng.integers(1, 6))))
    if gocase:                      # L3: E1, both roll variants and the trial set all pass
        w = {"sharpe": 0.6, "pf_stress": 1.2, "sharpe_stress": 0.4, "dsr": 0.97}
        rv = {"first_day": True, "last_day": True}
        trial = [0.2, 0.35, 0.5]
    (din / "criteria_inputs.json").write_text(json.dumps({
        "sectors": sectors, "trial_sharpes": trial, "random_r": rr, "random_r_in_tol": rin,
        "without_hk50": w, "roll_variants_go": rv}, indent=1))
    target = tr.groupby("market").size().reindex(names, fill_value=0).astype(int).to_dict()
    cases = [{m: int(max(0, target[m] + rng.integers(-6, 7))) for m in names} for _ in range(30)]
    cases += [dict(target), {m: target[m] + (4 if i == 0 else 0) for i, m in enumerate(names)},
              {m: target[m] + (5 if i == 0 else 0) for i, m in enumerate(names)}]
    want = sum(target.values())
    med_cases = [list(rng.integers(int(want * 0.9), int(want * 1.1) + 1, 11)) for _ in range(10)]
    med_cases += [[round(want * 0.95)] * 3, [round(want * 0.95) - 1] * 3]
    exp_r = float(tr["r"].mean())
    c7 = [{"expectancy_r": exp_r, "random_r": rr, "random_r_in_tol": rin},
          {"expectancy_r": float(np.quantile(rr, 0.95)), "random_r": rr, "random_r_in_tol": rr},
          {"expectancy_r": 0.5, "random_r": rr, "random_r_in_tol": [x + 0.5 for x in rin]}]
    for f, obj in (("count_cases.json", cases), ("median_cases.json", med_cases),
                   ("c7_cases.json", c7)):
        (din / f).write_text(json.dumps(obj, default=int))
    # ---- engine outputs (comparison only) -----------------------------------------------------
    tr.to_csv(dout / "trades_out.csv", index=False)
    spay["trades"].to_csv(dout / "stressed_trades_out.csv", index=False)
    eq = pay["equity"].groupby(level=0).last()
    pd.DataFrame({"close_utc": [x.isoformat() for x in eq.index], "equity_aud": eq.to_numpy()}
                 ).to_csv(dout / "equity.csv", index=False)
    eqd = pay["daily_equity"]
    pd.DataFrame({"day": [str(x.date()) for x in eqd.index], "equity_aud": eqd.to_numpy()}
                 ).to_csv(dout / "daily_equity.csv", index=False)
    stressed = {"pf": v.profit_factor(spay["trades"]["net_aud"]),
                "sharpe": v.sharpe_of(spay["daily_equity"], 5000.0, years)}
    c = v.criteria(trades=tr, daily=eqd, sectors=sectors, trial_sharpes=trial,
                   stressed=stressed, random_r=rr, random_r_in_tol=rin, risk=0.005,
                   start_equity=5000.0, years=years, without_hk50=w, roll_variants_go=rv)
    m = c["metrics"]
    (dout / "criteria.json").write_text(json.dumps({
        "metrics": {kk: m[kk] for kk in ("n_trades", "sharpe", "max_dd", "mc_dd_p95",
                                          "sectors_positive", "markets_positive",
                                          "net_without_best_year", "pf_stress", "sharpe_stress",
                                          "dsr", "expectancy_r", "sub_period_returns")}
        | {"win_rate": c["win_rate"]},
        "criteria": {str(kk): vv for kk, vv in c["criteria"].items()}, "all_8": c["all_8"],
        "tripwires": c["tripwires"],
        "e1": {str(kk): vv for kk, vv in c["e1_without_hk50"].items()}
        if "e1_without_hk50" in c else None, "go": c["go"]}, indent=1, default=float))
    pol = RandomEntryPolicy(data, prm, target, 0, "random", {mm: 0.5 for mm in names})
    chance = {}
    for mm in names:
        e = pol.elig[mm]
        chance[mm] = [pol.chance(mm, int(i)) for i in e[:20]]
    (dout / "random_rules.json").write_text(json.dumps({
        "eligible": {mm: [int(i) for i in pol.elig[mm]] for mm in names}, "chance": chance,
        "within": [valid(cc, target, 4, 0.05) for cc in cases],
        "median_ok": [median_ok(mc, want) for mc in med_cases],
        "criterion7": [v.criterion7(x["expectancy_r"], x["random_r"], x["random_r_in_tol"])
                       for x in c7]}, indent=1))
    print(f"d{k:02d}: {len(names)} markets, {len(tr)} trades, mode {mode}, sizing {sizing}, "
          f"cap skips {int((r.decisions.reason_code == 'CLUSTER_CAP').sum())}, "
          f"end-of-test {int((tr.exit_reason == 'END_OF_TEST').sum())}, go {c['go']}")


def _job(args: tuple) -> None:
    one(args[0], 0, args[1])


if __name__ == "__main__":
    import argparse
    from multiprocessing import Pool
    ap = argparse.ArgumentParser()
    ap.add_argument("n", type=int, nargs="?", default=41)   # d00-d40 (L3, M5)
    ap.add_argument("--engine-only", type=Path, default=None)
    ap.add_argument("--procs", type=int, default=1)
    ap.add_argument("--only", type=int, nargs="*", default=None)
    a = ap.parse_args()
    jobs = [(k, a.engine_only) for k in (a.only if a.only else range(a.n))]
    if a.procs > 1:
        with Pool(a.procs) as pool:
            pool.map(_job, jobs)
    else:
        for j in jobs:
            _job(j)
