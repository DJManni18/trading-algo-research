"""Study 2 engine on SYNTHETIC prices only (Addendum G2). Bars have gaps between each close and
the next open (H3), so fill-price and fill-timing errors show."""

from __future__ import annotations

from datetime import date

import numpy as np
import pandas as pd
import pytest

from tradealgo.s2.costs import placeholder, synthetic
from tradealgo.s2.engine import MarketBars, SealedError, indicators, run
from tradealgo.s2.financing import financing_nights
from tradealgo.s2.fx import PointInTimeFX
from tradealgo.s2.specs import Market, Params
from tradealgo.studies import BlindnessError, load_study

P = Params(ema_fast=5, ema_slow=10, breakout=5, atr=5, stop_atr=3.0)
CAPS = {"equity": 0.015, "metals": 0.01, "energy": 0.01, "usdjpy": 0.005, "total": 0.04}
GAP = 0.2                                     # |open - previous close| on every synthetic bar


def mk(name: str, cluster: str = "equity", quote: str = "USD", cs: float = 1.0,
       vmin: float = 0.01, step: float = 0.01, open_hour: list[int] | None = None) -> Market:
    return Market(name=name, symbol=name + ".r", kind="index", sector="indices", cluster=cluster,
                  open_hour_ny=open_hour or [18], quote_ccy=quote, contract_size=cs,
                  volume_min=vmin, volume_step=step, point=0.01, triple_weekday=5)


def bars(closes, start="2015-01-05", rng=0.5, opens=None, gap=GAP) -> pd.DataFrame:
    """Business-day bars closing 21:00 UTC; each open is the previous close +/- ``gap``."""
    c = np.asarray(closes, float)
    days = pd.bdate_range(start, periods=len(c))
    if opens is None:
        sign = np.where(np.arange(len(c)) % 2 == 0, 1.0, -1.0)
        o = np.r_[c[0], c[:-1]] + gap * sign
    else:
        o = np.asarray(opens, float)
    return pd.DataFrame({"day": days.date, "open": o, "high": np.maximum(o, c) + rng,
                         "low": np.minimum(o, c) - rng, "close": c,
                         "close_utc": (days + pd.Timedelta(hours=21)).tz_localize("UTC")})


def fx_series(start="2014-12-01", n=400, audusd=0.5) -> dict[str, pd.Series]:
    t = (pd.bdate_range(start, periods=n) + pd.Timedelta(hours=21)).tz_localize("UTC")
    one = lambda v: pd.Series(v, t)  # noqa: E731
    return {"AUDUSD": one(audusd), "USDJPY": one(100.0), "EURAUD": one(1.6),
            "USDHKD": one(7.8)}


def fx_const(start="2014-12-01", n=400, audusd=0.5) -> PointInTimeFX:
    return PointInTimeFX(fx_series(start, n, audusd))


def zero_costs(markets):
    return synthetic(markets, spread_points=0.0, commission=0.0, fin_long=0.0, fin_short=0.0,
                     markup=0.0)


def go(data, costs=None, **kw):
    markets = list(data)
    kw.setdefault("priority", markets)
    return run(data, P, caps=kw.pop("caps", CAPS), risk_per_trade=0.005,
               fx=kw.pop("fx", fx_const()), costs=costs or zero_costs(markets),
               synthetic=kw.pop("synthetic", True), **kw)


def updown(n_up=30, n_down=15, step=1.0):
    return list(100 + np.arange(n_up) * step) + list(100 + (n_up - 1) * step
                                                       - np.arange(1, n_down + 1) * 3 * step)


def downup(n_down=30, n_up=15, step=1.0):
    return list(200 - np.arange(n_down) * step) + list(200 - (n_down - 1) * step
                                                       + np.arange(1, n_up + 1) * 3 * step)


def md(name="A", closes=None, first=date(2015, 1, 1), start="2015-01-05", **mkw) -> MarketBars:
    return MarketBars(market=mk(name, **mkw), bars=bars(closes or updown(), start=start),
                      first_entry_day=first)


def trades_of(r):
    return r.sealed.open_synthetic()["trades"]


# ---- signals and exits ------------------------------------------------------------------------
def test_long_entry_fills_next_open_not_signal_close() -> None:
    t = trades_of(go({"A": md()}))
    first_sig = 9                         # first bar with EMA(10) and a 5-close high
    b = bars(updown())
    assert t.iloc[0].direction == "long"
    assert t.iloc[0].signal_idx == first_sig and t.iloc[0].entry_idx == first_sig + 1
    assert b.open[first_sig + 1] != b.close[first_sig]                     # gapped bars
    assert t.iloc[0].entry_px == b.open[first_sig + 1]                     # zero-cost synthetic
    assert t.iloc[0].exit_px == b.open[t.iloc[0].exit_idx]
    assert t.iloc[0].exit_reason == "TRAIL_STOP"


def test_exit_rule_uses_best_close_and_atr_at_that_close() -> None:
    t = trades_of(go({"A": md()})).iloc[0]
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
    assert trades_of(go({"A": md(closes=c)})).iloc[0].exit_reason == "TRAIL_STOP"


def test_stop_loosens_when_atr_rises() -> None:
    """A close 19 below the best close exits, but not when its range is widened so that
    3 x ATR > 19: the stop loosened with ATR."""
    c = [*updown(30, 0), 110.0, 110.0]
    calm = trades_of(go({"A": md(closes=c)}))
    b = bars(c)
    b.loc[len(b) - 2, ["high", "low"]] = [140.0, 100.0]       # huge range on the 110 bar
    wide = trades_of(go({"A": MarketBars(mk("A"), b, date(2015, 1, 1))}))
    assert calm.iloc[0].exit_reason == "TRAIL_STOP" and calm.iloc[0].exit_idx == len(c) - 1
    assert wide.iloc[0].exit_reason == "END_OF_TEST"


def test_short_entry_symmetric() -> None:
    assert trades_of(go({"A": md(closes=downup())})).iloc[0].direction == "short"


def test_no_entry_before_first_entry_day() -> None:
    t = trades_of(go({"A": md(first=date(2015, 3, 1))}))
    assert len(t) == 0 or pd.Timestamp(t.iloc[0].entry_day) > pd.Timestamp("2015-03-01")


def test_signal_on_last_bar_expires() -> None:
    c = list(100 + np.arange(12) * 1.0)
    r = go({"A": md(closes=c)}, caps={**CAPS, "equity": 0.0001})       # every entry capped
    last = r.decisions[r.decisions.signal_time_utc == bars(c).close_utc.iloc[-1]]
    assert list(last.reason_code) == ["END_OF_TEST"]


def test_lookahead_perturbing_future_bars_changes_nothing_before() -> None:
    base = updown(40, 20)
    r1 = go({"A": md(closes=base)})
    k = 35
    pert = base[:k] + list(np.array(base[k:]) * 1.7 + 13)
    r2 = go({"A": md(closes=pert)})
    cut = bars(base).close_utc[k]
    d1 = r1.decisions[r1.decisions.signal_time_utc < cut].reset_index(drop=True)
    d2 = r2.decisions[r2.decisions.signal_time_utc < cut].reset_index(drop=True)
    pd.testing.assert_frame_equal(d1, d2)


# ---- fills and costs (exact values; gapped opens) ------------------------------------------------
SP = 10.0 * 0.01                                   # 10 points x point 0.01


def _spread_costs(m="A", **kw):
    return synthetic([m], spread_points=10.0, **{"commission": 0.0, "fin_long": 0.0,
                                                 "fin_short": 0.0, "markup": 0.0, **kw})


def test_fill_prices_long_entry_and_exit() -> None:
    t = trades_of(go({"A": md()}, costs=_spread_costs())).iloc[0]
    b = bars(updown())
    assert t.entry_px == pytest.approx(b.open[t.entry_idx] + 2 * SP)     # spread + 1 slippage
    assert t.exit_px == pytest.approx(b.open[t.exit_idx] - SP)           # 1 slippage


def test_fill_prices_short_entry_and_exit() -> None:
    t = trades_of(go({"A": md(closes=downup())}, costs=_spread_costs())).iloc[0]
    b = bars(downup())
    assert t.direction == "short"
    assert t.entry_px == pytest.approx(b.open[t.entry_idx] - SP)         # 1 slippage
    assert t.exit_px == pytest.approx(b.open[t.exit_idx] + 2 * SP)       # spread + 1 slippage


def test_end_of_test_close_pays_full_exit_costs_long_and_short() -> None:
    up = list(100 + np.arange(30) * 1.0)                      # still long at the end
    t = trades_of(go({"A": md(closes=up)}, costs=_spread_costs())).iloc[-1]
    assert t.exit_reason == "END_OF_TEST" and t.exit_idx == len(up) - 1
    assert t.exit_px == pytest.approx(up[-1] - SP)
    dn = list(200 - np.arange(30) * 1.0)
    s = trades_of(go({"A": md(closes=dn)}, costs=_spread_costs())).iloc[-1]
    assert s.direction == "short" and s.exit_reason == "END_OF_TEST"
    assert s.exit_px == pytest.approx(dn[-1] + 2 * SP)


def test_commission_per_lot_round_turn() -> None:
    t = trades_of(go({"A": md()}, costs=_spread_costs(commission=4.5))).iloc[0]
    assert t.commission_aud == pytest.approx(4.5 * t.lots)
    assert t.net_aud == pytest.approx(t.gross_aud + t.financing_aud - t.commission_aud)


def test_sizing_uses_rate_known_at_decision_time() -> None:
    s = fx_series()
    sig_t = bars(updown()).close_utc[9]
    s["AUDUSD"] = s["AUDUSD"].where(s["AUDUSD"].index <= sig_t, 0.25)
    tr = trades_of(go({"A": md()}, fx=PointInTimeFX(s), sizing_equity=5000.0)).iloc[0]
    atr9 = indicators(bars(updown()), P).atr[9]
    assert tr.lots == pytest.approx(0.005 * 5000.0 / (3 * atr9 * 1.0 * 2.0))   # AUD/USD = 1/0.5


def test_placeholder_costs_give_nan_pnl_with_fixed_sizing() -> None:
    t = trades_of(go({"A": md()}, costs=placeholder(["A"]), sizing_equity=5000.0))
    assert len(t) and t["net_aud"].isna().all()


def test_nan_risk_raises_instead_of_ignoring_caps() -> None:
    with pytest.raises(ValueError, match="risk is not a positive finite"):
        go({"A": md(closes=updown(30, 15) + updown(30, 15))}, costs=placeholder(["A"]))


# ---- caps and timing ----------------------------------------------------------------------------
def test_cluster_cap_skips_fourth_equity_entry_and_total_cap() -> None:
    data = {n: md(n) for n in "ABCD"}
    r = go(data)
    first = r.decisions[r.decisions.signal_time_utc == r.decisions.signal_time_utc.min()]
    ok = first[first.reason_code == "OK"]
    capped = first[first.reason_code == "CLUSTER_CAP"]
    assert len(ok) == 3 and len(capped) == 1 and capped.iloc[0].market == "D"   # 3 x 0.5% = 1.5%
    r2 = go(data, caps={**CAPS, "equity": 1.0, "total": 0.01})
    f2 = r2.decisions[r2.decisions.signal_time_utc == r2.decisions.signal_time_utc.min()]
    assert (f2.reason_code == "OK").sum() == 2


def test_pending_entry_counts_toward_the_cap_before_it_fills() -> None:
    """Two markets signal at the same close with room for one: the second is capped although
    the first has not filled yet."""
    r = go({"A": md("A"), "B": md("B")}, caps={**CAPS, "equity": 0.005})
    first = r.decisions[r.decisions.signal_time_utc == r.decisions.signal_time_utc.min()]
    assert list(first.reason_code) == ["OK", "CLUSTER_CAP"]


def test_exit_fill_frees_cap_before_later_closes_regardless_of_priority() -> None:
    """Regression (G4, 2026-12-24): an exit that fills at a market's open frees its cap room for
    every close after that open, including markets processed earlier in the priority order."""
    caps = {**CAPS, "equity": 0.005, "total": 0.04}
    z = updown(30, 15)
    k = int(trades_of(go({"Z": md("Z", closes=z)}, caps=caps)).iloc[0].exit_idx)
    a = [100.0] * k + [100.0 + 5 * j for j in range(1, len(z) - k + 1)]
    r = go({"A": md("A", closes=a), "Z": md("Z", closes=z)}, caps=caps, priority=["A", "Z"])
    at_k = r.decisions[(r.decisions.market == "A")
                       & (r.decisions.signal_time_utc == bars(z).close_utc[k])]
    assert len(at_k) == 1 and at_k.iloc[0].reason_code == "OK"


def test_exit_over_the_weekend_frees_room_only_at_the_real_session_open() -> None:
    """H1: Z's exit triggers at Friday's close and fills at Monday's open (Sunday 18:00 NY). A
    market with an old 00:00 UTC close (Saturday 00:00 UTC) decides before that open, so it must
    still see the cap full; at its next close the room is free."""
    caps = {**CAPS, "equity": 0.005, "total": 0.04}
    z = updown(30, 15)
    k = int(trades_of(go({"Z": md("Z", closes=z)}, caps=caps)).iloc[0].exit_idx)
    z = z[:k] + [z[k - 1] + 0.5 * j for j in range(1, len(z) - k + 1)]   # no re-entry after exit
    start = (pd.Timestamp("2015-01-05") + pd.Timedelta(days=(-k) % 5)).date().isoformat()
    bz = bars(z, start=start)
    assert pd.Timestamp(bz.day[k]).weekday() == 0                      # Monday fill
    a = [100.0] * (k - 1) + [100.0 + 5 * j for j in range(1, len(z) - k + 2)]
    ba = bars(a, start=start)
    ba["close_utc"] = (pd.to_datetime(ba["day"]) + pd.Timedelta(days=1)).dt.tz_localize("UTC")
    first = date(2015, 1, 1)
    r = go({"A": MarketBars(mk("A"), ba, first), "Z": MarketBars(mk("Z"), bz, first)}, caps=caps,
           priority=["A", "Z"])
    da = r.decisions[r.decisions.market == "A"].reset_index(drop=True)
    assert da.signal_time_utc[0] == ba.close_utc[k - 1] and da.reason_code[0] == "CLUSTER_CAP"
    assert da.signal_time_utc[1] == ba.close_utc[k] and da.reason_code[1] == "OK"


def test_opens_are_never_before_the_previous_close_and_equal_instants_close_first() -> None:
    """FX opens at 17:00 NY (B2) = the previous close in summer: the open comes after every close
    at that instant, so a same-instant order elsewhere still sees the cap full."""
    caps = {**CAPS, "equity": 0.005, "total": 0.04}
    z = updown(30, 15)
    start = "2015-06-01"                                    # EDT: 17:00 NY = 21:00 UTC
    k = int(trades_of(go({"Z": md("Z", closes=z, start=start, open_hour=[17])},
                         caps=caps)).iloc[0].exit_idx)
    a = [100.0] * (k - 1) + [100.0 + 5 * j for j in range(1, len(z) - k + 2)]
    r = go({"A": md("A", closes=a, start=start), "Z": md("Z", closes=z, start=start,
                                                         open_hour=[17])},
           caps=caps, priority=["A", "Z"])
    da = r.decisions[r.decisions.market == "A"].reset_index(drop=True)
    assert da.reason_code[0] == "CLUSTER_CAP"              # same instant as Z's previous close


def test_realistic_mode_min_lot_skip_and_rounding_down() -> None:
    r = go({"A": md(cs=100000.0)}, mode="realistic", sizing_equity=5000.0)
    assert (r.decisions.reason_code == "OK").sum() == 0
    assert set(r.decisions.reason_code) <= {"BELOW_MIN_LOT", "END_OF_TEST"}
    assert r.counts["min_lot_skip_share"]["A"] > 0.95
    r2 = go({"A": md(cs=1.0, step=1.0, vmin=1.0)}, mode="realistic", sizing_equity=5000.0)
    assert r2.counts["risk_vs_target"]["A"]["max"] <= 1.0 + 1e-9


def test_research_mode_reports_share_of_trades_below_min_lot() -> None:
    r = go({"A": md(cs=100000.0), "B": md("B")}, sizing_equity=5000.0)
    sh = r.counts["research_trades_below_min_lot_share"]
    assert sh["A"] == 1.0 and sh["B"] == 0.0


def test_fx_audit_state_does_not_leak_between_runs() -> None:
    """Regression (2026-12-24): one FX object reused for a later-dated run and then an earlier
    one must not raise a false lookahead."""
    fx = fx_const("2014-12-01", 1500)
    go({"A": MarketBars(mk("A"), bars(updown(), start="2019-01-07"), date(2019, 1, 1))}, fx=fx)
    go({"A": md()}, fx=fx)


# ---- rolls (H4) ---------------------------------------------------------------------------------
def test_roll_offsets_remove_a_contract_gap_from_pnl() -> None:
    c = list(100 + np.arange(40) * 0.5)
    jumped = c[:25] + [x + 10 for x in c[25:]]           # +10 gap at a roll on bar 25
    off = pd.Series([10.0] * 25 + [0.0] * 15)           # additive back-adjustment
    first = date(2015, 1, 1)
    raw = trades_of(go({"A": MarketBars(mk("A"), bars(jumped, gap=0.0), first)}))
    adj = trades_of(go({"A": MarketBars(mk("A"), bars(jumped, gap=0.0), first, offsets=off)}))
    smooth = trades_of(go({"A": MarketBars(mk("A"), bars([x + 10 for x in c], gap=0.0), first)}))
    assert adj.gross_aud.sum() == pytest.approx(smooth.gross_aud.sum())
    assert raw.gross_aud.sum() != pytest.approx(adj.gross_aud.sum())


def test_roll_financing_uses_the_real_price_not_the_adjusted_one() -> None:
    c = updown()
    off = pd.Series(np.full(len(c), 50.0))               # constant shift: same trades
    fl = -0.0365
    plain = trades_of(go({"A": md(closes=c)}, costs=_spread_costs(fin_long=fl))).iloc[0]
    shifted = trades_of(go({"A": MarketBars(mk("A"), bars(c), date(2015, 1, 1), offsets=off)},
                           costs=_spread_costs(fin_long=fl))).iloc[0]
    assert shifted.entry_idx == plain.entry_idx and shifted.lots == pytest.approx(plain.lots)
    assert shifted.financing_aud == pytest.approx(plain.financing_aud)
    assert shifted.gross_aud == pytest.approx(plain.gross_aud)


def test_roll_offsets_must_be_finite_and_one_per_bar() -> None:
    with pytest.raises(ValueError, match="roll offsets"):
        go({"A": MarketBars(mk("A"), bars(updown()), date(2015, 1, 1),
                            offsets=pd.Series([0.0] * 3))})


# ---- blindness --------------------------------------------------------------------------------
def test_real_data_output_is_sealed_while_blind() -> None:
    r = go({"A": md()}, synthetic=False)
    with pytest.raises(SealedError):
        r.sealed.open_synthetic()
    with pytest.raises(BlindnessError):
        r.sealed.open(load_study("s2"))
    with pytest.raises(SealedError):
        r.sealed.derive(lambda p: p).open_synthetic()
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


# ---- second gate review: tests for the 10 missed plants (H3) -------------------------------------
def test_stop_hit_on_exact_equality_long_and_short() -> None:
    from tradealgo.s2.engine import stop_hit
    assert stop_hit(94.0, 100.0, 2.0, 3.0, 1) and not stop_hit(94.0001, 100.0, 2.0, 3.0, 1)
    assert stop_hit(106.0, 100.0, 2.0, 3.0, -1) and not stop_hit(105.9999, 100.0, 2.0, 3.0, -1)


def test_session_open_two_hour_markets_weekends_and_dst() -> None:
    from tradealgo.s2.timing import session_open_utc
    days = pd.Series([date(2015, 1, 7), date(2015, 1, 5), date(2015, 7, 6)])
    eu = session_open_utc(days, [19, 20])                       # the later hour is used
    assert eu[0] == pd.Timestamp("2015-01-07 01:00", tz="UTC")  # Tue 20:00 EST
    us = session_open_utc(days, [18])
    assert us[1] == pd.Timestamp("2015-01-04 23:00", tz="UTC")  # Monday bar: Sunday 18:00 EST
    hk = session_open_utc(days, [20, 21])
    assert hk[2] == pd.Timestamp("2015-07-06 01:00", tz="UTC")  # Sunday 21:00 EDT
    with pytest.raises(ValueError):
        session_open_utc(days, [9])


def test_open_never_at_or_before_the_previous_close() -> None:
    from tradealgo.s2.engine import AFTER, open_times
    cu = [pd.Timestamp("2015-01-06 00:00", tz="UTC"), pd.Timestamp("2015-01-07 00:00", tz="UTC")]
    so = [None, pd.Timestamp("2015-01-05 23:00", tz="UTC")]     # 18:00 NY, before 00:00 UTC
    assert open_times(cu, so) == [None, cu[0] + AFTER]
    so2 = [None, pd.Timestamp("2015-01-06 02:00", tz="UTC")]
    assert open_times(cu, so2)[1] == so2[1]


def test_old_utc_close_market_fills_at_its_next_open() -> None:
    b = bars(updown())
    b["close_utc"] = (pd.to_datetime(b["day"]) + pd.Timedelta(days=1)).dt.tz_localize("UTC")
    t = trades_of(go({"A": MarketBars(mk("A"), b, date(2015, 1, 1))}))
    assert len(t) >= 1 and (t.entry_idx == t.signal_idx + 1).all()
    assert t.iloc[0].exit_reason == "TRAIL_STOP"


def test_mark_to_market_uses_the_current_fx_rate() -> None:
    """Equity while a position is open: cash + (close - entry) x lots x AUD rate at that close.
    The rate changes from 0.5 to 0.25 after the entry; equity must use 0.25."""
    b = bars(updown())
    s = fx_series()
    t_change = b.close_utc[14]
    s["AUDUSD"] = s["AUDUSD"].where(s["AUDUSD"].index < t_change, 0.25)
    r = go({"A": md()}, fx=PointInTimeFX(s), sizing_equity=5000.0)
    pay = r.sealed.open_synthetic()
    t = pay["trades"].iloc[0]
    k = 16
    assert t.entry_idx < k < t.exit_idx
    eq_k = pay["equity"][b.close_utc[k]]
    assert eq_k == pytest.approx(5000.0 + (b.close[k] - t.entry_px) * t.lots * 4.0)


def test_market_ending_early_closes_there_and_frees_cap_room() -> None:
    """I1: a market whose data ends early (energy to 2024-04-05) closes at its own last close
    with full exit costs, and its cap room is free for the next close of every other market."""
    caps = {**CAPS, "equity": 0.005, "total": 0.04}
    up = list(100 + np.arange(40) * 1.0)
    e = md("E", closes=up[:25])                               # ends after 25 bars, still long
    a = md("A", closes=[100.0] * 24 + list(100 + np.arange(1, 17) * 1.0))   # breaks out late
    costs = synthetic(["E", "A"], spread_points=10.0, commission=0.0, fin_long=0.0,
                      fin_short=0.0, markup=0.0)
    r = go({"E": e, "A": a}, caps=caps, costs=costs, priority=["E", "A"])
    t = trades_of(r)
    te = t[t.market == "E"].iloc[0]
    assert te.exit_reason == "END_OF_TEST" and te.exit_idx == 24
    assert te.exit_px == pytest.approx(up[24] - SP)
    ta = t[t.market == "A"]
    assert len(ta) >= 1 and ta.iloc[0].signal_idx >= 24      # room freed at E's last close
    capped_after = r.decisions[(r.decisions.market == "A") & (r.decisions.reason_code
                                                             == "CLUSTER_CAP")]
    assert all(pd.Timestamp(x) < e.bars.close_utc[24] for x in capped_after.signal_time_utc)


# ---- third (fresh) blind round: tests for its misses (I5) ----------------------------------------
def test_exact_instant_tie_close_is_processed_before_the_open() -> None:
    """A's close is at exactly the instant Z's exit fills at Z's session open. Closes come
    first (H1), so A's decision at that instant still sees the cap full."""
    from tradealgo.s2.engine import open_times
    from tradealgo.s2.timing import session_open_utc
    caps = {**CAPS, "equity": 0.005, "total": 0.04}
    z = updown(30, 15)
    k = int(trades_of(go({"Z": md("Z", closes=z)}, caps=caps)).iloc[0].exit_idx)
    z = z[:k] + [z[k - 1] + 0.5 * j for j in range(1, len(z) - k + 1)]   # no re-entry
    bz = bars(z)
    zo = open_times(list(bz.close_utc), list(session_open_utc(bz["day"], [18])))
    a = [100.0] * (k - 1) + [100.0 + 5 * j for j in range(1, len(z) - k + 2)]
    ba = bars(a)
    cu = [*zo[1:], zo[-1] + pd.Timedelta(days=1)]                 # A close j = Z open j+1
    ba["close_utc"] = pd.Series(cu)
    first = date(2015, 1, 1)
    r = go({"A": MarketBars(mk("A"), ba, first), "Z": MarketBars(mk("Z"), bz, first)},
           caps=caps, priority=["A", "Z"])
    da = r.decisions[r.decisions.market == "A"].reset_index(drop=True)
    assert da.signal_time_utc[0] == zo[k]                               # exact tie
    assert da.reason_code[0] == "CLUSTER_CAP" and da.reason_code[1] == "OK"


def test_mark_to_market_never_uses_a_later_fx_rate() -> None:
    """The open-position value at close k uses the rate known at k, not a later one: AUDUSD
    halves only on the very last bar; equity before then must not see it."""
    b = bars(updown())
    s = fx_series()
    t_last = b.close_utc.iloc[-1]
    s["AUDUSD"] = s["AUDUSD"].where(s["AUDUSD"].index < t_last, 0.25)
    r = go({"A": md()}, fx=PointInTimeFX(s), sizing_equity=5000.0)
    pay = r.sealed.open_synthetic()
    t = pay["trades"].iloc[0]
    k = 16
    assert pay["equity"][b.close_utc[k]] == pytest.approx(
        5000.0 + (b.close[k] - t.entry_px) * t.lots * 2.0)


# ---- own mutation sweep before the final blind round (I5) ----------------------------------------
def test_entry_signals_match_an_independent_computation() -> None:
    rng = np.random.default_rng(3)
    c = list(100 + np.cumsum(rng.normal(0, 1, 200)))
    b = bars(c)
    ind = indicators(b, P)
    cs = pd.Series(c)
    hh = cs.rolling(P.breakout).max()
    ll = cs.rolling(P.breakout).min()
    ef = cs.ewm(span=P.ema_fast, adjust=False).mean()
    defined = ind["atr"].notna() & ind["ema_s"].notna() & hh.notna()
    want_l = defined & (ind.ema_f > ind.ema_s) & (cs >= hh)
    want_s = defined & (ind.ema_f < ind.ema_s) & (cs <= ll)
    assert (ind["long"] == want_l).all() and (ind["short"] == want_s).all()
    assert want_l.sum() > 3 and want_s.sum() > 3
    assert not ind["long"][ind["atr"].isna()].any()               # no signal before ATR exists
    assert len(ef) == len(c)


def test_roll_offsets_with_a_nan_are_rejected() -> None:
    b = bars(updown())
    off = pd.Series(0.0, index=range(len(b)))
    off[5] = np.nan
    with pytest.raises(ValueError, match="finite"):
        go({"A": MarketBars(mk("A"), b, date(2015, 1, 1), offsets=off)})


def test_final_equity_is_start_plus_all_net_and_end_close_flagged_at_close() -> None:
    closes = updown(30, 15) + list(100 + np.arange(1, 31) * 1.0)   # 2nd trade open at the end
    r = go({"A": md(closes=closes)}, costs=_spread_costs(), sizing_equity=5000.0)
    pay = r.sealed.open_synthetic()
    t = pay["trades"]
    assert len(t) >= 2 and t.iloc[-1].exit_reason == "END_OF_TEST"
    assert bool(t.iloc[-1].exit_at_close) and not bool(t.iloc[0].exit_at_close)
    assert pay["equity"].iloc[-1] == pytest.approx(5000.0 + t.net_aud.sum())


def test_stop_hit_on_the_last_bar_closes_there_with_costs() -> None:
    closes = updown(30, 15) + list(100 + np.arange(1, 21) * 1.0)
    k = len(closes)
    closes = [*closes, closes[-1] - 40.0]                            # stop hit on the last bar
    r = go({"A": md(closes=closes)}, costs=_spread_costs(), sizing_equity=5000.0)
    pay = r.sealed.open_synthetic()
    t = pay["trades"]
    last = t.iloc[-1]
    assert last.exit_idx == k and last.exit_reason == "END_OF_TEST"
    assert bool(last.exit_at_close)
    assert last.exit_px == pytest.approx(closes[-1] - SP)
    assert pay["equity"].iloc[-1] == pytest.approx(5000.0 + t.net_aud.sum())


def test_first_entry_day_and_test_end_are_inclusive() -> None:
    b = bars(updown())
    sig = int(trades_of(go({"A": md()})).iloc[0].signal_idx)
    d0 = b.day[sig]
    t = trades_of(go({"A": MarketBars(mk("A"), b, d0)}))
    assert t.iloc[0].signal_idx == sig                               # first day itself
    t2 = trades_of(go({"A": md()}, test_end=d0))
    assert len(t2) >= 1 and t2.iloc[0].signal_idx == sig            # last day itself


def test_session_open_hour_bounds_17_and_23_allowed() -> None:
    from tradealgo.s2.timing import session_open_utc
    days = pd.Series([date(2015, 1, 7)])
    assert session_open_utc(days, [23])[0] == pd.Timestamp("2015-01-07 04:00", tz="UTC")
    assert session_open_utc(days, [17])[0] == pd.Timestamp("2015-01-06 22:00", tz="UTC")
    for bad in ([16], [24]):
        with pytest.raises(ValueError):
            session_open_utc(days, bad)


# ---- J3(a): direct tests for the areas missed in round four --------------------------------------
def test_mark_to_market_is_from_the_entry_fill_including_costs() -> None:
    b = bars(updown())
    r = go({"A": md()}, costs=_spread_costs(), sizing_equity=5000.0)
    pay = r.sealed.open_synthetic()
    t = pay["trades"].iloc[0]
    assert t.entry_px != b.open[t.entry_idx]                   # entry paid spread + slippage
    k = t.entry_idx + 3
    assert pay["equity"][b.close_utc[k]] == pytest.approx(
        5000.0 + (b.close[k] - t.entry_px) * t.lots * 2.0)


def test_compounding_sizing_uses_cash_plus_open_mark_to_market() -> None:
    """sizing_equity=None: lots = 0.5% x (cash + open P&L) / risk per lot at decision time."""
    a = updown(40, 15)
    bb = [100.0] * 20 + list(100 + np.arange(1, 26) * 1.0) + [124.0] * 10
    r = go({"A": md("A", closes=a), "B": md("B", closes=bb)}, sizing_equity=None,
           caps={**CAPS, "equity": 1.0, "total": 1.0})
    pay = r.sealed.open_synthetic()
    t = pay["trades"]
    ta, tb = t[t.market == "A"].iloc[0], t[t.market == "B"].iloc[0]
    assert ta.entry_idx < tb.signal_idx < ta.exit_idx           # A open, in profit
    ba = bars(a)
    eq = 5000.0 + (ba.close[tb.signal_idx] - ta.entry_px) * ta.lots * 2.0
    ind = indicators(bars(bb), P)
    per_lot = 3.0 * ind.atr[tb.signal_idx] * 1.0 * 2.0
    assert eq > 5000.0
    assert tb.lots == pytest.approx(0.005 * eq / per_lot)


def test_triple_financing_on_the_mt5_weekday_given() -> None:
    """MT5 swap_rollover3days: 1 = Monday ... 5 = Friday. Wednesday = 3."""
    from tradealgo.s2.financing import financing_nights
    fl = -0.0365
    for mt5_day, name in ((3, "Wed"), (5, "Fri"), (1, "Mon")):
        m = mk("A").model_copy(update={"triple_weekday": mt5_day})
        t = trades_of(go({"A": MarketBars(m, bars(updown()), date(2015, 1, 1))},
                         costs=_spread_costs(fin_long=fl))).iloc[0]
        assert t.nights == financing_nights(t.entry_day, t.exit_day, name)


def test_realistic_lots_round_down_never_above_target_risk() -> None:
    ind = indicators(bars(updown()), P)
    sig = int(trades_of(go({"A": md()})).iloc[0].signal_idx)
    exact = 0.005 * 5000.0 / (3.0 * ind.atr[sig] * 2.0)
    step = exact / 10.7                                 # nearest would be 11 steps, down is 10
    r = go({"A": md(cs=1.0, step=step, vmin=step)}, mode="realistic", sizing_equity=5000.0)
    t = r.sealed.open_synthetic()["trades"].iloc[0]
    assert t.signal_idx == sig
    assert t.lots == pytest.approx(10 * step)
    assert t.lots <= exact + 1e-12


def test_atr_period_is_its_own_parameter_not_the_breakout() -> None:
    from tradealgo.strategy.indicators import atr as atr_fn
    q = Params(ema_fast=5, ema_slow=10, breakout=7, atr=13, stop_atr=3.0)
    b = bars(updown(60, 20))
    ind = indicators(b, q)
    want = atr_fn(b["high"], b["low"], b["close"], 13)
    np.testing.assert_allclose(ind["atr"].to_numpy(), want.to_numpy(), equal_nan=True)
    hh = b["close"].rolling(7).max()
    assert ((b["close"] >= hh) & ind["long"]).sum() == ind["long"].sum()


def test_period_counts_from_entry_days_in_random_runs() -> None:
    from tradealgo.s2.random_entries import _one, period_counts
    rng = np.random.default_rng(2)
    c = list(100 * np.exp(np.cumsum(rng.normal(0, 0.01, 3200))))
    data = {"A": MarketBars(mk("A"), bars(c, start="2012-01-02", gap=0.0), date(2013, 1, 1))}
    kw = {"priority": ["A"], "caps": CAPS, "risk_per_trade": 0.005,
          "fx": fx_const("2011-12-01", 3400), "costs": zero_costs(["A"]), "synthetic": True}
    res = _one((data, P, {"A": 40}, 5, "random", None, kw))
    from tradealgo.s2.random_entries import RandomEntryPolicy
    pol = RandomEntryPolicy(data, P, {"A": 40}, 5, "random")
    t = run(data, P, entry_policy=pol, **kw).trade_dates
    assert res["periods"] == period_counts(t["entry_day"])
    assert res["periods"] != period_counts(t["exit_day"])


def test_mt5_weekday_map_is_mt5_convention() -> None:
    from tradealgo.s2.engine import MT5_WEEKDAY
    assert MT5_WEEKDAY == {1: "Mon", 2: "Tue", 3: "Wed", 4: "Thu", 5: "Fri"}


# ---- Addendum K: account mechanics and the daily series ----------------------------------------
def _nightly(t, b, rate, aud=2.0, off=None):
    """K1: rate / 365 x weight x that night's real close x lots x size x AUD, nights E..X-1."""
    days = list(b["day"])
    tot, d = 0.0, t.entry_day
    while d < t.exit_day:
        if d.weekday() < 5:
            j = max(k for k, x in enumerate(days) if x <= d)
            real = b.close[j] - (0.0 if off is None else off[j])
            tot += rate / 365.0 * (3 if d.weekday() == 4 else 1) * real * t.lots * aud
        d += pd.Timedelta(days=1).to_pytimedelta()
    return tot


def test_financing_is_nightly_on_each_nights_real_close_long_and_short() -> None:
    fl, fs = -0.0365, 0.0146
    for closes, rate in ((updown(), fl), (downup(), fs)):
        b = bars(closes)
        t = trades_of(go({"A": md(closes=closes)}, costs=_spread_costs(fin_long=fl,
                                                                       fin_short=fs))).iloc[0]
        assert t.nights == financing_nights(t.entry_day, t.exit_day, "Fri") > 0
        assert t.financing_aud == pytest.approx(_nightly(t, b, rate))
        flat = t.entry_px * t.lots * 2.0 * rate / 365.0 * t.nights
        assert abs(t.financing_aud - flat) > 1e-6            # not the entry price x nights


def test_financing_uses_the_real_price_with_roll_offsets() -> None:
    b = bars(updown())
    off = pd.Series(np.linspace(5.0, 0.0, len(b)))
    md_ = MarketBars(mk("A"), b, date(2015, 1, 1), offsets=off)
    t = trades_of(go({"A": md_}, costs=_spread_costs(fin_long=-0.05))).iloc[0]
    adj = b.copy()
    adj["close"] = b["close"] + off
    assert t.financing_aud == pytest.approx(_nightly(t, adj, -0.05, off=off.to_numpy()))


def test_financing_holiday_night_uses_the_last_close_before_it() -> None:
    b = bars(updown()).drop(index=15).reset_index(drop=True)       # a weekday holiday
    t = trades_of(go({"A": MarketBars(mk("A"), b, date(2015, 1, 1))},
                     costs=_spread_costs(fin_long=-0.05))).iloc[0]
    assert t.entry_idx < 15 < t.exit_idx
    assert t.financing_aud == pytest.approx(_nightly(t, b, -0.05))


def test_exit_converts_at_the_rate_known_at_the_fill() -> None:
    """K1/S2: a rate stamped after the previous close but before the exit open is used."""
    b = bars(updown())
    t0 = trades_of(go({"A": md()})).iloc[0]
    s = fx_series()
    stamp = b.close_utc[t0.exit_idx - 1] + pd.Timedelta(minutes=90)
    assert stamp < pd.Timestamp(go({"A": md()}).sealed.open_synthetic()["trades"].iloc[0]
                                .exit_day.isoformat() + " 00:00", tz="UTC")
    a = s["AUDUSD"]
    s["AUDUSD"] = pd.concat([a[a.index < stamp], pd.Series([0.25], [stamp]),
                             a[a.index > stamp].clip(upper=0.25)]).sort_index()
    t = trades_of(go({"A": md()}, fx=PointInTimeFX(s))).iloc[0]
    assert t.gross_aud == pytest.approx((t.exit_px - t.entry_px) * t.lots * 4.0)   # 1 / 0.25


def test_half_commission_at_each_fill_and_daily_pnl_sums_to_trades() -> None:
    r = go({"A": md()}, costs=_spread_costs(commission=7.0, fin_long=-0.05),
           sizing_equity=5000.0)
    pay = r.sealed.open_synthetic()
    t = pay["trades"].iloc[0]
    eq, daily = pay["equity"], pay["daily_equity"]
    assert t.commission_aud == pytest.approx(7.0 * t.lots)
    b = bars(updown())
    before = eq[eq.index < b.close_utc[t.entry_idx]].iloc[-1]
    entry_day = daily[pd.Timestamp(t.entry_day)] - daily[daily.index < pd.Timestamp(
        t.entry_day)].iloc[-1]
    assert before == pytest.approx(5000.0)
    mark = (b.close[t.entry_idx] - t.entry_px) * t.lots * 2.0
    night = -0.05 / 365.0 * (3 if t.entry_day.weekday() == 4 else 1) * b.close[t.entry_idx] \
        * t.lots * 2.0                                             # rollover ending day E
    assert entry_day == pytest.approx(mark - 3.5 * t.lots + night)   # half paid at entry
    assert daily.iloc[-1] - 5000.0 == pytest.approx(pay["trades"]["net_aud"].sum(), abs=0.005)


def test_daily_series_starts_at_test_start_with_flat_days() -> None:
    pay = go({"A": md(first=date(2015, 1, 20))}).sealed.open_synthetic()
    d = pay["daily_equity"]
    b = bars(updown())
    want = [pd.Timestamp(x) for x in b["day"] if x >= date(2015, 1, 20)]
    assert list(d.index) == want and d.iloc[0] == 5000.0


def test_old_convention_close_pnl_belongs_to_its_own_trading_day() -> None:
    """K3: a bar closing at 00:00 UTC the next day keeps its P&L on its own trading date."""
    b = bars(updown())
    b["close_utc"] = (pd.to_datetime(b["day"]) + pd.Timedelta(days=1)).dt.tz_localize("UTC")
    pay = go({"A": MarketBars(mk("A"), b, date(2015, 1, 1))}).sealed.open_synthetic()
    t, d = pay["trades"].iloc[0], pay["daily_equity"]
    k = t.entry_idx + 2
    day_pnl = d[pd.Timestamp(b.day[k])] - d[pd.Timestamp(b.day[k - 1])]
    assert day_pnl == pytest.approx((b.close[k] - b.close[k - 1]) * t.lots * 2.0)


def test_sizing_sees_every_close_at_the_same_instant() -> None:
    """K1/S5: market B (later in priority) is marked before A sizes at the same close."""
    a = [100.0] * 25 + list(100 + np.arange(1, 21) * 1.0) + [119.0] * 5
    bb = updown(40, 10)
    data = {"A": md("A", closes=a), "B": md("B", closes=bb)}
    r = go(data, sizing_equity=None, caps={**CAPS, "equity": 1.0, "total": 1.0})
    pay = r.sealed.open_synthetic()
    t = pay["trades"]
    ta, tb = t[t.market == "A"].iloc[0], t[t.market == "B"].iloc[0]
    assert tb.entry_idx < ta.signal_idx < tb.exit_idx
    b_b = bars(bb)
    eq = 5000.0 + (b_b.close[ta.signal_idx] - tb.entry_px) * tb.lots * 2.0
    per_lot = 3.0 * indicators(bars(a), P).atr[ta.signal_idx] * 2.0
    assert ta.lots == pytest.approx(0.005 * eq / per_lot)


def test_end_of_test_exit_frees_room_for_a_decision_at_the_same_instant() -> None:
    """K1/S5 with H1 "at or after": B's last bar closes when A signals; A is first in
    priority but still sees B's room."""
    bb = updown(40, 0)[:30]
    a = [100.0] * 26 + list(100 + np.arange(1, 25) * 1.0)
    data = {"A": md("A", closes=a), "B": md("B", closes=bb)}
    caps = {**CAPS, "equity": 0.005, "total": 0.005}
    r = go(data, caps=caps)
    t = r.sealed.open_synthetic()["trades"]
    tb = t[t.market == "B"].iloc[0]
    assert tb.exit_reason == "END_OF_TEST" and tb.exit_idx == 29
    assert (t.market == "A").any() and t[t.market == "A"].signal_idx.min() == 29


def test_stress_replays_the_base_trade_list_without_reapplying_caps() -> None:
    """K6.3 (independent choice): criterion 5 reprices the same trades at stressed costs."""
    from tradealgo.s2.engine import ReplayEntries
    data = {"A": md("A"), "B": md("B", closes=updown(32, 15))}
    base = trades_of(go(data, costs=_spread_costs("A") .model_copy(update={
        "spread_points": {"A": 10.0, "B": 10.0}, "commission_aud_rt": {"A": 0.0, "B": 0.0},
        "fin_long": {"A": 0.0, "B": 0.0}, "fin_short": {"A": 0.0, "B": 0.0},
        "fin_markup": {"A": 0.0, "B": 0.0}}), caps={**CAPS, "equity": 0.005}))
    st = trades_of(go(data, entry_policy=ReplayEntries(base), caps={**CAPS, "equity": 0.0}))
    cols = ["market", "direction", "signal_idx", "entry_idx", "exit_idx"]
    pd.testing.assert_frame_equal(st[cols].reset_index(drop=True),
                                  base[cols].reset_index(drop=True))


def test_expected_max_sharpe_of_one_trial_is_zero() -> None:
    from tradealgo.s2.stats import expected_max_sr
    assert expected_max_sr(1, 0.04) == 0.0 and expected_max_sr(2, 0.04) > 0.0


def test_gross_at_mid_is_bid_to_bid_from_the_entry_open_long_short_and_end_of_test() -> None:
    """A4 / L2 (plant #16): gross at mid = price move only, from the entry bid (that bar's open),
    not from the entry fill. The spread is constant within a run, so bid-to-bid = mid-to-mid."""
    for closes in (updown(), downup()):
        b = bars(closes)
        t = trades_of(go({"A": md(closes=closes)}, costs=_spread_costs())).iloc[0]
        assert t.exit_reason == "TRAIL_STOP"
        d = 1 if t.direction == "long" else -1
        want = (b.open[t.exit_idx] - b.open[t.entry_idx]) * d * t.lots * 2.0
        assert t.gross_mid_aud == pytest.approx(want)
        assert t.gross_aud < t.gross_mid_aud                      # the fills pay the spread
    up = list(100 + np.arange(30) * 1.0)
    b = bars(up)
    t = trades_of(go({"A": md(closes=up)}, costs=_spread_costs())).iloc[-1]
    assert t.exit_reason == "END_OF_TEST"
    assert t.gross_mid_aud == pytest.approx((b.close[t.exit_idx] - b.open[t.entry_idx])
                                            * t.lots * 2.0)
