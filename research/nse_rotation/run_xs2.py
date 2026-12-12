import pandas as pd, numpy as np, itertools
from xs import backtest, split
rows = []; series = {}
def rec(name, r):
    series[name] = r; a, b = split(r)
    rows.append(dict(rule=name, **{f"IS_{x}": v for x, v in a.items()}, **{f"OOS_{x}": v for x, v in b.items()})); print(name, flush=True)
for kind in ("riskadj", "lowvol", "mom_lowvol"):
    for n, k in ((100, 10), (100, 20), (200, 10), (200, 30), (300, 20), (300, 30), (500, 30)):
        rec(f"{kind} N{n} K{k}", backtest(kind, n=n, k=k))
    for ev in (3, 6):
        rec(f"{kind} N200 K20 every{ev}m", backtest(kind, n=200, k=20, every=ev))
    rec(f"{kind} N200 K20 +sma200", backtest(kind, n=200, k=20, regime="sma200"))
    rec(f"{kind} N200 K20 cost0.4", backtest(kind, n=200, k=20, cost=0.004))
T = pd.DataFrame(rows); T.to_pickle("xs_round2.pkl"); pd.to_pickle(series, "xs_round2_series.pkl")
pd.set_option("display.width", 200); print(T.round(2).to_string(index=False))
