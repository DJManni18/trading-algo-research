# Phase 1.4 — Architecture and project structure (proposal)

## Core idea

```
            ┌──────────────┐  intents (enter/modify/close, with SL)  ┌─────────────────────┐
 closed  →  │  Strategy    │ ──────────────────────────────────────▶ │ Broker (interface)  │
 bars only  │ (pure logic) │ ◀── positions, equity, specs, spread ── │  ├ SimBroker (Ph 3) │
            └──────────────┘                                         │  ├ MT5 demo  (Ph 6) │
                   ▲                                                 │  └ MT5 live  (Ph 6+)│
            MarketView: exposes only data with close time ≤ now      └─────────────────────┘
```

- **Strategy** is deterministic and has no I/O. It gets a `MarketView` and returns order intents.
- **MarketView** is the anti-lookahead gate. It exposes only bars whose *close* time is ≤ the
  current time, and that includes higher-timeframe (D1) bars. A D1 bar is invisible until it has
  closed.
- **Broker** is a Protocol. `SimBroker` fills at the next bar's open + spread + slippage, assumes the
  worst case when SL and TP fall in the same bar, and fills gapped stops at the gap price. The MT5
  implementations come in Phase 6, and nothing in the strategy changes.
- **Risk** (sizing and limits) sits between the strategy and the broker, and is shared across all
  modes.

## Key conventions

- **Time:** UTC everywhere. Bars are indexed by *open* time and also carry their *close* time.
  The broker's server time (GMT+2/+3 shifting with US DST) is converted at ingestion, and the
  conversion is tested on DST-transition weeks.
- **D1 bar boundary:** 17:00 New York (the FX convention), giving 5 D1 bars per week with no
  Sunday stub. This is in config, not hard-coded.
- **Money:** every amount carries its currency until it is converted to AUD at the rate valid at
  that timestamp (e.g. USDJPY P&L: JPY → USD → AUD via USDJPY and AUDUSD).
- **Config:** YAML, validated by pydantic at load time. Unknown keys are an error, so typos fail
  loudly.
- **Holdout guard:** the data loader refuses timestamps ≥ `holdout_start` unless it is called with
  an explicit `--holdout` flag. Every holdout run is logged, and a second one prints a loud warning.

## Lookahead tests (methodology worth knowing)

1. **Future-perturbation test:** compute signals on data up to bar *t*. Then randomly scramble
   every bar after *t* and recompute. The signals up to *t* must be identical. Any difference
   proves lookahead, and the test catches bugs no code review would.
2. **Timestamp-shift test:** feed D1 data with close times shifted one bar earlier. The signals must
   change; if they don't, the HTF alignment isn't doing what we think.

## Experiment log (SQLite)

`runs(id, started_utc, git_hash, git_dirty, hypothesis, timeframe, config_json, config_hash,
data_start, data_end, sample[IS|OOS|WFO|HOLDOUT], cost_model, sizing_mode, metrics_json, status,
notes)`. Every invocation writes a row *before* it starts and updates it when it finishes, so
crashed and abandoned runs are counted too. Dirty-tree runs are allowed but flagged. The DSR trial
count N comes from this table.

## Decision log (structure in Phase 3, live use in Phase 6)

Every signal produces exactly one **DecisionRecord**, whether or not an order is sent. Both the
SimBroker path and the future MT5 path write records with the **same schema and the same reason
codes**, so backtest and live skip and rejection rates can be compared directly.

```
DecisionRecord
  decision_id, run_id (backtest) | session_id (live), signal_time_utc, symbol, direction,
  strategy, setup (e.g. "D1 up + H1 48-bar breakout"),
  status: EXECUTED | PARTIAL | SKIPPED | REJECTED | CANCELLED | EXPIRED,
  reason_code: ReasonCode enum,
  explanation: str            # plain English, rendered from a template per reason code
  values: dict                # the actual numbers, e.g. {"spread": 2.4, "threshold": 1.5}
  order_ref, fill_ref         # nullable; links to fills/trades
```

- `ReasonCode` lives in `core/decisions.py` and is a single source for every component. The
  initial codes are: `OK`, `NEWS_BLACKOUT`, `SPREAD_TOO_WIDE`, `RISK_LIMIT` (with the limit's name,
  current value and max), `BELOW_MIN_LOT`, `INSUFFICIENT_MARGIN`, `GUARDIAN_LOCKED`, `PAUSED`,
  `FRIDAY_CUTOFF`, `MARKET_CLOSED`, `DUPLICATE_SIGNAL`, `BROKER_REJECT` (carrying the retcode).
  Codes that can only happen live (guardian, pause, broker reject) are defined now and used from
  Phase 6.
- Each code has an explanation template, and a unit test asserts that every code has one.
- In the backtest, the realistic-mode gold min-lot skips appear as `BELOW_MIN_LOT` records,
  carrying the required risk and the account size needed. That gives the gold-viability report
  for free.
- **Trade records** in the backtest include exit reason, R, AUD, holding time, **MFE/MAE** and a
  "reached +1R" flag from day one. Phase 6's trade-outcome explanation compares live trades against
  these distributions.
- **Storage:** primary backtest runs write `reports/<run_id>/decisions.parquet` and
  `trades.parquet`. Bulk runs (random-entry, sweeps) store aggregate counts by reason code only, to
  keep disk use sane. Phase 6 writes the same schema into the SQLite trade journal.
- The execution-quality fields (requested vs fill price, latency, raw MT5 result) and the retcode
  mapping are Phase 6 work, but the schema leaves room for them as nullable columns.

## Project layout

```
trading-algo/
├── config/
│   ├── base.yaml              # risk %, modes, sessions, D1 boundary, holdout_start, paths
│   ├── instruments.yaml       # instrument set + conversion pairs
│   ├── brokers/fusion.yaml    # commission, symbol name map, server-time rules
│   ├── brokers/pepperstone.yaml
│   └── strategies/{trend_breakout,mean_reversion,session_breakout}.yaml
├── python/
│   ├── pyproject.toml         # deps, ruff, pytest config; MetaTrader5 as an optional Windows extra
│   ├── tradealgo/
│   │   ├── config.py          # YAML → pydantic models
│   │   ├── core/              # types: Bar, OrderIntent, Fill, Position, Money; time utils;
│   │   │                      # decisions.py (DecisionRecord, ReasonCode, templates)
│   │   ├── data/              # mt5_source.py (Windows-only, lazy import), histdata.py,
│   │   │                      # validate.py, align.py, gap_fill.py, loader.py (holdout guard),
│   │   │                      # spread_model.py, cost_profile.py
│   │   ├── costs/             # spread_model.py, commission.py, slippage.py, swap.py
│   │   ├── fx/                # conversion to AUD
│   │   ├── indicators.py      # pure, causal array functions shared by both engines
│   │   ├── strategy/          # base.py (Protocol), trend_breakout.py, mean_reversion.py, session_breakout.py
│   │   ├── broker/            # interface.py (Protocol), sim.py   [mt5.py arrives in Phase 6]
│   │   ├── risk/              # sizing.py (research/realistic), limits.py
│   │   ├── backtest/          # event.py, metrics.py, report.py (single HTML report);
│   │   │                      # vector.py only if profiling demands it
│   │   ├── news/              # Phase 4
│   │   ├── validation/        # splits, wfo, montecarlo, sensitivity, dsr, random_entry, regimes
│   │   ├── experiments/       # log.py (SQLite)
│   │   └── cli.py             # fetch-data, validate-data, backtest, wfo, report
│   └── tests/                 # mirrors the package; fixtures with hand-computed expected values
├── mql5/                      # Phase 7 only
├── pinescript/                # Phase 5b only
├── docs/
├── data/                      # gitignored: raw/, parquet/, specs/, ticks/
└── reports/                   # gitignored
```

**Tooling:** Python 3.11 (installed), venv + pip with `python/pyproject.toml`, pandas, numpy, pyarrow, pydantic, pyyaml,
matplotlib + jinja2 for reports, pytest, ruff. backtesting.py is a dev-only test oracle.
Research code runs on any OS; only `data/mt5_source.py` needs Windows and the MT5 terminal.

## Build order after approval

Phase 2 (as built): HistData M1 fetch → UTC/DST normalisation (two-segment clock) → validation
report → MT5 specs/bars/ticks → HistData-vs-broker alignment → gap fill (flagged) → spread
profile + cost model → fix the instrument set and holdout dates. Pepperstone comparison when its
demo is set up. (Dukascopy was planned but not used; see `docs/MT5_SETUP.md` §5.)
Phase 3: types/config + decision records → FX conversion → costs → sizing → SimBroker → event
engine → strategy H1 → backtesting.py oracle test → metrics/report → experiment log (with variant
budget counter) → **profile** → vectorised path only if needed → independent review subagent
(lookahead + costs).

Phase 5 parameter sweeps and random-entry runs use in-code `multiprocessing`, not agents.

**Status: approved 2026-12-05.**
