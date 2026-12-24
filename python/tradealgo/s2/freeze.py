"""Study 2 code freeze hash (J3e, Addendum M4/M5).

Scope: every module under python/tradealgo/s2/, plus strategy/indicators.py, core/decisions.py
and studies.py. Config (config/studies/s2/*.yaml, all cost values) is outside the hash. Each file
is hashed as its git blob of LF-normalised content; the freeze hash is SHA-256 over the sorted
"path blob" lines. The recorded hash is the "- **Code hash:**" line of verify/FREEZE.md.
"""

from __future__ import annotations

import hashlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
FREEZE_MD = ROOT / "studies" / "s2_daily" / "verify" / "FREEZE.md"


def scope(root: Path = ROOT) -> list[Path]:
    py = root / "python" / "tradealgo"
    files = sorted((py / "s2").glob("*.py"))
    files += [py / "strategy" / "indicators.py", py / "core" / "decisions.py"]
    st = py / "studies"
    files += sorted(st.glob("*.py")) if st.is_dir() else [py / "studies.py"]
    return files


def blob(path: Path) -> str:
    data = path.read_bytes().replace(b"\r\n", b"\n")
    return hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()


def freeze_hash(root: Path = ROOT) -> tuple[str, list[str]]:
    lines = [f"{p.relative_to(root).as_posix()} {blob(p)}" for p in scope(root)]
    return hashlib.sha256("\n".join(lines).encode()).hexdigest(), lines


def recorded_hash(freeze_md: Path = FREEZE_MD) -> str:
    return next(ln.split("`")[1] for ln in freeze_md.read_text("utf-8").splitlines()
                if ln.startswith("- **Code hash:**"))
