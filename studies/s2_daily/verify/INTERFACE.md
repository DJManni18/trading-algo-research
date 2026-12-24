# Study 2 independent verification: input and output formats (Addendum J3)

This file defines **only** the data formats and the random-number protocol needed to compare two
implementations. **The rules themselves come from `studies/s2_daily/PREREGISTRATION.md` and its
addenda (A–M), which are the only authority.** Where this file seems to state a rule, the
pre-registration wins. If the pre-registration is silent on something you need, do **not**
guess: write it in `QUESTIONS.md` next to your code, with your best reading and the alternatives,
and carry on with your best reading.

## What you build
Everything **after the trade list** for one dataset:
- fills, FX conversion, financing, roll handling and sizing, for every listed trade;
- trade P&L in AUD and R;
- the account equity at every close, and the daily equity;
- all 8 criteria, the tripwires and the GO rule (§4b, E1, H4, J2);
- the random-entry rules (§4b criterion 7, I3, I4, J2) as specified under "Random-run rules".

## Input: one dataset = one directory
All times are UTC ISO-8601 (`2015-01-05T22:00:00+00:00`). Days are `YYYY-MM-DD`.

### `params.json`
```
{"ema_fast": 5, "ema_slow": 10, "breakout": 5, "atr": 5, "stop_atr": 3.0,
 "risk_per_trade": 0.005,
 "caps": {"equity": 0.015, "metals": 0.01, "energy": 0.01, "usdjpy": 0.005, "total": 0.04},
 "mode": "research",              # "research" or "realistic"
 "sizing_equity": 5000.0,         # null = size on the account's current equity (see §4b/D5)
 "start_equity": 5000.0,          # account cash at the start (AUD)
 "years": 3.5,                    # the test period length in years (K2: k = returns / years)
 "test_start": "2015-03-02",      # first day of the test (K2: the daily series starts on the
                                  # first trading date on or after it)
 "priority": ["A", "B"]}          # signal priority order (§ caps)
```

### `markets.json`
List of markets:
```
{"name": "A", "cluster": "equity", "sector": "indices", "quote_ccy": "USD",
 "contract_size": 1.0, "volume_min": 0.01, "volume_step": 0.01, "point": 0.01,
 "triple_weekday": 5,             # MT5 swap_rollover3days: 1 = Monday ... 5 = Friday
 "open_hour_ny": [18],            # B2 opening hour(s), New York time (H1)
 "first_entry_day": "2015-01-01"}
```
Clusters: `equity`, `metals`, `energy`, `usdjpy` (each its own cap, plus the total cap).

### `bars/<market>.csv`
`day, open, high, low, close, close_utc, offset`. Bid prices. `open` is the price at the
real session open (the open time is defined in the pre-registration, H1). One row per trading day, in date
order. `close_utc` is the real close time (C5). **The prices are the roll-adjusted series**
(G1/H4/I2): signals, ATR, stops and price P&L use them. `offset` is the additive roll offset
of that bar, so **the real (traded) price = adjusted price − offset**. Offset is 0 for markets
without rolls.

### `fx.csv`
`pair, close_utc, rate`. Pairs: `AUDUSD`, `USDJPY`, `EURAUD`, `USDHKD` (each a series of closes
at their real close times). Convert any quote currency to AUD with these (C5 point-in-time).

### `costs.json`
Per market: `{"spread_points": 10.0, "slippage_spreads": 1.0, "commission_aud_rt": 4.5,
"fin_long": -0.06, "fin_short": 0.02, "fin_markup": 0.02}`. Price spread = `spread_points ×
point`. `commission_aud_rt` is AUD per lot, round turn. `fin_long` / `fin_short` are annual rates
(already including the markup) applied as the pre-registration says; `fin_markup` is the part of
them that is broker markup (used by the criterion 5 stress).

**M2 format (Addendum M; datasets with `"format": "M2"`).** The whole file is then:
```
{"format": "M2", "slippage_spreads": 1.0,
 "benchmarks": {"USD": "benchmarks/USD.csv", ...},
 "markets": {"A": {"spread_points": 3.2,
                   "commission": {...}, "financing": {...}, "dividends": {...}}, ...}}
```
- `commission`: `{"kind": "per_lot" | "pct_notional", "value": number,
  "per": "side" | "round_turn"}`. `per_lot` values are AUD per lot; `pct_notional` values are
  fractions (`6e-05` = 0.006 %).
- `financing`, one of:
  - `{"kind": "annual_pct", "basis": 360 | 365, "long": TABLE, "short": TABLE,
    "markup_long": number, "markup_short": number}` (rates as fractions per year);
  - `{"kind": "points", "long": TABLE, "short": TABLE, "markup_long": number,
    "markup_short": number}` (points per lot per night);
  - `{"kind": "benchmark", "benchmark": "USD" | "EUR" | "HKD" | "JPY", "basis": 360 | 365,
    "m_long": TABLE, "m_short": TABLE, "short_credit": bool}` (markups as fractions).
- `dividends`, one of `{"kind": "none"}`;
  `{"kind": "ex_date", "events": [[day, amount], ...], "share_long": x, "share_short": x}`
  (amounts in price units of the quote currency per contract unit);
  `{"kind": "annual_yield", "yield_table": TABLE, "basis": 360 | 365, "share_long": x,
  "share_short": x}`.
- `TABLE` = `[[day, value], ...]`, strictly increasing days; the value in force on day d is
  the last row with day ≤ d (a dated step table).
- `benchmarks/<CCY>.csv`: `date, rate_pct` (per cent per year, one row per fixing; days
  without a fixing are missing). Which fixing applies on a day is the pre-registration's rule.

Everything else (spread, slippage, fills, FX) is as in the older format.

### `trades.csv` (the trade list)
`market, direction, signal_idx, exit_signal_idx`. `direction` is `long`/`short`. `signal_idx` is
the bar index (0-based, in `bars/<market>.csv`) of the entry signal close. `exit_signal_idx` is
the bar index of the close at which the exit triggered, or empty if the position is still open at
the market's last bar (closed there as the pre-registration says). The list is final: caps and
skips are already applied.

### `criteria_inputs.json`
```
{"sectors": {"A": "indices", ...},
 "trial_sharpes": [0.3, 0.4, 0.5],
 "random_r": [...],               # mean net R of each of the 1,000 random runs (all runs)
 "random_r_in_tol": [...],        # the same, only runs within tolerance (J2)
 "without_hk50": null or {"sharpe": .., "pf_stress": .., "sharpe_stress": .., "dsr": ..},
 "roll_variants_go": null or {"first_day": true, "last_day": true}}
```
The stressed (criterion 5) figures are **yours to compute** from the same trade list with the
costs stressed as the pre-registration says.

## Output: one directory per dataset
- `trades_out.csv`: one row per input trade, same order:
  `market, direction, signal_idx, entry_idx, exit_idx, entry_px, exit_px, lots, risk_aud,
  gross_aud, financing_aud, dividend_aud, commission_aud, net_aud, r, nights, exit_reason`
  (`dividend_aud` = 0 when the dataset has no dividends)
  (`exit_reason` = `TRAIL_STOP` or `END_OF_TEST`).
- `equity.csv`: `close_utc, equity_aud`: the account equity (cash + marks as K1 defines them)
  after all closes at each distinct bar close time of any market (K1: before any open fill at
  that instant), one row per distinct close time, in time order.
- `daily_equity.csv`: `day, equity_aud`: the daily series the criteria use, exactly as Addendum
  K2 defines it (one row per day of the series, from the first trading date on or after
  `test_start` to the last bar date).
- `stressed_trades_out.csv`: as `trades_out.csv`, with criterion 5 stressed costs.
- `criteria.json`: `{"metrics": {"n_trades", "sharpe", "max_dd", "mc_dd_p95",
  "sectors_positive", "markets_positive", "net_without_best_year", "pf_stress",
  "sharpe_stress", "dsr", "expectancy_r", "sub_period_returns": [4], "win_rate"},
  "criteria": {"1": bool, ..., "8": bool}, "all_8": bool, "tripwires": {"sharpe": bool,
  "win_rate": bool, "log_equity_r2": bool}, "e1": null or {"2": bool, "5": bool, "6": bool},
  "go": true | false | null}` (`go` null = no verdict, e.g. a tripwire).
- `random_rules.json`: see below.

## Random-number protocol (so the two versions can agree exactly)
- **Monte Carlo (criterion 3):** `rng = numpy.random.default_rng(1)`; `draws = rng.choice(r,
  size=(10000, n), replace=True)` where `r` is the array of net R per trade in trade-list order
  and `n = len(r)`; equity paths start at 1 and compound by `(1 + R × risk_per_trade)`.

## Random-run rules: what to output (`random_rules.json`)
Compute, from the pre-registration (criterion 7, I3, I4, J2), for the dataset's markets and the
strategy's executed entries per market (`target` = count of trades per market in `trades.csv`):
- `eligible`: `{market: [bar indices on which a random entry may be taken]}`.
- `chance`: for each market, the entry chance on each of its first 20 eligible days, given
  entries still needed = target and flat share = 0.5 (I4 formula).
- `within`: for each count vector in `count_cases.json` (if present: a list of
  `{market: count}`), whether that run is within tolerance (J2: 4 per market, 5% total).
- `median_ok`: for each list of totals in `median_cases.json` (if present), whether the median
  run total passes J2 against the strategy's total.
- `criterion7`: for each case in `c7_cases.json` (if present: `{"expectancy_r", "random_r",
  "random_r_in_tol"}`), the criterion 7 verdict.
