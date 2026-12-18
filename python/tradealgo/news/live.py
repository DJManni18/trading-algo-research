"""Live ForexFactory weekly feed: read-only fetch, match to the fixed core list, safety nets.

The feed is only a *confirmation* source. Blackout windows always come from the same official
time rules as the backtest (``calendar.release_window``), so backtest and live block identical
windows. Matching is by (currency, title) through the alias table in ``config/news.yaml``, never
by the feed's impact label.

Safety nets (user decision 2026-12-18):

1. **MISSING_IN_FEED** (alert): the official schedule expects a core event this week but the feed
   has no matching row. The blackout is still applied from the schedule; the alert says so.
   **NO_SCHEDULE** (alert): there is no official schedule loaded for an event this week, so
   the check cannot run; the user must load the official calendar (docs/NEWS_DATA.md).
2. **NOT_ON_LIST** (warning, logged, no block): the feed shows a high-impact event for a mapped
   currency that is not on the core list and not a companion of one (e.g. a press conference
   inside a core event's blackout, logged as COMPANION at info level). Makes drift visible.

Other checks: **TIME_MISMATCH** (warning) when the feed time is outside the rule window by more
than ``time_tolerance_min``; the live window is then widened to include the feed time.
**UNSCHEDULED_IN_FEED** (warning) when the feed lists a core event on a date the schedule does
not have; it is blocked anyway (a live filter can block what it can see in advance).

Notifications (Telegram) are Phase 6; here alerts are returned and logged.
"""

from __future__ import annotations

import json
import logging
import time
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date, timedelta
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

import pandas as pd

from tradealgo.config import NewsCfg
from tradealgo.news.calendar import release_window

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class Alert:
    level: str            # "ALERT" (needs the user) | "WARN" (logged) | "INFO"
    kind: str
    message: str
    values: dict[str, Any] = field(default_factory=dict)


@dataclass
class LiveWeek:
    windows: pd.DataFrame          # columns as calendar.COLUMNS + source
    alerts: list[Alert]


Opener = Callable[[urllib.request.Request, float], bytes]


def fetch_feed(cfg: NewsCfg, data_dir: Path, now: float | None = None,
               opener: Opener | None = None) -> list[dict]:
    """Return the weekly feed, from the disk cache if it is younger than ``min_interval_s``.

    Read-only GET with a generic user agent; never more than one request per interval.
    """
    now = time.time() if now is None else now
    path = data_dir / cfg.live.cache_file
    if path.exists():
        cached = json.loads(path.read_text("utf-8"))
        if now - cached["fetched_at"] < cfg.live.min_interval_s:
            return cached["rows"]
    req = urllib.request.Request(cfg.live.url, headers={"User-Agent": cfg.live.user_agent})
    if opener is None:
        def opener(r: urllib.request.Request, timeout: float) -> bytes:
            with urllib.request.urlopen(r, timeout=timeout) as resp:
                return resp.read()
    rows = json.loads(opener(req, cfg.live.timeout_s).decode("utf-8"))
    if not isinstance(rows, list):
        raise ValueError("unexpected feed format")
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps({"fetched_at": now, "rows": rows}), "utf-8")
    tmp.replace(path)
    return rows


def parse_feed(rows: list[dict]) -> pd.DataFrame:
    """Feed rows -> DataFrame(title, currency, time_utc, impact)."""
    out = [{"title": str(r["title"]).strip(), "currency": str(r["country"]).strip(),
            "time_utc": pd.Timestamp(r["date"]).tz_convert("UTC"),
            "impact": str(r.get("impact", ""))} for r in rows]
    return pd.DataFrame(out, columns=["title", "currency", "time_utc", "impact"])


def alias_index(cfg: NewsCfg) -> dict[tuple[str, str], str]:
    """(currency, title) -> event key. Raises if one title maps to two events."""
    idx: dict[tuple[str, str], str] = {}
    for key, ev in cfg.events.items():
        for a in ev.aliases:
            k = (ev.currency, a)
            if k in idx and idx[k] != key:
                raise ValueError(f"alias {k} maps to both {idx[k]} and {key}")
            idx[k] = key
    return idx


def build_week(cfg: NewsCfg, feed: pd.DataFrame, schedule: pd.DataFrame,
               coverage: dict[str, date], week_start: date, week_end: date) -> LiveWeek:
    """Live blackout windows for local dates ``week_start``..``week_end`` and the alerts.

    ``schedule``/``coverage``: from ``calendar.build_calendar`` (official dates + rule times).
    """
    idx = alias_index(cfg)
    tol = pd.Timedelta(minutes=cfg.live.time_tolerance_min)
    pad = pd.Timedelta(days=cfg.live.match_days)
    alerts: list[Alert] = []
    windows: list[dict] = []
    matched_rows: set[int] = set()

    # 1. core events seen in the feed, one per (event, local date)
    seen: dict[tuple[str, date], list[pd.Timestamp]] = {}
    for i, r in feed.iterrows():
        key = idx.get((r["currency"], r["title"]))
        if key is None:
            continue
        matched_rows.add(i)
        d = r["time_utc"].tz_convert(ZoneInfo(cfg.events[key].tz)).date()
        seen.setdefault((key, d), []).append(r["time_utc"])
    sched = schedule[(schedule["local_date"] >= week_start - pad.to_pytimedelta())
                     & (schedule["local_date"] <= week_end + pad.to_pytimedelta())]
    for (key, d), times in sorted(seen.items()):
        ev = cfg.events[key]
        s, e = release_window(ev, d)
        lo, hi = min(times), max(times)
        if lo < s - tol or hi > e + tol:
            alerts.append(Alert("WARN", "TIME_MISMATCH",
                                f"{ev.name} {d}: feed time {lo:%H:%M} UTC outside rule window "
                                f"{s:%H:%M}-{e:%H:%M} UTC; window widened",
                                {"event": key, "date": str(d)}))
            s, e = min(s, lo), max(e, hi)
        near = sched[(sched["event"] == key)
                     & (abs(pd.to_datetime(sched["local_date"]) - pd.Timestamp(d)) <= pad)]
        if near.empty and coverage.get(key, date.min) >= d:
            alerts.append(Alert("WARN", "UNSCHEDULED_IN_FEED",
                                f"{ev.name} on {d} is in the feed but not in the official "
                                "schedule; blocked anyway", {"event": key, "date": str(d)}))
        windows.append({"event": key, "name": ev.name, "currency": ev.currency,
                        "local_date": d, "start_utc": s, "end_utc": e, "source": "feed"})

    # 2. safety net 1: expected by the schedule but not in the feed (or no schedule at all)
    for key, ev in cfg.events.items():
        if coverage.get(key, date.min) < week_end:
            alerts.append(Alert("ALERT", "NO_SCHEDULE",
                                f"No official schedule loaded for {ev.name} up to {week_end} "
                                f"(known to {coverage.get(key)}): cannot check the feed; load "
                                "the official calendar", {"event": key}))
            continue
        exp = schedule[(schedule["event"] == key) & (schedule["local_date"] >= week_start)
                       & (schedule["local_date"] <= week_end)]
        for _, x in exp.iterrows():
            hit = [d for (k, d) in seen if k == key
                   and abs((d - x["local_date"]).days) <= cfg.live.match_days]
            if not hit:
                alerts.append(Alert("ALERT", "MISSING_IN_FEED",
                                    f"{ev.name} expected {x['local_date']} (official schedule) "
                                    "but not in the live feed; blackout applied from the "
                                    "schedule", {"event": key, "date": str(x["local_date"])}))
                windows.append({**{c: x[c] for c in ("event", "name", "currency", "local_date",
                                                     "start_utc", "end_utc")},
                                "source": "schedule"})

    # 3. safety net 2: high-impact feed rows not on the list (drift log; never blocks)
    bo = (pd.Timedelta(minutes=cfg.blackout.before_min),
          pd.Timedelta(minutes=cfg.blackout.after_min))
    for i, r in feed.iterrows():
        if i in matched_rows or r["impact"] != cfg.live.high_label:
            continue
        if r["currency"] not in cfg.event_map:
            continue
        comp = [w for w in windows if w["currency"] == r["currency"]
                and w["start_utc"] - bo[0] <= r["time_utc"] <= w["end_utc"] + bo[1]]
        v = {"title": r["title"], "currency": r["currency"], "time_utc": str(r["time_utc"])}
        if comp:
            alerts.append(Alert("INFO", "COMPANION", f"{r['currency']} {r['title']} inside the "
                                f"{comp[0]['name']} blackout", v))
        else:
            alerts.append(Alert("WARN", "NOT_ON_LIST", f"High-impact {r['currency']} "
                                f"'{r['title']}' at {r['time_utc']:%Y-%m-%d %H:%M} UTC is not on "
                                "the core list (logged, not blocked)", v))

    for a in alerts:
        log.log({"ALERT": logging.ERROR, "WARN": logging.WARNING}.get(a.level, logging.INFO),
                "%s %s", a.kind, a.message)
    cols = ["event", "name", "currency", "local_date", "start_utc", "end_utc", "source"]
    w = pd.DataFrame(windows, columns=cols)
    return LiveWeek(w.sort_values("start_utc").reset_index(drop=True), alerts)


def feed_week(feed: pd.DataFrame) -> tuple[date, date]:
    """Monday..Sunday (New York dates) spanned by the feed (ForexFactory weeks start Sunday NY;
    the Sunday-evening rows belong to the trading week that follows)."""
    ny = feed["time_utc"].dt.tz_convert("America/New_York")
    mid = ny.iloc[len(ny) // 2].date()
    mon = mid - timedelta(days=mid.weekday())
    return mon, mon + timedelta(days=6)
