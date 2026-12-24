"""Addendum O5: valid opening hours in the January spread window (synthetic logs only)."""

from __future__ import annotations

from datetime import UTC, date, datetime

import pandas as pd

from tradealgo.data.spread_window import count
from tradealgo.s2.spreads import window_days
from tradealgo.s2.timing import session_open_utc

DAYS = window_days(date(2027, 1, 4), date(2027, 1, 29))
SYM = {"US500": "US500.r", "HK50": "HK50.r"}
OPEN = {"US500": [18], "HK50": [20, 21]}
AFTER = datetime(2027, 2, 1, tzinfo=UTC)


def write_logs(tmp, share=None, skip_days=(), skip_files=()):
    """5 s rows for every opening hour of every window day; ``share`` {(market, day): f}."""
    share = share or {}
    rows = []
    for m, sym in SYM.items():
        for d, o in zip(DAYS, session_open_utc(pd.Series(DAYS), OPEN[m]), strict=True):
            if d in skip_days:
                continue
            n = int(720 * share.get((m, d), 1.0))
            for k in range(n):
                rows.append((o + pd.Timedelta(seconds=5 * k), sym))
    df = pd.DataFrame(rows, columns=["ts", "symbol"])
    df["ts_utc"] = df["ts"].dt.strftime("%Y-%m-%dT%H:%M:%S+00:00")
    df["bid"] = df["ask"] = 1.0
    for day, g in df.groupby(df["ts"].dt.date):
        if day not in skip_files:
            g[["ts_utc", "symbol", "bid", "ask"]].to_csv(tmp / f"{day}.csv", index=False)
    for d in DAYS:                       # a weekday file exists unless the day is lost
        if d not in skip_files and not (tmp / f"{d}.csv").exists():
            pd.DataFrame(columns=["ts_utc", "symbol", "bid", "ask"]).to_csv(tmp / f"{d}.csv",
                                                                            index=False)


def test_full_window_is_all_valid_and_uses_the_sunday_files(tmp_path) -> None:
    write_logs(tmp_path)
    assert (tmp_path / "2027-01-03.csv").exists()          # Monday's US500 hour: Sunday file
    r = count(tmp_path, SYM, OPEN, 5.0, AFTER, DAYS)
    assert all(p["valid"] == 20 for p in r["markets"].values())
    assert r["extension_weekdays"] == 0 and r["lost_weekdays"] == []


def test_80_percent_threshold(tmp_path) -> None:
    write_logs(tmp_path, share={("US500", DAYS[3]): 0.80, ("US500", DAYS[4]): 0.79})
    p = count(tmp_path, SYM, OPEN, 5.0, AFTER, DAYS)["markets"]["US500"]
    assert p["valid"] == 19 and p["invalid_days"] == [str(DAYS[4])]


def test_missing_sunday_file_invalidates_mondays_evening_open_hours(tmp_path) -> None:
    write_logs(tmp_path, skip_files=(date(2027, 1, 10),))   # Sunday: Monday 11th US500 hour
    r = count(tmp_path, SYM, OPEN, 5.0, AFTER, DAYS)
    assert r["markets"]["US500"]["invalid_days"] == ["2027-01-11"]
    assert r["markets"]["HK50"]["valid"] == 20             # HK50 opens after 00:00 UTC
    assert r["lost_weekdays"] == [] and r["extension_weekdays"] == 0


def test_shortfall_extends_the_window_by_the_missing_weekdays(tmp_path) -> None:
    bad = {("HK50", d): 0.5 for d in DAYS[:5]}             # 5 invalid: 15 valid, needs 3 more
    write_logs(tmp_path, share=bad)
    r = count(tmp_path, SYM, OPEN, 5.0, AFTER, DAYS)
    assert r["markets"]["HK50"]["valid"] == 15
    assert r["extension_weekdays"] == 3 and r["extended_last_weekday"] == "2027-02-03"


def test_a_lost_weekday_extends_by_one_even_when_hours_suffice(tmp_path) -> None:
    write_logs(tmp_path, skip_files=(date(2027, 1, 20),))
    r = count(tmp_path, SYM, OPEN, 5.0, AFTER, DAYS)
    assert r["lost_weekdays"] == ["2027-01-20"]
    assert r["extension_weekdays"] == 1 and r["extended_last_weekday"] == "2027-02-01"


def test_running_count_skips_hours_not_yet_over(tmp_path) -> None:
    write_logs(tmp_path)
    r = count(tmp_path, SYM, OPEN, 5.0, datetime(2027, 1, 6, 12, tzinfo=UTC), DAYS)
    assert r["markets"]["US500"]["evaluated"] == 3          # 4th, 5th, 6th opened
    assert r["lost_weekdays"] == []
