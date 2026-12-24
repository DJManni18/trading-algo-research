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


# ---- third (fresh) blind round: tests for its misses (I5) ----------------------------------------
def _exact_cycle(sign=1.0):
    """One roll cycle with exact weights: w = 0 until 9 bd before expiry, then 0.25 (8 bd),
    0.5 (7), 0.75 (6), 1 (<= 5). C1 = 50, C2 = 50 + 4 x sign, ATR 1."""
    d, exp, bd = _world()
    b = exp[3]
    days = [x for x in d.index if exp[2] < x <= b]
    w_by_k = {8: 0.25, 7: 0.5, 6: 0.75}
    for x in days:
        k = er._bdays_before(x, b, bd)
        w = 0.0 if k > 8 else w_by_k.get(k, 1.0)
        d.loc[x, ["cl1", "cl2", "close"]] = [50.0, 50.0 + 4 * sign, 50.0 + 4 * sign * w]
    return d, exp, bd, b


@pytest.mark.parametrize("sign", [1.0, -1.0])
def test_window_bounds_strict_start_and_negative_gaps(sign) -> None:
    d, exp, bd, b = _exact_cycle(sign)
    cyc = er.measure(d, exp, bd, PRM).set_index("expiry")
    row = cyc.loc[b]
    assert row.classifiable                                    # backwardation too
    assert (row.start_bd, row.end_bd) == (7, 6)                # w = 0.25 is not > 0.25


def test_business_days_before_expiry_counting() -> None:
    bd = er.business_days(2015, 2016)
    e = bd[30].date()
    assert er._bdays_before(e, e, bd) == 0
    assert er._bdays_before(bd[29].date(), e, bd) == 1
    assert er._bdays_before(bd[25].date(), e, bd) == 5


def test_window_table_exactly_four_rolls_and_fractional_medians() -> None:
    cyc = pd.DataFrame({"year": [2015] * 4, "classifiable": True,
                        "start_bd": [12, 12, 13, 13], "end_bd": [5, 5, 6, 6]})
    t = er.window_table(cyc, "XTIUSD", [2015], PRM).set_index("year")
    assert t.loc[2015, "source"] == "year median"              # 4 rolls is enough
    assert (t.loc[2015, "start_bd"], t.loc[2015, "end_bd"]) == (13, 5)   # 12.5 -> 13, 5.5 -> 5


def test_each_window_day_removes_its_own_gap() -> None:
    d, exp, bd = _world()
    table = pd.DataFrame({"year": [2015], "start_bd": [6], "end_bd": [2],
                          "source": ["x"], "n_classifiable": [9]})
    _, rep = er.removals(d, exp, table, bd, "even")
    r0 = rep.iloc[1]
    days = [x for x in d.index if r0["first"] <= x <= r0["last"]]
    d.loc[days[1], "cl2"] += 1.0                               # gap 6 on day 2 only
    rem, _ = er.removals(d, exp, table, bd, "even")
    assert rem[days[1]] == pytest.approx(6.0 / 5)
    assert rem[days[0]] == pytest.approx(5.0 / 5) and rem[days[-1]] == pytest.approx(5.0 / 5)


def test_frame_atr_is_at_the_previous_close_and_settlements_forward_filled() -> None:
    from datetime import date

    from tradealgo.strategy.indicators import atr
    rng = np.random.default_rng(1)
    days = pd.bdate_range("2015-01-02", periods=150).date
    c = 50 + np.cumsum(rng.normal(0, 1, 150))
    f = pd.DataFrame({"day": days, "open": c, "high": c + 1 + rng.random(150),
                      "low": c - 1 - rng.random(150), "close": c})
    s1 = pd.Series(c - 1, index=list(days)).drop(days[120])   # settlement missing on day 120
    s2 = pd.Series(c + 1, index=list(days))
    d = er.frame(f, s1, s2, date(2030, 1, 1))
    want = atr(f["high"], f["low"], f["close"], 100).shift(1).to_numpy()
    np.testing.assert_allclose(d["atr_prev"].to_numpy(), want, equal_nan=True)
    assert d.loc[days[120], "cl1"] == pytest.approx(c[119] - 1)   # previous, not next


def test_year_report_flags_removed_below_raw_too() -> None:
    rep = pd.DataFrame({"year": [2015], "removed_atr": [0.85], "raw_gap_atr": [1.0]})
    assert er.year_report(rep).loc[2015, "flag"]


def test_loader_cuts_energy_at_its_end_date_inclusive_and_passes_the_roll_variant(
        monkeypatch) -> None:
    from datetime import date

    from tradealgo.s2 import load
    from tradealgo.s2.specs import Market, load_strategy
    days = pd.bdate_range("2024-03-01", "2024-04-30").date
    b = pd.DataFrame({"day": days, "open": 1.0, "high": 1.1, "low": 0.9, "close": 1.0})
    seen = {}

    def fake_offsets(name, bars, variant):
        seen["variant"], seen["last"] = variant, bars["day"].iloc[-1]
        return pd.Series(0.0, index=range(len(bars)))

    monkeypatch.setattr(load, "load_d1", lambda name, cfg: b.copy())
    monkeypatch.setattr(load, "real_close_utc", lambda name, d, cfg: pd.Series(
        pd.to_datetime(d).dt.tz_localize("UTC") + pd.Timedelta(hours=21)))
    monkeypatch.setattr(load, "eia_offsets", fake_offsets)
    mkt = Market(name="XTIUSD", symbol="XTIUSD", kind="commodity", sector="energy",
                 cluster="energy", open_hour_ny=[18], quote_ccy="USD", contract_size=100,
                 volume_min=0.01, volume_step=0.01, point=0.01, triple_weekday=5)
    strat = load_strategy().model_copy(update={"warmup_bars": 5})
    out = load.market_bars(None, strat, {"XTIUSD": mkt}, roll_variant="last_day")
    assert out["XTIUSD"].bars["day"].iloc[-1] == date(2024, 4, 5)   # inclusive
    assert seen == {"variant": "last_day", "last": date(2024, 4, 5)}


@pytest.mark.parametrize("variant", ["even", "first_day", "last_day"])
def test_eia_offsets_passes_the_variant_to_removals(monkeypatch, variant) -> None:
    from tradealgo.s2 import load
    days = pd.Series(pd.bdate_range("2016-01-04", periods=3).date)
    seen = {}
    monkeypatch.setattr(load, "eia_roll_parts", lambda name, bars: {
        "d": None, "exp": None, "table": None, "bd": None})

    def fake_removals(d, exp, table, bd, v="even"):
        seen["v"] = v
        return pd.Series([0.0, 1.0, 0.0], index=list(days)), pd.DataFrame()

    monkeypatch.setattr(er, "removals", fake_removals)
    off = load.eia_offsets("XNGUSD", pd.DataFrame({"day": days}), variant)   # J4: oil differs
    assert seen["v"] == variant and list(off) == [1.0, 0.0, 0.0]


# ---- own mutation sweep before the final blind round (I5) ----------------------------------------
def test_expiry_rules_known_contract_dates() -> None:
    from datetime import date
    bd = er.business_days(2015, 2016)
    cl = set(er.expiries("XTIUSD", bd, 2015, 2015))
    assert date(2015, 1, 20) in cl          # CLG15: 25th a Sunday -> Fri 23rd -> 3 bd before
    assert date(2015, 3, 20) in cl          # CLK15: 25th a Wednesday -> 3 bd before
    ng = set(er.expiries("XNGUSD", bd, 2015, 2015))
    assert date(2015, 1, 28) in ng          # NGG15: third-last bd of January
    assert date(2015, 4, 28) in ng          # NGK15: May 1 is a Friday, not counted


def test_business_days_drop_holidays_in_the_last_year_too() -> None:
    bd = er.business_days(2015, 2016)
    assert pd.Timestamp("2016-12-26") not in bd and pd.Timestamp("2015-12-25") not in bd
    assert pd.Timestamp("2016-12-27") in bd


def test_frame_keeps_the_end_day() -> None:
    from datetime import date
    days = pd.bdate_range("2015-01-02", periods=120).date
    f = pd.DataFrame({"day": days, "open": 1.0, "high": 1.1, "low": 0.9, "close": 1.0})
    s = pd.Series(np.arange(120, dtype=float), index=list(days))
    d = er.frame(f, s, s, days[110])
    assert d.index[-1] == days[110] and d.loc[days[110], "cl1"] == 110.0   # end day's own
    assert isinstance(days[110], date)


def _set_cycle(d, exp, bd, b, w_by_k):
    for x in [x for x in d.index if exp[2] < x <= b]:
        k = er._bdays_before(x, b, bd)
        w = w_by_k(k)
        d.loc[x, ["cl1", "cl2", "close"]] = [50.0, 54.0, 50.0 + 4 * w]


def test_roll_classification_jump_blend_and_expiry_day() -> None:
    d, exp, bd, b = _exact_cycle()                              # one mid day (0.5) between
    row = er.measure(d, exp, bd, PRM).set_index("expiry").loc[b]
    assert row.kind == "jump"
    _set_cycle(d, exp, bd, b, lambda k: 0.0 if k > 6 else {6: 0.4, 5: 0.6}.get(k, 1.0))
    row = er.measure(d, exp, bd, PRM).set_index("expiry").loc[b]
    assert row.kind == "blend" and (row.start_bd, row.end_bd) == (6, 4)
    _set_cycle(d, exp, bd, b, lambda k: 0.0 if k > 0 else 1.0)  # switch on the expiry day
    row = er.measure(d, exp, bd, PRM).set_index("expiry").loc[b]
    assert row.classifiable and row.kind == "jump" and (row.start_bd, row.end_bd) == (0, 0)


def test_report_raw_gap_is_the_window_last_day_and_complete_flag() -> None:
    d, exp, bd = _world()
    table = pd.DataFrame({"year": [2015], "start_bd": [6], "end_bd": [2],
                          "source": ["x"], "n_classifiable": [9]})
    _, rep = er.removals(d, exp, table, bd, "even")
    r0 = rep.iloc[1]
    days = [x for x in d.index if r0["first"] <= x <= r0["last"]]
    d.loc[days[-1], "cl2"] += 2.0                               # last day gap 7
    d.loc[days[-2], "atr_prev"] = 3.0
    _, rep = er.removals(d, exp, table, bd, "even")
    assert rep.iloc[1]["raw_gap_atr"] == pytest.approx(7.0)
    assert rep["complete"].all()
    cut = d[d.index <= r0["last"]]                              # data ends on a window's last day
    _, rep2 = er.removals(cut, exp, table, bd, "even")
    assert rep2.iloc[-1]["complete"] and rep2.iloc[-1]["n_days"] == 5


def test_year_report_diff_sign_with_negative_raw_gap() -> None:
    rep = pd.DataFrame({"year": [2015], "removed_atr": [-1.2], "raw_gap_atr": [-1.0]})
    y = er.year_report(rep)
    assert y.loc[2015, "diff_pct"] == pytest.approx(-0.2) and y.loc[2015, "flag"]


def test_loader_warmup_first_entry_day_and_jpn225_start(monkeypatch) -> None:
    from datetime import date

    from tradealgo.s2 import load
    from tradealgo.s2.specs import Market, load_strategy
    days = pd.bdate_range("2014-11-03", "2015-12-31").date
    b = pd.DataFrame({"day": days, "open": 1.0, "high": 1.1, "low": 0.9, "close": 1.0})
    monkeypatch.setattr(load, "load_d1", lambda name, cfg: b.copy())
    monkeypatch.setattr(load, "real_close_utc", lambda name, d, cfg: pd.Series(
        pd.to_datetime(d).dt.tz_localize("UTC") + pd.Timedelta(hours=21)))

    def mk(n):
        return Market(name=n, symbol=n, kind="index", sector="indices", cluster="equity",
                      open_hour_ny=[18], quote_ccy="USD", contract_size=1, volume_min=0.01,
                      volume_step=0.01, point=0.01, triple_weekday=5)

    strat = load_strategy().model_copy(update={
        "warmup_bars": 10, "test_start": "2014-11-05",
        "jpn225_start": {"data_from": "2015-01-01", "warmup_bars": 3}})
    out = load.market_bars(None, strat, {"US500": mk("US500"), "JPN225": mk("JPN225")})
    assert out["US500"].first_entry_day == days[10]                 # later than test start
    j = out["JPN225"].bars
    assert j["day"].iloc[0] == date(2015, 1, 1)                      # data_from inclusive
    assert out["JPN225"].first_entry_day == j["day"].iloc[3]
    s2 = strat.model_copy(update={"test_start": "2015-06-01"})
    assert load.market_bars(None, s2, {"US500": mk("US500")})["US500"].first_entry_day == \
        date(2015, 6, 1)                                             # test start when later
    short = strat.model_copy(update={"warmup_bars": len(days)})
    assert load.market_bars(None, short, {"US500": mk("US500")})["US500"].first_entry_day \
        is None


# ---- J4: oil stress versions at fixed days before expiry -----------------------------------------
def test_oil_stress_days_and_amounts() -> None:
    d, exp, bd = _world()
    prm = {"early_bd": 17, "late_bd": 1, "late_override": {}}
    bdl = list(bd.date)
    for variant, back in (("first_day", 17), ("last_day", 1)):
        rem, rep = er.stress_removals(d, exp, bd, variant, prm)
        r = rep.set_index("expiry").loc[exp[3]]
        k = bdl.index(exp[3])
        assert r["day"] == bdl[k - back]
        gap = d.loc[r["day"], "cl2"] - d.loc[r["day"], "cl1"]
        assert rem[r["day"]] == pytest.approx(gap)                 # that day's whole gap
        assert (rem[(rem.index > exp[2]) & (rem.index <= exp[3])] != 0).sum() == 1
    with pytest.raises(ValueError):
        er.stress_removals(d, exp, bd, "even", prm)


def test_oil_stress_late_override_and_no_negative_print() -> None:
    d, exp, bd = _world()
    b = exp[3]
    bdl = list(bd.date)
    k = bdl.index(b)
    d.loc[bdl[k - 1], "cl1"] = -37.63                              # an expiry-eve print
    over = bdl[k - 5]
    prm = {"early_bd": 17, "late_bd": 1, "late_override": {str(b): str(over)}}
    rem, rep = er.stress_removals(d, exp, bd, "last_day", prm)
    r = rep.set_index("expiry").loc[b]
    assert r["day"] == over and rem[bdl[k - 1]] == 0.0
    assert rem[over] == pytest.approx(d.loc[over, "cl2"] - d.loc[over, "cl1"])


def test_loader_uses_oil_stress_only_for_xtiusd_stress_variants(monkeypatch) -> None:
    from tradealgo.s2 import load
    days = pd.Series(pd.bdate_range("2016-01-04", periods=3).date)
    calls = []
    monkeypatch.setattr(load, "eia_roll_parts", lambda name, bars: {
        "d": None, "exp": None, "table": None, "bd": None})
    z = (pd.Series([0.0, 1.0, 0.0], index=list(days)), pd.DataFrame())
    monkeypatch.setattr(er, "removals", lambda *a, **k: calls.append("window") or z)
    monkeypatch.setattr(er, "stress_removals", lambda *a, **k: calls.append(("fixed", a[3])) or z)
    bars = pd.DataFrame({"day": days})
    load.eia_offsets("XTIUSD", bars, "first_day")
    load.eia_offsets("XTIUSD", bars, "last_day")
    load.eia_offsets("XTIUSD", bars, "even")
    load.eia_offsets("XNGUSD", bars, "last_day")
    assert calls == [("fixed", "first_day"), ("fixed", "last_day"), "window", "window"]


def test_rolls_config_may_2020_late_day() -> None:
    from tradealgo.s2.rolls import load_params
    o = load_params()["eia"]["oil_stress"]
    assert (o["early_bd"], o["late_bd"]) == (17, 1)
    assert o["late_override"] == {"2020-04-21": "2020-04-08"}   # Addendum L1


def test_frame_keeps_fusion_days_missing_from_both_eia_series() -> None:
    from datetime import date
    days = pd.bdate_range("2015-01-02", periods=130).date
    f = pd.DataFrame({"day": days, "open": 1.0, "high": 1.1, "low": 0.9, "close": 1.0})
    s = pd.Series(np.arange(130, dtype=float), index=list(days)).drop(days[[120, 121]])
    d = er.frame(f, s, s + 1, date(2030, 1, 1))
    assert len(d) == 130 and d.loc[days[121], "cl1"] == 119.0 and d.loc[days[121], "cl2"] == 120.0
