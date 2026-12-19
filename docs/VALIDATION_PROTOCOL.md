# Phase 5 validation protocol

Status: **FROZEN 2026-12-18** (user-approved with amendments, while still blind: no performance
figure of any run exists for the user or the agent). Frozen like `docs/SUCCESS_CRITERIA.md`. Changing it after any Phase 5 result exists is not allowed. A
fix for a demonstrable code defect is allowed: it is shown by a test that does not depend on
results, everything is rerun, and both runs are recorded.

The pass/fail criteria themselves are in `docs/SUCCESS_CRITERIA.md` (frozen). This document
fixes **how** they are measured: samples, selection, benchmarks, order of work and commitments.

## 1. Data and samples

- Research data: 2010-01-01 to 2024-12-31 (research H1/H4/D1 bars, 5 instruments, Fusion cost
  model with news and holiday inputs, historical swap, AUD conversion). The holdout
  (2025-01-01 to 2026-11-30) is not touched in this protocol's steps 1-5 (§7).
- **Walk-forward:** 4 years in-sample (IS), 1 year out-of-sample (OOS), rolling yearly. That gives
  11 windows:

  | Window | IS | OOS |
  |---|---|---|
  | 1 | warm-up end (see below) to 2013-12-31 | 2014 |
  | 2 | 2011-2014 | 2015 |
  | ... | ... | ... |
  | 11 | 2020-2023 | 2024 |

  Calendar years, UTC dates. The OOS sample is the 11 OOS years, 2014-2024, stitched together.
- **Warm-up:** every configuration starts trading on the same date: the first bar at which the
  slowest indicator in the grid (D1 EMA 200) has 200 D1 closes behind it (about October 2010).
  Window 1's IS is therefore about 3.2 years. Earlier dates are used only to warm indicators up,
  which uses past data only.
- **One engine timeline:** every run (IS and OOS, H1 and H4) uses the H1 bar timeline. An H4
  configuration computes signals, ATR and trailing stops from H4 bars and acts only at H4 bar
  closes, which lie on the same 17:00 New York grid. Its stops are checked on the H1 bars inside
  each H4 bar. This lets one account switch timeframe between windows, and it makes IS and OOS
  runs use identical mechanics. A test before unblinding must show that an H4-only configuration
  on the H1 timeline reproduces the decisions and trades of the H4-bar engine. Allowed
  differences: in-bar news cost spans (1 h instead of 4 h), and fills at H1 rather than H4
  gap opens. Both are listed and counted.

## 2. Candidate set and how IS performance is measured

- **Grid (pre-registered, frozen; `docs/HYPOTHESES.md`):** per entry timeframe, trend_lookback
  {50, 100, 200} x breakout_bars (H1 {24, 48, 96}; H4 {6, 12, 24}) x atr_mult {2, 3, 4}. That is
  27 points per timeframe, 54 in total.
- **Add-ons (budgeted):** news filter (Phase 4 definition), Friday cutoff. The cutoff hour is fixed
  here at **12:00 New York**: no new entries after Friday 12:00 NY, so a new position always has
  at least 5 hours before the weekend. Open positions are not closed.
- **Continuous runs, sliced:** each of the 54 grid configurations is run once, continuously over
  2010-2024, in research mode with full costs. The IS score for a window comes from that run's
  **daily mark-to-market equity returns** (17:00 NY sampling, as in `daily_equity`) **inside the
  IS dates only**. This is the key to avoiding leakage:
  - Daily marks inside the IS period use only prices up to that day. A trade opened near the end
    of the IS period counts only for its marked moves up to the last IS day; its later outcome
    (in the OOS year) never enters the score.
  - Trade-based measures (expectancy, profit factor) would need closed trades, and trades open at
    the IS end close using OOS-year prices. That is why they are **not** used for selection.
  - Trade **counts** (entries inside the IS dates) are used only for the eligibility floor. A
    count is not an outcome.
- Each run starts with A$5,000 in research mode (fractional 0.5% risk). Daily returns are
  percentages, so the starting level does not matter.

## 3. Parameter selection per window: neighbourhood-smoothed Sharpe

For each window and each timeframe separately:

1. **Base score:** S(p) = annualised Sharpe of daily IS returns of grid point p
   (mean / standard deviation x sqrt(260), net of all costs, risk-free rate 0).
2. **Eligibility:** p is eligible only if it made **at least 100 entries in the IS period and at
   least 10 on every instrument**. On a full 4-year window that is about 25 a year across the
   portfolio and 2.5 per instrument a year. Window 1 (about 3.2 years) uses the same floor.
   Ineligible points cannot be selected. As neighbours they contribute **S = 0**, meaning no
   evidence. That is conservative: a plateau next to sparse configurations is pulled down.
3. **Smoothed score:** score(p) = 0.5 x S(p) + 0.5 x mean of S over p's grid neighbours.
   Neighbours are the points one step away along a single axis (face neighbours, within the same
   timeframe): 6 for the centre, 3 to 5 on the faces, edges and corners.
4. **Pick:** the eligible point with the highest score across **both timeframes**. Ties, in
   order: higher S(p), then the lower total grid-index distance from the grid centre, then H1
   before H4.
5. **No eligible point (amendment 2026-12-18, user-approved, still blind):** If no grid point meets the 100/10 minimum-trades floor in a window, that OOS year makes no new entries and is recorded as a flat year; positions already open at the start of the year are still managed and closed under their own configuration. A flat year has no IS return, so it is left out of the WFE denominator's mean but stays in the OOS return; the random benchmark draws no entries for it.
6. There is **no stand-aside rule**. The pick is traded in the OOS year even if its score is
   negative. Choosing whether to trade at all from IS performance would be an extra
   market-timing rule that was never registered.

**Why this metric:**
- **Sharpe of daily returns** is the only common measure that is free of leakage (§2), uses the
  whole portfolio (correlations, holding time, exposure) and matches the deflated-Sharpe
  criterion. It rewards evidence, not just edge size, because more independent trading days
  shrink the noise.
- **The 50/50 split** gives a configuration's own result and its neighbourhood equal weight.
  A lone peak whose neighbours are flat scores about half its peak. A plateau scores about its
  level. With only 27 points per timeframe, a plain average of the point and its neighbours
  would give the centre's own result a weight of only 1/7. That would be smoothing, not
  selection.
- **The floor** stops a configuration with a handful of lucky trades from being picked, and
  keeps each window's pick in line with criterion 1 (at least 30 OOS trades per instrument over
  11 years).
- **The 4-year Sharpe is noisy** (standard error about 0.5). The smoothing and the floor exist
  because of that. Nothing in this rule uses OOS data.

## 4. Timeframe, news filter and Friday cutoff inside each window

All of these are decided from that window's IS data only, in a fixed order:

1. **Timeframe and parameters:** the §3 pick over all 54 points, with both add-ons off. So H1 vs
   H4 is decided by the same smoothed score, window by window.
2. **Add-ons, on the picked configuration only:** two extra continuous runs, pick + news filter
   and pick + Friday cutoff. Each is scored with the unsmoothed IS Sharpe of the same window (an
   add-on run exists only for the picked point, so it has no neighbours).
   - An add-on is adopted only if **both** hold: it raises IS Sharpe by at least **+0.10** over
     the pick without it, **and** the improvement is positive in at least **3 of the 4** IS
     calendar years (each year's Sharpe of daily returns, add-on vs without; window 1 counts
     its partial first year as one of its 4). It must also still meet the floor.
   - If both qualify, only the one with the larger gain is adopted. At most one add-on per window.
   - Reasons: fewer rules are preferred. The two add-on runs differ from the base run in only a
     few percent of trades, so their paired difference is far less noisy than the 0.5 standard
     error of a single 4-year Sharpe. 0.10 is a deliberate bias towards "off". The 3-of-4-years
     condition (user amendment) stops one lucky year from carrying the decision. Allowing only
     one add-on keeps the variant count bounded (§8).
3. **Applied in the OOS year:** new entries dated in OOS year Y use window Y's final
   configuration (timeframe, parameters, add-on). That year's IS data are 4 years older than Y
   and end before it, so no window ever uses data that is OOS for itself or for a later
   window's decision. An add-on run for a pick from an earlier window reuses that continuous
   run (sliced again); it is never refitted.

## 5. The OOS run (stitched, one account)

- **One continuous account, 2014-01-01 to 2024-12-31,** in research mode with full costs. Risk
  limits work across instruments as in Phases 3-4.
- **Switching at year boundaries:** new entries dated in year Y use window Y's configuration.
  Positions opened earlier keep being managed by their own configuration (stop, trail,
  timeframe), even after the year changes.
- **End of data:** all positions are closed at the last research bar (2024-12-31 close) as
  END_OF_DATA. No holdout price is ever read.
- **Criteria** (SUCCESS_CRITERIA §2-3) are computed on this run: trades, profit factor, max
  drawdown, Monte Carlo (10,000 runs, 10% skips), breadth by instrument and regime, deflated
  Sharpe, random-entry benchmark and walk-forward efficiency.
- **Walk-forward efficiency** = annualised net return of the stitched OOS run divided by the mean
  of the 11 picks' annualised net IS returns (each pick on its own window's IS dates). If that
  mean is 0 or below, the criterion fails.
- **Cost stress (criterion 5):** the same 11 window configurations, OOS run again with total
  costs x1.5 (pass/fail) and x2.0 (reported). The picks are **not** redone under stressed
  costs. The question is whether the strategy as selected survives costs we underestimated.
- **Deflated Sharpe:**
  - N = every variant in the experiment log at the time, including Phase 3-4 runs and the two
    off-grid H4 variants.
  - The Sharpe variance across trials is taken from each logged variant's continuous-run daily
    Sharpe over 2014-2024. Variants without a continuous run (the off-grid H4 ones) get one.
    That is a run, not a new variant.
- **Realistic mode:** the same stitched run, rerun for the report only. It shows trades skipped
  for min lot or margin, and the account size needed per instrument (gold especially).
- **Sensitivity heatmaps** (report): for each timeframe, the 2014-2024 Sharpe of every grid point
  from its continuous run, plus a map of which point each window picked. These show whether
  the edge sits on a plateau. They are context only; the selection is §3.

## 6. Benchmarks (reported; only the random benchmark is a criterion)

- **Random entries (criterion 7), 1,000 runs, fixed seed:**
  - For each OOS year Y and instrument, draw K entry times uniformly, without replacement, from
    the bar closes where the strategy could have entered that year. K is the strategy's executed
    entries on that instrument in year Y. Eligible bars use window Y's timeframe, a next bar
    with a finite spread, outside the news blackout if window Y adopted the news filter, and
    before the Friday cutoff if it adopted that.
  - Direction is 50/50.
  - Each random entry is simulated as its own trade with window Y's exit rule (atr_mult x ATR
    initial stop and the chandelier trail), the same costs and the same R definition.
  - Risk limits are not applied, because expectancy in R per trade does not depend on size.
  - The benchmark statistic is each run's mean R per trade. The strategy's OOS expectancy must
    beat the 95th percentile of the 1,000 runs.
- **Moving-average crossover (fixed now):**
  - On D1 closes, SMA 50 vs SMA 200. Long while SMA 50 > SMA 200, short while below. Only the
    new direction is entered, at the next D1 open after a cross.
  - Initial stop 3 x ATR(14, D1) for sizing at 0.5% risk. Exit on the opposite cross (reversing)
    or the stop. After a stop, stay flat until the next cross.
  - Same instruments, costs, swap, risk limits and research mode, on 2014-2024 OOS dates. No
    parameter is chosen from results. Its trade count is reported alongside its results
    (user amendment: a slow crossover trades rarely, so its figures are noisy).
- **Buy-and-hold gold:** long XAUUSD from the first bar of 2014 to the last bar of 2024, at a
  constant 1x notional (unleveraged), in AUD, with entry and exit spread and historical swap.
  It reports return, CAGR, volatility, Sharpe and max drawdown.

## 7. Order of work and what "unblinding" means

1. Approve this protocol (frozen from then on).
2. Build the validation code, still blind: grid runner (multiprocessing), window selection, the
   stitched OOS engine with year-switching configurations, Monte Carlo, random benchmark, MA
   crossover, buy-and-hold, regimes, deflated Sharpe, walk-forward efficiency, heatmaps, and
   one HTML report. Each part gets tests on synthetic data (including the H1-timeline H4 test
   in §1 and a test that no IS score changes when OOS-year prices are scrambled).
3. gate-reviewer (opus) on the validation code. Approved in advance by the user; fixes with
   regression tests.
4. **Unblinding** happens when the user sets `research.blind_until_phase5: false` in a session.
   The full pipeline then runs **once**, end to end, and the user sees everything at the same
   time:
   - the criteria scorecard (8 criteria, pass/fail with values);
   - every per-window pick and add-on decision with its IS scores;
   - the brief's metrics (CAGR, Sharpe, Sortino, Calmar, max drawdown and its duration, profit
     factor, win rate, average win/loss, expectancy in R, trades, exposure, longest losing
     streak, monthly returns, equity and drawdown charts);
   - walk-forward efficiency, the Monte Carlo distribution, regimes, cost stress, benchmarks,
     deflated Sharpe with N, heatmaps and realistic mode.

   No partial results are shown along the way, and nothing is adjusted after seeing them. The
   sanity tripwire applies: an OOS Sharpe above 2, a very smooth equity curve or an implausible
   win rate means a bug hunt **before** any verdict.
5. Write the OOS verdict in `docs/GO_NO_GO.md`.
6. **Holdout:** opened once, only after an OOS GO, after the holdout blockers are cleared, and
   only with the user's explicit approval. A 12th window applies the same rule once more: IS
   2021-2024 picks the configuration (§3-4), which is run on 2025-01-01 to 2026-11-30 and judged
   by SUCCESS_CRITERIA §4. Its two add-on runs count toward §8. If the OOS result is NO-GO, the holdout
   is not opened; it stays unused for any future hypothesis.

## 8. Variant budget

At this point 6 variants are logged. The full grid adds 52 new variants (the two centre points
are already logged), making 58. Add-on runs add at most 2 per distinct picked configuration.
Worst case: all 12 windows (11 OOS plus the holdout window) pick different points, adding 24
and giving 82.

**Budget raised from 80 to 90 on 2026-12-18 (user decision, before any results; recorded in
`docs/HYPOTHESES.md` and the SUCCESS_CRITERIA changelog).** The walk-forward add-on tests can add up to 24 variants (2 per window, 12 windows including the holdout window); worst case 82. Budget raised to 90 before any results exist. The deflated Sharpe uses the true trial count regardless. No further budget changes after
this. If a fix forces a strategy-logic change, it draws from the reserve and is justified in
`docs/HYPOTHESES.md` before the runs.

## 9. Commitments (to approve before unblinding)

- **On GO** (all 8 OOS criteria pass, and then the holdout passes):
  - Move to Phase 5b/6 on the **Fusion demo account only**: Pine visual layer, execution,
    Telegram, guardian EA.
  - No live account and no live order code without the user's explicit approval in that
    session (CLAUDE.md).
  - Demo-forward trading runs on data after 2026-11-30, and its results are compared with the
    backtest's expectations.
  - An INCONCLUSIVE holdout (fewer than 40 trades) is not a pass. Demo-forward trading may still
    start, but the verdict stays flagged until enough demo trades exist.
- **On NO-GO** (any OOS criterion fails, or the holdout fails):
  - Record the lessons in `docs/GO_NO_GO.md`: which criteria failed and by how much, and what the
    heatmaps, regimes and benchmarks say about why. The H1 hypothesis is **not** re-tuned, its
    grid is not extended and its rules are not changed to rescue it.
  - Then decide with the user whether a parked hypothesis (H2 mean reversion, H3 session breakout)
    is worth testing within the **remaining** variant budget (90 minus those used; after the
    Phase 5 run, 80 of 90 are used and 10 remain). That
    hypothesis gets its own pre-registered grid that fits the remainder, the same protocol, the
    same criteria, and a DSR that counts every trial so far.
  - No new budget is created after the fact. If nothing fits or nothing is promising, the
    documented "no edge found" is the result.
  - The holdout stays unopened unless a later hypothesis reaches an OOS GO.

## Changelog

All entries made while blind (no performance figure existed for anyone).

- 2026-12-18: frozen, user-approved with amendments (add-on 3-of-4-years rule, MA trade count,
  budget 80 to 90).
- 2026-12-18 (amendment, user-approved): §3 item 5, window with no eligible grid point. If no grid point meets the 100/10 minimum-trades floor in a window, that OOS year makes no new entries and is recorded as a flat year; positions already open at the start of the year are still managed and closed under their own configuration. A flat year has no IS return, so it is left out of the WFE denominator's mean but stays in the OOS return; the random benchmark draws no entries for it.
- 2026-12-19 (after unblinding; wording fix only, user-requested; no rule, threshold or
  procedure changed): §9 said "80 minus those used", left over from before the budget was
  raised to 90 on 2026-12-18. Corrected to 90; the experiment log holds 80 distinct variants
  after the Phase 5 run, so 10 remain.
