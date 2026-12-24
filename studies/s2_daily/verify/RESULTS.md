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
