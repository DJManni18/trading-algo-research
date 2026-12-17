"""Tests for read-only MT5 access and the spread logger, using a fake MetaTrader5 module."""

from __future__ import annotations

from collections import namedtuple
from datetime import UTC, datetime
from pathlib import Path

import pandas as pd
import pytest

from tradealgo.config import load_broker
from tradealgo.data import spread_logger
from tradealgo.data.mt5_source import (
    Credentials,
    MT5Reader,
    credentials_from_env,
    load_env_file,
    server_to_utc,
)

Tick = namedtuple("Tick", "time bid ask")
Account = namedtuple("Account", "login trade_allowed")


class FakeMT5:
    TIMEFRAME_M1 = 1

    def __init__(self, trade_allowed: bool = False) -> None:
        self.trade_allowed = trade_allowed
        self.calls: list[str] = []

    def initialize(self, **kw) -> bool:
        self.calls.append("initialize")
        return True

    def account_info(self) -> Account:
        return Account(1, self.trade_allowed)

    def shutdown(self) -> None:
        self.calls.append("shutdown")

    def symbol_select(self, sym: str, on: bool) -> bool:
        return True

    def symbol_info_tick(self, sym: str) -> Tick | None:
        return Tick(1_700_000_000, 1.1000, 1.1002) if sym == "EURUSD" else None

    def __getattr__(self, name: str):  # any trading call would show up here
        raise AssertionError(f"unexpected MT5 call: {name}")


def test_server_time_ny_plus_7_winter_and_summer() -> None:
    # Server 00:00 on 2023-01-10 = 17:00 NY EST = 22:00 UTC the previous day.
    winter = int(pd.Timestamp("2023-01-10 00:00").timestamp())
    # Server 00:00 on 2023-07-10 = 17:00 NY EDT = 21:00 UTC the previous day.
    summer = int(pd.Timestamp("2023-07-10 00:00").timestamp())
    utc = server_to_utc(pd.Series([winter, summer]), "ny_plus_7")
    assert list(utc) == [pd.Timestamp("2023-01-09 22:00", tz="UTC"),
                         pd.Timestamp("2023-07-09 21:00", tz="UTC")]


def test_server_time_fixed_offset() -> None:
    t = int(pd.Timestamp("2023-01-10 02:00").timestamp())
    assert server_to_utc(pd.Series([t]), 2)[0] == pd.Timestamp("2023-01-10 00:00", tz="UTC")


def test_credentials_repr_hides_password() -> None:
    c = Credentials(123, "s3cret", "Srv", "C:/t.exe")
    assert "s3cret" not in repr(c)


def test_credentials_from_env(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    env = tmp_path / ".env"
    env.write_text("X_MT5_LOGIN=42\nX_MT5_PASSWORD=pw  # investor\nX_MT5_SERVER=S\n"
                   "X_MT5_PATH=C:/a.exe\n")
    for k in ("LOGIN", "PASSWORD", "SERVER", "PATH"):
        monkeypatch.delenv(f"X_MT5_{k}", raising=False)
    load_env_file(env)
    c = credentials_from_env("X")
    assert (c.login, c.password, c.server) == (42, "pw", "S")
    monkeypatch.delenv("X_MT5_SERVER")
    with pytest.raises(KeyError, match="X_MT5_SERVER"):
        credentials_from_env("X")


def test_connect_refuses_trading_enabled_account() -> None:
    fake = FakeMT5(trade_allowed=True)
    reader = MT5Reader(load_broker("fusion"), mt5=fake)
    with pytest.raises(PermissionError, match="INVESTOR"):
        reader.connect(Credentials(1, "p", "s", "x"))
    assert fake.calls[-1] == "shutdown"


def test_spread_logger_writes_rows(tmp_path: Path) -> None:
    reader = MT5Reader(load_broker("fusion"), mt5=FakeMT5())
    now = datetime(2026, 12, 7, 8, 30, tzinfo=UTC)
    spread_logger.run(reader, ["EURUSD", "MISSING"], tmp_path, interval_s=5,
                      max_iterations=2, clock=lambda: now, sleep=lambda s: None)
    df = pd.read_csv(tmp_path / "2026-12-07.csv")
    assert len(df) == 2 and set(df.symbol) == {"EURUSD"}
    assert df.spread.iloc[0] == pytest.approx(0.0002)


def test_spread_logger_reconnects_after_repeated_failures(tmp_path: Path) -> None:
    reader = MT5Reader(load_broker("fusion"), mt5=FakeMT5())
    now = datetime(2026, 12, 7, 8, 30, tzinfo=UTC)
    calls: list[int] = []
    spread_logger.run(reader, ["MISSING"], tmp_path, interval_s=5, max_iterations=7,
                      clock=lambda: now, sleep=lambda s: None,
                      reconnect=lambda: calls.append(1), reconnect_after=3)
    assert len(calls) == 2  # after polls 3 and 6


def test_watchdog_fires_when_loop_stalls() -> None:
    import time

    fired: list[bool] = []
    dog = spread_logger.Watchdog(0.2, on_stall=lambda: fired.append(True)).start()
    time.sleep(0.5)
    dog.stop()
    assert fired == [True]


def test_watchdog_quiet_while_kicked() -> None:
    import time

    fired: list[bool] = []
    dog = spread_logger.Watchdog(0.4, on_stall=lambda: fired.append(True)).start()
    for _ in range(8):
        time.sleep(0.1)
        dog.kick()
    dog.stop()
    assert fired == []
