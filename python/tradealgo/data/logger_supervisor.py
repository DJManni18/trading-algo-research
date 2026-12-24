"""Supervisor for the read-only spread logger (Study 2 Addendum M1).

Started at logon by the scheduled task (``scripts/register_s2_logger_task.ps1``). Every
``interval_s`` seconds it checks that the broker's MT5 terminal and exactly one spread logger
are running, and starts whichever is missing. It holds its own single-instance lock, so a
second supervisor exits at once; the logger holds another lock, so a second logger exits too.
It never places orders and stores no password: the terminal path comes from ``.env``
(``<PREFIX>_MT5_PATH``) and is never logged.
"""

from __future__ import annotations

import json
import logging
import os
import subprocess
import sys
import time
from collections.abc import Callable
from logging.handlers import RotatingFileHandler
from pathlib import Path
from typing import Any

log = logging.getLogger(__name__)
NO_WINDOW = 0x08000000                       # CREATE_NO_WINDOW
DETACHED = 0x00000008 | 0x00000200           # DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP


def processes() -> list[dict[str, Any]]:
    """Every process with its id, executable path and command line (read-only CIM query)."""
    cmd = ("Get-CimInstance Win32_Process | Select-Object ProcessId,ParentProcessId,"
           "ExecutablePath,CommandLine | ConvertTo-Json -Compress")
    out = subprocess.run(["powershell", "-NoProfile", "-Command", cmd], capture_output=True,
                         text=True, timeout=60, creationflags=NO_WINDOW, check=False).stdout
    rows = json.loads(out) if out.strip() else []
    return rows if isinstance(rows, list) else [rows]


def logger_pids(procs: list[dict[str, Any]], broker: str, study: str) -> list[int]:
    """Logger processes for this broker and study (the supervisor itself never matches). A venv
    ``python.exe`` launcher and the interpreter it starts are one logger: a match whose parent
    also matches is not counted again."""
    want = f"log-spreads --broker {broker} --study {study}"
    hit = {int(p["ProcessId"]): p.get("ParentProcessId") for p in procs
           if want in " ".join((p.get("CommandLine") or "").split())
           and "log-spreads-supervisor" not in (p.get("CommandLine") or "")
           and "python" in os.path.basename(p.get("ExecutablePath") or "").lower()}
    return [pid for pid, parent in hit.items() if parent not in hit]


def terminal_running(procs: list[dict[str, Any]], path: str) -> bool:
    want = os.path.normcase(os.path.abspath(path))
    return any(os.path.normcase(p.get("ExecutablePath") or "") == want for p in procs)


def start_logger(broker: str, study: str) -> None:
    exe = Path(sys.executable).with_name("tradealgo.exe")
    if not exe.exists():                     # pythonw.exe sits next to tradealgo.exe in Scripts
        exe = Path(sys.executable).parent / "Scripts" / "tradealgo.exe"
    subprocess.Popen([str(exe), "log-spreads", "--broker", broker, "--study", study],
                     creationflags=NO_WINDOW, cwd=Path(__file__).resolve().parents[3])


def start_terminal(path: str) -> None:
    subprocess.Popen([path], creationflags=DETACHED, close_fds=True)


def supervise(broker: str, study: str, terminal_path: str | None, *, interval_s: float = 15.0,
              restart_delay_s: float = 30.0, iterations: int | None = None,
              procs_fn: Callable[[], list[dict[str, Any]]] = processes,
              start_logger_fn: Callable[[str, str], None] = start_logger,
              start_terminal_fn: Callable[[str], None] = start_terminal,
              sleep: Callable[[float], None] = time.sleep,
              clock: Callable[[], float] = time.monotonic) -> None:
    """Main loop (``iterations`` is for tests). A logger that has just been started is given
    ``restart_delay_s`` before it is judged missing again, so a slow start is never doubled."""
    last_start = -1e18
    i = 0
    while iterations is None or i < iterations:
        try:
            procs = procs_fn()
            if terminal_path and not terminal_running(procs, terminal_path):
                log.warning("MT5 terminal not running: starting it")
                start_terminal_fn(terminal_path)
            pids = logger_pids(procs, broker, study)
            if len(pids) > 1:
                log.warning("%d loggers running (%s); the lock keeps only one writing",
                            len(pids), pids)
            if not pids and clock() - last_start >= restart_delay_s:
                log.warning("no spread logger running: starting one")
                start_logger_fn(broker, study)
                last_start = clock()
        except Exception:
            log.exception("supervisor check failed")
        i += 1
        sleep(interval_s)


def main(broker: str, study: str) -> int:
    from tradealgo.config import REPO_ROOT, load_broker
    from tradealgo.data.mt5_source import load_env_file
    from tradealgo.data.spread_logger import acquire_lock

    log_dir = REPO_ROOT / "logs"
    tag = f"{broker}_{study}"
    fh = RotatingFileHandler(log_dir / f"log_spreads_{tag}_supervisor.log", maxBytes=2_000_000,
                             backupCount=3, encoding="utf-8")
    fh.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
    logging.getLogger().addHandler(fh)
    logging.getLogger().setLevel(logging.INFO)
    lock = acquire_lock(log_dir / f"supervisor_{tag}.lock")
    if lock is None:
        log.info("another supervisor for %s is running; exiting", tag)
        return 0
    load_env_file(REPO_ROOT / ".env")
    path = os.environ.get(f"{load_broker(broker).env_prefix}_MT5_PATH")
    log.info("supervisor started (pid %d); terminal path %s", os.getpid(),
             "set" if path else "NOT SET (terminal not supervised)")
    supervise(broker, study, path)
    return 0
