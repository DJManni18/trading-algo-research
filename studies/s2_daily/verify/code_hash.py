"""Addendum J3(e)/M5: print or check the Study 2 code freeze hash (logic in tradealgo.s2.freeze).

Usage (from the repo root): .venv/Scripts/python studies/s2_daily/verify/code_hash.py [--check]
"""

from __future__ import annotations

import sys

from tradealgo.s2.freeze import freeze_hash, recorded_hash

if __name__ == "__main__":
    h, lines = freeze_hash()
    if "--check" in sys.argv:
        want = recorded_hash()
        print("MATCH" if h == want else f"CHANGED: {h} != frozen {want}")
        sys.exit(0 if h == want else 1)
    print("\n".join(lines))
    print("freeze hash:", h)
