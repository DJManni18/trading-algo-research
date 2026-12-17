# MT5 setup (read-only research use)

Goal: let Python read history, ticks and symbol specs from both demo accounts. Nothing here
enables trading.

## 1. Fusion Markets (primary)

1. Open a **demo** account: MT5, **Zero** account type, **AUD** base currency, **hedging** mode.
   Note the login number, the server name, and both passwords.
2. Install the MT5 terminal from **Fusion's own download page**, not the generic MetaQuotes
   installer, so the correct server list is preinstalled. Keep the default install folder and note
   its path (e.g. `C:\Program Files\Fusion Markets MetaTrader 5\terminal64.exe`).
3. Log in with the **investor (read-only) password**. A read-only login can download prices and
   specs but physically cannot place orders. That is a hard safety guarantee for Phases 2–5.
4. Tools → Options → Charts → **Max bars in chart: Unlimited**. This limits how much history the
   API can return.
5. Tools → Options → Expert Advisors: leave **"Allow algorithmic trading" OFF**. Python doesn't
   need it to read data.
6. Market Watch → right-click → Symbols: make sure these are shown: EURUSD, GBPUSD, USDJPY,
   XAUUSD, the WTI symbol (brokers name it differently, e.g. `XTIUSD`/`USOIL`, and we'll list the
   real names from the API), and **AUDUSD** (needed for AUD conversion).
7. For each symbol, open an M1 chart and press Home a few times, or use View → Symbols → Bars and
   request the full range. MT5 downloads history lazily, so this primes it.

## 2. Pepperstone (comparison)

Do the same with a Pepperstone **Razor** MT5 demo (AUD, hedging), installed from Pepperstone's
own download page. It gets a **separate install folder**. Both terminals can be open at once;
Python attaches to one per process via the terminal path.

## 3. Python on Windows

- Install 64-bit CPython 3.12 from python.org (the MetaTrader5 package is Windows-only and needs
  64-bit Python).
- In Phase 2 we'll create the env and `pip install MetaTrader5` as an optional extra. There's
  nothing to install yet.

## 4. Credentials (`.env`, never committed)

Create `C:\Projects\trading-algo\.env` yourself (it's gitignored):

```
FUSION_MT5_LOGIN=...
FUSION_MT5_PASSWORD=...        # investor (read-only) password
FUSION_MT5_SERVER=...
FUSION_MT5_PATH=C:\...\terminal64.exe
PEPPER_MT5_LOGIN=...
PEPPER_MT5_PASSWORD=...        # investor password
PEPPER_MT5_SERVER=...
PEPPER_MT5_PATH=C:\...\terminal64.exe
```

Code will read these and never log them.

## 5. Data sources and caveats (measured 2026-12-17)

**Decision:** long price history comes from **HistData M1** (2010 on). Broker costs and recent
prices come from the **Fusion MT5 demo** (bars, ticks, symbol specs, live spread log). Dukascopy
is not used. Pepperstone is added later for the cost comparison only.

What the Fusion demo actually serves (read-only investor login):

| Data | Depth | Used for |
|---|---|---|
| M1 bars | ~3 months (from 2026-09-10); "Max bars: Unlimited" is set, so this is the server's limit | timing/price alignment with HistData |
| H1 bars | real hourly bars from ~2020-07. Before that the "H1" series holds **one bar per day** | DST check over 6 years, possible patch for the Feb–Jul 2023 HistData outage |
| Ticks (bid/ask) | ~8.5 months (from 2026-03-30) | the spread model (`tradealgo mt5-spreads`, `spread-model`) |
| Symbol specs | current | sizing, lot step, swaps (`data/specs/fusion.json`) |
| Live quotes | from now on | `tradealgo log-spreads` (spread behaviour incl. news, demo vs model) |

Caveats:

- **Fusion demo FX ticks quote bid = ask** (zero spread) almost all the time; only the rollover
  shows a spread. Gold and oil spreads look realistic. So the demo is not a usable FX spread
  source (`docs/DATA_FINDINGS.md` §5, update 2026-12-17).
- **The per-bar `spread` column is not a cost estimate.** On Fusion Zero it behaves like the
  bar's *minimum* spread (EURUSD M1 median 0 points, H1 column 0 before 2022–2024). The spread
  model uses tick bid/ask instead.
- **Spreads before 2026-03 are modelled, not observed.** The hour-of-week profile from recent
  ticks is applied to all history. Older spreads were probably wider. The +50%/+100% cost
  stress in Phase 5 covers part of this.
- **Demo spreads can differ from live.** Treat them as indicative. The live spread log and,
  later, the demo-forward phase check them.
- **Server time is NY+7** (GMT+2/+3 switching with **US** DST). This was verified against
  HistData and against ECB/BoJ/FOMC/US release times, including the US/EU DST mismatch weeks
  (`docs/ALIGNMENT_FUSION.md`).
- **Symbol names carry a `.r` suffix** on the Zero demo (`EURUSD.r`, `XTIUSD.r`, ...); see
  `config/brokers/fusion.yaml`.
- **Commission on gold and oil** may differ from FX. Check it on the first demo fills (Phase 6).
  Until then, A$4.50 round turn per lot is assumed for all symbols.
