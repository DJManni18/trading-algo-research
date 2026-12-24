"""Addendum O1: the loaded benchmark files agree with their side files and sources.

Usage (from the repo root): .venv/Scripts/python studies/s2_daily/benchmarks/check_joins.py
[bench_dir]. Reads only derived CSVs (not downloads). Exit 0 = PASS.

Checks: EUR.csv = EONIA - 0.085 before 2019-10-01 and ESTR from then, row for row with
EUR_join.csv; JPY_joined.csv = JPY.csv plus exactly the filled rows of JPY_filled.csv, all inside
the documented Golden Week gap at the last published rate; each *_DIFF.csv row = quote - base
on a 365-day basis (P5: USD x 365/360, recorded in the parts file), each part the latest source
fixing on or before the date; and the frozen loader (load_benchmark) accepts every loaded file.
"""

from __future__ import annotations

import bisect
import csv
import sys
from datetime import date
from pathlib import Path

SWITCH, SPREAD = date(2019, 10, 1), 0.085
GAP = (date(2019, 4, 26), date(2019, 5, 7))
TOL = 1e-9
DIFFS = {"USDJPY_DIFF": ("USD.csv", "JPY_joined.csv", 360),     # base file, quote file, base basis
         "AUDJPY_DIFF": ("AUD.csv", "JPY_joined.csv", 365)}
LOADED = ["USD.csv", "EUR.csv", "HKD.csv", "JPY_joined.csv", "AUD.csv", "USDJPY_DIFF.csv",
          "AUDJPY_DIFF.csv"]


def rows(p: Path) -> list[dict[str, str]]:
    with p.open(newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def series(p: Path) -> dict[date, float]:
    return {date.fromisoformat(r["date"]): float(r["rate_pct"]) for r in rows(p)}


def check(b: Path) -> list[str]:
    bad: list[str] = []
    # EUR
    eon, est, eur = series(b / "EUR_eonia.csv"), series(b / "EUR_estr.csv"), series(b / "EUR.csv")
    side = rows(b / "EUR_join.csv")
    if [date.fromisoformat(r["date"]) for r in side] != list(eur):
        bad.append("EUR: EUR.csv and EUR_join.csv list different dates")
    for r in side:
        d, v, s = date.fromisoformat(r["date"]), float(r["rate_pct"]), r["source"]
        want = (eon.get(d, float("nan")) - SPREAD) if s == "EONIA - 0.085" else est.get(d)
        if (s == "EONIA - 0.085") != (d < SWITCH) or want is None or abs(v - want) > 5e-5 \
                or abs(eur[d] - v) > TOL:
            bad.append(f"EUR {d}: {v} ({s}) disagrees")
            break
    if set(eur) != {d for d in eon if d < SWITCH} | {d for d in est if d >= SWITCH}:
        bad.append("EUR: rows missing or extra against EONIA/ESTR")
    # JPY
    jpy, joined = series(b / "JPY.csv"), series(b / "JPY_joined.csv")
    filled = rows(b / "JPY_filled.csv")
    fd = {date.fromisoformat(r["date"]): float(r["rate_pct"]) for r in filled}
    if set(joined) != set(jpy) | set(fd) or set(jpy) & set(fd):
        bad.append("JPY: joined file is not the original plus exactly the filled rows")
    if any(joined[d] != v for d, v in jpy.items()):
        bad.append("JPY: an original fixing changed")
    for r in filled:
        d, src = date.fromisoformat(r["date"]), date.fromisoformat(r["filled_from"])
        if not (GAP[0] < d < GAP[1]) or d.weekday() >= 5 or src != GAP[0] \
                or abs(fd[d] - jpy[src]) > TOL or abs(joined[d] - fd[d]) > TOL or not r["reason"]:
            bad.append(f"JPY filled {d}: not a weekday in the gap at the last published rate")
    inside = [d for d in jpy if GAP[0] < d < GAP[1]]
    if inside:
        bad.append(f"JPY: original fixings inside the gap {inside}")
    # differences
    for name, (bf, qf, basis) in DIFFS.items():
        base, quote = series(b / bf), series(b / qf)
        bk, qk = sorted(base), sorted(quote)
        loaded = series(b / f"{name}.csv")
        for r in rows(b / f"{name}_parts.csv"):
            d = date.fromisoformat(r["date"])
            bd, qd = date.fromisoformat(r["base_date"]), date.fromisoformat(r["quote_date"])
            lb = bk[bisect.bisect_right(bk, d) - 1]
            lq = qk[bisect.bisect_right(qk, d) - 1]
            b365 = base[lb] * 365.0 / basis
            want = quote[lq] - b365
            if bd != lb or qd != lq or int(r["base_basis"]) != basis \
                    or int(r["quote_basis"]) != 365 or abs(float(r["base_pct"]) - base[lb]) > TOL \
                    or abs(float(r["base_pct_365"]) - b365) > 1e-6 \
                    or abs(float(r["rate_pct"]) - want) > 1e-6 \
                    or abs(loaded[d] - float(r["rate_pct"])) > TOL:
                bad.append(f"{name} {d}: disagrees with its sources")
                break
    # the frozen loader accepts every loaded file
    from tradealgo.s2.cost_config import load_benchmark
    for f in LOADED:
        try:
            load_benchmark(b / f, f)
        except Exception as e:
            bad.append(f"{f}: frozen loader refuses: {e}")
    return bad


def main() -> int:
    b = Path(sys.argv[1]) if len(sys.argv) > 1 else \
        Path(__file__).resolve().parents[3] / "data" / "benchmarks"
    bad = check(b)
    print("PASS" if not bad else "FAIL:\n- " + "\n- ".join(bad))
    return 0 if not bad else 1


if __name__ == "__main__":
    sys.exit(main())
