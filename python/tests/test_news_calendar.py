"""News calendar: official time rules -> UTC (timezone proof), archive dates, blackout lookups."""

from __future__ import annotations

import json
from collections import Counter
from datetime import date, timedelta, timezone

import pandas as pd
import pytest

from tradealgo.config import REPO_ROOT, load_base, load_instruments, load_news
from tradealgo.news.calendar import NewsCalendar, archive_dates, build_calendar, release_window

CFG = load_news()
EV = CFG.events
DATA = load_base().paths.resolve().data_dir
TEHRAN_STD = timezone(timedelta(hours=3, minutes=30))
U = lambda s: pd.Timestamp(s, tz="UTC")  # noqa: E731


# --- timezone conversion -----------------------------------------------------------------------
@pytest.mark.parametrize(("key", "d", "start", "end"), [
    # US: EST (UTC-5) in January, EDT (UTC-4) in July
    ("nfp", date(2015, 1, 9), "2015-01-09 13:30", None),
    ("nfp", date(2015, 7, 2), "2015-07-02 12:30", None),
    # US DST began 2024-03-10, UK DST 2024-03-31: the mismatch weeks
    ("us_cpi", date(2024, 3, 12), "2024-03-12 12:30", None),   # EDT already
    ("uk_cpi", date(2024, 3, 20), "2024-03-20 07:00", None),   # London still GMT
    ("ecb", date(2024, 3, 7), "2024-03-07 13:15", None),       # CET (UTC+1), 14:15 local
    ("ecb", date(2022, 6, 9), "2022-06-09 11:45", None),       # CEST, old 13:45 rule
    ("ecb", date(2022, 7, 21), "2022-07-21 12:15", None),      # CEST, new 14:15 rule
    ("uk_cpi", date(2020, 2, 19), "2020-02-19 09:30", None),   # old 09:30 rule, GMT
    ("uk_cpi", date(2020, 6, 17), "2020-06-17 06:00", None),   # new 07:00 rule, BST
    ("boe", date(2023, 8, 3), "2023-08-03 11:00", None),       # 12:00 BST
    # Sydney: AEDT (UTC+11) in the southern summer, AEST (UTC+10) in winter
    ("rba", date(2024, 2, 6), "2024-02-06 03:30", None),
    ("rba", date(2024, 6, 18), "2024-06-18 04:30", None),
    ("au_emp", date(2024, 1, 18), "2024-01-18 00:30", None),
    ("au_cpi", date(2024, 7, 31), "2024-07-31 01:30", None),
    # FOMC: 14:15 ET to 2013-01, 12:30 on the 2011-12 SEP days, 14:00 from 2013-03
    ("fomc", date(2013, 1, 30), "2013-01-30 19:15", None),
    ("fomc", date(2012, 4, 25), "2012-04-25 16:30", None),
    ("fomc", date(2013, 3, 20), "2013-03-20 18:00", None),
    # BoJ: 11:00-14:00 JST (no DST in Japan)
    ("boj", date(2024, 7, 31), "2024-07-31 02:00", "2024-07-31 05:00"),
])
def test_release_window_converts_local_rule_time_to_utc(key: str, d: date, start: str,
                                                        end: str | None) -> None:
    s, e = release_window(EV[key], d)
    assert s == U(start)
    assert e == U(end or start)


# --- archive dates -----------------------------------------------------------------------------
def test_archive_date_comes_from_the_raw_string_not_the_bad_time() -> None:
    rows = [
        # midnight placeholder: naive conversion would land on the previous evening in New York
        {"DateTime": "2015-01-09T00:00:00+03:30", "Currency": "USD",
         "Event": "Non-Farm Employment Change"},
        # 2023 summer row mislabelled +04:30 (Iran dropped DST): time ignored, date kept
        {"DateTime": "2023-07-18T09:00:00+04:30", "Currency": "GBP", "Event": "CPI y/y"},
        {"DateTime": "2023-07-19T05:00:00+04:30", "Currency": "GBP", "Event": "CPI y/y"},
        {"DateTime": "2015-01-09T00:00:00+03:30", "Currency": "CAD", "Event": "CPI y/y"},
    ]
    assert archive_dates(rows, "USD", ["Non-Farm Employment Change"], date(2010, 1, 1),
                         date(2025, 1, 1)) == {date(2015, 1, 9)}
    assert archive_dates(rows, "GBP", ["CPI y/y"], date(2010, 1, 1),
                         date(2025, 1, 1)) == {date(2023, 7, 18), date(2023, 7, 19)}
    s, _ = release_window(EV["nfp"], date(2015, 1, 9))
    assert s == U("2015-01-09 13:30")


def test_build_calendar_dedupes_aliases_and_drops_unscheduled(tmp_path) -> None:
    (tmp_path / "f.json").write_text(json.dumps({"2020": ["2020-01-29", "2020-03-03"]}))
    (tmp_path / "b.json").write_text(json.dumps(["2020-01-21", "2020-03-16"]))
    ev = {k: v for k, v in EV.items() if k in ("fomc", "boj", "us_cpi", "rba")}
    ev["fomc"] = ev["fomc"].model_copy(update={"official_file": "f.json"})
    ev["boj"] = ev["boj"].model_copy(update={"official_file": "b.json"})
    cfg = CFG.model_copy(update={"events": ev})
    rows = [{"DateTime": "2020-02-13T17:00:00+03:30", "Currency": "USD", "Event": a}
            for a in ("CPI m/m", "CPI y/y", "Core CPI m/m")]
    rows += [{"DateTime": "2020-03-19T00:00:00+03:30", "Currency": "AUD", "Event": "Cash Rate"},
             {"DateTime": "2020-03-03T07:00:00+03:30", "Currency": "AUD", "Event": "Cash Rate"}]
    cal, cov = build_calendar(cfg, tmp_path, archive_rows=rows)
    got = sorted(zip(cal["event"], cal["local_date"].astype(str), strict=True))
    assert got == [("boj", "2020-01-21"), ("fomc", "2020-01-29"), ("rba", "2020-03-03"),
                   ("us_cpi", "2020-02-13")]   # emergency FOMC/BoJ/RBA dates excluded
    assert cov["fomc"] == date(2020, 12, 31)
    assert cov["us_cpi"] == CFG.archive.end
    assert cal["start_utc"].dt.unit == "ns"


# --- blackout and cost lookups -----------------------------------------------------------------
def _cal(events: list[tuple[str, str, str, str]]) -> NewsCalendar:
    df = pd.DataFrame([(n, n, c, U(s).date(), U(s), U(e)) for n, c, s, e in events],
                      columns=["event", "name", "currency", "local_date", "start_utc", "end_utc"])
    return NewsCalendar(df, CFG.event_map, (30, 30), (5, 15), date(2030, 1, 1))


NFP = ("NFP", "USD", "2024-01-05 13:30", "2024-01-05 13:30")
ECB = ("ECB", "EUR", "2024-01-25 13:15", "2024-01-25 13:15")
BOJ = ("BOJ", "JPY", "2024-01-23 02:00", "2024-01-23 05:00")


def test_blackout_is_plus_minus_30_min_inclusive() -> None:
    cal = _cal([NFP])
    assert cal.blackout("EURUSD", U("2024-01-05 13:00"))["minutes_from_event"] == -30
    assert cal.blackout("EURUSD", U("2024-01-05 14:00"))["minutes_from_event"] == 30
    assert cal.blackout("EURUSD", U("2024-01-05 13:30"))["minutes_from_event"] == 0
    assert cal.blackout("EURUSD", U("2024-01-05 12:59:59")) is None
    assert cal.blackout("EURUSD", U("2024-01-05 14:00:01")) is None
    hit = cal.blackout("EURUSD", U("2024-01-05 13:00"))
    assert hit == {"event": "NFP", "impact": "high", "minutes_from_event": -30.0}


def test_event_map_usd_hits_all_five_others_only_their_pair() -> None:
    cal = _cal([NFP, ECB, BOJ])
    traded = set(load_instruments().traded)
    assert {i for v in CFG.event_map.values() for i in v} == traded
    nfp = U("2024-01-05 13:30")
    assert all(cal.blackout(i, nfp) for i in traded)          # gold included
    ecb = U("2024-01-25 13:15")
    assert {i for i in traded if cal.blackout(i, ecb)} == {"EURUSD"}
    boj = U("2024-01-23 03:00")
    assert {i for i in traded if cal.blackout(i, boj)} == {"USDJPY"}


def test_boj_window_blackout_runs_1030_to_1430_jst() -> None:
    cal = _cal([BOJ])
    assert cal.blackout("USDJPY", U("2024-01-23 01:30"))["minutes_from_event"] == -30  # 10:30 JST
    assert cal.blackout("USDJPY", U("2024-01-23 03:47"))["minutes_from_event"] == 0
    assert cal.blackout("USDJPY", U("2024-01-23 05:30"))["minutes_from_event"] == 30   # 14:30
    assert cal.blackout("USDJPY", U("2024-01-23 05:31")) is None


def test_in_news_instant_vs_bar_span() -> None:
    cal = _cal([NFP])   # cost window 13:25-13:45 UTC
    h = pd.Timedelta(hours=1)
    z = pd.Timedelta(0)
    assert not cal.in_news("EURUSD", U("2024-01-05 13:00"), z)     # bar-open fill before
    assert cal.in_news("EURUSD", U("2024-01-05 13:00"), h)         # anywhere in the 13:00 bar
    assert cal.in_news("EURUSD", U("2024-01-05 13:45"), z)         # inclusive end
    assert not cal.in_news("EURUSD", U("2024-01-05 14:00"), h)     # next bar is clear
    assert not cal.in_news("EURUSD", U("2024-01-05 12:25"), h)     # bar ends 13:25 (exclusive)
    assert cal.in_news("EURUSD", U("2024-01-05 12:26"), h)
    assert not cal.in_news("USDJPY", U("2024-01-25 13:00"), h)     # ECB: EUR only (here: _cal
    # has no ECB) and an unmapped instrument is never in news
    assert not cal.in_news("WTI", U("2024-01-05 13:30"), z)


# --- real data (skipped when the gitignored archive is absent) ---------------------------------
_have = (DATA / CFG.archive.path).exists()
real = pytest.mark.skipif(not _have, reason="news archive not downloaded (data/ is gitignored)")


@real
def test_real_calendar_coverage_matches_published_frequencies() -> None:
    cal, cov = build_calendar(CFG, DATA)
    assert min(cov.values()) >= date(2024, 12, 31)        # research period covered
    n = Counter(zip(cal["event"], pd.to_datetime(cal["local_date"]).dt.year, strict=True))
    for y in range(2010, 2025):
        assert n[("nfp", y)] == 12 and n[("us_cpi", y)] == 12 and n[("uk_cpi", y)] == 12
        assert n[("au_emp", y)] == 12 and n[("au_cpi", y)] == 4
        assert n[("fomc", y)] == (7 if y == 2020 else 8)
        assert n[("ecb", y)] == (12 if y < 2015 else 8)
        assert n[("boe", y)] == (12 if y < 2016 else 11 if y == 2016 else 8)
        assert n[("rba", y)] == (11 if y < 2024 else 8)
    fomc = json.loads((DATA / EV["fomc"].official_file).read_text())
    for y in range(2010, 2025):
        got = sorted(str(d) for e, d in zip(cal["event"], cal["local_date"], strict=True)
                     if e == "fomc" and d.year == y)
        assert got == sorted(fomc[str(y)])


@real
def test_real_rule_times_agree_with_the_archive_timed_rows() -> None:
    """Independent check of the time rules: archive rows that DO carry a time (not the midnight
    placeholder), read as Tehran time (+03:30 from 2023, the mislabel fix), must sit within
    5 min of the rule time. BoJ (no fixed time) is not checked."""
    rows = json.loads((DATA / CFG.archive.path).read_text("utf-8"))
    cal, _ = build_calendar(CFG, DATA, archive_rows=rows)
    start = {(e, d): s for e, d, s in zip(cal["event"], cal["local_date"], cal["start_utc"],
                                          strict=True)}
    idx = {(ev.currency, a): k for k, ev in EV.items() if k != "boj" for a in ev.aliases}
    ok = bad = 0
    for r in rows:
        k = idx.get((r["Currency"], r["Event"]))
        raw = str(r["DateTime"])
        if k is None or raw[11:19] == "00:00:00":
            continue
        d = date.fromisoformat(raw[:10])
        if (k, d) not in start:
            continue
        t = (pd.Timestamp(raw[:19]).tz_localize(TEHRAN_STD) if d.year >= 2023
             else pd.Timestamp(raw)).tz_convert("UTC")
        if abs(t - start[(k, d)]) <= pd.Timedelta(minutes=5):
            ok += 1
        else:
            bad += 1
    assert ok > 900
    assert bad / (ok + bad) < 0.01, (ok, bad)
    print(f"timed archive rows agreeing with the rules: {ok}/{ok + bad}")


def test_news_config_is_consistent() -> None:
    assert set(CFG.event_map) >= {ev.currency for ev in EV.values()}
    assert "CNY" not in CFG.event_map
    for ev in EV.values():
        assert ev.times and ev.times[0].since <= CFG.archive.start
    assert (REPO_ROOT / ".gitignore").read_text().count("/data/") == 1


def test_coverage_guard_refuses_data_outside_the_calendar() -> None:
    """Gate review 2026-12-18: the guard existed but no test caught it being disabled."""
    from tradealgo.news.calendar import check_coverage

    cal = NewsCalendar(pd.DataFrame(columns=["event", "name", "currency", "local_date",
                                             "start_utc", "end_utc"]),
                       CFG.event_map, (30, 30), (5, 15), date(2025, 4, 7), date(2010, 1, 1))
    check_coverage(cal, U("2010-01-03 22:00"), U("2025-04-07 23:00"))          # boundary ok
    with pytest.raises(ValueError, match="covers only to 2025-04-07"):
        check_coverage(cal, U("2010-01-03 22:00"), U("2025-04-08 00:00"))
    with pytest.raises(ValueError, match="calendar starts 2010-01-01"):
        check_coverage(cal, U("2009-12-31 22:00"), U("2024-01-01"))


@real
def test_runner_applies_the_coverage_guard(monkeypatch) -> None:
    from tradealgo.backtest import runner
    from tradealgo.config import load_broker, load_strategy

    orig = NewsCalendar.from_config.__func__

    def short(cls, *a, **k):
        cal = orig(cls, *a, **k)
        cal.covered_until = date(2015, 1, 1)
        return cal

    monkeypatch.setattr(NewsCalendar, "from_config", classmethod(short))
    spec = runner.RunSpec(strategy=load_strategy("trend_breakout"), instruments=("EURUSD",),
                          start="2014-06-01", end="2015-06-01")
    with pytest.raises(ValueError, match="covers only to 2015-01-01"):
        runner.load_context(load_base(), load_broker("fusion"), spec)
