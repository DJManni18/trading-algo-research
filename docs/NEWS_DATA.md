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

## Open points

1. **BoJ has no fixed announcement time.** Over 173 timed decisions the median is 12:25 JST
   (5th–95th percentile 11:41–13:58). A live filter cannot know the minute in advance. Proposal:
   treat the decision as an 11:00–14:00 JST window, so with ±30 min the blackout is 10:30–14:30 JST.
   That window covers 96.5% of historical releases; the misses are 2008–2012 or emergency meetings.
2. **Holdout gap.** The archive ends 2025-04-07. The holdout (2025-01-01 to 2026-11-30) needs
   2025-04 to 2026-11 from the official 2025/26 calendars (FOMC and BoJ are already parsed to
   2026). This is not needed before Phase 5's end; it is proposed as a holdout blocker.
3. **Live consistency.** The live ForexFactory feed labels impact its own way. The live filter
   should match the same fixed core list by event name, not ForexFactory's "High" label, so that
   backtest and live block the same events.
