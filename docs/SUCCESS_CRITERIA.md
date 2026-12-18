# Success criteria (Phase 0) — FROZEN

**Status:** agreed 2026-12-05, before any data was loaded or any backtest was run.
**Rule:** these thresholds do not change after results are seen. Any amendment must be made
*before* the first backtest result exists, recorded in the changelog at the bottom with a reason,
and committed. After the first result is logged, this file is read-only.

A strategy gets a **GO** only if **every** criterion below passes. One failure means **NO-GO**.
"Nearly passed" is a no-go. That is the point of fixing the bar in advance.

---

## 1. What the criteria are measured on

| Term | Definition |
|---|---|
| **Research mode** | Fractional position sizing: risk exactly 0.5% of current equity per trade, no min-lot or lot-step rounding. Every signal is taken (subject to the strategy's own risk limits). All costs included. **All pass/fail criteria are judged in research mode.** |
| **Realistic mode** | A$5,000 starting equity, 0.5% risk, real lot step, min lot and margin from the broker's symbol specs. Sizes are rounded **down**. If the min lot would risk more than 0.5%, the trade is **skipped**, never rounded up. Reported alongside research mode for every metric, but not used for pass/fail. Its job is to show whether A$5k is a viable account size. For every instrument (especially XAUUSD), it reports the **number and % of trades skipped** for min-lot/margin reasons, and the **account size needed** to take them at 0.5% risk (min-lot risk in AUD ÷ 0.005; median and 90th percentile across signals). |
| **OOS (out-of-sample)** | The concatenated out-of-sample segments of the walk-forward analysis. Parameters for each segment are chosen only from the data before it. Excludes the final holdout. |
| **Holdout** | **2025-01-01 00:00 UTC to 2026-11-30 23:59 UTC** (fixed in Phase 2, 2026-12-17, before any backtest). Enforced in code by the data loader's holdout guard. It is used **once**, at the end, after explicit approval (see §4). Data after 2026-11-30 is reserved for demo-forward testing and is not used in research. |
| **Net of all costs** | Time-varying spread (by session/hour-of-week plus widening around high-impact news), commission (Fusion Zero A$4.50 round turn per standard lot, i.e. A$2.25 per side), slippage, swap including the triple-swap day, and weekend gaps filled at the gap price. Everything converted to AUD at the then-prevailing rate. |
| **Primary cost model** | Fusion Markets Zero. Pepperstone Razor results are reported for comparison. |
| **Instrument set** | **EURUSD, GBPUSD, USDJPY, XAUUSD, AUDUSD** (fixed at the end of Phase 2, 2026-12-17, **before** any backtest). WTI was dropped for inadequate history; AUDUSD was added (see changelog). Dropping an instrument after seeing its results is not allowed. |
| **R** | The initial risk of a trade (entry to initial stop, in AUD, including entry costs). |

## 2. Criteria (all must pass, research mode, OOS)

| # | Criterion | Threshold |
|---|---|---|
| 1 | Trade count | ≥ 200 OOS trades in total **and** ≥ 30 OOS trades on every instrument in the set |
| 2 | Profit factor | > 1.25, net of all costs |
| 3 | Drawdown | Max OOS drawdown < 15% **and** Monte Carlo 95th-percentile max drawdown < 25% |
| 4 | Breadth | Positive net expectancy on ≥ 60% of instruments (rounded up: 3 of 4, or 3 of 5) **and** in ≥ 3 of the 5 regimes in §3 |
| 5 | Cost robustness | Profit factor > 1.0 with **total costs** (spread + commission + slippage) at **+50%**. The +100% result is reported, but not pass/fail. |
| 6 | Multiple testing | Deflated Sharpe ratio probability ≥ 0.95, where the number of trials is **every variant in the experiment log** (all hypotheses, timeframes and parameter sets, including failed and abandoned ones) |
| 7 | Beats random | OOS expectancy (R per trade) exceeds the 95th percentile of 1,000 random-entry runs that use the same instruments, the same number of entries per instrument, and the same exit rules, sizing and costs |
| 8 | Walk-forward efficiency | WFE ≥ 0.5 |

## 3. Measurement definitions

These are fixed with the thresholds, so the method can't be tuned after the fact either.

- **Max drawdown:** the largest peak-to-trough fall of the closed-trade and marked-to-market
  equity curve, sampled at bar close, as a % of the peak.
- **Monte Carlo:** 10,000 simulations. Each one randomly permutes the order of the OOS trade
  R-multiples, independently skips each trade with probability 10%, and recompounds at 0.5% risk.
  The criterion is the 95th percentile of max drawdown across simulations.
- **Profit factor:** gross AUD profit of winning trades ÷ gross AUD loss of losing trades,
  after costs.
- **Expectancy:** mean net R per trade.
- **Regimes (5):** each OOS trade is assigned by its entry date.
  1. *Trending*: the instrument's 60-day D1 Kaufman efficiency ratio is in the top third of its
     own full-sample distribution.
  2. *Ranging*: the same ratio is in the bottom third.
  3. *High volatility*: 60-day D1 ATR/price is in the top fifth of its own distribution.
  4. *COVID shock*: **2020-02-17 00:00 UTC to 2020-06-30 23:59 UTC**. It starts the week before
     the 24 Feb 2020 cross-asset sell-off and ends once FX volatility had largely normalised at
     the end of Q2 2020.
  5. *2022 rate-hike cycle*: **2022-03-01 00:00 UTC to 2022-12-31 23:59 UTC**. It covers the
     Fed's first hike (16 Mar 2022) through the 75 bp hikes to December 2022, plus the RBA (from
     May) and the BoE/ECB cycles over the same span.

  Regimes may overlap; a trade can count in more than one. Classifying with full-sample
  percentiles is acceptable because it is only a label for reporting and is never used by the
  strategy. Trades are **pooled across all instruments** within each regime. A regime with fewer
  than 20 pooled OOS trades counts as **not passing**. Per-instrument regime breakdowns are reported
  for information only.
- **Cost stress:** total trading costs (spread + commission + slippage) are multiplied by 1.5
  (and by 2.0 for the reported figure). Swap stays at actual rates.
- **Deflated Sharpe ratio** (Bailey & López de Prado, 2014): computed on daily OOS returns.
  It uses the candidate's skewness and kurtosis, the trial count N from the experiment log, and
  the variance of Sharpe ratios across logged trials.
- **Random-entry benchmark:** entry times are drawn uniformly at random from bars where the
  strategy would have been allowed to trade (same session and news filters). Direction is random
  with 50/50 odds. Exits, sizing and costs are identical to the strategy's.
- **Walk-forward efficiency:** annualised net OOS return ÷ annualised net IS return, aggregated
  over all walk-forward windows. If the IS return is ≤ 0, WFE fails.

## 4. Holdout

The holdout confirms or rejects; it does not tune. It is opened once, after explicit approval.

- **Minimum sample:** ≥ 40 holdout trades in total (research mode, pooled across instruments).
  With fewer than 40, the holdout result is **INCONCLUSIVE**. It is not counted as a pass, and it
  must be flagged prominently in `docs/GO_NO_GO.md`.
- **Pass:** ≥ 40 trades **and** holdout profit factor > 1.0 **and** holdout max drawdown ≤ the OOS
  Monte Carlo 95th-percentile max drawdown.
- **Fail:** ≥ 40 trades and either condition is missed. A holdout failure overrides an OOS pass,
  and the verdict becomes NO-GO.

## 5. Sanity tripwire (not a criterion)

An OOS Sharpe > 2, a very smooth equity curve, or a win rate far above what the strategy type
implies triggers a lookahead/bug investigation **before** any verdict.

## Changelog

- 2026-12-05: initial version, agreed before any data or results. The measurement definitions in
  §3 and the holdout condition in §4 were drafted by Claude for the user to confirm. They may only
  be amended before the first backtest result is logged.
- 2026-12-05 (amendment, still before any data or results; user-approved):
  - §3: definitions confirmed. Regime minimum is now pooled across instruments; exact
    COVID-2020 and 2022-hike windows fixed (COVID start moved to Mon 2020-02-17).
  - §4: the holdout condition is approved and gains a 40-trade minimum, with an INCONCLUSIVE outcome
    below it.
  - §1: realistic mode reports min-lot skips and the account size required, per instrument.
  - From this commit on, the whole file is frozen.
- 2026-12-17 (amendment at the end of Phase 2, before any backtest exists; user-approved). No
  backtest has been run and the experiment log is empty, so this is allowed under the rule at
  the top of this file:
  - §1 Holdout: dates fixed at 2025-01-01 00:00 UTC to 2026-11-30 23:59 UTC; data after that is
    reserved for demo-forward testing.
  - §1 Instrument set: fixed as EURUSD, GBPUSD, USDJPY, XAUUSD, AUDUSD. WTI dropped: HistData WTI
    ends 2023-12 and rolls differently from Fusion's XTIUSD, whose real H1 only starts 2020-07
    (`docs/DATA_FINDINGS.md` §4). AUDUSD added as a traded instrument, with the same full
    HistData history as the other pairs. Breadth (criterion 4) stays at 60%, i.e. 3 of 5.
    Criterion 1 now needs ≥ 30 OOS trades on AUDUSD too.
  - §2 criterion 5 and §3 cost stress: the +50%/+100% multipliers apply to **total** costs
    (spread + commission + slippage), not to spread and slippage alone. Reason: the Fusion demo
    quotes FX with bid = ask, and commission is the largest FX cost, so stressing only the
    spread would barely move the result. This makes the criterion **stricter**.
- 2026-12-17 (Phase 3 gate; user-approved). Procedural rule only: no threshold, definition or
  sample changes. Blind engine-check runs (`ENGINE_CHECK`) exist in the experiment log, but no
  performance figure from any run has been displayed or looked at:
  - **Blindness rule:** no performance figure (P&L, PF, expectancy, win rate, drawdown, Sharpe,
    CAGR, loss streaks) is shown for any run until the user approves the start of Phase 5.
    Enforced in code (`research.blind_until_phase5`; `--unblind` refused). Before Phase 5 only
    counts, skip reasons, costs and runtimes may be reported.
- 2026-12-18 (contamination note, Phase 3 close; no criteria changed): During Phase 3 engine checks, the AI agent saw a win-rate proxy for the base H1 variant. The user did not. No parameters, grids or rules were changed as a result. The first
  engine-check run also stored the maximum losing streak and shadow-pause count, also seen only
  by the agent. All these fields are redacted from `experiments/experiments.sqlite`; the six
  run folders in `reports/` were deleted. Details: `docs/PHASE3_GATE.md`.
- 2026-12-18 (Phase 5 protocol approval; user-approved; still blind, no performance figure
  exists; no threshold or definition changed): variant budget in `docs/HYPOTHESES.md` raised
  from 80 to 90. The walk-forward add-on tests can add up to 24 variants (2 per window, 12 windows including the holdout window); worst case 82. Budget raised to 90 before any results exist. The deflated Sharpe uses the true trial count regardless. Measurement procedure for these criteria: `docs/VALIDATION_PROTOCOL.md`
  (frozen 2026-12-18).
- 2026-12-18 (user-approved; still blind; no threshold or definition changed): measurement
  procedure gap closed in `docs/VALIDATION_PROTOCOL.md` §3. If no grid point meets the 100/10 minimum-trades floor in a window, that OOS year makes no new entries and is recorded as a flat year; positions already open at the start of the year are still managed and closed under their own configuration. A flat year has no IS return, so it is left out of the WFE denominator's mean but stays in the OOS return; the random benchmark draws no entries for it.
