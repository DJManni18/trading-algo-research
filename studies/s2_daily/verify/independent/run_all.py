"""Run the independent build on every dataset: python run_all.py [dataset_root]."""
from __future__ import annotations

import argparse
import sys
import traceback
from pathlib import Path

from core import process

REPO = Path(__file__).resolve().parents[4]


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("root", nargs="?", type=Path,
                    default=REPO / "data" / "s2_verify" / "datasets")
    ap.add_argument("--out", type=Path, default=REPO / "data" / "s2_verify" / "independent_out")
    ap.add_argument("--series", choices=["file", "file_plus_offset"], default="file",
                    help="diagnostic for QUESTIONS.md Q1; 'file' is what INTERFACE.md says")
    args = ap.parse_args()
    if args.series != "file" and args.out == ap.get_default("out"):
        ap.error("give --out for a diagnostic run, so the official outputs are not overwritten")
    failed = []
    dirs = sorted(d for d in args.root.iterdir() if (d / "params.json").exists())
    for d in dirs:
        try:
            print(d.name, process(d, args.out / d.name, args.series))
        except Exception:  # noqa: BLE001 - report every dataset, then fail
            failed.append(d.name)
            traceback.print_exc()
    print(f"processed {len(dirs) - len(failed)} of {len(dirs)}; failed: {failed or 'none'}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
