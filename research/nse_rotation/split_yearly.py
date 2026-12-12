import pandas as pd, numpy as np
from swing import run, signals
from xs import split
rot = pd.read_pickle("base_series.pkl"); rot = rot if isinstance(rot, pd.Series) else rot.iloc[:, 0]
any_bo = signals("breakout combo", 0.5) | signals("20-day high", 0.5)
r_sw, T = run(sig=any_bo, stop_mode="structure", skip_wide=True); r_sw = r_sw.reindex(rot.index).fillna(0)
ex = run.expo.reindex(rot.index).fillna(0)
half = 0.5 * rot + 0.5 * r_sw
ov = r_sw + (1 - ex.shift(1).fillna(0)) * rot - ex.diff().abs().fillna(0) * 0.002
Y = pd.DataFrame({k: (1 + v).groupby(v.index.year).prod() - 1 for k, v in dict(rotation=rot, breakouts=r_sw, half=half, overlay=ov).items()}) * 100
print(Y.round(1).loc[2012:].to_string())
for lev in (1.5, 2.0):
    r = lev * half - (lev - 1) * 0.12 / 248; a, b = split(r)
    print(f"50/50 x{lev}: IS {a['ann']:.1f}% dd {a['dd']:.1f} | OOS {b['ann']:.1f}% dd {b['dd']:.1f}")
print("breakout trades/yr", len(T) / 15.4, "win%", (T.pnl_eq > 0).mean() * 100, "median days", T.days.median())
