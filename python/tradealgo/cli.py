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
    df = build_symbol_frame(zips, base.histdata.source_tz)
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
    out_dir = load_base().paths.resolve().data_dir / "parquet" / broker.name / "M1"
    out_dir.mkdir(parents=True, exist_ok=True)
    try:
        for name in args.symbols or list(instruments):
            df = reader.m1_bars(broker.broker_symbol(name), datetime(2000, 1, 1),
                                datetime.now())
            df.to_parquet(out_dir / f"{name}.parquet")
            rng = f"{df.index[0]} .. {df.index[-1]}" if len(df) else "no data"
            logging.info("%s: %d M1 bars %s", name, len(df), rng)
    finally:
        reader.shutdown()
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
    for cmd, fn, hlp in (
        ("mt5-symbols", _cmd_mt5_symbols, "list broker symbols (read-only)"),
        ("mt5-specs", _cmd_mt5_specs, "save symbol specs to data/specs/<broker>.json"),
        ("mt5-fetch", _cmd_mt5_fetch, "fetch all available M1 bars incl. spread column"),
        ("log-spreads", _cmd_log_spreads, "log live bid/ask spreads until Ctrl+C"),
    ):
        s = sub.add_parser(cmd, help=hlp)
        s.add_argument("--broker", default="fusion", choices=["fusion", "pepperstone"])
        if cmd == "mt5-symbols":
            s.add_argument("--filter", help="substring filter, e.g. XTI or OIL")
        if cmd == "mt5-fetch":
            s.add_argument("symbols", nargs="*")
        s.set_defaults(func=fn)
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
