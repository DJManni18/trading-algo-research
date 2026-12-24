"""Addendum N3: the finite-and-range check of the real cost config (outside the hash).
Synthetic configs only."""

from __future__ import annotations

import math
import sys
from pathlib import Path

import pytest
import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "studies" / "s2_daily" / "verify"))
import cost_sanity as S  # noqa: N812
from test_s2_costs_m2 import MKTS, PTS, bench_csv, good_cfg

REF = {"A": 2000.0, "B": 1000.0}


def run(tmp_path, cfg, spreads=None):
    bench_csv(tmp_path / "usd.csv")
    p = tmp_path / "costs.yaml"
    p.write_text(yaml.safe_dump(cfg), "utf-8")
    return S.check(p, MKTS, points=PTS, ref_price=REF,
                   spreads_p90={"B": 30.0} if spreads is None else spreads, root=tmp_path)


def test_a_sensible_config_passes(tmp_path) -> None:
    assert run(tmp_path, good_cfg()) == []


def test_missing_config_fails(tmp_path) -> None:
    assert "no cost config" in S.check(tmp_path / "none.yaml", MKTS, points=PTS,
                                       ref_price=REF)[0]


def test_infinite_value_is_reported_independently_of_the_loader(tmp_path) -> None:
    cfg = good_cfg()
    cfg["markets"]["B"]["commission"]["value"] = math.inf
    probs = run(tmp_path, cfg)
    assert any("non-finite" in p for p in probs if "loader" not in p)
    assert any("frozen loader refused" in p for p in probs)
    assert S.nonfinite({"a": [1.0, {"b": -math.inf}], "c": math.nan}) == [
        "a[1].b: non-finite -inf", "c: non-finite nan"]


@pytest.mark.parametrize("mutate, key", [
    (lambda c: c.__setitem__("slippage_spreads", 1.5), "slippage_spreads"),
    (lambda c: c.__setitem__("slippage_spreads", 0.9), "slippage_spreads"),
    (lambda c: c["markets"]["A"]["spread"].__setitem__("points", 5000.0), "spread_frac"),
    (lambda c: c["markets"]["B"]["commission"].__setitem__("value", 45.0), "per_lot"),
    (lambda c: c["markets"]["A"]["commission"].__setitem__("value", 0.005), "commission_pct"),
    (lambda c: c["markets"]["B"]["financing"]["long"][1].__setitem__(1, -6.0), "swap_annual"),
    (lambda c: c["markets"]["B"]["financing"].__setitem__("markup_long", 2.0), "markup_annual"),
    (lambda c: c["markets"]["B"]["financing"].__setitem__("markup_short", -0.01),
     "markup_annual"),
    (lambda c: c["markets"]["A"]["financing"]["markup_from_current"].__setitem__(
        "swap_long", -6.44), "markup_annual"),
    (lambda c: c["markets"]["A"]["dividends"]["events"][0].__setitem__(1, 400.0),
     "dividend_amount"),
    (lambda c: c["markets"]["A"]["dividends"].__setitem__("share_short", 12.5),
     "dividend_share"),
    (lambda c: c["markets"]["B"].__setitem__("dividends", {
        "kind": "annual_yield", "yield_table": [[__import__("datetime").date(2010, 1, 1), 2.0]],
        "basis": 365, "share_long": 1.0, "share_short": 1.0, "source": "FAKE"}),
     "dividend_yield"),
])
def test_each_range_catches_a_unit_error(tmp_path, mutate, key) -> None:
    cfg = good_cfg()
    mutate(cfg)
    probs = run(tmp_path, cfg)
    assert any(key in p for p in probs), probs


def test_points_swaps_are_judged_as_annual_rates(tmp_path) -> None:
    cfg = good_cfg()
    b = cfg["markets"]["B"]["financing"]
    b.update({"kind": "points", "long": [[__import__("datetime").date(2010, 1, 1), -2.0]],
              "short": [[__import__("datetime").date(2010, 1, 1), -1.0]],
              "markup_long": 0.5, "markup_short": 0.5})
    b.pop("basis")
    assert run(tmp_path, cfg) == []                 # -2 x 0.1 x 365 / 1000 = -7.3 % a year
    b["long"][0][1] = -200.0                        # -730 % a year: a unit error
    assert any("swap_annual" in p for p in run(tmp_path, cfg))


def test_benchmark_fixing_range(tmp_path) -> None:
    import pandas as pd
    cfg = good_cfg()
    bench_csv(tmp_path / "usd.csv")
    p = tmp_path / "costs.yaml"
    p.write_text(yaml.safe_dump(cfg), "utf-8")
    df = pd.read_csv(tmp_path / "usd.csv")
    df.loc[50, "rate_pct"] = 25.0                   # 25 %: outside
    df.to_csv(tmp_path / "usd.csv", index=False)
    probs = S.check(p, MKTS, points=PTS, ref_price=REF, spreads_p90={"B": 30.0},
                    root=tmp_path)
    assert any("benchmark USD" in x for x in probs)
