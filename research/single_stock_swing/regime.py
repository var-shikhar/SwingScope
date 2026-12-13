import sys, pandas as pd, numpy as np
from stocklab import load, split, sma, ema, stateful, weekly, PER_YEAR
sym = sys.argv[1] if len(sys.argv) > 1 else "reliance"
d = load(sym); n = load("niftybees").reindex(d.index).ffill()
c, nc = d.close, n.close
S = {"buy & hold": pd.Series(1.0, index=c.index)}
S["Nifty > SMA200"] = (nc > sma(nc, 200)).astype(float)
S["Nifty > SMA100"] = (nc > sma(nc, 100)).astype(float)
S["Nifty EMA50>EMA200"] = (ema(nc, 50) > ema(nc, 200)).astype(float)
rs = c / nc
for k in (63, 126, 252):
    S[f"RS {k}d > 0 (beats Nifty)"] = ((c / c.shift(k)) > (nc / nc.shift(k))).astype(float)
S["RS line > its SMA50"] = (rs > sma(rs, 50)).astype(float)
S["RS line > its SMA200"] = (rs > sma(rs, 200)).astype(float)
S["Nifty>SMA200 & stock>SMA200"] = ((nc > sma(nc, 200)) & (c > sma(c, 200))).astype(float)
S["Nifty>SMA200 & RS126>0"] = ((nc > sma(nc, 200)) & ((c / c.shift(126)) > (nc / nc.shift(126)))).astype(float)
S["Nifty buy & hold (ETF)"] = None
rows = []
for k, p in S.items():
    if p is None:
        a, b = split(n.dropna(), pd.Series(1.0, index=n.dropna().index), "1D")
    else:
        p = p.where(nc.notna() & nc.shift(252).notna(), 0)
        a, b = split(d, p, "1D")
    rows.append(dict(rule=k, **{f"IS_{x}": v for x, v in a.items()}, **{f"OOS_{x}": v for x, v in b.items()}))
R = pd.DataFrame(rows); pd.set_option("display.width", 250)
print(R[["rule","IS_ann","IS_dd","IS_sh","IS_tpy","OOS_ann","OOS_dd","OOS_sh","OOS_tpy","OOS_win","OOS_avg","OOS_expo"]].round(2).to_string(index=False))
