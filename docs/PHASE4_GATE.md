# Phase 4 gate: news integration

Status: **built, awaiting user approval** (2026-12-18). Decisions, sources and calendar coverage
are in `docs/NEWS_DATA.md`. All figures here are blind: decision counts and costs only, no
performance.

## What was built

| Part | Where | Notes |
|---|---|---|
| Fixed core event list, time rules, aliases, event map, windows | `config/news.yaml` | 10 events; BoJ 11:00-14:00 JST window; unscheduled meetings listed and excluded |
| Historical calendar | `news/calendar.py`, `tradealgo news-build` | Dates: official lists (FOMC, BoJ) or the archive's raw date string; times: official rules via zoneinfo. 1,555 releases 2010-2027 |
| News filter (Phase 5 add-on variant) | `backtest/event.py`, `RunSpec.news_filter`, `--news-filter` | New entries only, ±30 min inclusive, checked at the entry time before the risk checks (uses no exposure). Open positions untouched. `NEWS_BLACKOUT` decision record with event and minutes from release |
| News cost widening | `costs/model.py`, `broker/sim.py` | x3 spread and slippage from -5 to +15 min. Bar-open fills use the instant; stop/TP fills inside a bar use the whole bar (fill time unknown, so conservative) |
| Holiday cost multiplier (assumption) | `config/brokers/fusion.yaml` `spread_model.holiday` | Spread x2 on New York dates 24 Dec to 2 Jan. Stacks with session and news multipliers. Inside the one allowed recalibration scope |
| Coverage guard | `backtest/runner.py` | Refuses any run whose data go past the calendar's coverage (now 2025-04-07). Logs the calendar hash in each run's config |
| Live feed reader | `news/live.py`, `tradealgo news-live` | Read-only, at most 1 request per hour, cached. Matches by name; safety nets MISSING_IN_FEED, NO_SCHEDULE, NOT_ON_LIST, plus TIME_MISMATCH and UNSCHEDULED_IN_FEED |
| Blind report | `news/report.py`, `tradealgo news-report` | Blocked signals per instrument and year (decision files), cost-input changes over every bar |
| Holdout blocker, licensing note | `config/base.yaml`, `README.md` | The calendar gap from 2025-04-08 to 2026-11-30 must be filled before the holdout opens |
| Grid guard (process fix, below) | `config/strategies/trend_breakout.yaml` `grid`, runner | Refuses parameters outside the pre-registered grid |

## Verification

184 tests pass (143 before Phase 4). ruff is clean apart from the 4 old validate.py warnings.

- **Timezone conversion** (`test_news_calendar.py`, 18 cases): each rule's local time maps to
  the right UTC time across US, EU, UK and Sydney DST. This includes the weeks when US and
  UK/EU DST disagree, every switch in release time (FOMC 2013, UK CPI 2020, ECB 2022), the
  2011-12 FOMC SEP days, and the BoJ window.
- **Archive defects:** a midnight-placeholder row keeps its correct date (not the previous New
  York evening). A 2023 row with the wrong +04:30 label keeps its date; its time is ignored.
- **Rule times against the archive** (independent check, real data): of the 960 archive rows
  that carry a real time, 957 fall within 5 minutes of the rule time. The 3 misses are the
  stray US CPI 07:30 rows (NEWS_DATA defect 4).
- **Coverage** (real data): the per-year counts in NEWS_DATA are asserted in a test, and the
  FOMC dates equal the Fed's list every year from 2010 to 2024.
- **Engine:**
  - A signal 20 min before a USD event is skipped with `NEWS_BLACKOUT` (-20 min) and the right
    explanation text.
  - A JPY event leaves EURUSD's decisions unchanged.
  - An event in the middle of an open trade changes no trade and no decision, so positions are
    never tightened or flattened.
- **Event map:** a USD event blocks all five instruments, gold included. EUR, GBP, JPY and AUD
  events block only their own pair. Blackout edges are inclusive at exactly ±30 min.
- **Costs:**
  - A stop hit inside the 08:00 bar before an 08:30 release pays x3 slippage, but a bar-open
    entry at 08:00 doesn't.
  - The holiday multiplier follows New York dates (03:00 UTC on 24 Dec is still 23 Dec) and
    doesn't touch slippage.
  - Holiday and news stack (x6).
- **Live:**
  - Alias matching works, and a missing expected event raises an alert and is still blocked.
  - A missing schedule raises an alert, and drift rows are classed as companion or not on the
    list.
  - A time mismatch widens the window.
  - The cache allows one request per interval and sends the configured user agent.

## Blind figures (ENGINE_CHECK, grid centre, research mode, 2010-2024)

**Signals blocked by the news filter** (blocked / all signals in the filtered run; a "signal"
here includes signals later skipped for other reasons, such as duplicates or risk limits):

| | AUDUSD | EURUSD | GBPUSD | USDJPY | XAUUSD |
|---|---|---|---|---|---|
| H1 (100/48/3.0), total | 111/2491 (4.5%) | 67/2344 (2.9%) | 68/2343 (2.9%) | 90/2504 (3.6%) | 54/2181 (2.5%) |
| H4 (100/12/3.0), total | 67/1427 (4.7%) | 45/1315 (3.4%) | 48/1284 (3.7%) | 73/1401 (5.2%) | 47/1279 (3.7%) |

Per year, H1 (blocked / signals):

| Year | AUDUSD | EURUSD | GBPUSD | USDJPY | XAUUSD |
|---|---|---|---|---|---|
| 2010 | 6/98 | 3/99 | 0/84 | 5/93 | 2/117 |
| 2011 | 5/177 | 0/180 | 5/173 | 4/113 | 3/188 |
| 2012 | 6/160 | 7/171 | 7/146 | 10/172 | 4/134 |
| 2013 | 6/169 | 3/139 | 3/172 | 8/191 | 3/125 |
| 2014 | 9/171 | 7/155 | 6/154 | 8/168 | 3/117 |
| 2015 | 8/155 | 5/156 | 5/161 | 10/167 | 4/116 |
| 2016 | 8/160 | 4/133 | 7/145 | 5/160 | 2/138 |
| 2017 | 10/160 | 6/165 | 7/142 | 5/174 | 4/152 |
| 2018 | 4/186 | 2/173 | 5/152 | 0/187 | 1/148 |
| 2019 | 9/173 | 4/148 | 2/157 | 0/137 | 2/158 |
| 2020 | 5/187 | 7/167 | 5/171 | 2/169 | 2/172 |
| 2021 | 9/180 | 4/151 | 3/160 | 7/193 | 5/120 |
| 2022 | 10/192 | 4/180 | 5/192 | 13/214 | 7/167 |
| 2023 | 9/166 | 7/172 | 2/179 | 3/184 | 7/149 |
| 2024 | 7/157 | 4/155 | 6/155 | 10/182 | 5/180 |

Per year, H4 (blocked / signals):

| Year | AUDUSD | EURUSD | GBPUSD | USDJPY | XAUUSD |
|---|---|---|---|---|---|
| 2010 | 2/61 | 3/63 | 0/49 | 5/50 | 2/60 |
| 2011 | 2/95 | 0/92 | 5/84 | 4/74 | 3/113 |
| 2012 | 3/85 | 4/91 | 5/89 | 8/101 | 4/84 |
| 2013 | 3/98 | 2/86 | 3/93 | 7/108 | 3/82 |
| 2014 | 6/98 | 4/81 | 4/83 | 5/97 | 3/76 |
| 2015 | 4/93 | 3/98 | 2/84 | 7/94 | 3/78 |
| 2016 | 5/98 | 3/78 | 6/83 | 4/86 | 3/76 |
| 2017 | 5/86 | 5/99 | 5/88 | 5/90 | 3/86 |
| 2018 | 3/104 | 2/95 | 4/89 | 1/100 | 1/80 |
| 2019 | 3/106 | 2/90 | 2/86 | 0/79 | 0/82 |
| 2020 | 2/104 | 2/94 | 2/95 | 2/94 | 2/93 |
| 2021 | 7/110 | 3/84 | 2/88 | 4/107 | 4/79 |
| 2022 | 10/107 | 4/96 | 5/92 | 10/124 | 7/102 |
| 2023 | 6/97 | 6/90 | 2/100 | 2/93 | 6/95 |
| 2024 | 6/85 | 2/78 | 1/81 | 9/104 | 3/93 |

Decisions by reason, filtered runs: H1: OK 4304, NEWS_BLACKOUT 390, DUPLICATE_SIGNAL 5182,
RISK_LIMIT 1984, MARKET_CLOSED 3. H4: OK 1872, NEWS_BLACKOUT 280, DUPLICATE_SIGNAL 2697,
RISK_LIMIT 1805, MARKET_CLOSED 52. Without the filter: H1 OK 4383, H4 OK 1911. So the filter
removes about 1.8% (H1) and 2.0% (H4) of executed entries. It blocks more signals than that
because some blocked signals would have been skipped anyway, as duplicates or by risk limits.

Why USDJPY on H4 is highest: the BoJ blackout is 4 h long (10:30-14:30 JST), so it always
contains one H4 bar close: 02:00 UTC (11:00 JST) in the northern winter and 05:00 UTC
(14:00 JST) in summer. H4 bars close on the 17:00 New York grid.

**Cost changes from the new cost inputs** (same runs with and without news + holiday costs, no
filter):

| Mean per trade, in R | H1 without | H1 with | H4 without | H4 with |
|---|---|---|---|---|
| Spread | 0.0086 | 0.0094 | 0.0053 | 0.0058 |
| Slippage | 0.0107 | 0.0113 | 0.0051 | 0.0056 |
| Commission | 0.0072 | 0.0072 | 0.0035 | 0.0035 |
| **Total trading cost** | **0.0265** | **0.0279 (+5%)** | **0.0138** | **0.0149 (+8%)** |
| Trades | 4383 | 4383 | 1910 | 1911 |

Change in cost inputs over every bar, 2010-2024 (with vs without):

| | H1: bars touching news | H1: holiday bars | H1 spread, bar-open fills | H1 spread, in-bar fills | H4 spread, in-bar fills |
|---|---|---|---|---|---|
| EURUSD | 0.89% | 2.16% | +2.5% | +3.6% | +5.8% |
| GBPUSD | 1.18% | 2.16% | +2.7% | +4.2% | +7.5% |
| USDJPY | 1.44% | 2.16% | +3.8% | +4.9% | +7.1% |
| XAUUSD | 0.63% | 1.96% | +2.2% | +3.3% | +6.8% |
| AUDUSD | 1.05% | 2.16% | +2.3% | +4.2% | +9.4% |

Most of the bar-open increase is the holiday multiplier: about 2% of bars at x2 gives roughly
+2%. News adds the rest, and adds more for stops inside a bar, especially on H4, where any
release inside the 4-hour bar triggers the multiplier. Total trading cost is small relative to
R here (about 0.03 R per trade on H1) because the stops are 3 x ATR. Phase 5's cost stress
tests the assumptions.

## Process error found and fixed (blind; no performance seen)

The first three H4 report runs used `--tf H4` without `--set breakout_bars=12`. They kept the
H1 default of 48 bars, which is **not in the pre-registered H4 grid {6, 12, 24}**. Those runs
added two off-grid variants to the experiment log (H4 100/48/3.0 with and without the filter).
What I did:

- **Kept the rows.** They are evidence and they count toward the tally, which only makes the
  later deflated-Sharpe correction more conservative. I appended an explanatory note to each.
- **Reran** H4 at the grid centre (100/12/3.0).
- **Added a guard.** The strategy config now carries an exact copy of the frozen grid, and the
  runner refuses any parameter outside it before anything is logged (regression test in
  `test_blindness.py`).

Variant tally: **6/80**:

| Variant | Runs |
|---|---|
| H1 base | Phase 3 |
| H4 base | Phase 3 |
| H1 with filter | Phase 4 |
| H4 with filter | Phase 4 |
| 2 off-grid H4 variants | Phase 4, logged by mistake |

The filter variants are the budgeted Phase 4 add-ons, now run blind.

## Questions for the gate

1. Approve Phase 4 as built (filter, cost inputs, live checks, blind figures above)?
2. **Off-grid rows:** keep them in the tally (my recommendation: the conservative choice), or
   exclude them from the DSR trial count by note?
3. **Non-core high-impact events** in the live drift log: US PPI and retail sales, UK
   unemployment. Keep the list as locked (my recommendation: the list was fixed before any
   result, and adding events is a new filter definition), or add them now, before Phase 5?
4. **Australian CPI** moved to monthly in late 2025 (NEWS_DATA open point 1). Decide when the
   official calendars are loaded for the holdout gap?
