"""Risk limits: each rule fires with the right reason; gold counts as USD exposure."""

from __future__ import annotations

import pandas as pd

from tradealgo.config import load_base
from tradealgo.core.decisions import ReasonCode
from tradealgo.risk.limits import OpenRisk, RiskLimits

CFG = load_base().risk
PAIRS = {"EURUSD": ("EUR", "USD"), "GBPUSD": ("GBP", "USD"), "USDJPY": ("USD", "JPY"),
         "XAUUSD": ("XAU", "USD"), "AUDUSD": ("AUD", "USD")}
WED = pd.Timestamp("2024-03-06 15:00", tz="UTC")


def _rl(mode: str = "research", cfg=CFG) -> RiskLimits:
    return RiskLimits(cfg, mode, PAIRS)


def test_ok_when_nothing_open() -> None:
    assert _rl().check_entry(OpenRisk("EURUSD", 1, 0.005), [], 5000, WED).ok


def test_currency_exposure_counts_gold_as_usd() -> None:
    rl = _rl()
    open_ = [OpenRisk("EURUSD", 1, 0.005), OpenRisk("XAUUSD", 1, 0.005)]  # USD -1.0%
    c = rl.check_entry(OpenRisk("AUDUSD", 1, 0.005), open_, 5000, WED)
    assert c.reason is ReasonCode.RISK_LIMIT and c.values["limit"] == "currency_exposure:USD"
    # a USD-long trade reduces the exposure and is allowed
    assert rl.check_entry(OpenRisk("USDJPY", 1, 0.005), open_, 5000, WED).ok


def test_long_eur_plus_short_jpy_pair_is_double_usd_short() -> None:
    rl = _rl()
    open_ = [OpenRisk("EURUSD", 1, 0.005), OpenRisk("USDJPY", -1, 0.005)]
    assert rl.exposure(open_)["USD"] == -0.01
    c = rl.check_entry(OpenRisk("GBPUSD", 1, 0.005), open_, 5000, WED)
    assert c.values["limit"] == "currency_exposure:USD"


def test_max_open_positions_and_duplicates() -> None:
    rl = _rl()
    open_ = [OpenRisk("EURUSD", 1, 0.005), OpenRisk("USDJPY", 1, 0.005),
             OpenRisk("XAUUSD", -1, 0.005)]
    c = rl.check_entry(OpenRisk("AUDUSD", -1, 0.005), open_, 5000, WED)
    assert c.reason is ReasonCode.RISK_LIMIT and c.values["limit"] == "max_open_positions"
    d = rl.check_entry(OpenRisk("EURUSD", -1, 0.005), open_[:1], 5000, WED)
    assert d.reason is ReasonCode.DUPLICATE_SIGNAL


def test_daily_loss_blocks_until_next_roll() -> None:
    rl = _rl()
    rl.on_day_roll(1, 5000)
    c = rl.check_entry(OpenRisk("EURUSD", 1, 0.005), [], 4900, WED)  # -2.0%
    assert c.reason is ReasonCode.RISK_LIMIT and c.values["limit"] == "daily_loss"
    assert rl.check_entry(OpenRisk("EURUSD", 1, 0.005), [], 4901, WED).ok
    rl.on_day_roll(2, 4900)
    assert rl.check_entry(OpenRisk("EURUSD", 1, 0.005), [], 4900, WED).ok


def test_research_mode_only_shadows_the_loss_pause() -> None:
    rl = _rl("research")
    rl.on_day_roll(7, 5000)
    for _ in range(10):
        rl.on_trade_closed(-25.0)
    assert rl.check_entry(OpenRisk("EURUSD", 1, 0.005), [], 5000, WED).ok
    s = rl.shadow_active()
    assert s is not None and (s.start_day, s.end_day, s.streak) == (7, 12, 10)
    rl.on_day_roll(12, 5000)
    assert rl.shadow_active() is None


def test_realistic_pause_disabled_until_threshold_set() -> None:
    rl = _rl("realistic")
    for _ in range(20):
        rl.on_trade_closed(-25.0)
    assert rl.check_entry(OpenRisk("EURUSD", 1, 0.005), [], 5000, WED).ok
    cfg = CFG.model_copy(update={"consecutive_loss_pause": CFG.consecutive_loss_pause.model_copy(
        update={"realistic_threshold": 15})})
    rl2 = _rl("realistic", cfg)
    for _ in range(15):
        rl2.on_trade_closed(-25.0)
    c = rl2.check_entry(OpenRisk("EURUSD", 1, 0.005), [], 5000, WED)
    assert c.values["limit"] == "consecutive_loss_pause"


def test_friday_cutoff_when_configured() -> None:
    cfg = CFG.model_copy(update={"friday_cutoff_ny_hour": 12})
    fri_13ny = pd.Timestamp("2024-03-08 18:00", tz="UTC")  # 13:00 EST
    assert _rl(cfg=cfg).check_entry(OpenRisk("EURUSD", 1, 0.005), [], 5000,
                                    fri_13ny).reason is ReasonCode.FRIDAY_CUTOFF
