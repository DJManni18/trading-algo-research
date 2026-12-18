"""Load and validate YAML configuration.

Every parameter lives in ``config/*.yaml``. The pydantic models here forbid unknown keys, so a
typo in a config file fails loudly instead of silently falling back to a default.
"""

from __future__ import annotations

from datetime import date
from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, ConfigDict

REPO_ROOT = Path(__file__).resolve().parents[2]
CONFIG_DIR = REPO_ROOT / "config"


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class Paths(_Strict):
    data_dir: Path
    reports_dir: Path

    def resolve(self, root: Path = REPO_ROOT) -> Paths:
        """Return a copy with paths made absolute relative to ``root``."""
        return Paths(data_dir=root / self.data_dir, reports_dir=root / self.reports_dir)


class History(_Strict):
    start: date
    holdout_start: date | None = None
    holdout_end: date | None = None  # inclusive
    holdout_open_blockers: list[str] = []


class GapFillWindow(_Strict):
    start: date
    end: date  # exclusive
    source: str  # broker name whose bars fill the gap
    timeframe: Literal["H1"]
    offset_adjust: bool
    replace_partial_edges_below_m1: int | None = None


class Research(_Strict):
    gap_fill: list[GapFillWindow]
    blind_until_phase5: bool = True


class Sessions(_Strict):
    d1_close_tz: str
    d1_close_hour: int


class ClockSegment(_Strict):
    """A stretch of source timestamps: ``stamp + shift_hours`` is wall-clock time in ``tz``.

    ``until`` (exclusive, compared with the raw source stamp) is None for the last segment.
    """

    tz: str
    shift_hours: int = 0
    until: date | None = None


class HistDataCfg(_Strict):
    base_url: str
    min_request_interval_s: float
    max_retries: int
    backoff_base_s: float
    timeout_s: float
    source_clock: list[ClockSegment]


class SpreadModelCfg(_Strict):
    profile_tz: str
    high_quantile: float
    min_minutes: int


class LossPause(_Strict):
    shadow_threshold: int
    pause_days: int
    realistic_threshold: int | None = None


class RiskCfg(_Strict):
    account_start_aud: float
    risk_per_trade: float
    daily_loss_limit: float
    max_open_positions: int
    max_net_currency_exposure: float
    margin_leverage: dict[str, float]
    margin_call_level: float
    consecutive_loss_pause: LossPause
    friday_cutoff_ny_hour: int | None = None
    instrument_priority: list[str] = []


class BaseConfig(_Strict):
    paths: Paths
    history: History
    research: Research
    risk: RiskCfg
    sessions: Sessions
    spread_model: SpreadModelCfg
    histdata: HistDataCfg


class Instrument(_Strict):
    histdata: str
    base: str
    quote: str
    kind: Literal["fx", "metal", "energy"]


class Instruments(_Strict):
    traded: dict[str, Instrument]
    conversion: dict[str, Instrument]

    def all(self) -> dict[str, Instrument]:
        """Traded and conversion symbols together (traded first)."""
        return {**self.traded, **self.conversion}


class SpreadLoggerCfg(_Strict):
    interval_s: float
    heartbeat_s: float = 600.0
    stall_timeout_s: float = 120.0
    reconnect_after_failures: int = 6


class TicksCfg(_Strict):
    lookback_days: int
    chunk_days: int


class SessionMult(_Strict):
    name: str
    start_hour_ny: int
    end_hour_ny: int  # exclusive; may wrap past midnight
    mult: float


class NewsWidening(_Strict):
    mult: float
    before_min: int
    after_min: int


class HolidayWidening(_Strict):
    """Spread x ``mult`` on New York calendar dates ``start``..``end`` (MM-DD, inclusive; may
    wrap past New Year). A cost ASSUMPTION (user decision 2026-12-18), not a strategy variant."""

    mult: float
    start: str
    end: str


class Recalibration(_Strict):
    allowed: int
    used: int


class BrokerSpreadModel(_Strict):
    fx_base_pips: dict[str, float]
    session_multipliers: list[SessionMult]
    floor_with_measured: bool
    measured: list[str]
    news: NewsWidening
    holiday: HolidayWidening
    slippage_pts: dict[str, float]
    stop_fill_mult: float
    recalibration: Recalibration


class SwapCfg(_Strict):
    """Historical swap model (costs/swap.py): overnight rates + markup fitted to current swaps."""

    model: str                    # "rates" (historical) | "current" (broker's current points)
    year_days: int
    fit_tolerance_pa: float       # max |residual| per instrument, annual fraction
    stress: list[float]           # swap stress cases, e.g. [-0.5, 0.5]


class BrokerCfg(_Strict):
    name: str
    env_prefix: str
    commission_per_lot_round_turn_aud: float
    server_time: Literal["ny_plus_7"] | int  # rule name, or a fixed UTC offset in hours
    symbols: dict[str, str | None]
    spread_logger: SpreadLoggerCfg
    ticks: TicksCfg
    spread_model: BrokerSpreadModel | None = None
    commission_unconfirmed: list[str] = []
    swap: SwapCfg | None = None

    def broker_symbol(self, instrument: str) -> str:
        """Broker symbol for an instrument; falls back to the instrument name if unverified."""
        return self.symbols.get(instrument) or instrument


def _read_yaml(path: Path) -> dict:
    with path.open(encoding="utf-8") as fh:
        return yaml.safe_load(fh)


def load_base(config_dir: Path = CONFIG_DIR) -> BaseConfig:
    """Load ``base.yaml``."""
    return BaseConfig.model_validate(_read_yaml(config_dir / "base.yaml"))


def load_instruments(config_dir: Path = CONFIG_DIR) -> Instruments:
    """Load ``instruments.yaml``."""
    return Instruments.model_validate(_read_yaml(config_dir / "instruments.yaml"))


def load_broker(name: str, config_dir: Path = CONFIG_DIR) -> BrokerCfg:
    """Load ``brokers/<name>.yaml``."""
    return BrokerCfg.model_validate(_read_yaml(config_dir / "brokers" / f"{name}.yaml"))


class StrategyCfg(_Strict):
    name: str
    entry_tf: Literal["H1", "H4"]
    filter_tf: Literal["D1"]
    params: dict[str, float | int]
    fixed: dict[str, float | int] = {}
    grid: dict[str, dict[str, list[float | int]]] = {}   # pre-registered values per entry TF

    def off_grid(self) -> list[str]:
        """Parameters whose value is not in the pre-registered grid for ``entry_tf``."""
        g = self.grid.get(self.entry_tf)
        if g is None:
            return [f"no grid for {self.entry_tf}"]
        return [f"{k}={v} (grid {g.get(k)})" for k, v in self.params.items()
                if v not in g.get(k, [])]


def load_strategy(name: str, config_dir: Path = CONFIG_DIR) -> StrategyCfg:
    """Load ``strategies/<name>.yaml``."""
    return StrategyCfg.model_validate(_read_yaml(config_dir / "strategies" / f"{name}.yaml"))


# --- news calendar and filter (config/news.yaml, Phase 4) -------------------------------------
class TimeRule(_Strict):
    since: date
    start: str                   # "HH:MM" local
    end: str | None = None       # window end (BoJ); None = start


class NewsEvent(_Strict):
    name: str
    currency: str
    tz: str
    dates_from: Literal["official", "archive"]
    official_file: str | None = None
    times: list[TimeRule]
    time_overrides: dict[date, str] = {}
    aliases: list[str]
    unscheduled: list[date] = []


class Blackout(_Strict):
    before_min: int
    after_min: int


class NewsArchive(_Strict):
    path: str
    start: date
    end: date


class NewsLive(_Strict):
    url: str
    user_agent: str
    min_interval_s: float
    timeout_s: float
    cache_file: str
    high_label: str
    time_tolerance_min: float
    match_days: int


class NewsCfg(_Strict):
    blackout: Blackout
    event_map: dict[str, list[str]]
    archive: NewsArchive
    events: dict[str, NewsEvent]
    live: NewsLive


def load_news(config_dir: Path = CONFIG_DIR) -> NewsCfg:
    """Load ``news.yaml``."""
    return NewsCfg.model_validate(_read_yaml(config_dir / "news.yaml"))
