"""Re-run strategy 002 daily on the current data, into a dated folder (out/ is never touched).

    research/.venv/bin/python research/strategies/002_trap_pullback_wholesale/rerun.py out_2026-11 [--refresh]

1. features.build("D")  (--refresh rebuilds the cache from nse_bhav.duckdb)
2. backtest.final("D") with the pre-registered out/chosen_D.json, writing to <folder>/
3. reproduction check vs the committed out/trades_D_out_of_sample.csv up to `CUT`
4. trades entered after CUT: data the research had never seen
"""

import json
import shutil
import sys
from pathlib import Path

import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parents[1] / "common"))
import backtest  # noqa: E402
import features  # noqa: E402

CUT = "2026-10-17"  # first day after the data used in results.md

new_dir = HERE / sys.argv[1]
new_dir.mkdir(parents=True, exist_ok=True)
shutil.copy(HERE / "out" / "chosen_D.json", new_dir / "chosen_D.json")

fe = features.build("D", refresh="--refresh" in sys.argv)
print("features:", len(fe), "symbols; last bar", max(v.index.max() for v in fe.values()), flush=True)

backtest.OUT = new_dir
backtest.final("D")

old = pd.read_csv(HERE / "out" / "trades_D_out_of_sample.csv")
new = pd.read_csv(new_dir / "trades_D_out_of_sample.csv")
before = new[pd.to_datetime(new["entry_ts"]) < CUT]
m = old.merge(before, on=["symbol", "entry_ts"], how="outer", suffixes=("_old", "_new"), indicator=True)
both = m[m["_merge"] == "both"]
changed = both[(both["r_cash_old"] - both["r_cash_new"]).abs() > 1e-6]
fresh = new[pd.to_datetime(new["entry_ts"]) >= CUT]
closed = fresh[fresh["reason"] != "end-of-data"]
rep = {
    "old_oos_trades": len(old), "new_oos_trades_before_cut": len(before),
    "matched": len(both), "only_old": int((m["_merge"] == "left_only").sum()),
    "only_new": int((m["_merge"] == "right_only").sum()),
    "matched_but_changed": len(changed),
    "changed_all_open_at_old_cut": bool((changed["reason_old"] == "end-of-data").all()),
    "fresh_trades": len(fresh), "fresh_open": int((fresh["reason"] == "end-of-data").sum()),
    "fresh_avgR_cash": float(fresh["r_cash"].mean()) if len(fresh) else None,
    "fresh_closed_avgR_cash": float(closed["r_cash"].mean()) if len(closed) else None,
    "fresh_win_rate": float((fresh["r_cash"] > 0).mean()) if len(fresh) else None,
}
(new_dir / "repro.json").write_text(json.dumps(rep, indent=2))
print(json.dumps(rep, indent=2))
