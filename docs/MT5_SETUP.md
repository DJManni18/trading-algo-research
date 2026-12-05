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

## 5. Caveats we will measure, not assume

- **Demo spreads can differ from live.** Compare against Dukascopy tick bid/ask and treat demo
  measurements as indicative.
- **Tick history depth in MT5 is broker-limited** (often months). Long-run spread profiles will
  lean on Dukascopy ticks, calibrated to the broker where the two overlap.
- **Server time offset** (usually GMT+2/+3) is detected empirically from the data in Phase 2,
  not taken from documentation.
- **Commission on gold and oil** may differ from FX. It will be checked per symbol.
