# Study 2 code freeze

## Current freeze: Addendum M5 (2026-12-24)

- **Code hash:** `c480d17f8a4948d529c3beec6680bfc18e49418ab2fb12ac76c586152584dd9e`
- Same scope and method as J3(e) below (logic now in `python/tradealgo/s2/freeze.py`;
  `code_hash.py --check` compares against this line). The scope now also holds `costs.py`
  (dated formats), `cost_config.py`, `spreads.py`, `unblind.py` and `freeze.py`.
- **Frozen after:**
  - M5 comparison: 41 of 41 synthetic datasets match the independent build (d00-d32 plus
    d33-d40 in the Addendum M2 cost formats).
  - M5 plants: 23 of 24 fresh blind plants caught (95.8%). The record is `RESULTS.md`; the
    plants and results are `m5_plants.json` and `m5_results.json`.
- **Tag:** `s2-code-freeze-m` (the old tag `s2-code-freeze` is kept).

## Previous freeze: J3(e) (2026-12-24, superseded by Addendum M5, kept)

- **Previous code hash (J3e):** `ddd8719d344d146de20f1a7b73ade70e2ac12bfe73a049747ab8efb91ab638ee`
- Computed by `studies/s2_daily/verify/code_hash.py`. Check it with
  `.venv/Scripts/python studies/s2_daily/verify/code_hash.py --check`.
- **Scope:** every file in `python/tradealgo/s2/`, plus `strategy/indicators.py`,
  `core/decisions.py` and `studies.py`. Each file is a git blob of LF-normalised content.
- **Outside the hash:** `config/studies/s2/*.yaml`, which holds every cost value, so Fusion's
  answers can be added later without breaking the freeze. Also outside: the K4 May 2020 late roll
  day in `rolls.yaml` (still 2020-04-14 pending your re-ruling), the tests and the
  verification tools.
- **Rule (J3e):** any change to a file in scope changes the hash, and J3(c) must then be rerun
  to a full match.
- **Frozen after:**
  - J3(c): 30 of 30 synthetic datasets match the independent build.
  - J3(d): 38 of 40 non-equivalent planted errors caught (95%). The record is `RESULTS.md`;
    the plants and results are `j3d_plants.json` and `j3d_results.json`.
- **Tag:** `s2-code-freeze`
