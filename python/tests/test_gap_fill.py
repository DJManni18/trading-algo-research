"""Gap fill: only whole missing market hours are filled, level-adjusted and flagged."""

from __future__ import annotations

import pandas as pd
import pytest

from tradealgo.data.gap_fill import fill_missing_hours, seam_stats


def _h1(idx: pd.DatetimeIndex, level: float) -> pd.DataFrame:
    px = pd.Series(level, index=idx)
    return pd.DataFrame({"open": px, "high": px + 1e-4, "low": px - 1e-4, "close": px,
                         "n_m1": 60, "close_time": idx + pd.Timedelta(hours=1)})


def test_fills_only_missing_hours_with_offset_and_flag() -> None:
    all_h = pd.date_range("2023-03-01 10:00", periods=6, freq="h", tz="UTC")  # Wednesday
    hd = _h1(all_h.delete([2, 3]), 1.1000)
    br = _h1(all_h, 1.1002)  # broker quotes 2 points higher
    s, e = pd.Timestamp("2023-02-01", tz="UTC"), pd.Timestamp("2023-08-01", tz="UTC")
    out, off, _ = fill_missing_hours(hd, br, s, e)
    assert off == pytest.approx(0.0002)
    assert len(out) == 6 and int(out["filled"].sum()) == 2
    assert out.loc[all_h[2], "close"] == pytest.approx(1.1000)  # level-adjusted
    stats, top = seam_stats(out, s, e, 1e-5)
    assert set(stats.index) == {"hd->hd", "hd->fill", "fill->fill", "fill->hd"}
    assert stats["max_abs_pts"].max() == pytest.approx(0.0)
    assert len(top) == 2


def test_weekend_and_outside_window_hours_are_not_filled() -> None:
    sat = pd.date_range("2023-03-04 10:00", periods=2, freq="h", tz="UTC")  # Saturday
    late = pd.date_range("2023-09-06 10:00", periods=2, freq="h", tz="UTC")
    br = _h1(sat.append(late), 1.1)
    hd = _h1(pd.DatetimeIndex([pd.Timestamp("2023-03-01 10:00", tz="UTC")]), 1.1)
    out, _, _ = fill_missing_hours(hd, br, pd.Timestamp("2023-02-01", tz="UTC"),
                                pd.Timestamp("2023-08-01", tz="UTC"))
    assert int(out["filled"].sum()) == 0


def test_partial_edge_hours_are_replaced() -> None:
    all_h = pd.date_range("2023-03-01 10:00", periods=6, freq="h", tz="UTC")
    hd = _h1(all_h.delete([3]), 1.1000)
    hd.loc[all_h[2], "n_m1"] = 20   # stub before the missing hour -> replaced
    hd.loc[all_h[5], "n_m1"] = 20   # partial but not next to a missing hour -> kept
    br = _h1(all_h, 1.1000)
    s, e = pd.Timestamp("2023-02-01", tz="UTC"), pd.Timestamp("2023-08-01", tz="UTC")
    out, _, n_edges = fill_missing_hours(hd, br, s, e, replace_partial_edges_below=58)
    assert n_edges == 1
    assert bool(out.loc[all_h[2], "filled"]) and bool(out.loc[all_h[3], "filled"])
    assert not bool(out.loc[all_h[5], "filled"])
    assert len(out) == 6


def test_fill_window_is_start_inclusive_end_exclusive() -> None:
    """Pre-unblinding review: window edges were untested."""
    s, e = pd.Timestamp("2023-03-01 10:00", tz="UTC"), pd.Timestamp("2023-03-01 14:00", tz="UTC")
    all_h = pd.date_range("2023-03-01 09:00", periods=7, freq="h", tz="UTC")  # 09..15
    hd = _h1(all_h[[0, 2, 3, 6]], 1.1)          # missing 10:00 (= start), 13:00, 14:00 (= end)
    out, _, _ = fill_missing_hours(hd, _h1(all_h, 1.1), s, e)
    got = set(out.index[out["filled"]])
    assert got == {all_h[1], all_h[4]}           # start filled, end (14:00) not
