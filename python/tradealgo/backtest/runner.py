"""Assemble a backtest from config + stored data (offline), run it, log it, write reports.

Shared by the CLI (``tradealgo backtest``) and, later, the Phase 5 validation code, so every
run goes through the same loading path, holdout guard and experiment log.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from typing import Any

import pandas as pd

from tradealgo.backtest.event import InstrumentData, Result, run_backtest
from tradealgo.backtest.metrics import blind_decisions, summarize
from tradealgo.config import (
    CONFIG_DIR,
    REPO_ROOT,
    BaseConfig,
    BrokerCfg,
    StrategyCfg,
    load_instruments,
    load_news,
)
from tradealgo.costs.model import CostModel, SymbolSpec
from tradealgo.costs.swap import SwapModel
from tradealgo.data import rates
from tradealgo.data.loader import load_bars
from tradealgo.experiments.log import VARIANT_BUDGET, ExperimentLog
from tradealgo.fx.convert import AudConverter
from tradealgo.news.calendar import NewsCalendar, check_coverage
from tradealgo.risk.sizing import Mode
from tradealgo.strategy.trend_breakout import TrendBreakout

EXPERIMENT_DB = REPO_ROOT / "experiments" / "experiments.sqlite"


class BlindnessError(RuntimeError):
    """An unblinded run was requested while the blindness rule is in force."""


TF_DELTA = {"H1": pd.Timedelta(hours=1), "H4": pd.Timedelta(hours=4)}


@dataclass(frozen=True)
class RunSpec:
    strategy: StrategyCfg
    mode: Mode = "research"
    instruments: tuple[str, ...] | None = None
    start: str | None = None
    end: str | None = None           # exclusive; research data stop at holdout_start anyway
    cost_stress: float = 1.0
    swap_stress: float = 0.0
    sample: str = "ENGINE_CHECK"
    friday_cutoff_ny_hour: int | None = None
    news_filter: bool = False        # Phase 5 add-on variant: blackout new entries around news
    news_costs: bool = True          # cost input: news spread/slippage widening (diagnostics off)
    holiday_costs: bool = True       # cost input: holiday spread widening (diagnostics off)
    notes: str = ""

    def variant(self) -> dict[str, Any]:
        """What makes a distinct strategy variant (HYPOTHESES.md: not costs, sizing, dates)."""
        return {"strategy": self.strategy.name, "entry_tf": self.strategy.entry_tf,
                "params": self.strategy.params, "fixed": self.strategy.fixed,
                "friday_cutoff_ny_hour": self.friday_cutoff_ny_hour,
                "news_filter": self.news_filter}


def build_strategy(cfg: StrategyCfg) -> TrendBreakout:
    if cfg.name != "trend_breakout":
        raise ValueError(f"unknown strategy {cfg.name}")
    p = {**cfg.params, **cfg.fixed}
    return TrendBreakout(int(p["trend_lookback"]), int(p["breakout_bars"]),
                         float(p["atr_mult"]), int(p.get("atr_period", 14)), cfg.entry_tf)


def _slice(df: pd.DataFrame, start: str | None, end: str | None) -> pd.DataFrame:
    if start:
        df = df[df.index >= pd.Timestamp(start, tz="UTC")]
    if end:
        df = df[df["close_time"] <= pd.Timestamp(end, tz="UTC")]
    return df


def load_context(base: BaseConfig, broker: BrokerCfg, spec: RunSpec) -> dict[str, Any]:
    data_dir = base.paths.resolve().data_dir
    insts_cfg = load_instruments().traded
    names = list(spec.instruments or insts_cfg)
    raw_specs = json.loads((data_dir / "specs" / f"{broker.name}.json").read_text("utf-8"))
    specs = {n: SymbolSpec.from_mt5(n, raw_specs[broker.broker_symbol(n)]) for n in insts_cfg}
    table = pd.read_parquet(data_dir / "spreads" / broker.name / "cost_model.parquet")
    swap_model = None
    if broker.swap is not None and broker.swap.model == "rates":
        monthly = pd.read_parquet(data_dir / "rates" / "monthly.parquet")
        fit = json.loads((data_dir / "rates" / f"swap_fit_{broker.name}.json").read_text("utf-8"))
        swap_model = SwapModel(monthly[list(rates.SERIES)],
                               {n: (i.base, i.quote) for n, i in insts_cfg.items()},
                               {n: s.point for n, s in specs.items()}, broker.swap.year_days)
        swap_model.markups.update(fit["markups"])
    if broker.spread_model is None:
        raise ValueError(f"{broker.name}: no spread_model in config")
    nw = broker.spread_model.news
    news = NewsCalendar.from_config(load_news(), data_dir, nw.before_min, nw.after_min)
    costs = CostModel(broker, specs, table, stress=spec.cost_stress, swap_model=swap_model,
                      swap_stress=spec.swap_stress,
                      in_news=news.in_news if spec.news_costs else None,
                      holiday=spec.holiday_costs)
    h = base.history
    fx = AudConverter(load_bars("AUDUSD", "H1", data_dir, h),
                      load_bars("USDJPY", "H1", data_dir, h))
    data = {}
    for n in names:
        e = _slice(load_bars(n, spec.strategy.entry_tf, data_dir, h), spec.start, spec.end)
        f = _slice(load_bars(n, spec.strategy.filter_tf, data_dir, h), None, spec.end)
        i = insts_cfg[n]
        data[n] = InstrumentData(e, f, i.base, i.quote, i.kind)
    check_coverage(news, min(d.entry.index[0] for d in data.values()),
                   max(d.entry["close_time"].iloc[-1] for d in data.values()))
    # Provenance (gate review): the event table AND the settings that turn it into windows
    # (config/news.yaml, the broker's news cost minutes and multiplier).
    ev_hash = pd.util.hash_pandas_object(news.events, index=False).to_numpy().tobytes()
    prov = hashlib.sha256(ev_hash)
    prov.update((CONFIG_DIR / "news.yaml").read_bytes())
    prov.update(nw.model_dump_json().encode())
    cal_sha = prov.hexdigest()[:12]
    return {"data": data, "specs": {n: specs[n] for n in names}, "costs": costs, "fx": fx,
            "news": news, "calendar_sha": cal_sha}


def run(base: BaseConfig, broker: BrokerCfg, spec: RunSpec, blind: bool = True,
        reports: bool = True) -> tuple[str, Result, dict[str, Any]]:
    """Log, run, summarise, write ``reports/<run_id>/``. Returns (run_id, result, summary)."""
    if not blind and base.research.blind_until_phase5:
        raise BlindnessError("performance is hidden until Phase 5 is approved "
                             "(config/base.yaml research.blind_until_phase5)")
    bad = spec.strategy.off_grid()
    if bad:
        raise ValueError("refused: parameters outside the pre-registered grid (docs/HYPOTHESES.md"
                         "): " + "; ".join(bad) + ". For H4 pass e.g. --set breakout_bars=12.")
    risk = base.risk.model_copy(update={"friday_cutoff_ny_hour": spec.friday_cutoff_ny_hour})
    ctx = load_context(base, broker, spec)
    starts = [d.entry.index[0] for d in ctx["data"].values()]
    ends = [d.entry["close_time"].iloc[-1] for d in ctx["data"].values()]
    elog = ExperimentLog(EXPERIMENT_DB, REPO_ROOT)
    run_id = elog.start(
        hypothesis="H1", timeframe=spec.strategy.entry_tf, variant=spec.variant(),
        config={"strategy": spec.strategy.model_dump(), "risk": risk.model_dump(),
                "mode": spec.mode, "cost_stress": spec.cost_stress,
                "swap_stress": spec.swap_stress, "broker": broker.name,
                "instruments": list(ctx["data"]), "news_filter": spec.news_filter,
                "news_costs": spec.news_costs, "holiday_costs": spec.holiday_costs,
                "news_calendar_sha": ctx["calendar_sha"]},
        data_start=str(min(starts)), data_end=str(max(ends)), sample=spec.sample,
        cost_model=(f"{broker.name} x{spec.cost_stress} swap{spec.swap_stress:+}"
                    + (" +news" if spec.news_costs else "")
                    + (" +holiday" if spec.holiday_costs else "")),
        sizing_mode=spec.mode, notes=spec.notes)
    try:
        res = run_backtest(strategy=build_strategy(spec.strategy), data=ctx["data"],
                           specs=ctx["specs"], costs=ctx["costs"], fx=ctx["fx"], risk=risk,
                           mode=spec.mode, run_id=run_id, tf=TF_DELTA[spec.strategy.entry_tf],
                           news=ctx["news"] if spec.news_filter else None)
    except Exception as exc:
        elog.fail(run_id, repr(exc))
        raise
    summary = summarize(res.trades, res.decisions, res.equity, res.stats, blind=blind)
    if not blind:  # outcome-derived: hidden in blind runs (still in the run files)
        summary["shadow_loss_pauses"] = len(res.shadow_pauses)
        summary["max_loss_streak"] = res.max_loss_streak
    summary["variants_used"] = f"{elog.variants_used()}/{VARIANT_BUDGET}"
    elog.finish(run_id, summary)
    if reports:
        out = base.paths.resolve().reports_dir / run_id
        out.mkdir(parents=True, exist_ok=True)
        if not blind:  # trade and equity files carry outcomes: not written in blind runs
            res.trades.to_parquet(out / "trades.parquet")
            res.equity.to_frame().to_parquet(out / "equity.parquet")
        d = blind_decisions(res.decisions) if blind else res.decisions.copy()
        d["values"] = d["values"].map(lambda v: json.dumps(v, default=str))
        d.to_parquet(out / "decisions.parquet")
        (out / "summary.json").write_text(json.dumps(summary, indent=2, default=str), "utf-8")
        if not blind:  # loss streaks are outcome-derived
            (out / "shadow_pauses.json").write_text(json.dumps(res.shadow_pauses, indent=2,
                                                               default=str), "utf-8")
    return run_id, res, summary

