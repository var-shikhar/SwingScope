import pandas as pd, numpy as np
from xs import backtest, split, NIFTY
from vote import backtest_vote
rows = []; S = {}
def rec(name, r):
    if isinstance(r, tuple): r = r[0]
    S[name] = r; a, b = split(r)
    rows.append(dict(rule=name, **{f"IS_{x}": v for x, v in a.items()}, **{f"OOS_{x}": v for x, v in b.items()})); print(name, flush=True)
rec("Nifty ETF", NIFTY.pct_change().fillna(0)[lambda x: x.index >= "2011-07-04"])
rec("EW top200", backtest("ew", n=200)); rec("EW top500", backtest("ew", n=500))
for kind in ("mom12_1", "mom6", "riskadj", "lowvol", "hi52", "mom_lowvol"):
    for n, k in ((200, 20), (500, 30)):
        rec(f"{kind} N{n} K{k}", backtest(kind, n=n, k=k))
rec("riskadj N500 K30 +sma200", backtest("riskadj", n=500, k=30, regime="sma200"))
for need in (6, 5, 4):
    for n, k in ((200, 20), (500, 30)):
        rec(f"vote>={need}/6 N{n} K{k}", backtest_vote(need, n=n, k=k))
        rec(f"vote>={need}/6 N{n} K{k} +sma200", backtest_vote(need, n=n, k=k, regime="sma200"))
T = pd.DataFrame(rows); T.to_pickle("final.pkl"); pd.to_pickle(S, "final_series.pkl")
pd.set_option("display.width", 200); print(T.round(2).to_string(index=False))
