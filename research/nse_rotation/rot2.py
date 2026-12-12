"""Rotation weak-year fixes: other market filters, checked monthly or weekly."""
import pandas as pd, numpy as np
from xs import DATES, split, R, C as CR, NIFTY, month_ends, score, universe
from vote import methods
M5 = pd.read_pickle("mask500.pkl"); Cc = pd.read_pickle("a_c.pkl"); O = pd.read_pickle("a_o.pkl")
sma200 = Cc.rolling(200, min_periods=160).mean()
BREADTH = ((Cc > sma200) & M5).sum(axis=1) / M5.sum(axis=1).replace(0, np.nan)
ew = R.where(M5).mean(axis=1).fillna(0); EWI = (1 + ew).cumprod()
FILT = {
  "nifty>200d": NIFTY > NIFTY.rolling(200).mean(),
  "midcap-style index>200d": EWI > EWI.rolling(200).mean(),
  "breadth>50%": BREADTH > 0.5,
  "nifty>200d and breadth>50%": (NIFTY > NIFTY.rolling(200).mean()) & (BREADTH > 0.5),
  "index>100d": EWI > EWI.rolling(100).mean(),
  "nifty>200d and index>100d": (NIFTY > NIFTY.rolling(200).mean()) & (EWI > EWI.rolling(100).mean()),
}
mes = month_ends(); RANK = {}
for t in mes[:-1]:
    u = universe(t, 500); Mx = methods(t, u); v = Mx.sum(axis=1); ok = v[v >= 4]
    tie = score(t, ok.index, "riskadj")
    RANK[t] = list((ok + tie.rank(pct=True).reindex(ok.index).fillna(0) * 0.5).sort_values(ascending=False).index[:30])
def bt(f, weekly=False, k=30, cost=0.002):
    on = f.reindex(DATES).fillna(False)
    out = []; w_prev = pd.Series(dtype=float)
    for j in range(len(mes) - 1):
        t, tn = mes[j], mes[j + 1]; i = DATES.get_loc(t); i_end = DATES.get_loc(tn) + 1
        span = DATES[i + 2:i_end + 1]
        pick = RANK[t] if on.loc[t] else []
        w = pd.Series(1.0 / k, index=pick)
        pr = pd.Series(0.0, index=span); turn = w.subtract(w_prev, fill_value=0).abs().sum()
        if len(pick):
            rr = R.loc[span, pick].fillna(0)
            if weekly:   # exit to cash for the rest of the month if the filter turns off on a Friday close
                fri = [d for d in span[:-1] if d.weekday() == 4 and not on.loc[d]]
                if fri:
                    cut = span.get_loc(fri[0]) + 1; rr.iloc[cut:] = 0
            g = (1 + rr).cumprod(); val = (g * w).sum(axis=1) + (1 - w.sum())
            pr = val / val.shift(1, fill_value=1.0) - 1
            w_end = g.iloc[-1] * w; w_prev = w_end / val.iloc[-1]
            if weekly and fri: pr.iloc[cut] -= w_end.sum() / val.iloc[cut - 1] * cost; w_prev = pd.Series(dtype=float)
        else: w_prev = pd.Series(dtype=float)
        pr.iloc[0] -= turn * cost; out.append(pr)
    return pd.concat(out)
rows = []; ser = {}
for name, f in FILT.items():
    for wk in (False, True):
        n = name + (", checked weekly" if wk else "")
        r = bt(f, wk); ser[n] = r; a, b = split(r); y = (1 + r).groupby(r.index.year).prod() - 1
        rows.append(dict(rule=n, IS_ann=a["ann"], IS_dd=a["dd"], IS_sh=a["sh"], OOS_ann=b["ann"], OOS_dd=b["dd"], OOS_sh=b["sh"],
                         y2015=y[2015]*100, y2018=y[2018]*100, y2019=y[2019]*100, y2026=y[2026]*100)); print(n, flush=True)
T = pd.DataFrame(rows); T.to_pickle("rot2.pkl"); pd.to_pickle(ser, "rot2_series.pkl"); pd.set_option("display.width", 260)
print(T.round(1).to_string(index=False))
