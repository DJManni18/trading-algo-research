# J3 verification record

## J3(b) independent build
- `independent/` was written by a fresh agent (sonnet) from PREREGISTRATION.md (A–J),
  INTERFACE.md and the inputs only. It did not read `python/`, the engine outputs, BUILD.md or
  the runs.
- **Disclosed:** the git status attached to its context showed recent commit subjects (J1
  weekend dating, J2 keep-all-runs, one end-of-test path). It says it derived each from the
  text.
- Its own open points are listed in `independent/QUESTIONS.md` (Q1–Q25).

## J3(c) comparison: 24 synthetic datasets
The datasets cover price gaps, holidays, daylight-saving changes, old 00:00 UTC closes, FX
moves, financing, triple days, rolls, full caps, both modes and both sizing styles.

| # | Mismatch | Settled by | Change |
|---|---|---|---|
| G | Bar files held real prices, though INTERFACE says adjusted (found by the independent build, Q1) | Generator bug | `make_datasets.py` writes real + offset |
| M1 | ATR start: independent build seeded with bar 0's high − low | H1, "starts from the first true range"; bar 0 has none | Independent build changed |
| M2 | An open placed at exactly the previous close was filled before that close's equity point | H1, "at the same instant, closes are processed before opens" | Independent build changed |
| S1 | Financing base: entry real price at entry FX, booked at exit (engine) vs each night's real close at that night's FX, booked nightly (ind.) | **Text silent** (B3 gives nights; H4/I2 "real price") | Asked |
| S2 | FX for fills: rate at the market's previous close (engine) vs latest rate known at the fill time (ind.). Differs after a market holiday. | **Text silent** (C5 forbids later rates only) | Asked |
| S3 | Commission: all at exit (engine) vs half at each fill (ind.); equity path only | **Text silent** | Asked |
| S4 | Marking: each market marked at its own close at that close's FX, a new position counted from its first close (engine), vs all positions re-marked at every close time (ind.) | **Text silent** | Asked |
| S5 | Compounding sizing at one instant: markets in priority order see only earlier markets' new marks (engine) vs all closes first (ind.). The official run uses fixed sizing. | **Text silent** | Asked |
| S6 | Statistics: K = 252 vs observed returns per year; DSR T = years × 252 vs number of returns; sample vs population skew/kurtosis; first return from start equity or not; empty sub-period NaN vs 0 | A3 gives **observed k** and **T = number of daily returns** for the CI; criterion 2 and the DSR are not explicit | Asked |

- **Diagnostic only** (scratchpad copy, not the record): with the engine's choices on S1–S6, all
  **24 of 24** datasets match. Money matches to the cent, statistics to 6 decimals, and every
  criterion, tripwire, GO, E1 and random-run rule matches exactly. So no other mismatch is
  hidden.
- J3(d) (planted errors) and J3(e) (freeze) wait for the rulings on S1–S6.

## After Addendum K (S1–S6 ruled, J1 late closes)
- Both versions were updated separately. The independent version was changed from the K text
  by its own agent, which kept its earlier settled M1/M2 edits.
- 30 datasets: the 24 earlier ones plus d24–d29. The new ones cover:
  - 00:00 UTC closes for US500, HK50, XTIUSD and XNGUSD;
  - FX holidays with stale rates (5% of days plus a 3-day block missing);
  - 7–9 markets closing at once;
  - compounding sizing (S5);
  - a market ending early, which frees cap room at an instant.
- **Result: 30 of 30 match.** Money matches to the cent, statistics to 6 decimals, and every
  criterion, tripwire, E1, GO and random-run rule matches exactly. d24, d25, d27 and d29 give a
  real GO verdict (False); the rest have a tripwire. No dataset reaches GO = True, which unit
  tests cover.
- **New silent points (K6.3).** Each changes no official output, so the independent version's
  choice is used:

| # | Point | Choice | Why no official output changes |
|---|---|---|---|
| N1 | DSR uses √(T−1) or √T | √(T−1), the published Bailey & López de Prado form. Both versions already used it. | No difference between versions |
| N3 | Drawdown peak starts at start equity | Yes | The first day of the series is always flat (no entry fills before day 2) |
| N5 | Expected maximum Sharpe of one trial | 0, where the engine had treated N = 1 as N = 2 | Official N is Study 2's 3–4 trials (§4a) |
| N6 | Criterion 5 stress: rerun or reprice | Reprice the base trade list (`engine.ReplayEntries`): sizing on the stressed account, caps and minimum lot not re-applied | Official run is research mode with fixed A$ sizing, where both give the same trades |
| N7 | Old 00:00 UTC bars: financing booked at the 17:00 NY rollover, priced on that bar's close (known about 2 h later) | As K1 reads | Booking time moves only intraday equity (compounding sizing); daily dating is by day d either way |
| N8 | Years for k | The test length parameter (12) | 2013–2024 is whole years, so returns / 12 = the mean per calendar year |
| N2 | NaN in JSON | Literal NaN | Format only |

## J3(d): blind planted errors (gate-reviewer, opus)
- 41 fresh plants were written blind by the reviewer. Every plant applied; none was dropped.
- **Result: 38 caught, 3 missed. 1 miss is equivalent (#23), so 38 of 40 non-equivalent plants
  are caught = 95%, a PASS.** Counting #23 as non-equivalent gives 38 of 41 = 92.7%, still a pass.
- **How it was run:**
  - The reviewer's rules forbid writing files, so it first ran an in-memory copy of the harness
    (an import hook in a child process, with the same tests, 30 datasets and comparison).
  - The builder then wrote its 41 plants to `j3d_plants.json` and ran the official
    `check_plants.py`, which gave **the same 38 / 3** (`j3d_results.json`).
- **Missed:**
  - **#16:** `gross_mid_aud` measured from the entry fill. That column feeds only the reported
    A4 gross-edge multiple, not a criterion. `compare.py` does not compare it and no test pins
    the engine's value.
  - **#30:** criterion 7 used the "lower" quantile on the all-runs list. No dataset case sits
    between the lower and the linear 95th percentile, and no test pins the method.
  - **#23 (equivalent, reviewer's judgement):** max drawdown without the start-equity point.
    The daily series always starts at exactly the start equity. This would stop being
    equivalent if a caller passed a start equity different from `account_aud`.
- **Caught only by the comparison, not by tests:** #4 (rollover FX timing), #7 and #8 (K2
  dating of fills and financing), #14 (rollovers in UTC), #15 (R from gross), #19 (ledger-only
  days, one dataset), #26 (best year by absolute size, one dataset).
- **Harness incident, no content change:** after the official run, four files showed as
  modified, but only in their line endings (`git diff` was empty). They were restored from HEAD,
  and the harness now restores byte for byte.

## Addendum L (2026-12-24)
- **L2:** two new tests pin the at-mid gross price (`test_gross_at_mid_is_bid_to_bid_...`) and
  criterion 7's linear 95th percentile (`test_criterion7_uses_the_linear_95th_percentile`). Both
  match the frozen code. Re-planted through `check_plants.py` (`l2_plants.json`,
  `l2_results.json`): #16, #30 and a "higher" variant of #30 are all **caught by tests**. The
  first version of the #30 test missed #30, because one list was used for both percentiles and
  the unplanted in-tolerance check still failed the case. It now has cases where each list
  decides alone. The code hash still prints MATCH.
- **L3:** d30–d32 span 2012-07-02 to 2024-12-31, with 7 markets in 4 sectors, fixed short
  parameters (EMA 8/20, breakout 10, ATR 14, stop 3) and the frozen caps.
  - The trend drift was chosen per dataset on synthetic data only, so that the engine reaches
    GO: 0.0012 for d30–d31 and 0.0013 for d32. Higher drift trips the R² tripwire; lower drift
    fails criteria.
  - The random runs, trial Sharpes, E1 and roll-variant inputs are set to pass. In d32 the random
    runs are centred on the strategy's expectancy.

  | dataset | trades | sizing | criteria 1–8 | tripwires | GO |
  |---|---|---|---|---|---|
  | d30 | 617 | fixed A$5,000 | all pass | none | **True** |
  | d31 | 610 | compounding | all pass | none | **True** |
  | d32 | 633 | fixed A$5,000 | 7 fails only | none | False |

  **J3(c) rerun: 33 of 33 datasets match** (engine vs independent, money to the cent, statistics
  to 6 dp, pass/fail exactly). d00–d29 are unchanged: their inputs and the generator's random
  draws are identical.

## Addendum M5 (2026-12-24) [RAN]
- **Independent build:** a fresh agent extended `independent/core.py` from the Addendum M text
  and INTERFACE only (no engine code). New questions M-1..M-6 in `independent/QUESTIONS.md`
  (markup units for points, dated markups, loader rejections not rebuilt, ex-date holidays,
  same-rollover events summed, negative prices keep their sign).
- **Comparison:** 41 of 41 datasets MATCH (d33-d40 cover commission per lot / % notional,
  side / round turn; financing annual % 360/365, points, benchmark + markup with and without
  short credit, dated tables; dividends ex-date / yield). `dividend_aud` is now compared.
- **Plants:** gate-reviewer (opus) wrote 24 plants blind (no tests or independent code read).
  **23 caught, 1 missed = 95.8%, a PASS** (`m5_plants.json`, `m5_results.json`).
  - **Missed #20:** the loader accepts +/-inf (only NaN rejected). No test feeds an infinite
    value; nothing else downstream rejects it in the tests. Counted as non-equivalent.
  - **Caught by the comparison only (tests passed):** #5 (short benchmark uses the long markup),
    #10 (yield basis fixed at 365), #14 (entry commission on the adjusted price).
  - Every other plant failed a test; 13 of them also changed the comparison.
- **Harness incidents, no code-under-test change:** the first run crashed on plant 1 because
  the engine-only rebuild stopped at d29 (default range never extended for L3) and a missing
  output crashed the checker. Fixed (all 41; a missing output counts as a difference); the
  unplanted baseline was 41/41 against the independent build before the rerun. Restores were
  byte-exact (`python/` clean after the run).
- **New freeze hash** `c480d17f...dd9e`, tag `s2-code-freeze-m` (`FREEZE.md`).
