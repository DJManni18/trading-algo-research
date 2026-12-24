# J3(e): Study 2 code freeze (2026-12-24)

- **Code hash:** `ddd8719d344d146de20f1a7b73ade70e2ac12bfe73a049747ab8efb91ab638ee`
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
