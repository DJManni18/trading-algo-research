"""Addendum M3: build daily benchmark CSVs (date, rate_pct) from the downloaded official files.
Run isolated (the inputs are downloaded data):
    .venv/Scripts/python -I studies/s2_daily/benchmarks/build_benchmarks.py <raw_dir> <out_dir>
Writes USD.csv, EUR_eonia.csv, EUR_estr.csv, HKD.csv, JPY.csv (2010-01-01..2024-12-31) and
prints coverage, gaps over 10 days and the EONIA/ESTR overlap. EUR.csv (the join) is NOT
written here: the join waits for the user (M3)."""
import csv
import glob
import json
import os
import sys
from datetime import date, datetime

raw, out = sys.argv[1], sys.argv[2]
os.makedirs(out, exist_ok=True)
LO, HI = date(2010, 1, 1), date(2024, 12, 31)


def keep(rows):
    rows = sorted((d, v) for d, v in rows if LO <= d <= HI and v is not None)
    seen, res = set(), []
    for d, v in rows:
        if d not in seen:
            seen.add(d)
            res.append((d, v))
    return res


def num(s):
    try:
        return float(s)
    except (TypeError, ValueError):
        return None


def usd():
    with open(os.path.join(raw, "USD", "effr.csv"), newline="", encoding="utf-8") as fh:
        r = csv.DictReader(fh)
        return keep((datetime.strptime(x["Effective Date"], "%m/%d/%Y").date(),
                     num(x["Rate (%)"])) for x in r if x["Rate Type"] == "EFFR")


def ecb(sub, name):
    with open(os.path.join(raw, sub, name), newline="", encoding="utf-8") as fh:
        r = csv.DictReader(fh)
        return keep((date.fromisoformat(x["TIME_PERIOD"]), num(x["OBS_VALUE"])) for x in r)


def hkd():
    rows = []
    for f in glob.glob(os.path.join(raw, "HKD", "p_*.json")):
        with open(f, encoding="utf-8") as fh:
            j = json.load(fh)
        for x in j["result"]["records"]:
            rows.append((date.fromisoformat(x["end_of_date"]), num(x.get("hibor_overnight"))))
    return keep(rows)


def jpy():
    with open(os.path.join(raw, "JPY", "tona.csv"), newline="", encoding="utf-8") as fh:
        lines = list(csv.reader(fh))
    hdr = next(i for i, x in enumerate(lines) if x and x[0] == "SERIES_CODE")
    head = lines[hdr]
    rows = []
    for x in lines[hdr + 1:]:
        if not x or x[0] != "STRDCLUCON":
            continue
        # the API returns one row per series with date columns, or one row per date
        if len(x) > 8:
            for h, v in zip(head[7:], x[7:]):
                rows.append((datetime.strptime(h, "%Y%m%d").date(), num(v)))
    if not rows:                                   # long format: SURVEY_DATES, VALUES columns
        i_d, i_v = head.index("SURVEY_DATES"), head.index("VALUES")
        for x in lines[hdr + 1:]:
            if x and x[0] == "STRDCLUCON" and len(x) > i_v:
                rows.append((datetime.strptime(x[i_d], "%Y%m%d").date(), num(x[i_v])))
    return keep(rows)


def write(name, rows):
    with open(os.path.join(out, f"{name}.csv"), "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["date", "rate_pct"])
        w.writerows((d.isoformat(), f"{v:.4f}") for d, v in rows)
    gaps = [(a[0], b[0], (b[0] - a[0]).days) for a, b in zip(rows, rows[1:])
            if (b[0] - a[0]).days > 10]
    print(f"{name}: {len(rows)} fixings {rows[0][0]}..{rows[-1][0]}; gaps > 10 days: "
          f"{gaps or 'none'}")


series = {"USD": usd(), "EUR_eonia": ecb("EUR_eonia", "eonia.csv"),
          "EUR_estr": ecb("EUR_estr", "estr.csv"), "HKD": hkd(), "JPY": jpy()}
for k, v in series.items():
    write(k, v)
eo, es = dict(series["EUR_eonia"]), dict(series["EUR_estr"])
both = sorted(set(eo) & set(es))
if both:
    diff = [round(eo[d] - es[d], 4) for d in both]
    print(f"EONIA - ESTR over {len(both)} common days {both[0]}..{both[-1]}: min {min(diff)} "
          f"max {max(diff)}; EONIA last {max(eo)}, ESTR first {min(es)}")
    for d in [x for x in both if x <= date(2019, 10, 8)][:6]:
        print(f"  {d}: EONIA {eo[d]}  ESTR {es[d]}")
