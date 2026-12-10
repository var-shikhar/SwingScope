"""Strategy 009 live book (tug_radj): score = rank(intraday 1-year return) - rank(overnight
1-year return) + rank(007's risk-adjusted momentum); top 10 F&O names, kept while in the
top 20; NIFTY > SMA200 x 15% vol target; weekly review, trade at the next open; idle cash
in a liquid fund. Fixed weights (no refitting).

    research/.venv/bin/python research/scan/book_009.py
"""

import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "strategies" / "009_factor_lab"))
import model as M  # noqa: E402

mod = M.MODELS["tug_radj"]
L = M.data()["L"]
U = np.ones(len(L["syms"]), bool)
sc, _ = M.scores(mod, U)
res = M.strat.simulate(M.strat.Cfg(), "2019-01-01", "2100-01-01", score_override=sc, universe=U)
b = res["_book"]
print(f"strategy 009 tug_radj; data as of {b['asof'].date()}; replay 2019->: CAGR {res['cagr%']:.1f}% maxDD {res['maxdd%']:.1f}%")
print(f"current exposure {sum(b['weights'].values()) * 100:.0f}% of equity (rest in a liquid fund):")
for s, w in sorted(b["weights"].items(), key=lambda x: -x[1]):
    print(f"  {s:12s} {w * 100:5.1f}%")
for p in b["pending"]:
    cur = set(b["weights"])
    print(f"ORDERS at the open in {p['exec_in_days']} session(s): target exposure {p['g'] * 100:.0f}%")
    print("  sell:", sorted(cur - set(p["names"])) or "-")
    print("  buy: ", sorted(set(p["names"]) - cur) or "-")
