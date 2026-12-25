# Study 2 cost model — status: NOT FROZEN (Fusion answers pending)

Rules (pre-registration Addendum A, 2026-12-23):
- All 10 items below are **PENDING FUSION** and **[UNVERIFIED]**. No value is filled from memory
  or guessed.
- While any item is pending, the cost model cannot be frozen, nothing is unblinded and the
  holdout stays shut. The guard is `config/studies/s2/study.yaml` `cost_model_blockers`,
  enforced by `tradealgo.studies` and tested in `python/tests/test_studies.py`.
- An item leaves PENDING only by (a) Fusion's dated written reply, recorded in the reply log
  below, or (b) a pessimistic fallback that the user approved **before any Study 2 result
  exists**.
- Demo spreads or demo fills never lower a cost (Addendum A item 6). They may raise one.

Support request sent by the user on **2026-12-19** [USER-RAN]. Its question
numbers differ from the item numbers here. Q8 (GER40/UK100/JPN225 history gaps) is a data
question and is not a cost item.

## Pending items

**Fusion replied on 2026-12-25.** The current status of each item is under "Status of items 1-12
after the replies" in the reply log. The table below is the state before the replies.

| # | Item | Status | Support Q | Held now (not a Fusion answer) |
|---|---|---|---|---|
| 1 | Commission on index, energy and metal CFDs | PENDING FUSION [UNVERIFIED] | Q1 | Nothing. FX commission A$4.50 RT per lot is from H1 (`docs/COSTS_FUSION.md`). |
| 2 | Typical spreads per symbol and session; demo vs live | PENDING FUSION [UNVERIFIED] | Q2 | Nothing for the 10 symbols. Demo FX quotes bid = ask [RAN, H1]. |
| 3 | Index financing: benchmark per index and markup | PENDING FUSION [UNVERIFIED] | Q3 | MT5 demo swap fields read 2026-12-19 [RAN]: US indices −6.44%/yr long, +2.02%/yr short; JPN225 −3.39 long, −0.81 short. Demo values, not confirmed as live. |
| 4 | Triple-swap weekday for indices, energy, metals | PENDING FUSION [UNVERIFIED] | Q4 | MT5 `swap_rollover3days` [RAN 2026-12-24]: Friday for the indices, XTIUSD and XNGUSD; Wednesday for the metals and FX. Sets the financing weights (pre-registration B3). |
| 5 | Commodity CFD structure, roll method and dates, swap updates and history | PENDING FUSION [UNVERIFIED] | Q5 | MT5 demo XTIUSD long swap +25.78 points, read 2026-12-19 [RAN]. H1 found no gaps at WTI expiries in Fusion H1 data (`docs/DATA_FINDINGS.md` §4) [RAN, H1]. |
| 6 | Dividend adjustments on index CFDs | PENDING FUSION [UNVERIFIED] | Q6 | Nothing. |
| 7 | Provenance and roll method of pre-2020 MT5 D1 history | PENDING FUSION [UNVERIFIED] | Q7 | D1 depth per symbol, read 2026-12-19 [RAN] (pre-registration §3). |
| 8 | Trading hours, breaks, holidays per symbol | PENDING FUSION [UNVERIFIED] | Q9 | Daily reopen hours measured from H1 bars, 2023–24 [RAN 2026-12-24] (pre-registration B2). Pre-2020 hours can't be measured. |
| 9 | Gap and stop fills; guaranteed stops | PENDING FUSION [UNVERIFIED] | Q10 | Since B1/B2, research uses no stop orders: exits are market fills at the next D1 open, gaps taken in full. Relevant only to a live disaster stop. |
| 10 | Margin / leverage per symbol, retail AUD | PENDING FUSION [UNVERIFIED] | Q10 | ASIC caps [FETCHED Explanatory Statement to Instrument 2020/986, legislation.gov.au, 2026-12-24]: USDJPY, AUDJPY 30:1; US500, EUSTX50, JPN225, XAUUSD 20:1; **HK50 10:1** (Hang Seng is not a listed major index); XAGUSD, XTIUSD, XNGUSD 10:1. Fusion's own figures still pending. |
| 11 | Whether XTIUSD/XNGUSD financing already includes the cost of contract rolls | PENDING FUSION [UNVERIFIED] | (new, H4) | The H4 roll adjustment removes each roll gap from P&L. If Fusion's financing already prices the roll, counting both would double it. Not counted twice; flagged until Fusion answers. Added 2026-12-24 (Addendum H4). |

## Proposed pessimistic fallbacks — NOT APPROVED

To be used only if Fusion doesn't answer, only with the user's approval, and only before any
Study 2 result exists. Each one is chosen to cost *more* than the likely truth, so a pass under
a fallback is a conservative pass. The ×1.5 stress in criterion 5 is applied on top. Parameter
values below are choices, not facts. Every input data series they need gets its own evidence
tag when it is obtained.

| # | Fallback | Why it is pessimistic |
|---|---|---|
| 1 | Charge commission on every symbol at **0.005% of notional per round turn**, on top of spreads. | The only documented Fusion commission is FX's A$4.50 per 100k units, roughly 0.003% of notional. Charging about 1.5× that rate on symbols that may be spread-only can only overstate costs. |
| 2 | Spread = the **90th percentile** of demo-logged spreads at the chosen execution hour, per symbol, logged for at least 4 weeks. Where demo quotes bid = ask (FX), use H1's conservative FX model (`docs/COSTS_FUSION.md`). Slippage of one spread per side on top. | The p90, not the median, at a fixed hour. Demo data can only raise this figure (item 6 rule). |
| 3 | Longs pay **benchmark + m_L**; shorts pay **m_S − benchmark**. If the result is negative, the short is credited nothing. m_L and m_S are the markups implied by the [RAN] demo swap fields, rounded **up** to the next 0.5%, minimum 2.5%. The benchmark is each index's official overnight rate history, fetched with its URL and date. | Takes the worst of the demo terms and the rounding. Shorts are never credited, though in a real account they can be. |
| 4 | Charge financing for **every calendar night held, plus one extra night per trade**. | Covers any triple-day timing and holidays without knowing the weekday. It overstates on average. |
| 5 | Commodity financing per night = the **larger absolute** of the demo long and short swap values, charged to **both** sides, never credited, and never below the interest equivalent of 2.5% a year on notional. Rolls are assumed to be in the price series. If the data check finds jumps at expiries, that is a data failure brought to the user, not something modelled away. | Ignores the favourable side, such as the positive XTIUSD long swap, and floors the charge. Constant current swap points over 2013–2024 could understate contango years, which is why there is a floor. |
| 6 | Longs receive **no dividends**. Shorts pay **1.25×** each index's published annual dividend yield, fetched with its URL and date, accrued daily. | Removes a credit that longs would really get and overcharges shorts. |
| 7 | No fallback value is possible. Pre-2020 data is accepted only if Study 2's own cross-check against an independent source passes thresholds set **before** the check is run. Provenance stays [UNVERIFIED] and is listed as a limitation in the verdict. If a market fails, stop and bring it to the user. The universe and test period are frozen and are not patched. | Provenance can't be made pessimistic. The independent check replaces trust. |
| 8 | Execution hour = a fixed H1 bar at least 1 h after the session opens, at least 1 h before it closes, and outside the rollover hour, taken from the MT5 session table [RAN when read]. A signal whose execution bar is missing executes at the next available bar. | Avoids the thin edges of the session. |
| 9 | Keep the engine's worst case: a gapped stop fills at the gap price, plus one spread of slippage. Assume no guaranteed stops. | Already the worst case. |
| 10 | Realistic mode only: leverage = the **lower** of the demo `order_calc_margin` result [RAN when read] and 10:1 for indices, metals and energy, and 20:1 for FX. | Lower leverage means more margin, so more skipped trades in realistic mode. Research mode (the verdict) is unaffected. |

Fallback status: **none approved** (user, 2026-12-24). Brought back when the spread log (4 weeks from
2027-01-04) is ready or Fusion replies. If any fallback is used in the end, the verdict lists which.

## Fusion reply log

Record each reply verbatim (or attach it), with the date received. Then match it to items 1–10
and list what is still unanswered.

| Date received | Items answered | Items still pending | Notes |
|---|---|---|---|
| — | — | 1–10 | Request sent 2026-12-19. No reply yet (2026-12-23). |
| 2026-12-25 | 1, 4, 8, 9, 10 answered (4, 8, 10 by pointing to the MT5 specification); 2, 3, 5, 6, 11 in part | 7, 12 not answered; see the table below | Two replies, verbatim below [USER-RAN, pasted by the user]. |

### Reply A, received 2026-12-25 (verbatim)
````text
Thank you for your email. 

Please be advised that the swap fees are not fixed. These fees are derived from the real-time raw prices supplied by our liquidity providers. 

To check this fee accordingly, you may check it on your MT4/5 platform by following the steps below. 

1. Open your MT4/MT5 terminal. 
2. Go to Market Watch (usually on the left side). 
3. Right‑click on any symbol. 
4. Click “Specification”.

5. In the pop‑up window, you’ll see the trading hours as well as the swap fees at the time and other information for that instrument.



For your ease, you can also explore the trading calculators that help in calculating the swap fees based on your anticipated duration of holding the trade:  Forex Trading Calculators: Margin, Pip, P&L | Fusion Markets
````

### Reply B, received 2026-12-25 (verbatim)
````text
Thank you for your patience and for providing such a detailed list of questions.

We understand that you're looking for accurate Live account trading conditions and historical information to support your strategy testing. We appreciate the importance of having reliable information for your calculations.

We also acknowledge your request to use this email as the updated version of your previous inquiry.

Please find our responses below.

1. Commission Structure

For our Zero accounts, commissions apply to Forex and Metals, while Indices and Energy CFDs are commission-free.

For an AUD-denominated MT5 Zero account, the standard commission is:

AUD 2.25 per standard lot per side
AUD 4.50 per standard lot round turn

This means:

Forex (USDJPY, AUDJPY): Commission applies.
Metals (XAUUSD, XAGUSD): Commission applies.
Indices (US500, EUSTX50, HK50, JPN225): No separate commission.
Energy (XTIUSD, XNGUSD): No separate commission.

Please note that spreads and applicable overnight swap charges may still apply.

You can review our commission structure here:

https://fusionmarkets.com/Trading/Trading-conditions

2. Spreads and Demo vs Live Accounts

Our spreads are variable and may fluctuate depending on market conditions, available liquidity, and volatility.

While Demo and Live Zero accounts follow the same general pricing structure, spreads and execution conditions may differ, particularly during periods of reduced liquidity or market reopening.

You can view our latest Live and historical spread information using the following tool:

https://fusionmarkets.com/trading/forex-cfd-spreads

You may also refer to our Trading Conditions page for additional information:

https://fusionmarkets.com/Trading/Trading-conditions

3. Index Swap Calculations

Overnight swap rates vary depending on the trading instrument, position direction, and prevailing market conditions.

You can view the applicable swap rates through MT5 by right-clicking the relevant instrument in Market Watch and selecting Specification.

Alternatively, you can use our Swap Calculator:

https://hub.fusionmarkets.com/public-calculators/swaps

4. Triple Swap Days

Triple swap days are determined by the applicable instrument specifications.

You can check the designated triple swap day for each instrument through MT5:

Open Market Watch.
Right-click the relevant symbol.
Select Specification.
Review the swap information.

5. Oil and Natural Gas Contracts

Fusion Markets offers the following energy Commodity CFDs:

XTIUSD: West Texas Intermediate (US Oil)
XNGUSD: Natural Gas

Our CFDs are based on spot or cash prices rather than directly reflecting futures prices.

6. Index Dividend Adjustments

Dividend adjustments on Index CFDs are applied to reflect the impact of dividends paid by companies within the underlying index.

Long positions: Receive a dividend adjustment (credit).
Short positions: Incur a dividend adjustment (debit).

Eligibility: Positions must be open before the ex-dividend date to qualify for the applicable adjustment.

These adjustments are applied as cash adjustments to your trading account.

Please note that dividend amounts and ex-dividend dates are determined by our liquidity providers based on the underlying market. Fusion Markets does not independently determine or modify these amounts.

7. Historical Price Data

Please note that the historical tick data available for backtesting purposes is limited to what is currently retained on our MT5 servers.

Unfortunately, we are unable to extend the available historical data or provide additional historical tick data files beyond what is currently accessible through the platform.

8. Trading Hours and Holiday Closures

Trading hours and scheduled market breaks vary depending on the instrument.

You can view the standard trading sessions directly through MT5 by right-clicking the relevant symbol in Market Watch and selecting Specification.

Please note that trading hours may change during public holidays or other market closures.

9. Price Gaps and Stop Loss Execution

Stop Loss orders are subject to market execution conditions.

If the market gaps beyond your specified Stop Loss level, such as following a weekend closure, the order may be executed at the next available market price rather than the originally requested Stop Loss price.

This is known as slippage and can occur during periods of increased volatility or reduced liquidity.

10. Margin and Leverage Requirements

Margin requirements and applicable leverage may vary depending on the trading instrument, account classification, and regulatory entity.

You can review the available margin information for individual instruments through the Specification section in MT5.

11. Oil and Natural Gas Rollover Costs

Our oil CFDs use a continuous pricing model, meaning they do not expire and do not require conventional futures contract rollovers.

Instead, pricing is calculated using a weighted average of the front-month and back-month futures contracts, with our liquidity providers gradually transitioning between contracts as the front-month contract approaches expiry.

This approach is designed to avoid abrupt price movements and separate price adjustments associated with conventional futures contract rollovers.

Please note that overnight swap charges are applicable based on the instrument's prevailing swap rates, which can be viewed directly through the Specification section in MT5.
````

### Status of items 1-12 after the replies (Addendum Q, 2026-12-25)
The guard in `study.yaml` is unchanged; only the user removes blockers.

| # | Item | Status | Basis | What closes it |
|---|---|---|---|---|
| 1 | Commission | **Closed** | A$4.50 round turn per lot on XAUUSD, XAGUSD, USDJPY, AUDJPY; none on indices and energy (reply B; the website says the same [FETCHED, 2026-12-25]) | - |
| 2 | Spreads | **Provisional** | Q3 rule, `verify/spread_floors.py` | January log (from 2027-02-01) and a ruling on AUDJPY |
| 3 | Index financing | **Provisional** | M3; no markup or benchmark named by Fusion | Demo = live confirmed (or accepted), then the median markup from 4 January |
| 4 | Triple-swap day | **Closed** | MT5 specification; the PDS agrees for metals (Wed) and indices (Fri); energy and FX from MT5 only | - |
| 5 | Commodity CFD structure | **Provisional** | Continuous price, weighted average of front and back month; fits I2's gradual rolls. No roll dates or swap history given | Items 11 and 12 |
| 6 | Dividends | **Provisional** | Longs credited, shorts debited in cash; shares 70 % / 100 % (Q6) | The user approves `DIVIDENDS.md` |
| 7 | Pre-2020 price history | **Closed by ruling, unanswered** | No source given; HK50 and JPN225 questions not explained. Own cross-checks stand (Q7) | Disclosed in the verdict |
| 8 | Hours, breaks, holidays | **Closed** | MT5 specification (Q8) | - |
| 9 | Gap and stop fills | **Closed** | Next available price; matches B1/B2. The PDS agrees | - |
| 10 | Margin | **Closed** | MT5 specification (Q8); affects no criterion | - |
| 11 | Roll cost inside energy swaps | **Open** | Not confirmed; Q5 test, `verify/energy_roll_test.py` | A direct answer, or the Q5 test |
| 12 | Swaps for all 10 markets | **Provisional** | Demo values logged daily; Fusion says swaps "are not fixed" and gave no history | As item 3 |

Blockers the user can remove: **1, 4, 7, 8, 9, 10**. Keep 2, 3, 5, 6, 11. Item 12 has no blocker
entry in `study.yaml`.

**For the verdict's limitations (Q7):** Fusion gave no source for its price history before 2020 and
did not explain the HK50 or JPN225 questions. Study 2 relies on its own cross-checks (DATA.md).

### PDS and FSG against our rules (Q4) [FETCHED, 2026-12-25]
- PDS, December 2026 (the February 2024 one couldn't be fetched; the site now links this one):
  https://dtokjwo2y5tee.cloudfront.net/ASIC_Product_Disclosure_Statement_December_2026_7c31c68704.pdf
  (sha256 55b62c32...). FSG, 1 July 2025:
  https://dtokjwo2y5tee.cloudfront.net/FM_ASIC_FSG_1_Jul_2025_81b655ced4_54fe176d25.pdf
  (sha256 2f45535e...). Copies in `data/raw/fusion_docs/` (gitignored).

| Point | Documents | Our rule | Result |
|---|---|---|---|
| Index long / short rate | Benchmark + mark-up / benchmark - mark-down; a negative short rate is a debit (PDS glossary, "Finance Rate") | M3, same signs | Agrees |
| When it applies | Only "in the absence of any valid nomination": Fusion may set the rate itself | Constant markup in past years | **Limitation:** past markups can't be known |
| Benchmark | LIBOR for longs, LIBID for shorts | EFFR, EUR, HKD, JPY overnight rates | Differs by name; separate long and short markups absorb a constant difference |
| Size of the mark-up | Up to 25 % | Above 10 % goes to the user | No conflict |
| Day count, indices | Contract value x rate / **360**, closing price (FSG) | `basis` was left open; test examples used 365 for HK50 and JPN225 | **Use 360 for all four indices** (config only) |
| FX and metals | Swap points x lots x pip value (FSG) | Points, converted at the quote read with the swap | Agrees |
| Commodities | No formula. A benefit or cost may also be "reflected in the price" for rolled products (PDS 3.15, which doesn't list commodities) | Q5 test | Doesn't settle item 11 |
| Dividends | Share CFDs only: the gross unfranked dividend, both ways. Silent on index CFDs | Longs 70 %, shorts 100 % | No conflict; suggests longs may get 100 % |
| Triple day | Metals Wed, indices Fri. FX and commodities: silent | MT5 specification | Agrees |
| Gapped stops | Filled at the opening level | Next available price | Agrees |

### Spread rule (Q3)
Published averages are for **one week only, 12-16 October 2026** [FETCHED
https://fusionmarkets.com/Trading/Trading-conditions, 2026-12-25]: "measured in pips with the
exception of Indices". Live or demo isn't stated. The pip size of metals and energy isn't stated
either; it is inferred from the demo's own spreads (`verify/spread_floors.py`).

| Market | Published | In MT5 points | Other floor |
|---|---|---|---|
| US500 / EUSTX50 / HK50 / JPN225 | 0.32 / 1.43 / 4.23 / 6.00 | 32 / 143 / 423 / 600 | - |
| XAUUSD / XAGUSD | 0.78 / 2.57 pips | 7.8 / 25.7 | - |
| XTIUSD / XNGUSD | 2.86 / 7.14 pips | 28.6 / 71.4 | - |
| USDJPY | 0.06 pip | 0.6 | **36.32**, Study 1 model, 17:00 New York, largest weekday cell |
| AUDJPY | 0.47 pip | 4.7 | **None: Study 1 never modelled AUDJPY.** Proposed, not applied: 35.0, from Study 1's USDJPY and AUDUSD cells combined |

Config alone can do it: `logger_p90: true` where the p90 is largest, otherwise `points:`. No code
change. `cost_sanity.py` now refuses a spread below the rule, and refuses AUDJPY until the ruling.

### Energy roll test (Q5)
- **Contract prices: no free source that a script may use was found.** EIA stopped the second
  contract on 2024-04-05. Yahoo's data host and Stooq bar scripts. CME's settlement pages are free
  to a person and show the last five trade dates, but a CME notice bars automated tools (search
  excerpt of Chadv23-364).
- The calculator is ready for hand-typed prices: `data/contracts/s2/front_two.csv`.
- Choices made before any test day: settlements of the swap's own date; median of the daily
  ratios implied / gap; days between the two expiries from the study's own expiry rule; missing
  days make the test incomplete.

## Fusion readiness of the frozen code (Addendum L4, 2026-12-24) [RAN, fake values only]
Script: `verify/fusion_ready.py`. The frozen cost model (`s2/costs.py` `Costs`) holds per-market
**constants**: spread in points, slippage in spreads, commission in A$ per lot round turn, a
signed annual financing rate for longs and for shorts, and a markup. Financing is charged
nightly as rate/365 × weight × real close × lots × contract size × FX (K1). The triple day
comes from each market's MT5 `swap_rollover3days` in the specs file.

| Possible Fusion answer | Through config alone? |
|---|---|
| Commission per side, A$ per lot | Yes: doubled into the round-turn value |
| Commission per round turn, A$ per lot | Yes |
| Commission in another currency per lot | Only approximately: the model holds one A$ constant, with no conversion at the fill |
| Commission as a % of notional | **No**: the charge is per lot, so it doesn't change with price or FX |
| Swap as an annual % | Yes. A 360-day basis can be rescaled in config (× 365/360) |
| Swap in points per lot per night | **No**: the engine charges a rate × price, so a points swap would need a price-dependent rate |
| Swap rates that change over time | **No**: one constant per market and side (a dated table fails validation) |
| Benchmark + markup | Only with a constant benchmark. A benchmark history needs the time-varying change above. A short credit floored at 0 works only with constants |
| Triple-swap day by market | Yes: per market from the specs file (verified: Wednesday vs Friday gives 34 vs 32 nights on the same trade). Extra holiday nights: no |
| Dividends by ex-date (long credit, short charge) | **No**: there is no dividend field. **An extra `dividends` key is silently ignored** (pydantic default), so a config could look applied when it isn't |
| Roll cost inside the swap | Yes: the swap rates carry it, and the I2 offsets remove the gap from P&L |
| Roll as a cash adjustment equal to the gap | Yes: the same as the I2 offsets |
| A separate per-roll fee or spread | **No**: there is no field |
| **Any answer at all** | **No loader exists from a config file to `Costs`.** `blind_run.py` hard-codes `placeholder(...)`, so even constant answers need code to read them |

**Needs a code change (listed, not changed; any change means rerunning J3(c) and a new hash):**
1. A config file for costs plus a loader into `Costs`. Make the model reject unknown keys
   (`extra="forbid"`), and wire it into the unblind run script, which is still to be built.
2. Commission as a % of notional, half at each fill on that fill's notional.
3. Swaps in points per lot per night, converted at the rollover FX.
4. Dated financing tables (benchmark history + markup; swap changes over time).
5. Dividends by ex-date, credit for longs and charge for shorts (COSTS.md rule 6 style).
6. A separate per-roll charge, if Fusion has one.
7. A non-A$ commission currency converted at the fill, if Fusion quotes one.

## After Addendum M (2026-12-24): what the code now accepts [RAN, synthetic values only]
Loader: `python/tradealgo/s2/cost_config.py` (`load_costs`). It reads one YAML file, rejects
unknown keys, missing keys, keys a kind doesn't use, null/NaN/inf, placeholder words
("PENDING", "TBD", ...), text outside `*_source` and note keys, unsorted or late-starting dated
tables, and weekend ex-dates. Spreads come from the logger's p90 (M2), never from config.

| Possible Fusion answer | Now |
|---|---|
| Commission per lot, per side or round turn | Yes (`per_lot`) |
| Commission as a % of notional | Yes (`pct_notional`, on each fill's real notional at that fill's FX) |
| Commission in another currency per lot | **No** (item g, left out as instructed) |
| Swap as an annual %, 360 or 365 basis | Yes (`annual_pct`, dated table) |
| Swap in points per lot per night | Yes (`points`, dated table, converted at the rollover FX) |
| Swap rates changing over time | Yes (every rate is a dated step table) |
| Benchmark + markup | Yes (`benchmark`: daily official history, M3; markup dated; optional short-credit floor; or `markup_from_current` from today's swap) |
| Dividends by ex-date / annual yield, long and short shares | Yes (`ex_date` / `annual_yield`) |
| A separate per-roll fee | **No** (item f, left out as instructed) |

Benchmark histories (M3): `benchmarks/BENCHMARKS.md`. The EUR join and the JPY Golden Week gap
await the user's ruling; until then the loader refuses EUR (no file) and JPY (11-day gap).

## Swap readings and the daily swap log (Addendum P, 2026-12-24) [RAN, demo values]
- `tradealgo log-swaps` (task "tradealgo s2 swap logger", every 15 minutes and at logon) writes
  one reading per symbol each weekday, at or after 12:00 UTC, to
  `data/swaps/fusion/s2/swaps.csv`. `spread-status` shows the last entry and missed weekdays.
- Energy swaps converted at the quote read with them (2026-12-24 14:36 UTC, mid price):

| Market | Quote | Long | Short | Symmetric markup (only if the roll is in the swap) |
|---|---|---|---|---|
| XTIUSD | 80.967 | +2.63 % a year | −8.53 % | 2.95 % |
| XNGUSD | 3.3575 | **−157.5 %** | +28.1 % | **64.7 %: above 10 %, needs the user's review** |

- These replace the figures converted at the 2024-04-05 price, which must not be used.
- XNGUSD's long swap is also outside the ±100 % range (O2), so it goes to the user for that too.
  Real costs are charged in full and gas is not dropped because of them (P2).
