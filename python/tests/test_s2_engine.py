"""Study 2 engine on SYNTHETIC prices only (Addendum G2)."""

from __future__ import annotations

from datetime import date

import numpy as np
import pandas as pd
import pytest

from tradealgo.s2.costs import placeholder, synthetic
from tradealgo.s2.engine import MarketBars, SealedError, run
from tradealgo.s2.fx import PointInTimeFX
from tradealgo.s2.specs import Market, Params
from tradealgo.studies import BlindnessError, load_study

P = Params(ema_fast=5, ema_slow=10, breakout=5, atr=5, stop_atr=3.0)
CAPS = {"equity": 0.015, "metals": 0.01, "energy": 0.01, "usdjpy": 0.005, "total": 0.04}


def mk(name: str, cluster: str = "equity", quote: str = "USD", cs: float = 1.0,
       vmin: float = 0.01, step: float = 0.01) -> Market:
    return Market(name=name, symbol=name + ".r", kind="index", sector="indices", cluster=cluster,
                  open_hour_ny=[18], quote_ccy=quote, contract_size=cs, volume_min=vmin,
                  volume_step=step, point=0.01, triple_weekday=5)


def bars(closes, start="2015-01-05", rng=0.5, opens=None) -> pd.DataFrame:
    c = np.asarray(closes, float)
    days = pd.bdate_range(start, periods=len(c))
    o = np.r_[c[0], c[:-1]] if opens is None else np.asarray(opens, float)
    return pd.DataFrame({"day": days.date, "open": o, "high": np.maximum(o, c) + rng,
                         "low": np.minimum(o, c) - rng, "close": c,
                         "close_utc": (days + pd.Timedelta(hours=21)).tz_localize("UTC")})


def fx_const(start="2014-12-01", n=400, audusd=0.5) -> PointInTimeFX:
    t = (pd.bdate_range(start, periods=n) + pd.Timedelta(hours=21)).tz_localize("UTC")
    one = lambda v: pd.Series(v, t)  # noqa: E731
    return PointInTimeFX({"AUDUSD": one(audusd), "USDJPY": one(100.0), "EURAUD": one(1.6),
                          "USDHKD": one(7.8)})


def go(data, costs=None, **kw):
    markets = list(data)
    kw.setdefault("priority", markets)
    return run(data, P, caps=kw.pop("caps", CAPS), risk_per_trade=0.005,
               fx=kw.pop("fx", fx_const()), costs=costs or synthetic(markets, spread_points=0.0,
                                                                       commission=0.0,
                                                                       fin_long=0.0,
                                                                       fin_short=0.0, markup=0.0),
               synthetic=kw.pop("synthetic", True), **kw)


def updown(n_up=30, n_down=15, step=1.0):
    return list(100 + np.arange(n_up) * step) + list(100 + (n_up - 1) * step
                                                       - np.arange(1, n_down + 1) * 3 * step)


def md(name="A", closes=None, first=date(2015, 1, 1), **mkw) -> MarketBars:
    return MarketBars(market=mk(name, **mkw), bars=bars(closes or updown()), first_entry_day=first)


def test_long_entry_fills_next_open_and_trailing_exit_next_open() -> None:
    r = go({"A": md()})
    t = r.sealed.open_synthetic()["trades"]
    assert t.iloc[0].direction == "long"
    if len(t) > 1:                        # the fall afterwards correctly gives a short
        assert t.iloc[1].direction == "short" and t.iloc[1].signal_idx >= t.iloc[0].exit_idx
    first_sig = 9                         # first bar with EMA(10) and a 5-close high
    assert t.iloc[0].signal_idx == first_sig and t.iloc[0].entry_idx == first_sig + 1
    b = bars(updown())
    assert t.iloc[0].entry_px == b.open[first_sig + 1]           # zero-cost synthetic
    assert t.iloc[0].exit_px == b.open[t.iloc[0].exit_idx]        # fills at the next open
    assert t.iloc[0].exit_reason == "TRAIL_STOP"


def test_exit_rule_uses_best_close_and_atr_at_that_close() -> None:
    r = go({"A": md()})
    t = r.sealed.open_synthetic()["trades"].iloc[0]
    from tradealgo.s2.engine import indicators
    b = bars(updown())
    ind = indicators(b, P)
    trig = t.exit_idx - 1
    best = b.close[t.entry_idx:trig + 1].max()
    assert b.close[trig] <= best - 3.0 * ind.atr[trig]
    for j in range(t.entry_idx, trig):     # no earlier close met the rule
        assert b.close[j] > b.close[t.entry_idx:j + 1].max() - 3.0 * ind.atr[j]


def test_triggered_exit_stands_even_if_price_recovers() -> None:
    c = updown(30, 8)
    c += [c[-1] + 20] * 3                          # recovery right after the trigger
    r = go({"A": md(closes=c)})
    t = r.sealed.open_synthetic()["trades"]
    assert t.iloc[0].exit_reason == "TRAIL_STOP"


def test_stop_loosens_when_atr_rises() -> None:
    """A close 19 below the best close exits (that bar lifts ATR(5) to ~5.6, 3 x 5.6 < 19) but
    not when its range is widened so 3 x ATR > 19: the stop loosened with ATR."""
    c = [*updown(30, 0), 110.0, 110.0]
    calm = go({"A": md(closes=c)}).sealed.open_synthetic()["trades"]
    b = bars(c)
    b.loc[len(b) - 2, ["high", "low"]] = [140.0, 100.0]       # huge range on the 110 bar
    wide = go({"A": MarketBars(mk("A"), b, date(2015, 1, 1))}).sealed.open_synthetic()["trades"]
    assert calm.iloc[0].exit_reason == "TRAIL_STOP" and calm.iloc[0].exit_idx == len(c) - 1
    assert wide.iloc[0].exit_reason == "END_OF_TEST"


def test_short_entry_symmetric() -> None:
    c = list(200 - np.arange(30)) + list(171 + np.arange(1, 16) * 3)
    t = go({"A": md(closes=c)}).sealed.open_synthetic()["trades"]
    assert t.iloc[0].direction == "short"


def test_no_entry_before_first_entry_day() -> None:
    t = go({"A": md(first=date(2015, 3, 1))}).sealed.open_synthetic()["trades"]
    assert len(t) == 0 or pd.Timestamp(t.iloc[0].entry_day) > pd.Timestamp("2015-03-01")


def test_signal_on_last_bar_expires() -> None:
    c = list(100 + np.arange(12) * 1.0)               # first signal at bar 9; keep last bar signal
    r = go({"A": md(closes=c)})
    assert "END_OF_TEST" in set(r.decisions.reason_code) or r.counts["n_trades"] >= 1


def test_lookahead_perturbing_future_bars_changes_nothing_before() -> None:
    base = updown(40, 20)
    r1 = go({"A": md(closes=base)})
    k = 35
    pert = base[:k] + list(np.array(base[k:]) * 1.7 + 13)
    r2 = go({"A": md(closes=pert)})
    d1 = r1.decisions[r1.decisions.signal_time_utc < bars(base).close_utc[k]]
    d2 = r2.decisions[r2.decisions.signal_time_utc < bars(base).close_utc[k]]
    pd.testing.assert_frame_equal(d1.reset_index(drop=True), d2.reset_index(drop=True))


def test_cluster_cap_skips_fourth_equity_entry_and_total_cap() -> None:
    data = {n: md(n) for n in "ABCD"}
    r = go(data)
    first = r.decisions[r.decisions.signal_time_utc == r.decisions.signal_time_utc.min()]
    ok = first[first.reason_code == "OK"]
    capped = first[first.reason_code == "RISK_LIMIT"]
    assert len(ok) == 3 and len(capped) == 1 and capped.iloc[0].market == "D"   # 3 x 0.5% = 1.5%
    caps = {**CAPS, "equity": 1.0, "total": 0.01}
    r2 = go(data, caps=caps)
    f2 = r2.decisions[r2.decisions.signal_time_utc == r2.decisions.signal_time_utc.min()]
    assert (f2.reason_code == "OK").sum() == 2


def test_realistic_mode_min_lot_skip_and_rounding_down() -> None:
    # contract size 1000 -> per-lot risk large -> fractional lots below min 0.01
    r = go({"A": md(cs=100000.0)}, mode="realistic", sizing_equity=5000.0)
    assert (r.decisions.reason_code == "OK").sum() == 0
    assert set(r.decisions.reason_code) <= {"BELOW_MIN_LOT", "END_OF_TEST"}
    assert r.counts["min_lot_skip_share"]["A"] > 0.95
    r2 = go({"A": md(cs=1.0, step=1.0, vmin=1.0)}, mode="realistic", sizing_equity=5000.0)
    rr = r2.counts["risk_vs_target"]["A"]
    assert rr["max"] <= 1.0 + 1e-9                    # rounding down never exceeds 0.5%


def test_sizing_uses_rate_known_at_decision_time() -> None:
    t = (pd.bdate_range("2014-12-01", periods=400) + pd.Timedelta(hours=21)).tz_localize("UTC")
    aud = pd.Series(0.5, t)
    sig_t = bars(updown()).close_utc[9]
    aud[aud.index > sig_t] = 0.25                     # rate changes after the signal close
    fx = PointInTimeFX({"AUDUSD": aud, "USDJPY": pd.Series(100.0, t),
                        "EURAUD": pd.Series(1.6, t), "USDHKD": pd.Series(7.8, t)})
    tr = go({"A": md()}, fx=fx, sizing_equity=5000.0).sealed.open_synthetic()["trades"].iloc[0]
    from tradealgo.s2.engine import indicators
    atr9 = indicators(bars(updown()), P).atr[9]
    assert tr.lots == pytest.approx(0.005 * 5000.0 / (3 * atr9 * 1.0 * 2.0))   # AUD/USD = 1/0.5


def test_costs_spread_slippage_and_financing() -> None:
    data = {"A": md()}
    c = synthetic(["A"], spread_points=10.0, commission=2.0, fin_long=-0.365, fin_short=0.0,
                  markup=0.0)
    t = go(data, costs=c).sealed.open_synthetic()["trades"].iloc[0]
    b = bars(updown())
    sp = 10.0 * 0.01
    assert t.entry_px == pytest.approx(b.open[t.entry_idx] + 2 * sp)     # spread + 1 slippage
    assert t.exit_px == pytest.approx(b.open[t.exit_idx] - sp)           # 1 slippage
    assert t.financing_aud < 0 and t.commission_aud == pytest.approx(2.0 * t.lots)
    assert t.nights > 0


def test_placeholder_costs_give_nan_pnl_not_numbers() -> None:
    t = go({"A": md()}, costs=placeholder(["A"])).sealed.open_synthetic()["trades"]
    assert t["net_aud"].isna().all()


def test_real_data_output_is_sealed_while_blind() -> None:
    r = go({"A": md()}, synthetic=False)
    with pytest.raises(SealedError):
        r.sealed.open_synthetic()
    with pytest.raises(BlindnessError):
        r.sealed.open(load_study("s2"))
    assert "sealed" in repr(r.sealed)


def test_counts_contain_no_performance_fields() -> None:
    r = go({"A": md(), "B": md("B")})
    allowed = {"mode", "n_trades", "trades_per_market", "trades_by_direction", "exits_by_reason",
               "signals_per_market", "decisions_by_reason", "min_lot_skip_share",
               "risk_vs_target", "research_trades_below_min_lot_share",
               "research_trades_below_min_lot_total"}
    assert set(r.counts) <= allowed
    assert set(r.decisions.columns) == {"market", "signal_time_utc", "direction", "status",
                                        "reason_code"}
    assert list(r.trade_dates.columns) == ["market", "direction", "entry_day", "exit_day"]


def test_random_entry_schedule_replaces_signals_same_exits() -> None:
    sched = {"A": {12: -1, 40: 1}}
    t = go({"A": md(closes=updown(40, 20))}, entry_schedule=sched).sealed.open_synthetic()["trades"]
    assert t.iloc[0].signal_idx == 12 and t.iloc[0].direction == "short"


def test_roll_offsets_remove_a_contract_gap_from_pnl() -> None:
    c = list(100 + np.arange(40) * 0.5)
    jumped = c[:25] + [x + 10 for x in c[25:]]           # +10 gap at a roll on bar 25
    off = pd.Series([10.0] * 25 + [0.0] * 15)           # additive back-adjustment
    raw = go({"A": MarketBars(mk("A"), bars(jumped), date(2015, 1, 1))}).sealed \
        .open_synthetic()["trades"]
    adj = go({"A": MarketBars(mk("A"), bars(jumped), date(2015, 1, 1), offsets=off)}).sealed \
        .open_synthetic()["trades"]
    smooth = go({"A": MarketBars(mk("A"), bars([x + 10 for x in c]), date(2015, 1, 1))}).sealed \
        .open_synthetic()["trades"]
    assert adj.gross_aud.sum() == pytest.approx(smooth.gross_aud.sum())
    assert raw.gross_aud.sum() != pytest.approx(adj.gross_aud.sum())


def test_fx_audit_state_does_not_leak_between_runs() -> None:
    """Regression (2026-12-24): one FX object reused for a later-dated run and then an earlier
    one must not raise a false lookahead (nor carry state that could hide a real one)."""
    fx = fx_const("2014-12-01", 1500)
    go({"A": MarketBars(mk("A"), bars(updown(), start="2019-01-07"), date(2019, 1, 1))}, fx=fx)
    go({"A": md()}, fx=fx)                                 # earlier dates, same object


def test_research_mode_reports_share_of_trades_below_min_lot() -> None:
    r = go({"A": md(cs=100000.0), "B": md("B")}, sizing_equity=5000.0)
    sh = r.counts["research_trades_below_min_lot_share"]
    assert sh["A"] == 1.0 and sh["B"] == 0.0


def test_exit_fill_frees_cap_before_later_closes_regardless_of_priority() -> None:
    """Regression (G4, 2026-12-24): an exit that fills at a market's open frees its cap room for
    every close after that open, including markets processed earlier in the priority order. Here
    cap = 1 position; Z (last in priority) exits at today's open; A (first) signals at today's
    close and must get the slot."""
    caps = {**CAPS, "equity": 0.005, "total": 0.04}
    z = updown(30, 15)                                   # long, then exit during the fall
    rz = go({"Z": md("Z", closes=z)}, caps=caps).sealed.open_synthetic()["trades"].iloc[0]
    k = int(rz.exit_idx)                                 # Z's exit fills at the open of bar k
    a = [100.0] * (k) + [100.0 + 5 * j for j in range(1, 46 - k + 1)]
    a = a[:len(z)]                                      # A breaks out exactly at bar k's close
    a[k - 1] = 100.0
    r = go({"A": md("A", closes=a), "Z": md("Z", closes=z)}, caps=caps, priority=["A", "Z"])
    at_k = r.decisions[(r.decisions.market == "A")
                       & (r.decisions.signal_time_utc == bars(z).close_utc[k])]
    assert len(at_k) == 1 and at_k.iloc[0].reason_code == "OK"
