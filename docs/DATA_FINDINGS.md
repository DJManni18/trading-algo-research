# Phase 2 — Data findings and decisions (HistData stage)

Hand-written companion to the generated `docs/DATA_VALIDATION.md`. Status: 2026-12-06, before
any MT5 data and before any backtest.

## 1. HistData timestamps are New York time WITH DST (not fixed EST)

HistData's FAQ says "EST without daylight saving". **The data disagrees.** Parsed as fixed UTC-5,
NFP release spikes (first Friday 08:30 NY) peaked exactly **+60 min late in US-DST months**
(median offset 60; 54–68% of releases per instrument), and on time in winter (median 0). About 31k
summer Friday bars per instrument also fell inside the weekend window.

**Fix:** timestamps are parsed as `America/New_York` (DST-aware) wall-clock time (config
`histdata.source_tz`). After the fix:

| | EURUSD | GBPUSD | USDJPY | XAUUSD | AUDUSD |
|---|---|---|---|---|---|
| NFP on-time share, winter | 0.52 | 0.49 | 0.64 | 0.64 | 0.54 |
| NFP on-time share, US DST | 0.60 | 0.53 | 0.68 | 0.61 | 0.64 |

Both seasons now agree. The shares are below 1 because "first Friday" is only a proxy for the
NFP date, and some releases are not the day's largest move. The check stays in the report as a
regression guard.

**Lesson:** never trust a data vendor's timezone documentation. Measure it against events with
known times.

## 2. Residual "weekend" bars: Sunday 16:00–17:00 NY, from 2019 on

About 1.5k bars per FX pair, all in the hour before the official Sunday 17:00 NY open. These are
thin, indicative pre-open quotes. **They are excluded** before resampling, as are a handful of
Friday 17:00 bars.

## 3. Feb–Jul 2023: whole hours missing (all FX pairs and gold)

A normal month has about 31k M1 bars. February to July 2023 has 19–25k, with **entire hours
missing** (EURUSD: 2,281 H1 bars vs about 3,140 expected; about 27% of hours gone). It hits every
instrument at the same time, so it is a HistData feed outage, not a market effect. Other years
are 97–99% complete outside holidays. USDJPY 2010–2011 is also weaker (80–88%).

**Why it matters:** indicators silently span the gaps, and stops can be hit in hours we never see.

**Proposed handling:**
- (a) **Patch the window from Fusion MT5 M1** if its history reaches early 2023, after the
  alignment check shows no timing or price offset.
- (b) Make the engine gap-aware in any case: no signal when its lookback contains a missing
  stretch longer than a threshold. Gaps are reported per run.

## 4. WTI is patchy and incomplete on HistData

- **No free 2024–2026 files.** HistData's period pages for WTIUSD from 2024 on carry an empty
  download token. We did not try to work around it. The cached 2023 file also stops on
  2023-12-01.
- Coverage: median 88% per year (worst 75.6% in 2017), 548 gaps of 2–24 h, and 3,072 thin
  H1 bars (vs 63 for EURUSD). Part of the gap count comes from the daily CME break; the 17:00–18:00
  NY break is already excluded from the "expected" minutes.
- **Roll behaviour:** large D1 open-vs-previous-close jumps are mostly Monday gaps tied to known
  events (Abqaiq Sep 2019, OPEC price war Mar 2020, OPEC cut Apr 2023). There is no day-of-month
  clustering of the kind a visible monthly futures roll would leave. On 2020-04-20, the day the
  expiring May future settled at −$37, HistData shows +35% (18.31 → 24.77). That suggests the
  series follows a later-dated contract, or a CFD that had already rolled. This is consistent with
  a broker-style rolling CFD, but HistData does not document its roll method. We would have to
  compare against Fusion's WTI CFD (its roll dates and roll price adjustments) before treating the
  two as the same instrument.
- **Assessment:** too patchy for a 2024+ holdout and weak elsewhere. **Recommendation: drop WTI**,
  unless Fusion's MT5 history alone provides about 8+ clean years of WTI M1. Splicing two sources
  with different roll conventions in the middle of the series is a fragility we should avoid.

## 5. Spreads

HistData has no bid/ask. Every spread before the broker's MT5 history window is **modelled**
from the broker's spread profile (instrument × hour × weekday, plus news widening), not observed.
The +50% / +100% cost stress tests in Phase 5 cover part of this uncertainty.
