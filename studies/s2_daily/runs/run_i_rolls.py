"""Addendum I2: EIA roll windows per market and year; removed vs raw gap per year (ATR).
Usage (from python/): ../.venv/Scripts/python ../studies/s2_daily/runs/run_i_rolls.py"""
import warnings

import pandas as pd

from tradealgo.s2 import eia_rolls as er
from tradealgo.s2.data import load_d1
from tradealgo.s2.load import eia_roll_parts
from tradealgo.studies import load_study

warnings.filterwarnings("ignore")
pd.set_option("display.width", 220)
pd.set_option("display.max_rows", 200)
cfg = load_study("s2")
for m in ("XTIUSD", "XNGUSD"):
    b = load_d1(m, cfg).sort_values("day").reset_index(drop=True)
    b = b[b.day <= pd.Timestamp("2024-04-05").date()].reset_index(drop=True)
    p = eia_roll_parts(m, b)
    c = p["cycles"]
    print(f"===== {m}: classifiable {int(c.classifiable.sum())} of {len(c)} rolls;",
          c.kind.value_counts().to_dict())
    print(p["table"].to_string(index=False))
    for v in er.VARIANTS:
        rem, rep = er.removals(p["d"], p["exp"], p["table"], p["bd"], v)
        if v == "even":
            print(er.year_report(rep).round(2).to_string())
        print(f"{v}: total removed {rem.sum():.4f} (price units), rolls {len(rep)}")
