"""Rotation with a weekly loser review: at each Friday close, sell holdings down more than X% from entry
(close to close, so intraday noise is ignored) and replace them with the next-ranked stock not held."""
import pandas as pd, numpy as np
from xs import DATES, split, R, NIFTY, month_ends, score, universe
from vote import methods
import rot2
FILT = rot2.FILT; mes = rot2.mes
# ranked lists deeper than 30 for replacements
DEEP = {}
for t in mes[:-1]:
    u = universe(t, 500); Mx = methods(t, u); v = Mx.sum(axis=1); ok = v[v >= 4]
    tie = score(t, ok.index, "riskadj")
    DEEP[t] = list((ok + tie.rank(pct=True).reindex(ok.index).fillna(0) * 0.5).sort_values(ascending=False).index)
Cc = rot2.Cc
def bt(f, cut=None, replace=True, k=30, cost=0.002):
    on = f.reindex(DATES).fillna(False); out = []; prev = {}
    stats = dict(cuts=0, held=0)
    for j in range(len(mes) - 1):
        t, tn = mes[j], mes[j + 1]; i = DATES.get_loc(t); i_end = DATES.get_loc(tn) + 1
        span = DATES[i + 2:i_end + 1]; trade_i = i + 1
        ranked = DEEP[t] if on.loc[t] else []
        hold = {s: 1.0 / k for s in ranked[:k]}       # value per name, starts at 1/k of capital
        entry = {s: Cc.iloc[trade_i][s] for s in hold}
        bench = set(ranked[:k]); spare = [s for s in ranked[k:]]
        turn = sum(abs(hold.get(s, 0) - prev.get(s, 0)) for s in set(hold) | set(prev))
        cash = 1 - sum(hold.values()); val_prev = 1.0; prs = []
        for d in span:
            for s in list(hold):
                r = R.at[d, s]; hold[s] *= 1 + (0 if pd.isna(r) else r)
            if cut and d.weekday() == 4 and d != span[-1]:
                for s in list(hold):
                    c = Cc.at[d, s]
                    if np.isfinite(c) and c / entry[s] - 1 <= -cut:
                        v = hold.pop(s) * (1 - cost); stats["cuts"] += 1
                        if replace and spare:
                            n = spare.pop(0); hold[n] = v * (1 - cost); entry[n] = Cc.at[d, n] if np.isfinite(Cc.at[d, n]) else np.nan
                            if not np.isfinite(entry[n]): cash += hold.pop(n)
                        else: cash += v
            tot = cash + sum(hold.values()); prs.append(tot / val_prev - 1); val_prev = tot
        stats["held"] += len(ranked[:k])
        pr = pd.Series(prs, index=span); pr.iloc[0] -= turn * cost
        prev = {s: v / val_prev for s, v in hold.items()}
        out.append(pr)
    return pd.concat(out), stats
rows = []
for fname in ("nifty>200d", "breadth>50%"):
    for cut, rep in ((None, True), (0.05, True), (0.08, True), (0.10, True), (0.08, False), (0.15, True)):
        r, st = bt(FILT[fname], cut, rep); a, b = split(r); y = (1 + r).groupby(r.index.year).prod() - 1
        name = f"{fname}, " + ("no review" if cut is None else f"sell if down {cut:.0%} at Friday close" + (", replace" if rep else ", to cash"))
        rows.append(dict(rule=name, cut_share=st["cuts"] / st["held"] * 100, IS_ann=a["ann"], IS_dd=a["dd"], IS_sh=a["sh"],
                         OOS_ann=b["ann"], OOS_dd=b["dd"], OOS_sh=b["sh"], y2018=y[2018]*100, y2019=y[2019]*100, y2026=y[2026]*100))
        print(name, flush=True)
T = pd.DataFrame(rows); T.to_pickle("rot3.pkl"); pd.set_option("display.width", 260); print(T.round(1).to_string(index=False))
