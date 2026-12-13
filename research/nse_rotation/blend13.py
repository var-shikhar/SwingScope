"""Round 13: one blended stock list from all 72 settings."""
import pandas as pd, numpy as np
from xs import DATES, R, NIFTY, stats, split
from rot8 import mes, BREADTH, row
import rot11
import itertools
B = BREADTH.reindex(DATES); nf = (NIFTY > NIFTY.rolling(200).mean()).astype(float)
SW = {f"b{int(x*100)}": (B > x).astype(float) for x in (0.4, 0.45, 0.5, 0.55, 0.6)}
SW["nifty"] = nf; SW["graded"] = ((B - 0.4) / 0.2).clip(0, 1); SW["half"] = 0.5 * nf + 0.5 * (B > 0.5).astype(float)
SEL = list(itertools.product((0.2, 0.3, 0.4), (300, 500, 750)))
def blend_w(t, k=30):
    ex = np.mean([float(SW[s].fillna(0).loc[t]) for s in SW])
    w = pd.Series(dtype=float)
    for q, n in SEL:
        pk = rot11.pick(t, {**rot11.BASE, "q": q, "n": n})
        w = w.add(pd.Series(1.0 / k / len(SEL), index=pk), fill_value=0)
    return w * ex, ex
W = {t: blend_w(t) for t in mes[:-1]}
def bt(mode="full", top=None, cost=0.002):
    out = []; w_prev = pd.Series(dtype=float); turns = []; names = []
    for j in range(len(mes) - 1):
        t, tn = mes[j], mes[j + 1]; i = DATES.get_loc(t); span = DATES[i + 2:DATES.get_loc(tn) + 2]
        w, ex = W[t]
        if top and len(w):
            ww = w.nlargest(top)
            w = (ww / ww.sum() * ex) if mode == "prop" else pd.Series(ex / top, index=ww.index)
        w = w[w > 1e-9]; turn = w.subtract(w_prev, fill_value=0).abs().sum(); turns.append(turn); names.append(len(w))
        pr = pd.Series(0.0, index=span)
        if len(w):
            g = (1 + R.loc[span, w.index].fillna(0)).cumprod(); val = (g * w).sum(axis=1) + (1 - w.sum())
            pr = val / val.shift(1, fill_value=1.0) - 1; w_prev = g.iloc[-1] * w / val.iloc[-1]
        else: w_prev = pd.Series(dtype=float)
        pr.iloc[0] -= turn * cost; out.append(pr)
    r = pd.concat(out); return r, np.mean(turns) * 12 / 2, np.median([x for x in names if x])
rows = []
for nm, kw in [("full blend (all names, blended weights)", dict()), ("top 30 of blend, equal weight", dict(top=30)),
               ("top 40 of blend, equal weight", dict(top=40)), ("top 30 of blend, blend weights", dict(top=30, mode="prop")),
               ("top 50 of blend, equal weight", dict(top=50))]:
    r, tv, nn = bt(**kw); d = row(nm, r); a = stats(r[r.index >= "2014-01-01"])
    d.update(ann_2014_26=a["ann"], dd_2014_26=a["dd"], names=nn, turnover_yr=tv * 100); rows.append(d); print(nm, flush=True)
fixed = rot11.bt(); a = stats(fixed[fixed.index >= "2014-01-01"]); d = row("fixed rule (for reference)", fixed); d.update(ann_2014_26=a["ann"], dd_2014_26=a["dd"], names=30); rows.append(d)
pd.set_option("display.width", 300); print(pd.DataFrame(rows).round(1).to_string(index=False))
# today's list
import rot11 as m
t = DATES[-1]; m.CP[t] = m.comps(t); mes2 = mes
w, ex = blend_w(t); top = w.nlargest(40)
print("\nDecision date", t.date(), "breadth %.0f%%" % (B.loc[t]*100), "Nifty>200d", bool(nf.loc[t]), "exposure %.0f%%" % (ex*100))
print((top / ex * 100).round(1).to_string())
pd.to_pickle({"t": t, "w": w, "ex": ex}, "blend_today.pkl")
