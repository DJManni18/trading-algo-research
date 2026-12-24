"""Study 2 cost loader (Addendum M2a): ``config/studies/s2/costs.yaml`` -> ``Costs``.

The config lives outside the code hash, so Fusion's answers are added there. The loader rejects:
an unknown key at any level; a missing key; a market other than the study's, or a missing one;
a placeholder value (null, NaN, +-inf, or text where a number or date is required); a dated
table that is unsorted, repeats a date, or starts after 2013-01-01; an ex-date on a weekend; a
benchmark series that is missing or does not cover 2013-01-01 to 2024-12-31 (first fixing on or
before the start, last within 10 days of the end, no gap over 10 days). Every section carries a
``source``.
"""

from __future__ import annotations

import math
from datetime import date
from itertools import pairwise
from pathlib import Path
from typing import Any, Literal

import pandas as pd
import yaml
from pydantic import BaseModel, ConfigDict, ValidationError

from tradealgo.s2.costs import Commission, Costs, Dated, Dividends, Financing

START, END = date(2013, 1, 1), date(2024, 12, 31)
TEXT_KEYS = {"label", "source", "kind", "per", "units", "file", "benchmark"}
PLACEHOLDER = {"pending", "tbd", "todo", "placeholder", "unknown", "n/a", "na", "none?", "?",
               "nan", "null", "xxx", "fixme"}
MAX_GAP_DAYS = 10
EARLY = date(2000, 1, 1)                     # first date of a derived constant table


class CostConfigError(ValueError):
    """The cost config is incomplete, unknown or a placeholder (M2a)."""


class _C(BaseModel):
    model_config = ConfigDict(extra="forbid")


class SpreadCfg(_C):
    points: float | None = None
    logger_p90: bool = False
    source: str


class CommissionCfg(_C):
    kind: Literal["per_lot", "pct_notional"]
    value: float
    per: Literal["side", "round_turn"]
    source: str


class FromCurrent(_C):
    swap_long: float
    swap_short: float
    units: Literal["annual_pct", "points"]
    price: float | None = None
    date: date
    source: str


class FinancingCfg(_C):
    kind: Literal["annual_pct", "points", "benchmark"]
    basis: Literal[360, 365] | None = None
    long: list[list[Any]] | None = None
    short: list[list[Any]] | None = None
    markup_long: float | None = None
    markup_short: float | None = None
    benchmark: str | None = None
    m_long: list[list[Any]] | None = None
    m_short: list[list[Any]] | None = None
    markup_from_current: FromCurrent | None = None
    short_credit: bool | None = None
    source: str


class DividendsCfg(_C):
    kind: Literal["none", "ex_date", "annual_yield"]
    events: list[list[Any]] | None = None
    yield_table: list[list[Any]] | None = None
    basis: Literal[360, 365] | None = None
    share_long: float | None = None
    share_short: float | None = None
    source: str


class MarketCfg(_C):
    spread: SpreadCfg
    commission: CommissionCfg
    financing: FinancingCfg
    dividends: DividendsCfg


class BenchmarkCfg(_C):
    file: str
    source: str


class CurrentBenchmark(_C):
    value: float
    date: date
    source: str


class CostsCfg(_C):
    label: str
    slippage_spreads: float
    slippage_source: str
    benchmarks: dict[str, BenchmarkCfg] = {}
    current_benchmark: dict[str, CurrentBenchmark] = {}
    markets: dict[str, MarketCfg]


def _scan(node: Any, path: str = "") -> None:
    """Reject placeholders anywhere: null, NaN/inf, placeholder words, and text where a number
    or date is required (any string outside the text keys)."""
    if isinstance(node, dict):
        for k, v in node.items():
            p = f"{path}.{k}" if path else str(k)
            if isinstance(v, str):
                if k not in TEXT_KEYS and not str(k).endswith("_source"):
                    raise CostConfigError(f"{p}: text {v!r} where a number or date is required")
                if v.strip().lower() in PLACEHOLDER or not v.strip():
                    raise CostConfigError(f"{p}: placeholder value {v!r}")
            else:
                _scan(v, p)
    elif isinstance(node, list):
        for i, v in enumerate(node):
            if isinstance(v, str):
                raise CostConfigError(f"{path}[{i}]: text {v!r} where a number or date is required")
            _scan(v, f"{path}[{i}]")
    elif node is None:
        raise CostConfigError(f"{path}: missing value (null)")
    elif isinstance(node, float) and not math.isfinite(node):
        raise CostConfigError(f"{path}: non-finite value {node}")


def _table(rows: list[list[Any]] | None, what: str, start: date = START) -> Dated:
    if not rows:
        raise CostConfigError(f"{what}: missing dated table")
    out = []
    for r in rows:
        if len(r) != 2 or not isinstance(r[0], date) or isinstance(r[1], bool) \
                or not isinstance(r[1], (int, float)):
            raise CostConfigError(f"{what}: each row must be [date, number], got {r!r}")
        out.append((r[0], float(r[1])))
    ds = [d for d, _ in out]
    if any(b <= a for a, b in pairwise(ds)):
        raise CostConfigError(f"{what}: dates must be strictly increasing (no repeats)")
    if ds[0] > start:
        raise CostConfigError(f"{what}: first date {ds[0]} is after {start}")
    return out


def load_benchmark(path: Path, ccy: str, start: date = START, end: date = END) -> Dated:
    """CSV with columns date, rate_pct (annual %, the fixing for that date) -> annual fractions.
    Coverage: first fixing <= start, last >= end - 10 days, no gap over 10 days in between."""
    if not path.exists():
        raise CostConfigError(f"benchmark {ccy}: file {path} missing")
    df = pd.read_csv(path)
    if list(df.columns) != ["date", "rate_pct"]:
        raise CostConfigError(f"benchmark {ccy}: columns must be date,rate_pct")
    d = pd.to_datetime(df["date"]).dt.date
    v = pd.to_numeric(df["rate_pct"], errors="coerce")
    if v.isna().any() or not v.map(math.isfinite).all():
        raise CostConfigError(f"benchmark {ccy}: non-numeric or missing rates")
    if not d.is_monotonic_increasing or d.duplicated().any():
        raise CostConfigError(f"benchmark {ccy}: dates must be strictly increasing")
    if d.iloc[0] > start or (end - d.iloc[-1]).days > MAX_GAP_DAYS:
        raise CostConfigError(f"benchmark {ccy}: covers {d.iloc[0]}..{d.iloc[-1]}, "
                              f"needs {start}..{end}")
    inside = d[(d >= start) | (d.shift(-1) > start)]
    gaps = pd.Series(pd.to_datetime(inside)).diff().dt.days
    if (gaps > MAX_GAP_DAYS).any():
        raise CostConfigError(f"benchmark {ccy}: gap of {int(gaps.max())} days")
    return [(a, float(b) / 100.0) for a, b in zip(d, v, strict=True)]


def load_costs(path: Path, markets: list[str], *, points: dict[str, float],
               spreads_p90: dict[str, float] | None = None, root: Path | None = None) -> Costs:
    """Load and validate the cost config. ``points``: MT5 point per market (swap points and
    swap-to-rate conversion). ``spreads_p90``: logger p90 spreads, required for any market
    whose spread is ``logger_p90``. ``root``: base for benchmark file paths."""
    raw = yaml.safe_load(path.read_text("utf-8"))
    if not isinstance(raw, dict):
        raise CostConfigError(f"{path}: not a mapping")
    _scan(raw)
    try:
        cfg = CostsCfg.model_validate(raw)
    except ValidationError as e:
        raise CostConfigError(f"{path}: {e}") from e
    if set(cfg.markets) != set(markets):
        raise CostConfigError(f"markets must be exactly {sorted(markets)}; missing "
                              f"{sorted(set(markets) - set(cfg.markets))}, unknown "
                              f"{sorted(set(cfg.markets) - set(markets))}")
    base = root or path.parent
    bench = {c: load_benchmark(base / b.file, c) for c, b in cfg.benchmarks.items()}
    spread, comm, fin, div = {}, {}, {}, {}
    for m, mc in cfg.markets.items():
        s = mc.spread
        if s.logger_p90 == (s.points is not None):
            raise CostConfigError(f"{m}.spread: give exactly one of points or logger_p90: true")
        if s.logger_p90:
            if not spreads_p90 or m not in spreads_p90:
                raise CostConfigError(f"{m}.spread: logger_p90 needs the logged window")
            spread[m] = float(spreads_p90[m])
        else:
            spread[m] = float(s.points)
        c = mc.commission
        comm[m] = Commission(kind=c.kind, value=c.value, per=c.per)
        fin[m] = _financing(m, mc.financing, cfg, bench, points[m])
        div[m] = _dividends(m, mc.dividends)
    nan = {m: math.nan for m in markets}
    return Costs(label=cfg.label, placeholder=False, spread_points=spread,
                 slippage_spreads=cfg.slippage_spreads, commission_aud_rt=nan, fin_long=nan,
                 fin_short=nan, fin_markup=nan, commission=comm, financing=fin, dividends=div,
                 benchmarks=bench)


def _financing(m: str, f: FinancingCfg, cfg: CostsCfg, bench: dict[str, Dated],
               point: float) -> Financing:
    w = f"{m}.financing"
    if f.kind in ("annual_pct", "points"):
        need = {"long", "short", "markup_long", "markup_short"} | (
            {"basis"} if f.kind == "annual_pct" else set())
        _need(f, need, w)
        return Financing(kind=f.kind, basis=f.basis or 365, long=_table(f.long, f"{w}.long"),
                         short=_table(f.short, f"{w}.short"), markup_long=f.markup_long,
                         markup_short=f.markup_short)
    base = {"benchmark", "basis", "short_credit"}
    if f.markup_from_current is not None:
        _need(f, base | {"markup_from_current"}, w)
        cb = cfg.current_benchmark.get(f.benchmark or "")
        if cb is None:
            raise CostConfigError(f"{w}: markup_from_current needs current_benchmark."
                                  f"{f.benchmark}")
        x = f.markup_from_current
        if x.units == "points":
            if not x.price or x.price <= 0:
                raise CostConfigError(f"{w}: a swap in points needs price (> 0)")
            conv = point * f.basis / x.price
            s_long, s_short = x.swap_long * conv, x.swap_short * conv
        elif x.price is not None:
            raise CostConfigError(f"{w}: price is only used with units: points")
        else:
            s_long, s_short = x.swap_long, x.swap_short
        m_long, m_short = [(EARLY, -s_long - cb.value)], [(EARLY, cb.value - s_short)]
    else:
        _need(f, base | {"m_long", "m_short"}, w)
        m_long, m_short = _table(f.m_long, f"{w}.m_long"), _table(f.m_short, f"{w}.m_short")
    if f.benchmark not in bench:
        raise CostConfigError(f"{w}: benchmark {f.benchmark!r} has no series under benchmarks")
    return Financing(kind="benchmark", basis=f.basis, benchmark=f.benchmark, m_long=m_long,
                     m_short=m_short, short_credit=f.short_credit)


def _dividends(m: str, v: DividendsCfg) -> Dividends:
    w = f"{m}.dividends"
    if v.kind == "none":
        _need(v, set(), w)
        return Dividends(kind="none")
    if v.kind == "ex_date":
        _need(v, {"events", "share_long", "share_short"}, w)
        ev = []
        for r in v.events or []:
            if len(r) != 2 or not isinstance(r[0], date) or not isinstance(r[1], (int, float)):
                raise CostConfigError(f"{w}.events: each row must be [ex-date, amount]")
            if r[0].weekday() >= 5:
                raise CostConfigError(f"{w}.events: ex-date {r[0]} is a weekend day")
            ev.append((r[0], float(r[1])))
        if len({d for d, _ in ev}) != len(ev):
            raise CostConfigError(f"{w}.events: repeated ex-date")
        return Dividends(kind="ex_date", events=sorted(ev), share_long=v.share_long,
                         share_short=v.share_short)
    _need(v, {"yield_table", "basis", "share_long", "share_short"}, w)
    return Dividends(kind="annual_yield", yield_table=_table(v.yield_table, f"{w}.yield_table"),
                     basis=v.basis, share_long=v.share_long, share_short=v.share_short)


def _need(cfg: BaseModel, need: set[str], what: str) -> None:
    given = {k for k, v in cfg.model_dump().items() if v is not None and v is not False} \
        - {"kind", "source"}
    if "short_credit" in need and getattr(cfg, "short_credit", None) is False:
        given.add("short_credit")
    missing, extra = need - given, given - need
    if missing:
        raise CostConfigError(f"{what}: missing {sorted(missing)} for kind {cfg.kind!r}")
    if extra:
        raise CostConfigError(f"{what}: keys not used by kind {cfg.kind!r}: {sorted(extra)}")
