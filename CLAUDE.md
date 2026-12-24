# CLAUDE.md — systematic FX/commodities trading system

Role: quantitative researcher + senior engineer. The goal is to find out whether a real,
robust edge exists — not to produce an impressive backtest. Be sceptical; flag overfitting,
fragility and too-good-to-be-true results plainly. A documented "this doesn't work" is a success.

Full brief: `docs/PROJECT_BRIEF.md` (phase-by-phase requirements live there).

## Context (condensed)
- Markets (FIXED end of Phase 2): EURUSD, GBPUSD (partly overlapping evidence), USDJPY, XAUUSD,
  AUDUSD. WTI dropped (`docs/DATA_FINDINGS.md` §4). Holdout 2025-01-01..2026-11-30, locked.
- Timeframe: H1 entries + D1 filter; H4 entries run as a comparison.
- Broker: Fusion Markets Zero demo (raw + A$4.50 RT commission), MT5, hedging, AUD. Pepperstone
  Razor demo (A$7.00 RT) for comparison in Phase 2. Demo only.
- Sizing: A$5,000 at 0.5% risk. Research mode (fractional, judges criteria) + realistic mode
  (lot steps/min lot, skipped trades; reported). Overnight/weekend holds allowed; Friday cutoff = config flag.
- Costs: time-varying spreads (session, rollover, news). Gold measured from Fusion demo ticks;
  FX modelled conservatively (demo FX quotes bid = ask). See `docs/COSTS_FUSION.md`.
- Long history: HistData M1 (2010+), checked against Fusion MT5.
- Platform: MetaTrader 5 via the official `MetaTrader5` Python package (Windows only → Windows VPS for live).
- Account currency: AUD. All P&L and sizing convert to AUD, including cross rates.
- The user wants to learn the methodology — explain reasoning.
- User timezone: Perth, AWST (UTC+8, no DST). Internally everything is UTC.

## System overview
- Python is the single source of truth for signals, backtesting, validation and order execution.
- MT5 is the execution venue.
- A small MQL5 guardian EA runs inside MT5 as an independent safety layer: enforces hard risk
  limits, never opens trades.
- TradingView (Pine v6 indicator) is visual verification only: never generates live signals or sends orders.
- Build order: research first (Phases 0–5). Phases 5b–7 (Pine visuals, execution, notifications,
  guardian, deployment) start only after Phase 5 gives a documented "go" AND the user approves.

## Phases (detail in docs/PROJECT_BRIEF.md)
| Phase | Topic | Key output |
|---|---|---|
| 0 | Success criteria before any code | `docs/SUCCESS_CRITERIA.md` (fixed once agreed) |
| 1 | Plan: questions, hypotheses, backtester choice, architecture | approval before code |
| 2 | Data pipeline (MT5 + longer history, UTC/DST, specs, costs, AUD) | Parquet + validation report |
| 3 | Backtest engine (no lookahead, worst-case intrabar, gaps, sizing, risk limits) | tested engine |
| 4 | News filter (ForexFactory live feed + historical dataset) | with/without comparison |
| 5 | Validation (IS/OOS/holdout, WFO, sensitivity, MC, cost stress, regimes, benchmarks, DSR) | `docs/GO_NO_GO.md` |
| 5b/6/7 | Pine, execution, Telegram, guardian EA, VPS — only after "go" | — |

## Architecture essentials
- One strategy code path for backtest, demo and live; strategy talks to a broker interface
  (backtest simulator / MT5 demo / MT5 live).
- Research/backtest code is OS-independent and runs from stored Parquet. Only the MT5 adapter
  and guardian EA need Windows.
- All parameters in YAML config — no magic numbers in code. Pine and guardian mirror the config.
- Every backtest run (including failed/abandoned variants) logs config, git hash, data range and
  results to the SQLite experiment log — feeds the multiple-testing correction.
- Trade journal (SQLite) is a Phase 6 item — don't build it earlier.
- Type hints, docstrings, pytest, ruff. Layout: `python/`, `mql5/`, `pinescript/`, `docs/`, `config/`.
- `.gitignore` covers `.env`, data files and logs.

## Rules for you
- Work in small, testable steps. Stop at the end of each phase, summarise results, and wait for
  approval before continuing.
- Build only the minimum infrastructure needed for Phases 0–5. Do not start Phase 5b, 6 or 7
  until Phase 5 gives a documented "go" and the user approves.
- Commit after each meaningful step with clear messages.
- Never tune parameters on the holdout set, and never change success criteria after seeing results.
- If a result looks suspiciously good (Sharpe > 2, very smooth equity, very high win rate),
  assume a bug or lookahead and investigate before celebrating.
- Keep it simple. Fewer rules and parameters beat clever complexity. The guardian EA especially
  must stay small and easy to audit.
- Python is the only component that opens trades. The guardian EA can only close or protect.
  TradingView never trades.
- When strategy logic changes, update the Pine script and rerun the signal comparison.
- Keep CLAUDE.md under about 100 lines. Put detail in docs/ and reference it.
- Explain your reasoning so the user learns the methodology, not just the code.
- Never write code that sends live orders, or point any config at a live account, without the
  user's explicit approval in that session.
- Never hardcode credentials or print them in logs.
- Subagents (save Pro usage). Only for self-contained, high-volume work whose raw output isn't
  needed here (log scans, test runs, data validation, code searches, long-doc summaries); never
  for small tasks, decisions or design. Models: haiku to search/summarise, sonnet to validate or
  read code, opus only for gate-reviewer and judgment on lookahead, costs or safety. They return
  a short summary (findings, numbers, paths), never raw output. Reusable agents in
  `.claude/agents/`: few, no near-duplicates, minimal (read-only) tools, cheapest model; propose
  recurring ones, show the file, save only with approval. At the start of each phase, say which
  agents you plan to use and why (the user approves new ones up front). At every gate, propose
  gate-reviewer and wait. Phase 5 sweeps use in-code multiprocessing, not agents.
- Blindness: no performance figure for any run before Phase 5 is approved (`--unblind` refused;
  `research.blind_until_phase5`, only the user flips it). See `docs/SUCCESS_CRITERIA.md`.
- Never read historical git versions of `experiments/experiments.sqlite` or deleted `reports/`
  folders (redacted 2026-12-18 after a blindness leak; `docs/PHASE3_GATE.md`).
- Every signal gets a DecisionRecord (shared reason codes, backtest and live); see
  `docs/ARCHITECTURE.md` § Decision log. Variant budget: `docs/HYPOTHESES.md` (log against it).

## Docs index
- `docs/PROJECT_BRIEF.md` — full brief (+ explainability section, added 2026-12-05)
- `docs/SUCCESS_CRITERIA.md` — go/no-go thresholds (Phase 0, FROZEN)
- `docs/HYPOTHESES.md`, `docs/BACKTESTER_CHOICE.md`, `docs/ARCHITECTURE.md` — Phase 1 plan
- `docs/MT5_SETUP.md` — read-only MT5 demo setup, data sources
- `docs/PHASE2_GATE.md` — Phase 2 gate summary; `docs/DATA_FINDINGS.md`, `docs/RESEARCH_DATA.md`,
  `docs/COSTS_FUSION.md`, `docs/SWAP_FUSION.md` — Phase 2/3 results; `docs/RISK_LIMITS.md` — risk rules
- `docs/PHASE3_GATE.md` — engine as built, verification evidence, blindness rule
- `docs/NEWS_DATA.md` — Phase 4 decisions, core event list, historical calendar coverage
- `docs/PHASE4_GATE.md` — news filter/costs as built, blind blocked-signal and cost figures
- `studies/README.md` — study index; Study 2 (daily diversified) pre-registration FROZEN 2026-12-19 (Addenda A–F); data gate closed 2026-12-24; code re-frozen after Addendum M 2026-12-24 (`verify/FREEZE.md`, tag `s2-code-freeze-m`; old tag kept)
- Study 3 (`studies/s3_topstep/`, gitignored): PARKED until Study 2 has a verdict and the user starts it; stored brief, don't act on it
- `docs/GO_NO_GO.md` — Phase 5 verdict: **NO-GO** (2026-12-19); lessons, future study, infrastructure
- `docs/PROPOSAL_H1H2_PORTFOLIO.md` — H1+H2 portfolio test, drafted and not pursued
