# trading-algo-research

A research system built to answer one question honestly: **does a simple trend-following
breakout strategy have a real, robust edge on EURUSD, GBPUSD, USDJPY, AUDUSD and gold
(XAUUSD) after realistic retail costs?** Answer: **no.**

- **The test:** the strategy was tested under a validation protocol frozen before any result was
  seen.
- **The result:** a profit factor of 1.04 and an out-of-sample Sharpe of 0.24 over 2014–2024. It
  failed 4 of 8 pre-registered criteria, so the verdict is **NO-GO**.
- **Why that counts as success:** the goal was never a good-looking backtest. The goal was a
  process that can tell a weak edge from a real one, and refuses to rescue a strategy once the
  numbers are in.
- **What was held back:** the 2025–2026 holdout stays unopened for any future study.

Full verdict: [`docs/GO_NO_GO.md`](docs/GO_NO_GO.md). No live trading code exists; nothing here
places orders.

---

## Results at a glance

**Out-of-sample 2014–2024** (11 walk-forward years, one stitched account; A$5,000, 0.5% risk per
trade, all costs):

| | Strategy | MA 50/200 crossover | Gold buy-and-hold (CFD, with swap) | Gold buy-and-hold (investor, no swap) |
|---|---|---|---|---|
| CAGR | 1.6% | 1.6% | 6.9% | 9.3% |
| Sharpe | 0.24 | 0.42 | 0.46 | 0.63 |
| Max drawdown | 15.4% | 12.9% | 29.8% | 27.6% |
| Trades | 2,085 | 56 | 1 | 1 |

**The 8 pre-registered criteria** (`docs/SUCCESS_CRITERIA.md`, frozen before any data was loaded):

| # | Criterion | Threshold | Result | |
|---|---|---|---|---|
| 1 | Trade count | ≥ 200, ≥ 30 per instrument | 2,085 | pass |
| 2 | Profit factor | > 1.25 | 1.04 | **fail** |
| 3 | Drawdown | max < 15%, Monte Carlo p95 < 25% | 15.4% / 24.8% | **fail** |
| 4 | Breadth | 3 of 5 instruments and regimes positive | 3 / 4 | pass |
| 5 | Costs +50% | profit factor > 1.0 | 1.01 | pass |
| 6 | Deflated Sharpe | ≥ 0.95 (N = 80 trials) | 0.26 | **fail** |
| 7 | Beats random entries | > 95th pct of 1,000 runs | +0.019 R vs +0.011 R | pass |
| 8 | Walk-forward efficiency | ≥ 0.5 | 0.23 | **fail** |

None of the bug-hunt tripwires fired (Sharpe > 2, win rate > 65%, log-equity R² > 0.98).

The benchmarks are context, not recommendations. `docs/GO_NO_GO.md` §6 explains why none of
them, nor the best in-hindsight grid point, should be adopted on the basis of this run.

## Lessons learned

- **The edge was thin compared with costs.** +0.019 R per trade, net of all costs. Costs ×1.5
  leave almost nothing, and ×2 turns it negative.
- **In-sample flattered the strategy by about 4×.** The picks averaged 6.6%/yr in-sample against
  1.5%/yr out-of-sample (walk-forward efficiency 0.23).
- **Parameter selection added nothing.** The walk-forward result matched the median grid point.
  Ranking 54 configurations by Sharpe differences of a few tenths was ranking noise.
- **Profit came mainly from two macro episodes:** COVID 2020 and the 2022 rate hikes.
- **The mechanism didn't show up.** The trend strategy did no better in trending markets than in
  ranging ones.
- **High volatility hurt on every instrument.** AUDUSD lost money in every regime.
- **A$5,000 is too small to trade gold at 0.5% risk.** Realistic mode skipped 20% of gold
  signals because of the minimum lot.

## How it works

```
HistData M1 ──┐                                   ┌── walk-forward selection (IS only)
MT5 demo ─────┼─> align / validate / resample ──> ├── stitched OOS account
(read-only)   │   H1/H4/D1 Parquet (UTC)          │     + Monte Carlo, regimes, DSR,
spreads, swap ┘          │                        │       random-entry + MA + buy-and-hold
                         v                        │       benchmarks, cost stress,
news calendar ──> event-driven engine ────────────┘       realistic-mode sizing
                  (costs, risk limits, decision log)  ──> HTML report + experiment log
```

| Layer | What it does | Code |
|---|---|---|
| **Data pipeline** | HistData M1 (2010+) checked against broker MT5 bars. UTC throughout, with DST-aware broker clock segments. D1 closes at 17:00 New York, and H4 bars sit on the same grid. Gaps are flagged, not silently filled. Validation reports cover coverage, gaps, outliers and timezone checks against scheduled releases. | `data/` |
| **Cost model** | Time-varying spreads by hour of week, rollover and news; commission; slippage (doubled on stop fills); historical swap rebuilt from overnight rates, including triple-swap days; all converted to AUD with cross rates. Gold spreads come from logged demo ticks. FX spreads are modelled conservatively. | `costs/`, `data/spread_model.py`, `fx/` |
| **News calendar** | Historical high-impact events (a ForexFactory archive cross-checked against official central-bank and statistics-office dates), with an alias table. A read-only live feed has safety nets. Blackout windows around releases. | `news/` |
| **Engine** | Event-driven, on bid bars. Fills at the next bar's open; buys pay the ask. Stops are checked before targets inside a bar (worst case), and weekend gaps fill at the gap price. Multi-timeframe legs on a single H1 timeline. Research sizing (fractional) and realistic sizing (lot steps, minimum lot, margin, skipped trades). | `backtest/`, `broker/sim.py` |
| **Risk limits** | 0.5% risk per trade, 2% daily loss limit, max 3 positions, one position per instrument, 1% net exposure per currency, optional Friday cutoff. | `risk/` |
| **Explainability** | Every signal, taken or skipped, gets a DecisionRecord with a shared reason code. | `core/decisions.py` |
| **Validation** | Walk-forward (4y in-sample / 1y out-of-sample), with neighbourhood-smoothed Sharpe selection and a minimum-trades floor. In-sample scores come from causal daily marks, so trades still open at a window's end never leak out-of-sample prices into the score. Runs on a multiprocessing grid. | `validation/` |
| **Governance** | Experiment log in SQLite: every variant counts toward the deflated Sharpe. A **blindness guard** refused every performance figure until the protocol was frozen and the user flipped a config flag. The holdout guard sits in the data loader. A read-only MT5 login refuses to connect if trading is allowed. | `experiments/`, `config/` |

## Robustness checks

- **Pre-registration:** success criteria, hypotheses, the parameter grid, the variant budget and
  the validation protocol were all committed before results existed. The unblinding moment is
  its own commit.
- **Walk-forward:** 11 rolling windows. Selection uses in-sample data only, and a test shows that
  scrambling out-of-sample prices changes no in-sample score.
- **Deflated Sharpe ratio** (Bailey & López de Prado), counting every logged trial.
- **Monte Carlo:** 10,000 permutations of trade R-multiples with 10% random skips.
- **Random-entry benchmark:** 1,000 runs with the same instruments, counts, exits and costs.
- **Cost stress:** total costs ×1.5 (criterion) and ×2 (reported).
- **Regime breakdown:** trending, ranging, high volatility, COVID 2020, 2022 hikes; per
  instrument too.
- **Sensitivity heatmaps** over the full grid.
- **Realistic-mode rerun** with real lot constraints.
- **Sanity tripwires** that force a bug hunt before any verdict.
- **Lookahead tests:** for example, results must not change when future bars are altered.
- **Equivalence tests:** H4 logic on the H1 timeline must reproduce the H4-bar engine.
- **Oracle test:** checked against an independent backtester.
- **Gate reviews:** an independent review at every phase gate deliberately planted leaks to test
  the tests.

## Repository layout

```
python/tradealgo/   package (data, costs, fx, news, backtest, broker, risk, strategy, validation)
python/tests/       pytest suite (synthetic data; tests needing real data skip without it)
config/             all parameters in YAML (no magic numbers in code)
docs/               one document per phase: brief, criteria, hypotheses, findings, gates, verdict
experiments/        experiment log (SQLite), versioned as evidence for the trial count
scripts/            Windows helpers for the read-only spread logger
```

The process is documented phase by phase in `docs/`. A good reading order:
1. `SUCCESS_CRITERIA.md`
2. `HYPOTHESES.md`
3. `VALIDATION_PROTOCOL.md`
4. `GO_NO_GO.md`

`CLAUDE.md` holds the working rules given to the AI coding assistant (Claude Code) used to build
the project.

## Running the tests

```bash
python -m venv .venv && . .venv/Scripts/activate     # Windows Git Bash; use bin/activate elsewhere
pip install -e "python[dev]"
python -m pytest python/tests
ruff check python
```

The suite runs on synthetic data and needs no downloads. Python 3.11+. Research code is
OS-independent. Only the optional MT5 adapter (`pip install -e "python[mt5]"`) needs Windows.

## Data (not included)

No market or calendar data is in this repository, and none may be redistributed. To reproduce
the research you would need:

| Data | Source | Command |
|---|---|---|
| M1 prices 2010–2026 | [HistData.com](https://www.histdata.com) free M1 files (their terms apply) | `tradealgo fetch-histdata`, `validate-data`, `build-research` |
| Broker specs, bars, spreads | A MetaTrader 5 **demo** account with an investor (read-only) login; credentials go in a local `.env` (see `docs/MT5_SETUP.md`) | `tradealgo mt5-specs`, `mt5-fetch`, `log-spreads` |
| Historical news calendar | The ForexFactory calendar archive on Hugging Face (`Tropstan/Forex_Factory_Calendar`, research and educational use only) plus official central-bank calendars | `tradealgo news-build` |
| Overnight rates for swap | Public central-bank rate series (`docs/SWAP_FUSION.md`) | `tradealgo swap-model` |

Everything lands under `data/`, which is gitignored.

## Licence

MIT (see `LICENSE`). It covers the code and documents only, not any third-party data. The
optional `oracle` test extra (`backtesting.py`) is AGPL. It is used only as an independent
check in tests and is never imported by the package.
