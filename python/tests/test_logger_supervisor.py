"""Study 2 M1: spread-logger supervisor, single-instance lock, heartbeat and status."""

from __future__ import annotations

import json
from datetime import UTC, datetime

import pandas as pd

from tradealgo.data import logger_supervisor as ls
from tradealgo.data import spread_status
from tradealgo.data.spread_logger import acquire_lock, write_heartbeat

PY = r"C:\x\.venv\Scripts\python.exe"
TERM = r"C:\Program Files\Fusion\terminal64.exe"


def proc(pid, exe, cmd):
    return {"ProcessId": pid, "ExecutablePath": exe, "CommandLine": cmd}


def logger(pid=1):
    return proc(pid, PY, f'"{PY}" "C:\\x\\tradealgo.exe"  log-spreads --broker fusion --study s2')


def test_venv_launcher_and_its_interpreter_count_as_one_logger() -> None:
    child = {**logger(2), "ExecutablePath": r"C:\py\python3.11.exe", "ParentProcessId": 1}
    assert ls.logger_pids([logger(1), child], "fusion", "s2") == [1]
    assert ls.logger_pids([logger(1), {**logger(3), "ParentProcessId": 99}], "fusion",
                          "s2") == [1, 3]


def test_logger_pids_matches_the_python_logger_only() -> None:
    procs = [logger(1), proc(2, r"C:\x\tradealgo.exe", "tradealgo.exe log-spreads --broker "
                             "fusion --study s2"),
             proc(3, PY, "pythonw -m x log-spreads-supervisor --broker fusion --study s2"),
             proc(4, PY, "tradealgo log-spreads --broker fusion"),
             proc(5, PY, "tradealgo log-spreads --broker pepperstone --study s2")]
    assert ls.logger_pids(procs, "fusion", "s2") == [1]


def _run(procs_seq, iterations, terminal=TERM, delay=30.0):
    started, terms, t = [], [], [0.0]
    seq = iter(procs_seq)

    def sleep(s):
        t[0] += s
    ls.supervise("fusion", "s2", terminal, interval_s=15.0, restart_delay_s=delay,
                 iterations=iterations, procs_fn=lambda: next(seq),
                 start_logger_fn=lambda b, s: started.append(t[0]),
                 start_terminal_fn=lambda p: terms.append(t[0]), sleep=sleep,
                 clock=lambda: t[0])
    return started, terms


def test_supervisor_starts_a_missing_logger_and_terminal_once_not_twice() -> None:
    term = proc(9, TERM, TERM)
    started, terms = _run([[term], [term], [term, logger()], [term]], 4)
    assert started == [0.0, 45.0]            # not again at 15 s (start delay), again at 45 s
    assert terms == []
    started, terms = _run([[logger()], [logger(), proc(9, TERM, TERM)]], 2)
    assert started == [] and terms == [0.0]


def test_supervisor_never_starts_a_second_logger_while_one_runs() -> None:
    started, _ = _run([[logger(1), proc(9, TERM, TERM)]] * 5, 5)
    assert started == []


def test_supervisor_survives_a_failed_process_query() -> None:
    def boom():
        raise RuntimeError("cim")
    calls = []
    ls.supervise("fusion", "s2", None, iterations=2, procs_fn=boom,
                 start_logger_fn=lambda b, s: calls.append(1), sleep=lambda s: None)
    assert calls == []


def test_single_instance_lock(tmp_path) -> None:
    a = acquire_lock(tmp_path / "x.lock")
    assert a is not None
    assert acquire_lock(tmp_path / "x.lock") is None
    a.close()
    b = acquire_lock(tmp_path / "x.lock")
    assert b is not None
    b.close()


def test_heartbeat_file_is_replaced_atomically(tmp_path) -> None:
    f = tmp_path / "hb.json"
    write_heartbeat(f, datetime(2027, 1, 4, 3, 0, tzinfo=UTC), 10, "2027-01-04T03:00:00+00:00")
    write_heartbeat(f, datetime(2027, 1, 4, 3, 0, 5, tzinfo=UTC), 20, "2027-01-04T03:00:05+00:00")
    hb = json.loads(f.read_text("utf-8"))
    assert hb["rows_total"] == 20 and hb["ts_utc"] == "2027-01-04T03:00:05+00:00"
    assert not (tmp_path / "hb.json.tmp").exists()


def test_status_gaps_symbols_and_since(tmp_path) -> None:
    rows = []
    for t in ["2027-01-03T23:59:00", "2027-01-04T00:00:00", "2027-01-04T00:00:05",
              "2027-01-04T00:02:05", "2027-01-04T00:02:10"]:
        rows.append({"ts_utc": t + "+00:00", "symbol": "A", "bid": 1, "ask": 1, "spread": 0,
                     "tick_time_server": 0})
    pd.DataFrame(rows[:1]).to_csv(tmp_path / "2027-01-03.csv", index=False)
    pd.DataFrame(rows[1:]).to_csv(tmp_path / "2027-01-04.csv", index=False)
    s = spread_status.status(tmp_path, tmp_path / "none.json", "2027-01-04", ["A", "B"],
                             now=datetime(2027, 1, 4, 0, 2, 40, tzinfo=UTC))
    assert s["rows_per_symbol"] == {"A": 4, "B": 0} and s["files"] == 1
    assert list(s["gaps"]["seconds"]) == [120.0]          # the 30 s to "now" is not a gap
    assert s["last_entry_utc"] == "2027-01-04T00:02:10+00:00" and s["heartbeat"] is None
