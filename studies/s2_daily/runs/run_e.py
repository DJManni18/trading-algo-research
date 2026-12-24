"""Addendum E runs (E1-E6). Read-only on data; prints results only."""
import warnings; warnings.filterwarnings("ignore")
import holidays, numpy as np, pandas as pd
from tradealgo.config import load_base
from tradealgo.data.loader import load_bars
from tradealgo.s2.crosscheck import block_return_corr, clean_index_m1, close_at, range_containment, server_day
from tradealgo.s2.data import load_d1
from tradealgo.s2.timing import real_close_utc
from tradealgo.strategy.indicators import atr
from tradealgo.studies import load_study
pd.set_option("display.width", 250); pd.set_option("display.max_columns", 30)
base = load_base(); dd = base.paths.resolve().data_dir; cfg = load_study("s2")
H = dd / "parquet" / "histdata"; END = pd.Timestamp("2025-01-01", tz="UTC")
def m1(p):
    x = pd.read_parquet(p); return x[x.index < END]
def fusion(n):
    d = load_d1(n, cfg).sort_values("day").reset_index(drop=True)
    d["close_utc"] = real_close_utc(n, d["day"], cfg).set_axis(d.index)
    d["atr_prev"] = atr(d.high, d.low, d.close, 100).shift(1); d["pc"] = d.close.shift(1)
    return d
def eia(f):
    x = pd.read_excel(dd.parent / "data" / "raw" / "eia" / f"{f}.xls" if False else base.paths.resolve().data_dir / "raw" / "eia" / f"{f}.xls", "Data 1", skiprows=2)
    x.columns = ["date", "settle"]; x = x.dropna(); return x.set_index(x.date.dt.date)["settle"]

# ---------------- E2: cleaning limited to ETXEUR from 2018-12-17 -------------------------------
print("### E2 cleaning: 10% bar step on all; whole-day removal only ETXEUR from 2018-12-17")
idx = {}
for n, f in (("US500", "SPXUSD"), ("EUSTX50", "ETXEUR"), ("HK50", "HKXHKD")):
    raw = m1(H / "M1_s2" / f"{f}.parquet"); c, log = clean_index_m1(raw, day_pct=np.inf)
    if n == "EUSTX50":
        sd = pd.Series(server_day(c.index), index=c.index); c = c[sd < pd.Timestamp("2018-12-17").date()]
    idx[n] = c; print(f"{f}: removed {len(raw) - len(c)} of {len(raw)} M1 rows (bar step removed {log.n.sum()})")
def daily_corr(n, d, ic, years):
    d = d.copy(); d["ic"] = ic; d["rf"] = np.log(d.close).diff(); d["ri"] = np.log(d.ic).diff()
    d["y"] = pd.to_datetime(d.day).dt.year; out = []
    for y, g in d[d.y.isin(years)].groupby("y"):
        m = g.rf.notna() & g.ri.notna() & (g.ri != 0)
        if m.sum() < 30: continue
        big = g[m & ((g.rf - g.ri).abs() > 0.05)]
        out.append((n, y, int(m.sum()), round(np.corrcoef(g.rf[m], g.ri[m])[0, 1], 3), ", ".join(map(str, big.day))))
    return out
rows = []
for n in ("US500", "EUSTX50"):
    d = fusion(n); ic, _ = close_at(idx[n]["close"], d.close_utc); rows += daily_corr(n, d, ic, range(2011, 2025))
hkf = fusion("HK50"); ic, _ = close_at(idx["HK50"]["close"], hkf.close_utc); rows += daily_corr("HK50", hkf, ic, range(2022, 2025))
x = pd.DataFrame(rows, columns=["market", "year", "n", "corr", "days>5%"])
print(x.pivot(index="market", columns="year", values="corr").to_string())
print("Failing (<0.95):", x[x["corr"] < 0.95][["market", "year", "corr"]].values.tolist() or "none")
print("Days |diff|>5%:", {f"{r.market} {r.year}": r._5 for r in x.itertuples() if r._5} or "none")
hk = idx["HK50"]
rc = range_containment(hkf[["day", "open", "high", "low", "close", "close_utc"]], hk)
rc["y"] = pd.to_datetime(rc.day).dt.year; r11 = rc[rc.y.between(2011, 2021)]
hkf["ic"] = ic; hkf["y"] = pd.to_datetime(hkf.day).dt.year
a = r11.groupby("y")["inside"].agg(days=lambda s: int(s.notna().sum()), share=lambda s: round(float(s.dropna().mean()), 4))
print("\nHK50 D2(a) with restored days:\n" + a.T.to_string())
w = hkf[hkf.y.between(2011, 2021)].reset_index(drop=True); c, nb = block_return_corr(w.close, w.ic)
print(f"HK50 D2(b) with restored days: {c:.4f} over {nb} blocks")

# ---------------- E1: 20 worst HK50 misses + stop criteria --------------------------------------
print("\n### E1 HK50: 20 worst misses 2011-2021 (excess in ATR beyond Fusion's range)")
mi = r11[r11.inside == False].copy()  # noqa: E712
mi["excess"] = np.maximum(mi.ind_high - mi.high, mi.low - mi.ind_low) / mi.atr_prev
edges = pd.DatetimeIndex(hkf.close_utc); pos_first = hk.index.searchsorted(edges, side="right")
mi["fu_open"] = hkf.loc[mi.index, "open"]; mi["fu_close"] = hkf.loc[mi.index, "close"]
first_px = [hk["open"].iloc[pos_first[i - 1]] if i > 0 and pos_first[i - 1] < len(hk) else np.nan for i in mi.index]
last_ic, lpos = close_at(hk["close"], hkf.loc[mi.index, "close_utc"])
mi["hd_first"] = first_px; mi["hd_last"] = last_ic
mi["hd_last_time"] = [hk.index[p].strftime("%H:%M") if p >= 0 else "" for p in lpos]
top = mi.nlargest(20, "excess")
print(top[["day", "fu_open", "high", "low", "fu_close", "hd_first", "ind_high", "ind_low", "hd_last", "hd_last_time", "excess"]]
      .rename(columns={"high": "fu_high", "low": "fu_low", "ind_high": "hd_high", "ind_low": "hd_low"}).round(1).to_string(index=False))
own = ((hkf.open > hkf.high) | (hkf.open < hkf.low) | (hkf.close > hkf.high) | (hkf.close < hkf.low)) & hkf.y.between(2011, 2021)
crit2 = (mi.y >= 2013) & ((mi.fu_close - mi.hd_last).abs() > mi.atr_prev)
crit3 = (mi.fu_open - mi.hd_first).abs() > mi.atr_prev
print(f"Stop criteria: open/close outside own range: {int(own.sum())}; |close - HD last| > 1 ATR (2013+ miss days): {int(crit2.sum())}; |open - HD first| > 1 ATR (miss days): {int(crit3.sum())}")
for lab, m in (("close", crit2), ("open", crit3)):
    if m.any():
        print(f"  flagged by {lab}:"); print(mi[m][["day", "fu_open", "hd_first", "fu_close", "hd_last", "hd_last_time", "atr_prev"]].round(1).to_string(index=False))

# ---------------- E6: HK50 2011 ---------------------------------------------------------------
print("\n### E6 HK50 2011")
print("Fusion HK50 first bar:", hkf.day.iloc[0], "| bars in 2011:", int((hkf.y == 2011).sum()),
      "| first bar with ATR(100) at previous close:", hkf.day[hkf.atr_prev.notna()].iloc[0])
print("HistData HKXHKD first M1:", hk.index[0], "| M1 rows in 2011:", int((hk.index.year == 2011).sum()))
r2011 = rc[rc.y == 2011]; print("2011 Fusion bars with HistData bars in window:", int((r2011.ind_n > 0).sum()),
      "| with both HistData bars and ATR:", int(r2011.inside.notna().sum()))

# ---------------- E3: XNGUSD vs EIA contract 1 -----------------------------------------------
print("\n### E3 XNGUSD vs EIA Henry Hub contract 1: 5-trading-day non-overlapping windows")
ng = eia("RNGC1d"); xf = fusion("XNGUSD").set_index("day")["close"]
common = sorted(set(ng.index) & set(xf.index)); cd = pd.Series(common)
yrs = range(2010, 2025); nyse = holidays.financial_holidays("NYSE", years=list(yrs))
bd = pd.bdate_range("2010-01-01", "2025-02-28"); bd = bd[~bd.isin(pd.to_datetime(list(nyse.keys())))]
zone = set()
for mth in pd.date_range("2010-02-01", "2025-01-01", freq="MS"):     # delivery months
    prev = bd[bd < mth]; e = prev[-3]                                  # third-last business day before
    zone |= set(d.date() for d in bd[bd <= e][-10:])
rows, kept, dropped = [], 0, 0
for k in range(0, len(cd) - 5, 5):
    win = cd.iloc[k:k + 6]
    if any(d in zone for d in win): dropped += 1; continue
    s, e = win.iloc[0], win.iloc[-1]; kept += 1
    rows.append((e.year, np.log(xf[e] / xf[s]), np.log(ng[e] / ng[s])))
z = pd.DataFrame(rows, columns=["year", "rf", "re"])
res = z.groupby("year").apply(lambda g: pd.Series({"windows": len(g), "corr": round(np.corrcoef(g.rf, g.re)[0, 1], 3) if len(g) >= 10 else np.nan}))
res["pass"] = np.where(res.windows < 10, "unchecked", np.where(res["corr"] >= 0.95, "PASS", "FAIL"))
print(f"common dates {cd.iloc[0]} -> {cd.iloc[-1]}; windows kept {kept}, dropped near expiry {dropped}")
print(res.T.to_string())

# ---------------- E4: WTI April 2020 ----------------------------------------------------------
print("\n### E4 XTIUSD 15-30 April 2020 vs EIA contracts 1 and 2 (settle 14:30 NY; Fusion close 17:00 NY)")
cl1, cl2 = eia("RCLC1d"), eia("RCLC2d"); xt = fusion("XTIUSD").set_index("day")
t = xt.loc[pd.Timestamp("2020-04-15").date():pd.Timestamp("2020-04-30").date(), ["open", "high", "low", "close"]].copy()
t["CL1"] = [cl1.get(d) for d in t.index]; t["CL2"] = [cl2.get(d) for d in t.index]
t["nearer"] = np.where((t.close - t.CL1).abs() < (t.close - t.CL2).abs(), "CL1", "CL2")
print(t.round(3).to_string())

# ---------------- E5: bad-print listing --------------------------------------------------------
print("\n### E5 bad-print candidates (move > 8 x ATR(100) from previous close), to 2024-12-31")
au = load_bars("AUDUSD", "D1", dd, base.history); uj = load_bars("USDJPY", "D1", dd, base.history)
syn = (au.set_index("close_time")["close"] * uj.set_index("close_time")["close"]).dropna()
m1src = {"US500": idx["US500"], "EUSTX50": idx["EUSTX50"], "HK50": idx["HK50"],
         "XAUUSD": m1(H / "M1" / "XAUUSD.parquet"), "XAGUSD": m1(H / "M1_s2" / "XAGUSD.parquet"),
         "USDJPY": m1(H / "M1" / "USDJPY.parquet")}
eiasrc = {"XTIUSD": cl1, "XNGUSD": ng}
jf = load_d1("JPN225_FUSION", cfg).set_index("day")
out = []
for n in ["US500", "EUSTX50", "HK50", "JPN225", "AUDJPY", "XAUUSD", "XAGUSD", "XTIUSD", "XNGUSD", "USDJPY"]:
    d = fusion(n)
    if n == "JPN225": d = d[pd.to_datetime(d.day) >= "2015-01-01"]
    up, dn, cc = (d.high - d.pc) / d.atr_prev, (d.pc - d.low) / d.atr_prev, (d.close - d.pc) / d.atr_prev
    cand = d[(up > 8) | (dn > 8) | (cc.abs() > 8)]
    for i, r in cand.iterrows():
        kinds = [k for k, v in (("high", up[i]), ("low", dn[i]), ("close", abs(cc[i]))) if v > 8]
        mv = {"high": r.high - r.pc, "low": r.low - r.pc, "close": r.close - r.pc}
        ind, src = {}, ""
        if n in m1src:
            s = m1src[n]; a0 = s.index.searchsorted(d.close_utc[i - 1], side="right"); a1 = s.index.searchsorted(r.close_utc, side="right")
            ip, _ = close_at(s["close"], pd.Series([d.close_utc[i - 1]]))
            if a1 > a0 and np.isfinite(ip[0]):
                win = s.iloc[a0:a1]; sc = r.pc / ip[0]
                ind = {"high": (win.high.max() - ip[0]) * sc, "low": (win.low.min() - ip[0]) * sc, "close": (win.close.iloc[-1] - ip[0]) * sc}
            src = "HistData M1"
        elif n == "AUDJPY":
            v, _ = close_at(syn, pd.Series([d.close_utc[i - 1], r.close_utc]))
            if np.isfinite(v).all() and v[1] != v[0]: ind = {k: (v[1] / v[0] - 1) * r.pc for k in mv}
            src = "AUDUSD x USDJPY close"
        elif n == "JPN225":
            if r.day in jf.index and d.day[i - 1] in jf.index and pd.Timestamp(r.day).year >= 2019:
                f0, f1 = jf.close[d.day[i - 1]], jf.loc[r.day]; sc = r.pc / f0
                ind = {"high": (f1.high - f0) * sc, "low": (f1.low - f0) * sc, "close": (f1.close - f0) * sc}
            src = "Fusion JPN225 D1"
        else:
            e = eiasrc[n]; prev = [x for x in e.index if x < r.day]
            if r.day in e.index and prev: ind = {k: (e[r.day] / e[prev[-1]] - 1) * r.pc for k in mv}
            src = "EIA settle"
        for k in kinds:
            if not ind: verdict = "UNCONFIRMABLE"
            else:
                iv = ind[k]; verdict = "confirmed" if (np.sign(iv) == np.sign(mv[k]) and abs(iv) >= 0.5 * abs(mv[k])) else "SUSPECTED BAD PRINT"
            out.append((n, r.day, k, round(mv[k] / r.atr_prev, 1), round(ind[k] / r.atr_prev, 1) if ind else None, src, verdict))
bp = pd.DataFrame(out, columns=["market", "day", "field", "move_ATR", "indep_ATR", "source", "verdict"])
print(bp.to_string(index=False) if len(bp) else "no candidates")
