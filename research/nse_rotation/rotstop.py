"""Consensus rotation with a stop loss on each stock: sell to cash if price falls X% below the
month's entry (or below the highest close since entry, for a trailing stop). Back in at the next rebalance."""
import pandas as pd, numpy as np
from xs import DATES, split, month_ends
O = pd.read_pickle("a_o.pkl"); L = pd.read_pickle("a_l.pkl"); C = pd.read_pickle("a_c.pkl")
hold = pd.read_pickle("base_holdings.pkl"); ts = list(hold)
def bt(x=None, trail=False, k=30, cost=0.002):
    out = []; prev_w = pd.Series(dtype=float); stops = 0; n = 0
    for j in range(len(ts) - 1):
        t, tn = ts[j], ts[j + 1]; i = DATES.get_loc(t); i_end = DATES.get_loc(tn) + 1
        span = DATES[i + 2:i_end + 1]; pick = hold[t]
        if not len(pick):
            pr = pd.Series(0.0, index=span); pr.iloc[0] -= prev_w.sum() * cost; prev_w = pd.Series(dtype=float); out.append(pr); continue
        w = pd.Series(1.0 / k, index=pick)
        turn = w.subtract(prev_w, fill_value=0).abs().sum()
        ent = C.iloc[i + 1][pick].to_numpy(float)
        o, l, c = (A.iloc[i + 2:i_end + 1][pick].to_numpy(float) for A in (O, L, C))
        val = np.ones_like(ent); hi = ent.copy(); alive = np.isfinite(ent); last = ent.copy()
        vals = np.zeros((len(span), len(pick))); sold = np.zeros(len(pick))
        for d in range(len(span)):
            for s in range(len(pick)):
                if not alive[s]: vals[d, s] = val[s]; continue
                if not np.isfinite(c[d, s]): vals[d, s] = val[s]; continue
                if x is not None:
                    stop = (hi[s] if trail else ent[s]) * (1 - x)
                    if o[d, s] <= stop: px = o[d, s]
                    elif l[d, s] <= stop: px = stop
                    else: px = None
                    if px is not None:
                        val[s] *= px / last[s] * (1 - cost); alive[s] = False; sold[s] = 1; stops += 1; vals[d, s] = val[s]; continue
                val[s] *= c[d, s] / last[s]; last[s] = c[d, s]; hi[s] = max(hi[s], c[d, s]); vals[d, s] = val[s]
        n += len(pick)
        cash = 1 - w.sum()
        port = (vals * w.to_numpy()).sum(axis=1) + cash
        pr = pd.Series(port / np.r_[1.0, port[:-1]] - 1, index=span); pr.iloc[0] -= turn * cost
        end = vals[-1] * w.to_numpy() * (1 - sold); tot = port[-1]
        prev_w = pd.Series(end / tot, index=pick); out.append(pr)
    return pd.concat(out), stops / max(n, 1)
rows = []
for name, x, tr in [("no stop", None, False), ("2% stop", .02, False), ("3% stop", .03, False), ("4% stop", .04, False),
                    ("5% stop", .05, False), ("5% trailing", .05, True), ("10% stop (reference)", .10, False)]:
    r, frac = bt(x, tr); a, b = split(r)
    rows.append(dict(rule=name, stopped_pct=frac * 100, IS_ann=a["ann"], IS_dd=a["dd"], IS_sh=a["sh"], OOS_ann=b["ann"], OOS_dd=b["dd"], OOS_sh=b["sh"]))
    print(name, flush=True)
T = pd.DataFrame(rows); T.to_pickle("rotstop.pkl"); print(T.round(2).to_string(index=False))
