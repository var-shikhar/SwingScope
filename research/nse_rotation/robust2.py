import pandas as pd, numpy as np
import xs
from xs import split, backtest
from vote import backtest_vote
def show(name, r):
    if isinstance(r, tuple): r = r[0]
    a, b = split(r); print(f"{name:36s} IS ann {a['ann']:6.2f} sh {a['sh']:5.2f} dd {a['dd']:6.1f} | OOS ann {b['ann']:6.2f} sh {b['sh']:5.2f} dd {b['dd']:6.1f}", flush=True); return r
base = dict(need=4, n=500, k=30, regime="sma200")
show("BASE vote4 N500K30 +sma200", backtest_vote(**base))
show("cost 0.4%/side", backtest_vote(**base, cost=0.004))
show("cost 0.6%/side", backtest_vote(**base, cost=0.006))
for n in (300, 400, 700): show(f"N{n}", backtest_vote(4, n=n, k=30, regime="sma200"))
for k in (15, 20, 40): show(f"K{k}", backtest_vote(4, n=500, k=k, regime="sma200"))
for q in (0.2, 0.4): show(f"top {int(q*100)}% per method", backtest_vote(4, n=500, k=30, q=q, regime="sma200"))
show("no 52w-high vote (5 methods, need 4)", backtest_vote(4, n=500, k=30, regime="sma200", use=["riskadj mom", "12-1 mom", "low vol", "uptrend 50>200, px>200", "55-day breakout in last 10d"]))
show("no low-vol vote (5 methods, need 4)", backtest_vote(4, n=500, k=30, regime="sma200", use=["riskadj mom", "12-1 mom", "near 52w high", "uptrend 50>200, px>200", "55-day breakout in last 10d"]))
rng = np.random.default_rng(1); orig = xs.score; si, so = [], []
for d in range(40):
    xs.score = lambda t, u, kind, _r=rng: pd.Series(_r.random(len(u)), index=u)
    a, b = split(xs.backtest("rand", n=500, k=30, regime="sma200")); si.append(a["sh"]); so.append(b["sh"])
xs.score = orig
print("random 30 of top500 +sma200, 40 draws: IS sharpe median %.2f 95th %.2f max %.2f | OOS median %.2f 95th %.2f max %.2f" % (np.median(si), np.percentile(si, 95), max(si), np.median(so), np.percentile(so, 95), max(so)))
