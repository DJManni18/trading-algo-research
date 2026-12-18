"""Phase 5 pipeline (docs/VALIDATION_PROTOCOL.md): continuous runs per configuration (in-code
multiprocessing), walk-forward selection, and the stitched OOS account.

Every function takes a ``Context`` so tests can run the whole chain on synthetic markets. The CLI
(``tradealgo validate``) is the only entry point on real data, and it refuses while
``research.blind_until_phase5`` is true.
"""

from __future__ import annotations

import os
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass, replace
from typing import Any

import pandas as pd
import yaml

from tradealgo.backtest.event import InstrumentData, Leg, Result, run_legs
from tradealgo.backtest.metrics import daily_equity
from tradealgo.backtest.runner import RunSpec, build_strategy, load_context
from tradealgo.config import CONFIG_DIR, RiskCfg, StrategyCfg, load_base, load_broker, load_strategy
from tradealgo.costs.model import CostModel, SymbolSpec
from tradealgo.data.loader import load_bars
from tradealgo.fx.convert import AudConverter
from tradealgo.news.calendar import NewsCalendar
from tradealgo.risk.sizing import Mode
from tradealgo.strategy.ma_cross import MACross
from tradealgo.validation import walkforward as wf

TF = {"H1": pd.Timedelta(hours=1), "H4": pd.Timedelta(hours=4), "D1": pd.Timedelta(days=1)}
NY = "America/New_York"


def load_vcfg() -> dict[str, Any]:
    return yaml.safe_load((CONFIG_DIR / "validation.yaml").read_text("utf-8"))


@dataclass
class Context:
    data: dict[str, InstrumentData]     # H1 entry bars, D1 filter bars, by_tf {H4, D1}
    specs: dict[str, SymbolSpec]
    costs: CostModel
    fx: AudConverter
    news: NewsCalendar | None
    risk: RiskCfg
    warmup_end: pd.Timestamp            # common first signal time (UTC)
    cutoff_hour: int                    # Friday cutoff add-on, New York hour
    calendar_sha: str = ""


# --- configurations ---------------------------------------------------------------------------
def strategy_cfg(c: wf.Cfg) -> StrategyCfg:
    return load_strategy("trend_breakout").model_copy(update={
        "entry_tf": c.tf, "params": {"trend_lookback": c.trend_lookback,
                                     "breakout_bars": c.breakout_bars,
                                     "atr_mult": float(c.atr_mult)}})


def variant(c: wf.Cfg, cutoff_hour: int) -> dict[str, Any]:
    """Same identity as ``RunSpec.variant()``: the timeline (H1) is an engine detail, so an H4
    point here is the same variant as an H4 run in Phases 3-4."""
    s = strategy_cfg(c)
    return RunSpec(s, friday_cutoff_ny_hour=cutoff_hour if c.friday_cutoff else None,
                   news_filter=c.news_filter).variant()


def cfg_from_variant(v: dict[str, Any]) -> wf.Cfg:
    p = v["params"]
    return wf.Cfg(v["entry_tf"], int(p["trend_lookback"]), int(p["breakout_bars"]),
                  float(p["atr_mult"]), bool(v.get("news_filter")),
                  v.get("friday_cutoff_ny_hour") is not None)


def leg(c: wf.Cfg, cutoff_hour: int) -> Leg:
    return Leg(build_strategy(strategy_cfg(c)), TF[c.tf], c.news_filter,
               cutoff_hour if c.friday_cutoff else None, c.label)


# --- context ----------------------------------------------------------------------------------
def warmup_end(data: dict[str, InstrumentData], slow: int) -> pd.Timestamp:
    """First D1 close at which every instrument has ``slow`` D1 closes behind it."""
    return max(d.filt["close_time"].iloc[slow - 1] for d in data.values())


def slowest(grid: dict[str, dict[str, list]]) -> int:
    return max(int(x) for g in grid.values() for x in g["trend_lookback"])


def load_real_context(broker_name: str = "fusion", cost_stress: float = 1.0) -> Context:
    base = load_base()
    broker = load_broker(broker_name)
    s = strategy_cfg(wf.Cfg("H1", 100, 48, 3.0))
    ctx = load_context(base, broker, RunSpec(s, cost_stress=cost_stress))
    data_dir = base.paths.resolve().data_dir
    for n, d in ctx["data"].items():
        d.by_tf = {TF["H4"]: load_bars(n, "H4", data_dir, base.history), TF["D1"]: d.filt}
    vc = load_vcfg()
    return Context(ctx["data"], ctx["specs"], ctx["costs"], ctx["fx"], ctx["news"],
                   base.risk.model_copy(update={"friday_cutoff_ny_hour": None}),
                   warmup_end(ctx["data"], slowest(s.grid)),
                   int(vc["add_ons"]["friday_cutoff_ny_hour"]), ctx["calendar_sha"])


# --- runs -------------------------------------------------------------------------------------
def fx_date(ts: pd.Series | pd.DatetimeIndex) -> pd.DatetimeIndex:
    """FX date of a UTC time (the day that ends at the next 17:00 New York)."""
    idx = pd.DatetimeIndex(ts)
    return pd.DatetimeIndex((idx.tz_convert(NY) - pd.Timedelta(1, "ns")
                             + pd.Timedelta(hours=7)).date)


def run_legs_ctx(ctx: Context, legs: list[Leg], schedule: list[tuple[pd.Timestamp, int]],
                 mode: Mode = "research", run_id: str = "phase5") -> Result:
    return run_legs(legs=legs, schedule=schedule, data=ctx.data, specs=ctx.specs,
                    costs=ctx.costs, fx=ctx.fx, risk=ctx.risk, mode=mode, run_id=run_id,
                    tf=TF["H1"], news=ctx.news)


def run_cfg(ctx: Context, c: wf.Cfg, mode: Mode = "research") -> Result:
    """One configuration, continuously, from the common warm-up end (protocol §2)."""
    return run_legs_ctx(ctx, [leg(c, ctx.cutoff_hour)], [(ctx.warmup_end, 0)], mode)


def daily(equity: pd.Series) -> pd.Series:
    """End-of-FX-day equity with a DatetimeIndex of FX dates (what walkforward expects)."""
    d = daily_equity(equity, NY)
    d.index = pd.DatetimeIndex(pd.to_datetime(d.index))
    return d


def to_run(res: Result) -> wf.Run:
    daily_eq = daily(res.equity)
    t = res.trades
    if t.empty:
        ent = pd.DataFrame({"instrument": pd.Series(dtype=str),
                            "date": pd.Series(dtype="datetime64[ns]")})
    else:
        ent = pd.DataFrame({"instrument": t["instrument"].to_numpy(),
                            "date": fx_date(t["signal_time"])})
    return wf.Run(daily_eq, ent)


_CTX: Context | None = None


def _init(broker_name: str, cost_stress: float) -> None:
    global _CTX
    _CTX = load_real_context(broker_name, cost_stress)


def _work(c: wf.Cfg) -> tuple[wf.Cfg, wf.Run, dict[str, Any]]:
    assert _CTX is not None
    res = run_cfg(_CTX, c)
    return c, to_run(res), {"seconds": res.stats["seconds"], "n_trades": len(res.trades)}


def run_many(cfgs: list[wf.Cfg], workers: int, ctx: Context | None = None,
             broker_name: str = "fusion") -> dict[wf.Cfg, tuple[wf.Run, dict[str, Any]]]:
    """Continuous runs, one per configuration. With ``ctx`` (tests) they run in-process; on
    real data each worker process loads the context once."""
    if ctx is not None:
        out = {}
        for c in cfgs:
            res = run_cfg(ctx, c)
            out[c] = (to_run(res), {"seconds": res.stats["seconds"],
                                    "n_trades": len(res.trades)})
        return out
    n = workers or max(1, (os.cpu_count() or 2) - 1)
    with ProcessPoolExecutor(max_workers=min(n, len(cfgs)), initializer=_init,
                             initargs=(broker_name, 1.0)) as ex:
        return {c: (r, d) for c, r, d in ex.map(_work, cfgs)}


# --- walk-forward -----------------------------------------------------------------------------
def windows(vc: dict[str, Any], warm: pd.Timestamp) -> list[wf.Window]:
    w = vc["walk_forward"]
    out = wf.make_windows(int(w["first_oos_year"]), int(w["last_oos_year"]), int(w["is_years"]),
                          fx_date(pd.DatetimeIndex([warm]))[0])
    hy0, hy1 = w["holdout_window"]["is_years"]
    o0, o1 = w["holdout_window"]["oos"]
    out.append(wf.Window(len(out) + 1, pd.Timestamp(f"{hy0}-01-01"),
                         pd.Timestamp(f"{hy1}-12-31"), pd.Timestamp(o0, tz="UTC"),
                         pd.Timestamp(o1, tz="UTC") + pd.Timedelta(days=1)))
    return out


def walk_forward(vc: dict[str, Any], grid: dict[str, dict[str, list]], instruments: list[str],
                 warm: pd.Timestamp, runner) -> tuple[list[wf.Pick], dict[wf.Cfg, wf.Run],
                                                      dict[wf.Cfg, dict[str, Any]]]:
    """§3-§4 for all windows (11 OOS + the holdout window). ``runner(cfgs)`` returns
    {cfg: (Run, diag)}; it is called once for the grid and once for the add-on runs."""
    sel, add = vc["selection"], vc["add_ons"]
    pts = wf.grid_points(grid, sel["timeframes"])
    got = runner(pts)
    runs = {c: r for c, (r, _) in got.items()}
    diag = {c: d for c, (_, d) in got.items()}
    picks = [wf.select(runs, w, grid, instruments, sel) for w in windows(vc, warm)]
    need = sorted({replace(p.cfg, **{k: True}) for p in picks if p.cfg is not None
                   for k in ("news_filter", "friday_cutoff")} - set(runs))
    if need:
        got = runner(need)
        runs |= {c: r for c, (r, _) in got.items()}
        diag |= {c: d for c, (_, d) in got.items()}
    picks = [wf.decide_add_ons(p, runs, instruments, sel, add) for p in picks]
    return picks, runs, diag


def stitched(ctx: Context, picks: list[wf.Pick], mode: Mode = "research") -> Result:
    """§5: one account; new entries in OOS year Y use window Y's configuration; positions keep
    their own leg. Pass the OOS windows' picks only (not the holdout window's)."""
    oos = picks
    cfgs = list(dict.fromkeys(p.cfg for p in oos if p.cfg is not None))
    legs = [leg(c, ctx.cutoff_hour) for c in cfgs]
    # a flat year (no pick) is a None leg: no new entries, open positions keep their leg
    sched: list[tuple[pd.Timestamp, int | None]] = [
        (p.window.oos_start, None if p.cfg is None else cfgs.index(p.cfg)) for p in oos]
    sched.append((oos[-1].window.oos_end, None))       # no new entries after the last OOS year
    return run_legs_ctx(ctx, legs, sched, mode, run_id="oos_stitched")


def ma_cross_run(ctx: Context, vc: dict[str, Any], start: pd.Timestamp) -> Result:
    m = vc["ma_cross"]
    s = MACross(int(m["fast"]), int(m["slow"]), float(m["atr_mult"]), int(m["atr_period"]))
    return run_legs_ctx(ctx, [Leg(s, TF["D1"], label="ma_cross")], [(start, 0)],
                        run_id="ma_cross")
