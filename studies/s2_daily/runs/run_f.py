"""Addendum F runs: HK50 flagged prices vs official Hang Seng (quarks/Yahoo), hours, JPN225/EUSTX50."""
import warnings; warnings.filterwarnings("ignore")
import numpy as np, pandas as pd
from tradealgo.config import load_base
from tradealgo.s2.data import load_d1
from tradealgo.s2.timing import real_close_utc
from tradealgo.strategy.indicators import atr
from tradealgo.studies import load_study
pd.set_option("display.width", 250)
base = load_base(); dd = base.paths.resolve().data_dir; cfg = load_study("s2")
def off(n):
    o = pd.read_parquet(dd / "raw" / "hsi_quarks" / f"{n}.parquet"); o = o[o.ref_date < "2025-01-01"]
    return o.set_index(o.ref_date.dt.date)[["price_open", "price_high", "price_low", "price_close"]].set_axis(["o", "h", "l", "c"], axis=1)
def fusion(n):
    d = load_d1(n, cfg).sort_values("day").reset_index(drop=True)
    d["atr_prev"] = atr(d.high, d.low, d.close, 100).shift(1); return d.set_index("day")
hs, f = off("HSI"), fusion("HK50")
print("### F1(a) 11 flagged HK50 prices vs official Hang Seng range +- 0.25 x ATR(100) (source: CRAN quarks 1.1.6 HSI, from Yahoo Finance)")
flags = [("close", d) for d in ("2017-06-01", "2019-06-18", "2019-08-05", "2019-08-23", "2020-03-12", "2020-03-16", "2020-03-18", "2020-03-24")] + \
        [("open", d) for d in ("2012-05-22", "2014-02-04", "2020-03-16")]
rows = []
for k, ds in flags:
    d = pd.Timestamp(ds).date(); px = f.loc[d, k]; a = f.loc[d, "atr_prev"]
    if d not in hs.index: rows.append((ds, k, px, None, None, None, "NO OFFICIAL DATA")); continue
    o = hs.loc[d]; lo, hi = o.l - 0.25 * a, o.h + 0.25 * a
    rows.append((ds, k, px, round(o.l, 1), round(o.h, 1), round(o.c if k == "close" else o.o, 1), "inside" if lo <= px <= hi else f"MISS ({min(abs(px-lo),abs(px-hi))/a:.2f} ATR outside)"))
t = pd.DataFrame(rows, columns=["day", "field", "fusion", "off_low", "off_high", "off_same_field", "result"]); print(t.to_string(index=False))
print("misses:", int(t.result.str.startswith(("MISS", "NO")).sum()))
print("\n### F1(b) Fusion close - official close, in ATR (median per year), and lag check")
j = f.join(hs, how="inner"); j["g"] = (j.close - j.c) / j.atr_prev; j["y"] = pd.to_datetime(j.index).year
# alternative: does Fusion close D look like official close D (same session) better than a later price? compare with official close D+1
j["g_next"] = (j.close - hs.c.shift(-1).reindex(j.index)) / j.atr_prev
by = j.groupby("y").agg(n=("g", "size"), med_signed=("g", "median"), med_abs=("g", lambda s: s.abs().median()),
                        share_within_0p1=("g", lambda s: (s.abs() <= 0.1).mean()))
print(by.round(3).to_string())
j["q"] = pd.to_datetime(j.index).to_period("Q")
qq = j.groupby("q")["g"].apply(lambda s: s.abs().median()).round(2)
print("median |gap| by quarter:", " ".join(f"{k}:{v}" for k, v in qq.items()))
print("\n### F1(c) EUSTX50 and JPN225: does the bar close at the assumed time?")
nk = off("NIK225")
for n, src in (("JPN225", "HistData-built 17:00 NY"), ("JPN225_FUSION", "Fusion D1")):
    g = fusion(n).join(nk, how="inner"); g["g"] = ((g.close - g.c) / g.atr_prev).abs(); g["y"] = pd.to_datetime(g.index).year
    g = g[g.y >= 2015]
    print(f"{n} ({src}) vs official Nikkei close, median |gap| ATR by year:", g.groupby("y")["g"].median().round(2).to_dict())
# EUSTX50: Fusion close vs HistData ETXEUR at 17:00 NY vs at 17:30 Frankfurt (cash close)
e = pd.read_parquet(dd / "parquet" / "histdata" / "M1_s2" / "ETXEUR.parquet")["close"]; e = e[e.index < pd.Timestamp("2018-12-17", tz="UTC")]
fe = fusion("EUSTX50").reset_index(); fe = fe[pd.to_datetime(fe.day) < "2018-12-15"]
t17 = real_close_utc("EUSTX50", fe.day, cfg).set_axis(fe.index)
tc = pd.to_datetime(fe.day.astype(str) + " 17:30").dt.tz_localize("Europe/Berlin").dt.tz_convert("UTC")
def at(ts):
    p = e.index.searchsorted(pd.DatetimeIndex(ts), side="right") - 1; return np.where(p >= 0, e.to_numpy()[np.clip(p, 0, None)], np.nan)
fe["g17"] = ((fe.close - at(t17)) / fe.atr_prev).abs(); fe["gcash"] = ((fe.close - at(tc)) / fe.atr_prev).abs()
fe["y"] = pd.to_datetime(fe.day).dt.year
print("EUSTX50 Fusion close vs HistData at 17:00 NY / at 17:30 Frankfurt, median |gap| ATR by year:")
print(fe.groupby("y")[["g17", "gcash"]].median().round(3).T.to_string())
print("\n### F1(b) hours test: correlation of Fusion HK50 daily returns with official Hang Seng returns, same day vs next day")
r = pd.concat({"f": np.log(f.close).diff(), "o": np.log(hs.c).diff()}, axis=1).dropna()
r["o_next"] = np.log(hs.c).diff().shift(-1).reindex(r.index)
r["y"] = pd.to_datetime(r.index).year
print(r.groupby("y").apply(lambda g: pd.Series({"same_day": round(g.f.corr(g.o), 3), "official_next_day": round(g.f.corr(g.o_next), 3)})).T.to_string())
r["h"] = pd.to_datetime(r.index).to_period("Q")
print("same-day corr by half-year:", " ".join(f"{k}:{v:.2f}" for k, v in r.groupby(pd.to_datetime(r.index).to_period("6M") if False else (pd.to_datetime(r.index).year.astype(str) + np.where(pd.to_datetime(r.index).month <= 6, "H1", "H2"))).apply(lambda g: g.f.corr(g.o)).items()))
print("\n### F1(c) lookahead test, old-close period (bars to 2018-03-09): Fusion close D vs HistData D+1 session open (~01:30 UTC) and close (~08:00 UTC)")
hm = pd.read_parquet(dd / "parquet" / "histdata" / "M1_s2" / "HKXHKD.parquet")
hm = hm[(hm.index < pd.Timestamp("2018-03-10", tz="UTC")) & (hm.index.hour < 9)]           # HK cash session only
sess = hm.groupby(hm.index.date).agg(op=("open", "first"), cl=("close", "last"))
fd = f.reset_index(); fd = fd[pd.to_datetime(fd.day) <= "2018-03-09"]
nxt = [sess.index[sess.index.searchsorted(d, side="right")] if sess.index.searchsorted(d, side="right") < len(sess) else None for d in fd.day]
fd["hd_open_next"] = [sess.op.get(d) for d in nxt]; fd["hd_close_next"] = [sess.cl.get(d) for d in nxt]
fd["to_open"] = ((fd.close - fd.hd_open_next) / fd.atr_prev).abs(); fd["to_close"] = ((fd.close - fd.hd_close_next) / fd.atr_prev).abs()
fd["y"] = pd.to_datetime(fd.day).dt.year
print(fd.groupby("y")[["to_open", "to_close"]].median().round(3).T.to_string())
print("share of days closer to next open than next close:", fd.groupby("y").apply(lambda g: round(float((g.to_open < g.to_close).mean()), 3)).to_dict())
fd["to_open_pct"] = ((fd.close / fd.hd_open_next - 1).abs() * 100); fd["to_close_pct"] = ((fd.close / fd.hd_close_next - 1).abs() * 100)
print("same test in %, median by year:"); print(fd.groupby("y")[["to_open_pct", "to_close_pct"]].median().round(3).T.to_string())
print("2011 share closer to next open:", round(float((fd[fd.y == 2011].to_open_pct < fd[fd.y == 2011].to_close_pct).mean()), 3))
print("\n### F1(b) monthly same-day / next-day correlation, 2018-07 .. 2021-06")
mm = r[(r.index >= pd.Timestamp("2018-07-01").date()) & (r.index < pd.Timestamp("2021-07-01").date())]
print(mm.groupby(pd.to_datetime(mm.index).to_period("M")).apply(lambda g: pd.Series({"same": round(g.f.corr(g.o), 2), "next": round(g.f.corr(g.o_next), 2)})).T.to_string())
print("\n### F1(b) switch dates: rolling 10-day median |Fusion close / official close - 1| (%), 2019-04 .. 2020-05")
gp = ((f.close / hs.c.reindex(f.index) - 1).abs() * 100).dropna()
w = gp[(gp.index >= pd.Timestamp("2019-04-15").date()) & (gp.index < pd.Timestamp("2020-05-01").date())]
roll = w.rolling(10, center=True).median()
for lo, hi in (("2019-05-15", "2019-06-20"), ("2020-02-20", "2020-04-10")):
    s = pd.concat({"gap_pct": w, "roll10": roll}, axis=1).loc[pd.Timestamp(lo).date():pd.Timestamp(hi).date()]
    print(s.round(3).T.to_string())
