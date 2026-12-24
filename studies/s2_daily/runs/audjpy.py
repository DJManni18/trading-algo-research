import numpy as np, pandas as pd
from tradealgo.config import load_base
from tradealgo.data.loader import load_bars
from tradealgo.s2.data import load_d1
from tradealgo.studies import load_study
base = load_base(); dd = base.paths.resolve().data_dir; cfg = load_study("s2")
au = load_bars("AUDUSD", "D1", dd, base.history); uj = load_bars("USDJPY", "D1", dd, base.history)
print("Study 1 research D1 columns:", au.columns.tolist(), "| last close_time", au.close_time.max())
def daily(b):
    s = b.set_index(pd.to_datetime(b.close_time).dt.tz_convert("America/New_York").dt.date)["close"]
    return s[~s.index.duplicated(keep="last")]
syn = (daily(au) * daily(uj)).dropna(); syn.index = pd.to_datetime(syn.index)
fu = load_d1("AUDJPY", cfg); fu = fu.set_index(pd.to_datetime(fu.day))["close"]
hd = pd.read_parquet(dd / "parquet" / "histdata" / "M1_s2" / "AUDJPY.parquet")["close"]
hd = hd[hd.index < pd.Timestamp("2025-01-01", tz="UTC")]
hdd = hd.groupby((hd.index.tz_convert("America/New_York") + pd.Timedelta(hours=7)).date).last()
hdd.index = pd.to_datetime(hdd.index)
r = pd.concat({"fusion": np.log(fu).diff(), "histdata": np.log(hdd).diff(), "synthetic": np.log(syn).diff()}, axis=1)
r = r[(r.index >= "2010-01-01") & (r.index < "2025-01-01")]
lv = pd.concat({"fusion": fu, "histdata": hdd, "synthetic": syn}, axis=1)
rows = []
for y, g in r.groupby(r.index.year):
    row = {"year": y}
    for a, b in (("fusion", "synthetic"), ("histdata", "synthetic"), ("fusion", "histdata")):
        m = g[a].notna() & g[b].notna()
        row[f"{a[0]}-{b[0]}"] = round(np.corrcoef(g[a][m], g[b][m])[0, 1], 3) if m.sum() > 30 else np.nan
    for a in ("fusion", "histdata"):   # timing: corr with synthetic shifted by +-1 day
        for k in (-1, 1):
            x = pd.concat([g[a], r["synthetic"].shift(k).reindex(g.index)], axis=1).dropna()
            row[f"{a[0]}{k:+d}"] = round(x.corr().iloc[0, 1], 3) if len(x) > 30 else np.nan
    L = lv[lv.index.year == y].dropna()
    row["lvl f/s med%"] = round(((L.fusion / L.synthetic - 1).abs().median()) * 100, 3)
    row["lvl h/s med%"] = round(((L.histdata / L.synthetic - 1).abs().median()) * 100, 3)
    row["n f"] = int(g.fusion.notna().sum()); row["n h"] = int(g.histdata.notna().sum())
    rows.append(row)
print(pd.DataFrame(rows).set_index("year").to_string())
# worst days fusion vs synthetic and histdata vs synthetic
for a in ("fusion", "histdata"):
    dif = (r[a] - r["synthetic"]).abs().dropna().sort_values(ascending=False).head(5)
    print(f"largest |{a} - synthetic| daily return gaps:", {str(k.date()): round(v, 4) for k, v in dif.items()})
