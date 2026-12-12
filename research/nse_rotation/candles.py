"""Event study of all 61 TA-Lib candlestick patterns on the top-500 liquid NSE stocks."""
import pandas as pd, numpy as np, talib
from patlib import O, H, L, Cc, IS_END
M = pd.read_pickle("mask500.pkl")
cols = M.columns[M.any()]
pats = talib.get_function_groups()["Pattern Recognition"]
o, h, l, c = (x[cols] for x in (O, H, L, Cc))
fwd = {}
for k in (5, 10, 20):
    r = c.shift(-k) / o.shift(-1) - 1           # buy next open, sell close k days later
    r = r.where(M[cols])
    fwd[k] = r.sub(r.mean(axis=1), axis=0)      # excess over the average liquid stock
sig = {p: pd.DataFrame(0, index=c.index, columns=cols, dtype="int8") for p in pats}
for s in cols:
    d = pd.concat([o[s], h[s], l[s], c[s]], axis=1).dropna()
    if len(d) < 30: continue
    a = [d.iloc[:, i].to_numpy("float64") for i in range(4)]
    for p in pats:
        v = getattr(talib, p)(*a)
        sig[p].loc[d.index, s] = np.sign(v).astype("int8")
rows = []
for p in pats:
    for side in (1, -1):
        e = (sig[p] == side) & M[cols]
        for k in (5, 10, 20):
            x = fwd[k].where(e)
            per_day = x.mean(axis=1).dropna()
            for per, sel in (("IS", per_day.index <= IS_END), ("OOS", per_day.index > IS_END)):
                d = per_day[sel]
                if len(d) < 30: continue
                rows.append(dict(pat=p, side=side, h=k, per=per, n=int(e[(e.index <= IS_END) if per == "IS" else (e.index > IS_END)].sum().sum()),
                                 days=len(d), ex=d.mean() * 100 * side, t=d.mean() / d.std() * np.sqrt(len(d)) * side))
T = pd.DataFrame(rows); T.to_pickle("candles.pkl")
W = T.pivot_table(index=["pat", "side", "h"], columns="per", values=["ex", "t", "n"]).round(2)
W.columns = [f"{a}_{b}" for a, b in W.columns]
W = W.dropna()
print("pattern-direction-horizon combos", len(W))
print("IS t>2:", (W.t_IS > 2).sum(), " both IS t>2 and OOS t>2:", ((W.t_IS > 2) & (W.t_OOS > 2)).sum(),
      " OOS excess >0.4% (beats round-trip cost) with IS t>2:", ((W.t_IS > 2) & (W.ex_OOS > 0.4)).sum())
print(W.sort_values("t_IS", ascending=False).head(25).to_string())
