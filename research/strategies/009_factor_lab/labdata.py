"""Strategy 009 lab data: wide daily matrices for the stack-D universe (same symbols
as 007's panel) plus raw traded value, NIFTY, and the fixed LOCKBOX split.

Lockbox: md5(symbol) % 10 < 3 -> about 30% of symbols, never used in development
(feature study, model fitting, selection). Opened once, at the end.
"""

import hashlib
import json
import pickle
import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "strategies" / "007_risk_managed_swing"))
sys.path.insert(0, str(ROOT / "strategies" / "002_trap_pullback_wholesale"))
sys.path.insert(0, str(ROOT / "common"))
import book  # noqa: E402

DATA = ROOT / "data"


def in_lockbox(sym: str) -> bool:
    return int(hashlib.md5(sym.encode()).hexdigest(), 16) % 10 < 3


_L = {}


def lab() -> dict:
    if _L:
        return _L
    cache = DATA / "s009_lab.pkl"
    if cache.exists():
        _L.update(pickle.loads(cache.read_bytes()))
        return _L
    import adjust  # noqa: PLC0415
    import data  # noqa: PLC0415
    import features  # noqa: PLC0415

    P = book.panel()
    syms, dates = list(P["syms"]), P["dates"]
    fe = features.build("D")
    L = {k: P[k] for k in ("dates", "syms", "open", "close", "cf", "tradeable", "flagged", "mom_pct", "week")}
    for k in ("high", "low"):
        L[k] = pd.DataFrame({s: fe[s][k] for s in syms}).reindex(dates).to_numpy(dtype="float64")
    sc = adjust.symbol_map()
    eq = adjust.load_canon(sc)
    eq = eq[eq["canon"].astype(str).isin(set(syms))]
    pan = adjust.adjusted_panel(eq)
    pan["canon"] = pan["canon"].astype(str)
    L["value"] = pan.pivot_table(index="date", columns="canon", values="value", aggfunc="sum").reindex(index=dates, columns=syms).to_numpy()
    n = data.bars("NIFTY50")
    n.index = pd.DatetimeIndex(n.index).normalize()
    L["nifty"] = n["close"].reindex(dates.union(n.index)).ffill().reindex(dates).to_numpy()
    L["lockbox"] = np.array([in_lockbox(s) for s in syms])
    cache.write_bytes(pickle.dumps(L, protocol=pickle.HIGHEST_PROTOCOL))
    (HERE / "out" / "lockbox.json").write_text(json.dumps(sorted(s for s in syms if in_lockbox(s)), indent=0))
    _L.update(L)
    return _L


if __name__ == "__main__":
    L = lab()
    print("dates", L["dates"][0].date(), "->", L["dates"][-1].date(), "| symbols", len(L["syms"]),
          "| lockbox", int(L["lockbox"].sum()), "| value nan share", float(np.isnan(L["value"]).mean().round(3)))
