"""Study 2 market table, strategy parameters and MT5 contract specs (config only, no numbers)."""

from __future__ import annotations

import json
from pathlib import Path

import yaml
from pydantic import BaseModel

from tradealgo.config import load_base

CFG_DIR = Path(__file__).resolve().parents[3] / "config" / "studies" / "s2"


class Market(BaseModel):
    name: str
    symbol: str
    kind: str
    sector: str
    cluster: str
    open_hour_ny: list[int]
    quote_ccy: str
    contract_size: float
    volume_min: float
    volume_step: float
    point: float
    triple_weekday: int         # MT5 swap_rollover3days: 0=Sun .. 3=Wed .. 5=Fri


class Params(BaseModel):
    ema_fast: int
    ema_slow: int
    breakout: int
    atr: int
    stop_atr: float


class Strategy(BaseModel):
    account_aud: float
    risk_per_trade: float
    caps: dict[str, float]
    test_start: str
    test_end: str
    market_test_end: dict[str, str] = {}      # I1: per-market earlier end (energy 2024-04-05)
    jpn225_start: dict[str, str | int]
    warmup_bars: int
    variants: dict[int, Params]


def load_strategy(path: Path | None = None) -> Strategy:
    return Strategy(**yaml.safe_load((path or CFG_DIR / "strategy.yaml").read_text("utf-8")))


def load_markets(symbols: dict[str, str], specs_path: Path | None = None,
                 path: Path | None = None) -> tuple[dict[str, Market], list[str], list[str]]:
    """Markets (with MT5 specs), signal priority order and FX conversion pairs."""
    raw = yaml.safe_load((path or CFG_DIR / "markets.yaml").read_text("utf-8"))
    sp = specs_path or load_base().paths.resolve().data_dir / "specs" / "fusion_s2.json"
    specs = json.loads(sp.read_text("utf-8"))
    out = {}
    for name, m in raw["markets"].items():
        s = specs[symbols[name]]
        out[name] = Market(name=name, symbol=symbols[name], **m, quote_ccy=s["currency_profit"],
                           contract_size=s["trade_contract_size"], volume_min=s["volume_min"],
                           volume_step=s["volume_step"], point=s["point"],
                           triple_weekday=s["swap_rollover3days"])
    if sorted(raw["priority"]) != sorted(out):
        raise ValueError("markets.yaml: priority must list every market exactly once")
    return out, raw["priority"], raw["fx_pairs"]
