# Phase 1.3 — Backtester: build vs framework

**Constraint:** 10–20 h/week, and the goal is the soonest *trustworthy* Phase 5 result.

## What we need regardless of tool

Most of the hard parts of this project are FX-specific, and no framework provides all of them
out of the box:

time-varying spread by hour of week and around news · triple swap · weekend gap fills ·
worst-case intrabar SL/TP · conversion of P&L and sizing to AUD via cross rates · lot step / min lot / margin ·
per-currency exposure limits · consecutive-loss pause · research vs realistic sizing modes ·
experiment logging for the deflated Sharpe.

So the question is not "framework vs writing everything". It is whether the framework's core
saves more effort than bending it to these requirements costs.

## Comparison

| | **Own engine** | vectorbt (OSS) | backtesting.py | NautilusTrader |
|---|---|---|---|---|
| Correctness / transparency | Full control. Every rule is ours and tested. Risk: our own bugs. | Fast but opaque for complex order logic. Intrabar SL/TP ordering is limited. | Simple and readable, but single instrument only | Very rigorous event engine with production-grade order handling |
| Speed | Event loop ~seconds per run; vectorised research path for sweeps | **Fastest** (numpy/numba) | Slow for large sweeps | Fast (Rust core) |
| Realistic FX costs | Built exactly as specified | Per-bar fee/slippage arrays possible; no swap; AUD conversion by hand | Fixed commission/spread only; no swap; no multi-currency | Good: multi-currency accounts, rollover interest; time-varying spread needs custom fill/fee models |
| Portfolio (5 instruments, shared equity, currency exposure) | Yes (designed in) | Yes (cash sharing) | **No** | Yes |
| One code path, backtest → MT5 live | Yes: strategy talks to our `Broker` interface; the MT5 adapter is ~1 file | **No** live path; strategy would be rewritten | **No** live path | Yes, but **no MT5 adapter exists**; we would write a full Nautilus adapter (large) |
| Learning value | **Highest**: you build every assumption yourself | Medium | Low | High, but mostly learning the framework |
| Time to trustworthy Phase 5 (estimate) | Phase 3 ≈ 40–60 h | Fast start, then hacks for swap, AUD and portfolio limits; live path rewritten later | Disqualified (multi-instrument) | 60–100+ h incl. learning curve + MT5 adapter |

## Recommendation: build our own, small

1. **The event-driven engine is the source of truth.** It is a bar-by-bar loop, using the same
   `Broker` interface that MT5 will implement later. This one design decision is what gives "what
   I test is what runs".
2. **The vectorised fast path is conditional.** First, measure: profile the event engine on a
   full-history, all-instrument run and estimate Phase 5's total runtime. The main load is about
   1,000 random-entry runs plus the WFO grid and sensitivity runs, parallelised with
   multiprocessing. (Monte Carlo resamples trade lists, so it needs no engine runs.) A vectorised
   path is built only if that estimate is impractical, and if it is built, it must agree
   trade-for-trade with the event engine. Indicators are pure functions either way, so signal
   logic is never duplicated. *(Amended 2026-12-05 per user approval.)*
3. **backtesting.py as an independent test oracle only:** on a deliberately simple case (one
   instrument, fixed spread, no swap) our engine must reproduce its trades and P&L. This is a cheap
   way to catch our own bugs, and the oracle never touches production code. (It is AGPL, which is
   fine as a dev-only test dependency.)
4. **Add numba later** only if profiling shows we need it.

**Why not vectorbt?** It would get the first equity curve faster, but every FX realism item becomes
a workaround. The live path would also need a second implementation of the strategy, which
breaks the core architecture rule.

**Why not Nautilus?** It is the best engineered option, but the missing MT5 adapter and the
learning curve spend your hours on the framework rather than on the research question.

**Honest risk of building:** our engine will have bugs. The mitigations are TDD on fills, costs,
sizing and FX conversion; the future-data perturbation test (described in ARCHITECTURE.md); the
backtesting.py oracle; an independent subagent review for lookahead and cost-model errors; and,
if the fast path is built, the vectorised/event agreement test.

**Status: approved 2026-12-05.**
