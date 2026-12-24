"""Study 2 tools (Addendum B): financing nights, MFE/MAE convention, holdout guard on the D1
store, DSR required Sharpe and the Sharpe CI."""

from __future__ import annotations

from datetime import date, timedelta

import numpy as np
import pandas as pd
import pytest

from tradealgo.s2 import data as s2data
from tradealgo.s2.excursions import excursions
from tradealgo.s2.financing import financing_nights
from tradealgo.s2.stats import dsr_from_moments, required_sharpe, sharpe_ci
from tradealgo.studies import StudyBlockedError, load_study
from tradealgo.validation.scorecard import deflated_sharpe

# 2024-01-01 is a Monday.
MON, TUE, WED, THU, FRI = (date(2024, 1, 1) + timedelta(days=i) for i in range(5))
NEXT_MON = date(2024, 1, 8)


# --- financing nights (B3) --------------------------------------------------------------------
@pytest.mark.parametrize(("entry", "exit_", "triple", "nights"), [
    (MON, TUE, "Wed", 1),            # one rollover (end of Mon)
    (MON, THU, "Wed", 5),            # Mon 1 + Tue 1 + Wed 3 (FX/metals triple)
    (MON, THU, "Fri", 3),            # index/energy: no triple inside
    (FRI, NEXT_MON, "Fri", 3),       # weekend over a Friday triple
    (FRI, NEXT_MON, "Wed", 1),       # Wed-triple symbol: weekend already paid on Wednesday
    (MON, NEXT_MON, "Fri", 7),       # a full week = 7 calendar nights
    (MON, NEXT_MON, "Wed", 7),
])
def test_financing_nights(entry, exit_, triple, nights) -> None:
    assert financing_nights(entry, exit_, triple) == nights


def test_financing_weekday_holiday_is_charged() -> None:
    # Market closed on Wed (holiday): entry Tue, exit Thu still pays the Tue and Wed rollovers.
    assert financing_nights(TUE, THU, "Fri") == 2


def test_financing_rejects_same_day() -> None:
    with pytest.raises(ValueError):
        financing_nights(MON, MON, "Fri")


# --- MFE / MAE (B4) ----------------------------------------------------------------------------
@pytest.fixture
def bars() -> pd.DataFrame:
    #          entry day      held         exit day (fill at its open; high/low excluded)
    return pd.DataFrame({"open": [100.0, 103.0, 101.0],
                         "high": [104.0, 106.0, 150.0],
                         "low": [98.0, 102.0, 50.0]})


def test_excursions_long_exclude_exit_day_range(bars) -> None:
    e = excursions(bars, 0, 2, +1, stop_dist=2.0)
    assert e["mfe_r"] == pytest.approx((106 - 100) / 2)     # not 150 (exit-day high)
    assert e["mae_r"] == pytest.approx((98 - 100) / 2)      # not 50 (exit-day low)
    assert e["exit_excursion_r"] == pytest.approx((101 - 100) / 2)


def test_excursions_short_mirror(bars) -> None:
    e = excursions(bars, 0, 2, -1, stop_dist=2.0)
    assert e["mfe_r"] == pytest.approx((100 - 98) / 2)
    assert e["mae_r"] == pytest.approx((100 - 106) / 2)
    assert e["exit_excursion_r"] == pytest.approx((100 - 101) / 2)


def test_excursions_include_exit_fill_price() -> None:
    # Gap at the exit open beyond every earlier extreme: the fill price counts.
    b = pd.DataFrame({"open": [100.0, 99.0, 90.0], "high": [101.0, 100.0, 95.0],
                      "low": [99.0, 98.0, 80.0]})
    e = excursions(b, 0, 2, +1, stop_dist=2.0)
    assert e["mae_r"] == pytest.approx((90 - 100) / 2)       # exit fill, below every low
    assert e["exit_excursion_r"] == pytest.approx(-5.0)        # a loss beyond -1R is possible


def test_excursions_entry_day_full_range_counts(bars) -> None:
    e = excursions(bars, 0, 1, +1, stop_dist=1.0)            # one day held
    assert e["mfe_r"] == pytest.approx(4.0) and e["mae_r"] == pytest.approx(-2.0)


# --- holdout guard on the D1 store (B5) --------------------------------------------------------
@pytest.fixture
def store(tmp_path) -> tuple:
    days = pd.date_range("2024-12-20", "2026-12-20", freq="B").date
    df = pd.DataFrame({"day": days, "open": 1.0, "high": 1.0, "low": 1.0, "close": 1.0,
                       "tick_volume": 10, "source": "test"})
    s2data.save_d1("TEST", df, out_dir=tmp_path)
    return tmp_path, df


def test_store_never_keeps_data_after_holdout_end(store) -> None:
    d = pd.read_parquet(store[0] / "TEST.parquet")
    assert pd.to_datetime(d["day"]).max().date() <= date(2026, 11, 30)


def test_load_returns_pre_holdout_only(store) -> None:
    d = s2data.load_d1("TEST", load_study("s2"), src_dir=store[0])
    assert max(d["day"]) <= date(2024, 12, 31) and len(d) > 0


def test_holdout_load_refused_while_blocked(store) -> None:
    with pytest.raises(StudyBlockedError):
        s2data.load_d1("TEST", load_study("s2"), holdout=True, src_dir=store[0])


def test_holdout_counts_are_counts_only(store) -> None:
    c = s2data.holdout_counts("TEST", src_dir=store[0])
    assert set(c) == {"n_bars", "duplicate_days", "gaps_over_4d"}
    assert all(isinstance(v, int) for v in c.values()) and c["n_bars"] > 400


# --- DSR required Sharpe and Sharpe CI ---------------------------------------------------------
def test_required_sharpe_hits_target() -> None:
    sr = required_sharpe(4, 0.15 ** 2, 12)
    assert dsr_from_moments(sr, 4, 0.15 ** 2, 12) == pytest.approx(0.95, abs=1e-6)
    assert required_sharpe(84, 0.15 ** 2, 12) > sr          # more trials, higher bar


def test_dsr_matches_scorecard_on_a_series() -> None:
    rng = np.random.default_rng(1)
    r = rng.normal(0.0004, 0.01, 3024)
    sc = deflated_sharpe(r, 4, 0.15 ** 2 / 252)
    mine = dsr_from_moments(sc["sr_daily"] * np.sqrt(252), 4, 0.15 ** 2, 3024 / 252,
                            sc["skew"], sc["kurtosis"])
    assert mine == pytest.approx(sc["dsr"], abs=1e-9)


def test_sharpe_ci_matches_stated_check() -> None:
    sr, lo, hi = sharpe_ci(0.0, 12 * 252, 0.0, 3.0, 252)
    assert sr == 0.0 and hi == pytest.approx(0.566, abs=1e-3) and lo == pytest.approx(-hi)


# --- repair rule R1: Sunday-bar fold ----------------------------------------------------------
def _bar(day, o, h, lo, c, v):
    return {"day": day, "open": o, "high": h, "low": lo, "close": c, "tick_volume": v,
            "source": "t"}


def test_fold_merges_sunday_into_next_day() -> None:
    fri, sun, mon, tue = (date(2015, 1, 2), date(2015, 1, 4), date(2015, 1, 5),
                          date(2015, 1, 6))
    d = pd.DataFrame([_bar(fri, 10, 11, 9, 10.5, 100), _bar(sun, 10.6, 12, 10.4, 10.8, 5),
                      _bar(mon, 10.8, 11.5, 8.0, 11.0, 90), _bar(tue, 11, 11.2, 10.9, 11.1, 80)])
    out = s2data.fold_sunday_bars(d)
    assert list(out["day"]) == [fri, mon, tue]
    m = out.iloc[1]
    assert (m["open"], m["high"], m["low"], m["close"], m["tick_volume"]) == (
        10.6, 12, 8.0, 11.0, 95)
    assert len(d) == 4                                       # input untouched


def test_fold_leaves_trailing_sunday_and_saturday() -> None:
    sat, sun = date(2015, 1, 3), date(2015, 1, 4)
    d = pd.DataFrame([_bar(date(2015, 1, 2), 1, 1, 1, 1, 1), _bar(sat, 1, 1, 1, 1, 1),
                      _bar(sun, 1, 1, 1, 1, 1)])
    out = s2data.fold_sunday_bars(d)
    assert list(out["day"]) == list(d["day"])


def test_loader_folds_but_raw_store_is_untouched(tmp_path) -> None:
    days = [date(2015, 1, 2), date(2015, 1, 4), date(2015, 1, 5)]
    df = pd.DataFrame([_bar(x, 1.0, 2.0, 0.5, 1.5, 10) for x in days])
    s2data.save_d1("F", df, out_dir=tmp_path)
    folded = s2data.load_d1("F", load_study("s2"), src_dir=tmp_path)
    raw = s2data.load_d1("F", load_study("s2"), src_dir=tmp_path, fold=False)
    assert len(folded) == 2 and len(raw) == 3
    assert len(pd.read_parquet(tmp_path / "F.parquet")) == 3


# --- C5: real close times, no cross-market or conversion lookahead ----------------------------
from tradealgo.s2.timing import (  # noqa: E402
    LookaheadError,
    check_point_in_time,
    known_at,
    real_close_utc,
)


def test_real_close_old_and_new_convention() -> None:
    cfg = load_study("s2")
    days = pd.Series(pd.to_datetime(["2018-03-09", "2018-03-12"]))
    c = real_close_utc("US500", days, cfg)
    assert c.iloc[0] == pd.Timestamp("2018-03-10 00:00", tz="UTC")      # old: 00:00 UTC
    assert c.iloc[1] == pd.Timestamp("2018-03-12 21:00", tz="UTC")      # 17:00 NY (EDT)
    g = real_close_utc("XAUUSD", days, cfg)
    assert g.iloc[0] == pd.Timestamp("2018-03-09 22:00", tz="UTC")      # 17:00 NY (EST)


def _frame(name, days, cfg):
    d = pd.Series(pd.to_datetime(days))
    return pd.DataFrame({"day": d, "close": range(len(d)),
                         "close_utc": real_close_utc(name, d, cfg)})


def test_decision_never_sees_a_later_closing_bar() -> None:
    cfg = load_study("s2")
    days = ["2015-06-01", "2015-06-02", "2015-06-03"]
    frames = {"US500": _frame("US500", days, cfg),       # old bars: close 00:00 UTC next day
              "XAUUSD": _frame("XAUUSD", days, cfg),
              "AUDUSD": _frame("AUDUSD", days, cfg)}     # conversion rate
    t = frames["XAUUSD"]["close_utc"].iloc[1]             # gold's decision, 2015-06-02 17:00 NY
    seen = known_at(frames, t)
    assert seen["XAUUSD"]["day"] == pd.Timestamp("2015-06-02")
    assert seen["AUDUSD"]["day"] == pd.Timestamp("2015-06-02")
    assert seen["US500"]["day"] == pd.Timestamp("2015-06-01")   # 06-02 bar closes 3-4 h later
    check_point_in_time({k: v["close_utc"] for k, v in seen.items()}, t)


def test_check_fails_if_another_markets_later_bar_is_used() -> None:
    cfg = load_study("s2")
    days = ["2015-06-01", "2015-06-02"]
    us = _frame("US500", days, cfg)
    t = _frame("XAUUSD", days, cfg)["close_utc"].iloc[1]
    with pytest.raises(LookaheadError):
        check_point_in_time({"US500": us["close_utc"].iloc[1]}, t)


def test_check_fails_if_a_later_conversion_rate_is_used() -> None:
    cfg = load_study("s2")
    t = real_close_utc("US500", pd.Series(pd.to_datetime(["2015-06-01"])), cfg).iloc[0]
    later_rate = pd.Timestamp("2015-06-01 21:00", tz="UTC") + pd.Timedelta(days=1)
    with pytest.raises(LookaheadError):
        check_point_in_time({"AUDUSD": later_rate}, t)


# --- C2: low-tick verification (P1(b)) ---------------------------------------------------------
from tradealgo.s2.quality import verify_low_tick, yearly_checks  # noqa: E402


def _series(n_days=140, low_tick_at=130, indep_move=0.0, indep_gap=False):
    days = pd.bdate_range("2015-01-01", periods=n_days)
    close = 100 + np.arange(n_days) * 0.1
    d = pd.DataFrame({"day": days.date, "open": close - 0.05, "high": close + 1.0,
                      "low": close - 1.0, "close": close, "tick_volume": 1000})
    d.loc[low_tick_at, "tick_volume"] = 10
    d["close_utc"] = (days + pd.Timedelta(hours=21)).tz_localize("UTC")
    idx, vals = [], []
    for i, t in enumerate(d["close_utc"]):
        m = 5 if indep_gap and i == low_tick_at else 60
        stamps = pd.date_range(t - pd.Timedelta(minutes=m - 1), t, freq="1min")
        c = close[i] + (indep_move if i == low_tick_at else 0.0)
        idx += list(stamps)
        vals += [c] * len(stamps)
    return d, pd.Series(vals, index=pd.DatetimeIndex(idx))


def test_low_tick_bar_verified_when_independent_agrees() -> None:
    d, ind = _series()
    v = verify_low_tick(d, ind)
    assert len(v) == 1 and bool(v["verified"].iloc[0])
    t = yearly_checks(d.drop(columns="close_utc"), frozenset(v.loc[v.verified, "day"]))
    assert t["partial_share"].sum() == 0


def test_low_tick_bar_not_verified_if_move_differs() -> None:
    d, ind = _series(indep_move=1.5)            # ATR = 2.0 -> 0.75 ATR apart
    assert not bool(verify_low_tick(d, ind)["verified"].iloc[0])


def test_low_tick_bar_not_verified_without_full_session() -> None:
    d, ind = _series(indep_gap=True)
    assert not bool(verify_low_tick(d, ind)["verified"].iloc[0])


def test_flat_bar_never_verified() -> None:
    d, ind = _series()
    d.loc[130, ["high", "low"]] = d.loc[130, "close"]
    assert verify_low_tick(d, ind).empty            # not a candidate: high == low stays partial


def test_low_tick_bar_not_verified_when_independent_source_has_no_data() -> None:
    """Regression (2026-12-24): after the independent series ends, 0 >= 0.5 x 0 must not
    count as a full session, and a stale last price must not count as agreement."""
    d, ind = _series()
    # Data ends before mid-year, so the year's median M1 count is 0 and the last price is stale
    # (the stale move alone is only 0.05 ATR from Fusion's, so only the guard can refuse it).
    ind = ind[ind.index < d["close_utc"].iloc[50]]
    assert not bool(verify_low_tick(d, ind)["verified"].iloc[0])


def test_low_tick_move_is_scaled_to_fusion_price() -> None:
    """Independent source on a 10x price level: its move must be compared as a return scaled
    to Fusion's price (unscaled it would be 1.0 vs 0.1 and fail)."""
    d, ind = _series()
    assert bool(verify_low_tick(d, ind * 10)["verified"].iloc[0])


def test_low_tick_uses_atr_at_previous_close() -> None:
    """A huge range on the candidate bar must not widen its own tolerance: with ATR at the
    previous close (2.0) a 1.0 difference is 0.5 ATR, so not verified."""
    d, ind = _series(indep_move=1.0)
    d.loc[130, "high"] = d.loc[130, "close"] + 200
    d.loc[130, "low"] = d.loc[130, "close"] - 200
    assert not bool(verify_low_tick(d, ind)["verified"].iloc[0])


# --- D2/D3: cross-check tools -------------------------------------------------------------------
from tradealgo.s2.crosscheck import (  # noqa: E402
    block_return_corr,
    clean_index_m1,
    close_at,
    range_containment,
)


def _m1(days=30, price=100.0):
    idx = pd.date_range("2018-01-02 14:00", periods=days * 24 * 60, freq="1min", tz="UTC")
    p = np.full(len(idx), price)
    return pd.DataFrame({"open": p, "high": p + 0.1, "low": p - 0.1, "close": p}, index=idx)


def test_clean_removes_spike_bars_and_shifted_days_only() -> None:
    m = _m1()
    m.iloc[100, :] = 300.0                                  # single bad print (>10%)
    day = m.index[m.index.normalize() == m.index[0].normalize() + pd.Timedelta(days=20)]
    m.loc[day, :] = m.loc[day, :] * 3                       # a whole day on another level
    clean, log = clean_index_m1(m)
    assert (clean["high"] < 150).all()
    assert set(log["what"]) == {"bar", "day"}
    assert len(m) - len(clean) == log["n"].sum()


def test_clean_keeps_a_normal_file_intact() -> None:
    m = _m1()
    m["close"] = m["close"] * np.linspace(1.0, 1.3, len(m))          # steady 30% trend
    m["open"] = m["close"]
    m["high"] = m["close"] + 0.1
    m["low"] = m["close"] - 0.1
    clean, log = clean_index_m1(m)
    assert log.empty and len(clean) == len(m)


def test_range_containment_inside_and_outside() -> None:
    days = pd.bdate_range("2018-01-01", periods=120)
    fu = pd.DataFrame({"day": days.date, "open": 100.0, "high": 101.0, "low": 99.0,
                       "close": 100.0,
                       "close_utc": (days + pd.Timedelta(hours=22)).tz_localize("UTC")})
    t = fu["close_utc"].iloc[110] - pd.Timedelta(hours=10)
    m1 = pd.DataFrame({"high": [100.5, 101.9], "low": [99.5, 99.5]},
                      index=pd.DatetimeIndex([t, t + pd.Timedelta(days=1)]))
    out = range_containment(fu, m1)                          # ATR = 2 -> tolerance 0.5
    assert bool(out.loc[110, "inside"]) is True
    assert bool(out.loc[111, "inside"]) is False             # 101.9 > 101 + 0.5
    assert pd.isna(out.loc[50, "inside"])                    # no independent bars: excluded


def test_block_return_corr_non_overlapping() -> None:
    rng = np.random.default_rng(0)
    f = pd.Series(np.exp(np.cumsum(rng.normal(0, 0.01, 401))))
    c, n = block_return_corr(f, f * 1.02)                    # constant offset: corr 1
    assert c == pytest.approx(1.0) and n == 20


def test_m1_close_lookup_uses_only_bars_closed_by_then() -> None:
    """H1: an M1 bar stamped at its opening minute s is known only at s + 1 min. A lookup at
    the real close must not take the bar that opens exactly at the close."""
    idx = pd.date_range("2018-01-02 21:58", periods=4, freq="1min", tz="UTC")  # 21:58 .. 22:01
    s = pd.Series([1.0, 2.0, 3.0, 4.0], index=idx)
    t = pd.Series([pd.Timestamp("2018-01-02 22:00", tz="UTC")])
    vals, pos = close_at(s, t)
    assert vals[0] == 2.0 and pos[0] == 1                    # bar 21:59 closed at 22:00


def test_range_window_counts_the_bar_ending_at_the_close_not_the_one_starting_there() -> None:
    days = pd.bdate_range("2018-01-01", periods=120)
    fu = pd.DataFrame({"day": days.date, "open": 100.0, "high": 101.0, "low": 99.0,
                       "close": 100.0,
                       "close_utc": (days + pd.Timedelta(hours=22)).tz_localize("UTC")})
    c110 = fu["close_utc"].iloc[110]
    m1 = pd.DataFrame({"high": [100.5, 109.0], "low": [99.5, 99.5]},
                      index=pd.DatetimeIndex([c110 - pd.Timedelta(minutes=1), c110]))
    out = range_containment(fu, m1)
    assert bool(out.loc[110, "inside"]) is True              # the spike opens at the close
    assert bool(out.loc[111, "inside"]) is False             # ... so it belongs to bar 111


def test_crosscheck_server_day_is_new_york_17_00() -> None:
    import pandas as pd

    from tradealgo.s2.crosscheck import server_day
    idx = pd.DatetimeIndex(["2015-01-08 21:59", "2015-01-08 22:00", "2015-07-08 20:59",
                            "2015-07-08 21:00"], tz="UTC")       # 16:59/17:00 EST, EDT
    d = [str(x) for x in server_day(idx)]
    assert d == ["2015-01-08", "2015-01-09", "2015-07-08", "2015-07-09"]


def test_fx_loader_stamps_rates_at_their_real_close(monkeypatch) -> None:
    import pandas as pd

    from tradealgo.s2 import load
    from tradealgo.studies import load_study
    days = pd.bdate_range("2015-01-05", periods=5).date
    b = pd.DataFrame({"day": days, "open": 1.0, "high": 1.0, "low": 1.0,
                      "close": [0.70, 0.71, 0.72, 0.73, 0.74]})
    monkeypatch.setattr(load, "load_d1", lambda name, cfg: b.iloc[::-1].copy())   # unsorted
    cfg = load_study("s2")
    fx = load.fx_rates(cfg, ["AUDUSD"])
    want = load.real_close_utc("AUDUSD", pd.Series(days), cfg)
    _, vals, idx = fx._s["AUDUSD"]
    assert list(idx) == list(want)                                  # 17:00 NY, not 00:00 UTC
    assert list(vals) == [0.70, 0.71, 0.72, 0.73, 0.74]
    t = pd.Timestamp(want.iloc[2])
    assert fx.rate("AUDUSD", t) == 0.72
    assert fx.rate("AUDUSD", t - pd.Timedelta(microseconds=1)) == 0.71
    import pytest

    from tradealgo.s2.timing import LookaheadError
    with pytest.raises(LookaheadError):
        fx.rate("AUDUSD", pd.Timestamp(want.iloc[0]) - pd.Timedelta(hours=1))
