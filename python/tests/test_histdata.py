"""Tests for the HistData downloader and parser (no network)."""

from __future__ import annotations

import io
import zipfile
from datetime import date
from pathlib import Path

import pandas as pd
import pytest

from tradealgo.config import ClockSegment, HistDataCfg
from tradealgo.data.histdata import (
    HistDataClient,
    Period,
    RateLimiter,
    WithheldError,
    build_symbol_frame,
    parse_csv,
    parse_periods,
    parse_token,
    read_zip,
)

CFG = HistDataCfg(
    base_url="https://example.test",
    min_request_interval_s=4.0,
    max_retries=2,
    backoff_base_s=1.0,
    timeout_s=5.0,
    source_clock=[{"tz": "America/New_York"}],
)

CSV = b"20230102 170000;1.070100;1.070300;1.069900;1.070200;0\n" \
      b"20230102 170100;1.070200;1.070400;1.070000;1.070300;0\n"


def _zip_bytes(csv: bytes, name: str = "DAT_ASCII_EURUSD_M1_2023.csv") -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr(name, csv)
        zf.writestr("DAT_ASCII_EURUSD_M1_2023.txt", "status")
    return buf.getvalue()


def test_parse_csv_winter_est_to_utc() -> None:
    df = parse_csv(CSV, "America/New_York")
    # January: 17:00 EST == 22:00 UTC
    assert df.index[0] == pd.Timestamp("2023-01-02 22:00", tz="UTC")
    assert list(df.columns) == ["open", "high", "low", "close"]
    assert df.iloc[0]["high"] == pytest.approx(1.0703)


def test_parse_csv_summer_uses_edt() -> None:
    # HistData timestamps follow NY DST (verified empirically via NFP release spikes, Phase 2):
    # in July 12:00 EDT == 16:00 UTC (a fixed-EST reading would wrongly give 17:00).
    df = parse_csv(b"20230703 120000;1;1;1;1;0\n", "America/New_York")
    assert df.index[0] == pd.Timestamp("2023-07-03 16:00", tz="UTC")


def test_parse_csv_drops_nonexistent_dst_gap_rows() -> None:
    # 2023-03-12 02:30 does not exist in New York (spring forward); market is closed then anyway.
    df = parse_csv(b"20230312 023000;1;1;1;1;0\n20230312 170000;1;1;1;1;0\n",
                   "America/New_York")
    assert list(df.index) == [pd.Timestamp("2023-03-12 21:00", tz="UTC")]


def test_parse_periods_years_and_months() -> None:
    html = (
        '<a href="/x/1-minute-bar-quotes/wtiusd/2026/11">'
        '<a href="/x/1-minute-bar-quotes/wtiusd/2026/2">'
        '<a href="/x/1-minute-bar-quotes/wtiusd/2025">'
        '<a href="/x/1-minute-bar-quotes/eurusd/2024">'
    )
    assert parse_periods(html, "WTIUSD") == [Period(2025), Period(2026, 2), Period(2026, 11)]


def test_period_form_fields() -> None:
    assert Period(2023).form_datemonth == "2023"
    assert Period(2026, 3).form_datemonth == "202603"
    assert Period(2026, 3).url_suffix == "2026/3"
    assert Period(2026, 3).file_stem == "2026_03"


def test_parse_token() -> None:
    html = '<input type="hidden" name="tk" id="tk" value="3640519ec6a83d31" />'
    assert parse_token(html) == "3640519ec6a83d31"
    with pytest.raises(ValueError):
        parse_token("<html></html>")


def test_empty_token_is_withheld_and_not_retried(tmp_path: Path) -> None:
    page = '<input type="hidden" name="tk" id="tk" value="" />'
    client, sess = _client(tmp_path, [_Resp(200, text=page)])
    with pytest.raises(WithheldError):
        client.download("WTIUSD", Period(2024))
    assert len(sess.calls) == 1


def test_rate_limiter_enforces_interval() -> None:
    t = [100.0]
    slept: list[float] = []

    def sleep(s: float) -> None:
        slept.append(s)
        t[0] += s

    rl = RateLimiter(4.0, clock=lambda: t[0], sleep=sleep)
    rl.wait()
    t[0] += 1.0
    rl.wait()
    assert slept == [pytest.approx(3.0)]


class _Resp:
    def __init__(self, status: int, text: str = "", content: bytes = b"") -> None:
        self.status_code = status
        self.text = text
        self.content = content


class _FakeSession:
    def __init__(self, responses: list[_Resp]) -> None:
        self.responses = responses
        self.calls: list[tuple[str, str, dict]] = []

    def request(self, method: str, url: str, **kw) -> _Resp:
        self.calls.append((method, url, kw))
        return self.responses.pop(0)


def _client(tmp_path: Path, responses: list[_Resp]) -> tuple[HistDataClient, _FakeSession]:
    sess = _FakeSession(responses)
    limiter = RateLimiter(0.0, sleep=lambda s: None)
    client = HistDataClient(CFG, tmp_path, session=sess, limiter=limiter, sleep=lambda s: None)
    return client, sess


def test_download_posts_form_with_referer_and_caches(tmp_path: Path) -> None:
    page = '<input type="hidden" name="tk" id="tk" value="abc123" />'
    client, sess = _client(tmp_path, [_Resp(200, text=page), _Resp(200, content=_zip_bytes(CSV))])
    path = client.download("EURUSD", Period(2023))
    assert path.exists()
    method, url, kw = sess.calls[1]
    assert (method, url) == ("POST", "https://example.test/get.php")
    assert kw["data"]["tk"] == "abc123"
    assert kw["data"]["fxpair"] == "EURUSD"
    assert kw["headers"]["Referer"].endswith("/eurusd/2023")
    # Second call hits the cache: no new requests.
    client.download("EURUSD", Period(2023))
    assert len(sess.calls) == 2


def test_download_retries_then_succeeds(tmp_path: Path) -> None:
    page = '<input type="hidden" name="tk" id="tk" value="abc" />'
    client, sess = _client(
        tmp_path,
        [_Resp(429), _Resp(200, text=page), _Resp(200, content=_zip_bytes(CSV))],
    )
    assert client.download("EURUSD", Period(2023)).exists()
    assert len(sess.calls) == 3


def test_download_gives_up_on_persistent_non_zip(tmp_path: Path) -> None:
    page = '<input type="hidden" name="tk" id="tk" value="abc" />'
    responses = [_Resp(200, text=page), _Resp(200, content=b"<html>")] * 3  # 1 + 2 retries
    client, sess = _client(tmp_path, responses)
    with pytest.raises(RuntimeError, match="giving up"):
        client.download("EURUSD", Period(2023))
    assert len(sess.calls) == 6


def test_download_retries_page_without_token(tmp_path: Path) -> None:
    page = '<input type="hidden" name="tk" id="tk" value="abc" />'
    client, _ = _client(tmp_path, [_Resp(200, text="<html>incomplete</html>"),
                                   _Resp(200, text=page), _Resp(200, content=_zip_bytes(CSV))])
    assert client.download("EURUSD", Period(2023)).exists()


def test_download_all_continues_after_failure(tmp_path: Path) -> None:
    listing = ('<a href="/x/1-minute-bar-quotes/eurusd/2022">'
               '<a href="/x/1-minute-bar-quotes/eurusd/2023">')
    page = '<input type="hidden" name="tk" id="tk" value="abc" />'
    bad = [_Resp(200, text="<html>")] * 3            # 2022: never gets a token
    good = [_Resp(200, text=page), _Resp(200, content=_zip_bytes(CSV))]
    client, _ = _client(tmp_path, [_Resp(200, text=listing), *bad, *good])
    paths, failed = client.download_all("EURUSD", 2010)
    assert failed == [Period(2022)] and len(paths) == 1


def test_read_zip_and_build_frame_dedupes(tmp_path: Path) -> None:
    a = tmp_path / "EURUSD_2023.zip"
    b = tmp_path / "EURUSD_2024_01.zip"
    a.write_bytes(_zip_bytes(CSV))
    b.write_bytes(_zip_bytes(CSV.splitlines(keepends=True)[1]))  # overlapping exact duplicate
    assert len(read_zip(a, "America/New_York")) == 2
    df = build_symbol_frame([a, b], "America/New_York")
    assert len(df) == 2
    assert df.index.is_monotonic_increasing


def test_parse_csv_two_segment_clock() -> None:
    clock = [ClockSegment(tz="America/New_York", until=date(2019, 1, 1)),
             ClockSegment(tz="Europe/Helsinki", shift_hours=7)]
    # Winter and summer: both rules equal New York time.
    for ts, utc in (("20230102 170000", "2023-01-02 22:00"),
                    ("20230703 120000", "2023-07-03 16:00"),
                    ("20160104 170000", "2016-01-04 22:00")):
        df = parse_csv(f"{ts};1;1;1;1;0\n".encode(), clock)
        assert df.index[0] == pd.Timestamp(utc, tz="UTC")
    # 2026-10-29 (EU back on winter time, US still on DST): the ECB decision at 13:15 UTC is
    # stamped 08:15. New York parsing would give 12:15 UTC, an hour early.
    df = parse_csv(b"20261029 081500;1;1;1;1;0\n", clock)
    assert df.index[0] == pd.Timestamp("2026-10-29 13:15", tz="UTC")
    # Before 2019 the same mismatch week follows New York time: FOMC 2016-03-16 14:00 EDT.
    df = parse_csv(b"20160316 140000;1;1;1;1;0\n", clock)
    assert df.index[0] == pd.Timestamp("2016-03-16 18:00", tz="UTC")


def test_live_config_clock_switch_and_mismatch_weeks() -> None:
    """Pre-unblinding review 2026-12-18: the real config (not a hand-built clock) must parse the
    US/EU DST mismatch weeks on both sides of the 2019 switch correctly. Pins the switch date,
    the Helsinki zone and the +7 h shift."""
    from tradealgo.config import load_base

    clock = load_base().histdata.source_clock
    cases = (
        ("20190315 100000", "2019-03-15 15:00"),   # 2019 mismatch week: Helsinki rule
        ("20181102 100000", "2018-11-02 14:00"),   # 2018 mismatch week: New York (EDT)
        ("20181231 235900", "2019-01-01 04:59"),   # last stamp of the New York segment
        ("20190101 000000", "2019-01-01 05:00"),   # first stamp of the Helsinki segment
        ("20190710 120000", "2019-07-10 16:00"),   # summer, both zones on DST
    )
    for stamp, utc in cases:
        df = parse_csv(f"{stamp};1;1;1;1;0\n".encode(), clock)
        assert df.index[0] == pd.Timestamp(utc, tz="UTC"), stamp
