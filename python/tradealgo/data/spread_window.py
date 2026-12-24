"""Study 2 Addendum O5: valid opening hours per market in the January spread window (read-only,
outside the code hash).

An opening hour is the first hour after a market's session open (B2/H1, the same definition the
spread p90 uses: ``s2.timing.session_open_utc``, so for evening opens it lies in the previous
UTC day's file, including the Sunday files). It is VALID with at least 80 % of its expected
samples (3600 / the logger's ``interval_s`` rows for that symbol). Each market needs at least
18 valid opening hours over the window's weekdays (2027-01-04 .. 2027-01-29). A weekday with
no log file at all is a LOST day.

Extension rule (O5): if a full weekday is lost or a market falls short, the window is extended
by the missing weekdays; it is never shortened and gaps are never filled. Reading used here:
extension = max(lost weekdays, max over markets of (invalid hours - (weekdays - 18))), i.e.
enough extra weekdays for every market to reach 18 valid hours if the new days are valid. The
end date is a constant in frozen code (``s2/spreads.py``), so an extension needs a code change.
"""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any

import pandas as pd

from tradealgo.s2.spreads import WINDOW_START, window_days
from tradealgo.s2.timing import session_open_utc

WINDOW_LAST_WEEKDAY = date(2027, 1, 29)
MIN_SHARE, MIN_VALID = 0.8, 18


def _rows(log_dir: Path, first: date, last: date) -> pd.DataFrame:
    files = [f for f in sorted(log_dir.glob("*.csv"))
             if first - timedelta(days=2) <= date.fromisoformat(f.stem) <= last]
    if not files:
        return pd.DataFrame({"ts": pd.Series([], dtype="datetime64[ns, UTC]"), "symbol": []})
    df = pd.concat([pd.read_csv(f, usecols=["ts_utc", "symbol"]) for f in files],
                   ignore_index=True)
    return pd.DataFrame({"ts": pd.to_datetime(df["ts_utc"], utc=True), "symbol": df["symbol"]})


def count(log_dir: Path, symbols: dict[str, str], open_hours: dict[str, list[int]],
          interval_s: float, now: datetime | None = None,
          days: list[date] | None = None) -> dict[str, Any]:
    """Valid opening hours so far, per market, and the extension the rule would need."""
    now_ts = pd.Timestamp(now or datetime.now(UTC))
    days = days or window_days(WINDOW_START, WINDOW_LAST_WEEKDAY)
    need = MIN_SHARE * 3600.0 / interval_s
    rows = _rows(log_dir, days[0], days[-1])
    per: dict[str, Any] = {}
    for m, sym in symbols.items():
        opens = session_open_utc(pd.Series(days), open_hours[m])
        t = rows.loc[rows["symbol"] == sym, "ts"]
        hours = []
        for d, o in zip(days, opens, strict=True):
            if o + pd.Timedelta(hours=1) > now_ts:
                continue                                  # not over yet
            n = int(((t >= o) & (t < o + pd.Timedelta(hours=1))).sum())
            hours.append((d, n, n >= need))
        valid = sum(v for _, _, v in hours)
        per[m] = {"evaluated": len(hours), "valid": valid, "invalid": len(hours) - valid,
                  "invalid_days": [str(d) for d, _, v in hours if not v]}
    today = now_ts.date()
    lost = [str(d) for d in days if d < today and not (log_dir / f"{d}.csv").exists()]
    allowed = len(days) - MIN_VALID
    ext = max([len(lost)] + [p["invalid"] - allowed for p in per.values()] + [0])
    new_end = None
    if ext:
        new_end = (pd.Timestamp(days[-1]) + pd.offsets.BDay(ext)).date()
    return {"window": f"{days[0]}..{days[-1]} ({len(days)} weekdays)",
            "expected_per_hour": 3600.0 / interval_s, "valid_needs": need,
            "markets": per, "lost_weekdays": lost, "extension_weekdays": ext,
            "extended_last_weekday": str(new_end) if new_end else None}


def report(broker: str, study: str, now: datetime | None = None) -> str:
    from tradealgo.config import load_base, load_broker
    from tradealgo.s2.specs import load_markets
    from tradealgo.studies import load_study

    cfg = load_study(study)
    markets, _, _ = load_markets(cfg.symbols)
    out = load_base().paths.resolve().data_dir / "spreads" / broker / study
    r = count(out, dict(cfg.symbols), {m: s.open_hour_ny for m, s in markets.items()},
              load_broker(broker).spread_logger.interval_s, now)
    lines = [f"January window {r['window']}: an opening hour is valid with >= "
             f"{r['valid_needs']:.0f} of {r['expected_per_hour']:.0f} expected rows; each "
             f"market needs >= {MIN_VALID} valid"]
    for m, p in r["markets"].items():
        bad = f" (invalid: {', '.join(p['invalid_days'])})" if p["invalid_days"] else ""
        lines.append(f"  {m:8s} valid {p['valid']:2d} of {p['evaluated']:2d} so far{bad}")
    lines.append(f"lost weekdays (no file): {r['lost_weekdays'] or 'none'}")
    lines.append("extension needed: " + (
        f"{r['extension_weekdays']} weekday(s), to {r['extended_last_weekday']} "
        "(needs a code change: the end date is frozen)" if r["extension_weekdays"] else "none"))
    return "\n".join(lines)
