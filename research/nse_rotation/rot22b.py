import pandas as pd, numpy as np
from rot22 import pick_cap, bt, rot11, mes, CC
from rot8 import row
from xs import stats
import pnl15
base = pd.read_pickle("rot22_series.pkl")["base"]; g3 = pd.read_pickle("rot22_series.pkl")["skip if corr>0.3 with 2 picks (after removing market)"]
yb = (1 + base).groupby(base.index.year).prod() - 1; yg = (1 + g3).groupby(g3.index.year).prod() - 1
print("yearly diff (pts):", ((yg - yb) * 100).round(1).to_dict())
rows = []
for nm, f in [("skip if corr>0.2 with 2 picks", lambda t: pick_cap(t, mode="greedy", maxc=0.2)), ("skip if corr>0.3 with 1 pick", None), ("skip if corr>0.4 with 2 picks", lambda t: pick_cap(t, mode="greedy", maxc=0.4))]:
    if f is None:
        def f(t):
            names = pick_cap.__globals__["CAND"][t]
            if len(names) <= 30: return names
            C = CC.get((t, True)) if (t, True) in CC else pick_cap.__globals__["corr_at"](t, names)
            out = []
            for n in names:
                if (C.loc[n, out] > 0.3).sum() < 1: out.append(n)
                if len(out) == 30: break
            return out
    r = bt(f); d = row(nm, r); a = stats(r[r.index >= "2014-01-01"]); d.update(a14=a["ann"]); rows.append(d); print(nm, flush=True)
pd.set_option("display.width", 300); print(pd.DataFrame(rows).round(1).to_string(index=False))
# after tax for the corr>0.3 / 2-picks version vs base, via pnl15 with swapped ranking (30 names, filled from the capped list)
pnl15.RANK = {t: pick_cap(t, mode="greedy", maxc=0.3) for t in pnl15.mes[:-1]}
r = pnl15.run(tax=True); print("after tax, skip corr>0.3 w/2:", pnl15.summ("x", r))
