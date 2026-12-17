"""Build the Phase 2 data validation report (markdown) and resampled Parquet files."""

from __future__ import annotations

from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd

from tradealgo.config import Instrument
from tradealgo.data.resample import resample
from tradealgo.data.validate import (
    first_fridays,
    gaps,
    integrity,
    is_weekend,
    outliers,
    release_spike_check,
    summarise_tz_check,
)

# Instruments with a daily trading halt 17:00-18:00 NY (CME-style hours).
_DAILY_BREAK_KINDS = {"metal", "energy"}


def _md(df: pd.DataFrame, index: bool = True) -> str:
    return df.to_markdown(index=index) if not df.empty else "_none_"


def _tz_section(m1: pd.DataFrame, inst: Instrument) -> tuple[str, pd.DataFrame]:
    start, end = m1.index[0], m1.index[-1]
    if inst.kind == "energy":
        # EIA weekly petroleum status report: Wednesdays 10:30 NY (holiday weeks shift; noise).
        days = pd.date_range(start.tz_localize(None).normalize(), end.tz_localize(None),
                             freq="W-WED")
        label, chk = "EIA inventories (Wed 10:30 NY)", release_spike_check(m1, list(days), 10, 30)
    else:
        days = first_fridays(start, end)
        label, chk = "US NFP proxy (first Friday 08:30 NY)", release_spike_check(
            m1, days, 8, 30)
    summ = summarise_tz_check(chk)
    return f"Event: {label}\n\n{_md(summ)}", summ


def _session_jumps(d1: pd.DataFrame, top_n: int = 10) -> pd.DataFrame:
    """Largest open-vs-previous-close jumps between consecutive D1 bars (gaps / roll jumps)."""
    prev_close = d1["close"].shift(1)
    jump = (d1["open"] / prev_close - 1) * 100
    out = pd.DataFrame({"fx_date": d1["fx_date"], "prev_close": prev_close,
                        "open": d1["open"], "jump_pct": jump.round(3)})
    return out.reindex(jump.abs().sort_values(ascending=False).index).head(top_n)


def analyse_symbol(
    name: str, inst: Instrument, m1: pd.DataFrame, out_dir: Path
) -> tuple[str, dict]:
    """Validate one instrument, write resampled Parquet, return (markdown section, summary)."""
    m1 = m1.sort_index()
    integ = integrity(m1)
    clean = m1[~is_weekend(m1.index)]
    brk = (17, 18) if inst.kind in _DAILY_BREAK_KINDS else None
    gap = gaps(clean, daily_break=brk)
    outl = outliers(clean)
    tz_md, tz_summ = _tz_section(clean, inst)

    bars = {tf: resample(clean, tf) for tf in ("H1", "H4", "D1")}
    for tf, b in bars.items():
        p = out_dir / tf / f"{name}.parquet"
        p.parent.mkdir(parents=True, exist_ok=True)
        b.to_parquet(p)
    h1 = bars["H1"]
    thin_h1 = int((h1["n_m1"] < 30).sum())

    cov = gap.coverage_by_year
    summary = {
        "instrument": name,
        "first_bar_utc": str(m1.index[0]),
        "last_bar_utc": str(m1.index[-1]),
        "m1_rows": integ["rows"],
        "weekend_bars": integ["weekend_bars"],
        "ohlc_errors": integ["high_below_open_or_close"] + integ["low_above_open_or_close"]
        + integ["high_below_low"] + integ["non_positive"] + integ["nan_rows"],
        "min_year_coverage_pct": float(cov["coverage_pct"].min()),
        "median_year_coverage_pct": float(cov["coverage_pct"].median()),
        "gaps_>24h": gap.gap_count_by_len[">24 h"],
        "gaps_2-24h": gap.gap_count_by_len["2-24 h"],
        "spikes": len(outl["spikes"]),
        "wick_spikes": len(outl["wick_spikes"]),
        "large_moves": len(outl["large_moves"]),
        "thin_h1_bars(<30 m1)": thin_h1,
        "tz_on_time_noDST": float(tz_summ.loc[False, "on_time"]) if False in tz_summ.index
        else np.nan,
        "tz_on_time_DST": float(tz_summ.loc[True, "on_time"]) if True in tz_summ.index
        else np.nan,
    }

    sec = [
        f"## {name} (HistData `{inst.histdata}`)",
        f"Range: {summary['first_bar_utc']} → {summary['last_bar_utc']} · "
        f"{integ['rows']:,} M1 rows",
        "### Integrity", _md(pd.Series(integ, name="count").to_frame()),
        "### Coverage by year (market-hours minutes present)", _md(cov),
        "### Gap counts (missing market-hours runs)",
        _md(pd.Series(gap.gap_count_by_len, name="runs").to_frame()),
        "### Largest gaps", _md(gap.largest_gaps, index=False),
        "### Timezone check (peak |M1 return| vs scheduled release)", tz_md,
        "### Outliers",
        f"Reverting spikes (likely bad prints): {len(outl['spikes'])} · "
        f"wick spikes: {len(outl['wick_spikes'])} · large non-reverting moves: "
        f"{len(outl['large_moves'])}",
        "Top reverting spikes:", _md(outl["spikes"].reindex(
            outl["spikes"]["z"].abs().sort_values(ascending=False).index).head(10)),
        "Top large moves:", _md(outl["large_moves"].reindex(
            outl["large_moves"]["z"].abs().sort_values(ascending=False).index).head(10)),
        "### Largest D1 open-vs-previous-close jumps (weekend gaps, rolls)",
        _md(_session_jumps(bars["D1"]), index=False),
        f"Thin H1 bars (< 30 M1 bars): {thin_h1:,} of {len(h1):,}",
    ]
    return "\n\n".join(sec), summary


def build_report(
    m1_frames: dict[str, pd.DataFrame],
    instruments: dict[str, Instrument],
    out_dir: Path,
    report_path: Path,
) -> pd.DataFrame:
    """Validate all instruments; write resampled Parquet and the markdown report."""
    sections, summaries = [], []
    for name, m1 in m1_frames.items():
        sec, summ = analyse_symbol(name, instruments[name], m1, out_dir)
        sections.append(sec)
        summaries.append(summ)
    summary = pd.DataFrame(summaries).set_index("instrument")
    header = [
        "# Phase 2 — Data validation report (HistData M1)",
        f"Generated {date.today().isoformat()} by `tradealgo validate-data`. "
        "Source timestamps converted to UTC with the two-segment clock in `config/base.yaml` "
        "(New York time to 2018, EET/EEST - 7 h from 2019; see docs/DATA_FINDINGS.md §1).",
        "**Spreads:** HistData has no bid/ask. Every spread before the broker's MT5 history "
        "window is *modelled* (broker spread profile by instrument, hour and weekday, plus news "
        "widening), not observed. The +50% and +100% cost stress tests in Phase 5 exist partly "
        "to cover this uncertainty.",
        "## Summary", _md(summary.T),
    ]
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text("\n\n".join(header + sections) + "\n", encoding="utf-8")
    return summary
