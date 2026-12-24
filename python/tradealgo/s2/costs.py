"""Study 2 cost inputs (pre-registration §2a, A6, B2, G5; formats and formulas: Addendum M2/M3).

No Fusion cost value is known yet (``COSTS.md``: all items PENDING, no fallback approved).
The only real-data cost object is ``PLACEHOLDER``: every value is NaN, so any P&L computed from it
is NaN and can't be mistaken for a result. ``require_real_costs`` and the study guards refuse
to freeze the cost model or unblind while it is in use. Real costs are read from
``config/studies/s2/costs.yaml`` by ``tradealgo.s2.cost_config.load_costs`` (M2a).

Two ways to give a market's costs:
- the constant fields (``commission_aud_rt``, ``fin_long``/``fin_short``/``fin_markup``): A$ per
  lot round turn and signed annual rates on a 365-day basis (the J3 engine's model);
- the M2 specs (``commission``, ``financing``, ``dividends``), which take precedence: commission
  per lot or as a % of notional; financing as annual %, swap points or benchmark + markup, all
  as dated tables; dividends by ex-date or as an annual yield.
"""

from __future__ import annotations

import bisect
import math
from datetime import date, timedelta
from typing import Literal

from pydantic import BaseModel, ConfigDict

Dated = list[tuple[date, float]]             # step table: the row with the latest date <= d


class CostPlaceholderError(RuntimeError):
    """Raised when a placeholder cost model would be used for a verdict or frozen."""


def at(table: Dated, d: date, what: str = "dated table") -> float:
    """Step-table value on day ``d``: the row with the latest date <= d (M2c)."""
    i = bisect.bisect_right([x[0] for x in table], d) - 1
    if i < 0:
        raise ValueError(f"{what}: no value on or before {d}")
    return float(table[i][1])


def next_weekday(d: date) -> date:
    n = d + timedelta(days=1)
    while n.weekday() >= 5:
        n += timedelta(days=1)
    return n


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class Commission(_Strict):
    """M2b. per_lot: ``value`` A$ per lot; pct_notional: ``value`` a fraction of notional."""
    kind: Literal["per_lot", "pct_notional"]
    value: float
    per: Literal["side", "round_turn"]


class Financing(_Strict):
    """M2c/M3. annual_pct and points: signed dated tables ``long``/``short`` and the stress
    markups ``markup_long``/``markup_short`` (same units). benchmark: currency ``benchmark``,
    dated markups ``m_long``/``m_short`` (annual fractions), ``short_credit``."""
    kind: Literal["annual_pct", "points", "benchmark"]
    basis: Literal[360, 365] = 365
    long: Dated = []
    short: Dated = []
    markup_long: float = 0.0
    markup_short: float = 0.0
    benchmark: str | None = None
    m_long: Dated = []
    m_short: Dated = []
    short_credit: bool = True


class Dividends(_Strict):
    """M2e. ex_date: ``events`` (ex-date, amount in price units); annual_yield: dated
    ``yield_table`` with day ``basis``. Longs are credited ``share_long`` x, shorts charged
    ``share_short`` x."""
    kind: Literal["none", "ex_date", "annual_yield"]
    events: list[tuple[date, float]] = []
    yield_table: Dated = []
    basis: Literal[360, 365] = 365
    share_long: float = 1.0
    share_short: float = 1.0


class Costs(BaseModel):
    model_config = ConfigDict(extra="forbid")
    label: str
    placeholder: bool
    spread_points: dict[str, float]          # p90 opening-hour spread, in MT5 points (B2)
    slippage_spreads: float                  # per side, in spreads (B2: one spread)
    commission_aud_rt: dict[str, float]      # AUD per lot, round turn
    fin_long: dict[str, float]               # signed annual rate on notional (negative = pay)
    fin_short: dict[str, float]
    fin_markup: dict[str, float]             # broker markup inside fin_long/short (stressed)
    commission: dict[str, Commission] = {}   # M2b specs (take precedence)
    financing: dict[str, Financing] = {}     # M2c/M3 specs (take precedence)
    dividends: dict[str, Dividends] = {}     # M2e specs (none if absent)
    benchmarks: dict[str, Dated] = {}        # M3: daily fixings per currency (annual fractions)

    # ---- M2b: commission paid at one fill (a positive amount) -----------------------------
    def commission_fill(self, m: str, real_px: float, lots: float, cs: float, x: float) -> float:
        c = self.commission.get(m)
        if c is None:
            return self.commission_aud_rt[m] * lots / 2.0
        side = c.value if c.per == "side" else c.value / 2.0
        if c.kind == "per_lot":
            return lots * side
        return side * real_px * lots * cs * x

    # ---- M2c/M3: financing at one rollover (signed AUD) -----------------------------------
    def benchmark_rate(self, ccy: str, d: date) -> float:
        return at(self.benchmarks[ccy], d, f"benchmark {ccy}")

    def financing_night(self, m: str, d: date, direction: int, real_close: float, lots: float,
                        cs: float, point: float, x: float, w: int) -> float:
        f = self.financing.get(m)
        if f is None:
            rate = self.fin_long[m] if direction > 0 else self.fin_short[m]
            return rate / 365.0 * w * real_close * lots * cs * x
        if f.kind == "points":
            p = at(f.long if direction > 0 else f.short, d, f"{m} swap points")
            return p * point * w * lots * cs * x
        if f.kind == "annual_pct":
            rate = at(f.long if direction > 0 else f.short, d, f"{m} financing")
        else:
            b = self.benchmark_rate(f.benchmark or "", d)
            if direction > 0:
                rate = -(b + at(f.m_long, d, f"{m} markup long"))
            else:
                rate = b - at(f.m_short, d, f"{m} markup short")
                if not f.short_credit:
                    rate = min(rate, 0.0)
        return rate / f.basis * w * real_close * lots * cs * x

    # ---- M2e: dividends at one rollover (signed AUD) --------------------------------------
    def dividend_night(self, m: str, d: date, direction: int, real_close: float, lots: float,
                       cs: float, x: float, w: int) -> float:
        v = self.dividends.get(m)
        if v is None or v.kind == "none":
            return 0.0
        share = v.share_long if direction > 0 else -v.share_short
        if v.kind == "ex_date":
            nxt = next_weekday(d)
            amt = sum(a for ex, a in v.events if ex == nxt)
            return share * amt * lots * cs * x
        y = at(v.yield_table, d, f"{m} dividend yield")
        return y / v.basis * w * real_close * lots * cs * x * share

    def stressed(self, k: float) -> Costs:
        """Criterion 5: spread, commission and slippage x k, financing markup x k (M2c);
        dividends unchanged."""
        extra = {m: (k - 1.0) * v for m, v in self.fin_markup.items()}

        def shift(t: Dated, by: float) -> Dated:
            return [(dd, v - by) for dd, v in t]

        def scale(t: Dated) -> Dated:
            return [(dd, v * k) for dd, v in t]
        fin = {}
        for m, f in self.financing.items():
            if f.kind == "benchmark":
                fin[m] = f.model_copy(update={"m_long": scale(f.m_long),
                                              "m_short": scale(f.m_short)})
            else:
                fin[m] = f.model_copy(update={
                    "long": shift(f.long, (k - 1.0) * f.markup_long),
                    "short": shift(f.short, (k - 1.0) * f.markup_short)})
        return self.model_copy(update={
            "label": f"{self.label} [stress x{k}]",
            "spread_points": {m: v * k for m, v in self.spread_points.items()},
            "slippage_spreads": self.slippage_spreads,       # in spreads; spreads already x k
            "commission_aud_rt": {m: v * k for m, v in self.commission_aud_rt.items()},
            "fin_long": {m: v - extra[m] for m, v in self.fin_long.items()},
            "fin_short": {m: v - extra[m] for m, v in self.fin_short.items()},
            "commission": {m: c.model_copy(update={"value": c.value * k})
                           for m, c in self.commission.items()},
            "financing": fin,
        })


def placeholder(markets: list[str]) -> Costs:
    """Obviously fake: NaN everywhere, labelled. Counts-only runs may use it; nothing else."""
    nan = {m: math.nan for m in markets}
    return Costs(label="PLACEHOLDER - NOT FUSION COSTS - all values NaN (COSTS.md items pending)",
                 placeholder=True, spread_points=nan, slippage_spreads=math.nan,
                 commission_aud_rt=nan, fin_long=nan, fin_short=nan, fin_markup=nan)


def synthetic(markets: list[str], spread_points: float = 2.0, commission: float = 1.0,
              fin_long: float = -0.06, fin_short: float = 0.02, markup: float = 0.02) -> Costs:
    """Made-up costs for SYNTHETIC-price tests only (labelled; placeholder=False)."""
    f = lambda v: {m: v for m in markets}  # noqa: E731
    return Costs(label="SYNTHETIC TEST COSTS - synthetic prices only", placeholder=False,
                 spread_points=f(spread_points), slippage_spreads=1.0,
                 commission_aud_rt=f(commission), fin_long=f(fin_long), fin_short=f(fin_short),
                 fin_markup=f(markup))


def require_real_costs(costs: Costs) -> None:
    if costs.placeholder or any(math.isnan(v) for v in costs.spread_points.values()):
        raise CostPlaceholderError(f"refused: cost model is a placeholder ({costs.label})")
