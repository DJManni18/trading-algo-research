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
