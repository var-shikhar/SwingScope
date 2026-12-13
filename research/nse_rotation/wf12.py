"""Round 12: walk-forward. Each year, choose settings by Sharpe on all earlier data only."""
import itertools, pandas as pd, numpy as np
from xs import DATES, R, NIFTY, stats
from rot8 import mes, BREADTH
import rot11
B = BREADTH.reindex(DATES); nf = (NIFTY > NIFTY.rolling(200).mean()).astype(float)
SW = {f"breadth>{int(x*100)}%": (B > x).astype(float) for x in (0.4, 0.45, 0.5, 0.55, 0.6)}
SW["Nifty>200d"] = nf; SW["graded 40-60%"] = ((B - 0.4) / 0.2).clip(0, 1)
SW["half Nifty+half breadth50"] = 0.5 * nf + 0.5 * (B > 0.5).astype(float)
SEL = list(itertools.product((0.2, 0.3, 0.4), (300, 500, 750)))
PATH = {}
for q, n in SEL:
    p = {**rot11.BASE, "q": q, "n": n}; d = {}
    for j in range(len(mes) - 1):
        t, tn = mes[j], mes[j + 1]; i = DATES.get_loc(t); span = DATES[i + 2:DATES.get_loc(tn) + 2]
        pk = rot11.pick(t, p); d[t] = (pk, span, (1 + R.loc[span, pk].fillna(0)).cumprod())
    PATH[(q, n)] = d
def series(q, n, sw, k=30, cost=0.002):
    out = []; w_prev = pd.Series(dtype=float); e_s = SW[sw].fillna(0)
    for t, (pk, span, g) in PATH[(q, n)].items():
        e = float(e_s.loc[t]); w = pd.Series(e / k, index=pk) if e > 0 else pd.Series(dtype=float)
        turn = w.subtract(w_prev, fill_value=0).abs().sum(); pr = pd.Series(0.0, index=span)
        if len(w):
            val = (g * w).sum(axis=1) + (1 - w.sum()); pr = val / val.shift(1, fill_value=1.0) - 1; w_prev = g.iloc[-1] * w / val.iloc[-1]
        else: w_prev = pd.Series(dtype=float)
        pr.iloc[0] -= turn * cost; out.append(pr)
    return pd.concat(out)
ALL = {(q, n, sw): series(q, n, sw) for (q, n) in SEL for sw in SW}
pd.to_pickle(ALL, "wf12_all.pkl")
sh = lambda r: r.mean() / r.std() * np.sqrt(248) if r.std() > 0 else 0
cagr = lambda r: (1 + r).prod() ** (248 / len(r)) - 1
years = range(2014, 2027); wf = []; chosen = []
for crit in ("sharpe", "cagr"):
    parts = []; ch = []
    for y in years:
        train = {k: r[r.index < f"{y}-01-01"] for k, r in ALL.items()}
        f = sh if crit == "sharpe" else cagr
        best = max(train, key=lambda k: f(train[k]))
        r = ALL[best]; parts.append(r[(r.index >= f"{y}-01-01") & (r.index < f"{y+1}-01-01")]); ch.append((y, best))
    wf.append((crit, pd.concat(parts))); chosen.append((crit, ch))
fixed = ALL[(0.3, 500, "breadth>50%")]; fixed = fixed[fixed.index >= "2014-01-01"]
ens = pd.concat(ALL.values(), axis=1).mean(axis=1); ens = ens[ens.index >= "2014-01-01"]
nif = NIFTY.pct_change().fillna(0); nif = nif[(nif.index >= "2014-01-01") & (nif.index <= fixed.index[-1])]
def line(nm, r):
    s = stats(r); y = (1 + r).groupby(r.index.year).prod() - 1
    print(f"{nm:42s} {s['ann']:6.1f}%/yr  drop {s['dd']:6.1f}%  sharpe {s['sh']:.2f}  worst yr {y.min()*100:6.1f}%  2020-26 {cagr(r[r.index>='2020'])*100:5.1f}%")
print("2014-2026 (each year out-of-sample for walk-forward)")
for c, r in wf: line(f"walk-forward, pick by {c}", r)
line("fixed rule (30%, top 500, breadth>50%)", fixed); line("average of all 72 settings", ens); line("Nifty ETF buy and hold", nif)
for c, ch in chosen:
    print(c, [(y, f"{b[0]}/{b[1]}/{b[2]}") for y, b in ch])
