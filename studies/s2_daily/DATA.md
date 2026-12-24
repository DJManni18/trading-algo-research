# Study 2 data record

Price-data findings for Study 2. No strategy signals and no performance figures appear here.
Every number is [RAN] by code in this repo unless tagged otherwise.

## Fusion D1 store (2026-12-24)

- `data/parquet/s2/d1/<NAME>.parquet`, read-only MT5 `copy_rates_from_pos(D1)`, cut at
  2026-11-30.
- Markets: US500, EUSTX50, HK50, XAUUSD, XAGUSD, XTIUSD, XNGUSD, USDJPY, AUDJPY. Plus
  JPN225_FUSION (cross-check only) and the conversion pairs AUDUSD, EURAUD, USDHKD.
- **Holdout (2025-01-01 – 2026-11-30), counts only:**
  - 471–496 bars per market, with no duplicate days.
  - Gaps longer than 4 days: EUSTX50 3, HK50 4, all others 0.

## Data-repair rule R1 (user-approved 2026-12-24, recorded before the rerun)

**Sunday-bar fold.**
- A D1 bar whose server date is a Sunday is merged into the next bar in that market's series,
  i.e. its next trading day:
  - open = the Sunday open;
  - high = the maximum of the two highs; low = the minimum of the two lows;
  - close = the next day's close;
  - tick volume = the sum of the two;
  - date = the next day's date.
- A Sunday bar with no later bar is left unchanged and reported.
- The same rule applies to every market and the whole period, in code
  (`tradealgo.s2.data.fold_sunday_bars`, applied by `load_d1` and `holdout_counts`), and it is
  tested.
- The raw store (`data/parquet/s2/d1/`) is untouched.
- Saturday bars are not covered by this rule. They are reported.
- The checks are rerun with the unchanged B6 thresholds. The first run (commit `f26521e`)
  stays on record below.

## Addendum D runs (2026-12-24), after commit `1af7d38`

Every earlier failure stays on record below (Addendum C runs and before).

**D3 cleaning** (each file's own prices only):
- Step 1 (10% bar rule) removed nothing.
- Step 2 (15% day rule) removed whole days:
  - SPXUSD: 18 days, 2020-03-12 to 04-06;
  - ETXEUR: 44 days, 2011-08-09 to 08-30 and 2018-12-17 to the end of the file (2019-02-01);
  - HKXHKD: 33 days, 2020-03-18/19/23, 2022-03-15, and 2024-09-27 to 11-11.
- **The rule also removes genuine market moves**: the March 2020 crash, August 2011, and the
  September–November 2024 Hang Seng rally all moved more than 15% from the previous 20-day median.
  Only ETXEUR from 2018-12-17 is the contaminated stretch found earlier. On removed days the
  independent price stays at the last kept value and those days are skipped as stale. This is
  recorded, not changed.

**Cross-check rerun (0.95, unchanged):**
- **No failing market-year.**
  - AUDJPY vs AUDUSD × USDJPY (D1): 0.994–0.999 every year 2011–24.
  - EUSTX50 2018: 0.979, coverage now to 2018-12-14.
  - US500: 0.966–0.995.
  - HK50 2022–24 daily: 0.963–0.980.
- No day differs by more than 5%.

**D2, HK50 2011–2021: (a) FAILS, (b) passes. Stopped as instructed.**
- **(a)** The share of days on which HistData's session high and low sit inside Fusion's range
  (± 0.25 × ATR) is 0.83–0.94 in every year 2012–2020, and 0.992 in 2021. 2011 has no HistData
  days in range. Threshold: 95% each year.
- **(b)** The correlation of 20-day non-overlapping block returns is 0.992 over 130 blocks:
  passes.
- **Offset:** the median of HistData ÷ Fusion − 1 per year is −0.13% to +0.06%. There is no
  material steady offset.
- **Diagnostic** (information only):
  - Of the outside days, 14–48% fit the previous or next Fusion bar alone, and 9 to 27 per year
    fit the union of three bars. So some are timing and some are prices.
  - The largest misses are in March 2020 (up to 2.7 × ATR beyond Fusion's range).
  - From 2013, HistData HKXHKD also carries an evening session at 09–16 UTC. Those bars still
    fall inside the same Fusion bar.

**D4 EUSTX50 2019: the STOXX official data could not be obtained by normal means.**
- STOXX's public file `h_3msx5e.txt` holds only the last 3 months. The full history files need a
  STOXX login.
- The ECB data portal carries Euro Stoxx 50 only as monthly and annual averages (series
  FM.M/FM.A…DJES50I.HSTA). A daily query returned "No Series".
- So, per D4: the 2019 failure stays on record, EUSTX50 stays in the test, and the seven low-tick
  bars (2019-10-25, 10-28, 11-25 to 11-29) are disclosed next to its results.

### Run output

```
### D3 cleaning (own prices only)
SPXUSD: 4061024 M1 rows; removed 0 bars on 0 days, 18 whole days (21924 bars)
   whole days removed: 2020-03-12, 2020-03-13, 2020-03-16, 2020-03-17, 2020-03-18, 2020-03-19, 2020-03-20, 2020-03-23, 2020-03-24, 2020-03-25, 2020-03-26, 2020-03-27, 2020-03-30, 2020-03-31, 2020-04-01, 2020-04-02, 2020-04-03, 2020-04-06
ETXEUR: 1294279 M1 rows; removed 0 bars on 0 days, 44 whole days (31928 bars)
   whole days removed: 2011-08-09, 2011-08-10, 2011-08-11, 2011-08-18, 2011-08-19, 2011-08-22, 2011-08-23, 2011-08-24, 2011-08-25, 2011-08-26, 2011-08-29, 2011-08-30, 2018-12-17, 2018-12-18, 2018-12-19, 2018-12-20, 2018-12-21, 2018-12-24, 2018-12-27, 2018-12-28, 2018-12-31, 2019-01-02, 2019-01-03, 2019-01-04, 2019-01-07, 2019-01-08, 2019-01-09, 2019-01-10, 2019-01-11, 2019-01-14, 2019-01-15, 2019-01-16, 2019-01-17, 2019-01-18, 2019-01-21, 2019-01-22, 2019-01-23, 2019-01-24, 2019-01-25, 2019-01-28, 2019-01-29, 2019-01-30, 2019-01-31, 2019-02-01
HKXHKD: 2429602 M1 rows; removed 0 bars on 0 days, 33 whole days (27636 bars)
   whole days removed: 2020-03-18, 2020-03-19, 2020-03-23, 2022-03-15, 2024-09-27, 2024-09-30, 2024-10-02, 2024-10-03, 2024-10-04, 2024-10-07, 2024-10-08, 2024-10-09, 2024-10-10, 2024-10-14, 2024-10-15, 2024-10-16, 2024-10-18, 2024-10-21, 2024-10-22, 2024-10-23, 2024-10-24, 2024-10-25, 2024-10-28, 2024-10-29, 2024-10-30, 2024-10-31, 2024-11-01, 2024-11-04, 2024-11-05, 2024-11-06, 2024-11-07, 2024-11-08, 2024-11-11

### Cross-check rerun (daily, threshold 0.95)
year      2011   2012   2013   2014   2015   2016   2017   2018   2019   2020   2021   2022   2023   2024
market                                                                                                   
AUDJPY   0.998  0.999  0.999  0.996  0.998  0.999  0.994  0.996  0.997  0.998  0.996  0.997  0.998  0.998
EUSTX50    NaN  0.998  0.986  0.989  0.995  0.990  0.974  0.979    NaN    NaN    NaN    NaN    NaN    NaN
HK50       NaN    NaN    NaN    NaN    NaN    NaN    NaN    NaN    NaN    NaN    NaN  0.966  0.963  0.980
US500    0.977  0.980  0.991  0.995  0.991  0.992  0.987  0.995  0.990  0.977  0.989  0.992  0.966  0.983
Failing: none
Days |diff|>5%: {}

### D2 HK50 2011-2021
      days   share  (a) >=95%  offset median %
y                                             
2011     0     NaN      False            0.057
2012   220  0.8318      False           -0.126
2013   246  0.9146      False           -0.114
2014   248  0.8911      False           -0.068
2015   250  0.9160      False           -0.054
2016   249  0.9357      False           -0.086
2017   243  0.8807      False           -0.081
2018   246  0.9146      False           -0.027
2019   244  0.8934      False            0.002
2020   246  0.8943      False           -0.021
2021   247  0.9919       True            0.018
(b) 20-day non-overlapping block return corr 2011-2021: 0.9924 over 130 blocks -> PASS
days outside range per year: {2012: 37, 2013: 21, 2014: 27, 2015: 21, 2016: 16, 2017: 29, 2018: 21, 2019: 26, 2020: 26, 2021: 2}
worst outside days (ATR units beyond Fusion range):
       day    high     low  ind_high   ind_low  excess
2020-03-12 24804.0 23988.4 24682.970 22856.920   2.691
2020-03-16 23524.4 22745.9 23524.920 21572.220   2.637
2020-03-09 25207.0 24922.9 25270.620 24358.370   1.377
2020-03-13 24160.9 22105.9 24734.270 22103.720   1.341
2019-08-05 26618.0 26054.0 26636.269 25527.569   1.250
2020-03-24 22760.4 21979.9 23288.000 22340.620   1.081
2019-06-18 27598.0 27188.0 28078.670 27186.169   1.072
2014-02-04 21630.5 21369.5 22001.000 21338.000   1.071

### D4 EUSTX50 2019: STOXX official data not obtainable by normal means (see DATA.md); no check run

### HK50 diagnostic: outside days, does the HistData session fit the neighbouring Fusion bar?
      prev  next  union3  outside
y                                
2012    13    10      27       37
2013     6     6      17       21
2014     5     6      16       27
2015     7     5      14       21
2016     3     4       9       16
2017     8     4      16       29
2018     7     7      16       21
2019     5     0      23       26
2020     3     3      18       26
2021     1     1       2        2
HistData HKXHKD M1 bars by UTC hour (2012-2020): {0: 11, 1: 97848, 2: 131396, 3: 131788, 4: 763, 5: 129450, 6: 130685, 7: 129564, 8: 48683, 9: 93168, 10: 106279, 11: 105106, 12: 106803, 13: 109478, 14: 111090, 15: 77808, 16: 45386, 17: 56, 18: 16, 19: 16, 20: 19, 21: 15, 22: 9, 23: 14}
```

## Addendum G1 runs: contract rolls (2026-12-24), after commit `2e3f4b1`

**Gas (XNGUSD vs EIA Henry Hub contracts 1 and 2, to 2024-04-05).** The user supplied
`RNGC2d.xls` later on 2026-12-24 [USER-RAN download]. The same G1 measurement was applied, with
the Henry Hub expiry rule from E3. **The method is a blend or unidentified, so this item stops
(G1).**
- **Fusion's prices are actual contract prices:** 92.1% of days lie within 0.5 ATR of contract 1
  or 2 (62–100% per year; lowest in 2024 Q1 and 2020). Not adjusted.
- **The method changed around 2013–14:**
  - **2010–2012:** jumps, mostly on the expiry day itself (switch 0 business days before
    expiry). The jump residual is about the gap, e.g. 2010-10 +3.3 ATR and 2012-11 +2.6 ATR.
  - **From 2015:** a gradual move from contract 1 to 2, typically starting 15–16 business days
    before expiry (about the 5th–9th business day of the month, an index-style roll window).
    The day residuals are small (0.0–0.4 ATR), but the whole gap enters the price over the
    window.
- **Classification:** of 49 classifiable rolls, 38 blend, 8 jump and 3 unclear. That's 16%
  jumps, short of 80%.
- **Signed gap totals per year in ATR** (all cycles):

  | | 2011 | 2012 | 2013 | 2014 | 2015 | 2016 | 2017 | 2018 | 2019 | 2020 | 2021 | 2022 | 2023 | 2024 (Q1) |
  |---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
  | Signed total | +4.51 | +11.21 | +3.93 | +0.14 | +7.39 | +12.15 | +7.74 | −1.05 | +2.58 | **+17.65** | +1.55 | +1.97 | +5.32 | −0.96 |

  - The largest single gaps are +4.85 (2020-10) and +4.58 (2020-09).
  - Gas is mostly in contango, so an unadjusted series gives longs a large false return,
    whether it jumps or blends.
- **After 2024-04-05:** same proposal as for oil (not adopted).

### Gas run output (`runs/run_g_rolls.py XNGUSD`, unclassifiable rows omitted)

```
### Unadjusted-level test: share of days with min(|o1|,|o2|) <= 0.5 ATR
overall 0.921 over 3409 days; {2010: 1.0, 2011: 1.0, 2012: 1.0, 2013: 0.992, 2014: 0.96, 2015: 0.932, 2016: 0.862, 2017: 0.923, 2018: 0.93, 2019: 0.95, 2020: 0.79, 2021: 0.952, 2022: 0.892, 2023: 0.84, 2024: 0.621}

### Roll cycles
    expiry switch_day  bdays_before_expiry           kind  gap_ATR  jump_resid_ATR  days_w_mid  days_g>=0.5
2010-10-27 2010-10-27                  0.0           jump    3.330           3.259           0           21
2011-10-27 2011-10-27                  0.0           jump    1.838           1.616           0           21
2012-02-27 2012-02-27                  0.0           jump    1.174           1.084           0           20
2012-03-28 2012-03-28                  0.0           jump    0.725           0.646           0           22
2012-04-26 2012-04-26                  0.0           jump    0.780           0.841           0           20
2012-05-29 2012-05-08                 14.0        unclear    0.707           0.577           5           20
2012-09-26 2012-09-26                  0.0           jump    1.543           1.285           0           19
2012-11-28 2012-10-29                 20.0           jump    2.632           2.719           0           23
2014-01-29 2014-01-20                  7.0        unclear   -0.594          -0.301           2           10
2015-09-28 2015-09-04                 15.0          blend    0.833           0.116           8           21
2015-10-28 2015-10-06                 16.0          blend    2.100           0.217          10           21
2015-11-25 2015-11-03                 16.0          blend    2.240           0.203           9           19
2015-12-29 2015-12-02                 18.0          blend    0.598           0.228           9           20
2016-02-25 2016-02-02                 16.0          blend    1.002           0.169           5           18
2016-03-29 2016-03-04                 16.0          blend    1.324           0.219           9           22
2016-04-27 2016-04-07                 14.0          blend    0.933           0.169           9           21
2016-05-26 2016-05-05                 15.0          blend    1.811           0.045           9           21
2016-06-28 2016-06-07                 15.0          blend    0.970           0.327           8           14
2016-09-28 2016-09-06                 16.0          blend    1.396           0.011          10           21
2016-10-27 2016-10-11                 12.0          blend    2.123           0.288          10           20
2016-11-28 2016-11-03                 16.0          blend    1.903           0.719           9           19
2017-02-24 2017-02-10                  9.0          blend    0.709           0.248           4           14
2017-03-29 2017-03-07                 16.0          blend    0.846           0.314           8           21
2017-04-26 2017-04-03                 16.0          blend    0.689           0.136           8           19
2017-05-26 2017-05-01                 19.0          blend    0.733           0.291           9           22
2017-09-27 2017-09-08                 13.0          blend    0.829           0.232          10           20
2017-10-27 2017-10-06                 15.0          blend    2.078           0.386          11           21
2017-11-28 2017-11-03                 16.0          blend    1.315           0.221          11           19
2018-01-29 2018-01-02                 18.0          blend   -0.900          -0.011           8           21
2018-02-26 2018-01-31                 17.0          blend   -1.381          -0.798           2            4
2018-10-29 2018-10-01                 20.0          blend    1.207           0.480           9           20
2018-12-27 2018-12-05                 15.0          blend   -1.077          -0.689           6           17
2019-01-29 2019-01-03                 17.0          blend   -0.874          -0.171           9           18
2019-10-29 2019-10-08                 15.0          blend    2.316           0.183          11           22
2019-11-26 2019-11-05                 15.0          blend    0.890           0.137          14           20
2020-03-27 2020-02-28                 20.0          blend    0.589           0.392           5           15
2020-04-28 2020-04-03                 16.0          blend    1.340           0.378          11           21
2020-05-27 2020-05-06                 14.0          blend    2.350           0.404           9           20
2020-06-26 2020-06-05                 15.0          blend    1.075           0.176           8           22
2020-07-29 2020-07-07                 16.0          blend    0.670           0.074           5           13
2020-08-27 2020-08-05                 16.0          blend    1.461           0.386          11           21
2020-09-28 2020-09-09                 13.0          blend    4.582           0.579          11           21
2020-10-28 2020-10-07                 15.0          blend    4.852           0.223          10           22
2020-11-25 2020-10-30                 18.0          blend    1.013           0.194          13           20
2021-04-28 2021-04-12                 12.0          blend    0.721           0.009           9           19
2021-11-26 2021-11-05                 14.0           jump    0.500           0.841           0            4
2022-01-27 2022-01-26                  1.0        unclear   -0.972          -0.113           2           20
2023-12-27 2023-12-20                  4.0          blend   -0.577          -0.658           5            7
2024-02-27 2024-02-27                  0.0          blend    1.151          -0.078           4            5

switch timing (business days before expiry): {0.0: 7, 1.0: 1, 4.0: 1, 7.0: 1, 9.0: 1, 12.0: 2, 13.0: 2, 14.0: 4, 15.0: 9, 16.0: 12, 17.0: 2, 18.0: 3, 19.0: 1, 20.0: 3}

signed total gap per year (ATR), rolls with an identified switch day:
y          2010  2011  2012  2013  2014  2015   2016  2017  2018  2019   2020  2021  2022  2023  2024
rolls      1.00  1.00  6.00   0.0  1.00  4.00   8.00  7.00  4.00  3.00   9.00  2.00  1.00  1.00  1.00
total      3.33  1.84  7.56   0.0 -0.59  5.77  11.46  7.20 -2.15  2.33  17.93  1.22 -0.97 -0.58  1.15
abs_total  3.33  1.84  7.56   0.0  0.59  5.77  11.46  7.20  4.57  4.08  17.93  1.22  0.97  0.58  1.15
max_abs    3.33  1.84  2.63   NaN  0.59  2.24   2.12  2.08  1.38  2.32   4.85  0.72  0.97  0.58  1.15
largest |gap| rolls:
    expiry switch_day  gap_ATR  jump_resid_ATR  kind
2020-10-28 2020-10-07    4.852           0.223 blend
2020-09-28 2020-09-09    4.582           0.579 blend
2010-10-27 2010-10-27    3.330           3.259  jump
2012-11-28 2012-10-29    2.632           2.719  jump
2020-05-27 2020-05-06    2.350           0.404 blend
2019-10-29 2019-10-08    2.316           0.183 blend
2015-11-25 2015-11-03    2.240           0.203 blend
2016-10-27 2016-10-11    2.123           0.288 blend

### All cycles (incl. small gaps): approximate switch day = first day w >= 0.5 after w < 0.5, any |g| (g != 0)
y             2010   2011   2012   2013   2014   2015   2016   2017   2018   2019   2020   2021   2022   2023  2024
cycles        3.00  12.00  12.00  12.00  12.00  12.00  12.00  12.00  12.00  12.00  12.00  12.00  12.00  12.00  3.00
with_switch   2.00  11.00  11.00   8.00   8.00  12.00  12.00  12.00  12.00  12.00  12.00  12.00  10.00   2.00  1.00
signed_total  3.54   4.51  11.21   3.93   0.14   7.39  12.15   7.74  -1.05   2.58  17.65   1.55   1.97   5.32 -0.96
abs_total     3.54   4.98  11.21   4.02   4.57   7.44  12.29   8.06   6.81   6.47  18.55   3.59   4.56   7.57  3.86
max_abs       3.33   1.84   2.74   1.22   1.65   2.24   2.12   2.08   1.38   2.32   4.85   0.72   1.43   1.73  2.41
(cycles without a crossing use g on the expiry day)
```

**Oil (XTIUSD vs EIA contracts 1 and 2, 2010-07 to 2024-04-05). The method is unidentified, so
this item stops (G1).**
- **Fusion's prices are actual contract prices, not an adjusted series.** 97.9% of days lie within
  0.5 ATR of contract 1 or contract 2 (88–100% per year). So "already adjusted" is ruled out.
- **Classification of 160 roll cycles:**
  - 134 are unclassifiable, because the contract-1/contract-2 gap is below 0.5 ATR.
  - Of the 26 classifiable: 19 blend, 5 jump and 2 unclear. That's 19% jumps, short of the 80%
    needed.
  - The switch day falls 0–17 business days before expiry, most often 12–16. That is
    inconsistent with one fixed schedule.
- **Caveat:** the 14:30 settlement vs 17:00 close moves prices by about 0.3 ATR, similar to the
  gaps. So "blend" may partly be timing noise. The evidence can't separate a gradual blend from a
  jump on a varying day.
- **Signed gap totals per year in ATR**, all cycles, with switch days estimated without the gap
  filter:

  | | 2011 | 2012 | 2013 | 2014 | 2015 | 2016 | 2017 | 2018 | 2019 | 2020 | 2021 | 2022 | 2023 | 2024 (Q1) |
  |---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
  | Signed total | +3.37 | +1.77 | +0.28 | −4.04 | +5.23 | +6.21 | +3.22 | −2.16 | +0.57 | +3.51 | −2.25 | −4.24 | −0.39 | −0.21 |

  - Largest single gaps: +1.62 ATR (2020-04, switch on 2020-04-01), −1.39 (2014-07) and +1.27
    (2011-02).
  - If Fusion's series jumps without an offsetting adjustment, a long holding through contango
    rolls gains up to about 6 ATR a year in false return (2016). A short gains in backwardation.
- **Evidence for the user:**
  - Study 1 found Fusion's WTI rolls "smoothly, with no gaps at expiry" (`DATA_FINDINGS.md` §4).
    That fits a gradual blend or an early roll.
  - In April 2020 Fusion was on the June contract by 04-15, before the May expiry (E4).
  - Fusion items 5 and 7 (roll method; pre-2020 history) would settle it.
- **After 2024-04-05: proposed, not adopted.** For rolls after EIA ends, either:
  - obtain contract 1/2 settlements from another source (the user to supply); or
  - estimate each roll from Fusion's own real H1 bars (available from 2021-05), as the jump
    between the last H1 bar on one contract and the first on the next, at the dates the
    2021–2024 EIA comparison establishes.

  Until then, 2024-04 to 12 rolls are unverified.

### Run output (`runs/run_g_rolls.py`, unclassifiable rows omitted)

```
### Unadjusted-level test: share of days with min(|o1|,|o2|) <= 0.5 ATR
overall 0.979 over 3357 days; {2010: 1.0, 2011: 0.988, 2012: 0.996, 2013: 0.988, 2014: 0.996, 2015: 1.0, 2016: 1.0, 2017: 0.996, 2018: 0.969, 2019: 0.988, 2020: 0.937, 2021: 0.996, 2022: 0.884, 2023: 0.988, 2024: 1.0}

### Roll cycles
    expiry switch_day  bdays_before_expiry           kind  gap_ATR  jump_resid_ATR  days_w_mid  days_g>=0.5
2011-02-22 2011-02-17                  2.0           jump    1.275           1.516           1           22
2013-09-20 2013-09-09                  9.0          blend   -0.526          -0.095           2            2
2014-04-22 2014-04-14                  5.0          blend   -0.512          -0.250           3            5
2014-07-22 2014-07-22                  0.0           jump   -1.390          -1.376           0            6
2014-08-20 2014-07-30                 15.0          blend   -0.837          -0.565           5           19
2014-09-22 2014-09-03                 13.0        unclear   -0.592          -0.537           4           13
2014-10-21 2014-10-03                 12.0          blend   -0.685          -0.288           5            9
2015-03-20 2015-02-26                 16.0          blend    0.992           0.237           8           19
2015-04-21 2015-04-02                 12.0          blend    0.654           0.430           7           21
2015-11-20 2015-11-12                  6.0           jump    0.668           0.256           1           11
2015-12-21 2015-12-02                 13.0          blend    0.776           0.183          12           20
2016-01-20 2015-12-23                 17.0          blend    0.504           0.077           9           19
2016-02-22 2016-01-28                 16.0          blend    0.801           0.366           8           22
2016-03-21 2016-03-02                 13.0          blend    0.860           0.377           9           20
2016-04-20 2016-03-29                 16.0          blend    0.665           0.173          10           21
2016-12-20 2016-12-06                 10.0          blend    0.638           0.515           8           19
2017-01-20 2016-12-30                 13.0          blend    0.597           0.076           9           18
2017-09-20 2017-09-01                 12.0          blend    0.531           0.137           2            2
2018-07-20 2018-07-17                  3.0          blend   -0.596          -0.317           4           21
2018-08-21 2018-08-21                  0.0          blend   -0.972           0.135           2           14
2020-04-21 2020-04-01                 13.0          blend    1.616           0.724          12           21
2020-05-19 2020-05-04                 11.0          blend    0.956           0.447           7           13
2021-11-19 2021-11-03                 12.0          blend   -0.644          -0.515           7           18
2022-02-22 2022-02-16                  3.0           jump   -0.748          -1.247           1           17
2022-03-22 2022-03-22                  0.0        unclear   -0.678          -0.420           2           16
2022-04-20 2022-03-28                 16.0           jump   -0.674          -0.443           1            6

switch timing (business days before expiry): {0.0: 3, 2.0: 1, 3.0: 2, 5.0: 1, 6.0: 1, 9.0: 1, 10.0: 1, 11.0: 1, 12.0: 4, 13.0: 5, 15.0: 1, 16.0: 4, 17.0: 1}

signed total gap per year (ATR), rolls with an identified switch day:
y          2011  2012  2013  2014  2015  2016  2017  2018  2019  2020  2021  2022  2023  2024
rolls      1.00   0.0  1.00  5.00  4.00  5.00  2.00  2.00   0.0  2.00  1.00  3.00   0.0   0.0
total      1.27   0.0 -0.53 -4.02  3.09  3.47  1.13 -1.57   0.0  2.57 -0.64 -2.10   0.0   0.0
abs_total  1.27   0.0  0.53  4.02  3.09  3.47  1.13  1.57   0.0  2.57  0.64  2.10   0.0   0.0
max_abs    1.27   NaN  0.53  1.39  0.99  0.86  0.60  0.97   NaN  1.62  0.64  0.75   NaN   NaN
largest |gap| rolls:
    expiry switch_day  gap_ATR  jump_resid_ATR  kind
2020-04-21 2020-04-01    1.616           0.724 blend
2014-07-22 2014-07-22   -1.390          -1.376  jump
2011-02-22 2011-02-17    1.275           1.516  jump
2015-03-20 2015-02-26    0.992           0.237 blend
2018-08-21 2018-08-21   -0.972           0.135 blend
2020-05-19 2020-05-04    0.956           0.447 blend
2016-03-21 2016-03-02    0.860           0.377 blend
2014-08-20 2014-07-30   -0.837          -0.565 blend

### All cycles (incl. small gaps): approximate switch day = first day w >= 0.5 after w < 0.5, any |g| (g != 0)
y              2011   2012   2013   2014   2015   2016   2017   2018   2019   2020   2021   2022   2023  2024
cycles        12.00  12.00  12.00  12.00  12.00  12.00  12.00  12.00  12.00  12.00  12.00  12.00  12.00  3.00
with_switch   12.00  12.00  11.00  12.00  12.00  12.00  11.00  12.00  10.00  12.00  12.00   8.00  10.00  2.00
signed_total   3.37   1.77   0.28  -4.04   5.23   6.21   3.22  -2.16   0.57   3.51  -2.25  -4.24  -0.39 -0.21
abs_total      3.53   1.77   2.21   4.24   5.23   6.21   3.22   2.57   1.00   3.79   2.42   4.31   1.07  0.27
max_abs        1.27   0.25   0.37   0.84   0.99   0.86   0.60   0.97   0.23   1.62   0.64   0.75   0.26  0.17
(cycles without a crossing use g on the expiry day)
```

## Addendum F runs (2026-12-24), after commit `b26ea34`

**Source:** official Hang Seng and Nikkei 225 daily OHLC, from the CRAN R package `quarks` 1.1.6
(datasets `HSI` and `NIK225`, originally from Yahoo Finance) [USER-RAN rule; downloaded
2026-12-24 from cran.r-project.org; stored under `data/raw/hsi_quarks/`]. This is a **secondary
source**. It ends on 2023-12-29. It matches the two closes the user quoted (24,309.07 on
2020-03-12 and 22,663.49 on 2020-03-24). The official STOXX and Hang Seng Indexes sites offer no
free daily history.

**F1(a): 0 of 11 misses. HK50 is cleared for the data gate.** Every flagged Fusion price lies
inside the official high–low range ± 0.25 × ATR. The user had seen 2020-03-12 and 2020-03-24
before setting the rule. The test (a) failure and the E1 condition stay on record.

**F1(b): Fusion HK50 hours.**
- The signed median gap to the official close is near 0 in every year (−0.05 to +0.05 ATR).
- The absolute median is about 0.2 ATR, except 2019 at 0.08. The level gap includes the
  futures-versus-index basis.
- The cleaner test is the correlation of daily returns with the official close: same day
  against next day.
  - **2019-06 to 2020-02: 0.98–1.00 every month.** Fusion's close is the Hong Kong day-session
    close.
  - All other periods: about 0.55–0.85 (next day about 0.0–0.5). Fusion's close comes after the
    Hong Kong session.
- The switches are gradual. The match begins in late May / early June 2019 and breaks down
  through March 2020 (the last close-matching days are about 2020-03-19 to 03-24).

**F1(c): the hypothesis holds only for 2019-06 to about 2020-03.**
- **Correction to E1 above:** the reading "the flagged closes are a 4–5 hour timing gap" was
  wrong for the 2019–2020 days. In that period Fusion's HK50 close was the Hong Kong day close.
  It did not include the US session (e.g. the roughly 9% US moves on 2020-03-12 and 03-24 are
  missing from Fusion's closes).
- **Disclosure:** from about 2019-06 to 2020-03, HK50 closes are **earlier prices** (about 08:00
  UTC) than their assumed close (17:00 NY). Before that, the closes lie between the Hong Kong
  session and the next one, as assumed.
- **No lookahead:**
  - A close that is earlier than assumed means the decision at the assumed close uses older
    information, never newer. The fill is at the next bar's open.
  - For the old-close period (bars to 2018-03-09), Fusion's close D is nearer HistData's next
    session **open** than its next session **close** on 67–80% of days in every year
    (2011: 67%), so the bars don't contain the next Hong Kong session.
  - The high next-day correlation in 2011 reflects US overnight moves.
- **JPN225** (HistData, built at 17:00 NY) vs the official Nikkei close: median |gap|
  0.24–0.35 ATR every year 2015–23, consistent with a late close as built. No sign of an early
  close. (Fusion JPN225 D1 in 2019: 0.15; not a price source.)
- **EUSTX50:** Fusion's close matches HistData at 17:00 NY better than at the 17:30 Frankfurt
  cash close every year 2013–18 (0.05–0.21 vs 0.19–0.31 ATR; 2012 equal). It closes as
  assumed.

**F2:** the AUDJPY 2020-03-09 bar is kept with no repair. It stays listed as suspected, with the
HistData low of 64.356 (01:50 UTC) as supporting evidence.

**F4: contract rolls (XTIUSD, XNGUSD). Proposed rule, not adopted.**
- **Pre-registration:**
  - §3 requires a roll check before any backtest ("test for clustering of jumps on roll days");
    it has **not** been run.
  - The data-pipeline row says a roll jump must not become a fake return.
  - Nothing says how a jump would be handled.
- **Fusion question:** pending item 5 asks how the roll is applied (price adjustment, cash
  adjustment or swap), and on which dates. Item 7 asks how the pre-2020 history was rolled.
- **What the EIA files allow:**
  - **Oil:** contracts 1 and 2 give each day which contract Fusion's close is nearer (as in E4).
    A switch marks a roll date, and CL2 − CL1 on that day is the roll gap Fusion would show if
    unadjusted.
  - **Gas:** contract 1 only. A roll shows as Fusion's gap to CL1 collapsing at expiry, which
    gives an approximate roll date but not the gap size. EIA publishes Henry Hub contracts
    2–4 (`RNGC2d.xls` …) [UNVERIFIED]; with contract 2, gas can be tested like oil.
- **Proposed rule:**
  1. **Roll days:** the days on which Fusion switches contract (oil from CL1/CL2; gas once
     contract 2 is supplied).
  2. **Roll residual** on each roll day: Fusion's return minus the return of the contract it
     holds after the switch, in ATR(100).
  3. **Pass** if the median |residual| on roll days is ≤ 0.25 ATR **and** ≤ 2 × the median on
     other days. The comparison accounts for the 14:30 vs 17:00 timing difference.
  4. **If it fails,** the backtest must not trade on roll jumps: signals use a series
     back-adjusted by the roll gap, and P&L uses Fusion's prices plus the roll adjustment Fusion
     applies to positions, per its answer to item 5.
  5. Settle before unblinding.

### Run output (`runs/run_f.py`)

```
### F1(a) 11 flagged HK50 prices vs official Hang Seng range +- 0.25 x ATR(100) (source: CRAN quarks 1.1.6 HSI, from Yahoo Finance)
       day field  fusion  off_low  off_high  off_same_field result
2017-06-01 close 25906.0  25614.6   25834.8         25809.2 inside
2019-06-18 close 27504.0  27201.0   27584.1         27498.8 inside
2019-08-05 close 26108.0  26086.9   26502.6         26151.3 inside
2019-08-23 close 26162.0  25940.4   26241.2         26179.3 inside
2020-03-12 close 24286.4  24117.9   24657.7         24309.1 inside
2020-03-16 close 22749.9  22842.2   23631.5         23063.6 inside
2020-03-18 close 22344.9  22167.4   23425.0         22291.8 inside
2020-03-24 close 22605.4  22383.2   22753.0         22663.5 inside
2012-05-22  open 19068.9  19002.6   19182.7         19061.4 inside
2014-02-04  open 21430.2  21388.6   21609.6         21561.7 inside
2020-03-16  open 23387.9  22842.2   23631.5         23317.8 inside
misses: 0

### F1(b) Fusion close - official close, in ATR (median per year), and lag check
        n  med_signed  med_abs  share_within_0p1
y                                               
2011   66         NaN      NaN             0.000
2012  246      -0.023    0.204             0.248
2013  244       0.004    0.239             0.238
2014  247      -0.011    0.178             0.312
2015  247      -0.016    0.210             0.251
2016  245      -0.018    0.211             0.233
2017  246       0.052    0.198             0.276
2018  246      -0.018    0.259             0.183
2019  246      -0.033    0.077             0.589
2020  248      -0.050    0.166             0.302
2021  247      -0.023    0.181             0.304
2022  246      -0.031    0.256             0.240
2023  243      -0.002    0.234             0.280
median |gap| by quarter: 2011Q3:nan 2011Q4:nan 2012Q1:0.19 2012Q2:0.28 2012Q3:0.13 2012Q4:0.2 2013Q1:0.21 2013Q2:0.26 2013Q3:0.22 2013Q4:0.25 2014Q1:0.2 2014Q2:0.14 2014Q3:0.16 2014Q4:0.24 2015Q1:0.2 2015Q2:0.19 2015Q3:0.22 2015Q4:0.23 2016Q1:0.26 2016Q2:0.25 2016Q3:0.18 2016Q4:0.19 2017Q1:0.16 2017Q2:0.14 2017Q3:0.23 2017Q4:0.26 2018Q1:0.42 2018Q2:0.24 2018Q3:0.24 2018Q4:0.23 2019Q1:0.19 2019Q2:0.1 2019Q3:0.05 2019Q4:0.07 2020Q1:0.12 2020Q2:0.26 2020Q3:0.17 2020Q4:0.14 2021Q1:0.2 2021Q2:0.14 2021Q3:0.17 2021Q4:0.24 2022Q1:0.31 2022Q2:0.25 2022Q3:0.18 2022Q4:0.27 2023Q1:0.25 2023Q2:0.19 2023Q3:0.25 2023Q4:0.2

### F1(c) EUSTX50 and JPN225: does the bar close at the assumed time?
JPN225 (HistData-built 17:00 NY) vs official Nikkei close, median |gap| ATR by year: {2015: 0.32, 2016: 0.26, 2017: 0.27, 2018: 0.29, 2019: 0.24, 2020: 0.25, 2021: 0.26, 2022: 0.35, 2023: 0.31}
JPN225_FUSION (Fusion D1) vs official Nikkei close, median |gap| ATR by year: {2019: 0.15, 2020: 0.26, 2021: 0.26, 2022: 0.35, 2023: 0.31}
EUSTX50 Fusion close vs HistData at 17:00 NY / at 17:30 Frankfurt, median |gap| ATR by year:
y       2012   2013   2014   2015   2016   2017   2018
g17    0.123  0.051  0.059  0.050  0.104  0.198  0.212
gcash  0.123  0.189  0.222  0.208  0.194  0.255  0.309

### F1(b) hours test: correlation of Fusion HK50 daily returns with official Hang Seng returns, same day vs next day
y                   2011   2012   2013   2014   2015   2016   2017   2018   2019   2020   2021   2022   2023
same_day           0.374  0.643  0.653  0.690  0.766  0.606  0.707  0.642  0.902  0.756  0.758  0.708  0.677
official_next_day  0.635  0.267  0.349  0.225  0.305  0.342  0.267  0.231  0.137  0.096  0.148  0.350  0.319
same-day corr by half-year: 2011H2:0.37 2012H1:0.66 2012H2:0.62 2013H1:0.62 2013H2:0.68 2014H1:0.68 2014H2:0.70 2015H1:0.79 2015H2:0.75 2016H1:0.61 2016H2:0.59 2017H1:0.69 2017H2:0.72 2018H1:0.56 2018H2:0.72 2019H1:0.81 2019H2:0.99 2020H1:0.76 2020H2:0.75 2021H1:0.76 2021H2:0.75 2022H1:0.72 2022H2:0.69 2023H1:0.71 2023H2:0.64

### F1(c) lookahead test, old-close period (bars to 2018-03-09): Fusion close D vs HistData D+1 session open (~01:30 UTC) and close (~08:00 UTC)
y         2011   2012   2013   2014   2015   2016   2017   2018
to_open    NaN  0.178  0.180  0.163  0.116  0.111  0.146  0.186
to_close   NaN  0.292  0.301  0.338  0.384  0.315  0.357  0.572
share of days closer to next open than next close: {2011: 0.0, 2012: 0.564, 2013: 0.643, 2014: 0.686, 2015: 0.762, 2016: 0.803, 2017: 0.772, 2018: 0.8}
same test in %, median by year:
y              2011   2012   2013   2014   2015   2016   2017   2018
to_open_pct   0.424  0.329  0.290  0.236  0.215  0.217  0.172  0.220
to_close_pct  0.899  0.578  0.488  0.488  0.701  0.667  0.408  0.734
2011 share closer to next open: 0.671

### F1(b) monthly same-day / next-day correlation, 2018-07 .. 2021-06
      2018-07  2018-08  2018-09  2018-10  2018-11  2018-12  2019-01  2019-02  2019-03  2019-04  2019-05  2019-06  2019-07  2019-08  2019-09  2019-10  2019-11  2019-12  2020-01  2020-02  2020-03  2020-04  2020-05  2020-06  2020-07  2020-08  2020-09  2020-10  2020-11  2020-12  2021-01  2021-02  2021-03  2021-04  2021-05  2021-06
same     0.79     0.77     0.75     0.75     0.53     0.82     0.84     0.65     0.60     0.83     0.76     1.00     0.99     0.98     0.99     0.98     0.99     0.99     0.99     0.98     0.75     0.71     0.70     0.62     0.78     0.87     0.61     0.72     0.67     0.75     0.69     0.81     0.84     0.79     0.59     0.76
next     0.33     0.47     0.39    -0.06     0.25     0.18     0.03    -0.02     0.67    -0.10    -0.53     0.19    -0.06     0.39    -0.08    -0.09     0.15    -0.05    -0.01    -0.02    -0.06     0.12     0.32     0.10     0.01     0.21     0.19     0.01     0.19     0.33     0.04    -0.06    -0.28    -0.11     0.38     0.22

### F1(b) switch dates: rolling 10-day median |Fusion close / official close - 1| (%), 2019-04 .. 2020-05
day      2019-05-15  2019-05-16  2019-05-17  2019-05-20  2019-05-21  2019-05-22  2019-05-23  2019-05-24  2019-05-27  2019-05-28  2019-05-29  2019-05-30  2019-05-31  2019-06-03  2019-06-04  2019-06-05  2019-06-06  2019-06-10  2019-06-11  2019-06-12  2019-06-13  2019-06-14  2019-06-17  2019-06-18  2019-06-19  2019-06-20
gap_pct       0.218       0.671       0.060       0.555       0.053       0.270       0.186       0.301       0.186       0.058       0.083       0.077       0.190       0.252       0.129       0.069       0.034       0.013       0.124       0.166       0.160       0.054       0.036       0.019       0.043       0.027
roll10        0.308       0.245       0.219       0.245       0.219       0.202       0.186       0.135       0.186       0.186       0.186       0.158       0.106       0.080       0.080       0.103       0.126       0.126       0.096       0.061       0.049       0.040       0.049       0.049       0.045       0.043
day      2020-02-20  2020-02-21  2020-02-24  2020-02-25  2020-02-26  2020-02-27  2020-02-28  2020-03-02  2020-03-03  2020-03-04  2020-03-05  2020-03-06  2020-03-09  2020-03-10  2020-03-11  2020-03-12  2020-03-13  2020-03-16  2020-03-17  2020-03-18  2020-03-19  2020-03-20  2020-03-23  2020-03-24  2020-03-25  2020-03-26  2020-03-27  2020-03-30  2020-03-31  2020-04-01  2020-04-02  2020-04-03  2020-04-06  2020-04-07  2020-04-08  2020-04-09
gap_pct       0.226       0.214       0.134       0.141       0.024        0.35       0.362       0.073       0.007       0.159       0.299       0.259       0.138       0.189       0.504       0.093       1.997       1.360       0.515       0.238       0.010       0.856       0.269       0.256       0.384       3.651       3.046       1.430       0.903       2.750       0.349       0.808       1.088       1.191       0.634       0.016
roll10        0.090       0.094       0.137       0.137       0.137        0.15       0.150       0.150       0.150       0.174       0.224       0.174       0.174       0.224       0.279       0.279       0.249       0.371       0.386       0.386       0.326       0.449       0.449       0.449       0.620       0.879       0.879       0.855       0.995       1.139       1.139       0.995       0.855       0.855       0.754       0.667
```

## Addendum E runs (2026-12-24), after commit `292b7fe`

The EIA files `RCLC1d.xls`, `RCLC2d.xls` and `RNGC1d.xls` [USER-RAN download, 2026-12-24] are in
`data/raw/eia/` (gitignored). They end on 2024-04-05. They confirm contract 1 at −37.63
(2020-04-20) and 10.01 (04-21), and contract 2 at 11.57 (04-21).

**E2 (cleaning limited to ETXEUR from 2018-12-17):**
- Restoring the days changes nothing material.
- All daily cross-checks pass:
  - US500: 0.966–0.995;
  - EUSTX50 2012–18: 0.974–0.998;
  - HK50 2022–24: 0.963–0.985.
- HK50 D2: (a) is 0.83–0.94 in 2012–2020 (2020 is now 0.888) and still fails; (b) is 0.992.

**E1 (HK50): the stop criteria fired. Stopped as instructed.**
- No Fusion open or close lies outside its own range.
- **|Fusion close − HistData last price| > 1 ATR on 8 days:** 2017-06-01, 2019-06-18,
  2019-08-05, 2019-08-23, and 2020-03-12/16/18/24.
  - HistData's last price is at about 16:59 UTC, 4–5 hours before Fusion's close (21:00–22:00
    UTC). The pre-set criterion compares those two times.
  - The gap goes both ways (e.g. 2020-03-12: Fusion 24,286 vs HistData 22,859; 2020-03-24:
    22,605 vs 23,172).
- **|Fusion open − HistData's first price| > 1 ATR on 3 days:**
  - 2012-05-22 (19,069 vs 18,608);
  - 2014-02-04 (21,430 vs 22,001; the HistData first price is also its high, a round 22,001.0);
  - 2020-03-16 (23,388 vs 22,878).
- The 20 worst misses are in the output below. 13 of them are in Feb–Mar 2020 or Aug 2019.

**E6:** HK50 has no usable test-(a) days in 2011 because Fusion's HK50 starts on 2011-09-26. The
ATR(100) at the previous close first exists on 2012-02-15. HistData has data for 67 of the 70
Fusion bars in 2011, so the gap is the ATR warm-up, not missing data.

**E3 (XNGUSD vs EIA Henry Hub contract 1): every checkable year passes.**
- 5-day correlations 2011–2023 are 0.975–0.997.
- 195 windows were kept and 506 dropped near expiry.
- 2009, 2010 and **2024 are unchecked** (fewer than 10 windows; EIA ends 2024-04-05). So
  XNGUSD's 2024 is unchecked in the test period.

**E4 (WTI April 2020):**
- Through 2020-04-21, Fusion XTIUSD tracked contract 2 (the June contract): close 20.931 vs
  20.43 on 04-20, and 13.009 vs 11.57 on 04-21.
- From 04-22 it tracked contract 1, which is June after May's expiry on 04-21.
- **Correction (Addendum K4, 2026-12-24):** Fusion followed June well before 04-15. Its close was
  nearer EIA contract 2 on 2020-04-01 and on every day from 2020-04-03; it was nearer contract 1
  up to 2020-03-31 and on 04-02 (table "E4 extension" below; EIA settles 14:30 NY, Fusion
  closes 17:00 NY). An earlier builder note said "from 04-08"; that was wrong (it had only
  looked from 04-08).
- **Fusion never showed the −37.63 May settlement.** It had rolled before expiry. The 7.393 low
  on 04-21 is in the June contract and is plausible. Not a bad print.

**E5 (bad-print listing; list only, no repairs):** 7 rows over 8 × ATR, covering **6 market-days**
(corrected under F3: XNGUSD 2018-11-15 appears twice, as its low and its close).
- **5 market-days (6 rows)** are confirmed by the independent source: US500 2018-02-05, XAGUSD 2020-03-16, XTIUSD
  2020-03-09, and XNGUSD 2018-11-14 and 2018-11-15 (×2).
- **1 is listed as suspected:** the AUDJPY low on 2020-03-09 (−8.4 ATR). The pre-set source
  (AUDUSD × USDJPY close) moved only −3.6 ATR. For information, outside the rule: HistData
  AUDJPY M1 shows a low of 64.356 at 01:50 UTC that day, against Fusion's 64.145. It looks
  genuine (the March 2020 yen surge), but under the rule it stays listed.

### Run output (`runs/run_e.py`)

```
### E2 cleaning: 10% bar step on all; whole-day removal only ETXEUR from 2018-12-17
SPXUSD: removed 0 of 4061024 M1 rows (bar step removed 0)
ETXEUR: removed 22163 of 1294279 M1 rows (bar step removed 0)
HKXHKD: removed 0 of 2429602 M1 rows (bar step removed 0)
year      2011   2012   2013   2014   2015   2016   2017   2018  2019   2020   2021   2022   2023   2024
market                                                                                                  
EUSTX50    NaN  0.998  0.986  0.989  0.995  0.990  0.974  0.979   NaN    NaN    NaN    NaN    NaN    NaN
HK50       NaN    NaN    NaN    NaN    NaN    NaN    NaN    NaN   NaN    NaN    NaN  0.970  0.963  0.985
US500    0.977  0.980  0.991  0.995  0.991  0.992  0.987  0.995  0.99  0.991  0.989  0.992  0.966  0.983
Failing (<0.95): none
Days |diff|>5%: none

HK50 D2(a) with restored days:
y      2011      2012      2013      2014     2015      2016      2017      2018      2019      2020      2021
days    0.0  220.0000  246.0000  248.0000  250.000  249.0000  243.0000  246.0000  244.0000  249.0000  247.0000
share   NaN    0.8318    0.9146    0.8911    0.916    0.9357    0.8807    0.9146    0.8934    0.8876    0.9919
HK50 D2(b) with restored days: 0.9924 over 130 blocks

### E1 HK50: 20 worst misses 2011-2021 (excess in ATR beyond Fusion's range)
       day  fu_open  fu_high  fu_low  fu_close  hd_first  hd_high  hd_low  hd_last hd_last_time  excess
2020-03-12  24753.0  24804.0 23988.4   24286.4   24656.6  24683.0 22856.9  22858.5        16:43     2.7
2020-03-16  23387.9  23524.4 22745.9   22749.9   22877.5  23524.9 21572.2  22206.8        16:59     2.6
2020-03-18  22790.4  23356.9 22251.9   22344.9   22726.8  23359.9 21593.2  21711.8        16:59     1.4
2020-03-09  24959.5  25207.0 24922.9   25005.9   25147.5  25270.6 24358.4  24847.9        16:59     1.4
2020-03-13  22434.5  24160.9 22105.9   23552.9   22408.5  24734.3 22103.7  23475.4        16:59     1.3
2019-08-05  26592.0  26618.0 26054.0   26108.0   26617.4  26636.3 25527.6  25531.6        16:59     1.2
2020-03-24  22078.9  22760.4 21979.9   22605.4   22491.1  23288.0 22340.6  23171.8        16:59     1.1
2019-06-18  27280.0  27598.0 27188.0   27504.0   27272.1  28078.7 27186.2  27974.4        16:59     1.1
2014-02-04  21430.2  21630.5 21369.5   21510.8   22001.0  22001.0 21338.0  21512.0        15:00     1.1
2020-02-24  27037.5  27132.9 26778.9   26784.9   27049.3  27109.2 26363.1  26535.9        16:59     1.0
2019-08-23  26000.0  26224.0 25910.0   26162.0   25977.9  26222.3 25490.7  25549.7        16:59     1.0
2020-03-23  21658.4  22058.9 21336.5   21754.4   21301.1  22523.8 21286.3  21984.0        16:59     1.0
2020-03-20  21788.4  22690.9 21748.4   22609.9   22101.1  23149.0 22057.0  22491.5        16:59     1.0
2019-12-12  26786.0  27058.5 26773.0   26985.5   26742.1  27432.6 26742.1  27134.6        16:59     0.9
2019-08-13  25465.0  25598.0 25232.0   25304.0   25486.9  25982.4 25130.0  25676.3        16:59     0.9
2020-02-05  26831.3  26871.4 26561.9   26713.9   26792.1  27222.5 26566.6  26971.7        16:59     0.9
2020-03-06  26338.0  26391.9 26002.9   26078.9   26359.5  26380.8 25657.8  25734.0        16:59     0.8
2020-01-31  26746.3  26814.9 26298.4   26350.9   26706.4  26794.2 25959.3  26032.4        16:59     0.8
2019-08-12  25808.0  26076.0 25648.0   25695.0   25809.8  26085.7 25290.0  25392.7        16:59     0.8
2012-05-18  18942.2  19018.6 18597.5   18707.6   18803.0  18803.0 18250.0  18619.0        08:14     0.8
Stop criteria: open/close outside own range: 0; |close - HD last| > 1 ATR (2013+ miss days): 8; |open - HD first| > 1 ATR (miss days): 3
  flagged by close:
       day  fu_open  hd_first  fu_close  hd_last hd_last_time  atr_prev
2017-06-01  25651.9   25476.0   25906.0  25604.0        15:44     286.6
2019-06-18  27280.0   27272.1   27504.0  27974.4        16:59     448.6
2019-08-05  26592.0   26617.4   26108.0  25531.6        16:59     421.2
2019-08-23  26000.0   25977.9   26162.0  25549.7        16:59     428.5
2020-03-12  24753.0   24656.6   24286.4  22858.5        16:43     420.5
2020-03-16  23387.9   22877.5   22749.9  22206.8        16:59     445.0
2020-03-18  22790.4   22726.8   22344.9  21711.8        16:59     457.1
2020-03-24  22078.9   22491.1   22605.4  23171.8        16:59     488.1
  flagged by open:
       day  fu_open  hd_first  fu_close  hd_last hd_last_time  atr_prev
2012-05-22  19068.9   18608.0   18950.9  18663.0        08:14     431.5
2014-02-04  21430.2   22001.0   21510.8  21512.0        15:00     345.8
2020-03-16  23387.9   22877.5   22749.9  22206.8        16:59     445.0

### E6 HK50 2011
Fusion HK50 first bar: 2011-09-26 | bars in 2011: 70 | first bar with ATR(100) at previous close: 2012-02-15
HistData HKXHKD first M1: 2010-11-15 06:26:00+00:00 | M1 rows in 2011: 73667
2011 Fusion bars with HistData bars in window: 67 | with both HistData bars and ATR: 0

### E3 XNGUSD vs EIA Henry Hub contract 1: 5-trading-day non-overlapping windows
common dates 2009-11-11 -> 2024-04-05; windows kept 195, dropped near expiry 506
year          2009       2010   2011   2012   2013   2014   2015   2016   2017   2018   2019  2020  2021   2022  2023       2024
windows        1.0        8.0   14.0   14.0   14.0   15.0   14.0   13.0   14.0   15.0   13.0  14.0  14.0   14.0  14.0        4.0
corr           NaN        NaN  0.995  0.975  0.997  0.983  0.976  0.984  0.989  0.996  0.988  0.98  0.98  0.989  0.99        NaN
pass     unchecked  unchecked   PASS   PASS   PASS   PASS   PASS   PASS   PASS   PASS   PASS  PASS  PASS   PASS  PASS  unchecked

### E4 extension (Addendum K4): XTIUSD 25 March - 14 April 2020 vs EIA contracts 1 and 2
              open    high     low   close    cl1    cl2 nearer
2020-03-25  24.663  25.611  23.402  24.751  24.49  27.16    CL1
2020-03-26  24.970  25.164  22.964  23.735  22.60  25.71    CL1
2020-03-27  23.998  24.052  21.733  22.572  21.51  25.15    CL1
2020-03-30  21.979  21.997  20.528  21.469  20.09  24.09    CL1
2020-03-31  21.653  23.214  21.430  21.572  20.48  24.51    CL1
2020-04-01  21.690  22.694  21.367  22.338  20.31  23.74    CL2
2020-04-02  22.623  28.483  22.083  25.765  25.32  28.05    CL1
2020-04-03  25.892  30.132  24.807  29.838  28.34  30.90    CL2
2020-04-06  27.380  29.777  27.108  28.343  26.08  29.98    CL2
2020-04-07  28.578  29.468  26.321  26.939  23.63  28.69    CL2
2020-04-08  27.197  29.085  26.911  28.902  25.09  30.17    CL2
2020-04-09  29.161  31.273  26.341  26.859  22.76  28.82    CL2
2020-04-13  28.094  29.043  26.684  27.517  22.41  29.26    CL2
2020-04-14  27.858  28.364  25.629  26.248  20.11  27.40    CL2

### E4 XTIUSD 15-30 April 2020 vs EIA contracts 1 and 2 (settle 14:30 NY; Fusion close 17:00 NY)
              open    high     low   close    CL1    CL2 nearer
day                                                            
2020-04-15  26.555  26.869  24.573  25.136  19.87  26.04    CL2
2020-04-16  25.440  25.922  24.004  24.878  19.87  25.53    CL2
2020-04-17  25.317  25.871  23.609  24.161  18.27  25.03    CL2
2020-04-20  24.329  24.545  19.849  20.931 -37.63  20.43    CL2
2020-04-21  20.872  22.472   7.393  13.009  10.01  11.57    CL2
2020-04-22  12.343  16.470  10.505  14.627  13.78  20.69    CL1
2020-04-23  14.866  18.711  13.914  17.248  16.50  21.44    CL1
2020-04-24  17.388  18.578  16.322  17.648  16.94  21.22    CL1
2020-04-27  17.694  17.817  13.117  13.945  12.78  18.08    CL1
2020-04-28  14.073  14.891  11.784  14.296  12.34  17.60    CL1
2020-04-29  14.391  17.699  13.871  16.550  15.06  19.12    CL1
2020-04-30  16.816  20.448  16.804  20.121  18.84  21.85    CL1

### E5 bad-print candidates (move > 8 x ATR(100) from previous close), to 2024-12-31
market        day field  move_ATR  indep_ATR                source             verdict
 US500 2018-02-05   low      -8.9       -8.9           HistData M1           confirmed
AUDJPY 2020-03-09   low      -8.4       -3.6 AUDUSD x USDJPY close SUSPECTED BAD PRINT
XAGUSD 2020-03-16   low      -9.3       -8.0           HistData M1           confirmed
XTIUSD 2020-03-09   low      -8.2       -5.9            EIA settle           confirmed
XNGUSD 2018-11-14  high      10.5        9.0            EIA settle           confirmed
XNGUSD 2018-11-15   low      -9.4       -8.8            EIA settle           confirmed
XNGUSD 2018-11-15 close      -9.3       -8.8            EIA settle           confirmed
```

## Gate review of the Study 2 data code (2026-12-24, gate-reviewer, approved by the user)

**No critical findings.** Code checked and clean:
- Sunday fold R1;
- real close times (DST, inclusive boundary dates);
- `known_at` / `check_point_in_time`;
- financing nights;
- holdout guard and counts-only `holdout_counts`;
- the empty-session fix;
- D3 cleaning (uses the file's own prices only);
- the containment window and the non-overlapping blocks.

The reviewer planted 31 errors in memory; the tests caught 24.

**Fixed after the review (tests only; no code or result changed).** Each new test was checked
against the reviewer's planted error and catches it:
- The empty-session regression test didn't exercise the bug (the median stayed at 60). It now
  cuts the independent data before mid-year, so the median is 0.
- New tests: the independent move is scaled to Fusion's price (10× level); the ATR is taken at
  the previous close (huge range on the candidate bar); holdout blockers alone refuse the holdout.
- The run scripts are now in `studies/s2_daily/runs/` so they can be audited.

**Open, minor:**
- HistData M1 is stamped with each bar's opening time, so a lookup at `close_utc` can take the
  bar that opens exactly at the close, up to one minute late. This affects checking only, and
  the effect is negligible; it would change only the checking code.
- Several cross-check tests are loose: the range window side, the ATR shift in containment, the
  D3 reference using rejected days, and the server-day definition.
- No Study 2 currency-conversion path exists yet. C5 for rates is tested only through the generic
  `check_point_in_time` and must be wired through `real_close_utc` when the engine is built.

## Addendum C runs (2026-12-24), after commit `0804746`

**Verification bug, found and fixed before use:**
- The first verification run marked EUSTX50 low-tick bars from 2019 on as verified with no
  independent data (0 ≥ 0.5 × 0 counted as a full session, and the stale last price as
  agreement). It also gave XTIUSD January 2012 no ATR warm-up.
- Both are fixed in `verify_low_tick`, with a regression test. The discarded run fed nothing.

**D1 checks with C2 verification (JPN225 from 2015, C3):**
- **XTIUSD 2012 now passes.** 2012-01-04/05/06/09 verified against HistData WTI at 00:00 UTC
  (0.035–0.083 × ATR). 2012-01-02 (no independent data) and 2012-01-03 (0.53 × ATR) stay
  partial, so 0.8%: FLAG.
- **EUSTX50 2019 still FAILS.** HistData ETXEUR ends 2019-02-01, so its October and November
  2019 low-tick bars can't verify.
- Every other market passes. JPN225 passes 2015–24 (FLAGs 2015–17).

**Cross-check (B6 thresholds; independent closes at Fusion's real close, C5).** Failing
market-years:
- **HK50, 2011–2021 (0.43–0.94).** HistData's Hang Seng covers only the Hong Kong cash session,
  while Fusion's close (17:00 NY) includes the night session. 2022–24 pass (0.96–0.985).
- **EUSTX50 2018 (0.061).** The HistData ETXEUR 2018 file contains prices up to 9,222, against
  Fusion's 2,955–3,674: a contaminated independent file.
- **AUDJPY 2013 (0.880).** HistData AUDJPY is missing almost all of 2012 (24 days) and jumps 8%
  on 2013-01-02 (see C7).
- XNGUSD is unchecked (no source). EUSTX50 covers 2010-11 to 2019-01 only (C6).
- All other market-years pass. Days with an absolute return difference above 5% are listed in
  the run output below.

**C7, AUDJPY:**
- Against Study 1's cleaned AUDUSD × USDJPY, Fusion AUDJPY correlates 0.994–0.999 in every year,
  with level differences of 0.01–0.05% (median).
- HistData AUDJPY matches equally well except 2012 (24 days of data) and 2013 (0.879, caused by
  the 2013-01-02 jump after the gap).
- Lead/lag correlations are about 0 in every year, so timing is not the cause.
- **The fault is missing prices in HistData's AUDJPY, not Fusion.** The earlier 0.84–0.86 came
  from the close-time test, whose windows (2010-09 to 2014-09) spanned that gap.

**Correlation check to 2024-12-31 (C9)** (report only; it can't change the universe or the caps):
- JPN225 starts on **2015-07-31** (C3).
- Mean correlation within the equity cluster is 0.59 (AUDJPY 0.45–0.68 with the indices); metals
  0.79; energy 0.09.
- **USDJPY correlates 0.50 with JPN225, 0.56 with AUDJPY, 0.34 on average with the equity cluster
  and −0.32 with metals.**
- Effective independent bets: **4.55 of 10** (from 2015-07-31), 4.94 of 9 without JPN225
  (2013–24), and by sub-period 4.69 / 3.92 / 4.10 / 5.22.

### Run output

```
### 1. Checks rerun with C2 verification (JPN225 from 2015)
US500    verified 1 low-tick bars; FAIL years: none
EUSTX50  verified 0 low-tick bars; FAIL years: 2019 (partial bars >2%)
HK50     verified 0 low-tick bars; FAIL years: none
XAUUSD   verified 0 low-tick bars; FAIL years: none
XAGUSD   verified 1 low-tick bars; FAIL years: none
USDJPY   verified 0 low-tick bars; FAIL years: none
AUDJPY   verified 1 low-tick bars; FAIL years: none
XTIUSD   verified 4 low-tick bars; FAIL years: none
XNGUSD   verified 0 low-tick bars; FAIL years: none
JPN225   verified 0 low-tick bars; FAIL years: none
Low-tick candidates and verification:
  US500    2014-01-01 indep_M1=1 (yr median 914) full=False diff=0.198 ATR -> stays partial
  US500    2015-01-01 indep_M1=36 (yr median 1088) full=False diff=0.021 ATR -> stays partial
  US500    2016-12-26 indep_M1=25 (yr median 1106) full=False diff=0.000 ATR -> stays partial
  US500    2018-01-01 indep_M1=42 (yr median 1233) full=False diff=0.007 ATR -> stays partial
  US500    2020-01-20 indep_M1=752 (yr median 1327) full=True diff=0.024 ATR -> VERIFIED
  US500    2021-03-25 indep_M1=1327 (yr median 1313) full=True diff=0.250 ATR -> stays partial
  EUSTX50  2012-08-06 indep_M1=nan (yr median 578) full=False diff=nan ATR -> stays partial
  EUSTX50  2017-10-03 indep_M1=136 (yr median 493) full=False diff=0.001 ATR -> stays partial
  EUSTX50  2019-10-25 indep_M1=0 (yr median 0) full=False diff=0.023 ATR -> stays partial
  EUSTX50  2019-10-28 indep_M1=0 (yr median 0) full=False diff=0.093 ATR -> stays partial
  EUSTX50  2019-11-25 indep_M1=0 (yr median 0) full=False diff=0.404 ATR -> stays partial
  EUSTX50  2019-11-26 indep_M1=0 (yr median 0) full=False diff=0.005 ATR -> stays partial
  EUSTX50  2019-11-27 indep_M1=0 (yr median 0) full=False diff=0.100 ATR -> stays partial
  EUSTX50  2019-11-28 indep_M1=0 (yr median 0) full=False diff=0.177 ATR -> stays partial
  EUSTX50  2019-11-29 indep_M1=0 (yr median 0) full=False diff=0.241 ATR -> stays partial
  EUSTX50  2020-01-20 indep_M1=0 (yr median 0) full=False diff=0.151 ATR -> stays partial
  EUSTX50  2021-03-25 indep_M1=0 (yr median 0) full=False diff=0.032 ATR -> stays partial
  HK50     2015-01-01 indep_M1=0 (yr median 750) full=False diff=0.187 ATR -> stays partial
  HK50     2016-12-26 indep_M1=0 (yr median 764) full=False diff=0.009 ATR -> stays partial
  HK50     2017-01-02 indep_M1=0 (yr median 759) full=False diff=0.241 ATR -> stays partial
  HK50     2017-12-25 indep_M1=0 (yr median 759) full=False diff=0.056 ATR -> stays partial
  HK50     2019-09-05 indep_M1=203 (yr median 840) full=False diff=0.363 ATR -> stays partial
  XAUUSD   2013-12-25 indep_M1=0 (yr median 1389) full=False diff=0.113 ATR -> stays partial
  XAUUSD   2013-12-26 indep_M1=645 (yr median 1389) full=False diff=0.165 ATR -> stays partial
  XAGUSD   2012-01-02 indep_M1=0 (yr median 1360) full=False diff=0.286 ATR -> stays partial
  XAGUSD   2013-01-21 indep_M1=1159 (yr median 1343) full=True diff=0.010 ATR -> VERIFIED
  XAGUSD   2013-03-29 indep_M1=22 (yr median 1343) full=False diff=0.297 ATR -> stays partial
  XAGUSD   2013-12-25 indep_M1=0 (yr median 1343) full=False diff=0.148 ATR -> stays partial
  USDJPY   2014-01-01 indep_M1=1 (yr median 1428) full=False diff=0.020 ATR -> stays partial
  AUDJPY   2014-01-01 indep_M1=1 (yr median 1439) full=False diff=0.089 ATR -> stays partial
  AUDJPY   2017-01-02 indep_M1=885 (yr median 1440) full=True diff=0.186 ATR -> VERIFIED
  XTIUSD   2012-01-02 indep_M1=0 (yr median 1304) full=False diff=0.469 ATR -> stays partial
  XTIUSD   2012-01-03 indep_M1=1187 (yr median 1304) full=True diff=0.530 ATR -> stays partial
  XTIUSD   2012-01-04 indep_M1=1238 (yr median 1304) full=True diff=0.035 ATR -> VERIFIED
  XTIUSD   2012-01-05 indep_M1=1229 (yr median 1304) full=True diff=0.083 ATR -> VERIFIED
  XTIUSD   2012-01-06 indep_M1=1220 (yr median 1304) full=True diff=0.060 ATR -> VERIFIED
  XTIUSD   2012-01-09 indep_M1=1254 (yr median 1304) full=True diff=0.035 ATR -> VERIFIED
### 2. Cross-check: yearly correlation of daily log returns, Fusion vs independent at Fusion's real close
year      2011   2012   2013   2014   2015   2016   2017   2018   2019   2020   2021   2022   2023   2024
market                                                                                                   
AUDJPY   0.998    NaN  0.880  0.997  0.994  0.997  0.992  0.995  0.996  0.998  0.997  0.998  0.995  0.997
EUSTX50    NaN  0.998  0.986  0.989  0.995  0.990  0.974  0.061    NaN    NaN    NaN    NaN    NaN    NaN
HK50     0.432  0.648  0.802  0.838  0.866  0.820  0.892  0.883  0.854  0.834  0.940  0.970  0.963  0.985
JPN225     NaN    NaN    NaN    NaN    NaN    NaN    NaN    NaN  0.998  0.992  0.985  0.993  0.988  0.990
US500    0.977  0.980  0.991  0.995  0.991  0.992  0.986  0.995  0.990  0.991  0.989  0.992  0.966  0.983
USDJPY   0.995  0.999  0.999  0.999  0.997  0.999  0.998  0.997  0.996  0.996  0.994  0.999  0.997  0.998
```

### AUDJPY investigation output

```
Study 1 research D1 columns: ['open', 'high', 'low', 'close', 'n_m1', 'n_filled', 'close_time', 'fx_date'] | last close_time 2024-12-31 22:00:00+00:00
        f-s    h-s    f-h    f-1    f+1    h-1    h+1  lvl f/s med%  lvl h/s med%  n f  n h
year                                                                                       
2010  0.997  1.000  0.997 -0.065 -0.067 -0.063 -0.065         0.014         0.008  260  273
2011  0.998  1.000  0.998  0.004  0.004  0.004  0.004         0.012         0.008  260  263
2012  0.999    NaN    NaN  0.034  0.023    NaN    NaN         0.011         0.004  260   24
2013  0.999  0.879  0.880 -0.015 -0.001 -0.029  0.037         0.013         0.006  259  259
2014  0.996  0.999  0.996  0.006 -0.003 -0.001 -0.001         0.018         0.005  260  259
2015  0.998  0.999  0.998  0.072  0.078  0.072  0.077         0.012         0.008  259  260
2016  0.999  0.999  0.999 -0.028 -0.024 -0.028 -0.019         0.018         0.009  260  260
2017  0.994  0.999  0.993 -0.003 -0.019 -0.004 -0.005         0.014         0.010  259  259
2018  0.996  0.999  0.996 -0.011 -0.013 -0.011 -0.016         0.022         0.012  259  260
2019  0.997  0.999  0.997 -0.062 -0.055 -0.061 -0.055         0.020         0.010  259  260
2020  0.998  0.999  0.998 -0.043 -0.046 -0.044 -0.041         0.023         0.013  260  261
2021  0.996  0.997  0.996  0.007  0.016  0.011  0.004         0.036         0.014  260  260
2022  0.997  0.998  0.998 -0.034 -0.037 -0.040 -0.035         0.050         0.015  259  260
2023  0.998  0.995  0.995  0.044  0.045  0.038  0.037         0.027         0.015  259  260
2024  0.998  0.997  0.998  0.006  0.005  0.011  0.014         0.026         0.011  260  261
largest |fusion - synthetic| daily return gaps: {'2014-01-02': 0.0059, '2010-06-07': 0.0039, '2020-11-30': 0.0037, '2010-05-10': 0.0036, '2010-06-04': 0.0036}
largest |histdata - synthetic| daily return gaps: {'2013-01-02': 0.0818, '2012-10-01': 0.0301, '2015-02-16': 0.0033, '2015-02-13': 0.0033, '2024-08-06': 0.0031}
```

### Correlation output

```
JPN225 C3 start: 2015-07-31
Correlation of daily log returns, 2013-2024 (pairwise; JPN225 from its start):
         US500  EUSTX50  HK50  JPN225  AUDJPY  XAUUSD  XAGUSD  XTIUSD  XNGUSD  USDJPY
US500     1.00     0.80  0.46    0.75    0.53    0.04    0.20    0.29    0.07    0.21
EUSTX50   0.80     1.00  0.52    0.77    0.53   -0.05    0.14    0.26    0.03    0.31
HK50      0.46     0.52  1.00    0.46    0.45    0.07    0.20    0.21    0.02    0.12
JPN225    0.75     0.77  0.46    1.00    0.68   -0.10    0.10    0.26    0.08    0.50
AUDJPY    0.53     0.53  0.45    0.68    1.00    0.00    0.18    0.27    0.09    0.56
XAUUSD    0.04    -0.05  0.07   -0.10    0.00    1.00    0.79    0.10    0.00   -0.41
XAGUSD    0.20     0.14  0.20    0.10    0.18    0.79    1.00    0.19    0.02   -0.24
XTIUSD    0.29     0.26  0.21    0.26    0.27    0.10    0.19    1.00    0.09    0.10
XNGUSD    0.07     0.03  0.02    0.08    0.09    0.00    0.02    0.09    1.00    0.04
USDJPY    0.21     0.31  0.12    0.50    0.56   -0.41   -0.24    0.10    0.04    1.00
Mean pairwise correlation within / between risk clusters:
        energy  equity  metals  usdjpy
energy    0.09    0.16    0.08    0.07
equity    0.16    0.59    0.08    0.34
metals    0.08    0.08    0.79   -0.32
usdjpy    0.07    0.34   -0.32     NaN
Effective number of independent bets (sum lam)^2/sum lam^2:
  all 10 markets, common dates from JPN225 start: 4.55 of 10 (2324 days)
  9 markets without JPN225, 2013-2024: 4.94 of 9 (2982 days)
  2013-2015: 4.69 of 9 (759 common days)
  2016-2018: 3.92 of 10 (749 common days)
  2019-2021: 4.10 of 10 (736 common days)
  2022-2024: 5.22 of 10 (732 common days)
```

## Rerun after R1 (2026-12-24), same thresholds

| Market | After R1 | Remaining cause |
|---|---|---|
| US500, HK50, XAUUSD, XAGUSD, XNGUSD, USDJPY, AUDJPY | **pass** (FLAGs only) | — |
| EUSTX50 | **FAIL 2019** | Partial bars 2.8%: low tick volume (0.05–0.10× median) on 2019-10-25/28 and 2019-11-25…29, with normal ranges (0.23–0.84× ATR). Not holidays. |
| XTIUSD | **FAIL 2012** | Partial bars 2.3%: 2012-01-02 (New Year observed) and 2012-01-03…09, low tick volume (0.02×) with normal ranges (0.6–1.05× ATR). |
| JPN225 (HistData, price source) | **FAIL 2011–2014** | Open = previous close on 57% (2011) and 64% (2012) of days; more than 50% of weekend gaps exactly zero in 2012–14. HistData holds only 600–1,000 M1 bars a day then, against ~1,250 from 2020, so overnight and weekend hours are missing. FLAG 2015–17. Passes 2018–24. Holdout counts: 483 bars, 0 duplicates, 0 gaps. Opening hour 18:00 NY. |

**Remaining partial bars 2012–2024**, matched against the `holidays` 0.111 calendars (NYSE for US500,
metals, energy and FX; ECB TARGET for EUSTX50; Hong Kong for HK50) [RAN]:
- On a published holiday, range 0–0.31× ATR: US500 2014-01-01, 2015-01-01, 2016-12-26,
  2018-01-01, 2020-01-20. HK50 2015-01-01, 2016-12-26, 2017-01-02, 2017-12-25. XAUUSD 2013-12-25.
  XAGUSD 2012-01-02, 2013-01-21, 2013-03-29, 2013-12-25. XTIUSD 2012-01-02, 2014-04-18 (flat).
  XNGUSD 2012-04-06, 2013-03-29 (both flat). USDJPY 2014-01-01, 2024-12-25 (flat). AUDJPY
  2014-01-01, 2017-01-02. EUSTX50 2021-04-02 (flat).
- Not on a published holiday: XTIUSD 2012-01-03…09; EUSTX50 2012-08-06 (first bar), 2017-10-03
  (German Unity Day, not TARGET), 2019-10-25/28, 2019-11-25…29, 2020-01-20 (a US holiday),
  2021-03-25; US500 2021-03-25; XAUUSD 2013-12-26; HK50 2019-09-05.

**Old day boundary (checking only):**
- Returns were correlated against HistData closes taken at each UTC hour, over the two years
  before and after each switch date [RAN].
- US500 and XTIUSD before the switch fit best at **00:00 UTC** (+24h: 0.992 / 0.989), against
  17:00 NY after it.
- XAGUSD, XAUUSD, USDJPY and AUDJPY fit 17:00 NY on both sides.
- HK50 can't be determined, because HistData's Hang Seng covers the cash session only.
- XNGUSD has no independent source.
- AUDJPY's correlation with HistData AUDJPY is only 0.84–0.86 on both sides, an early warning
  for the cross-check.

**XTIUSD April 2020:**
- 0.476 is the **close-to-close** absolute log return (not a price; Addendum C8) from 2020-04-20 (close 20.931) to 2020-04-21
  (close 13.009). The low on 2020-04-21 was 7.393.
- The comparison with EIA contracts 1 and 2 is pending: the EIA files weren't found on this
  machine.

### Open = previous close and weekend gaps after R1

```
Open == previous close, % of days, by year (after R1 fold):
year     2012  2013  2014  2015  2016  2017  2018  2019  2020  2021  2022  2023  2024
US500    16.1   6.2   5.0   0.8   0.4   0.4   2.7   0.4   1.2   1.5   0.4   0.4   0.4
EUSTX50   0.0   0.0   0.0   0.0   0.4   0.8   0.4   0.0   0.8   3.1   0.0   0.0   0.0
HK50      0.4   0.0   0.0   0.0   0.0   0.0   0.0   0.0   0.0   0.0   0.0   0.0   0.0
XAUUSD    9.3  14.7   4.7   1.9   0.4   2.3   2.7   2.3   0.4   0.4   0.4   0.0   0.4
XAGUSD   17.4   4.2   5.8   7.4   1.9   1.2   3.5   3.5   3.1   3.5   0.8   1.2   1.5
XTIUSD   19.7   5.4   5.8   1.2   2.3   4.7   6.6   3.5   0.0   0.4   2.3   4.3   0.8
XNGUSD    0.4   0.0   0.0   6.2   3.9   4.3   6.6   8.1   2.7   5.4   2.7   3.9   4.6
USDJPY   16.9  16.2  21.5  17.8   8.8  10.0   1.9  11.6   0.8   0.4   1.2   0.0   0.8
AUDJPY   28.8   2.3   2.3   8.9  17.7  20.1  12.0  10.8   0.4   0.8   0.4   0.8   0.4

Weekend gap |Mon open - Fri close| / ATR(100), median by year:
year      2012   2013   2014   2015   2016   2017   2018   2019   2020   2021   2022   2023   2024
US500    0.075  0.021  0.028  0.053  0.062  0.043  0.099  0.103  0.153  0.050  0.077  0.054  0.083
EUSTX50    NaN  0.117  0.117  0.131  0.173  0.146  0.222  0.219  0.154  0.124  0.123  0.102  0.088
HK50     0.046  0.031  0.024  0.045  0.032  0.038  0.172  0.238  0.156  0.085  0.166  0.100  0.115
XAUUSD   0.039  0.037  0.034  0.064  0.047  0.055  0.055  0.056  0.089  0.036  0.032  0.038  0.045
XAGUSD   0.042  0.053  0.043  0.051  0.061  0.047  0.051  0.061  0.077  0.035  0.050  0.068  0.046
XTIUSD   0.057  0.067  0.048  0.047  0.039  0.045  0.055  0.044  0.092  0.078  0.063  0.038  0.062
XNGUSD   0.079  0.202  0.161  0.331  0.318  0.311  0.199  0.151  0.262  0.308  0.299  0.110  0.216
USDJPY   0.084  0.126  0.104  0.124  0.127  0.096  0.078  0.086  0.114  0.095  0.067  0.070  0.057
AUDJPY   0.153  0.137  0.092  0.122  0.106  0.156  0.089  0.137  0.106  0.110  0.104  0.078  0.092

Weekend gap median, pooled: pre-2020 vs 2021-24
  US500    0.052 vs 0.066  ratio 0.78
  EUSTX50  0.156 vs 0.111  ratio 1.41
  HK50     0.052 vs 0.106  ratio 0.49
  XAUUSD   0.049 vs 0.036  ratio 1.35
  XAGUSD   0.051 vs 0.043  ratio 1.17
  XTIUSD   0.047 vs 0.057  ratio 0.83
  XNGUSD   0.225 vs 0.219  ratio 1.02
  USDJPY   0.103 vs 0.074  ratio 1.39
  AUDJPY   0.125 vs 0.098  ratio 1.28
```

### Full per-year table after R1

```
=== US500  (weekend-gap median pre-2020 0.047 vs 2021-24 0.066; ratio flag False) holdout counts {'n_bars': 495, 'duplicate_days': 0, 'gaps_over_4d': 0}
      bars  open_eq_share  weekend_n  weekend_zero_share  weekend_gap_med  weekend_gap_p95  weekend_gap_max  sat_sun_bars  partial_share  bad_ohlc                                    verdict
year                                                                                                                                                                                         
2011   104          0.183          0                 NaN              NaN              NaN              NaN             0          0.000         0  FLAG: open=prev close >15pp above 2021-24
2012   255          0.161         49               0.143            0.027            0.251            0.568             0          0.000         0  FLAG: open=prev close >15pp above 2021-24
2013   258          0.062         52               0.269            0.020            0.655            0.899             0          0.000         0                                       pass
2014   259          0.050         52               0.231            0.028            0.117            0.811             0          0.004         0                                       pass
2015   260          0.008         52               0.019            0.053            0.521            1.640             0          0.004         0                                       pass
2016   259          0.004         52               0.019            0.062            0.372            1.087             0          0.004         0                                       pass
2017   259          0.004         52               0.019            0.043            0.562            1.099             0          0.000         0                                       pass
2018   259          0.027         53               0.019            0.099            0.515            0.987             0          0.004         0                                       pass
2019   258          0.004         52               0.000            0.103            0.634            1.223             0          0.000         0                                       pass
2020   259          0.012         52               0.000            0.153            1.413            1.758             0          0.004         0                                       pass
2021   259          0.015         52               0.000            0.050            0.204            0.293             0          0.004         0                                       pass
2022   258          0.004         51               0.000            0.077            0.306            1.302             0          0.000         0                                       pass
2023   258          0.004         50               0.000            0.054            0.310            0.495             0          0.000         0                                       pass
2024   259          0.004         52               0.000            0.083            0.325            0.377             0          0.000         0                                       pass
=== EUSTX50  (weekend-gap median pre-2020 0.156 vs 2021-24 0.111; ratio flag False) holdout counts {'n_bars': 487, 'duplicate_days': 0, 'gaps_over_4d': 3}
      bars  open_eq_share  weekend_n  weekend_zero_share  weekend_gap_med  weekend_gap_p95  weekend_gap_max  sat_sun_bars  partial_share  bad_ohlc                   verdict
year                                                                                                                                                                        
2012   102          0.000          0                 NaN              NaN              NaN              NaN             0          0.010         0  FLAG: partial bars >0.5%
2013   253          0.000         51               0.000            0.117            0.761            1.631             0          0.000         0                      pass
2014   253          0.000         51               0.000            0.117            0.545            0.752             0          0.000         0                      pass
2015   253          0.000         50               0.000            0.131            1.079            3.688             0          0.000         0                      pass
2016   256          0.004         49               0.000            0.173            0.756            1.116             0          0.000         0                      pass
2017   254          0.008         48               0.042            0.146            0.543            2.062             0          0.004         0                      pass
2018   251          0.004         48               0.000            0.222            0.658            1.139             0          0.000         0                      pass
2019   253          0.000         51               0.000            0.219            0.892            1.638             0          0.028         0    FAIL: partial bars >2%
2020   255          0.008         51               0.000            0.154            1.488            3.679             0          0.004         0                      pass
2021   257          0.031         51               0.000            0.124            0.389            1.677             0          0.008         0  FLAG: partial bars >0.5%
2022   257          0.000         50               0.000            0.123            0.634            1.950             0          0.000         0                      pass
2023   254          0.000         48               0.000            0.102            0.430            0.691             0          0.000         0                      pass
2024   254          0.000         51               0.000            0.088            0.546            0.835             0          0.000         0                      pass
=== HK50  (weekend-gap median pre-2020 0.051 vs 2021-24 0.106; ratio flag True) holdout counts {'n_bars': 471, 'duplicate_days': 0, 'gaps_over_4d': 4}
      bars  open_eq_share  weekend_n  weekend_zero_share  weekend_gap_med  weekend_gap_p95  weekend_gap_max  sat_sun_bars  partial_share  bad_ohlc                                     verdict
year                                                                                                                                                                                          
2011    70          0.000          0                 NaN              NaN              NaN              NaN             1          0.014         0  FLAG: 1.0 Sat/Sun bars; partial bars >0.5%
2012   259          0.004         46               0.022            0.042            0.180            0.260             0          0.000         0                                        pass
2013   258          0.000         52               0.000            0.030            0.334            0.490             0          0.000         0                                        pass
2014   258          0.000         52               0.000            0.024            0.182            0.361             0          0.000         0                                        pass
2015   260          0.000         52               0.000            0.045            0.285            0.613             0          0.004         0                                        pass
2016   259          0.000         52               0.000            0.032            0.236            0.602             0          0.004         0                                        pass
2017   259          0.000         52               0.000            0.038            0.339            1.012             0          0.008         0                    FLAG: partial bars >0.5%
2018   249          0.000         49               0.000            0.172            0.574            1.171             0          0.000         0                                        pass
2019   246          0.000         48               0.000            0.238            0.724            2.183             0          0.004         0                                        pass
2020   249          0.000         49               0.000            0.156            1.512            2.731             0          0.000         0                                        pass
2021   247          0.000         48               0.000            0.085            0.397            0.492             0          0.000         0                                        pass
2022   246          0.000         47               0.000            0.166            0.587            0.722             0          0.000         0                                        pass
2023   243          0.000         44               0.000            0.100            0.434            0.967             0          0.000         0                                        pass
2024   246          0.000         48               0.000            0.115            0.499            0.880             0          0.000         0                                        pass
=== XAUUSD  (weekend-gap median pre-2020 0.049 vs 2021-24 0.036; ratio flag False) holdout counts {'n_bars': 494, 'duplicate_days': 0, 'gaps_over_4d': 0}
      bars  open_eq_share  weekend_n  weekend_zero_share  weekend_gap_med  weekend_gap_p95  weekend_gap_max  sat_sun_bars  partial_share  bad_ohlc                   verdict
year                                                                                                                                                                        
2010   144          0.000          8               0.000            0.051            0.279            0.369             0          0.007         0  FLAG: partial bars >0.5%
2011   259          0.015         51               0.000            0.055            0.621            1.198             0          0.004         0                      pass
2012   258          0.093         52               0.000            0.044            0.169            0.379             0          0.000         0                      pass
2013   259          0.147         52               0.000            0.037            0.211            0.343             0          0.008         0  FLAG: partial bars >0.5%
2014   258          0.047         52               0.019            0.034            0.166            0.290             0          0.000         0                      pass
2015   257          0.019         52               0.000            0.064            0.437            0.835             0          0.000         0                      pass
2016   258          0.004         51               0.000            0.047            0.220            0.673             0          0.000         0                      pass
2017   257          0.023         50               0.000            0.055            0.479            0.880             0          0.000         0                      pass
2018   258          0.027         52               0.000            0.055            0.165            0.277             0          0.000         0                      pass
2019   258          0.023         52               0.000            0.056            0.613            0.979             0          0.000         0                      pass
2020   259          0.004         52               0.000            0.089            0.608            1.727             0          0.000         0                      pass
2021   258          0.004         52               0.000            0.036            0.182            0.504             0          0.000         0                      pass
2022   258          0.004         51               0.000            0.032            0.252            1.407             0          0.000         0                      pass
2023   257          0.000         50               0.000            0.038            0.467            0.731             0          0.000         0                      pass
2024   259          0.004         52               0.000            0.045            0.287            0.413             0          0.000         0                      pass
=== XAGUSD  (weekend-gap median pre-2020 0.054 vs 2021-24 0.043; ratio flag False) holdout counts {'n_bars': 494, 'duplicate_days': 0, 'gaps_over_4d': 0}
      bars  open_eq_share  weekend_n  weekend_zero_share  weekend_gap_med  weekend_gap_p95  weekend_gap_max  sat_sun_bars  partial_share  bad_ohlc                                                        verdict
year                                                                                                                                                                                                             
2010   144          0.174          8               0.000            0.072            0.492            0.669             0          0.007         0  FLAG: open=prev close >15pp above 2021-24; partial bars >0.5%
2011   260          0.146         52               0.019            0.084            0.450            0.595             0          0.008         0                                       FLAG: partial bars >0.5%
2012   259          0.174         53               0.019            0.047            0.198            0.372             0          0.004         0                      FLAG: open=prev close >15pp above 2021-24
2013   260          0.042         52               0.000            0.054            0.162            0.243             0          0.012         0                                       FLAG: partial bars >0.5%
2014   258          0.058         52               0.019            0.043            0.179            0.387             0          0.000         0                                                           pass
2015   258          0.074         52               0.000            0.051            0.321            0.553             0          0.000         0                                                           pass
2016   258          0.019         51               0.020            0.061            0.357            0.773             0          0.000         0                                                           pass
2017   257          0.012         50               0.020            0.047            0.292            0.438             0          0.000         0                                                           pass
2018   258          0.035         52               0.019            0.051            0.221            0.353             0          0.000         0                                                           pass
2019   258          0.035         52               0.000            0.061            0.293            0.751             0          0.000         0                                                           pass
2020   259          0.031         52               0.000            0.077            0.475            1.023             0          0.000         0                                                           pass
2021   258          0.035         52               0.019            0.035            0.183            1.564             0          0.000         0                                                           pass
2022   258          0.008         51               0.000            0.050            0.270            0.576             0          0.000         0                                                           pass
2023   257          0.012         50               0.000            0.068            0.279            0.435             0          0.000         0                                                           pass
2024   259          0.015         52               0.000            0.046            0.155            0.429             0          0.000         0                                                           pass
=== XTIUSD  (weekend-gap median pre-2020 0.053 vs 2021-24 0.057; ratio flag False) holdout counts {'n_bars': 494, 'duplicate_days': 0, 'gaps_over_4d': 0}
      bars  open_eq_share  weekend_n  weekend_zero_share  weekend_gap_med  weekend_gap_p95  weekend_gap_max  sat_sun_bars  partial_share  bad_ohlc                                    verdict
year                                                                                                                                                                                         
2010   127          0.094          5               0.000            0.037            0.220            0.258             0          0.000         0                                       pass
2011   258          0.194         51               0.000            0.122            0.377            0.879             0          0.000         0  FLAG: open=prev close >15pp above 2021-24
2012   259          0.197         53               0.000            0.065            0.312            0.549             0          0.023         0                     FAIL: partial bars >2%
2013   258          0.054         52               0.038            0.067            0.302            0.508             0          0.000         0                                       pass
2014   259          0.058         52               0.000            0.048            0.392            0.527             0          0.004         0                                       pass
2015   258          0.012         52               0.000            0.047            0.248            0.405             0          0.000         0                                       pass
2016   258          0.023         51               0.039            0.039            0.331            1.190             0          0.000         0                                       pass
2017   257          0.047         50               0.040            0.045            0.154            0.401             0          0.000         0                                       pass
2018   258          0.066         52               0.038            0.055            0.446            0.945             0          0.000         0                                       pass
2019   258          0.035         52               0.038            0.044            0.459            4.211             0          0.000         0                                       pass
2020   259          0.000         52               0.000            0.092            0.934            5.116             0          0.000         0                                       pass
2021   258          0.004         52               0.000            0.078            0.310            0.753             0          0.000         0                                       pass
2022   258          0.023         51               0.020            0.063            0.340            2.097             0          0.000         0                                       pass
2023   257          0.043         50               0.020            0.038            0.460            1.381             0          0.000         0                                       pass
2024   259          0.008         52               0.000            0.062            0.361            1.376             0          0.000         0                                       pass
=== XNGUSD  (weekend-gap median pre-2020 0.202 vs 2021-24 0.219; ratio flag False) holdout counts {'n_bars': 494, 'duplicate_days': 0, 'gaps_over_4d': 0}
      bars  open_eq_share  weekend_n  weekend_zero_share  weekend_gap_med  weekend_gap_p95  weekend_gap_max  sat_sun_bars  partial_share  bad_ohlc                   verdict
year                                                                                                                                                                        
2010   171          0.000         14               0.000            0.116            0.258            0.290             0          0.012         0  FLAG: partial bars >0.5%
2011   258          0.000         50               0.000            0.137            0.571            0.992             0          0.004         0                      pass
2012   259          0.004         52               0.019            0.094            0.491            0.559             0          0.004         0                      pass
2013   259          0.000         52               0.000            0.202            0.769            1.277             0          0.004         0                      pass
2014   258          0.000         52               0.000            0.161            1.117            1.398             0          0.000         0                      pass
2015   258          0.062         52               0.019            0.331            0.666            0.871             0          0.000         0                      pass
2016   258          0.039         51               0.000            0.318            0.862            1.546             0          0.000         0                      pass
2017   257          0.043         50               0.000            0.311            0.932            1.038             0          0.000         0                      pass
2018   258          0.066         52               0.000            0.199            1.664            2.243             0          0.000         0                      pass
2019   258          0.081         52               0.058            0.151            0.882            1.666             0          0.000         0                      pass
2020   259          0.027         52               0.000            0.262            0.991            1.463             0          0.000         0                      pass
2021   258          0.054         52               0.000            0.308            1.122            1.642             0          0.000         0                      pass
2022   258          0.027         51               0.000            0.299            0.938            1.358             0          0.000         0                      pass
2023   257          0.039         50               0.020            0.110            0.414            0.636             0          0.000         0                      pass
2024   259          0.046         52               0.000            0.216            1.321            1.865             0          0.000         0                      pass
=== USDJPY  (weekend-gap median pre-2020 0.102 vs 2021-24 0.074; ratio flag False) holdout counts {'n_bars': 496, 'duplicate_days': 0, 'gaps_over_4d': 0}
      bars  open_eq_share  weekend_n  weekend_zero_share  weekend_gap_med  weekend_gap_p95  weekend_gap_max  sat_sun_bars  partial_share  bad_ohlc                                    verdict
year                                                                                                                                                                                         
2010   131          0.000          6               0.000            0.092            0.128            0.136             0          0.000         0                                       pass
2011   260          0.127         52               0.000            0.110            0.328            0.638             0          0.000         0                                       pass
2012   260          0.169         53               0.000            0.076            0.254            1.506             0          0.000         0  FLAG: open=prev close >15pp above 2021-24
2013   260          0.162         52               0.000            0.125            0.718            1.489             0          0.000         0  FLAG: open=prev close >15pp above 2021-24
2014   260          0.215         52               0.000            0.104            0.395            0.562             0          0.004         0  FLAG: open=prev close >15pp above 2021-24
2015   259          0.178         52               0.000            0.124            0.575            1.290             0          0.000         0  FLAG: open=prev close >15pp above 2021-24
2016   260          0.088         52               0.000            0.127            0.500            0.835             0          0.000         0                                       pass
2017   259          0.100         51               0.000            0.096            0.523            1.361             0          0.000         0                                       pass
2018   259          0.019         52               0.000            0.078            0.360            0.632             0          0.000         0                                       pass
2019   259          0.116         52               0.019            0.086            0.682            0.851             0          0.000         0                                       pass
2020   260          0.008         52               0.000            0.114            0.837            1.800             0          0.000         0                                       pass
2021   260          0.004         52               0.000            0.095            0.294            0.618             0          0.000         0                                       pass
2022   259          0.012         51               0.000            0.067            0.268            0.569             0          0.000         0                                       pass
2023   259          0.000         51               0.000            0.070            0.349            0.700             0          0.000         0                                       pass
2024   261          0.008         52               0.019            0.057            0.387            0.601             0          0.004         0                                       pass
=== AUDJPY  (weekend-gap median pre-2020 0.123 vs 2021-24 0.098; ratio flag False) holdout counts {'n_bars': 496, 'duplicate_days': 0, 'gaps_over_4d': 0}
      bars  open_eq_share  weekend_n  weekend_zero_share  weekend_gap_med  weekend_gap_p95  weekend_gap_max  sat_sun_bars  partial_share  bad_ohlc                                    verdict
year                                                                                                                                                                                         
2010   260          0.000         31               0.000            0.107            0.355            0.500             0          0.000         0                                       pass
2011   260          0.354         52               0.000            0.137            0.433            0.533             0          0.000         0  FLAG: open=prev close >15pp above 2021-24
2012   260          0.288         53               0.019            0.114            0.533            1.020             0          0.000         0  FLAG: open=prev close >15pp above 2021-24
2013   259          0.023         52               0.000            0.136            0.566            1.515             0          0.000         0                                       pass
2014   260          0.023         52               0.000            0.092            0.524            0.646             0          0.004         0                                       pass
2015   259          0.089         52               0.000            0.122            0.670            1.238             0          0.000         0                                       pass
2016   260          0.177         52               0.000            0.106            0.718            0.882             0          0.000         0  FLAG: open=prev close >15pp above 2021-24
2017   259          0.201         51               0.000            0.156            0.587            1.962             0          0.004         0  FLAG: open=prev close >15pp above 2021-24
2018   259          0.120         52               0.000            0.089            0.571            1.072             0          0.000         0                                       pass
2019   259          0.108         52               0.000            0.137            0.659            1.312             0          0.000         0                                       pass
2020   260          0.004         52               0.000            0.106            0.756            1.688             0          0.000         0                                       pass
2021   260          0.008         52               0.000            0.110            0.332            0.746             0          0.000         0                                       pass
2022   259          0.004         51               0.020            0.104            0.391            0.940             0          0.000         0                                       pass
2023   259          0.008         51               0.000            0.078            0.362            0.425             0          0.000         0                                       pass
2024   260          0.004         52               0.019            0.092            0.303            0.575             0          0.000         0                                       pass
=== JPN225_FUSION  (weekend-gap median pre-2020 0.073 vs 2021-24 0.047; ratio flag False) holdout counts {'n_bars': 495, 'duplicate_days': 0, 'gaps_over_4d': 0}
      bars  open_eq_share  weekend_n  weekend_zero_share  weekend_gap_med  weekend_gap_p95  weekend_gap_max  sat_sun_bars  partial_share  bad_ohlc                                             verdict
year                                                                                                                                                                                                  
2010    52          0.000          0                 NaN              NaN              NaN              NaN            52          0.000         0                             FAIL: 52.0 Sat/Sun bars
2011    52          0.019          0                 NaN              NaN              NaN              NaN            52          0.000         0   FAIL: 52.0 Sat/Sun bars; 52.0 bars in a full year
2012    53          0.019          0                 NaN              NaN              NaN              NaN            53          0.000         0   FAIL: 53.0 Sat/Sun bars; 53.0 bars in a full year
2013    52          0.000          0                 NaN              NaN              NaN              NaN            52          0.000         0   FAIL: 52.0 Sat/Sun bars; 52.0 bars in a full year
2014    52          0.000          0                 NaN              NaN              NaN              NaN            52          0.000         0   FAIL: 52.0 Sat/Sun bars; 52.0 bars in a full year
2015    52          0.000          0                 NaN              NaN              NaN              NaN            52          0.000         0   FAIL: 52.0 Sat/Sun bars; 52.0 bars in a full year
2016    52          0.000          0                 NaN              NaN              NaN              NaN            52          0.000         0   FAIL: 52.0 Sat/Sun bars; 52.0 bars in a full year
2017    53          0.000          0                 NaN              NaN              NaN              NaN            53          0.000         0   FAIL: 53.0 Sat/Sun bars; 53.0 bars in a full year
2018    52          0.000          0                 NaN              NaN              NaN              NaN            52          0.000         0   FAIL: 52.0 Sat/Sun bars; 52.0 bars in a full year
2019   179          0.006         32                 0.0            0.073            0.414            0.521            19          0.017         0  FAIL: 19.0 Sat/Sun bars; 179.0 bars in a full year
2020   259          0.000         52                 0.0            0.103            1.472            2.065             0          0.000         0                                                pass
2021   259          0.012         52                 0.0            0.053            0.248            0.366             0          0.000         0                                                pass
2022   258          0.000         51                 0.0            0.040            0.208            0.641             0          0.000         0                                                pass
2023   258          0.012         50                 0.0            0.041            0.250            0.347             0          0.000         0                                                pass
2024   259          0.000         52                 0.0            0.062            0.185            1.028             0          0.000         0                                                pass
```

### JPN225 (HistData) per-year table

```
JPN225 (HistData) first M1 of server day, NY clock, 2023-24: Tue-Fri {'18:00': 235, '18:07': 38, '19:00': 36} | Mon(week open) {'Sun 18:00': 57, 'Sun 18:07': 10}
weekend median pre-2020 0.035 vs 2021-24 0.058; flag False; holdout counts {'n_bars': 483, 'duplicate_days': 0, 'gaps_over_4d': 0}
      bars  open_eq_share  weekend_n  weekend_zero_share  weekend_gap_med  weekend_gap_p95  weekend_gap_max  sat_sun_bars  partial_share  bad_ohlc                                             verdict
year                                                                                                                                                                                                  
2011   258          0.574         30               0.400            0.056            0.492            1.188             0          0.000         0                          FAIL: open=prev close >50%
2012   259          0.641         52               0.692            0.000            0.303            0.833             0          0.000         0  FAIL: open=prev close >50%; weekend gaps >50% zero
2013   259          0.429         52               0.558            0.000            0.348            0.852             0          0.004         0                        FAIL: weekend gaps >50% zero
2014   259          0.305         52               0.654            0.000            0.078            0.465             0          0.008         0                        FAIL: weekend gaps >50% zero
2015   259          0.355         52               0.327            0.027            0.321            1.391             0          0.000         0           FLAG: open=prev close >15pp above 2021-24
2016   258          0.225         51               0.078            0.051            0.342            0.683             0          0.000         0           FLAG: open=prev close >15pp above 2021-24
2017   253          0.245         49               0.102            0.082            0.774            1.258             0          0.004         0           FLAG: open=prev close >15pp above 2021-24
2018   259          0.127         52               0.058            0.113            0.318            0.652             0          0.004         0                                                pass
2019   258          0.043         52               0.058            0.097            0.717            1.398             0          0.000         0                                                pass
2020   259          0.012         52               0.000            0.124            1.615            2.467             0          0.000         0                                                pass
2021   259          0.008         52               0.000            0.057            0.190            0.272             0          0.000         0                                                pass
2022   258          0.012         51               0.000            0.070            0.251            0.950             0          0.000         0                                                pass
2023   257          0.000         50               0.000            0.044            0.288            0.363             0          0.004         0                                                pass
2024   259          0.000         52               0.000            0.060            0.502            0.750             0          0.000         0                                                pass
```

## First run (before R1, kept on record): Pre-registered D1 checks (Addendum B6), up to 2024-12-31 — RESULT: FAIL for six markets

Thresholds were committed in `f101b25` before this check ran. Code: `tradealgo.s2.quality`.

| Market | Failing years (2012–2024) | Cause |
|---|---|---|
| US500 | 2012–2018 | A short **Sunday** bar every week until 2018-03-04 (≈ 51/yr; median range 0.18× a weekday's, tick volume 0.18×), so 309–312 bars a year. 2018: partial bars 2.6%. |
| HK50 | 2012–2018 (and 2011) | Sunday bars until 2018-03-04 (range 0.11×). Partial bars 3–10% a year in 2011–2017. |
| XTIUSD | 2012–2013 (and 2010–11) | Sunday bars until 2013-04-14 (tick volume 0.01×). Partial bars 18% (2012) and 5.5% (2013). |
| XNGUSD | 2012–2014 | Sunday bars until 2014-05-04. Partial bars 4–16%. |
| AUDJPY | 2012 (and 2010–11) | Sunday bars until 2012-09-09. Partial bars 10–16%. |
| XAGUSD | 2012 (and 2011) | Sunday bars until 2012-09-09. Partial bars 12.5% (2012). |
| EUSTX50 | 2019 | Partial bars 2.8% (high = low or tick volume < 10% of the year's median). |
| XAUUSD, USDJPY | — | Pass. Flags only: open = previous close 16–21% of days in USDJPY 2012–15, 15pp above 2021–24; partial bars 0.5–1% in some years. |
| JPN225_FUSION | 2010–2019 | Weekly bars before 2019, already known. It is a cross-check series only. |

Weekend-gap medians in ATR units, pre-2020 against 2021–24, are within the 0.5–2× band
everywhere except HK50 (0.216 vs 0.106: FLAG). No OHLC violations anywhere.

The Sunday bars suggest that the older history was stored on a different server day boundary,
so Sunday evening's trading formed its own bar. Each market switched on the date shown above.
Until those dates, ATR(100) is understated and the 50-day lookback spans fewer trading days.

**Status: stopped for the user's decision. Nothing has been dropped, replaced or repaired.**

## Full per-year table

```
=== US500  (weekend-gap median pre-2020 0.073 vs 2021-24 0.066; ratio flag False) holdout counts {'n_bars': 495, 'duplicate_days': 0, 'gaps_over_4d': 0}
      bars  open_eq_share  weekend_n  weekend_zero_share  weekend_gap_med  weekend_gap_p95  weekend_gap_max  sat_sun_bars  partial_share  bad_ohlc                                                              verdict
year                                                                                                                                                                                                                   
2011   104          0.183          0                 NaN              NaN              NaN              NaN             0          0.000         0                            FLAG: open=prev close >15pp above 2021-24
2012   285          0.144         19               0.368            0.003            0.024            0.057            30          0.007         0                   FAIL: 30.0 Sat/Sun bars; 285.0 bars in a full year
2013   309          0.052          1               0.000            0.141            0.141            0.141            51          0.003         0                   FAIL: 51.0 Sat/Sun bars; 309.0 bars in a full year
2014   311          0.045          0                 NaN              NaN              NaN              NaN            52          0.016         0                   FAIL: 52.0 Sat/Sun bars; 311.0 bars in a full year
2015   312          0.006          0                 NaN              NaN              NaN              NaN            52          0.019         0                   FAIL: 52.0 Sat/Sun bars; 312.0 bars in a full year
2016   310          0.003          1               0.000            0.043            0.043            0.043            51          0.019         0                   FAIL: 51.0 Sat/Sun bars; 310.0 bars in a full year
2017   309          0.003          2               0.500            0.016            0.031            0.032            50          0.003         0                   FAIL: 50.0 Sat/Sun bars; 309.0 bars in a full year
2018   268          0.026         44               0.000            0.099            0.599            0.995             9          0.026         0  FAIL: 9.0 Sat/Sun bars; partial bars >2%; 268.0 bars in a full year
2019   258          0.004         52               0.000            0.103            0.635            1.226             0          0.000         0                                                                 pass
2020   259          0.012         52               0.000            0.153            1.413            1.758             0          0.004         0                                                                 pass
2021   259          0.015         52               0.000            0.050            0.204            0.293             0          0.004         0                                                                 pass
2022   258          0.004         51               0.000            0.077            0.306            1.302             0          0.000         0                                                                 pass
2023   258          0.004         50               0.000            0.054            0.310            0.495             0          0.000         0                                                                 pass
2024   259          0.004         52               0.000            0.083            0.325            0.377             0          0.000         0                                                                 pass
=== EUSTX50  (weekend-gap median pre-2020 0.156 vs 2021-24 0.111; ratio flag False) holdout counts {'n_bars': 487, 'duplicate_days': 0, 'gaps_over_4d': 3}
      bars  open_eq_share  weekend_n  weekend_zero_share  weekend_gap_med  weekend_gap_p95  weekend_gap_max  sat_sun_bars  partial_share  bad_ohlc                   verdict
year                                                                                                                                                                        
2012   102          0.000          0                 NaN              NaN              NaN              NaN             0          0.010         0  FLAG: partial bars >0.5%
2013   253          0.000         51               0.000            0.117            0.761            1.631             0          0.000         0                      pass
2014   253          0.000         51               0.000            0.117            0.545            0.752             0          0.000         0                      pass
2015   253          0.000         50               0.000            0.131            1.079            3.688             0          0.000         0                      pass
2016   256          0.004         49               0.000            0.173            0.756            1.116             0          0.000         0                      pass
2017   254          0.008         48               0.042            0.146            0.543            2.062             0          0.004         0                      pass
2018   251          0.004         48               0.000            0.222            0.658            1.139             0          0.000         0                      pass
2019   253          0.000         51               0.000            0.219            0.892            1.638             0          0.028         0    FAIL: partial bars >2%
2020   255          0.008         51               0.000            0.154            1.488            3.679             0          0.004         0                      pass
2021   257          0.031         51               0.000            0.124            0.389            1.677             0          0.008         0  FLAG: partial bars >0.5%
2022   257          0.000         50               0.000            0.123            0.634            1.950             0          0.000         0                      pass
2023   254          0.000         48               0.000            0.102            0.430            0.691             0          0.000         0                      pass
2024   254          0.000         51               0.000            0.088            0.546            0.835             0          0.000         0                      pass
=== HK50  (weekend-gap median pre-2020 0.216 vs 2021-24 0.106; ratio flag True) holdout counts {'n_bars': 471, 'duplicate_days': 0, 'gaps_over_4d': 4}
      bars  open_eq_share  weekend_n  weekend_zero_share  weekend_gap_med  weekend_gap_p95  weekend_gap_max  sat_sun_bars  partial_share  bad_ohlc                                                               verdict
year                                                                                                                                                                                                                    
2011    82          0.000          0                 NaN              NaN              NaN              NaN            13          0.049         0                             FAIL: 13.0 Sat/Sun bars; partial bars >2%
2012   311          0.003          0                 NaN              NaN              NaN              NaN            52          0.029         0  FAIL: 52.0 Sat/Sun bars; partial bars >2%; 311.0 bars in a full year
2013   309          0.000          1                 0.0            0.017            0.017            0.017            51          0.068         0  FAIL: 51.0 Sat/Sun bars; partial bars >2%; 309.0 bars in a full year
2014   310          0.000          0                 NaN              NaN              NaN              NaN            52          0.061         0  FAIL: 52.0 Sat/Sun bars; partial bars >2%; 310.0 bars in a full year
2015   312          0.000          0                 NaN              NaN              NaN              NaN            52          0.074         0  FAIL: 52.0 Sat/Sun bars; partial bars >2%; 312.0 bars in a full year
2016   310          0.000          1                 0.0            0.031            0.031            0.031            51          0.097         0  FAIL: 51.0 Sat/Sun bars; partial bars >2%; 310.0 bars in a full year
2017   309          0.000          2                 0.0            0.168            0.235            0.242            50          0.068         0  FAIL: 50.0 Sat/Sun bars; partial bars >2%; 309.0 bars in a full year
2018   258          0.000         40                 0.0            0.207            0.632            1.186             9          0.004         0                                                FAIL: 9.0 Sat/Sun bars
2019   246          0.000         48                 0.0            0.238            0.726            2.189             0          0.004         0                                                                  pass
2020   249          0.000         49                 0.0            0.156            1.513            2.733             0          0.000         0                                                                  pass
2021   247          0.000         48                 0.0            0.085            0.397            0.492             0          0.000         0                                                                  pass
2022   246          0.000         47                 0.0            0.166            0.587            0.722             0          0.000         0                                                                  pass
2023   243          0.000         44                 0.0            0.100            0.434            0.967             0          0.000         0                                                                  pass
2024   246          0.000         48                 0.0            0.115            0.499            0.880             0          0.000         0                                                                  pass
=== XAUUSD  (weekend-gap median pre-2020 0.049 vs 2021-24 0.036; ratio flag False) holdout counts {'n_bars': 494, 'duplicate_days': 0, 'gaps_over_4d': 0}
      bars  open_eq_share  weekend_n  weekend_zero_share  weekend_gap_med  weekend_gap_p95  weekend_gap_max  sat_sun_bars  partial_share  bad_ohlc                   verdict
year                                                                                                                                                                        
2010   144          0.000          8               0.000            0.051            0.279            0.369             0          0.007         0  FLAG: partial bars >0.5%
2011   259          0.015         51               0.000            0.055            0.621            1.198             0          0.004         0                      pass
2012   258          0.093         52               0.000            0.044            0.169            0.379             0          0.000         0                      pass
2013   259          0.147         52               0.000            0.037            0.211            0.343             0          0.008         0  FLAG: partial bars >0.5%
2014   258          0.047         52               0.019            0.034            0.166            0.290             0          0.000         0                      pass
2015   257          0.019         52               0.000            0.064            0.437            0.835             0          0.000         0                      pass
2016   258          0.004         51               0.000            0.047            0.220            0.673             0          0.000         0                      pass
2017   257          0.023         50               0.000            0.055            0.479            0.880             0          0.000         0                      pass
2018   258          0.027         52               0.000            0.055            0.165            0.277             0          0.000         0                      pass
2019   258          0.023         52               0.000            0.056            0.613            0.979             0          0.000         0                      pass
2020   259          0.004         52               0.000            0.089            0.608            1.727             0          0.000         0                      pass
2021   258          0.004         52               0.000            0.036            0.182            0.504             0          0.000         0                      pass
2022   258          0.004         51               0.000            0.032            0.252            1.407             0          0.000         0                      pass
2023   257          0.000         50               0.000            0.038            0.467            0.731             0          0.000         0                      pass
2024   259          0.004         52               0.000            0.045            0.287            0.413             0          0.000         0                      pass
=== XAGUSD  (weekend-gap median pre-2020 0.055 vs 2021-24 0.043; ratio flag False) holdout counts {'n_bars': 494, 'duplicate_days': 0, 'gaps_over_4d': 0}
      bars  open_eq_share  weekend_n  weekend_zero_share  weekend_gap_med  weekend_gap_p95  weekend_gap_max  sat_sun_bars  partial_share  bad_ohlc                                                               verdict
year                                                                                                                                                                                                                    
2010   144          0.174          8               0.000            0.072            0.492            0.669             0          0.007         0         FLAG: open=prev close >15pp above 2021-24; partial bars >0.5%
2011   266          0.143         46               0.000            0.107            0.496            0.595             6          0.030         0                              FAIL: 6.0 Sat/Sun bars; partial bars >2%
2012   295          0.156         17               0.000            0.039            0.132            0.138            36          0.125         0  FAIL: 36.0 Sat/Sun bars; partial bars >2%; 295.0 bars in a full year
2013   260          0.042         52               0.000            0.056            0.166            0.246             0          0.012         0                                              FLAG: partial bars >0.5%
2014   258          0.058         52               0.019            0.043            0.179            0.388             0          0.000         0                                                                  pass
2015   258          0.074         52               0.000            0.051            0.321            0.553             0          0.000         0                                                                  pass
2016   258          0.019         51               0.020            0.061            0.357            0.773             0          0.000         0                                                                  pass
2017   257          0.012         50               0.020            0.047            0.292            0.438             0          0.000         0                                                                  pass
2018   258          0.035         52               0.019            0.051            0.221            0.353             0          0.000         0                                                                  pass
2019   258          0.035         52               0.000            0.061            0.293            0.751             0          0.000         0                                                                  pass
2020   259          0.031         52               0.000            0.077            0.475            1.023             0          0.000         0                                                                  pass
2021   258          0.035         52               0.019            0.035            0.183            1.564             0          0.000         0                                                                  pass
2022   258          0.008         51               0.000            0.050            0.270            0.576             0          0.000         0                                                                  pass
2023   257          0.012         50               0.000            0.068            0.279            0.435             0          0.000         0                                                                  pass
2024   259          0.015         52               0.000            0.046            0.155            0.429             0          0.000         0                                                                  pass
=== XTIUSD  (weekend-gap median pre-2020 0.048 vs 2021-24 0.057; ratio flag False) holdout counts {'n_bars': 494, 'duplicate_days': 0, 'gaps_over_4d': 0}
      bars  open_eq_share  weekend_n  weekend_zero_share  weekend_gap_med  weekend_gap_p95  weekend_gap_max  sat_sun_bars  partial_share  bad_ohlc                                                               verdict
year                                                                                                                                                                                                                    
2010   152          0.086          0                 NaN              NaN              NaN              NaN            25          0.013         0                                               FAIL: 25.0 Sat/Sun bars
2011   308          0.198          2               0.000            0.161            0.298            0.314            50          0.016         0                    FAIL: 50.0 Sat/Sun bars; 308.0 bars in a full year
2012   311          0.193          1               0.000            0.312            0.312            0.312            52          0.183         0  FAIL: 52.0 Sat/Sun bars; partial bars >2%; 311.0 bars in a full year
2013   273          0.051         37               0.027            0.074            0.369            0.535            15          0.055         0  FAIL: 15.0 Sat/Sun bars; partial bars >2%; 273.0 bars in a full year
2014   259          0.058         52               0.000            0.048            0.398            0.535             0          0.004         0                                                                  pass
2015   258          0.012         52               0.000            0.047            0.248            0.405             0          0.000         0                                                                  pass
2016   258          0.023         51               0.039            0.039            0.331            1.190             0          0.000         0                                                                  pass
2017   257          0.047         50               0.040            0.045            0.154            0.401             0          0.000         0                                                                  pass
2018   258          0.066         52               0.038            0.055            0.446            0.945             0          0.000         0                                                                  pass
2019   258          0.035         52               0.038            0.044            0.459            4.211             0          0.000         0                                                                  pass
2020   259          0.000         52               0.000            0.092            0.934            5.116             0          0.000         0                                                                  pass
2021   258          0.004         52               0.000            0.078            0.310            0.753             0          0.000         0                                                                  pass
2022   258          0.023         51               0.020            0.063            0.340            2.097             0          0.000         0                                                                  pass
2023   257          0.043         50               0.020            0.038            0.460            1.381             0          0.000         0                                                                  pass
2024   259          0.008         52               0.000            0.062            0.361            1.376             0          0.000         0                                                                  pass
=== XNGUSD  (weekend-gap median pre-2020 0.217 vs 2021-24 0.219; ratio flag False) holdout counts {'n_bars': 494, 'duplicate_days': 0, 'gaps_over_4d': 0}
      bars  open_eq_share  weekend_n  weekend_zero_share  weekend_gap_med  weekend_gap_p95  weekend_gap_max  sat_sun_bars  partial_share  bad_ohlc                                                               verdict
year                                                                                                                                                                                                                    
2010   171          0.000         14               0.000            0.116            0.258            0.290             0          0.012         0                                              FLAG: partial bars >0.5%
2011   258          0.000         50               0.000            0.137            0.571            0.992             0          0.004         0                                                                  pass
2012   277          0.004         34               0.000            0.112            0.517            0.559            18          0.061         0  FAIL: 18.0 Sat/Sun bars; partial bars >2%; 277.0 bars in a full year
2013   311          0.003          0                 NaN              NaN              NaN              NaN            52          0.158         0  FAIL: 52.0 Sat/Sun bars; partial bars >2%; 311.0 bars in a full year
2014   276          0.000         34               0.000            0.172            1.150            1.439            18          0.040         0  FAIL: 18.0 Sat/Sun bars; partial bars >2%; 276.0 bars in a full year
2015   258          0.062         52               0.019            0.333            0.668            0.874             0          0.000         0                                                                  pass
2016   258          0.039         51               0.000            0.318            0.863            1.547             0          0.000         0                                                                  pass
2017   257          0.043         50               0.000            0.311            0.932            1.038             0          0.000         0                                                                  pass
2018   258          0.066         52               0.000            0.199            1.664            2.243             0          0.000         0                                                                  pass
2019   258          0.081         52               0.058            0.151            0.882            1.666             0          0.000         0                                                                  pass
2020   259          0.027         52               0.000            0.262            0.991            1.463             0          0.000         0                                                                  pass
2021   258          0.054         52               0.000            0.308            1.122            1.642             0          0.000         0                                                                  pass
2022   258          0.027         51               0.000            0.299            0.938            1.358             0          0.000         0                                                                  pass
2023   257          0.039         50               0.020            0.110            0.414            0.636             0          0.000         0                                                                  pass
2024   259          0.046         52               0.000            0.216            1.321            1.865             0          0.000         0                                                                  pass
=== USDJPY  (weekend-gap median pre-2020 0.102 vs 2021-24 0.074; ratio flag False) holdout counts {'n_bars': 496, 'duplicate_days': 0, 'gaps_over_4d': 0}
      bars  open_eq_share  weekend_n  weekend_zero_share  weekend_gap_med  weekend_gap_p95  weekend_gap_max  sat_sun_bars  partial_share  bad_ohlc                                    verdict
year                                                                                                                                                                                         
2010   131          0.000          6               0.000            0.092            0.128            0.136             0          0.000         0                                       pass
2011   260          0.127         52               0.000            0.110            0.328            0.638             0          0.000         0                                       pass
2012   260          0.169         53               0.000            0.076            0.254            1.506             0          0.000         0  FLAG: open=prev close >15pp above 2021-24
2013   260          0.162         52               0.000            0.125            0.718            1.489             0          0.000         0  FLAG: open=prev close >15pp above 2021-24
2014   260          0.215         52               0.000            0.104            0.395            0.562             0          0.004         0  FLAG: open=prev close >15pp above 2021-24
2015   259          0.178         52               0.000            0.124            0.575            1.290             0          0.000         0  FLAG: open=prev close >15pp above 2021-24
2016   260          0.088         52               0.000            0.127            0.500            0.835             0          0.000         0                                       pass
2017   259          0.100         51               0.000            0.096            0.523            1.361             0          0.000         0                                       pass
2018   259          0.019         52               0.000            0.078            0.360            0.632             0          0.000         0                                       pass
2019   259          0.116         52               0.019            0.086            0.682            0.851             0          0.000         0                                       pass
2020   260          0.008         52               0.000            0.114            0.837            1.800             0          0.000         0                                       pass
2021   260          0.004         52               0.000            0.095            0.294            0.618             0          0.000         0                                       pass
2022   259          0.012         51               0.000            0.067            0.268            0.569             0          0.000         0                                       pass
2023   259          0.000         51               0.000            0.070            0.349            0.700             0          0.000         0                                       pass
2024   261          0.008         52               0.019            0.057            0.387            0.601             0          0.004         0                                       pass
=== AUDJPY  (weekend-gap median pre-2020 0.123 vs 2021-24 0.098; ratio flag False) holdout counts {'n_bars': 496, 'duplicate_days': 0, 'gaps_over_4d': 0}
      bars  open_eq_share  weekend_n  weekend_zero_share  weekend_gap_med  weekend_gap_p95  weekend_gap_max  sat_sun_bars  partial_share  bad_ohlc                                                               verdict
year                                                                                                                                                                                                                    
2010   312          0.000          0                 NaN              NaN              NaN              NaN            52          0.074         0                             FAIL: 52.0 Sat/Sun bars; partial bars >2%
2011   311          0.296          1               0.000            0.070            0.070            0.070            51          0.158         0  FAIL: 51.0 Sat/Sun bars; partial bars >2%; 311.0 bars in a full year
2012   296          0.253         17               0.059            0.113            0.386            0.914            36          0.105         0  FAIL: 36.0 Sat/Sun bars; partial bars >2%; 296.0 bars in a full year
2013   259          0.023         52               0.000            0.138            0.570            1.566             0          0.000         0                                                                  pass
2014   260          0.023         52               0.000            0.092            0.526            0.647             0          0.004         0                                                                  pass
2015   259          0.089         52               0.000            0.122            0.670            1.238             0          0.000         0                                                                  pass
2016   260          0.177         52               0.000            0.106            0.718            0.882             0          0.000         0                             FLAG: open=prev close >15pp above 2021-24
2017   259          0.201         51               0.000            0.156            0.587            1.962             0          0.004         0                             FLAG: open=prev close >15pp above 2021-24
2018   259          0.120         52               0.000            0.089            0.571            1.072             0          0.000         0                                                                  pass
2019   259          0.108         52               0.000            0.137            0.659            1.312             0          0.000         0                                                                  pass
2020   260          0.004         52               0.000            0.106            0.756            1.688             0          0.000         0                                                                  pass
2021   260          0.008         52               0.000            0.110            0.332            0.746             0          0.000         0                                                                  pass
2022   259          0.004         51               0.020            0.104            0.391            0.940             0          0.000         0                                                                  pass
2023   259          0.008         51               0.000            0.078            0.362            0.425             0          0.000         0                                                                  pass
2024   260          0.004         52               0.019            0.092            0.303            0.575             0          0.000         0                                                                  pass
=== JPN225_FUSION  (weekend-gap median pre-2020 0.073 vs 2021-24 0.047; ratio flag False) holdout counts {'n_bars': 495, 'duplicate_days': 0, 'gaps_over_4d': 0}
      bars  open_eq_share  weekend_n  weekend_zero_share  weekend_gap_med  weekend_gap_p95  weekend_gap_max  sat_sun_bars  partial_share  bad_ohlc                                             verdict
year                                                                                                                                                                                                  
2010    52          0.000          0                 NaN              NaN              NaN              NaN            52          0.000         0                             FAIL: 52.0 Sat/Sun bars
2011    52          0.019          0                 NaN              NaN              NaN              NaN            52          0.000         0   FAIL: 52.0 Sat/Sun bars; 52.0 bars in a full year
2012    53          0.019          0                 NaN              NaN              NaN              NaN            53          0.000         0   FAIL: 53.0 Sat/Sun bars; 53.0 bars in a full year
2013    52          0.000          0                 NaN              NaN              NaN              NaN            52          0.000         0   FAIL: 52.0 Sat/Sun bars; 52.0 bars in a full year
2014    52          0.000          0                 NaN              NaN              NaN              NaN            52          0.000         0   FAIL: 52.0 Sat/Sun bars; 52.0 bars in a full year
2015    52          0.000          0                 NaN              NaN              NaN              NaN            52          0.000         0   FAIL: 52.0 Sat/Sun bars; 52.0 bars in a full year
2016    52          0.000          0                 NaN              NaN              NaN              NaN            52          0.000         0   FAIL: 52.0 Sat/Sun bars; 52.0 bars in a full year
2017    53          0.000          0                 NaN              NaN              NaN              NaN            53          0.000         0   FAIL: 53.0 Sat/Sun bars; 53.0 bars in a full year
2018    52          0.000          0                 NaN              NaN              NaN              NaN            52          0.000         0   FAIL: 52.0 Sat/Sun bars; 52.0 bars in a full year
2019   181          0.006         31                 0.0            0.073            0.422            0.527            21          0.011         0  FAIL: 21.0 Sat/Sun bars; 181.0 bars in a full year
2020   259          0.000         52                 0.0            0.103            1.477            2.072             0          0.000         0                                                pass
2021   259          0.012         52                 0.0            0.053            0.248            0.366             0          0.000         0                                                pass
2022   258          0.000         51                 0.0            0.040            0.208            0.641             0          0.000         0                                                pass
2023   258          0.012         50                 0.0            0.041            0.250            0.347             0          0.000         0                                                pass
2024   259          0.000         52                 0.0            0.062            0.185            1.028             0          0.000         0                                                pass
```
