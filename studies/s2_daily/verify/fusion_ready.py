"""L4: can each plausible Fusion answer enter the frozen code through config alone? FAKE values.
Run from python/: ../.venv/Scripts/python ../studies/s2_daily/verify/fusion_ready.py
"""
import sys
from datetime import date
sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parents[3] / "python" / "tests"))
import pydantic
import test_s2_engine as T
from tradealgo.s2.costs import Costs, synthetic
from tradealgo.s2.engine import MarketBars

def run(costs, closes=None, scale=1.0, triple=5):
    b = T.bars(closes or T.updown())
    for c in ("open", "high", "low", "close"):
        b[c] = b[c] * scale
    m = T.mk("A").model_copy(update={"triple_weekday": triple})
    return T.trades_of(T.go({"A": MarketBars(m, b, date(2015, 1, 1))}, costs=costs,
                            sizing_equity=5000.0)).iloc[0]

def fake(**kw):
    base = dict(commission=0.0, fin_long=0.0, fin_short=0.0, markup=0.0)
    return synthetic(["A"], spread_points=5.0, **{**base, **kw})

out = []
# 1 commission per side (fake A$3.10/side) -> config doubles to round turn
t = run(fake(commission=2 * 3.10)); out.append(("commission per side -> 2x RT", round(t.commission_aud / t.lots, 4) == 6.20))
# 2 commission round turn (fake A$5.30)
t = run(fake(commission=5.30)); out.append(("commission round turn", round(t.commission_aud / t.lots, 4) == 5.30))
# 3 commission as % of notional: commission per lot must not depend on price
t1, t2 = run(fake(commission=5.0)), run(fake(commission=5.0), scale=10.0)
out.append(("commission % of notional (per-lot charge is price-independent)",
            (t1.commission_aud / t1.lots) != (t2.commission_aud / t2.lots)))
# 4 swap as annual % (fake -4.4% long), and a 360-day basis rescaled in config
t = run(fake(fin_long=-0.044)); out.append(("swap annual %", t.financing_aud < 0))
# 5 swap in points: price-independent per lot-night; engine scales with price
a, b = run(fake(fin_long=-0.05)), run(fake(fin_long=-0.05), scale=10.0)
out.append(("swap in points (charge per lot-night independent of price)",
            abs(a.financing_aud / a.lots / a.nights - b.financing_aud / b.lots / b.nights) < 1e-9))
# 6 swap rates changing over time
try:
    Costs(**{**fake().model_dump(), "fin_long": {"A": {"2015-01-01": -0.05, "2020-01-01": -0.03}}})
    ok = True
except pydantic.ValidationError:
    ok = False
out.append(("swap rates changing over time", ok))
# 7 benchmark + markup, constant: long = -(bench + mL), short = bench - mS, markup = mL
bench, mL, mS = 0.031, 0.025, 0.025
c = fake(fin_long=-(bench + mL), fin_short=bench - mS, markup=mL)
out.append(("benchmark + markup (constant benchmark only)", c.stressed(1.5).fin_long["A"] < c.fin_long["A"]))
# 8 triple-swap day by market (Market.triple_weekday from the MT5 specs file)
w, f = run(fake(fin_long=-0.05), triple=3), run(fake(fin_long=-0.05), triple=5)
out.append(("triple-swap day by market", w.nights == f.nights and w.financing_aud != f.financing_aud
            or w.nights != f.nights))
# 9 dividends by ex-date: no field; an extra key is silently dropped
c = Costs(**{**fake().model_dump(), "dividends": {"A": [("2015-03-01", 12.0)]}})
out.append(("dividends by ex-date (long credit / short charge)", hasattr(c, "dividends")))
# 10 roll cost inside the swap: set fin_long/fin_short to Fusion's swap; gap removed by offsets
out.append(("roll cost inside the swap", True))
# 11 roll cost outside the swap as a per-roll fee: no field
out.append(("roll cost outside the swap (per-roll fee/charge)", "roll_fee" in Costs.model_fields))
# 12 config -> Costs loader exists?
import tradealgo.s2.costs as cm
out.append(("loader from config to Costs (any answer)", any(n.startswith("load") for n in dir(cm))))
for name, ok in out:
    print(("OK   " if ok else "NEEDS CODE ") + name)
