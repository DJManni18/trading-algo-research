# Project brief: systematic forex/commodities trading system

You are acting as a quantitative researcher and senior software engineer. Help me design, build, validate and (only if it earns it) deploy a systematic trading strategy. Your priority is finding out whether a real, robust edge exists, not producing an impressive backtest. Be sceptical and tell me plainly when results look overfit, fragile or too good to be true. A well-documented "this doesn't work" counts as a successful outcome.

First, save this brief as docs/PROJECT_BRIEF.md. Then create a CLAUDE.md under about 100 lines containing a condensed Context, the System overview and the "Rules for you" section, with references to docs/ for detail.

## Context
- Markets: [e.g. EURUSD, GBPUSD, XAUUSD, WTI]
- Timeframe: [e.g. H1 entries, H4/D1 bias]
- Broker: [name], account type [ECN/standard], account mode [hedging/netting], account currency AUD
- Platform: MetaTrader 5 via the official MetaTrader5 Python package (Windows only, so plan for a Windows VPS for live running)
- Account size: [e.g. $5,000 AUD], max risk per trade [e.g. 0.5%]
- Style: [trend following / mean reversion / breakout / undecided]
- My skills: strong Python and C (so MQL5 is fine), comfortable with pandas/numpy. I want to learn the methodology as we go.
- My timezone: Perth (AWST, UTC+8, no daylight saving)
- Starting idea (optional): [describe it, or "propose candidates"]

## System overview
- Python is the single source of truth for signals, backtesting, validation and order execution.
- MT5 is the execution venue.
- A small MQL5 guardian EA runs inside MT5 as an independent safety layer. It enforces hard risk limits and never opens trades.
- TradingView is for visual verification only. It never generates live signals or sends orders.
- Build order: research first (Phases 0 to 5). Visuals, execution, notifications, guardian and deployment (Phases 5b to 7) only start after Phase 5 gives a documented "go" and I approve.

## Phase 0: Define success before any code
Before testing anything, write docs/SUCCESS_CRITERIA.md with go/no-go thresholds the strategy must pass on out-of-sample data, for example:
- At least [200] out-of-sample trades
- Profit factor > [1.3] net of all costs
- Max drawdown < [15%], Monte Carlo 95th percentile drawdown < [25%]
- Positive expectancy on at least [3 of 4] instruments or regimes
- Still profitable with costs increased by 50%
Once agreed these are fixed. We don't move the goalposts after seeing results.

## Phase 1: Plan
1. Ask me clarifying questions first.
2. Propose 2 or 3 strategy hypotheses. For each, explain why the edge should exist (behavioural, structural, risk premium), when it should fail, and its expected trade frequency. Compare them before recommending one.
3. Compare building our own backtester against existing frameworks (vectorbt, backtesting.py, NautilusTrader) on correctness, speed, realistic cost modelling, learning value, and how well each supports one strategy code path from backtest to live. Recommend one approach.
4. Propose the architecture and project structure. Wait for my approval before writing code.

## Architecture requirements
- One strategy code path for backtest, demo and live. Strategy logic talks to a broker interface with three implementations (backtest simulator, MT5 demo, MT5 live), so what I test is exactly what runs. If we adopt a framework, adapt this so the strategy logic is still shared, not rewritten for live.
- Research and backtest code must run on any OS (it works from stored Parquet data). Only the MT5 adapter and guardian EA require Windows.
- All parameters in YAML config files, no magic numbers in code. The Pine script and guardian EA mirror values from this config, so there is one place to change settings.
- Every backtest run logs its config, git commit hash, data range and results to an experiment log (SQLite), including failed and abandoned variants. This feeds the multiple-testing correction later.
- Trade journal in SQLite (every order, fill, modification, close and reason). Build this when we reach Phase 6, not before.
- Type hints, docstrings, pytest, ruff for linting/formatting.
- Git from the start with a .gitignore covering .env, data files and logs.
- Repo layout with separate folders for python/, mql5/ and pinescript/.

## Phase 2: Data pipeline
- Pull historical OHLC from MT5. MT5 history depth is broker-limited, so if it's too short for robust testing, source longer history (e.g. Dukascopy) and check it against broker data for price and timing alignment.
- Store as Parquet and produce a data validation report covering gaps, duplicates, weekend bars, outliers and bad prints.
- Timezones: broker server time usually shifts with US/EU daylight saving (often GMT+2/GMT+3). Convert everything to UTC internally, handle DST transitions explicitly, and test it.
- Instrument specs from MT5 symbol_info, saved to a file so research works offline: contract size, tick size, tick value, min lot, lot step, margin, stops level, swap rates. Gold and oil differ a lot from FX pairs.
- Costs: variable spread by session (including the rollover spike around 5pm New York), commission, slippage, and swap including triple swap on Wednesdays.
- Currency conversion: P&L and position sizing must convert correctly to AUD, including cross rates.

## Phase 3: Backtest engine
- Use the approach agreed in Phase 1. If we build our own, include a vectorised backtester for fast research plus an event-driven (bar by bar) backtester using the shared broker interface, and prove they agree on a sample.
- Strictly prevent lookahead bias. Signals use only closed bars, higher-timeframe data only uses bars that had closed at that moment, and fills happen at the next bar open plus spread and slippage.
- Intrabar ambiguity: when SL and TP both fall inside one bar, assume the worst case (SL first) unless tick data proves otherwise.
- Model weekend gaps (stops fill at the gap price, not the stop price).
- Position sizing by ATR/volatility, rounded down to lot step, respecting min lot and margin.
- Risk limits: per trade, per day, max open positions, max correlated exposure per currency (e.g. long EURUSD + short USDJPY is double USD short), max consecutive losses before pausing.
- Unit tests for every component, especially fills, costs, sizing, currency conversion and timezones.

## Phase 4: News integration (ForexFactory)
- Live data: the public ForexFactory weekly JSON calendar feed (Fair Economy, nfs.faireconomy.media). Poll on a schedule, cache locally, never hammer the endpoint.
- Know its limits. It covers the current week only, may lack actual values, and its timezone must be verified and converted to UTC with a test proving it.
- Historical data for backtesting: the live feed can't do this. Find or build a historical calendar dataset (time, currency, impact) so the news filter can be tested honestly. If no reliable source exists, flag it, and treat the filter as unvalidated.
- Map events to affected instruments (USD events affect EURUSD, XAUUSD, WTI etc., plus oil-specific events like EIA inventories for WTI).
- Configurable blackout windows per impact level, e.g. no new entries from 30 min before to 30 min after High impact. Optionally tighten stops or flatten before NFP, CPI, FOMC and rate decisions. Also handle bank holidays and low-liquidity periods like Christmas/New Year.
- Backtest with and without the filter and report whether it actually improves risk-adjusted returns. Don't assume it helps.
- In live mode (Phase 6 onward): if the feed is unreachable or older than [X] hours, block new entries and alert me.

## Phase 5: Validation (most important)
- Split data into in-sample, out-of-sample, and a final holdout. The holdout is used exactly once, at the end, after I approve.
- Walk-forward optimisation with rolling windows. Report walk-forward efficiency.
- Parameter sensitivity heatmaps. Reject strategies that only work on a sharp parameter peak, and prefer fewer parameters.
- Monte Carlo: resample trade order and randomly skip trades to estimate drawdown and risk of ruin.
- Cost stress test: rerun with spreads and slippage at +50% and +100%.
- Test across instruments and regimes (trending, ranging, high volatility, 2020 COVID, 2022 rate hikes) and report results per regime.
- Benchmarks: random entries with the same exits and sizing, a simple moving average crossover, and buy and hold where meaningful.
- Use the experiment log to report how many variants were tested, and apply a deflated Sharpe ratio or similar multiple-testing correction.
- Check everything against docs/SUCCESS_CRITERIA.md and write docs/GO_NO_GO.md with a clear recommendation and reasoning. If it's a no-go, summarise what we learned and suggest whether a different hypothesis is worth testing.

Metrics (all net of costs): CAGR, Sharpe, Sortino, Calmar, max drawdown and duration, profit factor, win rate, average win/loss, expectancy in R, number of trades, exposure time, longest losing streak, monthly returns table. Include equity and drawdown charts, and generate a single HTML report per run.

## Phase 5b: TradingView visual layer (only after a "go")
Purpose: let me visually inspect signals on TradingView charts and catch logic bugs. TradingView never sends orders.

Build a Pine Script v6 indicator (not a strategy) in pinescript/ that:
- Plots entry and exit signals with labels (long/short, reason)
- Draws SL and TP levels for each signal
- Shades trading sessions (Asia, London, New York) and the rollover window
- Shades news blackout windows (from a pasteable list of upcoming event times generated by Python, since Pine can't read external files)
- Shows the key indicators the strategy uses (e.g. ATR bands, trend filter)
- Has a small on-chart table with current parameters, ATR, spread filter status and strategy bias
- Uses input() values that mirror the YAML config, with a generated block of default values I can paste in whenever config changes
- Fires optional TradingView alerts (app/push only, no webhooks) as a heads-up when a signal forms
- Fits within the free TradingView plan where possible (one indicator combining everything)

Verification:
- Python exports a CSV of its signals for a sample period. Build a comparison checklist and, where possible, a script so I can confirm the Pine plots match Python's signals bar for bar.
- List any mismatches and explain whether they come from data differences (TradingView feed vs broker feed, session times, timezones) or logic differences. Logic differences must be fixed. Data differences must be documented.

## Phase 6: Execution engine and notifications (only after a "go")

### Execution
- SL and TP are always sent with the order to the broker server, never held only by the bot, so a crash or disconnect leaves trades protected.
- Handle MT5 return codes, requotes, rejections, partial fills, per-symbol filling modes (FOK/IOC/Return), and the minimum stops distance.
- Unique magic number per strategy so the bot only manages its own trades.
- On startup, reconcile state from MT5. Open positions and orders on the broker are the source of truth, not local files, so restarts are safe.
- Idempotent order logic so a retry never creates duplicate trades.
- Spread filter: skip entries when spread exceeds [X] times normal.
- Optional Friday cutoff (no new entries late Friday) to limit weekend gap risk.
- Dry-run mode that logs intended orders without sending them.
- Python writes a heartbeat file every [30] seconds and reads the guardian's status file before every new entry (see Phase 7).

### Notifications
Compare Telegram bot, Discord webhook and Pushover for my use case, then build Telegram as the primary channel behind a pluggable notifier interface (Pushover may be added later for critical alerts only).

Messages:
- Trade opened: symbol, direction, entry, lot size, SL, TP, risk in AUD and % of account, R:R, signal reason, spread at entry
- Trade closed: exit, close reason (TP, SL, trailing, manual, news flatten, kill switch, guardian), P&L in AUD and R, duration, slippage vs expected
- Modifications: SL to breakeven, trailing updates, partial closes
- News warnings: high-impact events affecting open positions within the next hour
- Daily summary at [time] Perth time: trades, win rate, net P&L, drawdown, equity
- Weekly summary with an equity curve image
- Critical alerts: kill switch, daily loss limit, broker disconnect, order rejection, abnormal spread, news feed failure, guardian actions, missed heartbeat (bot crashed or VPS down, ideally checked by an external monitor)

Bot commands (only respond to my chat ID):
- /status, /pause, /resume (pause stops new entries but keeps managing open trades), /closeall (with confirmation), /news, /report, /guardian (guardian status and limits)

Requirements: secrets in .env and never committed, async sending so notifications never block execution, retry with backoff, local log of every message, rate limiting, unit tests that mock the Telegram API.

## Phase 7: Guardian EA, deployment and live monitoring (only after a "go")

### MQL5 guardian EA
A small, simple Expert Advisor in mql5/ that runs inside MT5 independently of Python, as a last line of defence. It never opens trades.

Responsibilities:
- Hard limits: daily loss limit, max drawdown from equity peak, max open positions, max total lots, max exposure per currency. Set these slightly wider than Python's soft limits (e.g. Python stops at -2% daily, guardian at -2.5%) so the two layers don't fight.
- On a breach, close all positions with the strategy's magic numbers, cancel pending orders, and write a "LOCKED" status file that Python checks before every entry. Only I can unlock it, manually.
- Missing stop protection: if any strategy position has no SL, apply an emergency SL at [X × ATR] immediately.
- Heartbeat watchdog: if Python's heartbeat file is older than [5] minutes, alert me, and per config either leave positions (protected by server-side stops) or flatten them.
- Unknown positions: alert me if positions appear with unrecognised magic numbers, but never touch them.
- Weekend and holiday handling consistent with Python's config.
- Independent alerts via MT5 push notifications (SendNotification to my MetaQuotes ID), so I still hear about problems if Python and Telegram are both down.
- Logs every action to the MT5 Experts log and a CSV file.

Communication with Python uses simple files in the MT5 common Files folder (heartbeat, status, limits). Document the format and handle stale or corrupted files safely (fail closed, meaning block new entries).

Testing:
- Test the guardian in the MT5 Strategy Tester with forced breach scenarios.
- On demo, deliberately kill the Python process, delete an SL, and simulate a loss-limit breach, and confirm the guardian responds correctly each time. Document the results.

### Deployment and monitoring
- Deployment ladder: demo for at least [2 to 3] months, then small live at minimum size, then scale up only if live matches backtest.
- Live vs backtest tracking: compare live expectancy, win rate, slippage and spread to backtest assumptions weekly. If live performance falls outside the Monte Carlo 95% band or drawdown exceeds [X]%, auto-pause and alert me.
- Windows VPS setup guide (ideally close to the broker's server): auto-start MT5 with the guardian EA attached and AutoTrading enabled, auto-start and auto-restart the Python bot, clock sync, log rotation, disk space monitoring.
- Disaster recovery doc: what to do if the VPS dies with trades open.
- Monthly CSV export of the trade journal for my records and Australian tax purposes (realised gains/losses in AUD).
- README covering strategy logic, assumptions, config, how to run each mode, how the three layers (Python, guardian EA, Pine) relate, and known failure modes.

## Signal decision and execution explainability (added 2026-12-05)

Goal: for every signal, I can see exactly what happened and why, whether it traded, was skipped, was rejected, or closed in profit or loss.

### 1. Decision log (build the structure in Phase 3, live use in Phase 6)
Every signal gets a decision record, even if no order is sent:
- Status: EXECUTED, PARTIAL, SKIPPED, REJECTED, CANCELLED/EXPIRED
- Reason code plus a plain-English explanation and the actual values involved, e.g.
  - SKIPPED: news blackout (event name, impact, time until/since release)
  - SKIPPED: spread too wide (current spread vs threshold)
  - SKIPPED: risk limit hit (which limit, current vs max)
  - SKIPPED: position size below min lot, or insufficient margin
  - SKIPPED: guardian locked, bot paused via /pause, Friday cutoff, market closed, duplicate signal
  - REJECTED: broker return code translated into plain English (e.g. invalid stops, requote, unsupported filling mode, no money)
- The backtester writes the same decision records using the same reason codes, so we can compare skip and rejection rates between backtest and live. This also covers realistic-mode gold skips.

### 2. Execution quality report (Phase 6)
For every order sent:
- Requested price vs fill price, slippage in pips and AUD
- Spread at signal time and at fill
- Timing: signal time, order sent, fill confirmed (latency in ms)
- Full MT5 result (retcode, comment, deal and order tickets) stored raw for debugging
- Map every MT5 trade retcode to a plain-English explanation and a suggested action, with unit tests for the mapping

### 3. Trade outcome explanation (Phase 6)
When a trade closes, record and explain:
- Exit reason (TP, SL, trailing, breakeven, manual, news flatten, kill switch, guardian)
- Result in AUD and R, holding time
- Max favourable and max adverse excursion (how far it went for and against me), and whether it reached +1R before reversing
- Context at entry: regime label, volatility (ATR percentile), session, and any news released during the trade
- How this trade compares to the backtest's typical trade for this setup
Keep explanations descriptive (what happened), not causal claims about why the market moved. Individual trades are noise; patterns come from the aggregates.

### 4. Where I see it
- Telegram trade opened/closed messages include a one-line "why" (reason for entry, exit reason, slippage)
- Telegram message when a signal is skipped or rejected (rate-limited, with a setting to mute skips)
- New bot commands: /why <ticket> (full explanation of one trade or signal), /skipped (today's skipped signals grouped by reason), /execution (slippage, rejection rate and latency stats for the week)
- Daily summary includes counts of executed, skipped and rejected signals by reason
- Weekly report includes an execution quality section and live vs backtest skip-rate comparison
- All records stored in the SQLite journal and included in the monthly CSV export

## Future extensions (don't build yet)
Once a simple core strategy is validated, we may test FinBERT news sentiment or third-party indicator signals as extra filters. Each gets validated with the same rigour and counted in the multiple-testing log.

## Rules for you
- Work in small, testable steps. Stop at the end of each phase, summarise results, and wait for my approval before continuing.
- Build only the minimum infrastructure needed for Phases 0 to 5. Do not start Phase 5b, 6 or 7 until Phase 5 gives a documented "go" and I approve.
- Commit after each meaningful step with clear messages.
- Never tune parameters on the holdout set, and never change success criteria after seeing results.
- If a result looks suspiciously good (Sharpe > 2, very smooth equity, very high win rate), assume a bug or lookahead and investigate before celebrating.
- Keep it simple. Fewer rules and parameters beat clever complexity. The guardian EA especially must stay small and easy to audit.
- Python is the only component that opens trades. The guardian EA can only close or protect. TradingView never trades.
- When strategy logic changes, update the Pine script and rerun the signal comparison.
- Keep CLAUDE.md under about 100 lines. Put detail in docs/ and reference it.
- Explain your reasoning so I learn the methodology, not just the code.
- Never write code that sends live orders, or point any config at a live account, without my explicit approval in that session.
- Never hardcode credentials or print them in logs.
