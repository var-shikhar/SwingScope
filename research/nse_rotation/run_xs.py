import pandas as pd, numpy as np, sys
from xs import backtest, split, NIFTY, IS_END
rows = []; series = {}
nret = NIFTY.pct_change().fillna(0); nret = nret[nret.index >= pd.Timestamp("2011-07-01")]
a, b = split(nret); rows.append(dict(rule="Nifty ETF (benchmark)", **{f"IS_{k}": v for k, v in a.items()}, **{f"OOS_{k}": v for k, v in b.items()}))
tests = [("ew", 200, 0, None)]
for kind in ["mom12_1", "mom6_1", "mom12", "mom6", "mom3", "riskadj", "lowvol", "hi52", "mom_lowvol", "rev1"]:
    tests.append((kind, 200, 20, None))
for kind, n, k, reg in tests:
    r = backtest(kind, n=n, k=k, regime=reg); series[f"{kind} N{n} K{k} {reg}"] = r
    a, b = split(r)
    rows.append(dict(rule=f"{kind} top{k} of {n}" + (f" +{reg}" if reg else ""), **{f"IS_{x}": v for x, v in a.items()}, **{f"OOS_{x}": v for x, v in b.items()}))
    print(rows[-1]["rule"], flush=True)
T = pd.DataFrame(rows); T.to_pickle("xs_round1.pkl"); pd.to_pickle(series, "xs_round1_series.pkl")
pd.set_option("display.width", 200); print(T.round(2).to_string(index=False))
