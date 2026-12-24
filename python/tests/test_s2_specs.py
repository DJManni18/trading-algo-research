"""Study 2 market table and strategy config."""

import pytest

from tradealgo.s2.specs import load_markets, load_strategy
from tradealgo.studies import load_study

SPECS = __import__("pathlib").Path(__file__).resolve().parents[2] / "data/specs/fusion_s2.json"


def test_strategy_config_matches_preregistration() -> None:
    s = load_strategy()
    assert s.risk_per_trade == 0.005 and s.account_aud == 5000.0
    assert s.caps == {"equity": 0.015, "metals": 0.01, "energy": 0.01, "usdjpy": 0.005,
                      "total": 0.04}
    v1 = s.variants[1]
    assert (v1.ema_fast, v1.ema_slow, v1.breakout, v1.atr, v1.stop_atr) == (50, 100, 50, 100, 3.0)
    assert len(s.variants) <= 4


@pytest.mark.skipif(not SPECS.exists(), reason="MT5 specs not fetched on this machine")
def test_markets_load_with_specs_and_clusters() -> None:
    m, prio, fx = load_markets(load_study("s2").symbols)
    assert set(m) == set(prio) and len(m) == 10
    assert {k for k, v in m.items() if v.cluster == "equity"} == {
        "US500", "EUSTX50", "HK50", "JPN225", "AUDJPY"}
    assert m["XTIUSD"].triple_weekday == 5 and m["XAUUSD"].triple_weekday == 3   # B3
    assert m["HK50"].quote_ccy == "HKD" and m["JPN225"].quote_ccy == "JPY"
    assert fx == ["AUDUSD", "USDJPY", "EURAUD", "USDHKD"]


def test_quote_currency_is_the_profit_currency() -> None:
    from tradealgo.s2.specs import load_markets
    from tradealgo.studies import load_study
    m, _, _ = load_markets(load_study("s2").symbols)
    want = {"US500": "USD", "EUSTX50": "EUR", "HK50": "HKD", "JPN225": "JPY", "AUDJPY": "JPY",
            "XAUUSD": "USD", "XAGUSD": "USD", "XTIUSD": "USD", "XNGUSD": "USD",
            "USDJPY": "JPY"}
    assert {k: v.quote_ccy for k, v in m.items()} == want
