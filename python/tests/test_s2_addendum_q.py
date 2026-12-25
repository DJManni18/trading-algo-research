"""Addendum Q: spread rule, energy roll test, and Fusion's answers through config alone.
FAKE values only."""

from __future__ import annotations

import sys
from datetime import date
from pathlib import Path

import pytest
import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "studies" / "s2_daily" / "verify"))
import cost_sanity as S  # noqa: N812
import energy_roll_test as R  # noqa: N812
import spread_floors as F  # noqa: N812
from test_s2_financing_cases import POINT, config

from tradealgo.s2.cost_config import load_costs

E = date(2000, 1, 1)
METAL_FX = ("XAUUSD", "XAGUSD", "USDJPY", "AUDJPY")
INDICES = ("US500", "EUSTX50", "HK50", "JPN225")


def test_published_spreads_in_points() -> None:
    assert {m: round(F.published_points(m), 2) for m in F.PUBLISHED} == {
        "US500": 32.0, "EUSTX50": 143.0, "HK50": 423.0, "JPN225": 600.0, "XAUUSD": 7.8,
        "XAGUSD": 25.7, "XTIUSD": 28.6, "XNGUSD": 71.4, "USDJPY": 0.6, "AUDJPY": 4.7}


def test_the_largest_spread_wins() -> None:
    assert F.config_spread("US500", 40.0)["logger_p90"] is True
    assert F.config_spread("US500", 30.0)["points"] == 32.0
    assert F.config_spread("USDJPY", 10.0)["points"] == 36.32       # Study 1 model
    assert F.config_spread("USDJPY", 50.0)["logger_p90"] is True


def test_a_spread_below_the_rule_is_refused() -> None:
    assert F.problems({"US500": 32.0}, {"US500": 30.0}) == []
    assert any("US500" in p for p in F.problems({"US500": 31.0}, {"US500": 30.0}))
    assert any("US500" in p for p in F.problems({"US500": 32.0}, {"US500": 40.0}))
    assert any("AUDJPY" in p for p in F.problems({"AUDJPY": 34.9}, {"AUDJPY": 10.0}))   # R5
    assert F.problems({"AUDJPY": 35.0}, {"AUDJPY": 10.0}) == []
    assert any("AUDJPY" in p for p in F.problems({"AUDJPY": 35.0}, {"AUDJPY": 40.0}))


def test_fusions_answers_load_through_config_alone(tmp_path) -> None:
    """Q2 commission, Q3 spreads (typed or logged), 360-day index basis, Q6 dividend shares."""
    path = config(tmp_path, energy_roll_in_swap=True)
    cfg = yaml.safe_load(path.read_text("utf-8"))
    p90 = {m: 30.0 for m in POINT}
    for m, c in cfg["markets"].items():
        c["commission"].update(value=4.5 if m in METAL_FX else 0.0, per="round_turn")
        c["spread"] = F.config_spread(m, p90[m])
        if m in INDICES:
            c["financing"]["basis"] = 360
            c["dividends"] = {"kind": "annual_yield", "yield_table": [[E, 0.0365]], "basis": 365,
                              "share_long": 0.7, "share_short": 1.0, "source": "FAKE"}
    path.write_text(yaml.safe_dump(cfg), "utf-8")
    c = load_costs(path, list(POINT), points=POINT, spreads_p90=p90, root=tmp_path)
    assert c.spread_points["US500"] == 32.0 and c.spread_points["XAUUSD"] == 30.0
    assert c.commission_fill("XAUUSD", 3000.0, 2.0, 100.0, 1.5) == pytest.approx(4.5)
    assert c.commission_fill("US500", 5000.0, 2.0, 1.0, 1.5) == 0.0
    assert all(c.financing[m].basis == 360 for m in INDICES)
    night = [c.dividend_night("HK50", date(2016, 6, 1), s, 10_000.0, 1.0, 1.0, 1.0, 1)
             for s in (1, -1)]
    assert night == pytest.approx([0.7, -1.0])                 # longs 70 %, shorts 100 %
    ref = {m: 1000.0 for m in POINT}
    bad = [p for p in S.ranges(c, ref, POINT, ref) if "commission" in p or "dividend" in p]
    assert bad == []


def test_front_two_follow_the_studys_expiry_rule() -> None:
    assert [m for m, _ in R.front_two("XTIUSD", date(2027, 1, 4))] == ["2027-02", "2027-03"]
    assert [m for m, _ in R.front_two("XNGUSD", date(2026, 12, 23))] == ["2027-01", "2027-02"]
    assert [m for m, _ in R.front_two("XNGUSD", date(2027, 1, 4))] == ["2027-02", "2027-03"]


def swap(d: str, long: float, short: float) -> dict[str, str]:
    return {"date": d, "symbol": "XTIUSD.r", "swap_long": str(long), "swap_short": str(short),
            "point": "0.001", "bid": "80.0", "ask": "80.0"}


def price(d: str, c1: float, c2: float) -> dict[str, str]:
    return {"date": d, "market": "XTIUSD", "c1_month": "2027-02", "c1": str(c1),
            "c2_month": "2027-03", "c2": str(c2)}


DAYS = ["2027-01-04", "2027-01-05", "2027-01-06", "2027-01-07", "2027-01-08"]


def test_contango_paid_by_longs_counts_as_included() -> None:
    # implied = (20 + 24) / 2 points = 22 x 0.001 x 365 / 80 = 10.0 % a year
    sw = [swap(d, -24.0, 20.0) for d in DAYS]
    ok = [price(d, 80.0, 80.8) for d in DAYS]                  # +1 % over 33 days = +11 %
    assert "INCLUDED" in R.evaluate(sw, ok, "XTIUSD")
    back = [price(d, 80.0, 79.2) for d in DAYS]                # backwardation: wrong sign
    assert "FAILED" in R.evaluate(sw, back, "XTIUSD")
    small = [price(d, 80.0, 80.1) for d in DAYS]               # right sign, 7 times too large
    assert "FAILED" in R.evaluate(sw, small, "XTIUSD")


def test_the_80_percent_sign_rule() -> None:
    good, bad = (0.10, 0.10), (0.10, -0.10)
    assert R.verdict([good] * 8 + [bad] * 2)[0]
    assert not R.verdict([good] * 7 + [bad] * 3)[0]


def test_missing_days_and_wrong_contracts_are_not_glossed_over() -> None:
    sw = [swap(d, -24.0, 20.0) for d in DAYS]
    assert "INCOMPLETE" in R.evaluate(sw, [price(d, 80.0, 80.8) for d in DAYS[:4]], "XTIUSD")
    wrong = [{**price(d, 80.0, 80.8), "c2_month": "2027-04"} for d in DAYS]
    with pytest.raises(ValueError, match="front two"):
        R.evaluate(sw, wrong, "XTIUSD")
    assert "no swap days" in R.evaluate([swap("2026-12-24", 1, 2)], [], "XTIUSD")
