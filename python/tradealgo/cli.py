"""Command-line entry point: ``tradealgo <command>``."""

from __future__ import annotations

import argparse
import logging
import os
import sys

from tradealgo.config import load_base, load_instruments
from tradealgo.data.histdata import HistDataClient, Period, build_symbol_frame


def _cmd_fetch_histdata(args: argparse.Namespace) -> int:
    base = load_base()
    instruments = load_instruments().all()
    paths = base.paths.resolve()
    raw_dir = paths.data_dir / "raw" / "histdata"
    client = HistDataClient(base.histdata, raw_dir)
    symbols = args.symbols or list(instruments)
    for name in symbols:
        hd_sym = instruments[name].histdata
        if args.year:
            zips = [client.download(hd_sym, Period(args.year))]
        else:
            zips, failed = client.download_all(hd_sym, base.history.start.year)
            if failed:
                logging.error("%s: %d period(s) failed (%s); NOT building Parquet - rerun to "
                              "resume from cache", name, len(failed),
                              ", ".join(p.file_stem for p in failed))
                continue
        if args.no_build:
            continue
        _build_parquet(name, zips)
    return 0


def _build_parquet(name: str, zips: list) -> None:
    base = load_base()
    paths = base.paths.resolve()
    df = build_symbol_frame(zips, base.histdata.source_clock)
    out = paths.data_dir / "parquet" / "histdata" / "M1" / f"{name}.parquet"
    out.parent.mkdir(parents=True, exist_ok=True)
    df.to_parquet(out)
    logging.info("%s: %d M1 bars %s .. %s -> %s", name, len(df), df.index[0],
                 df.index[-1], out)


def _cmd_build_histdata(args: argparse.Namespace) -> int:
    """Rebuild M1 Parquet from cached zips only (no network). Covers whatever is cached."""
    base = load_base()
    instruments = load_instruments().all()
    raw_dir = base.paths.resolve().data_dir / "raw" / "histdata"
    for name in args.symbols or list(instruments):
        zips = sorted((raw_dir / instruments[name].histdata).glob("*.zip"))
        if not zips:
            logging.error("%s: no cached zips", name)
            continue
        logging.info("%s: building from %d cached zips (%s .. %s)", name, len(zips),
                     zips[0].stem, zips[-1].stem)
        _build_parquet(name, zips)
    return 0


def _cmd_validate_data(args: argparse.Namespace) -> int:
    import pandas as pd

    from tradealgo.config import REPO_ROOT
    from tradealgo.data.validation_report import build_report

    base = load_base()
    instruments = load_instruments().all()
    paths = base.paths.resolve()
    src = paths.data_dir / "parquet" / "histdata" / "M1"
    names = args.symbols or list(instruments)
    frames = {n: pd.read_parquet(src / f"{n}.parquet") for n in names}
    summary = build_report(frames, instruments, paths.data_dir / "parquet" / "histdata",
                           REPO_ROOT / "docs" / "DATA_VALIDATION.md")
    print(summary.T.to_string())
    return 0


def _mt5_reader(broker_name: str):
    from tradealgo.config import REPO_ROOT, load_broker
    from tradealgo.data.mt5_source import MT5Reader, credentials_from_env, load_env_file

    broker = load_broker(broker_name)
    load_env_file(REPO_ROOT / ".env")
    reader = MT5Reader(broker)
    reader.connect(credentials_from_env(broker.env_prefix))
    return broker, reader


def _cmd_mt5_symbols(args: argparse.Namespace) -> int:
    _, reader = _mt5_reader(args.broker)
    try:
        names = reader.list_symbols()
    finally:
        reader.shutdown()
    pat = (args.filter or "").upper()
    for n in sorted(names):
        if pat in n.upper():
            print(n)
    return 0


def _cmd_mt5_specs(args: argparse.Namespace) -> int:
    import json

    broker, reader = _mt5_reader(args.broker)
    study = getattr(args, "study", None)
    if study:   # Study 2+: the study's own universe, saved to its own file (H1 specs untouched)
        from tradealgo.studies import load_study
        cfg = load_study(study)
        syms = sorted(set(cfg.symbols.values()) | {"AUDUSD.r", "EURAUD.r", "USDHKD.r"})
    else:
        syms = [broker.broker_symbol(n) for n in load_instruments().all()]
    try:
        specs = reader.symbol_specs(syms)
    finally:
        reader.shutdown()
    name = f"{broker.name}_{study}" if study else broker.name
    out = load_base().paths.resolve().data_dir / "specs" / f"{name}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(specs, indent=2, default=str), encoding="utf-8")
    logging.info("wrote %s", out)
    return 0


def _cmd_mt5_fetch(args: argparse.Namespace) -> int:
    from datetime import datetime

    broker, reader = _mt5_reader(args.broker)
    instruments = load_instruments().all()
    tf = args.timeframe
    out_dir = load_base().paths.resolve().data_dir / "parquet" / broker.name / tf
    out_dir.mkdir(parents=True, exist_ok=True)
    try:
        for name in args.symbols or list(instruments):
            df = reader.bars(broker.broker_symbol(name), datetime(2000, 1, 1),
                             datetime.now(), tf)
            df.to_parquet(out_dir / f"{name}.parquet")
            rng = f"{df.index[0]} .. {df.index[-1]}" if len(df) else "no data"
            logging.info("%s: %d %s bars %s", name, len(df), tf, rng)
    finally:
        reader.shutdown()
    return 0


def _cmd_align_check(args: argparse.Namespace) -> int:
    import json

    import pandas as pd

    from tradealgo.config import REPO_ROOT, load_broker
    from tradealgo.data.align_report import analyse_instrument, build_report

    broker = load_broker(args.broker)
    data = load_base().paths.resolve().data_dir
    specs = json.loads((data / "specs" / f"{broker.name}.json").read_text(encoding="utf-8"))
    sections = []
    for name in args.symbols or list(load_instruments().all()):
        def rd(src: str, tf: str, n: str = name) -> pd.DataFrame:
            path = data / "parquet" / src / tf / f"{n}.parquet"
            return pd.read_parquet(path) if path.exists() else pd.DataFrame(columns=["close"])
        point = specs[broker.broker_symbol(name)]["point"]
        sections.append(analyse_instrument(name, rd("histdata", "M1"), rd("histdata", "H1"),
                                           rd(broker.name, "M1"), rd(broker.name, "H1"),
                                           point))
        logging.info("%s: done", name)
    summary = build_report(sections, broker.name,
                           REPO_ROOT / "docs" / f"ALIGNMENT_{broker.name.upper()}.md")
    print(summary.to_string())
    return 0


def _cmd_mt5_spreads(args: argparse.Namespace) -> int:
    """Fetch bid/ask ticks in chunks and store per-minute spread stats (read-only)."""
    from datetime import datetime, timedelta

    import pandas as pd

    from tradealgo.data.spread_model import minute_spreads

    broker, reader = _mt5_reader(args.broker)
    out_dir = load_base().paths.resolve().data_dir / "parquet" / broker.name / "spread_m1"
    out_dir.mkdir(parents=True, exist_ok=True)
    end = datetime.now() + timedelta(days=1)
    start = end - timedelta(days=broker.ticks.lookback_days)
    step = timedelta(days=broker.ticks.chunk_days)
    try:
        for name in args.symbols or list(load_instruments().all()):
            sym, parts, n_ticks = broker.broker_symbol(name), [], 0
            t = start
            while t < end:
                ticks = reader.ticks(sym, t, min(t + step, end))
                n_ticks += len(ticks)
                if len(ticks):
                    parts.append(minute_spreads(ticks))
                t += step
            df = pd.concat(parts).sort_index() if parts else minute_spreads(pd.DataFrame())
            df = df[~df.index.duplicated(keep="last")]
            df.to_parquet(out_dir / f"{name}.parquet")
            rng = f"{df.index[0]} .. {df.index[-1]}" if len(df) else "no ticks"
            logging.info("%s: %d ticks -> %d minutes %s", name, n_ticks, len(df), rng)
    finally:
        reader.shutdown()
    return 0


def _cmd_spread_model(args: argparse.Namespace) -> int:
    """Build hour-of-week spread profiles from stored minute spreads (offline) + report."""
    import json

    import pandas as pd

    from tradealgo.config import REPO_ROOT, load_broker
    from tradealgo.data.spread_model import hour_of_week_profile, session_summary

    base, broker = load_base(), load_broker(args.broker)
    cfg = base.spread_model
    data = base.paths.resolve().data_dir
    specs = json.loads((data / "specs" / f"{broker.name}.json").read_text(encoding="utf-8"))
    src = data / "parquet" / broker.name / "spread_m1"
    out_dir = data / "spreads" / broker.name
    out_dir.mkdir(parents=True, exist_ok=True)
    profiles, sessions, notes = [], {}, []
    for name in args.symbols or list(load_instruments().all()):
        minutes = pd.read_parquet(src / f"{name}.parquet")
        point = specs[broker.broker_symbol(name)]["point"]
        prof = hour_of_week_profile(minutes, cfg.profile_tz, cfg.high_quantile,
                                    cfg.min_minutes, point)
        profiles.append(prof.assign(instrument=name).reset_index())
        sessions[name] = session_summary(minutes, cfg.profile_tz, point)
        notes.append(f"| {name} | {minutes.index[0]:%Y-%m-%d} .. {minutes.index[-1]:%Y-%m-%d} "
                     f"| {len(minutes):,} | {int(prof['thin'].sum())} | {point:g} |")
    allp = pd.concat(profiles, ignore_index=True)
    allp.to_parquet(out_dir / "hour_of_week.parquet")
    table_mean = pd.DataFrame({n: s["mean_pts"] for n, s in sessions.items()})
    table = pd.DataFrame({n: s["median_pts"] for n, s in sessions.items()})
    q = f"q{round(cfg.high_quantile * 100)}_pts"
    peak = (allp.sort_values("median_pts", ascending=False).groupby("instrument").head(3)
            [["instrument", "dow", "hour", "median_pts", q, "n_minutes"]])
    doc = [
        f"# Phase 2 — {broker.name} spread model (hour-of-week, from ticks)",
        "",
        f"Generated by `tradealgo spread-model --broker {broker.name}`. Source: bid/ask ticks "
        "(`tradealgo mt5-spreads`), aggregated to per-minute mean spread, then profiled by "
        f"weekday x hour in {cfg.profile_tz} time. Table: "
        f"`data/spreads/{broker.name}/hour_of_week.parquet`. Spreads in broker points.",
        "",
        "**Not observed, modelled:** the profile covers only the tick window below. Applying "
        "it to 2010-2025 assumes today's spreads held then; older spreads were probably wider. "
        "News widening is not included yet (Phase 4 adds it from the event calendar). "
        "Commission (A$4.50 round turn per lot) is separate. MT5's per-bar `spread` column is "
        "NOT used: on this account it behaves like the bar's minimum spread.",
        "",
        "| instrument | tick window (UTC) | minutes | thin hour cells | point |",
        "|---|---|---|---|---|",
        *notes,
        "",
        "## Mean spread by session (points) — expected cost per fill",
        "",
        table_mean.to_markdown(),
        "",
        "## Median spread by session (points) — typical quote",
        "",
        table.to_markdown(),
        "",
        "## Widest hour-of-week cells (median, points)",
        "",
        peak.to_markdown(index=False),
        "",
    ]
    (REPO_ROOT / "docs" / f"SPREADS_{broker.name.upper()}.md").write_text("\n".join(doc),
                                                                          encoding="utf-8")
    print("mean (points):\n" + table_mean.to_string())
    return 0


def _cmd_validate(args: argparse.Namespace) -> int:
    """Phase 5 walk-forward validation (docs/VALIDATION_PROTOCOL.md). The full run computes and
    shows outcomes, so it is refused while research.blind_until_phase5 is true. ``--smoke``
    runs the same chain on the two grid centres with few random/MC runs, and prints only
    diagnostics (timing, counts): allowed while blind, to catch real-data crashes early."""
    import json
    from datetime import UTC, datetime

    from tradealgo.backtest.runner import EXPERIMENT_DB
    from tradealgo.config import REPO_ROOT, load_base, load_instruments, load_strategy
    from tradealgo.experiments.log import ExperimentLog
    from tradealgo.validation import pipeline as pl
    from tradealgo.validation import report
    from tradealgo.validation import run as vr

    base = load_base()
    if not args.smoke and base.research.blind_until_phase5:
        logging.error("refused: the full validation shows outcomes, and research."
                      "blind_until_phase5 is true (only the user flips it). Use --smoke for a "
                      "blind mechanics check.")
        return 2
    vc = pl.load_vcfg()
    grid = load_strategy("trend_breakout").grid
    instruments = list(load_instruments().traded)
    elog = ExperimentLog(EXPERIMENT_DB, REPO_ROOT)
    workers = args.workers if args.workers is not None else int(vc["workers"])
    if args.smoke:
        grid = {tf: {k: [v[len(v) // 2]] for k, v in g.items()} for tf, g in grid.items()}
    ctx = pl.load_real_context(args.broker)
    out = vr.run_validation(
        ctx=ctx, vc=vc, grid=grid, instruments=instruments,
        runner=lambda cfgs: pl.run_many(cfgs, workers, broker_name=args.broker),
        stress_ctx=lambda k: pl.load_real_context(args.broker, cost_stress=k),
        elog=None if args.smoke else elog, parallel=True, workers=workers,
        random_runs=5 if args.smoke else None, mc_runs=100 if args.smoke else None)
    if args.smoke:
        summary = vr.blind_summary(out)
        rid = elog.start(hypothesis="SMOKE", timeframe="WF",
                         variant={"smoke": "phase5 pipeline mechanics, blind"},
                         config={"grid": grid}, data_start=None, data_end=None,
                         sample="SMOKE_BLIND", cost_model=f"{args.broker} x1.0",
                         sizing_mode="research", notes="blind: diagnostics only")
        elog.finish(rid, summary)
        print(json.dumps(summary, indent=2, default=str))
        return 0
    stamp = f"{datetime.now(UTC):%Y%m%dT%H%M%S}"
    out_dir = base.paths.resolve().reports_dir / "phase5" / stamp
    out_dir.mkdir(parents=True, exist_ok=True)
    fr = out.pop("_frames")
    fr["trades"].to_parquet(out_dir / "oos_trades.parquet")
    fr["equity"].to_frame().to_parquet(out_dir / "oos_equity.parquet")
    (out_dir / "results.json").write_text(json.dumps(out, indent=2, default=str), "utf-8")
    out["_frames"] = fr
    (out_dir / "report.html").write_text(report.render(out), "utf-8")
    print(f"OOS verdict: {out['verdict_oos']}   tripwires: "
          f"{[k for k, v in out['tripwires'].items() if v is True]}")
    print(f"report: {out_dir / 'report.html'}")
    return 0


def _cmd_backtest(args: argparse.Namespace) -> int:
    """Run one backtest from stored data. Blind by default (no performance figures)."""
    import json

    from tradealgo.backtest.runner import RunSpec, run
    from tradealgo.config import load_broker, load_strategy

    strat = load_strategy(args.strategy)
    upd: dict = {}
    if args.tf:
        upd["entry_tf"] = args.tf
    params = dict(strat.params)
    for kv in args.set or []:
        k, _, v = kv.partition("=")
        if k not in params:
            raise SystemExit(f"unknown parameter {k}; known: {sorted(params)}")
        params[k] = float(v) if "." in v else int(v)
    strat = strat.model_copy(update={**upd, "params": params})
    base = load_base()
    if args.unblind and (args.sample == "ENGINE_CHECK" or base.research.blind_until_phase5):
        raise SystemExit("--unblind is refused: performance is first looked at under the Phase 5 "
                         "protocol (research.blind_until_phase5; ENGINE_CHECK runs never)")
    spec = RunSpec(strategy=strat, mode=args.mode,
                   instruments=tuple(args.instruments) if args.instruments else None,
                   start=args.start, end=args.end, cost_stress=args.cost_stress,
                   swap_stress=args.swap_stress, sample=args.sample,
                   news_filter=args.news_filter, news_costs=not args.no_news_costs,
                   holiday_costs=not args.no_holiday_costs, notes=args.notes or "")
    run_id, _, summary = run(base, load_broker(args.broker), spec,
                             blind=not args.unblind)
    print(f"run {run_id}")
    print(json.dumps(summary, indent=2, default=str))
    return 0


def _cmd_news_build(args: argparse.Namespace) -> int:
    """Build the historical news calendar (offline) and print releases per year."""
    from tradealgo.config import load_news
    from tradealgo.news.calendar import build_calendar
    from tradealgo.news.report import coverage_table

    data_dir = load_base().paths.resolve().data_dir
    cal, cov = build_calendar(load_news(), data_dir)
    out = data_dir / "news" / "calendar.parquet"   # derived from the archive: gitignored
    cal.to_parquet(out)
    print(coverage_table(cal).to_string())
    print("coverage (last known date per event):",
          {k: str(v) for k, v in sorted(cov.items())})
    print(f"{len(cal)} releases -> {out}")
    return 0


def _cmd_news_live(args: argparse.Namespace) -> int:
    """Fetch the live weekly feed (cached, read-only), match it, print windows and alerts.
    Exit code 1 if any ALERT (user action needed)."""
    from tradealgo.config import load_news
    from tradealgo.news.calendar import build_calendar
    from tradealgo.news.live import build_week, feed_week, fetch_feed, parse_feed

    cfg = load_news()
    data_dir = load_base().paths.resolve().data_dir
    feed = parse_feed(fetch_feed(cfg, data_dir))
    sched, cov = build_calendar(cfg, data_dir)
    mon, sun = feed_week(feed)
    wk = build_week(cfg, feed, sched, cov, mon, sun)
    print(f"week {mon}..{sun}: {len(wk.windows)} blackout windows")
    print(wk.windows.to_string(index=False))
    for a in wk.alerts:
        print(f"[{a.level}] {a.kind}: {a.message}")
    return 1 if any(a.level == "ALERT" for a in wk.alerts) else 0


def _cmd_news_report(args: argparse.Namespace) -> int:
    """Blind Phase 4 report: signals blocked per instrument/year (from the decision files of the
    given runs) and the change in cost inputs. Prints markdown."""
    import json

    import pandas as pd

    from tradealgo.backtest.runner import RunSpec, load_context
    from tradealgo.config import load_broker, load_news, load_strategy
    from tradealgo.costs.model import CostModel
    from tradealgo.news.calendar import build_calendar
    from tradealgo.news.report import blocked_table, cost_input_table, coverage_table

    base = load_base()
    rep = base.paths.resolve().reports_dir
    data_dir = base.paths.resolve().data_dir
    cal, _ = build_calendar(load_news(), data_dir)
    print("## Calendar releases per year\n")
    print(coverage_table(cal).to_markdown())
    for rid in args.runs:
        d = pd.read_parquet(rep / rid / "decisions.parquet")
        summ = json.loads((rep / rid / "summary.json").read_text("utf-8"))
        print(f"\n## Run {rid}: signals blocked / signals\n")
        print(blocked_table(d).to_markdown())
        print("\ndecisions_by_reason:", summ.get("decisions_by_reason"))
        print("costs:", summ.get("costs"))
    broker = load_broker("fusion")
    for tf in ("H1", "H4"):
        strat = load_strategy("trend_breakout").model_copy(update={"entry_tf": tf})
        ctx = load_context(base, broker, RunSpec(strategy=strat))
        on = ctx["costs"]
        off = CostModel(broker, on.specs, pd.read_parquet(
            data_dir / "spreads" / broker.name / "cost_model.parquet"), holiday=False)
        bars = {n: d.entry for n, d in ctx["data"].items()}
        span = pd.Timedelta(hours=1 if tf == "H1" else 4)
        print(f"\n## Cost inputs, {tf} bars, 2010-2024 (with news + holiday vs without)\n")
        print(cost_input_table(on, off, bars, span).to_markdown())
    return 0


def _cmd_swap_model(args: argparse.Namespace) -> int:
    """Monthly overnight rates -> swap markup fit + validation -> SWAP report."""
    import json

    import pandas as pd

    from tradealgo.config import REPO_ROOT, load_broker
    from tradealgo.costs.swap import SwapModel, fit_all
    from tradealgo.data import rates
    from tradealgo.data.loader import load_bars

    base, broker = load_base(), load_broker(args.broker)
    if broker.swap is None:
        raise SystemExit(f"{broker.name}: no swap section in config")
    data = base.paths.resolve().data_dir
    raw = data / "raw" / "rates"
    if not args.offline:
        rates.download(raw)
    monthly, eur_basis = rates.build_monthly(raw)
    out = data / "rates"
    out.mkdir(parents=True, exist_ok=True)
    monthly.to_parquet(out / "monthly.parquet")

    specs_all = json.loads((data / "specs" / f"{broker.name}.json").read_text(encoding="utf-8"))
    insts = load_instruments().traded
    pairs = {n: (i.base, i.quote) for n, i in insts.items()}
    specs = {n: specs_all[broker.broker_symbol(n)] for n in insts}
    points = {n: s["point"] for n, s in specs.items()}
    prices, asof = {}, {}
    for n in insts:
        h1 = pd.read_parquet(data / "parquet" / broker.name / "H1" / f"{n}.parquet")
        prices[n], asof[n] = float(h1["close"].iloc[-1]), h1.index[-1]
    ts = max(asof.values())
    model = SwapModel(monthly[list(rates.SERIES)], pairs, points, broker.swap.year_days)
    fits = fit_all(model, specs, prices, ts)
    tol = broker.swap.fit_tolerance_pa
    (out / f"swap_fit_{broker.name}.json").write_text(json.dumps(
        {"calibrated_at": str(ts), "markups": model.markups,
         "prices": prices}, indent=2), encoding="utf-8")

    lines = [f"# Historical swap model ({broker.name})", "",
             f"Generated by `tradealgo swap-model`. Calibrated {ts:%Y-%m-%d %H:%M} UTC. "
             "Config: `config/brokers/{0}.yaml` -> `swap`.".format(broker.name), "",
             "## Method", "",
             "- Overnight rates, monthly (FRED, OECD 'call money/interbank' series "
             f"{', '.join(f'{c} `{s}`' for c, s in rates.SERIES.items())}). EUR after the OECD "
             f"series ends: ECB deposit rate `{rates.ECB_DEPOSIT}` (monthly mean) + "
             f"{eur_basis:+.3f} pp basis (mean gap over the last {rates.EUR_BASIS_MONTHS} "
             "overlapping months).",
             "- Long carry = r_base - r_quote - markup; short carry = r_quote - r_base - markup. "
             "One symmetric markup per instrument, fitted to today's long and short swap.",
             "- **No lookahead:** a swap in month M uses month M-1's average rate.",
             "- **Gold:** XAU is treated as a zero-yield currency (no free lease-rate history). "
             "Long gold pays the USD rate + markup; short gold earns the USD rate - markup. "
             "Today's lease rate is absorbed into the fitted markup, so the error is how much "
             "the lease rate has moved since. Gold swap is therefore the weakest of the five.",
             "- Triple swap on the broker's triple day (Wednesday rollover) as per MT5 spec.",
             f"- Swap stress cases: {broker.swap.stress} (adverse = debits x(1+s), credits "
             "x(1-s)). Swap is NOT in the total-cost stress; it is its own line in every result.",
             "", f"## Validation against current {broker.name} swaps", "",
             f"Tolerance: |residual| <= {100 * tol:.2f}% p.a. of notional per instrument. "
             "The residual is the part of today's long/short asymmetry that the rate "
             "differential does not explain.", "",
             "| Instrument | Price | Markup %pa | Carry now %pa | Long actual | Long model | "
             "Short actual | Short model | Residual %pa | OK |",
             "|---|---|---|---|---|---|---|---|---|---|"]
    failed = []
    for f in fits:
        ok = f.within(tol)
        failed += [] if ok else [f.instrument]
        lines.append(f"| {f.instrument} | {prices[f.instrument]:g} | {100 * f.markup:.2f} | "
                     f"{100 * f.carry_now:+.2f} | {f.long_actual_pts:.2f} | "
                     f"{f.long_model_pts:.2f} | {f.short_actual_pts:.2f} | "
                     f"{f.short_model_pts:.2f} | {100 * f.residual_pa:+.2f} | "
                     f"{'yes' if ok else '**NO**'} |")
    lines += ["", "Swaps in points per lot per night (MT5 `swap_mode` = points).", "",
              "## Modelled swap by year (points per lot per night, mid-year rates, mean price)",
              ""]
    for n in insts:
        d1 = load_bars(n, "D1", data, base.history)
        tbl = model.yearly_table(n, d1["close"])
        lines += [f"### {n}", "", tbl.to_markdown(), ""]
    path = REPO_ROOT / "docs" / f"SWAP_{broker.name.upper()}.md"
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    logging.info("wrote %s", path)
    if failed:
        logging.error("swap fit outside tolerance for %s", failed)
        return 1
    return 0


def _cmd_cost_model(args: argparse.Namespace) -> int:
    """Modelled spread table (instrument x NY hour-of-week) + COSTS report (offline)."""
    import json

    import pandas as pd

    from tradealgo.config import REPO_ROOT, load_broker
    from tradealgo.data.cost_profile import build_cost_profile, pip_size

    base, broker = load_base(), load_broker(args.broker)
    if broker.spread_model is None:
        raise SystemExit(f"{broker.name}: no spread_model in config")
    data = base.paths.resolve().data_dir
    specs = json.loads((data / "specs" / f"{broker.name}.json").read_text(encoding="utf-8"))
    measured = pd.read_parquet(data / "spreads" / broker.name / "hour_of_week.parquet")
    frames, rows = [], []
    sessions = {"Asia 19-02": [19, 20, 21, 22, 23, 0, 1], "London 03-08": [3, 4, 5, 6, 7],
                "Overlap 08-12": [8, 9, 10, 11], "NY pm 12-16": [12, 13, 14, 15],
                "Rollover 17": [17]}
    for name in load_instruments().traded:
        spec = specs[broker.broker_symbol(name)]
        point, digits = spec["point"], spec["digits"]
        m = measured[measured["instrument"] == name].set_index(["dow", "hour"])
        prof = build_cost_profile(name, m, broker.spread_model, point, digits)
        frames.append(prof.reset_index())
        wk = prof[prof.index.get_level_values("dow") < 5]  # Mon-Fri cells
        comm_pts = broker.commission_per_lot_round_turn_aud / spec["trade_tick_value"] * (
            spec["trade_tick_size"] / point)
        row = {"instrument": name, "point": point,
               "pip_pts": round(pip_size(point, digits) / point)}
        for s, hrs in sessions.items():
            row[s] = round(float(wk[wk.index.get_level_values("hour").isin(hrs)]
                                 ["spread_pts"].mean()), 2)
        row["commission_rt_pts"] = round(comm_pts, 2)
        slip = broker.spread_model.slippage_pts.get(name, 0.0)
        row["slippage_rt_pts"] = 2 * slip
        row["all_in_rt_overlap_pts"] = round(row["Overlap 08-12"] + comm_pts + 2 * slip, 2)
        rows.append(row)
    table = pd.DataFrame(rows).set_index("instrument")
    out = pd.concat(frames, ignore_index=True)
    out.to_parquet(data / "spreads" / broker.name / "cost_model.parquet")
    cfg = broker.spread_model
    sess_txt = ", ".join(f"{s.name} {s.start_hour_ny:02d}-{s.end_hour_ny:02d} NY x{s.mult}"
                         for s in cfg.session_multipliers)
    doc = [
        f"# Phase 2 — {broker.name} cost model (spreads + commission)",
        "",
        f"Generated by `tradealgo cost-model --broker {broker.name}` from "
        f"`config/brokers/{broker.name}.yaml` and the measured demo tick profile "
        f"(`docs/SPREADS_{broker.name.upper()}.md`). Table used by backtests: "
        f"`data/spreads/{broker.name}/cost_model.parquet` (instrument x New York weekday x hour).",
        "",
        "## Rules",
        "",
        f"- **FX** ({', '.join(f'{k} {v} pip' for k, v in cfg.fx_base_pips.items())}): "
        "conservative modelled base (the demo quotes FX with bid = ask). Basis: independent "
        "third-party test averages for a comparable raw-spread account (Pepperstone Razor, "
        "published by a broker-comparison site) of about 0.19 / 0.41 / 0.36 / 0.19 pip "
        "(EURUSD / GBPUSD / USDJPY / AUDUSD), plus a safety margin; not Fusion's own figures. "
        "**Assumptions:** to be checked against `log-spreads` / Pepperstone data during the one "
        f"allowed recalibration. Session multipliers: {sess_txt}. Per cell, spread = "
        "max(base x session, "
        "measured demo mean): the measured rollover widening (16:50-18:10 NY) wins there.",
        f"- **Measured** ({', '.join(cfg.measured)}): the demo tick profile itself (mean per "
        "cell). No value during the 17:00 NY trading halt.",
        f"- **News** (Phase 4, `config/news.yaml` calendar): spread and slippage "
        f"x{cfg.news.mult} from {cfg.news.before_min} min before to {cfg.news.after_min} min "
        "after each core high-impact release (BoJ: around its 11:00-14:00 JST window). Stop/TP "
        "fills inside a bar pay it if the window touches any part of the bar (fill time "
        "unknown, conservative); bar-open fills only if the open is inside the window.",
        f"- **Holiday** (Phase 4 ASSUMPTION, not measured): spread x{cfg.holiday.mult:g} on New "
        f"York dates {cfg.holiday.start} to {cfg.holiday.end} (MM-DD, inclusive), for thin "
        "year-end liquidity. Spread only; stacks with the session and news multipliers.",
        "- **Slippage:** "
        + ", ".join(f"{k} {v:g} pts" for k, v in cfg.slippage_pts.items())
        + f" per market fill, adverse, on top of the spread; x{cfg.stop_fill_mult:g} for "
        "stop-type fills (breakout stop entries, stop-loss exits). Gaps fill at the gap price.",
        f"- **Commission:** A${broker.commission_per_lot_round_turn_aud:.2f} round turn per lot "
        "on every symbol, converted to points with the symbol's AUD tick value from the specs "
        "(it moves with AUDUSD). **UNCONFIRMED for "
        + ", ".join(broker.commission_unconfirmed or ["-"])
        + "** (placeholder; MT5 specs have no commission field; awaiting Fusion support).",
        f"- **Assumption recalibration:** the Asia, news and holiday multipliers may be "
        "recalibrated "
        f"from `log-spreads` data at most {cfg.recalibration.allowed} time(s) "
        f"(used: {cfg.recalibration.used}), documented here, and only before any Phase 5 "
        "out-of-sample result exists. After that the cost model is frozen.",
        "- **Swap:** from the saved specs (`swap_long`/`swap_short` in points, `swap_mode` 1), "
        "triple swap on the specs' `swap_rollover3days` day (3 = Wednesday). Applied in Phase 3.",
        "- **Cost stress:** total costs (spread + commission + slippage) x1.5 / x2.0 "
        "(SUCCESS_CRITERIA amendment 2026-12-17).",
        "- **AUD conversion check:** AUD per point per lot from contract size x point, "
        "converted via USDJPY and AUDUSD, matched MT5's `trade_tick_value` to within 0.001% "
        "on all five symbols (2026-12-17).",
        "",
        "## Mean modelled spread by NY session, Mon-Fri (points), and all-in round turn",
        "",
        table.to_markdown(),
        "",
        "`pip_pts` = points per pip. `all_in_rt_overlap_pts` = overlap-session spread + "
        "round-turn commission + slippage on entry and exit.",
        "",
    ]
    (REPO_ROOT / "docs" / f"COSTS_{broker.name.upper()}.md").write_text("\n".join(doc),
                                                                         encoding="utf-8")
    print(table.to_string())
    return 0


def _cmd_build_research(args: argparse.Namespace) -> int:
    """Research bars: HistData H1 + flagged gap fills -> H1/H4/D1 + fill/seam report."""
    import json

    import pandas as pd

    from tradealgo.config import REPO_ROOT, load_broker
    from tradealgo.data.gap_fill import fill_missing_hours, seam_stats
    from tradealgo.data.resample import resample

    base = load_base()
    data = base.paths.resolve().data_dir
    tz, ch = base.sessions.d1_close_tz, base.sessions.d1_close_hour
    out_root = data / "parquet" / "research"
    summary, sections = [], []
    for name in load_instruments().traded:
        h1 = pd.read_parquet(data / "parquet" / "histdata" / "H1" / f"{name}.parquet")
        h1 = h1[~h1.index.duplicated(keep="first")].assign(filled=False)
        for w in base.research.gap_fill:
            broker = load_broker(w.source)
            spec = json.loads((data / "specs" / f"{broker.name}.json").read_text(
                encoding="utf-8"))[broker.broker_symbol(name)]
            point = spec["point"]
            br = pd.read_parquet(data / "parquet" / broker.name / w.timeframe /
                                 f"{name}.parquet")
            s, e = pd.Timestamp(w.start, tz="UTC"), pd.Timestamp(w.end, tz="UTC")
            before = int(((h1.index >= s) & (h1.index < e)).sum())
            thr = w.replace_partial_edges_below_m1
            raw, _, _ = fill_missing_hours(h1, br, s, e, offset_adjust=False)
            prev_fill, _, _ = fill_missing_hours(h1, br, s, e, offset_adjust=w.offset_adjust)
            h1, off, n_edges = fill_missing_hours(h1, br, s, e, offset_adjust=w.offset_adjust,
                                                  replace_partial_edges_below=thr)
            n_fill = int(h1.loc[s:e, "filled"].sum())
            st_raw, _ = seam_stats(raw, s, e, point, thr)
            st_prev, _ = seam_stats(prev_fill, s, e, point, thr)
            st, top = seam_stats(h1, s, e, point, thr)
            seam_rows = st.index.str.contains("fill") & st.index.str.contains("hd")
            prev_rows = st_prev.index.str.contains("fill") & st_prev.index.str.contains("hd")
            win = h1.loc[s:e]
            by_month = win.groupby(win.index.strftime("%Y-%m"))["filled"].agg(["size", "sum"])
            by_month.columns = ["h1_bars_after", "filled"]
            summary.append({"instrument": name, "window": f"{w.start} .. {w.end}",
                            "h1_before": before, "filled_total": n_fill,
                            "of_which_partial_edges": n_edges,
                            "h1_after": before + n_fill - n_edges,
                            "offset_pts": round(off / point, 2),
                            "seam_p95_before_edge_fix": st_prev.loc[prev_rows,
                                                                    "p95_abs_pts"].max(),
                            "seam_p95_pts": st.loc[seam_rows, "p95_abs_pts"].max(),
                            "seam_max_pts": st.loc[seam_rows, "max_abs_pts"].max(),
                            "hd_hd_p95_pts": st.loc["hd->hd", "p95_abs_pts"]})
            sections += [f"## {name} ({w.start} .. {w.end}, source {broker.name} {w.timeframe})",
                         "", f"Offset applied: {off / point:+.2f} points (median broker - "
                         "HistData close over complete shared hours). Partial edge hours "
                         f"(< {thr} M1 bars next to a missing hour) replaced: {n_edges}.", "",
                         "`hd(partial)` = HistData hour with fewer than "
                         f"{thr} M1 bars that was kept (not next to a missing hour).", "",
                         "### Gaps between consecutive hours, level-adjusted (points)", "",
                         st.to_markdown(), "",
                         "### Before the edge-hour fix (missing hours only)", "",
                         st_prev.to_markdown(), "",
                         "### Without the level adjustment (missing hours only)", "",
                         st_raw.to_markdown(), "",
                         "### Largest seams (adjusted)", "", top.to_markdown(index=False), "",
                         "### Filled bars per month", "", by_month.to_markdown(), ""]
        frames = {"H1": h1, "H4": resample(h1, "H4", tz, ch), "D1": resample(h1, "D1", tz, ch)}
        # regression check: outside fill windows, rebuilt D1 equals the HistData-M1 D1
        old_d1 = pd.read_parquet(data / "parquet" / "histdata" / "D1" / f"{name}.parquet")
        cols = ["open", "high", "low", "close", "n_m1"]
        new_d1 = frames["D1"][frames["D1"]["n_filled"] == 0]
        common = new_d1.index.intersection(old_d1.index)
        diff = (new_d1.loc[common, cols] - old_d1.loc[common, cols]).abs().to_numpy().max()
        summary[-1]["d1_check_max_diff"] = float(diff)
        for tf, df in frames.items():
            (out_root / tf).mkdir(parents=True, exist_ok=True)
            df.to_parquet(out_root / tf / f"{name}.parquet")
        logging.info("%s: research bars written (%d filled H1)", name, int(h1["filled"].sum()))
    table = pd.DataFrame(summary).set_index("instrument")
    doc = ["# Phase 2 — research data set (HistData + flagged gap fills)", "",
           "Generated by `tradealgo build-research`. HistData M1 -> H1 (two-segment clock, "
           "weekend bars excluded); whole missing hours in each `research.gap_fill` window "
           "filled from broker H1, flagged `filled=True`; H4/D1 rebuilt from the patched H1 "
           "(`n_filled` counts filled hours per bar). Output: `data/parquet/research/{H1,H4,D1}`."
           " Backtests read these only through `tradealgo.data.loader` (holdout guard).", "",
           "## Summary", "", table.to_markdown(), "",
           "`seam_p95_pts` / `seam_max_pts`: |open - previous close| where a filled bar meets a "
           "HistData bar (after the edge-hour fix; `seam_p95_before_edge_fix` = before it); "
           "compare with `hd_hd_p95_pts` (HistData to HistData in the same window). "
           "`h1_after` = bars in the window after filling."
           " `d1_check_max_diff`: largest OHLC difference between rebuilt and original D1 on days"
           " with no filled hours (should be 0).", "", *sections]
    (REPO_ROOT / "docs" / "RESEARCH_DATA.md").write_text("\n".join(doc), encoding="utf-8")
    print(table.to_string())
    return 0


def _cmd_log_spreads(args: argparse.Namespace) -> int:
    from logging.handlers import RotatingFileHandler

    from tradealgo.config import REPO_ROOT, load_broker
    from tradealgo.data import spread_logger
    from tradealgo.data.mt5_source import credentials_from_env, load_env_file

    log_dir = REPO_ROOT / "logs"
    log_dir.mkdir(exist_ok=True)
    tag = f"{args.broker}_{args.study}" if args.study else args.broker
    fh = RotatingFileHandler(log_dir / f"log_spreads_{tag}.log", maxBytes=5_000_000,
                             backupCount=5, encoding="utf-8")
    fh.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
    logging.getLogger().addHandler(fh)
    logging.info("log-spreads starting (pid %d)", os.getpid())
    lock = spread_logger.acquire_lock(log_dir / f"log_spreads_{tag}.lock")    # M1: one logger
    if lock is None:
        logging.error("another log-spreads %s is already running; exiting", tag)
        return 3

    broker, reader = _mt5_reader(args.broker)
    cfg = broker.spread_logger
    load_env_file(REPO_ROOT / ".env")
    creds = credentials_from_env(load_broker(args.broker).env_prefix)

    def reconnect() -> None:
        reader.shutdown()
        reader.connect(creds)

    out_dir = load_base().paths.resolve().data_dir / "spreads" / broker.name
    if args.study:   # Study 2+: the study's own universe, logged to its own folder
        from tradealgo.studies import load_study
        symbols = list(load_study(args.study).symbols.values())
        out_dir = out_dir / args.study
        for s in symbols:      # quotes are empty for symbols not in Market Watch
            reader.mt5.symbol_select(s, True)
    else:
        symbols = [broker.broker_symbol(n) for n in load_instruments().all()]
    logging.info("logging %d symbols to %s", len(symbols), out_dir)
    dog = spread_logger.Watchdog(cfg.stall_timeout_s).start()
    try:
        spread_logger.run(reader, symbols, out_dir,
                          cfg.interval_s, reconnect=reconnect,
                          reconnect_after=cfg.reconnect_after_failures,
                          heartbeat_s=cfg.heartbeat_s, watchdog=dog,
                          heartbeat_file=log_dir / f"heartbeat_{tag}.json")
    except KeyboardInterrupt:
        logging.info("stopped by user (Ctrl+C)")
        return 0
    except Exception:
        logging.exception("log-spreads crashed; exiting non-zero for restart")
        return 2
    finally:
        dog.stop()
        reader.shutdown()
    return 0


def _cmd_log_spreads_supervisor(args: argparse.Namespace) -> int:
    from tradealgo.data import logger_supervisor
    return logger_supervisor.main(args.broker, args.study)


def _cmd_s2_unblind(args: argparse.Namespace) -> int:
    from tradealgo.s2 import unblind
    try:
        return unblind.main()
    except unblind.UnblindRefusedError as e:
        print(e)
        return 2


def _cmd_spread_status(args: argparse.Namespace) -> int:
    from tradealgo.data import spread_status
    print(spread_status.report(args.broker, args.study, args.since))
    if args.study == "s2":
        from tradealgo.data import spread_window, swap_log
        print(spread_window.report(args.broker, args.study))
        print(swap_log.report(args.broker, args.study))
    return 0


def _cmd_log_swaps(args: argparse.Namespace) -> int:
    from tradealgo.data import swap_log
    return swap_log.main(args.broker, args.study)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="tradealgo")
    sub = parser.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("fetch-histdata", help="download HistData M1 and build Parquet")
    p.add_argument("symbols", nargs="*", help="instrument names from instruments.yaml")
    p.add_argument("--year", type=int, help="download a single full year only (probe)")
    p.add_argument("--no-build", action="store_true", help="download only, skip Parquet build")
    p.set_defaults(func=_cmd_fetch_histdata)
    bh = sub.add_parser("build-histdata", help="rebuild M1 Parquet from cached zips (offline)")
    bh.add_argument("symbols", nargs="*")
    bh.set_defaults(func=_cmd_build_histdata)
    v = sub.add_parser("validate-data", help="validate M1 data, resample, write report")
    v.add_argument("symbols", nargs="*", help="instrument names (default: all)")
    v.set_defaults(func=_cmd_validate_data)
    sm = sub.add_parser("spread-model", help="hour-of-week spread profile + report (offline)")
    sm.add_argument("symbols", nargs="*")
    sm.add_argument("--broker", default="fusion", choices=["fusion", "pepperstone"])
    sm.set_defaults(func=_cmd_spread_model)
    br = sub.add_parser("build-research", help="research H1/H4/D1 with flagged gap fills")
    br.set_defaults(func=_cmd_build_research)
    cm = sub.add_parser("cost-model", help="modelled spread table + COSTS report (offline)")
    cm.add_argument("--broker", default="fusion", choices=["fusion", "pepperstone"])
    cm.set_defaults(func=_cmd_cost_model)
    va = sub.add_parser("validate", help="Phase 5 walk-forward validation (refused while "
                        "blind; --smoke = blind mechanics check)")
    va.add_argument("--smoke", action="store_true")
    va.add_argument("--broker", default="fusion", choices=["fusion"])
    va.add_argument("--workers", type=int, default=None)
    va.set_defaults(func=_cmd_validate)
    bt = sub.add_parser("backtest", help="run a backtest from stored data (blind by default)")
    bt.add_argument("--strategy", default="trend_breakout")
    bt.add_argument("--broker", default="fusion", choices=["fusion", "pepperstone"])
    bt.add_argument("--mode", default="research", choices=["research", "realistic"])
    bt.add_argument("--tf", choices=["H1", "H4"], help="override the entry timeframe")
    bt.add_argument("--set", action="append", metavar="PARAM=VALUE", help="override a param")
    bt.add_argument("--instruments", nargs="*")
    bt.add_argument("--start", help="first entry bar (UTC date)")
    bt.add_argument("--end", help="last bar close (UTC date, exclusive of later bars)")
    bt.add_argument("--cost-stress", type=float, default=1.0,
                    help="multiplier on spread+slippage+commission")
    bt.add_argument("--swap-stress", type=float, default=0.0, help="e.g. 0.5 or -0.5")
    bt.add_argument("--sample", default="ENGINE_CHECK")
    bt.add_argument("--unblind", action="store_true",
                    help="show performance (refused before Phase 5 and for ENGINE_CHECK)")
    bt.add_argument("--news-filter", action="store_true",
                    help="Phase 5 add-on variant: no new entries +-30 min around core news")
    bt.add_argument("--no-news-costs", action="store_true", help="diagnostic: drop news widening")
    bt.add_argument("--no-holiday-costs", action="store_true",
                    help="diagnostic: drop holiday spread widening")
    bt.add_argument("--notes")
    bt.set_defaults(func=_cmd_backtest)
    nb = sub.add_parser("news-build", help="build the historical news calendar (offline)")
    nb.set_defaults(func=_cmd_news_build)
    nl = sub.add_parser("news-live", help="live ForexFactory week: windows + alerts (read-only)")
    nl.set_defaults(func=_cmd_news_live)
    nr = sub.add_parser("news-report", help="blind Phase 4 report (blocked signals, costs)")
    nr.add_argument("runs", nargs="*", help="run ids under reports/")
    nr.set_defaults(func=_cmd_news_report)
    sw = sub.add_parser("swap-model", help="historical swap from overnight rates + validation")
    sw.add_argument("--broker", default="fusion", choices=["fusion", "pepperstone"])
    sw.add_argument("--offline", action="store_true", help="reuse downloaded rate files")
    sw.set_defaults(func=_cmd_swap_model)
    al = sub.add_parser("align-check", help="HistData vs broker timing/price alignment report")
    al.add_argument("symbols", nargs="*")
    al.add_argument("--broker", default="fusion", choices=["fusion", "pepperstone"])
    al.set_defaults(func=_cmd_align_check)
    ls = sub.add_parser("log-spreads-supervisor",
                        help="keep MT5 and exactly one spread logger running (M1)")
    ls.add_argument("--broker", default="fusion", choices=["fusion", "pepperstone"])
    ls.add_argument("--study", default="s2")
    ls.set_defaults(func=_cmd_log_spreads_supervisor)
    sw = sub.add_parser("log-swaps", help="read-only: record today's MT5 swaps once (P1)")
    sw.add_argument("--broker", default="fusion", choices=["fusion"])
    sw.add_argument("--study", default="s2")
    sw.set_defaults(func=_cmd_log_swaps)
    ub = sub.add_parser("s2-unblind", help="Study 2 verdict (Addendum M4): refuses unless "
                        "every precondition holds and the user types the phrase")
    ub.set_defaults(func=_cmd_s2_unblind)
    st = sub.add_parser("spread-status", help="read-only: last entry, symbols, gaps (M1)")
    st.add_argument("--broker", default="fusion", choices=["fusion", "pepperstone"])
    st.add_argument("--study", default="s2")
    st.add_argument("--since", default="2027-01-04", help="UTC date; gaps counted from here")
    st.set_defaults(func=_cmd_spread_status)
    for cmd, fn, hlp in (
        ("mt5-symbols", _cmd_mt5_symbols, "list broker symbols (read-only)"),
        ("mt5-specs", _cmd_mt5_specs, "save symbol specs to data/specs/<broker>.json"),
        ("mt5-fetch", _cmd_mt5_fetch, "fetch all available M1 bars incl. spread column"),
        ("log-spreads", _cmd_log_spreads, "log live bid/ask spreads until Ctrl+C"),
        ("mt5-spreads", _cmd_mt5_spreads, "fetch tick history -> per-minute spreads"),
    ):
        s = sub.add_parser(cmd, help=hlp)
        s.add_argument("--broker", default="fusion", choices=["fusion", "pepperstone"])
        if cmd in ("log-spreads", "mt5-specs"):
            s.add_argument("--study", help="use a study's universe (config/studies/<id>), e.g. s2")
        if cmd == "mt5-symbols":
            s.add_argument("--filter", help="substring filter, e.g. XTI or OIL")
        if cmd == "mt5-spreads":
            s.add_argument("symbols", nargs="*")
        if cmd == "mt5-fetch":
            s.add_argument("symbols", nargs="*")
            s.add_argument("--timeframe", default="M1", choices=["M1", "H1", "H4", "D1"],
                           help="bar timeframe (Fusion keeps ~3 months of M1, H1 from 2015)")
        s.set_defaults(func=fn)
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
