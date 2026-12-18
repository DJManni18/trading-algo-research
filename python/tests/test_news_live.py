"""Live feed: alias matching, safety nets (missing / no schedule / drift), polite caching."""

from __future__ import annotations

import json
from datetime import date

import pandas as pd
import pytest

from tradealgo.config import load_news
from tradealgo.news.calendar import release_window
from tradealgo.news.live import alias_index, build_week, feed_week, fetch_feed, parse_feed

CFG = load_news()
WEEK = (date(2026, 12, 14), date(2026, 12, 20))


def _row(title: str, ccy: str, when: str, impact: str = "High") -> dict:
    return {"title": title, "country": ccy, "date": when, "impact": impact,
            "forecast": "", "previous": ""}


def _schedule(items: list[tuple[str, date]]) -> pd.DataFrame:
    rows = []
    for k, d in items:
        s, e = release_window(CFG.events[k], d)
        rows.append((k, CFG.events[k].name, CFG.events[k].currency, d, s, e))
    return pd.DataFrame(rows, columns=["event", "name", "currency", "local_date", "start_utc",
                                       "end_utc"])


FULL = dict.fromkeys(CFG.events, date(2026, 12, 31))
FEED = [
    _row("Official Bank Rate", "GBP", "2026-12-17T07:00:00-05:00"),
    _row("MPC Official Bank Rate Votes", "GBP", "2026-12-17T07:00:00-05:00"),
    _row("Main Refinancing Rate", "EUR", "2026-12-17T08:15:00-05:00"),
    _row("Monetary Policy Statement", "EUR", "2026-12-17T08:15:00-05:00"),
    _row("ECB Press Conference", "EUR", "2026-12-17T08:45:00-05:00"),
    _row("BOJ Policy Rate", "JPY", "2026-12-17T22:30:00-05:00"),
    _row("CPI y/y", "GBP", "2026-12-16T02:00:00-05:00"),
    _row("Employment Change", "AUD", "2026-12-16T19:30:00-05:00"),
    _row("Retail Sales m/m", "USD", "2026-12-16T08:30:00-05:00"),           # high, not core
    _row("CPI m/m", "CAD", "2026-12-14T08:30:00-05:00"),                    # unmapped ccy
    _row("Philly Fed Manufacturing Index", "USD", "2026-12-17T08:30:00-05:00", "Medium"),
]
SCHED = _schedule([("boe", date(2026, 12, 17)), ("ecb", date(2026, 12, 17)),
                   ("boj", date(2026, 12, 18)), ("uk_cpi", date(2026, 12, 16)),
                   ("au_emp", date(2026, 12, 17))])


def _kinds(week) -> list[tuple[str, str]]:
    return sorted((a.kind, a.values.get("event") or a.values.get("title", "")) for a in week.alerts)


def test_aliases_are_unique_per_currency() -> None:
    idx = alias_index(CFG)
    assert idx[("JPY", "Monetary Policy Statement")] == "boj"
    assert idx[("EUR", "Monetary Policy Statement")] == "ecb"
    assert idx[("GBP", "CPI y/y")] == "uk_cpi"
    assert ("AUD", "CPI y/y") not in idx


def test_feed_matches_by_name_and_uses_rule_windows() -> None:
    wk = build_week(CFG, parse_feed(FEED), SCHED, FULL, *WEEK)
    got = {(r.event, str(r.local_date)) for r in wk.windows.itertuples()}
    assert got == {("boe", "2026-12-17"), ("ecb", "2026-12-17"), ("boj", "2026-12-18"),
                   ("uk_cpi", "2026-12-16"), ("au_emp", "2026-12-17")}
    boj = wk.windows[wk.windows["event"] == "boj"].iloc[0]
    assert (boj["start_utc"], boj["end_utc"]) == release_window(CFG.events["boj"],
                                                                date(2026, 12, 18))
    assert _kinds(wk) == [("COMPANION", "ECB Press Conference"),
                          ("COMPANION", "MPC Official Bank Rate Votes"),
                          ("NOT_ON_LIST", "Retail Sales m/m")]
    assert [a.level for a in wk.alerts if a.kind == "NOT_ON_LIST"] == ["WARN"]


def test_expected_event_missing_from_feed_alerts_and_still_blocks() -> None:
    sched = pd.concat([SCHED, _schedule([("rba", date(2026, 12, 15))])])
    wk = build_week(CFG, parse_feed(FEED), sched, FULL, *WEEK)
    miss = [a for a in wk.alerts if a.kind == "MISSING_IN_FEED"]
    assert [(a.level, a.values["event"]) for a in miss] == [("ALERT", "rba")]
    rba = wk.windows[wk.windows["event"] == "rba"]
    assert list(rba["source"]) == ["schedule"]


def test_no_official_schedule_is_an_alert_not_a_silent_pass() -> None:
    cov = {**FULL, "nfp": date(2025, 4, 7)}
    wk = build_week(CFG, parse_feed(FEED), SCHED, cov, *WEEK)
    assert [(a.level, a.values["event"]) for a in wk.alerts if a.kind == "NO_SCHEDULE"] == [
        ("ALERT", "nfp")]


def test_time_mismatch_widens_the_window() -> None:
    feed = parse_feed([_row("Official Bank Rate", "GBP", "2026-12-17T08:00:00-05:00")])
    wk = build_week(CFG, feed, SCHED[SCHED["event"] == "boe"], FULL, *WEEK)
    w = wk.windows[wk.windows["event"] == "boe"].iloc[0]
    assert w["start_utc"] == pd.Timestamp("2026-12-17 12:00", tz="UTC")
    assert w["end_utc"] == pd.Timestamp("2026-12-17 13:00", tz="UTC")
    assert "TIME_MISMATCH" in [a.kind for a in wk.alerts]


def test_core_event_not_in_schedule_is_flagged_but_blocked() -> None:
    feed = parse_feed([_row("Cash Rate", "AUD", "2026-12-15T22:30:00-05:00")])
    wk = build_week(CFG, feed, SCHED, FULL, *WEEK)
    assert "UNSCHEDULED_IN_FEED" in [a.kind for a in wk.alerts]
    assert "rba" in set(wk.windows["event"])


def test_feed_week_is_monday_to_sunday() -> None:
    assert feed_week(parse_feed(FEED)) == WEEK


def test_fetch_is_cached_and_rate_limited(tmp_path) -> None:
    calls = []

    def opener(req, timeout):
        calls.append(req.get_header("User-agent"))
        return json.dumps(FEED).encode()

    a = fetch_feed(CFG, tmp_path, now=1000.0, opener=opener)
    b = fetch_feed(CFG, tmp_path, now=1000.0 + CFG.live.min_interval_s - 1, opener=opener)
    assert a == b == FEED and len(calls) == 1
    assert calls[0] == CFG.live.user_agent
    fetch_feed(CFG, tmp_path, now=1000.0 + CFG.live.min_interval_s + 1, opener=opener)
    assert len(calls) == 2


def test_feed_date_one_day_off_never_removes_the_scheduled_blackout() -> None:
    """Gate review 2026-12-18 (HIGH): a feed row one local day off the schedule used to count as
    'seen' via the +-1 day match, so the scheduled date got no window and no alert."""
    boj = parse_feed([_row("BOJ Policy Rate", "JPY", "2026-12-17T00:00:00-05:00")])  # 12-17 JST
    wk = build_week(CFG, boj, _schedule([("boj", date(2026, 12, 18))]), FULL, *WEEK)
    got = {(r.event, str(r.local_date), r.source) for r in wk.windows.itertuples()}
    assert got == {("boj", "2026-12-18", "schedule"), ("boj", "2026-12-17", "feed")}
    assert [(a.level, a.kind) for a in wk.alerts if a.values.get("event") == "boj"] == [
        ("ALERT", "DATE_MISMATCH")]
    nfp = parse_feed([_row("Non-Farm Employment Change", "USD", "2026-12-17T08:30:00-05:00")])
    wk = build_week(CFG, nfp, _schedule([("nfp", date(2026, 12, 18))]), FULL, *WEEK)
    assert {str(d) for d in wk.windows["local_date"]} == {"2026-12-17", "2026-12-18"}
    assert "DATE_MISMATCH" in [a.kind for a in wk.alerts]
    assert "UNSCHEDULED_IN_FEED" not in [a.kind for a in wk.alerts]


def test_every_scheduled_date_gets_a_window_even_when_the_feed_is_empty() -> None:
    wk = build_week(CFG, parse_feed([]), SCHED, FULL, *WEEK)
    assert len(wk.windows) == len(SCHED)
    assert set(wk.windows["source"]) == {"schedule"}
    assert sum(a.kind == "MISSING_IN_FEED" for a in wk.alerts) == len(SCHED)


def test_alias_collision_raises() -> None:
    ev = dict(CFG.events)
    ev["dup"] = ev["boe"].model_copy(update={"name": "dup"})
    with pytest.raises(ValueError, match="maps to both"):
        alias_index(CFG.model_copy(update={"events": ev}))


def test_feed_week_starting_sunday_belongs_to_the_next_week() -> None:
    feed = parse_feed([_row("X", "AUD", "2026-12-13T18:00:00-05:00"),   # Sunday evening NY
                       _row("Y", "USD", "2026-12-18T10:00:00-05:00")])
    assert feed_week(feed) == WEEK
    assert feed_week(parse_feed([_row("X", "AUD", "2026-12-13T18:00:00-05:00")])) == WEEK
