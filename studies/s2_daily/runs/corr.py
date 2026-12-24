import numpy as np, pandas as pd
from tradealgo.s2.data import load_d1
from tradealgo.studies import load_study
pd.set_option("display.width", 220)
cfg = load_study("s2")
M = ["US500","EUSTX50","HK50","JPN225","AUDJPY","XAUUSD","XAGUSD","XTIUSD","XNGUSD","USDJPY"]
cl = {"US500":"equity","EUSTX50":"equity","HK50":"equity","JPN225":"equity","AUDJPY":"equity",
      "XAUUSD":"metals","XAGUSD":"metals","XTIUSD":"energy","XNGUSD":"energy","USDJPY":"usdjpy"}
r = {}
for n in M:
    d = load_d1(n, cfg); s = d.set_index(pd.to_datetime(d.day))["close"]
    lr = np.log(s).diff()
    if n == "JPN225":                      # C3: first trading day after 150 bars from 2015-01-01
        s15 = s[s.index >= "2015-01-01"]; start = s15.index[150]
        lr = lr[lr.index >= start]; print("JPN225 C3 start:", start.date())
    r[n] = lr
R = pd.DataFrame(r); R = R[(R.index >= "2013-01-01") & (R.index <= "2024-12-31")]
C = R.corr(min_periods=250)
print("\nCorrelation of daily log returns, 2013-2024 (pairwise; JPN225 from its start):")
print(C.round(2).to_string())
print("\nMean pairwise correlation within / between risk clusters:")
groups = sorted(set(cl.values()))
T = pd.DataFrame(index=groups, columns=groups, dtype=float)
for a in groups:
    for b in groups:
        xs = [C.loc[i, j] for i in M for j in M if cl[i] == a and cl[j] == b and i != j]
        T.loc[a, b] = np.mean(xs) if xs else np.nan
print(T.round(2).to_string())
def enb(df):
    c = df.dropna().corr().to_numpy(); lam = np.linalg.eigvalsh(c)
    return lam.sum() ** 2 / (lam ** 2).sum(), len(df.dropna())
e1, n1 = enb(R); e2, n2 = enb(R.drop(columns="JPN225")[R.index < "2025-01-01"])
print(f"\nEffective number of independent bets (sum lam)^2/sum lam^2:")
print(f"  all 10 markets, common dates from JPN225 start: {e1:.2f} of 10 ({n1} days)")
print(f"  9 markets without JPN225, 2013-2024: {e2:.2f} of 9 ({n2} days)")
for a, b in (("2013","2015"),("2016","2018"),("2019","2021"),("2022","2024")):
    sub = R[(R.index >= f"{a}-01-01") & (R.index <= f"{b}-12-31")]
    cols = [c for c in sub if sub[c].notna().sum() > 500]
    e, n = enb(sub[cols]); print(f"  {a}-{b}: {e:.2f} of {len(cols)} ({n} common days)")
