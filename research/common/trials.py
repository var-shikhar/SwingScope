"""Project-wide trial ledger: research/TRIALS.csv.

Every evaluated variant, from every strategy, with the test bed it touched. The
deflated Sharpe of any finalist uses the PROJECT-WIDE trial count (RETEST_PLAN.md,
skillset tool 2), not the per-strategy one.

    from trials import log, n_trials, daily_sharpes
    log("011", "combined_v1", bed="F&O+U2 2010-26", period="2010-2026", sharpe=0.95, cagr=..., maxdd=..., note="...")

    research/.venv/bin/python research/common/trials.py backfill   # one-off: import 001-010 from their out/ files
    research/.venv/bin/python research/common/trials.py summary
"""

import json
import math
import sys
from datetime import date
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
LEDGER = ROOT / "TRIALS.csv"
COLS = ["logged", "strategy", "name", "bed", "period", "level", "sharpe", "cagr", "maxdd", "note"]


def _load() -> pd.DataFrame:
    return pd.read_csv(LEDGER) if LEDGER.exists() else pd.DataFrame(columns=COLS)


def log(strategy: str, name: str, bed: str, period: str, sharpe=None, cagr=None, maxdd=None, level: str = "portfolio",
        note: str = "") -> None:
    """level: 'portfolio' (daily-equity Sharpe, comparable across trials) or 'trade' (per-trade stats only)."""
    row = {"logged": str(date.today()), "strategy": strategy, "name": name, "bed": bed, "period": period, "level": level,
           "sharpe": sharpe, "cagr": cagr, "maxdd": maxdd, "note": note}
    df = pd.concat([_load(), pd.DataFrame([row])], ignore_index=True)
    df.to_csv(LEDGER, index=False)


def n_trials() -> int:
    return len(_load())


def daily_sharpes() -> pd.Series:
    """Annual Sharpes of portfolio-level trials, converted to daily units (for SR0's variance)."""
    t = _load()
    s = pd.to_numeric(t.loc[t.level == "portfolio", "sharpe"], errors="coerce").dropna()
    return s / math.sqrt(252)


def backfill():
    if LEDGER.exists():
        print("ledger exists; backfill skipped")
        return
    S = ROOT / "strategies"
    rows = []

    def add(strategy, name, bed, period, level, sharpe=None, cagr=None, maxdd=None, note=""):
        rows.append({"logged": "backfill", "strategy": strategy, "name": name, "bed": bed, "period": period, "level": level,
                     "sharpe": sharpe, "cagr": cagr, "maxdd": maxdd, "note": note})

    # trade-level grids (no daily Sharpe): counted in N only
    for strat_dir, f in (("001", "001_pullback_failure/out/grid_in_sample.csv"), ("002", "002_trap_pullback_wholesale/out/grid_D.csv"),
                         ("002", "002_trap_pullback_wholesale/out/grid_H.csv"), ("003", "003_momentum_book_timed/out/grid_B0.csv"),
                         ("003", "003_momentum_book_timed/out/grid_B1.csv"), ("006", "006_candle_rl/out/grid.csv")):
        p = S / f
        if p.exists():
            for i in range(len(pd.read_csv(p))):
                add(strat_dir, f"{Path(f).stem}#{i}", "F&O in-sample", "in-sample", "trade", note="grid cell (trade-level)")
    # 007 grid: portfolio Sharpe, in-sample 2006-18
    g = pd.read_csv(S / "007_risk_managed_swing/out/grid.csv")
    for _, r in g.iterrows():
        nm = f"{r.family}:{r.score if r.family == 'A' else 'rsi' + str(r.rsi_x)}:n{r.n}:{r.overlay}:mom{r.mom}"
        add("007", nm, "F&O 2006-18", "2006-2018", "portfolio", r.sharpe, r["cagr%"], r["maxdd%"])
    add("007", "chosen OOS", "F&O 2019-26", "2019-2026", "portfolio", 0.802, 10.795, -21.876, "one look at 2019-26")
    # 008 gate (in-sample) + combined + OOS
    g = pd.read_csv(S / "008_momentum_improved/out/gate.csv")
    for _, r in g.iterrows():
        add("008", str(r.id), "F&O 2006-18", "2006-2018", "portfolio", r.is_sharpe, r["is_cagr%"], r["is_maxdd%"])
    ev = json.loads((S / "008_momentum_improved/out/eval.json").read_text())
    add("008", "I7+I8 OOS", "F&O 2019-26", "2019-2026", "portfolio", ev["oos"]["008"]["sharpe"], ev["oos"]["008"]["cagr%"],
        ev["oos"]["008"]["maxdd%"], "one look at 2019-26")
    # 009 trials (dev walk-forward + lockbox)
    t = pd.read_csv(S / "009_factor_lab/out/trials.csv")
    for _, r in t.iterrows():
        add("009", r["name"], "F&O dev 2010-26" if r.universe == "dev" else "F&O LOCKBOX 2010-26", "2010-2026", "portfolio",
            r.wf_all_sharpe, r["wf_all_cagr%"], r["wf_all_maxdd%"])
    # 010 (values as reported in strategies/010_refine/spec.md)
    for nm, bed, sh, cg, dd in (("R1 tug+hedge", "F&O 2010-26", 0.79, 10.1, -36.7), ("R1 radj+hedge", "F&O 2010-26", 0.67, 9.2, -34.5),
                                ("R2 tug+cap3", "F&O 2010-26", 1.06, 13.3, -22.1), ("R2 radj+cap3", "F&O 2010-26", 0.80, 10.5, -33.9),
                                ("U2 tug_radj", "U2 2010-26", 0.844, 11.369, -37.608), ("U2 radj", "U2 2010-26", 1.092, 15.679, -37.188),
                                ("U2 R2 tug+cap3", "U2 2010-26", 0.80, 10.8, -38.2), ("U2 R2 radj+cap3", "U2 2010-26", 1.08, 15.4, -36.9),
                                ("US radj", "US 2008-26", 0.661, 8.505, -22.227), ("US radj 4w", "US 2008-26", 0.688, 9.602, -26.639),
                                ("US radj trend-only", "US 2008-26", 0.677, 11.264, -30.145), ("US tug_radj", "US 2008-26", 0.906, 10.692, -17.2)):
        add("010", nm, bed, bed.split()[-1], "portfolio", sh, cg, dd)
    pd.DataFrame(rows, columns=COLS).to_csv(LEDGER, index=False)
    print(f"backfilled {len(rows)} trials -> {LEDGER}")


def summary():
    t = _load()
    print(f"{len(t)} trials; portfolio-level {int((t.level == 'portfolio').sum())}")
    print(t.groupby(["strategy", "level"]).size().to_string())


if __name__ == "__main__":
    {"backfill": backfill, "summary": summary}[sys.argv[1]]()
