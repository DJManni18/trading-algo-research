# Phase 2 gate — data pipeline (for review, 2026-12-17)

Phase 2 is complete apart from the open items below. No backtest has been run, and the
experiment log doesn't exist yet. Detail: `docs/DATA_FINDINGS.md` (narrative and decisions),
`docs/DATA_VALIDATION.md`, `docs/ALIGNMENT_FUSION.md`, `docs/RESEARCH_DATA.md`,
`docs/SPREADS_FUSION.md`, `docs/COSTS_FUSION.md`.

## Deliverables against the brief (Phase 2)

| Brief item | Status | Where |
|---|---|---|
| Historical OHLC from MT5; longer history from another source, checked for price/timing alignment | Done. HistData M1 2010-01..2026-11-13; Fusion M1 (3 months), H1 (real from 2020-07), ticks (8.5 months). Timing lag 0 in every month after the clock fix; price offsets FX 1–5 pts, gold ~25 pts | `ALIGNMENT_FUSION.md` |
| Parquet + validation report (gaps, duplicates, weekend bars, outliers, bad prints) | Done | `DATA_VALIDATION.md`, `data/parquet/` |
| UTC, explicit DST handling, tested | Done. HistData two-segment clock (NY to 2018, EET−7 from 2019); Fusion NY+7 verified on US/EU mismatch weeks; tests | `DATA_FINDINGS.md` §1 |
| Instrument specs saved for offline use (contract, tick, lots, margin, stops, swaps) | Done (Fusion) | `data/specs/fusion.json` |
| Costs: session spread incl. rollover, commission, slippage, swap incl. triple | Spread model + commission done; slippage **proposed**; swap rates and triple day in specs, applied in Phase 3; news widening needs the Phase 4 calendar | `COSTS_FUSION.md` |
| AUD conversion incl. crosses | Conversion chain verified against MT5 tick values (≤ 0.001%); code in Phase 3 | `DATA_FINDINGS.md` §7 |
| Instrument set + holdout fixed before any backtest | Done: EURUSD, GBPUSD, USDJPY, XAUUSD, AUDUSD; holdout 2025-01-01..2026-11-30, enforced by the loader | `SUCCESS_CRITERIA.md`, `config/base.yaml` |
| Gap handling | Feb–Jul 2023 filled from Fusion H1 (4,017 flagged H1 bars across 5 instruments), seams checked | `RESEARCH_DATA.md` |

## Open items for your decision

1. **FX base spread source.** I couldn't find the ~0.12 pip EURUSD average. Fusion publishes 0.03
   (EURUSD), 0.06, 0.06, 0.02. The config uses your 0.24 pip for EURUSD and scales the others by
   Fusion's ratios (GBPUSD 0.48, USDJPY 0.48, AUDUSD 0.16): about 8× the published figures.
   Keep, or switch to a strict 2× published (0.06 / 0.12 / 0.12 / 0.04 pip)? It must be settled
   before the first backtest and never changed after.
2. **Slippage** (proposed): 1 point (0.1 pip) per FX fill, 5 points ($0.05) per gold fill.
3. **Assumed multipliers:** Asia ×1.5 on the FX base; news ×3 from −5 to +15 min. Confirm, or
   revisit once `log-spreads` has a few weeks of gold data around releases.
4. **Holdout tail 14–30 Nov 2026 is missing** (HistData hasn't published it; the re-download was
   byte-identical). Options: (a) fill from Fusion M1 (lag 0 in Sep–Nov, small offsets),
   level-adjusted and flagged, like the 2023 fill; (b) recheck HistData in early January. The
   holdout is only opened at the end of Phase 5, so (b) costs nothing now.
5. **Partial HistData hours at outage edges** (Feb–Jul 2023). They cause the largest seams
   because their high/low is understated. Replace hours with < 58 M1 bars inside the window by
   flagged Fusion H1 bars too? A small change, but it is more spliced data.
6. **Gold commission is unverified.** MT5 symbol specs have no commission field, so the model
   assumes A$4.50 round turn for gold, as for FX. It can only be confirmed from a real (demo)
   fill in Phase 6, or from Fusion support.

## Housekeeping

- `log-spreads` is safe to run alongside the other `mt5-*` commands (tested: a polling process
  kept receiving fresh ticks through two other connect/shutdown cycles). The instance started
  on 2026-12-17 stopped writing at 07:00:50 UTC; restart it in its own window.
- Pepperstone comparison: once the demo is set up, run `mt5-symbols`, `mt5-specs`,
  `mt5-spreads`, `spread-model --broker pepperstone` and compare its FX spreads with the
  modelled values.

## Pipeline commands (rebuild from scratch, offline after the first two)

```
tradealgo fetch-histdata            # download (cached) + build M1 Parquet
tradealgo mt5-specs; tradealgo mt5-fetch; tradealgo mt5-fetch --timeframe H1; tradealgo mt5-spreads
tradealgo build-histdata            # offline rebuild from cached zips
tradealgo validate-data             # validation report + HistData H1/H4/D1
tradealgo align-check               # HistData vs Fusion timing/price
tradealgo build-research            # gap fill + research H1/H4/D1 (read via the holdout guard)
tradealgo spread-model; tradealgo cost-model
```
