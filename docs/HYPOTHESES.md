# Phase 1.2 — Strategy hypotheses

Three candidates follow. Each one states *why* an edge should exist, *when* it should fail, and how
often it trades. Writing this down before testing matters: a strategy with no plausible reason to
work that still backtests well is most likely an artefact of the search.

## Cost arithmetic first (why timeframe matters)

The cost per trade is roughly fixed in price terms. Approximate Fusion Zero EURUSD figures:
raw spread ~0.1–0.3 pip, commission A$4.50 per lot round turn ≈ 0.3 pip, slippage assumption
~0.2 pip, so about **0.6–0.8 pip** per round trip in quiet hours and several pips around news.

| Entry TF | Typical ATR (EURUSD) | 2×ATR stop | Cost as % of 1R |
|---|---|---|---|
| H1 | ~10–15 pips | ~25 pips | ~3% |
| H4 | ~25–35 pips | ~60 pips | ~1.2% |

A system with a true edge of +0.10R per trade loses about a third of it to costs on H1, but much
less on H4. That is why H4 is run as a comparison. The figures are placeholders until Phase 2
measures real spreads.

---

## H1 — Trend-following breakout (lead candidate)

**Rule sketch (3 parameters):**
- D1 filter: trade long only if the D1 close is above its `trend_lookback`-day EMA, and short only
  if it is below. Only fully closed D1 bars are used.
- Entry: an H1 (or H4) bar closes beyond the highest high or lowest low of the previous
  `breakout_bars` bars, in the filter's direction. Fill at the next bar's open.
- Exit: initial stop at `atr_mult` × ATR from entry, then a chandelier trailing stop at the same
  multiple. No take-profit: winners run.

**Why the edge should exist:**
- *Behavioural:* under-reaction to new information (anchoring, slow diffusion), followed by
  herding once a move is visible.
- *Structural:* central bank policy cycles last for months. Hedgers and real-money flows are
  price-insensitive and persistent.
- *Risk premium:* trend followers are paid for absorbing frequent small losses (whipsaw) and
  for providing "crisis alpha". Time-series momentum is one of the best-documented anomalies
  across asset classes (Moskowitz, Ooi & Pedersen 2012; Hurst, Ooi & Pedersen's century-long
  study).

**Scepticism:**
- The published evidence is at *monthly* horizons across *dozens* of markets. Four or five
  correlated instruments on H1 is a much thinner version of it.
- FX trend following had a weak decade after about 2010.
- EURUSD and GBPUSD are partly the same bet (short USD), so they add less independent evidence
  than two separate instruments would.

**When it should fail:** range-bound, low-volatility years; sharp V-reversals (e.g. intervention,
surprise policy pivots); choppy markets around news.

**Expected profile:** win rate 30–40%, average win 2–3R. Roughly 2–5 trades per instrument per
month on H1 and about half that on H4, so ~100–250 trades a year across the set. That comfortably
clears the 200-trade OOS minimum.

## H2 — Volatility-stretched mean reversion (alternative 1)

**Rule sketch (3 parameters):**
- Regime gate: trade only when the D1 efficiency ratio is low (ranging), using a fixed threshold.
- Entry: an H1 close more than `stretch` × ATR away from its `ma_len` EMA. Fade the move, filling at
  the next open.
- Exit: price touches the EMA (target), a 3×ATR stop, or a 24-bar time stop.

**Why the edge should exist:**
- *Structural (liquidity provision):* short-term overshoots happen when impatient order flow
  hits thin books. Whoever absorbs that flow is paid a premium when the price recovers.
- *Behavioural:* over-reaction to noise in quiet sessions.

**Scepticism:**
- The targets are small, so **costs eat a large share of each win**. This hypothesis will be the
  most sensitive to the time-varying spread model and the +50% cost stress.
- A high win rate with small wins hides a fat left tail: one trend day can wipe out weeks of
  gains.

**When it should fail:** trending regimes, news shocks, and regime transitions the gate detects
too late.

**Expected profile:** win rate 55–70%, average win 0.5–0.8R. Roughly 4–10 trades per instrument
per month. Its returns should be negatively correlated with H1, which is useful information even
if it fails on its own.

## H3 — Asian-range / London-open breakout (alternative 2)

**Rule sketch (2 parameters):**
- Define the Asian-session range (e.g. 00:00–07:00 UTC; the exact window is fixed in config before
  testing).
- Entry: a break of the range during the first `window_hours` of London. Stop at the other side of
  the range, or at `atr_cap` × ATR if that is tighter.
- Exit: end of the New York session (intraday, so no swap and no weekend risk).

**Why the edge should exist:**
- *Structural:* liquidity and information arrive at the London open. Overnight order books get
  executed, and European data releases land then.
- The edge is time-of-day based, not price-pattern based, so it is easy to reason about.

**Scepticism:** this is one of the most widely publicised retail setups. Any edge is likely
small and crowded, false breakouts are common, and it trades only H1 by construction.

**When it should fail:** when the Asian session is already volatile (e.g. a BoJ or RBA surprise),
on holiday-thinned London sessions, and on days with major US data.

**Expected profile:** at most 1 trade per instrument per day; ~8–12 per instrument per month
after filters.

---

## Comparison and recommendation

| | H1 Trend breakout | H2 Mean reversion | H3 Session breakout |
|---|---|---|---|
| Strength of prior evidence | **Strong** (decades, multi-asset) | Moderate (mostly equities and short horizons) | Weak (anecdotal, crowded) |
| Cost sensitivity | Low–moderate | **High** | Moderate |
| Parameters | 3 | 3 (+ gate) | 2 |
| Swap / weekend exposure | Yes (multi-day holds) | Little | None |
| Fit to the A$5k realistic mode | Gold is likely to hit the min-lot problem (see below) | Better (tighter stops) | Better |
| Main failure mode | Chop / no trends | Trend days, costs | Crowding, false breaks |

## Decision (approved 2026-12-05)

- **Selected: H1 trend breakout**, tested on **H1 and H4 entries**.
- **Parked: H2 and H3.** They are not run unless H1 gets a documented NO-GO. If activated, each
  draws from the reserve below; no new budget is created after the fact.

## Variant budget (logged against in the experiment log)

**FROZEN 2026-12-18** (Phase 3 close, user-approved): the grid and budget below are unchanged
since they were declared in commit `ad21f80` (Phase 1 approval, 2026-12-05). They do not change
from here on; exceeding the budget follows the written-justification rule below.

**Budget raised from 80 to 90 (2026-12-18, user decision, Phase 5 protocol approval; still
blind, no performance figure exists).** The walk-forward add-on tests can add up to 24 variants (2 per window, 12 windows including the holdout window); worst case 82. Budget raised to 90 before any results exist. The deflated Sharpe uses the true trial count regardless. The grid itself is unchanged. The extra 10 variants
go to the reserve. No further budget changes after this.

A *variant* is a distinct strategy configuration (config hash, excluding cost-model and
sizing-mode fields). Re-running an identical config, for example after a bug fix, is a new *run*
but not a new variant. The bug fix itself is recorded in the run notes.

| Allocation | Variants | Detail |
|---|---|---|
| H1 core grid | 54 | `trend_lookback` ∈ {50, 100, 200} D1 × `breakout_bars` ∈ {3 values per TF} × `atr_mult` ∈ {2, 3, 4} × 2 entry TFs. Breakout values: H1 {24, 48, 96} bars; H4 {6, 12, 24} bars (≈1, 2, 4 days in both cases). |
| H1 add-ons | 6 | news filter on/off (Phase 4), Friday cutoff on/off, ±1 refinement on the chosen config |
| Reserve | 20 | unplanned fixes to strategy logic, or partial use if H2/H3 is activated |
| **Total budget** | **90** (raised from 80 on 2026-12-18; see below) | |

Rules:
- Walk-forward re-optimisation picks from the same 27-point grid per TF, so it adds no variants.
- Cost stress, broker comparison and research-vs-realistic runs are not new variants.
- The experiment log reports `variants_used / 90` on every run (was "/ 80" before the
  2026-12-18 raise; wording fixed 2026-12-19). After the Phase 5 run: 80 / 90 used. Exceeding the budget requires a
  written justification in this file *before* the extra runs.
- The DSR uses the **actual** number of variants logged, not the budget.
- The grid comparison between H1 and H4 entries uses **in-sample data only**.

**Min-lot warning for realistic mode:** at A$5k and 0.5% risk, the risk budget is **A$25** per
trade. On XAUUSD, 0.01 lot is 1 oz. An H1 2×ATR stop of roughly US$25 risks about A$38 even at
the minimum size, so most gold trades would be **skipped** at A$5k, and more on H4. EURUSD and
USDJPY are fine (0.01 lot ≈ A$0.15 per pip). Phase 2 will confirm this with real specs.
**Decision:** XAUUSD stays in research mode. Realistic mode reports the gold trades skipped and the
account size needed to trade gold at 0.5% risk.
