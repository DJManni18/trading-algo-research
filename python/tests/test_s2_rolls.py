"""H4 roll adjustment on SYNTHETIC contract prices only (no Databento data yet)."""

from __future__ import annotations

from datetime import date

import numpy as np
import pandas as pd
import pytest

from tests.test_s2_engine import bars, go, mk
from tradealgo.s2.engine import MarketBars
from tradealgo.s2.rolls import estimate, offsets


def _world(n=60, gap=5.0, expiry_idx=30, weights=None, noise=0.0, seed=0):
    """Contracts A (expires on day ``expiry_idx - 1``), B, C on business days; Fusion is
    (1 - w) A + w B with ``weights`` (default: A until expiry, then B)."""
    rng = np.random.default_rng(seed)
    days = list(pd.bdate_range("2016-01-04", periods=n).date)
    a = 50 + np.cumsum(rng.normal(0, 0.5, n))
    b = a + gap + np.cumsum(rng.normal(0, 0.05, n))
    c = b + gap
    w = np.zeros(n) if weights is None else np.asarray(weights, float)
    if weights is None:
        w[expiry_idx:] = 1.0
    f = (1 - w) * a + w * b + rng.normal(0, noise, n)
    rows = []
    for i, d in enumerate(days):
        if i < expiry_idx:
            rows.append((d, "A", days[expiry_idx - 1], a[i]))
        rows.append((d, "B", days[-1] + pd.Timedelta(days=30), b[i]))
        rows.append((d, "C", days[-1] + pd.Timedelta(days=60), c[i]))
    con = pd.DataFrame(rows, columns=["day", "contract", "expiry", "price"])
    fs = pd.Series(f, index=days)
    return fs, pd.Series(1.0, index=days), con, a, b, w


def held_change(a, b, w):
    """Daily return of the contract mix actually held: (1 - w_{t-1}) dA + w_{t-1} dB."""
    return (1 - w[:-1]) * np.diff(a) + w[:-1] * np.diff(b)


def test_jump_at_expiry_removes_the_gap_once() -> None:
    f, atr, con, a, b, w = _world()
    est = estimate(f, atr, con)
    cyc = est.cycles.iloc[0]
    assert cyc["how"] == "expiry" and cyc["window_first"] == cyc["window_last"] == f.index[30]
    off = offsets(est, pd.Series(f.index))
    adj = f.to_numpy() + off.to_numpy()
    rolled_at_last_close = np.r_[w[1:], 1.0]       # A's last close: the position moves to B
    assert np.diff(adj) == pytest.approx(held_change(a, b, rolled_at_last_close), abs=1e-9)
    assert off.iloc[-1] == 0.0


def test_gradual_blend_adjusted_changes_equal_the_held_contracts() -> None:
    w = np.r_[np.zeros(20), [0.2, 0.4, 0.6, 0.8], np.ones(36)]
    f, atr, con, a, b, w = _world(weights=w, expiry_idx=40)
    est = estimate(f, atr, con)
    cyc = est.cycles.iloc[0]
    assert cyc["window_first"] == f.index[20] and cyc["how"] == "blend"
    adj = f.to_numpy() + offsets(est, pd.Series(f.index)).to_numpy()
    assert np.diff(adj) == pytest.approx(held_change(a, b, w), abs=1e-9)
    assert est.daily.query("cycle == 0")["removed"].sum() == pytest.approx(
        np.sum(np.diff(w) * (b - a)[1:]))


def test_pricing_noise_does_not_accumulate() -> None:
    w = np.r_[np.zeros(20), [0.25, 0.5, 0.75], np.ones(37)]
    f, atr, con, a, b, w = _world(weights=w, expiry_idx=45, noise=0.02, seed=3)
    adj = f.to_numpy() + offsets(estimate(f, atr, con), pd.Series(f.index)).to_numpy()
    err = np.cumsum(np.diff(adj) - held_change(a, b, w))
    assert np.abs(err).max() < 0.2                               # gap 5: noise stays local


def test_small_gap_holds_the_weight() -> None:
    f, _, con, *_ = _world(gap=0.1)
    est = estimate(f, pd.Series(1.0, index=f.index), con)
    before = est.daily[est.daily.day < f.index[30]]
    assert (before["removed"] == 0).all() and (before["w"].dropna() == 0).all()


def test_stress_variants_move_the_whole_gap_to_one_window_day() -> None:
    w = np.r_[np.zeros(20), [0.2, 0.4, 0.6, 0.8], np.ones(36)]
    f, atr, con, *_ = _world(weights=w, expiry_idx=40)
    est = estimate(f, atr, con)
    days = pd.Series(f.index)
    base = offsets(est, days)
    tot = est.cycles.iloc[0]["total_removed"]
    for variant, k in (("first_day", 20), ("last_day", int(days[days == est.cycles.iloc[0]
                                                                   ["window_last"]].index[0]))):
        o = offsets(est, days, variant)
        assert o.iloc[0] == pytest.approx(base.iloc[0])           # same total
        steps = -np.diff(o.to_numpy())
        assert steps[k - 1] == pytest.approx(tot) and np.abs(np.delete(steps, k - 1)).max() < 1e-9
    with pytest.raises(ValueError):
        offsets(est, days, "middle")


def test_engine_pnl_with_estimated_offsets_excludes_the_roll_gap() -> None:
    """A long position held through a +5 contango roll: with the estimated offsets the trade
    earns the held contracts' moves; without them it books the gap as profit."""
    n = 60
    f, atr, con, *_ = _world(n=n, gap=5.0, expiry_idx=40, seed=1)
    rise = np.linspace(0, 30, n)                                   # a trend so the rule enters
    f = f + rise
    con = con.assign(price=con["price"] + con["day"].map(dict(zip(f.index, rise, strict=True))))
    est = estimate(f, atr, con)
    bb = bars(f.to_numpy(), start="2016-01-04", gap=0.0)
    first = date(2016, 1, 1)
    raw = go({"A": MarketBars(mk("A"), bb, first)}).sealed.open_synthetic()["trades"]
    adj = go({"A": MarketBars(mk("A"), bb, first, offsets=offsets(est, bb["day"]))}) \
        .sealed.open_synthetic()["trades"]
    assert len(raw) == len(adj) >= 1
    held_through = (adj.entry_idx < 40) & (adj.exit_idx >= 40)
    assert held_through.any()
    diff = (raw.gross_aud - adj.gross_aud)[held_through]
    assert diff.sum() == pytest.approx(5.0 * adj.lots[held_through].sum() * 2.0, rel=0.05)


# ---- Databento guards (fake client; no network, no key) ------------------------------------------
class _FakeClient:
    def __init__(self, cost: float) -> None:
        self.cost, self.downloads = cost, []
        outer = self

        class _Meta:
            @staticmethod
            def get_cost(**kw):
                return outer.cost

        class _TS:
            @staticmethod
            def get_range(**kw):
                outer.downloads.append(kw)
                raise AssertionError("must not download in this test")

        self.metadata, self.timeseries = _Meta(), _TS()


def test_databento_is_disabled_by_config(tmp_path) -> None:
    from tradealgo.s2.databento_rolls import DatabentoDisabledError, client, enabled, fetch
    assert enabled() is False                                   # Addendum I1
    cl = _FakeClient(cost=0.0)
    with pytest.raises(DatabentoDisabledError):
        fetch(tmp_path, cl=cl)
    with pytest.raises(DatabentoDisabledError):
        client()
    assert cl.downloads == []


def test_databento_refuses_above_the_cost_ceiling_without_downloading(tmp_path,
                                                                     monkeypatch) -> None:
    from tradealgo.s2 import databento_rolls as dbr
    from tradealgo.s2.databento_rolls import CostTooHighError, fetch
    monkeypatch.setattr(dbr, "enabled", lambda: True)          # guards still tested
    cl = _FakeClient(cost=20.01)                          # x2 products = 40.02 > 40
    with pytest.raises(CostTooHighError):
        fetch(tmp_path, cl=cl)
    assert cl.downloads == [] and not any(tmp_path.iterdir())


def test_databento_never_requests_2025_or_before_2010_06(tmp_path, monkeypatch) -> None:
    from tradealgo.s2 import databento_rolls as dbr
    from tradealgo.s2.databento_rolls import END, fetch, quote
    monkeypatch.setattr(dbr, "enabled", lambda: True)
    cl = _FakeClient(cost=1.0)
    with pytest.raises(ValueError, match="H4"):
        fetch(tmp_path, cl=cl, end="2025-01-02T00:00:00Z")
    with pytest.raises(ValueError, match="H4"):
        quote(cl, ["CL"], start="2010-01-01T00:00:00Z")
    assert pd.Timestamp(END) == pd.Timestamp("2025-01-01T00:00:00Z")    # exclusive end


def test_contract_prices_at_fusion_close_and_expiry_from_front_month() -> None:
    from tradealgo.s2.databento_rolls import OPEN_EXPIRY, contracts_at_close
    days = pd.Series(pd.bdate_range("2016-03-01", periods=3).date)
    close = pd.Series([pd.Timestamp(f"{d} 22:00", tz="UTC") for d in days])   # 17:00 NY (EST)
    rows = []
    for k, d in enumerate(days):
        for hh, px in ((20, 10.0), (21, 11.0), (22, 99.0)):   # bar 21:00-22:00 ends at close
            t = pd.Timestamp(f"{d} {hh}:00", tz="UTC")
            sess = k + (hh == 22)                    # the 22:00 bar opens the next session
            rows.append((t, 1, "CL.c.0" if sess < 2 else "CL.c.1", px + k))
            rows.append((t, 2, "CL.c.1" if sess < 2 else "CL.c.0", px + k + 5))
    h = pd.DataFrame(rows, columns=["ts_event", "instrument_id", "symbol", "close"])
    out = contracts_at_close(h, close, days)
    p1 = out[(out.contract == 1)].sort_values("day")
    assert list(p1.price) == [11.0, 12.0, 13.0]               # never the 22:00-23:00 bar
    exp = out.drop_duplicates("contract").set_index("contract")["expiry"]
    assert exp[1] == days[1] and exp[2] == OPEN_EXPIRY


def test_contract_price_lookup_never_uses_a_bar_ending_after_the_close() -> None:
    from tradealgo.s2.databento_rolls import contracts_at_close
    days = pd.Series([date(2013, 3, 4)])
    close = pd.Series([pd.Timestamp("2013-03-04 22:40", tz="UTC")])
    h = pd.DataFrame({"ts_event": [pd.Timestamp("2013-03-04 21:00", tz="UTC"),
                                   pd.Timestamp("2013-03-04 22:00", tz="UTC")],
                      "instrument_id": [1, 1], "symbol": ["CL.c.0", "CL.c.0"],
                      "close": [10.0, 99.0]})                  # ends 22:00 and 23:00
    out = contracts_at_close(h, close, days)
    assert list(out.price) == [10.0]                            # nearest would be 99 (later)


def test_roll_window_opens_on_the_first_day_w_leaves_zero() -> None:
    w = np.r_[np.zeros(20), [0.02, 0.4, 0.7], np.ones(37)]
    f, atr, con, *_ = _world(weights=w, expiry_idx=45)
    est = estimate(f, atr, con)
    assert est.cycles.iloc[0]["window_first"] == f.index[20]
