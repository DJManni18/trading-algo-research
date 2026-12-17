"""Causal indicators: the value at bar i uses bars <= i only (tested by perturbation)."""

from __future__ import annotations

import pandas as pd


def ema(close: pd.Series, span: int) -> pd.Series:
    """Exponential moving average, recursive form (adjust=False), NaN for the first span-1."""
    out = close.ewm(span=span, adjust=False).mean()
    out.iloc[: span - 1] = float("nan")
    return out


def atr(high: pd.Series, low: pd.Series, close: pd.Series, period: int) -> pd.Series:
    """Wilder ATR (RMA of true range). NaN until ``period`` true ranges exist."""
    prev = close.shift(1)
    tr = pd.concat([high - low, (high - prev).abs(), (low - prev).abs()], axis=1).max(axis=1)
    tr.iloc[0] = float("nan")  # no previous close
    out = tr.ewm(alpha=1.0 / period, adjust=False, min_periods=period).mean()
    return out


def prior_high(high: pd.Series, n: int) -> pd.Series:
    """Highest high of the previous ``n`` bars, excluding the current bar."""
    return high.shift(1).rolling(n, min_periods=n).max()


def prior_low(low: pd.Series, n: int) -> pd.Series:
    """Lowest low of the previous ``n`` bars, excluding the current bar."""
    return low.shift(1).rolling(n, min_periods=n).min()


def htf_asof(ltf_close_time: pd.Series, htf: pd.DataFrame, cols: list[str]) -> pd.DataFrame:
    """Higher-timeframe columns as known at each lower-timeframe bar's CLOSE.

    For each LTF bar, take the last HTF bar with ``close_time`` <= the LTF bar's close time. An
    HTF bar still forming is invisible. This is the only place HTF data meets LTF data.
    """
    left = pd.DataFrame({"t": ltf_close_time.to_numpy()}, index=ltf_close_time.index)
    right = htf[["close_time", *cols]].rename(columns={"close_time": "t"}).sort_values("t")
    merged = pd.merge_asof(left.reset_index(), right, on="t", direction="backward")
    return merged.set_index(left.index.name or "index")[cols]
