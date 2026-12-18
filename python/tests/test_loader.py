"""Holdout guard: research loads stop at holdout_start; holdout loads stop at holdout_end."""

from __future__ import annotations

from datetime import date

import pandas as pd
import pytest

from tradealgo.config import History
from tradealgo.data.loader import HoldoutError, guard

H = History(start=date(2010, 1, 1), holdout_start=date(2025, 1, 1),
            holdout_end=date(2026, 11, 30))


def _bars(start: str, end: str, freq: str = "h") -> pd.DataFrame:
    idx = pd.date_range(start, end, freq=freq, tz="UTC", name="ts_utc")
    step = pd.Timedelta(hours=24 if freq == "D" else 1)
    return pd.DataFrame({"close": 1.0, "close_time": idx + step}, index=idx)


def test_research_load_stops_before_holdout() -> None:
    out = guard(_bars("2024-12-31 20:00", "2025-01-01 03:00"), H)
    assert out["close_time"].max() == pd.Timestamp("2025-01-01", tz="UTC")
    assert out.index.max() == pd.Timestamp("2024-12-31 23:00", tz="UTC")


def test_bar_straddling_holdout_start_is_excluded() -> None:
    # A D1 bar opening 2024-12-31 22:00 UTC closes inside the holdout: excluded.
    bars = pd.DataFrame({"close": [1.0], "close_time": [pd.Timestamp("2025-01-01 22:00",
                                                                     tz="UTC")]},
                        index=pd.DatetimeIndex([pd.Timestamp("2024-12-31 22:00", tz="UTC")]))
    assert guard(bars, H).empty


def test_requesting_holdout_without_flag_raises() -> None:
    with pytest.raises(HoldoutError):
        guard(_bars("2024-12-30", "2025-01-03"), H, until=pd.Timestamp("2025-06-01", tz="UTC"))


def test_holdout_load_never_returns_demo_forward_data() -> None:
    out = guard(_bars("2026-11-30 20:00", "2026-12-01 05:00"), H, holdout=True)
    assert out["close_time"].max() == pd.Timestamp("2026-12-01", tz="UTC")


def test_unlocked_holdout_raises() -> None:
    with pytest.raises(HoldoutError):
        guard(_bars("2024-01-01", "2024-01-02"), History(start=date(2010, 1, 1)))


def test_holdout_refused_while_blockers_remain() -> None:
    h = History(start=date(2010, 1, 1), holdout_start=date(2025, 1, 1),
                holdout_end=date(2026, 11, 30), holdout_open_blockers=["tail data missing"])
    bars = _bars("2024-12-31", "2025-01-02")
    assert not guard(bars, h).empty  # research loads still work
    with pytest.raises(HoldoutError, match="tail data missing"):
        guard(bars, h, holdout=True)


def test_until_keeps_the_bar_closing_at_until_and_drops_the_straddler() -> None:
    """Pre-unblinding review: walk-forward window ends will rely on `until` (close-time rule)."""
    bars = _bars("2020-06-01 00:00", "2020-06-01 05:00")
    out = guard(bars, H, until=pd.Timestamp("2020-06-01 03:00", tz="UTC"))
    assert out["close_time"].max() == pd.Timestamp("2020-06-01 03:00", tz="UTC")
    assert out.index.max() == pd.Timestamp("2020-06-01 02:00", tz="UTC")
    d1 = pd.DataFrame({"close": [1.0, 1.0], "close_time": [
        pd.Timestamp("2020-06-01 21:00", tz="UTC"), pd.Timestamp("2020-06-02 21:00", tz="UTC")]},
        index=pd.DatetimeIndex([pd.Timestamp("2020-05-31 21:00", tz="UTC"),
                                pd.Timestamp("2020-06-01 21:00", tz="UTC")]))
    out = guard(d1, H, until=pd.Timestamp("2020-06-02 12:00", tz="UTC"))
    assert len(out) == 1                         # opened before `until` but closes after it


def test_load_bars_never_reads_holdout_rows(tmp_path, monkeypatch) -> None:
    """Pre-unblinding review (design): holdout rows are filtered at read time, so they never
    enter the process, not only filtered afterwards."""
    from tradealgo.data import loader

    d = tmp_path / "parquet" / "research" / "H1"
    d.mkdir(parents=True)
    _bars("2024-12-31 20:00", "2025-01-02 00:00").to_parquet(d / "EURUSD.parquet")
    seen = {}
    real = pd.read_parquet

    def spy(path, **kw):
        out = real(path, **kw)
        seen["max"] = out["close_time"].max()
        return out

    monkeypatch.setattr(loader.pd, "read_parquet", spy)
    out = loader.load_bars("EURUSD", "H1", tmp_path, H)
    assert seen["max"] <= pd.Timestamp("2025-01-01", tz="UTC")
    assert out["close_time"].max() == pd.Timestamp("2025-01-01", tz="UTC")
