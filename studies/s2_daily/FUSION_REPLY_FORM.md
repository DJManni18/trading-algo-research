# Fusion reply form (Study 2, Addendum N6)

**Replies received 2026-12-25.** Status per item, and what is still open: COSTS.md, "Status of
items 1-12 after the replies".

Fill one row per item from Fusion's dated written reply. Copy the reply verbatim into the
COSTS.md reply log. Values go into `config/studies/s2/costs.yaml` (new file, outside the hash)
unless the "Field" column says otherwise. Every value needs a `source:` line (date + who).
Then `cost_sanity.py` must PASS before the blind flip is raised.

Markets: US500, EUSTX50, HK50, JPN225 (indices) · XAUUSD, XAGUSD (metals) · XTIUSD, XNGUSD
(energy) · USDJPY, AUDJPY (FX). Dates `YYYY-MM-DD`; a "dated table" = `[[from-date, value], ...]`
with the first date on or before 2013-01-01 (one row if the value never changed).

| # | Item | Field it fills | Format needed from Fusion |
|---|---|---|---|
| 1 | Commission (indices, energy, metals) | `markets.<M>.commission` = `{kind, value, per}` | Per symbol: **either** A$ per lot (`per_lot`) **or** % of notional (`pct_notional`, give as %, stored as a fraction); per side or round turn. Must be in **A$**: a USD per-lot fee isn't supported (item g, not built). FX: A$4.50 RT per lot (H1) unless Fusion says otherwise. |
| 2 | Typical spreads, demo vs live | none: `markets.<M>.spread: {logger_p90: true}` (M2) | Per symbol, typical live spread in points at the session open, and whether live is wider than demo. The logger's p90 is used. A wider live figure goes to the user (it may raise a cost, never lower one). |
| 3 | Index financing | `markets.<idx>.financing` = `{kind: benchmark, benchmark, basis, m_long, m_short, short_credit}` **or** `markup_from_current`; plus `benchmarks.<CCY>.file`, `current_benchmark.<CCY>` | Per index: benchmark name (US500 → USD, EUSTX50 → EUR, HK50 → HKD, JPN225 → JPY, or what Fusion uses); markup long and short in %/yr, and since when (with dates if changed); 360 or 365 day basis; whether a short is credited when benchmark − markup > 0. If Fusion gives only today's swaps: swap long/short (%/yr or points), the date, and the benchmark value they used. |
| 4 | Triple-swap weekday | none in costs.yaml: `data/specs/fusion_s2.json` `swap_rollover3days` (MT5) | Per symbol: the weekday charged 3 nights. Extra holiday nights are **not** supported; if Fusion charges them, that goes to the user. |
| 5 | Commodity CFDs: structure, roll, swaps | `markets.<M>.financing` = `{kind: points \| annual_pct, long, short, markup_long, markup_short [, basis]}` (XTIUSD, XNGUSD; **also XAUUSD, XAGUSD, USDJPY, AUDJPY, see note**); roll dates → `rolls.yaml` (user ruling) | Swap long and short per symbol, in points per lot per night **or** %/yr (say which and, for %, 360 or 365), with their **history** back to 2013 as dated rows; the markup inside them (same units); roll method and dates (CFD rolls with the future, or spot?). |
| 6 | Index dividends | `markets.<idx>.dividends` = `{kind: ex_date, events, share_long, share_short}` **or** `{kind: annual_yield, yield_table, basis, share_long, share_short}` **or** `{kind: none}` | Whether long positions are credited and short positions charged, and at what share (e.g. long 100 %, short 100 %). Either each ex-date with its amount in index points (2013–2024; weekdays only), or the method (annual yield) with yield history as dated rows. |
| 7 | Pre-2020 history provenance | none (DATA.md, verdict limitation) | Where the pre-2020 MT5 D1 history comes from and how futures-based symbols were rolled. Text answer. |
| 8 | Trading hours, breaks, holidays | none: `config/studies/s2/markets.yaml` `open_hour_ny` (fixed by B2 from measured bars) | Per symbol session open (NY or server time) and breaks. A mismatch with B2 goes to the user. |
| 9 | Gap and stop fills, guaranteed stops | none (research has no stops) | Text answer, recorded for a later live phase. |
| 10 | Margin / leverage | none (realistic mode doesn't model margin) | Per symbol leverage for a retail AUD account. Recorded; affects no criterion. |
| 11 | Roll cost inside commodity financing | none directly: decides how item 5's swaps are read (I2 offsets stay) | Yes/no: does the XTIUSD/XNGUSD swap already include the roll cost? Is there a **separate per-roll fee or price adjustment**? A separate fee isn't supported (item f, not built) and goes to the user. |

| 12 | Swaps for all 10 markets (Addendum O6) | `markets.<M>.financing` (pattern per O4, see `verify/financing_cases.py`) | Per symbol, today's long and short swap **with its date**, in the units below, and the history as dated rows if Fusion has it; the markup if Fusion states it; and **whether the demo account's swaps equal live** (P1). Otherwise the markups are worked out per P3: long and short separately against the benchmark on the same date, a negative one set to 0; −(long + short) / 2 only for XTIUSD/XNGUSD when the swap includes the roll cost. Points are converted with the quote read with the swap (P2). A markup above 10 % a year goes to the user before use. |

**Item 12 units** (MT5 `swap_mode` from `data/specs/fusion_s2.json`, read 2026-12-24 [RAN]):

| Market | MT5 swap units | Point | Contract | Today's demo swap L / S [RAN, demo] |
|---|---|---|---|---|
| US500, EUSTX50, HK50, JPN225 | % a year on the current price (mode 5) | 0.01 | 1 | −6.44/+2.02, −4.67/+0.42, −6.46/+1.84, −3.65/−0.55 |
| XAUUSD | points per lot per night (mode 1) | 0.01 | 100 oz | −56.65 / +26.30 |
| XAGUSD | points (mode 1) | 0.001 | 5,000 oz | −7.63 / +0.05 |
| XTIUSD | points (mode 1) | 0.001 | 1,000 bbl | +5.83 / −18.92 |
| XNGUSD | points (mode 1) | 0.0001 | 10,000 MMBtu | −144.90 / +25.86 |
| USDJPY, AUDJPY | points (mode 1), in JPY | 0.001 | 100,000 | +6.40/−17.80, +5.24/−12.62 |

One point per night on one contract unit = point × contract size in the quote currency per lot.
If a markup changed over time and can't be loaded as dated values, the largest is used (O3).
With no history, the median markup over the days logged from 2027-01-04 is used (daily swap log,
`data/swaps/fusion/s2/swaps.csv`). If live is more expensive, the median difference of the three
live readings is added (R3, `verify/live_swaps.py`).

**Note on financing coverage (found while preparing this form).** The loader needs a financing
spec for **all 10 markets**. Items 3 and 5 cover the indices and energy. XAUUSD, XAGUSD,
USDJPY and AUDJPY swaps aren't named in any item; they are listed under item 5 above so that
they get asked (now item 12). Without them the loader refuses.

After filling: remove each answered item from `study.yaml` `cost_model_blockers` (the user
only), run `cost_sanity.py`, then the unblind preconditions.
