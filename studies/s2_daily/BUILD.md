# Study 2: blind code build (2026-12-24)

Built under Addendum G. **No Study 2 performance figure exists.** The engine, the random-entry
benchmark and the validation suite were tested on synthetic prices only. On real data only
counts were produced (G2). Code is in `python/tradealgo/s2/`; tests are in
`python/tests/test_s2_*.py`.

| Step | What | Where |
|---|---|---|
| 1 | Market table, frozen strategy config, MT5 specs for the 10 markets | `config/studies/s2/markets.yaml`, `strategy.yaml`, `s2/specs.py`; `data/specs/fusion_s2.json` (`tradealgo mt5-specs --study s2`) |
| 2 | Daily portfolio engine, sealed output | `s2/engine.py` |
| 3 | Point-in-time AUD conversion (C5) | `s2/fx.py` |
| 4 | Cost interface; NaN placeholder labelled as fake; guards | `s2/costs.py` |
| 5 | Roll hook (additive offsets; **inactive**, see G1 in `DATA.md`) | `engine.MarketBars.offsets` |
| 6 | Random-entry benchmark (multiprocessing) | `s2/random_entries.py` |
| 7 | Validation suite: criteria 1–8, E1, A3, A4, holdout bootstrap, benchmarks | `s2/validation.py` |
| 8 | Counts-only real-data runs, experiment log | `s2/blind_run.py`; `experiments/experiments.sqlite` (hypothesis `S2`) |
| 9 | Tests | `tests/test_s2_specs.py`, `_fx`, `_costs`, `_engine`, `_validation` |
| 10 | Gate review | below |

## Details the pre-registration leaves open, and how the engine reads them

1. **Breakout:** the close is ≥ the highest of the last 50 closes, **the current close
   included** ("the close is the highest close of the last 50 days").
2. **Best close since entry:** starts at the close of the entry-fill bar. The signal bar's close
   doesn't count. The exit rule is checked from that first close on.
3. **A capped signal is not queued.** The market may enter at a later close that qualifies.
   Skips are counted per signal day, so a capped market adds a skip on every new 50-day extreme.
4. **Caps:** a pending entry counts from its decision. An exiting position counts until its
   exit fills. Caps use the actual initial risk (after lot rounding in realistic mode).
5. **Bars closing at the same instant** are processed in the `markets.yaml` priority order.
6. **Re-entry** is allowed at any close after an exit has filled, including the close of the
   exit-fill bar.
7. **End of test:**
   - Data stops on 2024-12-31 (holdout guard).
   - A signal or exit trigger on a market's last bar can't fill. Entries expire with
     `END_OF_TEST`, and open positions close at their last close without spread.
8. **Fills:** at the next bar's open, whatever the gap. The AUD rate is the one known at the
   previous close.
9. **Sizing equity:**
   - Research mode, for results: mark-to-market equity at the decision close.
   - Blind counts: a fixed A$5,000. In research mode every trade risks exactly 0.5%, so the trade
     list is the same either way. In realistic mode the fixed size is the frozen account.
10. **Financing:** nights per B3, on the entry notional converted at the entry rate. The sign
    follows the long or short rate.
11. **P&L** is converted at the exit-fill rate. **Equity** is marked to market at each bar
    close. Daily equity is the last value per server day (17:00 NY).
12. **Random entries:**
    - Entry days are drawn uniformly from each market's eligible days.
    - The direction is random 50/50. The trend filter isn't used, because the direction is
      random.
    - If a drawn day falls inside a position, the entry waits for the next flat day.
    - Exits, sizing, caps and costs are the rule's.

## Counts on real data (variant 1, 2013–2024; placeholder costs; G2), after the G4 fix

**Current runs** (experiment log): `20261224T060120-00e433` (research, A$5k) and
`20261224T060125-a0fc6f` (realistic, A$5k).
- The earlier runs, before the cap-release fix (392 trades), stay in the log as superseded:
  `…055243-82253e`, `…055349-04f7ab`, `…055257-40e19d`.
- A$50k runs: `…055414-8d1cdf` / `…055418-8225bf`, also from before the fix.

**First entry days:** 2013-01-01 everywhere, except EUSTX50 2013-03-11 (warm-up) and JPN225
2015-07-31 (C3).

| | US500 | EUSTX50 | HK50 | JPN225 | AUDJPY | XAUUSD | XAGUSD | XTIUSD | XNGUSD | USDJPY | Total |
|---|---|---|---|---|---|---|---|---|---|---|---|
| Trades, research | 37 | 41 | 32 | 29 | 33 | 44 | 43 | 40 | 47 | 49 | **395** |
| Signal days skipped by a cap | 49 | 55 | 51 | 54 | 95 | 0 | 0 | 0 | 0 | 0 | 304 |
| Research trades below the min lot at A$5k | 0% | 0% | 0% | 0% | **93.9%** | **100%** | **100%** | **100%** | **100%** | **67.3%** | **60.3%** |
| Trades, realistic A$5k | 41 | 43 | 33 | 29 | 4 | 0 | 0 | 0 | 0 | 17 | 167 |
| Trades, realistic A$50k (before the fix) | 37 | 41 | 32 | 26 | 33 | 44 | 43 | 40 | 47 | 49 | 392 |

- **Criterion 1 minimums are met in research mode:** 395 ≥ 300 total, and every market has
  ≥ 20 trades (lowest: JPN225, 29).
- **G3 flag: at A$5,000, six markets skip more than 25% of their trades.**
  - Metals and energy skip 100%, AUDJPY 94% and USDJPY 67%.
  - The minimum lot of 0.01 risks far more than 0.5% of A$5,000 at a 3 × ATR(100) stop.
  - The realistic A$5k portfolio is therefore almost only the four indices (plus 17 USDJPY and
    4 AUDJPY trades).
  - No rule or parameter was changed (G3). At A$50,000 no trade was skipped.
- **Lot rounding** (actual risk ÷ 0.5%, realistic mode):
  - At A$5k: indices median 0.95–0.98 (min 0.87); USDJPY median 0.88 (min 0.73); AUDJPY 0.97
    (4 trades).
  - At A$50k (before the fix): indices about 0.99 or more; FX median 0.93–0.95 (min 0.83);
    metals and energy median 0.81–0.92 (min 0.51–0.56).
  - Rounding is always downward, so actual risk never exceeds 0.5%.
- The counts above have no P&L, return or price content.

## Independent rules check (G4) and gate review (step 10), gate-reviewer, 2026-12-24

**G4 trade lists** (market, direction, entry and exit date only):
- **Before the fix:** 381 of the reviewer's 396 matched the engine's 392. The mismatches came
  from three causes:
  - **(a) an engine bug:** an exit fill freed cap room only at its own market's next close. 18
    rows. Fixed in commit "Study 2 engine fix (G4)", with a regression test that reproduced it.
  - **(b) the ATR seed:** the reviewer seeded with a 100-bar average, while the engine starts
    from the first true range. 3 US500 rows in 2013.
  - **(c) the end of data:** positions still open on 2024-12-31 (3).
- **After the fix:** 391 of 396 / 395 match. Only (b) and (c) remain. With the engine's two
  readings the reviewer's version matches **all 395 trades**.

**Gate review findings (not yet fixed; for the user):**

| # | Severity | Finding |
|---|---|---|
| 1 | **Major (lookahead)** | Opens are timed 1 µs after the previous close (`engine.py` `OPEN_AFTER_CLOSE`). An exit is booked into cash, and frees cap room, before its real open: over weekends, holidays and the old 00:00 UTC closes. 21 of 395 exits have another market's close in that window. The v1 trade list is unchanged (the reviewer re-checked with real open times), but mark-to-market sizing and daily equity would use a future price. Fix: time opens at the market's real session open. |
| 2 | **Major (criterion 7 vs frozen text)** | The random entries ignore the rule's "same trend filter state", and the per-market count can fall short: a capped draw is used up, and leftover draws are dropped. Needs a ruling before any run. |
| 3 | Minor | Positions open at the end close at the last close without spread or slippage (slightly flattering). |
| 4 | Minor | With NaN risk (placeholder costs plus mark-to-market sizing), the cap comparisons are always false, so caps silently stop binding. Should raise an error instead. |
| 5 | Minor | Cap skips use `RISK_LIMIT`; §3 names the code `CLUSTER_CAP`. |
| 6 | Minor | Not implemented: the §4b tripwires (Sharpe > 1.5, win rate > 55%, log-equity R² > 0.95) and the holdout drawdown test (holdout max DD ≤ OOS MC p95). Breadth uses mean AUD per trade, not R, and assigns years by exit date. |
| – | Clean | FX point-in-time; old 00:00 UTC closes; fill sides; stress ×1.5 incl. financing markup; E1 `go` stays None until the HK50-removed run exists; Sealed output and guards; NaN placeholder; counts carry no performance fields. |

**Planted errors (in memory): 10 of 22 caught.**
- **Caught:** breakout lookahead, exit ATR, stop ATR, caps vs pending entries, the G4 fix
  reverted, FX next rate, Sealed guard bypass, stress commission, placeholder accepted,
  holdout rows.
- **Missed:**
  - fill-side and price errors: entry at the signal close, the short exit's spread, the short
    entry's slippage;
  - doubled financing;
  - FX taken at the fill bar's close;
  - criterion thresholds: 1, 7 and 8, MC p95, the bootstrap block and the E1 GO condition;
  - random direction always long.

  **Root test gap:** the synthetic bars open at the previous close, and `criteria()` has no
  direct threshold tests.

## Addendum H work (2026-12-24)

### H1: gate-review fixes (commit `206087f`)
| Finding | Fix |
|---|---|
| Opens timed 1 µs after the previous close (lookahead) | Each open is an event at the market's real session open (`timing.session_open_utc`: B2 hour, later of two, NY time on the day before; never before the previous close). Closes come before opens at the same instant. |
| End-of-test closes without costs | Full exit spread and slippage at the last close. |
| NaN risk silently disables caps | Raises `ValueError`. |
| `RISK_LIMIT` vs §3 | `CLUSTER_CAP` (new shared reason code). |
| Tripwires, holdout drawdown test missing | `validation.tripwires`, `validation.holdout_verdict`. |
| Breadth in A$, years by exit date | Mean net R per sector and market; best year from daily mark-to-market P&L. |
| ATR start (open detail) | Kept: Wilder from the first true range. **Chosen on counts only.** |
| 1-minute lookup (data gate) | An M1 bar counts only once closed (stamp + 1 min), in `close_at` and `range_containment`. |
| Roll financing notional | Uses the real price, not the adjusted one. |

**Counts after H1** (run `20261224T071155-39ac49`, research; `…071159-b0b34d`, realistic):
- **Trades:** 395 in research mode and 167 in realistic mode at A$5k, exactly as before.
- **Trade list:** identical to the pre-H1 list (395 of 395 by market, direction, entry and exit
  date).
- **Why nothing changed:** the new open timing only moves cap release within the evening
  window (weekends, holidays, old 00:00 UTC closes). No cap decision fell inside it. The 3
  end-of-test trades keep their dates; only their exit price now includes costs.
- **Exits and skips:** 392 TRAIL_STOP and 3 END_OF_TEST exits; 304 `CLUSTER_CAP` skips.

### H2: criterion 7 benchmark: two stops
1. **The direction rule conflicts with the frozen text.**
   - The frozen text says "random 50/50"; the ruling says "the direction the EMA filter
     allows".
   - The code takes `direction` as a required argument ("random" or "filter") with no default.
2. **Validity: over 10% of runs are replaced, under both readings.**
   - 40-run trials: 0 valid, 40 replaced, for each reading (runs `20261224T071937-cb8129` and
     `…071951-64b139`).
   - In 5-seed diagnostics, runs fall short of the strategy's 395 entries by 46–72 trades
     (12–18%). Every market is short by 0–11, including metals and energy, where no cap ever
     binds.
   - **The cause is structural, not a bug.** Draws are uniform over all eligible days, but
     random entries spend much of the time in a position. Missed draws are pushed later, pile
     up near the end, and some die inside the final position. The tests confirm that every
     draw is either traded or counted as dropped.
   - Per H2 this stops for the user. No benchmark run exists.

### H3: tests
- The synthetic bars have ±0.2 gaps between close and open.
- **Exact tests:** fill prices for all four sides, financing for long and short, commission,
  the FX rate at fills (the previous close), and the weekend session-open cap test.
- **Every criterion is tested just above and just below its threshold:** 14 cases for
  criteria 1–8, plus criterion 7 against the median, E1, `go_decision` with the roll
  variants, the tripwires and the holdout verdict.
- **Plants:** `studies/s2_daily/runs/plants_h3.py` re-plants the first review's 22 errors and 5
  reverting H1 fixes, each on a throwaway copy. **27 of 27 caught.**

### H4: rolls (commit `f89ce82`)
- **`s2/rolls.py`:**
  - Estimates Fusion's daily weight between contracts at Fusion's close and removes Δw × gap.
  - Back-adjusts additively (signals, ATR, stops, P&L); financing notional uses the real price.
  - Gives the first-day and last-day window variants for the CHANGE THRESHOLD condition.
  - `validation.go_decision` needs GO under both variants.
  - Tested on synthetic contracts: jump at expiry, gradual blend, noise, small gap, variants,
    and an engine trade held through a +5 contango roll.
- **`s2/databento_rolls.py`:**
  - Quotes the cost first and refuses above US$40, with nothing downloaded.
  - The request end is exclusive at 2025-01-01, so nothing from 2025 can be requested.
  - Reads the key from `.env`, never printed. Prices are taken at Fusion's close (the last
    hourly bar ending at or before it). Contract expiry comes from the front-month mapping.
  - Tested with a fake client. **`DATABENTO_API_KEY` is not in `.env`, so no request has been
    made.**
- **New cost blocker 11:** whether Fusion's financing already includes roll cost.
- **New holdout blocker:** roll data for 2025-01 to 2026-11.

### H5: account size (run `20261224T071909-b22f0c`, counts only)
Share of each market's research-mode trades whose 0.5% risk is below the 0.01-lot minimum:

| Account | 2013–16, worst market | 2017–20, worst market | 2021–24, worst market | End-2024 skips | Passes |
|---|---|---|---|---|---|
| A$5k | 100% (metals, energy) | 100% | 100% | AUDJPY, metals, energy, USDJPY | no |
| A$10k | 100% (XAU, XAG) | 93% (XTI) | 100% (XAU, XAG, XTI) | metals, energy | no |
| A$20k | 18% (XAG) | 9% (XAU) | 100% (XAG) | XAU, XAG | no |
| A$30k | 0% | 6% (XAG) | 25% (XTI) | XAU, XAG | no |
| **A$50k** | 0% | 0% | 0% | none | **yes** |
| A$75k, 100k | 0% | 0% | 0% | none | yes |

**Minimum account: A$50,000.** The four indices never skip at any size. The verdict is in
research mode (§4b). `docs/GO_NO_GO.md` records that a GO applies only at or above A$50,000.

### Second gate review (gate-reviewer, 2026-12-24)
- **Trade lists:** the reviewer's own implementation (with the two ruled readings) matches the
  engine on **all 395 trades**.
- **Blind plants:** the reviewer designed 38 new errors without telling me first. **28 of 38
  were caught = 74%: a MISS** against the 90% bar (Addendum I5; "target: 18 of 20" was wrongly
  written here as if any 18 sufficed). Fixing the known misses does not show new ones would be
  caught; a fresh blind round follows (below).
- **The 10 misses, all now caught.** Each was re-created and re-planted in
  `runs/plants_h3.py`, which now catches **39 of 39**:

  | Miss | What it was | New test |
  |---|---|---|
  | N4 | Exit needed a strict cross at 3 × ATR | `test_stop_hit_on_exact_equality_long_and_short` (rule in `engine.stop_hit`) |
  | N5 | Earlier of two open hours | `test_session_open_two_hour_markets_weekends_and_dst` |
  | N6 | Open two days back | same test |
  | N7 | Open before the previous close | `test_open_never_at_or_before_the_previous_close` (`engine.open_times`); `test_old_utc_close_market_fills_at_its_next_open` |
  | N12 | HKD converted as USD | `test_hkd_and_jpy_and_eur_conversions` |
  | N14 | Mark-to-market at the entry FX rate | `test_mark_to_market_uses_the_current_fx_rate` |
  | N24 | Median R in breadth | `test_breadth_sector_expectancy_is_the_mean_not_the_median` |
  | N34 | Nearest, possibly later, hourly bar | `test_contract_price_lookup_never_uses_a_bar_ending_after_the_close` |
  | N36 | Neutral-filter days eligible | `test_random_entries_never_on_a_neutral_filter_day` |
  | N38 | 20% replacement threshold | `test_replacement_stop_threshold_is_10_percent` (`random_entries.over_limit`) |

- **Disclosure:** the first harness run missed the N34 plant and the roll-window plant. The
  harness had left out `test_s2_rolls.py`. Fixed; both are caught now.
- **Minor findings, fixed:**
  - `go_decision` returns None while any tripwire has tripped (§4b).
  - The roll window now opens on the first day w leaves 0 (H4 text; was w > 0.05).
  - The roll parameters moved to `config/studies/s2/rolls.yaml`.
  - The US$40 ceiling is fixed, not a caller argument.
- **Reviewer note, open until real data exist:** with timing noise, w can leave 0 early in a
  cycle, so the first-day variant may sit well before the real roll. The window-start lag
  against expiry is to be reported once Databento data exist.
- **After all changes:** 403 tests pass. Counts rerun `20261224T074332-ac73d9`: 395 trades,
  identical list.

### Addendum I work (2026-12-24)
- **I1:** Databento disabled (`databento_enabled: false`; `fetch` and `client` refuse).
  XTIUSD/XNGUSD end 2024-04-05; an open position closes at its market's own last close with
  full exit costs, freeing cap room (the engine previously held it until the global end).
  - **Counts** (research run `20261224T075331-aee45f`): 391 trades, total ≥ 300; the smallest
    market is JPN225 at 29 (≥ 20).
  - All 327 non-energy trades are unchanged. XTIUSD went from 40 to 43, XNGUSD from 47 to 40.
    The causes are adjusted-series signals and the early end: old lists had 2 + 4 entries after
    2024-04-05.
  - Realistic mode at A$50k (`…075349-9d19c6`): 391 trades, 0 min-lot skips.
- **I2:** EIA roll windows (`eia_rolls.py`, `runs/run_i_rolls.py`).
  - Classifiable rolls: XTIUSD 19 of 161, XNGUSD 47 of 164.
  - **Windows** (business days before expiry):
    - XTIUSD uses the all-years median of 17 to 9 except in 2014 (15–9), 2015 (18–9) and
      2016 (18–11).
    - XNGUSD has an expiry-day jump to 2012, then 19 to 10. Its own year medians apply in 2015
      (21–10), 2016 (20–12), 2017 (19–10) and 2020 (20–10).
  - **Removed vs raw gap differs by more than 10%** (shown to the user):
    - XTIUSD 2010, 2018, 2019 and 2021.
    - XNGUSD 2013, 2014, 2016, 2017, 2019, 2022, 2023 and 2024. The largest percentages are
      years with small gaps.
- **I3/I4:** criterion 7. Random 50/50 is official; filter direction is information only.
  Sequential sampling uses a counts-only calibrated flat share.
  - **1,000-run validity** (`20261224T080038-a2bf78`):
    - At tolerance 2, 636 of 1,000 runs were replaced.
    - At tolerance 4, 119 of 1,000 (11.9%) were replaced: **over 10%, STOPPED** (I4).
  - Mean total 383.2 against 391. The shortfalls sit in the cap-bound equity cluster: invalid
    at tolerance 4 are AUDJPY 4.8%, JPN225 3.8%, EUSTX50 1.8% and US500 1.4%.
  - Evenness: entries by period are 23.7%, 24.8%, 25.5% and 25.9%, against eligible-day shares
    of 23.6%, 25.9%, 25.9% and 24.5%.
- **I5, third round (fresh, blind):**
  - gate-reviewer planted 59 new errors, weighted towards the areas missed last time and the
    new I1/I2/I4 code. **38 of 59 were caught = 64%: FAIL** (bar 90%, counted before any fix).
  - **Weakest areas:** EIA rolls 5 of 14, loader 0 of 2, validation 8 of 12, FX/mark-to-market
    4 of 6.
  - All 21 misses now have tests, and their exact plants are in `runs/plants_h3.py` (ids
    40–60): 21 of 21 caught.
  - The first re-run missed id 60: the loader test had stubbed out the function the plant
    changed. A direct test was added.
  - Full suite: 439 passed.
  - **Reviewer notes:**
    - Real same-instant ties exist: EUSTX50's 20:00 NY open equals 00:00 UTC in summer, the
      old-convention close time. The new tie test covers this.
    - `timing.known_at` is unused (left as is; noted).
  - Under I5, one more fresh round follows. If it fails, stop.
- **My own mutation sweep before the final round** (`runs/mutate_s2.py`, operator mutations
  on the S2 modules in temporary copies):
  - **First pass:** 125 of 253 mutants survived. Real gaps included:
    - expectancy, win rate and the random-run mean R would survive a mean→median swap;
    - criterion 7's strict ">" was unpinned;
    - entry signals had no independent check;
    - final equity vs the sum of net P&L was unchecked;
    - several more: EIA expiry dates and classification, sub-period and yearly-P&L
      boundaries, CAGR, edge multiple, deflated-Sharpe floor, loader warm-up, JPN225 start,
      session-open hour bounds, cost placeholder check.
  - Tests were added for each.
  - **Engine cleanup:** the end-of-data loop could no longer run, because positions now close
    at their market's own last bar. It is replaced by a check that raises if any position is
    left open.
  - `criteria` now also returns `win_rate`, the tripwire input.
  - **Second pass:** 74 of 249 survive. The survivors checked are equivalent:
    - `>=` instead of `>` on a direction that is never 0;
    - float equality at a boundary;
    - `reset_index(drop=False)`;
    - the sealed label string;
    - the withdrawn daily-weight code in `rolls.py`, and the G4-only `crosscheck.py`.
  - 466 tests pass. Counts rerun `20261224T084904-ad28b6`: 391 trades, identical.
- **I5, final fresh blind round (gate-reviewer):**
  - **47 of 65 caught = 72%: FAIL.** Under I5 ("If that fails, stop") the work **STOPS**
    here, and nothing found by this round is fixed.
  - Catch rate by area:
    - EIA rolls 11/12, loader 2/3, timing 3/3, FX 3/3;
    - engine 8/13, random entries 7/10, validation 7/13;
    - costs 1/2, crosscheck 2/3, specs 0/1.
  - **The 18 misses, recorded and not fixed:**
    - Loader: FX rates in `fx_rates` stamped at 00:00 UTC (lookahead; no test covers
      `fx_rates`).
    - EIA: settlement join inner instead of left.
    - Engine:
      - mark-to-market from the entry bid;
      - sizing on cash only;
      - MT5 weekday map in the Python convention;
      - lots rounded to the nearest step;
      - ATR period taken from `breakout`.
    - Random entries: evenness counted by exit day; replacement seeds not advancing; the
      replacement limit measured against valid runs.
    - Validation:
      - daily equity takes the day's first value;
      - excess instead of raw kurtosis;
      - the standard deviation used as the variance;
      - basket weights normalised over time instead of across markets;
      - stressed PF and Sharpe swapped.
    - Costs: stress slippage applied twice (k²).
    - Crosscheck: server day taken from the UTC date.
    - Specs: quote currency read from the base currency.
  - **Reviewer concerns, open:**
    - **Possible real bug, `validation.daily_equity`:** an equity point at exactly 17:00 NY is
      dated the next day. The 2024-12-31 close falls into "2025" for sub-periods and yearly
      P&L, and 2012-12-31 into 2013. Not fixed under the stop; it needs a ruling.
    - The test fixtures use atr == breakout and triple_weekday = 5 everywhere, which hides
      parameter mix-ups.

### Addendum J work (2026-12-24)
- **J1, equity dating: bug confirmed, then fixed.**
  - **Failing tests first:** 4 tests failed under the old dating.
  - **Old dating:** every 17:00 NY close was dated the next day. All 3,152–4,867 closes per
    market were a day out, Friday closes fell on Saturday, and the 2024-12-31 close fell in
    2025.
  - **Fix** (`validation.daily_equity`): subtract 1 ns, then apply the 17:00 NY server day, so
    a point at exactly 17:00 belongs to the day ending then.
  - **Old-convention 00:00 UTC closes** (19:00/20:00 NY: US500 and HK50 to 2018-03-09,
    XTIUSD to 2013-04-19, XNGUSD to 2014-05-09) fall after 17:00, so they belong to the next
    trading day.
    - Without a further rule, their Friday closes made a Saturday row: 51–52 a year,
      2013–2018.
    - Reading of J1: trading days are Monday to Friday, so a point after Friday 17:00 NY
      belongs to Monday.
  - **Daily rows per year now:** 259–261 in 2019–2024. In 2013–2018 the Saturday rows are gone.
  - **Still a day out:** in the old-convention period, those markets' day-d close lands in
    day d+1's daily return. The account only knew it then. Gold and FX are on their own day.
  - **Equity points come only from close events.** Open fills (FX Monday opens at exactly
    17:00 NY Sunday) change cash but record no point.
  - **Other date uses:** daily Sharpe, the bootstrap, sub-periods, best year, drawdown and the
    log-equity R² all use `daily_equity`. Day count and years are fixed parameters (K = 252,
    years = 12). The sealed equity keeps raw UTC timestamps. The holdout guard filters bars by
    trading date (< 2025-01-01) and was never affected.
  - **Study 1** has its own `tradealgo/backtest/metrics.daily_equity`, which already subtracts
    1 ns. It does not share this code and was not changed.
- **J2, criterion 7 counts** (run `20261224T091409-67c571`, 1,000 runs, none replaced, counts
  only):
  - The median run total is 384 against the strategy's 391, within 5%, so **J2 holds**.
  - 872 of 1,000 runs are within 4 trades per market and 5% in total.
  - Run totals: minimum 371, 5th percentile 376, quartiles 381 and 386, 95th percentile 389,
    maximum 391.
  - **Runs more than 4 trades out, per market:** AUDJPY 42, JPN225 41, EUSTX50 23, US500 18,
    HK50 8, XTIUSD 6, XNGUSD 2, and 0 for gold, silver and USDJPY.
  - Evenness by 3-year period: 23.9%, 24.7%, 25.5% and 25.9%.
- **J4, oil stress:**
  - Early version 17 business days before expiry, late version the business day before
    expiry. Each removes that day's whole C2 − C1. Code: `eia_rolls.stress_removals`;
    config: `rolls.yaml` `oil_stress`.
  - **May 2020:** the late version falls on 2020-04-08 (Addendum L1; was 2020-04-14) and removes that day's whole C2 − C1 gap, US$5.08 (30.17 − 25.09) [RAN]. The −37.63 print
    never enters.
  - **Disclosed (corrected under K4):** EIA shows Fusion's close nearer the June contract
    on 2020-04-01 and from 2020-04-03 onward, not "from 04-08" as first written.
- **J3(a), direct tests:**
  - **FX loader:** rates are stamped at their real close; a rate is known from its close and
    not 1 µs before.
  - **Round-four areas:**
    - mark-to-market from the entry fill;
    - compounding sizing from cash plus open P&L;
    - the MT5 weekday map;
    - lots round down;
    - the ATR period as its own parameter;
    - evenness by entry day;
    - daily equity takes the last point of the day;
    - raw kurtosis, the variance of trial Sharpes, basket weights, and the criterion 5 keys;
    - stress slippage;
    - the crosscheck server day;
    - quote currency;
    - the EIA join keeps Fusion days.
  - All 16 applicable round-four misses, and 4 J1/J2/J4 plants, are now caught
    (`plants_h3.py` ids 61–80). The two round-four plants on the replacement loop target code
    J2 withdrew. Plant 37 is retired for the same reason.
  - **Engine simplification:** one end-of-test close path, where a stop hit on the last bar
    used to duplicate it. Counts rerun `20261224T092342-e4fe60`: 391 trades, identical.
    493 tests pass.
- **J3(b/c):** independent build plus 24 synthetic datasets; record in
  `studies/s2_daily/verify/RESULTS.md`. Two mismatches settled from the text (ATR start, close
  before open at one instant). One generator bug (bar files held real prices). Six text-silent
  points (S1–S6) are asked. With the engine's choices on them, 24 of 24 match (diagnostic copy).
  J3(d)/(e) wait.
- **Addendum K work:** code per K1–K3.
  - Real-data counts rerun `20261224T100019-fd0d3d`: 391 trades, identical list.
  - **K3:** 3,116 market-days in the test move to their own trading day: US500 1,345 and HK50
    1,344 (to 2018-03-09), XTIUSD 77 (to 2013-04-19), XNGUSD 350 (to 2014-05-09).
  - J3(c) after K: 30 of 30 datasets match (`verify/RESULTS.md`). 499 tests pass.
  - J4 2020-04-07 is held (K4); DATA.md E4 is corrected.
- **J3(d) PASS / J3(e) freeze:** 38 of 40 non-equivalent planted errors caught (95%). Code
  frozen; the hash is in `verify/FREEZE.md` (tag `s2-code-freeze`). Any change in scope means
  rerunning J3(c).
- **Addendum L:**
  - **L1:** the May 2020 late roll moves to 2020-04-08 (config).
  - **L2:** tests pin plants #16 and #30, and both are caught.
  - **L3:** d30 and d31 reach GO = True; d32 fails criterion 7 only. J3(c) matches on 33 of 33.
  - **L4:** the Fusion readiness table is in COSTS.md. 7 code needs, including the missing cost
    loader.
  - **L5:** the hash prints MATCH, and the spread logger runs.

## Addendum M build (2026-12-24)
- **M1 logger:** `data/logger_supervisor.py` (logon task "tradealgo s2 spread logger", no stored
  password; restarts MT5 and the logger; one logger by lock), heartbeat file
  `logs/heartbeat_s2.json`, `tradealgo spread-status`. Kill test passed (restart in 6 s).
- **M2 costs:** `s2/costs.py` (dated formats), `s2/cost_config.py` (loader), `s2/spreads.py`
  (logger p90, window check). Engine books dividends at rollovers and commission per fill.
- **M3 benchmarks:** `benchmarks/build_benchmarks.py`, files in `data/benchmarks/`.
- **M4 unblind:** `s2/unblind.py`, `tradealgo s2-unblind`. It refuses on: the code hash, pending
  cost items or a loader refusal, the spread window (after 2027-01-31 UTC, a log file for each
  weekday 01-04..01-29), `blind: true`, then a non-interactive console or the wrong phrase. Then
  one run gives the verdict (roll versions first, each with all 8 criteria, E1, its own ×1.5
  stress and random runs; official run with E1 without HK50, primary DSR on variants 1–3;
  information items incl. strict DSR, ×2 stress, filter-direction random runs, regimes,
  benchmarks, realistic A$5k/A$50k, excursions). It writes `runs/unblind_<UTC>/` (inputs.json
  with data hashes, config copies, verdict.json, trades, daily equity) before printing. It logs
  the run to the experiment log. Tests: `tests/test_s2_unblind.py` (21, synthetic only).
- Hash logic moved to `s2/freeze.py`; `verify/code_hash.py` is a wrapper.
