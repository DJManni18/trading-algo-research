"""Operator-mutation sweep over Study 2 modules (own tooling; repo never modified).
Usage: python mutate.py OUT.txt"""
import os
import re
import shutil
import subprocess
import sys
import tempfile
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

REPO = Path("C:/Projects/trading-algo")
PY = str(REPO / ".venv/Scripts/python.exe")
FILES = ["tradealgo/s2/eia_rolls.py", "tradealgo/s2/validation.py",
         "tradealgo/s2/random_entries.py", "tradealgo/s2/fx.py", "tradealgo/s2/timing.py",
         "tradealgo/s2/load.py", "tradealgo/s2/engine.py", "tradealgo/s2/rolls.py",
         "tradealgo/s2/costs.py", "tradealgo/s2/crosscheck.py"]
TESTS = ["tests/test_s2.py", "tests/test_s2_engine.py", "tests/test_s2_validation.py",
         "tests/test_s2_costs.py", "tests/test_s2_fx.py", "tests/test_s2_specs.py",
         "tests/test_s2_rolls.py", "tests/test_s2_eia_rolls.py"]
OPS = [(r"(?<![<>=!])>=(?!=)", ">"), (r"(?<![<>=!])<=(?!=)", "<"),
       (r"(?<![<>=!-])>(?![=>])", ">="), (r"(?<![<>=!<])<(?![=<])", "<="),
       (r"\bmax\(", "min("), (r"\bmin\(", "max("), (r"\.mean\(\)", ".median()"),
       (r"\.shift\(1\)", ""), (r"\.ffill\(\)", ".bfill()"), (r"\.abs\(\)", ""),
       (r" \+ 1\b", ""), (r" - 1\b", ""), (r"\bTrue\b", "False"), (r"\bany\(", "all("),
       (r"\ball\(", "any("), (r'side="right"', 'side="left"'), (r'side="left"', 'side="right"'),
       (r"np\.ceil", "np.floor"), (r"np\.floor", "np.ceil"), (r"\.iloc\[-1\]", ".iloc[0]"),
       (r"\.iloc\[0\]", ".iloc[-1]"), (r"\[-1\]", "[-2]")]


def mutants():
    out = []
    for rel in FILES:
        lines = (REPO / "python" / rel).read_text("utf-8").splitlines(keepends=True)
        in_doc = False
        for n, ln in enumerate(lines):
            s = ln.strip()
            if s.count('"""') == 1:
                in_doc = not in_doc
                continue
            if in_doc or s.startswith("#") or s.startswith('"""') or not s:
                continue
            code = ln.split("  #")[0]
            for pat, rep in OPS:
                for m in re.finditer(pat, code):
                    new = code[:m.start()] + rep + code[m.end():] + ln[len(code):]
                    out.append((rel, n, ln, new, f"{pat} -> {rep}"))
    return out


def init(tmp):
    global ROOT
    ROOT = Path(tempfile.mkdtemp(dir=tmp))
    shutil.copytree(REPO / "python", ROOT / "python",
                    ignore=shutil.ignore_patterns("__pycache__", ".pytest*"))
    shutil.copytree(REPO / "config", ROOT / "config")
    shutil.copytree(REPO / "data" / "specs", ROOT / "data" / "specs")


def one(m):
    rel, n, old, new, op = m
    f = ROOT / "python" / rel
    src = f.read_text("utf-8")
    lines = src.splitlines(keepends=True)
    lines[n] = new
    f.write_text("".join(lines), "utf-8")
    try:
        r = subprocess.run([PY, "-m", "pytest", "-q", "-x", "-p", "no:cacheprovider", *TESTS],
                           cwd=ROOT / "python", capture_output=True, text=True, timeout=300,
                           env={**os.environ, "PYTHONPATH": str(ROOT / "python")})
        killed = r.returncode != 0
    except subprocess.TimeoutExpired:
        killed = True
    finally:
        f.write_text(src, "utf-8")
    return killed, rel, n + 1, op, old.strip(), new.strip()


if __name__ == "__main__":
    ms = mutants()
    print(len(ms), "mutants", flush=True)
    with tempfile.TemporaryDirectory() as tmp, \
            ProcessPoolExecutor(6, initializer=init, initargs=(tmp,)) as ex:
        res = list(ex.map(one, ms))
    surv = [r for r in res if not r[0]]
    with open(sys.argv[1], "w", encoding="utf-8") as fh:
        fh.write(f"{len(ms)} mutants, {len(ms) - len(surv)} killed, {len(surv)} survived\n")
        for _, rel, ln, op, old, new in surv:
            fh.write(f"{rel}:{ln} [{op}]\n  - {old}\n  + {new}\n")
    print("done", len(surv), "survived")
