# Questions from the independent build (J3(b))

Places where the pre-registration (PREREG) or INTERFACE.md is silent, ambiguous or looks
inconsistent with the inputs. Each item gives the reading implemented in `core.py`.

## Status after Addendum K

| Item | Status |
|---|---|
| Q1 offsets | **Resolved in the inputs.** The current datasets agree with INTERFACE: signals rebuilt from the file prices differ from `trades.csv` on 3 of 280 roll-market exits (file + offset: 91). |
| Q2 sizing time | Settled by K1 (S2, S5). |
| Q3, Q4 financing | Settled by K1 (S1). |
| Q5 fill FX | Settled by K1 (S2). |
| Q6, Q7 marking | Settled by K1 (S4): own-market closes at that close's rate, zero until the first close. |
| Q8 commission | Settled by K1 (S3). |
| Q9 end of test | FX settled by K1. The nights reading (E..L-1) is still mine. |
| Q11, Q12 daily series, k | Settled by K2, K3. |
| Q13 DSR | Moments and T settled by K2. N = len(list) and the variance reading stand. See N1. |
| Q15, Q16 best year, sub-periods | Settled by K2. |
| ATR start, equity point vs open fill | Settled earlier from the text (code comments M1, M3). |
| Q10, Q14, Q17-Q25 | Unchanged. |

The text of Q1-Q16 below is the original record; where the table says settled, K replaces it.

## New after Addendum K

- **N1. DSR: sqrt(T) or sqrt(T - 1)?** (K2, A3) K2 says "follows A3 everywhere" and T = number
  of daily returns. A3 writes the variance as (...) / T, which gives z = (SR - SR0) x sqrt(T) /
  sqrt(...). The usual Bailey & Lopez de Prado DSR uses sqrt(T - 1). **Used: sqrt(T - 1), with
  T = number of returns.** This changes output: with sqrt(T), `dsr` moves at the 6th decimal or
  more in d03 and d11 (largest 1.5e-4). No pass/fail changes in d00-d23.
- **N2. NaN in JSON.** (K2) An empty sub-period is written as the literal `NaN` in
  `criteria.json`. INTERFACE gives no representation. Alternative: null.
- **N3. Drawdown peak.** (K2, crit. 3) With no placeholder day, the running peak still starts at
  `start_equity`, so a losing first day counts as drawdown. Alternative: peak from the first
  day's equity.
- **N4. `test_start` absent.** The current `params.json` files have no `test_start`, so the
  earliest `first_entry_day` is used (K2, synthetic data).

## Q1. Input consistency: which series is "adjusted"? (check this first)
- **Looked at:** INTERFACE "bars" (file prices ARE the adjusted series; real = adjusted - offset);
  G1, H4, I2.
- **Observed (inputs only):** I rebuilt the signals and the close-only trailing stop from each
  dataset's own bars. Markets without offsets agree with `trades.csv`. Markets with offsets do
  not: 95 of 280 exit indices differ, and some entries break the EMA or breakout condition.
  Using `file price + offset` as the signal series, only 3 of 280 exits differ (two of those are
  a trigger on the last bar, which is the same outcome), and the d05 and d00 entries all fit.
- **Meaning:** either the bar files hold REAL prices (and the trade-list maker used
  file + offset as the adjusted series), or the maker added the offset twice. The formula
  `real = adjusted - offset` fits the first case; the sentence "the prices are the roll-adjusted
  series" does not.
- **Reading used:** INTERFACE as written. File prices are adjusted (ATR, stop, fills, marks,
  EMA); financing notional uses file - offset.
- **Alternative:** `python run_all.py --series file_plus_offset --out <dir>` (adjusted =
  file + offset, real = file). It changes ATR, sizing, P&L and financing on XTIUSD and XNGUSD.

## Sizing, fills and money
- **Q2. When is a trade sized?** (B1, C5, §4b) Size at the signal close: ATR, FX rate and (if
  `sizing_equity` is null) account equity as of that instant, after closes and before any
  open-time fill at the same instant. Alternative: FX and equity at the fill time.
- **Q3. Financing formula.** (B3, H4) Per night: rate / 365 x weight x real price x contract
  size x lots. The price is the close of that server day's bar (latest bar with day <= d), even
  for old 00:00 UTC bars whose close is a few hours after the 17:00 rollover. Alternatives:
  / 360; entry price; last close at or before 17:00 NY.
- **Q4. Financing FX and booking time.** Each night converts at the rate at or before 17:00 NY of
  that day and hits cash then. Alternative: convert the total at exit.
- **Q5. FX for price P&L.** The rate at or before the exit fill time (open time, or the last
  close for END_OF_TEST). Alternative: the signal close before the fill, or the exit bar's close.
- **Q6. Marking.** (INTERFACE equity) Open positions, long and short, mark at the bid close, with
  no spread or exit slippage. Alternative: shorts at close + spread.
- **Q7. Mark before the first close after entry.** "Marked at their close" is read literally:
  the market's latest close at or before t, even if that is before the fill (FX opening at the
  previous close; index entries seen at a 00:00 UTC instant). Alternative: mark at the entry
  bar's open, or at the fill price.
- **Q8. Commission timing.** Half at entry, half at exit (MT5 charges per deal). Alternative: all
  at entry or all at exit. This affects only equity between the two fills.
- **Q9. End of test.** (H1, B3, I1) An empty exit signal, or one on the last bar, closes at the
  last close with exit spread and slippage, `exit_idx` = last bar. Nights run over days E..L-1,
  so the last day's rollover is not charged, also for old-close bars that end after 17:00 NY.
  The bar file is taken as the whole test; the config's energy end date is not applied again.
- **Q10. Realistic mode.** (D5, G3) Lots are floored to `volume_step`; below `volume_min` the
  trade is skipped (lots 0, no money, blank r, left out of every metric). `risk_aud` and R use
  the actual rounded risk, not the 0.5% budget. No dataset had a skipped trade.

## Daily series and statistics
- **Q11. Daily returns.** (§4b, A3, J1) The first return is measured against `start_equity`, and
  every day in the data is used, including warm-up days. A day is one with at least one bar
  close; holidays add no row. Alternative: drop the first return; start at the first entry day.
  J1 dating: a close after 17:00 NY, or on a weekend, goes to the next weekday, so old-close
  Friday bars land on Monday.
- **Q12. Annualisation.** (A3) x sqrt(k), k = number of daily returns / `years`; std ddof = 1;
  zero risk-free rate. Alternative: 252, or a mean count per calendar year.
- **Q13. DSR details.** (§4a) N = len(`trial_sharpes`); variance with ddof = 1, floored at 0.15^2,
  annualised then divided by k; population skew and non-excess kurtosis; sqrt(T - 1);
  SR0 = 0 when N = 1. The list is assumed to already include the main variant.
- **Q14. Profit factor.** Sum of positive net AUD / |sum of negative net AUD| per trade, after
  commission and financing. No losses gives Infinity; no trades with profit or loss gives null.
  Alternative: on R.
- **Q15. Best calendar year.** (H1) Year P&L = change in daily equity over the trading year (first
  year against `start_equity`); the result is total P&L minus the largest year, in AUD.
- **Q16. Sub-periods.** (§4b crit. 8) Return = last equity in the period / equity just before it
  - 1. A period with no data is reported as 0.0 (counts as not positive). Alternative: null.
- **Q17. Log-equity R^2.** Squared correlation of log daily equity with the day's row number.
  Alternative: against calendar time.
- **Q18. GO.** (E1, H4) Any tripwire gives null, even when a criterion fails. Otherwise all 8,
  plus E1 and the two roll variants when supplied. A null `without_hk50` or `roll_variants_go`
  is "not applicable" and does not block, although d03, d07, d11, d15 and d21 list HK50 with a
  null `without_hk50`. Alternative: no verdict (null) in that case.
- **Q19. Breadth and criterion 1.** (§4b) The absolute thresholds (>= 3 sectors, >= 5 markets,
  >= 300 trades, >= 20 per market) are kept although datasets have 3-8 markets. Sector
  expectancy pools the sector's trades. A listed market with no trades fails the 20 floor.
- **Q20. Percentiles.** numpy's default linear method for criteria 3 and 7; "above" is strict;
  an empty in-tolerance list fails criterion 7.

## Random-run rules
- **Q21. Eligible days.** (H2, I3, I4) Signal-bar indices with day >= `first_entry_day`, EMA fast
  != EMA slow (seeded from the first close, `adjust=False`), excluding the last bar, which cannot
  fill. Flat state and caps depend on the run, so they are not applied. The listed trades never
  signal before `first_entry_day`. Alternative: `first_entry_day` as the FILL day; keep the last
  bar.
- **Q22. Entry chance.** (I4) min(1, target / (eligible days left, including today, x 0.5));
  no floor on the denominator. Alternative: days left excluding today.
- **Q23. Tolerance.** (J2) Both limits inclusive; 5% is of the strategy's total; the median of an
  even-length list is the usual midpoint.

## Output conventions
- **Q24.** `entry_px`/`exit_px` are adjusted-series fill prices; `financing_aud` is signed
  (negative = cost); `commission_aud` is positive; `nights` is the weighted count (triple = 3).
- **Q25. Stress.** (D8) Spread x1.5 with `slippage_spreads` unchanged, so slippage is x1.5 (not
  x2.25); commission x1.5; each financing rate minus 0.5 x `fin_markup`. Sizing is redone on the
  stressed account only when it uses current equity.

## New after Addendum M

Implemented for `"format": "M2"` costs files; the older format is computed as before.

- **M-1. Units of the points markup under stress.** (M2(c)) `markup_long`/`markup_short` of a
  `points` model are read as points, the same units as the table, so stressed value = p -
  0.5 x markup (then x point). Alternative: a price or annual-rate markup needing conversion.
- **M-2. Dated markups for `annual_pct`/`points`.** M2(d) allows any markup to be a dated table;
  INTERFACE shows plain numbers for these two kinds. **Used:** either is accepted; a table is
  read at the rollover day d. Alternative: numbers only.
- **M-3. Loader rejections (M2(a)) are not rebuilt here.** This calculator reads the INTERFACE
  JSON, not `costs.yaml`, and the synthetic benchmark files cover only each dataset's span, not
  2013-2024. It stops with an error only when a needed table row or fixing does not exist on or
  before d. Alternative: replicate the whole loader.
- **M-4. Ex-date on a market holiday.** (M2(e)) "The last weekday before the ex-date" is read as
  Monday-Friday only: the amount is booked at that day's rollover even if the market has no bar
  that day (X = the rate at 17:00 NY of d), consistent with the K1 rollover schedule.
  Alternative: the last trading day with a bar.
- **M-5. Several events with one ex-date** (or several ex-dates mapping to one rollover) are
  summed. Alternative: reject as a repeated date.
- **M-6. Negative real price.** (M2(b), (c), (e)) P and R enter `pct_notional` commission,
  rate financing and yield dividends with their sign, as written, so a negative real price
  (WTI, April 2020) would turn a commission into a credit. Alternative: |P|, |R|.
