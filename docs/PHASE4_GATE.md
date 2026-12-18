# Phase 4 gate: news integration

Status: **closed 2026-12-18** (user-approved after the gate review below). Decisions, sources and calendar coverage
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

## Gate decisions (user, 2026-12-18)

1. Run gate-reviewer on the Phase 4 code first; fix only confirmed findings, each with a
   regression test.
2. The two off-grid H4 variants stay in the tally (6 of 80). The grid guard stays.
3. The event list stays as locked: US PPI, retail sales and UK unemployment stay out; the drift
   log keeps tracking them.
4. Australian monthly CPI: deferred until the holdout calendars are loaded, but it must be
   decided and documented before the holdout opens. Added to the holdout blockers.
5. ONS (UK CPI) added to the save-in-browser checklist (`docs/NEWS_DATA.md`).

## Gate review (2026-12-18, gate-reviewer, opus, read-only)

Scope: calendar builder and timezone conversion, the NEWS_BLACKOUT filter and its order before
the risk limits, the news and holiday cost multipliers, the live feed and its safety nets, and
the coverage, grid and holdout guards. 18 leaks were planted in memory; 15 were caught by the
existing tests.

| # | Sev | Finding | Status | Regression test |
|---|---|---|---|---|
| 1 | HIGH | Live: a feed row one local day off the schedule counted as "seen" (±1 day match), so the scheduled date got no blackout and no alert | Fixed: the schedule is authoritative, so every scheduled date gets a window; a feed date that differs raises DATE_MISMATCH (alert) and both dates are blocked | `test_feed_date_one_day_off_never_removes_the_scheduled_blackout`, `test_every_scheduled_date_gets_a_window_even_when_the_feed_is_empty` |
| 2 | MED | Coverage guard untested (disabling it passed every test); it checked only the end | Fixed: `check_coverage` also checks the start; boundary tested; runner wiring tested on real data | `test_coverage_guard_refuses_data_outside_the_calendar`, `test_runner_applies_the_coverage_guard` |
| 3 | MED (since Phase 3) | Blind runs wrote `decisions.parquet` with `risk_aud`/`lots` (0.5% of equity in research mode), so the equity curve could be rebuilt. Nothing was read or shown | Fixed: blind decision files keep only equity-independent values (`BLIND_VALUE_KEYS`); the explanation text is replaced by the reason code. The 9 existing Phase 4 decision files were redacted in place, without reading them | `test_blind_decision_files_hold_no_equity_derived_values` |
| 4 | LOW | The blackout was checked at the signal's bar close; after a data gap the fill comes later | Fixed: re-checked at the actual fill time (CANCELLED, NEWS_BLACKOUT) | `test_late_fill_after_a_data_gap_is_rechecked_at_the_actual_entry_time` |
| 5 | LOW | Alias collisions were never tested | Test added (the code already raised) | `test_alias_collision_raises` |
| 6 | LOW | `feed_week` was taken from the middle row; a Sunday gave the previous week | Fixed: taken from the earliest row; Sunday belongs to the next week | `test_feed_week_starting_sunday_belongs_to_the_next_week` |
| 7 | LOW | The calendar hash ignored news.yaml and the cost-window settings | Fixed: the hash now also covers news.yaml and the broker's news settings | (provenance only) |
| 8 | LOW (since Phase 3) | `swap_per_trade_R` in blind summaries grows with nights held, so it is a holding-time proxy | Fixed: shown only unblinded. Removed from the 9 report summaries and the 15 experiment-log rows that held it | `test_blind_summary_has_no_performance_fields` (extended) |
| 9 | LOW | Nothing checked the config grid against HYPOTHESES.md | Test added | `test_preregistered_grid_in_config_matches_hypotheses_doc` |

The six tests for changed behaviour (1-4, 6, 8) fail on the pre-fix code and pass after it.
The others guard behaviour that was already correct. Tests: 193 pass; ruff is clean.

Two of the blind-safety issues (3 and 8) were already present in Phase 3. No figure from those
fields was opened by me or shown to the user. The swap line was printed once in my own tool
output for the Phase 4 cost comparison (seen only by the agent, not used for any decision), so
I am recording it here.

## Phase 4 closed (2026-12-18)

The news filter (a Phase 5 add-on variant), the news and holiday cost inputs and the live
checks are in place. The calendar covers 2010-01-01 to 2025-04-07. The holdout gap and the
Australian CPI decision are holdout blockers. Variant tally: 6/80.
