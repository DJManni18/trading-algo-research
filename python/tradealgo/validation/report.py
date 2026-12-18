"""Phase 5 HTML report: one self-contained file (inline SVG, no external assets)."""

from __future__ import annotations

import html
import json
from typing import Any

import numpy as np
import pandas as pd


def _f(x: Any, pct: bool = False, nd: int = 2) -> str:
    if isinstance(x, (int, np.integer)) and not isinstance(x, bool):
        return str(x)
    if isinstance(x, (float, np.floating)):
        if not np.isfinite(x):
            return "n/a"
        return f"{100 * x:.{nd}f}%" if pct else f"{x:.{nd}f}"
    return html.escape(str(x))


def _table(rows: list[dict[str, Any]], pct: set[str] = frozenset()) -> str:
    if not rows:
        return "<p>none</p>"
    cols = list(rows[0])
    h = "".join(f"<th>{html.escape(c)}</th>" for c in cols)
    b = "".join("<tr>" + "".join(f"<td>{_f(r[c], c in pct)}</td>" for c in cols) + "</tr>"
                for r in rows)
    return f"<table><tr>{h}</tr>{b}</table>"


def _svg_line(s: pd.Series, title: str, w: int = 900, h: int = 220) -> str:
    y = s.to_numpy(dtype=float)
    if len(y) < 2:
        return ""
    lo, hi = float(np.nanmin(y)), float(np.nanmax(y))
    span = hi - lo or 1.0
    xs = np.linspace(40, w - 10, len(y))
    ys = h - 20 - (y - lo) / span * (h - 40)
    pts = " ".join(f"{a:.1f},{b:.1f}" for a, b in zip(xs, ys, strict=True))
    return (f'<figure><figcaption>{html.escape(title)}</figcaption><svg width="{w}" height="{h}"'
            f' role="img"><polyline fill="none" stroke="#2b6cb0" stroke-width="1.2" '
            f'points="{pts}"/><text x="2" y="14" font-size="11">{hi:,.2f}</text>'
            f'<text x="2" y="{h - 6}" font-size="11">{lo:,.2f}</text>'
            f'<text x="40" y="{h - 4}" font-size="11">{s.index[0]}</text>'
            f'<text x="{w - 90}" y="{h - 4}" font-size="11">{s.index[-1]}</text></svg></figure>')


def _heatmap(rows: list[dict[str, Any]], picked: set[str]) -> str:
    """One table per trend_lookback: breakout_bars x atr_mult, cell = Sharpe (bold = picked)."""
    out = []
    vals = [r["sharpe"] for r in rows]
    m = max(abs(v) for v in vals) or 1.0
    for tl in sorted({r["trend_lookback"] for r in rows}):
        sub = [r for r in rows if r["trend_lookback"] == tl]
        bbs = sorted({r["breakout_bars"] for r in sub})
        ms = sorted({r["atr_mult"] for r in sub})
        head = "".join(f"<th>m={x:g}</th>" for x in ms)
        body = ""
        for bb in bbs:
            cells = ""
            for x in ms:
                r = next(q for q in sub if q["breakout_bars"] == bb and q["atr_mult"] == x)
                v = r["sharpe"]
                a = min(abs(v) / m, 1.0)
                col = f"rgba(56,161,105,{a:.2f})" if v >= 0 else f"rgba(229,62,62,{a:.2f})"
                lab = f"{r['tf']} tl{tl} bb{bb} m{x:g}"
                txt = f"<b>{v:.2f}</b>" if lab in picked else f"{v:.2f}"
                cells += f'<td style="background:{col}">{txt}</td>'
            body += f"<tr><th>bb={bb}</th>{cells}</tr>"
        out.append(f"<table><caption>trend {tl}</caption><tr><th></th>{head}</tr>{body}</table>")
    return '<div class="hm">' + "".join(out) + "</div>"


def render(res: dict[str, Any]) -> str:
    fr = res["_frames"]
    crit_rows = [{"#": c["n"], "criterion": c["name"], "passed": "PASS" if c["passed"] else
                  "FAIL", "value": json.dumps(c["value"], default=lambda o: round(o, 4)
                                              if isinstance(o, float) else str(o))[:400]}
                 for c in res["criteria"]]
    m = {k: v for k, v in res["metrics"].items() if k != "monthly_returns"}
    picks = [{"window": p["window"], "IS": " to ".join(p["is"]), "OOS year": p["oos_year"],
              "pick": p["cfg"], "smoothed score": p["base_score"], "IS Sharpe": p["base_sharpe"],
              "news gain": p["add_ons"].get("news_filter", {}).get("gain", float("nan")),
              "fri gain": p["add_ons"].get("friday_cutoff", {}).get("gain", float("nan")),
              "adopted": p["add_ons"].get("adopted", {}).get("name") or "-"}
             for p in res["picks"]]
    picked = {p["cfg"].replace(" +news", "").replace(" +fri", "") for p in res["picks"][:-1]
              if not p["cfg"].startswith("none")}
    eq = fr["equity"]
    dd = 1 - eq / eq.cummax()
    trip = res["tripwires"]
    trip_txt = ", ".join(k for k in ("sharpe", "win_rate", "smooth_equity") if trip[k])
    monthly = res["metrics"]["monthly_returns"]
    mrows: dict[str, dict[str, Any]] = {}
    for k, v in monthly.items():
        y, mo = k.split("-")
        mrows.setdefault(y, {"year": y})[mo] = v
    mtab = [{"year": r["year"], **{f"{i:02d}": r.get(f"{i:02d}", float("nan"))
                                   for i in range(1, 13)}} for r in mrows.values()]
    css = ("body{font-family:system-ui,sans-serif;margin:24px;max-width:1100px}"
           "table{border-collapse:collapse;margin:8px 0}td,th{border:1px solid #ccc;"
           "padding:3px 6px;font-size:13px}.hm{display:flex;gap:16px;flex-wrap:wrap}"
           ".go{color:#276749}.nogo{color:#c53030}.warn{background:#fefcbf;padding:8px}")
    parts = [
        f"<!DOCTYPE html><html><head><meta charset='utf-8'><title>Phase 5 validation</title>"
        f"<style>{css}</style></head><body>",
        "<h1>Phase 5 validation (OOS 2014-2024, research mode)</h1>",
        f"<h2 class='{'go' if res['verdict_oos'] == 'GO' else 'nogo'}'>OOS verdict: "
        f"{res['verdict_oos']}</h2>",
        (f"<p class='warn'>Tripwire: {trip_txt}. Bug hunt before any verdict.</p>"
         if trip_txt else "<p>Tripwires: none (Sharpe, win rate, equity smoothness).</p>"),
        "<h2>Criteria</h2>", _table(crit_rows),
        "<h2>Metrics</h2>", _table([m], pct={"cagr", "max_drawdown", "win_rate", "exposure"}),
        _svg_line(eq, "Equity (AUD), bar close"), _svg_line(dd, "Drawdown (fraction of peak)"),
        "<h2>Walk-forward picks</h2>", _table(picks),
        f"<p>Holdout window pick (IS 2021-2024, not run): {html.escape(res['holdout_pick'])}</p>",
        "<h2>Walk-forward efficiency</h2>", _table([res["wfe"]]),
        "<h2>Cost stress (same picks)</h2>",
        _table([{"x": k, **v} for k, v in res["stress"].items()]),
        "<h2>Monte Carlo</h2>", _table([res["monte_carlo"]], pct={"p95_dd", "median_dd"}),
        "<h2>Regimes</h2>", _table([{"regime": k, **v} for k, v in res["regimes"].items()]),
        "<h2>Deflated Sharpe</h2>", _table([res["dsr"]]),
        "<h2>Benchmarks</h2><h3>Random entries</h3>",
        _table([{k: v for k, v in res["random"].items()
                 if k != "cells_with_fewer_bars_than_entries"}]),
        "<h3>MA 50/200 crossover</h3>",
        _table([{k: v for k, v in res["ma_cross"].items() if k != "monthly_returns"}],
               pct={"cagr", "max_drawdown", "win_rate", "exposure"}),
        "<h3>Buy and hold gold vs the strategy (2014-2024)</h3>",
        _table([{"series": name, **{k: v.get(k, float("nan")) for k in
                                    ("total_return", "cagr", "sharpe", "max_drawdown",
                                     "swap_aud", "fee_aud")}}
                for name, v in (("strategy (OOS account)", res["buy_and_hold"]["strategy"]),
                                ("a. gold CFD (swap)", res["buy_and_hold"]["cfd"]),
                                ("b. gold investor (no swap, ETF fee)",
                                 res["buy_and_hold"]["investor"]))],
               pct={"total_return", "cagr", "max_drawdown"}),
        f"<p><b>Which comparison is fairer:</b> {html.escape(res['buy_and_hold']['fairer'])}</p>",
        "<h2>Sensitivity heatmaps (2014-2024 Sharpe per grid point; bold = picked)</h2>",
        *[f"<h3>{tf}</h3>" + _heatmap(rows, picked) for tf, rows in res["heatmaps"].items()],
        "<h2>Realistic mode (A$5,000)</h2>",
        _table([{"instrument": k, **v} for k, v in res["realistic"]["by_instrument"].items()],
               pct={"skipped_pct"}),
        "<h2>Monthly returns</h2>", _table(mtab, pct={f"{i:02d}" for i in range(1, 13)}),
        f"<p>Runtime: {res['timing_s']}</p></body></html>",
    ]
    return "\n".join(parts)
