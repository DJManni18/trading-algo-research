# Study 2: data-phase gate (closed 2026-12-24)

The user approved closing it under Addendum F5: F1 cleared (0 of 11 HK50 misses) and F3
explained. **No Study 2 performance result exists.** `blind: true` still holds. Evidence:
`DATA.md`; rules: `PREREGISTRATION.md` Addenda A–F.

## Universe and sources (unchanged)
- **Fusion MT5 D1:** US500, EUSTX50, HK50, XAUUSD, XAGUSD, XTIUSD, XNGUSD, USDJPY, AUDJPY.
- **HistData M1 → D1 (17:00 NY):** JPN225.
- Sunday bars are folded at load time (R1).
- Real close times, with the old 00:00 UTC closes, follow C5.

## Disclosures to carry next to the results
1. **HK50:**
   - The cross-check test (a) failed for 2012–2020 and stays on record.
   - **A GO also requires criteria 2, 5 and 6 to pass without HK50** (E1).
   - From about 2019-06 to 2020-03, HK50 closes are Hong Kong day-session prices (about 08:00
     UTC), earlier than the assumed 17:00 NY (F1). This creates no lookahead.
2. **EUSTX50:**
   - The 2019 data check failed: 7 low-tick bars (2019-10-25, 10-28, 11-25 to 11-29) are
     unverifiable and kept.
   - Its cross-check covers 2012 to 2018-12-14 only.
3. **JPN225:**
   - It starts on 2015-07-31 (C3), and the ≥ 20 trades minimum applies.
   - Its cross-check covers 2019–24 only, so 2015–18 is unchecked.
4. **XNGUSD:** checked 2011–2023 on 5-day returns away from expiry. 2024 is unchecked because
   EIA ends on 2024-04-05.
5. **XTIUSD:** 2012-01-02 and 2012-01-03 stay partial (flag only). In April 2020 Fusion tracked
   the June contract and never showed −37.63.
6. **Bad prints (listed, not repaired):** 6 market-days over 8 × ATR. 5 are confirmed. 1 is
   suspected: the AUDJPY 2020-03-09 low, which HistData supports.
7. **Holiday bars:** the 22 low-activity bars on holidays are kept (C1).
8. **AUDJPY:** cross-checked against AUDUSD × USDJPY (D1). HistData AUDJPY was faulty in
   2012–13.
9. **Independence:** 4.55 effective independent bets out of 10. No cap changes.
10. **Sources:**
    - The Hang Seng and Nikkei official OHLC come from a secondary source (CRAN `quarks`, from
      Yahoo Finance).
    - The STOXX official daily history was not obtainable.

## Must be settled before unblinding (doesn't block this gate)
- **Contract rolls** for XTIUSD and XNGUSD. The §3 roll check hasn't been run. A rule is proposed
  in `DATA.md` (F4) but not adopted. Gas needs EIA contract 2.
- **The Fusion cost items in `COSTS.md`** (all pending). They block freezing the cost model and
  opening the holdout. No fallback costs are approved.
- **Conversion timing (C5)** must go through `real_close_utc` when the engine is built (gate
  review).
- **Minor:** the checking code can read an independent price up to 1 minute late (gate review).
