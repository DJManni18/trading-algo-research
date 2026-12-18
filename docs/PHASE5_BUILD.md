# Phase 5 validation code, as built (blind, 2026-12-18)

Implements `docs/VALIDATION_PROTOCOL.md` (FROZEN). Settings: `config/validation.yaml` (copy of
the protocol and of SUCCESS_CRITERIA thresholds). Code: `python/tradealgo/validation/`.

| Module | Protocol | What it does |
|---|---|---|
| `backtest/event.py` `run_legs` | §1, §5 | One account on the H1 timeline; legs (strategy, TF, news filter, Friday cutoff); schedule picks the leg for new entries; open positions keep their leg; coarse legs act at the last H1 bar inside each H4/D1 bar; signal exits (MA cross). `run_backtest` = one leg. |
| `validation/walkforward.py` | §2-§4 | Windows, IS Sharpe from causal daily marks, 100/10 floor, smoothed score, ties, add-on rule, WFE. |
| `validation/pipeline.py` | §2, §5 | Continuous runs per config (process pool), walk-forward, stitched OOS account, MA cross. |
| `validation/scorecard.py` | §5, SUCCESS_CRITERIA §2-§3 | 8 criteria, MC, regimes, DSR, report metrics. |
| `validation/random_entries.py` | §6 | Random-entry benchmark with a single-trade simulator through SimBroker. |
| `validation/run.py`, `report.py` | §7 | Orchestration in protocol order, one results JSON and one HTML report. |
| `cli.py validate` | §7 | Full run refused while blind; `--smoke` = blind mechanics check. |

## Verification (synthetic data)
- H4 leg on the H1 timeline equals the H4 engine (decisions, entries, exit prices, P&L; exit
  time inside the same H4 bar). Catches two planted mapping errors.
- Scrambling all prices after a window's IS end changes no IS score, floor count or pick.
- Random-entry simulator reproduces the engine's R exactly (H1, H4 + news). Catches planted
  no-swap, no-trail and wrong-fill errors.
- Selection rules: plateau beats lone peak, floor, ineligible neighbours = 0, ties, add-on
  needs +0.10 AND >= 3 of 4 years, larger add-on wins, WFE fails on IS <= 0.
- End-to-end orchestration and report on a synthetic market; blind summary carries no outcome;
  `validate` refused while blind before any data loads.

## Implementation choices the protocol leaves open (fixed here, before any result)
1. Add-on tie on exactly equal gain: news filter first (practically never happens).
2. The stitched schedule ends at the last OOS window's end (no entries after 2024).
3. Logged as variants (each counts in the DSR N, conservative): the walk-forward procedure
   itself (stitched, stress and realistic runs share one variant), the MA cross benchmark,
   and the blind smoke run (one entry, hypothesis SMOKE). Worst case 82 + 3 = 85 <= 90.
4. DSR trial-Sharpe variance: trend_breakout variants only (H1 hypothesis), each from its
   continuous run over 2014-2024 daily returns; logged variants without one get a run.
5. Tripwire thresholds (protocol: "very smooth", "implausible"): win rate > 0.65, R^2 of a
   straight-line fit to **log** daily equity over time > 0.98, OOS Sharpe > 2 (CLAUDE.md).
   Any one means a bug hunt. (User-approved 2026-12-18; R^2 on log equity confirmed.)
6. Buy-and-hold gold, two versions side by side (user decision 2026-12-18): (a) CFD: fixed
   size bought with A$5,000 at the first 2014 bar's ask, swap at every rollover; (b) investor:
   same size, dates, spread and commission, no swap, 0.4%/yr ETF-like fee accrued daily on the
   holding's value. The report compares the strategy with both and states that (a) is the
   like-for-like test (same cost structure) and (b) the investor's opportunity cost.
7. Regime labels use the last D1 bar closed before the entry.
8. Random entries: if a cell has fewer eligible bars than strategy entries, all bars are used
   (reported as `cells_with_fewer_bars_than_entries`; smoke run: none).

## Smoke run (real data, blind, 2026-12-18)
Two grid centres, 5 random runs, 100 MC runs, 3 workers: completed end to end in 189 s.
Printed diagnostics only (timings, run and trade counts); no outcome, no pick identity.
Memory: about 3 GB free, so the full run uses `--workers 3` (estimated 30-40 min).

## Gate review (gate-reviewer, opus, 2026-12-18, synthetic data only)
Verdict: no High or Medium finding. No lookahead, no IS/OOS leakage, no holdout load.
25+ errors planted in memory; 8 were missed (test gaps), now closed with tests that catch them:

| Finding | Fix |
|---|---|
| OOS trade selection untested (criteria 1-4, MC, random K) | test: by signal time, END_OF_DATA kept; criteria count = OOS trades |
| Add-on floor never exercised; gain vs score untested | tests: floor-failing add-on rejected; gain is against base Sharpe |
| Raw-Sharpe tie-break untested | `rank_key` extracted; equal-score test |
| MC permutation untested | ordered-sequence test |
| `fx_date` -1 ns boundary; WFE on final (add-on) config untested | unit tests |
| Scramble cut before a weekend; add-on decisions not scrambled | weekday IS end (window 3), add-on gains and year counts unchanged |
| Floor by exit date (protocol deviation, not a leak) | test: `to_run` dates entries by signal |
| Random benchmark ignored a non-int cutoff hour | numeric comparison |
| Smoke summary printed strategy trade counts (hint at the H1/H4 pick split) | removed from `blind_summary`; the logged smoke row redacted |

**Disclosure:** the smoke run's total OOS trade count was seen once in the agent's tool output
before the redaction (not shown to the user). On a one-centre-per-timeframe grid it hints at how
many windows chose H1 vs H4. Nothing is tuned from it: the protocol was frozen before the smoke
run.

**Note:** the OOS span for DSR/WFE ends with the FX day of 2025-01-01, which holds only the two
research hours 22:00-24:00 UTC on 2024-12-31 and the END_OF_DATA mark (no holdout bar).

**Resolved (user decision 2026-12-18, protocol §3 item 5):** a window where no grid point meets
the floor is a flat year: no new entries, open positions managed under their own configuration,
left out of the WFE IS mean, no random draws. Tests: `test_no_eligible_point_gives_a_flat_year`,
`test_flat_year_makes_no_entries_but_manages_open_positions`.
