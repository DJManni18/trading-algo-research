"""Read-only spread-logger status (Study 2 Addendum M1): last entry, heartbeat, symbols covered
and uptime gaps (no rows for more than 60 s, B9) since a UTC date."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pandas as pd

GAP_S = 60


def gaps(ts: pd.Series, gap_s: int = GAP_S, until: pd.Timestamp | None = None) -> pd.DataFrame:
    """Uptime gaps: consecutive distinct row times more than ``gap_s`` apart, plus an open gap
    from the last row to ``until`` (now)."""
    t = pd.Series(sorted(pd.to_datetime(ts, utc=True).unique()))
    if until is not None and len(t):
        t = pd.concat([t, pd.Series([until])], ignore_index=True)
    d = t.diff().dt.total_seconds()
    g = pd.DataFrame({"from": t.shift(1), "to": t, "seconds": d})
    return g[g["seconds"] > gap_s].reset_index(drop=True)


def status(out_dir: Path, heartbeat: Path, since: str, symbols: list[str],
           now: datetime | None = None) -> dict[str, Any]:
    now_ts = pd.Timestamp(now or datetime.now(UTC))
    start = pd.Timestamp(since, tz="UTC")
    files = sorted(f for f in out_dir.glob("*.csv") if f.stem >= start.strftime("%Y-%m-%d"))
    frames = [pd.read_csv(f, usecols=["ts_utc", "symbol"]) for f in files]
    df = pd.concat(frames, ignore_index=True) if frames else pd.DataFrame(columns=["ts_utc",
                                                                                   "symbol"])
    df["ts_utc"] = pd.to_datetime(df["ts_utc"], utc=True)
    df = df[df["ts_utc"] >= start]
    all_files = sorted(out_dir.glob("*.csv"))
    last = None
    if all_files:
        tail = pd.read_csv(all_files[-1], usecols=["ts_utc"])
        last = str(tail["ts_utc"].iloc[-1]) if len(tail) else None
    hb = json.loads(heartbeat.read_text("utf-8")) if heartbeat.exists() else None
    g = gaps(df["ts_utc"], until=now_ts) if len(df) else pd.DataFrame()
    counts = df.groupby("symbol").size().reindex(symbols, fill_value=0).astype(int).to_dict()
    return {"now_utc": now_ts.isoformat(timespec="seconds"), "last_entry_utc": last,
            "heartbeat": hb, "since": start.date().isoformat(), "files": len(files),
            "rows_per_symbol": counts, "gaps": g}


def report(broker: str, study: str, since: str) -> str:
    from tradealgo.config import REPO_ROOT, load_base
    from tradealgo.studies import load_study

    symbols = list(load_study(study).symbols.values())
    out = load_base().paths.resolve().data_dir / "spreads" / broker / study
    s = status(out, REPO_ROOT / "logs" / f"heartbeat_{broker}_{study}.json", since, symbols)
    lines = [f"now (UTC): {s['now_utc']}", f"last entry (UTC): {s['last_entry_utc']}",
             f"heartbeat: {s['heartbeat']}",
             f"since {s['since']}: {s['files']} daily files"]
    missing = [k for k, v in s["rows_per_symbol"].items() if v == 0]
    lines.append("rows per symbol: " + ", ".join(f"{k} {v}" for k, v in
                                                 s["rows_per_symbol"].items()))
    lines.append(f"symbols with no rows: {missing or 'none'}")
    g = s["gaps"]
    if len(g):
        lines.append(f"gaps over {GAP_S} s: {len(g)}, total {g['seconds'].sum() / 3600:.2f} h; "
                     "longest:")
        for r in g.sort_values("seconds", ascending=False).head(10).itertuples():
            lines.append(f"  {r._1} -> {r.to}  {r.seconds / 60:.1f} min")
    else:
        lines.append(f"gaps over {GAP_S} s: none")
    return "\n".join(lines)
