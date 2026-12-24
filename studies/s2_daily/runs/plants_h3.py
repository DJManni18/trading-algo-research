"""Addenda H3/I5: re-plant the 22 errors of the first gate review (plus 5 for the H1 fixes) and
check that the Study 2 tests catch each one. Each plant is applied to a throwaway copy of
python/ and the Study 2 tests run against that copy; the repository is never modified.
Usage (from python/): ../.venv/Scripts/python ../studies/s2_daily/runs/plants_h3.py [ids...]
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

SRC = Path(__file__).resolve().parents[3] / "python"
RETIRED = {37: "over_limit withdrawn by J2"}
TESTS = ["tests/test_s2.py", "tests/test_s2_engine.py", "tests/test_s2_validation.py",
         "tests/test_s2_costs.py", "tests/test_s2_fx.py", "tests/test_s2_specs.py",
         "tests/test_s2_rolls.py", "tests/test_s2_eia_rolls.py"]
RE, ER, LD = ("tradealgo/s2/random_entries.py", "tradealgo/s2/eia_rolls.py",
              "tradealgo/s2/load.py")
E, V = "tradealgo/s2/engine.py", "tradealgo/s2/validation.py"

PLANTS = [  # (id, description, file, old, new); id 0 = unmodified baseline, must pass
    (0, "baseline (no plant)", E, "", ""),
    (1, "breakout uses the next close", E, "& (c >= hh)", "& (c.shift(-1) >= hh)"),
    (2, "trailing stop uses the entry-day ATR", E, 'a = pm["atr"][i]\n',
     'a = pm["atr"][p0["entry_idx"]]\n'),
    (3, "stop uses the previous day's ATR", E, 'a = pm["atr"][i]\n', 'a = pm["atr"][i - 1]\n'),
    (4, "pending entries ignored by the cap", E, "for d in (pos, pend):", "for d in (pos,):"),
    (5, "G4 fix reverted (fill at own close, rank order)", E,
     "events.sort()", "events.sort(key=lambda e: (e[0] if e[1] == 0 else "
     "prep[e[3]]['cu'][e[4]], e[2], -e[1]))"),
    (6, "FX uses the next rate", "tradealgo/s2/fx.py", 'side="right")) - 1',
     'side="right"))\n        p = min(p, len(ix) - 1)'),
    (7, "Sealed.open skips the guards", E, "        require_unblind_allowed(cfg)\n", ""),
    (8, "stress leaves commission unscaled", "tradealgo/s2/costs.py",
     '"commission_aud_rt": {m: v * k', '"commission_aud_rt": {m: v * 1'),
    (9, "placeholder costs accepted as real", "tradealgo/s2/costs.py",
     "    if costs.placeholder or any(", "    if False and any("),
    (10, "holdout rows returned", "tradealgo/s2/data.py",
     'return d[d["day"] < limit] if not holdout', 'return d if not holdout'),
    (11, "entry fills at the signal close", E,
     'px = pm["o"][i] + sp + costs.slippage_spreads * sp',
     'px = pm["c"][i - 1] + sp + costs.slippage_spreads * sp'),
    (12, "short exit skips the spread", E, "raw + sp + costs.slippage_spreads * sp",
     "raw + costs.slippage_spreads * sp"),
    (13, "short entry has no slippage", E, 'px = pm["o"][i] - costs.slippage_spreads * sp',
     'px = pm["o"][i]'),
    (14, "financing doubled", E, "fin = rate / 365.0 * nights * notional",
     "fin = 2 * rate / 365.0 * nights * notional"),
    (15, "fill FX taken at the fill bar's close (lookahead)", E,
     't_fill = pm["cu"][i - 1]', 't_fill = pm["cu"][i]'),
    (16, "criterion 7 uses the median", V, 'np.quantile(m["random_r"], 0.95)',
     'np.quantile(m["random_r"], 0.5)'),
    (17, "GO ignores E1", V, "all_8 and all(e1.values()) and", "all_8 and"),
    (18, "random direction always long", "tradealgo/s2/random_entries.py",
     "return int(self.rng.choice([-1, 1]))", "return 1"),
    (19, "criterion 1 drops the 20-per-market floor", V, " and min(tpm.values()) >= 20", ""),
    (20, "criterion 8 needs only 2 of 4 periods", V,
     'm["sub_period_returns"]) >= 3', 'm["sub_period_returns"]) >= 2'),
    (21, "MC drawdown uses the median instead of p95", V,
     '"dd_p95": float(np.quantile(dd, 0.95))', '"dd_p95": float(np.median(dd))'),
    (22, "bootstrap block 21 days instead of 63", V, "HOLDOUT_BLOCK = 63", "HOLDOUT_BLOCK = 21"),
    # H1 fixes
    (23, "H1 reverted: open 1 us after the previous close", E,
     "max(close_utc[i - 1] + AFTER, session_open[i])", "(close_utc[i - 1] + AFTER)"),
    (24, "H1 reverted: end-of-test close without costs", E,
     'trades.append(_close(p0, m, i, exit_fill(m, c, p0["dir"]), "END_OF_TEST",',
     'trades.append(_close(p0, m, i, c, "END_OF_TEST",'),
    (25, "H1 reverted: NaN risk ignored", E,
     "    if not (math.isfinite(lots) and lots > 0):", "    if lots <= 0:"),
    (26, "H1 reverted: reason code RISK_LIMIT", E, "ReasonCode.CLUSTER_CAP, limit=name",
     "ReasonCode.RISK_LIMIT, limit=name"),
    (27, "H1 reverted: 1-minute lookup", "tradealgo/s2/crosscheck.py",
     "searchsorted(pd.DatetimeIndex(t) - M1_BAR", "searchsorted(pd.DatetimeIndex(t)"),
    # second gate review: the reviewer's 10 missed plants, re-created, plus 2 fixes
    (28, "N4 exit needs a strict cross (< not <=)", E,
     "return close <= best - k * atr_now", "return close < best - k * atr_now"),
    (29, "N5 session open uses the earlier of two hours", "tradealgo/s2/timing.py",
     "h = max(open_hours_ny)", "h = min(open_hours_ny)"),
    (30, "N6 session open two calendar days back", "tradealgo/s2/timing.py",
     "dt.tz_localize(None) - pd.Timedelta(days=1)\n    return",
     "dt.tz_localize(None) - pd.Timedelta(days=2)\n    return"),
    (31, "N7 open allowed before the previous close", E,
     "max(close_utc[i - 1] + AFTER, session_open[i])", "session_open[i]"),
    (32, "N12 HKD converted as USD", "tradealgo/s2/fx.py",
     'return 1.0 / (self.rate("AUDUSD", t) * self.rate("USDHKD", t))',
     'return 1.0 / self.rate("AUDUSD", t)'),
    (33, "N14 mark-to-market at the entry FX rate", E,
     "\\\n                fx.aud_per(spec.quote_ccy, t)\n", '\\\n                p0["aud_entry"]\n'),
    (34, "N24 breadth sector expectancy uses the median", V,
     'sec = t.groupby("sector")["r"].mean()', 'sec = t.groupby("sector")["r"].median()'),
    (35, "N34 contract price from the nearest (possibly later) bar",
     "tradealgo/s2/databento_rolls.py", 'direction="backward"', 'direction="nearest"'),
    (36, "N36 random entries on neutral filter days", "tradealgo/s2/random_entries.py",
     "& (fd != 0)", ""),
    (38, "tripwires ignored by go_decision", V,
     " or (tripped and any(tripped.values()))", ""),
    (39, "roll window opens at w > 0.05, not when w leaves 0", "../config/studies/s2/rolls.yaml",
     "open_w: 0.0", "open_w: 0.05"),
    # third (fresh) blind round, Addendum I5: the reviewer's 21 misses, verbatim
    (40, "R3-4 audit lets 1 h of lookahead through", "tradealgo/s2/timing.py",
     "if v > t}", "if v > t + pd.Timedelta(hours=1)}"),
    (41, "R3-5 opens before closes at the same instant", E,
     "CLOSE_EV, OPEN_EV = 0, 1", "CLOSE_EV, OPEN_EV = 1, 0"),
    (42, "R3-10 FX audit keeps the earliest rate used", "tradealgo/s2/fx.py",
     "max(self.last_used, used)", "min(self.last_used, used)"),
    (43, "R3-11 mark-to-market at the last FX rate in the data", E,
     "\\\n                fx.aud_per(spec.quote_ccy, t)\n",
     '\\\n                fx.aud_per(spec.quote_ccy, pm["cu"][-1])\n'),
    (44, "R3-17 zero-expectancy markets count as positive", V,
     "int((mkt > 0).sum())", "int((mkt >= 0).sum())"),
    (45, "R3-22 edge halving scales R", V,
     "mc_trades(r - 0.5 * r.mean(), risk, **kw)", "mc_trades(r * 0.5, risk, **kw)"),
    (46, "R3-24 drawdown on weekly-sampled equity", V,
     '"max_dd": max_drawdown(eqd)', '"max_dd": max_drawdown(eqd.iloc[::5])'),
    (47, "R3-25 daily equity cut at NY midnight", V,
     "+ pd.Timedelta(hours=7)).normalize()", ").normalize()"),
    (48, "R3-30 calibration counts days after the last needed entry", RE,
     "if self.need[m] > 0:", "if True:"),
    (49, "R3-33 first entry day not eligible", RE,
     "ok = ((days >= md.first_entry_day)", "ok = ((days > md.first_entry_day)"),
    (50, "R3-37 window start at w >= 0.25", ER,
     'v > prm["w_start"]), None)', 'v >= prm["w_start"]), None)'),
    (51, "R3-38 backwardation unclassifiable", ER,
     'g.abs() >= prm["classify_gap_atr"]', 'g >= prm["classify_gap_atr"]'),
    (52, "R3-39 business days before expiry off by one", ER,
     "(bd.date > x) & (bd.date <= expiry)", "(bd.date >= x) & (bd.date <= expiry)"),
    (53, "R3-40 year median needs 5 rolls", ER,
     'if len(k) >= prm["min_rolls_per_year"]:', 'if len(k) > prm["min_rolls_per_year"]:'),
    (54, "R3-43 fractional medians rounded inward", ER,
     "s_i, e_i = int(np.ceil(s)), int(np.floor(e))",
     "s_i, e_i = int(np.floor(s)), int(np.ceil(e))"),
    (55, "R3-44 every window day removes the last day's gap", ER,
     "share = gap.loc[days] / n", "share = pd.Series(gap.loc[days[-1]] / n, index=days)"),
    (56, "R3-47 roll ATR includes today's bar", ER,
     'atr(f["high"], f["low"], f["close"], 100).shift(1)',
     'atr(f["high"], f["low"], f["close"], 100)'),
    (57, "R3-48 settlements back-filled", ER, 'd[["cl1", "cl2"]].ffill()',
     'd[["cl1", "cl2"]].bfill()'),
    (58, "R3-49 flag misses removed below raw", ER,
     'y["diff_pct"].abs() > tol', 'y["diff_pct"] > tol'),
    (59, "R3-51 energy end date excluded", LD,
     'b[b["day"] <= pd.Timestamp(strat.market_test_end[name]).date()]',
     'b[b["day"] < pd.Timestamp(strat.market_test_end[name]).date()]'),
    (60, "R3-52 roll stress variant ignored by the loader", LD,
     'er.removals(p["d"], p["exp"], p["table"], p["bd"], variant)',
     'er.removals(p["d"], p["exp"], p["table"], p["bd"])'),
    # final fresh round (I5) misses, verbatim; 141/142 targeted the replacement loop that J2
    # withdrew and are not re-planted
    (61, "R4-103 EIA join inner", ER, 'd = f.join(e, how="left")', 'd = f.join(e, how="inner")'),
    (62, "R4-115 FX rates stamped at 00:00 UTC", LD,
     'closes[p] = pd.Series(b["close"].to_numpy(), index=pd.DatetimeIndex(t))',
     'closes[p] = pd.Series(b["close"].to_numpy(), index=pd.DatetimeIndex('
     'pd.to_datetime(b["day"])).tz_localize("UTC"))'),
    (63, "R4-122 mark-to-market from the entry bid", E,
     'mtm[m] = (c - p0["entry_px"])', 'mtm[m] = (c - p0["entry_bid"])'),
    (64, "R4-123 sizing on cash only", E, "sizing_equity, cash + sum(mtm.values()), committed",
     "sizing_equity, cash, committed"),
    (65, "R4-125 MT5 weekday map in Python convention", E,
     'MT5_WEEKDAY = {1: "Mon", 2: "Tue", 3: "Wed", 4: "Thu", 5: "Fri"}',
     'MT5_WEEKDAY = {0: "Mon", 1: "Tue", 2: "Wed", 3: "Thu", 4: "Fri", 5: "Fri"}'),
    (66, "R4-130 lots rounded to nearest step", E, "math.floor(lots / spec.volume_step + 1e-9)",
     "round(lots / spec.volume_step)"),
    (67, "R4-132 ATR period from breakout", E, 'out["atr"] = atr(b["high"], b["low"], c, p.atr)',
     'out["atr"] = atr(b["high"], b["low"], c, p.breakout)'),
    (68, "R4-140 evenness by exit day", RE, 'period_counts(r.trade_dates["entry_day"])',
     'period_counts(r.trade_dates["exit_day"])'),
    (69, "R4-145 daily equity first value", V, ".groupby(idx).last()", ".groupby(idx).first()"),
    (70, "R4-149 excess kurtosis", V, "float(r.kurt() + 3.0)", "float(r.kurt())"),
    (71, "R4-150 std as variance", V, "float(np.var(trial_sharpes, ddof=1))",
     "float(np.std(trial_sharpes, ddof=1))"),
    (72, "R4-155 basket weights over time", V, "w = w.div(w.sum(axis=1), axis=0)",
     "w = w.div(w.sum(axis=0), axis=1)"),
    (73, "R4-157 stressed PF/Sharpe swapped", V,
     '"pf_stress": stressed["pf"],', '"pf_stress": stressed["sharpe"],'),
    (74, "R4-159 stress slippage x k twice", "tradealgo/s2/costs.py",
     '"slippage_spreads": self.slippage_spreads,', '"slippage_spreads": self.slippage_spreads * k,'),
    (75, "R4-161 crosscheck server day from UTC", "tradealgo/s2/crosscheck.py",
     'return (index.tz_convert("America/New_York") + DAY_SHIFT).date',
     'return index.tz_convert("UTC").date'),
    (76, "R4-164 quote currency from base", "tradealgo/s2/specs.py",
     'quote_ccy=s["currency_profit"]', 'quote_ccy=s["currency_base"]'),
    (77, "J1 equity dating reverted (no -1 ns)", V,
     '- pd.Timedelta(1, "ns")\n           + pd.Timedelta(hours=7)', '+ pd.Timedelta(hours=7)'),
    (78, "J1 weekend points kept on Saturday", V,
     "np.where(wd == 5, 2, np.where(wd == 6, 1, 0))", "np.where(wd == 6, 1, 0)"),
    (79, "J2 criterion 7 ignores the within-tolerance runs", V,
     '            and m["expectancy_r"] > float(np.quantile(m["random_r_in_tol"], 0.95))),',
     '            or m["expectancy_r"] > float(np.quantile(m["random_r_in_tol"], 0.95))),'),
    (80, "J4 May 2020 override ignored", ER, "x = over.get(b, bdl[k - int(prm[\"late_bd\"])])",
     "x = bdl[k - int(prm[\"late_bd\"])]"),
]


def main() -> int:
    caught = 0
    with tempfile.TemporaryDirectory() as tmp:
        only = {int(x) for x in sys.argv[1:]}
        todo = [p for p in PLANTS if not only or p[0] in only or p[0] == 0]
        for pid, desc, rel, old, new in todo:
            root = Path(tmp) / f"p{pid}"                 # same layout: python/ and config/
            dst = root / "python"
            shutil.copytree(SRC, dst, ignore=shutil.ignore_patterns("__pycache__", ".pytest*"))
            shutil.copytree(SRC.parent / "config", root / "config")
            shutil.copytree(SRC.parent / "data" / "specs", root / "data" / "specs")
            f = dst / rel
            s = f.read_text("utf-8")
            if pid and s.count(old) < 1:
                print(f"{pid:2d} PLANT FAILED TO APPLY: {desc}")
                return 2
            if pid:
                f.write_text(s.replace(old, new), "utf-8")
            r = subprocess.run([sys.executable, "-m", "pytest", "-q", "-x", "-p", "no:cacheprovider",
                                *TESTS], cwd=dst, capture_output=True, text=True,
                               env={**os.environ, "PYTHONPATH": str(dst)})
            ok = r.returncode != 0
            if pid == 0:
                if ok:
                    print("baseline FAILS in the copy; fix the harness first\n" + r.stdout[-2000:])
                    return 2
                print(" 0 baseline passes")
                continue
            caught += ok
            first = next((ln for ln in r.stdout.splitlines() if ln.startswith("FAILED")), "")
            print(f"{pid:2d} {'caught' if ok else 'MISSED'}: {desc}  {first[:90]}")
            shutil.rmtree(root, ignore_errors=True)
        n = len(todo) - 1
    print(f"caught {caught} of {n}")
    return 0 if caught == n else 1


if __name__ == "__main__":
    raise SystemExit(main())
