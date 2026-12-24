"""Study 2 statistics: Sharpe confidence interval (Addendum A3) and the Sharpe needed to pass
the deflated Sharpe ratio (Addendum B, replacing the hand estimate in §4a/§5)."""

from __future__ import annotations

import math
from statistics import NormalDist

N01 = NormalDist()
EULER_GAMMA = 0.5772156649015329


def expected_max_sr(n_trials: int, var_trial_sr: float) -> float:
    """SR0 of Bailey & Lopez de Prado (2014): expected maximum Sharpe of ``n_trials`` skill-less
    trials whose Sharpe ratios have variance ``var_trial_sr`` (same units as the Sharpe)."""
    if int(n_trials) < 2:              # K6.3: the expected maximum of one trial is its mean, 0
        return 0.0
    n = int(n_trials)
    return math.sqrt(max(var_trial_sr, 0.0)) * (
        (1 - EULER_GAMMA) * N01.inv_cdf(1 - 1 / n)
        + EULER_GAMMA * N01.inv_cdf(1 - 1 / (n * math.e)))


def dsr_from_moments(sr_ann: float, n_trials: int, var_sr_ann: float, years: float,
                     skew: float = 0.0, kurt: float = 3.0, k: float = 252,
                     t_obs: int | None = None) -> float:
    """DSR for an annualised Sharpe, computed in daily units like ``scorecard.deflated_sharpe``.
    ``kurt`` is the raw (non-excess) kurtosis of daily returns. ``t_obs``: the actual number of
    daily returns (K2); without it T = years x k (planning use)."""
    sr = sr_ann / math.sqrt(k)
    sr0 = expected_max_sr(n_trials, var_sr_ann / k)
    t = t_obs if t_obs is not None else years * k
    denom = 1 - skew * sr + (kurt - 1) / 4 * sr ** 2
    return N01.cdf((sr - sr0) * math.sqrt(t - 1) / math.sqrt(denom))


def required_sharpe(n_trials: int, var_sr_ann: float, years: float, target: float = 0.95,
                    skew: float = 0.0, kurt: float = 3.0, k: int = 252) -> float:
    """Smallest annualised Sharpe whose DSR reaches ``target`` (bisection)."""
    lo, hi = 0.0, 5.0
    for _ in range(100):
        mid = (lo + hi) / 2
        if dsr_from_moments(mid, n_trials, var_sr_ann, years, skew, kurt, k) >= target:
            hi = mid
        else:
            lo = mid
    return hi


def sharpe_ci(sr_daily: float, n_days: int, skew: float, kurt: float, k: float,
              level: float = 0.95) -> tuple[float, float, float]:
    """Addendum A3: Mertens (2002) standard error for non-normal returns.
    Returns (annualised Sharpe, lower, upper). ``k`` = daily returns per year."""
    var = (1 - skew * sr_daily + (kurt - 1) / 4 * sr_daily ** 2) / n_days
    z = N01.inv_cdf(0.5 + level / 2)
    s = math.sqrt(k)
    half = z * math.sqrt(var)
    return sr_daily * s, (sr_daily - half) * s, (sr_daily + half) * s
