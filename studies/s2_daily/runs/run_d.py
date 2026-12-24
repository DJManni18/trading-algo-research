import numpy as np, pandas as pd
from tradealgo.config import load_base
from tradealgo.data.loader import load_bars
from tradealgo.s2.crosscheck import block_return_corr, clean_index_m1, close_at, range_containment
from tradealgo.s2.data import load_d1
from tradealgo.s2.timing import real_close_utc
from tradealgo.studies import load_study
pd.set_option("display.width", 250)
base = load_base(); dd = base.paths.resolve().data_dir; cfg = load_study("s2")
H = dd / "parquet" / "histdata"; END = pd.Timestamp("2025-01-01", tz="UTC")
def m1(p):
    x = pd.read_parquet(p); return x[x.index < END]
def fusion(n):
    d = load_d1(n, cfg); d["close_utc"] = real_close_utc(n, d["day"], cfg).set_axis(d.index); return d
print("### D3 cleaning (own prices only)")
clean = {}
for n, f in (("US500", "SPXUSD"), ("EUSTX50", "ETXEUR"), ("HK50", "HKXHKD")):
    raw = m1(H / "M1_s2" / f"{f}.parquet"); c, log = clean_index_m1(raw); clean[n] = c
    nb = log[log.what == "bar"]; nd = log[log.what == "day"]
    print(f"{f}: {len(raw)} M1 rows; removed {nb.n.sum()} bars on {len(nb)} days, {len(nd)} whole days ({nd.n.sum()} bars)")
    if len(nb): print("   bar removals by day:", ", ".join(f"{r.day}({r.n})" for r in nb.itertuples()))
    if len(nd): print("   whole days removed:", ", ".join(f"{r.day}" for r in nd.itertuples()))
def daily_corr(n, d, ic, years):
    d = d.copy(); d["ic"] = ic; d["rf"] = np.log(d.close).diff(); d["ri"] = np.log(d.ic).diff()
    d["y"] = pd.to_datetime(d.day).dt.year; out = []
    for y, g in d[d.y.isin(years)].groupby("y"):
        m = g.rf.notna() & g.ri.notna() & (g.ri != 0)
        if m.sum() < 30: continue
        big = g[m & ((g.rf - g.ri).abs() > 0.05)]
        out.append((n, y, int(m.sum()), round(np.corrcoef(g.rf[m], g.ri[m])[0, 1], 3), ", ".join(map(str, big.day))))
    return out
print("\n### Cross-check rerun (daily, threshold 0.95)")
rows = []
for n in ("US500", "EUSTX50"):
    d = fusion(n); ic, _ = close_at(clean[n]["close"], d.close_utc); rows += daily_corr(n, d, ic, range(2011, 2025))
d = fusion("HK50"); ic, _ = close_at(clean["HK50"]["close"], d.close_utc); rows += daily_corr("HK50", d, ic, range(2022, 2025))
au = load_bars("AUDUSD", "D1", dd, base.history); uj = load_bars("USDJPY", "D1", dd, base.history)
syn = (au.set_index("close_time")["close"] * uj.set_index("close_time")["close"]).dropna()
d = fusion("AUDJPY"); ic, _ = close_at(syn, d.close_utc); rows += daily_corr("AUDJPY", d, ic, range(2011, 2025))
x = pd.DataFrame(rows, columns=["market", "year", "n", "corr", "days>5%"])
print(x.pivot(index="market", columns="year", values="corr").to_string())
print("Failing:", x[x["corr"] < 0.95][["market", "year", "corr"]].to_string(index=False) if (x["corr"] < 0.95).any() else "none")
print("Days |diff|>5%:", {f"{r.market} {r.year}": r._5 for r in x.itertuples() if r._5})
print("\n### D2 HK50 2011-2021")
d = fusion("HK50"); hk = clean["HK50"]
rc = range_containment(d[["day", "open", "high", "low", "close", "close_utc"]], hk)
rc["y"] = pd.to_datetime(rc.day).dt.year; rc = rc[rc.y.between(2011, 2021)]
ic, _ = close_at(hk["close"], d.close_utc); d["ic"] = ic; d["y"] = pd.to_datetime(d.day).dt.year
a = rc.groupby("y")["inside"].agg(days=lambda s: int(s.notna().sum()), share=lambda s: round(float(s.dropna().mean()), 4))
a["(a) >=95%"] = a.share >= 0.95
a["offset median %"] = d.groupby("y").apply(lambda g: round(float((g.ic / g.close - 1).median() * 100), 3)).reindex(a.index)
print(a.to_string())
w = d[d.y.between(2011, 2021)].reset_index(drop=True)
c, nb = block_return_corr(w.close, w.ic); print(f"(b) 20-day non-overlapping block return corr 2011-2021: {c:.4f} over {nb} blocks -> {'PASS' if c >= 0.95 else 'FAIL'}")
fails = rc[rc.inside == False]  # noqa: E712
print("days outside range per year:", fails.groupby("y").size().to_dict())
print("worst outside days (ATR units beyond Fusion range):")
fails = fails.assign(excess=np.maximum(fails.ind_high - fails.high, fails.low - fails.ind_low) / fails.atr_prev)
print(fails.nlargest(8, "excess")[["day", "high", "low", "ind_high", "ind_low", "excess"]].round(3).to_string(index=False))
print("\n### D4 EUSTX50 2019: STOXX official data not obtainable by normal means (see DATA.md); no check run")
print("\n### HK50 diagnostic: outside days, does the HistData session fit the neighbouring Fusion bar?")
r2 = range_containment(d[["day", "open", "high", "low", "close", "close_utc"]], hk).reset_index(drop=True)
tol = 0.25 * r2.atr_prev
def fits(i, j):
    if j < 0 or j >= len(r2): return False
    return bool((r2.ind_high[i] <= r2.high[j] + tol[i]) and (r2.ind_low[i] >= r2.low[j] - tol[i]))
r2["y"] = pd.to_datetime(r2.day).dt.year
out = r2[(r2.inside == False) & r2.y.between(2011, 2021)]  # noqa: E712
res = pd.DataFrame({"y": out.y, "prev": [fits(i, i - 1) for i in out.index], "next": [fits(i, i + 1) for i in out.index],
                    "union3": [bool(r2.ind_high[i] <= max(r2.high[max(i-1,0):i+2]) + tol[i] and r2.ind_low[i] >= min(r2.low[max(i-1,0):i+2]) - tol[i]) for i in out.index],
                    "hk_hours_utc": [None] * len(out)})
print(res.groupby("y")[["prev", "next", "union3"]].sum().assign(outside=res.groupby("y").size()).to_string())
hrs = hk.index.hour; print("HistData HKXHKD M1 bars by UTC hour (2012-2020):", pd.Series(hrs[(hk.index.year >= 2012) & (hk.index.year <= 2020)]).value_counts().sort_index().to_dict())
