"""Per-study guards (Study 2 onwards): blindness, cost-model freeze and holdout blockers.

Study configs live in ``config/studies/<id>/study.yaml``. They are separate from H1's
``config/base.yaml`` so that H1's frozen record is untouched.

Rules enforced here (Study 2 pre-registration, Addendum A, 2026-12-23):

- While ``blind`` is true, trade-level diagnostics that reveal performance (MFE, MAE, share of
  MFE captured, R, P&L) are refused. Only counts are available (``blind_trade_summary``).
- While any ``cost_model_blockers`` item is listed (Fusion answers pending), the cost model
  cannot be frozen, unblinding is refused, and the holdout cannot be opened.
"""

from __future__ import annotations

from datetime import date
from pathlib import Path
from typing import Any

import pandas as pd
from pydantic import Field

from tradealgo.backtest.runner import BlindnessError
from tradealgo.config import CONFIG_DIR, _read_yaml, _Strict


class StudyBlockedError(RuntimeError):
    """A step was requested while a study blocker is still open."""


class StudyConfig(_Strict):
    study: str
    blind: bool = True
    symbols: dict[str, str] = Field(default_factory=dict)
    old_close_utc_until: dict[str, date] = Field(default_factory=dict)
    cost_model_blockers: dict[int, str] = Field(default_factory=dict)
    holdout_open_blockers: list[str] = Field(default_factory=list)


def load_study(study: str, config_dir: Path = CONFIG_DIR) -> StudyConfig:
    """Load ``config/studies/<study>/study.yaml``."""
    cfg = StudyConfig.model_validate(_read_yaml(config_dir / "studies" / study / "study.yaml"))
    if cfg.study != study:
        raise ValueError(f"study.yaml says study={cfg.study!r}, expected {study!r}")
    return cfg


def _pending(cfg: StudyConfig) -> str:
    return " | ".join(f"#{k} {v}" for k, v in sorted(cfg.cost_model_blockers.items()))


def require_cost_model_freezable(cfg: StudyConfig) -> None:
    """Refuse to freeze the cost model while any Fusion cost item is pending."""
    if cfg.cost_model_blockers:
        raise StudyBlockedError(f"{cfg.study}: cost model cannot be frozen; pending items: "
                                + _pending(cfg))


def require_unblind_allowed(cfg: StudyConfig) -> None:
    """Refuse any performance output while blind or while any cost item is pending."""
    if cfg.cost_model_blockers:
        raise BlindnessError(f"{cfg.study}: unblinding refused while cost items are pending: "
                             + _pending(cfg))
    if cfg.blind:
        raise BlindnessError(f"{cfg.study}: unblinding refused; config/studies/{cfg.study}/"
                             "study.yaml has blind: true (only the user flips it)")


def require_holdout_openable(cfg: StudyConfig) -> None:
    """Refuse to open the holdout while any holdout or cost blocker remains."""
    if cfg.cost_model_blockers:
        raise StudyBlockedError(f"{cfg.study}: holdout refused; cost items pending: "
                                + _pending(cfg))
    if cfg.holdout_open_blockers:
        raise StudyBlockedError(f"{cfg.study}: holdout refused; open blockers: "
                                + " | ".join(cfg.holdout_open_blockers))


def blind_trade_summary(trades: pd.DataFrame, sectors: dict[str, str]) -> dict[str, Any]:
    """Counts only: trades per instrument, sector and exit reason. No per-trade rows, no R, no
    MFE/MAE/capture, no times (entry and exit times plus prices would rebuild P&L)."""
    sector = trades["instrument"].map(sectors)
    return {"n_trades": len(trades),
            "by_instrument": {str(k): int(v) for k, v in
                              trades["instrument"].value_counts().sort_index().items()},
            "by_sector": {str(k): int(v) for k, v in sector.value_counts().sort_index().items()},
            "by_exit_reason": {str(k): int(v) for k, v in
                               trades["exit_reason"].value_counts().sort_index().items()}}


def excursion_diagnostics(cfg: StudyConfig, trades: pd.DataFrame,
                          sectors: dict[str, str]) -> pd.DataFrame:
    """MFE, MAE (in R) and the share of MFE captured at exit, by market, sector and exit type.

    Diagnostic only (Addendum A item 2): a stop or exit change based on these is a new variant.
    ``capture`` = exit excursion in R (price only, before costs) / MFE in R, for trades with
    MFE > 0. Refused while blind or while cost items are pending.
    """
    require_unblind_allowed(cfg)
    t = trades.assign(sector=trades["instrument"].map(sectors))
    pos = t["mfe_r"] > 0
    t["capture"] = (t["exit_excursion_r"] / t["mfe_r"]).where(pos)
    frames = []
    for level in ("instrument", "sector", "exit_reason"):
        g = t.groupby(level).agg(n=("mfe_r", "size"), mfe_r_mean=("mfe_r", "mean"),
                                 mae_r_mean=("mae_r", "mean"), capture_median=("capture",
                                                                               "median"))
        frames.append(g.rename_axis("key").reset_index().assign(level=level))
    return pd.concat(frames, ignore_index=True)
