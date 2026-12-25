# Study 2 pre-registration: daily diversified trend strategy — FROZEN

**Status: FROZEN, 2026-12-19.** Approved by the user. Committed and pushed to GitHub before any
Study 2 data was loaded, any Study 2 code written or any Study 2 backtest run.

This file is Study 2's pre-registration: hypothesis, universe, success criteria, deflated-Sharpe
rule, holdout rule and variant budget.
- **Rule:** nothing here changes after a Study 2 result exists.
- **Before the first Study 2 backtest result is logged,** an amendment is allowed only with the
  user's approval, recorded in the changelog at the bottom with a reason, and committed.
- **After that, the file is read-only.**

The Fusion MT5 data checks in §3 (history depth) were read-only price-history counts. They involve
no strategy and no performance figure.

Inputs: `docs/GO_NO_GO.md` (lessons §5, what must not be adopted §6, reviewer feedback §7,
future study §8) and `docs/PROPOSAL_H1H2_PORTFOLIO.md` (deflated-Sharpe arithmetic, not pursued).

**Evidence gathered for this draft (all read-only):**
- The Fusion MT5 demo symbol list and specs (270 symbols), read with the investor login on
  2026-12-19.
- One last D1 close per candidate symbol, used only to size the minimum lots.
- HistData's instrument list and FAQ.
- Databento's CME dataset documentation.
- Not obtained: Fusion's public pricing pages returned 404 or connection resets, so commission,
  spreads and the roll method for indices and commodities are **unverified**. The Stooq and
  Nasdaq CHRIS pages also failed to load.

**Forking-path note (recorded up front):** this design was chosen *after* seeing H1's results:
- "Daily bars" comes from the H4-beats-H1 heatmap.
- "Diversified" comes from H1's concentration in two macro episodes.

That is legitimate, because it is what the published evidence also says. But it means Study 2
is not fully independent of H1. That is why a strict deflated Sharpe counting H1's trials is
reported alongside the primary one (§4a).

### Decisions taken (user, 2026-12-19, before any Study 2 data exists)

First review:

| # | Decision |
|---|---|
| D1 | **Deflated Sharpe:** the primary test counts **Study 2's own trials only**. The strict version (every trial ever run in this repo, N ≈ 84) is reported next to it, clearly labelled. This revises the earlier "count everything" rule for Study 2 only. The reasoning is in §4a. |
| D2 | Study 2 gets **its own success criteria** for a daily diversified trend strategy. The thresholds are in §4b, frozen on approval (D11). |
| D3 | **Data:** check Fusion's own MT5 D1 history depth before considering Databento. Results are in §3. |
| D4 | **Costs:** list the Fusion costs still unverified for indices and commodities, and what to check (§2a). |
| D5 | **Account size:** the A$45–50k estimate stays as a constraint on **going live**. Research proceeds in research mode regardless. |
| D6 | **Strategy approved:** single strategy B (Clenow core model, published parameters fixed), variant budget 4, no bundle in the main test. **News filter dropped** for Study 2, so the news-related holdout blockers are **not applicable** to Study 2. |

Approval and freeze (second review):

| # | Decision |
|---|---|
| D7 | **Universe: core 10 only.** No Databento and no grains. The disclosure line is in §3. A correlation and independence check is added to the data phase. Sector caps treat AUDJPY as part of the equity-risk cluster (§3). |
| D8 | **Cost stress:** ×1.5 on trading costs *and* the financing markup is the pass criterion. ×2.0 is reported for information only. |
| D9 | **Live risk note:** the drawdown thresholds judge the *edge* at 0.5% research risk. Live risk per trade could be set lower (for example 0.25%) if Study 2 passes. That decision is deferred until after the verdict and affects no criterion. |
| D10 | **Holdout blockers:** JPN225 (HistData) keeps the HistData November-2026 tail blocker. The news-related blockers stay not applicable (§4b). |
| D11 | **Confirmed as revised:** primary/strict deflated Sharpe with the 0.15 variance floor; the 8 criteria and thresholds; the lowered tripwires; the resampled holdout pass rule; the core 10 markets on Fusion D1 (JPN225 from HistData); the 2013–2024 test period; the Clenow breakout with fixed parameters; a variant budget of 4. |
| D12 | **Organisation (§1) approved.** Tag `study1-final` on the last H1 commit (`782b04e`). |

---

## 1. Organisation in the same repo

Principle: **H1 is a closed record.** Its docs, config and results stay exactly where they are
and never change. Study 2 adds new files next to them and touches shared code only in ways that
keep H1's tests green.

```
docs/                          # H1 docs stay here, untouched (links and history intact)
studies/
  README.md                    # index: Study 1 (H1, closed, NO-GO), Study 2 (open)
  s2_daily/
    PREREGISTRATION.md         # THIS FILE (frozen): hypothesis, criteria, DSR rule, holdout, budget
    VARIANTS.md                # running variant tally against the budget of 4
    DATA.md                    # sources, licences, validation results
    COSTS.md                   # spreads, commission, financing per asset class
    GATES.md                   # gate summaries (one file, one section per phase)
    GO_NO_GO.md                # verdict, written once
config/
  base.yaml, instruments.yaml, strategies/ ...   # H1 config, unchanged
  studies/s2/                  # Study 2 config: base.yaml (own blind flag), instruments.yaml,
                               # brokers overlay, strategies/<name>.yaml, validation.yaml, risk.yaml
python/tradealgo/              # one shared package; Study 2 adds modules, never forks the engine
experiments/experiments.sqlite # ONE shared log; a new `study` column; N for the DSR counts every row
```

**How H1 is frozen and the infrastructure shared:**

- **Git tag `study1-final`** on the last H1 commit (`782b04e`), pushed to GitHub. It is a public, immutable
  marker of the H1 record. The H1 verdict can always be reproduced from that tag.
- **Config selection:**
  - The `load_*` functions in `config.py` already take a `config_dir` argument.
  - A CLI flag `--study s2` points them at `config/studies/s2/`.
  - The default stays H1's config, so nothing about H1 changes.
- **Separate blindness:** `config/studies/s2/base.yaml` has its own
  `research.blind_until_phase5: true`. As before, only the user flips it.
- **Shared code changes:** H1's existing tests are the regression suite.
  - New behaviour (sector caps, financing by asset class, per-market execution hours) is added
    behind config keys.
  - H1's config doesn't set those keys, so its behaviour is unchanged.
- **One experiment log:** the deflated Sharpe's N is "every row ever". A second log would make
  undercounting easy.
- **CLAUDE.md** gets a short "Studies" section pointing at `studies/README.md`, staying under
  100 lines. H1's phase table moves into the Study 1 entry of that README.
- **Public pre-registration:** this file was committed and pushed *before* any Study 2 data
  phase work. Later frozen docs follow the same rule. The commit timestamps on GitHub are the
  evidence.
- **Phase status:** this file covers Study 2's Phase 0 (criteria) and Phase 1 (plan). The data
  phase (S2-P2) starts only on the user's go.

**Phase numbering:** Study 2 runs its own Phases 0–5 (S2-P0 … S2-P5) with the same gate rules.
The prefix avoids another clash like "Phase 5b".

---

## 2. Reuse inventory

### Works as-is

| Component | Why it carries over |
|---|---|
| Event engine (`backtest/event.py`, `broker/sim.py`, `runner.py`) | Bar-agnostic. Already handles next-open fills, stop before target, gap fills and multi-timeframe schedules (D1 signal → H1 execution bar). |
| Sizing (`risk/sizing.py`), research and realistic modes, min-lot skip reporting | Identical concept. Realistic mode matters *more* here (§3). |
| Validation (`validation/*`): stitched OOS account, Monte Carlo, DSR, random entries, cost stress, regimes, benchmarks, HTML report | Works for discrete trades with stops. This is the main reason §4 recommends a stop-based trend rule. |
| Experiment log, blindness guard, holdout guard in `loader.py`, grid guard | Governance is study-independent. |
| DecisionRecord (`core/decisions.py`) | Shared reason codes. New codes are added for sector caps and closed markets. |
| AUD conversion (`fx/convert.py`, `data/rates.py`) | Works for any quote currency once conversion symbols are configured (EUR, GBP, JPY and HKD; HKD is pegged). |
| Resampling and UTC/DST handling (`resample.py`, `align.py`, `gap_fill.py`, `validate.py`) | M1 → D1 on the 17:00 NY grid already exists. Index and commodity sessions need checks (below). |
| Agents: gate-reviewer, test-runner, data-validator, summariser | Generic enough. data-validator is given new expectations (sessions, rolls) in its prompt, not a new agent. |

### Needs adapting

| Area | What changes |
|---|---|
| **Data pipeline** | New sources (§3): Fusion MT5 D1 history as the main source (already readable with `mt5_source.py`) and HistData for JPN225. New checks: **correlation and independence** (§3),  whether Fusion's pre-2020 history is genuine, roll gaps (a jump at a roll date must not become a fake return), session and holiday gaps per exchange, and a comparison against Fusion D1 for the overlap. |
| **Contract specs** | `instruments.yaml` gains `kind: index / energy / metal / fx`, sector, risk cluster, quote currency (USD, EUR, HKD, JPY), min lot, and execution hours. Specs come from the stored MT5 specs file, as for H1. |
| **Financing / swap, now a first-order cost** | Holds last weeks to months, so financing can exceed spread and commission. The demo's swap fields show: US indices are interest-based at **−6.44%/yr long, +2.02%/yr short**, i.e. benchmark rate ± about 2.2% markup; AUS200 long is −10.29%; gold long is about −5.7%/yr of notional; WTI long is *positive* (+25.78 points), so the commodity swap passes through the futures basis. Model: index financing = historical benchmark rate (public central-bank or FRED series) ± a markup taken from today's swaps. Commodities: Fusion's own rolled CFD series plus its swap points. The swap history isn't available, so it is modelled from today's points scaled by the rate and basis history, with a stress margin. Index dividend adjustments must be added to price-only index series. **The cost stress should include the financing markup** (H1's stress excluded swap). |
| **Risk limits** | H1's "max 3 positions, 1% net per currency" doesn't fit 10 markets. Replaced by the **risk-cluster caps** in §3 (fixed), one position per market, and the FX currency-exposure cap for FX only. H1's 2% daily loss limit would close trend positions on any volatile day, so it becomes a **guardian-only safety limit**, not a strategy rule. |
| **Sessions, holidays, execution time** | Signals on the D1 close (17:00 NY) must **not** fill at the next open: the 17:00 NY rollover has the widest spreads of the day. Proposal: execute at a fixed liquid H1 bar per market, inside that market's session. HK50 and JPN225 trade in Asia. Exchange holidays come from the data's missing bars, checked against a calendar. |
| **Cost model** | Index and commodity spreads come from demo ticks via the existing spread logger. The demo quotes FX with bid = ask, but gold quotes looked realistic. That must be checked per symbol. The open items are listed in §2a. |
| **News filter** | **Dropped for Study 2 (D6).** A blackout shifts an entry by hours on a trade held for weeks, so it can't matter much. No news filter and no news-widened spreads in Study 2. Execution hours are fixed per market and are not chosen around releases. **The three H1 holdout blockers (all news-calendar items, `docs/PHASE4_GATE.md`) are not applicable to Study 2.** They stay open for H1's record only. Study 2's holdout needs only its own data and cost checks. |

### 2a. Fusion costs still unverified for indices and commodities (D4)

Fusion's public pricing pages could not be fetched (404s and connection resets). Everything below
is unverified until it is confirmed on the website or by Fusion support. Ask for the **Zero
account**, **AUD**, and **live versus demo**.

| # | Item | What we know | What to check / ask |
|---|---|---|---|
| 1 | **Commission** on indices, energy, grains and softs | Nothing. FX is A$4.50 round turn per lot. Gold commission is already an open reminder. | "Does the Zero account charge commission on index, energy, soft-commodity and metal CFDs, or are they spread-only? If charged, how much per lot or per side?" |
| 2 | **Typical spreads** per symbol, by session | Demo only. Demo FX quotes bid = ask, so demo spreads can't be trusted without a check. | Published average or minimum spreads for US500, EUSTX50, HK50, JPN225, XAUUSD, XAGUSD, XTIUSD, XNGUSD, USDJPY, AUDJPY. Ask whether demo spreads equal live spreads for indices and commodities. |
| 3 | **Index financing formula** | Demo swap fields: US indices −6.44%/yr long, +2.02%/yr short (interest mode), AUS200 −10.29% long / −0.21% short, GER40 −4.67 / +0.42, JPN225 −3.39 / −0.81. Implies benchmark ± ~2.2%. | Which benchmark rate per index (SOFR, €STR, SONIA, RBA cash, TONA, HIBOR)? The exact markup? Why AUS200's long rate is so high. Whether demo swap rates equal live ones. |
| 4 | **Triple-swap day** for indices and commodities | FX and metals: per the specs (`swap_rollover3days`). | Which weekday carries three days of financing for indices and for commodities? |
| 5 | **Commodity financing / roll method** | XTIUSD swap is **positive** for longs (+25.78 points), so it seems to pass the futures basis through. The H1 work found Fusion's WTI rolls smoothly, with no gaps at expiry (`DATA_FINDINGS.md` §4). | Are energy, grain and soft CFDs cash (rolling) or tied to a dated future? How is the roll applied: a price adjustment, a cash adjustment on open positions, or the swap? On which dates? How often are the commodity swap points updated? Is a history of swap rates available? |
| 6 | **Dividend adjustments** on index CFDs | Nothing. | Are dividends credited to longs and debited from shorts on the ex-date? Are they the gross amount? |
| 7 | **Pre-2020 MT5 history** (only if we use it, §3) | It exists (see §3 results). | Is the D1 history before 2020 Fusion's own prices or a backfilled third-party series? How was it rolled for commodities? Is it the same roll method as the live CFD? |
| 8 | **Trading hours, breaks and holidays** per symbol | Not yet read from the terminal. | The session times page for indices, energies, grains and softs. Needed for the per-market execution hour. |
| 9 | **Gap and stop fills** | The engine assumes a stop fills at the gap price, the worst case. | Confirm there is no guaranteed-stop product in use, and that weekend gaps fill at the market. |
| 10 | **Margin / leverage** | ASIC retail caps (indices 20:1, gold 20:1, other commodities 10:1, FX majors 30:1). | Confirm the caps per symbol for a retail AUD account. Margin matters for realistic mode only. |

### Still unbuilt (and stays unbuilt until a documented GO)

Execution engine, Telegram notifications, TradingView Pine visuals, the guardian EA, the trade
journal and VPS deployment. Nothing in Study 2's Phases 0–5 needs them.

---

## 3. Market universe

### What Fusion offers (MT5 demo, `.r` suffix, read 2026-12-19)

| Group | Count | Symbols relevant here |
|---|---|---|
| Indices | 16 | US500, NAS100, US30, US2000, GER40, UK100, FRA40, EUSTX50, NETH25, E35, JPN225, AUS200, HK50, CHINAH, CA60, USDX |
| Metals | 12 | XAUUSD, XAGUSD, XPTUSD, XPDUSD, XCUUSD (+ XAL, XNI, XPB, XZN, gold crosses) |
| Energy | 3 | XTIUSD, XBRUSD, XNGUSD |
| Softs / grains | 11 | CORN, WHEAT, SOYBEAN, SUGAR, SUGARRAW, COTTON, USCOCOA, UKCOCOA, COFARA, COFROB, OJ |
| FX | 29 majors and crosses + 57 exotics | |
| **Bonds** | **0** | **No bond or rates CFDs.** This is the biggest gap against the published TSMOM evidence, where bonds are one of the strongest sectors. |

### Fusion's own MT5 D1 history (D3: measured 2026-12-19, read-only)

How it was measured:
- `copy_rates_from_pos(D1)` on the Fusion Zero demo, asking for up to 12,000 bars.
- Only counts, dates, gaps and the three largest one-day moves were computed. No prices were
  saved.
- "Thin" means a year with fewer than 230 bars.

| Symbol | D1 bars | First bar | Largest gap | Thin years | Largest one-day moves (abs. log return) | Verdict |
|---|---|---|---|---|---|---|
| XTIUSD | 4,391 | **2010-07-07** | 4 d | – | 0.476 (2020-04-21), 0.319 (2020-03-09) | **Usable from 2010.** The Apr-2020 move fits a CFD already on the June contract (H1 found the same). |
| XNGUSD | 4,391 | 2009-11-11 | 151 d (2010-04) | 2010 | 0.256 (2026-02-02), 0.249 (2026-01-21) | **Usable from mid-2010** |
| XAUUSD | 4,265 | **2010-06-15** | 4 d | – | 0.096 (2013-04-15) | **Usable from 2010** |
| XAGUSD | 4,311 | **2010-06-15** | 4 d | – | 0.307 (2026-01-30) | **Usable from 2010.** The Jan-2026 crash also shows in gold that day. |
| US500 | 4,268 | **2011-08-05** | 4 d | – | 0.113 (2020-03-12) | **Usable from 2011** |
| NAS100 | 4,268 | 2011-05-25 | 4 d | – | 0.118 (2025-04-09) | Usable from 2011 (≈0.9 correlated with US500) |
| HK50 | 4,163 | **2011-09-26** | 6 d | – | 0.148 (2025-04-07) | **Usable from 2011** |
| EUSTX50 | 3,653 | **2012-08-06** | 6 d | – | 0.138 (2020-03-12) | **Usable from 2012-08** |
| USDJPY | 4,276 | 2010-07-02 | 4 d | – | 0.039 | Usable from 2010 |
| AUDJPY | 5,586 | 2006-03-31 | 4 d | – | 0.119 (2008-10-28) | Usable from 2006 |
| GER40 | 3,736 | 2011-09-29 | **369 d (all of 2022 missing)** | **2025: 13 bars** | 0.197 (2025-12-09, artefact next to the gap) | **Not usable.** 2022 and most of the holdout are missing. |
| UK100 | 3,732 | 2011-09-28 | **368 d (2022 missing)** | **2025: 15 bars** | 0.165 (2025-12-09, artefact) | **Not usable**, same defect |
| JPN225 | 3,040 | 1998-09-06 | 35 d | **1999–2018: ~52 bars a year (weekly)** | – | **Daily only from 2019** |
| AUS200 | 3,270 | 2014-11-21 | 5 d | – | – | From 2014-11 only |
| XPTUSD | 2,939 | 2015-03-30 | 124 d (2016) | 2016 | – | From 2015, with a gap |
| XBRUSD | 3,195 | 2014-08-05 | 4 d | – | – | From 2014-08 only |
| CORN, WHEAT, SOYBEAN, SUGARRAW, COTTON | 2,410–2,596 | **2017-04/05** | 4–5 d | – | small | **Too short:** about 7.5 years before the holdout, and none before 2017 |

**What the depth check shows:**
- **The hint was right for energy, metals and the main indices.** XTIUSD, XNGUSD, XAUUSD,
  XAGUSD, US500, HK50, EUSTX50 and both JPY pairs have clean D1 history from 2010–2012, with no
  gaps longer than a holiday weekend.
- **Using that history directly** is free. It is also priced and rolled the way Fusion prices the
  CFDs, so no futures back-adjustment is needed and there is no splice.
- **Grains and softs only start in 2017.** That is too short for the 2013–2024 stability test.
  Databento would be the only way to include them.
- **GER40 and UK100 have a hole:** all of 2022 and almost all of 2025 are missing. Fusion support
  may be able to explain it. As they stand, they can't be used.
- **JPN225 is weekly before 2019.**

**Still to verify in S2-P2, before any backtest:**
- **Is the pre-2020 history real?** Check whether it is Fusion's own prices or a backfill
  (§2a item 7). H1 found that XTIUSD's *H1* history before 2020-07 is one bar per day. That fits
  a daily-only backfill, which is fine for a daily strategy, but it must be confirmed.
- **Roll behaviour for XTIUSD and XNGUSD before 2020:** test for clustering of jumps on roll
  days, as was done for H1 after 2020.
- **Cross-checks** against an independent source for each market: HistData, plus public daily
  index levels.

### Data per market (one source per market, never spliced)

| Market | Source | Evaluation history | Notes |
|---|---|---|---|
| US500, EUSTX50, HK50 | **Fusion MT5 D1** | 2011–12 → | Cash-index CFDs. Price only, so dividend adjustments must be modelled (§2a item 6). |
| XAUUSD, XAGUSD | **Fusion MT5 D1** | 2010 → | Cross-check against HistData (2009 →). |
| XTIUSD, XNGUSD | **Fusion MT5 D1** | 2010 → | Fusion's own rolled series. Roll check pre-2020 in S2-P2. |
| USDJPY, AUDJPY | **Fusion MT5 D1** | 2010 → | Cross-check against HistData. |
| JPN225 | **HistData** JPX (2010-11 →), used alone | 2011 → | Fusion is weekly before 2019. One source end to end, cross-checked against Fusion D1 for 2019–2024. HistData states no licence: personal research only, no redistribution. |
| GER40, UK100, AUS200, XBRUSD, XPTUSD, grains, softs, copper, cocoa, coffee | – | – | **Excluded before any backtest:** data defects or short history (above), or contract size (below). Grains would need Databento, which was declined (D7). |
| Benchmark rates (financing) | Central banks / FRED (public) | decades | For the financing model. |

**Evaluation period:**
- The stitched account runs **2013-01-01 – 2024-12-31**: 12 years and four 3-year
  sub-periods.
- A market joins once its warm-up (about 150 D1 bars for EMA(100) and ATR(100)) is complete.
  That is about March 2013 for EUSTX50 and earlier for the rest.

### Minimum account size (the binding constraint)

These are approximations: assumed typical volatilities, today's last close, and a stop of 3×
daily ATR as in §4. Exact figures come from the data in S2-P2. Required account = min-lot risk ÷
risk per trade.

| Market | Min lot | Min-lot notional (A$) | A$ needed at 0.5% risk | at 0.25% |
|---|---|---|---|---|
| US500 / UK100 / EUSTX50 / JPN225 / AUS200 / HK50 | 0.01 | 40–210 | 0.5k–1.5k | 1–3k |
| GER40 / NAS100 | 0.01 | ~420 | 3.7k–4.4k | 7.5k–8.8k |
| FX (EURUSD, USDJPY, AUDJPY, EURGBP, USDCAD) | 0.01 | 1.0k–1.7k | 4.7k–7.3k | 9k–15k |
| WHEAT / XNGUSD | 1.0 / 0.01 | 0.5k–0.8k | 12k–14k | 24k–28k |
| CORN / COTTON / SOYBEAN / SUGARRAW | 1.0 | 1.3k–1.9k | 16k–19k | 31k–38k |
| XTIUSD / XBRUSD / XPTUSD | 0.01 | 1.2k–2.1k | 20k–24k | 40k–48k |
| **XAUUSD / XAGUSD** | 0.01 | 3.4k–5.7k | **43k–44k** | 86k–89k |
| XCUUSD / USCOCOA / COFARA | 0.01 / 1.0 / 1.0 | 4.5k–18.6k | **74k–193k** | too large |

**What this means:**
- **A$5,000 can't hold a diversified daily set.** At A$5k, realistic mode could trade only the
  equity indices. That makes it an equity-beta strategy, not a diversified one.
- Daily stops are about 4–5× wider than H1's, so gold needs about A$43k here, against A$7.6k in
  H1.
- **Tiers:**
  - About A$25k holds indices, FX, NG, WTI and grains.
  - About **A$45–50k** adds gold and silver.
  - Copper, cocoa and coffee are excluded **on contract size**. That rule is fixed now, from
    specs, not results.
- **Decision D5:** about A$45–50k is a practical constraint on **going live**, not on research.
  It assumes 0.5% risk. At a live risk of 0.25% (D9) the gold and silver requirement roughly
  doubles, to about A$90k, unless the metals are left out live.
  Research proceeds in research mode (fractional sizing judges the criteria, as in H1).
  Realistic mode is reported at **A$5k and A$50k**, so the account question is answered plainly.

### Universe (FIXED before any backtest)

**Core: 10 markets in 4 sectors.**

| Sector | Markets | Source |
|---|---|---|
| Equity indices (4) | US500, EUSTX50, HK50, JPN225 | Fusion D1; JPN225 from HistData |
| Metals (2) | XAUUSD, XAGUSD | Fusion D1 |
| Energy (2) | XTIUSD, XNGUSD | Fusion D1 |
| FX (2) | USDJPY, AUDJPY | Fusion D1 |

**Why these markets:**
- **Indices:** one per region (US, Europe, China/HK, Japan). NAS100 is about 0.9 correlated
  with US500, so it adds almost nothing. GER40 and UK100 are replaced by EUSTX50 because of
  their data hole.
- **FX:** two pairs only. H1 showed that five USD pairs act like one bet. USDJPY and AUDJPY are
  the cleanest risk-on/risk-off and carry trends.
- **Missing sectors:** bonds aren't offered, and grains were declined (no Databento).
  Diversification is therefore narrower than in the published studies (§5).

**Disclosure.** The universe was chosen by objective rules: clean daily history from 2010–2012,
minimum lot size and one market per region. But H1's results had already shown strong trends in
gold (COVID 2020) and USDJPY (2022 hikes), and both markets are in the universe. They qualify on
the rules alone. That earlier knowledge is recorded here, so readers can weigh it.

**Correlation and independence check (data phase, S2-P2, before any backtest):**
- Daily return correlations between markets and between sectors, over the full 2013–2024 period
  and per 3-year sub-period. Rolling 1-year correlations are reported for the equity cluster.
- The **effective number of independent bets**: (Σλ)² / Σλ² from the eigenvalues λ of the
  market correlation matrix, plus the entropy-based version. This tells us how many genuinely
  different bets the 10 markets represent.
- These are price statistics only, with no strategy involved, so they don't break blindness.
- The check may move a market between risk clusters before any backtest, with the reason
  recorded. It cannot change the cap sizes, the universe or the strategy.

**Risk-cluster caps (fixed now; strategy rules, applied in research and realistic mode):**

| Cluster | Markets | Max open initial risk |
|---|---|---|
| Equity risk | US500, EUSTX50, HK50, JPN225, **AUDJPY** | **1.5%** (3 positions at 0.5%) |
| Metals | XAUUSD, XAGUSD | 1.0% |
| Energy | XTIUSD, XNGUSD | 1.0% |
| Rates / safe-haven FX | USDJPY | 0.5% |

- **Why AUDJPY counts as equity risk:** it behaves like a risk-on equity proxy. It rises with
  stocks and falls in sell-offs, so a long AUDJPY on top of long index positions stacks the same
  bet.
- **The cluster caps imply a total open-risk ceiling of 4.0%.**
- A signal that would breach a cap is skipped with reason code `CLUSTER_CAP` (it gets a
  DecisionRecord). Skip counts are reported.
- Same-bar ties follow a fixed instrument order: US500, EUSTX50, HK50, JPN225, AUDJPY, XAUUSD,
  XAGUSD, XTIUSD, XNGUSD, USDJPY.
- Clenow's published model has no such caps. This is a disclosed deviation from the publication,
  made for safety, not tuned.
- **Sectors for the breadth criterion** stay the four asset classes (indices, metals, energy,
  FX). The clusters are only for risk caps.

**Rule:** a market that fails data validation in S2-P2 is dropped *before any backtest*, with
the reason recorded. No market is dropped after results.

---

## 4. Candidate hypotheses

All parameters below are the published ones, not tuned. The test period 2012–2024 is largely
**after publication** for each source, so it is a genuine post-publication test. McLean & Pontiff
(2016) find published anomalies lose roughly a third to a half of their return after
publication. That is the realistic expectation.

### A. Time-series momentum (TSMOM)

- **Sources:** Moskowitz, Ooi & Pedersen (2012, *JFE*), data 1985–2009; Hurst, Ooi & Pedersen
  (2017), "A Century of Evidence on Trend-Following Investing".
- **Rule:**
  - Signal = sign of the trailing excess return, as an equal-weight ensemble of 1-, 3- and
    12-month lookbacks (HOP 2017).
  - Position sized to a constant ex-ante volatility (exponentially weighted, about 60-day
    centre of mass).
  - Rebalanced monthly. **No stops.**
- **Frequency:** each market is always in a position (long or short). Sign changes run 2–6 a
  year per lookback, and size adjusts monthly.
- **Why it should work:**
  - Investors under-react to news and then herd later.
  - Hedgers pay for risk transfer (hedging pressure).
  - Capital is slow to move.
  - It pays most in prolonged crises ("crisis alpha").
  - The evidence is the strongest of the three: it spans asset classes and a century.
- **Fit with our infrastructure: poor.**
  - It holds continuous positions, so there is no "R per trade" and no initial stop.
  - Profit factor, R-expectancy, the trade-permutation Monte Carlo and the random-entry benchmark
    all assume discrete trades.
  - The criteria and parts of the engine would need redefining.

### B. Long-term breakout with trend filter and ATR trailing stop

- **Sources:** Donchian channel breakouts, as in the Turtle System 2 (55-day entry, 20-day exit,
  2N stop; Faith, 2007). Clenow (2013), *Following the Trend*, core model on a diversified futures
  universe. Hurst, Ooi & Pedersen (2017) and Baltas & Kosowski show breakout rules and TSMOM are
  highly correlated (about 0.8+): **same premium, different implementation.**
- **Fixed rule (Clenow core model, as published):**
  - Trend filter: EMA(50) above EMA(100) means long only; below means short only.
  - Entry: the close is the highest (lowest) close of the last 50 days.
  - Exit: a trailing stop 3 × ATR(100) from the best close since entry. There is no profit
    target.
  - Sizing: risk 0.5% of equity per trade at the initial 3×ATR stop (our standard; Clenow's
    0.2% ATR-risk factor gives about 0.6%).
  - Execution: at the market's fixed liquid H1 bar after the signal.
- **Frequency:** about 3–5 trades per market per year, holding 1–4 months, with a win rate of
  about 35–40% and a few large winners. That gives about 10 × 12 × 4 ≈ **480 OOS trades**, about
  45 per market. The ≥ 30 per-market floor is plausible but not certain.
- **Why it should work:** the same mechanism as A. The trailing stop and the trend filter express
  "cut losers, let winners run".
- **Fit: good.** It uses discrete trades with stops, so the engine, R, PF, the Monte Carlo, the
  random-entry benchmark and the criteria carry over almost unchanged.
- **Honest caveat: it is the same *family* as H1** (breakout plus trend filter). It isn't a rerun:
  it uses a different timeframe, markets, exits and parameters, and none of H1's heatmap was used
  to pick them. But H1's lesson 5 (no trending-vs-ranging difference) is a warning about the
  mechanism. This is one more reason the DSR counts H1's trials.

### C. Daily mean reversion on equity indices (optional second leg)

- **Source:** Connors & Alvarez (2009), *Short Term Trading Strategies That Work*: the RSI(2)
  pullback.
- **Rule:** long only, when the close is above its 200-day SMA and RSI(2) is below 10. Exit
  when the close is above its 5-day SMA. No stop in the original; we would add a time stop of
  10 days. Indices only.
- **Frequency:** about 8–15 trades per index per year, holding 2–6 days, with a win rate of about
  65–75%.
- **Why it should work:** short-term liquidity provision in equity indices, documented across
  many markets. But it is **equity-only and long-only**, it adds equity beta, and its edge
  reportedly weakened after publication.
- **Fit:** it uses discrete trades, so it fits the engine. As a bundle it needs a fixed combination
  rule (the H1+H2 proposal's sleeve design is reusable).
- **Its expected win rate trips the 65% tripwire by design.** That would need a pre-agreed
  exception, which is itself a warning sign.

### Comparison

| | A. TSMOM | B. Breakout + trailing stop | C. RSI(2) mean reversion |
|---|---|---|---|
| Strength of evidence | Strongest (century, cross-asset) | Strong (same premium as A) | Moderate, equity-only, decayed |
| Post-publication test period | 2010–2024 (data ended 2009) | 2013–2024 (Clenow's data ended about 2012) | 2010–2024 |
| Parameters to fix | 3 lookbacks, vol window, rebalance | 4 (50, 100, 50, 3×ATR100) | 4 (200, RSI 2, 10, 5) |
| Cost sensitivity | Low turnover, but always in a position, so **financing heavy** | Low turnover, in the market about 60–70% of the time | High turnover, short holds, little financing |
| Fit with engine and criteria | Poor (no R, no stops) | **Good** | Good |
| Diversification across the core universe | Full | Full | 4 indices only |
| Main risk | Engine and criteria rework; lost decade 2011–2019 | Same lost decade; H1-family mechanism doubt | Equity beta; tripwire; decay |

### Recommendation

- **Design:** a **single strategy B**, with the published parameters fixed, on the core
  universe (§3). There is **no grid and no bundle in the main test.**
- **Why not the bundle:**
  - The H1+H2 arithmetic still applies. A combination only helps the DSR if the second leg is
    strong *and* uncorrelated.
  - C covers only the 4 indices and adds equity beta.
  - It also adds a combination rule, a tripwire exception and more variants.
  - The reviewer's bundling idea is sound in principle, but our setup can't fund it cheaply.
  - If B gets a GO, C can be studied later as its own pre-registered add-on.
- **Why not A:** A is the purer test of the evidence, but it means rewriting the criteria and
  validation around continuous positions. That is new infrastructure, which brings new bug risk.
  B tests the same premium with the tools we have already verified.

**Approved (D6):** single strategy B, published parameters fixed, variant budget 4, no bundle
in the main test, no news filter.

**Walk-forward with fixed parameters.** If nothing is selected, there is nothing to walk forward:
in-sample windows only matter when a choice is made from them. So Study 2 runs **one continuous
stitched account** over the whole evaluation period with the fixed rule. Walk-forward efficiency
is replaced by a **sub-period stability test** (§4b, criterion 8). Every year is out-of-sample for
the rule in the sense that matters: the parameters were published from data ending about 2012
and are not fitted to ours.

**Variant budget: 4.**

| # | Variant | Why |
|---|---|---|
| 1 | B, published parameters, core universe (§3) | **The test.** The verdict is on this variant only. |
| 2 | Sensitivity neighbour: breakout 100 days, trailing 4 × ATR (slower) | Reported only, never selected. Shows whether B sits on a plateau. |
| 3 | Sensitivity neighbour: breakout 25 days, trailing 2 × ATR (faster) | Same |
| 4 | Reserve for one strategy-logic bug fix | H1+H2 had no slot for this |

Cost stress, realistic mode and benchmarks reuse logged configurations, so they are runs, not
variants, as before.

### 4a. Deflated Sharpe: which trials count (D1, revises the earlier rule)

**The earlier rule.** `docs/SUCCESS_CRITERIA.md` (H1, frozen) counts "every variant in the
experiment log (all hypotheses ...)". The first draft of this proposal carried that rule over
(N ≈ 84).

**The revision, for Study 2 only and made before any Study 2 data exists:**
- **Primary (pass/fail):** N = the distinct Study 2 variants in the log (expected 3–4: variants
  1–3, plus 4 if the reserve is used, plus any benchmark logged as a variant). The trial-Sharpe
  variance comes from those variants' continuous-run daily Sharpes.
- **Strict (reported, not pass/fail):** N = every distinct variant ever logged in this repo
  (80 from H1 + Study 2's ≈ 84), with the variance from all of them. It appears in the scorecard
  and in `GO_NO_GO.md` directly under the primary figure, labelled **"Strict DSR (all trials
  ever run, N = …)"**, whichever way it comes out.

**Why the primary count is Study 2's own trials:**
- The deflated Sharpe corrects for **selection**: the best of N tries looks better than it is,
  and the size of N measures how hard we searched.
- Study 2's rule was **not selected from H1's variants**. It wasn't tuned on H1's data either.
  Its parameters come from a publication, fixed before any Study 2 data exists. H1's 80 variants
  are a different hypothesis family on different markets and timeframes. They are not
  alternatives that Study 2 was picked from.
- Counting them would treat every past project as part of every future search. Followed
  consistently, that rule makes each new pre-registered test harder for reasons that have nothing
  to do with its own evidence.

**Why the strict figure is still reported:**
- The design was chosen after H1 failed (the forking-path note above). Daily bars and
  diversification were informed by H1's results, and B is in the same family as H1 (breakout plus
  trend filter).
- Published parameters carry the publisher's own search, which no N can count.
- The reader should see both numbers. If only the primary passes, the GO_NO_GO doc says so
  plainly.

**Variance floor (fixed):**
- With only 3–4 closely related variants, their Sharpe dispersion is estimated from very few
  points. It could come out near zero, which would make the hurdle artificially low.
- Proposal: use max(observed variance, 0.15²) in annualised Sharpe units.
- 0.15 is about half the standard error of a 12-year Sharpe (≈ 0.29). Dispersion smaller than
  that can't be told apart from noise.

**What the threshold implies (rough arithmetic, not a criterion):**
- With N = 4, a 0.15 dispersion and about 12 years of daily data, DSR ≥ 0.95 needs an annualised
  OOS Sharpe of roughly **0.6–0.7**.
- The strict version (N ≈ 84, H1's dispersion of about 0.2) needs roughly **0.9–1.0**.

### 4b. Study 2 success criteria (FROZEN 2026-12-19)

Measured in research mode (exactly 0.5% risk per trade at the initial stop, fractional sizing),
net of all costs including financing, on the stitched account over the evaluation period (§3).
**A GO needs every criterion.**

| # | Criterion | Threshold | Justification |
|---|---|---|---|
| 1 | Trade count | ≥ 300 in total **and** ≥ 20 per market | Expected about 4 per market per year × 12 years ≈ 48, so about 480 for 10 markets. The 20 floor catches markets where the rule barely trades without failing normal slow markets. |
| 2 | Sharpe (annualised, daily returns) | **≥ 0.40** | Published post-2010 diversified trend following delivered about 0.3–0.5 net (industry indices). 0.40 is the middle of that range: a CFD version on 10 markets below it wouldn't be worth trading. This is the economic floor. Statistical significance is criterion 6. |
| 3 | Drawdown | Max drawdown **< 25%** **and** Monte Carlo p95 max drawdown **< 35%** | At 0.5% risk and about 9 positions open, portfolio volatility is about 9–10% a year. A strategy with Sharpe 0.4–0.5 normally sees max drawdowns of about 2–2.5× its volatility over 12 years, so 20–25%. Industry trend indices have had peak-to-trough falls in the 20s. H1's 15% would fail normal trend-following behaviour. |
| 4 | Breadth | Positive net expectancy in **≥ 3 of 4 sectors** (indices, metals, energy, FX) **and** in **at least 5 of the 10 markets** **and** net profit still positive **after removing the single best calendar year** | Sectors replace H1's regime test: diversification is the hypothesis. Half the markets is realistic, because trend following routinely loses in some markets. The best-year test answers H1's lesson 4 (profit from one or two episodes) without banning the normal fat right tail. |
| 5 | Cost robustness | Spread + commission + slippage **×1.5** and financing markup **×1.5** at the same time: **profit factor > 1.0 and Sharpe > 0.20**. The same at **×2.0 is reported for information only**. | With multi-week holds, financing is a first-order cost, so it is stressed too (H1 left swap unstressed). The 1.5× allows for the unverified Fusion costs (§2a). |
| 6 | Deflated Sharpe | **Primary DSR ≥ 0.95**, N = Study 2's trials (§4a). The strict DSR (N ≈ 84) is reported next to it, not pass/fail. | Same probability bar as H1, with the trial count revised (D1). In practice it implies Sharpe ≈ 0.6–0.7, so it, not criterion 2, is likely the binding test. |
| 7 | Beats random entries | Expectancy (R per trade) above the **95th percentile of 1,000 random-entry runs**: same markets, same number of entries per market, same trend filter state, same trailing-stop exit, sizing and costs. Direction is random 50/50. | A trailing stop alone can make random entries profitable in trending markets. This tests whether the breakout *entry* adds value beyond the exit. |
| 8 | Stability (replaces WFE) | Net return positive in **≥ 3 of 4** non-overlapping 3-year sub-periods: **2013–15, 2016–18, 2019–21, 2022–24** | With fixed parameters there is no in-sample selection to measure efficiency against. A majority of positive 3-year periods tests that the edge isn't one episode. It allows one losing period, because 2016–18 was poor for the trend-following industry. Rolling 3-year returns are reported. |

**Tripwires (bug hunt before any verdict, not criteria):** Sharpe > 1.5, win rate > 55%,
log-equity R² > 0.95. These are lower than H1's, because a daily trend rule with a 35–40% win
rate and 0.3–0.6 Sharpe is the realistic profile.

**Reported, not pass/fail:**
- Profit factor, CAGR, Sortino, Calmar, time under water, longest losing streak.
- Per sector and per market tables.
- Regimes: H1's five regimes (COVID 2020 and the 2022 hikes included).
- The strict DSR.
- The two sensitivity neighbours.
- Benchmarks: buy-and-hold US500 CFD with financing, buy-and-hold gold CFD, and an equal-risk
  buy-and-hold basket of the universe.
- Realistic mode at A$5k and A$50k (D5).

**Live risk note (D9):** the drawdown thresholds (criterion 3) judge the *edge* at the 0.5%
research risk. If Study 2 passes, live risk per trade could be set lower (for example 0.25%,
which roughly halves drawdowns and returns). That choice is deferred until after the verdict and
doesn't affect any criterion.

**Holdout blockers (D10):** the loader refuses to open the holdout while any blocker is listed.
- **Applies to Study 2:** the HistData November-2026 tail. HistData ends 2026-11-13, so
  JPN225's holdout is incomplete until 14–30 Nov 2026 is filled. Recheck HistData in January 2027,
  else fill from Fusion D1 (flagged), as decided for H1 in `docs/PHASE2_GATE.md` item 4.
- **Not applicable to Study 2:** the news-calendar blockers (`docs/PHASE4_GATE.md`). Study 2
  uses no news filter.
- **Study 2's own blocker:** the Fusion cost answers (§2a) must be in the cost model before the
  holdout opens.

**Holdout (2025-01-01 – 2026-11-30, opened once, only after an OOS GO and explicit approval):**
- **Minimum sample:** ≥ 40 trades. With fewer, the result is INCONCLUSIVE, as before.
- **Pass:** holdout max drawdown ≤ the OOS MC p95 drawdown **and** holdout net return ≥ the
  **5th percentile of 23-month returns** from a block bootstrap of the OOS daily returns
  (3-month blocks, 10,000 draws).
- **Why not H1's "PF > 1.0":** a genuine Sharpe-0.5 trend strategy loses money over a given
  23-month span about 25% of the time. A PF > 1.0 rule would reject a real edge one time in four.
  The bootstrap rule fails a strategy that keeps its OOS behaviour only 5% of the time by
  construction, while still catching one that has stopped working.

## 5. Honest odds and main risks

**The bar.**
- **Primary DSR (N = Study 2's 3–4 trials):** needs an annualised OOS Sharpe of roughly
  **0.6–0.7** (§4a). That is above the Sharpe floor of 0.40 (criterion 2), so the DSR is the
  binding test.
- **Strict DSR (N ≈ 84):** needs roughly **0.9–1.0**. It is reported, not pass/fail.

**What diversified trend following has delivered.**
- Industry trend-following indices (for example the SG Trend Index) had Sharpe ratios of roughly
  **0.3–0.5 over 2011–2024**, *before* our CFD costs.
- Returns came largely in a few years (2014, 2022), with long flat or losing stretches.
- Those programmes run 50–150 futures markets, including bonds. We run 10 CFDs, without bonds or
  grains, and pay a ~2% financing markup on top.
- Hurst et al.'s century of results averages a Sharpe around 0.7–1.0 *gross* at the portfolio
  level, over a far bigger universe.

**Realistic result if it "works":**
- Net OOS Sharpe 0.3–0.6 and CAGR roughly 3–8%.
- Max drawdown 15–25% at 0.5% risk per trade, with 2–3-year flat periods.
- Win rate 35–40%, with profit concentrated in 2–3 years.
- That would be a real, modest edge. Under the frozen criteria it passes the Sharpe floor and
  the drawdown limits only at the upper end of that range, and it passes the primary DSR only if
  the Sharpe reaches about 0.6–0.7. The strict DSR would very likely fail.

**My estimate of the odds:**
- A GO on all criteria (primary DSR): about **10–20%**. That is up from 5–10% under the
  count-everything rule. The DSR revision and the trend-appropriate drawdown limits explain the
  change. The edge itself is unchanged.
- A GO that would also pass the strict DSR: about 5%.
- A Sharpe in the 0.3–0.6 range: about 50%.
- A result as weak as H1: about 30–40%.

**Main risks:**
1. **The DSR bar** (above). It is still the most likely failing criterion, now together with
   sub-period stability (2016–18).
2. **Short sample.** There are 12 OOS years for a strategy that earns in a few episodes, so the
   standard error of its Sharpe is about ±0.3. The sample can't separate 0.3 from 0.6.
3. **Missing bonds.** The sector that carried TSMOM in 2000–2020 and in 2022 can't be traded at
   Fusion.
4. **Financing.** At ~2.2% markup on gross notional and about 6–8 open positions, the drag is
   about 1–3% of equity a year. That could exceed the edge. Fusion's commodity swap method is
   unverified.
5. **Data quality.** A roll bug looks exactly like a trend. Using Fusion's own D1 history avoids that for energy, but whether
   its pre-2020 history is genuine and how it was rolled is unverified (§3). HistData (JPN225)
   has no licence. Index series have no dividends. Fusion's cost terms are unverified (§2a).
6. **Account size (D5).** The diversified set needs about A$45–50k at 0.5% risk. That is a
   practical constraint on **going live**, not on research. Research proceeds in research mode
   regardless. At A$5k the strategy can't be traded as designed, even with a GO.
7. **Mechanism doubt from H1.** H1 found no trending-vs-ranging difference. B is the same
   family, and if the premium has decayed, B inherits that.
8. **Holdout length.** 23 months contain about 10 × 4 × 2 ≈ 80 trades, which clears the
   40-trade minimum. But trend following can easily lose over any two-year span even when an
   edge exists, so a holdout fail is weak evidence either way.

**Why it is still worth doing:**
- It is the version of the idea that the literature actually supports, tested honestly and
  after publication.
- A documented NO-GO here would close the "maybe trend following works if done properly"
  question for this account size and broker.

---

## Next step

**The data phase (S2-P2) starts only on the user's go.** Its first tasks:
1. Store the Fusion D1 history for the 10 markets and the HistData JPN225 series.
2. Check whether Fusion's pre-2020 history is genuine, and test the energy rolls.
3. Cross-check each market against an independent source.
4. Run the correlation and independence check.
5. Build the cost model from Fusion's support answers (§2a).

---

## Addendum A (2026-12-23): reporting and process only

Added on the user's instruction before any Study 2 backtest, signal or performance figure
exists. **It changes no part of the strategy, universe, criteria, thresholds, test period,
holdout rule or variant budget above.** Every item adds a report, a guard or a rule of conduct.
Nothing added here is a pass/fail criterion.

**A1. Evidence tags.**
- Every empirical number in Study 2 docs and reports written from today carries one of these
  tags:
  - `[RAN]`: computed or read by code in this repo.
  - `[USER-RAN]`: run or read by the user.
  - `[FETCHED <URL>, <date>]`: read from a web page.
  - `[UNVERIFIED]`: anything else, including memory, hand arithmetic on assumed inputs and
    judgement.
- **The verdict may rest only on `[RAN]` or `[USER-RAN]` numbers.**
- Decisions (thresholds, parameters, dates, budgets) aren't evidence. They carry no tag and are
  governed by A5.
- The frozen text above isn't edited. Its empirical numbers are tagged in the register below.

| Number(s) in the frozen text | Tag |
|---|---|
| Fusion symbol list and specs (270 symbols, group counts), §3 | [RAN] MT5 investor login, 2026-12-19 |
| D1 depth table: first dates, bar counts, gaps, largest moves (e.g. XTIUSD 0.476 on 2020-04-21), §3 | [RAN] 2026-12-19 |
| Demo swap fields (US indices −6.44% / +2.02%, AUS200, GER40, JPN225, XTIUSD +25.78 pts), §2a | [RAN] 2026-12-19 (demo values, not confirmed as live) |
| Last D1 close per symbol (used for minimum lots) | [RAN] 2026-12-19 |
| Minimum account sizes (A$0.5k…A$193k; A$45–50k total) | [UNVERIFIED]: these used assumed volatilities, not measured ATRs |
| Margin caps (indices 20:1, gold 20:1, other commodities 10:1, FX 30:1), §2a | [UNVERIFIED], from memory |
| HistData coverage start dates and file update dates, §3 | [UNVERIFIED]: page URL not recorded. HistData data to 2026-11-13 is [RAN] from H1 |
| Databento coverage and credits, §3 | [UNVERIFIED]: URL not recorded. Not used (D7) |
| "Clenow core model, published parameters" (EMA 50/100, 50-day breakout, 3×ATR(100) trail) | [UNVERIFIED] as a match to the book. The frozen parameters stand either way. A mismatch would be disclosed, not fixed. |
| Industry trend-index Sharpe 0.3–0.5 (2011–24); Hurst et al. 0.7–1.0 gross, §5 | [UNVERIFIED], from memory |
| Required Sharpe for primary DSR ≈ 0.6–0.7 and strict ≈ 0.9–1.0, §4a/§5 | [UNVERIFIED]: hand arithmetic on assumed moments. The frozen rule is DSR ≥ 0.95, computed exactly by code. |
| Sharpe standard error ≈ ±0.3; "PF > 1 rejects a real edge ~25% of the time"; financing drag 1–3%/yr; ~80 holdout trades | [UNVERIFIED] estimates |
| Odds (10–20%, 5%, 50%, 30–40%), §5 | [UNVERIFIED], judgement |

**A2. Excursion diagnostics (MFE, MAE, capture).**
- For every trade, log MFE and MAE in R. Also log the share of MFE captured at exit: the exit
  excursion in R (price only, before costs, measured on the same price side as MFE) divided by
  MFE in R, for trades with MFE > 0.
- Report these by market, by sector and by exit type.
- **Diagnostic only:** any stop or exit change motivated by them is a new variant counted
  against the budget of 4.
- They reveal performance, so they are blinded. `tradealgo.studies.excursion_diagnostics`
  refuses while `config/studies/s2/study.yaml` has `blind: true` or any cost blocker is open.
  While blind, only `blind_trade_summary` is available: counts per market, sector and exit
  type, with no per-trade rows or times. Tested in `python/tests/test_studies.py`.
- Every Study 2 report path must go through these guards.

**A3. Confidence interval on the OOS Sharpe (reported).**
- Method: the asymptotic standard error of Mertens (2002) for non-normal returns, as used by
  Bailey & López de Prado for the DSR:
  Var(ŜR) = (1 − γ₃·ŜR + (γ₄ − 1)/4 · ŜR²) / T.
- It is computed on **daily** research-mode returns over 2013–2024. ŜR is the daily Sharpe,
  γ₃ the skewness, γ₄ the (non-excess) kurtosis and T the number of daily returns.
- The point estimate and both CI ends are annualised by ×√k, where k is the observed mean number
  of daily returns per year.
- Reported as ŜR ± 1.96·SE (95%).
- Check: with normal returns, ŜR = 0 and 12 years, this gives ±1.96·√(1/12) = **±0.57**
  annualised.
- The method assumes no autocorrelation. The lag-1 autocorrelation of daily returns is reported
  next to the interval.

**A4. Information-only reports (not criteria):**
- **Monte Carlo with the edge halved:** each trade's net R is shifted by −0.5 × mean net R. Then
  the same trade-resampling Monte Carlo as criterion 3 is run (10,000 draws). Report the median
  and p95 max drawdown, the probability of a 12-year loss, and the median CAGR.
- **Gross edge per trade as a multiple of round-trip cost:** mean gross R per trade (price move
  only, at mid) divided by mean total cost R per trade. Total cost = spread + commission +
  slippage + financing + dividend charges over the hold. Reported overall, by market and by
  sector.
- Both are performance figures and are blinded under A2's guard.

**A5. Frozen values.**
- A frozen value (any threshold, criterion, parameter, date or budget in this file) changes only
  if the user types exactly `CHANGE THRESHOLD: old -> new, reason`.
- Claude never proposes loosening a gate.
- The rule at the top of this file still applies: before the first Study 2 result, a change
  made with the phrase is recorded in the changelog. After a result exists, a change made with
  the phrase is recorded as **post-result**, and the verdict is reported under both the
  original and the changed value.

**A6. Cost model and demo data.** Demo spreads or demo fills never *lower* a cost in the Study 2
model. They may raise one. A cost goes down only on Fusion's written terms or live-account
evidence.

**A7. Execution phase only (not built now; only after a documented GO and the user's approval).**
Items already in `docs/PROJECT_BRIEF.md` are not repeated: startup reconciliation with the
broker as the source of truth (line 113), and a dry-run mode (line 117). Added:
- **Fault-injection tests for the risk engine:** broker disconnect, rejected or partial fills,
  stale or missing bars, NaN or zero prices, clock skew, a duplicate signal, an exception inside
  sizing, a corrupt state file. Each must end with no new exposure and the protective stops
  intact.
- **`DRY_RUN` on by default:** sending orders requires an explicit config change and the
  phrase below.
- **Fail closed in Python, not just in the guardian:**
  - Stale market data (no fresh bar or tick within a configured age) blocks new entries.
  - An exception anywhere in the signal, risk or order path blocks new entries.
  - Existing positions keep their server-side stops, and an alert is sent.
  - (The brief already covers stale guardian files, line 152.)
- **Live trading** only after the user types `GO LIVE <account-id>` in that session. The id must
  match the configured account. This adds to the brief's line 221.

**A8. Fusion cost items pending (user, 2026-12-23).**
- All 10 §2a items are **PENDING FUSION, [UNVERIFIED]**. Their status, pessimistic fallbacks
  (not approved) and the reply log are in `studies/s2_daily/COSTS.md`.
- While any item is pending:
  - the Study 2 cost model cannot be frozen;
  - nothing is unblinded;
  - the holdout cannot be opened.
- This is enforced by `cost_model_blockers` in `config/studies/s2/study.yaml` and tested.
- A fallback replaces a Fusion answer only with the user's approval, given before any Study 2
  result exists.
- The data phase starts only after the user approves the can-do-now list.

---

## Addendum B (2026-12-24): stop rule, fill rule and data-phase rules

Two frozen values were changed by the user with the `CHANGE THRESHOLD` phrase (A5), before any
Study 2 result, backtest or strategy signal exists. Everything else in this addendum is
reporting, process, or a definition the frozen text left open. **No criterion, threshold, cap,
universe member, test period or variant budget changes.**

**B1. Stop rule (user, 2026-12-24, verbatim):**
> CHANGE THRESHOLD: trailing-stop trigger = stop order working intraday, smoothing unspecified ->
> exit only when a D1 close is 3 x ATR(100) or more against the position from its best close
> since entry, using the ATR at that same close; the exit is filled on the next trading day
> under the same fill rule as entries; ATR(100) uses Wilder smoothing (alpha = 1/100), reason:
> match Clenow's published rule before any Study 2 result exists

Conditions (user):
- The rule applies to the main variant, both neighbours and the random-entry benchmark. The
  other smoothing method is never run or compared.
- The stop level is recalculated at each close from that day's ATR, so it can loosen slightly
  when ATR rises. (The frozen text says only "3 × ATR(100) from the best close since entry". It
  never says tighten-only.)
- A triggered exit stands even if price recovers before the fill. If the market is closed the
  next day, the exit fills on its next trading day.
- **0.5% stays the initial risk** (0.5% of equity ÷ the 3 × ATR distance at the signal close).
  **Losses beyond −1R are expected:** the trigger close can already be past the level, and the
  next-day fill can be worse again, including weekend gaps. **The cluster caps are measured on
  initial risk**, so they understate open risk after adverse moves.

**B2. Fill rule (user, 2026-12-24, verbatim; replaces the execution lines in §2 and §4 B):**
> CHANGE THRESHOLD: execution = fixed liquid H1 bar per market -> entries and exits fill at the
> next trading day's D1 open from the market's own price source (bid open; buys pay the spread;
> one spread of slippage per side; spread = p90 of the logged spread in that bar's opening
> hour), the same rule for the whole test period and every market, no intraday data, reason:
> Fusion has real H1 only from 2020-07/2021-05, and Clenow's published rule fills at the next
> open

Why it was needed:
- Fusion's real H1 history starts per market [RAN 2026-12-23, MT5 read-only bars per day]:
  - HK50: 2020-07-02;
  - EUSTX50: 2020-07-10;
  - US500, JPN225, XAUUSD, XAGUSD: 2020-07-14;
  - USDJPY, AUDJPY: 2020-07-24;
  - **XTIUSD, XNGUSD: 2021-05-05.**
- Before those dates the H1 history holds one bar per day.

Opening hour per market, which sets the spread hour [RAN 2026-12-24]: the first H1 bar of each
server day over 2023–2024, on the New York clock. The week opens on Sunday at the same hour.

| Market | Daily reopen (NY) | Note |
|---|---|---|
| USDJPY, AUDJPY | 17:00 | No daily break |
| US500, JPN225 (Fusion), XAUUSD, XAGUSD, XTIUSD, XNGUSD | 18:00 | One-hour break after the 17:00 rollover |
| EUSTX50 | 19:00 or 20:00 | Follows European time, so it shifts with the DST mismatch |
| HK50 | 20:00 or 21:00 | Follows Hong Kong time, so it shifts with US DST |

- Before 2020 the hours can't be measured (no real H1), so they are assumed to be the same:
  [UNVERIFIED], cost item 8.
- JPN225's price source is HistData. Its D1 open hour is measured when that series is built.
  Its spread comes from Fusion's JPN225.
- Liquid-hour fills are not compared now. That comparison belongs to the execution phase, after
  the verdict, and can't change it.

**B3. Financing nights:**
- A position pays at every rollover (the end of a server day, 17:00 NY) that falls strictly
  between its two fills.
- Entry on server day E and exit on server day X pay for the rollovers ending server days E …
  X−1, Monday to Friday only.
- The rollover ending the symbol's triple-swap weekday counts 3. From MT5
  `swap_rollover3days` [RAN 2026-12-24]: **Friday for the indices, XTIUSD and XNGUSD; Wednesday
  for the metals, USDJPY and AUDJPY.**
- Rollovers on weekday holidays are charged. That is pessimistic until cost item 4 is answered.
- Implemented in `tradealgo.s2.financing` and tested, including both triple-day patterns and a
  full week = 7 nights.

**B4. MFE/MAE convention** (replaces A2's exit-bar question):
- Measured on bid prices from the entry fill (the open of day E).
- The window is the full high-low range of days E … X−1, plus the exit fill (the open of day X).
- The exit day's high and low are excluded, because that price action comes after the exit.
- Implemented in `tradealgo.s2.excursions` and tested.

**B5. Holdout and data guard:**
- Study 2 price data from 2025-01-01 stays behind the loader guard. `tradealgo.s2.data` stores
  nothing after 2026-11-30 and returns data up to 2024-12-31 only, unless every Study 2 blocker
  is clear.
- For 2025-01-01 … 2026-11-30, data-quality work reports **only bar counts, gaps and
  duplicates** (`holdout_counts`). This is tested.
- The correlation and independence check uses data up to 2024-12-31 only, and **can't change
  the universe or the caps**. This replaces §3's "can move a market between clusters": any
  reassignment now needs `CHANGE THRESHOLD`.

**B6. Pass thresholds, written before any check runs** (one row per market and year, from that
market's own D1 source, up to 2024-12-31). Any FAIL: stop and show the user. No market is
dropped, replaced or repaired without the user.

| Check | FAIL | FLAG (reported) |
|---|---|---|
| Open exactly equal to the previous close, share of days | > 50% in any year | A pre-2020 year more than 15 percentage points above that market's 2021–2024 mean |
| Weekend gaps, \|Monday open − Friday close\| ÷ ATR(100): median, p95, max per year | > 50% of a year's weekend gaps exactly zero | Pre-2020 median below half or above double the 2021–2024 median |
| Bars dated Saturday or Sunday (server date) | > 5 in a year | 1–5 in a year |
| Partial bars (high = low, or tick volume < 10% of the year's median) | > 2% of a year's bars | > 0.5% |
| Bars per full year | < 235 or > 266 | — |
| OHLC sanity (low ≤ open, close ≤ high; prices > 0) | any violation | — |

Pre-2020 and post-2020 results are shown side by side.

**Cross-check against an independent source** (daily close-to-close log returns on the same
17:00 NY days, overlapping years up to 2024-12-31):
- **Pairings:**
  - US500 vs HistData SPXUSD;
  - EUSTX50 vs ETXEUR;
  - HK50 vs HKXHKD;
  - XAUUSD vs XAUUSD (HistData);
  - XAGUSD vs XAGUSD (HistData);
  - USDJPY vs USDJPY (HistData);
  - AUDJPY vs AUDJPY (HistData);
  - JPN225 (HistData) vs Fusion JPN225 D1, 2019–2024;
  - XTIUSD vs HistData WTIUSD (to 2023-12).
- **Pass** per market and year: return correlation ≥ 0.95. For XTIUSD it is ≥ 0.90, because the
  two series roll differently.
- Every day with an absolute return difference above 5% is listed for review.
- **XNGUSD has no independent source yet.** EIA and other free sources refused automated
  download. It is reported as unchecked until the user supplies one.

**B7. Bad or untradeable prints:**
- A single rule for all markets will be proposed after the XTIUSD April-2020 check (Fusion's
  bars for 15–30 April 2020 against the May and June 2020 WTI contracts from an independent
  source).
- It isn't used until the user approves it, and its effect on the strategy is never examined.

**B8. A5 clarified (user):** the verdict under the original value stays the official one. A
post-result version is information only.

**B9. Spread logging and cost fallbacks:**
- The Study 2 spread logger runs for the 10 symbols from **2026-12-24 03:36 UTC**:
  `scripts/log_spreads_s2.cmd`, writing to `data/spreads/fusion/s2/`.
- The p90 window is the **4 weeks from 2027-01-04**.
- 24 Dec – 2 Jan is excluded from the percentile and reported separately.
- Uptime gaps (no rows for more than 60 s) are reported.
- No fallback is approved. Fallbacks come back when the log is ready or Fusion replies. If any
  is used in the end, the verdict lists which ones.

**B10. Cost items affected by B1–B3** (none cleared; clearing needs the user):

| Item | Effect |
|---|---|
| #2 spreads | The spread is now the p90 at each market's opening hour, near the rollover, the widest part of the day. |
| #4 triple-swap day | It sets the B3 weights. The MT5 values are read, but Fusion hasn't confirmed them. |
| #8 hours | They set the spread hour (B2). They are measured after 2020 only. |
| #9 gap and stop fills | Research uses no stop orders. Exits are market fills at the open and gaps are taken in full. The item matters only for a live disaster stop in the execution phase. |

**B11. Evidence register (additions and corrections to A1):**

| Number | Tag |
|---|---|
| EMA 50/100 trend filter, as used in the book's simulations | [FETCHED https://www.followingthetrend.com/the-trading-system/trading-system-rules/, 2026-12-23]: Clenow's comment of 2015-06-01, "I used EMA, but forgot to mention that in the book". **His QuantCon slides and Sandberg & Öhman (2014) §4.2 say SMA.** |
| 50-day breakout on daily closes; next-open fills; no intraday stops; exit on a close 3 ATR from the peak | Same page, main article [FETCHED 2026-12-23]; Sandberg & Öhman (2014), KTH thesis INDEK 2014:47, §4.2 [FETCHED https://www.diva-portal.org/smash/get/diva2:730028/fulltext01.pdf, 2026-12-23]: the stop trails from the highest close. |
| ATR(100), exponential smoothing | Clenow's comment of 2014-07-08, **"I think I used 100 day, exponential smoothing"** [FETCHED 2026-12-23]: his recollection. Wilder smoothing chosen in B1. |
| Status of the parameters | **Published parameters, confirmed from the author's website and comments, not checked against the book.** The primary DSR trial count is unchanged (user, 2026-12-23). |
| Sharpe needed to pass the DSR at 0.95 (variance floor 0.15², 12 years, normal returns) | [RAN] `tradealgo.s2.stats`: **0.633 primary (N = 4)**; 0.603 at N = 3; **0.846 strict (N = 84)**. Skew ±0.3 and kurtosis 5–8 move it by under 0.01. This replaces the hand estimates (0.6–0.7; 0.9–1.0). |
| ASIC retail CFD leverage | [FETCHED https://legislation.gov.au/F2020L01338/asmade/2020-10-23/es/original/pdf, 2026-12-24], Explanatory Statement to Instrument 2020/986: major currency pair 30:1 (pairs of AUD, GBP, CAD, EUR, JPY, CHF, USD, **so USDJPY and AUDJPY are 30:1**); major stock index, minor pair or gold 20:1; **minor stock index** or commodity other than gold 10:1. The major indices listed include EURO STOXX 50, Nikkei Stock Average and S&P 500; **Hang Seng is not listed, so HK50 is 10:1.** **Correction:** §2a's "indices 20:1" was wrong for HK50. Whether the order is in force in December 2026 is [UNVERIFIED]: the asic.gov.au pages returned 403. |
| Fusion WTI real H1 | Starts 2021-05-05 [RAN], not "~2020-07" as Study 1's `docs/DATA_FINDINGS.md` §4 says. Study 1's docs stay frozen. |

---

## Addendum C (2026-12-24): data decisions after the first D1 checks

Recorded and committed before the rerun, the cross-check and the correlation check. There is
still no Study 2 result, backtest or strategy signal. Two frozen values were changed with the
`CHANGE THRESHOLD` phrase (C2, C3). Nothing else changes a criterion, threshold or cap.

**C1. Holiday bars (P1(a) not approved).**
- The 22 low-activity bars on published holidays (listed in `DATA.md`) stay in the data as they
  are, and are disclosed.
- They aren't needed for any market to pass.

**C2. Partial-bar check (user, verbatim):**
> CHANGE THRESHOLD: partial bar = high equals low, or tick volume below 10% of the year's
> median -> same, except that a low-tick bar with high not equal to low counts as verified if an
> independent source shows a full session that day and a return within 0.25 x ATR(100), reason:
> the strategy doesn't use tick volume, and the check is meant to catch missing prices

Implementation (`tradealgo.s2.quality.verify_low_tick`, tested):
- **"Full session":** the independent source has at least 50% of that year's median number of
  M1 bars between the previous and the current real close (C5).
- **"Return within 0.25 × ATR(100)":** |Fusion close change − independent close change, scaled
  to Fusion's price| ≤ 0.25 × ATR(100) at the previous close.
- Independent closes are taken at the Fusion bar's real close time. For XTIUSD in January
  2012, that means HistData WTI at 00:00 UTC, not EIA settlements.
- Bars that don't verify stay partial. If a market still fails, stop.
- HistData ETXEUR ends 2019-02-01, so EUSTX50's 2019 low-tick bars have no independent source.

**C3. JPN225 start (user, verbatim):**
> CHANGE THRESHOLD: JPN225 test start = 2013 -> first trading day after a 150-bar warm-up on
> data from 2015-01-01, reason: 2011-2014 source data is missing most of each day and can't be
> repaired

- The minimum of 20 trades per market still applies to JPN225.
- Its shorter period is disclosed next to its results.
- JPN225's data checks cover 2015–2024.

**C4. Bad prints (P3, approved as detection and listing only):**
- A bar is a suspected bad print if its high, its low or its close-to-close move lies more than
  8 × ATR(100) from the previous close, **and** the independent source doesn't show a move in
  the same direction at least half as large that day.
- Suspected bars are listed for the user. No automatic repair.

**C5. Real close times (approved).**
- Each bar is processed at its real close: 17:00 New York. The exception is bars dated up to
  `old_close_utc_until` in `config/studies/s2/study.yaml`: US500 and HK50 to 2018-03-09, XTIUSD
  to 2013-04-19, XNGUSD to 2014-05-09. Those close at **00:00 UTC** the next day.
- Each date is the Friday of the week of the market's last Sunday bar, because the later close
  is the safer assumption.
- **No market's decision may use another market's bar, or a conversion rate, from after that
  time.** `tradealgo.s2.timing` implements this, with tests that fail if a later bar or rate is
  used.
- The cross-check (B6) takes independent closes at each Fusion bar's real close time. After the
  switch dates that is 17:00 NY, as B6 stated.

**C6. Disclosures:**
- EUSTX50's cross-check covers **2010-11 to 2019-01 only**, because HistData withholds ETXEUR
  from 2020 and its 2019 file ends 2019-02-01.
- XNGUSD has no independent source yet.

**C7. AUDJPY.**
- Before the full cross-check, the 0.84–0.86 correlation with HistData AUDJPY is investigated
  against a second series: Study 1's cleaned AUDUSD × USDJPY (D1, loaded through Study 1's
  holdout guard, up to 2024-12-31).
- Per year: correlation of Fusion and of HistData against that series, lead/lag (timing), and
  level differences (prices).
- The 0.95 threshold is unchanged.

**C8. Correction:** the XTIUSD "0.476" (§3 depth table; the A1 register's "largest moves") is an
absolute daily **log return**, close-to-close (20.931 → 13.009 on 2020-04-21). It is not a
price. The low that day was 7.393.

**C9. Correlation check** (B5; up to 2024-12-31; can't change the universe or caps):
- Daily log returns on common dates, 2013–2024. JPN225 enters from its C3 start.
- Reported:
  - the Pearson correlation matrix;
  - mean correlation within and between the risk clusters;
  - the effective number of independent bets, (Σλ)² ⁄ Σλ², from the eigenvalues λ of the
    correlation matrix.

**C10. Other:**
- `holidays==0.111` is a pinned development dependency, used for reporting only.
- The EIA files (contracts 1–2, Henry Hub contract 1) weren't on this machine on 2026-12-24.
  So these are **open**:
  - the WTI April-2020 comparison;
  - the XNGUSD cross-check;
  - independent confirmation for bad prints in energy.
- The EIA files end on 2024-04-05, so they won't cover the last ~9 months of the test period.

---

## Addendum D (2026-12-24): cross-check decisions after the Addendum C runs

Recorded and committed before any of these runs. There is still no Study 2 result. Every
earlier failure stays on record in `DATA.md`.

**D1. AUDJPY (user, verbatim):**
> CHANGE THRESHOLD: AUDJPY independent source = HistData AUDJPY -> Study 1's cleaned AUDUSD x
> USDJPY for all years, reason: HistData AUDJPY is nearly empty in 2012 and jumps in 2013.

- The 0.95 threshold is unchanged.
- The source is loaded through Study 1's holdout guard, up to 2024-12-31. Each D1 close is at
  17:00 NY.

**D2. HK50 (user, verbatim):**
> CHANGE THRESHOLD: HK50 cross-check for 2011-2021 = daily close-to-close correlation of at
> least 0.95 -> (a) HistData's cash-session high and low sit inside Fusion's daily high and low,
> within 0.25 x ATR(100), on at least 95% of days each year, and (b) correlation of
> 20-trading-day returns of at least 0.95 over 2011-2021, reason: the sources close about 14
> hours apart, but the whole cash session falls inside one Fusion bar

**Both (a) and (b) must pass.** Definitions, fixed before running:
- **(a)** For each Fusion bar, take the HistData M1 bars between the previous and the current
  real close (C5). A day passes if HistData's high ≤ Fusion high + 0.25 × ATR(100) and HistData's
  low ≥ Fusion low − 0.25 × ATR(100). Days without HistData bars are excluded.
- **(b)** Use **non-overlapping** 20-trading-day blocks of Fusion closes, starting at Fusion's
  first HK50 bar. HistData's close is its last price at or before each block-end real close.
  The test is the correlation of log returns over all blocks in 2011–2021.
- The steady price offset is the median of (HistData close ÷ Fusion close − 1) per year.
- 2022–2024 keep the daily test, which passed. If (a) or (b) fails, stop.

**D3. Cleaning rule for HistData index files used for checking** (SPXUSD, ETXEUR, HKXHKD).
- It is based only on each file's own prices, never on Fusion's. A day is the 17:00 NY server
  day (C5).
- Step 1: remove every M1 bar whose open, high, low or close is more than 10% from that day's
  median close.
- Step 2: remove whole days whose median close (after step 1) is more than 15% from the median
  of the previous 20 clean days' medians.
- Everything removed is listed. The cross-check is rerun with the threshold unchanged.
- **JPXJPY is not cleaned**, because it is JPN225's price source, not a checking file. Its data
  checks already passed for 2015–24.

**D4. EUSTX50 2019:**
- Try STOXX's official daily data by normal means only.
- For the seven low-tick bars (2019-10-25, 10-28, 11-25 to 11-29): the official close (and high
  and low, if available) must sit inside Fusion's range within 0.25 × ATR(100). The same check
  is shown for the other 2019 bars for comparison.
- If the data contradicts Fusion, stop. If it agrees or can't be obtained, the 2019 failure stays
  on record, EUSTX50 stays in the test, and the seven bars are disclosed next to its results.

**D5. Disclosures:**
- JPN225's cross-check covers 2019–2024 only. **2015–2018 is unchecked.**
- The correlation check found **4.55 effective independent bets out of 10**. No cap changes.

**D6. XNGUSD** cannot clear the data gate until it has been cross-checked or the user rules on
it. The EIA files are still open.

**D7.** gate-reviewer runs on the new Study 2 data code after the reruns, planting errors in
memory only.

---

## Addendum E (2026-12-24): HK50 ruling, cleaning, energy checks, bad prints

Recorded and committed before any of these runs, and before the EIA gas file was opened. There
is still no Study 2 result. Every earlier failure stays on record in `DATA.md`.

**E1. HK50 (user ruling).** The failure of test (a) stays on record, and HK50 stays in the
universe.
> CHANGE THRESHOLD: GO requires all 8 criteria on the 10 markets -> the same, and criteria 2, 5
> and 6 (Sharpe, cost stress, primary DSR) must also pass with HK50 removed, reason: HK50's data
> failed its cross-check, so a GO must not depend on it

- This can only make a GO harder. It is not a new variant and can't be used to choose between
  results.
- **The 20 worst misses** are the days where HistData's session high or low lies furthest
  outside Fusion's range, in ATR units, 2011–2021. Both sources' prices are listed.
- **"A Fusion open or close looks wrong"** (stop and show), fixed before running:
  - the Fusion open or close lies outside its own high and low; or
  - on a miss day where the HistData session covers the Fusion close time (2013 onward, when
    HistData has the evening session), |Fusion close − HistData last price at the real close| is
    more than 1 × ATR(100); or
  - |Fusion open − HistData's first price after the previous real close| is more than
    1 × ATR(100).

**E2. Cleaning rule (user, verbatim):**
> CHANGE THRESHOLD: 15% whole-day removal on all HistData index files -> only ETXEUR from
> 2018-12-17 onward, reason: the rule removed genuine crash and rally days

- The 10% minute-bar step stays; it removed nothing.
- These are rerun with the restored days, threshold 0.95 unchanged: the US500 and EUSTX50 daily
  cross-checks, the HK50 2022–24 daily check, and HK50 D2 (a) and (b).

**E3. XNGUSD (user, verbatim):**
> CHANGE THRESHOLD: XNGUSD cross-check = daily return correlation of at least 0.95 ->
> correlation of 5-trading-day returns of at least 0.95 in each year, using only windows that
> avoid the last 10 trading days before contract 1 expires, reason: EIA settles at 14:30 NY
> while Fusion closes at 17:00 or later, and the two may roll on different days

Definitions, fixed before opening the file:
- Use dates where both Fusion (bar day D, closing at its real close, C5) and EIA contract 1
  (settlement date D) have a value.
- Use **non-overlapping** 5-trading-day windows, from the first common date. Each window's
  return is log(close at end ÷ close at start), computed for both sources.
- **Contract 1 expiry:** NYMEX Henry Hub, the third-last business day of the month before
  delivery. Business days exclude weekends and NYSE holidays (`holidays.financial_holidays
  ("NYSE")`).
- A window is dropped if any of its dates, start to end, falls within the last 10 trading days
  up to and including an expiry day.
- Windows are assigned to years by their end date. The test runs per calendar year, 2013 to
  2024. **EIA ends on 2024-04-05**, so 2024 is partial and a year with fewer than 10 windows is
  reported as unchecked.

**E4. WTI April 2020:** Fusion XTIUSD bars for 2020-04-15 to 04-30 (OHLC) are shown next to EIA
contract 1 and contract 2 settlements, with which contract Fusion followed each day. This is
descriptive and has no threshold.

**E5. Bad-print listing (C4)**, every market to 2024-12-31, list only, no repairs.
- **Candidate:** the high, the low or the close lies more than 8 × ATR(100) (at the previous
  close) from the previous close.
- **Confirmed (not a bad print):** the independent source moves the same way by at least half
  as much, scaled to Fusion's price. For a high or low, that means the independent range over
  the same window from its previous close. For a close, its close-to-close move.
- **Independent sources:**
  - HistData M1 at the real close: US500, EUSTX50 (to 2019-02), HK50, XAUUSD, XAGUSD, USDJPY.
  - AUDUSD × USDJPY D1 (close only): AUDJPY.
  - Fusion JPN225 D1, 2019 onward: JPN225 (HistData).
  - EIA settlements, close to close only: XTIUSD (contract 1) and XNGUSD (contract 1), to
    2024-04-05.
- Where no independent source exists, a candidate is listed as unconfirmable.

**E6.** The reason HK50 has no usable test-(a) days in 2011 is confirmed and reported.

**E7.** `xlrd==2.0.2` is a pinned development dependency, used only to read the EIA `.xls` files.

---

## Addendum F (2026-12-24): HK50 flagged days, AUDJPY, count correction, rolls, gate

Recorded and committed before any of these runs. There is still no Study 2 result. Every
earlier failure stays on record, and the E1 condition (criteria 2, 5 and 6 must also pass
without HK50) stays.

**F1. HK50 flagged days (user ruling).**
- **Hypothesis (user):** Fusion's older HK50 bars end with the Hong Kong day session, not at
  17:00 New York.
- **The user had already seen two days when setting this rule:** 2020-03-12 (Fusion 24,286 vs
  official 24,309) and 2020-03-24 (22,605 vs about 22,663).
- **Source:** the official Hang Seng daily open, high, low and close, by normal means. Any
  secondary source is named.
- **(a) Pass rule.** Each of the 11 flagged Fusion prices must lie inside that day's official
  high–low range, widened by 0.25 × ATR(100). The 11 prices are:
  - the closes on 2017-06-01, 2019-06-18, 2019-08-05, 2019-08-23, 2020-03-12, 2020-03-16,
    2020-03-18 and 2020-03-24;
  - the opens on 2012-05-22, 2014-02-04 and 2020-03-16.

  The ATR is Fusion's ATR(100) at the previous close, as in D2.
  - **0–2 misses:** listed as suspected and disclosed, no repairs. HK50 is cleared for the data
    gate.
  - **3 or more misses, or no usable source:** stop.
- **(b) Information only:**
  - for each year 2011–2024, the median of (Fusion close − official close) ÷ ATR, signed and
    absolute;
  - any date on which Fusion's HK50 hours appear to change.
- **(c) If the hypothesis holds:**
  - confirm there's no lookahead: the signal waits for the bar's assumed close and fills at the
    next bar's open;
  - correct `DATA.md`, and disclose that older HK50 closes are earlier prices than their
    timestamp suggests;
  - check JPN225 and EUSTX50 for the same issue.

**F2. AUDJPY 2020-03-09:**
- The bar is kept, with no repair. It stays listed as suspected.
- The HistData M1 low of 64.356 (01:50 UTC) is noted as supporting evidence.
- It does not block the gate.

**F3. Correction to the E5 count:** the listing had **7 rows covering 6 market-days**. XNGUSD
2018-11-15 appears twice (low and close). So 5 market-days are confirmed and 1 (AUDJPY) is
suspected. No day was left out.

**F4. Contract rolls:**
- §3 requires a roll check for XTIUSD and XNGUSD before any backtest ("test for clustering of
  jumps on roll days"). It has not been done yet.
- Pending Fusion item 5 asks how the roll is applied.
- A rule is proposed (in `DATA.md`), **not adopted**. It must be settled before unblinding. It
  does not block the data gate.

**F5. Gate:** if F1 clears and F3 is explained, the data-phase gate is approved to close with
the disclosures listed in `DATA.md`.

---

## Addendum G (2026-12-24): blind build rules, contract rolls, feasibility, independent check

Recorded and committed before anything in it was measured. There is still no Study 2 result.

**G1. Contract rolls, XTIUSD and XNGUSD (user rule; the proposal in DATA.md F4 is not adopted).**
- **Principle:** an open position earns the return of the contract actually held. A price gap
  between contracts is never profit or loss.
- **Data:**
  - EIA contracts 1 and 2 (`data/raw/eia/`), up to 2024-04-05.
  - The gas contract-2 file (`RNGC2d.xls`) was **not on this machine** on 2026-12-24, so gas is
    open until it is supplied.
- **Measurement for oil, fixed before measuring:**
  - `o1 = Fusion close − CL1` and `o2 = Fusion close − CL2`, in ATR(100) at the previous close.
    The gap is `g = CL2 − CL1`.
  - **Contract identity:** WTI contract 1 expires 3 business days before the 25th of the month
    before delivery (4 if the 25th isn't a business day). Business days exclude weekends and
    NYSE holidays. A roll cycle runs between consecutive expiries.
  - **Unadjusted-level test:** the share of days with min(|o1|, |o2|) ≤ 0.5 ATR. **≥ 80%** means
    Fusion's prices are actual contract prices. The tolerance allows for the 14:30 settlement vs
    the 17:00 close.
  - **If unadjusted:**
    - `w = (Fusion − CL1) / g`, used only on days with |g| ≥ 0.5 ATR.
    - The **switch day** in each cycle is the first day with w ≥ 0.5 after days with w < 0.5.
    - A roll is a **jump** if no more than 1 day in the cycle has 0.25 < w < 0.75, and a
      **blend** if 2 or more consecutive days do.
    - Rolls with |g| < 0.5 ATR are unclassifiable, but their gap is still counted.
  - **If not unadjusted:** the series is tested as **already adjusted**. On switch days, Fusion's
    return must match the new contract's return within 0.25 ATR while |g| ≥ 0.5 ATR.
  - **Verdict:** jump, blend or adjusted, if **≥ 80%** of classifiable rolls agree. Otherwise
    the method is **unidentified**.
  - **Reported:**
    - the switch-day timing relative to expiry;
    - each roll's signed gap (`g` on the switch day, in ATR);
    - the **signed total gap per year in ATR**;
    - the largest gaps.
- **Action by verdict:**
  - **Jump:** signals, ATR and stops use an additively back-adjusted series, and P&L excludes
    the gap.
  - **Already adjusted:** no change.
  - **Blend or unidentified:** stop on this item only, show the evidence, and keep building the
    rest.
- **Disclosures:** EIA ends on 2024-04-05. A method for rolls after that is proposed, not
  adopted.
- Fusion's answers to items 5 and 7 can correct this before unblinding, never after.

**G2. Blinding.**
- The engine, the random-entry benchmark and the validation suite are tested on **synthetic
  prices only**.
- On real data the engine may output **counts only**: signals, trades, skips and reason codes.
- No P&L, returns, win rate, Sharpe, drawdown or average R, including for the random-entry runs.
- Blinded excursion output stays sealed, as in B4/A2.

**G3. Feasibility (counts only):**
- Trades per market and in total, against the ≥ 300 total and ≥ 20 per market minimums.
- In realistic mode at the frozen account size (A$5,000):
  - the share of each market's trades skipped because the minimum lot exceeds 0.5% risk;
  - the distribution of actual risk ÷ 0.5% after lot rounding.
- If a minimum isn't met or any market skips more than 25%, it is reported clearly. **No rule or
  parameter changes.**

**G4. Independent check.**
- gate-reviewer writes its own simple version of the entry and exit rules from this document,
  **without reading the engine code first**.
- Trade lists on real data are compared by market, direction, entry date and exit date only.
- Every mismatch is explained.

**G5. Costs:**
- Placeholder costs are obviously fake and labelled.
- The guards refuse to freeze the cost model or unblind while any Fusion item is pending, and
  tests prove it.
- The holdout stays closed.

## Addendum H (2026-12-24): rulings after the blind-build gate review

Recorded on the user's instruction **before any code change**. No Study 2 performance figure
exists or may be produced under this addendum.

**H1. Gate-review fixes** (`studies/s2_daily/BUILD.md`; frozen text followed where clear):
- **Open time.** Each bar's open is placed at its market's real session open. This is the
  `open_hour_ny` hour from B2 (`config/studies/s2/markets.yaml`), New York time, on the calendar
  day before the bar's trading date. Where two hours are listed, the later one is used. The open
  is never earlier than the previous close.
  - An exit frees cap room, and its fill enters equity, only for orders at or after that time.
  - At the same instant, closes are processed before opens.
  - Disclosure: B2 hours are hour buckets. The open is placed at the start of the bucket, which
    is up to 59 minutes before the real first trade. No study market closes inside those
    buckets.
- **End of test.** Positions still open close at their last close in the test (2024-12-31 or
  the market's last bar before it), with full exit spread and slippage, as at an open.
- **NaN risk** (for example placeholder costs with mark-to-market sizing) raises an error.
  Caps never silently stop binding.
- **ATR start: the engine's version is kept.** Wilder smoothing starts from the first true
  range. Recorded: **this choice was made on counts only** (the G4 trade-date comparison). No
  performance figure was seen.
- **Reason code.** Cap skips use `CLUSTER_CAP` (§3), not `RISK_LIMIT`.
- **Tripwires (§4b) are implemented:** Sharpe > 1.5, win rate > 55%, log-equity R² > 0.95. Any
  one trips the bug hunt before a verdict.
- **The holdout drawdown test is implemented:** holdout max drawdown ≤ the OOS MC p95 drawdown,
  together with the bootstrap return rule and the 40-trade minimum (§4b).
- **Breadth (criterion 4)** reads "net expectancy" as mean net R per trade, the unit criterion 7
  uses. The best calendar year is taken from the daily mark-to-market P&L, not from trade exit
  dates.
- **1-minute lookup** (DATA.md gate review): an M1 bar stamped at its opening minute is used
  only once it has closed (stamp + 1 minute ≤ lookup time).

**H2. Criterion 7: the frozen text and the ruling, side by side.**

Frozen text (§4b): *"Expectancy (R per trade) above the 95th percentile of 1,000 random-entry
runs: same markets, same number of entries per market, same trend filter state, same
trailing-stop exit, sizing and costs. Direction is random 50/50."*

| Ruling (where the text is silent) | Frozen text | Status |
|---|---|---|
| Entries fall only on days the market is flat, past warm-up, and with the EMA filter allowing a direction | "same trend filter state" | Consistent: adopted |
| Exits, sizing, caps, fills and costs as the strategy | "same trailing-stop exit, sizing and costs" | Consistent: adopted |
| Match the strategy's entry count per market, redrawing blocked entries. A run is valid if every market is within 2 trades and the total within 5%. Invalid runs are replaced by a new seed and counted; over 10% replaced = stop and report | "same number of entries per market" | Consistent: adopted |
| **Trade in the direction the EMA filter allows** | **"Direction is random 50/50"** | **CONFLICT: stopped.** The code takes the direction rule as a required argument with no default. No benchmark is final until the user rules. |

**H3. Tests.**
- All 22 errors planted in the first gate review must be caught.
- Synthetic bars must have gaps between close and open.
- Every criterion is tested just above and just below its threshold.
- Then gate-reviewer plants at least 20 new errors, undisclosed, in fills, financing, FX timing,
  criteria, caps and rolls. At least 18 must be caught. Any miss is fixed and disclosed.

**H4. Contract rolls (XTIUSD, XNGUSD).**
- **Principle (stands):** a position earns the return of the contract held. The gap between
  contracts is never P&L.
- **Data:**
  - Databento, NYMEX CL and NG, hourly bars, the nearest three contracts by expiry, 2010-06 to
    2024-12-31 only. Nothing from 2025 on is requested.
  - Key in `.env` as `DATABENTO_API_KEY`. The cost is checked first, and the work stops if it
    exceeds US$40. No subscription is ever started.
  - The data are gitignored.
- **Method:**
  - Each day, at Fusion's own close time, estimate Fusion's weight w between the two contracts
    it is rolling between: w = (Fusion − A) / (B − A), clipped to [0, 1]. When |B − A| is too
    small to measure, w is held at its previous value.
  - The amount removed each day is Δw × (B − A).
  - Signals, ATR and stops use the additively adjusted series (offsets applied to the whole
    bar). P&L is the adjusted price change, so it excludes the gap. Financing notional uses the
    real price.
  - A roll window runs from the first day w leaves 0 until the pair is complete (w reaches 1, or
    A expires). Its whole gap is the sum removed over the window.
  - Checked against EIA (G1). If the method is still unclear, the estimated weights are used
    anyway and this is disclosed.
- **CHANGE THRESHOLD (user, verbatim):** "GO uses one roll treatment -> GO must also hold with
  each roll's whole gap placed on the first day, and on the last day, of its roll window, reason:
  Fusion's roll method is not confirmed".
- **Financing may already include roll cost** at Fusion. It is not counted twice. This is listed
  as a cost blocker until Fusion answers.
- **Until the key exists**, the roll code is built and tested on synthetic data only.
- **The holdout will need the same roll data** (2025-01 to 2026-11). That is a blocker for
  opening the holdout, not for unblinding.

**H5. Account size (counts only; no rule or risk setting changes).**
- **The official verdict is in research mode.** §4b reads: "Measured in research mode (exactly
  0.5% risk per trade at the initial stop, fractional sizing)". Realistic mode is reported (D5).
- **Accounts tested:** A$5k, 10k, 20k, 30k, 50k, 75k and 100k.
  - For 2013–16, 2017–20 and 2021–24, and with ATRs and prices at the end of 2024.
  - Measure: the share of each market's research-mode trades whose 0.5% risk at that account
    is below the minimum lot.
  - **Minimum account** = the smallest tested size at which no market exceeds 25% in any of
    these four checks.
- A GO applies only at or above that minimum account size (recorded in `docs/GO_NO_GO.md`).

## Addendum I (2026-12-24): rulings after the second gate review

Recorded on the user's instruction **before any code change**. No Study 2 performance figure
exists or may be produced.

**I1. No Databento; energy test period shortened.**
- Databento needs a card, and nothing in this project may cost real money without the user's
  explicit approval. The Databento code stays **disabled**: a config switch that is off, and
  `fetch` refuses while it is off.
- **CHANGE THRESHOLD (user, verbatim):** "XTIUSD and XNGUSD test period to 2024-12-31 -> to 5
  April 2024, reason: no free contract prices after that date".
- No new oil or gas entries after 2024-04-05. Open oil and gas positions close at the last close
  on or before that date, with full exit costs (as H1).
- Counts are rerun and checked against the 300 total and 20 per-market minimums.
- H4's daily-weight method is **withdrawn**: no daily weights are fitted. The 14:30 settlement
  vs 17:00 close timing noise would otherwise be removed as if it were roll gap.

**I2. Rolls from EIA (contracts 1 and 2), for XTIUSD and XNGUSD.**
- **Window per roll.** Each G1-classifiable roll (|gap| ≥ 0.5 ATR; jump, blend or unclear)
  gets a window. It starts on the first day Fusion's weight w = (Fusion − C1) / (C2 − C1)
  exceeds 0.25 and ends on the first day w ≥ 0.75. Both are measured in business days before
  that roll's expiry (expiry rules as in G1/E3).
- **Window used** for each market and year: the median start and median end of that year's
  classifiable rolls. With fewer than 4 classifiable rolls in a year, that market's all-years
  median is used. **Gas up to 2012 keeps its expiry-day jump** (window = the expiry day).
- **Removal.** Each roll is spread evenly across its window. Each Fusion day in the window
  removes 1/n × that day's C2 − C1 gap (EIA settlements). The adjusted series is the additive
  back-adjustment; signals, ATR and stops use it; P&L excludes the gap; financing uses the real
  price.
- **Stress versions (H4 CHANGE THRESHOLD):** the same windows, with each roll's whole removed
  amount on the window's first day, or on its last day.
- **Report:** the windows, and the total removed per year in ATR against the raw gaps (C2 − C1
  on the window's last day, in ATR). Any market-year where they differ by more than 10% is shown
  to the user.

**I3. Criterion 7 direction: the frozen text wins.**
- The official benchmark is **50/50 random direction**. The earlier ruling is withdrawn.
- A filter-direction version is also built. It is labelled **information only** and has no
  effect on the verdict.

**I4. Criterion 7 entry counts: option (b).**
- On each flat eligible day, the entry chance is the entries still needed ÷ the estimated flat
  eligible days left.
  - The estimate is the eligible days left × the market's flat share. The flat share is
    calibrated on counts only (pilot random runs, no performance).
  - A cap-blocked entry still counts as needed.
- The validity rule (each market within 2 trades, total within 5%) and the 10% replacement limit
  are unchanged.
- **Evenness:** show that entries are spread evenly across the four 3-year periods.
- **If over 10% are still replaced:** widen the per-market tolerance to 4 trades, keeping 5% in
  total. If that also fails, stop.

**I5. Error-catching tests.**
- **The second round is recorded as a MISS: 28 of 38 = 74%, below the 90% bar.** (The 18-of-20
  target used in the build record was wrong.) Fixing known misses does not show that new errors
  would be caught.
- **A fresh blind round** of at least 20 new errors, weighted towards the areas missed last time
  (session-open timing, FX conversion and mark-to-market, criteria internals, contract-price
  lookup, random-entry eligibility, thresholds), must catch **≥ 90% before any fixes**.
- If it fails: fix, then run one more fresh round. If that fails, stop.

**I6. Account size.** A$50,000 is accepted. It rests on end-2024 prices, so it is rechecked
before any demo or live stage.

## Addendum J (2026-12-24): rulings after the I5 stop

Recorded on the user's instruction **before any code change**. **All misses stay on record**
(BUILD.md: rounds two to four of the blind error-planting). No Study 2 performance figure exists
or may be produced.

**J1. Equity dating.**
- First confirm the reviewer's suspected bug with a failing test, then fix it.
- **Rule:** a bar closing at exactly 17:00 New York belongs to the trading day ending then.
- **Checks:**
  - whether Friday closes land on Saturday;
  - whether gold and FX are a day out from the indices;
  - every use of dates: daily Sharpe, day count, years, sub-periods, best year, sealed
    outputs and the holdout guard.
- Report whether Study 1 shares this code. **Nothing in Study 1 changes.**

**J2. Criterion 7.**
- **CHANGE THRESHOLD (user, verbatim):** "replace runs outside the entry-count tolerance, stop
  above 10% -> keep all 1,000 runs with no replacement, and the strategy must beat the 95th
  percentile of both (a) all runs and (b) only the runs within 4 trades per market and 5% in
  total, reason: the shared equity cap causes the shortfall, and replacing runs selects for
  unusual ones".
- The median run's total must be within 5% of the strategy's total trades; if not, stop.
- Report the spread of counts.
- I3 (random 50/50 official; filter information only) and I4 (option b sampling, counts-only
  calibration) stand.

**J3. Code verification.** The I5 stop is lifted for one different kind of check, not another
patch round.
- **(a) Direct tests** for the FX loader, including timestamps, and for the areas missed in
  round four.
- **(b) Independent build.** A fresh agent writes its own version of everything after the
  trade list:
  - fills, FX, financing, rolls, daily equity and sizing;
  - all 8 criteria and the random-run rules.

  It is given the pre-registration, its addenda and the input formats, but **not** the
  engine or validation code or the tests.
- **(c) Comparison** of both versions on at least 20 varied synthetic datasets. They must
  include price gaps, holidays, daylight-saving changes, FX moves, financing, rolls and full
  caps.
  - **Match:** money to the cent, statistics to 6 decimal places, pass or fail exactly.
  - Every mismatch is explained and settled from the frozen text. **If the text is silent,
    stop and ask the user.**
- **(d) Blind plants.** gate-reviewer plants at least 30 fresh errors, blind.
  - An error counts as caught if the tests **or** the comparison detect it.
  - **At least 90%** must be caught.
  - The reviewer, not the builder, lists any plant that changes no output, and those are
    reported separately.
- **(e) Freeze.** If (d) passes, the code is frozen and its hash recorded. Any later change
  means rerunning (c).
- **If (d) fails, stop. No patching.** Report which parts of the code could be made simpler.

**J4. Rolls.**
- The I2 differences above 10% are **accepted**: a gradual roll earns the gap on each day of
  its window, not just the last one.
- **Oil only (CHANGE THRESHOLD, user, verbatim):** "oil stress versions at the first and last
  day of the 17 to 9 day window -> at 17 business days before expiry and at the last trading
  day before expiry, reason: the measured window rests on few rolls".
  - Reading: the early version puts the roll on the business day 17 business days before
    expiry. The late version puts it on the business day before the expiry day. On that day,
    the whole gap removed is that day's C2 − C1.
- **Exception, May 2020 contract (expiry 2020-04-21):** the late version uses the last day
  before DATA.md shows Fusion following June.
  - DATA.md E4 shows Fusion on the June contract from 2020-04-15, the first row of its table,
    so the late day is **2020-04-14**.
  - Fusion never showed the −37.63 price, so that gap must not enter the test.
- XNGUSD stress versions are unchanged (I2: same windows).

## Addendum K (2026-12-24): rulings on the six text-silent points (J3c), J1 late closes

The user's rulings, recorded before any code change. No Study 2 performance result may be
produced. Where a ruling left a detail open, the detail below is the user's choice from the S1–S6
questions, named as such. These are the rules both versions (engine and independent) follow.

**K1. Account mechanics (S1–S5).**
- **Financing (S1):** charged nightly, at each rollover in B3 (the end of server day d, 17:00 NY,
  Monday–Friday, the triple weekday counting 3).
  - Amount = signed annual rate / 365 × weight × real price × lots × contract size × AUD rate.
  - The real price is that night's real close: the close of the market's latest bar with a
    trading date on or before d, minus its roll offset.
  - The AUD rate is the latest rate stamped at or before the rollover.
  - Booked into cash at the rollover.
- **FX for fills (S2):** price P&L converts at the latest rate stamped at or before the exit
  fill. An end-of-test exit converts at its close time. Sizing is unchanged: the stop distance
  converts at the latest rate at or before the signal close.
- **Commission (S3):** half the round-turn commission is paid at each fill.
- **Marking (S4, engine):**
  - Each open position is marked at its own market's closes only, at that close's AUD rate.
  - A new position counts from its first close. Until then its mark is zero, though the
    entry's half commission is already in cash.
- **Same instant (S5):** at one instant, all closes are processed first. That covers marks,
  stop triggers, end-of-test exits and the financing booked at that instant. Then entry
  decisions run in priority order (the cap order is unchanged). Then opens fill (H1).
  - Sizing on current equity uses cash plus every mark after all closes at that instant.
  - An end-of-test exit at that instant frees cap room for decisions at that instant (H1: "at
    or after that time").

**K2. Daily series and statistics (S6; follows A3 everywhere).**
- **Day of each amount (also J1 late closes, K3):**
  - A change in a position's mark, or an end-of-test exit, at a bar's close belongs to that
    bar's own trading date (`day`). This holds even when the bar really closed at 00:00 UTC
    the next day.
  - A fill at a bar's open belongs to that bar's trading date. For an exit fill the amount is
    the realised P&L minus the half commission, less the position's last mark.
  - Financing for the rollover ending server day d belongs to d.
  - This dating is for daily returns only. Signals, exits, fills, sizing and cap timing still
    use the real close and open times.
- **Daily series:**
  - It runs from the first trading day of the test to the last bar date of the test. The test
    starts on the study's `test_start` (2013-01-01); for synthetic data, the earliest first
    entry day.
  - It contains every trading date of any market in that range, plus any other date that
    carries an amount, so no day with P&L is dropped. Flat days are zero.
  - Equity(d) = start equity + every amount dated on or before d.
  - The return on a day = Equity(d) / Equity(previous day in the series) − 1. The first day uses
    the start equity, and no placeholder return is added before the first day.
  - Daily P&L sums to total trade P&L to the cent.
- **Annualisation:** k = number of daily returns / years. "Years" is the length of the test
  period: 12 for 2013–2024, and `years` for synthetic data.
  - Sharpe = mean / standard deviation (ddof 1) × √k, used in criterion 2, criterion 5 and the
    tripwire.
  - **Disclosed:** with about 260 trading dates a year this gives a Sharpe about 1.6% higher
    than using 252.
- **DSR and the A3 interval:**
  - T = the number of daily returns.
  - Moments are sample (bias-corrected) moments: skewness G1, and kurtosis = excess G2 + 3
    (non-excess). These are the values pandas `Series.skew()` and `Series.kurt() + 3` give.
  - The trial-Sharpe variance (ddof 1, 0.15² floor) is unchanged. The annual-to-daily
    conversion uses k.
- **Sub-periods (criterion 8):** return = Equity(last day in the period) / Equity(the day
  before the period's first day in the series, or start equity) − 1. A period with no day
  reports NaN and fails.
- **Best year:** a year's P&L = Equity(its last day) − Equity(the last day before it, or start
  equity).

**K3. J1 late closes.** For daily returns, a bar's P&L belongs to its own trading day (K2).
- This removes the one-day lag of US500 and HK50 to 2018-03-09, XTIUSD to 2013-04-19 and XNGUSD
  to 2014-05-09.
- **Reason (user):** the lag puts those markets a day out from the others, which can understate
  portfolio volatility and flatter the Sharpe.
- The count of market-days that move is reported in BUILD.md, and a test covers it.

**K4. J4 May 2020 oil: user line held, facts corrected.** The user wrote:
> CHANGE THRESHOLD: late roll date 2020-04-14 -> 2020-04-07, reason: EIA prices show Fusion
> already closer to the June contract from 2020-04-08, so a later date removes a gap Fusion
> never had
- The reason rests on a wrong statement by the builder, who had printed EIA only from 04-08.
- EIA shows Fusion's close nearer the June contract on 2020-04-01 and continuously from
  2020-04-03 (`DATA.md` E4, corrected). So 2020-04-07 would also remove a gap Fusion never had.
- **Not applied.** The late day stays 2020-04-14 until the user re-rules. It is a config value
  (`rolls.yaml`), outside the code hash.

**K5. Independent build.** Its agent saw recent commit titles in its git status. Accepted and
stays disclosed.

**K6. Procedure.**
1. Apply K1–K3 to both versions separately. The independent version is updated from this text,
   not from the engine.
2. Rerun all 24 datasets, plus at least 6 new ones with 00:00 UTC closes, holidays with stale FX
   rates, and several markets closing at once.
3. A new silent point that changes no official output takes the independent version's choice
   and is recorded. One that changes an official output stops the work for a ruling.
4. After a full match, run J3(d): at least 30 fresh blind errors, at least 90% caught. If it
   fails, stop without patching.
5. If it passes, run J3(e): freeze the code and record its hash. Cost values stay in config,
   outside the hash. Any later code change means rerunning J3(c).

## Addendum L (2026-12-24): rulings after J3 (accepted)

The user accepted J3. These rulings were recorded before anything was run. The frozen code
(`verify/FREEZE.md`) must not change, and no Study 2 performance result may be produced.

**L1. May 2020 oil, late stress version.** The user wrote:
> CHANGE THRESHOLD: late roll date 2020-04-14 -> 2020-04-08, reason: the frozen window rule (I2)
> ends a roll on the first day Fusion's weight reaches 0.75, and DATA.md gives 0.7504 on
> 2020-04-08
- "Nearer June" is only a 50% test, so 2020-04-02 is too early: w that day is about 0.16.
- **Verified before recording** from the DATA.md "E4 extension" table, w = (Fusion − CL1) /
  (CL2 − CL1):

  | day | 03-31 | 04-01 | 04-02 | 04-03 | 04-06 | 04-07 | 04-08 | 04-09 | 04-13 | 04-14 |
  |---|---|---|---|---|---|---|---|---|---|---|
  | w | 0.271 | 0.591 | 0.163 | 0.585 | 0.580 | 0.654 | **0.7504** | 0.676 | 0.7455 | 0.842 |

  2020-04-08 is the first day with w ≥ 0.75, and w on 2020-04-02 is 0.163. Both figures match.
- **Disclosures:**
  - 0.7504 is a narrow pass, 0.0004 above the line.
  - w falls back below 0.75 on 04-09 (0.676) and 04-13 (0.7455), and reaches it again on 04-14.
  - EIA settles at 14:30 NY, but Fusion closes at 17:00 NY, so each w compares prices 2.5 hours
    apart. In a fast market that alone can move w across 0.75.
- **Config change only:** `config/studies/s2/rolls.yaml`, oil_stress.late_override
  "2020-04-21" becomes "2020-04-08". The config is outside the code hash. This replaces the K4
  hold.

**L2. Tests for the J3(d) misses (tests only, outside the hash).**
- One test pins criterion 7's percentile method, with a case near enough to the 95th percentile
  to catch plant #30.
- One test pins the price used for the at-mid gross P&L, to catch plant #16.
- Both plants are re-planted and must be caught.
- If either test shows the frozen code is wrong, stop and show the user.

**L3. GO coverage.** At least two synthetic datasets that reach GO = True, plus one that fails
only a single criterion. Both versions are compared on them.

**L4. Fusion readiness.** Check, with fake values only, that the frozen code can take each
plausible Fusion answer through config alone. The answers covered: commission per side, per
round turn or as a percentage; swaps in points or as an annual percentage; swap rates that change
over time; a benchmark rate plus a markup; triple-swap days by market; dividends by ex-date for
longs and shorts; roll costs inside or outside the swap. Anything that would need a code change
is listed, not changed.

**L5. Checks.** The code hash still prints MATCH. The spread logger is running, with its last
entry time.

## Addendum M (2026-12-24): costs, financing rule, unblind script (code reopened once)

The user wrote: "Approved: reopen the frozen code once for costs and the unblind script. Commit
the rules as an addendum first. No Study 2 performance result may be produced, and real data
stays counts only." These rules are recorded before any code change. Strategy rules, criteria
and thresholds are unchanged.

**M1. Spread logger autostart.**
- A scheduled task at logon starts MT5 and the Study 2 logger, and restarts either if it stops.
  Only one logger may run at a time (a single-instance lock).
- No password is stored, and automatic Windows sign-in is not turned on. The task runs only
  while the user is logged on.
- The current logger keeps running until the replacement is ready. Test: kill the logger once
  and confirm it restarts; the user tests a full reboot.
- The logger writes a heartbeat file. One read-only command shows the last entry, the symbols
  covered and the uptime gaps (no rows for more than 60 s, B9) since 2027-01-04.

**M2. Cost model, loaded from `config/studies/s2/costs.yaml` (outside the code hash).**
Notation: at a fill on bar i, P = the fill price on the real (unadjusted) series (adjusted fill
price − that bar's roll offset); L = lots; CS = contract size; X = AUD per unit of the quote
currency at the fill time (K1/S2). At a rollover ending server day d (B3/K1): w = 1, or 3 on
the market's triple weekday; R = the real close of the market's latest bar dated ≤ d; X = AUD
per quote unit at the rollover. A position is charged at a rollover exactly as under K1 (entry
day ≤ d < exit-fill day). All amounts are signed in AUD (negative = paid) and booked to cash
and the K2 daily ledger on day d (rollovers) or the fill bar's day (fills).
- **(a) Loader.** It rejects: an unknown key at any level; a missing key; a market other than
  the 10, or one of them missing; a placeholder value (null, NaN, ±inf, or text such as
  "PENDING", "TBD", "TODO", "PLACEHOLDER" where a number or date is required); a dated table
  that is unsorted, has a repeated date, or whose first date is after 2013-01-01; an ex-date on
  a Saturday or Sunday; a benchmark series that is missing or does not cover 2013-01-01 to
  2024-12-31. Every value carries a `source` tag (Fusion reply with date, fetched URL with date,
  or the logger window).
- **(b) Commission,** per market, one of:
  - `per_lot`: V AUD per lot, quoted `per: side` or `per: round_turn`. Each fill pays L × V
    (side) or L × V / 2 (round turn).
  - `pct_notional`: rate q (a fraction), `per: side` or `per: round_turn`. Each fill pays
    q_side × P × L × CS × X, with q_side = q or q / 2.
  - The trade's commission = entry part + exit part. Stress × k multiplies V and q by k.
- **(c) Financing** at each charged rollover, per market, one of:
  - `annual_pct`: signed annual rates s_long(d), s_short(d) from dated tables; day basis B
    (360 or 365). Amount = s(d) / B × w × R × L × CS × X.
  - `points`: signed swap points p_long(d), p_short(d) from dated tables. Amount = p(d) × point
    × w × L × CS × X.
  - `benchmark`: see M3. Rate_long = −(b(d) + m_L(d)); rate_short = b(d) − m_S(d); if
    `short_credit: false`, rate_short = min(rate_short, 0). Amount = rate / B × w × R × L × CS × X.
  - Dated tables are step functions: the row with the latest `from` ≤ d applies.
  - Stress × k: `annual_pct` and `points` subtract (k − 1) × the side's configured markup from
    the signed value; `benchmark` multiplies m_L and m_S by k (the short floor is applied after).
- **(d) Rates that change over time:** every financing value, markup and yield may be a dated
  table, and benchmark histories are daily series (M3).
- **(e) Dividends** at each charged rollover, per market, one of:
  - `none`.
  - `ex_date`: a list of (ex-date, amount in price units). The amount is booked at the rollover
    ending the last weekday before the ex-date (the position held through that rollover).
    Long: + share_long × amount × L × CS × X; short: − share_short × amount × L × CS × X.
  - `annual_yield`: dated yield y(d), day basis B. Amount = y(d) / B × w × R × L × CS × X,
    × share_long for longs (credit), × −share_short for shorts (charge).
  - Dividends are not stressed.
- **Trade record:** net = gross + financing + dividends − commission; R = net / initial risk.
- **(f) per-roll fee and (g) non-AUD commission currency are not built** unless Fusion's
  answers need them.
- **Spreads:** each market's spread is either a number of points or `logger_p90`: the p90 of
  the logged spread (ask − bid, in points) in the first hour after that market's session open
  (B2 hour, NY time), over the B9 window (the 4 weeks from 2027-01-04, Monday to Friday).
- The outdated docstring naming 2020-04-14 (`eia_rolls.py`) is corrected to 2020-04-08 (L1).

**M3. Index financing rule (set before any result).**
- Index financing (US500, EUSTX50, HK50, JPN225) uses each day's historical benchmark ± Fusion's
  markup, never today's rate for every year. b(d) = the latest benchmark fixing dated on or
  before the rollover day d, as an annual fraction.
- If Fusion gives only current swap rates: m_L = −s_long,now − b_now and m_S = b_now − s_short,now,
  with s as signed annual fractions. A swap given in points is converted first:
  s = points × point × B / price_now. b_now, price_now and the date are config values with sources.
- Benchmarks (free, official, to 2024-12-31): USD for US500, EUR for EUSTX50, HKD for HK50, JPY
  for JPN225. Each is stored with its URL and fetch date. **If a series has a gap or was
  replaced, the proposed join is shown to the user, and the series is not used for a verdict
  until the user accepts the join.**

**M4. Unblind script.**
- It refuses unless all of these hold:
  - the code hash matches `verify/FREEZE.md`;
  - no cost item is pending (`cost_model_blockers` empty), and the cost config passes the loader;
  - the spread window is complete: the current UTC time is after 2027-01-31, and every weekday
    from 2027-01-04 to 2027-01-29 has a log file;
  - the user types `UNBLIND STUDY 2` at the script's own prompt, in an interactive console (no
    piped input, no argument; a non-interactive run is refused, so only the user can run it);
  - `blind: false` in `study.yaml` (the existing guard; only the user flips it).
- One run gives the whole verdict:
  - all 8 criteria with tripwires;
  - E1 without HK50 (a rerun without HK50);
  - both roll stress versions (XTIUSD/XNGUSD first-day and last-day), each judged on all 8
    criteria and E1 with its own stress and random runs;
  - both random-run comparisons (J2: all 1,000 runs and the within-tolerance runs, and the
    median-count check);
  - the primary DSR (N = Study 2's variants 1–3, variance floor 0.15²) and the strict DSR
    (every distinct variant in the experiment log), reported next to it;
  - the information-only items (§4b reported list, A3, A4, ×2.0 stress, I3 filter-direction
    random runs, the two sensitivity neighbours, benchmarks, realistic mode at A$5k and A$50k).
- Research mode sizes on current equity (K1).
- It saves the inputs (config copies and data hashes), the code hash and the full output to
  `studies/s2_daily/runs/unblind_<UTC time>/` before printing anything.
- It is tested on synthetic data only, and every refusal is tested.

**M5. Verification.**
- The independent version is updated from this addendum's text only.
- Rerun all 33 datasets, plus new ones for each cost format, changing rates and dividends.
- gate-reviewer then plants at least 20 fresh blind errors in the new code; at least 90% must be
  caught.
- If it passes, a new hash and tag are recorded, and the old ones are kept. If it fails, stop
  without patching.

**M6. 2025–26 roll data:** no purchase. It stays a holdout blocker until Fusion replies.

## Addendum N (2026-12-24): rulings after M5 (benchmark joins, finite costs, reports)

The user's rulings, recorded before anything is changed. The frozen code (`s2-code-freeze-m`,
hash `c480d17f...dd9e`) does not change, and no Study 2 performance result is produced.

- **N1. EUR benchmark (approved).** EONIA − 0.085 before 2019-10-01, €STR from 2019-10-01 on.
  Disclosure: the exact match of EONIA − €STR = 0.085 on the 579 common days is by
  construction, because from 2019-10-01 EONIA was defined as €STR + 0.085. Values before
  2019-10-01 are an approximation of €STR.
- **N2. JPY benchmark (approved for this one gap only).** The loader is not changed. The
  missing days of the 2019 Golden Week gap (2019-04-26 → 2019-05-07) are written into the
  joined file at the last published rate, each marked as filled, with the reason. The EUR join
  is done in the file too. If either cannot work without a code change, stop and tell the user.
- **N3. Finite and sensible costs.** A check outside the hash verifies that every value in the
  real cost config is finite and within a sensible range (ranges proposed by the builder and
  approved by the user). It must pass before the user is asked to flip `blind`. The missing
  test for infinite values (M5 plant #20) is added and marked as a known gap.
- **N4. The six independent-build questions (M-1..M-6)** are listed with what each version
  does, whether each could change an official result with real Fusion costs, and a
  recommendation. Nothing is changed; the user rules before any real cost goes in.
- **N5. Spread window** completeness as the unblind script applies it is reported, including
  missed days, partial days and the 2027-01-18 US holiday. Report only.
- **N6. A one-page form for Fusion's reply:** each of the 11 items, the config field it fills
  and the format needed.

## Addendum O (2026-12-24): rulings on joins, ranges, past-year financing, spread window

The user's rulings, recorded before anything is changed. The frozen code (`s2-code-freeze-m`,
hash `c480d17f...dd9e`) does not change, and no Study 2 performance result is produced.

- **O1. EUR and JPY joins: option (a).** The loaded files hold only `date,rate_pct`; side files
  mark each EUR row's source (EONIA − 0.085 / €STR) and each filled JPY day (last published
  rate, with the reason); a check outside the hash confirms the loaded files and the side files
  agree.
- **O2. Ranges (N3) approved, except:**
  - slippage must equal exactly 1 spread per side (the frozen value; the ×1.5 stress is applied
    separately);
  - XTIUSD and XNGUSD swaps: −100 % to +100 % a year (the demo XTIUSD long swap of +25.78
    points may already exceed +10 %; its point size is checked);
  - XNGUSD and XAGUSD spreads: up to 2 % of price;
  - a value outside a range goes to the user for review; it is never adjusted to fit.
- **O3. M-1..M-6:** the builder's recommendations are accepted. M-2: if Fusion's markup changed
  over time and cannot be loaded as dated values, the largest markup is used.
- **O4. Financing for past years (set before any result).** Fusion's own dated swap history is
  used where it exists. Otherwise:
  - markup = −(long swap + short swap) / 2 in annual percent, from the same date, unless Fusion
    states the markup;
  - XAUUSD, XAGUSD: the historical USD benchmark ± markup;
  - USDJPY, AUDJPY: the historical interest-rate difference between the two currencies
    ± markup; the official AUD overnight rate history to 2024-12-31 is fetched with URL and
    date;
  - XTIUSD, XNGUSD: if the swap includes the roll cost, the markup only, charged to longs and
    shorts (the roll gap is already out of P&L); if it does not, the USD benchmark ± markup.
  - Each case is shown with fake values to load through config alone, with the long and short
    signs right. If any case needs a code change, stop and tell the user.
- **O5. January spread window.** A check outside the hash counts valid opening hours per
  market, including the Sunday files. An opening hour is valid with at least 80 % of its
  expected samples. Each market needs at least 18 valid opening hours. If a market falls short,
  or a full weekday is lost, the window is extended by the missing weekdays; it is never
  shortened and gaps are never filled. Whether the end date can move through config is
  reported; if it needs code, the smallest change is described but not made (used only if a
  day is actually lost). The running count is added to `spread-status` or a separate read-only
  command.
- **O6. Fusion form:** item 12 added: swaps for all 10 markets, with the units for each.

## Addendum P (2026-12-24): rulings on the swap log, conversions, markups, FX differences

The user's rulings, recorded before anything is changed. The frozen code (`s2-code-freeze-m`,
hash `c480d17f...dd9e`) does not change, and no Study 2 performance result is produced.

- **P1. Daily swap log (outside the hash, read only).** Reason: the XTIUSD demo long swap went
  from +25.78 to +5.83 points in five days, so a single reading is not reliable. Once each
  weekday: swap long, swap short, swap mode, triple-swap day, bid, ask and time for all 10
  symbols from MT5. Started now, added to the autostart, last entry shown in `spread-status`;
  the spread logger is not interrupted. If Fusion confirms that demo swaps match live but gives
  no history, the **median markup across the logged days from 2027-01-04** is used, not one
  day. If live is more expensive, live is used.
- **P2. Swap conversion.** Points are converted with the price at the time the swap was read,
  never an April 2024 price, using only that single quote and no price history from the
  holdout. Any markup above 10 % a year goes to the user before use. Real costs are charged in
  full; gas is not dropped because of them.
- **P3. Markups.** M3 is kept for the indices and **replaces the O4 symmetric formula for
  XAUUSD, XAGUSD, USDJPY and AUDJPY**: long and short markups are worked out separately against
  the benchmark on the same date (m_L = -s_L - b, m_S = b - s_S; for FX, b = the quote - base
  rate difference). A negative markup is set to 0. The symmetric formula is used only for
  XTIUSD and XNGUSD when the swap includes the roll cost.
- **P4. FX rate-difference range:** -7 % to +1 %. A test shows that a file with the sign
  flipped fails.
- **P5. FX basis.** USD fixings are converted from a 360-day to a 365-day basis (x 365/360) in
  the rate-difference files before subtracting; the difference is then used with basis 365.
  Recorded in the side files. Metals keep the USD 360-day basis.
- **P6. Spread window.** The builder's reading of the O5 extension rule is confirmed. The small
  code change (window dates from config, files counted against the extended window) is approved
  **only if** a weekday is lost or a market falls below 18 valid hours. It then needs the full
  M5 rerun and must happen before unblinding.

## Addendum Q (2026-12-25, after Fusion's replies; user's rulings, verbatim)

Recorded before any fetch, file or test for it. The frozen code doesn't change and no Study 2
performance result is produced.

- **Q1.** "Record both replies verbatim in the COSTS.md log, received 2026-12-25, and match them
  to items 1-12. Don't remove any blocker yourself. List which ones I can remove."
- **Q2 (commission).** "A$4.50 per lot round turn (A$2.25 per side) on XAUUSD, XAGUSD, USDJPY and
  AUDJPY. None on indices or energy."
- **Q3 (spreads).** "demo may be tighter than live. Use the larger of the logged p90 and Fusion's
  published average for each symbol (https://fusionmarkets.com/Trading/Trading-conditions, check
  the units). For USDJPY and AUDJPY, also take Study 1's conservative FX model if it's larger.
  Confirm config alone can do this."
- **Q4 (swaps).** "the M3 structure stands. Fusion's ASIC PDS (Feb 2024) describes index financing
  as benchmark plus mark-up for longs and benchmark less mark-down for shorts. Fetch the PDS and
  the Financial Services Guide yourself, record URLs and dates, and tell me if either contradicts
  our rules. Demo matching live is still unconfirmed, so mark the swap values provisional."
- **Q5 (energy swaps and the roll cost).** "Fusion says there is no separate price adjustment,
  which suggests they do, but didn't confirm it. Test it without waiting:
  - On each logged weekday from 4 January, record the front two WTI and Henry Hub contract prices
    from a free public source, by normal means.
  - Implied roll per year = (short swap - long swap) / 2. Compare it with the annualised gap
    between the two contracts.
  - It counts as included if the sign matches on at least 80% of days and the median is within a
    factor of 2, separately for each market.
  - If it fails, or there's no free source, stop on this item and show me. A direct answer from
    Fusion overrides the test."
- **Q6 (dividends).** "longs credited, shorts debited, in cash.
  - Find free, reputable yearly dividend yields for US500, EUSTX50, HK50 and JPN225, 2013-2024,
    with URLs and dates. Show me the table before it goes in the config.
  - Shorts pay 100%. Longs receive 70% unless Fusion confirms they get the full amount. This is
    deliberately harsh, to allow for tax."
- **Q7 (price history).** "Fusion gave no source for pre-2020 data and didn't explain the HK50 or
  JPN225 questions. Our cross-checks stand. Disclose it in the verdict."
- **Q8 (stops).** "gaps fill at the next available price, which matches our assumption. Hours,
  triple days and margin come from the MT5 specification."

## Addendum R (2026-12-25, after Fusion's third reply; user's rulings, verbatim)

Recorded before any change for it. The frozen code doesn't change and no Study 2 performance
result is produced.

- **R1.** "Record Fusion's third reply (received 2026-12-25) in the COSTS.md log:
  - Demo swap rates may not be identical to live. They recommend using the live account's rates.
  - XNGUSD pricing, and whether the energy swaps include the contract price difference: being
    checked with their team.
  - Whether index longs receive the same dividend as shorts pay: being checked with their team."
- **R2 (blockers).** "I approve removing 1, 4, 7, 8, 9 and 10. Make that edit. Keep 2, 3, 5, 6
  and 11. Add one for item 12, and test that it blocks unblinding."
- **R3 (demo and live swaps).** "I'll supply readings from Fusion's public swap calculator on 28
  December, 4 January and 1 February. Compare each with the demo swap closest in time. For each
  market and side, if live costs more, add the median difference to the cost. If live costs less,
  change nothing. Items 3 and 12 stay provisional until all three readings are in."
- **R4 (index financing).** "use the 360-day basis for all four indices. Disclose that Fusion can
  set the rate itself, so past markups are estimates."
- **R5 (AUDJPY spread floor).** "35.0 points approved. The larger-of rule still applies. Record
  how it was built."
- **R6 (dividend yields).** "table approved, with these changes for estimated figures:
  - HK50 shorts pay 120%, because the 2013-2020 yields may be too low.
  - EUSTX50 shorts pay 110%, because most years are estimates.
  - US500 and JPN225 shorts pay 100%.
  - Longs receive 70% in all four, unless Fusion confirms otherwise.
  Disclose that dividends are spread evenly over the year, not paid on real ex-dates. Item 6 stays
  provisional until Fusion answers."
- **R7 (roll cost in energy swaps).** "no price collection for now. Wait for Fusion's answer.
  Without downloading anything new, tell me which two gas contracts you compared, when each
  expires, and which contract Fusion should have been pricing that day under our roll windows. If
  the pair was wrong, say so. Keep the gas mismatch on record even if Fusion says the roll cost is
  included. If there's no clear answer by 4 January, remind me and I'll decide on weekly manual
  prices."

## Changelog

- 2026-12-19: frozen on user approval (D1–D12), before any Study 2 data, code or backtest.
- 2026-12-23: Addendum A (reporting and process only) on the user's instruction, before any Study
  2 result. Study 2 guard config and tests added (`config/studies/s2/`, `tradealgo.studies`).
- 2026-12-24: Addendum B: stop rule and fill rule changed by the user's CHANGE THRESHOLD lines before any
  Study 2 result; financing, MFE/MAE, holdout and data-check rules; check thresholds fixed before
  any check ran; Clenow sources, ASIC caps and required DSR Sharpe recorded.
- 2026-12-24: data-repair rule R1 (Sunday-bar fold), user-approved after the first D1 check failed;
  recorded in `studies/s2_daily/DATA.md` before the rerun. No threshold changed.
- 2026-12-24: Addendum C: partial-bar verification and JPN225 start changed by the user's CHANGE
  THRESHOLD lines; real close times; bad-print detection; disclosures. Recorded before the rerun,
  the cross-check and the correlation check.
- 2026-12-24: Addendum D: AUDJPY independent source and the HK50 cross-check method changed by the
  user's CHANGE THRESHOLD lines; HistData index cleaning rule; STOXX check; disclosures. Recorded
  before these runs.
- 2026-12-24: Addendum E: HK50 must not carry a GO (stricter), cleaning limited to ETXEUR
  2018-12-17+, XNGUSD 5-day test, WTI April 2020, bad-print listing. Recorded before these runs.
- 2026-12-24: Addendum F: HK50 flagged-day test against official Hang Seng, AUDJPY kept, E5 count
  corrected, roll rule to be proposed, gate condition. Recorded before these runs.
- 2026-12-24: Addendum G: blind build rules; contract-roll measurement and actions; counts-only
  feasibility; independent rules check; placeholder costs. Recorded before measuring.
- 2026-12-24: Addendum H: gate-review fixes, criterion 7 (direction conflict stopped), tests,
  roll method and data (CHANGE THRESHOLD: GO must also hold with roll gaps on the first and last
  window day), account-size counts. Recorded before any code change.
- 2026-12-24: Addendum I: no Databento (disabled); XTIUSD/XNGUSD test period to 2024-04-05
  (CHANGE THRESHOLD); EIA roll windows; criterion 7 random 50/50 official, entry-count option (b);
  second test round recorded as a miss, fresh blind round; A$50k accepted. Recorded before code.
- 2026-12-24: Addendum J: equity dating fix (17:00 NY = that trading day); criterion 7 keeps all
  1,000 runs, beat p95 of all and of within-tolerance runs (CHANGE THRESHOLD); independent
  build + comparison + 30-plant round; oil stress at 17 bd / last day before expiry (CHANGE
  THRESHOLD), May 2020 late day 2020-04-14. Recorded before code.
- 2026-12-24: Addendum K: S1–S6 rulings (nightly financing; fill FX at the fill; half commission
  per fill; engine marking; closes before sizing; A3 statistics with observed k and actual T);
  daily P&L on each bar's own trading day (J1 late closes); J4 2020-04-07 line held (its reason
  was based on a wrong builder statement). Recorded before code.
- 2026-12-24: Addendum L: J3 accepted; May 2020 late roll 2020-04-14 -> 2020-04-08 (CHANGE
  THRESHOLD, verified against DATA.md: w = 0.7504, a narrow pass); tests for the misses #16 and
  #30; GO = True datasets; Fusion config readiness check. Recorded before running anything.
- 2026-12-24: Addendum M: code reopened once (user approval) for the cost loader (commission per
  lot / % notional; swaps annual % / points / benchmark + markup; dated rates; dividends by
  ex-date / yield), the index financing rule (historical benchmark ± markup) and the unblind
  script; logger autostart; verification rules. Recorded before any code change.
- 2026-12-24: Addendum N: rulings after M5 (EUR join approved with disclosure; JPY Golden Week
  fill in the joined file, loader unchanged; finite/range check outside the hash before the
  blind flip, plus the infinity test; reports on M-1..M-6, the spread window and a Fusion
  reply form). Recorded before any change.
- 2026-12-24: Addendum O: joins with side files; ranges (slippage exactly 1, energy swaps ±100 %,
  XNGUSD/XAGUSD spreads to 2 %, out-of-range values to the user); M-1..M-6 accepted (M-2 largest
  markup); past-year financing per market group; spread-window valid-hour check and extension
  rule; Fusion form item 12. Recorded before any change.
- 2026-12-24: Addendum P: daily swap log and median-markup rule; points converted at the quote
  read with the swap; separate long/short markups floored at 0 for metals and FX (O4 symmetric
  formula only for energy with the roll in the swap); FX difference range -7..+1 %; USD
  360 -> 365 in the difference files; conditional approval of the window change. Recorded
  before any change.
- 2026-12-25: Addendum Q: rulings on Fusion's replies (commission; spread = larger of p90 and
  published average, plus the Study 1 FX model; PDS/FSG check; energy roll-in-swap test and its
  pass rule; dividend shares 100 % short / 70 % long; price-history disclosure; stops). Recorded
  before any fetch or change.
- 2026-12-25: Addendum R: rulings on Fusion's third reply (blockers 1, 4, 7, 8, 9, 10 removed, item
  12 added; live swap readings on three dates, median extra cost added; indices on 360 days;
  AUDJPY floor 35.0 points; dividend yields approved with 120 % / 110 % short shares; energy roll
  prices not collected for now). Recorded before any change.
