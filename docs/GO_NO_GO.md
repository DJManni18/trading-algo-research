# Phase 5 verdict: NO-GO

**Date:** 2026-12-19.
**Hypothesis:** H1 trend-following breakout (`docs/HYPOTHESES.md`).
**Protocol:** `docs/VALIDATION_PROTOCOL.md` (frozen 2026-12-18).
**Criteria:** `docs/SUCCESS_CRITERIA.md` (frozen 2026-12-05).
**Run:** one unblinded run, `tradealgo validate --workers 3`, after commit `eca2678`
("Unblinding: Phase 5 validation run").
- Outputs: `reports/phase5/20261219T035732/` (`results.json`, `report.html`, OOS trades and equity
  Parquet; gitignored).
- Experiment log: committed in `68d0383`.
- Nothing was changed after the results were seen.

**Verdict:** the strategy fails 4 of 8 out-of-sample criteria, so it is **NO-GO**. Under the
protocol commitments:
- H1 is not re-tuned, extended or rescued.
- The 2025-01-01 – 2026-11-30 holdout was **not opened** and stays untouched.
- A follow-up trend + mean-reversion portfolio test was drafted and **not pursued**
  (`docs/PROPOSAL_H1H2_PORTFOLIO.md`).
- The project closes with a documented "no robust edge found for H1".

## 1. Tripwires (bug-hunt triggers): none fired

| Tripwire | Threshold | Result |
|---|---|---|
| OOS Sharpe | > 2 | 0.24 |
| Win rate | > 65% | 37.0% |
| Log-equity R² | > 0.98 | 0.38 |

## 2. Scorecard (research mode, OOS 2014–2024, stitched walk-forward account)

| # | Criterion | Threshold | Result | |
|---|---|---|---|---|
| 1 | Trade count | ≥ 200 total, ≥ 30 per instrument | 2,085; 364–452 per instrument | PASS |
| 2 | Profit factor | > 1.25 | **1.04** | **FAIL** |
| 3 | Drawdown | max < 15% and MC p95 < 25% | max **15.4%**, MC p95 24.8% | **FAIL** |
| 4 | Breadth | ≥ 3 of 5 instruments and ≥ 3 of 5 regimes positive | 3 instruments, 4 regimes | PASS |
| 5 | Cost robustness | PF > 1.0 at costs ×1.5 | 1.013 (×2.0: 0.98) | PASS (barely) |
| 6 | Deflated Sharpe | ≥ 0.95, N = all logged variants | **0.26** (N = 80) | **FAIL** |
| 7 | Beats random entries | above the 95th pct of 1,000 runs | +0.019 R vs +0.011 R | PASS |
| 8 | Walk-forward efficiency | ≥ 0.5 | **0.23** (OOS 1.5%/yr vs IS 6.6%/yr) | **FAIL** |

**Key figures:**
- CAGR 1.6% (A$5,000 → A$5,904 over 11 years).
- Sharpe 0.24, Sortino 0.40, Calmar 0.10.
- Max drawdown 15.4%, with 1,209 days below the previous peak.
- Expectancy +0.019 R (average win +0.98 R, average loss −0.54 R). Win rate 37%.
- In the market 70% of the time. Longest losing streak: 21 trades.

**Benchmarks (2014–2024, reported, not criteria except the random one):**

| | CAGR | Sharpe | Max DD | Note |
|---|---|---|---|---|
| Strategy | 1.6% | 0.24 | 15.4% | 2,085 trades |
| MA 50/200 crossover (D1) | 1.6% | 0.42 | 12.9% | only 56 trades |
| Gold buy-and-hold, CFD with swap (like-for-like) | 6.9% | 0.46 | 29.8% | swap cost A$3,077 |
| Gold buy-and-hold, investor (no swap, 0.4%/yr fee) | 9.3% | 0.63 | 27.6% | the opportunity cost |

**Realistic mode (A$5,000, real lot sizes):**
- 2,015 trades, CAGR 1.1%, max drawdown 13.4%.
- XAUUSD skipped **20%** of its signals (248) because the minimum lot would have risked more than
  0.5%.

Account size needed to take the skipped trades at 0.5% risk:

| Instrument | Median | 90th percentile |
|---|---|---|
| XAUUSD | A$7,600 | A$10,600 |
| GBPUSD | A$7,200 | A$8,900 |
| USDJPY | A$6,200 | A$6,900 |

## 3. Sensitivity heatmaps (plain language; context only, never used for selection)

Each grid point's Sharpe over 2014–2024, from its continuous run with one fixed configuration:

| Region | Sharpe range |
|---|---|
| H1 entries, stop 2×ATR | −0.19 to +0.08 |
| H1 entries, stop 3–4×ATR | +0.06 to +0.47 (best: trend 200, breakout 48) |
| H4 entries, all 27 points | +0.13 to +0.61 |
| H4 entries, peak area (stop 3×ATR, breakout 12) | 0.45–0.61 |

- **H1 entries:** a 2×ATR stop doesn't work. Results improve with a longer trend lookback and a
  wider stop, and a 48-bar breakout is best in every row.
- **H4 entries:** every point is positive, so there is a plateau. But its height is low: even the
  best point is well below the roughly 0.9 the deflated Sharpe would need.
- **The selection rule added nothing.** The walk-forward result (0.24) is about the median grid
  point (~0.26). The in-sample ranking did not predict the out-of-sample ranking. The picks
  switched between H1 and H4 seven times in 11 years.

## 4. Regimes by instrument (reported for information; the HTML report omitted this table)

Mean R per trade, with trade counts. Computed from the stored OOS trades with the same labelling
function as criterion 4 (`validation/scorecard.py: regime_labels`). Cells of 14–20 trades are
mostly noise: the standard error is about ±0.3 R.

| | All | Trending | Ranging | High vol | COVID 2020 | 2022 hikes |
|---|---|---|---|---|---|---|
| USDJPY | +0.092 (448) | +0.139 (125) | +0.056 (160) | −0.046 (67) | +0.544 (18) | **+1.213 (17)** |
| XAUUSD | +0.093 (364) | +0.010 (107) | +0.090 (125) | −0.125 (36) | **+0.557 (16)** | −0.107 (15) |
| EURUSD | +0.007 (452) | −0.011 (135) | +0.039 (173) | −0.121 (43) | +0.039 (14) | +0.555 (17) |
| GBPUSD | −0.006 (392) | +0.069 (126) | −0.053 (137) | −0.156 (80) | +0.100 (20) | +0.074 (15) |
| AUDUSD | −0.085 (429) | −0.113 (124) | −0.078 (163) | −0.092 (72) | −0.021 (20) | −0.122 (18) |
| **Pooled** | +0.019 (2,085) | +0.019 (617) | +0.009 (758) | −0.107 (298) | +0.237 (88) | +0.334 (82) |

- **Concentration:** profit comes mainly from two episodes. USDJPY's 17 trades in the 2022
  rate-hike period made about half of its total R. Gold's profit comes largely from 2020.
- **No trending-vs-ranging difference:** pooled, trending trades averaged +0.019 R and ranging
  trades +0.009 R. The mechanism the hypothesis relies on (it should profit in trends) does not
  show up.
- **High volatility:** it lost money on all five instruments.
- **AUDUSD:** it lost money in every regime and in 8 of 11 years.

## 5. Lessons

1. **The edge is thin compared with costs.** +0.019 R per trade is net of all costs, and it is tiny. Costs ×1.5 leave +0.008 R, and costs ×2 turn it negative. Any real edge is
   smaller than the uncertainty in the cost model itself.
2. **In-sample flattered the strategy by about 4×.** WFE was 0.23: the picks' in-sample return
   averaged 6.6%/yr against 1.5%/yr out-of-sample. That is the classic sign of selecting noise.
3. **The selection rule added nothing.** The stitched result matches the median grid point. With
   in-sample Sharpe standard errors around 0.5 over 4 years, ranking 54 configurations by a
   few tenths of Sharpe is mostly ranking noise.
4. **Profit is concentrated in two macro episodes** (COVID 2020 and the 2022 hikes). Eleven years
   contain too few such episodes to rely on, even if this is the "crisis alpha" the hypothesis
   names.
5. **The strategy did no better in trending markets than in ranging ones.** For a trend strategy,
   this is the most damaging finding, because it questions the mechanism and not just the
   parameters.
6. **High volatility hurt everywhere.** Losses in that regime were consistent across all
   instruments, not one bad market.
7. **AUDUSD lost everywhere.** It is recorded, not acted on: dropping an instrument after seeing
   its results is not allowed (SUCCESS_CRITERIA §1).
8. **A$5,000 is too small for gold** at 0.5% risk. About A$10,000 is needed to take 90% of gold
   signals. This holds independently of the verdict.
9. **The method worked as intended.** Every criterion was fixed before any result was seen. The
   tripwires were clear. A weak strategy was rejected cleanly, with no rescue.

## 6. What must NOT be adopted on the basis of this run

The following looked better than the strategy in this run. **None of them may be adopted,
traded or used as the "next strategy" because of it:**

- **H4 / trend 200 / breakout 12 / ATR 3** (the best heatmap point, Sharpe 0.61). It was chosen
  with full hindsight from 54 points. The walk-forward process, which had no hindsight, did not
  find it reliably. Its 0.61 is still below the deflated-Sharpe bar.
- **The 50/200 MA crossover.** It had only 56 trades, its parameters were never tested for
  out-of-sample stability, and it was a benchmark, not a hypothesis.
- **Gold buy-and-hold.** One instrument in a strong decade for gold. That is a market view, not
  a tested edge, and the CFD version carries a large swap cost.

Any of these would need its own pre-registered study, its own trial count in the deflated
Sharpe, and a test on data it has never seen.

## 7. Reviewer feedback: design inputs for a future study

An external reviewer with trading experience made two suggestions after seeing the results. They
are recorded as **design inputs**, not as fixes to H1:

1. **Longer out-of-sample windows** of about 30–40% per walk-forward window (for example, 3 years
   in-sample and 2 out-of-sample) instead of 4y/1y (20%). Longer OOS windows reduce
   year-to-year switching and give each pick a fairer test.
2. **Bundling trend with mean reversion.** Two return streams with low or negative correlation
   can smooth equity and reduce drawdowns.

A concrete version of both, the H1 + H2 portfolio, was drafted and **not pursued**. The
combination would need an OOS Sharpe of about 0.9, so H2 alone would need about 0.85–1.0
after costs, and the test would use the whole remaining budget
(`docs/PROPOSAL_H1H2_PORTFOLIO.md`). The variant log stands at **80 of 90**. No H2 variant was
logged.

## 8. Future study (not started; would need its own approval)

- **Universe:** daily trend following across a **diversified market set** (many liquid futures
  or CFDs across FX, rates, equity indices and commodities). This matches the published
  time-series momentum evidence (multi-asset, monthly to daily horizons) far better than five
  correlated FX and gold instruments on H1.
- **Optional second leg:** a daily mean-reversion leg, with the combination rule fixed in
  advance.
- **Parameters:** **published, fixed parameters** (for example, standard lookbacks from the
  literature), with no grid search or only a very small pre-registered grid.
- **Validation:** **3y/2y walk-forward windows.**
- **Budget:** its own pre-registered variant budget. The deflated Sharpe counts **every trial ever
  run**, including all 80 variants logged in this project.
- **Holdout:** the **untouched 2025-01-01 – 2026-11-30 holdout** as its single final test. The
  three holdout blockers (`docs/PHASE4_GATE.md`) must be cleared first.
- **Data:** most of the needed markets are not in this project's data set. Sourcing and
  validating them would be the first phase.

## 9. Reusable infrastructure

All of it is tested: pytest on synthetic data (33 test modules), plus a gate review at every phase.

| Area | Modules | What it gives a future study |
|---|---|---|
| Data | `data/histdata.py`, `mt5_source.py` (read-only, investor login), `align.py`, `resample.py`, `gap_fill.py`, `validate.py`, `loader.py` (holdout guard) | M1 → H1/H4/D1 on the 17:00 New York grid, UTC/DST handling, validation reports, and a holdout that can't be read by accident |
| Costs | `data/spread_logger.py`, `spread_model.py`, `cost_profile.py`, `costs/model.py`, `costs/swap.py` | Time-varying spreads (session, rollover, news, gold halt hour), commission, slippage, historical swap, cost stress |
| FX | `fx/convert.py`, `data/rates.py` | AUD conversion, including cross rates |
| News | `news/calendar.py`, `news/live.py`, `news/report.py` | Historical calendar with an alias table, live ForexFactory feed with safety nets, blackout filter |
| Engine | `backtest/event.py`, `broker/sim.py`, `backtest/runner.py`, `metrics.py` | Event-driven engine: next-open fills, stop before target, gap fills, multi-leg/multi-timeframe schedules, research and realistic sizing |
| Risk | `risk/limits.py`, `risk/sizing.py` | Daily loss limit, max positions, one position per instrument, net currency exposure, Friday cutoff, min-lot handling |
| Explainability | `core/decisions.py` | A DecisionRecord with a shared reason code for every signal |
| Validation | `validation/walkforward.py`, `pipeline.py`, `scorecard.py`, `random_entries.py`, `run.py`, `report.py` | Walk-forward with smoothed selection and flat years, multiprocessing grid runner, stitched OOS account, Monte Carlo, regimes, deflated Sharpe, WFE, random-entry benchmark, MA and buy-and-hold benchmarks, HTML report |
| Governance | `experiments/log.py` (SQLite), blindness guard (`research.blind_until_phase5`), frozen criteria and protocol docs, `.claude/agents/` (gate-reviewer, test-runner, data-validator, summariser) | Variant counting for the deflated Sharpe, blind development, phase gates |

Strategy code (`strategy/trend_breakout.py`, `ma_cross.py`, `indicators.py`, `base.py`) shows the
strategy interface. A new hypothesis plugs in by subclassing it.

**Open reminders that still apply:**
- Restart the spread logger if gold cost data are wanted.
- Confirm the gold commission with Fusion.
- Recheck HistData in January 2027.

---

## Study 2 (daily diversified trend): verdict pending (blind)

Study 2's verdict will be written here after unblinding. Recorded in advance (Addendum H5,
2026-12-24, counts only, before any Study 2 performance figure):

- **The official verdict is in research mode** (pre-registration §4b: "Measured in research
  mode (exactly 0.5% risk per trade at the initial stop, fractional sizing)"). Realistic mode is
  reported (D5).
- **A Study 2 GO applies only at or above the minimum account size of A$50,000.**
  - This is the smallest tested size (A$5k, 10k, 20k, 30k, 50k, 75k, 100k) at which no market
    has more than 25% of its research-mode trades below the 0.01-lot minimum at 0.5% risk. That
    holds in 2013–16, 2017–20 and 2021–24, and at end-2024 ATRs and prices.
  - A$30,000 passes every period, but at end-2024 levels gold and silver would skip every
    trade.
  - Run `20261224T071909-b22f0c`; table in `studies/s2_daily/BUILD.md`.
- Below A$50,000, the tested strategy can't be traded as the diversified portfolio the verdict
  describes.
