"""Addendum J3(d): run planted errors against the tests and the independent comparison.

Each plant is {"id", "desc", "file", "old", "new"}: ``old`` must occur exactly once in ``file``
(path relative to python/). For each plant: apply, run the Study 2 tests, rebuild the engine
outputs of every dataset into a scratch folder and compare them with the independent build's
outputs, then ALWAYS restore the file. Caught = tests fail OR the comparison differs.
Also reports whether the engine outputs differ from the unplanted engine outputs (evidence for
"changes no output"; the reviewer decides).

Usage (from python/):
  ../.venv/Scripts/python ../studies/s2_daily/verify/check_plants.py PLANTS.json OUT.json [ids]
"""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
PY = HERE.parents[2] / "python"
VENV = HERE.parents[2] / ".venv" / "Scripts" / "python.exe"
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(PY))

import compare

TESTS = ["tests/test_s2.py", "tests/test_s2_engine.py", "tests/test_s2_validation.py",
         "tests/test_s2_costs.py", "tests/test_s2_fx.py", "tests/test_s2_eia_rolls.py",
         "tests/test_s2_specs.py", "tests/test_studies.py",
         # Addendum M5: the new code's tests (the slow unblind tests last)
         "tests/test_s2_costs_m2.py", "tests/test_logger_supervisor.py",
         "tests/test_s2_unblind.py"]


def run_tests() -> tuple[bool, str]:
    r = subprocess.run([str(VENV), "-m", "pytest", "-x", "-q", "-p", "no:cacheprovider",
                        *[t for t in TESTS if (PY / t).exists()]], cwd=PY,
                       capture_output=True, text=True, timeout=1800, check=False)
    fails = [ln for ln in r.stdout.splitlines() if ln.startswith(("FAILED", "ERROR"))]
    return r.returncode != 0, (fails[0][:160] if fails else r.stdout.strip().splitlines()[-1]
                               if r.stdout.strip() else r.stderr[-160:])


def run_compare(tmp: Path) -> tuple[int, int, str]:
    r = subprocess.run([str(VENV), str(HERE / "make_datasets.py"), "--engine-only", str(tmp),
                        "--procs", "6"], cwd=PY, capture_output=True, text=True, timeout=3600,
                       check=False)
    if r.returncode != 0:
        return -1, -1, "generator error: " + r.stderr.strip().splitlines()[-1][:160]
    names = sorted(p.name for p in (compare.ROOT / "datasets").iterdir())
    vs_ind, vs_base, first = 0, 0, ""
    for n in names:
        if not (tmp / n / "trades_out.csv").exists():   # the planted engine produced nothing
            vs_ind, vs_base = vs_ind + 1, vs_base + 1
            first = first or f"{n}: no engine output"
            continue
        d = compare.one(n, compare.ROOT / "independent_out", engine=tmp)
        if d:
            vs_ind += 1
            first = first or f"{n}: {d[0][:140]}"
        if compare.one(n, compare.ROOT / "engine_out", engine=tmp):
            vs_base += 1
    return vs_ind, vs_base, first


def main() -> int:
    plants = json.loads(Path(sys.argv[1]).read_text("utf-8"))
    out_path = Path(sys.argv[2])
    only = {int(x) for x in sys.argv[3:]}
    results = json.loads(out_path.read_text("utf-8")) if out_path.exists() else {}
    for pl in plants:
        if only and pl["id"] not in only:
            continue
        f = PY / pl["file"]
        raw = f.read_bytes()                    # restored byte for byte (line endings kept)
        orig = raw.decode("utf-8")
        if orig.count(pl["old"]) != 1:
            results[str(pl["id"])] = {"desc": pl["desc"], "status": "NOT APPLIED",
                                      "count": orig.count(pl["old"])}
            print(pl["id"], "NOT APPLIED")
            continue
        tmp = Path(tempfile.mkdtemp(prefix="plant_"))
        try:
            f.write_bytes(orig.replace(pl["old"], pl["new"]).encode("utf-8"))
            t_fail, t_msg = run_tests()
            vs_ind, vs_base, first = run_compare(tmp)
        finally:
            f.write_bytes(raw)
            shutil.rmtree(tmp, ignore_errors=True)
        caught = t_fail or vs_ind != 0
        results[str(pl["id"])] = {"desc": pl["desc"], "file": pl["file"],
                                  "status": "CAUGHT" if caught else "MISSED",
                                  "tests_failed": t_fail, "tests_msg": t_msg,
                                  "datasets_differing_from_independent": vs_ind,
                                  "datasets_differing_from_unplanted_engine": vs_base,
                                  "first_difference": first}
        out_path.write_text(json.dumps(results, indent=1), "utf-8")
        print(pl["id"], results[str(pl["id"])]["status"], "tests" if t_fail else "",
              vs_ind, vs_base, flush=True)
    dirty = subprocess.run(["git", "status", "--porcelain", "python"], cwd=PY.parent,
                           capture_output=True, text=True, check=False).stdout.strip()
    print("python/ clean after restore:" , not dirty, dirty[:200])
    return 0


if __name__ == "__main__":
    sys.exit(main())
