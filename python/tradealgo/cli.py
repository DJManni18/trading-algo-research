"""Command-line entry point: ``tradealgo <command>``."""

from __future__ import annotations

import argparse
import logging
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
    instruments = load_instruments().all()
    try:
        specs = reader.symbol_specs([broker.broker_symbol(n) for n in instruments])
    finally:
        reader.shutdown()
    out = load_base().paths.resolve().data_dir / "specs" / f"{broker.name}.json"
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


def _cmd_log_spreads(args: argparse.Namespace) -> int:
    from tradealgo.data import spread_logger

    broker, reader = _mt5_reader(args.broker)
    instruments = load_instruments().all()
    out_dir = load_base().paths.resolve().data_dir / "spreads" / broker.name
    try:
        spread_logger.run(reader, [broker.broker_symbol(n) for n in instruments], out_dir,
                          broker.spread_logger.interval_s)
    except KeyboardInterrupt:
        logging.info("stopped")
    finally:
        reader.shutdown()
    return 0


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
    al = sub.add_parser("align-check", help="HistData vs broker timing/price alignment report")
    al.add_argument("symbols", nargs="*")
    al.add_argument("--broker", default="fusion", choices=["fusion", "pepperstone"])
    al.set_defaults(func=_cmd_align_check)
    for cmd, fn, hlp in (
        ("mt5-symbols", _cmd_mt5_symbols, "list broker symbols (read-only)"),
        ("mt5-specs", _cmd_mt5_specs, "save symbol specs to data/specs/<broker>.json"),
        ("mt5-fetch", _cmd_mt5_fetch, "fetch all available M1 bars incl. spread column"),
        ("log-spreads", _cmd_log_spreads, "log live bid/ask spreads until Ctrl+C"),
        ("mt5-spreads", _cmd_mt5_spreads, "fetch tick history -> per-minute spreads"),
    ):
        s = sub.add_parser(cmd, help=hlp)
        s.add_argument("--broker", default="fusion", choices=["fusion", "pepperstone"])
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
