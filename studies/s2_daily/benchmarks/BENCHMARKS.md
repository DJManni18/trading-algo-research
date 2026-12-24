# Study 2 index financing benchmarks (Addendum M3)

Daily official overnight fixings, 2010-01-01 to 2024-12-31. Each file was fetched 2026-12-24
[FETCHED <url>, 2026-12-24] into its own folder under `data/raw/benchmarks/` and parsed in isolation
by `build_benchmarks.py` into `data/benchmarks/<name>.csv` (date, rate_pct). The data files are
gitignored; this record and the script are the reproducible part.

| Index | Benchmark | Administrator, source | URL | Fixings | Coverage |
|---|---|---|---|---|---|
| US500 | EFFR (effective federal funds rate) | Federal Reserve Bank of New York | `https://markets.newyorkfed.org/api/rates/unsecured/effr/search.csv?startDate=2010-01-01&endDate=2024-12-31` | 3,768 | 2010-01-04..2024-12-31, no gap > 10 days |
| EUSTX50 | EONIA (to 2021-12-31) | European Central Bank data portal, dataset EON | `https://data-api.ecb.europa.eu/service/data/EON/D.EONIA_TO.RATE?format=csvdata&startPeriod=2010-01-01&endPeriod=2022-01-31` | 3,074 | 2010-01-04..2021-12-31 |
| EUSTX50 | €STR (from 2019-10-01) | European Central Bank data portal, dataset EST | `https://data-api.ecb.europa.eu/service/data/EST/B.EU000A2X2A25.WT?format=csvdata&startPeriod=2019-10-01&endPeriod=2024-12-31` | 1,347 | 2019-10-01..2024-12-31 |
| HK50 | HIBOR overnight fixing | Hong Kong Monetary Authority API (daily figures, interbank liquidity) | `https://api.hkma.gov.hk/public/market-data-and-statistics/daily-monetary-statistics/daily-figures-interbank-liquidity?pagesize=1000&offset=<0..7000>&sortby=end_of_date&sortorder=asc&fields=end_of_date,hibor_overnight` | 3,702 | 2010-01-04..2024-12-31, no gap > 10 days |
| JPN225 | Uncollateralized overnight call rate (TONA), daily average | Bank of Japan time-series API, FM01 / STRDCLUCON | `https://www.stat-search.boj.or.jp/api/v1/getDataCode?format=csv&lang=en&db=FM01&code=STRDCLUCON&startDate=201001&endDate=202412` | 3,672 | 2010-01-04..2024-12-30, **one 11-day gap** |

## Waiting for your ruling (M3: not used for a verdict until you accept)

**1. EUR: EONIA was replaced by €STR.**
- The ECB published €STR from 2019-10-01. From that day until EONIA ended on 2021-12-31, EONIA
  was exactly €STR + 0.085 pp on all 579 common days [RAN]. For example, on 2019-10-01 EONIA
  was −0.464 and €STR −0.549.
- Options:
  - (a) EONIA to 2021-12-31, then €STR: a −0.085 pp step on 2022-01-03.
  - (b) EONIA to 2019-09-30, then €STR: a −0.085 pp step on 2019-10-01.
  - **(c, proposed)** €STR basis throughout: EONIA − 0.085 before 2019-10-01, €STR from
    2019-10-01. No step. It is on the same basis as today's €STR, which M3 uses to derive the
    markup from Fusion's current swap, so the markup means the same thing in every year.
- Before 2019-10 EONIA was its own panel rate, not exactly €STR + 0.085. (c) therefore assumes
  the 0.085 relation held before it was fixed by rule. The ECB's recommended spread (0.085) was
  measured on the pre-€STR period, which is why (c) uses it.

**2. JPY: an 11-day gap from 2019-04-26 to 2019-05-07.**
- This was the 2019 Golden Week (the 10-day holiday for the imperial transition), when the
  call market was closed, so no fixing exists.
- The step-function rule (the latest fixing on or before each rollover) already carries
  2019-04-26's rate across it.
- Proposed: accept the carry, and let the loader allow this one documented closure. The loader
  rejects any gap over 10 days, so it would refuse the JPY file as it stands.

**USD and HKD:** single series, no replacement, no gap over 10 days. They are usable as they are.


## Joins and derived files (Addendum O1/O4, 2026-12-24) [RAN]
Script: `join_benchmarks.py` (run with `-I`); agreement check: `check_joins.py` (PASS).
- **EUR.csv** (+ `EUR_join.csv`, source per row): EONIA − 0.085 before 2019-10-01 (2,495
  rows), €STR from 2019-10-01. The exact EONIA − €STR = 0.085 on the 579 common days is by
  construction (EONIA was defined as €STR + 0.085 from 2019-10-01); earlier values approximate
  €STR.
- **JPY_joined.csv** (+ `JPY_filled.csv`): TONA with 6 filled weekdays (2019-04-29..05-03,
  05-06) at the last published rate (2019-04-26), reason recorded per row. `JPY.csv` (raw) is
  kept and is still refused by the loader.
- **AUD.csv:** RBA table F1, "Interbank Overnight Cash Rate" (series FIRMMCRID),
  https://www.rba.gov.au/statistics/tables/csv/f1-data.csv [FETCHED 2026-12-24, publication
  date 24-Dec-2026]; 3,542 fixings 2011-01-04..2024-12-31, longest gap 6 days. Raw file in
  `data/raw/benchmarks/AUD/`.
- **USDJPY_DIFF.csv, AUDJPY_DIFF.csv** (+ `*_parts.csv`): quote − base (JPY − USD,
  JPY − AUD) on each date either publishes, each side the latest fixing on or before it, on a
  365-day basis: USD fixings (360-day) are multiplied by 365/360 before subtracting, and the
  parts file records the published rate, its basis and the converted rate (P5). With
  the frozen benchmark formula this gives long = base − quote − m, short = quote − base − m.
  Ranges: USDJPY_DIFF −5.480 .. +0.034 %, AUDJPY_DIFF −4.690 .. −0.036 % (allowed: −7 .. +1 %,
  P4).
- The frozen loader accepts USD, EUR, HKD, JPY_joined, AUD and both DIFF files.
