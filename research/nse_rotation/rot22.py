"""Round 22: cap picks that move together (groups from price moves only)."""
import pandas as pd, numpy as np
from scipy.cluster.hierarchy import linkage, fcluster
from scipy.spatial.distance import squareform
from xs import DATES, R, stats
from rot8 import mes, row, M5
import rot11
from rot19 import bt
MKT = R.where(M5).mean(axis=1)
CAND = {t: rot11.pick(t, {**rot11.BASE, "k": 90}) for t in mes[:-1]}
def corr_at(t, names, look=126, resid=True):
    i = DATES.get_loc(t); X = R.iloc[i - look + 1:i + 1][names]
    if resid:
        m = MKT.iloc[i - look + 1:i + 1]; beta = X.apply(lambda s: s.cov(m) / m.var()); X = X - np.outer(m, beta)
    return X.corr().fillna(0)
CC = {}
def pick_cap(t, cap=5, cut=0.5, resid=True, mode="cluster", maxc=0.6):
    names = CAND[t]
    if len(names) <= 30: return names
    key = (t, resid); C = CC.get(key)
    if C is None: C = corr_at(t, names, resid=resid); CC[key] = C
    out = []
    if mode == "cluster":
        D = (1 - C.values).clip(0, 2); np.fill_diagonal(D, 0)
        lab = fcluster(linkage(squareform(D, checks=False), "average"), t=1 - cut, criterion="distance")
        cnt = {}
        for nm, lb in zip(names, lab):
            if cnt.get(lb, 0) < cap: out.append(nm); cnt[lb] = cnt.get(lb, 0) + 1
            if len(out) == 30: break
    else:  # greedy: skip if too correlated with any 2 already picked
        for nm in names:
            if (C.loc[nm, out] > maxc).sum() < 2: out.append(nm)
            if len(out) == 30: break
    return out
if __name__ == "__main__":
    tests = [("base", lambda t: rot11.pick(t, rot11.BASE))]
    for resid in (True, False):
        tag = "after removing market move" if resid else "raw returns"
        for cap in (3, 5, 8):
            tests.append((f"cluster cap {cap} per group (corr>0.5, {tag})", lambda t, cap=cap, resid=resid: pick_cap(t, cap, 0.5, resid)))
    tests += [("cluster cap 5 per group (corr>0.3, after removing market)", lambda t: pick_cap(t, 5, 0.3, True)),
              ("skip if corr>0.5 with 2 picks (after removing market)", lambda t: pick_cap(t, mode="greedy", maxc=0.5)),
              ("skip if corr>0.3 with 2 picks (after removing market)", lambda t: pick_cap(t, mode="greedy", maxc=0.3))]
    rows = []; ser = {}
    for nm, f in tests:
        r = bt(f); ser[nm] = r; d = row(nm, r); a = stats(r[r.index >= "2014-01-01"]); d.update(a14=a["ann"], dd14=a["dd"]); rows.append(d); print(nm, flush=True)
    # how concentrated is the base? average size of the biggest group among base picks
    big = []
    for t in mes[:-1]:
        pk = rot11.pick(t, rot11.BASE)
        if len(pk) < 10: continue
        C = corr_at(t, pk); D = (1 - C.values).clip(0, 2); np.fill_diagonal(D, 0)
        lab = fcluster(linkage(squareform(D, checks=False), "average"), t=0.5, criterion="distance"); big.append(np.bincount(lab).max())
    print("base: biggest correlated group among the 30 picks, median", np.median(big), "max", np.max(big))
    T = pd.DataFrame(rows); pd.set_option("display.width", 300); print(T.round(1).to_string(index=False)); T.to_pickle("rot22.pkl"); pd.to_pickle(ser, "rot22_series.pkl")
