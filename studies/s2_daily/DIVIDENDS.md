# Index dividend yields, 2013-2024: APPROVED 2026-12-25 (Addendum R6)

In `config/studies/s2/costs.yaml` (`annual_yield`, basis 365, one row per year from 1 January); a
test compares it with this table. All sources read 2026-12-25 (Perth).

| | US500 | EUSTX50 | HK50 | JPN225 |
|---|---|---|---|---|
| Longs receive | 70 % | 70 % | 70 % | 70 % |
| Shorts pay | 100 % | **110 %** (most years are estimates) | **120 %** (2013-2020 may be too low) | 100 % |

Provisional (item 6) until Fusion says whether longs receive what shorts pay. **Disclosure:**
dividends are spread evenly over the year, not paid on real ex-dates.

| Year | US500 % | EUSTX50 % (proposed) | EUSTX50 net % (derived) | HK50 % (proposed) | HK50 % (printed yield) | JPN225 % |
|---|---|---|---|---|---|---|
| 2013 | 1.96 | 3.59 (e) | 3.01 | 3.20 | 3.20 | 1.41 |
| 2014 | 1.92 | 3.29 (e) | 2.76 | 3.60 | 3.60 | 1.48 |
| 2015 | 2.12 | 2.92 (e) | 2.46 | 4.15 | 4.15 | 1.67 |
| 2016 | 2.04 | 3.54 (e) | 2.98 | 3.77 | 3.77 | 1.69 |
| 2017 | 1.83 | 3.03 (e) | 2.55 | 2.98 | 2.98 | 1.66 |
| 2018 | 2.14 | 3.25 (e) | 2.73 | 4.10 | 4.10 | 2.24 |
| 2019 | 1.81 | 3.26 | 2.74 | 3.52 | 3.52 | 1.87 |
| 2020 | 1.52 | 2.34 | 2.05 | 2.90 | 2.90 | 1.47 |
| 2021 | 1.24 | 2.27 (e) | 1.91 | 3.07 | 2.42 | 1.75 |
| 2022 | 1.74 | 3.03 (e) | 2.54 | 3.53 | 3.30 | 2.24 |
| 2023 | 1.47 | 3.01 (e) | 2.52 | 4.27 | 4.00 | 1.83 |
| 2024 | 1.27 | 2.99 (e) | 2.51 | 3.92 | 3.60 | 1.78 |

(e) = estimate, see EUSTX50. All yields are on the year-end index level.

## Sources
- **US500** [FETCHED https://pages.stern.nyu.edu/~adamodar/pc/datasets/histretSP.xls, 2026-12-25]:
  Damodaran (NYU Stern), dividends of the year / year-end S&P 500.
- **HK50, printed yields**
  - 2013-2021 [FETCHED HKEX Fact Books 2013-2017 and 2021, 2026-12-25], table "Average dividend
    yields ... of HSI", e.g.
    https://www.hkex.com.hk/-/media/HKEX-Market/Market-Data/Statistics/Consolidated-Reports/HKEX-Fact-Book/HKEX-Fact-Book-2021/FB_2021.pdf
    (2017 in both the 2017 and 2021 books: 2.98).
  - 2022-2024 [FETCHED Hang Seng Indexes year-end reports, 2026-12-25]:
    https://www.hsi.com.hk/static/uploads/contents/en/dl_centre/other_materials/20241231e.pdf
    (also 20231229e, 20221230e, 20211231e). 2021 there is 2.4, matching HKEX's 2.42.
- **HK50, proposed 2021-2024:** the HSI Dividend Point Index in the same reports (717.6, 698.3,
  727.1, 786.7 points: the dividends that went ex in the year) / year-end HSI. These are
  0.2 to 0.7 points higher than the printed yields, so **2013-2020 may be understated**.
- **JPN225** [FETCHED https://indexes.nikkei.co.jp/en/nkave/archives/data?list=dividend,
  2026-12-25]: last December value of each year, "Index Weight Basis" (the index is price-weighted).
  Whether Nikkei uses paid or forecast dividends is [UNVERIFIED].
- **EUSTX50: weakest of the four.** No free yearly gross yield was readable: STOXX refuses
  automated downloads.
  - 2019: 122.09 dividend points [search excerpt of a STOXX article,
    https://stoxx.com/pandemic-fuels-trading-in-euro-stoxx-50-dividend-and-total-return-futures/].
    2020: 83.03 [FETCHED Eurex settlement notice of 2020-12-18,
    https://www.eurex.com/ex-en/trade/production-newsboard/XEUR-FINAL-SETTLEMENT-PRICE-INDEX-DIVIDEND-CONTRACTS-DEC20-2379564].
    Both / year-end level.
  - Other years: net total return [FETCHED
    https://www.dai.de/fileadmin/user_upload/251231_EuroStoxx-Rendite-Dreieck_Web.pdf, 2026-12-25]
    minus price return [FETCHED https://en.wikipedia.org/wiki/EURO_STOXX_50, 2026-12-25] = the net
    yield (after withholding tax). Divided by 0.84 to estimate gross. Net / gross was 0.84 in
    2019 and 0.88 in 2020; 0.84 is the lower, which gives the higher yield.
  - The returns are printed to 0.1 %, so each net yield is good to about +-0.05 points.
  - The German Wikipedia page prints other year-end levels for 2019-2021. The English ones are
    used; a second source (1stock1, search excerpt) agrees with them.
