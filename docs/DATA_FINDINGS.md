# Phase 2 — Data findings and decisions (HistData stage)

Hand-written companion to the generated `docs/DATA_VALIDATION.md` and `docs/ALIGNMENT_FUSION.md`.
Status: 2026-12-06 (HistData), updated 2026-12-17 with Fusion MT5 data. No backtest has been run.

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

### Update 2026-12-17: the clock changed in early 2019 (US vs EU DST)

Fusion MT5 bars showed a +60 min mismatch with HistData, but **only** in the weeks when US and EU
DST disagree (2nd Sunday of March to last Sunday of March, and last Sunday of October to 1st
Sunday of November). Which source was wrong? Events with known UTC times in the mismatch week of
26–30 Oct 2026 settle it:

| Event | True UTC | Fusion | HistData (NY parse) |
|---|---|---|---|
| ECB decision, Thu 29 Oct | 13:15 | 13:17 | 12:17 |
| US 08:30 EDT data, Thu 29 Oct (XAUUSD) | 12:30 | 12:30 | 11:30 |
| BoJ, Fri 30 Oct (USDJPY) | ~03:00 | 03:11 | 02:11 |
| FOMC press conference, Wed 28 Oct | 18:30 | 18:33 | 17:33 |

Fusion is right; HistData was an hour early. Session boundaries in every mismatch window since
2010 then showed that **HistData switched convention between Nov 2018 and Mar 2019**:

- **To 2018:** stamps are New York time (Friday close 16:59, Sunday open 17:00 NY).
- **From 2019:** stamps are an EU-DST server clock minus 7 h (EET/EEST − 7). That equals New York
  time except in the mismatch weeks.

`config/base.yaml` now holds a two-segment clock (`source_clock`, cutoff 2019-01-01; any cutoff
between the two windows gives identical data). After the rebuild:

- H1 timing vs Fusion is lag 0 in **every** month for every instrument (was +60 in each March).
  The lowest monthly correlation rose from 0.52 to 0.74.
- Weekend bars fell from about 1,500 to 4–16 per instrument (see §2).
- The NFP on-time share in US-DST months rose (EURUSD 0.60 → 0.63, USDJPY 0.68 → 0.72).

About 3 weeks a year (2019–2026) had every bar mislabelled by an hour. That would have
shifted D1 boundaries, session filters and news windows in those weeks.

**Lesson, again:** one check (NFP) is not enough. NFP almost never falls in a mismatch week, so it
could not see this. A second, independent source plus events in the edge-case weeks did.

## 2. ~~Residual "weekend" bars: Sunday 16:00–17:00 NY, from 2019 on~~ — resolved 2026-12-17

These about 1.5k bars per FX pair were **not** pre-open quotes. They were the §1 clock error: in
the March/October mismatch weeks from 2019 on, the Sunday 17:00 open was stamped 16:00. With the
corrected clock, 4–16 weekend bars per instrument remain (isolated Friday 17:00 prints). They
are still excluded before resampling.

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

**Update 2026-12-17:** Fusion's M1 only reaches back to 2026-09, so option (a) can't use M1.
Fusion's **real H1** does cover 2023 (e.g. EURUSD Mar 2023: 527 broker H1 bars vs 378 HistData).
H1 is the entry timeframe, so filling the missing *hours* from broker H1 is possible. Timing
matches (lag 0); price offsets are small for FX (median 1–5 points) and larger for gold (about 25
points = $0.25). **Proposal:** fill only hours that are missing from HistData with broker H1,
flag every filled bar, and keep (b) as well. Needs your approval. It is a splice, although a
small and local one.

**Done 2026-12-17 (approved):** `tradealgo build-research` fills whole missing hours in
2023-02-01..2023-08-01 from Fusion H1, level-adjusted by the median Fusion−HistData offset, and
flags each one (`filled`; H4/D1 carry `n_filled`). Filled H1 bars: EURUSD 815, GBPUSD 828,
USDJPY 823, XAUUSD 734, AUDUSD 817 (window 2,203–2,282 → 2,937–3,097 bars). Seam check
(`docs/RESEARCH_DATA.md`): the median seam gap equals the median HistData→HistData gap (1–4
points). The wider p95 where the neighbouring HistData bar is complete (6–13 points) matches
Fusion→Fusion gaps, so it is a property of broker H1 bars, not a splice artefact. The largest
seams (p95 27–42 points on FX) sit next to **partial** HistData hours at the edges of outage
stretches (38–134 per pair). Their own high/low is understated; see the open items in
`docs/PHASE2_GATE.md`. Rebuilt D1 equals the original D1 exactly on days with no filled hours.

**Edge-hour fix (Phase 2 gate, 2026-12-17, approved):** partial HistData hours (< 58 M1 bars)
directly next to a missing hour are also replaced by flagged Fusion bars: EURUSD 66, GBPUSD 26,
USDJPY 28, XAUUSD 7, AUDUSD 82. Total flagged H1 bars: EURUSD 881, GBPUSD 854, USDJPY 851,
XAUUSD 741, AUDUSD 899 (4,226). The offset is now estimated on complete shared hours only. Seam
p95 fell from 29–252 points (worst class, before) to 9–19 points (FX) / 15 (gold). The
largest remaining seams (up to 360 points on USDJPY) all sit at 14:00 UTC (10:00 ET US releases)
or 21:00 UTC (17:00 NY rollover) and equal Fusion's **own** close-to-open gap at the same
boundary (e.g. −132 vs −135, −360 vs −359 points). They are real moves in the broker series,
not splice artefacts.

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

### Update 2026-12-17: Fusion XTIUSD and the roll check

- **Fusion's XTIUSD** ("West Texas Intermediate vs US Dollar", contract 1,000 barrels, 5-day
  triple swap) has **real H1 only from ~2020-07** (about 6.4 years), M1 for 3 months and ticks
  for 8.5 months. Before 2020 its "H1" history is one bar per day.
- **Timing** vs HistData WTI over the overlap (2020-07 to 2023-12): lag 0 in 31 of 31 months, and
  correlation of hourly returns ≥ 0.75. They move together.
- **Price level does not match.** The daily median offset (Fusion − HistData) ranges from −$0.92 to
  +$3.26 (2021–2023). Its jumps fall almost entirely on **days 16–22 of the month**, the CL
  futures expiry/roll window (e.g. +$2.79 on 2022-05-19, +$2.31 on 2022-06-17, +$3.09 on
  2022-07-19). In mid-2022 the offset then decays in weekly ~$0.27 steps.
- **Fusion's own series shows no gap clustering at roll dates.** Almost all its open-vs-previous-
  close gaps over $0.60 are Sunday reopens (ordinary weekend gaps). So it behaves like a
  smoothly rolled CFD, while HistData steps at expiry.
- **Conclusion:** HistData WTI and Fusion XTIUSD are different price series. Splicing them would
  plant roll artefacts in the data. If WTI stays, it can only use Fusion H1 from 2020-07:
  no COVID-crash regime, no 2010–2019 history, and at most about 4.5 years before a 2025 holdout.
  **The recommendation to drop WTI stands.** The instrument set is your call, and must be fixed
  before any backtest.

**Decision 2026-12-17: WTI dropped** (user-approved). The instrument set is fixed as EURUSD,
GBPUSD, USDJPY, XAUUSD, AUDUSD (see §6).

## 5. Spreads

HistData has no bid/ask. Every spread before the broker's MT5 history window is **modelled**
from the broker's spread profile (instrument × hour × weekday, plus news widening), not observed.
The +50% / +100% cost stress tests in Phase 5 cover part of this uncertainty.

### Update 2026-12-17: Fusion demo FX spreads are not usable as a cost source

`tradealgo mt5-spreads` + `spread-model` built an hour-of-week profile from 126M Fusion demo
ticks (2026-03-30 to 2026-12-17; `docs/SPREADS_FUSION.md`). Mean spread (expected cost per fill), points:

| | EURUSD | GBPUSD | USDJPY | XAUUSD | WTI | AUDUSD |
|---|---|---|---|---|---|---|
| all hours | 0.29 | 0.77 | 1.66 | 8.01 | 27.72 | 0.33 |
| Asia (19–02 NY) | 0.00 | 0.24 | 0.62 | 7.88 | 29.07 | 0.00 |
| Rollover (16:55–17:10 NY) | 4.35 | 10.04 | 19.44 | 24.46 | 31.28 | 5.96 |

**This is too good to be true for FX.** The raw ticks show **bid exactly equal to ask** almost all
the time (EURUSD: 6,704 of 6,704 ticks in a 2-hour Asian window; the live quote is locked too).
Only the rollover minutes show a spread. No real raw ECN book stays locked for hours, so this
is an artefact of the demo feed. Gold (~8¢) and WTI (~2.8¢) look plausible.

Consequences:
- A cost model built on the demo FX spreads would understate costs, the classic way a backtest
  flatters itself.
- **The +50%/+100% cost stress is ineffective on a zero base** (1.5 × 0 = 0). The stress needs
  a realistic base, or an additive floor.
- Commission (A$4.50 round turn per lot) is unaffected and stays the main FX cost either way.

**Options (your decision, before Phase 3 costs are built):**
1. Real bid/ask from another feed for FX: Dukascopy ticks (real ECN spreads, back to 2010, so
   the profile can also vary by year), used only for spreads, with HistData prices kept.
2. Pepperstone Razor demo ticks, if its demo quotes real spreads (check once it is set up).
3. A conservative fixed floor per instrument and session from published Fusion Zero averages,
   with the demo profile used only for the *shape* (rollover, session).

**Decision 2026-12-17 (user):** no paid data. FX uses a conservative *modelled* spread
(`config/brokers/fusion.yaml` → `spread_model`, report `docs/COSTS_FUSION.md`). The base is
EURUSD 0.24 pip, set by the user as 2× a quoted ~0.12 pip average. **That 0.12 figure could not be
found:** Fusion's own forex page lists average spreads of EURUSD 0.03, GBPUSD 0.06, USDJPY 0.06
and AUDUSD 0.02 (read 2026-12-17). CompareForexBrokers measured Fusion Zero at EURUSD 0.01,
GBPUSD 0.04, USDJPY 0.05 and AUDUSD 0.01 over November 2026. The other pairs were scaled by
Fusion's own ratios (GBPUSD 0.48, USDJPY 0.48, AUDUSD 0.16 pip), so the base is about 8× Fusion's
published figure: conservative on purpose. On top: Asia (19–02 NY) ×1.5; the measured demo
rollover widening (16:50–18:10 NY) as a floor; news ×3 from −5 to +15 min (Phase 4). Gold uses
its measured tick profile. All-in round turn in the London/NY overlap (spread + A$4.50
commission + slippage): EURUSD 0.73 pip, against 0.31 pip all-in measured live by
CompareForexBrokers.

**Superseded at the Phase 2 gate (2026-12-17):** the FX base is now EURUSD 0.24, GBPUSD 0.48,
USDJPY 0.48, AUDUSD 0.20 pip. Source: independent third-party test averages for a comparable raw-spread account (Pepperstone Razor, published by a broker-comparison site) of about 0.19 / 0.41 / 0.36 / 0.19 pip (EURUSD / GBPUSD / USDJPY / AUDUSD), plus a safety margin; not Fusion's own figures. These are **assumptions**, to be checked
against `log-spreads` / Pepperstone data during the one allowed recalibration. (An earlier note
called them "user-provided measurements"; that was wrong and has been corrected.)

## 6. Instrument set and holdout (fixed 2026-12-17, before any backtest)

- **Traded:** EURUSD, GBPUSD, USDJPY, XAUUSD, AUDUSD. WTI dropped (§4). AUDUSD added: it has
  the same full, validated HistData history as the other pairs and was already needed for AUD
  conversion. Breadth criterion: 3 of 5. Recorded in `docs/SUCCESS_CRITERIA.md` changelog.
- **Holdout:** 2025-01-01 00:00 UTC to 2026-11-30 23:59 UTC, enforced by
  `tradealgo.data.loader` (bars must *close* inside the allowed range; holdout loads need an
  explicit flag and log a warning; nothing after 2026-11-30 is ever returned).
- **HistData ends 2026-11-13.** A fresh download on 2026-12-17 returned byte-identical
  November files: HistData has not published 14–30 Nov 2026 yet. The last 12 trading days of
  the holdout are therefore missing (open item in `docs/PHASE2_GATE.md`).

## 7. AUD conversion check

AUD value per point per lot, computed as contract size × point → USD (via USDJPY for JPY) →
AUD (via AUDUSD) with live quotes, matched MT5's `trade_tick_value` on all five symbols
(differences ≤ 0.001%, rounding). This confirms the conversion chain the engine will use,
including the JPY cross.


## 8. Pre-unblinding audit (2026-12-18, before Phase 5)

Phase 2 had never been independently reviewed. Two read-only agents checked it: data-validator
(sonnet) on the research bars 2010-2024, and gate-reviewer (opus) on the parsing, resampling,
gap-fill and loader code with planted errors.

**Data: no blocking defect.**
- **Coverage:** 6,191-6,243 H1 bars per FX pair per year. Missing hours are holiday clusters.
- **Integrity:** no duplicates, no weekend bars.
- **D1/H4 alignment:** all bars on the 17:00 New York grid, and OHLC matches the H1 aggregate
  (720 sampled D1 days including DST weeks, plus 300 H4 bars, per instrument).
- **2023 fill:** flagged counts match §3 exactly. Seams sit within the normal gap distribution;
  the one exception is the known USDJPY boundary case in §3.
- **Timezone:** the release-hour range dominates the hours either side in both eras, for every
  pair checked:

  | Pair, NFP + US CPI | Hour before | Release hour | Hour after |
  |---|---|---|---|
  | XAUUSD, 2019-24 (median range) | 24 | 106 | 81 |
  | EURUSD, 2019-24 (median range) | 10 | 39 | 24 |

  There is no one-hour shift. Gold's lower "largest bar" share after 2019 comes from more
  follow-through in the next hour, not from a clock error. For the ECB, the larger move is the
  press conference about 45 minutes after the decision; the news list is locked and the
  blackout ends at the press conference start.

Minor items:
- **XAUUSD 17:00-18:00 NY:** 1,161 thin bars in 2010-2018 (partial prints in the daily halt,
  median 14 M1 bars). The cost model has no gold quote for that hour. Existing positions used
  to get spread 0 there, which favoured shorts. **Fixed:** stop checks, forced closes and marks
  now use the wider neighbouring hour's spread (`CostModel.spread_for_marking`). New entries in
  that hour are still cancelled (MARKET_CLOSED).
- **AUDUSD:** no bars 2019-05-26 21:00 to 2019-05-27 08:00 UTC, so AUD conversion is up to 60 h
  stale there (well under 1% error). Left as is.
- **USDJPY:** 8-hour HistData holes from 2024-10-22 16:00 and 2024-10-31 16:00 UTC (not
  holidays). Left as is: 16 hours in a research year, no signals on missing bars.
- **Gap fill offset:** one median over the whole Feb-Jul 2023 window, so it uses prices from
  inside that window (about 1 point for EURUSD). Negligible for signals; documented here.

**Code: no confirmed bug.** 25 errors were planted; 14 were caught. The missed ones were test
gaps, now closed with tests:
- the live config's 2019 switch (mismatch weeks on both sides, switch-boundary stamps);
- H4 alignment in summer and across the DST change;
- `n_filled` aggregation;
- the gap-fill window edges (start inclusive, end exclusive);
- the loader's `until` close-time rule, which walk-forward window ends will rely on.

**Design change:** `load_bars` now filters rows at Parquet read time, so holdout bars never
enter the process in a research load (`test_load_bars_never_reads_holdout_rows`).
