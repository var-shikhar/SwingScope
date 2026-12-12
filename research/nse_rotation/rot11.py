"""Round 11: robustness. Shift each setting one at a time (breadth filter, cash at 0%)."""
import os, pandas as pd, numpy as np
from xs import DATES, split, R, ffA, VOL, lag, universe
from rot8 import mes, BREADTH, row
def comps(t):
    u = universe(t, 750); i = DATES.get_loc(t); a = ffA.loc[t, u]; v = VOL.loc[t, u]
    d = pd.DataFrame(index=u)
    d["m6v"] = (a / ffA.loc[lag(t, 126), u] - 1) / v; d["m12v"] = (a / ffA.loc[lag(t, 252), u] - 1) / v
    d["m121"] = ffA.loc[lag(t, 21), u] / ffA.loc[lag(t, 252), u] - 1; d["vol"] = v
    win = ffA.iloc[max(0, i - 252):i + 1][u]; d["hi"] = a / win.max()
    for n in (20, 50, 100, 200): d[f"s{n}"] = ffA.iloc[max(0, i - n + 1):i + 1][u].mean()
    d["a"] = a
    for w, rec in ((55, 10), (20, 5), (100, 10), (55, 20)):
        hh = ffA.iloc[max(0, i - w - rec - 5):i + 1][u].rolling(w, min_periods=int(w * .7)).max()
        d[f"bo{w}_{rec}"] = (ffA.iloc[max(0, i - rec + 1):i + 1][u] >= hh.iloc[-rec:] * 0.999).any()
    return d
if os.path.exists("comps750.pkl"): CP = pd.read_pickle("comps750.pkl")
else:
    CP = {t: comps(t) for t in mes[:-1]}; pd.to_pickle(CP, "comps750.pkl")
BASE = dict(n=500, q=0.3, need=4, hb=0.90, tr=(50, 200), bo="bo55_10", k=30, br=0.5)
def pick(t, p):
    d = CP[t].iloc[:p["n"]]; q = p["q"]; top = lambda s: s.rank(pct=True) >= 1 - q
    z = lambda x: (x - x.mean()) / x.std(); ra = (z(d.m6v) + z(d.m12v)) / 2
    S, L = p["tr"]
    V = pd.DataFrame({"ra": top(ra), "m": top(d.m121), "lv": top(-d.vol), "hi": d.hi >= p["hb"],
                      "tr": (d.a > d[f"s{L}"]) & (d[f"s{S}"] > d[f"s{L}"]), "bo": d[p["bo"]].astype(bool)}).fillna(False)
    v = V.sum(axis=1); ok = v[v >= p["need"]]
    return list((ok + ra.rank(pct=True).reindex(ok.index).fillna(0) * 0.5).sort_values(ascending=False).index[:p["k"]])
def bt(cost=0.002, **kw):
    p = {**BASE, **kw}; on = (BREADTH > p["br"]).reindex(DATES).fillna(False)
    out = []; w_prev = pd.Series(dtype=float)
    for j in range(len(mes) - 1):
        t, tn = mes[j], mes[j + 1]; i = DATES.get_loc(t); span = DATES[i + 2:DATES.get_loc(tn) + 2]
        pk = pick(t, p) if on.loc[t] else []
        w = pd.Series(1.0 / p["k"], index=pk); turn = w.subtract(w_prev, fill_value=0).abs().sum(); pr = pd.Series(0.0, index=span)
        if len(w):
            g = (1 + R.loc[span, pk].fillna(0)).cumprod(); val = (g * w).sum(axis=1) + (1 - w.sum())
            pr = val / val.shift(1, fill_value=1.0) - 1; w_prev = g.iloc[-1] * w / val.iloc[-1]
        else: w_prev = pd.Series(dtype=float)
        pr.iloc[0] -= turn * cost; out.append(pr)
    return pd.concat(out)
if __name__ == "__main__":
    tests = [("base", {})] + [(f"need {x} votes", dict(need=x)) for x in (3, 5)] + [(f"top {int(x*100)}% cut", dict(q=x)) for x in (0.2, 0.4)]
    tests += [(f"52w-high band {int((1-x)*100)}%", dict(hb=x)) for x in (0.85, 0.95)]
    tests += [(f"trend {a}/{b} avg", dict(tr=(a, b))) for a, b in ((20, 100), (100, 200))]
    tests += [(f"breakout {b}", dict(bo=b)) for b in ("bo20_5", "bo100_10", "bo55_20")]
    tests += [(f"breadth >{int(x*100)}%", dict(br=x)) for x in (0.4, 0.45, 0.55, 0.6)]
    tests += [(f"universe top {n}", dict(n=n)) for n in (200, 300, 750)]
    tests += [("costs 0.3% per side", dict(cost=0.003)), ("costs 0.5% per side", dict(cost=0.005))]
    rows = []; ser = {}
    for nm, kw in tests:
        r = bt(**kw); ser[nm] = r; rows.append(row(nm, r)); print(nm, flush=True)
    T = pd.DataFrame(rows); T.to_pickle("rot11.pkl"); pd.to_pickle(ser, "rot11_series.pkl"); pd.set_option("display.width", 260)
    print(T.round(1).to_string(index=False))
