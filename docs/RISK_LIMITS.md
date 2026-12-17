# Risk limits and sizing (Phase 3, approved 2026-12-17)

Config: `config/base.yaml` → `risk`. Code: `risk/sizing.py`, `risk/limits.py`.

| Rule | Value | Applies in |
|---|---|---|
| Risk per trade | 0.5% of equity, on the initial stop distance | both modes |
| Daily loss | equity ≤ −2% vs start-of-day equity (17:00 NY roll) → no new entries until the next roll; open trades stay | both |
| Max open positions | 3 | both |
| One position per instrument | `DUPLICATE_SIGNAL` | both |
| Max net currency exposure | 1.0% of initial risk per currency; XAUUSD = XAU vs USD (long gold = short USD) | both |
| Consecutive-loss pause | research: **logged only** (shadow, threshold 10, 5 days); realistic/live: threshold set after Phase 5 | see below |
| Margin | notional AUD / 30 (FX), / 20 (gold): measured with MT5 `order_calc_margin`, 2026-12-17 | realistic |
| Competing signals | earlier bar close wins; same bar close → `risk.instrument_priority` order (EURUSD, USDJPY, GBPUSD, AUDUSD, XAUUSD) | both |
| Lot rounding | down to 0.01; below min lot → `BELOW_MIN_LOT` skip, never rounded up | realistic |

## Competing signals (locked at the Phase 3 gate, 2026-12-17, before any performance seen)

Every instrument carries USD, so signals often compete for the same 1.0% USD budget. Rule:

1. Signals are handled in bar-close time order. An order accepted at an earlier close is
   pending or open, and counts toward exposure, when a later signal is checked.
2. Signals at the **same** bar close are checked one at a time in the fixed order
   `risk.instrument_priority` = EURUSD, USDJPY, GBPUSD, AUDUSD, XAUUSD (rough market liquidity,
   gold last). Each one sees the exposure of everything accepted before it. Instruments not in
   the list (tests only) follow alphabetically.
3. The order never depends on how the input data were assembled (`event.signal_order`).

The tie-break is arbitrary but fixed. `test_signal_priority.py` proves the same inputs give the
same skips whatever the input order, and that reversing the priority reverses who is skipped.
Phase 3 engine checks ran in config order (EURUSD, GBPUSD, USDJPY, XAUUSD, AUDUSD); the new
order was chosen before any performance was seen.

## Why the loss pause is not applied in research mode

Exact probability of at least one run of *k* or more consecutive losses in *n* independent trades
at a 35% win rate (recursion over run length; checked by 20,000-path simulation: 0.617 vs 0.616):

| Trades *n* | k = 8 | k = 10 | k = 12 | k = 15 |
|---|---|---|---|---|
| 100 | 69% | 37% | 17% | 4.7% |
| 200 (≈ 1 year) | 91% | **62%** | 32% | 9.8% |
| 1,000 (≈ 5 years) | ~100% | 99% | 87% | 42% |

So the user's estimate is right in substance: about 0.94 streaks of 10+ are **expected** per
200-trade year, and a given year has a 62% chance of at least one. Over the multi-year backtest it
is near certain. Real trend-following losses cluster (choppy regimes), so streaks are, if anything,
longer than this independent-trade maths says. A fixed pause at 10 would therefore fire routinely
and could cut off the trend that ends a drawdown.

Plan: research mode logs every shadow pause window and the entries it would have skipped. After
Phase 5 the realistic/live threshold is set from the **Monte Carlo** losing-streak distribution of
the validated strategy (e.g. beyond its 99th percentile, using block resampling to keep
clustering), as a broken-system circuit breaker, not a variance filter.
