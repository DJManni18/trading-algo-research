# Phase 3 gate: backtest engine (2026-12-17)

Status: **built and verified; awaiting user review.** No performance figure has been looked at:
all real-data runs so far are blind `ENGINE_CHECK` runs (see "Blindness" below).

## What was built

| Component | Module | Key rules |
|---|---|---|
| Decision records | `core/decisions.py` | one record per signal; shared `ReasonCode` + plain-English template per code |
| AUD conversion | `fx/convert.py` | as-of on bar **close** times; USD/JPY chains; int64-ns lookups |
| Costs | `costs/model.py` | bid data: buys pay spread; slippage market vs stop-type (x2); news hook; total-cost stress; swap stress |
| Historical swap | `costs/swap.py`, `data/rates.py` | overnight rates + fitted markup; previous-month rates; gold zero-yield (`docs/SWAP_FUSION.md`) |
| Sizing | `risk/sizing.py` | research (fractional) / realistic (round down, min-lot + margin skips, account needed) |
| Risk limits | `risk/limits.py` | 2% daily, 3 open, 1 per instrument, 1% net currency (gold = USD), shadow loss pause (`docs/RISK_LIMITS.md`) |
| Strategy | `strategy/` | causal indicators; D1 joined on close time; edge-triggered breakout; chandelier trail |
| SimBroker | `broker/sim.py` | next-open fills; stops on bid (long) / ask (short); gap fills at open; SL before TP; swap per 17:00 NY rollover; MFE/MAE/1R; R incl. entry commission |
| Event engine | `backtest/event.py` | shared multi-instrument timeline; limits + sizing at bar close; order for next open |
| Metrics | `backtest/metrics.py` | SUCCESS_CRITERIA §3 definitions; cost lines incl. swap separate; blind mode |
| Experiment log | `experiments/log.py` | row before run; failures kept; variant hash; `variants_used/80`; DB versioned |
| CLI | `tradealgo backtest`, `swap-model` | runner shared with Phase 5 |

## Verification evidence

- **125 unit tests**, hand-computed values for fills, gaps, costs, swap, sizing, limits, FX.
- **Lookahead:** truncation test at every signal bar and the bar before it (row k on full history
  == row k with nothing after bar k); engine perturbation test (scramble the future, the past
  must not change); D1 timestamp-shift test; D1-invisible-until-close test.
  *Power check:* three planted leaks were all caught. A first, weaker version of the test caught
  none of them; it was rewritten (see the test docstring).
- **Oracle (backtesting.py):** identical trades, prices and P&L per unit on two cases: a gapped
  market (201 trades, gap fills) and a gapless market with tight stops (585 trades, 149 bars with
  stop AND target inside; both engines take the stop).
- **No phantom edge:** on driftless random walks (9,990 trades) the 2R-target hit rate is 0.347,
  matching discrete-monitoring theory (~0.345).
- **Cost sanity (blind):** EURUSD H1 costs 2.7% of R per trade (spread 0.8, slippage 1.1,
  commission 0.8), H4 1.4%: in line with the Phase 1 estimate (~3% H1). Cost stress x1.5 scales
  costs by exactly 1.5.
- **Bug found by the tests during optimisation:** pandas can store microseconds; the new FX fast
  path compared them with nanoseconds and returned future rates. Caught by
  `test_rate_uses_only_closed_bars`; fixed, regression test added. Real data are ns (not affected).

## Profiling (BACKTESTER_CHOICE §2)

Full H1 run, 5 instruments, 2010-01 to 2024-12 (93k timeline bars, ~4,400 trades): **15 s**
(95 s before caching the spread hour-of-week and the FX lookup; trades identical). Phase 5
estimate: 1,000 random-entry runs ≈ 4 h on one core, < 1 h on 12 cores with multiprocessing.
**Decision: no vectorised fast path** (not needed; avoids a second implementation).

## Blindness

Every run before Phase 5 covers periods that later become walk-forward OOS segments. Looking at
P&L now and adjusting anything would be data snooping. So `ENGINE_CHECK` runs report only
counts, skip reasons, cost lines and runtime; `--unblind` is refused for them. The trade files in
`reports/` contain outcomes and are not to be analysed before the Phase 5 protocol runs.

Approved at the gate (2026-12-17) and extended to **all** runs: `research.blind_until_phase5:
true` in `config/base.yaml` makes the CLI refuse `--unblind` and `runner.run(blind=False)` raise
`BlindnessError` for every sample. Only the user flips it, in the session that approves Phase 5.
Recorded in `docs/SUCCESS_CRITERIA.md` (changelog) and CLAUDE.md.

## Engine-check observations (blind; for review)

1. **USD exposure limit dominates skips:** in the full H1 run 2,002 of 2,093 risk-limit skips are
   `currency_exposure:USD` (all five instruments carry USD; gold counts as USD as decided). With
   1.0% cap and 0.5% per trade, at most two same-direction USD positions can be open. This is the
   approved rule, but it shapes which trades are taken (about 2,000 skipped vs 4,387 taken).
2. **Realistic mode, gold:** 11.6% of gold entries skipped below min lot (99), median account
   needed A$6,630 (p90 A$8,251), clustered in 2011, 2020, 2024. FX skips are negligible (≤ 0.3%).
   Phase 1 expected "most gold trades" to be skipped: H1 3xATR stops are smaller than assumed.
   Gold's higher 2025-26 price will raise this in the holdout.
3. **Duplicate signals:** 5,380 fresh breakouts occurred while a position on the same instrument
   was open (no pyramiding). Expected with edge-triggered breakouts and a trailing exit.
4. **Gold halt:** 3 gold entries cancelled (`MARKET_CLOSED`): HistData has 2011/2014 bars inside
   the 17:00-18:00 NY halt where the cost model has no quote; a live order would be rejected too.
5. Trade frequency ~58 per instrument per year on H1 (HYPOTHESES estimated 24-60): at the high end.

## Deferred (by design)

- HTML report (`backtest/report.py`): Phase 5, when there are unblinded results to show.
- News multiplier input: Phase 4 supplies `in_news`; the hook is wired and tested.
- Monte Carlo, DSR, WFO, regimes, random-entry benchmark: Phase 5 (`validation/`).
- Consecutive-loss threshold for realistic/live: after Phase 5 Monte Carlo.

## Gate decisions (user, 2026-12-17)

1. Phase 3 approved, including the blindness rule (now enforced for all runs before Phase 5).
2. USD exposure cap kept at 1.0%; deterministic priority rule for competing signals added and
   locked (`docs/RISK_LIMITS.md` § Competing signals).
3. One read-only independent review agent approved; findings and fixes: see § Independent review.

## Independent review (2026-12-17, one read-only agent)

Scope: engine, broker sim, costs, swap, rates, AUD conversion, strategy, sizing, limits,
metrics; holdout and blindness guards; planted leaks. The agent edited nothing; every fix below
was confirmed by me and has a regression test that fails on the previous code.

| # | Finding | Status |
|---|---|---|
| 1 | **Blind summary leaked a win-rate proxy**: `exit_reasons` split STOP (stop still on the loss side) from TRAIL_STOP (trailed to/past entry); `median_holding_hours` tracks outcome too | Fixed: blind summary is an allowlist (`BLIND_KEYS`), STOP/TRAIL_STOP merged, holding hidden; blind runs no longer write trades/equity/shadow files |
| 2 | `daily_equity` put the 17:00 NY mark into the next day (6 "days"/week, distorted daily Sharpe/DSR inputs) | Fixed (−1 ns before the +7 h shift) |
| 3 | Realistic free margin ignored orders queued at the same close | Fixed |
| 4 | MFE/MAE/trail extreme started at the fill (ask for longs) but updated on bid | Fixed: starts on the closing side |
| 5 | NaN AUD conversion gave NaN lots | Fixed: raises |
| 6 | Test gap: engine tests used flat FX; future FX in broker (t+1 h) or sizing (+1 day) passed all tests | New test: varying-FX perturbation |
| 7 | Test gap: a trail using the next bar's extreme passed (only exits before the cut were compared) | Same test: records every trail update; cuts inside open trades |

No lookahead was found in the engine, costs, swap, conversion, indicators, sizing or limits.
Timestamp units checked (AudConverter ns on both sides; `htf_asof` raises on unit/tz mismatch;
cost cache key ns). Planted leaks: 29 tried (one a control); after the fixes every one fails at least one test.

Holdout guard: every research load (entry, D1 filter, AUDUSD/USDJPY conversion) goes through
`load_bars` (bars must close ≤ 2025-01-01); `holdout=True` is never passed and is refused while
blockers remain. Reads of 2025+ data outside the guard are pipeline/calibration only, never
signal or P&L bars: data build commands, the gold spread table (2026 ticks), the swap fit
(2026 broker swaps, last Fusion H1 close, EUR basis from the last 24 months). These are
**cost-model constants fitted on current data**, applied to all history: documented, accepted.

Known, accepted (low): rollover/daily-loss roll happen only where a D1 bar exists (a holiday
with no D1 bar skips one swap charge); `decisions.parquet` records the daily-loss drawdown %
when that limit fires (3 times in the full run); risk-limit/duplicate counts depend weakly on
holding times.

**Disclosure:** before fix 1, the six ENGINE_CHECK runs printed the STOP/TRAIL_STOP split and
median holding time (also in `experiments.sqlite` `metrics_json` and `reports/*/summary.json`).
Claude saw them for the base H1 variant; they approximate its win rate, not its payoff or
expectancy. The first run's row also held the maximum losing streak and shadow-pause count.

**Contamination note (user-approved wording, 2026-12-18):** During Phase 3 engine checks, the AI agent saw a win-rate proxy for the base H1 variant. The user did not. No parameters, grids or rules were changed as a result.

Clean-up (user-approved, 2026-12-18): the six `reports/<run_id>/` folders were deleted; the six
runs stay in `experiments.sqlite` (they count toward the variant tally) with the stop-type
split merged into STOP and `median_holding_hours`, `max_loss_streak`, `shadow_loss_pauses`
removed (each row carries a `redacted` note; database vacuumed). Git history was not
rewritten; CLAUDE.md forbids reading old versions of the log or deleted reports.

## Phase 3 closed (2026-12-18)

Approved by the user. Variant grid and budget (`docs/HYPOTHESES.md`) confirmed unchanged since
commit `ad21f80` (Phase 1 approval, 2026-12-05) and frozen. Variants used: 2 of 80, both grid
points (H1 100/48/3.0, H4 100/12/3.0).
