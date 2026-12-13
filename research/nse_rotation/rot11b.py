import pandas as pd, numpy as np
from xs import DATES, R, NIFTY
from rot8 import mes, BREADTH, row
import rot11
def bt(expo, cost=0.002):
    out = []; w_prev = pd.Series(dtype=float)
    for j in range(len(mes) - 1):
        t, tn = mes[j], mes[j + 1]; i = DATES.get_loc(t); span = DATES[i + 2:DATES.get_loc(tn) + 2]
        e = float(expo.loc[t]); pk = rot11.pick(t, rot11.BASE) if e > 0 else []
        w = pd.Series(e / 30, index=pk); turn = w.subtract(w_prev, fill_value=0).abs().sum(); pr = pd.Series(0.0, index=span)
        if len(w):
            g = (1 + R.loc[span, pk].fillna(0)).cumprod(); val = (g * w).sum(axis=1) + (1 - w.sum())
            pr = val / val.shift(1, fill_value=1.0) - 1; w_prev = g.iloc[-1] * w / val.iloc[-1]
        else: w_prev = pd.Series(dtype=float)
        pr.iloc[0] -= turn * cost; out.append(pr)
    return pd.concat(out)
B = BREADTH.reindex(DATES); nf = (NIFTY > NIFTY.rolling(200).mean()).astype(float)
tests = {"graded: 0% at breadth 40% to 100% at 60%": ((B - 0.4) / 0.2).clip(0, 1),
         "graded: 0% at 35% to 100% at 65%": ((B - 0.35) / 0.3).clip(0, 1),
         "average of 5 thresholds (40-60%)": sum((B > x).astype(float) for x in (0.4, 0.45, 0.5, 0.55, 0.6)) / 5,
         "Nifty>200d only": nf, "half Nifty switch + half breadth>50%": 0.5 * nf + 0.5 * (B > 0.5).astype(float),
         "half Nifty switch + half graded breadth": 0.5 * nf + 0.5 * ((B - 0.4) / 0.2).clip(0, 1)}
rows = [row(n, bt(e.fillna(0))) for n, e in tests.items()]
pd.set_option("display.width", 260); print(pd.DataFrame(rows).round(1).to_string(index=False))
