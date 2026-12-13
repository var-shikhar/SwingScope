"""Round 19: trading volume as a seventh vote."""
import pandas as pd, numpy as np, os
from xs import DATES, R, C, V, stats
from rot8 import mes, BREADTH, row
import rot11
Q = (V / C).where(C > 0)
q20 = Q.rolling(20, min_periods=15).mean(); q50 = Q.rolling(50, min_periods=35).mean(); q252 = Q.rolling(252, min_periods=180).mean()
up = (R > 0).astype(float); dn = (R < 0).astype(float); Qf = Q.fillna(0)
udr = (Qf * up).rolling(50, min_periods=35).sum() / (Qf * dn).rolling(50, min_periods=35).sum().replace(0, np.nan)
obv = (np.sign(R.fillna(0)) * Qf).cumsum()
obv_hi = obv / obv.rolling(252, min_periods=180).max().abs()
obv_slope = (obv - obv.shift(63)) / q252 / 63  # avg daily OBV gain in units of normal volume
bigup = ((R > 0.02) & (Q > 2 * q50)).astype(float).rolling(55, min_periods=40).sum()  # big-volume up days
if os.path.exists("vol19.pkl"): VF = pd.read_pickle("vol19.pkl")
else:
    VF = {}
    for t in mes[:-1]:
        u = rot11.CP[t].index
        VF[t] = pd.DataFrame({"surge": (q20.loc[t, u] / q252.loc[t, u]), "udr": udr.loc[t, u], "obv_slope": obv_slope.loc[t, u],
                              "bigup": bigup.loc[t, u], "q_bo": (Q.iloc[DATES.get_loc(t)-9:DATES.get_loc(t)+1][u] > 1.5 * q50.iloc[DATES.get_loc(t)-9:DATES.get_loc(t)+1][u]).any()})
    pd.to_pickle(VF, "vol19.pkl")
def pick7(t, p, vote=None, need=4, mode="vote", q=0.3, k=30):
    d = rot11.CP[t].iloc[:p["n"]]; top = lambda s: s.rank(pct=True) >= 1 - q
    z = lambda x: (x - x.mean()) / x.std(); ra = (z(d.m6v) + z(d.m12v)) / 2; vf = VF[t].reindex(d.index)
    bo = d[p["bo"]].astype(bool)
    if mode == "vbo": bo = bo & vf.q_bo.fillna(False).astype(bool)
    Vt = pd.DataFrame({"ra": top(ra), "m": top(d.m121), "lv": top(-d.vol), "hi": d.hi >= p["hb"],
                       "tr": (d.a > d.s200) & (d.s50 > d.s200), "bo": bo}).fillna(False)
    if mode == "vote": Vt["v"] = top(vf[vote]).fillna(False)
    v = Vt.sum(axis=1); ok = v[v >= need]
    sc = ok + ra.rank(pct=True).reindex(ok.index).fillna(0) * 0.5
    if mode == "tie": sc = ok + vf[vote].rank(pct=True).reindex(ok.index).fillna(0) * 0.5
    return list(sc.sort_values(ascending=False).index[:k])
B = BREADTH.reindex(DATES)
def bt(fn, cost=0.002):
    out = []; w_prev = pd.Series(dtype=float)
    for j in range(len(mes) - 1):
        t, tn = mes[j], mes[j + 1]; i = DATES.get_loc(t); span = DATES[i + 2:DATES.get_loc(tn) + 2]
        pk = fn(t) if B.loc[t] > 0.5 else []
        w = pd.Series(1.0 / 30, index=pk); turn = w.subtract(w_prev, fill_value=0).abs().sum(); pr = pd.Series(0.0, index=span)
        if len(w):
            g = (1 + R.loc[span, pk].fillna(0)).cumprod(); val = (g * w).sum(axis=1) + (1 - w.sum())
            pr = val / val.shift(1, fill_value=1.0) - 1; w_prev = g.iloc[-1] * w / val.iloc[-1]
        else: w_prev = pd.Series(dtype=float)
        pr.iloc[0] -= turn * cost; out.append(pr)
    return pd.concat(out)
if __name__ == "__main__":
    P = rot11.BASE; tests = [("base six votes (need 4)", lambda t: rot11.pick(t, P))]
    for vt in ("surge", "udr", "obv_slope", "bigup"):
        tests += [(f"+{vt} vote, need 4 of 7", lambda t, vt=vt: pick7(t, P, vt, 4)), (f"+{vt} vote, need 5 of 7", lambda t, vt=vt: pick7(t, P, vt, 5)),
                  (f"{vt} as tie-breaker", lambda t, vt=vt: pick7(t, P, vt, 4, "tie"))]
    tests += [("breakout must have 1.5x volume", lambda t: pick7(t, P, None, 4, "vbo"))]
    rows = []; ser = {}
    for nm, f in tests:
        r = bt(f); ser[nm] = r; d = row(nm, r); a = stats(r[r.index >= "2014-01-01"]); d.update(a14=a["ann"], dd14=a["dd"]); rows.append(d); print(nm, flush=True)
    T = pd.DataFrame(rows); pd.set_option("display.width", 300); print(T.round(1).to_string(index=False)); T.to_pickle("rot19.pkl"); pd.to_pickle(ser, "rot19_series.pkl")
    # information check: next-month return spread by volume signal quintile, within the top-500 universe
    fw = {}
    for j in range(len(mes) - 1):
        t, tn = mes[j], mes[j + 1]; i = DATES.get_loc(t); span = DATES[i + 2:DATES.get_loc(tn) + 2]
        fw[t] = (1 + R.loc[span].fillna(0)).prod() - 1
    for vt in ("surge", "udr", "obv_slope", "bigup"):
        ic = []
        for t in mes[:-1]:
            u = rot11.CP[t].index[:500]; x = VF[t][vt].reindex(u); y = fw[t].reindex(u)
            ic.append(x.rank().corr(y.rank()))
        ic = pd.Series(ic, index=mes[:-1]); print(f"rank IC {vt}: all {ic.mean():.3f}  2011-19 {ic[:'2019'].mean():.3f}  2020-26 {ic['2020':].mean():.3f}")
