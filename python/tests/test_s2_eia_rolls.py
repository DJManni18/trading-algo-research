"""I2 EIA roll windows on SYNTHETIC contract prices only."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from tradealgo.s2 import eia_rolls as er

PRM = {"classify_gap_atr": 0.5, "w_start": 0.25, "w_end": 0.75, "min_rolls_per_year": 4,
       "gas_expiry_jump_until": 2012}


def _world(start_bd=6, end_bd=2, gap=5.0, n_years=1, seed=0, market="XTIUSD"):
    """Fusion blends linearly from C1 to C2 between ``start_bd`` and ``end_bd`` business days
    before each expiry; ATR = 1 (so gaps are in ATR)."""
    bd = er.business_days(2015, 2016 + n_years)
    exp = [e for e in er.expiries(market, bd, 2015, 2015 + n_years) if e.year < 2015 + n_years]
    days = [x.date() for x in bd if pd.Timestamp("2015-01-02") <= x <= pd.Timestamp(exp[-1])]
    rng = np.random.default_rng(seed)
    c1 = 50 + np.cumsum(rng.normal(0, 0.3, len(days)))
    rows = []
    for i, x in enumerate(days):
        b = next(e for e in exp if e >= x)
        k = int(((bd.date > x) & (bd.date <= b)).sum())                # bdays before expiry
        w = float(np.clip((start_bd + 1 - k) / (start_bd - end_bd + 1), 0, 1))
        rows.append((x, c1[i], c1[i] + gap, (1 - w) * c1[i] + w * (c1[i] + gap)))
    df = pd.DataFrame(rows, columns=["day", "cl1", "cl2", "close"]).set_index("day")
    df["atr_prev"] = 1.0
    return df, exp, bd


def test_windows_measured_in_business_days_before_expiry() -> None:
    d, exp, bd = _world(start_bd=6, end_bd=2)
    cyc = er.measure(d, exp, bd, PRM)
    ok = cyc[cyc.classifiable]
    assert len(ok) >= 10 and set(ok.kind) <= {"blend", "unclear"}
    assert (ok.start_bd == ok.start_bd.mode()[0]).mean() > 0.8
    assert ok.end_bd.max() <= ok.start_bd.min()


def test_window_table_year_median_fallback_and_gas_jump() -> None:
    cyc = pd.DataFrame({"year": [2015] * 5 + [2016] * 2, "classifiable": True,
                        "start_bd": [10, 12, 12, 14, 20, 3, 3], "end_bd": [4, 5, 5, 6, 9, 1, 1]})
    t = er.window_table(cyc, "XTIUSD", [2015, 2016], PRM).set_index("year")
    assert (t.loc[2015, "start_bd"], t.loc[2015, "end_bd"]) == (12, 5)       # year median
    assert t.loc[2016, "source"] == "all-years median"                       # only 2 rolls
    assert (t.loc[2016, "start_bd"], t.loc[2016, "end_bd"]) == (12, 5)
    g = er.window_table(cyc, "XNGUSD", [2012, 2015], PRM).set_index("year")
    assert (g.loc[2012, "start_bd"], g.loc[2012, "end_bd"]) == (0, 0)
    assert g.loc[2012, "source"] == "gas expiry-day jump"


def test_even_spread_removes_share_times_that_days_gap() -> None:
    d, exp, bd = _world()
    d.loc[d.index[40], "cl2"] += 1.0                         # a day with a wider gap
    table = pd.DataFrame({"year": [2015], "start_bd": [6], "end_bd": [2],
                          "source": ["x"], "n_classifiable": [9]})
    rem, rep = er.removals(d, exp, table, bd, "even")
    r0 = rep.iloc[1]
    days = [x for x in d.index if r0["first"] <= x <= r0["last"]]
    assert len(days) == r0["n_days"] == 5
    gap = d["cl2"] - d["cl1"]
    assert rem.loc[days].to_numpy() == pytest.approx((gap.loc[days] / 5).to_numpy())
    between = rem[(rem.index > r0["last"]) & (rem.index < rep.iloc[2]["first"])]
    assert len(between) > 5 and (between == 0).all()


def test_stress_variants_move_each_roll_total_to_the_first_or_last_day() -> None:
    d, exp, bd = _world()
    table = pd.DataFrame({"year": [2015], "start_bd": [6], "end_bd": [2],
                          "source": ["x"], "n_classifiable": [9]})
    ev, rep = er.removals(d, exp, table, bd, "even")
    fi, _ = er.removals(d, exp, table, bd, "first_day")
    la, _ = er.removals(d, exp, table, bd, "last_day")
    assert fi.sum() == pytest.approx(ev.sum()) == pytest.approx(la.sum())
    r = rep.iloc[1]
    assert fi[r["first"]] == pytest.approx(ev[(ev.index >= r["first"])
                                              & (ev.index <= r["last"])].sum())
    assert la[r["last"]] == pytest.approx(fi[r["first"]])
    with pytest.raises(ValueError):
        er.removals(d, exp, table, bd, "middle")


def test_window_past_the_data_removes_only_its_share_so_far() -> None:
    d, exp, bd = _world()
    table = pd.DataFrame({"year": [2015], "start_bd": [6], "end_bd": [2],
                          "source": ["x"], "n_classifiable": [9]})
    b = exp[3]
    k = list(bd.date).index(b)
    cut = list(bd.date)[k - 4]                               # 3 of 5 window days present
    rem, rep = er.removals(d[d.index <= cut], exp, table, bd, "even")
    last = rep[rep.expiry == b].iloc[0]
    assert not last["complete"] and last["n_days"] == 5
    assert rem[rem.index > list(bd.date)[k - 7]].sum() == pytest.approx(3 * 5.0 / 5)


def test_year_report_flags_differences_above_10_percent() -> None:
    rep = pd.DataFrame({"year": [2015, 2016], "removed_atr": [1.09, 1.2],
                        "raw_gap_atr": [1.0, 1.0]})
    y = er.year_report(rep)
    assert not y.loc[2015, "flag"] and y.loc[2016, "flag"]


def test_engine_offsets_from_removed_back_adjust() -> None:
    from tradealgo.s2.rolls import offsets_from_removed
    days = pd.Series(pd.bdate_range("2016-01-04", periods=5).date)
    rem = pd.Series([0.0, 2.0, 0.0, 3.0, 0.0], index=list(days))
    assert list(offsets_from_removed(rem, days)) == [5.0, 3.0, 3.0, 0.0, 0.0]
