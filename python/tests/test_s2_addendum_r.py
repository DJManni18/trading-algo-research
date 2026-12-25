"""Addendum R: blockers, live swap readings, 360-day indices and the approved cost entries."""

from __future__ import annotations

import re
import sys
from datetime import date
from pathlib import Path

import pytest
import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "studies" / "s2_daily" / "verify"))
import cost_sanity as S  # noqa: N812
import live_swaps as L  # noqa: N812
from test_s2_financing_cases import POINT, config

from tradealgo.backtest.runner import BlindnessError
from tradealgo.s2 import unblind as U  # noqa: N812
from tradealgo.s2.cost_config import CostConfigError, load_costs
from tradealgo.studies import (
    StudyBlockedError,
    load_study,
    require_cost_model_freezable,
    require_holdout_openable,
    require_unblind_allowed,
)

ROOT = Path(__file__).resolve().parents[2]


def test_blockers_are_exactly_the_ones_the_user_kept() -> None:
    assert set(load_study("s2").cost_model_blockers) == {2, 3, 5, 6, 11, 12}


def test_item_12_alone_blocks_unblinding() -> None:
    """Everything else resolved, blind flag off: item 12 still refuses, by every route."""
    live = load_study("s2")
    cfg = live.model_copy(update={"blind": False, "holdout_open_blockers": [],
                                  "cost_model_blockers": {12: live.cost_model_blockers[12]}})
    with pytest.raises(BlindnessError, match="#12"):
        require_unblind_allowed(cfg)
    with pytest.raises(StudyBlockedError, match="#12"):
        require_cost_model_freezable(cfg)
    with pytest.raises(StudyBlockedError, match="#12"):
        require_holdout_openable(cfg)
    ok = {"code_hash": "a" * 64, "recorded_hash": "a" * 64, "cost_config_error": None,
          "spread_complete": True, "spread_reasons": [], "blind": False}
    assert U.refusals(U.Checks(cost_blockers={}, **ok)) == []
    why = U.refusals(U.Checks(cost_blockers=dict(cfg.cost_model_blockers), **ok))
    assert len(why) == 1 and "12" in why[0]


# ---- approved entries in the real config ------------------------------------------------------
def real() -> dict:
    return yaml.safe_load((ROOT / "config/studies/s2/costs.yaml").read_text("utf-8"))["markets"]


def test_config_dividends_equal_the_approved_table() -> None:
    doc = (ROOT / "studies/s2_daily/DIVIDENDS.md").read_text("utf-8")
    rows = [[c.strip().replace(" (e)", "") for c in x.strip("|").split("|")]
            for x in doc.splitlines() if re.match(r"\| 20\d\d \|", x)]
    assert [r[0] for r in rows] == [str(y) for y in range(2013, 2025)]
    for m, col, short in (("US500", 1, 1.0), ("EUSTX50", 2, 1.1), ("HK50", 4, 1.2),
                          ("JPN225", 6, 1.0)):
        d = real()[m]["dividends"]
        assert (d["share_long"], d["share_short"], d["basis"]) == (0.7, short, 365)
        assert d["yield_table"] == [[date(int(r[0]), 1, 1), pytest.approx(float(r[col]) / 100)]
                                    for r in rows]


def test_config_commission_and_index_basis() -> None:
    for m, c in real().items():
        fee = 4.5 if m in ("XAUUSD", "XAGUSD", "USDJPY", "AUDJPY") else 0.0
        assert (c["commission"]["value"], c["commission"]["per"]) == (fee, "round_turn")
        if m in S.INDICES:
            assert c["financing"]["basis"] == 360


def test_the_incomplete_config_is_refused_by_the_frozen_loader() -> None:
    with pytest.raises(CostConfigError):
        load_costs(ROOT / "config/studies/s2/costs.yaml", list(POINT), points=POINT,
                   spreads_p90={m: 50.0 for m in POINT}, root=ROOT)


@pytest.mark.parametrize("market", S.INDICES)
def test_a_365_day_index_basis_is_refused(tmp_path, market) -> None:
    path = config(tmp_path, energy_roll_in_swap=True)
    ref = {m: 1000.0 for m in POINT}
    cfg = yaml.safe_load(path.read_text("utf-8"))

    def basis_problems() -> list[str]:
        path.write_text(yaml.safe_dump(cfg), "utf-8")
        c = load_costs(path, list(POINT), points=POINT, root=tmp_path)
        return [p for p in S.ranges(c, ref, POINT, ref) if "(R4)" in p]

    assert basis_problems() == []
    cfg["markets"][market]["financing"]["basis"] = 365
    assert [p.split()[0] for p in basis_problems()] == [market]


# ---- R3: live against demo swaps (FAKE values) ------------------------------------------------
DAYS = [str(d) for d in L.READINGS]


def demo(d: str, sym: str, long: float, short: float, hour: int = 12) -> dict[str, str]:
    idx = sym in S.INDICES
    return {"read_utc": f"{d}T{hour:02d}:00:00+00:00", "symbol": f"{sym}.r",
            "swap_long": str(long), "swap_short": str(short), "swap_mode": "5" if idx else "1",
            "point": "0.001", "bid": "72.9", "ask": "73.1"}


def live(d: str, sym: str, long: float, short: float) -> dict[str, str]:
    return {"read_utc": f"{d}T13:00:00+00:00", "symbol": f"{sym}.r", "swap_long": str(long),
            "swap_short": str(short), "source": "FAKE",
            "units": "annual_pct" if sym in S.INDICES else "points"}


def world(sym: str, lives: list[tuple[float, float]]) -> tuple[list, list]:
    """Demo -5 / +2 everywhere; live equals demo except for ``sym``."""
    dem = [demo(d, m, -5.0, 2.0) for d in DAYS for m in L.BASIS]
    liv = [live(d, m, *(lives[i] if m == sym else (-5.0, 2.0)))
           for i, d in enumerate(DAYS) for m in L.BASIS]
    return liv, dem


def test_dearer_live_adds_the_median_difference_per_side() -> None:
    # long: 0.5, 1.0 and 3.0 % dearer -> median 1.0 %; short credit 0.4 % smaller on all three
    add = L.markup_additions(*world("US500", [(-5.5, 1.6), (-8.0, 1.6), (-6.0, 1.6)]))
    assert add["US500", "long"] == pytest.approx(0.010)
    assert add["US500", "short"] == pytest.approx(0.004)
    assert all(v == 0.0 for (m, _), v in add.items() if m != "US500")


def test_cheaper_live_changes_nothing() -> None:
    add = L.markup_additions(*world("US500", [(-4.0, 2.5), (-4.0, 2.5), (-9.0, 2.5)]))
    assert add["US500", "long"] == 0.0 and add["US500", "short"] == 0.0


def test_points_use_the_demo_quote_and_the_markets_day_basis() -> None:
    # 20 points x 0.001 x basis / 73
    for m, basis in (("USDJPY", 365), ("XAGUSD", 360)):
        add = L.markup_additions(*world(m, [(-25.0, 2.0)] * 3))
        assert add[m, "long"] == pytest.approx(0.02 * basis / 73.0)


def test_the_closest_demo_entry_is_used() -> None:
    d = DAYS[0]
    log = [demo("2026-12-25", "US500", -1.0, 1.0), demo(d, "US500", -5.0, 2.0),
           demo("2026-12-29", "US500", -9.0, 3.0), demo(d, "HK50", -7.0, 0.0, 13)]
    assert L.closest(live(d, "US500", 0.0, 0.0), log)["swap_long"] == "-5.0"


def test_no_result_before_all_three_readings_of_all_markets() -> None:
    liv, dem = world("US500", [(-5.5, 1.6)] * 3)
    with pytest.raises(LookupError, match="PROVISIONAL"):
        L.markup_additions([r for r in liv if not r["read_utc"].startswith(DAYS[2])], dem)
    with pytest.raises(LookupError, match="1 of 30"):
        L.markup_additions(liv[:-1], dem)


def test_bad_readings_are_refused() -> None:
    liv, dem = world("US500", [(-5.5, 1.6)] * 3)
    with pytest.raises(ValueError, match="demo swap mode"):
        L.markup_additions([{**liv[0], "units": "points"}, *liv[1:]], dem)
    with pytest.raises(ValueError, match="repeated"):
        L.markup_additions([*liv, liv[0]], dem)
    with pytest.raises(ValueError, match="outside R3"):
        L.markup_additions([*liv, live("2026-12-30", "US500", 1.0, 1.0)], dem)
    with pytest.raises(ValueError, match="not a number"):
        L.markup_additions([{**liv[0], "swap_long": "nan"}, *liv[1:]], dem)
