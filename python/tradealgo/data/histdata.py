"""HistData.com M1 downloader and parser.

How the site works (verified 2026-12-05): each symbol has a listing page with one link per
available period (full years for past years, months for the current year). Each period page holds
a form with a one-time token ``tk``. Posting that form to ``/get.php``, with the period page as the
Referer, exactly as a browser does, returns a zip with one CSV.

CSV format (semicolon separated, no header), one row per M1 bar, timestamp = bar OPEN time:
    ``20230102 170000;1.070100;1.070300;1.069900;1.070200;0``
HistData's FAQ says timestamps are EST *without* daylight saving. **That is wrong for this data**:
the Phase 2 release-time check (NFP spikes) shows timestamps follow New York local time WITH DST
(EST/EDT). Fixed UTC-5 put every summer bar 60 min late. The source timezone therefore comes from
config (``America/New_York``), and the check stays in the validation report as a regression guard.

Politeness: one request at a time, a minimum interval between requests, retries with exponential
backoff, and an on-disk cache so a period is never downloaded twice.
"""

from __future__ import annotations

import io
import logging
import re
import time
import zipfile
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass
from pathlib import Path

import pandas as pd
import requests

from tradealgo.config import ClockSegment, HistDataCfg

log = logging.getLogger(__name__)

_LISTING_PATH = "/download-free-forex-historical-data/?/ascii/1-minute-bar-quotes/{sym}"
_TOKEN_RE = re.compile(r'name="tk"\s+id="tk"\s+value="([0-9a-fA-F]+)"')


@dataclass(frozen=True, order=True)
class Period:
    """One downloadable HistData file: a full year, or a single month of the current year."""

    year: int
    month: int | None = None

    @property
    def url_suffix(self) -> str:
        return f"{self.year}" if self.month is None else f"{self.year}/{self.month}"

    @property
    def file_stem(self) -> str:
        return f"{self.year}" if self.month is None else f"{self.year}_{self.month:02d}"

    @property
    def form_date(self) -> str:
        return str(self.year)

    @property
    def form_datemonth(self) -> str:
        return f"{self.year}" if self.month is None else f"{self.year}{self.month:02d}"


def parse_periods(listing_html: str, symbol: str) -> list[Period]:
    """Extract the available periods from a symbol's listing page."""
    pat = re.compile(
        rf"1-minute-bar-quotes/{re.escape(symbol.lower())}/(\d{{4}})(?:/(\d{{1,2}}))?\"",
        re.IGNORECASE,
    )
    found = {
        Period(int(y), int(m) if m else None) for y, m in pat.findall(listing_html)
    }
    return sorted(found, key=lambda p: (p.year, p.month or 0))


class WithheldError(RuntimeError):
    """The period page has an EMPTY token: HistData is not offering this file for free download
    (observed for WTIUSD from 2024 on). Not retried."""


def parse_token(period_html: str) -> str:
    """Extract the one-time download token from a period page."""
    if 'name="tk" id="tk" value=""' in period_html:
        raise WithheldError("HistData page has an empty download token (file withheld)")
    m = _TOKEN_RE.search(period_html)
    if not m:
        raise ValueError("download token not found on HistData period page")
    return m.group(1)


class RateLimiter:
    """Enforce a minimum interval between calls (single-threaded)."""

    def __init__(
        self,
        min_interval_s: float,
        clock: Callable[[], float] = time.monotonic,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self._min = min_interval_s
        self._clock = clock
        self._sleep = sleep
        self._last: float | None = None

    def wait(self) -> None:
        now = self._clock()
        if self._last is not None:
            remaining = self._min - (now - self._last)
            if remaining > 0:
                self._sleep(remaining)
        self._last = self._clock()


class HistDataClient:
    """Polite, cached downloader for HistData M1 zips."""

    def __init__(
        self,
        cfg: HistDataCfg,
        raw_dir: Path,
        session: requests.Session | None = None,
        limiter: RateLimiter | None = None,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self.cfg = cfg
        self.raw_dir = raw_dir
        self.session = session or requests.Session()
        self.limiter = limiter or RateLimiter(cfg.min_request_interval_s)
        self._sleep = sleep

    # -- HTTP helpers ---------------------------------------------------------------------------
    def _request(self, method: str, url: str, **kw) -> requests.Response:
        last_exc: Exception | None = None
        for attempt in range(self.cfg.max_retries + 1):
            self.limiter.wait()
            try:
                resp = self.session.request(method, url, timeout=self.cfg.timeout_s, **kw)
                if resp.status_code == 200:
                    return resp
                last_exc = RuntimeError(f"HTTP {resp.status_code} for {url}")
            except requests.RequestException as exc:
                last_exc = exc
            delay = self.cfg.backoff_base_s * 2**attempt
            log.warning("request failed (%s); retry %d in %.0fs", last_exc, attempt + 1, delay)
            self._sleep(delay)
        raise RuntimeError(f"giving up on {url}") from last_exc

    def listing_url(self, symbol: str) -> str:
        return self.cfg.base_url + _LISTING_PATH.format(sym=symbol.lower())

    def available_periods(self, symbol: str) -> list[Period]:
        html = self._request("GET", self.listing_url(symbol)).text
        periods = parse_periods(html, symbol)
        if not periods:
            raise RuntimeError(f"no periods found for {symbol} on HistData")
        return periods

    def zip_path(self, symbol: str, period: Period) -> Path:
        return self.raw_dir / symbol / f"{symbol}_{period.file_stem}.zip"

    def download(self, symbol: str, period: Period) -> Path:
        """Download one period's zip unless it is already cached. Returns the zip path."""
        dest = self.zip_path(symbol, period)
        if dest.exists() and zipfile.is_zipfile(dest):
            return dest
        page_url = f"{self.listing_url(symbol)}/{period.url_suffix}"
        # Content-level failures (page without token, non-zip response) are retried too: the
        # site occasionally serves an incomplete page under load.
        content: bytes | None = None
        last_err: Exception | None = None
        for attempt in range(self.cfg.max_retries + 1):
            try:
                token = parse_token(self._request("GET", page_url).text)
                form = {
                    "tk": token,
                    "date": period.form_date,
                    "datemonth": period.form_datemonth,
                    "platform": "ASCII",
                    "timeframe": "M1",
                    "fxpair": symbol.upper(),
                }
                resp = self._request(
                    "POST", self.cfg.base_url + "/get.php", data=form,
                    headers={"Referer": page_url},
                )
                if not resp.content.startswith(b"PK"):
                    raise ValueError(f"{symbol} {period.file_stem}: response is not a zip file")
                content = resp.content
                break
            except ValueError as exc:
                last_err = exc
                delay = self.cfg.backoff_base_s * 2**attempt
                log.warning("%s; retry %d in %.0fs", exc, attempt + 1, delay)
                self._sleep(delay)
        if content is None:
            raise RuntimeError(f"{symbol} {period.file_stem}: giving up") from last_err
        dest.parent.mkdir(parents=True, exist_ok=True)
        tmp = dest.with_suffix(".part")
        tmp.write_bytes(content)
        tmp.replace(dest)
        log.info("downloaded %s (%d KB)", dest.name, len(content) // 1024)
        return dest

    def download_all(self, symbol: str, start_year: int) -> tuple[list[Path], list[Period]]:
        """Download every available period from ``start_year`` on.

        Returns (zip paths, failed periods). A failed period does not stop the others; the
        caller must not build a symbol with failures (that would silently create a data gap).
        """
        periods = [p for p in self.available_periods(symbol) if p.year >= start_year]
        paths: list[Path] = []
        failed: list[Period] = []
        for p in periods:
            try:
                paths.append(self.download(symbol, p))
            except RuntimeError:
                log.exception("failed %s %s", symbol, p.file_stem)
                failed.append(p)
        return paths, failed


# -- parsing ----------------------------------------------------------------------------------
_COLS = ["ts", "open", "high", "low", "close", "volume"]


Clock = str | Sequence[ClockSegment]


def _segments(clock: Clock) -> list[ClockSegment]:
    return [ClockSegment(tz=clock)] if isinstance(clock, str) else list(clock)


def read_zip(path: Path, clock: Clock) -> pd.DataFrame:
    """Parse one HistData M1 zip into a UTC-indexed OHLC frame (index = bar open time)."""
    with zipfile.ZipFile(path) as zf:
        csv_names = [n for n in zf.namelist() if n.lower().endswith(".csv")]
        if len(csv_names) != 1:
            raise ValueError(f"{path.name}: expected exactly one CSV, found {csv_names}")
        raw = zf.read(csv_names[0])
    return parse_csv(raw, clock)


def parse_csv(raw: bytes, clock: Clock) -> pd.DataFrame:
    """Parse HistData M1 CSV bytes into a UTC-indexed frame.

    ``clock`` is a time-zone name (stamps are wall-clock time there) or a list of
    ``ClockSegment``s. HistData changed convention between Nov 2018 and Mar 2019: New York time
    before, an EU-DST server clock minus 7 h after (``Europe/Helsinki`` + 7 h). The two agree
    except in the ~3 weeks a year when US and EU DST disagree (see docs/DATA_FINDINGS.md §1).
    DST changes happen on Sundays while the FX market is closed, so valid data never contains
    ambiguous or non-existent local times. Any such rows are dropped and counted.
    """
    df = pd.read_csv(
        io.BytesIO(raw),
        sep=";",
        header=None,
        names=_COLS,
        dtype={"ts": str},
    )
    stamp = pd.DatetimeIndex(pd.to_datetime(df["ts"], format="%Y%m%d %H%M%S"))
    utc = pd.Series(pd.NaT, index=range(len(stamp)), dtype="datetime64[ns, UTC]")
    lo = pd.Timestamp.min
    for seg in _segments(clock):
        hi = pd.Timestamp(seg.until) if seg.until else pd.Timestamp.max
        sel = (stamp >= lo) & (stamp < hi)
        if sel.any():
            local = stamp[sel] + pd.Timedelta(hours=seg.shift_hours)
            aware = local.tz_localize(seg.tz, ambiguous="NaT", nonexistent="NaT")
            utc[sel] = aware.tz_convert("UTC")
        lo = hi
    bad = utc.isna().to_numpy()
    if bad.any():
        log.warning("dropping %d rows at ambiguous/non-existent local times", int(bad.sum()))
    out = df.loc[~bad, ["open", "high", "low", "close"]].astype("float64")
    out.index = pd.DatetimeIndex(utc[~bad], name="ts_utc")
    return out


def build_symbol_frame(zips: Iterable[Path], clock: Clock) -> pd.DataFrame:
    """Concatenate period zips into one sorted frame. Exact duplicate rows are dropped; the
    validation step reports any conflicting duplicates (same timestamp, different prices)."""
    frames = [read_zip(p, clock) for p in sorted(zips)]
    df = pd.concat(frames).sort_index(kind="stable")
    df = df.reset_index().drop_duplicates().set_index("ts_utc")
    return df
