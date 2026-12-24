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
