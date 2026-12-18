"""Historical news calendar (Phase 4): build it, and answer blackout / news-cost questions.

Method (docs/NEWS_DATA.md):

- **Dates** come from the official lists (FOMC, BoJ) or, for the other core events, from the
  ForexFactory archive's raw local date string. That string is a Tehran-time date, which equals
  the local release date for every core event (checked); its *time* is unreliable (midnight
  placeholders, a wrong +04:30 label from 2023), so it is never used.
- **Times** come from each event's official release-time rule in ``config/news.yaml``, as local
  wall-clock time in the event's timezone, converted to UTC with zoneinfo (DST-aware).
- **Unscheduled** meetings are dropped (a live filter could not have known them).

A release is a window [start, end] (end = start except BoJ: 11:00-14:00 JST). The blackout
adds ``before_min``/``after_min`` (inclusive); the news *cost* window uses the broker's
``spread_model.news`` minutes instead. The calendar knows only scheduled times, all public in
advance, so using it in a backtest is not lookahead.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import date, datetime, time
from pathlib import Path
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd

from tradealgo.config import NewsCfg, NewsEvent

COLUMNS = ["event", "name", "currency", "local_date", "start_utc", "end_utc"]


def _hhmm(s: str) -> time:
    h, m = s.split(":")
    return time(int(h), int(m))


def release_window(ev: NewsEvent, d: date) -> tuple[pd.Timestamp, pd.Timestamp]:
    """UTC [start, end] of ``ev`` on local date ``d`` from its time rules (and overrides)."""
    rules = [r for r in ev.times if r.since <= d]
    if not rules:
        raise ValueError(f"{ev.name}: no time rule for {d}")
    rule = max(rules, key=lambda r: r.since)
    start = ev.time_overrides.get(d, rule.start)
    end = start if d in ev.time_overrides else (rule.end or rule.start)
    tz = ZoneInfo(ev.tz)
    s = pd.Timestamp(datetime.combine(d, _hhmm(start), tz)).tz_convert("UTC")
    e = pd.Timestamp(datetime.combine(d, _hhmm(end), tz)).tz_convert("UTC")
    return s, e


def load_official(path: Path) -> tuple[set[date], date]:
    """Official date list: ``{"2024": ["2024-01-31", ...]}`` or a flat list. Returns the dates and
    the last day they cover (31 Dec of the last year present)."""
    raw = json.loads(path.read_text("utf-8"))
    items = [x for v in raw.values() for x in v] if isinstance(raw, dict) else list(raw)
    dates = {date.fromisoformat(x) for x in items}
    return dates, date(max(d.year for d in dates), 12, 31)


def archive_dates(rows: list[dict], currency: str, aliases: list[str],
                  start: date, end: date) -> set[date]:
    """Local release dates of one event in the ForexFactory archive (date string only)."""
    al = set(aliases)
    out = set()
    for r in rows:
        if r.get("Currency") == currency and r.get("Event") in al:
            d = date.fromisoformat(str(r["DateTime"])[:10])
            if start <= d <= end:
                out.add(d)
    return out


def build_calendar(cfg: NewsCfg, data_dir: Path,
                   archive_rows: list[dict] | None = None) -> tuple[pd.DataFrame, dict[str, date]]:
    """All scheduled core releases, plus per-event coverage end (last date the list is known).

    ``archive_rows`` can be passed in (tests); otherwise the archive file is read.
    """
    if archive_rows is None and any(e.dates_from == "archive" for e in cfg.events.values()):
        archive_rows = json.loads((data_dir / cfg.archive.path).read_text("utf-8"))
    rows, coverage = [], {}
    for key, ev in cfg.events.items():
        if ev.dates_from == "official":
            if ev.official_file is None:
                raise ValueError(f"{key}: dates_from official needs official_file")
            dates, cov = load_official(data_dir / ev.official_file)
            dates = {d for d in dates if d >= cfg.archive.start}
        else:
            dates = archive_dates(archive_rows or [], ev.currency, ev.aliases,
                                  cfg.archive.start, cfg.archive.end)
            cov = cfg.archive.end
            if ev.official_file is not None:   # official calendars extend past the archive
                more, cov = load_official(data_dir / ev.official_file)
                dates |= {d for d in more if d > cfg.archive.end}
        dates -= set(ev.unscheduled)
        for d in sorted(dates):
            s, e = release_window(ev, d)
            rows.append((key, ev.name, ev.currency, d, s, e))
        coverage[key] = cov
    df = pd.DataFrame(rows, columns=COLUMNS)
    for c in ("start_utc", "end_utc"):   # explicit ns: int64 views below assume nanoseconds
        df[c] = pd.to_datetime(df[c], utc=True).dt.as_unit("ns")
    df = df.sort_values(["start_utc", "event"])
    return df.reset_index(drop=True), coverage


@dataclass
class _Track:
    start: np.ndarray       # int64 ns, sorted
    end: np.ndarray
    event: np.ndarray       # str
    max_len: int            # longest window, ns


class NewsCalendar:
    """Per-instrument lookups over the release windows (via ``event_map``)."""

    def __init__(self, events: pd.DataFrame, event_map: dict[str, list[str]],
                 blackout_min: tuple[int, int], cost_min: tuple[int, int],
                 covered_until: date, covered_from: date = date.min) -> None:
        self.events = events
        self.covered_until = covered_until
        self.covered_from = covered_from
        m = pd.Timedelta(minutes=1).value
        self._bo = (blackout_min[0] * m, blackout_min[1] * m)
        self._cost = (cost_min[0] * m, cost_min[1] * m)
        self._tracks: dict[str, _Track] = {}
        insts = {i for v in event_map.values() for i in v}
        for inst in insts:
            ccys = [c for c, v in event_map.items() if inst in v]
            ev = events[events["currency"].isin(ccys)].sort_values("start_utc")
            s, e = (pd.to_datetime(ev[c], utc=True).dt.as_unit("ns").astype("int64").to_numpy()
                    for c in ("start_utc", "end_utc"))
            self._tracks[inst] = _Track(s, e, ev["name"].to_numpy(),
                                        int((e - s).max()) if len(ev) else 0)

    @classmethod
    def from_config(cls, cfg: NewsCfg, data_dir: Path, cost_before_min: int,
                    cost_after_min: int) -> NewsCalendar:
        events, cov = build_calendar(cfg, data_dir)
        return cls(events, cfg.event_map, (cfg.blackout.before_min, cfg.blackout.after_min),
                   (cost_before_min, cost_after_min), min(cov.values()), cfg.archive.start)

    def _first_hit(self, inst: str, lo: int, hi: int, pad: tuple[int, int]) -> int | None:
        """Index of the first window with [start - pre, end + post] meeting [lo, hi]."""
        tr = self._tracks.get(inst)
        if tr is None or not len(tr.start):
            return None
        pre, post = pad
        j1 = int(np.searchsorted(tr.start, hi + pre, side="right"))
        j0 = int(np.searchsorted(tr.start, lo - post - tr.max_len, side="left"))
        for j in range(j0, j1):
            if tr.end[j] + post >= lo:
                return j
        return None

    def blackout(self, inst: str, ts: pd.Timestamp) -> dict | None:
        """Decision-record values if a new entry at ``ts`` is inside a blackout, else None."""
        t = ts.value
        j = self._first_hit(inst, t, t, self._bo)
        if j is None:
            return None
        tr = self._tracks[inst]
        if t < tr.start[j]:
            mins = (t - tr.start[j]) / 6e10
        elif t > tr.end[j]:
            mins = (t - tr.end[j]) / 6e10
        else:
            mins = 0.0
        return {"event": str(tr.event[j]), "impact": "high", "minutes_from_event": mins}

    def in_news(self, inst: str, ts: pd.Timestamp, span: pd.Timedelta) -> bool:
        """Cost hook: does [ts, ts + span) (or the instant ts if span is 0) meet a cost window?"""
        lo = ts.value
        hi = lo + max(span.value - 1, 0)
        return self._first_hit(inst, lo, hi, self._cost) is not None


def check_coverage(cal: NewsCalendar, first_bar: pd.Timestamp, last_close: pd.Timestamp) -> None:
    """Refuse data outside the calendar's coverage (no silent missing events at either end).
    A bar closing on ``covered_until`` itself is allowed; a day later is refused."""
    if first_bar.date() < cal.covered_from:
        raise ValueError(f"news calendar starts {cal.covered_from}, data start "
                         f"{first_bar.date()} (docs/NEWS_DATA.md)")
    if last_close.date() > cal.covered_until:
        raise ValueError(f"news calendar covers only to {cal.covered_until}, data run to "
                         f"{last_close.date()} (docs/NEWS_DATA.md; holdout blocker)")
