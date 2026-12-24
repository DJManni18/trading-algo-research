"""Addendum J3(c): compare the engine's outputs with the independent build's, dataset by dataset.
Money to the cent (0.005 AUD), statistics to 6 decimal places, pass/fail exactly.

Usage (from python/): ../.venv/Scripts/python ../studies/s2_daily/verify/compare.py [ind_dir]
Exit code 0 = every dataset matches.
"""

from __future__ import annotations

import json
import math
import sys
from pathlib import Path

import pandas as pd
from tradealgo.config import load_base

ROOT = load_base().paths.resolve().data_dir / "s2_verify"
MONEY = ["entry_px", "exit_px", "risk_aud", "gross_aud", "financing_aud", "dividend_aud",
         "commission_aud", "net_aud"]
EXACT = ["market", "direction", "signal_idx", "entry_idx", "exit_idx", "nights", "exit_reason"]
CENT, STAT = 0.005, 5e-7


def close(a, b, tol) -> bool:
    if a is None or b is None:
        return a is None and b is None
    a, b = float(a), float(b)
    if math.isnan(a) or math.isnan(b):
        return math.isnan(a) and math.isnan(b)
    if math.isinf(a) or math.isinf(b):
        return a == b
    return abs(a - b) <= tol


def cmp_trades(e: pd.DataFrame, i: pd.DataFrame, tag: str) -> list[str]:
    out = []
    if len(e) != len(i):
        return [f"{tag}: {len(e)} vs {len(i)} rows"]
    for c in EXACT:
        bad = (e[c].astype(str).to_numpy() != i[c].astype(str).to_numpy()).nonzero()[0]
        out += [f"{tag} row {k} {c}: {e[c].iloc[k]} vs {i[c].iloc[k]}" for k in bad[:3]]
    for c in MONEY:
        tol = 5e-7 if c.endswith("_px") else CENT
        bad = [k for k in range(len(e)) if not close(e[c].iloc[k], i[c].iloc[k], tol)]
        out += [f"{tag} row {k} {c}: {e[c].iloc[k]:.6f} vs {i[c].iloc[k]:.6f}" for k in bad[:3]]
    for c, tol in (("lots", 5e-9), ("r", STAT)):
        bad = [k for k in range(len(e)) if not close(e[c].iloc[k], i[c].iloc[k], tol)]
        out += [f"{tag} row {k} {c}: {e[c].iloc[k]:.9f} vs {i[c].iloc[k]:.9f}" for k in bad[:3]]
    return out


def cmp_series(e: pd.DataFrame, i: pd.DataFrame, key: str, tag: str) -> list[str]:
    if key == "close_utc":
        e = e.assign(close_utc=pd.to_datetime(e[key], utc=True))
        i = i.assign(close_utc=pd.to_datetime(i[key], utc=True))
    m = e.merge(i, on=key, how="outer", suffixes=("_e", "_i"), indicator=True)
    out = [f"{tag}: {key} {r[key]} only in {'engine' if r['_merge'] == 'left_only' else 'ind'}"
           for _, r in m[m["_merge"] != "both"].head(3).iterrows()]
    if (m["_merge"] != "both").any():
        out.append(f"{tag}: {int((m['_merge'] != 'both').sum())} unmatched {key}s")
    b = m[m["_merge"] == "both"]
    bad = b[(b["equity_aud_e"] - b["equity_aud_i"]).abs() > CENT]
    out += [f"{tag} {r[key]}: {r['equity_aud_e']:.4f} vs {r['equity_aud_i']:.4f}"
            for _, r in bad.head(3).iterrows()]
    if len(bad) > 3:
        out.append(f"{tag}: {len(bad)} rows differ")
    return out


def cmp_json(e, i, path="") -> list[str]:
    if isinstance(e, dict):
        if not isinstance(i, dict):
            return [f"{path}: {type(e).__name__} vs {type(i).__name__}"]
        out = []
        for k in e:
            if k not in i:
                out.append(f"{path}.{k}: missing in ind")
            else:
                out += cmp_json(e[k], i[k], f"{path}.{k}")
        return out
    if isinstance(e, list):
        if not isinstance(i, list) or len(e) != len(i):
            return [f"{path}: list length {len(e)} vs {len(i) if isinstance(i, list) else i}"]
        out = []
        for k, (a, b) in enumerate(zip(e, i, strict=True)):
            out += cmp_json(a, b, f"{path}[{k}]")
        return out[:5]
    if isinstance(e, bool) or e is None or isinstance(i, bool):
        return [] if e == i else [f"{path}: {e} vs {i}"]
    if isinstance(e, (int, float)):
        return [] if close(e, i, STAT) else [f"{path}: {e} vs {i}"]
    return [] if e == i else [f"{path}: {e} vs {i}"]


def one(name: str, ind: Path, engine: Path | None = None) -> list[str]:
    e, i = (engine or ROOT / "engine_out") / name, ind / name
    if not i.exists():
        return [f"{name}: no independent output"]
    out = []
    out += cmp_trades(pd.read_csv(e / "trades_out.csv"), pd.read_csv(i / "trades_out.csv"),
                      "trades")
    out += cmp_trades(pd.read_csv(e / "stressed_trades_out.csv"),
                      pd.read_csv(i / "stressed_trades_out.csv"), "stressed")
    out += cmp_series(pd.read_csv(e / "equity.csv"), pd.read_csv(i / "equity.csv"),
                      "close_utc", "equity")
    out += cmp_series(pd.read_csv(e / "daily_equity.csv"), pd.read_csv(i / "daily_equity.csv"),
                      "day", "daily")
    for f in ("criteria.json", "random_rules.json"):
        out += [f"{f}{x}" for x in cmp_json(json.loads((e / f).read_text()),
                                             json.loads((i / f).read_text()))]
    return out


if __name__ == "__main__":
    ind = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "independent_out"
    names = sorted(p.name for p in (ROOT / "datasets").iterdir())
    n_bad = 0
    for n in names:
        diffs = one(n, ind)
        n_bad += bool(diffs)
        print(f"{n}: {'MATCH' if not diffs else f'{len(diffs)} differences'}")
        for d in diffs[:12]:
            print("   ", d)
    print(f"{len(names) - n_bad} of {len(names)} datasets match")
    sys.exit(1 if n_bad else 0)
