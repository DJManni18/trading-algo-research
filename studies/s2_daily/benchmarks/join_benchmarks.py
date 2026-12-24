"""Addendum O1/O4: joined and derived benchmark files (date, rate_pct) plus side files.

Run isolated (reads downloaded data):
    .venv/Scripts/python -I studies/s2_daily/benchmarks/join_benchmarks.py <raw_dir> <bench_dir>

Inputs: <bench_dir>/{USD,EUR_eonia,EUR_estr,JPY}.csv (from build_benchmarks.py) and
<raw_dir>/AUD/f1-data.csv (RBA table F1, "Interbank Overnight Cash Rate", FIRMMCRID).
Writes, in <bench_dir>:
- EUR.csv + EUR_join.csv: EONIA - 0.085 before 2019-10-01, ESTR from 2019-10-01 (O1/N1).
- JPY_joined.csv + JPY_filled.csv: TONA with the 2019 Golden Week weekdays filled at the last
  published rate (O1/N2; this one gap only).
- AUD.csv: the RBA interbank overnight cash rate, 2010-01-01..2024-12-31.
- USDJPY_DIFF.csv, AUDJPY_DIFF.csv + *_DIFF_parts.csv: rate difference quote - base
  (JPY - USD, JPY - AUD) on a 365-day basis (P5: USD fixings, quoted on 360 days, are multiplied
  by 365/360 first; the parts file shows the published rate, its basis and the converted rate),
  on each date either currency publishes, each side the latest fixing on or before that date
  (M3 rule); 6 decimals, because converted rates need more than the published 4. With the
  frozen benchmark formula (long = -(b + m_L), short = b - m_S) this gives
  long = base - quote - m_L, short = quote - base - m_S (O4, P3).
Only date,rate_pct is in the loaded files (the frozen loader's format); the side files carry
the provenance. check_joins.py verifies that they agree.
"""
import csv
import os
import sys
from datetime import date, datetime, timedelta
from itertools import pairwise

raw, bench = sys.argv[1], sys.argv[2]
LO, HI = date(2010, 1, 1), date(2024, 12, 31)
EUR_SWITCH, EUR_SPREAD = date(2019, 10, 1), 0.085
JPY_GAP = (date(2019, 4, 26), date(2019, 5, 7))      # last fixing before, first after
JPY_REASON = ("Golden Week 2019 (10-day holiday for the imperial succession): no TONA "
              "published; filled at the last published rate (Addendum O1/N2, this gap only)")


def read(name):
    with open(os.path.join(bench, name), newline="", encoding="utf-8") as fh:
        return [(date.fromisoformat(r["date"]), float(r["rate_pct"])) for r in csv.DictReader(fh)]


def write(name, header, rows):
    with open(os.path.join(bench, name), "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(header)
        w.writerows(rows)


def fmt(v):
    return f"{v:.4f}"


# ---- EUR (O1/N1) ---------------------------------------------------------------------------
eonia, estr = read("EUR_eonia.csv"), read("EUR_estr.csv")
eur = [(d, round(v - EUR_SPREAD, 6), "EONIA - 0.085") for d, v in eonia if d < EUR_SWITCH]
eur += [(d, v, "ESTR") for d, v in estr if d >= EUR_SWITCH]
write("EUR.csv", ["date", "rate_pct"], [(d, fmt(v)) for d, v, _ in eur])
write("EUR_join.csv", ["date", "rate_pct", "source"], [(d, fmt(v), s) for d, v, s in eur])

# ---- JPY (O1/N2) ---------------------------------------------------------------------------
jpy = read("JPY.csv")
before = [v for d, v in jpy if d == JPY_GAP[0]]
assert before and any(d == JPY_GAP[1] for d, _ in jpy), "JPY gap endpoints not found"
fill, d = [], JPY_GAP[0] + timedelta(days=1)
while d < JPY_GAP[1]:
    if d.weekday() < 5:
        fill.append((d, before[0]))
    d += timedelta(days=1)
assert not {x for x, _ in fill} & {x for x, _ in jpy}, "a filled day already has a fixing"
joined = sorted(jpy + fill)
write("JPY_joined.csv", ["date", "rate_pct"], [(d, fmt(v)) for d, v in joined])
write("JPY_filled.csv", ["date", "rate_pct", "filled_from", "reason"],
      [(d, fmt(v), JPY_GAP[0], JPY_REASON) for d, v in fill])

# ---- AUD (O4) ------------------------------------------------------------------------------
with open(os.path.join(raw, "AUD", "f1-data.csv"), newline="", encoding="utf-8-sig",
          errors="replace") as fh:
    rows = list(csv.reader(fh))
ids = next(r for r in rows if r and r[0] == "Series ID")
col = ids.index("FIRMMCRID")
aud = []
for r in rows:
    try:
        d = datetime.strptime(r[0], "%d-%b-%Y").date()
    except (ValueError, IndexError):
        continue
    if LO <= d <= HI and len(r) > col and r[col].strip():
        aud.append((d, float(r[col])))
aud.sort()
write("AUD.csv", ["date", "rate_pct"], [(d, fmt(v)) for d, v in aud])


# ---- rate differences quote - base (O4) -----------------------------------------------------
def diff(base, quote, name, base_basis):
    days = sorted({d for d, _ in base} | {d for d, _ in quote})
    bi = qi = -1
    out = []
    for d in days:
        while bi + 1 < len(base) and base[bi + 1][0] <= d:
            bi += 1
        while qi + 1 < len(quote) and quote[qi + 1][0] <= d:
            qi += 1
        if bi < 0 or qi < 0:
            continue
        b365 = base[bi][1] * 365.0 / base_basis          # P5: to a 365-day basis
        out.append((d, round(quote[qi][1] - b365, 6), base[bi], b365, quote[qi]))
    write(f"{name}.csv", ["date", "rate_pct"], [(d, f"{v:.6f}") for d, v, *_ in out])
    write(f"{name}_parts.csv", ["date", "rate_pct", "base_date", "base_pct", "base_basis",
                                "base_pct_365", "quote_date", "quote_pct", "quote_basis"],
          [(d, f"{v:.6f}", b[0], fmt(b[1]), base_basis, f"{b365:.6f}", q[0], fmt(q[1]), 365)
           for d, v, b, b365, q in out])
    return out


usd = read("USD.csv")
u = diff(usd, joined, "USDJPY_DIFF", 360)
a = diff(aud, joined, "AUDJPY_DIFF", 365)
print(f"EUR {len(eur)} rows ({sum(s != 'ESTR' for *_, s in eur)} EONIA-based), "
      f"{eur[0][0]}..{eur[-1][0]}")
print(f"JPY {len(joined)} rows, {len(fill)} filled: {', '.join(str(d) for d, _ in fill)}")
print(f"AUD {len(aud)} rows {aud[0][0]}..{aud[-1][0]}; "
      f"max gap {max((y[0] - x[0]).days for x, y in pairwise(aud))} days")
print(f"USDJPY_DIFF {len(u)} rows, AUDJPY_DIFF {len(a)} rows")
