"""Addendum O4: every past-year financing case loads through config alone (frozen loader) and
gives the right long and short signs. FAKE values only."""

from __future__ import annotations

import sys
from datetime import date
from pathlib import Path

import pandas as pd
import pytest
import yaml

from tradealgo.s2.cost_config import load_costs

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "studies" / "s2_daily" / "verify"))
from financing_cases import symmetric_markup

E = date(2000, 1, 1)
D = date(2016, 6, 1)                       # a rollover day inside the fake histories
SRC = {"source": "FAKE test value"}
POINT = {"US500": 0.01, "EUSTX50": 0.01, "HK50": 0.01, "JPN225": 0.01, "XAUUSD": 0.01,
         "XAGUSD": 0.001, "XTIUSD": 0.001, "XNGUSD": 0.0001, "USDJPY": 0.001, "AUDJPY": 0.001}
BENCH = {"USD": 5.0, "EUR": 2.0, "HKD": 3.0, "JPY": 0.0, "AUD": 4.0}     # per cent, FAKE
DIFF = {"USDJPY_DIFF": BENCH["JPY"] - BENCH["USD"], "AUDJPY_DIFF": BENCH["JPY"] - BENCH["AUD"]}
M = 0.01                                    # FAKE markup, 1 % a year


def files(tmp: Path) -> dict:
    out = {}
    for name, pct in {**BENCH, **DIFF}.items():
        d = pd.bdate_range("2010-01-01", "2024-12-31")
        pd.DataFrame({"date": d.strftime("%Y-%m-%d"), "rate_pct": pct}).to_csv(
            tmp / f"{name}.csv", index=False)
        out[name] = {"file": f"{name}.csv", **SRC}
    return out


def bench_fin(ccy: str, basis: int, m: float = M) -> dict:
    return {"kind": "benchmark", "benchmark": ccy, "basis": basis, "short_credit": True,
            "m_long": [[E, m]], "m_short": [[E, m]], **SRC}


def market(fin: dict) -> dict:
    return {"spread": {"points": 10.0, **SRC},
            "commission": {"kind": "per_lot", "value": 3.5, "per": "round_turn", **SRC},
            "financing": fin, "dividends": {"kind": "none", **SRC}}


def config(tmp: Path, energy_roll_in_swap: bool) -> Path:
    energy = ({"kind": "annual_pct", "basis": 365, "long": [[E, -M]], "short": [[E, -M]],
               "markup_long": M, "markup_short": M, **SRC} if energy_roll_in_swap
              else bench_fin("USD", 360))
    fins = {
        "US500": bench_fin("USD", 360), "EUSTX50": bench_fin("EUR", 360),
        "HK50": bench_fin("HKD", 365), "JPN225": bench_fin("JPY", 365),
        # Fusion's own dated swap history (points, changed in 2016 and 2020) + stated markup
        "XAUUSD": {"kind": "points", "long": [[E, -40.0], [date(2016, 1, 4), -50.0],
                                              [date(2020, 3, 2), -30.0]],
                   "short": [[E, 10.0], [date(2016, 1, 4), 20.0], [date(2020, 3, 2), 5.0]],
                   "markup_long": 15.0, "markup_short": 15.0, **SRC},
        "XAGUSD": bench_fin("USD", 360),
        "XTIUSD": energy, "XNGUSD": energy,
        "USDJPY": bench_fin("USDJPY_DIFF", 365), "AUDJPY": bench_fin("AUDJPY_DIFF", 365)}
    cfg = {"label": "FAKE O4 cases", "slippage_spreads": 1.0, "slippage_source": "B2",
           "benchmarks": files(tmp), "markets": {m: market(f) for m, f in fins.items()}}
    p = tmp / "costs.yaml"
    p.write_text(yaml.safe_dump(cfg), "utf-8")
    return p


def rate(c, m: str, direction: int, basis: int) -> float:
    """Annual rate implied by one night on a notional of 100 (w = 1, X = 1)."""
    return c.financing_night(m, D, direction, 100.0, 1.0, 1.0, POINT[m], 1.0, 1) / 100 * basis


@pytest.mark.parametrize("roll_in_swap", [True, False])
def test_every_case_loads_through_config_alone_with_the_right_signs(tmp_path, roll_in_swap):
    c = load_costs(config(tmp_path, roll_in_swap), list(POINT), points=POINT, root=tmp_path)
    usd = BENCH["USD"] / 100
    # metals on the USD benchmark: long pays b + m, short receives b - m
    assert rate(c, "XAGUSD", 1, 360) == pytest.approx(-(usd + M))
    assert rate(c, "XAGUSD", -1, 360) == pytest.approx(usd - M)
    # FX on the rate difference: long base earns base - quote - m, short pays it plus m
    assert rate(c, "USDJPY", 1, 365) == pytest.approx(0.05 - 0.00 - M)     # +4 %
    assert rate(c, "USDJPY", -1, 365) == pytest.approx(0.00 - 0.05 - M)    # -6 %
    assert rate(c, "AUDJPY", 1, 365) == pytest.approx(0.04 - M)            # +3 %
    assert rate(c, "AUDJPY", -1, 365) == pytest.approx(-0.04 - M)          # -5 %
    # energy
    for m in ("XTIUSD", "XNGUSD"):
        if roll_in_swap:                  # markup only, charged to both sides
            assert rate(c, m, 1, 365) == pytest.approx(-M)
            assert rate(c, m, -1, 365) == pytest.approx(-M)
        else:
            assert rate(c, m, 1, 360) == pytest.approx(-(usd + M))
            assert rate(c, m, -1, 360) == pytest.approx(usd - M)
    # indices on their own currency's benchmark
    assert rate(c, "EUSTX50", 1, 360) == pytest.approx(-(0.02 + M))
    assert rate(c, "JPN225", -1, 365) == pytest.approx(0.0 - M)
    # Fusion dated history in points: the 2016 row applies on D
    pts = c.financing_night("XAUUSD", D, 1, 100.0, 1.0, 1.0, 0.01, 1.0, 1)
    assert pts == pytest.approx(-50.0 * 0.01)
    assert c.financing_night("XAUUSD", D, -1, 100.0, 1.0, 1.0, 0.01, 1.0, 1) == \
        pytest.approx(20.0 * 0.01)


def test_stress_raises_every_cost_in_every_case(tmp_path) -> None:
    for roll in (True, False):
        c = load_costs(config(tmp_path, roll), list(POINT), points=POINT, root=tmp_path)
        s = c.stressed(1.5)
        for m, b in (("XAGUSD", 360), ("USDJPY", 365), ("XTIUSD", 365 if roll else 360)):
            for d in (1, -1):
                assert rate(s, m, d, b) < rate(c, m, d, b)
        assert s.financing_night("XAUUSD", D, 1, 100.0, 1, 1, 0.01, 1.0, 1) < \
            c.financing_night("XAUUSD", D, 1, 100.0, 1, 1, 0.01, 1.0, 1)


def test_symmetric_markup_in_both_units() -> None:
    assert symmetric_markup(-6.44, 2.02, units="annual_pct") == pytest.approx(0.0221)
    # points: -(5 + -15)/2 = 5 points x 0.001 x 365 / 73 = 2.5 % a year
    assert symmetric_markup(5.0, -15.0, units="points", price=73.0, point=0.001) == \
        pytest.approx(0.025)
    with pytest.raises(ValueError, match="price"):
        symmetric_markup(1.0, 1.0, units="points")
