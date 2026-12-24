"""C5: AUD conversion must never use a rate from after the decision time."""

import pandas as pd
import pytest

from tradealgo.s2.fx import PointInTimeFX
from tradealgo.s2.timing import LookaheadError, check_point_in_time


def _fx() -> PointInTimeFX:
    t = pd.DatetimeIndex(["2015-06-01 21:00", "2015-06-02 21:00"], tz="UTC")
    return PointInTimeFX({"AUDUSD": pd.Series([0.80, 0.50], t),
                          "USDJPY": pd.Series([100.0, 200.0], t),
                          "EURAUD": pd.Series([1.5, 9.9], t),
                          "USDHKD": pd.Series([7.8, 7.7], t)})


def test_rate_before_next_close_uses_previous_close() -> None:
    fx = _fx()
    t = pd.Timestamp("2015-06-02 20:59", tz="UTC")        # one minute before the 2nd close
    assert fx.aud_per("USD", t) == pytest.approx(1 / 0.80)
    assert fx.aud_per("JPY", t) == pytest.approx(1 / 80.0)
    assert fx.aud_per("EUR", t) == pytest.approx(1.5)
    check_point_in_time({"fx": fx.last_used}, t)          # passes: nothing later was used


def test_rate_at_exact_close_is_known() -> None:
    fx = _fx()
    assert fx.aud_per("USD", pd.Timestamp("2015-06-02 21:00", tz="UTC")) == pytest.approx(2.0)


def test_no_rate_before_first_close_raises() -> None:
    with pytest.raises(LookaheadError):
        _fx().aud_per("USD", pd.Timestamp("2015-06-01 20:00", tz="UTC"))


def test_planted_later_rate_is_caught_by_point_in_time_check() -> None:
    fx = _fx()
    t = pd.Timestamp("2015-06-01 22:00", tz="UTC")
    fx.aud_per("USD", t)
    fx.last_used = pd.Timestamp("2015-06-02 21:00", tz="UTC")   # plant: a later rate was used
    with pytest.raises(LookaheadError):
        check_point_in_time({"fx": fx.last_used}, t)
