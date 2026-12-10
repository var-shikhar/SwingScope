"""Strategy 007 live book (paper trading): replays the frozen rules in
strategies/007_risk_managed_swing/out/chosen.json from 2019 to the latest bar,
then prints the current holdings and, after a week's last close, the orders for
the next open.

    research/.venv/bin/python research/scan/book_007.py [--refresh]

--refresh rebuilds 002's feature cache and 007's panel from nse_bhav.duckdb
(run common/fetch_nse_bhav.py and adjust.py first, as scan/daily_job.py does).
Idle cash should sit in a liquid fund; the book's weights are % of total equity.
"""

import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "strategies" / "007_risk_managed_swing"))
sys.path.insert(0, str(HERE.parent / "strategies" / "002_trap_pullback_wholesale"))
import book  # noqa: E402

if "--refresh" in sys.argv:
    import features  # noqa: E402

    features.build("D", refresh=True)
    (book.DATA / "s007_panel.pkl").unlink(missing_ok=True)

cfg = book.load_chosen()
res = book.sim_A(cfg, "2019-01-01", "2100-01-01", book.COST["cash"])
b = res["_book"]
print(f"strategy 007 ({cfg.score}, N={cfg.n}, overlay={cfg.overlay}); data as of {b['asof'].date()}")
print(f"replay 2019->: CAGR {res['cagr%']:.1f}%  maxDD {res['maxdd%']:.1f}%")
print(f"current exposure {sum(b['weights'].values()) * 100:.0f}% of equity:")
for s, w in sorted(b["weights"].items(), key=lambda x: -x[1]):
    print(f"  {s:12s} {w * 100:5.1f}%")
if b["pending"]:
    p = b["pending"]
    cur = set(b["weights"])
    print(f"\nORDERS for the next open (week's review): target exposure {p['g'] * 100:.0f}%, {len(p['names'])} names")
    print("  sell:", sorted(cur - set(p["names"])) or "-")
    print("  buy: ", sorted(set(p["names"]) - cur) or "-")
else:
    print("\nno review pending (reviews run after each week's last close)")
