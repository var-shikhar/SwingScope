"""Rotation (breadth filter) with risk-based sizing: inverse-volatility weights and portfolio volatility targeting."""
import pandas as pd, numpy as np
from xs import DATES, split, R, VOL63
import rot2
on = rot2.FILT["breadth>50%"].reindex(DATES).fillna(False); mes = rot2.mes; RANK = rot2.RANK
def bt(weights="equal", target=None, k=30, cost=0.002, cap=0.06):
    out = []; w_prev = pd.Series(dtype=float); hist = []
    for j in range(len(mes) - 1):
        t, tn = mes[j], mes[j + 1]; i = DATES.get_loc(t); span = DATES[i + 2:DATES.get_loc(tn) + 2]
        pick = RANK[t] if on.loc[t] else []
        if len(pick):
            if weights == "equal": w = pd.Series(1.0 / k, index=pick)
            else:
                iv = 1 / VOL63.loc[t, pick].clip(lower=0.1); w = (iv / iv.sum() * len(pick) / k).clip(upper=cap)
            if target:   # scale to target annual vol using the picks' trailing 63-day covariance
                rr = R.iloc[i - 62:i + 1][pick].fillna(0); pv = np.sqrt(w @ rr.cov().values @ w * 248)
                w = w * min(1.0, target / pv) if pv > 0 else w
        else: w = pd.Series(dtype=float)
        turn = w.subtract(w_prev, fill_value=0).abs().sum(); pr = pd.Series(0.0, index=span)
        if len(w):
            g = (1 + R.loc[span, w.index].fillna(0)).cumprod(); val = (g * w).sum(axis=1) + (1 - w.sum())
            pr = val / val.shift(1, fill_value=1.0) - 1; w_end = g.iloc[-1] * w; w_prev = w_end / val.iloc[-1]
        else: w_prev = pd.Series(dtype=float)
        pr.iloc[0] -= turn * cost; out.append(pr); hist.append(w.sum())
    return pd.concat(out), np.mean(hist)
rows = []
for name, kw in [("equal weight", {}), ("inverse-vol weight", dict(weights="iv")),
                 ("equal, target 15% vol", dict(target=0.15)), ("equal, target 20% vol", dict(target=0.20)),
                 ("inverse-vol, target 15% vol", dict(weights="iv", target=0.15))]:
    r, inv = bt(**kw); a, b = split(r); y = (1 + r).groupby(r.index.year).prod() - 1
    rows.append(dict(rule=name, avg_invested=inv * 100, IS_ann=a["ann"], IS_dd=a["dd"], IS_sh=a["sh"], IS_vol=a["vol"],
                     OOS_ann=b["ann"], OOS_dd=b["dd"], OOS_sh=b["sh"], OOS_vol=b["vol"], worst_year=y.loc[2012:].min() * 100)); print(name, flush=True)
T = pd.DataFrame(rows); T.to_pickle("rot4.pkl"); pd.set_option("display.width", 260); print(T.round(1).to_string(index=False))
