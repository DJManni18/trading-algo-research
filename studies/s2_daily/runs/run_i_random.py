"""Addendum I3/I4: criterion 7 random-entry validity, COUNTS ONLY (placeholder costs: every
sealed mean R is NaN). Addendum J2: all runs kept. Usage (from python/): run_i_random.py [random|filter] [n_runs]"""
import json
import sys
import warnings

from tradealgo.s2.blind_run import random_entry_validity

if __name__ == "__main__":
    warnings.filterwarnings("ignore")
    direction = sys.argv[1] if len(sys.argv) > 1 else "random"
    n = int(sys.argv[2]) if len(sys.argv) > 2 else 1000
    print(json.dumps(random_entry_validity(direction, n_runs=n), indent=1, default=str))
