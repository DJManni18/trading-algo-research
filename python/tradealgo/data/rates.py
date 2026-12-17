"""Monthly overnight interest rates (USD, EUR, GBP, JPY, AUD) for the historical swap model.

Source: FRED CSV downloads (no API key).
- OECD "Immediate rates: call money/interbank rate" (``IRSTCI01<CC>M156N``), monthly, percent.
  Overnight money-market rates are what broker swap (tom-next) is priced from; they track the
  central-bank policy rate to within a few basis points in normal times.
- EUR: the OECD euro-area series ends earlier than the others, so later months are filled with
  the ECB deposit facility rate (``ECBDFR``, daily -> monthly mean) plus the mean gap between the
  two series over their last ``EUR_BASIS_MONTHS`` overlapping months.

Downloaded files are untrusted input: they are parsed as plain CSV (date, value) only.
"""

from __future__ import annotations

import io
from pathlib import Path

import pandas as pd
import requests

FRED_CSV = "https://fred.stlouisfed.org/graph/fredgraph.csv?id={sid}"
SERIES = {
    "USD": "IRSTCI01USM156N",
    "EUR": "IRSTCI01EZM156N",
    "GBP": "IRSTCI01GBM156N",
    "JPY": "IRSTCI01JPM156N",
    "AUD": "IRSTCI01AUM156N",
}
ECB_DEPOSIT = "ECBDFR"
EUR_BASIS_MONTHS = 24


def download(raw_dir: Path, timeout_s: float = 60.0) -> list[Path]:
    """Download every needed series to ``raw_dir`` (overwrites). Returns the paths."""
    raw_dir.mkdir(parents=True, exist_ok=True)
    paths = []
    for sid in [*SERIES.values(), ECB_DEPOSIT]:
        r = requests.get(FRED_CSV.format(sid=sid), timeout=timeout_s)
        r.raise_for_status()
        p = raw_dir / f"{sid}.csv"
        p.write_bytes(r.content)
        paths.append(p)
    return paths


def _read(path: Path) -> pd.Series:
    df = pd.read_csv(io.BytesIO(path.read_bytes()), na_values=["."])
    if df.shape[1] != 2:
        raise ValueError(f"{path.name}: expected 2 columns (date, value), got {df.shape[1]}")
    s = pd.Series(pd.to_numeric(df.iloc[:, 1], errors="coerce").to_numpy(),
                  index=pd.to_datetime(df.iloc[:, 0]), name=path.stem).dropna()
    return s


def build_monthly(raw_dir: Path) -> tuple[pd.DataFrame, float]:
    """Monthly rates in percent (index = month start), plus the EUR basis used for the fill."""
    cols = {ccy: _read(raw_dir / f"{sid}.csv") for ccy, sid in SERIES.items()}
    df = pd.DataFrame(cols)
    df.index = df.index.to_period("M").to_timestamp()
    ecb = _read(raw_dir / f"{ECB_DEPOSIT}.csv")
    ecb_m = ecb.groupby(ecb.index.to_period("M")).mean()
    ecb_m.index = ecb_m.index.to_timestamp()
    eur = df["EUR"].dropna()
    overlap = eur.index.intersection(ecb_m.index)[-EUR_BASIS_MONTHS:]
    basis = float((eur.loc[overlap] - ecb_m.loc[overlap]).mean())
    later = ecb_m.index[ecb_m.index > eur.index[-1]]
    df = df.reindex(df.index.union(later))
    df.loc[later, "EUR"] = ecb_m.loc[later] + basis
    df["EUR_filled_from_ecb"] = df.index.isin(later)
    return df.sort_index(), basis
