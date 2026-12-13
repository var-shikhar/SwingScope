import pandas as pd, numpy as np
from xs import DATES, score, universe, NIFTY, month_ends
from vote import methods
mes = month_ends(); hold = {}
for j in range(len(mes) - 1):
    t = mes[j]; u = universe(t, 500); M = methods(t, u); v = M.sum(axis=1); ok = v[v >= 4]
    tie = score(t, ok.index, "riskadj")
    rank = (ok + tie.rank(pct=True).reindex(ok.index).fillna(0) * 0.5).sort_values(ascending=False)
    on = NIFTY.loc[t] > NIFTY.loc[:t].tail(200).mean()
    hold[t] = list(rank.index[:30]) if on else []
pd.to_pickle(hold, "base_holdings.pkl")
rows = []; prev = set(); runs = []; cur = {}
for t, h in hold.items():
    s = set(h); new = s - prev; out = prev - s
    for x in new: cur[x] = t
    for x in out: runs.append((x, cur.pop(x), t))
    rows.append(dict(t=t, n=len(s), new=len(new), sold=len(out))); prev = s
T = pd.DataFrame(rows).set_index("t"); T["yr"] = T.index.year
Y = T.groupby("yr").agg(entries=("new", "sum"), exits=("sold", "sum"), months_invested=("n", lambda x: (x > 0).sum()))
print(Y.to_string())
runs = pd.DataFrame(runs, columns=["sym", "in", "out"])
runs["months"] = [(DATES.get_loc(o) - DATES.get_loc(i)) / 21 for i, o in zip(runs["in"], runs["out"])]
print("trades", len(runs), "median hold months", runs.months.median(), "mean", runs.months.mean().round(1))
per = runs.groupby([runs["in"].dt.year, "sym"]).size()
print("entries per stock per year: mean", per.mean().round(2), "max", per.max())
print("distinct stocks per year", runs.groupby(runs["in"].dt.year).sym.nunique().to_dict())
