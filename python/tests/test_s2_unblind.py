"""Study 2 Addendum M4: the unblind script. SYNTHETIC data only; every refusal is tested."""

from __future__ import annotations

import io
import json
from datetime import date

import numpy as np
import pandas as pd
import pytest

from tradealgo.s2 import unblind as U  # noqa: N812
from tradealgo.s2.costs import Commission, Dividends, Financing, synthetic
from tradealgo.s2.engine import MarketBars
from tradealgo.s2.fx import PointInTimeFX
from tradealgo.s2.specs import Market, Params

OK = U.Checks(code_hash="a" * 64, recorded_hash="a" * 64, cost_blockers={},
              cost_config_error=None, spread_complete=True, spread_reasons=[], blind=False)


class Tty(io.StringIO):
    def isatty(self) -> bool:
        return True


def check(**kw) -> U.Checks:
    return U.Checks(**{**OK.__dict__, **kw})


@pytest.mark.parametrize("bad, msg", [
    ({"code_hash": "b" * 64}, "code hash"),
    ({"cost_blockers": {3: "Index financing - PENDING"}}, "cost items pending: 3"),
    ({"cost_config_error": "markets must be exactly"}, "cost config refused"),
    ({"spread_complete": False, "spread_reasons": ["the window runs to 2027-01-31"]},
     "spread window incomplete"),
    ({"blind": True}, "blind: true"),
])
def test_each_precondition_refuses_alone(bad, msg) -> None:
    asked = []
    with pytest.raises(U.UnblindRefusedError, match=msg):
        U.preflight(check(**bad), stdin=Tty(), prompt=lambda p: asked.append(p) or U.PHRASE)
    assert asked == []                         # the phrase is never asked while one fails


def test_all_failures_are_listed_together() -> None:
    c = check(code_hash="b" * 64, cost_blockers={1: "x"}, blind=True)
    with pytest.raises(U.UnblindRefusedError) as e:
        U.preflight(c, stdin=Tty(), prompt=lambda p: U.PHRASE)
    assert all(s in str(e.value) for s in ("code hash", "cost items", "blind"))


def test_non_interactive_console_is_refused_even_with_the_phrase() -> None:
    with pytest.raises(U.UnblindRefusedError, match="interactive"):
        U.preflight(OK, stdin=io.StringIO(U.PHRASE + "\n"), prompt=lambda p: U.PHRASE)


@pytest.mark.parametrize("typed", ["unblind study 2", "UNBLIND STUDY 2 ", "UNBLIND", "",
                                   "yes"])
def test_wrong_phrase_is_refused(typed) -> None:
    with pytest.raises(U.UnblindRefusedError, match="not typed exactly"):
        U.preflight(OK, stdin=Tty(), prompt=lambda p: typed)


def test_exact_phrase_in_an_interactive_console_passes() -> None:
    U.preflight(OK, stdin=Tty(), prompt=lambda p: U.PHRASE)


def test_main_refuses_before_loading_any_data(tmp_path) -> None:
    loaded = []
    with pytest.raises(U.UnblindRefusedError):
        U.main(stdin=Tty(), prompt=lambda p: U.PHRASE, checks=check(blind=True),
               load_inputs=lambda: loaded.append(1), out_root=tmp_path)
    with pytest.raises(U.UnblindRefusedError):
        U.main(stdin=io.StringIO(""), prompt=lambda p: U.PHRASE, checks=OK,
               load_inputs=lambda: loaded.append(1), out_root=tmp_path)
    assert loaded == [] and not any(tmp_path.iterdir())


def test_real_checks_refuse_now() -> None:
    """On this machine today: hash reopened or blockers pending, window incomplete, blind."""
    c = U._real_checks()
    why = U.refusals(c)
    assert c.blind and c.cost_blockers and not c.spread_complete
    assert any("blind" in w for w in why) and any("spread window" in w for w in why)


# ---- a whole verdict on synthetic data --------------------------------------------------------
NAMES = [("US500", "equity", "indices", "USD", 1.0), ("HK50", "equity", "indices", "HKD", 1.0),
         ("XAUUSD", "metals", "metals", "USD", 100.0), ("XTIUSD", "energy", "energy", "USD",
                                                          100.0),
         ("USDJPY", "usdjpy", "fx", "JPY", 100000.0), ("AUDJPY", "equity", "fx", "JPY",
                                                     100000.0)]
BASE = {"US500": 2000.0, "HK50": 22000.0, "XAUUSD": 1300.0, "XTIUSD": 60.0, "USDJPY": 110.0,
        "AUDJPY": 85.0}


def _bars(rng, base, days, drift_sd=0.003):
    n = len(days)
    drift = np.repeat(rng.normal(0, drift_sd, n // 40 + 1), 40)[:n]
    c = base * np.exp(np.cumsum(drift + rng.normal(0, 0.01, n)))
    o = np.r_[c[0], c[:-1]] * (1 + rng.normal(0, 0.002, n))
    cu = (pd.to_datetime(pd.Series(days)) + pd.Timedelta(hours=17)).dt.tz_localize(
        "America/New_York").dt.tz_convert("UTC")
    return pd.DataFrame({"day": days, "open": o, "high": np.maximum(o, c) * 1.003,
                         "low": np.minimum(o, c) * 0.997, "close": c, "close_utc": cu})


def synthetic_inputs(n_random=6, end="2014-12-31", drift_sd=0.003, seed=7) -> U.Inputs:
    rng = np.random.default_rng(seed)
    days = list(pd.bdate_range("2012-06-01", end).date)
    data, roll_first, roll_last = {}, {}, {}
    for name, cl, sec, q, cs in NAMES:
        m = Market(name=name, symbol=name + ".r", kind="index", sector=sec, cluster=cl,
                   open_hour_ny=[18], quote_ccy=q, contract_size=cs, volume_min=0.01,
                   volume_step=0.01, point=0.01, triple_weekday=5)
        b = _bars(rng, BASE[name], days, drift_sd)
        off = None
        if name == "XTIUSD":
            off = pd.Series(np.linspace(3.0, 0.0, len(b)))
        data[name] = MarketBars(m, b, date(2013, 1, 2), offsets=off)
        alt = None if off is None else off * 1.1
        roll_first[name] = MarketBars(m, b, date(2013, 1, 2), offsets=alt)
        roll_last[name] = MarketBars(m, b, date(2013, 1, 2),
                                     offsets=None if off is None else off * 0.9)
    t = (pd.bdate_range("2012-05-01", pd.Timestamp(end) + pd.Timedelta(days=40))
         + pd.Timedelta(hours=21)).tz_localize("UTC")
    fx = PointInTimeFX({"AUDUSD": pd.Series(0.72, t), "USDJPY": pd.Series(110.0, t),
                        "EURAUD": pd.Series(1.55, t), "USDHKD": pd.Series(7.8, t)})
    costs = synthetic([x[0] for x in NAMES], spread_points=3.0, commission=0.0)
    costs = costs.model_copy(update={
        "commission": {"US500": Commission(kind="pct_notional", value=0.0001, per="round_turn")},
        "financing": {"HK50": Financing(kind="benchmark", benchmark="HKD", basis=365,
                                        m_long=[(date(2000, 1, 1), 0.025)],
                                        m_short=[(date(2000, 1, 1), 0.025)],
                                        short_credit=False)},
        "dividends": {"US500": Dividends(kind="annual_yield",
                                         yield_table=[(date(2000, 1, 1), 0.018)])},
        "benchmarks": {"HKD": [(date(2010, 1, 1), 0.005), (date(2014, 1, 1), 0.01)]}})
    p = {1: Params(ema_fast=8, ema_slow=20, breakout=10, atr=14, stop_atr=3.0),
         2: Params(ema_fast=8, ema_slow=20, breakout=20, atr=14, stop_atr=4.0),
         3: Params(ema_fast=8, ema_slow=20, breakout=5, atr=14, stop_atr=2.0)}
    return U.Inputs(data=data, roll_data={"first_day": roll_first, "last_day": roll_last},
                    variants=p, priority=[x[0] for x in NAMES],
                    caps={"equity": 0.015, "metals": 0.01, "energy": 0.01, "usdjpy": 0.005,
                          "total": 0.04}, risk_per_trade=0.005, account_aud=5000.0, fx=fx,
                    costs=costs, sectors={x[0]: x[2] for x in NAMES},
                    years=round((pd.Timestamp(end) - pd.Timestamp("2013-01-01")).days / 365.25,
                                4),
                    test_start=date(2013, 1, 2), test_end=pd.Timestamp(end).date(),
                    open_fn=lambda s: s.open_synthetic(), synthetic=True, strict_n=84,
                    strict_sharpes=[0.1, -0.2, 0.3, 0.05], n_random=n_random, processes=1)


FULL = {"end": "2016-12-30", "drift_sd": 0.0015}     # long enough for the J2 median check


@pytest.fixture(scope="module")
def result():
    return U.verdict(synthetic_inputs(**FULL))


def test_j2_median_failure_stops_the_verdict_without_criteria() -> None:
    """Two years of data: the random runs fall short of the strategy's count -> J2 stop."""
    r = U.verdict(synthetic_inputs())
    assert r["go"] is None and "J2" in r["stop"] and "information_only" not in r
    assert "criteria" not in r["official"]


def test_verdict_covers_everything_m4_lists(result) -> None:
    off = result["official"]
    assert set(off["criteria"]) == set(range(1, 9)) and set(off["tripwires"]) == {
        "sharpe", "win_rate", "log_equity_r2"}
    assert set(off["e1"]) == {2, 5, 6} and off["e1_inputs"] is not None
    assert set(result["roll_versions"]) == {"first_day", "last_day"}
    for r in result["roll_versions"].values():
        assert set(r["criteria"]) == set(range(1, 9)) and r["e1"] is not None
        assert "random" in r and "stressed" in r
    assert set(off["random"]) >= {"p95_all", "p95_in_tol", "n_within", "median_ok"}
    assert set(off["trial_sharpes"]) == {1, 2, 3}
    info = result["information_only"]
    for k in ("summary", "by_market", "by_sector", "sharpe_interval_a3", "stress_x2",
              "mc_edge_halved_a4", "gross_edge_multiple_a4", "regimes", "excursions",
              "strict_dsr", "sensitivity_neighbours", "realistic_mode_d5",
              "random_filter_direction_i3", "benchmarks"):
        assert k in info, k
    assert info["strict_dsr"]["n_trials"] == 84
    assert set(info["realistic_mode_d5"]) == {"5000", "50000"}
    assert set(info["regimes"]) == {"trending", "ranging", "high_vol", "covid_2020",
                                    "hikes_2022"}
    assert set(info["benchmarks"]) == {"buy_and_hold_US500", "buy_and_hold_XAUUSD",
                                       "equal_risk_basket"}


def test_verdict_matches_a_direct_engine_run_and_go_logic(result) -> None:
    from tradealgo.s2 import validation as v
    inp = synthetic_inputs(**FULL)
    off = result["official"]
    assert off["n_trades"] == len(result["_trades"])
    assert off["metrics"]["sharpe"] == pytest.approx(
        v.sharpe_of(result["_daily"], 5000.0, inp.years))
    assert not off["criteria"][8]               # to 2016: two sub-periods are empty (NaN)
    rv = result["roll_variants_go"]
    if rv is not None:
        assert result["go"] == v.go_decision(off["all_8"], off["e1"], rv, off["tripwires"])
    assert sum(result["_trades"]["dividend_aud"].abs()) > 0           # US500 yield applied
    assert len(inp.data) == 6


def test_save_writes_everything_before_anything_is_shown(tmp_path, capsys) -> None:
    inp = synthetic_inputs(**FULL)
    cfg = tmp_path / "strategy.yaml"
    cfg.write_text("x: 1\n")
    seen = {}

    def load():
        return inp, [cfg]
    orig = U.save

    def spy(*a, **k):
        d = orig(*a, **k)
        seen["printed_before_save"] = capsys.readouterr().out
        seen["dir"] = d
        return d
    U.save = spy
    try:
        U.main(stdin=Tty(), prompt=lambda p: U.PHRASE, checks=OK, load_inputs=load,
               out_root=tmp_path / "runs")
    finally:
        U.save = orig
    assert seen["printed_before_save"] == ""
    d = seen["dir"]
    for f in ("inputs.json", "verdict.json", "trades.csv", "daily_equity.csv",
              "config/strategy.yaml"):
        assert (d / f).exists(), f
    meta = json.loads((d / "inputs.json").read_text())
    assert meta["code_hash"] == "a" * 64 and set(meta["data_hash"]) == set(inp.data)
    out = capsys.readouterr().out
    assert "saved to" in out and "GO:" in out


def test_logged_sharpes_reads_latest_per_variant(tmp_path) -> None:
    import sqlite3
    db = tmp_path / "e.sqlite"
    with sqlite3.connect(db) as c:
        c.execute("CREATE TABLE runs (variant_hash TEXT, metrics_json TEXT, status TEXT, "
                  "started_utc TEXT)")
        c.executemany("INSERT INTO runs VALUES (?,?,?,?)", [
            ("a", '{"sharpe": 0.1}', "done", "1"), ("a", '{"sharpe": 0.4}', "done", "2"),
            ("b", '{"x": 1}', "done", "1"), ("c", '{"sharpe": 0.9}', "failed", "1"),
            ("d", '{"sharpe": -0.2}', "done", "3")])
    assert sorted(U.logged_sharpes(db)) == [-0.2, 0.4]


def test_cli_command_refuses_here_without_running_anything(capsys) -> None:
    from tradealgo.cli import main
    assert main(["s2-unblind"]) == 2            # refused: reopened code / blind / window
    out = capsys.readouterr().out
    assert "refused" in out and "blind: true" in out
