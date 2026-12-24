"""Addendum G1: identify the Fusion roll method from EIA contracts 1 and 2 (to 2024-04-05).
Usage: run_g_rolls.py [XTIUSD|XNGUSD] (default XTIUSD)."""
import sys
MKT = sys.argv[1] if len(sys.argv) > 1 else "XTIUSD"
C1, C2 = ("RCLC1d", "RCLC2d") if MKT == "XTIUSD" else ("RNGC1d", "RNGC2d")
import warnings; warnings.filterwarnings("ignore")
import holidays, numpy as np, pandas as pd
from tradealgo.config import load_base
from tradealgo.s2.data import load_d1
from tradealgo.strategy.indicators import atr
from tradealgo.studies import load_study
pd.set_option("display.width", 250); pd.set_option("display.max_rows", 400)
dd = load_base().paths.resolve().data_dir; cfg = load_study("s2")
def eia(f):
    x = pd.read_excel(dd / "raw" / "eia" / f"{f}.xls", "Data 1", skiprows=2); x.columns = ["date", "settle"]
    x = x.dropna(); return x.set_index(x.date.dt.date)["settle"]
f = load_d1(MKT, cfg).sort_values("day").reset_index(drop=True)
f["atr_prev"] = atr(f.high, f.low, f.close, 100).shift(1); f = f.set_index("day")
d = f.join(pd.concat({"cl1": eia(C1), "cl2": eia(C2)}, axis=1), how="inner").dropna(subset=["cl1", "cl2", "atr_prev"])
d = d[d.index <= pd.Timestamp("2024-04-05").date()]
d["o1"] = (d.close - d.cl1) / d.atr_prev; d["o2"] = (d.close - d.cl2) / d.atr_prev; d["g"] = (d.cl2 - d.cl1) / d.atr_prev
unadj = (np.minimum(d.o1.abs(), d.o2.abs()) <= 0.5)
d["y"] = pd.to_datetime(d.index).year
print("### Unadjusted-level test: share of days with min(|o1|,|o2|) <= 0.5 ATR")
print(f"overall {unadj.mean():.3f} over {len(d)} days;", unadj.groupby(d.y).mean().round(3).to_dict())
# WTI expiries
nyse = holidays.financial_holidays("NYSE", years=range(2009, 2026))
bd = pd.bdate_range("2009-01-01", "2025-12-31"); bd = bd[~bd.isin(pd.to_datetime(list(nyse.keys())))]
exp = []
for m in pd.date_range("2010-01-01", "2024-12-01", freq="MS"):
    t25 = m + pd.Timedelta(days=24); before = bd[bd < t25] if t25 in bd else bd[bd < t25]
    k = 3 if t25 in bd else 3   # 3 business days before the 25th; if 25th not a business day, 3 before the last business day before it (= 4 before nominal)
    if t25 not in bd: before = bd[bd < t25]; e = before[-(k + 1) + 1 - 1] if False else before[-k - 0]  # placeholder replaced below
    exp.append(m)
# precise rule
exp = []
for m in pd.date_range("2010-01-01", "2024-12-01", freq="MS"):
    if MKT == "XTIUSD":                                    # WTI: 3 bd before the 25th (G1)
        t25 = m + pd.Timedelta(days=24)
        ref = t25 if t25 in bd else bd[bd < t25][-1]      # 25th, or the business day before it
        e = bd[bd < ref][-3]                               # 3 business days before that
    else:                                                  # Henry Hub: 3rd-last bd of the month
        e = bd[bd < m + pd.offsets.MonthBegin(1)][-3]      # before delivery (E3); m = that month
    exp.append(e.date())
exp = [e for e in exp if d.index[0] <= e <= d.index[-1]]
rows = []
for a, b in zip(exp[:-1], exp[1:]):                        # cycle (a, b]: CL1 is the contract expiring at b
    c = d[(d.index > a) & (d.index <= b)]
    if len(c) < 5: continue
    usable = c[c.g.abs() >= 0.5]
    w = ((c.close - c.cl1) / (c.cl2 - c.cl1)).where(c.g.abs() >= 0.5)
    sw = None
    for i in range(1, len(c)):
        if pd.notna(w.iloc[i]) and w.iloc[i] >= 0.5 and pd.notna(w.iloc[i - 1]) and w.iloc[i - 1] < 0.5:
            sw = c.index[i]; break
    mid = ((w > 0.25) & (w < 0.75))
    run = (mid & mid.shift(1, fill_value=False)).any()
    if len(usable) == 0 or sw is None: kind = "unclassifiable" if len(usable) == 0 or sw is None else ""
    else: kind = "blend" if run else ("jump" if mid.sum() <= 1 else "unclear")
    bdays_before = int(((bd.date > sw) & (bd.date <= b)).sum()) if sw else None if sw is None else None
    g_sw = float(c.loc[sw, "g"]) if sw else np.nan
    resid = np.nan
    if sw:
        i = c.index.get_loc(sw); prev = c.index[i - 1] if i > 0 else None
        if prev is not None:   # Fusion return minus the held (new) contract's return, ATR
            resid = float(((c.loc[sw, "close"] - c.loc[prev, "close"]) - (c.loc[sw, "cl2"] - c.loc[prev, "cl2"])) / c.loc[sw, "atr_prev"])
    rows.append((b, sw, bdays_before, kind, round(g_sw, 3), round(resid, 3), int(mid.sum()), len(usable)))
R = pd.DataFrame(rows, columns=["expiry", "switch_day", "bdays_before_expiry", "kind", "gap_ATR", "jump_resid_ATR", "days_w_mid", "days_g>=0.5"])
print("\n### Roll cycles"); print(R.to_string(index=False))
cl = R[R.kind.isin(["jump", "blend", "unclear"])]
print("\nclassification counts:", R.kind.value_counts().to_dict(), "| jump share of classifiable:", round((cl.kind == "jump").mean(), 3))
print("switch timing (business days before expiry):", R.bdays_before_expiry.value_counts().sort_index().to_dict())
R["y"] = pd.to_datetime(R.expiry).dt.year
# gap per roll counted for every cycle with a switch day; cycles without one: gap on the business day the majority switch timing implies
print("\nsigned total gap per year (ATR), rolls with an identified switch day:")
print(R.groupby("y").agg(rolls=("gap_ATR", "count"), total=("gap_ATR", "sum"), abs_total=("gap_ATR", lambda s: s.abs().sum()), max_abs=("gap_ATR", lambda s: s.abs().max())).round(2).T.to_string())
print("largest |gap| rolls:"); print(R.reindex(R.gap_ATR.abs().sort_values(ascending=False).index).head(8)[["expiry", "switch_day", "gap_ATR", "jump_resid_ATR", "kind"]].to_string(index=False))
print("\n### All cycles (incl. small gaps): approximate switch day = first day w >= 0.5 after w < 0.5, any |g| (g != 0)")
allr = []
for a, b in zip(exp[:-1], exp[1:]):
    c = d[(d.index > a) & (d.index <= b)]
    if len(c) < 5: continue
    w = ((c.close - c.cl1) / (c.cl2 - c.cl1)).where((c.cl2 - c.cl1).abs() > 1e-9)
    sw = next((c.index[i] for i in range(1, len(c)) if w.iloc[i] >= 0.5 and w.iloc[i - 1] < 0.5), None)
    allr.append((b, sw, float(c.loc[sw, "g"]) if sw else float(c.g.iloc[-1]), sw is not None))
A = pd.DataFrame(allr, columns=["expiry", "switch", "gap_ATR", "has_switch"]); A["y"] = pd.to_datetime(A.expiry).dt.year
print(A.groupby("y").agg(cycles=("gap_ATR", "size"), with_switch=("has_switch", "sum"), signed_total=("gap_ATR", "sum"),
                         abs_total=("gap_ATR", lambda s: s.abs().sum()), max_abs=("gap_ATR", lambda s: s.abs().max())).round(2).T.to_string())
print("(cycles without a crossing use g on the expiry day)")
