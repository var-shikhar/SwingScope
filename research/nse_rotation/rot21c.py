import pandas as pd, numpy as np
from xs import DATES, stats
from rot8 import mes, BREADTH, row
import rot11
from rot21 import B
from rot19 import bt
S = pd.read_pickle("chartsig.pkl")
def recent(kind, t, n=20):
    i = DATES.get_loc(t); return S[kind].iloc[i - n + 1:i + 1].any()
TB = {t: recent("tight base breakout", t) for t in mes[:-1]}; HB = {t: recent("52-week high breakout", t) for t in mes[:-1]}
def pickc(t, mode):
    p = rot11.BASE; d = rot11.CP[t].iloc[:p["n"]]; top = lambda s: s.rank(pct=True) >= 1 - 0.3
    z = lambda x: (x - x.mean()) / x.std(); ra = (z(d.m6v) + z(d.m12v)) / 2
    tb = TB[t].reindex(d.index).fillna(False); hb = HB[t].reindex(d.index).fillna(False)
    bo = d.bo55_10.astype(bool)
    if mode == "replace": bo = tb | hb
    V = pd.DataFrame({"ra": top(ra), "m": top(d.m121), "lv": top(-d.vol), "hi": d.hi >= 0.9, "tr": (d.a > d.s200) & (d.s50 > d.s200), "bo": bo}).fillna(False)
    if mode == "seventh": V["p"] = tb | hb
    v = V.sum(axis=1); need = 4; ok = v[v >= need]
    sc = ok + ra.rank(pct=True).reindex(ok.index).fillna(0) * 0.5
    if mode == "tie": sc = ok + (tb | hb).reindex(ok.index).astype(float) * 0.6 + ra.rank(pct=True).reindex(ok.index).fillna(0) * 0.3
    return list(sc.sort_values(ascending=False).index[:30])
rows = []
for nm, f in [("base", lambda t: rot11.pick(t, rot11.BASE)), ("C: breakout vote = tight base or 52w-high breakout in last 20 days", lambda t: pickc(t, "replace")),
              ("C: pattern breakout as a 7th vote (need 4)", lambda t: pickc(t, "seventh")), ("C: pattern breakout as tie-breaker", lambda t: pickc(t, "tie"))]:
    r = bt(f); d = row(nm, r); a = stats(r[r.index >= "2014-01-01"]); d.update(a14=a["ann"], dd14=a["dd"]); rows.append(d); print(nm, flush=True)
pd.set_option("display.width", 300); T = pd.DataFrame(rows); print(T.round(1).to_string(index=False)); T.to_pickle("rot21c.pkl")
