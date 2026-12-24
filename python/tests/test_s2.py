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
