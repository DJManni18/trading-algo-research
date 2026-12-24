# Studies

| Study | Status | Record |
|---|---|---|
| 1. H1 trend breakout, 5 FX/gold instruments, H1 bars | **Closed: NO-GO** (2026-12-19). Frozen at git tag `study1-final`. | `docs/` (`GO_NO_GO.md`, `SUCCESS_CRITERIA.md`, `VALIDATION_PROTOCOL.md`, …) |
| 2. Daily diversified trend (Clenow breakout, 10 CFDs, D1 bars) | **Pre-registered** (2026-12-19). **Data-phase gate closed 2026-12-24** (`DATA_GATE.md`). The blind code build starts only on the user's go. | `studies/s2_daily/PREREGISTRATION.md` (frozen; Addendum A 2026-12-23), `DATA.md`, `DATA_GATE.md`, `COSTS.md` (Fusion items pending) |
| 3. Parked | **Parked** until Study 2 has a verdict and the user starts it. | `studies/s3_topstep/`: local only, gitignored |

Both studies share the code in `python/tradealgo/` and one experiment log
(`experiments/experiments.sqlite`). Study 1's docs and config are never edited.
