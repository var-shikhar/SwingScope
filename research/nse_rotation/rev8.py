"""Short-term reversal (Jegadeesh 1990 / Lehmann): buy last week's biggest losers in an uptrend, hold one week."""
import pandas as pd, numpy as np
from xs import DATES, split, R
from rot8 import M5, Cc, sma200, ON, row
A = (1 + R.fillna(0)).cumprod()
fr = [d for d in DATES if d.weekday() == 4]
def bt(n=10, look=5, trend=True, cost=0.002, regime=False):
    out = []
    for a, b in zip(fr[:-1], fr[1:]):
        i = DATES.get_loc(a); span = DATES[i + 2:DATES.get_loc(b) + 2]
        if len(span) == 0: continue
        pr = pd.Series(0.0, index=span)
        if not regime or ON.loc[a]:
            ok = M5.loc[a] & Cc.loc[a].notna()
            if trend: ok &= Cc.loc[a] > sma200.loc[a]
            past = (A.loc[a] / A.iloc[i - look] - 1)[ok].dropna()
            pick = past.nsmallest(n).index
            g = (1 + R.loc[span, pick].fillna(0)).cumprod(); val = g.mean(axis=1)
            pr = val / val.shift(1, fill_value=1.0) - 1; pr.iloc[0] -= cost; pr.iloc[-1] -= cost
        out.append(pr)
    r = pd.concat(out); return r[~r.index.duplicated()]
rows = []
for kw in [dict(), dict(n=20), dict(look=10), dict(trend=False), dict(regime=True), dict(cost=0.0)]:
    r = bt(**kw); rows.append(row(str(kw), r)); print(kw, flush=True)
pd.set_option("display.width", 260); print(pd.DataFrame(rows).round(1).to_string(index=False))
