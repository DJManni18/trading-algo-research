# News data: decisions and historical calendar coverage (Phase 4)

## Decisions (user, 2026-12-18; locked before any news result)

- **A. With/without comparison deferred to Phase 5** (budgeted add-on variant, tested under
  walk-forward). Phase 4 reports blind figures only: signals blocked per instrument and year,
  and cost changes.
- **B. Filter definition:** high-impact scheduled events only; no new entries from 30 min before
  to 30 min after the release; open positions are never tightened or flattened. No holiday window
  in the filter.
- **Holiday cost multiplier** (cost input, not a variant; added before any Phase 5 result):
  spreads ×2 from 24 Dec to 2 Jan, documented as an assumption.
- **C. Sources:** official schedules form the core. **Scheduled events only:** unscheduled ones
  (emergency rate cuts, intermeeting calls) are excluded, because a live filter could not know
  them in advance.
- **Event map:** USD events hit all five instruments (gold included); EUR, GBP, JPY and AUD events
  hit their own pair; China data excluded.

## Core event set ("high impact" = this fixed list)

| Event | Currency | Official release time (local) |
|---|---|---|
| FOMC decision | USD | 14:15 ET to 2013-01-30, except 12:30 ET on the 2011-12 SEP days; 14:00 ET from 2013-03-20 |
| Non-farm payrolls | USD | 08:30 ET |
| CPI | USD | 08:30 ET |
| ECB decision | EUR | 13:45 CET to 2022-06-09; 14:15 CET from 2022-07-21 |
| BoE decision | GBP | 12:00 UK |
| CPI | GBP | 09:30 UK to 2020-02-19; 07:00 UK from 2020-03-25 |
| BoJ decision | JPY | **no fixed time** (see below) |
| RBA decision | AUD | 14:30 Sydney |
| CPI (quarterly) | AUD | 11:30 Sydney |
| Labour force (employment) | AUD | 11:30 Sydney |

Every switch date above is confirmed by the calendar dataset's own timed rows (the last row at the
old time and the first at the new one).

## Sources checked

| Source | Result |
|---|---|
| **Fed** FOMC calendars (federalreserve.gov, static HTML) | Scheduled meeting dates parsed for 2010–2027; unscheduled calls, notation votes and the cancelled March 2020 meeting excluded |
| **BoJ** past MPM list (boj.or.jp, static HTML) | Decision dates 2010–2025 parsed from the statement file names |
| ECB, BoE, RBA decision archives | Loaded by JavaScript: no static list to fetch. Checked by meeting frequency (below) |
| BLS (NFP/CPI), ALFRED | Refuse automated requests (403 / no connection) |
| **ForexFactory calendar archive** (Hugging Face `Tropstan/Forex_Factory_Calendar`, a scrape of forexfactory.com, 2007-01-01 to 2025-04-07, 83,427 rows) | Used for dates and times of the ECB/BoE/RBA decisions and the data releases, cross-checked as below. Licence tag MIT, but the README says "educational and research purposes only, respect Forex Factory's Terms of Use": personal research use only; raw data is not committed or redistributed |

## Defects found in the ForexFactory archive (and how they are handled)

1. **Missing times stored as midnight.** ForexFactory shows a time only on the first row of a
   time slot; the scraper did not carry it down, so the other rows read 00:00 Tehran time. After
   2015, NFP has no stored time at all. Converted naively, these rows land on the **previous
   day** (00:00 Tehran = 15:30/16:30 New York). **Handling:** take the date from the raw local
   date string (it is correct; all core events fall on the same calendar date in Tehran and
   locally) and the time from the official release-time rule.
2. **Wrong timezone label from 2023.** Iran abolished daylight saving in 2023, but summer rows are
   still labelled +04:30. That moves those times one hour early: UK CPI at 06:00, RBA at 13:30,
   Australian data at 10:30. **Handling:** read 2023+ wall times as +03:30. After that, every
   timed row matches the official time.
3. **Impact labels drift.** ForexFactory relabels events over time (UK CPI was "medium" in
   2020-21, BoJ in 2010 and 2021-22), so a "High only" pull has gaps. **Handling:** the core list
   is fixed by name, independent of ForexFactory's label.
4. A few stray times (for example 4 US CPI rows at 07:30 ET) are overridden by the rule.

## Coverage per year (scheduled event dates found, research period)

| Year | FOMC | NFP | US CPI | ECB | BoE | UK CPI | BoJ | RBA | AU CPI | AU emp |
|---|---|---|---|---|---|---|---|---|---|---|
| expected | 8 | 12 | 12 | 12 → 8 from 2015 | 12 → 8 from 2017 | 12 | official list | 11 → 8 from 2024 | 4 | 12 |
| 2010 | 8 ✓ | 12 | 12 | 12 | 12 | 12 | 14 sched. + 2 unsched. | 11 | 4 | 12 |
| 2011 | 8 ✓ | 12 | 12 | 12 | 12 | 12 | 14 sched. (+1 unsched., not in archive) | 11 | 4 | 12 |
| 2012 | 8 ✓ | 12 | 12 | 12 | 12 | 12 | 14 ✓ | 11 | 4 | 12 |
| 2013 | 8 ✓ | 12 | 12 | 12 | 12 | 12 | 14 ✓ | 11 | 4 | 12 |
| 2014 | 8 ✓ | 12 | 12 | 12 | 12 | 12 | 14 ✓ | 11 | 4 | 12 |
| 2015 | 8 ✓ | 12 | 12 | 8 | 12 | 12 | 14 ✓ | 11 | 4 | 12 |
| 2016 | 8 ✓ | 12 | 12 | 8 | 11 (transition year) | 12 | 8 ✓ | 11 | 4 | 12 |
| 2017–2019 | 8 ✓ | 12 | 12 | 8 | 8 | 12 | 8 ✓ | 11 | 4 | 12 |
| 2020 | 7 ✓ (+2 unsched.) | 12 | 12 | 8 | 8 (+2 unsched.) | 12 | 7 (+2 unsched.) | 11 (+1 unsched.) | 4 | 12 |
| 2021–2023 | 8 ✓ | 12 | 12 | 8 | 8 | 12 | 8 ✓ | 11 | 4 | 12 |
| 2024 | 8 ✓ | 12 | 12 | 8 | 8 | 12 | 8 ✓ | 8 | 4 | 12 |
| 2025 (to 7 Apr) | 2 | 4 | 3 | 2 | 2 | 3 | 2 | 2 | 1 | 3 |

✓ = date set identical to the official list (FOMC: archive and Fed agree in every year 2010–2025).
Other columns match the published meeting or release frequency in every year. The BoJ column
uses the official list, because the archive misses BoJ meetings in years when ForexFactory
labelled them below high.

**Unscheduled, excluded:** FOMC 2020-03-03 and 2020-03-16; BoE 2020-03-11 and 2020-03-19; RBA
2020-03-19; BoJ 2010-05-10, 2010-08-30, 2011-11-30, 2020-03-16 (brought forward) and 2020-05-22.
BoJ 2011-03-14 was the scheduled meeting shortened to one day after the earthquake: kept.

**Verdict:** 2010-2024 (the research period) is fully covered for the core list. Dates are
verified against official lists (FOMC, BoJ) or meeting frequency (ECB, BoE, RBA, data releases).
Times come from official rules, confirmed by the archive's own timed rows.

## Decisions on the open points (user, 2026-12-18)

1. **BoJ window.** Each decision is treated as an 11:00-14:00 JST window, so the blackout runs
   10:30-14:30 JST and the news cost window 10:55-14:15 JST. Backtest and live use the identical
   window (`config/news.yaml`; live windows come from the same rule, not from the feed's time).
   Coverage over the 173 timed decisions in the archive (2007-2025):

   | Range | Releases inside |
   |---|---|
   | 11:00-14:00 window itself | 164 / 173 (94.8%) |
   | 10:30-14:30 blackout | **167 / 173 (96.5%)** |

   The six outside the blackout: 2008-10-14 21:38 (emergency), 2008-12-02 14:34 and
   2009-12-01 15:38 (extraordinary meetings), **2011-03-14 14:48** (scheduled meeting shortened
   after the earthquake: kept), **2012-10-30 14:46** (scheduled), 2020-05-22 10:00 (unscheduled:
   excluded anyway). Inside the research period (2010-2024), only the two scheduled meetings in
   bold are missed. Three more fall inside the blackout but outside the window (2008-12-19
   14:05, 2012-03-13 14:07, 2020-03-16 14:06): for those, entries are blocked but the cost
   window (to 14:15) only partly covers the release.
2. **Holdout gap.** "News calendar 2025-04-08 to 2026-11-30" is a holdout blocker
   (`history.holdout_open_blockers`). The runner also refuses any run whose data go past the
   calendar's coverage (currently 2025-04-07). **When we get there**, I will give the user a
   short checklist of official calendar pages to open in a browser and save into
   `data/news/raw/official/` for parsing: ECB, BoE, ONS (UK CPI), RBA, BLS (payrolls and CPI)
   and ABS (CPI, labour force). ONS is needed too, for UK CPI. FOMC and BoJ parse automatically.
   Each event then gets an `official_file` in `config/news.yaml` that extends it past the
   archive.
3. **Live filter.** It matches the same fixed list by (currency, title) through the alias table
   in `config/news.yaml`. Tested: aliases are unique per currency, so the JPY and EUR
   "Monetary Policy Statement" rows go to the right events. Safety nets:
   - **MISSING_IN_FEED** (alert): the official schedule expects a core event this week, but
     the feed doesn't have it. **DATE_MISMATCH** (alert): the feed has it on a neighbouring
     date. The schedule is authoritative: every scheduled date always gets its blackout, and
     dates seen only in the feed are blocked as well (gate review fix, 2026-12-18).
   - **NO_SCHEDULE** (alert): no official schedule is loaded for an event this week, so the
     check cannot run. Until the official calendars are loaded, this fires every week for every
     event except FOMC (see the live check below).
   - **NOT_ON_LIST** (warning, logged, never blocks): a high-impact feed row for a mapped currency
     that is not on the list and not inside a core event's blackout. Rows inside one (press
     conferences, vote splits, unemployment rate next to employment) are logged as
     **COMPANION** at info level.
   - Also **TIME_MISMATCH** (the feed time is outside the rule window by more than 5 min; the
     live window is widened to include it) and **UNSCHEDULED_IN_FEED** (a core event on a date
     the schedule lacks; it is blocked anyway).
   Alerts are returned and logged by `tradealgo news-live` (exit code 1 on any alert). Sending
   them to Telegram, and blocking on a stale feed, are Phase 6.
4. **Licensing.** The archive and every file derived from it (`data/news/calendar.parquet`, the
   live cache) stay gitignored under `data/`. The README's licensing section says so, in case
   the repo is ever made public.

## Save-in-browser checklist for the holdout gap (to use when we get there)

Official pages the user opens in a browser and saves (complete page, or PDF where offered) into
`data/news/raw/official/`, covering 2025-04-08 to 2026-11-30. The final URLs will be checked and
given at that point:

- [ ] ECB: monetary policy meeting calendar (Governing Council decisions)
- [ ] BoE: Monetary Policy Committee dates
- [ ] **ONS: Consumer price inflation release calendar (UK CPI)** (added at the Phase 4 gate)
- [ ] RBA: Monetary Policy Board meeting dates
- [ ] BLS: Employment Situation (payrolls) release schedule
- [ ] BLS: Consumer Price Index release schedule
- [ ] ABS: CPI release dates (quarterly and monthly; see open point 1) and Labour Force release dates
- FOMC and BoJ: parsed automatically (Fed calendar already to 2027; BoJ 2026 page to fetch)

## Live check on 2026-12-18 (week 14-20 Dec)

`tradealgo news-live` (one cached request) matched 5 core events by name: UK CPI, AU labour
force, BoE, ECB and BoJ. Each got its rule window; the BoJ's feed time (12:30 JST, tentative)
fell inside its window. Nine NO_SCHEDULE alerts were raised: every archive-based event, plus
BoJ (official list loaded only to 2025). Drift log: US PPI, Core PPI, Retail Sales, Core Retail
Sales, GBP Unemployment Rate and the BOJ Press Conference (15:30 JST, after the blackout) are
high impact on ForexFactory but not on the list. Logged as COMPANION: ECB Press Conference, MPC
votes, BoE summary, AU unemployment rate.

## Open points (decided at the Phase 4 gate)

1. **Australian CPI.** The ABS moved to a complete monthly CPI in late 2025. The fixed list has
   the quarterly CPI ("CPI q/q"). **Gate decision (2026-12-18):** deferred until the official
   holdout calendars are loaded, but it must be decided and documented here before the holdout
   opens; it is a holdout blocker in `config/base.yaml`.
2. **Non-core high-impact events.** US PPI and retail sales, and UK unemployment, are high impact
   on ForexFactory and not on the list. **Gate decision (2026-12-18):** the list stays as locked;
   the live drift log (NOT_ON_LIST) keeps tracking them.
