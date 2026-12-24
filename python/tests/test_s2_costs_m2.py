"""Study 2 Addendum M2/M3: cost formats in the engine, stress, the config loader and spreads.
SYNTHETIC prices and FAKE cost values only."""

from __future__ import annotations

import math
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import pandas as pd
import pytest
import test_s2_engine as T  # noqa: N812
import yaml

from tradealgo.s2.cost_config import CostConfigError, load_benchmark, load_costs
from tradealgo.s2.costs import Commission, Costs, Dividends, Financing, at, next_weekday
from tradealgo.s2.spreads import opening_hour_p90, window_complete, window_days

X = 2.0                                        # AUD per USD in fx_const (AUDUSD 0.5)


def base(**kw) -> Costs:
    c = T.synthetic(["A"], spread_points=5.0, commission=0.0, fin_long=0.0, fin_short=0.0,
                    markup=0.0)
    return c.model_copy(update=kw)


def one(costs, closes=None):
    b = T.bars(closes or T.updown())
    r = T.go({"A": T.MarketBars(T.mk("A"), b, date(2015, 1, 1))}, costs=costs,
             sizing_equity=5000.0)
    pay = r.sealed.open_synthetic()
    return pay["trades"].iloc[0], pay, b


def nights(t):
    """Charged rollover days of a trade (B3/K1) with their weights (triple = Friday)."""
    d, out = t.entry_day, []
    while d < t.exit_day:
        if d.weekday() < 5:
            out.append((d, 3 if d.weekday() == 4 else 1))
        d += timedelta(days=1)
    return out


def real_close(b, d):
    return float(b[b["day"] <= d]["close"].iloc[-1])


# ---- commission (M2b) -------------------------------------------------------------------------
def test_pct_notional_commission_on_each_fill_round_turn_and_side() -> None:
    t, _, _ = one(base(commission={"A": Commission(kind="pct_notional", value=0.0004,
                                                   per="round_turn")}))
    want = 0.0002 * t.entry_px * t.lots * X + 0.0002 * t.exit_px * t.lots * X
    assert t.commission_aud == pytest.approx(want)
    s, _, _ = one(base(commission={"A": Commission(kind="pct_notional", value=0.0004,
                                                   per="side")}))
    assert s.commission_aud == pytest.approx(2 * want * s.lots / t.lots)


def test_per_lot_commission_per_side_and_round_turn() -> None:
    t, _, _ = one(base(commission={"A": Commission(kind="per_lot", value=3.0, per="side")}))
    assert t.commission_aud == pytest.approx(6.0 * t.lots)
    t, _, _ = one(base(commission={"A": Commission(kind="per_lot", value=3.0,
                                                   per="round_turn")}))
    assert t.commission_aud == pytest.approx(3.0 * t.lots)


# ---- financing (M2c, M3) ----------------------------------------------------------------------
def test_swap_points_dated_table_charged_per_night() -> None:
    f = Financing(kind="points", long=[(date(2010, 1, 1), -2.0), (date(2015, 2, 2), -5.0)],
                  short=[(date(2010, 1, 1), 1.0)], markup_long=0.5, markup_short=0.5)
    t, _, _ = one(base(financing={"A": f}))
    want = sum((-2.0 if d < date(2015, 2, 2) else -5.0) * 0.01 * w * t.lots * X
               for d, w in nights(t))
    assert t.entry_day < date(2015, 2, 2) < t.exit_day
    assert t.financing_aud == pytest.approx(want)


def test_annual_pct_dated_table_and_360_basis() -> None:
    f = Financing(kind="annual_pct", basis=360, long=[(date(2010, 1, 1), -0.04),
                                                      (date(2015, 2, 2), -0.08)],
                  short=[(date(2010, 1, 1), 0.01)], markup_long=0.02, markup_short=0.02)
    t, _, b = one(base(financing={"A": f}))
    want = sum((-0.04 if d < date(2015, 2, 2) else -0.08) / 360 * w * real_close(b, d)
               * t.lots * X for d, w in nights(t))
    assert t.financing_aud == pytest.approx(want)


def test_benchmark_plus_markup_long_and_short_floor() -> None:
    bench = {"USD": [(date(2010, 1, 1), 0.01), (date(2015, 2, 2), 0.03)]}
    f = Financing(kind="benchmark", basis=360, benchmark="USD",
                  m_long=[(date(2000, 1, 1), 0.02)], m_short=[(date(2000, 1, 1), 0.02)],
                  short_credit=False)
    t, _, b = one(base(financing={"A": f}, benchmarks=bench))
    want = sum(-(at(bench["USD"], d) + 0.02) / 360 * w * real_close(b, d) * t.lots * X
               for d, w in nights(t))
    assert t.direction == "long" and t.financing_aud == pytest.approx(want)
    s, _, b = one(base(financing={"A": f}, benchmarks=bench), closes=T.downup())
    want = sum(min(at(bench["USD"], d) - 0.02, 0.0) / 360 * w * real_close(b, d) * s.lots * X
               for d, w in nights(s))
    assert s.direction == "short" and s.financing_aud == pytest.approx(want)
    assert any(at(bench["USD"], d) - 0.02 > 0 for d, _ in nights(s))     # the floor binds
    s2, _, _ = one(base(financing={"A": f.model_copy(update={"short_credit": True})},
                        benchmarks=bench), closes=T.downup())
    assert s2.financing_aud > s.financing_aud


def test_dated_lookup_before_first_row_refuses() -> None:
    with pytest.raises(ValueError, match="no value"):
        at([(date(2016, 1, 1), 0.01)], date(2015, 1, 5))


# ---- dividends (M2e) --------------------------------------------------------------------------
def test_ex_date_dividend_booked_at_the_rollover_before_it_long_and_short() -> None:
    t0, _, _ = one(base())
    ex = next_weekday(t0.entry_day + timedelta(days=3))
    after = t0.exit_day + timedelta(days=30)
    dv = Dividends(kind="ex_date", events=[(ex, 1.5), (after, 9.0)], share_long=0.8,
                   share_short=1.25)
    t, _, _ = one(base(dividends={"A": dv}))
    assert t.dividend_aud == pytest.approx(0.8 * 1.5 * t.lots * X)
    s0, _, _ = one(base(), closes=T.downup())
    ex = next_weekday(s0.entry_day + timedelta(days=3))
    dv = dv.model_copy(update={"events": [(ex, 1.5)]})
    s, _, _ = one(base(dividends={"A": dv}), closes=T.downup())
    assert s.dividend_aud == pytest.approx(-1.25 * 1.5 * s.lots * X)


def test_ex_date_on_entry_fill_day_is_not_received() -> None:
    t0, _, _ = one(base())
    dv = Dividends(kind="ex_date", events=[(t0.entry_day, 2.0)], share_long=1.0, share_short=1.0)
    t, _, _ = one(base(dividends={"A": dv}))
    assert t.dividend_aud == 0.0              # held only from the fill: the rollover before is not


def test_annual_yield_dividend_accrues_per_night() -> None:
    dv = Dividends(kind="annual_yield", yield_table=[(date(2010, 1, 1), 0.02)], basis=365,
                   share_long=1.0, share_short=1.0)
    t, _, b = one(base(dividends={"A": dv}))
    want = sum(0.02 / 365 * w * real_close(b, d) * t.lots * X for d, w in nights(t))
    assert t.dividend_aud == pytest.approx(want)
    assert t.net_aud == pytest.approx(t.gross_aud + t.financing_aud + t.dividend_aud
                                      - t.commission_aud)


def test_daily_ledger_sums_to_net_with_every_cost_format() -> None:
    c = base(commission={"A": Commission(kind="pct_notional", value=0.0004, per="side")},
             financing={"A": Financing(kind="points", long=[(date(2010, 1, 1), -3.0)],
                                       short=[(date(2010, 1, 1), -3.0)])},
             dividends={"A": Dividends(kind="annual_yield",
                                       yield_table=[(date(2010, 1, 1), 0.03)],
                                       share_long=1.0, share_short=1.0)})
    _, pay, _ = one(c)
    d = pay["daily_equity"]
    assert d.iloc[-1] - 5000.0 == pytest.approx(pay["trades"]["net_aud"].sum(), abs=0.005)


# ---- stress (criterion 5) ---------------------------------------------------------------------
def test_stress_scales_commission_and_markups_not_dividends() -> None:
    c = base(commission={"A": Commission(kind="pct_notional", value=0.0004, per="side")},
             financing={"A": Financing(kind="points", long=[(date(2010, 1, 1), -3.0)],
                                       short=[(date(2010, 1, 1), 1.0)], markup_long=1.0,
                                       markup_short=0.5)},
             dividends={"A": Dividends(kind="annual_yield",
                                       yield_table=[(date(2010, 1, 1), 0.03)])})
    s = c.stressed(1.5)
    assert s.commission["A"].value == pytest.approx(0.0006)
    assert s.financing["A"].long == [(date(2010, 1, 1), -3.5)]
    assert s.financing["A"].short == [(date(2010, 1, 1), 0.75)]
    assert s.dividends == c.dividends and s.spread_points["A"] == 7.5
    b = base(financing={"A": Financing(kind="benchmark", benchmark="USD",
                                       m_long=[(date(2000, 1, 1), 0.02)],
                                       m_short=[(date(2000, 1, 1), 0.01)])}).stressed(2.0)
    assert b.financing["A"].m_long == [(date(2000, 1, 1), 0.04)]
    assert b.financing["A"].m_short == [(date(2000, 1, 1), 0.02)]


# ---- loader (M2a) -----------------------------------------------------------------------------
MKTS = ["A", "B"]
PTS = {"A": 0.01, "B": 0.1}


def bench_csv(path: Path, start="2010-01-01", end="2024-12-31", drop=None) -> None:
    d = pd.bdate_range(start, end)
    if drop:
        d = d[(d < drop[0]) | (d > drop[1])]
    pd.DataFrame({"date": d.strftime("%Y-%m-%d"), "rate_pct": 2.5}).to_csv(path, index=False)


def good_cfg() -> dict:
    src = {"source": "FAKE test value"}
    tbl = [[date(2010, 1, 1), -0.05], [date(2016, 1, 1), -0.06]]
    return {
        "label": "FAKE", "slippage_spreads": 1.0, "slippage_source": "B2",
        "benchmarks": {"USD": {"file": "usd.csv", **src}},
        "current_benchmark": {"USD": {"value": 0.0433, "date": date(2026, 12, 19), **src}},
        "markets": {
            "A": {"spread": {"points": 12.0, **src},
                  "commission": {"kind": "pct_notional", "value": 0.00005, "per": "round_turn",
                                 **src},
                  "financing": {"kind": "benchmark", "benchmark": "USD", "basis": 360,
                                "short_credit": False,
                                "markup_from_current": {"swap_long": -0.0644,
                                                        "swap_short": 0.0202,
                                                        "units": "annual_pct",
                                                        "date": date(2026, 12, 19), **src},
                                **src},
                  "dividends": {"kind": "ex_date", "events": [[date(2016, 3, 1), 4.0]],
                                "share_long": 1.0, "share_short": 1.0, **src}},
            "B": {"spread": {"logger_p90": True, **src},
                  "commission": {"kind": "per_lot", "value": 3.5, "per": "side", **src},
                  "financing": {"kind": "annual_pct", "basis": 365, "long": tbl, "short": tbl,
                                "markup_long": 0.02, "markup_short": 0.02, **src},
                  "dividends": {"kind": "none", **src}}}}


def write(tmp_path: Path, cfg: dict) -> Path:
    bench_csv(tmp_path / "usd.csv")
    p = tmp_path / "costs.yaml"
    p.write_text(yaml.safe_dump(cfg), "utf-8")
    return p


def load(tmp_path, cfg, spreads=None):
    return load_costs(write(tmp_path, cfg), MKTS, points=PTS,
                      spreads_p90={"B": 30.0} if spreads is None else spreads)


def test_loader_accepts_a_complete_config_and_derives_markups(tmp_path) -> None:
    c = load(tmp_path, good_cfg())
    assert c.spread_points == {"A": 12.0, "B": 30.0} and not c.placeholder
    f = c.financing["A"]
    assert f.m_long[0][1] == pytest.approx(0.0644 - 0.0433)        # -s_long - b_now
    assert f.m_short[0][1] == pytest.approx(0.0433 - 0.0202)       # b_now - s_short
    assert c.benchmarks["USD"][0] == (date(2010, 1, 1), 0.025)
    assert c.commission["B"] == Commission(kind="per_lot", value=3.5, per="side")


def test_markup_from_current_swap_in_points(tmp_path) -> None:
    cfg = good_cfg()
    cfg["markets"]["A"]["financing"]["markup_from_current"].update(
        {"swap_long": -50.0, "swap_short": 10.0, "units": "points", "price": 5000.0})
    f = load(tmp_path, cfg).financing["A"]
    s_long = -50.0 * 0.01 * 360 / 5000.0
    assert f.m_long[0][1] == pytest.approx(-s_long - 0.0433)


@pytest.mark.parametrize("mutate, msg", [
    (lambda c: c["markets"]["A"].update({"swapz": 1}), "Extra inputs|swapz"),
    (lambda c: c["markets"]["A"]["spread"].update({"extra": 1}), "Extra inputs"),
    (lambda c: c.update({"surprise": 1}), "Extra inputs"),
    (lambda c: c["markets"]["A"].pop("dividends"), "dividends"),
    (lambda c: c["markets"].pop("B"), "markets must be exactly"),
    (lambda c: c["markets"].update({"C": c["markets"]["B"]}), "markets must be exactly"),
    (lambda c: c["markets"]["A"]["commission"].update({"value": "PENDING"}), "text"),
    (lambda c: c["markets"]["A"]["commission"].update({"value": None}), "null"),
    (lambda c: c["markets"]["A"]["commission"].update({"value": float("nan")}), "non-finite"),
    (lambda c: c["markets"]["A"]["commission"].update({"source": "TBD"}), "placeholder"),
    (lambda c: c["markets"]["A"]["spread"].update({"points": "12"}), "text"),
    (lambda c: c["markets"]["B"]["financing"].update(
        {"long": [[date(2016, 1, 1), -0.06], [date(2010, 1, 1), -0.05]]}), "increasing"),
    (lambda c: c["markets"]["B"]["financing"].update(
        {"long": [[date(2010, 1, 1), -0.05], [date(2010, 1, 1), -0.06]]}), "increasing"),
    (lambda c: c["markets"]["B"]["financing"].update(
        {"long": [[date(2014, 1, 1), -0.05]]}), "after 2013-01-01"),
    (lambda c: c["markets"]["B"]["financing"].pop("markup_long"), "missing"),
    (lambda c: c["markets"]["B"]["financing"].update({"benchmark": "USD"}), "not used"),
    (lambda c: c["markets"]["A"]["dividends"].update(
        {"events": [[date(2016, 3, 5), 4.0]]}), "weekend"),
    (lambda c: c["markets"]["B"]["dividends"].update({"share_long": 1.0}), "not used"),
    (lambda c: c["markets"]["A"]["financing"].update({"benchmark": "EUR"}),
     "current_benchmark|no series"),
    (lambda c: c["markets"]["A"]["financing"].update({"m_long": [[date(2010, 1, 1), 0.02]]}),
     "not used"),
    (lambda c: c["markets"]["A"]["spread"].update({"logger_p90": True}), "exactly one"),
])
def test_loader_rejections(tmp_path, mutate, msg) -> None:
    cfg = good_cfg()
    mutate(cfg)
    with pytest.raises(CostConfigError, match=msg):
        load(tmp_path, cfg)


def test_loader_needs_the_logged_spreads_for_logger_p90(tmp_path) -> None:
    with pytest.raises(CostConfigError, match="logged window"):
        load(tmp_path, good_cfg(), spreads={})


def test_benchmark_coverage_and_gaps(tmp_path) -> None:
    p = tmp_path / "b.csv"
    bench_csv(p, start="2013-03-01")
    with pytest.raises(CostConfigError, match="covers"):
        load_benchmark(p, "X")
    bench_csv(p, end="2024-06-30")
    with pytest.raises(CostConfigError, match="covers"):
        load_benchmark(p, "X")
    bench_csv(p, drop=("2019-09-20", "2019-10-10"))
    with pytest.raises(CostConfigError, match="gap"):
        load_benchmark(p, "X")
    bench_csv(p)
    assert load_benchmark(p, "X")[-1] == (date(2024, 12, 31), 0.025)
    with pytest.raises(CostConfigError, match="missing"):
        load_benchmark(tmp_path / "none.csv", "X")


# ---- spreads (M2, B9) -------------------------------------------------------------------------
def test_opening_hour_p90_uses_only_the_first_hour_after_the_session_open() -> None:
    days = [date(2027, 1, 5)]                  # Tuesday: opens Monday 18:00 NY = 23:00 UTC
    rows = []
    for k in range(10):                        # inside the hour: spreads 1..10 points
        rows.append({"ts_utc": f"2027-01-04T23:{k * 5:02d}:00+00:00", "symbol": "S",
                     "bid": 1.0, "ask": 1.0 + (k + 1) * 0.01})
    rows.append({"ts_utc": "2027-01-05T00:00:00+00:00", "symbol": "S", "bid": 1.0,
                 "ask": 9.0})                  # first second after the hour: excluded
    rows.append({"ts_utc": "2027-01-04T22:59:59+00:00", "symbol": "S", "bid": 1.0,
                 "ask": 9.0})                  # before the open: excluded
    p = opening_hour_p90(pd.DataFrame(rows), "S", 0.01, [18], days)
    assert p == pytest.approx(pd.Series(range(1, 11), dtype=float).quantile(0.9))


def test_spread_window_completeness(tmp_path) -> None:
    days = window_days()
    assert days[0] == date(2027, 1, 4) and days[-1] == date(2027, 1, 29) and len(days) == 20
    for d in days:
        (tmp_path / f"{d}.csv").write_text("x")
    ok, why = window_complete(tmp_path, now=datetime(2027, 1, 31, 23, 0, tzinfo=UTC))
    assert not ok and "runs to" in why[0]
    ok, why = window_complete(tmp_path, now=datetime(2027, 2, 1, 0, 1, tzinfo=UTC))
    assert ok and why == []
    (tmp_path / "2027-01-14.csv").unlink()
    ok, why = window_complete(tmp_path, now=datetime(2027, 2, 2, tzinfo=UTC))
    assert not ok and "2027-01-14" in why[0]


# ---- Addendum N3 ------------------------------------------------------------------------------
@pytest.mark.parametrize("where", ["commission", "table", "markup", "current", "share"])
@pytest.mark.parametrize("value", [math.inf, -math.inf])
def test_loader_rejects_infinite_values(tmp_path, where, value) -> None:
    """KNOWN GAP (M5 plant #20): until Addendum N no test fed an infinite value, so a loader
    that rejected only NaN passed every test. The frozen loader itself rejects +/-inf (its
    ``_scan`` uses math.isfinite); this test pins that."""
    cfg = good_cfg()
    a, b = cfg["markets"]["A"], cfg["markets"]["B"]
    if where == "commission":
        a["commission"]["value"] = value
    elif where == "table":
        b["financing"]["long"][1][1] = value
    elif where == "markup":
        b["financing"]["markup_short"] = value
    elif where == "current":
        cfg["current_benchmark"]["USD"]["value"] = value
    else:
        a["dividends"]["share_short"] = value
    with pytest.raises(CostConfigError, match="non-finite"):
        load(tmp_path, cfg)


def test_benchmark_file_rejects_infinite_rate(tmp_path) -> None:
    """KNOWN GAP (M5 plant #20), benchmark files: an 'inf' fixing is refused."""
    bench_csv(tmp_path / "x.csv")
    df = pd.read_csv(tmp_path / "x.csv")
    df.loc[100, "rate_pct"] = math.inf
    df.to_csv(tmp_path / "x.csv", index=False)
    with pytest.raises(CostConfigError, match="non-numeric"):
        load_benchmark(tmp_path / "x.csv", "USD")
