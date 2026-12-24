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

## Pre-registered D1 checks (Addendum B6), up to 2024-12-31 — RESULT: FAIL for six markets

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
