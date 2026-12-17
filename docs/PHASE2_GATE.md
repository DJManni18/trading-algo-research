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
| Gap handling | Feb–Jul 2023 filled from Fusion H1 (4,226 flagged H1 bars across 5 instruments, incl. 209 partial edge hours), seams checked | `RESEARCH_DATA.md` |

## Gate decisions (user, 2026-12-17) and how they were applied

1. **FX spread base:** EURUSD 0.24, GBPUSD 0.48, USDJPY 0.48, AUDUSD 0.20 pip. Basis: independent
   third-party test averages for a comparable raw-spread account (Pepperstone Razor, published
   by a broker-comparison site; ~0.19 / 0.41 / 0.36 / 0.19 pip) plus a safety margin; not
   Fusion's own figures. Assumptions, to be checked during the one allowed recalibration. `config/brokers/fusion.yaml`.
2. **Slippage:** 0.1 pip FX / $0.05 gold per market fill; ×2 for stop-type fills (breakout
   entries, stop-loss exits); news multiplier applies on top. Config `slippage_pts`,
   `stop_fill_mult`.
3. **Multipliers:** Asia ×1.5 and news ×3 (−5..+15 min) confirmed as assumptions. **Exactly one**
   recalibration from `log-spreads` data is allowed, documented, and only before any Phase 5
   out-of-sample result exists; then the cost model is frozen (config `recalibration`).
4. **Holdout tail (14–30 Nov 2026):** wait for HistData; recheck in January 2027, else fill from
   Fusion M1 (flagged). Recorded as a **blocker** in `history.holdout_open_blockers`; the loader
   refuses to open the holdout while it is listed.
5. **2023 edge hours:** replaced by flagged Fusion bars (209 hours across 5 instruments); seams
   rechecked (`DATA_FINDINGS.md` §3, `RESEARCH_DATA.md`).
6. **Gold commission:** A$4.50 round turn kept as an UNCONFIRMED placeholder (config
   `commission_unconfirmed`, flagged in `COSTS_FUSION.md`) until you hear from Fusion support.

**Phase 2: closed 2026-12-17.**

## Housekeeping

- `log-spreads` is safe to run alongside the other `mt5-*` commands (tested: a polling process
  kept receiving fresh ticks through two other connect/shutdown cycles).
- The first instance (2026-12-17) stopped writing at 07:00:50 UTC. No log file existed, so the
  cause is not provable: the PC entered Modern Standby only 4 minutes later (15:04:54 AWST), and
  there is no crash event, which leaves a closed/interrupted window or a hung MT5 call. The
  logger now writes `logs/log_spreads_<broker>.log` with a 10-minute heartbeat, reconnects after
  6 failed polls, and a watchdog exits it if a poll hangs > 120 s. `scripts/log_spreads.cmd`
  restarts it after any exit; `scripts/register_log_spreads_task.ps1` starts that at logon.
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
