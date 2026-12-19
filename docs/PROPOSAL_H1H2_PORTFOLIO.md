# Proposal (NOT PURSUED): trend + mean-reversion portfolio test

> **NOT PURSUED (user decision, 2026-12-19).** Reason: the proposal's own arithmetic (§0) shows
> that the combination would need an out-of-sample Sharpe of about 0.9 for the deflated Sharpe
> to pass, so H2 alone would need about 0.85–1.0 after costs. That makes a GO very unlikely, and
> the test would use the whole remaining variant budget (90/90). Kept as a record only. Nothing
> in it was coded or run; no H2 variant was logged. See `docs/GO_NO_GO.md`.

Status: **draft for user review, 2026-12-19.** Nothing here is approved, coded or run.
Written after the Phase 5 H1 NO-GO (`reports/phase5/20261219T035732/`). Once approved, it is
frozen like `docs/VALIDATION_PROTOCOL.md` **before** any H2 code produces a result.

Name: the user called this "Phase 5b". In CLAUDE.md and the brief, Phase 5b already means the
Pine visual layer (post-GO). This draft uses **Phase 5R** (second research test) to avoid the
clash. Rename at approval if preferred.

## 0. What this test is, and what it can't be

- **The question:** does an equal-risk portfolio of H1 (frozen) and H2 (pre-registered in Phase
  1, untested) pass the same 8 frozen criteria out-of-sample?
- **H1 has already been seen.** Its 54 continuous runs and its 2014–2024 heatmaps are known.
  Only H2 and the interaction are genuinely new information. The H1 half of the portfolio is
  partly a re-slice of seen data. That is the main reason why everything below is fixed before
  any H2 result, and why the verdict is on the combination only (§5).
- **The portfolio idea predates the results in one respect.** HYPOTHESES.md (2026-12-05) says
  H2's "returns should be negatively correlated with H1". **The 3y/2y windows, however, were
  chosen after H1's NO-GO.** That is a forking-path risk, and it is recorded here honestly.
- **The bar is high (rough arithmetic, not a criterion).** Deflated Sharpe ≥ 0.95 with about 90
  trials and about 12 years of daily data needs an annualised OOS Sharpe of roughly **0.9**.
  H1 delivered 0.24.
  - If H1 and H2 have equal volatility and are uncorrelated, H2 alone would need a Sharpe of
    about **1.0** after costs.
  - At a correlation of −0.3, H2 would need about 0.85.
  - Profit factor > 1.25 on the combination, with H1 at 1.04, needs H2 at roughly 1.4–1.5.
  - Phase 1 rated H2 as the most cost-sensitive hypothesis. The prior odds of a GO are low.
    A documented NO-GO remains a valid outcome.

## 1. H1: frozen, unchanged

Same rules, grid (54 points), selection rule (neighbourhood-smoothed IS Sharpe, ties, no
stand-aside, flat-window rule) and add-on rule (news filter or Friday cutoff, at most one).
There is no retuning and there are no new filters.

The 3y/2y windows (§4) force three mechanical translations. None of them uses results:

| Frozen (4y IS) | 5R (3y IS) | Why |
|---|---|---|
| Floor 100 entries total / 10 per instrument | **75 / 8** | Same rate per IS year (25 and 2.5 a year), rounded up |
| Add-on positive in ≥ 3 of 4 IS years | **≥ 2 of 3** | The nearest majority rule for 3 years |
| Config switches each OOS year | **switches each 2-year OOS window** | Follows from the window length |

**Add-on budget contingency (new, mechanical):**
- An add-on run for a 5R pick reuses the logged variant if one exists (22 are logged).
- New add-on variants draw from the 3 contingency slots (§2), in window order (W1…W6, then the
  holdout window), news before Friday.
- Once the slots are used up, an untested add-on is treated as **off**. This matches the
  protocol's stated bias towards "off" and keeps the budget fixed.

## 2. H2: built from its Phase 1 definition

Phase 1 text (HYPOTHESES.md, 2026-12-05):
- Regime gate: trade only when the D1 efficiency ratio is low, using a fixed threshold.
- Entry: an H1 close more than `stretch` × ATR away from its `ma_len` EMA; fade it at the next
  open.
- Exit: price touches the EMA (target), a 3×ATR stop, or a 24-bar time stop.

The sketch leaves some details open. Each choice below is fixed now, with its reason:

| # | Gap in the sketch | Proposed fix | Justification (no results used) |
|---|---|---|---|
| 1 | ER lookback and threshold not given | **ER(20) on closed D1 bars < 0.19**, fixed and not tuned | 0.19 ≈ 0.845/√20, the median ER of a driftless random walk over 20 steps. "Ranging" then means "less directional than a random walk". It is scale-free, so it is the same for gold and FX. 20 days rather than 60 because the stated failure mode is "regime transitions the gate detects too late". A full-sample percentile (like the regime labels) can't be used in a strategy: that would be lookahead. |
| 2 | ATR period | **ATR(14) on H1**, the same `atr_period` as H1 | Consistency; it is not a new choice |
| 3 | "Touches the EMA" with a moving EMA | Target = the EMA value at the last closed H1 bar, updated each bar. It fills as a take-profit at that level. The stop is checked before the target. | It is the only causal version. Stop-first is the engine's worst-case convention. |
| 4 | Time stop timing | Exit at the next open after the 24th H1 bar held, using the existing `exit_at` mechanism | Same next-open fill convention as every other signal exit |
| 5 | Re-entry while still stretched | A new entry needs a **new** stretch: the close must return inside the band before another fade can trigger | Otherwise a time stop or stop-out in a persistent move would immediately re-enter the same move. That would turn a 24-bar trade into an open-ended hold. H1's entry is also an event (a new breakout), not a state. |
| 6 | Timeframe | **H1 entries only**, no H4 comparison | The sketch is H1-only. H4 would double the grid and the budget doesn't allow it. |
| 7 | Add-ons | **None** (no news filter, no Friday cutoff) | Not in the H2 definition, and the user asked for no new filters. The cost model still widens spreads around news. |

**Grid (6 variants):** `stretch` ∈ {1.5, 2.0, 2.5} × `ma_len` ∈ {20, 50} H1 bars.
- **Stretch values:** with a 3×ATR stop, a target `stretch` ATR away gives a planned win of about
  0.5, 0.67 and 0.83R at entry. That brackets Phase 1's pre-registered expectation ("average win
  0.5–0.8R").
- **EMA lengths:** EMA 20 and 50 on H1 are about 1 and 2 trading days. Both fit inside the
  24-bar time stop.
- **Selection:** the same smoothed-Sharpe rule, with face neighbours on the 3×2 grid (2–3 each)
  and the same floor and ties.

**Variant budget (fixed 90; 80 used):**

| Item | Variants |
|---|---|
| H2 grid | 6 |
| Combination procedure (counted, as requested) | 1 |
| H1 add-on contingency (§1) | 3 |
| **Total** | **10 → 90/90** |

Standalone H1-only and H2-only stitched runs use logged configurations, so they are runs, not
variants, exactly as the Phase 5 stitched run was. Nothing is left in reserve, so a strategy-logic
bug fix found later would have no slot. A smaller alternative is `ma_len` fixed at 20 with a
3-point stretch grid: 3 + 1 = 4 variants, leaving 6 spare. **Recommendation: the 6-point grid.**
It is the minimum that tests both stated parameters.

## 3. Combination rule (fixed now)

- **Sizing:** each sleeve risks **0.5% of current equity per trade**, the same as now. Research
  mode is defined as exactly 0.5% risk (SUCCESS_CRITERIA §1), and the Monte Carlo recompounds at
  0.5%. Half-size sleeves would break both definitions. Equal risk allocation therefore means
  equal risk per trade and equal access to the shared limits.
- **Shared account limits, unchanged:**
  - daily loss of 2% of start-of-day equity;
  - **max 3 open positions in total**;
  - 1.0% net exposure per currency;
  - fixed instrument priority.
- **Fair-access cap (new):** at most **2** of the 3 slots per sleeve. Without it, H1 (in the
  market 70% of the time) would fill the slots first and starve H2, so "equal allocation" would
  not be true. The cap is a fixed number, set before any H2 result.
- **One position per instrument across both sleeves.** This is the engine's existing
  DUPLICATE_SIGNAL rule, applied account-wide:
  - *Signal opposite to an open position from the other sleeve:* skipped, with reason code
    `CONFLICT_OPPOSITE`. The open position is **not** closed. Opposite hedged legs would net to
    almost nothing while paying double costs.
  - *Same direction as an open position:* skipped as DUPLICATE_SIGNAL (no doubling up).
  - *Opposite signals on the same bar:* **both are skipped** (`CONFLICT_OPPOSITE`). The two
    hypotheses disagree, so the account stands aside.
  - *Same-direction signals on the same bar:* one position, attributed to **H1**, the incumbent
    hypothesis. This is fixed and not chosen by results.
- **Independent selection:** each window picks H1's configuration from H1's grid and H2's from
  H2's grid, each by its own IS score. Picking the pair jointly ("which combination looked best
  together") would be a hidden extra search, so it is not allowed.
- **Every skipped signal gets a DecisionRecord** with its reason code. Skip counts by reason are
  reported.

## 4. Walk-forward windows: 3y IS / 2y OOS (40% OOS per window)

Calendar years, UTC. The common warm-up end is set by the slowest indicator across both grids:
the D1 EMA 200, about October 2010, as before.

| Window | IS | OOS |
|---|---|---|
| W1 | warm-up end (~Oct 2010) – 2012-12-31 (≈ 2.2 y) | 2013-01-01 – 2014-12-31 |
| W2 | 2012 – 2014 | 2015 – 2016 |
| W3 | 2014 – 2016 | 2017 – 2018 |
| W4 | 2016 – 2018 | 2019 – 2020 |
| W5 | 2018 – 2020 | 2021 – 2022 |
| W6 | 2020 – 2022 | 2023 – 2024 |
| Holdout (only after an OOS GO) | 2022 – 2024 | 2025-01-01 – 2026-11-30 |

- The stitched OOS sample is 2013–2024 (12 years, 6 windows) in one continuous account.
  Positions opened before a switch keep their own configuration.
- W1's IS is short (about 2.2 years). It uses the same 75/8 floor, as the frozen protocol did
  for its short window 1.
- The alternative is to start OOS in 2014 (W1 IS of about 3.2 years). That leaves 2024 as a
  half window or forces an overlap. **Recommendation: the 2013 start shown above.**

## 5. Criteria, deflated Sharpe, benchmarks, breakdowns

- **Verdict: the same 8 criteria and thresholds** (SUCCESS_CRITERIA §2–3), judged on the
  **combination** in research mode. This is the only pass/fail test.
  - H2-only or H1-only passing on its own does **not** count. Choosing the best of three after
    the fact would be three tests.
- **Deflated Sharpe:** N = every distinct variant in the log at the time (80 now, up to 90). This
  includes the benchmark and smoke entries, as before. The trial Sharpe variance comes from every
  logged variant's continuous-run daily Sharpe over 2013–2024: the H1 grid and add-ons plus the H2
  grid.
- **Walk-forward efficiency:** the combination's annualised OOS return divided by the mean of
  each window's IS annualised return for the combination. That IS return is the equal-risk
  combined daily IS returns of the two picks. A flat window is excluded, as before.
- **Random entries (criterion 7):** done per sleeve. For each window, instrument and sleeve,
  draw K entries from that sleeve's eligible bars and simulate them with that sleeve's exit rule.
  The statistic is the pooled mean R per trade across both sleeves, compared with the
  combination's expectancy.
- **Benchmarks (reported):** the 50/200 crossover (same fixed rule), buy-and-hold gold in both
  versions (CFD with swap; investor with no swap and a 0.4%/yr fee), all on 2013–2024.
  Cost stress at ×1.5 (criterion) and ×2 (reported) reuses the picks. Realistic mode reports skips
  and account size per instrument and per sleeve.
- **Smoothing breakdown (reported):**
  - (a) sleeve attribution inside the combined account (trades, PF, expectancy and R
    contribution per sleeve);
  - (b) standalone stitched runs of H1-only and H2-only with the same picks, each with the full
    metric set;
  - (c) the correlation of daily returns between H1 and H2, overall and in each regime;
  - (d) volatility, max drawdown, MC p95 drawdown and Sharpe for combined vs each sleeve, plus
    conflict skips by type.
  - This answers "did combining actually smooth returns?" directly.
- **Tripwires:** as before (Sharpe > 2, win rate > 65%, log-equity R² > 0.98). H2's expected win
  rate is 55–70%, so the 65% tripwire may fire for H2-only. That triggers a bug hunt on H2,
  as designed. It is applied to the combination and to each sleeve.
- **Order of work:**
  1. Approve and freeze this document.
  2. Build H2 and the combination code, blind (`research.blind_until_phase5` goes back to
     `true`; the user flips it). Synthetic tests include conflict handling and the per-sleeve cap.
  3. gate-reviewer before unblinding.
  4. One run that produces everything at once.
  5. Verdict.

## 6. Holdout

2025-01-01 – 2026-11-30 stays reserved. It is opened once, only after a 5R OOS GO, only after
the three holdout blockers are cleared, and only with explicit approval. The holdout window
(IS 2022–2024) picks both sleeves by the same rules and is judged by SUCCESS_CRITERIA §4.
If 5R is NO-GO, the holdout stays unopened.

## 7. Diagnostic only: H1 alone with 3y/2y windows

- **What it is:** §5(b)'s standalone H1-only stitched run, produced in the same single run. It
  adds no variants beyond the shared add-on contingency.
- **What it can say:**
  - If it also fails, the NO-GO is robust to the walk-forward design.
  - If it passes some criteria that failed under 4y/1y, the verdict was sensitive to window
    choice. That would itself be a warning sign about fragility.
- **What it can never do:** change the H1 verdict. **H1's NO-GO stands whatever this diagnostic
  shows.** A second window design tried after a failure is exactly the kind of search the
  deflated Sharpe penalises. It is never used to select or re-tune H1.

## 8. Not in scope

No H3, no new instruments, no changes to costs, the risk limits (other than the fair-access cap)
or the criteria, no Pine work and no execution code.
