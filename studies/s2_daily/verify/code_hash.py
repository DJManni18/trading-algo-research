"""Addendum J3(e): the frozen Study 2 code hash.

Scope: every module under python/tradealgo/s2/, plus the shared modules it relies on for
signals, decision records and the blindness guards (strategy/indicators.py, core/decisions.py,
studies). Config (config/studies/s2/*.yaml, including all cost values) is OUTSIDE the hash, so
Fusion's cost answers can be added later.

Each file is hashed as its git blob of LF-normalised content, so the hash does not depend on
line endings. The freeze hash is SHA-256 over the sorted "path blob" lines.
Any change to a file in scope changes the hash and requires rerunning J3(c).

Usage (from the repo root): .venv/Scripts/python studies/s2_daily/verify/code_hash.py [--check]
"""

from __future__ import annotations

import hashlib
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
FROZEN = "see studies/s2_daily/verify/FREEZE.md"


def scope() -> list[Path]:
    py = ROOT / "python" / "tradealgo"
    files = sorted((py / "s2").glob("*.py"))
    files += [py / "strategy" / "indicators.py", py / "core" / "decisions.py"]
    st = py / "studies"
    files += sorted(st.glob("*.py")) if st.is_dir() else [py / "studies.py"]
    return files


def blob(path: Path) -> str:
    data = path.read_bytes().replace(b"\r\n", b"\n")
    return hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()


def freeze_hash() -> tuple[str, list[str]]:
    lines = [f"{p.relative_to(ROOT).as_posix()} {blob(p)}" for p in scope()]
    return hashlib.sha256("\n".join(lines).encode()).hexdigest(), lines


if __name__ == "__main__":
    h, lines = freeze_hash()
    if "--check" in sys.argv:
        want = next(ln.split("`")[1] for ln in (ROOT / "studies/s2_daily/verify/FREEZE.md")
                    .read_text("utf-8").splitlines() if ln.startswith("- **Code hash:**"))
        print("MATCH" if h == want else f"CHANGED: {h} != frozen {want}")
        sys.exit(0 if h == want else 1)
    print("\n".join(lines))
    print("freeze hash:", h)
