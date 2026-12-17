"""Historical swap from monthly overnight rates plus a broker markup fitted to current swaps.

Model (per instrument, annualised, as a fraction of position value):
    long  carry = (r_base - r_quote) - m
    short carry = (r_quote - r_base) - m
One symmetric markup ``m`` per instrument is fitted from the broker's *current* long and short
swaps, so the fit has one free parameter and two observations. The residual on each side,
(L - S)/2 - (r_base - r_quote), is a genuine check that today's rate differential explains
today's swaps. Swap per night in points = price x carry / year_days / point; the triple day
(weekend) is applied by the cost model.

Gold: there is no free gold lease-rate history, so XAU is treated as a zero-yield currency
(r_XAU = 0): long gold pays the USD rate plus markup, short gold earns the USD rate minus markup.
The lease rate (usually small and positive) is absorbed into the fitted markup at today's level.

No lookahead: a swap charged in month M uses the rate of month M-1 (a monthly average is only
known once the month is over).
"""

from __future__ import annotations

from dataclasses import dataclass

import pandas as pd

ZERO_YIELD = {"XAU"}
MAX_STALE_MONTHS = 3  # refuse to carry a rate forward further than this


@dataclass(frozen=True)
class SwapFit:
    instrument: str
    markup: float          # annual fraction
    carry_now: float       # r_base - r_quote at calibration (annual fraction)
    long_actual_pts: float
    short_actual_pts: float
    long_model_pts: float
    short_model_pts: float
    residual_pa: float     # annual fraction; long residual = +this, short = -this

    def within(self, tol_pa: float) -> bool:
        return abs(self.residual_pa) <= tol_pa


class SwapModel:
    """Monthly-rate swap model. ``rates`` = percent, columns by currency, month-start index."""

    def __init__(self, rates: pd.DataFrame, pairs: dict[str, tuple[str, str]],
                 points: dict[str, float], year_days: int = 365) -> None:
        self.rates = rates.sort_index() / 100.0
        self.pairs = pairs          # instrument -> (base, quote)
        self.points = points        # instrument -> point size
        self.year_days = year_days
        self.markups: dict[str, float] = {}

    def rate(self, ccy: str, ts: pd.Timestamp) -> float:
        """Previous month's average overnight rate (annual fraction) for ``ts``."""
        if ccy in ZERO_YIELD:
            return 0.0
        month = pd.Timestamp(ts.tz_convert("UTC").tz_localize(None)).to_period("M")
        prev = (month - 1).to_timestamp()
        s = self.rates[ccy].loc[:prev].dropna()
        if s.empty:
            raise KeyError(f"no {ccy} rate before {prev:%Y-%m}")
        lag = (prev.to_period("M") - s.index[-1].to_period("M")).n
        if lag > MAX_STALE_MONTHS:
            raise KeyError(f"{ccy} rate for {prev:%Y-%m} is {lag} months stale; refresh rates")
        return float(s.iloc[-1])

    def carry(self, inst: str, ts: pd.Timestamp) -> float:
        base, quote = self.pairs[inst]
        return self.rate(base, ts) - self.rate(quote, ts)

    def fit(self, inst: str, long_pts: float, short_pts: float, price: float,
            ts: pd.Timestamp) -> SwapFit:
        """Fit the symmetric markup from current broker swaps (points per lot per night)."""
        k = self.year_days * self.points[inst] / price  # points -> annual fraction
        long_pa, short_pa = long_pts * k, short_pts * k
        m = -(long_pa + short_pa) / 2.0
        d = self.carry(inst, ts)
        self.markups[inst] = m
        fit = SwapFit(inst, m, d, long_pts, short_pts,
                      (d - m) / k, (-d - m) / k, (long_pa - short_pa) / 2.0 - d)
        return fit

    def points_per_night(self, inst: str, long: bool, ts: pd.Timestamp, price: float,
                         stress: float = 0.0) -> float:
        """Modelled swap in points per lot per night (negative = cost).

        ``stress`` > 0 is adverse: debits grow by (1 + stress), credits shrink by (1 - stress);
        ``stress`` < 0 is the favourable mirror. Used for the swap +-50% stress test.
        """
        d = self.carry(inst, ts)
        pa = (d if long else -d) - self.markups[inst]
        pts = price * pa / self.year_days / self.points[inst]
        if stress:
            pts = pts * (1 + stress) if pts < 0 else pts * (1 - stress)
        return float(pts)

    def yearly_table(self, inst: str, prices: pd.Series) -> pd.DataFrame:
        """Mean modelled long/short swap (points per night) by year, for the report."""
        rows = []
        for year, p in prices.groupby(prices.index.year):
            ts = pd.Timestamp(f"{year}-07-01", tz="UTC")
            price = float(p.mean())
            rows.append({"year": year,
                         "carry_pa_pct": round(100 * self.carry(inst, ts), 2),
                         "long_pts": round(self.points_per_night(inst, True, ts, price), 2),
                         "short_pts": round(self.points_per_night(inst, False, ts, price), 2)})
        return pd.DataFrame(rows).set_index("year")


def fit_all(model: SwapModel, specs: dict[str, dict], prices: dict[str, float],
            ts: pd.Timestamp) -> list[SwapFit]:
    """Fit every instrument from MT5 spec dicts (``swap_long``/``swap_short`` in points)."""
    out = []
    for inst, s in specs.items():
        if s.get("swap_mode") != 1:
            raise ValueError(f"{inst}: swap_mode {s.get('swap_mode')} is not 'points'")
        out.append(model.fit(inst, s["swap_long"], s["swap_short"], prices[inst], ts))
    return out

