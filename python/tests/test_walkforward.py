"""Walk-forward selection rules (docs/VALIDATION_PROTOCOL.md §2-§5) on constructed runs."""

from __future__ import annotations

from dataclasses import replace

import numpy as np
import pandas as pd
import pytest
import yaml

from tradealgo.config import CONFIG_DIR
from tradealgo.validation import walkforward as wf

VCFG = yaml.safe_load((CONFIG_DIR / "validation.yaml").read_text("utf-8"))
SEL, ADD = VCFG["selection"], VCFG["add_ons"]
GRID = yaml.safe_load((CONFIG_DIR / "strategies" / "trend_breakout.yaml").read_text())["grid"]
INST = ["EURUSD", "GBPUSD"]
DAYS = pd.bdate_range("2010-01-01", "2014-12-31")
NOISE = np.random.default_rng(0).normal(0, 0.004, len(DAYS))
W = wf.make_windows(2014, 2014, 4, pd.Timestamp("2010-10-15"))[0]


def _run(mu: float, n_each: int = 60, noise: np.ndarray = NOISE) -> wf.Run:
    """Daily equity with mean return mu (same noise for every point: Sharpe ranks like mu)."""
    eq = pd.Series(5000 * np.cumprod(1 + mu + noise), index=DAYS)
    d = pd.date_range("2011-01-03", "2013-12-20", periods=n_each).normalize()
    ent = pd.DataFrame({"instrument": np.repeat(INST, n_each), "date": np.tile(d, 2)})
    return wf.Run(eq, ent)


def _runs(mu: dict[wf.Cfg, float] | None = None, default: float = 0.0) -> dict[wf.Cfg, wf.Run]:
    mu = mu or {}
    return {c: _run(mu.get(c, default)) for c in wf.grid_points(GRID, SEL["timeframes"])}


def test_windows_roll_yearly_and_window_one_starts_at_warmup() -> None:
    ws = wf.make_windows(2014, 2024, 4, pd.Timestamp("2010-10-15 21:00"))
    assert len(ws) == 11
    assert ws[0].is_start == pd.Timestamp("2010-10-15") and ws[0].is_end == pd.Timestamp(
        "2013-12-31")
    assert ws[1].is_start == pd.Timestamp("2011-01-01")
    assert ws[-1].is_start == pd.Timestamp("2020-01-01")
    assert ws[-1].oos_start == pd.Timestamp("2024-01-01", tz="UTC")
    assert all(w.is_end < w.oos_start.tz_localize(None) for w in ws)


def test_neighbours_are_face_neighbours_within_the_timeframe() -> None:
    centre = wf.Cfg("H1", 100, 48, 3.0)
    corner = wf.Cfg("H4", 50, 6, 2.0)
    assert len(wf.neighbours(centre, GRID)) == 6
    assert len(wf.neighbours(corner, GRID)) == 3
    assert all(n.tf == "H4" for n in wf.neighbours(corner, GRID))
    assert wf.centre_distance(centre, GRID) == 0 and wf.centre_distance(corner, GRID) == 3


def test_plateau_beats_a_lone_peak() -> None:
    peak = wf.Cfg("H1", 50, 24, 2.0)                       # corner, neighbours flat
    plateau = [wf.Cfg("H4", 100, 12, m) for m in (2.0, 3.0, 4.0)] + [
        wf.Cfg("H4", 50, 12, 3.0), wf.Cfg("H4", 200, 12, 3.0), wf.Cfg("H4", 100, 6, 3.0),
        wf.Cfg("H4", 100, 24, 3.0)]
    mu = {peak: 0.0012} | dict.fromkeys(plateau, 0.0007)
    p = wf.select(_runs(mu), W, GRID, INST, SEL)
    assert p.cfg == wf.Cfg("H4", 100, 12, 3.0)
    assert p.scores[peak]["sharpe"] > p.scores[p.cfg]["sharpe"]   # peak had the best raw S


def test_ineligible_points_are_never_picked_and_count_as_zero_neighbours() -> None:
    runs = _runs(default=0.0003)
    best = wf.Cfg("H1", 100, 48, 3.0)
    runs[best] = _run(0.002, n_each=4)                    # great but only 8 IS entries
    p = wf.select(runs, W, GRID, INST, SEL)
    assert p.cfg != best and not p.scores[best]["eligible"]
    nb = wf.neighbours(wf.Cfg("H1", 100, 48, 2.0), GRID)
    assert best in nb
    exp = np.mean([0.0 if c == best else p.scores[c]["sharpe"] for c in nb])
    assert p.scores[wf.Cfg("H1", 100, 48, 2.0)]["neigh_mean"] == pytest.approx(exp)


def test_floor_needs_every_instrument() -> None:
    r = _run(0.001)
    r.entries = r.entries[~((r.entries.instrument == "GBPUSD")
                            & (r.entries.index % 60 > 5))]        # GBPUSD: 6 entries
    ok, counts = wf.eligible(r.entries, W, INST, 100, 10)
    assert not ok and counts["GBPUSD"] < 10


def test_ties_prefer_raw_sharpe_then_centre_then_h1() -> None:
    p = wf.select(_runs(default=0.0004), W, GRID, INST, SEL)
    # all equal: interior beats faces (more eligible equal neighbours is the same score);
    # equal score and S -> centre distance 0 -> H1 before H4
    assert p.cfg == wf.Cfg("H1", 100, 48, 3.0)


def test_scores_ignore_everything_after_the_is_end() -> None:
    runs = _runs(default=0.0004)
    a = wf.select(runs, W, GRID, INST, SEL)
    for r in runs.values():
        late = r.daily.index > W.is_end
        r.daily[late] = r.daily[late] * np.linspace(0.2, 3, late.sum())
    b = wf.select(runs, W, GRID, INST, SEL)
    assert a.cfg == b.cfg
    assert all(a.scores[c]["score"] == b.scores[c]["score"] for c in a.scores)


def _with_add_ons(base: wf.Cfg, news_mu: dict[int, float], fri_mu: dict[int, float]):
    runs = _runs(default=0.0003)
    for flag, yr_mu in (("news_filter", news_mu), ("friday_cutoff", fri_mu)):
        mu = np.array([0.0003 + yr_mu.get(d.year, 0.0) for d in DAYS])
        eq = pd.Series(5000 * np.cumprod(1 + mu + NOISE), index=DAYS)
        runs[replace(base, **{flag: True})] = wf.Run(eq, runs[base].entries)
    return runs


def test_add_on_needs_gain_and_three_of_four_years() -> None:
    base = wf.Cfg("H1", 100, 48, 3.0)
    # big gain, but concentrated in one year: 1 of 4 positive -> rejected
    runs = _with_add_ons(base, {2012: 0.0030}, {})
    p = wf.decide_add_ons(wf.select(runs, W, GRID, INST, SEL), runs, INST, SEL, ADD)
    assert p.add_ons["news_filter"]["gain"] >= 0.10
    assert p.add_ons["news_filter"]["positive_years"] < 3
    assert p.add_ons["adopted"]["name"] is None and p.cfg == base
    # gain spread over all IS years -> adopted
    runs = _with_add_ons(base, dict.fromkeys(range(2010, 2014), 0.0006), {})
    p = wf.decide_add_ons(wf.select(runs, W, GRID, INST, SEL), runs, INST, SEL, ADD)
    assert p.add_ons["adopted"]["name"] == "news_filter" and p.cfg.news_filter


def test_small_gain_is_rejected_and_only_the_larger_add_on_is_adopted() -> None:
    base = wf.Cfg("H1", 100, 48, 3.0)
    runs = _with_add_ons(base, dict.fromkeys(range(2010, 2014), 0.00002), {})
    p = wf.decide_add_ons(wf.select(runs, W, GRID, INST, SEL), runs, INST, SEL, ADD)
    assert 0 < p.add_ons["news_filter"]["gain"] < 0.10 and p.add_ons["adopted"]["name"] is None
    runs = _with_add_ons(base, dict.fromkeys(range(2010, 2014), 0.0006),
                         dict.fromkeys(range(2010, 2014), 0.0010))
    p = wf.decide_add_ons(wf.select(runs, W, GRID, INST, SEL), runs, INST, SEL, ADD)
    assert p.add_ons["news_filter"]["qualifies"] and p.add_ons["friday_cutoff"]["qualifies"]
    assert p.cfg.friday_cutoff and not p.cfg.news_filter


def test_wfe_fails_when_is_return_is_not_positive() -> None:
    runs = _runs(default=-0.0004)
    p = wf.select(runs, W, GRID, INST, SEL)
    out = wf.wfe(runs[p.cfg].daily, pd.Timestamp("2014-01-01"), pd.Timestamp("2014-12-31"),
                 [p], runs, 0.5)
    assert out["is_ann_return_mean"] < 0 and not out["passed"] and np.isnan(out["wfe"])


# --- gate review 2026-12-18: test gaps ------------------------------------------------------
def test_tie_break_prefers_higher_raw_sharpe_at_equal_score() -> None:
    a, b = wf.Cfg("H1", 50, 24, 2.0), wf.Cfg("H1", 100, 48, 3.0)   # b is the centre
    info = {a: {"score": 1.0, "sharpe": 1.4}, b: {"score": 1.0, "sharpe": 1.2}}
    key = lambda c: wf.rank_key(c, info, GRID, {"H1": 0, "H4": 1})  # noqa: E731
    assert min([a, b], key=key) == a          # raw S beats centre distance


def test_add_on_gain_is_against_the_base_sharpe_not_the_score() -> None:
    base = wf.Cfg("H1", 100, 48, 3.0)
    runs = _runs(default=0.0)                  # flat neighbours: score << S(base)
    runs[base] = _run(0.0006)
    mu = np.full(len(DAYS), 0.0006) + 0.00001  # tiny, steady improvement
    eq = pd.Series(5000 * np.cumprod(1 + mu + NOISE), index=DAYS)
    runs[replace(base, news_filter=True)] = wf.Run(eq, runs[base].entries)
    runs[replace(base, friday_cutoff=True)] = runs[base]
    p = wf.select(runs, W, GRID, INST, SEL)
    assert p.cfg == base and p.base_score < p.base_sharpe - 0.10
    p = wf.decide_add_ons(p, runs, INST, SEL, ADD)
    assert p.add_ons["news_filter"]["gain"] < 0.10 and p.add_ons["adopted"]["name"] is None


def test_add_on_must_meet_the_floor() -> None:
    base = wf.Cfg("H1", 100, 48, 3.0)
    runs = _with_add_ons(base, dict.fromkeys(range(2010, 2014), 0.0006), {})
    nf = replace(base, news_filter=True)
    runs[nf] = wf.Run(runs[nf].daily, runs[nf].entries.iloc[::12])    # 10 IS entries
    p = wf.decide_add_ons(wf.select(runs, W, GRID, INST, SEL), runs, INST, SEL, ADD)
    assert p.add_ons["news_filter"]["gain"] >= 0.10 and not p.add_ons["news_filter"]["floor"]
    assert p.add_ons["adopted"]["name"] is None


def test_wfe_uses_the_final_configuration_with_its_add_on() -> None:
    base = wf.Cfg("H1", 100, 48, 3.0)
    runs = _with_add_ons(base, dict.fromkeys(range(2010, 2014), 0.0006), {})
    p = wf.decide_add_ons(wf.select(runs, W, GRID, INST, SEL), runs, INST, SEL, ADD)
    assert p.cfg.news_filter
    out = wf.wfe(runs[base].daily, pd.Timestamp("2014-01-01"), pd.Timestamp("2014-12-31"),
                 [p], runs, 0.5)
    exp = wf.ann_return(wf.returns(runs[p.cfg].daily, W.is_start, W.is_end))
    assert out["is_ann_return_mean"] == pytest.approx(exp)


def test_no_eligible_point_gives_a_flat_year() -> None:
    """User decision 2026-12-18: floor not met anywhere -> no pick, no add-ons, flat year."""
    runs = {c: _run(0.001, n_each=3) for c in wf.grid_points(GRID, SEL["timeframes"])}
    p = wf.select(runs, W, GRID, INST, SEL)
    assert p.cfg is None and not any(v["eligible"] for v in p.scores.values())
    p = wf.decide_add_ons(p, runs, INST, SEL, ADD)
    assert p.cfg is None and p.add_ons["adopted"]["name"] is None
    ok = wf.select(_runs(default=0.0004), W, GRID, INST, SEL)
    out = wf.wfe(runs[wf.Cfg("H1", 100, 48, 3.0)].daily, pd.Timestamp("2014-01-01"),
                 pd.Timestamp("2014-12-31"), [p, ok], _runs(default=0.0004), 0.5)
    exp = wf.ann_return(wf.returns(_run(0.0004).daily, W.is_start, W.is_end))
    assert out["is_ann_return_mean"] == pytest.approx(exp)    # flat year left out of the mean
