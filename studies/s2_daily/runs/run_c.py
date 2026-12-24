import numpy as np, pandas as pd
from tradealgo.config import load_base
from tradealgo.s2.data import load_d1
from tradealgo.s2.quality import verify_low_tick, yearly_checks
from tradealgo.s2.timing import real_close_utc
from tradealgo.studies import load_study
pd.set_option("display.width", 250); pd.set_option("display.max_columns", 30)
cfg = load_study("s2"); P = load_base().paths.resolve().data_dir / "parquet" / "histdata"
END = pd.Timestamp("2025-01-01", tz="UTC")
src = {"US500": P/"M1_s2"/"SPXUSD.parquet", "EUSTX50": P/"M1_s2"/"ETXEUR.parquet",
       "HK50": P/"M1_s2"/"HKXHKD.parquet", "XAUUSD": P/"M1"/"XAUUSD.parquet",
       "XAGUSD": P/"M1_s2"/"XAGUSD.parquet", "USDJPY": P/"M1"/"USDJPY.parquet",
       "AUDJPY": P/"M1_s2"/"AUDJPY.parquet", "XTIUSD": P/"M1"/"WTI.parquet", "XNGUSD": None}
def indep(n):
    s = pd.read_parquet(src[n])["close"]; return s[s.index < END]
print("### 1. Checks rerun with C2 verification (JPN225 from 2015)")
verif_tables = {}
for n in list(src) + ["JPN225"]:
    full = load_d1(n, cfg)
    full["close_utc"] = real_close_utc(n, full["day"], cfg).set_axis(full.index)
    vd = frozenset()
    if n != "JPN225" and src[n] is not None:
        v = verify_low_tick(full, indep(n)); v = v[pd.to_datetime(v.day).dt.year >= 2012]
        verif_tables[n] = v; vd = frozenset(v.loc[v.verified, "day"])
    d = full[pd.to_datetime(full.day).dt.year >= (2015 if n == "JPN225" else 2012)]
    t = yearly_checks(d.drop(columns="close_utc"), vd)
    bad = t[t.verdict.str.startswith("FAIL")]
    print(f"{n:8s} verified {len(vd)} low-tick bars; FAIL years: " + (", ".join(f"{y} ({r.verdict[6:]})" for y, r in bad.iterrows()) or "none"))
print("\nLow-tick candidates and verification:")
for n, v in verif_tables.items():
    for _, r in v.iterrows():
        print(f"  {n:8s} {r.day} indep_M1={r.indep_n:.0f} (yr median {r.indep_n_med:.0f}) full={r.full_session} diff={r.diff_atr:.3f} ATR -> {'VERIFIED' if r.verified else 'stays partial'}")
print("\n### 2. Cross-check: yearly correlation of daily log returns, Fusion vs independent at Fusion's real close")
rows = []
for n in [k for k in src if src[k] is not None]:
    d = load_d1(n, cfg); d["close_utc"] = real_close_utc(n, d["day"], cfg).set_axis(d.index)
    s = indep(n); pos = s.index.searchsorted(d["close_utc"], side="right") - 1
    d["ic"] = [s.iloc[i] if i >= 0 else np.nan for i in pos]
    d["stale"] = pd.Series(pos).diff().eq(0).values          # no new independent data since last close
    d["rf"] = np.log(d.close).diff(); d["ri"] = np.log(d.ic).diff()
    d.loc[d.stale, "ri"] = np.nan
    d["y"] = pd.to_datetime(d.day).dt.year
    d = d[(d.y >= 2011) & (pd.to_datetime(d.day) >= s.index[0].tz_localize(None))]
    for y, g in d.groupby("y"):
        m = g.rf.notna() & g.ri.notna()
        if m.sum() < 30: continue
        c = np.corrcoef(g.rf[m], g.ri[m])[0, 1]
        big = g[m & ((g.rf - g.ri).abs() > 0.05)]
        rows.append((n, y, int(m.sum()), round(c, 3), len(big), ", ".join(f"{x}" for x in big.day)))
# JPN225 HistData vs Fusion D1 2019-2024
a = load_d1("JPN225", cfg).set_index("day")["close"]; b = load_d1("JPN225_FUSION", cfg).set_index("day")["close"]
j = pd.concat([np.log(a).diff(), np.log(b).diff()], axis=1, keys=["h", "f"]).dropna()
j = j[(pd.to_datetime(j.index).year >= 2019)]
# Fusion JPN225 weekly before mid-2019: use days where both have consecutive daily bars
for y, g in j.groupby(pd.to_datetime(j.index).year):
    big = g[(g.h - g.f).abs() > 0.05]
    rows.append(("JPN225", y, len(g), round(np.corrcoef(g.h, g.f)[0, 1], 3), len(big), ", ".join(map(str, big.index))))
x = pd.DataFrame(rows, columns=["market", "year", "n", "corr", "n_diff>5%", "days"])
x["pass"] = np.where(x.market.eq("XTIUSD"), x["corr"] >= 0.90, x["corr"] >= 0.95)
print(x.pivot(index="market", columns="year", values="corr").to_string())
print("\nFailing market-years:"); print(x[~x["pass"]][["market", "year", "n", "corr", "n_diff>5%"]].to_string(index=False))
print("\nDays with |return difference| > 5%:"); print(x[x["n_diff>5%"] > 0][["market", "year", "days"]].to_string(index=False))
