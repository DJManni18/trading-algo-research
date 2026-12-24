"""Build engine inputs from the Study 2 store (pre-2025 only, through the holdout guard)."""

from __future__ import annotations

import pandas as pd

from tradealgo.config import load_base
from tradealgo.s2.data import load_d1
from tradealgo.s2.engine import MarketBars
from tradealgo.s2.fx import PointInTimeFX
from tradealgo.s2.specs import Market, Strategy
from tradealgo.s2.timing import real_close_utc
from tradealgo.studies import StudyConfig


def market_bars(cfg: StudyConfig, strat: Strategy, markets: dict[str, Market],
                roll_variant: str = "even") -> dict[str, MarketBars]:
    """Real-close-time bars (C5) per market, each with its first entry day:
    max(test start, the day after ``warmup_bars`` bars); JPN225 uses only data from
    ``jpn225_start.data_from`` and starts after its warm-up (C3). XTIUSD/XNGUSD end on
    ``market_test_end`` (I1) and carry EIA roll offsets (I2): ``roll_variant`` even (official),
    first_day or last_day (stress)."""
    out = {}
    start = pd.Timestamp(strat.test_start).date()
    for name, spec in markets.items():
        b = load_d1(name, cfg)                                   # holdout=False: < 2025-01-01
        b = b.sort_values("day").reset_index(drop=True)
        warm = strat.warmup_bars
        if name == "JPN225":
            b = b[pd.to_datetime(b["day"]) >= strat.jpn225_start["data_from"]]
            b = b.reset_index(drop=True)
            warm = int(strat.jpn225_start["warmup_bars"])
        if name in strat.market_test_end:                        # I1: energy ends 2024-04-05
            b = b[b["day"] <= pd.Timestamp(strat.market_test_end[name]).date()]
            b = b.reset_index(drop=True)
        b["close_utc"] = real_close_utc(name, b["day"], cfg).set_axis(b.index)
        first = max(start, b["day"].iloc[warm]) if len(b) > warm else None
        off = eia_offsets(name, b, roll_variant) if name in ROLL_MARKETS else None
        out[name] = MarketBars(market=spec, bars=b[["day", "open", "high", "low", "close",
                                                   "close_utc"]], first_entry_day=first,
                               offsets=off)
    return out


def fx_rates(cfg: StudyConfig, pairs: list[str]) -> PointInTimeFX:
    closes = {}
    for p in pairs:
        b = load_d1(p, cfg).sort_values("day").reset_index(drop=True)
        t = real_close_utc(p, b["day"], cfg)
        closes[p] = pd.Series(b["close"].to_numpy(), index=pd.DatetimeIndex(t))
    return PointInTimeFX(closes)


ROLL_MARKETS = ("XTIUSD", "XNGUSD")


def eia_roll_parts(name: str, bars: pd.DataFrame) -> dict:
    """I2 pieces for one energy market: EIA frame, expiries, cycles, window table."""
    from tradealgo.s2 import eia_rolls as er
    from tradealgo.s2.rolls import load_params

    prm = load_params()["eia"]
    raw = load_base().paths.resolve().data_dir / "raw" / "eia"
    f1, f2 = prm["files"][name]
    end = pd.Timestamp(prm["end"]).date()
    d = er.frame(bars, er.read_eia(raw / f"{f1}.xls"), er.read_eia(raw / f"{f2}.xls"), end)
    bd = er.business_days()
    exp = er.expiries(name, bd)
    cyc = er.measure(d, exp, bd, prm)
    years = sorted({e.year for e in exp if d.index[0] <= e})
    table = er.window_table(cyc, name, years, prm)
    return {"d": d, "bd": bd, "exp": exp, "cycles": cyc, "table": table}


def eia_offsets(name: str, bars: pd.DataFrame, variant: str) -> pd.Series:
    from tradealgo.s2 import eia_rolls as er
    from tradealgo.s2.rolls import load_params, offsets_from_removed

    p = eia_roll_parts(name, bars)
    stress = load_params()["eia"].get("oil_stress")
    if name == "XTIUSD" and variant != "even" and stress:          # J4
        rem, _ = er.stress_removals(p["d"], p["exp"], p["bd"], variant, stress)
    else:
        rem, _ = er.removals(p["d"], p["exp"], p["table"], p["bd"], variant)
    return offsets_from_removed(rem, bars["day"])
