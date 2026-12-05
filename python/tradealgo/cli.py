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
            zips = client.download_all(hd_sym, base.history.start.year)
        if args.no_build:
            continue
        df = build_symbol_frame(zips, base.histdata.source_utc_offset_hours)
        out = paths.data_dir / "parquet" / "histdata" / "M1" / f"{name}.parquet"
        out.parent.mkdir(parents=True, exist_ok=True)
        df.to_parquet(out)
        logging.info("%s: %d M1 bars %s .. %s -> %s", name, len(df), df.index[0],
                     df.index[-1], out)
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="tradealgo")
    sub = parser.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("fetch-histdata", help="download HistData M1 and build Parquet")
    p.add_argument("symbols", nargs="*", help="instrument names from instruments.yaml")
    p.add_argument("--year", type=int, help="download a single full year only (probe)")
    p.add_argument("--no-build", action="store_true", help="download only, skip Parquet build")
    p.set_defaults(func=_cmd_fetch_histdata)
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
