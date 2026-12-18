"""OOS metrics and criteria (SUCCESS_CRITERIA §2-§3) on constructed inputs."""

from __future__ import annotations

import math
from statistics import NormalDist

import numpy as np
import pandas as pd
import pytest

from tradealgo.validation import pipeline as pl
from tradealgo.validation import scorecard as sc

VC = pl.load_vcfg()
U = lambda s: pd.Timestamp(s, tz="UTC")  # noqa: E731


def test_mc_drawdown_basics() -> None:
    assert sc.mc_drawdowns(np.full(50, 1.0), 200, 0.1, 0.005, 1).max() == 0.0
    r = np.r_[np.full(10, -1.0), np.full(10, 2.0)]
    dd = sc.mc_drawdowns(r, 2000, 0.0, 0.005, 1)
    worst = 1 - 0.995 ** 10                         # all ten losses in a row
    assert dd.min() > 0 and dd.max() <= worst + 1e-12
    assert sc.mc_drawdowns(np.full(10, -1.0), 5, 0.0, 0.005, 1) == pytest.approx(worst)
    # skipping: with skip 0.5 the average number of kept trades halves -> smaller drawdowns
    assert sc.mc_drawdowns(r, 2000, 0.5, 0.005, 1).mean() < dd.mean()


def test_deflated_sharpe_matches_psr_with_one_trial_and_drops_with_more() -> None:
    rng = np.random.default_rng(3)
    r = rng.normal(0.0004, 0.005, 2600)
    one = sc.deflated_sharpe(r, 1, 0.0)
    sr = r.mean() / r.std(ddof=1)
    z = (r - r.mean()) / r.std(ddof=1)
    g3, g4 = np.mean(z ** 3), np.mean(z ** 4)
    psr = NormalDist().cdf(sr * math.sqrt(len(r) - 1) / math.sqrt(1 - g3 * sr
                                                                  + (g4 - 1) / 4 * sr ** 2))
    assert one["sr0_daily"] == 0 and one["dsr"] == pytest.approx(psr)
    many = sc.deflated_sharpe(r, 90, (0.02) ** 2)
    assert many["sr0_daily"] > 0 and many["dsr"] < one["dsr"]
    # expected max of N standard normals ~ sqrt(2 ln N): sanity of the SR0 formula
    assert 2.0 < many["sr0_daily"] / 0.02 < math.sqrt(2 * math.log(90)) + 0.2


def _d1(close: np.ndarray, start: str = "2015-01-01") -> pd.DataFrame:
    idx = pd.date_range(start, periods=len(close), freq="B", tz="UTC") + pd.Timedelta(hours=22)
    c = pd.Series(close, index=idx)
    return pd.DataFrame({"open": c.shift(1).fillna(c.iloc[0]), "high": c * 1.001,
                         "low": c * 0.999, "close": c, "close_time": idx + pd.Timedelta(days=1)},
                        index=idx)


def test_regime_labels_trend_range_and_dates() -> None:
    n = 600
    rng = np.random.default_rng(0)
    trend = np.linspace(1.0, 1.6, n // 2) + rng.normal(0, 0.00005, n // 2)
    chop = 1.6 + 0.01 * np.sin(np.arange(n // 2)) + rng.normal(0, 0.001, n // 2)
    d1 = _d1(np.r_[trend, chop])
    t_trend = d1["close_time"].iloc[250]
    er = sc.efficiency_ratio(d1["close"], 60).to_numpy()
    t_chop = d1["close_time"].iloc[360 + int(np.nanargmin(er[360:]))]   # calmest chop day
    trades = pd.DataFrame({"instrument": ["X", "X", "X"],
                           "entry_time": [t_trend, t_chop, U("2020-03-02 10:00")]})
    lab = sc.regime_labels(trades, {"X": d1}, VC["regimes"])
    assert lab.loc[0, "trending"] and not lab.loc[0, "ranging"]
    assert lab.loc[1, "ranging"] and not lab.loc[1, "trending"]
    assert lab.loc[2, "covid_shock"] and not lab.loc[0, "covid_shock"]
    edge = pd.DataFrame({"instrument": ["X", "X"],
                         "entry_time": [U("2022-12-31 23:59"), U("2023-01-01 00:00")]})
    lab = sc.regime_labels(edge, {"X": d1}, VC["regimes"])
    assert lab["rate_hikes_2022"].tolist() == [True, False]


def test_exposure_merges_overlaps() -> None:
    t = pd.DataFrame({"entry_time": [U("2020-01-01"), U("2020-01-02"), U("2020-01-06")],
                      "exit_time": [U("2020-01-03"), U("2020-01-04"), U("2020-01-07")]})
    assert sc.exposure(t, U("2020-01-01"), U("2020-01-11")) == pytest.approx(0.4)


def _trades(rs: dict[str, list[float]]) -> pd.DataFrame:
    rows = []
    for inst, xs in rs.items():
        for i, r in enumerate(xs):
            rows.append({"instrument": inst, "r": r, "net_aud": 25.0 * r,
                         "entry_time": U("2016-01-04") + pd.Timedelta(days=3 * i),
                         "exit_time": U("2016-01-05") + pd.Timedelta(days=3 * i)})
    return pd.DataFrame(rows)


def _crit(t: pd.DataFrame, **kw):
    eq = pd.Series(5000 + np.cumsum(np.r_[0, t["net_aud"].to_numpy()]),
                   index=pd.date_range("2016-01-04", periods=len(t) + 1, freq="D", tz="UTC"))
    reg = pd.DataFrame({k: [True] * len(t) for k in ("a", "b", "c", "d", "e")}, index=t.index)
    args = {"trades": t, "equity": eq, "start": eq.index[0], "end": eq.index[-1],
            "instruments": sorted(t.instrument.unique()), "regimes": reg,
            "mc_dd": np.full(10, 0.1), "stress_pf": 1.1, "dsr": {"dsr": 0.97},
            "random_p": 0.05, "wfe": {"passed": True}, "crit": VC["criteria"]}
    return {c["n"]: c for c in sc.criteria(**(args | kw))}


def test_criteria_pass_and_each_failure() -> None:
    good = _trades({i: [1.0, -1.0, 1.5, -0.5] * 10 for i in ("A", "B", "C", "D", "E")})
    c = _crit(good)
    assert all(v["passed"] for v in c.values()), {k: v["value"] for k, v in c.items()}
    # 29 trades on one instrument fails criterion 1
    t = pd.concat([good[good.instrument != "E"], good[good.instrument == "E"].iloc[:29]])
    assert not _crit(t.reset_index(drop=True))[1]["passed"]
    # only 2 of 5 instruments positive fails breadth
    bad = good.copy()
    bad.loc[bad.instrument.isin(["C", "D", "E"]), "r"] = -0.2
    assert not _crit(bad)[4]["passed"]
    # a regime with fewer than 20 trades does not pass
    reg = pd.DataFrame({k: [False] * len(good) for k in ("a", "b", "c", "d", "e")})
    reg.loc[:18, ["a", "b", "c"]] = True
    assert _crit(good, regimes=reg)[4]["value"]["regimes_positive"] == 0
    assert not _crit(good, stress_pf=1.0)[5]["passed"]          # strict >
    assert not _crit(good, dsr={"dsr": 0.949})[6]["passed"]
    assert not _crit(good, random_p=10.0)[7]["passed"]
    assert not _crit(good, mc_dd=np.full(10, 0.25))[3]["passed"]  # strict <


def test_report_metrics_basic() -> None:
    t = _trades({"A": [2.0, -1.0, -1.0, 3.0]})
    eq = pd.Series([5000, 5050, 5025, 5000, 5075],
                   index=pd.DatetimeIndex([U("2016-01-04 22:00"), U("2016-01-05 22:00"),
                                           U("2016-01-06 22:00"), U("2016-01-07 22:00"),
                                           U("2016-01-08 22:00")]))
    m = sc.report_metrics(t, eq, eq.index[0], eq.index[-1])
    assert m["trades"] == 4 and m["win_rate"] == 0.5 and m["longest_losing_streak"] == 2
    assert m["expectancy_r"] == pytest.approx(0.75)
    assert m["max_drawdown"] == pytest.approx(50 / 5050)


def test_mc_permutes_the_order() -> None:
    """Gate review: ordered wins then losses; without permutation every run is identical."""
    r = np.r_[np.full(10, 1.0), np.full(10, -1.0)]
    dd = sc.mc_drawdowns(r, 500, 0.0, 0.005, 1)
    assert dd.std() > 0 and dd.min() < 1 - 0.995 ** 10
