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


def test_hkd_and_jpy_and_eur_conversions() -> None:
    import pandas as pd

    from tradealgo.s2.fx import PointInTimeFX
    t = pd.DatetimeIndex([pd.Timestamp("2020-01-02 22:00", tz="UTC")])
    fx = PointInTimeFX({"AUDUSD": pd.Series([0.5], t), "USDHKD": pd.Series([7.8], t),
                        "USDJPY": pd.Series([100.0], t), "EURAUD": pd.Series([1.6], t)})
    at = t[0]
    assert fx.aud_per("HKD", at) == pytest.approx(1 / (0.5 * 7.8))
    assert fx.aud_per("JPY", at) == pytest.approx(1 / (0.5 * 100.0))
    assert fx.aud_per("EUR", at) == pytest.approx(1.6)
    assert fx.aud_per("USD", at) == pytest.approx(2.0)


def test_point_in_time_audit_boundaries() -> None:
    import pandas as pd

    from tradealgo.s2.fx import PointInTimeFX
    from tradealgo.s2.timing import LookaheadError, check_point_in_time
    t = pd.Timestamp("2020-01-02 22:00", tz="UTC")
    check_point_in_time({"x": t}, t)                                 # at t: allowed
    with pytest.raises(LookaheadError):
        check_point_in_time({"x": t + pd.Timedelta(microseconds=1)}, t)
    with pytest.raises(LookaheadError):
        check_point_in_time({"x": t + pd.Timedelta(minutes=30)}, t)
    i = pd.DatetimeIndex([t - pd.Timedelta(days=1), t])
    fx = PointInTimeFX({"AUDUSD": pd.Series([0.5, 0.6], i)})
    fx.rate("AUDUSD", t)
    fx.rate("AUDUSD", t - pd.Timedelta(hours=1))                     # earlier use afterwards
    assert fx.last_used == t                                         # keeps the LATEST used
