"""Addendum N3: finite-and-sensible check of the REAL Study 2 cost config (outside the hash).

Must pass before the user is asked to flip ``blind``. It runs on top of the frozen loader:
1. every number in the raw YAML is finite (independent of the loader's own scan);
2. the frozen loader (``load_costs``) accepts the file;
3. every loaded value lies in the ranges below.

RANGES were approved by the user in Addendum O2 (N3 proposal with the O2 exceptions:
slippage exactly 1 spread; XTIUSD/XNGUSD swaps -100 % .. +100 %; XNGUSD/XAGUSD spreads
to 2 %).
A value outside a range goes to the user for review and is never adjusted to fit. Rate-difference
benchmarks (``*_DIFF``, quote - base) must lie in -7 % .. +1 % (P4), so a file with the sign
flipped fails.
They are wide on purpose: they catch unit and typing errors (a % typed as a fraction,
points typed as a price, a sign flip, a missing decimal point), not ordinary broker terms.
Spread and dividend checks use a reference price per market: the last real close on or before
2024-12-31 (pre-holdout). Swaps in points are converted ONLY with the quote read together with
the swap (P2): the mid of the latest entry in the daily swap log. Without one they fail.

Usage (from python/): ../.venv/Scripts/python ../studies/s2_daily/verify/cost_sanity.py
"""

from __future__ import annotations

import math
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any

import yaml

from tradealgo.s2.cost_config import load_costs
from tradealgo.s2.costs import Costs

# ---- ranges (Addendum N3, approved with the O2 exceptions) ---------------------------------
SLIPPAGE_SPREADS = 1.0                            # O2: exactly the frozen value (B2)
RANGES: dict[str, tuple[float, float]] = {
    "spread_frac_of_price": (0.0, 0.005),         # p90 spread x point / price, > 0
    "commission_per_lot_rt_aud": (0.0, 50.0),     # A$ per lot, round turn equivalent
    "commission_pct_rt": (0.0, 0.001),            # fraction of notional, round turn
    "swap_annual": (-0.25, 0.10),                 # annual_pct values, or points as annual rate
    "markup_annual": (0.0, 0.10),                 # all markups, as annual fractions
    "benchmark_fixing": (-0.01, 0.10),            # annual fractions (-1 % .. 10 %)
    "dividend_yield": (0.0, 0.08),
    "dividend_amount_frac": (0.0, 0.03),          # one ex-date amount / price, > 0
    "dividend_share": (0.0, 1.5),
    "diff_benchmark_fixing": (-0.07, 0.01),       # *_DIFF, quote - base (P4)
}
INDICES, INDEX_BASIS = ("US500", "EUSTX50", "HK50", "JPN225"), 360          # R4
OVERRIDES: dict[tuple[str, str], tuple[float, float]] = {    # O2, per market
    ("XTIUSD", "swap_annual"): (-1.0, 1.0),
    ("XNGUSD", "swap_annual"): (-1.0, 1.0),
    ("XNGUSD", "spread_frac_of_price"): (0.0, 0.02),
    ("XAGUSD", "spread_frac_of_price"): (0.0, 0.02),
}


def nonfinite(node: Any, path: str = "") -> list[str]:
    """Every int/float anywhere in the raw YAML must be finite (bools and dates skipped)."""
    out: list[str] = []
    if isinstance(node, dict):
        for k, v in node.items():
            out += nonfinite(v, f"{path}.{k}" if path else str(k))
    elif isinstance(node, list):
        for i, v in enumerate(node):
            out += nonfinite(v, f"{path}[{i}]")
    elif isinstance(node, float) and not math.isfinite(node):
        out.append(f"{path}: non-finite {node}")
    return out


def _in(name: str, v: float, what: str, out: list[str], open_low: bool = False,
        market: str = "") -> None:
    lo, hi = OVERRIDES.get((market, name), RANGES[name])
    bad = not math.isfinite(v) or v > hi or (v <= lo if open_low else v < lo)
    if bad:
        side = "(" if open_low else "["
        out.append(f"{what} = {v:.6g} outside {side}{lo}, {hi}] ({name})")


def ranges(c: Costs, ref_price: dict[str, float], point: dict[str, float],
           swap_price: dict[str, float] | None = None) -> list[str]:
    """Range problems in a loaded cost model (empty = pass). ``swap_price``: the quote read with
    the swap, per market (P2), needed for any market whose swap is in points."""
    out: list[str] = []
    if c.slippage_spreads != SLIPPAGE_SPREADS:
        out.append(f"slippage_spreads = {c.slippage_spreads} (must be exactly "
                   f"{SLIPPAGE_SPREADS}, the frozen value; O2)")
    for m in c.spread_points:
        px, pt = ref_price[m], point[m]
        _in("spread_frac_of_price", c.spread_points[m] * pt / px, f"{m} spread", out, True,
            m)
        cm = c.commission.get(m)
        if cm is not None:
            rt = cm.value * (2.0 if cm.per == "side" else 1.0)
            name = "commission_per_lot_rt_aud" if cm.kind == "per_lot" else "commission_pct_rt"
            _in(name, rt, f"{m} commission ({cm.kind}, round turn)", out)
        f = c.financing.get(m)
        if f is not None:
            if m in INDICES and f.basis != INDEX_BASIS:
                out.append(f"{m} financing basis {f.basis}: indices use {INDEX_BASIS} days (R4)")
            if f.kind in ("annual_pct", "points"):
                sp = (swap_price or {}).get(m)
                if f.kind == "annual_pct":
                    conv = 1.0
                elif sp:
                    conv = pt * 365.0 / sp
                else:                                 # inf fails every range below
                    out.append(f"{m} swap in points: no quote read with the swap (P2)")
                    conv = math.inf
                for side, t in (("long", f.long), ("short", f.short)):
                    for d, v in t:
                        _in("swap_annual", v * conv, f"{m} {side} swap from {d}", out,
                            market=m)
                for side, v in (("long", f.markup_long), ("short", f.markup_short)):
                    _in("markup_annual", v * conv, f"{m} markup {side}", out)
            else:
                for side, t in (("long", f.m_long), ("short", f.m_short)):
                    for d, v in t:
                        _in("markup_annual", v, f"{m} markup {side} from {d}", out)
        dv = c.dividends.get(m)
        if dv is not None and dv.kind != "none":
            _in("dividend_share", dv.share_long, f"{m} dividend share_long", out)
            _in("dividend_share", dv.share_short, f"{m} dividend share_short", out)
            for d, a in dv.events:
                _in("dividend_amount_frac", a / px, f"{m} dividend {d}", out, True)
            for d, y in dv.yield_table:
                _in("dividend_yield", y, f"{m} dividend yield from {d}", out)
    for ccy, t in c.benchmarks.items():
        lo, hi = RANGES["diff_benchmark_fixing" if ccy.endswith("_DIFF")
                        else "benchmark_fixing"]
        bad = [(d, v) for d, v in t if not (lo <= v <= hi)]
        if bad:
            out.append(f"benchmark {ccy}: {len(bad)} fixing(s) outside [{lo}, {hi}], first "
                       f"{bad[0][0]} = {bad[0][1]:.6g}")
    return out


def check(path: Path, markets: list[str], *, points: dict[str, float],
          ref_price: dict[str, float], spreads_p90: dict[str, float] | None = None,
          root: Path | None = None, swap_price: dict[str, float] | None = None,
          spread_rule: Callable[..., list[str]] | None = None) -> list[str]:
    """All problems (empty list = PASS). ``spread_rule``: the Q3 rule (``spread_floors``)."""
    if not path.exists():
        return [f"{path}: no cost config yet"]
    probs = nonfinite(yaml.safe_load(path.read_text("utf-8")))
    try:
        c = load_costs(path, markets, points=points, spreads_p90=spreads_p90, root=root)
    except Exception as e:
        return [*probs, f"frozen loader refused: {e}"]
    if spread_rule is not None:
        probs += spread_rule(c.spread_points, spreads_p90)
    return probs + ranges(c, ref_price, points, swap_price)


def main() -> int:
    from tradealgo.config import REPO_ROOT, load_base
    from tradealgo.data.swap_log import log_path, read_rows
    from tradealgo.s2.load import market_bars
    from tradealgo.s2.specs import load_markets, load_strategy
    from tradealgo.s2.spreads import logger_p90
    from tradealgo.studies import load_study

    cfg = load_study("s2")
    markets, _, _ = load_markets(cfg.symbols)
    pts = {m: s.point for m, s in markets.items()}
    bars = market_bars(cfg, load_strategy(), markets)
    ref = {m: float(md.bars["close"].iloc[-1]) for m, md in bars.items()}   # real, <= 2024
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from spread_floors import problems
    name = {s: m for m, s in cfg.symbols.items()}
    quote = {name[r["symbol"]]: (float(r["bid"]) + float(r["ask"])) / 2.0     # latest entry
             for r in read_rows(log_path("fusion", "s2")) if r["symbol"] in name}
    spread_dir = load_base().paths.resolve().data_dir / "spreads" / "fusion" / "s2"
    try:
        p90 = logger_p90(spread_dir, dict(cfg.symbols), pts,
                         {m: s.open_hour_ny for m, s in markets.items()})
    except Exception as e:
        p90 = None
        print(f"logger p90 not available yet: {e}")
    probs = check(REPO_ROOT / "config" / "studies" / "s2" / "costs.yaml", list(markets),
                  points=pts, ref_price=ref, spreads_p90=p90, root=REPO_ROOT, swap_price=quote,
                  spread_rule=problems)
    print("PASS" if not probs else "FAIL:\n- " + "\n- ".join(probs))
    return 0 if not probs else 1


if __name__ == "__main__":
    sys.exit(main())
