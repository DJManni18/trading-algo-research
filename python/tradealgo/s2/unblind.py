"""Study 2 unblind script (Addendum M4): one run gives the whole verdict.

Refuses unless: the code hash matches ``verify/FREEZE.md``; no cost item is pending and the cost
config passes the loader; the spread window is complete; ``blind: false`` (only the user flips
it); and the user types ``UNBLIND STUDY 2`` at this script's own prompt in an interactive console
(no piped input and no argument can supply it, so only the user can run it).

The verdict (``verdict``) is a pure function of its inputs, tested on SYNTHETIC data only. It
covers the 8 criteria with tripwires, E1 without HK50, both roll stress versions (each judged
on all 8 criteria and E1 with its own stress and random runs), both random-run comparisons
(J2), the primary and strict DSR, and the information-only items. ``save`` writes the inputs,
the code hash and the full output before anything is shown.
"""

from __future__ import annotations

import hashlib
import json
import math
import shutil
import sys
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from tradealgo.s2 import validation as v
from tradealgo.s2.costs import Costs
from tradealgo.s2.engine import MarketBars, ReplayEntries, indicators, run
from tradealgo.s2.excursions import excursions
from tradealgo.s2.random_entries import calibrate, run_all
from tradealgo.s2.specs import Params
from tradealgo.s2.stats import dsr_from_moments

PHRASE = "UNBLIND STUDY 2"
STRESS, STRESS_INFO = 1.5, 2.0
REGIME_WINDOWS = {"covid_2020": ("2020-02-17", "2020-06-30"),
                  "hikes_2022": ("2022-03-01", "2022-12-31")}


class UnblindRefusedError(RuntimeError):
    """A precondition of M4 does not hold."""


# ---- preconditions (M4) -----------------------------------------------------------------------
@dataclass
class Checks:
    code_hash: str
    recorded_hash: str
    cost_blockers: dict[Any, str]
    cost_config_error: str | None
    spread_complete: bool
    spread_reasons: list[str]
    blind: bool


def refusals(c: Checks) -> list[str]:
    """Every failed precondition except the typed phrase (asked last, only when these pass)."""
    out = []
    if c.code_hash != c.recorded_hash:
        out.append(f"code hash {c.code_hash[:12]}... does not match FREEZE.md "
                   f"({c.recorded_hash[:12]}...)")
    if c.cost_blockers:
        out.append("cost items pending: " + ", ".join(str(k) for k in sorted(c.cost_blockers)))
    if c.cost_config_error:
        out.append(f"cost config refused: {c.cost_config_error}")
    if not c.spread_complete:
        out.append("spread window incomplete: " + "; ".join(c.spread_reasons))
    if c.blind:
        out.append("study.yaml has blind: true (only the user flips it)")
    return out


def confirm_phrase(stdin: Any = None, prompt: Callable[[str], str] = input) -> None:
    """The user must type the phrase at this prompt, in an interactive console."""
    stdin = stdin if stdin is not None else sys.stdin
    if stdin is None or not stdin.isatty():
        raise UnblindRefusedError("not an interactive console: the user must run this and type "
                             f"{PHRASE!r} at its prompt")
    typed = prompt(f"Type {PHRASE} to produce the Study 2 verdict: ")
    if typed != PHRASE:
        raise UnblindRefusedError("the phrase was not typed exactly; nothing was run")


def preflight(c: Checks, stdin: Any = None, prompt: Callable[[str], str] = input) -> None:
    why = refusals(c)
    if why:
        raise UnblindRefusedError("refused:\n- " + "\n- ".join(why))
    confirm_phrase(stdin, prompt)


# ---- the verdict ------------------------------------------------------------------------------
@dataclass
class Inputs:
    data: dict[str, MarketBars]                        # official run (even roll windows, I2)
    roll_data: dict[str, dict[str, MarketBars]]        # {"first_day": ..., "last_day": ...}
    variants: dict[int, Params]                        # 1 official; 2 and 3 the neighbours
    priority: list[str]
    caps: dict[str, float]
    risk_per_trade: float
    account_aud: float
    fx: Any
    costs: Costs
    sectors: dict[str, str]
    years: float
    test_start: date
    test_end: date
    open_fn: Callable[[Any], dict[str, Any]]           # opens sealed output (guarded if real)
    synthetic: bool
    strict_n: int | None = None                        # distinct variants ever logged
    strict_sharpes: list[float] = field(default_factory=list)
    n_random: int = 1000
    processes: int | None = None
    realistic_accounts: tuple[float, ...] = (5_000.0, 50_000.0)
    no_hk50: str = "HK50"


def _kw(inp: Inputs, data: dict[str, MarketBars], costs: Costs | None = None,
        mode: str = "research", account: float | None = None) -> dict[str, Any]:
    return {"priority": [m for m in inp.priority if m in data], "caps": inp.caps,
            "risk_per_trade": inp.risk_per_trade, "fx": inp.fx, "costs": costs or inp.costs,
            "mode": mode, "sizing_equity": None, "account_aud": account or inp.account_aud,
            "synthetic": inp.synthetic, "test_end": inp.test_end, "test_start": inp.test_start}


def _run(inp: Inputs, data, params, **kw) -> dict[str, Any]:
    r = run(data, params, **{**_kw(inp, data, kw.pop("costs", None), kw.pop("mode", "research"),
                                   kw.pop("account", None)), **kw})
    return {"pay": inp.open_fn(r.sealed), "counts": r.counts, "run": r}


def _sharpe(inp: Inputs, daily: pd.Series) -> float:
    return v.sharpe_of(daily, inp.account_aud, inp.years)


def _stressed(inp: Inputs, data, params, trades: pd.DataFrame, k: float) -> dict[str, float]:
    s = _run(inp, data, params, costs=inp.costs.stressed(k), entry_policy=ReplayEntries(trades))
    return {"pf": v.profit_factor(s["pay"]["trades"]["net_aud"]),
            "sharpe": _sharpe(inp, s["pay"]["daily_equity"])}


def _random(inp: Inputs, data, params, target: dict[str, int], direction: str
            ) -> dict[str, Any]:
    kw = _kw(inp, data)
    share = calibrate(data, params, target, **kw)
    res = run_all(data, params, target, inp.n_random, direction=direction,
                  processes=inp.processes, flat_share=share, **kw)
    r_all = [inp.open_fn(x["sealed"])["mean_net_r"] for x in res["runs"]]
    r_in = [r for r, x in zip(r_all, res["runs"], strict=True) if x["within"]]
    return {"random_r": r_all, "random_r_in_tol": r_in, "n_within": res["n_within"],
            "median_total": res["median_total"], "median_ok": res["median_ok"],
            "flat_share": share,
            "p95_all": float(np.quantile(r_all, 0.95)) if r_all else math.nan,
            "p95_in_tol": float(np.quantile(r_in, 0.95)) if r_in else math.nan}


def judge(inp: Inputs, data: dict[str, MarketBars],
          roll_go: dict[str, bool] | None = None) -> dict[str, Any]:
    """All 8 criteria, tripwires and E1 on one data set, with its own stress and random runs.
    Trial Sharpes (primary DSR) are variants 1-3 on the same data."""
    p1 = inp.variants[1]
    base = _run(inp, data, p1)
    trades, daily = base["pay"]["trades"], base["pay"]["daily_equity"]
    trial = {k: _sharpe(inp, _run(inp, data, p)["pay"]["daily_equity"])
             for k, p in sorted(inp.variants.items())}
    stressed = _stressed(inp, data, p1, trades, STRESS)
    rnd = _random(inp, data, p1, base["counts"]["trades_per_market"], "random")
    out: dict[str, Any] = {"n_trades": len(trades), "trial_sharpes": trial,
                           "stressed": stressed, "random": rnd}
    if not rnd["median_ok"]:
        out["stop"] = ("J2: the median random-run total is not within 5% of the strategy's "
                       "trades; stop and report")
        out["go"] = None
        return out
    e1_in = None
    if inp.no_hk50 in data:
        d2 = {m: x for m, x in data.items() if m != inp.no_hk50}
        b2 = _run(inp, d2, p1)
        t2, y2 = b2["pay"]["trades"], b2["pay"]["daily_equity"]
        s2 = _stressed(inp, d2, p1, t2, STRESS)
        r2 = v.daily_returns(y2, inp.account_aud)
        e1_in = {"sharpe": _sharpe(inp, y2), "pf_stress": s2["pf"],
                 "sharpe_stress": s2["sharpe"],
                 "dsr": v.deflated(r2, list(trial.values()), v.obs_k(r2, inp.years))["dsr"]}
    c = v.criteria(trades=trades, daily=daily, sectors={m: inp.sectors[m] for m in data},
                   trial_sharpes=list(trial.values()), stressed=stressed,
                   random_r=rnd["random_r"], random_r_in_tol=rnd["random_r_in_tol"],
                   risk=inp.risk_per_trade, start_equity=inp.account_aud, years=inp.years,
                   without_hk50=e1_in, roll_variants_go=roll_go)
    tripped = any(c["tripwires"].values())
    e1 = c.get("e1_without_hk50")
    out.update({"criteria": c["criteria"], "all_8": c["all_8"], "tripwires": c["tripwires"],
                "e1_inputs": e1_in, "e1": e1, "metrics": _metrics_public(c["metrics"]),
                "dsr": c["dsr"], "win_rate": c["win_rate"], "go": c["go"],
                "go_here": (None if tripped or e1 is None
                            else bool(c["all_8"] and all(e1.values()))),
                "_trades": trades, "_daily": daily, "_base": base})
    return out


def _metrics_public(m: dict[str, Any]) -> dict[str, Any]:
    return {k: x for k, x in m.items() if k not in ("random_r", "random_r_in_tol")}


def verdict(inp: Inputs) -> dict[str, Any]:
    """The whole verdict (M4). Roll stress versions first: GO needs the same GO under each."""
    rolls = {name: judge(inp, d) for name, d in inp.roll_data.items()}
    roll_go = {name: bool(r.get("go_here")) for name, r in rolls.items()}
    if any(r.get("stop") for r in rolls.values()) or any(r.get("go_here") is None
                                                        for r in rolls.values()):
        roll_go = None                                 # a tripwire or stop: no roll GO exists
    off = judge(inp, inp.data, roll_go)
    out = {"official": _strip(off), "roll_versions": {k: _strip(r) for k, r in rolls.items()},
           "roll_variants_go": roll_go, "go": off.get("go")}
    if off.get("stop"):
        out["stop"] = off["stop"]
        return out
    out["information_only"] = information(inp, off)
    out["_trades"], out["_daily"] = off["_trades"], off["_daily"]
    return out


def _strip(r: dict[str, Any]) -> dict[str, Any]:
    x = {k: val for k, val in r.items() if not k.startswith("_")}
    if "random" in x:
        x["random"] = {k: val for k, val in x["random"].items()
                       if k not in ("random_r", "random_r_in_tol")}
    return x


# ---- information-only items (§4b reported list, A3, A4, D5, D8, I3) ---------------------------
def information(inp: Inputs, off: dict[str, Any]) -> dict[str, Any]:
    trades, daily = off["_trades"], off["_daily"]
    r = v.daily_returns(daily, inp.account_aud)
    k = v.obs_k(r, inp.years)
    p1 = inp.variants[1]
    info: dict[str, Any] = {"summary": summary(daily, trades, inp.account_aud, inp.years, k),
                            "by_market": table(trades, "market"),
                            "by_sector": table(trades.assign(
                                sector=trades["market"].map(inp.sectors)), "sector"),
                            "sharpe_interval_a3": v.sharpe_interval(r, k),
                            "stress_x2": _stressed(inp, inp.data, p1, trades, STRESS_INFO),
                            "mc_edge_halved_a4": v.mc_edge_halved(trades["r"].to_numpy(),
                                                                  inp.risk_per_trade,
                                                                  years=inp.years),
                            "gross_edge_multiple_a4": v.gross_edge_multiple(trades, inp.sectors),
                            "regimes": regimes(inp.data, trades, p1),
                            "excursions": excursion_table(inp.data, trades, inp.sectors)}
    info["strict_dsr"] = strict_dsr(r, k, inp.strict_n, inp.strict_sharpes,
                                    list(off["trial_sharpes"].values()))
    neigh = {}
    for kv, p in sorted(inp.variants.items()):
        if kv == 1:
            continue
        b = _run(inp, inp.data, p)
        t = b["pay"]["trades"]
        neigh[kv] = {"params": p.model_dump(), "n_trades": len(t),
                     "expectancy_r": float(t["r"].mean()) if len(t) else math.nan,
                     "sharpe": _sharpe(inp, b["pay"]["daily_equity"])}
    info["sensitivity_neighbours"] = neigh
    real = {}
    for acct in inp.realistic_accounts:
        b = _run(inp, inp.data, p1, mode="realistic", account=acct)
        t, d = b["pay"]["trades"], b["pay"]["daily_equity"]
        real[str(int(acct))] = {"n_trades": len(t),
                                "skipped_min_lot": b["counts"].get("skipped_min_lot"),
                                "sharpe": v.sharpe_of(d, acct, inp.years),
                                "max_dd": v.max_drawdown(pd.concat([pd.Series([acct]), d],
                                                                   ignore_index=True)),
                                "cagr": cagr(d, acct, inp.years)}
    info["realistic_mode_d5"] = real
    filt = _random(inp, inp.data, p1, off["_base"]["counts"]["trades_per_market"], "filter")
    info["random_filter_direction_i3"] = {"p95_all": filt["p95_all"],
                                          "p95_in_tol": filt["p95_in_tol"],
                                          "n_within": filt["n_within"],
                                          "median_ok": filt["median_ok"],
                                          "expectancy_r": float(trades["r"].mean()),
                                          "label": "information only (I3)"}
    info["benchmarks"] = benchmarks(inp)
    return info


def cagr(daily: pd.Series, start: float, years: float) -> float:
    return float((daily.iloc[-1] / start) ** (1.0 / years) - 1.0)


def summary(daily: pd.Series, trades: pd.DataFrame, start: float, years: float,
            k: float) -> dict[str, Any]:
    r = v.daily_returns(daily, start)
    eq = pd.concat([pd.Series([start]), daily.reset_index(drop=True)], ignore_index=True)
    peak = eq.cummax()
    under = eq < peak
    run_len, longest = 0, 0
    for u in under:
        run_len = run_len + 1 if u else 0
        longest = max(longest, run_len)
    down = r[r < 0]
    dd = v.max_drawdown(eq)
    g = cagr(daily, start, years)
    losing, worst = 0, 0
    for x in trades.sort_values(["exit_day", "market"])["net_aud"]:
        losing = losing + 1 if x < 0 else 0
        worst = max(worst, losing)
    sd_down = float(np.sqrt((down ** 2).sum() / len(r))) if len(r) else math.nan
    return {"profit_factor": v.profit_factor(trades["net_aud"]), "cagr": g,
            "sortino": float(r.mean() / sd_down * math.sqrt(k)) if sd_down else math.nan,
            "calmar": g / dd if dd else math.nan, "max_dd": dd,
            "time_under_water_share": float(under.mean()),
            "longest_under_water_days": int(longest), "longest_losing_streak": int(worst),
            "final_equity": float(daily.iloc[-1])}


def table(trades: pd.DataFrame, by: str) -> dict[str, Any]:
    out = {}
    for key, t in trades.groupby(by):
        out[str(key)] = {"n": len(t), "expectancy_r": float(t["r"].mean()),
                         "net_aud": float(t["net_aud"].sum()),
                         "win_rate": float((t["net_aud"] > 0).mean()),
                         "profit_factor": v.profit_factor(t["net_aud"])}
    return out


def regimes(data: dict[str, MarketBars], trades: pd.DataFrame, p: Params) -> dict[str, Any]:
    """H1's five regimes (docs/SUCCESS_CRITERIA.md), each trade by its entry date: trending /
    ranging (60-day Kaufman ER, top / bottom third of the market's own sample), high volatility
    (60-day ATR / price, top fifth), COVID 2020 and the 2022 hikes (fixed windows). Pooled; a
    regime with fewer than 20 trades is labelled not passing."""
    lab: dict[str, list[bool]] = {k: [] for k in ("trending", "ranging", "high_vol",
                                                  *REGIME_WINDOWS)}
    feats = {}
    for m, md in data.items():
        b = md.bars.reset_index(drop=True)
        c = b["close"]
        er = (c - c.shift(60)).abs() / c.diff().abs().rolling(60).sum()
        a = indicators(b, p.model_copy(update={"atr": 60}))["atr"] / c
        feats[m] = (er, er.quantile(2 / 3), er.quantile(1 / 3), a, a.quantile(0.8))
    for t in trades.itertuples():
        er, hi, lo, a, ah = feats[t.market]
        i = int(t.signal_idx)
        lab["trending"].append(bool(er.iloc[i] >= hi))
        lab["ranging"].append(bool(er.iloc[i] <= lo))
        lab["high_vol"].append(bool(a.iloc[i] >= ah))
        for name, (s, e) in REGIME_WINDOWS.items():
            lab[name].append(pd.Timestamp(s).date() <= t.entry_day <= pd.Timestamp(e).date())
    out = {}
    for name, flags in lab.items():
        t = trades[np.array(flags, dtype=bool)] if len(flags) else trades.iloc[:0]
        out[name] = {"n": len(t), "expectancy_r": float(t["r"].mean()) if len(t) else math.nan,
                     "passes": bool(len(t) >= 20 and t["r"].mean() > 0)}
    return out


def excursion_table(data: dict[str, MarketBars], trades: pd.DataFrame,
                    sectors: dict[str, str]) -> dict[str, Any]:
    """MFE / MAE / capture (A2, B4) by market, sector and exit type, on the adjusted series."""
    rows = []
    for t in trades.itertuples():
        if t.exit_idx <= t.entry_idx:
            continue
        md = data[t.market]
        b = md.bars.reset_index(drop=True).copy()
        if md.offsets is not None:
            off = md.offsets.reset_index(drop=True).to_numpy(float)
            for col in ("open", "high", "low"):
                b[col] = b[col] + off
        x = excursions(b, int(t.entry_idx), int(t.exit_idx), 1 if t.direction == "long"
                       else -1, float(t.stop_dist))
        rows.append({**x, "market": t.market, "sector": sectors[t.market],
                     "exit_reason": t.exit_reason})
    if not rows:
        return {}
    df = pd.DataFrame(rows)
    df["capture"] = (df["exit_excursion_r"] / df["mfe_r"]).where(df["mfe_r"] > 0)
    out = {}
    for level in ("market", "sector", "exit_reason"):
        g = df.groupby(level).agg(n=("mfe_r", "size"), mfe_r_mean=("mfe_r", "mean"),
                                  mae_r_mean=("mae_r", "mean"),
                                  capture_median=("capture", "median"))
        out[level] = {str(i): {c: float(val) for c, val in row.items()}
                      for i, row in g.iterrows()}
    return out


def strict_dsr(r: pd.Series, k: float, n: int | None, logged: list[float],
               s2_trials: list[float]) -> dict[str, Any]:
    """Strict DSR (D1/§4a): N = every distinct variant ever logged; variance from every trial
    Sharpe available (the logged ones plus Study 2's), floored at 0.15^2. Reported, not
    pass/fail."""
    if not n:
        return {"dsr": math.nan, "note": "no experiment-log count supplied"}
    pool = list(logged) + list(s2_trials)
    var = max(float(np.var(pool, ddof=1)) if len(pool) > 1 else 0.0, v.VAR_FLOOR)
    sr = v.sharpe(r, k)
    skew, kurt = v.moments(r)
    return {"label": f"Strict DSR (all trials ever run, N = {n})", "n_trials": n,
            "sharpes_with_values": len(pool), "var_used": var,
            "dsr": dsr_from_moments(sr, n, var, len(r) / k, skew, kurt, k, t_obs=len(r))}


def benchmarks(inp: Inputs) -> dict[str, Any]:
    """Buy-and-hold US500 and gold CFDs with the cost model's long financing (one unit,
    rollovers as B3), and an equal-risk buy-and-hold basket of the universe (no financing)."""
    out = {}
    for m in ("US500", "XAUUSD"):
        if m in inp.data:
            ret = bh_returns(inp, m)
            out[f"buy_and_hold_{m}"] = _ret_stats(ret, inp.years)
    rets = {}
    for m, md in inp.data.items():
        b = md.bars.set_index(pd.to_datetime(md.bars["day"]))
        c = b["close"] + (md.offsets.to_numpy(float) if md.offsets is not None else 0.0)
        rets[m] = c.pct_change()
    df = pd.DataFrame(rets)
    df = df[df.index >= pd.Timestamp(inp.test_start)]
    basket = v.equal_risk_basket(df)
    out["equal_risk_basket"] = _ret_stats(basket, inp.years)
    return out


def bh_returns(inp: Inputs, m: str) -> pd.Series:
    md = inp.data[m]
    b = md.bars.reset_index(drop=True)
    days = pd.to_datetime(b["day"]).dt.date
    c = b["close"].to_numpy(float)
    spec = md.market
    out, idx = [], []
    for i in range(1, len(b)):
        if days[i] < inp.test_start:
            continue
        fin = 0.0
        d = days[i - 1]
        while d < days[i]:                              # rollovers ending days[i-1] .. day before
            if d.weekday() < 5:
                w = 3 if d.weekday() + 1 == spec.triple_weekday else 1
                fin += inp.costs.financing_night(m, d, 1, c[i - 1], 1.0, 1.0, spec.point, 1.0, w)
            d = d + pd.Timedelta(days=1)
        out.append((c[i] - c[i - 1] + fin) / c[i - 1])
        idx.append(pd.Timestamp(days[i]))
    return pd.Series(out, index=idx)


def _ret_stats(ret: pd.Series, years: float) -> dict[str, float]:
    ret = ret.dropna()
    if len(ret) < 2:
        return {"sharpe": math.nan, "cagr": math.nan, "max_dd": math.nan}
    k = len(ret) / years
    eq = (1 + ret).cumprod()
    return {"sharpe": float(ret.mean() / ret.std(ddof=1) * math.sqrt(k)),
            "cagr": float(eq.iloc[-1] ** (1 / years) - 1),
            "max_dd": v.max_drawdown(pd.concat([pd.Series([1.0]), eq], ignore_index=True))}


# ---- save before showing ----------------------------------------------------------------------
def _jsonable(x: Any) -> Any:
    if isinstance(x, dict):
        return {str(k): _jsonable(val) for k, val in x.items()}
    if isinstance(x, (list, tuple)):
        return [_jsonable(val) for val in x]
    if isinstance(x, (np.floating, float)):
        return None if not math.isfinite(float(x)) else float(x)
    if isinstance(x, (np.integer,)):
        return int(x)
    if isinstance(x, (np.bool_,)):
        return bool(x)
    if isinstance(x, (date, datetime, pd.Timestamp)):
        return str(x)
    return x


def data_hash(data: dict[str, MarketBars]) -> dict[str, str]:
    out = {}
    for m, md in sorted(data.items()):
        h = hashlib.sha256(pd.util.hash_pandas_object(md.bars, index=False).to_numpy().tobytes())
        if md.offsets is not None:
            h.update(md.offsets.to_numpy(float).tobytes())
        out[m] = h.hexdigest()
    return out


def save(result: dict[str, Any], inp: Inputs, out_root: Path, code_hash: str,
         config_files: list[Path]) -> Path:
    """Write inputs (config copies, data hashes), the code hash and the full output to
    ``out_root/unblind_<UTC>/``. Returns the folder. Nothing is printed here."""
    d = out_root / f"unblind_{datetime.now(UTC):%Y%m%dT%H%M%SZ}"
    (d / "config").mkdir(parents=True, exist_ok=False)
    for f in config_files:
        shutil.copy2(f, d / "config" / f.name)
    meta = {"code_hash": code_hash, "created_utc": datetime.now(UTC).isoformat(),
            "synthetic": inp.synthetic, "costs_label": inp.costs.label,
            "data_hash": data_hash(inp.data),
            "roll_data_hash": {k: data_hash(x) for k, x in inp.roll_data.items()},
            "variants": {k: p.model_dump() for k, p in inp.variants.items()},
            "years": inp.years, "test_start": str(inp.test_start),
            "test_end": str(inp.test_end), "n_random": inp.n_random,
            "strict_n": inp.strict_n}
    (d / "inputs.json").write_text(json.dumps(_jsonable(meta), indent=1), "utf-8")
    pub = {k: val for k, val in result.items() if not k.startswith("_")}
    (d / "verdict.json").write_text(json.dumps(_jsonable(pub), indent=1), "utf-8")
    if "_trades" in result:
        result["_trades"].to_csv(d / "trades.csv", index=False)
        result["_daily"].rename("equity_aud").to_csv(d / "daily_equity.csv")
    return d


def headline(result: dict[str, Any]) -> str:
    """Short text shown after saving."""
    off = result["official"]
    lines = [f"GO: {result.get('go')}"]
    if result.get("stop"):
        lines.append(f"STOP: {result['stop']}")
        return "\n".join(lines)
    lines.append("criteria: " + ", ".join(f"{k}={'pass' if x else 'FAIL'}"
                                          for k, x in off["criteria"].items()))
    lines.append(f"tripwires: {off['tripwires']}")
    lines.append(f"E1 without HK50: {off['e1']}")
    lines.append(f"roll versions GO: {result['roll_variants_go']}")
    return "\n".join(lines)


# ---- entry point (real data; never run by tests) ----------------------------------------------
def main(stdin: Any = None, prompt: Callable[[str], str] = input,
         checks: Checks | None = None, load_inputs: Callable[[], tuple[Inputs, list[Path]]]
         | None = None, out_root: Path | None = None) -> int:
    from tradealgo.s2.freeze import freeze_hash

    c = checks or _real_checks()
    preflight(c, stdin, prompt)
    inp, cfg_files = (load_inputs or _real_inputs)()
    elog, rid = (None, None) if load_inputs is not None else _log_start(inp)
    try:
        result = verdict(inp)
    except Exception as e:
        if elog is not None:
            elog.fail(rid, repr(e))
        raise
    if elog is not None:
        elog.finish(rid, {"go": result.get("go"), "stop": result.get("stop"),
                          "criteria": result["official"].get("criteria"),
                          "sharpe": (result["official"].get("metrics") or {}).get("sharpe")})
    root = out_root or Path(__file__).resolve().parents[3] / "studies" / "s2_daily" / "runs"
    folder = save(result, inp, root, freeze_hash()[0] if checks is None else c.code_hash,
                  cfg_files)
    print(f"saved to {folder}")
    print(headline(result))
    return 0


def _log_start(inp: Inputs) -> tuple[Any, str]:
    """CLAUDE.md: every run is logged (the variant and its continuous-run Sharpe)."""
    from tradealgo.backtest.runner import EXPERIMENT_DB
    from tradealgo.config import REPO_ROOT
    from tradealgo.experiments.log import ExperimentLog
    elog = ExperimentLog(EXPERIMENT_DB, REPO_ROOT)
    rid = elog.start(hypothesis="S2", timeframe="D1",
                     variant={"study": "s2", "strategy": "B", "variant": 1,
                              **inp.variants[1].model_dump()},
                     config={"n_random": inp.n_random, "costs": inp.costs.label},
                     data_start=str(inp.test_start), data_end=str(inp.test_end), sample="OOS",
                     cost_model=inp.costs.label, sizing_mode="research_current_equity",
                     notes="Study 2 unblind verdict (Addendum M4)")
    return elog, rid


def logged_sharpes(db: Path) -> list[float]:
    """Strict DSR variance pool: per distinct logged variant, the Sharpe of its latest finished
    run, where its metrics carry one (read-only query of the current experiment log)."""
    import sqlite3
    with sqlite3.connect(f"file:{db}?mode=ro", uri=True) as con:
        rows = con.execute("SELECT variant_hash, metrics_json FROM runs WHERE status='done' "
                           "ORDER BY started_utc").fetchall()
    last: dict[str, float] = {}
    for h, mj in rows:
        try:
            s = json.loads(mj or "{}").get("sharpe")
        except (ValueError, AttributeError):
            continue
        if isinstance(s, (int, float)) and math.isfinite(s):
            last[h] = float(s)
    return list(last.values())


def _real_checks() -> Checks:
    from tradealgo.config import load_base
    from tradealgo.s2.freeze import freeze_hash, recorded_hash
    from tradealgo.s2.spreads import window_complete
    from tradealgo.studies import load_study

    cfg = load_study("s2")
    spread_dir = load_base().paths.resolve().data_dir / "spreads" / "fusion" / "s2"
    ok, why = window_complete(spread_dir)
    err = None
    if ok:
        try:
            _real_costs(cfg)
        except Exception as e:
            err = str(e)
    else:
        err = "not checked (the spread window is incomplete)"
    return Checks(code_hash=freeze_hash()[0], recorded_hash=recorded_hash(),
                  cost_blockers=dict(cfg.cost_model_blockers), cost_config_error=err,
                  spread_complete=ok, spread_reasons=why, blind=cfg.blind)


def _real_costs(cfg: Any) -> Costs:
    from tradealgo.config import REPO_ROOT, load_base
    from tradealgo.s2.cost_config import load_costs
    from tradealgo.s2.specs import load_markets
    from tradealgo.s2.spreads import logger_p90

    markets, _, _ = load_markets(cfg.symbols)
    spread_dir = load_base().paths.resolve().data_dir / "spreads" / "fusion" / "s2"
    p90 = logger_p90(spread_dir, dict(cfg.symbols), {m: s.point for m, s in markets.items()},
                     {m: s.open_hour_ny for m, s in markets.items()})
    return load_costs(REPO_ROOT / "config" / "studies" / "s2" / "costs.yaml", list(markets),
                      points={m: s.point for m, s in markets.items()}, spreads_p90=p90,
                      root=REPO_ROOT)


def _real_inputs() -> tuple[Inputs, list[Path]]:
    from tradealgo.backtest.runner import EXPERIMENT_DB
    from tradealgo.config import REPO_ROOT
    from tradealgo.experiments.log import ExperimentLog
    from tradealgo.s2.load import fx_rates, market_bars
    from tradealgo.s2.specs import load_markets, load_strategy
    from tradealgo.studies import load_study

    cfg = load_study("s2")
    strat = load_strategy()
    markets, prio, pairs = load_markets(cfg.symbols)
    costs = _real_costs(cfg)
    elog = ExperimentLog(EXPERIMENT_DB, REPO_ROOT)
    logged = logged_sharpes(EXPERIMENT_DB)
    sealed_open = lambda s: s.open(cfg)  # noqa: E731 - guarded open (blind flag, real costs)
    inp = Inputs(data=market_bars(cfg, strat, markets),
                 roll_data={k: market_bars(cfg, strat, markets, roll_variant=k)
                            for k in ("first_day", "last_day")},
                 variants={k: strat.variants[k] for k in (1, 2, 3)}, priority=prio,
                 caps=strat.caps, risk_per_trade=strat.risk_per_trade,
                 account_aud=strat.account_aud, fx=fx_rates(cfg, pairs), costs=costs,
                 sectors={m: s.sector for m, s in markets.items()}, years=12.0,
                 test_start=pd.Timestamp(strat.test_start).date(),
                 test_end=pd.Timestamp(strat.test_end).date(), open_fn=sealed_open,
                 synthetic=False, strict_n=elog.variants_used(), strict_sharpes=logged)
    cfg_dir = REPO_ROOT / "config" / "studies" / "s2"
    return inp, sorted(cfg_dir.glob("*.yaml"))
