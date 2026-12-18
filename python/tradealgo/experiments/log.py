"""Experiment log (SQLite): every run, including failed and abandoned ones (ARCHITECTURE.md).

A row is written BEFORE the run starts and updated when it finishes, so crashed runs still
count. A *variant* is a distinct strategy configuration: the hash of the variant config only
(strategy, timeframe, params, add-ons), excluding cost model, sizing mode, sample and dates
(docs/HYPOTHESES.md § Variant budget). The DSR trial count N = distinct variants logged.
The database lives in the repo (``experiments/experiments.sqlite``) and is committed: the trial
count is evidence and must not disappear with ``data/``.
"""

from __future__ import annotations

import hashlib
import json
import logging
import sqlite3
import subprocess
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

log = logging.getLogger(__name__)

SCHEMA = """
CREATE TABLE IF NOT EXISTS runs (
    id TEXT PRIMARY KEY,
    started_utc TEXT NOT NULL,
    finished_utc TEXT,
    git_hash TEXT,
    git_dirty INTEGER,
    hypothesis TEXT NOT NULL,
    timeframe TEXT NOT NULL,
    variant_hash TEXT NOT NULL,
    variant_json TEXT NOT NULL,
    config_json TEXT NOT NULL,
    config_hash TEXT NOT NULL,
    data_start TEXT,
    data_end TEXT,
    sample TEXT NOT NULL,          -- ENGINE_CHECK | IS | OOS | WFO | HOLDOUT | RANDOM | ...
    cost_model TEXT,
    sizing_mode TEXT,
    metrics_json TEXT,
    status TEXT NOT NULL,          -- running | done | failed | abandoned
    notes TEXT
);
"""
VARIANT_BUDGET = 90  # raised from 80 on 2026-12-18 (docs/HYPOTHESES.md)


def _hash(obj: Any) -> str:
    return hashlib.sha256(json.dumps(obj, sort_keys=True, default=str).encode()).hexdigest()[:16]


def _git(root: Path) -> tuple[str | None, bool]:
    try:
        h = subprocess.run(["git", "rev-parse", "HEAD"], cwd=root, capture_output=True,
                           text=True, check=True).stdout.strip()
        dirty = subprocess.run(["git", "status", "--porcelain", "--untracked-files=no"],
                               cwd=root, capture_output=True, text=True,
                               check=True).stdout.strip() != ""
        return h, dirty
    except (OSError, subprocess.CalledProcessError):
        return None, True


class ExperimentLog:
    def __init__(self, path: Path, repo_root: Path | None = None) -> None:
        self.path = path
        self.root = repo_root or path.parent
        path.parent.mkdir(parents=True, exist_ok=True)
        with self._con() as c:
            c.executescript(SCHEMA)

    def _con(self) -> sqlite3.Connection:
        return sqlite3.connect(self.path)

    def start(self, *, hypothesis: str, timeframe: str, variant: dict[str, Any],
              config: dict[str, Any], data_start: str | None, data_end: str | None,
              sample: str, cost_model: str, sizing_mode: str, notes: str = "") -> str:
        now = datetime.now(UTC)
        run_id = f"{now:%Y%m%dT%H%M%S}-{_hash([now.isoformat(), variant])[:6]}"
        git_hash, dirty = _git(self.root)
        if dirty:
            log.warning("run %s: working tree has uncommitted changes (flagged)", run_id)
        if sample == "HOLDOUT":
            n = self.count(sample="HOLDOUT")
            if n:
                log.warning("!!! HOLDOUT RUN NUMBER %d: the holdout has been used before. "
                            "Every extra look weakens it. !!!", n + 1)
        with self._con() as c:
            c.execute("INSERT INTO runs VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)", (
                run_id, now.isoformat(), None, git_hash, int(dirty), hypothesis, timeframe,
                _hash(variant), json.dumps(variant, sort_keys=True, default=str),
                json.dumps(config, sort_keys=True, default=str), _hash(config), data_start,
                data_end, sample, cost_model, sizing_mode, None, "running", notes))
        return run_id

    def finish(self, run_id: str, metrics: dict[str, Any], status: str = "done") -> None:
        with self._con() as c:
            c.execute("UPDATE runs SET finished_utc=?, metrics_json=?, status=? WHERE id=?",
                      (datetime.now(UTC).isoformat(), json.dumps(metrics, default=str), status,
                       run_id))

    def fail(self, run_id: str, error: str) -> None:
        with self._con() as c:
            c.execute("UPDATE runs SET finished_utc=?, status='failed', notes=notes || ? "
                      "WHERE id=?", (datetime.now(UTC).isoformat(), f" | error: {error}",
                                     run_id))

    def count(self, **where: str) -> int:
        q = "SELECT COUNT(*) FROM runs" + (" WHERE " + " AND ".join(f"{k}=?" for k in where)
                                           if where else "")
        with self._con() as c:
            return int(c.execute(q, tuple(where.values())).fetchone()[0])

    def variants(self) -> list[tuple[str, dict[str, Any]]]:
        """Distinct variants logged: (hypothesis, variant) pairs (DSR trial list)."""
        with self._con() as c:
            rows = c.execute("SELECT hypothesis, variant_json FROM runs GROUP BY variant_hash "
                             "ORDER BY MIN(started_utc)").fetchall()
        return [(h, json.loads(v)) for h, v in rows]

    def variants_used(self) -> int:
        with self._con() as c:
            return int(c.execute("SELECT COUNT(DISTINCT variant_hash) FROM runs").fetchone()[0])
