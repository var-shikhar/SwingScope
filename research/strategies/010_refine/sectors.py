"""Industry codes for a symbol array from NSE's current index lists (data/sectors/*.csv).
Unknown -> -1. Symbols are matched directly, then via NSE's symbol-change list."""

import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "common"))


def table() -> pd.DataFrame:
    fs = sorted((ROOT / "data" / "sectors").glob("ind_*.csv"))
    t = pd.concat([pd.read_csv(f, dtype=str) for f in fs])[["Symbol", "Industry"]].dropna().drop_duplicates("Symbol")
    return t.set_index("Symbol")["Industry"]


def codes(syms) -> tuple[np.ndarray, list]:
    import adjust  # noqa: PLC0415

    t = table()
    sm = adjust.symbol_map()
    newer = dict(zip(sm["old_symbol"], sm["new_symbol"])) if "old_symbol" in sm else {}
    inds = sorted(t.unique())
    idx = {k: i for i, k in enumerate(inds)}
    out = []
    for s in syms:
        k = s if s in t.index else newer.get(s)
        out.append(idx[t[k]] if k in t.index else -1)
    return np.array(out), inds
