"""Quant momentum refinements as votes:
 - smooth momentum ("frog in the pan", Da-Gurun-Warachka): prefer gains made of many small up days
 - residual momentum (Blitz-Huij-Martens): momentum after removing the market's effect (beta)"""
import pandas as pd, numpy as np
import vote, rot2
from xs import DATES, split, R, score, universe, lag, ffA
M5 = pd.read_pickle("mask500.pkl"); ew = R.where(M5).mean(axis=1).fillna(0)
on = rot2.FILT["breadth>50%"].reindex(DATES).fillna(False); mes = rot2.mes
def smooth(t, u):
    i = DATES.get_loc(t); rr = R.iloc[i - 251:i - 20][u]
    pret = ffA.loc[lag(t, 21), u] / ffA.loc[lag(t, 252), u] - 1
    pos = (rr > 0).mean(); neg = (rr < 0).mean(); ID = np.sign(pret) * (neg - pos)
    return pret.rank(pct=True) + (-ID).rank(pct=True)
def resid(t, u):
    i = DATES.get_loc(t); rr = R.iloc[i - 251:i - 20][u].fillna(0); m = ew.iloc[i - 251:i - 20]
    mv = m - m.mean(); beta = (rr.sub(rr.mean())).mul(mv, axis=0).sum() / (mv ** 2).sum()
    e = rr - np.outer(m, beta); return e.sum() / e.std()
def methods_x(t, u, q=0.3, mode=()):
    M = vote.methods(t, u, q); top = lambda s: s.rank(pct=True) >= 1 - q
    if "smooth" in mode: M["smooth mom"] = top(smooth(t, u)).values
    if "resid" in mode: M["residual mom"] = top(resid(t, u)).values
    if "swap" in mode: M["12-1 mom"] = top(smooth(t, u)).values
    if "swapres" in mode: M["12-1 mom"] = top(resid(t, u)).values
    return M
def bt(mode=(), need=4, k=30, cost=0.002):
    out = []; w_prev = pd.Series(dtype=float)
    for j in range(len(mes) - 1):
        t, tn = mes[j], mes[j + 1]; i = DATES.get_loc(t); span = DATES[i + 2:DATES.get_loc(tn) + 2]
        pick = []
        if on.loc[t]:
            u = universe(t, 500); Mx = methods_x(t, u, mode=mode); v = Mx.sum(axis=1); ok = v[v >= need]
            tie = score(t, ok.index, "riskadj")
            pick = list((ok + tie.rank(pct=True).reindex(ok.index).fillna(0) * 0.5).sort_values(ascending=False).index[:k])
        w = pd.Series(1.0 / k, index=pick); turn = w.subtract(w_prev, fill_value=0).abs().sum(); pr = pd.Series(0.0, index=span)
        if len(w):
            g = (1 + R.loc[span, pick].fillna(0)).cumprod(); val = (g * w).sum(axis=1) + (1 - w.sum())
            pr = val / val.shift(1, fill_value=1.0) - 1; w_end = g.iloc[-1] * w; w_prev = w_end / val.iloc[-1]
        else: w_prev = pd.Series(dtype=float)
        pr.iloc[0] -= turn * cost; out.append(pr)
    return pd.concat(out)
rows = []
for name, mode, need in [("base (breadth) 4 of 6", (), 4), ("+ smooth momentum, 4 of 7", ("smooth",), 4), ("+ smooth momentum, 5 of 7", ("smooth",), 5),
                         ("+ residual momentum, 4 of 7", ("resid",), 4), ("+ residual momentum, 5 of 7", ("resid",), 5),
                         ("smooth replaces 12-1, 4 of 6", ("swap",), 4), ("residual replaces 12-1, 4 of 6", ("swapres",), 4),
                         ("+ both, 5 of 8", ("smooth", "resid"), 5)]:
    r = bt(mode, need); a, b = split(r); y = (1 + r).groupby(r.index.year).prod() - 1
    rows.append(dict(rule=name, IS_ann=a["ann"], IS_dd=a["dd"], IS_sh=a["sh"], OOS_ann=b["ann"], OOS_dd=b["dd"], OOS_sh=b["sh"],
                     y2018=y[2018]*100, y2019=y[2019]*100, worst_year=y.loc[2012:].min()*100)); print(name, flush=True)
T = pd.DataFrame(rows); T.to_pickle("rot5.pkl"); pd.set_option("display.width", 260); print(T.round(2).to_string(index=False))
